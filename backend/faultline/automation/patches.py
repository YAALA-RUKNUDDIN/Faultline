"""Workspace IaC patch application, rollback, and unified diff utilities."""

import difflib
from pathlib import Path

from sqlalchemy.orm import Session

from faultline.engine.drift import analyze_drift
from faultline.ingestion.diagram_parser import parse_diagram
from faultline.ingestion.iac_parser import parse_iac_yaml
from faultline.ingestion.policy_parser import parse_policy_yaml
from faultline.ingestion.telemetry_parser import parse_telemetry_jsonl
from faultline.models.db import DriftReportRow, WorkspaceRow


def compute_unified_diff(old_yaml: str, new_yaml: str, filename: str = "docker-compose.yml") -> str:
    return "".join(
        difflib.unified_diff(
            old_yaml.splitlines(keepends=True),
            new_yaml.splitlines(keepends=True),
            fromfile=f"{filename} (before)",
            tofile=f"{filename} (after)",
        )
    )


def apply_iac_patch_and_recompute_drift(
    db: Session, workspace: WorkspaceRow, new_iac_yaml: str
) -> dict:
    """Persist approved IaC YAML to workspace and immediately recompute drift score."""
    workspace.iac_yaml = new_iac_yaml
    db.flush()

    png_path = Path(workspace.diagram_path) if workspace.diagram_path else None
    svg_path = Path(workspace.diagram_svg_path) if workspace.diagram_svg_path else None
    bp = parse_diagram(png_path=png_path, svg_path=svg_path)
    iac = parse_iac_yaml(workspace.iac_yaml)
    pol = parse_policy_yaml(workspace.policy_yaml)

    tel_text = ""
    if workspace.telemetry_path and Path(workspace.telemetry_path).exists():
        tel_text = Path(workspace.telemetry_path).read_text(encoding="utf-8")
    _, rt, _ = parse_telemetry_jsonl(tel_text)

    drift = analyze_drift(
        workspace_id=workspace.id,
        blueprint=bp,
        iac=iac,
        runtime=rt,
        policy=pol,
    )
    import uuid

    db.add(
        DriftReportRow(
            id=f"dr-{uuid.uuid4().hex[:10]}",
            workspace_id=workspace.id,
            report_json=drift.model_dump_json(),
            drift_score=drift.drift_score,
        )
    )
    db.flush()
    return drift.model_dump(mode="json")
