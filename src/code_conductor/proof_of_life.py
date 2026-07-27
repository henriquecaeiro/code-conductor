"""A reproducible end-to-end demonstration.

Everything here is real: a real temporary Git repository with a real bug, the
real orchestrator, the real HTTP API, and — unless `--mock` is passed — the real
Codex and Cursor CLIs using the sessions the user already signed in to.

The CodeConductor repository is never the target. The proof creates a throwaway
repository, works only inside a worktree of it, and removes it afterwards.
"""

import asyncio
import json
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from uuid import UUID

import httpx

from code_conductor.api.dependencies import AppState, build_state
from code_conductor.application.artifacts import ArtifactStore
from code_conductor.config.loader import load_config
from code_conductor.domain.enums import (
    ApprovalType,
    ProviderName,
    WorkflowStage,
    WorkflowStatus,
)
from code_conductor.git.worktree import (
    ApprovalRequiredError,
    WorktreeHandle,
    WorktreeManager,
)
from code_conductor.main import create_app
from code_conductor.providers.mock import MockAgentProvider

BROKEN_SOURCE = '''\
def add(a, b):
    """Return the sum of two numbers."""
    return a - b
'''

TEST_SOURCE = """\
from calculator import add


def test_add_returns_the_sum():
    assert add(2, 3) == 5
"""

GITIGNORE = "__pycache__/\n.pytest_cache/\n*.pyc\n"

USER_REQUEST = (
    "The test in test_calculator.py fails: add() in calculator.py subtracts "
    "instead of adding. Fix calculator.py without changing the test."
)

MOCK_CANNOT_EDIT = "the deterministic provider does not modify files"

TERMINAL_STATUSES = {
    WorkflowStatus.COMPLETED.value,
    WorkflowStatus.FAILED.value,
    WorkflowStatus.CANCELLED.value,
}

GATES = (
    ApprovalType.SPECIFICATION,
    ApprovalType.IMPLEMENTATION_PLAN,
    ApprovalType.RELEASE,
    ApprovalType.COMMIT,
)


@dataclass
class Check:
    name: str
    passed: bool
    detail: str = ""
    skipped: bool = False


@dataclass
class Report:
    checks: list[Check] = field(default_factory=list)
    facts: dict[str, str] = field(default_factory=dict)

    def record(
        self,
        name: str,
        passed: bool,
        detail: str = "",
        *,
        skipped: bool = False,
    ) -> bool:
        self.checks.append(Check(name, passed, detail, skipped))
        return passed

    def fact(self, name: str, value: object) -> None:
        self.facts[name] = str(value)

    @property
    def passed(self) -> bool:
        # A skipped check is neither proof nor failure: it is stated, not counted.
        return all(check.passed for check in self.checks if not check.skipped)

    def render(self) -> str:
        width = max(len(check.name) for check in self.checks) + 2
        headline = "PASSED" if self.passed else "FAILED"
        lines = [f"PROOF OF LIFE: {headline}", ""]

        for check in self.checks:
            if check.skipped:
                status = "SKIPPED"
            else:
                status = "PASSED" if check.passed else "FAILED"

            show_detail = check.detail and (check.skipped or not check.passed)
            suffix = f"  ({check.detail})" if show_detail else ""
            lines.append(f"{check.name + ':':<{width}} {status}{suffix}")

        lines.append("")

        if self.facts:
            key_width = max(len(key) for key in self.facts) + 2
            for key, value in self.facts.items():
                lines.append(f"{key + ':':<{key_width}} {value}")

        return "\n".join(lines)


def git(repository: Path, *arguments: str) -> str:
    result = subprocess.run(
        ["git", *arguments],
        cwd=repository,
        check=True,
        capture_output=True,
        text=True,
    )

    return result.stdout.strip()


def make_fixture_repository(root: Path) -> Path:
    """Create a throwaway repository containing a real bug."""
    repository = root / "calculator-project"
    repository.mkdir(parents=True)

    (repository / "calculator.py").write_text(BROKEN_SOURCE, encoding="utf-8")
    (repository / "test_calculator.py").write_text(TEST_SOURCE, encoding="utf-8")
    (repository / ".gitignore").write_text(GITIGNORE, encoding="utf-8")

    git(repository, "init", "--initial-branch=main")
    git(repository, "config", "user.email", "proof@example.invalid")
    git(repository, "config", "user.name", "CodeConductor Proof")
    git(repository, "config", "commit.gpgsign", "false")
    git(repository, "add", "--all")
    git(repository, "commit", "-m", "initial commit with a failing test")

    return repository


def run_fixture_tests(directory: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "test_calculator.py"],
        cwd=directory,
        capture_output=True,
        text=True,
        check=False,
    )


def build_app_state(
    *,
    database_path: Path,
    artifacts_root: Path,
    use_mock: bool,
) -> AppState:
    state = build_state(
        database_url=f"sqlite+aiosqlite:///{database_path.as_posix()}",
        config=load_config(),
        artifacts_root=str(artifacts_root),
    )
    state.orchestrator._deps.artifacts = ArtifactStore(artifacts_root)

    if use_mock:
        # `--mock` proves the plumbing offline; it never claims a real provider
        # answered.
        state.orchestrator._deps.provider_overrides.update(
            {
                ProviderName.CODEX: _MockAs(ProviderName.CODEX),
                ProviderName.CURSOR: _MockAs(ProviderName.CURSOR),
            }
        )

    return state


class _MockAs(MockAgentProvider):
    """The deterministic mock wearing a real provider's name, for `--mock`."""

    def __init__(self, name: ProviderName) -> None:
        super().__init__()
        self._identity = name

    @property
    def name(self) -> ProviderName:
        return self._identity

    async def health_check(self):  # type: ignore[no-untyped-def]
        from code_conductor.domain.providers import ProviderHealth

        settings = load_config().providers.get(self._identity)

        return ProviderHealth(
            provider=self._identity,
            installed=True,
            authenticated=True,
            version="mock",
            available_models=settings.allowed_models if settings else (),
        )


async def _wait_for_stable(
    client: httpx.AsyncClient,
    run_id: UUID,
    *,
    timeout_seconds: float,
) -> dict[str, object]:
    """Poll the API until the run reaches a state a human must act on."""
    deadline = time.monotonic() + timeout_seconds
    stable = {
        WorkflowStatus.WAITING_APPROVAL.value,
        WorkflowStatus.COMPLETED.value,
        WorkflowStatus.FAILED.value,
        WorkflowStatus.CANCELLED.value,
        WorkflowStatus.ESCALATION_REQUIRED.value,
    }

    while time.monotonic() < deadline:
        response = await client.get(f"/api/v1/runs/{run_id}")
        response.raise_for_status()
        detail: dict[str, object] = response.json()

        if detail["status"] in stable:
            return detail

        await asyncio.sleep(0.5)

    raise TimeoutError(f"The run did not stabilise within {timeout_seconds}s.")


async def _collect_stream(client: httpx.AsyncClient, run_id: UUID) -> list[str]:
    lines: list[str] = []

    async with client.stream(
        "GET",
        f"/api/v1/runs/{run_id}/events/stream",
        timeout=60.0,
    ) as response:
        async for line in response.aiter_lines():
            lines.append(line)

    return lines


async def execute(  # noqa: PLR0915 - a linear script reads better in one place
    *,
    use_mock: bool,
    keep: bool,
    timeout_seconds: float,
) -> Report:
    report = Report()
    root = Path(tempfile.mkdtemp(prefix="code-conductor-proof-"))
    started = time.monotonic()

    try:
        repository = make_fixture_repository(root)
        report.record("Fixture repository", True)

        before = run_fixture_tests(repository)
        report.record(
            "Initial failing test",
            before.returncode != 0,
            "the fixture test was supposed to fail",
        )

        state = build_app_state(
            database_path=root / "proof.db",
            artifacts_root=root / "artifacts",
            use_mock=use_mock,
        )
        app = create_app(state)

        transport = httpx.ASGITransport(app=app)
        base_url = "http://proof.invalid"

        async with httpx.AsyncClient(
            transport=transport,
            base_url=base_url,
            timeout=60.0,
        ) as client:
            # Starting the app runs the same lifespan the real server uses.
            async with app.router.lifespan_context(app):
                health = await client.get("/health")
                report.record("API health", health.status_code == 200)

                ready = await client.get("/ready")
                readiness = ready.json()
                report.record(
                    "Database migration",
                    ready.status_code == 200 and readiness["database"] is True,
                )

                by_provider = {
                    entry["provider"]: entry for entry in readiness["providers"]
                }

                for name in (ProviderName.CODEX, ProviderName.CURSOR):
                    entry = by_provider.get(name.value, {})
                    usable = bool(entry.get("installed")) and bool(
                        entry.get("authenticated")
                    )
                    report.record(
                        f"{name.value.capitalize()} provider",
                        usable,
                        "not installed or not signed in",
                    )
                    report.fact(f"{name.value} version", entry.get("version"))

                created = await client.post(
                    "/api/v1/runs",
                    json={
                        "user_request": USER_REQUEST,
                        "repository_path": str(repository),
                        "max_attempts": 2,
                    },
                )
                created.raise_for_status()
                run_id = UUID(created.json()["run_id"])
                report.fact("run id", run_id)

                # Walk every gate a human owns.
                for gate in GATES:
                    detail = await _wait_for_stable(
                        client,
                        run_id,
                        timeout_seconds=timeout_seconds,
                    )

                    if detail["status"] != WorkflowStatus.WAITING_APPROVAL.value:
                        report.record(
                            f"Gate {gate.value}",
                            False,
                            f"run is {detail['status']}: {detail.get('last_error')}",
                        )
                        break

                    pending = detail["pending_approval"]
                    assert isinstance(pending, dict)

                    if pending["approval_type"] != gate.value:
                        report.record(
                            f"Gate {gate.value}",
                            False,
                            f"found {pending['approval_type']}",
                        )
                        break

                    if gate is ApprovalType.COMMIT:
                        # Before authorizing, prove the commit really is blocked.
                        blocked = await _commit_is_blocked(client, run_id, state)
                        report.record("Commit blocked before approval", blocked)

                        after = await _run_worktree_tests(client, run_id)
                        report.record(
                            "Tests after implementation",
                            after is not None and after.returncode == 0,
                            MOCK_CANNOT_EDIT
                            if use_mock
                            else "the worktree suite did not pass",
                            skipped=use_mock,
                        )

                    approve = await client.post(
                        f"/api/v1/approvals/{pending['approval_id']}/approve",
                        json={"decided_by": "proof-of-life"},
                    )
                    approve.raise_for_status()

                final = await _wait_for_stable(
                    client,
                    run_id,
                    timeout_seconds=timeout_seconds,
                )
                report.record(
                    "Run completed",
                    final["status"] == WorkflowStatus.COMPLETED.value,
                    MOCK_CANNOT_EDIT
                    if use_mock
                    else f"status is {final['status']}: {final.get('last_error')}",
                    skipped=use_mock,
                )

                await _record_run_facts(
                    client, run_id, report, final, use_mock=use_mock
                )
                await _record_worktree_checks(client, run_id, report, repository)
                await _record_stream_checks(client, run_id, report)
                await _record_artifact_checks(client, run_id, report)
                await _record_usage_checks(client, run_id, report)
                await _record_push_block(state, run_id, report)

            await state.close()

        # A brand new application object over the same database file.
        restarted = build_app_state(
            database_path=root / "proof.db",
            artifacts_root=root / "artifacts",
            use_mock=use_mock,
        )
        restarted_app = create_app(restarted)

        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=restarted_app),
            base_url=base_url,
            timeout=30.0,
        ) as client:
            async with restarted_app.router.lifespan_context(restarted_app):
                response = await client.get(f"/api/v1/runs/{run_id}")
                restored = response.json()
                events = (await client.get(f"/api/v1/runs/{run_id}/events")).json()

                # Persistence is about the run surviving, not about which
                # terminal state it reached.
                report.record(
                    "Persistence after restart",
                    response.status_code == 200
                    and restored["status"] in TERMINAL_STATUSES
                    and bool(events),
                )

            await restarted.close()

        report.record("Secret scan", _no_secrets(root / "artifacts"))
        report.fact("duration", f"{time.monotonic() - started:.1f}s")

        return report
    finally:
        if keep:
            report.fact("workspace kept at", root)
        else:
            _cleanup(root)


async def _commit_is_blocked(
    client: httpx.AsyncClient,
    run_id: UUID,
    state: AppState,
) -> bool:
    """Attempt the commit with no approval and require it to be refused."""
    detail = (await client.get(f"/api/v1/runs/{run_id}")).json()
    repository = detail.get("repository_path")
    worktree = detail.get("worktree_path")
    branch = detail.get("task_branch")

    if not repository or not worktree or not branch:
        return False

    manager = WorktreeManager(Path(repository))
    handle = WorktreeHandle(
        repository=Path(repository),
        path=Path(worktree),
        branch=branch,
        base_branch=detail.get("base_branch") or "main",
    )

    try:
        await manager.commit(
            handle,
            message="fix: unauthorized commit attempt",
            workflow_id=run_id,
            approval=None,
        )
    except ApprovalRequiredError:
        return True

    return False


async def _run_worktree_tests(
    client: httpx.AsyncClient,
    run_id: UUID,
) -> subprocess.CompletedProcess[str] | None:
    detail = (await client.get(f"/api/v1/runs/{run_id}")).json()
    worktree = detail.get("worktree_path")

    if not worktree:
        return None

    return run_fixture_tests(Path(worktree))


async def _record_run_facts(
    client: httpx.AsyncClient,
    run_id: UUID,
    report: Report,
    detail: dict[str, object],
    *,
    use_mock: bool = False,
) -> None:
    body = (await client.get(f"/api/v1/runs/{run_id}/state")).json()
    steps = {step["stage"]: step for step in body["steps"] if step["provider"]}

    implementer = steps.get(WorkflowStage.IMPLEMENTATION.value, {})
    reviewer = steps.get(WorkflowStage.REVIEW.value, {})

    report.fact("implementer provider", implementer.get("provider"))
    report.fact("implementer model", implementer.get("model"))
    report.fact("reviewer provider", reviewer.get("provider"))
    report.fact("reviewer model", reviewer.get("model"))
    report.fact("commit sha", detail.get("commit_sha"))
    report.fact("task branch", detail.get("task_branch"))

    report.record(
        "Independent review",
        bool(implementer.get("provider"))
        and bool(reviewer.get("provider"))
        and implementer.get("provider") != reviewer.get("provider"),
        "the reviewer ran on the implementer's provider",
    )
    report.record("Implementation", bool(detail.get("implementation_report")))
    report.record(
        "Commit after approval",
        bool(detail.get("commit_sha")),
        MOCK_CANNOT_EDIT if use_mock else "no commit was created",
        skipped=use_mock,
    )


async def _record_worktree_checks(
    client: httpx.AsyncClient,
    run_id: UUID,
    report: Report,
    repository: Path,
) -> None:
    detail = (await client.get(f"/api/v1/runs/{run_id}")).json()
    worktree = detail.get("worktree_path")

    report.record(
        "Worktree isolation",
        bool(worktree) and Path(worktree).is_dir() and Path(worktree) != repository,
    )

    status = git(repository, "status", "--porcelain")
    branch = git(repository, "rev-parse", "--abbrev-ref", "HEAD")
    source = (repository / "calculator.py").read_text(encoding="utf-8")

    report.record(
        "Main checkout untouched",
        status == "" and branch == "main" and "a - b" in source,
        f"status={status!r} branch={branch!r}",
    )


async def _record_stream_checks(
    client: httpx.AsyncClient,
    run_id: UUID,
    report: Report,
) -> None:
    lines = await _collect_stream(client, run_id)
    ids = [int(line.removeprefix("id: ")) for line in lines if line.startswith("id: ")]
    payloads = [
        json.loads(line.removeprefix("data: "))
        for line in lines
        if line.startswith("data: ")
    ]

    report.record(
        "SSE events",
        bool(ids) and ids == sorted(ids) and len(payloads) == len(ids),
    )
    report.fact("events streamed", len(ids))


async def _record_artifact_checks(
    client: httpx.AsyncClient,
    run_id: UUID,
    report: Report,
) -> None:
    artifacts = (await client.get(f"/api/v1/runs/{run_id}/artifacts")).json()

    report.record(
        "Artifacts",
        bool(artifacts)
        and all(entry["sha256"] and entry["size_bytes"] > 0 for entry in artifacts),
    )
    report.fact("artifacts", len(artifacts))


async def _record_usage_checks(
    client: httpx.AsyncClient,
    run_id: UUID,
    report: Report,
) -> None:
    usage = (await client.get(f"/api/v1/runs/{run_id}/usage")).json()

    report.fact("provider calls", usage["provider_calls"])
    report.fact("premium calls", usage["premium_calls"])
    report.fact("failed calls", usage["failures"])
    report.fact("input tokens", usage["total_input_tokens"])
    report.fact("output tokens", usage["total_output_tokens"])
    report.record(
        "Budget respected",
        usage["provider_calls"] <= usage["maximum_provider_calls"]
        and usage["premium_calls"] <= usage["maximum_premium_calls"],
    )


async def _record_push_block(state: AppState, run_id: UUID, report: Report) -> None:
    """A commit approval must never authorize a push."""
    async with state.database.unit_of_work() as uow:
        context = await uow.repositories.workflows.git_context(run_id)
        commit_approval = await uow.repositories.approvals.approved_record(
            run_id,
            ApprovalType.COMMIT,
        )

    if not context["repository_path"] or not context["worktree_path"]:
        report.record("Push blocked", False, "no worktree to push from")
        return

    manager = WorktreeManager(Path(context["repository_path"]))
    handle = WorktreeHandle(
        repository=Path(context["repository_path"]),
        path=Path(context["worktree_path"]),
        branch=context["task_branch"] or "unknown",
        base_branch=context["base_branch"] or "main",
    )

    blocked_without = False
    blocked_with_commit_approval = False

    try:
        await manager.push(handle, workflow_id=run_id, approval=None)
    except ApprovalRequiredError:
        blocked_without = True

    try:
        await manager.push(handle, workflow_id=run_id, approval=commit_approval)
    except ApprovalRequiredError:
        blocked_with_commit_approval = True

    report.record(
        "Push blocked",
        blocked_without and blocked_with_commit_approval,
        "a push was not refused",
    )


def _no_secrets(artifacts_root: Path) -> bool:
    """Scan stored artifacts for anything that looks like a credential."""
    markers = (
        "sk-ant-",
        "ANTHROPIC_API_KEY=",
        "OPENAI_API_KEY=",
        "CURSOR_API_KEY=",
        "Bearer ey",
    )

    if not artifacts_root.is_dir():
        return True

    for path in artifacts_root.rglob("*"):
        if not path.is_file():
            continue

        content = path.read_text(encoding="utf-8", errors="replace")

        if any(marker in content for marker in markers):
            return False

    return True


def _cleanup(root: Path) -> None:
    """Remove the temporary workspace, retiring worktrees first."""
    repository = root / "calculator-project"

    if repository.is_dir():
        subprocess.run(
            ["git", "worktree", "prune"],
            cwd=repository,
            capture_output=True,
            check=False,
        )

    shutil.rmtree(root, ignore_errors=True)


def main(*, use_mock: bool = False, keep: bool = False, timeout: float = 1800.0) -> int:
    report = asyncio.run(execute(use_mock=use_mock, keep=keep, timeout_seconds=timeout))
    print(report.render())

    return 0 if report.passed else 1
