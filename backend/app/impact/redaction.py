import re
from typing import Any, Tuple

_SENSITIVE_KEY_TOKENS = (
    "password",
    "passwd",
    "pwd",
    "secret",
    "token",
    "private_key",
    "api_key",
    "access_key",
    "secret_key",
    "client_secret",
    "connection_string",
    "credentials",
    "auth_token",
    "bearer",
    "ssh_key",
    "pem",
)

_SENSITIVE_VALUE_PATTERNS = (
    re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bghp_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bsk-[A-Za-z0-9\-_]{20,}\b"),
    re.compile(r"\bxox[baprs]-[A-Za-z0-9\-]{10,}\b"),
    re.compile(r"\b(?:postgres|postgresql|mysql|mongodb|redis|amqp)://[^:\s]+:[^@\s]+@", re.IGNORECASE),
    re.compile(r'["\'](?:password|secret|api_key|access_key|secret_key|token|private_key)["\']\s*:\s*["\'][^"\']+["\']', re.IGNORECASE),
)

REDACTED_PLACEHOLDER = "[REDACTED]"


def is_sensitive_path(path: str) -> bool:
    lower = path.lower()
    segments = re.split(r"[\.\[\]]+", lower)
    for seg in segments:
        if not seg:
            continue
        for token in _SENSITIVE_KEY_TOKENS:
            if token in seg:
                return True
    return False


def contains_sensitive_value(value: Any) -> bool:
    if isinstance(value, str):
        return any(p.search(value) for p in _SENSITIVE_VALUE_PATTERNS)
    if isinstance(value, dict):
        return any(
            is_sensitive_path(str(k)) or contains_sensitive_value(v)
            for k, v in value.items()
        )
    if isinstance(value, list):
        return any(contains_sensitive_value(item) for item in value)
    return False


def redact_value(path: str, value: Any) -> Tuple[Any, bool]:
    """Return (sanitized_value, was_redacted) using best-effort static redaction."""
    if value is None:
        return None, False
    if is_sensitive_path(path):
        return REDACTED_PLACEHOLDER, True
    if isinstance(value, str):
        if any(p.search(value) for p in _SENSITIVE_VALUE_PATTERNS):
            return REDACTED_PLACEHOLDER, True
        return value, False
    if isinstance(value, dict):
        out = {}
        any_redacted = False
        for k, v in value.items():
            child_path = f"{path}.{k}" if path else str(k)
            sanitized, r = redact_value(child_path, v)
            out[k] = sanitized
            any_redacted = any_redacted or r
        return out, any_redacted
    if isinstance(value, list):
        out_list = []
        any_redacted = False
        for idx, item in enumerate(value):
            child_path = f"{path}[{idx}]"
            sanitized, r = redact_value(child_path, item)
            out_list.append(sanitized)
            any_redacted = any_redacted or r
        return out_list, any_redacted
    return value, False
