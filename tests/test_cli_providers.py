import asyncio
import json
from pathlib import Path
from uuid import uuid4

import pytest

from code_conductor.domain.agents import AgentRequest
from code_conductor.domain.enums import (
    AgentRole,
    ErrorCode,
    ProviderName,
    WorkflowStage,
)
from code_conductor.providers.claude import ClaudeCodeCliProvider
from code_conductor.providers.cli import ModelNotAllowedError
from code_conductor.providers.codex import CodexCliProvider
from code_conductor.providers.cursor import CursorCliProvider
from code_conductor.providers.permissions import profile_for
from code_conductor.providers.process import ProcessResult
from conftest import fake_cli, provider_settings

TASK_SPECIFICATION = {
    "title": "Fix the broken addition",
    "objective": "Make the failing arithmetic test pass without editing it.",
    "context": "The add function subtracts instead of adding.",
    "constraints": ["Do not modify the test file."],
    "acceptance_criteria": [
        {
            "criterion_id": "AC-001",
            "description": "The arithmetic test passes.",
            "verification": "Run the test suite.",
        }
    ],
    "out_of_scope": ["Refactoring unrelated modules."],
}

# Captured from a real `codex exec --json` run on this host.
CODEX_SUCCESS_STDOUT = "\n".join(
    [
        json.dumps({"type": "thread.started", "thread_id": "019fa3fe-c587-7e00-8832"}),
        json.dumps({"type": "turn.started"}),
        json.dumps(
            {
                "type": "item.started",
                "item": {"id": "item_0", "type": "command_execution"},
            }
        ),
        json.dumps(
            {
                "type": "item.completed",
                "item": {
                    "id": "item_1",
                    "type": "agent_message",
                    "text": json.dumps(TASK_SPECIFICATION),
                },
            }
        ),
        json.dumps(
            {
                "type": "turn.completed",
                "usage": {
                    "input_tokens": 29706,
                    "cached_input_tokens": 14080,
                    "output_tokens": 491,
                    "reasoning_output_tokens": 357,
                },
            }
        ),
    ]
)

# Captured from a real `claude -p --output-format json` run on this host.
CLAUDE_NOT_LOGGED_IN_STDOUT = json.dumps(
    {
        "is_error": True,
        "num_turns": 1,
        "session_id": "bc0eb660-043b-4ead-9784-52b5d0cad016",
        "total_cost_usd": 0,
        "usage": {"input_tokens": 0, "output_tokens": 0},
        "result": "Not logged in · Please run /login",
        "type": "result",
        "duration_ms": 343,
    }
)

CLAUDE_SUCCESS_STDOUT = json.dumps(
    {
        "is_error": False,
        "num_turns": 3,
        "session_id": "11111111-2222-3333-4444-555555555555",
        "total_cost_usd": 0.0123,
        "usage": {
            "input_tokens": 1200,
            "output_tokens": 340,
            "cache_read_input_tokens": 800,
        },
        "result": f"```json\n{json.dumps(TASK_SPECIFICATION)}\n```",
        "type": "result",
        "duration_ms": 5120,
    }
)


def specification_request(**metadata: object) -> AgentRequest:
    return AgentRequest(
        workflow_id=uuid4(),
        role=AgentRole.PRODUCT_OWNER,
        stage=WorkflowStage.PRODUCT_OWNER,
        instruction="Turn the bug report into a structured specification.",
        expected_output_model="TaskSpecification",
        timeout_seconds=60,
        metadata=metadata,  # type: ignore[arg-type]
    )


def implementer_request(**metadata: object) -> AgentRequest:
    return AgentRequest(
        workflow_id=uuid4(),
        role=AgentRole.IMPLEMENTER,
        stage=WorkflowStage.IMPLEMENTATION,
        instruction="Implement the approved change inside the worktree.",
        expected_output_model="ImplementationReport",
        timeout_seconds=60,
        metadata=metadata,  # type: ignore[arg-type]
    )


def process_result(
    *,
    stdout: str = "",
    stderr: str = "",
    exit_code: int = 0,
    timed_out: bool = False,
    cancelled: bool = False,
) -> ProcessResult:
    return ProcessResult(
        argv=("fake",),
        exit_code=exit_code,
        stdout=stdout,
        stderr=stderr,
        duration_ms=10,
        timed_out=timed_out,
        cancelled=cancelled,
    )


# ----------------------------------------------------------------------
# Codex
# ----------------------------------------------------------------------


def codex_provider(command: str = "codex", **kwargs: object) -> CodexCliProvider:
    return CodexCliProvider(
        provider_settings(
            ProviderName.CODEX,
            command=command,
            allowed_models=("gpt-5.6-terra", "gpt-5.4-mini"),
            default_model="gpt-5.6-terra",
            **kwargs,  # type: ignore[arg-type]
        )
    )


def test_codex_parses_a_real_event_stream() -> None:
    execution = codex_provider().parse_execution(
        process_result(stdout=CODEX_SUCCESS_STDOUT),
        model="gpt-5.6-terra",
    )

    assert execution.session_id == "019fa3fe-c587-7e00-8832"
    assert execution.turns == 1
    assert execution.reported_error is None
    assert json.loads(execution.message_text)["title"] == TASK_SPECIFICATION["title"]

    assert execution.usage is not None
    assert execution.usage.input_tokens == 29706
    assert execution.usage.output_tokens == 491
    assert execution.usage.cached_input_tokens == 14080
    assert execution.usage.reasoning_output_tokens == 357


def test_codex_reports_a_failed_turn() -> None:
    stdout = json.dumps({"type": "turn.failed", "error": {"message": "quota reached"}})

    execution = codex_provider().parse_execution(
        process_result(stdout=stdout),
        model="gpt-5.6-terra",
    )

    assert execution.reported_error == "quota reached"


def test_codex_uses_a_read_only_sandbox_for_read_only_roles() -> None:
    invocation = codex_provider().build_invocation(
        specification_request(),
        prompt="prompt",
        model="gpt-5.6-terra",
        permissions=profile_for(AgentRole.PRODUCT_OWNER),
        working_directory=None,
        resume_session_id=None,
    )

    assert "exec" in invocation.arguments
    assert "--sandbox" in invocation.arguments
    assert "read-only" in invocation.arguments
    assert "workspace-write" not in invocation.arguments
    assert invocation.stdin_data == "prompt"


def test_codex_allows_writes_only_for_the_implementer(tmp_path: Path) -> None:
    invocation = codex_provider().build_invocation(
        implementer_request(),
        prompt="prompt",
        model="gpt-5.6-terra",
        permissions=profile_for(AgentRole.IMPLEMENTER),
        working_directory=tmp_path,
        resume_session_id=None,
    )

    assert "workspace-write" in invocation.arguments
    assert "read-only" not in invocation.arguments
    assert "--cd" in invocation.arguments
    assert str(tmp_path) in invocation.arguments


def test_codex_never_bypasses_its_sandbox() -> None:
    invocation = codex_provider().build_invocation(
        implementer_request(),
        prompt="prompt",
        model="gpt-5.6-terra",
        permissions=profile_for(AgentRole.IMPLEMENTER),
        working_directory=None,
        resume_session_id=None,
    )

    assert "--dangerously-bypass-approvals-and-sandbox" not in invocation.arguments
    assert "danger-full-access" not in invocation.arguments


def test_codex_resumes_a_session() -> None:
    invocation = codex_provider().build_invocation(
        specification_request(),
        prompt="prompt",
        model="gpt-5.6-terra",
        permissions=profile_for(AgentRole.PRODUCT_OWNER),
        working_directory=None,
        resume_session_id="thread-123",
    )

    # `codex exec resume` rejects options placed after the session id, so the
    # id must be the last argument before the stdin marker.
    assert invocation.arguments[:2] == ("exec", "resume")
    assert invocation.arguments[-2:] == ("thread-123", "-")


def test_codex_resume_omits_options_it_does_not_accept(tmp_path: Path) -> None:
    # `codex exec resume` supports neither --sandbox nor --cd; it continues the
    # original session, which already carries both.
    invocation = codex_provider().build_invocation(
        implementer_request(),
        prompt="prompt",
        model="gpt-5.6-terra",
        permissions=profile_for(AgentRole.IMPLEMENTER),
        working_directory=tmp_path,
        resume_session_id="thread-123",
    )

    assert "--sandbox" not in invocation.arguments
    assert "--cd" not in invocation.arguments
    assert "--json" in invocation.arguments
    assert "--model" in invocation.arguments


def test_codex_pins_the_reasoning_effort_when_configured() -> None:
    # Without this the CLI inherits the user's global effort, which some models
    # reject outright with a 400.
    provider = CodexCliProvider(
        provider_settings(
            ProviderName.CODEX,
            command="codex",
            allowed_models=("gpt-5.5",),
            default_model="gpt-5.5",
            reasoning_effort="medium",
        )
    )

    invocation = provider.build_invocation(
        specification_request(),
        prompt="prompt",
        model="gpt-5.5",
        permissions=profile_for(AgentRole.PRODUCT_OWNER),
        working_directory=None,
        resume_session_id=None,
    )

    assert "--config" in invocation.arguments
    assert 'model_reasoning_effort="medium"' in invocation.arguments


def test_codex_leaves_the_effort_alone_when_not_configured() -> None:
    invocation = codex_provider().build_invocation(
        specification_request(),
        prompt="prompt",
        model="gpt-5.6-terra",
        permissions=profile_for(AgentRole.PRODUCT_OWNER),
        working_directory=None,
        resume_session_id=None,
    )

    assert not any(
        argument.startswith("model_reasoning_effort")
        for argument in invocation.arguments
    )


def test_codex_translates_validated_custom_effort_to_separate_argv() -> None:
    invocation = codex_provider().build_invocation(
        specification_request(reasoning_effort="max"),
        prompt="prompt",
        model="gpt-5.6-terra",
        permissions=profile_for(AgentRole.PRODUCT_OWNER),
        working_directory=None,
        resume_session_id=None,
    )

    assert (
        invocation.arguments[invocation.arguments.index("--config") + 1]
        == 'model_reasoning_effort="max"'
    )
    assert all(";" not in argument for argument in invocation.arguments)


@pytest.mark.asyncio
async def test_codex_rejects_non_canonical_effort_before_launch() -> None:
    response = await codex_provider().execute(
        specification_request(reasoning_effort="medium; echo unsafe")
    )

    assert response.success is False
    assert response.error_code == ErrorCode.MODEL_NOT_AVAILABLE.value


def test_codex_puts_the_prompt_marker_last_without_resume() -> None:
    invocation = codex_provider().build_invocation(
        specification_request(),
        prompt="prompt",
        model="gpt-5.6-terra",
        permissions=profile_for(AgentRole.PRODUCT_OWNER),
        working_directory=None,
        resume_session_id=None,
    )

    assert "resume" not in invocation.arguments
    assert invocation.arguments[-1] == "-"


# ----------------------------------------------------------------------
# Claude Code
# ----------------------------------------------------------------------


def claude_provider(command: str = "claude") -> ClaudeCodeCliProvider:
    return ClaudeCodeCliProvider(
        provider_settings(
            ProviderName.CLAUDE,
            command=command,
            allowed_models=("sonnet", "opus"),
            default_model="sonnet",
        )
    )


def test_claude_detects_a_missing_session_from_real_output() -> None:
    execution = claude_provider().parse_execution(
        process_result(stdout=CLAUDE_NOT_LOGGED_IN_STDOUT),
        model="sonnet",
    )

    assert execution.reported_error is not None
    assert "Not logged in" in execution.reported_error
    assert execution.session_id == "bc0eb660-043b-4ead-9784-52b5d0cad016"


def test_claude_classifies_a_missing_session_as_authentication() -> None:
    provider = claude_provider()
    result = process_result(stdout=CLAUDE_NOT_LOGGED_IN_STDOUT)
    execution = provider.parse_execution(result, model="sonnet")

    assert provider.classify_error(result, execution) is (
        ErrorCode.PROVIDER_NOT_AUTHENTICATED
    )


def test_claude_parses_usage_and_cost() -> None:
    execution = claude_provider().parse_execution(
        process_result(stdout=CLAUDE_SUCCESS_STDOUT),
        model="sonnet",
    )

    assert execution.usage is not None
    assert execution.usage.cost_usd == pytest.approx(0.0123)
    assert execution.usage.input_tokens == 1200
    assert execution.usage.cached_input_tokens == 800
    assert execution.turns == 3


def test_claude_reads_authentication_status() -> None:
    provider = claude_provider()

    logged_in = process_result(stdout=json.dumps({"loggedIn": True}))
    logged_out = process_result(stdout=json.dumps({"loggedIn": False}))

    assert provider.parse_authentication(logged_in) is True
    assert provider.parse_authentication(logged_out) is False


def test_claude_denies_write_tools_to_read_only_roles() -> None:
    invocation = claude_provider().build_invocation(
        specification_request(),
        prompt="prompt",
        model="sonnet",
        permissions=profile_for(AgentRole.PRODUCT_OWNER),
        working_directory=None,
        resume_session_id=None,
    )
    arguments = " ".join(invocation.arguments)

    assert "Edit" not in arguments
    assert "Write" not in arguments
    assert "--permission-mode plan" in arguments.replace("  ", " ")


def test_claude_grants_write_tools_only_to_the_implementer() -> None:
    invocation = claude_provider().build_invocation(
        implementer_request(),
        prompt="prompt",
        model="sonnet",
        permissions=profile_for(AgentRole.IMPLEMENTER),
        working_directory=None,
        resume_session_id=None,
    )
    arguments = " ".join(invocation.arguments)

    assert "Edit" in arguments
    assert "Write" in arguments
    assert "acceptEdits" in arguments


@pytest.mark.parametrize("role", list(AgentRole))
def test_claude_always_denies_commit_and_push(role: AgentRole) -> None:
    request = (
        implementer_request()
        if role is AgentRole.IMPLEMENTER
        else specification_request()
    )

    invocation = claude_provider().build_invocation(
        request,
        prompt="prompt",
        model="sonnet",
        permissions=profile_for(role),
        working_directory=None,
        resume_session_id=None,
    )
    arguments = " ".join(invocation.arguments)

    assert "Bash(git commit:*)" in arguments
    assert "Bash(git push:*)" in arguments
    assert "--dangerously-skip-permissions" not in arguments
    assert "bypassPermissions" not in arguments


# ----------------------------------------------------------------------
# Cursor
# ----------------------------------------------------------------------


def cursor_provider(command: str = "cursor-agent") -> CursorCliProvider:
    return CursorCliProvider(
        provider_settings(ProviderName.CURSOR, command=command),
    )


@pytest.mark.asyncio
async def test_cursor_rejects_separate_effort_before_launch() -> None:
    response = await cursor_provider().execute(
        specification_request(reasoning_effort="high")
    )

    assert response.success is False
    assert response.error_code == ErrorCode.MODEL_NOT_AVAILABLE.value
    assert "controlled by the selected model" in (response.error_message or "")


def test_cursor_detects_a_missing_session_from_real_output() -> None:
    provider = cursor_provider()

    assert (
        provider.parse_authentication(process_result(stdout="Not logged in")) is False
    )
    assert (
        provider.parse_authentication(process_result(stdout="Logged in as x")) is True
    )


def test_cursor_uses_plan_mode_for_read_only_roles() -> None:
    invocation = cursor_provider().build_invocation(
        specification_request(),
        prompt="prompt",
        model=None,
        permissions=profile_for(AgentRole.PRODUCT_OWNER),
        working_directory=None,
        resume_session_id=None,
    )

    assert "--mode" in invocation.arguments
    assert "plan" in invocation.arguments


def test_cursor_never_forces_command_approval() -> None:
    invocation = cursor_provider().build_invocation(
        implementer_request(),
        prompt="prompt",
        model=None,
        permissions=profile_for(AgentRole.IMPLEMENTER),
        working_directory=None,
        resume_session_id=None,
    )

    assert "--force" not in invocation.arguments
    assert "--yolo" not in invocation.arguments
    assert "--auto-review" not in invocation.arguments
    assert "--mode" not in invocation.arguments


def test_cursor_trusts_the_workspace_without_pre_approving_commands() -> None:
    # `--trust` only lets a non-interactive run start; it does not pre-approve
    # command execution the way `--force` / `--yolo` would.
    invocation = cursor_provider().build_invocation(
        specification_request(),
        prompt="prompt",
        model=None,
        permissions=profile_for(AgentRole.PRODUCT_OWNER),
        working_directory=None,
        resume_session_id=None,
    )

    assert "--trust" in invocation.arguments
    assert "--force" not in invocation.arguments
    assert "--yolo" not in invocation.arguments


def test_cursor_parses_the_real_result_envelope() -> None:
    # Captured from a real `cursor-agent --print --output-format json` run.
    stdout = json.dumps(
        {
            "type": "result",
            "subtype": "success",
            "is_error": False,
            "duration_ms": 6050,
            "result": '{"summary": "ok", "language": "Python"}',
            "session_id": "f09af319-2f1d-49ee-b732-62202ee1ed88",
            "request_id": "5dd5e72d-322c-4638-8325-6398443e09f2",
            "usage": {
                "inputTokens": 9630,
                "outputTokens": 122,
                "cacheReadTokens": 4820,
                "cacheWriteTokens": 0,
            },
        }
    )

    execution = cursor_provider().parse_execution(
        process_result(stdout=stdout),
        model="composer-2.5",
    )

    assert execution.session_id == "f09af319-2f1d-49ee-b732-62202ee1ed88"
    assert execution.reported_error is None
    assert json.loads(execution.message_text)["language"] == "Python"

    assert execution.usage is not None
    assert execution.usage.input_tokens == 9630
    assert execution.usage.output_tokens == 122
    assert execution.usage.cached_input_tokens == 4820
    assert execution.usage.duration_ms == 6050


def test_cursor_parses_a_json_envelope() -> None:
    stdout = json.dumps({"result": "hello", "chat_id": "chat-7"})

    execution = cursor_provider().parse_execution(
        process_result(stdout=stdout),
        model="auto",
    )

    assert execution.message_text == "hello"
    assert execution.session_id == "chat-7"


def test_cursor_parses_a_jsonl_stream() -> None:
    stdout = "\n".join(
        [
            json.dumps({"type": "start", "chat_id": "chat-9"}),
            json.dumps({"type": "assistant", "text": "partial"}),
            json.dumps({"type": "result", "result": "final answer"}),
        ]
    )

    execution = cursor_provider().parse_execution(
        process_result(stdout=stdout),
        model="auto",
    )

    assert execution.message_text == "final answer"
    assert execution.session_id == "chat-9"


# ----------------------------------------------------------------------
# Error classification
# ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("stderr", "expected"),
    [
        ("Not logged in", ErrorCode.PROVIDER_NOT_AUTHENTICATED),
        ("Error 401 unauthorized", ErrorCode.PROVIDER_NOT_AUTHENTICATED),
        ("You have hit your usage limit", ErrorCode.PROVIDER_USAGE_LIMIT),
        ("429 Too Many Requests", ErrorCode.PROVIDER_USAGE_LIMIT),
        ("insufficient credits remaining", ErrorCode.PROVIDER_USAGE_LIMIT),
        ("unknown model 'gpt-9'", ErrorCode.MODEL_NOT_AVAILABLE),
        ("permission denied writing file", ErrorCode.PERMISSION_DENIED),
        ("segmentation fault", ErrorCode.PROCESS_EXIT_NON_ZERO),
    ],
)
def test_error_classification_matrix(stderr: str, expected: ErrorCode) -> None:
    provider = codex_provider()
    result = process_result(stderr=stderr, exit_code=1)

    assert provider.classify_error(result) is expected


def test_timeout_and_cancellation_are_distinguished() -> None:
    provider = codex_provider()

    timed_out = process_result(exit_code=1, timed_out=True)
    cancelled = process_result(exit_code=1, cancelled=True)

    assert provider.classify_error(timed_out) is ErrorCode.PROCESS_TIMEOUT
    assert provider.classify_error(cancelled) is ErrorCode.PROCESS_CANCELLED


# ----------------------------------------------------------------------
# Model allowlist
# ----------------------------------------------------------------------


def test_a_model_outside_the_allowlist_is_rejected() -> None:
    provider = codex_provider()

    with pytest.raises(ModelNotAllowedError, match="not allowed"):
        provider.resolve_model(specification_request(model="invented-model"))


def test_the_default_model_is_used_when_none_is_requested() -> None:
    assert codex_provider().resolve_model(specification_request()) == "gpt-5.6-terra"


def test_an_unusable_model_produces_a_stable_error(tmp_path: Path) -> None:
    provider = codex_provider(command=fake_cli(tmp_path, stdout=""))

    response = asyncio.run(
        provider.execute(specification_request(model="invented-model"))
    )

    assert response.success is False
    assert response.error_code == ErrorCode.MODEL_NOT_AVAILABLE.value


# ----------------------------------------------------------------------
# End-to-end through a stand-in CLI (no vendor CLI is contacted)
# ----------------------------------------------------------------------


def test_codex_execute_returns_a_validated_contract(tmp_path: Path) -> None:
    provider = codex_provider(
        command=fake_cli(tmp_path, name="codex-ok", stdout=CODEX_SUCCESS_STDOUT)
    )
    request = specification_request()

    response = asyncio.run(provider.execute(request))

    assert response.success is True
    assert response.output_model == "TaskSpecification"
    assert response.output is not None
    assert response.output["title"] == TASK_SPECIFICATION["title"]
    assert response.request_id == request.request_id
    assert response.metadata["provider"] == ProviderName.CODEX.value
    assert response.metadata["model"] == "gpt-5.6-terra"
    assert response.metadata["session_id"] == "019fa3fe-c587-7e00-8832"


def test_claude_execute_unwraps_a_fenced_payload(tmp_path: Path) -> None:
    provider = claude_provider(
        command=fake_cli(tmp_path, name="claude-ok", stdout=CLAUDE_SUCCESS_STDOUT)
    )

    response = asyncio.run(provider.execute(specification_request()))

    assert response.success is True
    assert response.output is not None
    assert response.output["objective"] == TASK_SPECIFICATION["objective"]


def test_execute_reports_a_missing_executable() -> None:
    provider = codex_provider(command="code-conductor-missing-cli")

    response = asyncio.run(provider.execute(specification_request()))

    assert response.success is False
    assert response.error_code == ErrorCode.PROVIDER_NOT_INSTALLED.value


def test_execute_reports_a_missing_session(tmp_path: Path) -> None:
    provider = claude_provider(
        command=fake_cli(
            tmp_path,
            name="claude-anon",
            stdout=CLAUDE_NOT_LOGGED_IN_STDOUT,
        )
    )

    response = asyncio.run(provider.execute(specification_request()))

    assert response.success is False
    assert response.error_code == ErrorCode.PROVIDER_NOT_AUTHENTICATED.value


def test_execute_reports_a_usage_limit(tmp_path: Path) -> None:
    provider = codex_provider(
        command=fake_cli(
            tmp_path,
            name="codex-limited",
            stderr="You have exceeded your usage limit.",
            exit_code=1,
        )
    )

    response = asyncio.run(provider.execute(specification_request()))

    assert response.success is False
    assert response.error_code == ErrorCode.PROVIDER_USAGE_LIMIT.value


def test_execute_reports_an_unparseable_reply(tmp_path: Path) -> None:
    stdout = json.dumps(
        {
            "type": "item.completed",
            "item": {"id": "1", "type": "agent_message", "text": "I cannot help."},
        }
    )
    provider = codex_provider(
        command=fake_cli(tmp_path, name="codex-prose", stdout=stdout)
    )

    response = asyncio.run(provider.execute(specification_request()))

    assert response.success is False
    assert response.error_code == ErrorCode.MODEL_RESPONSE_INVALID.value


def test_execute_reports_a_schema_violation(tmp_path: Path) -> None:
    stdout = json.dumps(
        {
            "type": "item.completed",
            "item": {
                "id": "1",
                "type": "agent_message",
                "text": json.dumps({"title": "Too short"}),
            },
        }
    )
    provider = codex_provider(
        command=fake_cli(tmp_path, name="codex-partial", stdout=stdout)
    )

    response = asyncio.run(provider.execute(specification_request()))

    assert response.success is False
    assert response.error_code == ErrorCode.MODEL_RESPONSE_INVALID.value
    assert response.error_message is not None


def test_execute_times_out(tmp_path: Path) -> None:
    slow = tmp_path / "slow.py"
    slow.write_text("import time\ntime.sleep(30)\n", encoding="utf-8")
    command = fake_cli(tmp_path, name="codex-slow", stdout="")

    # Replace the replay script with one that hangs.
    (tmp_path / "codex-slow.py").write_text(
        "import time\ntime.sleep(30)\n",
        encoding="utf-8",
    )

    provider = codex_provider(command=command)
    request = AgentRequest(
        workflow_id=uuid4(),
        role=AgentRole.PRODUCT_OWNER,
        stage=WorkflowStage.PRODUCT_OWNER,
        instruction="Produce a specification before the timeout elapses.",
        expected_output_model="TaskSpecification",
        timeout_seconds=2,
    )

    response = asyncio.run(provider.execute(request))

    assert response.success is False
    assert response.error_code == ErrorCode.PROCESS_TIMEOUT.value


def test_execute_can_be_cancelled(tmp_path: Path) -> None:
    command = fake_cli(tmp_path, name="codex-hang", stdout="")
    (tmp_path / "codex-hang.py").write_text(
        "import time\ntime.sleep(30)\n",
        encoding="utf-8",
    )

    provider = codex_provider(command=command)
    request = specification_request()

    async def main() -> None:
        task = asyncio.ensure_future(provider.execute(request))
        await asyncio.sleep(1.5)
        assert await provider.cancel(request.request_id) is True
        response = await task

        assert response.success is False
        assert response.error_code == ErrorCode.PROCESS_CANCELLED.value

    asyncio.run(main())


def test_a_session_survives_a_failed_correction_attempt(tmp_path: Path) -> None:
    # The first run opens a session but returns prose, so a correction attempt
    # follows. Even when that attempt fails, the session must stay reportable.
    stdout = "\n".join(
        [
            json.dumps(
                {"type": "thread.started", "thread_id": "thread-persisted"},
            ),
            json.dumps(
                {
                    "type": "item.completed",
                    "item": {
                        "id": "1",
                        "type": "agent_message",
                        "text": "I cannot help.",
                    },
                }
            ),
        ]
    )
    provider = codex_provider(
        command=fake_cli(tmp_path, name="codex-session", stdout=stdout)
    )

    response = asyncio.run(provider.execute(specification_request()))

    assert response.success is False
    assert response.error_code == ErrorCode.MODEL_RESPONSE_INVALID.value
    assert response.metadata["session_id"] == "thread-persisted"


def test_cancelling_an_unknown_request_is_reported(tmp_path: Path) -> None:
    provider = codex_provider(command=fake_cli(tmp_path, name="codex-idle"))

    assert asyncio.run(provider.cancel(uuid4())) is False
