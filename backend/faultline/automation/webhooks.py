"""Inbound HMAC-verified idempotent webhooks and local outbound sink adapter."""

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from faultline.agents.orchestrator import execute_investigation
from faultline.config import settings
from faultline.models.db import WebhookEventRow
from faultline.security.audit import append_audit_event
from faultline.security.auth import verify_hmac_signature


def emit_outbound_webhook_event(
    *,
    event_type: str,
    workspace_id: str,
    payload: dict[str, Any],
    sink_path: Path | None = None,
) -> dict[str, Any]:
    """Write structured outbound automation notification to local JSONL sink adapter."""
    target = sink_path or settings.webhook_sink_path
    target.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "event_type": event_type,
        "workspace_id": workspace_id,
        "payload": payload,
        "delivery_mode": "local_sink_adapter",
    }
    with target.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record) + "\n")
    return record


def process_inbound_webhook(
    db: Session,
    *,
    raw_body: bytes,
    signature_header: str | None,
    idempotency_key: str,
    workspace_id: str,
    event_type: str,
) -> dict[str, Any]:
    """Validate HMAC signature, enforce idempotency, and trigger investigation."""
    if not verify_hmac_signature(raw_body, signature_header):
        raise PermissionError("Invalid X-Faultline-Signature HMAC digest.")

    existing = db.get(WebhookEventRow, idempotency_key)
    if existing:
        return {
            "status": "duplicate_ignored",
            "idempotency_key": idempotency_key,
            "investigation_id": existing.investigation_id,
        }

    payload_sha = hashlib.sha256(raw_body).hexdigest()
    inv = execute_investigation(
        db,
        workspace_id=workspace_id,
        actor=f"webhook:{event_type}",
        llm_mode="deterministic",
    )

    row = WebhookEventRow(
        idempotency_key=idempotency_key,
        workspace_id=workspace_id,
        event_type=event_type,
        payload_sha256=payload_sha,
        investigation_id=inv.id,
        status="processed",
    )
    db.add(row)
    append_audit_event(
        db,
        actor=f"webhook:{event_type}",
        action="webhook.triggered_investigation",
        resource=f"investigation:{inv.id}",
        workspace_id=workspace_id,
        details={"idempotency_key": idempotency_key},
    )
    db.commit()
    return {
        "status": "accepted",
        "idempotency_key": idempotency_key,
        "investigation_id": inv.id,
        "root_cause_service": inv.root_cause_service,
    }
