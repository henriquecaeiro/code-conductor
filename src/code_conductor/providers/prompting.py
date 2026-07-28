import json

from code_conductor.domain.agents import AgentRequest
from code_conductor.domain.enums import AgentRole
from code_conductor.providers.registry import get_output_model

MAX_SCHEMA_CHARACTERS = 12_000

_ROLE_BRIEFS: dict[AgentRole, str] = {
    AgentRole.PRODUCT_OWNER: (
        "You are the Product Owner agent. Turn the request into a precise, "
        "testable specification. Do not modify files and do not run commands "
        "that change state."
    ),
    AgentRole.INVESTIGATOR: (
        "You are the Investigator agent. Inspect the repository, reproduce the "
        "problem and identify the root cause with evidence. You are read-only: "
        "never edit production files, never commit and never push."
    ),
    AgentRole.IMPLEMENTER: (
        "You are the Implementer agent. Implement only the approved scope inside "
        "the working directory you were given. Create or update tests and run "
        "them. Never create a commit and never push."
    ),
    AgentRole.REVIEWER: (
        "You are the Reviewer agent. Review the change against the acceptance "
        "criteria and look for regressions and security problems. Do not fix the "
        "code yourself: report findings instead. Never commit and never push."
    ),
}

_OUTPUT_DISCIPLINE = (
    "Reply with a single JSON object and nothing else. Do not wrap it in prose, "
    "do not add commentary before or after it, and do not include your reasoning. "
    "Report conclusions, evidence, commands and results only."
)


def output_schema_for(request: AgentRequest) -> dict[str, object]:
    """Return the JSON Schema the provider must satisfy for this request."""
    return get_output_model(request.expected_output_model).model_json_schema()


def _render_schema(request: AgentRequest) -> str:
    schema = json.dumps(output_schema_for(request), indent=2, sort_keys=True)

    if len(schema) > MAX_SCHEMA_CHARACTERS:
        return json.dumps(output_schema_for(request), sort_keys=True)

    return schema


def _render_context(request: AgentRequest) -> str:
    sections: list[str] = []

    for key in sorted(request.metadata):
        if not key.endswith("_json"):
            continue

        value = request.metadata[key]
        if isinstance(value, str) and value:
            label = key.removesuffix("_json").replace("_", " ").title()
            sections.append(f"{label} (JSON):\n{value}")

    if not sections:
        return ""

    return "\n\n## Handoff context\n\n" + "\n\n".join(sections)


def build_agent_prompt(request: AgentRequest) -> str:
    """Build the full prompt sent to a CLI provider for an agent request."""
    return (
        f"{_ROLE_BRIEFS[request.role]}\n\n"
        f"## Task\n\n{request.instruction}"
        f"{_render_context(request)}\n\n"
        f"## Required output\n\n"
        f"Return a JSON object that validates against this JSON Schema for "
        f"{request.expected_output_model}:\n\n"
        f"{_render_schema(request)}\n\n"
        f"{_OUTPUT_DISCIPLINE}"
    )


def build_repair_prompt(request: AgentRequest, *, error: str) -> str:
    """Build the single follow-up prompt allowed after an invalid response."""
    return (
        "Your previous reply did not satisfy the required contract.\n\n"
        f"Validation error:\n{error}\n\n"
        f"Return a corrected JSON object for {request.expected_output_model} that "
        f"validates against the schema you were given.\n\n"
        f"{_OUTPUT_DISCIPLINE}"
    )
