from __future__ import annotations

import hmac
import re
from dataclasses import dataclass

from fastapi import Depends, Header, HTTPException, Request, status

from agentopsplane.config import Credential


@dataclass(frozen=True)
class Principal:
    tenant_id: str
    subject: str
    roles: frozenset[str]


def get_principal(
    request: Request,
    x_agentopsplane_key: str = Header(..., alias="X-AgentOpsPlane-Key"),
) -> Principal:
    credentials: dict[str, Credential] = request.app.state.settings.credentials
    credential: Credential | None = None
    # Compare every configured key with constant-time comparisons rather than
    # exiting on the first match. This is a modest hardening, not a substitute
    # for a dedicated secret manager or an identity provider.
    for candidate, value in credentials.items():
        if hmac.compare_digest(candidate.encode(), x_agentopsplane_key.encode()):
            credential = value
    if credential is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid API key")
    return Principal(credential.tenant_id, credential.subject, credential.roles)


def require_admin(principal: Principal = Depends(get_principal)) -> Principal:
    if "admin" not in principal.roles:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin role required")
    return principal


def require_agent_or_admin(principal: Principal = Depends(get_principal)) -> Principal:
    if not ({"agent", "admin"} & principal.roles):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Agent or admin role required")
    return principal


_SECRET_PATTERNS = [
    re.compile(r"(?i)(authorization\s*:\s*bearer\s+)[^\s,;]+"),
    re.compile(r"(?i)(api[_-]?key\s*[:=]\s*)[A-Za-z0-9_./+=-]{8,}"),
    re.compile(r"(?i)(password\s*[:=]\s*)[^\s,;]+"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{12,}\b"),
]


def redact_text(value: str | None, max_chars: int = 2_000) -> str | None:
    if value is None:
        return None
    result = value[:max_chars]
    for pattern in _SECRET_PATTERNS:
        if pattern.pattern.startswith("\\bsk-"):
            result = pattern.sub("[REDACTED_SECRET]", result)
        else:
            result = pattern.sub(r"\1[REDACTED]", result)
    return result


def redact_value(value: object, max_chars: int = 2_000) -> object:
    """Best-effort recursive redaction for metadata and span attributes."""
    if isinstance(value, dict):
        cleaned: dict[str, object] = {}
        for key, item in value.items():
            normalized_key = str(key).lower().replace("-", "_")
            sensitive_names = {"authorization", "token", "password", "secret", "credential", "api_key"}
            sensitive_suffixes = (
                "_authorization", "_token", "_password", "_secret", "_credential", "_api_key"
            )
            sensitive = normalized_key in sensitive_names or normalized_key.endswith(sensitive_suffixes)
            cleaned[str(key)] = "[REDACTED]" if sensitive else redact_value(item, max_chars)
        return cleaned
    if isinstance(value, list):
        return [redact_value(item, max_chars) for item in value]
    if isinstance(value, tuple):
        return [redact_value(item, max_chars) for item in value]
    if isinstance(value, str):
        return redact_text(value, max_chars)
    return value
