import re
from re import Match, Pattern

REDACTED = "[REDACTED]"

_SECRET_NAME = (
    r"(?:api[_-]?key|apikey|secret|token|password|passwd|credential|"
    r"authorization|auth[_-]?token|access[_-]?token|refresh[_-]?token|"
    r"id[_-]?token|session[_-]?token|client[_-]?secret|private[_-]?key|"
    r"cookie|set-cookie)"
)

_PATTERNS: tuple[tuple[Pattern[str], str], ...] = (
    # Bearer/Basic credentials in headers or command lines.
    (
        re.compile(r"\b(Bearer|Basic)\s+[A-Za-z0-9._\-+/=]{8,}", re.IGNORECASE),
        r"\1 " + REDACTED,
    ),
    # Well-known vendor key formats.
    (re.compile(r"\bsk-ant-[A-Za-z0-9._\-]{8,}"), REDACTED),
    (re.compile(r"\bsk-[A-Za-z0-9._\-]{16,}"), REDACTED),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{16,}"), REDACTED),
    # JSON Web Tokens.
    (
        re.compile(r"\bey[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"),
        REDACTED,
    ),
    # "name": "value" and name=value forms for secret-like names.
    (
        re.compile(
            rf'("{_SECRET_NAME}"\s*:\s*")[^"]+(")',
            re.IGNORECASE,
        ),
        r"\1" + REDACTED + r"\2",
    ),
    (
        re.compile(
            rf"\b({_SECRET_NAME})\s*[=:]\s*(\"[^\"]*\"|'[^']*'|[^\s,;}}]+)",
            re.IGNORECASE,
        ),
        r"\1=" + REDACTED,
    ),
)

_CREDENTIAL_PATH = re.compile(
    r"[^\s\"']*[/\\](?:\.credentials\.json|auth\.json|credentials\.json|\.netrc)",
    re.IGNORECASE,
)

# Deliberately not anchored to the start of a line: a secret assignment is just
# as dangerous quoted inside an error message or a command line as it is on its
# own line.
_ENV_ASSIGNMENT = re.compile(
    r"(?<![A-Za-z0-9_])([A-Z][A-Z0-9_]{2,})\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s,;]+)",
)

_ENV_SECRET_NAME = re.compile(
    r"(KEY|SECRET|TOKEN|PASSWORD|PASSWD|CREDENTIAL|AUTH|COOKIE|SESSION)$",
)


def _redact_env_assignment(match: Match[str]) -> str:
    name = match.group(1)

    if _ENV_SECRET_NAME.search(name) is None:
        return match.group(0)

    return f"{name}={REDACTED}"


def redact_secrets(text: str) -> str:
    """Remove credentials from provider output before it is stored or logged."""
    if not text:
        return text

    redacted = text

    for pattern, replacement in _PATTERNS:
        redacted = pattern.sub(replacement, redacted)

    redacted = _ENV_ASSIGNMENT.sub(_redact_env_assignment, redacted)
    redacted = _CREDENTIAL_PATH.sub(REDACTED, redacted)

    return redacted


def truncate(text: str, *, limit: int) -> str:
    """Shorten captured output while stating how much content was dropped."""
    if limit < 0:
        raise ValueError("limit must be greater than or equal to zero.")

    if len(text) <= limit:
        return text

    dropped = len(text) - limit

    return f"{text[:limit]}\n[truncated {dropped} characters]"


def sanitize_output(text: str, *, limit: int = 20_000) -> str:
    """Redact credentials and bound the size of captured provider output."""
    marker = "\n[truncated "
    sanitized = redact_secrets(text)

    if len(sanitized) <= limit:
        return sanitized

    return truncate(sanitized, limit=max(limit - len(marker) - 30, 0))
