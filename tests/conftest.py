import os
import stat
import sys
from pathlib import Path

from code_conductor.config.schema import ProviderSettings
from code_conductor.domain.agents import AgentRequest, AgentResponse
from code_conductor.domain.enums import AgentRole, ProviderName, ReasoningEffort
from code_conductor.domain.providers import ProviderHealth
from code_conductor.providers.mock import MockAgentProvider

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


SEQUENCE_CLI_TEMPLATE = """\
import pathlib
import sys

RESPONSES = {responses!r}
COUNTER = pathlib.Path({counter!r})

index = int(COUNTER.read_text()) if COUNTER.exists() else 0
COUNTER.write_text(str(index + 1))

sys.stdout.write(RESPONSES[min(index, len(RESPONSES) - 1)])
sys.exit(0)
"""


def fake_cli_sequence(
    directory: Path,
    responses: list[str],
    *,
    name: str = "fake-sequence-cli",
) -> str:
    """Create a stand-in CLI that replays a different response per call.

    A whole workflow can then run against one provider while each step
    receives the payload its own contract expects.
    """
    if not responses:
        raise ValueError("responses must contain at least one entry.")

    counter = directory / f"{name}.count"
    script = directory / f"{name}.py"
    script.write_text(
        SEQUENCE_CLI_TEMPLATE.format(responses=responses, counter=str(counter)),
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


class ScriptedProvider(MockAgentProvider):
    """A mock provider wearing another provider's identity.

    Routing and review independence are decided by provider *name*, so offline
    tests need a deterministic provider that can claim to be Codex or Cursor
    without ever launching a CLI.
    """

    def __init__(
        self,
        name: ProviderName,
        *,
        models: tuple[str, ...] = ("scripted-model",),
        scenario: str = "success",
        usable: bool = True,
    ) -> None:
        super().__init__(scenario=scenario)
        self._identity = name
        self._models = models
        self._usable = usable
        self.calls: list[tuple[AgentRole, int]] = []

    @property
    def name(self) -> ProviderName:
        return self._identity

    async def health_check(self) -> ProviderHealth:
        return ProviderHealth(
            provider=self._identity,
            installed=True,
            authenticated=self._usable,
            version="scripted",
            available_models=self._models if self._usable else (),
        )

    async def execute(self, request: AgentRequest) -> AgentResponse:
        self.calls.append((request.role, request.attempt))

        return await super().execute(request)


def provider_settings(
    name: ProviderName,
    *,
    command: str,
    allowed_models: tuple[str, ...] = (),
    default_model: str | None = None,
    timeout_seconds: int = 60,
    reasoning_effort: str | None = None,
) -> ProviderSettings:
    """Build provider settings pointing at a stand-in CLI."""
    return ProviderSettings(
        name=name,
        enabled=True,
        command=command,
        timeout_seconds=timeout_seconds,
        allowed_models=allowed_models,
        default_model=default_model,
        reasoning_effort=(
            ReasoningEffort(reasoning_effort) if reasoning_effort else None
        ),
    )
