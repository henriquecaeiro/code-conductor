from collections.abc import Sequence
from pathlib import Path

from code_conductor.providers.process import ProcessResult, build_argv, run_process

GIT_COMMAND = "git"

# Verbs that can destroy uncommitted work or rewrite history. CodeConductor
# runs them only through vetted operations, never on behalf of an agent.
DESTRUCTIVE_SUBCOMMANDS = frozenset(
    {
        "clean",
        "filter-branch",
        "gc",
        "prune",
        "push",
        "rebase",
        "reflog",
        "reset",
        "restore",
        "revert",
        "rm",
        "stash",
    }
)


# Global git options that take their value as a separate argument.
GLOBAL_OPTIONS_WITH_VALUE = frozenset(
    {
        "-c",
        "-C",
        "--config-env",
        "--exec-path",
        "--git-dir",
        "--namespace",
        "--work-tree",
    }
)


class GitCommandError(RuntimeError):
    """Raised when a git command fails or is refused."""


class DestructiveGitCommandError(GitCommandError):
    """Raised when a git command would destroy work or rewrite history."""


def ensure_not_destructive(arguments: Sequence[str]) -> None:
    """Refuse a git command that could destroy work or rewrite history."""
    index = 0

    while index < len(arguments):
        argument = arguments[index]

        # These global options consume the next token, which would otherwise
        # look like the subcommand and hide what really runs.
        if argument in GLOBAL_OPTIONS_WITH_VALUE:
            index += 2
            continue

        if argument.startswith("-"):
            index += 1
            continue

        if argument in DESTRUCTIVE_SUBCOMMANDS:
            raise DestructiveGitCommandError(
                f"Refusing to run destructive git command {argument!r}."
            )

        return


async def run_git(
    repository: Path,
    arguments: Sequence[str],
    *,
    timeout_seconds: float = 120,
    check: bool = True,
    allow_destructive: bool = False,
) -> ProcessResult:
    """Run a git command inside a repository."""
    if not allow_destructive:
        ensure_not_destructive(arguments)

    result = await run_process(
        build_argv(GIT_COMMAND, list(arguments)),
        cwd=repository,
        timeout_seconds=timeout_seconds,
    )

    if check and not result.succeeded:
        detail = (result.stderr or result.stdout).strip()
        raise GitCommandError(
            f"git {' '.join(arguments)} failed with exit code "
            f"{result.exit_code}: {detail}"
        )

    return result
