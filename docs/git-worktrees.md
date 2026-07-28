# Git worktrees

The Implementer is the only agent allowed to write, and it writes only inside a
dedicated Git worktree. The main checkout is never touched, so a run that goes
wrong cannot damage the branch you are sitting on.

## Flow

1. Verify the repository is clean, or stop.
2. Determine the base branch (the current branch unless told otherwise).
3. Create the task branch.
4. Create the worktree for it.
5. Let the Implementer work — only there.
6. Run the tests — there.
7. Produce the diff.
8. Hand the diff to the Reviewer.
9. Ask a human.
10. Commit only after approval.
11. Remove the worktree only when it is safe.

The Investigator and the Reviewer never modify anything; they read the repository
and the diff.

## Using it

```python
from pathlib import Path
from code_conductor.git import WorktreeManager

manager = WorktreeManager(Path("C:/DEV/my-project"))

await manager.ensure_clean()
handle = await manager.create(
    branch="fix/add-returns-the-sum",
    path=Path("C:/DEV/.worktrees/fix-add"),
)

diff = await manager.diff(handle)
```

`WorktreeHandle` carries the repository, the worktree path, the branch and the
base branch. `handle.contains(path)` answers whether a path is inside the
worktree, which is how "did anything escape?" is checked.

## What it refuses

| Situation | Result |
|---|---|
| Repository has uncommitted changes | `WorktreeDirtyError` |
| Branch already exists | `WorktreeError` |
| A worktree is already registered at the path | `WorktreeError` |
| Target directory exists and is not empty | `WorktreeError` |
| Invalid branch name (spaces, `..`, leading `-`, trailing `/`, `.lock`) | `WorktreeError` |
| Commit with no approval, a rejected one, or one from another workflow | `ApprovalRequiredError` |
| Push with only a commit approval | `ApprovalRequiredError` |
| Removing a worktree with uncommitted work | `WorktreeError` |

Removal only discards work when `force=True` is passed deliberately.

## Destructive commands

`ensure_not_destructive()` refuses `clean`, `filter-branch`, `gc`, `prune`,
`push`, `rebase`, `reflog`, `reset`, `restore`, `revert`, `rm` and `stash`.

It also looks past global options that consume their value, so a command like

```
git -c core.pager=cat reset --hard
```

is still recognised as `reset` and refused. Only vetted operations inside
`WorktreeManager` may pass `allow_destructive=True`, and only for the push that a
human already approved.

## Cleanup

```python
await manager.remove(handle)              # refuses to discard unreviewed work
await manager.remove(handle, force=True)  # deliberate discard
```

If a run is interrupted, the worktree stays on disk on purpose — the work is
still there. `git worktree list` shows it, and `manager.list_worktrees()`
returns the same information.
