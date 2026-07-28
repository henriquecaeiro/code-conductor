from enum import StrEnum, unique


@unique
class WorkflowStage(StrEnum):
    PRODUCT_OWNER = "product_owner"
    INVESTIGATION = "investigation"
    IMPLEMENTATION = "implementation"
    REVIEW = "review"
    FINAL_SUMMARY = "final_summary"


@unique
class WorkflowStatus(StrEnum):
    CREATED = "created"
    RUNNING = "running"
    WAITING_APPROVAL = "waiting_approval"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    ESCALATION_REQUIRED = "escalation_required"


@unique
class ReviewVerdict(StrEnum):
    APPROVED = "approved"
    REJECTED = "rejected"


@unique
class AgentRole(StrEnum):
    PRODUCT_OWNER = "product_owner"
    INVESTIGATOR = "investigator"
    IMPLEMENTER = "implementer"
    REVIEWER = "reviewer"


@unique
class AgentPermission(StrEnum):
    WEB_SEARCH = "web_search"
    FETCH_URL = "fetch_url"
    READ_REPOSITORY = "read_repository"
    SEARCH_REPOSITORY = "search_repository"
    READ_GIT_HISTORY = "read_git_history"
    RUN_DIAGNOSTIC_TESTS = "run_diagnostic_tests"
    RUN_TEST_SUITE = "run_test_suite"
    WRITE_CODE = "write_code"
    CREATE_TESTS = "create_tests"
    CREATE_WORKTREE = "create_worktree"
    REMOVE_WORKTREE = "remove_worktree"
    CREATE_COMMIT = "create_commit"
    PUSH_BRANCH = "push_branch"


@unique
class ApprovalType(StrEnum):
    SPECIFICATION = "specification"
    IMPLEMENTATION_PLAN = "implementation_plan"
    RELEASE = "release"
    COMMIT = "commit"
    PUSH = "push"


@unique
class ApprovalDecision(StrEnum):
    APPROVED = "approved"
    REJECTED = "rejected"


@unique
class WorkflowEventType(StrEnum):
    """The event vocabulary published on the run stream.

    Names are run-oriented because this is what an operator watches: a run,
    its steps, the provider decisions behind them, and the gates that stop it.
    """

    RUN_CREATED = "run_created"
    RUN_STARTED = "run_started"
    STEP_STARTED = "step_started"
    STEP_COMPLETED = "step_completed"
    PROVIDER_SELECTED = "provider_selected"
    MODEL_SELECTED = "model_selected"
    PROVIDER_PROCESS_STARTED = "provider_process_started"
    PROVIDER_OUTPUT_RECEIVED = "provider_output_received"
    AGENT_RESPONSE_VALIDATED = "agent_response_validated"
    COMMAND_STARTED = "command_started"
    COMMAND_FINISHED = "command_finished"
    TEST_STARTED = "test_started"
    TEST_FINISHED = "test_finished"
    ARTIFACT_CREATED = "artifact_created"
    REVIEW_APPROVED = "review_approved"
    REVIEW_REJECTED = "review_rejected"
    APPROVAL_REQUIRED = "approval_required"
    APPROVAL_APPROVED = "approval_approved"
    APPROVAL_REJECTED = "approval_rejected"
    RUN_PAUSED = "run_paused"
    RUN_RESUMED = "run_resumed"
    RUN_CANCELLED = "run_cancelled"
    RUN_FAILED = "run_failed"
    RUN_ESCALATED = "run_escalated"
    RUN_COMPLETED = "run_completed"


TERMINAL_EVENT_TYPES: frozenset[WorkflowEventType] = frozenset(
    {
        WorkflowEventType.RUN_COMPLETED,
        WorkflowEventType.RUN_FAILED,
        WorkflowEventType.RUN_CANCELLED,
    }
)


@unique
class StepStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@unique
class ApprovalStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


@unique
class HypothesisStatus(StrEnum):
    CONFIRMED = "confirmed"
    REJECTED = "rejected"
    UNRESOLVED = "unresolved"


@unique
class FileChangeType(StrEnum):
    CREATED = "created"
    MODIFIED = "modified"
    DELETED = "deleted"
    RENAMED = "renamed"


@unique
class TestStatus(StrEnum):
    PASSED = "passed"
    FAILED = "failed"
    SKIPPED = "skipped"
    ERROR = "error"


@unique
class AcceptanceCriterionStatus(StrEnum):
    PASSED = "passed"
    FAILED = "failed"


@unique
class ReviewFindingSeverity(StrEnum):
    BLOCKING = "blocking"
    NON_BLOCKING = "non_blocking"


@unique
class EventSourceType(StrEnum):
    SYSTEM = "system"
    USER = "user"
    AGENT = "agent"
    TOOL = "tool"


@unique
class ProviderName(StrEnum):
    MOCK = "mock"
    CURSOR = "cursor"
    CLAUDE = "claude"
    CODEX = "codex"


@unique
class ExecutionMode(StrEnum):
    AUTOMATIC = "automatic"
    CUSTOM = "custom"


@unique
class ReasoningEffort(StrEnum):
    AUTOMATIC = "automatic"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    MAX = "max"


@unique
class ModelTier(StrEnum):
    FAST = "fast"
    BALANCED = "balanced"
    REASONING = "reasoning"
    PREMIUM = "premium"


@unique
class ProviderSessionStatus(StrEnum):
    ACTIVE = "active"
    COMPLETED = "completed"
    EXPIRED = "expired"
    ABANDONED = "abandoned"


@unique
class ErrorCode(StrEnum):
    PROVIDER_NOT_INSTALLED = "provider_not_installed"
    PROVIDER_NOT_AUTHENTICATED = "provider_not_authenticated"
    PROVIDER_UNAVAILABLE = "provider_unavailable"
    PROVIDER_USAGE_LIMIT = "provider_usage_limit"
    MODEL_NOT_AVAILABLE = "model_not_available"
    MODEL_RESPONSE_INVALID = "model_response_invalid"
    MODEL_OUTPUT_TOO_LARGE = "model_output_too_large"
    PROCESS_TIMEOUT = "process_timeout"
    PROCESS_CANCELLED = "process_cancelled"
    PROCESS_EXIT_NON_ZERO = "process_exit_non_zero"
    PERMISSION_DENIED = "permission_denied"
    WORKTREE_CREATION_FAILED = "worktree_creation_failed"
    WORKTREE_DIRTY = "worktree_dirty"
    TEST_FAILURE = "test_failure"
    REVIEW_REJECTED = "review_rejected"
    HUMAN_APPROVAL_REQUIRED = "human_approval_required"
    BUDGET_EXCEEDED = "budget_exceeded"
    PREMIUM_APPROVAL_REQUIRED = "premium_approval_required"


@unique
class ArtifactType(StrEnum):
    USER_REQUEST = "user_request"
    TASK_SPECIFICATION = "task_specification"
    INVESTIGATION_REPORT = "investigation_report"
    IMPLEMENTATION_REPORT = "implementation_report"
    REVIEW_REPORT = "review_report"
    DIFF = "diff"
    COMMAND_OUTPUT = "command_output"
    TEST_OUTPUT = "test_output"
    FINAL_SUMMARY = "final_summary"
