import json
from pathlib import Path
from typing import Any

from code_conductor.domain.agents import AgentRequest
from code_conductor.domain.enums import ReasoningEffort
from code_conductor.domain.providers import ProviderCapabilities, ProviderUsage
from code_conductor.providers.cli import CliAgentProvider, CliExecution, CliInvocation
from code_conductor.providers.permissions import PermissionProfile
from code_conductor.providers.process import ProcessResult

AGENT_MESSAGE_ITEM = "agent_message"
READ_ONLY_SANDBOX = "read-only"
WORKSPACE_WRITE_SANDBOX = "workspace-write"


def _loads(line: str) -> dict[str, Any] | None:
    try:
        event = json.loads(line)
    except (json.JSONDecodeError, ValueError):
        return None

    return event if isinstance(event, dict) else None


def _as_int(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None

    return value if value >= 0 else None


class CodexCliProvider(CliAgentProvider):
    """Runs agents through the locally installed, ChatGPT-authenticated Codex CLI.

    The Codex CLI is only reached through `codex exec`; CodeConductor never
    calls the OpenAI API and never reads OPENAI_API_KEY.
    """

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            supports_model_selection=True,
            supports_json_output=True,
            supports_stream_json_output=True,
            supports_resume=True,
            # `--output-schema` exists, but CodeConductor contracts use JSON
            # Schema keywords that strict structured output rejects, so the
            # schema is delivered in the prompt instead.
            supports_output_schema=True,
            supports_read_only_mode=True,
            supports_working_directory=True,
            supports_cancellation=True,
        )

    def version_arguments(self) -> tuple[str, ...]:
        return ("--version",)

    def authentication_arguments(self) -> tuple[str, ...]:
        return ("login", "status")

    def parse_authentication(self, result: ProcessResult) -> bool:
        if not result.succeeded:
            return False

        # `codex login status` reports on stderr, not stdout.
        combined = f"{result.stdout}\n{result.stderr}".lower()

        if "not logged in" in combined:
            return False

        return "logged in" in combined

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
        resuming = resume_session_id is not None
        arguments: list[str] = ["exec", "resume"] if resuming else ["exec"]

        arguments += ["--json", "--skip-git-repo-check"]

        # Pin the reasoning effort instead of inheriting ~/.codex/config.toml.
        # A global effort such as "max" is accepted by only some models and is
        # rejected with a 400 by the rest, which would make routing depend on a
        # setting CodeConductor does not own.
        effort = self.reasoning_effort_for(request)
        effective_effort = (
            (
                self.settings.reasoning_effort.value
                if self.settings.reasoning_effort is not None
                else None
            )
            if effort is ReasoningEffort.AUTOMATIC
            else effort.value
        )
        if effective_effort:
            arguments += [
                "--config",
                f'model_reasoning_effort="{effective_effort}"',
            ]

        # `codex exec resume` accepts neither --sandbox nor --cd: it continues
        # the original session, which already carries both.
        if not resuming:
            arguments += [
                "--sandbox",
                READ_ONLY_SANDBOX if permissions.read_only else WORKSPACE_WRITE_SANDBOX,
            ]

        if model:
            arguments += ["--model", model]

        if working_directory is not None and not resuming:
            arguments += ["--cd", str(working_directory)]

        # Options must come before the session id:
        #   codex exec resume [OPTIONS] [SESSION_ID] [PROMPT]
        if resume_session_id is not None:
            arguments.append(resume_session_id)

        # The prompt travels on stdin so no shell quoting can corrupt it.
        arguments.append("-")

        return CliInvocation(
            arguments=tuple(arguments),
            stdin_data=prompt,
            working_directory=working_directory,
        )

    def parse_execution(self, result: ProcessResult, *, model: str) -> CliExecution:
        message_text = ""
        session_id: str | None = None
        usage: ProviderUsage | None = None
        reported_error: str | None = None
        turns = 0

        for line in result.stdout.splitlines():
            stripped = line.strip()
            if not stripped:
                continue

            event = _loads(stripped)
            if event is None:
                continue

            event_type = event.get("type")

            if event_type == "thread.started":
                thread_id = event.get("thread_id")
                if isinstance(thread_id, str) and thread_id:
                    session_id = thread_id

            elif event_type == "turn.started":
                turns += 1

            elif event_type == "item.completed":
                item = event.get("item")
                if isinstance(item, dict) and item.get("type") == AGENT_MESSAGE_ITEM:
                    text = item.get("text")
                    if isinstance(text, str) and text:
                        message_text = text

            elif event_type == "turn.completed":
                usage = self._usage(event.get("usage"), model=model)

            elif event_type in {"turn.failed", "error", "thread.error"}:
                reported_error = self._error_text(event)

        return CliExecution(
            message_text=message_text,
            session_id=session_id,
            usage=usage,
            reported_error=reported_error,
            turns=turns,
        )

    def _usage(self, payload: object, *, model: str) -> ProviderUsage | None:
        if not isinstance(payload, dict):
            return None

        return ProviderUsage(
            provider=self.name,
            model=model or "unknown",
            duration_ms=0,
            input_tokens=_as_int(payload.get("input_tokens")),
            output_tokens=_as_int(payload.get("output_tokens")),
            cached_input_tokens=_as_int(payload.get("cached_input_tokens")),
            reasoning_output_tokens=_as_int(payload.get("reasoning_output_tokens")),
        )

    def _error_text(self, event: dict[str, Any]) -> str:
        error = event.get("error")

        if isinstance(error, dict):
            message = error.get("message")
            if isinstance(message, str) and message:
                return message

        if isinstance(error, str) and error:
            return error

        message = event.get("message")
        if isinstance(message, str) and message:
            return message

        return "The Codex CLI reported a failed turn."
