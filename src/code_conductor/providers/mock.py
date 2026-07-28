import asyncio
from enum import StrEnum
from uuid import UUID

from code_conductor.domain.agents import AgentRequest, AgentResponse
from code_conductor.domain.enums import AgentRole, ProviderName, WorkflowStage
from code_conductor.domain.providers import ProviderCapabilities, ProviderHealth
from code_conductor.providers.base import AgentProvider
from code_conductor.providers.registry import (
    OutputModelMismatchError,
    OutputValidationError,
    UnknownOutputModelError,
    validate_output,
)

MOCK_PROVIDER_VERSION = "1.0.0"
MOCK_MODEL = "mock-deterministic"


class MockScenario(StrEnum):
    SUCCESS = "success"
    PROVIDER_ERROR = "provider_error"
    TIMEOUT = "timeout"
    INVALID_JSON = "invalid_json"
    INCORRECT_OUTPUT_MODEL = "incorrect_output_model"
    REVIEW_APPROVED = "review_approved"
    REVIEW_REJECTED = "review_rejected"
    CANCELLED = "cancelled"


class MockAgentProvider(AgentProvider):
    """Deterministic offline provider for workflow development and tests."""

    def __init__(
        self,
        *,
        scenario: MockScenario | str = MockScenario.SUCCESS,
        delay_seconds: float = 0,
    ) -> None:
        self._scenario = MockScenario(scenario)

        if delay_seconds < 0:
            raise ValueError("delay_seconds must be greater than or equal to zero.")

        self._delay_seconds = delay_seconds
        self._active_cancellations: dict[UUID, asyncio.Event] = {}

    @property
    def name(self) -> ProviderName:
        return ProviderName.MOCK

    async def discover_capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            supports_json_output=True,
            supports_cancellation=True,
            supports_working_directory=False,
        )

    async def health_check(self) -> ProviderHealth:
        return ProviderHealth(
            provider=ProviderName.MOCK,
            installed=True,
            authenticated=True,
            version=MOCK_PROVIDER_VERSION,
            capabilities=await self.discover_capabilities(),
            available_models=(MOCK_MODEL,),
            limitations=(
                "Responses are deterministic fixtures and never reach an AI service.",
            ),
        )

    async def cancel(self, request_id: UUID) -> bool:
        cancellation = self._active_cancellations.get(request_id)
        if cancellation is None:
            return False

        cancellation.set()
        return True

    async def execute(self, request: AgentRequest) -> AgentResponse:
        cancellation = asyncio.Event()
        self._active_cancellations[request.request_id] = cancellation

        try:
            scenario = self._scenario_for(request)
            delay_seconds = self._delay_for(request)

            if scenario is MockScenario.PROVIDER_ERROR:
                return self._failure(
                    request,
                    error_code="provider_error",
                    error_message="The mock provider simulated an execution error.",
                )

            if scenario is MockScenario.TIMEOUT:
                return self._failure(
                    request,
                    error_code="provider_timeout",
                    error_message="The mock provider simulated a timeout.",
                    duration_ms=request.timeout_seconds * 1_000,
                )

            if scenario is MockScenario.INVALID_JSON:
                return self._failure(
                    request,
                    error_code="invalid_json",
                    error_message="The mock provider returned invalid JSON output.",
                    raw_output_artifact_id="mock-invalid-json-output",
                )

            if scenario is MockScenario.CANCELLED:
                return self._cancelled(request)

            delay_result = await self._wait_for_delay(
                request=request,
                cancellation=cancellation,
                delay_seconds=delay_seconds,
            )
            if delay_result == "cancelled":
                return self._cancelled(request)
            if delay_result == "timeout":
                return self._failure(
                    request,
                    error_code="provider_timeout",
                    error_message="The mock provider exceeded the request timeout.",
                    duration_ms=request.timeout_seconds * 1_000,
                )

            if scenario is MockScenario.INCORRECT_OUTPUT_MODEL:
                output_model_name = self._different_output_model(request)
            else:
                output_model_name = self._output_model_for(request)

            output = self._output_for(
                output_model_name,
                attempt=request.attempt,
                review_rejected=scenario is MockScenario.REVIEW_REJECTED,
            )

            try:
                validated_output = validate_output(
                    expected_model_name=request.expected_output_model,
                    output_model_name=output_model_name,
                    output=output,
                )
            except OutputModelMismatchError as error:
                return self._failure(
                    request,
                    error_code="output_model_mismatch",
                    error_message=str(error),
                )
            except UnknownOutputModelError as error:
                return self._failure(
                    request,
                    error_code="unknown_output_model",
                    error_message=str(error),
                )
            except OutputValidationError as error:
                return self._failure(
                    request,
                    error_code="invalid_output",
                    error_message=str(error),
                )

            return AgentResponse(
                request_id=request.request_id,
                workflow_id=request.workflow_id,
                role=request.role,
                success=True,
                output_model=output_model_name,
                output=validated_output.model_dump(mode="json"),
                duration_ms=int(delay_seconds * 1_000),
                raw_output_artifact_id="mock-agent-output",
                metadata={"provider": self.name, "scenario": scenario.value},
            )
        finally:
            self._active_cancellations.pop(request.request_id, None)

    def _scenario_for(self, request: AgentRequest) -> MockScenario:
        scenario = request.metadata.get("mock_scenario", self._scenario.value)
        if not isinstance(scenario, str):
            raise ValueError("metadata.mock_scenario must be a string.")
        return MockScenario(scenario)

    def _delay_for(self, request: AgentRequest) -> float:
        delay_seconds = request.metadata.get("mock_delay_seconds", self._delay_seconds)
        if isinstance(delay_seconds, bool) or not isinstance(
            delay_seconds, int | float
        ):
            raise ValueError("metadata.mock_delay_seconds must be a number.")
        if delay_seconds < 0:
            raise ValueError("metadata.mock_delay_seconds cannot be negative.")
        return float(delay_seconds)

    async def _wait_for_delay(
        self,
        *,
        request: AgentRequest,
        cancellation: asyncio.Event,
        delay_seconds: float,
    ) -> str | None:
        if delay_seconds == 0:
            return "cancelled" if cancellation.is_set() else None

        elapsed_limit = min(delay_seconds, float(request.timeout_seconds))
        loop = asyncio.get_running_loop()
        deadline = loop.time() + elapsed_limit

        while True:
            remaining_seconds = deadline - loop.time()
            if remaining_seconds <= 0:
                return "timeout" if delay_seconds > request.timeout_seconds else None

            try:
                await asyncio.wait_for(
                    cancellation.wait(),
                    timeout=remaining_seconds,
                )
                return "cancelled"
            except TimeoutError:
                # Some event loops can wake up slightly before their scheduled
                # timeout. Recheck the deadline so the configured delay is met.
                continue

    def _output_model_for(self, request: AgentRequest) -> str:
        output_models = {
            (AgentRole.PRODUCT_OWNER, WorkflowStage.PRODUCT_OWNER): (
                "TaskSpecification"
            ),
            (AgentRole.PRODUCT_OWNER, WorkflowStage.FINAL_SUMMARY): "FinalSummary",
            (AgentRole.INVESTIGATOR, WorkflowStage.INVESTIGATION): (
                "InvestigationReport"
            ),
            (AgentRole.IMPLEMENTER, WorkflowStage.IMPLEMENTATION): (
                "ImplementationReport"
            ),
            (AgentRole.REVIEWER, WorkflowStage.REVIEW): "ReviewReport",
        }
        return output_models[(request.role, request.stage)]

    def _different_output_model(self, request: AgentRequest) -> str:
        for model_name in ("ReviewReport", "TaskSpecification"):
            if model_name != request.expected_output_model:
                return model_name
        return "ImplementationReport"

    def _output_for(
        self,
        model_name: str,
        *,
        attempt: int,
        review_rejected: bool,
    ) -> dict[str, object]:
        outputs = {
            "TaskSpecification": _task_specification(),
            "InvestigationReport": _investigation_report(),
            "ImplementationReport": _implementation_report(attempt=attempt),
            "ReviewReport": _review_report(
                attempt=attempt,
                rejected=review_rejected,
            ),
            "FinalSummary": _final_summary(attempt=attempt),
        }
        return outputs[model_name]

    def _failure(
        self,
        request: AgentRequest,
        *,
        error_code: str,
        error_message: str,
        duration_ms: int = 0,
        raw_output_artifact_id: str | None = None,
    ) -> AgentResponse:
        return AgentResponse(
            request_id=request.request_id,
            workflow_id=request.workflow_id,
            role=request.role,
            success=False,
            duration_ms=duration_ms,
            raw_output_artifact_id=raw_output_artifact_id,
            error_code=error_code,
            error_message=error_message,
            metadata={"provider": self.name, "scenario": self._scenario.value},
        )

    def _cancelled(self, request: AgentRequest) -> AgentResponse:
        return self._failure(
            request,
            error_code="cancelled",
            error_message="The mock provider execution was cancelled.",
        )


def _task_specification() -> dict[str, object]:
    return {
        "title": "Add deterministic agent provider",
        "objective": "Provide offline structured responses for every workflow role.",
        "context": "The workflow needs a provider-independent backend test double.",
        "constraints": ["Do not call external AI services."],
        "acceptance_criteria": [
            {
                "criterion_id": "AC-001",
                "description": "The provider returns a validated task specification.",
                "verification": (
                    "Execute a product owner request with the mock provider."
                ),
            }
        ],
        "out_of_scope": ["Connecting an external model provider."],
    }


def _investigation_report() -> dict[str, object]:
    return {
        "summary": "The workflow needs a deterministic provider for offline testing.",
        "root_cause": "No provider implementation currently executes agent requests.",
        "reproduction_steps": ["Submit an agent request without a provider."],
        "evidence": [
            {
                "evidence_id": "EV-001",
                "description": "Only provider-independent contracts are available.",
                "source": "src/code_conductor/domain/agents.py",
            }
        ],
        "hypotheses": [
            {
                "hypothesis_id": "HYP-001",
                "description": "A mock provider can unblock backend workflow tests.",
                "status": "confirmed",
                "rationale": "It returns predictable output without external services.",
                "evidence_ids": ["EV-001"],
            }
        ],
        "implementation_plan": [
            {
                "step_id": "STEP-001",
                "description": "Implement the mock provider and output validation.",
                "affected_files": ["src/code_conductor/providers/mock.py"],
                "verification": "Run the provider unit tests.",
            }
        ],
        "recommended_tests": ["Validate each role output against its Pydantic model."],
    }


def _implementation_report(*, attempt: int) -> dict[str, object]:
    return {
        "summary": "Implemented deterministic mock execution and response validation.",
        "attempt": attempt,
        "changed_files": [
            {
                "path": "src/code_conductor/providers/mock.py",
                "change_type": "created",
                "description": "Adds deterministic provider responses.",
            }
        ],
        "commands": [
            {
                "command_id": "CMD-001",
                "command": "python -m pytest tests",
                "exit_code": 0,
                "duration_ms": 120,
            }
        ],
        "tests": [
            {
                "test_id": "TST-001",
                "name": "provider unit tests",
                "command_id": "CMD-001",
                "status": "passed",
                "passed": 8,
            }
        ],
        "diff_artifact_id": "mock-diff-001",
        "notes": ["No external provider was invoked."],
    }


def _review_report(*, attempt: int, rejected: bool) -> dict[str, object]:
    criterion_status = "failed" if rejected else "passed"
    report: dict[str, object] = {
        "summary": (
            "The implementation was reviewed against the mock acceptance criteria."
        ),
        "implementation_attempt": attempt,
        "verdict": "rejected" if rejected else "approved",
        "reviewed_diff_artifact_id": "mock-diff-001",
        "acceptance_criteria": [
            {
                "criterion_id": "AC-001",
                "status": criterion_status,
                "details": (
                    "A blocking issue was intentionally simulated."
                    if rejected
                    else "The deterministic response validates successfully."
                ),
            }
        ],
        "findings": [],
        "commands": [
            {
                "command_id": "CMD-001",
                "command": "python -m pytest tests",
                "exit_code": 0,
                "duration_ms": 120,
            }
        ],
        "tests": [
            {
                "test_id": "TST-001",
                "name": "provider unit tests",
                "command_id": "CMD-001",
                "status": "passed",
                "passed": 8,
            }
        ],
        "notes": [],
    }
    return report


def _final_summary(*, attempt: int) -> dict[str, object]:
    return {
        "summary": "The deterministic provider workflow completed successfully.",
        "outcome": "All mock outputs were validated without contacting an AI service.",
        "implementation_attempt": attempt,
        "changed_files": ["src/code_conductor/providers/mock.py"],
        "tests_summary": "The mock provider tests completed successfully.",
        "artifact_ids": ["mock-diff-001", "mock-agent-output"],
        "notes": ["This is deterministic test data."],
    }
