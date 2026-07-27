import json
from pathlib import Path
from typing import Any

from code_conductor.domain.agents import AgentRequest
from code_conductor.domain.providers import ProviderCapabilities, ProviderUsage
from code_conductor.providers.cli import CliAgentProvider, CliExecution, CliInvocation
from code_conductor.providers.permissions import PermissionProfile
from code_conductor.providers.process import ProcessResult

READ_ONLY_TOOLS = ("Read", "Glob", "Grep")
DIAGNOSTIC_TOOLS = ("Bash",)
WRITE_TOOLS = ("Edit", "Write")

# Commit and push are performed by CodeConductor after human approval, never by
# an agent, so they are denied for every role including the Implementer.
DENIED_TOOLS = (
    "Bash(git commit:*)",
    "Bash(git push:*)",
    "Bash(git reset:*)",
    "Bash(git checkout:*)",
    "Bash(git rebase:*)",
    "Bash(git clean:*)",
)

READ_ONLY_PERMISSION_MODE = "plan"
WRITE_PERMISSION_MODE = "acceptEdits"


def _as_int(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None

    return value if value >= 0 else None


def _as_float(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None

    return float(value) if value >= 0 else None


class ClaudeCodeCliProvider(CliAgentProvider):
    """Runs agents through the locally installed, subscription-authenticated
    Claude Code CLI.

    Authentication comes from the user's Claude session; ANTHROPIC_API_KEY is
    never required or read.
    """

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            supports_model_selection=True,
            supports_json_output=True,
            supports_stream_json_output=True,
            supports_resume=True,
            supports_output_schema=True,
            supports_read_only_mode=True,
            supports_working_directory=True,
            supports_cancellation=True,
        )

    def version_arguments(self) -> tuple[str, ...]:
        return ("--version",)

    def authentication_arguments(self) -> tuple[str, ...]:
        return ("auth", "status")

    def parse_authentication(self, result: ProcessResult) -> bool:
        payload = self._first_json_object(result.stdout)

        if payload is None:
            return False

        return payload.get("loggedIn") is True

    def tools_for(self, permissions: PermissionProfile) -> tuple[str, ...]:
        """Return the built-in tools an agent role is allowed to load."""
        tools = list(READ_ONLY_TOOLS)

        if permissions.allow_diagnostic_commands or permissions.allow_tests:
            tools += DIAGNOSTIC_TOOLS

        if permissions.allow_writes:
            tools += WRITE_TOOLS

        return tuple(tools)

    def build_invocation(
        self,
        request: AgentRequest,
        *,
        prompt: str,
        model: str | None,
        permissions: PermissionProfile,
        working_directory: Path | None,
        resume_session_id: str | None,
    ) -> CliInvocation:
        tools = self.tools_for(permissions)
        arguments: list[str] = [
            "--print",
            "--output-format",
            "json",
            "--permission-mode",
            READ_ONLY_PERMISSION_MODE
            if permissions.read_only
            else WRITE_PERMISSION_MODE,
            "--tools",
            ",".join(tools),
            "--allowedTools",
            " ".join(tools),
            "--disallowedTools",
            " ".join(DENIED_TOOLS),
        ]

        if model:
            arguments += ["--model", model]

        if resume_session_id is not None:
            arguments += ["--resume", resume_session_id]
        else:
            # A deterministic session id keeps provider sessions traceable
            # back to the request that opened them.
            arguments += ["--session-id", str(request.request_id)]

        if working_directory is not None:
            arguments += ["--add-dir", str(working_directory)]

        # The prompt travels on stdin so no shell quoting can corrupt it.
        return CliInvocation(
            arguments=tuple(arguments),
            stdin_data=prompt,
            working_directory=working_directory,
        )

    def parse_execution(self, result: ProcessResult, *, model: str) -> CliExecution:
        payload = self._first_json_object(result.stdout)

        if payload is None:
            return CliExecution(
                reported_error=(
                    "The Claude CLI did not return a JSON result object."
                    if result.succeeded
                    else None
                ),
            )

        session_id = payload.get("session_id")
        text = payload.get("result")
        turns = _as_int(payload.get("num_turns")) or 0

        reported_error: str | None = None
        if payload.get("is_error") is True:
            reported_error = (
                text if isinstance(text, str) and text else "The Claude CLI failed."
            )

        return CliExecution(
            message_text=text if isinstance(text, str) and not reported_error else "",
            session_id=session_id
            if isinstance(session_id, str) and session_id
            else None,
            usage=self._usage(payload, model=model),
            reported_error=reported_error,
            turns=turns,
        )

    def _usage(self, payload: dict[str, Any], *, model: str) -> ProviderUsage:
        usage = payload.get("usage")
        usage = usage if isinstance(usage, dict) else {}

        return ProviderUsage(
            provider=self.name,
            model=model or "unknown",
            duration_ms=_as_int(payload.get("duration_ms")) or 0,
            turns=_as_int(payload.get("num_turns")) or 0,
            input_tokens=_as_int(usage.get("input_tokens")),
            output_tokens=_as_int(usage.get("output_tokens")),
            cached_input_tokens=_as_int(usage.get("cache_read_input_tokens")),
            cost_usd=_as_float(payload.get("total_cost_usd")),
        )

    def _first_json_object(self, text: str) -> dict[str, Any] | None:
        stripped = text.strip()

        if not stripped:
            return None

        try:
            payload = json.loads(stripped)
        except (json.JSONDecodeError, ValueError):
            return self._last_jsonl_object(stripped)

        return payload if isinstance(payload, dict) else None

    def _last_jsonl_object(self, text: str) -> dict[str, Any] | None:
        for line in reversed(text.splitlines()):
            candidate = line.strip()
            if not candidate:
                continue

            try:
                payload = json.loads(candidate)
            except (json.JSONDecodeError, ValueError):
                continue

            if isinstance(payload, dict):
                return payload

        return None
