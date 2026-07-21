import pytest
from pydantic import ValidationError

from code_conductor.domain.enums import HypothesisStatus
from code_conductor.domain.investigation import (
    ImplementationStep,
    InvestigationEvidence,
    InvestigationHypothesis,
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
