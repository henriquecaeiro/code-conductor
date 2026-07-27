import json
from typing import Any

_FENCE = "```"


def _candidate_blocks(text: str) -> list[str]:
    """Yield fenced code blocks, longest last, so the richest one wins."""
    blocks: list[str] = []
    remainder = text

    while _FENCE in remainder:
        _, _, after_open = remainder.partition(_FENCE)
        block, fence, remainder = after_open.partition(_FENCE)

        if not fence:
            break

        _, newline, body = block.partition("\n")
        blocks.append(body if newline else block)

    return blocks


def _balanced_objects(text: str) -> list[str]:
    """Extract top-level ``{...}`` spans, ignoring braces inside strings."""
    objects: list[str] = []
    depth = 0
    start = -1
    in_string = False
    escaped = False

    for index, character in enumerate(text):
        if in_string:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == '"':
                in_string = False
            continue

        if character == '"':
            in_string = True
        elif character == "{":
            if depth == 0:
                start = index
            depth += 1
        elif character == "}":
            if depth > 0:
                depth -= 1
                if depth == 0 and start >= 0:
                    objects.append(text[start : index + 1])

    return objects


def _as_object(payload: str) -> dict[str, Any] | None:
    try:
        parsed = json.loads(payload)
    except (json.JSONDecodeError, ValueError):
        return None

    if isinstance(parsed, dict):
        return parsed

    return None


def extract_json_object(text: str) -> dict[str, Any] | None:
    """Recover the JSON object a model intended to return, or report failure."""
    if not text or not text.strip():
        return None

    direct = _as_object(text.strip())
    if direct is not None:
        return direct

    for block in reversed(_candidate_blocks(text)):
        parsed = _as_object(block.strip())
        if parsed is not None:
            return parsed

    for candidate in reversed(_balanced_objects(text)):
        parsed = _as_object(candidate)
        if parsed is not None:
            return parsed

    return None
