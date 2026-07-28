import asyncio
import subprocess
from pathlib import Path
from uuid import UUID, uuid4

import pytest

from code_conductor.domain.approvals import ApprovalRecord
from code_conductor.domain.enums import ApprovalDecision, ApprovalType
from code_conductor.git import (
    ApprovalRequiredError,
    DestructiveGitCommandError,
    WorktreeDirtyError,
    WorktreeError,
    WorktreeHandle,
    WorktreeManager,
    ensure_not_destructive,
)

WORKFLOW_ID = uuid4()


def git(repository: Path, *arguments: str) -> None:
    subprocess.run(
        ["git", *arguments],
        cwd=repository,
        check=True,
        capture_output=True,
    )


def make_repository(tmp_path: Path) -> Path:
    repository = tmp_path / "repo"
    repository.mkdir()

    git(repository, "init", "--initial-branch=main")
    git(repository, "config", "user.email", "tests@example.invalid")
    git(repository, "config", "user.name", "CodeConductor Tests")
    git(repository, "config", "commit.gpgsign", "false")

    (repository / "calculator.py").write_text(
        "def add(a, b):\n    return a - b\n",
        encoding="utf-8",
    )
    git(repository, "add", "--all")
    git(repository, "commit", "-m", "initial commit")

    return repository


def approval(
    approval_type: ApprovalType,
    *,
    decision: ApprovalDecision = ApprovalDecision.APPROVED,
    workflow_id: UUID = WORKFLOW_ID,
) -> ApprovalRecord:
    return ApprovalRecord(
        approval_id=uuid4(),
        workflow_id=workflow_id,
        approval_type=approval_type,
        decision=decision,
    )


def make_worktree(tmp_path: Path) -> tuple[WorktreeManager, WorktreeHandle]:
    manager = WorktreeManager(make_repository(tmp_path))
    handle = asyncio.run(
        manager.create(branch="feat/task-001", path=tmp_path / "wt" / "task-001")
    )

    return manager, handle


def change_worktree(handle: WorktreeHandle) -> None:
    (handle.path / "calculator.py").write_text(
        "def add(a, b):\n    return a + b\n",
        encoding="utf-8",
    )


# ----------------------------------------------------------------------
# Creation and isolation
# ----------------------------------------------------------------------


def test_a_worktree_is_created_on_a_new_branch(tmp_path: Path) -> None:
    manager, handle = make_worktree(tmp_path)

    assert handle.path.is_dir()
    assert (handle.path / "calculator.py").is_file()
    assert handle.branch == "feat/task-001"
    assert handle.base_branch == "main"
    assert asyncio.run(manager.current_branch()) == "main"


def test_the_main_checkout_is_untouched_by_worktree_edits(tmp_path: Path) -> None:
    manager, handle = make_worktree(tmp_path)
    change_worktree(handle)

    main_file = manager.repository / "calculator.py"

    assert "a - b" in main_file.read_text(encoding="utf-8")
    assert asyncio.run(manager.is_clean()) is True
    assert asyncio.run(manager.has_changes(handle)) is True


def test_a_diff_is_produced_from_the_worktree(tmp_path: Path) -> None:
    manager, handle = make_worktree(tmp_path)
    change_worktree(handle)

    diff = asyncio.run(manager.diff(handle))

    assert "calculator.py" in diff
    assert "+    return a + b" in diff


def test_paths_outside_the_worktree_are_detected(tmp_path: Path) -> None:
    manager, handle = make_worktree(tmp_path)

    assert handle.contains(handle.path / "calculator.py") is True
    assert handle.contains(manager.repository / "calculator.py") is False


def test_a_duplicate_branch_is_refused(tmp_path: Path) -> None:
    manager, _ = make_worktree(tmp_path)

    with pytest.raises(WorktreeError, match="already exists"):
        asyncio.run(
            manager.create(branch="feat/task-001", path=tmp_path / "wt" / "other")
        )


def test_a_non_empty_directory_is_refused(tmp_path: Path) -> None:
    manager, _ = make_worktree(tmp_path)
    occupied = tmp_path / "occupied"
    occupied.mkdir()
    (occupied / "keep.txt").write_text("existing", encoding="utf-8")

    with pytest.raises(WorktreeError, match="not empty"):
        asyncio.run(manager.create(branch="feat/task-002", path=occupied))


@pytest.mark.parametrize(
    "branch",
    ["", "  ", "-leading-dash", "has space", "has..dots", "trailing/", "bad.lock"],
)
def test_an_invalid_branch_name_is_refused(tmp_path: Path, branch: str) -> None:
    manager = WorktreeManager(make_repository(tmp_path))

    with pytest.raises(WorktreeError, match="Invalid branch name"):
        asyncio.run(manager.create(branch=branch, path=tmp_path / "wt"))


def test_a_dirty_repository_blocks_the_workflow(tmp_path: Path) -> None:
    manager = WorktreeManager(make_repository(tmp_path))
    (manager.repository / "scratch.txt").write_text("wip", encoding="utf-8")

    assert asyncio.run(manager.is_clean()) is False

    with pytest.raises(WorktreeDirtyError, match="uncommitted changes"):
        asyncio.run(manager.ensure_clean())


# ----------------------------------------------------------------------
# Commit is gated on human approval
# ----------------------------------------------------------------------


def test_commit_is_blocked_without_an_approval(tmp_path: Path) -> None:
    manager, handle = make_worktree(tmp_path)
    change_worktree(handle)

    with pytest.raises(ApprovalRequiredError, match="approval is required"):
        asyncio.run(
            manager.commit(
                handle,
                message="fix: add correctly",
                workflow_id=WORKFLOW_ID,
                approval=None,
            )
        )

    # Nothing was committed.
    assert asyncio.run(manager.has_changes(handle)) is True


def test_commit_is_blocked_by_a_rejected_approval(tmp_path: Path) -> None:
    manager, handle = make_worktree(tmp_path)
    change_worktree(handle)

    with pytest.raises(ApprovalRequiredError, match="was rejected"):
        asyncio.run(
            manager.commit(
                handle,
                message="fix: add correctly",
                workflow_id=WORKFLOW_ID,
                approval=approval(
                    ApprovalType.COMMIT,
                    decision=ApprovalDecision.REJECTED,
                ),
            )
        )


def test_a_push_approval_does_not_authorize_a_commit(tmp_path: Path) -> None:
    manager, handle = make_worktree(tmp_path)
    change_worktree(handle)

    with pytest.raises(ApprovalRequiredError, match="not commit"):
        asyncio.run(
            manager.commit(
                handle,
                message="fix: add correctly",
                workflow_id=WORKFLOW_ID,
                approval=approval(ApprovalType.PUSH),
            )
        )


def test_an_approval_from_another_workflow_is_refused(tmp_path: Path) -> None:
    manager, handle = make_worktree(tmp_path)
    change_worktree(handle)

    with pytest.raises(ApprovalRequiredError, match="another workflow"):
        asyncio.run(
            manager.commit(
                handle,
                message="fix: add correctly",
                workflow_id=WORKFLOW_ID,
                approval=approval(ApprovalType.COMMIT, workflow_id=uuid4()),
            )
        )


def test_commit_succeeds_with_a_matching_approval(tmp_path: Path) -> None:
    manager, handle = make_worktree(tmp_path)
    change_worktree(handle)

    commit_sha = asyncio.run(
        manager.commit(
            handle,
            message="fix: add correctly",
            workflow_id=WORKFLOW_ID,
            approval=approval(ApprovalType.COMMIT),
        )
    )

    assert len(commit_sha) == 40
    assert asyncio.run(manager.has_changes(handle)) is False


def test_committing_nothing_is_refused(tmp_path: Path) -> None:
    manager, handle = make_worktree(tmp_path)

    with pytest.raises(WorktreeError, match="nothing to commit"):
        asyncio.run(
            manager.commit(
                handle,
                message="fix: nothing",
                workflow_id=WORKFLOW_ID,
                approval=approval(ApprovalType.COMMIT),
            )
        )


# ----------------------------------------------------------------------
# Push needs its own approval
# ----------------------------------------------------------------------


def test_push_is_blocked_without_an_approval(tmp_path: Path) -> None:
    manager, handle = make_worktree(tmp_path)
    change_worktree(handle)
    asyncio.run(
        manager.commit(
            handle,
            message="fix: add correctly",
            workflow_id=WORKFLOW_ID,
            approval=approval(ApprovalType.COMMIT),
        )
    )

    with pytest.raises(ApprovalRequiredError, match="approval is required"):
        asyncio.run(manager.push(handle, workflow_id=WORKFLOW_ID, approval=None))


def test_a_commit_approval_does_not_authorize_a_push(tmp_path: Path) -> None:
    manager, handle = make_worktree(tmp_path)
    change_worktree(handle)
    commit_approval = approval(ApprovalType.COMMIT)
    asyncio.run(
        manager.commit(
            handle,
            message="fix: add correctly",
            workflow_id=WORKFLOW_ID,
            approval=commit_approval,
        )
    )

    with pytest.raises(ApprovalRequiredError, match="not push"):
        asyncio.run(
            manager.push(
                handle,
                workflow_id=WORKFLOW_ID,
                approval=commit_approval,
            )
        )


# ----------------------------------------------------------------------
# Removal and destructive command protection
# ----------------------------------------------------------------------


def test_removal_refuses_to_discard_unreviewed_work(tmp_path: Path) -> None:
    manager, handle = make_worktree(tmp_path)
    change_worktree(handle)

    with pytest.raises(WorktreeError, match="uncommitted changes"):
        asyncio.run(manager.remove(handle))

    assert handle.path.is_dir()


def test_a_clean_worktree_is_removed(tmp_path: Path) -> None:
    manager, handle = make_worktree(tmp_path)

    asyncio.run(manager.remove(handle))

    assert handle.path not in asyncio.run(manager.list_worktrees())


@pytest.mark.parametrize(
    "subcommand",
    ["reset", "clean", "rebase", "push", "stash", "filter-branch"],
)
def test_destructive_git_commands_are_refused(subcommand: str) -> None:
    with pytest.raises(DestructiveGitCommandError, match="destructive"):
        ensure_not_destructive([subcommand, "--hard"])


@pytest.mark.parametrize(
    "arguments",
    [["status", "--porcelain"], ["diff"], ["add", "--all"], ["commit", "-m", "x"]],
)
def test_safe_git_commands_are_allowed(arguments: list[str]) -> None:
    ensure_not_destructive(arguments)


def test_leading_flags_do_not_hide_a_destructive_command() -> None:
    with pytest.raises(DestructiveGitCommandError):
        ensure_not_destructive(["-c", "core.pager=cat", "reset"])
