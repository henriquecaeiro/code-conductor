import pytest
from pydantic import ValidationError

from code_conductor.domain.enums import HypothesisStatus
from code_conductor.domain.investigation import (
    ImplementationStep,
    InvestigationEvidence,
    InvestigationHypothesis,
    InvestigationReport,
)


def create_evidence(
    evidence_id: str = "EV-001",
) -> InvestigationEvidence:
    return InvestigationEvidence(
        evidence_id=evidence_id,
        description="The query multiplies municipality records.",
        source="src/repositories/invoice_repository.py:82",
        command="python -m pytest tests/integration/test_invoices.py",
    )


def create_hypothesis(
    hypothesis_id: str = "HYP-001",
    *,
    status: HypothesisStatus = HypothesisStatus.CONFIRMED,
    evidence_ids: tuple[str, ...] = ("EV-001",),
) -> InvestigationHypothesis:
    return InvestigationHypothesis(
        hypothesis_id=hypothesis_id,
        description="The JOIN multiplies municipality records.",
        status=status,
        rationale="One row is returned for every related invoice.",
        evidence_ids=evidence_ids,
    )


def create_implementation_step(
    step_id: str = "STEP-001",
) -> ImplementationStep:
    return ImplementationStep(
        step_id=step_id,
        description="Consolidate invoice rows by municipality.",
        affected_files=(
            "src/repositories/invoice_repository.py",
            "tests/integration/test_invoices.py",
        ),
        verification="Run the invoice endpoint integration tests.",
    )


def create_investigation_report(
    *,
    evidence: tuple[InvestigationEvidence, ...] | None = None,
    hypotheses: tuple[InvestigationHypothesis, ...] | None = None,
    implementation_plan: tuple[ImplementationStep, ...] | None = None,
) -> InvestigationReport:
    resolved_evidence = evidence if evidence is not None else (create_evidence(),)
    resolved_hypotheses = (
        hypotheses if hypotheses is not None else (create_hypothesis(),)
    )
    resolved_plan = (
        implementation_plan
        if implementation_plan is not None
        else (create_implementation_step(),)
    )

    return InvestigationReport(
        summary=("The duplicate rows originate from the invoice repository query."),
        root_cause=(
            "The query joins every invoice to the municipality without "
            "consolidating the resulting rows."
        ),
        reproduction_steps=(
            "Create a municipality with two related invoices.",
            "Call the invoice endpoint.",
            "Observe duplicated municipality rows.",
        ),
        evidence=resolved_evidence,
        hypotheses=resolved_hypotheses,
        implementation_plan=resolved_plan,
        recommended_tests=(
            "Run the invoice repository unit tests.",
            "Run the duplicate municipality integration test.",
        ),
    )


def test_investigation_evidence_contains_verifiable_source() -> None:
    evidence = InvestigationEvidence(
        evidence_id="EV-001",
        description="  The query multiplies municipality records.  ",
        source="  src/repositories/invoice_repository.py:82  ",
        command="  python -m pytest tests/integration/test_invoices.py  ",
    )

    assert evidence.evidence_id == "EV-001"
    assert evidence.description == ("The query multiplies municipality records.")
    assert evidence.source == ("src/repositories/invoice_repository.py:82")
    assert evidence.command == ("python -m pytest tests/integration/test_invoices.py")


def test_investigation_evidence_rejects_invalid_identifier() -> None:
    with pytest.raises(ValidationError):
        InvestigationEvidence(
            evidence_id="EVIDENCE-1",
            description="The query multiplies records.",
            source="invoice_repository.py",
        )


def test_investigation_hypothesis_references_evidence() -> None:
    hypothesis = InvestigationHypothesis(
        hypothesis_id="HYP-001",
        description="The JOIN multiplies municipality records.",
        status=HypothesisStatus.CONFIRMED,
        rationale="One row is returned for every related invoice.",
        evidence_ids=("EV-001", "EV-002"),
    )

    assert hypothesis.status is HypothesisStatus.CONFIRMED
    assert hypothesis.evidence_ids == ("EV-001", "EV-002")


def test_implementation_step_describes_files_and_verification() -> None:
    step = ImplementationStep(
        step_id="STEP-001",
        description="Consolidate invoice rows by municipality.",
        affected_files=(
            "src/repositories/invoice_repository.py",
            "tests/integration/test_invoices.py",
        ),
        verification="Run the invoice endpoint integration tests.",
    )

    assert step.step_id == "STEP-001"
    assert step.affected_files == (
        "src/repositories/invoice_repository.py",
        "tests/integration/test_invoices.py",
    )
    assert step.verification == ("Run the invoice endpoint integration tests.")


def test_investigation_report_contains_consistent_result() -> None:
    report = create_investigation_report()

    assert report.evidence[0].evidence_id == "EV-001"
    assert report.hypotheses[0].status is HypothesisStatus.CONFIRMED
    assert report.implementation_plan[0].step_id == "STEP-001"

    payload = report.model_dump(mode="json")

    assert payload["hypotheses"][0]["status"] == "confirmed"
    assert payload["evidence"][0]["evidence_id"] == "EV-001"


def test_investigation_report_rejects_duplicate_evidence_ids() -> None:
    with pytest.raises(
        ValidationError,
        match="Duplicate evidence IDs",
    ):
        create_investigation_report(
            evidence=(
                create_evidence("EV-001"),
                create_evidence("EV-001"),
            ),
        )


def test_investigation_report_rejects_unknown_evidence_reference() -> None:
    with pytest.raises(
        ValidationError,
        match="references unknown evidence IDs",
    ):
        create_investigation_report(
            hypotheses=(
                create_hypothesis(
                    evidence_ids=("EV-999",),
                ),
            ),
        )


def test_investigation_report_requires_confirmed_hypothesis() -> None:
    with pytest.raises(
        ValidationError,
        match="at least one confirmed hypothesis",
    ):
        create_investigation_report(
            hypotheses=(
                create_hypothesis(
                    status=HypothesisStatus.REJECTED,
                ),
            ),
        )


def test_confirmed_hypothesis_requires_evidence_reference() -> None:
    with pytest.raises(
        ValidationError,
        match="must reference at least one evidence item",
    ):
        create_investigation_report(
            hypotheses=(
                create_hypothesis(
                    evidence_ids=(),
                ),
            ),
        )


def test_investigation_report_rejects_duplicate_hypothesis_ids() -> None:
    with pytest.raises(
        ValidationError,
        match="Duplicate hypothesis IDs",
    ):
        create_investigation_report(
            hypotheses=(
                create_hypothesis(
                    hypothesis_id="HYP-001",
                ),
                create_hypothesis(
                    hypothesis_id="HYP-001",
                    status=HypothesisStatus.REJECTED,
                ),
            ),
        )


def test_investigation_report_rejects_duplicate_step_ids() -> None:
    with pytest.raises(
        ValidationError,
        match="Duplicate implementation step IDs",
    ):
        create_investigation_report(
            implementation_plan=(
                create_implementation_step("STEP-001"),
                create_implementation_step("STEP-001"),
            ),
        )
