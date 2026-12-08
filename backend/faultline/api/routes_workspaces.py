"""Workspace, seed scenario, and multimodal artifact routes."""

import hashlib
import json
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from faultline.config import settings
from faultline.engine.drift import analyze_drift
from faultline.ingestion.diagram_parser import parse_diagram
from faultline.ingestion.iac_parser import parse_iac_yaml
from faultline.ingestion.policy_parser import parse_policy_yaml
from faultline.ingestion.telemetry_parser import parse_telemetry_jsonl
from faultline.models.db import (
    ArtifactRow,
    DriftReportRow,
    TopologySnapshotRow,
    WorkspaceRow,
    get_db,
)
from faultline.security.audit import append_audit_event
from faultline.security.auth import ActorContext, require_role, resolve_actor

router = APIRouter(prefix="/api/workspaces", tags=["workspaces"])


class CreateWorkspaceRequest(BaseModel):
    name: str
    description: str = ""
    iac_yaml: str
    policy_yaml: str = ""
    telemetry_jsonl: str = ""
    diagram_svg: str = ""


@router.get("")
def list_workspaces(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = list(db.execute(select(WorkspaceRow).order_by(WorkspaceRow.created_at.asc())).scalars())
    out = []
    for r in rows:
        latest_drift = db.execute(
            select(DriftReportRow)
            .where(DriftReportRow.workspace_id == r.id)
            .order_by(DriftReportRow.created_at.desc())
            .limit(1)
        ).scalar_one_or_none()
        out.append(
            {
                "id": r.id,
                "name": r.name,
                "scenario_key": r.scenario_key,
                "description": r.description,
                "latest_drift_score": latest_drift.drift_score if latest_drift else 0.0,
                "has_png_diagram": bool(r.diagram_path and Path(r.diagram_path).exists()),
                "has_svg_diagram": bool(r.diagram_svg_path and Path(r.diagram_svg_path).exists()),
            }
        )
    return out


@router.get("/{workspace_id}")
def get_workspace_detail(workspace_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    ws = db.get(WorkspaceRow, workspace_id)
    if not ws:
        raise HTTPException(status_code=404, detail=f"Workspace '{workspace_id}' not found.")

    snap = db.execute(
        select(TopologySnapshotRow)
        .where(TopologySnapshotRow.workspace_id == workspace_id)
        .order_by(TopologySnapshotRow.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()

    latest_drift = db.execute(
        select(DriftReportRow)
        .where(DriftReportRow.workspace_id == workspace_id)
        .order_by(DriftReportRow.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()

    artifacts = list(
        db.execute(select(ArtifactRow).where(ArtifactRow.workspace_id == workspace_id)).scalars()
    )
    threats: list[dict[str, Any]] = []
    for art in artifacts:
        threats.extend(json.loads(art.threats_json or "[]"))

    tel_lines: list[dict[str, Any]] = []
    if ws.telemetry_path and Path(ws.telemetry_path).exists():
        raw_tel = Path(ws.telemetry_path).read_text(encoding="utf-8")
        spans, _, parsed_threats = parse_telemetry_jsonl(raw_tel)
        tel_lines = [s.model_dump() for s in spans[:40]]
        if parsed_threats and not threats:
            threats = [t.model_dump(mode="json") for t in parsed_threats]

    return {
        "id": ws.id,
        "name": ws.name,
        "scenario_key": ws.scenario_key,
        "description": ws.description,
        "iac_yaml": ws.iac_yaml,
        "policy_yaml": ws.policy_yaml,
        "diagram_png_url": f"/api/workspaces/{ws.id}/diagram.png" if ws.diagram_path else None,
        "diagram_svg_url": f"/api/workspaces/{ws.id}/diagram.svg" if ws.diagram_svg_path else None,
        "topology": {
            "blueprint": json.loads(snap.blueprint_json) if snap else {},
            "iac": json.loads(snap.iac_json) if snap else {},
            "runtime": json.loads(snap.runtime_json) if snap else {},
            "policy": json.loads(snap.policy_json) if snap else {},
        },
        "drift_report": json.loads(latest_drift.report_json) if latest_drift else None,
        "threats": threats,
        "telemetry_sample": tel_lines,
        "artifacts": [
            {
                "id": a.id,
                "artifact_type": a.artifact_type,
                "filename": a.filename,
                "sha256": a.sha256,
            }
            for a in artifacts
        ],
    }


@router.get("/{workspace_id}/diagram.png")
def get_workspace_png(workspace_id: str, db: Session = Depends(get_db)):
    ws = db.get(WorkspaceRow, workspace_id)
    if not ws or not ws.diagram_path or not Path(ws.diagram_path).exists():
        raise HTTPException(status_code=404, detail="Diagram PNG not found.")
    return FileResponse(ws.diagram_path, media_type="image/png")


@router.get("/{workspace_id}/diagram.svg")
def get_workspace_svg(workspace_id: str, db: Session = Depends(get_db)):
    ws = db.get(WorkspaceRow, workspace_id)
    if not ws or not ws.diagram_svg_path or not Path(ws.diagram_svg_path).exists():
        raise HTTPException(status_code=404, detail="Diagram SVG not found.")
    return FileResponse(
        ws.diagram_svg_path,
        media_type="image/svg+xml",
        headers={"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox"},
    )


@router.post("")
def create_custom_workspace(
    body: CreateWorkspaceRequest,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(resolve_actor),
) -> dict[str, Any]:
    require_role(actor, "operator")
    ws_id = f"ws-custom-{uuid.uuid4().hex[:8]}"
    ws_dir = settings.artifacts_dir / ws_id
    ws_dir.mkdir(parents=True, exist_ok=True)

    svg_path = ""
    if body.diagram_svg.strip():
        p = ws_dir / "blueprint.svg"
        p.write_text(body.diagram_svg, encoding="utf-8")
        svg_path = str(p)

    tel_path = ""
    if body.telemetry_jsonl.strip():
        p = ws_dir / "telemetry.jsonl"
        p.write_text(body.telemetry_jsonl, encoding="utf-8")
        tel_path = str(p)

    policy_yaml = body.policy_yaml.strip() or (
        "slo_target_availability: 0.99\nmax_p99_latency_ms: 450.0\nmax_retry_amplification: 4.0\n"
    )
    ws = WorkspaceRow(
        id=ws_id,
        name=body.name,
        scenario_key="custom",
        description=body.description,
        iac_yaml=body.iac_yaml,
        policy_yaml=policy_yaml,
        diagram_svg_path=svg_path,
        telemetry_path=tel_path,
    )
    db.add(ws)
    db.flush()

    try:
        bp = parse_diagram(svg_path=Path(svg_path) if svg_path else None)
        iac = parse_iac_yaml(ws.iac_yaml)
        pol = parse_policy_yaml(ws.policy_yaml)
        _, rt, threats = parse_telemetry_jsonl(body.telemetry_jsonl)
        dr = analyze_drift(workspace_id=ws_id, blueprint=bp, iac=iac, runtime=rt, policy=pol)
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=f"Invalid workspace artifact format: {exc}") from exc

    db.add(
        TopologySnapshotRow(
            id=f"snap-{uuid.uuid4().hex[:10]}",
            workspace_id=ws_id,
            blueprint_json=bp.model_dump_json(),
            iac_json=iac.model_dump_json(),
            runtime_json=rt.model_dump_json(),
            policy_json=pol.model_dump_json(),
        )
    )
    db.add(
        DriftReportRow(
            id=f"dr-{uuid.uuid4().hex[:10]}",
            workspace_id=ws_id,
            report_json=dr.model_dump_json(),
            drift_score=dr.drift_score,
        )
    )
    append_audit_event(
        db,
        actor=actor.actor_id,
        action="workspace.created",
        resource=f"workspace:{ws_id}",
        workspace_id=ws_id,
        details={"threats_detected": len(threats), "drift_score": dr.drift_score},
    )
    db.commit()
    return {"id": ws_id, "drift_score": dr.drift_score, "threats_detected": len(threats)}


@router.post("/{workspace_id}/upload-diagram")
async def upload_diagram_artifact(
    workspace_id: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(resolve_actor),
) -> dict[str, Any]:
    require_role(actor, "operator")
    ws = db.get(WorkspaceRow, workspace_id)
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace not found.")

    raw = await file.read(5 * 1024 * 1024 + 1)
    if len(raw) > 5 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Diagram exceeds 5 MiB size limit.")
    ws_dir = settings.artifacts_dir / workspace_id
    ws_dir.mkdir(parents=True, exist_ok=True)
    ext = Path(file.filename or "diagram.png").suffix.lower()
    if ext not in (".png", ".svg"):
        raise HTTPException(status_code=400, detail="Only .png or .svg diagrams are supported.")

    dest = ws_dir / f"uploaded{ext}"
    dest.write_bytes(raw)
    if ext == ".png":
        ws.diagram_path = str(dest)
    else:
        ws.diagram_svg_path = str(dest)

    bp = parse_diagram(
        png_path=Path(ws.diagram_path) if ws.diagram_path else None,
        svg_path=Path(ws.diagram_svg_path) if ws.diagram_svg_path else None,
    )
    db.add(
        ArtifactRow(
            id=f"art-{uuid.uuid4().hex[:10]}",
            workspace_id=workspace_id,
            artifact_type="diagram",
            filename=file.filename or dest.name,
            sha256=hashlib.sha256(raw).hexdigest(),
            raw_content_or_path=str(dest),
            parsed_json=bp.model_dump_json(),
            threats_json="[]",
        )
    )
    db.commit()
    return {"status": "uploaded", "extraction_method": bp.extraction_method, "nodes": len(bp.nodes)}
