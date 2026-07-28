import json
from pathlib import Path
from typing import Any

from code_conductor.domain.agents import AgentRequest
from code_conductor.domain.enums import ReasoningEffort
from code_conductor.domain.providers import ProviderCapabilities, ProviderUsage
from code_conductor.providers.cli import (
    CliAgentProvider,
    CliExecution,
    CliInvocation,
    UnsupportedReasoningEffortError,
)
from code_conductor.providers.permissions import PermissionProfile
from code_conductor.providers.process import ProcessResult

PLAN_MODE = "plan"

_TEXT_KEYS = ("result", "text", "message", "content", "response")
_SESSION_KEYS = ("chat_id", "chatId", "session_id", "sessionId", "thread_id", "id")


def _as_int(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None

    return value if value >= 0 else None


def _first_int(payload: dict[str, Any], keys: tuple[str, ...]) -> int | None:
    for key in keys:
        parsed = _as_int(payload.get(key))
        if parsed is not None:
            return parsed

    return None


def _first_string(payload: dict[str, Any], keys: tuple[str, ...]) -> str | None:
    for key in keys:
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            return value

    return None


class CursorCliProvider(CliAgentProvider):
    """Runs agents through the locally installed Cursor Agent CLI.

    Authentication is the Cursor session created by `cursor-agent login`;
    CURSOR_API_KEY is never required. The Cursor GUI is never automated.

    The exact JSON envelope produced by `--output-format json` cannot be
    confirmed without an authenticated session, so parsing accepts either a
    single object or a JSONL stream and looks for the agent text under any of
    the documented keys. `discover_models` records only identifiers the CLI
    itself reports.
    """

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            supports_model_selection=True,
            supports_json_output=True,
            supports_stream_json_output=True,
            supports_resume=True,
            supports_output_schema=False,
            supports_read_only_mode=True,
            supports_working_directory=True,
            supports_cancellation=True,
        )

    def version_arguments(self) -> tuple[str, ...]:
        return ("--version",)

    def authentication_arguments(self) -> tuple[str, ...]:
        return ("status",)

    def parse_authentication(self, result: ProcessResult) -> bool:
        combined = f"{result.stdout}\n{result.stderr}".lower()

        if "not logged in" in combined or "logged out" in combined:
            return False

        return result.succeeded and "logged in" in combined

    def model_discovery_arguments(self) -> tuple[str, ...]:
        """Return the arguments that list the models this account may use."""
        return ("models",)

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
        effort = self.reasoning_effort_for(request)
        if effort is not ReasoningEffort.AUTOMATIC:
            raise UnsupportedReasoningEffortError(
                "Cursor reasoning effort is controlled by the selected model."
            )

        # `--trust` only marks the workspace as trusted so a non-interactive
        # run can start. It is not `--force`/`--yolo`, which would pre-approve
        # command execution; those are never passed.
        arguments: list[str] = ["--print", "--output-format", "json", "--trust"]

        if permissions.read_only:
            # Plan mode is read-only: the agent may analyse but never edit.
            arguments += ["--mode", PLAN_MODE]

        if model:
            arguments += ["--model", model]

        if resume_session_id is not None:
            arguments += ["--resume", resume_session_id]

        if working_directory is not None:
            arguments += ["--workspace", str(working_directory)]

        # `--force` / `--yolo` are never passed: approvals stay with the human.
        return CliInvocation(
            arguments=tuple(arguments),
            stdin_data=prompt,
            working_directory=working_directory,
        )

    def parse_execution(self, result: ProcessResult, *, model: str) -> CliExecution:
        events = self._json_objects(result.stdout)

        if not events:
            return CliExecution(
                message_text=result.stdout if result.succeeded else "",
                reported_error=None if result.succeeded else None,
            )

        message_text = ""
        session_id: str | None = None
        usage: ProviderUsage | None = None
        reported_error: str | None = None

        for event in events:
            text = _first_string(event, _TEXT_KEYS)
            if text is not None:
                message_text = text

            if session_id is None:
                session_id = _first_string(event, _SESSION_KEYS)

            usage_payload = event.get("usage")
            if isinstance(usage_payload, dict):
                usage = self._usage(
                    usage_payload,
                    model=model,
                    duration_ms=_as_int(event.get("duration_ms")) or 0,
                )

            error = self._error_text(event)
            if error is not None:
                reported_error = error

        return CliExecution(
            message_text=message_text,
            session_id=session_id,
            usage=usage,
            reported_error=reported_error,
            turns=1 if message_text else 0,
        )

    def _usage(
        self,
        payload: dict[str, Any],
        *,
        model: str,
        duration_ms: int = 0,
    ) -> ProviderUsage:
        # The Cursor CLI reports usage in camelCase; snake_case is accepted too
        # so a future envelope change does not silently drop the numbers.
        return ProviderUsage(
            provider=self.name,
            model=model or "unknown",
            duration_ms=duration_ms,
            input_tokens=_first_int(payload, ("inputTokens", "input_tokens")),
            output_tokens=_first_int(payload, ("outputTokens", "output_tokens")),
            cached_input_tokens=_first_int(
                payload,
                ("cacheReadTokens", "cached_input_tokens"),
            ),
        )

    def _error_text(self, event: dict[str, Any]) -> str | None:
        if event.get("is_error") is True or event.get("type") == "error":
            return _first_string(event, ("error", *_TEXT_KEYS)) or (
                "The Cursor Agent CLI reported an error."
            )

        error = event.get("error")

        if isinstance(error, dict):
            return _first_string(error, ("message", "error")) or (
                "The Cursor Agent CLI reported an error."
            )

        if isinstance(error, str) and error.strip():
            return error

        return None

    def _json_objects(self, text: str) -> list[dict[str, Any]]:
        stripped = text.strip()

        if not stripped:
            return []

        try:
            payload = json.loads(stripped)
        except (json.JSONDecodeError, ValueError):
            payload = None

        if isinstance(payload, dict):
            return [payload]

        if isinstance(payload, list):
            return [item for item in payload if isinstance(item, dict)]

        events: list[dict[str, Any]] = []

        for line in stripped.splitlines():
            candidate = line.strip()
            if not candidate:
                continue

            try:
                parsed = json.loads(candidate)
            except (json.JSONDecodeError, ValueError):
                continue

            if isinstance(parsed, dict):
                events.append(parsed)

        return events
