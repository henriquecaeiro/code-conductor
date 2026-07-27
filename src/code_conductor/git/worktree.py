import re
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from code_conductor.domain.approvals import ApprovalRecord
from code_conductor.domain.enums import ApprovalDecision, ApprovalType
from code_conductor.git.commands import GitCommandError, run_git

BRANCH_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,120}$")


class WorktreeError(RuntimeError):
    """Raised when an isolated worktree cannot be created or used safely."""


class WorktreeDirtyError(WorktreeError):
    """Raised when the repository has changes that must not be disturbed."""


class ApprovalRequiredError(RuntimeError):
    """Raised when a gated Git operation has no matching human approval."""


@dataclass(frozen=True)
class WorktreeHandle:
    """An isolated checkout an Implementer may write to."""

    repository: Path
    path: Path
    branch: str
    base_branch: str

    def contains(self, candidate: Path) -> bool:
        """Report whether a path lives inside this worktree."""
        try:
            candidate.resolve().relative_to(self.path.resolve())
        except ValueError:
            return False

        return True


def _validate_branch(name: str) -> str:
    if not BRANCH_NAME.match(name):
        raise WorktreeError(f"Invalid branch name: {name!r}.")

    if ".." in name or name.endswith(("/", ".lock")):
        raise WorktreeError(f"Invalid branch name: {name!r}.")

    return name


class WorktreeManager:
    """Creates and retires the isolated checkouts the Implementer works in.

    Every write an agent performs is confined to a worktree, so the main
    checkout and its branch are never touched. Commit and push are gated on an
    explicit human approval and are performed here, never by an agent.
    """

    def __init__(self, repository: Path) -> None:
        self._repository = repository.resolve()

    @property
    def repository(self) -> Path:
        return self._repository

    async def current_branch(self) -> str:
        """Return the branch the repository currently has checked out."""
        result = await run_git(self._repository, ("rev-parse", "--abbrev-ref", "HEAD"))

        return result.stdout.strip()

    async def is_clean(self) -> bool:
        """Report whether the repository has no uncommitted changes."""
        result = await run_git(self._repository, ("status", "--porcelain"))

        return not result.stdout.strip()

    async def ensure_clean(self) -> None:
        """Refuse to continue while uncommitted changes could be disturbed."""
        if not await self.is_clean():
            raise WorktreeDirtyError(
                "The repository has uncommitted changes. Commit or set them "
                "aside before starting an isolated implementation."
            )

    async def branch_exists(self, branch: str) -> bool:
        result = await run_git(
            self._repository,
            ("rev-parse", "--verify", "--quiet", f"refs/heads/{branch}"),
            check=False,
        )

        return result.exit_code == 0

    async def list_worktrees(self) -> tuple[Path, ...]:
        result = await run_git(self._repository, ("worktree", "list", "--porcelain"))
        paths: list[Path] = []

        for line in result.stdout.splitlines():
            if line.startswith("worktree "):
                paths.append(Path(line.removeprefix("worktree ").strip()))

        return tuple(paths)

    async def create(
        self,
        *,
        branch: str,
        path: Path,
        base_branch: str | None = None,
    ) -> WorktreeHandle:
        """Create a task branch and an isolated worktree for it."""
        _validate_branch(branch)
        base = _validate_branch(base_branch or await self.current_branch())
        target = path.resolve()

        if await self.branch_exists(branch):
            raise WorktreeError(f"Branch {branch!r} already exists.")

        if target in await self.list_worktrees():
            raise WorktreeError(f"A worktree is already registered at {target}.")

        if target.exists() and any(target.iterdir()):
            raise WorktreeError(f"Directory {target} exists and is not empty.")

        target.parent.mkdir(parents=True, exist_ok=True)

        try:
            await run_git(
                self._repository,
                ("worktree", "add", "-b", branch, str(target), base),
            )
        except GitCommandError as error:
            raise WorktreeError(f"Could not create the worktree: {error}") from error

        return WorktreeHandle(
            repository=self._repository,
            path=target,
            branch=branch,
            base_branch=base,
        )

    async def diff(self, handle: WorktreeHandle, *, staged: bool = False) -> str:
        """Return the change an Implementer produced inside its worktree."""
        arguments = ["diff", "--no-color"]

        if staged:
            arguments.append("--cached")

        result = await run_git(handle.path, tuple(arguments))

        return result.stdout

    async def status(self, handle: WorktreeHandle) -> str:
        result = await run_git(handle.path, ("status", "--porcelain"))

        return result.stdout

    async def has_changes(self, handle: WorktreeHandle) -> bool:
        return bool((await self.status(handle)).strip())

    async def commits_ahead(self, handle: WorktreeHandle) -> int:
        """Count commits the task branch has beyond its base.

        Used two ways: to detect a commit an agent made on its own — which no
        role is allowed to do — and to recognise a commit CodeConductor already
        created before a crash, so a resume does not try again.
        """
        result = await run_git(
            handle.path,
            ("rev-list", "--count", f"{handle.base_branch}..HEAD"),
            check=False,
        )

        if not result.succeeded:
            return 0

        try:
            return int(result.stdout.strip() or 0)
        except ValueError:
            return 0

    async def head_sha(self, handle: WorktreeHandle) -> str:
        result = await run_git(handle.path, ("rev-parse", "HEAD"))

        return result.stdout.strip()

    async def commit(
        self,
        handle: WorktreeHandle,
        *,
        message: str,
        workflow_id: UUID,
        approval: ApprovalRecord | None,
    ) -> str:
        """Create a commit inside the worktree, only with a matching approval."""
        self._ensure_approved(
            approval,
            workflow_id=workflow_id,
            approval_type=ApprovalType.COMMIT,
            action="commit",
        )

        if not await self.has_changes(handle):
            raise WorktreeError("There is nothing to commit in this worktree.")

        if not message.strip():
            raise WorktreeError("A commit needs a message.")

        await run_git(handle.path, ("add", "--all"))
        await run_git(handle.path, ("commit", "-m", message))

        result = await run_git(handle.path, ("rev-parse", "HEAD"))

        return result.stdout.strip()

    async def push(
        self,
        handle: WorktreeHandle,
        *,
        remote: str = "origin",
        workflow_id: UUID,
        approval: ApprovalRecord | None,
    ) -> None:
        """Push the task branch, only with an approval separate from the commit."""
        self._ensure_approved(
            approval,
            workflow_id=workflow_id,
            approval_type=ApprovalType.PUSH,
            action="push",
        )

        await run_git(
            handle.path,
            ("push", "--set-upstream", remote, handle.branch),
            allow_destructive=True,
        )

    async def remove(self, handle: WorktreeHandle, *, force: bool = False) -> None:
        """Retire a worktree, refusing to discard unreviewed work by default."""
        if not force and await self.has_changes(handle):
            raise WorktreeError(
                "The worktree still has uncommitted changes. Review them before "
                "removing it, or pass force=True to discard them deliberately."
            )

        arguments = ["worktree", "remove"]

        if force:
            arguments.append("--force")

        arguments.append(str(handle.path))

        await run_git(self._repository, tuple(arguments), allow_destructive=True)

    def _ensure_approved(
        self,
        approval: ApprovalRecord | None,
        *,
        workflow_id: UUID,
        approval_type: ApprovalType,
        action: str,
    ) -> None:
        # Silence is never approval: a missing record blocks the operation.
        if approval is None:
            raise ApprovalRequiredError(
                f"A human {approval_type.value} approval is required before "
                f"CodeConductor may {action}."
            )

        if approval.workflow_id != workflow_id:
            raise ApprovalRequiredError(
                f"The {approval_type.value} approval belongs to another workflow."
            )

        if approval.approval_type is not approval_type:
            raise ApprovalRequiredError(
                f"Approval {approval.approval_id} authorizes "
                f"{approval.approval_type.value}, not {approval_type.value}."
            )

        if approval.decision is not ApprovalDecision.APPROVED:
            raise ApprovalRequiredError(
                f"The {approval_type.value} approval was rejected."
            )
