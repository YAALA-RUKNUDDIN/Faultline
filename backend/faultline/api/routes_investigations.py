"""Multi-agent investigation, checkpoint recovery, and W3C PROV-AGENT routes."""

import json
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from faultline.agents.orchestrator import execute_investigation
from faultline.models.db import (
    AgentCheckpointRow,
    AgentMessageRow,
    InvestigationRow,
    ProvRecordRow,
    get_db,
)
from faultline.security.auth import ActorContext, require_role, resolve_actor

router = APIRouter(tags=["investigations"])


class StartInvestigationRequest(BaseModel):
    llm_mode: Literal["auto", "gemini", "deterministic"] = "deterministic"
    inject_crash_after_step: str | None = None
    inject_llm_failure: bool = False


class ResumeInvestigationRequest(BaseModel):
    llm_mode: Literal["auto", "gemini", "deterministic"] = "deterministic"
    inject_llm_failure: bool = False


def _serialize_investigation(db: Session, inv: InvestigationRow) -> dict[str, Any]:
    checkpoints = list(
        db.execute(
            select(AgentCheckpointRow)
            .where(AgentCheckpointRow.investigation_id == inv.id)
            .order_by(AgentCheckpointRow.step_order.asc())
        ).scalars()
    )
    messages = list(
        db.execute(
            select(AgentMessageRow)
            .where(AgentMessageRow.investigation_id == inv.id)
            .order_by(AgentMessageRow.created_at.asc())
        ).scalars()
    )
    prov = db.get(ProvRecordRow, inv.id)
    return {
        "id": inv.id,
        "workspace_id": inv.workspace_id,
        "status": inv.status,
        "current_step": inv.current_step,
        "llm_mode_used": inv.llm_mode_used,
        "llm_telemetry": json.loads(inv.llm_telemetry_json or "[]"),
        "root_cause_service": inv.root_cause_service,
        "confidence": inv.confidence,
        "summary": json.loads(inv.summary_json or "{}"),
        "postmortem_markdown": inv.postmortem_markdown,
        "error_message": inv.error_message,
        "created_at": inv.created_at.isoformat() if inv.created_at else None,
        "checkpoints": [
            {
                "id": cp.id,
                "step_name": cp.step_name,
                "step_order": cp.step_order,
                "agent_name": cp.agent_name,
                "status": cp.status,
                "created_at": cp.created_at.isoformat() if cp.created_at else None,
            }
            for cp in checkpoints
        ],
        "messages": [
            {
                "id": m.id,
                "sender": m.sender,
                "recipient": m.recipient,
                "message_type": m.message_type,
                "content": json.loads(m.content_json or "{}"),
            }
            for m in messages
        ],
        "provenance": json.loads(prov.prov_json) if prov else None,
    }


@router.post("/api/workspaces/{workspace_id}/investigate")
def start_investigation(
    workspace_id: str,
    body: StartInvestigationRequest,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(resolve_actor),
) -> dict[str, Any]:
    require_role(actor, "operator")
    try:
        inv = execute_investigation(
            db,
            workspace_id=workspace_id,
            actor=actor.actor_id,
            llm_mode=body.llm_mode,
            inject_crash_after_step=body.inject_crash_after_step,
            inject_llm_failure=body.inject_llm_failure,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return _serialize_investigation(db, inv)


@router.post("/api/investigations/{investigation_id}/resume")
def resume_investigation(
    investigation_id: str,
    body: ResumeInvestigationRequest,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(resolve_actor),
) -> dict[str, Any]:
    require_role(actor, "operator")
    inv = db.get(InvestigationRow, investigation_id)
    if not inv:
        raise HTTPException(status_code=404, detail=f"Investigation '{investigation_id}' not found.")
    if inv.status == "completed":
        raise HTTPException(
            status_code=409,
            detail=f"Investigation '{investigation_id}' is already completed.",
        )
    inv = execute_investigation(
        db,
        workspace_id=inv.workspace_id,
        actor=actor.actor_id,
        llm_mode=body.llm_mode,
        inject_llm_failure=body.inject_llm_failure,
        existing_investigation_id=investigation_id,
    )
    return _serialize_investigation(db, inv)


@router.get("/api/workspaces/{workspace_id}/investigations")
def list_workspace_investigations(
    workspace_id: str, db: Session = Depends(get_db)
) -> list[dict[str, Any]]:
    rows = list(
        db.execute(
            select(InvestigationRow)
            .where(InvestigationRow.workspace_id == workspace_id)
            .order_by(InvestigationRow.created_at.desc())
        ).scalars()
    )
    return [_serialize_investigation(db, r) for r in rows]


@router.get("/api/investigations/{investigation_id}")
def get_investigation(investigation_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    inv = db.get(InvestigationRow, investigation_id)
    if not inv:
        raise HTTPException(status_code=404, detail="Investigation not found.")
    return _serialize_investigation(db, inv)


@router.get("/api/investigations/{investigation_id}/provenance")
def get_investigation_provenance(
    investigation_id: str, db: Session = Depends(get_db)
) -> dict[str, Any]:
    prov = db.get(ProvRecordRow, investigation_id)
    if not prov:
        raise HTTPException(status_code=404, detail="Provenance record not found.")
    return json.loads(prov.prov_json)
