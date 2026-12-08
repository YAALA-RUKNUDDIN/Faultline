"""Tamper-evident SHA-256 hash-chained audit logging."""

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from faultline.models.db import AuditLogRow

GENESIS_HASH = "0" * 64


def _compute_entry_hash(
    *,
    event_id: str,
    workspace_id: str | None,
    actor: str,
    action: str,
    resource: str,
    details_json: str,
    prev_hash: str,
) -> str:
    # Canonical JSON array eliminates delimiter-collision ambiguity
    canonical = json.dumps(
        [
            event_id,
            workspace_id or "",
            actor,
            action,
            resource,
            details_json,
            prev_hash,
        ],
        separators=(",", ":"),
        ensure_ascii=True,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def append_audit_event(
    db: Session,
    *,
    actor: str,
    action: str,
    resource: str,
    workspace_id: str | None = None,
    details: dict[str, Any] | None = None,
) -> AuditLogRow:
    """Append an immutable hash-chained event to `audit_logs`."""
    last_row = db.execute(
        select(AuditLogRow).order_by(AuditLogRow.seq.desc()).limit(1)
    ).scalar_one_or_none()
    prev_hash = last_row.entry_hash if last_row else GENESIS_HASH

    event_id = f"aud-{uuid.uuid4().hex[:12]}"
    details_json = json.dumps(details or {}, sort_keys=True)
    entry_hash = _compute_entry_hash(
        event_id=event_id,
        workspace_id=workspace_id,
        actor=actor,
        action=action,
        resource=resource,
        details_json=details_json,
        prev_hash=prev_hash,
    )

    row = AuditLogRow(
        event_id=event_id,
        workspace_id=workspace_id,
        actor=actor,
        action=action,
        resource=resource,
        details_json=details_json,
        prev_hash=prev_hash,
        entry_hash=entry_hash,
        created_at=datetime.now(timezone.utc),
    )
    db.add(row)
    db.flush()
    return row


def verify_audit_chain(db: Session) -> dict[str, Any]:
    """Verify every link and SHA-256 digest in the audit log table."""
    rows = list(db.execute(select(AuditLogRow).order_by(AuditLogRow.seq.asc())).scalars())
    expected_prev = GENESIS_HASH

    for idx, row in enumerate(rows, start=1):
        if row.prev_hash != expected_prev:
            return {
                "valid": False,
                "checked_entries": idx,
                "broken_at_seq": row.seq,
                "reason": "prev_hash linkage mismatch",
            }
        recomputed = _compute_entry_hash(
            event_id=row.event_id,
            workspace_id=row.workspace_id,
            actor=row.actor,
            action=row.action,
            resource=row.resource,
            details_json=row.details_json,
            prev_hash=row.prev_hash,
        )
        if not row.entry_hash or row.entry_hash != recomputed:
            return {
                "valid": False,
                "checked_entries": idx,
                "broken_at_seq": row.seq,
                "reason": "entry_hash digest mismatch (tampered record)",
            }
        expected_prev = row.entry_hash

    return {
        "valid": True,
        "checked_entries": len(rows),
        "head_hash": expected_prev,
        "broken_at_seq": None,
        "reason": "chain intact" if rows else "empty chain (genesis state)",
    }
