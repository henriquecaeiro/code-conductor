import os
import stat
import sys
from pathlib import Path

from code_conductor.config.schema import ProviderSettings
from code_conductor.domain.enums import ProviderName

FAKE_CLI_TEMPLATE = """\
import sys

STDOUT = {stdout!r}
STDERR = {stderr!r}
EXIT_CODE = {exit_code!r}

if STDOUT:
    sys.stdout.write(STDOUT)
if STDERR:
    sys.stderr.write(STDERR)

sys.exit(EXIT_CODE)
"""


def fake_cli(
    directory: Path,
    *,
    name: str = "fake-cli",
    stdout: str = "",
    stderr: str = "",
    exit_code: int = 0,
) -> str:
    """Create an executable stand-in CLI that replays a fixed response.

    Offline tests must never reach Cursor, Claude Code or Codex, so provider
    behaviour is exercised against a real subprocess that replays captured
    output instead of the vendor CLI.
    """
    script = directory / f"{name}.py"
    script.write_text(
        FAKE_CLI_TEMPLATE.format(stdout=stdout, stderr=stderr, exit_code=exit_code),
        encoding="utf-8",
    )

    if os.name == "nt":
        launcher = directory / f"{name}.cmd"
        launcher.write_text(
            f'@echo off\r\n"{sys.executable}" "{script}" %*\r\n',
            encoding="utf-8",
        )
    else:
        launcher = directory / name
        launcher.write_text(
            f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n',
            encoding="utf-8",
        )
        launcher.chmod(launcher.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP)

    return str(launcher)


def provider_settings(
    name: ProviderName,
    *,
    command: str,
    allowed_models: tuple[str, ...] = (),
    default_model: str | None = None,
    timeout_seconds: int = 60,
) -> ProviderSettings:
    """Build provider settings pointing at a stand-in CLI."""
    return ProviderSettings(
        name=name,
        enabled=True,
        command=command,
        timeout_seconds=timeout_seconds,
        allowed_models=allowed_models,
        default_model=default_model,
    )
