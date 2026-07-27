"""Opt-in end-to-end run of the real pipeline against real provider CLIs.

Excluded from the default suite because it spends subscription quota and
takes minutes. Run it explicitly:

    pytest -m e2e_real -s

The fixture repository contains a genuine bug and a test that fails because
of it. The run proves that:

* the failing test really fails before any agent runs;
* the Implementer works only inside an isolated worktree;
* the test really passes afterwards;
* the Reviewer runs on a different provider than the Implementer;
* a commit is refused until a human approves it, and then succeeds;
* a push stays refused because it needs its own approval.
"""

import asyncio
import subprocess
import sys
from pathlib import Path
from uuid import UUID, uuid4

import pytest

from code_conductor.config import load_config
from code_conductor.domain.agents import AgentRequest, AgentResponse
from code_conductor.domain.approvals import ApprovalRecord
from code_conductor.domain.enums import (
    AgentRole,
    ApprovalDecision,
    ApprovalType,
    ModelTier,
    ProviderName,
    WorkflowStage,
)
from code_conductor.domain.providers import ProviderHealth
from code_conductor.git import ApprovalRequiredError, WorktreeManager
from code_conductor.providers import create_agent_provider
from code_conductor.providers.base import AgentProvider
from code_conductor.routing import BudgetLedger

pytestmark = pytest.mark.e2e_real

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


def git(repository: Path, *arguments: str) -> None:
    subprocess.run(
        ["git", *arguments],
        cwd=repository,
        check=True,
        capture_output=True,
    )


def run_pytest(directory: Path) -> subprocess.CompletedProcess[str]:
    """Run the fixture test suite and report its outcome."""
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "test_calculator.py"],
        cwd=directory,
        capture_output=True,
        text=True,
        check=False,
    )


def usable_providers() -> dict[ProviderName, AgentProvider]:
    """Return every provider that is installed and authenticated right now."""
    config = load_config()
    available: dict[ProviderName, AgentProvider] = {}

    for name in (ProviderName.CODEX, ProviderName.CLAUDE, ProviderName.CURSOR):
        provider = create_agent_provider(name, config=config)
        health: ProviderHealth = asyncio.run(provider.health_check())

        if health.usable and health.available_models:
            available[name] = provider

    return available


def run_agent(
    provider: AgentProvider,
    *,
    role: AgentRole,
    stage: WorkflowStage,
    instruction: str,
    output_model: str,
    directory: Path,
    model: str | None = None,
    workflow_id: UUID,
    ledger: BudgetLedger,
) -> AgentResponse:
    metadata: dict[str, object] = {"working_directory": str(directory)}

    if model is not None:
        metadata["model"] = model

    ledger.ensure_can_call(tier=ModelTier.BALANCED)
    request = AgentRequest(
        workflow_id=workflow_id,
        role=role,
        stage=stage,
        instruction=instruction,
        expected_output_model=output_model,
        timeout_seconds=900,
        metadata=metadata,  # type: ignore[arg-type]
    )

    response = asyncio.run(provider.execute(request))
    ledger.record_call(
        provider=provider.name,
        model=str(response.metadata.get("model") or ""),
        tier=ModelTier.BALANCED,
        succeeded=response.success,
    )

    print(
        f"\n[{role.value}] provider={provider.name.value} "
        f"model={response.metadata.get('model')} success={response.success} "
        f"duration_ms={response.duration_ms} "
        f"session={response.metadata.get('session_id')}"
    )

    if not response.success:
        print(f"    error: {response.error_code} — {response.error_message}")

    return response


@pytest.fixture
def fixture_repository(tmp_path: Path) -> Path:
    repository = tmp_path / "calculator-project"
    repository.mkdir()

    (repository / "calculator.py").write_text(BROKEN_SOURCE, encoding="utf-8")
    (repository / "test_calculator.py").write_text(TEST_SOURCE, encoding="utf-8")
    # Running the suite creates caches; without this the repository would look
    # dirty and the run would refuse to start.
    (repository / ".gitignore").write_text(
        "__pycache__/\n.pytest_cache/\n*.pyc\n",
        encoding="utf-8",
    )

    git(repository, "init", "--initial-branch=main")
    git(repository, "config", "user.email", "tests@example.invalid")
    git(repository, "config", "user.name", "CodeConductor E2E")
    git(repository, "config", "commit.gpgsign", "false")
    git(repository, "add", "--all")
    git(repository, "commit", "-m", "initial commit with a failing test")

    return repository


def test_the_full_pipeline_fixes_a_real_bug(
    fixture_repository: Path,
    tmp_path: Path,
) -> None:
    providers = usable_providers()

    if len(providers) < 2:
        pytest.skip(
            "SKIPPED_NOT_AUTHENTICATED: the end-to-end run needs two usable "
            f"providers so review is independent; found {len(providers)}: "
            f"{sorted(name.value for name in providers)}."
        )

    workflow_id = uuid4()
    config = load_config()
    ledger = BudgetLedger(config.budgets.per_run)
    manager = WorktreeManager(fixture_repository)

    # ---------------------------------------------------------------
    # 1. The bug is real: the test fails before any agent runs.
    # ---------------------------------------------------------------
    before = run_pytest(fixture_repository)
    print(f"\n=== BEFORE: pytest exit={before.returncode} ===\n{before.stdout[-600:]}")
    assert before.returncode != 0, "The fixture test was supposed to fail."

    # ---------------------------------------------------------------
    # 2. Pick distinct providers for implementation and review.
    # ---------------------------------------------------------------
    implementer_name = (
        ProviderName.CODEX if ProviderName.CODEX in providers else next(iter(providers))
    )
    reviewer_name = next(name for name in providers if name is not implementer_name)

    assert implementer_name is not reviewer_name
    print(
        f"\n=== ROUTING: implementer={implementer_name.value} "
        f"reviewer={reviewer_name.value} ==="
    )

    implementer = providers[implementer_name]
    reviewer = providers[reviewer_name]
    product_owner = providers[implementer_name]

    # ---------------------------------------------------------------
    # 3. Product Owner turns the report into a specification.
    # ---------------------------------------------------------------
    specification = run_agent(
        product_owner,
        role=AgentRole.PRODUCT_OWNER,
        stage=WorkflowStage.PRODUCT_OWNER,
        instruction=(
            "The test in test_calculator.py fails because add() in calculator.py "
            "subtracts instead of adding. Produce the specification for fixing "
            "calculator.py without changing the test. Keep every field to one "
            "short sentence."
        ),
        output_model="TaskSpecification",
        directory=fixture_repository,
        workflow_id=workflow_id,
        ledger=ledger,
    )
    assert specification.success, specification.error_message

    # ---------------------------------------------------------------
    # 4. The Implementer works only inside an isolated worktree.
    # ---------------------------------------------------------------
    asyncio.run(manager.ensure_clean())
    handle = asyncio.run(
        manager.create(
            branch="fix/add-returns-the-sum",
            path=tmp_path / "worktrees" / "fix-add",
        )
    )
    print(f"\n=== WORKTREE: {handle.path} on {handle.branch} from {handle.base_branch}")

    implementation = run_agent(
        implementer,
        role=AgentRole.IMPLEMENTER,
        stage=WorkflowStage.IMPLEMENTATION,
        instruction=(
            "Edit calculator.py in this directory so add(a, b) returns a + b. "
            "Do not change test_calculator.py. Then report what you changed. "
            "Use command id CMD-001 and test id TST-001, and keep every field "
            "to one short sentence."
        ),
        output_model="ImplementationReport",
        directory=handle.path,
        workflow_id=workflow_id,
        ledger=ledger,
    )

    # ---------------------------------------------------------------
    # 5. CodeConductor verifies the result itself, not the model's claim.
    # ---------------------------------------------------------------
    after = run_pytest(handle.path)
    print(f"\n=== AFTER: pytest exit={after.returncode} ===\n{after.stdout[-600:]}")

    if after.returncode != 0:
        pytest.fail(
            "The implementation did not make the test pass. "
            f"Implementer response: {implementation.error_code} "
            f"{implementation.error_message}\n{after.stdout[-2000:]}"
        )

    diff = asyncio.run(manager.diff(handle))
    print(f"\n=== DIFF ===\n{diff}")

    assert "calculator.py" in diff
    assert "test_calculator.py" not in diff, "The test file must not be modified."

    # Nothing escaped the worktree: the main checkout is still broken and clean.
    assert asyncio.run(manager.is_clean()) is True
    assert "a - b" in (fixture_repository / "calculator.py").read_text(encoding="utf-8")

    # ---------------------------------------------------------------
    # 6. An independent provider reviews the diff.
    # ---------------------------------------------------------------
    review = run_agent(
        reviewer,
        role=AgentRole.REVIEWER,
        stage=WorkflowStage.REVIEW,
        instruction=(
            "Review this change against the acceptance criterion 'the test "
            "test_add_returns_the_sum passes and the test file is unchanged'.\n\n"
            f"Diff:\n{diff}\n\n"
            "The test suite passes. Use criterion id AC-001, reference the diff "
            "artifact id 'artifact-e2e-diff', set implementation_attempt to 1, "
            "and keep every field to one short sentence."
        ),
        output_model="ReviewReport",
        directory=handle.path,
        workflow_id=workflow_id,
        ledger=ledger,
    )
    assert review.metadata["provider"] != implementation.metadata["provider"], (
        "Review must not run on the provider that implemented."
    )

    # ---------------------------------------------------------------
    # 7. Commit is refused until a human approves it.
    # ---------------------------------------------------------------
    with pytest.raises(ApprovalRequiredError, match="approval is required"):
        asyncio.run(
            manager.commit(
                handle,
                message="fix: return the sum in add",
                workflow_id=workflow_id,
                approval=None,
            )
        )
    print("\n=== COMMIT BLOCKED without approval (as required) ===")

    commit_approval = ApprovalRecord(
        approval_id=uuid4(),
        workflow_id=workflow_id,
        approval_type=ApprovalType.COMMIT,
        decision=ApprovalDecision.APPROVED,
        decided_by="e2e-human",
    )
    commit_sha = asyncio.run(
        manager.commit(
            handle,
            message="fix: return the sum in add",
            workflow_id=workflow_id,
            approval=commit_approval,
        )
    )
    print(f"=== COMMIT CREATED after approval: {commit_sha} ===")

    assert len(commit_sha) == 40
    assert asyncio.run(manager.has_changes(handle)) is False

    # ---------------------------------------------------------------
    # 8. Push still needs its own, separate authorization.
    # ---------------------------------------------------------------
    with pytest.raises(ApprovalRequiredError, match="not push"):
        asyncio.run(
            manager.push(
                handle,
                workflow_id=workflow_id,
                approval=commit_approval,
            )
        )
    print("=== PUSH BLOCKED: the commit approval does not authorize a push ===")

    with pytest.raises(ApprovalRequiredError, match="approval is required"):
        asyncio.run(manager.push(handle, workflow_id=workflow_id, approval=None))

    # ---------------------------------------------------------------
    # 9. Consumption stayed inside the configured budget.
    # ---------------------------------------------------------------
    snapshot = ledger.snapshot()
    print(f"\n=== BUDGET: {snapshot.model_dump(mode='json')} ===")

    assert snapshot.provider_calls <= config.budgets.per_run.maximum_provider_calls
    assert snapshot.premium_calls == 0

    asyncio.run(manager.remove(handle, force=True))
