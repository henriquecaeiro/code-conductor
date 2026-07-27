import asyncio
import os
import shutil
import subprocess
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from code_conductor.providers.redaction import sanitize_output

_WINDOWS_SHIM_SUFFIXES = frozenset({".cmd", ".bat"})


class ExecutableNotFoundError(FileNotFoundError):
    """Raised when a provider command cannot be resolved on the current PATH."""


@dataclass(frozen=True)
class ProcessResult:
    argv: tuple[str, ...]
    exit_code: int
    stdout: str
    stderr: str
    duration_ms: int
    timed_out: bool = False
    cancelled: bool = False

    @property
    def succeeded(self) -> bool:
        return self.exit_code == 0 and not self.timed_out and not self.cancelled


@dataclass
class CancellationToken:
    """Cooperative cancellation shared between a caller and a running process."""

    _event: asyncio.Event = field(default_factory=asyncio.Event)

    def cancel(self) -> None:
        self._event.set()

    @property
    def cancelled(self) -> bool:
        return self._event.is_set()

    async def wait(self) -> None:
        await self._event.wait()


def resolve_executable(command: str) -> str:
    """Resolve a command name to an absolute path using PATH and PATHEXT."""
    resolved = shutil.which(command)

    if resolved is None:
        raise ExecutableNotFoundError(
            f"Executable not found on PATH for command {command!r}."
        )

    return resolved


def build_argv(command: str, arguments: Sequence[str]) -> tuple[str, ...]:
    """Build an argument vector that can launch a command on this platform."""
    resolved = resolve_executable(command)
    suffix = Path(resolved).suffix.lower()

    if os.name == "nt" and suffix in _WINDOWS_SHIM_SUFFIXES:
        interpreter = os.environ.get("COMSPEC", "cmd.exe")
        return (interpreter, "/c", resolved, *arguments)

    return (resolved, *arguments)


def _terminate(process: asyncio.subprocess.Process) -> None:
    if process.returncode is not None:
        return

    if os.name == "nt":
        # Killing the shim alone would orphan the real CLI process.
        subprocess.run(
            ["taskkill", "/T", "/F", "/PID", str(process.pid)],
            capture_output=True,
            check=False,
        )
        return

    process.kill()


async def run_process(
    argv: Sequence[str],
    *,
    cwd: Path | None = None,
    timeout_seconds: float = 300,
    stdin_data: str | None = None,
    env: Mapping[str, str] | None = None,
    cancellation: CancellationToken | None = None,
    output_limit: int = 20_000,
) -> ProcessResult:
    """Run a command, capturing sanitized output under a timeout."""
    if timeout_seconds <= 0:
        raise ValueError("timeout_seconds must be greater than zero.")

    if not argv:
        raise ValueError("argv must contain at least the executable.")

    started_at = time.monotonic()

    process = await asyncio.create_subprocess_exec(
        *argv,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        cwd=str(cwd) if cwd is not None else None,
        env=dict(env) if env is not None else None,
    )

    payload = stdin_data.encode("utf-8") if stdin_data is not None else None
    communicate = asyncio.ensure_future(process.communicate(payload))
    waiters: list[asyncio.Future[Any]] = [communicate]

    cancel_waiter: asyncio.Task[None] | None = None
    if cancellation is not None:
        cancel_waiter = asyncio.ensure_future(cancellation.wait())
        waiters.append(cancel_waiter)

    timed_out = False
    cancelled = False

    try:
        done, _ = await asyncio.wait(
            waiters,
            timeout=timeout_seconds,
            return_when=asyncio.FIRST_COMPLETED,
        )

        if communicate not in done:
            timed_out = cancel_waiter is None or cancel_waiter not in done
            cancelled = not timed_out
            _terminate(process)
            await asyncio.wait([communicate], timeout=10)
    finally:
        if cancel_waiter is not None and not cancel_waiter.done():
            cancel_waiter.cancel()

    if communicate.done() and communicate.exception() is None:
        stdout_bytes, stderr_bytes = communicate.result()
    else:
        communicate.cancel()
        stdout_bytes, stderr_bytes = b"", b""

    duration_ms = int((time.monotonic() - started_at) * 1_000)

    return ProcessResult(
        argv=tuple(argv),
        exit_code=process.returncode if process.returncode is not None else -1,
        stdout=sanitize_output(
            stdout_bytes.decode("utf-8", errors="replace"),
            limit=output_limit,
        ),
        stderr=sanitize_output(
            stderr_bytes.decode("utf-8", errors="replace"),
            limit=output_limit,
        ),
        duration_ms=duration_ms,
        timed_out=timed_out,
        cancelled=cancelled,
    )
