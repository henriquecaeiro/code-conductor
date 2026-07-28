import re
from abc import abstractmethod
from dataclasses import dataclass, field, replace
from pathlib import Path
from uuid import UUID

from code_conductor.config.schema import ProviderSettings
from code_conductor.domain.agents import AgentRequest, AgentResponse
from code_conductor.domain.enums import ErrorCode, ProviderName, ReasoningEffort
from code_conductor.domain.providers import (
    ProviderCapabilities,
    ProviderHealth,
    ProviderUsage,
)
from code_conductor.providers.base import AgentProvider
from code_conductor.providers.json_output import extract_json_object
from code_conductor.providers.permissions import PermissionProfile, profile_for
from code_conductor.providers.process import (
    CancellationToken,
    ExecutableNotFoundError,
    ProcessResult,
    build_argv,
    run_process,
)
from code_conductor.providers.prompting import build_agent_prompt, build_repair_prompt
from code_conductor.providers.registry import (
    OutputModelMismatchError,
    OutputValidationError,
    UnknownOutputModelError,
    validate_output,
)

_AUTHENTICATION_PATTERNS = (
    re.compile(r"not\s+logged\s+in", re.IGNORECASE),
    re.compile(r"please\s+run\s+/?login", re.IGNORECASE),
    re.compile(r"\bunautheni?ticated\b", re.IGNORECASE),
    re.compile(r"\bauthentication\s+(?:failed|required)\b", re.IGNORECASE),
    re.compile(r"\b401\b"),
)

_USAGE_LIMIT_PATTERNS = (
    re.compile(r"\brate[\s_-]?limit", re.IGNORECASE),
    re.compile(r"\busage\s+limit", re.IGNORECASE),
    re.compile(r"\bquota\b", re.IGNORECASE),
    re.compile(r"\btoo\s+many\s+requests\b", re.IGNORECASE),
    re.compile(r"\bout\s+of\s+credits?\b", re.IGNORECASE),
    re.compile(r"\binsufficient\s+credits?\b", re.IGNORECASE),
    re.compile(r"\b429\b"),
)

_MODEL_PATTERNS = (
    re.compile(r"\bunknown\s+model\b", re.IGNORECASE),
    re.compile(r"\bmodel\s+not\s+(?:found|available|supported)\b", re.IGNORECASE),
    re.compile(r"\binvalid\s+model\b", re.IGNORECASE),
)

_PERMISSION_PATTERNS = (
    re.compile(r"\bpermission\s+denied\b", re.IGNORECASE),
    re.compile(r"\bnot\s+permitted\b", re.IGNORECASE),
    re.compile(r"\baccess\s+denied\b", re.IGNORECASE),
    re.compile(r"\b403\b"),
)


def _matches(patterns: tuple[re.Pattern[str], ...], text: str) -> bool:
    return any(pattern.search(text) for pattern in patterns)


@dataclass(frozen=True)
class CliExecution:
    """Provider-neutral view of one CLI run."""

    message_text: str = ""
    session_id: str | None = None
    usage: ProviderUsage | None = None
    reported_error: str | None = None
    turns: int = 0


@dataclass(frozen=True)
class CliInvocation:
    """Everything needed to launch one CLI run."""

    arguments: tuple[str, ...]
    stdin_data: str | None = None
    working_directory: Path | None = None
    cleanup_paths: tuple[Path, ...] = field(default_factory=tuple)


class CliAgentProvider(AgentProvider):
    """Shared plumbing for providers backed by a locally installed CLI."""

    def __init__(self, settings: ProviderSettings) -> None:
        self._settings = settings
        self._cancellations: dict[UUID, CancellationToken] = {}

    @property
    def name(self) -> ProviderName:
        return self._settings.name

    @property
    def settings(self) -> ProviderSettings:
        return self._settings

    @property
    def command(self) -> str:
        return self._settings.command

    # ------------------------------------------------------------------
    # Hooks implemented by each concrete CLI provider.
    # ------------------------------------------------------------------

    @abstractmethod
    def version_arguments(self) -> tuple[str, ...]:
        """Return the arguments that print the CLI version."""

    @abstractmethod
    def authentication_arguments(self) -> tuple[str, ...]:
        """Return the arguments that report the local authentication state."""

    @abstractmethod
    def parse_authentication(self, result: ProcessResult) -> bool:
        """Decide whether the authentication probe proved a usable session."""

    @abstractmethod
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
        """Translate a provider-neutral request into CLI arguments."""

    @abstractmethod
    def parse_execution(self, result: ProcessResult, *, model: str) -> CliExecution:
        """Extract the agent message, session and usage from CLI output."""

    def capabilities(self) -> ProviderCapabilities:
        """Return the features this CLI family supports."""
        return ProviderCapabilities()

    def parse_version(self, result: ProcessResult) -> str | None:
        """Extract a version string from the version probe output."""
        text = (result.stdout or result.stderr).strip()

        if not text:
            return None

        return text.splitlines()[0].strip()[:200] or None

    # ------------------------------------------------------------------
    # Concrete behaviour shared by every CLI provider.
    # ------------------------------------------------------------------

    async def discover_capabilities(self) -> ProviderCapabilities:
        return self.capabilities()

    def executable_path(self) -> str | None:
        """Resolve the CLI on PATH, returning None when it is not installed."""
        try:
            argv = build_argv(self.command, ())
        except ExecutableNotFoundError:
            return None

        return argv[-1]

    async def health_check(self) -> ProviderHealth:
        executable = self.executable_path()

        if executable is None:
            return ProviderHealth(
                provider=self.name,
                installed=False,
                authenticated=False,
                capabilities=self.capabilities(),
                limitations=(f"Command {self.command!r} was not found on PATH.",),
            )

        version_result = await self._run(self.version_arguments(), timeout_seconds=60)
        auth_result = await self._run(
            self.authentication_arguments(), timeout_seconds=60
        )
        authenticated = self.parse_authentication(auth_result)

        limitations: list[str] = []
        if not authenticated:
            limitations.append(
                f"No authenticated session. Sign in with the {self.command!r} CLI."
            )

        if not self._settings.allowed_models:
            limitations.append(
                "No model identifier has been confirmed for this installation yet."
            )

        return ProviderHealth(
            provider=self.name,
            installed=True,
            authenticated=authenticated,
            version=self.parse_version(version_result),
            executable=executable,
            capabilities=self.capabilities(),
            available_models=self._settings.allowed_models if authenticated else (),
            limitations=tuple(limitations),
        )

    async def cancel(self, request_id: UUID) -> bool:
        token = self._cancellations.get(request_id)

        if token is None:
            return False

        token.cancel()
        return True

    async def execute(self, request: AgentRequest) -> AgentResponse:
        return await self._execute(request, resume_session_id=None)

    async def resume(self, session_id: str, request: AgentRequest) -> AgentResponse:
        if not self.capabilities().supports_resume:
            return await super().resume(session_id, request)

        return await self._execute(request, resume_session_id=session_id)

    # ------------------------------------------------------------------

    def resolve_model(self, request: AgentRequest) -> str | None:
        """Pick the model for a request, honouring the allowlist."""
        requested = request.metadata.get("model")

        if isinstance(requested, str) and requested:
            if (
                self._settings.allowed_models
                and requested not in self._settings.allowed_models
            ):
                raise ModelNotAllowedError(
                    f"Model {requested!r} is not allowed for provider "
                    f"{self.name.value!r}."
                )

            return requested

        return self._settings.default_model

    def working_directory_for(self, request: AgentRequest) -> Path | None:
        """Read the working directory a request pinned, when it provided one."""
        directory = request.metadata.get("working_directory")

        if isinstance(directory, str) and directory:
            return Path(directory)

        return None

    def reasoning_effort_for(self, request: AgentRequest) -> ReasoningEffort:
        """Resolve only canonical effort values before an adapter builds argv."""
        value = request.metadata.get("reasoning_effort")
        if value is None:
            return ReasoningEffort.AUTOMATIC
        if not isinstance(value, str):
            raise UnsupportedReasoningEffortError(
                "Reasoning effort must be a canonical string."
            )
        try:
            return ReasoningEffort(value)
        except ValueError as error:
            raise UnsupportedReasoningEffortError(
                f"Reasoning effort {value!r} is not supported."
            ) from error

    async def _run(
        self,
        arguments: tuple[str, ...],
        *,
        timeout_seconds: float,
        stdin_data: str | None = None,
        working_directory: Path | None = None,
        cancellation: CancellationToken | None = None,
    ) -> ProcessResult:
        argv = build_argv(self.command, arguments)

        return await run_process(
            argv,
            cwd=working_directory,
            timeout_seconds=timeout_seconds,
            stdin_data=stdin_data,
            cancellation=cancellation,
        )

    def classify_error(
        self,
        result: ProcessResult,
        execution: CliExecution | None = None,
    ) -> ErrorCode:
        """Map a CLI outcome onto a stable error code."""
        if result.cancelled:
            return ErrorCode.PROCESS_CANCELLED

        if result.timed_out:
            return ErrorCode.PROCESS_TIMEOUT

        haystack = "\n".join(
            part
            for part in (
                result.stdout,
                result.stderr,
                execution.reported_error if execution is not None else None,
            )
            if part
        )

        if _matches(_AUTHENTICATION_PATTERNS, haystack):
            return ErrorCode.PROVIDER_NOT_AUTHENTICATED

        if _matches(_USAGE_LIMIT_PATTERNS, haystack):
            return ErrorCode.PROVIDER_USAGE_LIMIT

        if _matches(_MODEL_PATTERNS, haystack):
            return ErrorCode.MODEL_NOT_AVAILABLE

        if _matches(_PERMISSION_PATTERNS, haystack):
            return ErrorCode.PERMISSION_DENIED

        if result.exit_code != 0:
            return ErrorCode.PROCESS_EXIT_NON_ZERO

        return ErrorCode.MODEL_RESPONSE_INVALID

    def normalize_response(
        self,
        request: AgentRequest,
        *,
        output: dict[str, object] | None,
        duration_ms: int,
        model: str | None,
        execution: CliExecution | None = None,
        error_code: ErrorCode | None = None,
        error_message: str | None = None,
    ) -> AgentResponse:
        """Build the contract-shaped response every provider must return."""
        metadata: dict[str, object] = {
            "provider": self.name.value,
            "model": model,
        }

        if execution is not None:
            if execution.session_id is not None:
                metadata["session_id"] = execution.session_id

            if execution.usage is not None:
                metadata["usage"] = execution.usage.model_dump(mode="json")

            if execution.turns:
                metadata["turns"] = execution.turns

        if error_code is not None:
            return AgentResponse(
                request_id=request.request_id,
                workflow_id=request.workflow_id,
                role=request.role,
                success=False,
                duration_ms=duration_ms,
                error_code=error_code.value,
                error_message=error_message or error_code.value,
                metadata=metadata,  # type: ignore[arg-type]
            )

        return AgentResponse(
            request_id=request.request_id,
            workflow_id=request.workflow_id,
            role=request.role,
            success=True,
            output_model=request.expected_output_model,
            output=output,  # type: ignore[arg-type]
            duration_ms=duration_ms,
            metadata=metadata,  # type: ignore[arg-type]
        )

    async def _execute(
        self,
        request: AgentRequest,
        *,
        resume_session_id: str | None,
    ) -> AgentResponse:
        token = CancellationToken()
        self._cancellations[request.request_id] = token

        try:
            return await self._execute_with_repair(
                request,
                resume_session_id=resume_session_id,
                token=token,
            )
        except (ModelNotAllowedError, UnsupportedReasoningEffortError) as error:
            return self.normalize_response(
                request,
                output=None,
                duration_ms=0,
                model=None,
                error_code=ErrorCode.MODEL_NOT_AVAILABLE,
                error_message=str(error),
            )
        except ExecutableNotFoundError as error:
            return self.normalize_response(
                request,
                output=None,
                duration_ms=0,
                model=None,
                error_code=ErrorCode.PROVIDER_NOT_INSTALLED,
                error_message=str(error),
            )
        finally:
            self._cancellations.pop(request.request_id, None)

    async def _execute_with_repair(
        self,
        request: AgentRequest,
        *,
        resume_session_id: str | None,
        token: CancellationToken,
    ) -> AgentResponse:
        model = self.resolve_model(request)
        permissions = profile_for(request.role)
        working_directory = self.working_directory_for(request)

        prompt = build_agent_prompt(request)
        elapsed_ms = 0
        session_id = resume_session_id

        # One correction attempt is allowed for an unparseable or invalid
        # payload; anything beyond that is reported as an invalid response.
        for attempt in range(2):
            invocation = self.build_invocation(
                request,
                prompt=prompt,
                model=model,
                permissions=permissions,
                working_directory=working_directory,
                resume_session_id=session_id,
            )

            result = await self._run(
                invocation.arguments,
                timeout_seconds=request.timeout_seconds,
                stdin_data=invocation.stdin_data,
                working_directory=invocation.working_directory or working_directory,
                cancellation=token,
            )
            self._cleanup(invocation)
            elapsed_ms += result.duration_ms

            execution = self.parse_execution(result, model=model or "")

            if execution.session_id is not None:
                session_id = execution.session_id
            elif session_id is not None:
                # A correction attempt continues the same provider session, so
                # the id stays reportable even when that attempt fails.
                execution = replace(execution, session_id=session_id)

            if not result.succeeded or execution.reported_error:
                code = self.classify_error(result, execution)
                return self.normalize_response(
                    request,
                    output=None,
                    duration_ms=elapsed_ms,
                    model=model,
                    execution=execution,
                    error_code=code,
                    error_message=self._error_message(result, execution, code),
                )

            payload = extract_json_object(execution.message_text)

            if payload is None:
                failure = "The provider reply did not contain a JSON object."
            else:
                try:
                    validated = validate_output(
                        expected_model_name=request.expected_output_model,
                        output_model_name=request.expected_output_model,
                        output=payload,
                    )
                except (
                    OutputValidationError,
                    OutputModelMismatchError,
                    UnknownOutputModelError,
                ) as error:
                    failure = str(error)
                else:
                    return self.normalize_response(
                        request,
                        output=validated.model_dump(mode="json"),
                        duration_ms=elapsed_ms,
                        model=model,
                        execution=execution,
                    )

            if attempt == 0 and self.capabilities().supports_resume:
                prompt = build_repair_prompt(request, error=failure)
                continue

            return self.normalize_response(
                request,
                output=None,
                duration_ms=elapsed_ms,
                model=model,
                execution=execution,
                error_code=ErrorCode.MODEL_RESPONSE_INVALID,
                error_message=failure[:2_000],
            )

        raise AssertionError("The execution loop must always return a response.")

    def _cleanup(self, invocation: CliInvocation) -> None:
        for path in invocation.cleanup_paths:
            path.unlink(missing_ok=True)

    def _error_message(
        self,
        result: ProcessResult,
        execution: CliExecution,
        code: ErrorCode,
    ) -> str:
        if execution.reported_error:
            return execution.reported_error[:2_000]

        detail = (result.stderr or result.stdout).strip()

        if detail:
            return detail[:2_000]

        return f"{code.value} (exit code {result.exit_code})"


class ModelNotAllowedError(ValueError):
    """Raised when a request asks for a model outside the provider allowlist."""


class UnsupportedReasoningEffortError(ValueError):
    """Raised before argv construction for a non-canonical effort."""
