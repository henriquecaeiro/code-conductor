import pytest

from code_conductor.providers.redaction import (
    REDACTED,
    redact_secrets,
    sanitize_output,
    truncate,
)

SECRETS = (
    "Authorization: Bearer abcdefghijklmnop1234567890",
    "sk-ant-api03-abcdefghijklmnopqrstuvwxyz",
    "sk-proj-abcdefghijklmnopqrstuvwxyz123456",
    "ghp_abcdefghijklmnopqrstuvwxyz1234",
    "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dBjftJeZ4CVPmB92K27uhbUJU1p1r",
    '"access_token": "ya29.averylongopaquetokenvalue"',
    '"refresh_token": "1//0abcdefghijklmnopqrstuvwxyz"',
    "CURSOR_API_KEY=super-secret-value",
    "OPENAI_API_KEY=sk-not-a-real-key-value-here",
    "ANTHROPIC_API_KEY=anthropic-secret",
    "Cookie: session=abc123def456",
    "password: hunter2hunter2",
)


@pytest.mark.parametrize("secret", SECRETS)
def test_secrets_never_survive_redaction(secret: str) -> None:
    redacted = redact_secrets(secret)

    assert REDACTED in redacted


def test_the_secret_value_itself_is_removed() -> None:
    redacted = redact_secrets("CURSOR_API_KEY=super-secret-value")

    assert "super-secret-value" not in redacted
    assert "CURSOR_API_KEY" in redacted


def test_bearer_tokens_are_removed_but_the_header_is_kept() -> None:
    redacted = redact_secrets("Authorization: Bearer abcdefghijklmnop1234567890")

    assert "abcdefghijklmnop1234567890" not in redacted
    assert "Authorization" in redacted


def test_a_bare_bearer_token_is_removed() -> None:
    redacted = redact_secrets("retrying with Bearer abcdefghijklmnop1234567890 header")

    assert "abcdefghijklmnop1234567890" not in redacted
    assert "Bearer" in redacted


def test_credential_paths_are_removed() -> None:
    redacted = redact_secrets(
        r"reading C:\Users\someone\.claude\.credentials.json failed"
    )

    assert ".credentials.json" not in redacted


def test_ordinary_output_is_untouched() -> None:
    output = "Ran 12 tests in 0.4s\nAll checks passed!\nexit code 0"

    assert redact_secrets(output) == output


def test_non_secret_environment_variables_are_kept() -> None:
    output = "PYTHONPATH=/srv/app\nLANG=en_US.UTF-8"

    assert redact_secrets(output) == output


def test_empty_output_is_supported() -> None:
    assert redact_secrets("") == ""


def test_truncate_reports_dropped_characters() -> None:
    truncated = truncate("x" * 100, limit=10)

    assert truncated.startswith("x" * 10)
    assert "truncated 90 characters" in truncated


def test_truncate_keeps_short_text() -> None:
    assert truncate("short", limit=100) == "short"


def test_truncate_rejects_a_negative_limit() -> None:
    with pytest.raises(ValueError, match="greater than or equal to zero"):
        truncate("text", limit=-1)


def test_sanitize_bounds_the_output_size() -> None:
    sanitized = sanitize_output("y" * 5_000, limit=100)

    assert len(sanitized) < 500
    assert "truncated" in sanitized


def test_sanitize_redacts_before_truncating() -> None:
    payload = "ANTHROPIC_API_KEY=secret-value-here\n" + ("z" * 5_000)

    sanitized = sanitize_output(payload, limit=200)

    assert "secret-value-here" not in sanitized
    assert REDACTED in sanitized


def test_a_secret_assignment_inside_a_sentence_is_redacted() -> None:
    # An assignment quoted inside an error message is exactly as dangerous as
    # one on its own line, and used to survive because the pattern was anchored.
    redacted = redact_secrets(
        "RuntimeError: boom ANTHROPIC_API_KEY=super-secret-value while running"
    )

    assert "super-secret-value" not in redacted
    assert REDACTED in redacted
    assert "RuntimeError" in redacted


def test_a_secret_assignment_in_a_command_line_is_redacted() -> None:
    redacted = redact_secrets("env OPENAI_API_KEY=sk-abc123 codex exec --json")

    assert "sk-abc123" not in redacted
    assert "codex exec --json" in redacted


def test_ordinary_uppercase_assignments_survive() -> None:
    output = "MAX_RETRIES=3 and TIMEOUT_SECONDS=900"

    assert redact_secrets(output) == output
