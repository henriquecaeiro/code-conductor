"""Opt-in smoke tests that really call the installed provider CLIs.

These are excluded from the default suite because they spend the user's
subscription quota. Run them explicitly:

    pytest -m provider_smoke

Each provider reports one of the outcomes required by the delivery contract:
PASSED, SKIPPED_NOT_INSTALLED, SKIPPED_NOT_AUTHENTICATED, USAGE_LIMIT_REACHED
or FAILED. An unavailable provider is never reported as a success.
"""

import asyncio
from pathlib import Path
from uuid import uuid4

import pytest

from code_conductor.config import load_config
from code_conductor.domain.agents import AgentRequest, AgentResponse
from code_conductor.domain.enums import (
    AgentRole,
    ErrorCode,
    ProviderName,
    WorkflowStage,
)
from code_conductor.domain.providers import ProviderHealth
from code_conductor.providers import create_agent_provider
from code_conductor.providers.base import AgentProvider

pytestmark = pytest.mark.provider_smoke

SMOKE_PROVIDERS = (ProviderName.CODEX, ProviderName.CLAUDE, ProviderName.CURSOR)

# Deliberately tiny: a smoke test proves the integration works, not the model.
SMOKE_INSTRUCTION = (
    "A repository has a function `add(a, b)` that returns `a - b` instead of "
    "`a + b`, and one failing test. Produce the task specification for fixing "
    "it. Keep every field to one short sentence."
)


def health_of(provider: AgentProvider) -> ProviderHealth:
    return asyncio.run(provider.health_check())


def smoke_request(directory: Path) -> AgentRequest:
    return AgentRequest(
        workflow_id=uuid4(),
        role=AgentRole.PRODUCT_OWNER,
        stage=WorkflowStage.PRODUCT_OWNER,
        instruction=SMOKE_INSTRUCTION,
        expected_output_model="TaskSpecification",
        timeout_seconds=600,
        metadata={"working_directory": str(directory)},
    )


def skip_unless_usable(name: ProviderName, health: ProviderHealth) -> None:
    if not health.installed:
        pytest.skip(f"SKIPPED_NOT_INSTALLED: {name.value} is not on PATH.")

    if not health.authenticated:
        pytest.skip(
            f"SKIPPED_NOT_AUTHENTICATED: {name.value} has no signed-in session."
        )


def report(name: ProviderName, response: AgentResponse, health: ProviderHealth) -> None:
    """Turn a provider response into one of the required smoke outcomes."""
    if response.success:
        print(
            f"\nPASSED {name.value}: model={response.metadata.get('model')} "
            f"version={health.version} session={response.metadata.get('session_id')} "
            f"duration_ms={response.duration_ms} usage={response.metadata.get('usage')}"
        )
        return

    if response.error_code == ErrorCode.PROVIDER_USAGE_LIMIT.value:
        pytest.skip(f"USAGE_LIMIT_REACHED: {name.value} reported a plan limit.")

    if response.error_code == ErrorCode.PROVIDER_NOT_AUTHENTICATED.value:
        pytest.skip(f"SKIPPED_NOT_AUTHENTICATED: {name.value} rejected the session.")

    pytest.fail(
        f"FAILED {name.value}: {response.error_code} — {response.error_message}"
    )


@pytest.fixture(scope="module")
def fixture_repository(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A tiny throwaway project the smoke prompt can refer to."""
    directory = tmp_path_factory.mktemp("smoke-fixture")
    (directory / "calculator.py").write_text(
        "def add(a, b):\n    return a - b\n",
        encoding="utf-8",
    )
    (directory / "test_calculator.py").write_text(
        "from calculator import add\n\n\ndef test_add():\n    assert add(2, 3) == 5\n",
        encoding="utf-8",
    )

    return directory


@pytest.mark.parametrize("name", SMOKE_PROVIDERS, ids=lambda n: n.value)
def test_provider_health_is_reported(name: ProviderName) -> None:
    provider = create_agent_provider(name, config=load_config())
    health = health_of(provider)

    assert health.provider is name

    if not health.installed:
        pytest.skip(f"SKIPPED_NOT_INSTALLED: {name.value} is not on PATH.")

    assert health.version is not None
    assert health.executable is not None

    if not health.authenticated:
        pytest.skip(
            f"SKIPPED_NOT_AUTHENTICATED: {name.value} has no signed-in session."
        )

    # An authenticated installation must expose at least one confirmed model,
    # otherwise the router would have nothing safe to select.
    assert health.available_models


@pytest.mark.parametrize("name", SMOKE_PROVIDERS, ids=lambda n: n.value)
def test_provider_returns_a_validated_contract(
    name: ProviderName,
    fixture_repository: Path,
) -> None:
    provider = create_agent_provider(name, config=load_config())
    health = health_of(provider)
    skip_unless_usable(name, health)

    response = asyncio.run(provider.execute(smoke_request(fixture_repository)))
    report(name, response, health)

    assert response.output_model == "TaskSpecification"
    assert response.output is not None
    assert response.output["title"]
    assert response.output["acceptance_criteria"]
    assert response.metadata["provider"] == name.value
    assert response.metadata["model"]


@pytest.mark.parametrize("name", SMOKE_PROVIDERS, ids=lambda n: n.value)
def test_no_paid_api_key_is_required(name: ProviderName) -> None:
    """The CLIs must authenticate from their own session, not an API key."""
    import os

    provider = create_agent_provider(name, config=load_config())
    health = health_of(provider)
    skip_unless_usable(name, health)

    forbidden = ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "CURSOR_API_KEY")
    present = [variable for variable in forbidden if os.environ.get(variable)]

    assert not present, (
        f"{name.value} reported a healthy session while {present} are set; "
        "rerun with them unset to prove the subscription is what authenticates."
    )
