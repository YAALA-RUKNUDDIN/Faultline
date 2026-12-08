"""Governance, HITL approvals, hash-chained audit logs, and webhook routes."""

import json
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from faultline.automation.approvals import decide_approval
from faultline.automation.webhooks import process_inbound_webhook
from faultline.config import settings
from faultline.models.db import ApprovalRequestRow, AuditLogRow, get_db
from faultline.security.audit import verify_audit_chain
from faultline.security.auth import ActorContext, require_role, resolve_actor

router = APIRouter(tags=["governance"])


class DecideApprovalBody(BaseModel):
    decision: Literal["approve", "reject"]
    note: str = ""


@router.get("/api/workspaces/{workspace_id}/approvals")
def list_approvals(workspace_id: str, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = list(
        db.execute(
            select(ApprovalRequestRow)
            .where(ApprovalRequestRow.workspace_id == workspace_id)
            .order_by(ApprovalRequestRow.created_at.desc())
        ).scalars()
    )
    return [
        {
            "id": r.id,
            "workspace_id": r.workspace_id,
            "investigation_id": r.investigation_id,
            "status": r.status,
            "title": r.title,
            "rationale": r.rationale,
            "unified_diff": r.unified_diff,
            "optimization": json.loads(r.optimization_json or "{}"),
            "reviewer": r.reviewer,
            "review_note": r.review_note,
            "created_at": r.created_at.isoformat() if r.created_at else None,
            "decided_at": r.decided_at.isoformat() if r.decided_at else None,
        }
        for r in rows
    ]


@router.post("/api/approvals/{approval_id}/decide")
def post_approval_decision(
    approval_id: str,
    body: DecideApprovalBody,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(resolve_actor),
) -> dict[str, Any]:
    require_role(actor, "approver")
    try:
        return decide_approval(
            db,
            approval_id=approval_id,
            decision=body.decision,
            reviewer=actor.actor_id,
            note=body.note,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/api/audit-logs")
def list_audit_logs(
    limit: int = Query(default=50, ge=1, le=500),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = list(
        db.execute(select(AuditLogRow).order_by(AuditLogRow.seq.desc()).limit(limit)).scalars()
    )
    return [
        {
            "seq": r.seq,
            "event_id": r.event_id,
            "workspace_id": r.workspace_id,
            "actor": r.actor,
            "action": r.action,
            "resource": r.resource,
            "details": json.loads(r.details_json or "{}"),
            "prev_hash": r.prev_hash,
            "entry_hash": r.entry_hash,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


@router.get("/api/audit-logs/verify")
def verify_audit_log_chain(db: Session = Depends(get_db)) -> dict[str, Any]:
    return verify_audit_chain(db)


@router.post("/api/webhooks/incident")
async def inbound_incident_webhook(
    request: Request,
    x_faultline_signature: str | None = Header(default=None),
    x_idempotency_key: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    raw_body = await request.body()
    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Malformed webhook JSON.") from exc

    ws_id = str(payload.get("workspace_id", ""))
    event_type = str(payload.get("event_type", "alert.fired"))
    idem_key = x_idempotency_key or str(payload.get("idempotency_key", ""))
    if not ws_id or not idem_key:
        raise HTTPException(
            status_code=400,
            detail="Webhook requires workspace_id and idempotency_key (or X-Idempotency-Key).",
        )

    try:
        return process_inbound_webhook(
            db,
            raw_body=raw_body,
            signature_header=x_faultline_signature,
            idempotency_key=idem_key,
            workspace_id=ws_id,
            event_type=event_type,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/api/webhooks/outbound-sink")
def read_outbound_sink(limit: int = Query(default=20, ge=1, le=200)) -> list[dict[str, Any]]:
    sink = settings.webhook_sink_path
    if not sink.exists():
        return []
    lines = [ln.strip() for ln in sink.read_text(encoding="utf-8").splitlines() if ln.strip()]
    return [json.loads(ln) for ln in lines[-limit:]][::-1]
