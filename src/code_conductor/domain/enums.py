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
