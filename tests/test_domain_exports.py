from code_conductor import domain


def test_domain_package_exposes_public_contracts() -> None:
    expected_exports = {
        "AcceptanceCriterion",
        "AcceptanceCriterionReview",
        "AcceptanceCriterionStatus",
        "AgentPermission",
        "AgentRequest",
        "AgentResponse",
        "AgentRole",
        "ApprovalDecision",
        "ApprovalRecord",
        "ApprovalRequest",
        "ApprovalType",
        "ArtifactReference",
        "ArtifactType",
        "CommandExecution",
        "DomainModel",
        "EventSourceType",
        "FileChange",
        "FileChangeType",
        "FinalSummary",
        "HypothesisStatus",
        "ImplementationReport",
        "ImplementationStep",
        "InvestigationEvidence",
        "InvestigationHypothesis",
        "InvestigationReport",
        "ReviewFinding",
        "ReviewFindingSeverity",
        "ReviewReport",
        "ReviewVerdict",
        "TaskSpecification",
        "TestExecution",
        "TestStatus",
        "WorkflowEvent",
        "WorkflowEventType",
        "WorkflowStage",
        "WorkflowState",
        "WorkflowStatus",
    }

    assert set(domain.__all__) == expected_exports

    for export_name in expected_exports:
        assert getattr(domain, export_name) is not None
