"""Role-based access control and HMAC-SHA256 webhook verification."""

import hashlib
import hmac
from dataclasses import dataclass
from typing import Literal

from fastapi import Header, HTTPException, status

from faultline.config import settings

Role = Literal["viewer", "operator", "approver", "admin"]

ROLE_HIERARCHY: dict[str, int] = {
    "viewer": 1,
    "operator": 2,
    "approver": 3,
    "admin": 4,
}


@dataclass(frozen=True)
class ActorContext:
    actor_id: str
    role: Role
    authenticated: bool


def resolve_actor(
    x_faultline_key: str | None = Header(default=None),
    x_faultline_role: str | None = Header(default=None),
    x_faultline_actor: str | None = Header(default=None),
) -> ActorContext:
    """Resolve caller role.

    In local dev (`require_api_key=False`), unauthenticated callers receive `operator`
    when no key is passed, UNLESS an invalid API key is explicitly provided (always 401).
    When `require_api_key=True`, a valid key is mandatory.
    """
    if x_faultline_key is not None:
        if not hmac.compare_digest(x_faultline_key, settings.api_key):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid X-Faultline-Key credential.",
            )
        requested_role = (x_faultline_role or "admin").lower()
        if requested_role not in ROLE_HIERARCHY:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported role '{requested_role}'.",
            )
        return ActorContext(
            actor_id=x_faultline_actor or "key-authenticated-user",
            role=requested_role,  # type: ignore[arg-type]
            authenticated=True,
        )

    if settings.require_api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing X-Faultline-Key header.",
        )

    # Local dev mode: allow explicit role testing via header, strictly capped at 'approver' (never admin)
    dev_role = (x_faultline_role or "approver").lower()
    if dev_role not in ROLE_HIERARCHY:
        dev_role = "viewer"
    if dev_role == "admin":
        dev_role = "approver"
    return ActorContext(
        actor_id=x_faultline_actor or "local-workbench-operator",
        role=dev_role,  # type: ignore[arg-type]
        authenticated=False,
    )


def require_role(actor: ActorContext, minimum_role: Role) -> None:
    if ROLE_HIERARCHY[actor.role] < ROLE_HIERARCHY[minimum_role]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Role '{actor.role}' lacks required '{minimum_role}' permission.",
        )


def compute_hmac_signature(payload_bytes: bytes, secret: str | None = None) -> str:
    key = (secret or settings.webhook_secret).encode("utf-8")
    digest = hmac.new(key, payload_bytes, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def verify_hmac_signature(
    payload_bytes: bytes,
    signature_header: str | None,
    secret: str | None = None,
) -> bool:
    if not signature_header:
        return False
    expected = compute_hmac_signature(payload_bytes, secret=secret)
    return hmac.compare_digest(expected, signature_header.strip())
