"""Idempotent seed workspace loader for Kestrel Clearinghouse scenarios."""

import hashlib
import json
import uuid
from pathlib import Path

from sqlalchemy.orm import Session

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
)
from faultline.seeds.generator import materialize_scenario_files


def ensure_seed_workspaces(db: Session, base_dir: Path | None = None) -> list[str]:
    """Ensure all 3 Kestrel Clearinghouse demonstration workspaces exist in DB."""
    materialized = materialize_scenario_files(base_dir)
    created_ids: list[str] = []

    for scen_key, spec in materialized.items():
        ws_id = spec["id"]
        existing = db.get(WorkspaceRow, ws_id)
        if existing:
            continue

        ws = WorkspaceRow(
            id=ws_id,
            name=spec["name"],
            scenario_key=scen_key,
            description=spec["description"],
            iac_yaml=spec["iac_yaml"],
            policy_yaml=spec["policy_yaml"],
            diagram_path=spec["png_path"],
            diagram_svg_path=spec["svg_path"],
            telemetry_path=spec["telemetry_path"],
        )
        db.add(ws)
        db.flush()

        png_path = Path(spec["png_path"])
        svg_path = Path(spec["svg_path"])
        tel_path = Path(spec["telemetry_path"])

        bp = parse_diagram(png_path=png_path, svg_path=svg_path)
        iac = parse_iac_yaml(spec["iac_yaml"])
        pol = parse_policy_yaml(spec["policy_yaml"])
        tel_text = tel_path.read_text(encoding="utf-8")
        _, rt, threats = parse_telemetry_jsonl(tel_text)

        db.add(
            ArtifactRow(
                id=f"art-{uuid.uuid4().hex[:10]}",
                workspace_id=ws_id,
                artifact_type="diagram",
                filename=png_path.name,
                sha256=hashlib.sha256(png_path.read_bytes()).hexdigest(),
                raw_content_or_path=str(png_path),
                parsed_json=bp.model_dump_json(),
                threats_json="[]",
            )
        )
        db.add(
            ArtifactRow(
                id=f"art-{uuid.uuid4().hex[:10]}",
                workspace_id=ws_id,
                artifact_type="iac",
                filename="docker-compose.yml",
                sha256=hashlib.sha256(spec["iac_yaml"].encode("utf-8")).hexdigest(),
                raw_content_or_path=spec["iac_path"],
                parsed_json=iac.model_dump_json(),
                threats_json="[]",
            )
        )
        db.add(
            ArtifactRow(
                id=f"art-{uuid.uuid4().hex[:10]}",
                workspace_id=ws_id,
                artifact_type="telemetry",
                filename=tel_path.name,
                sha256=hashlib.sha256(tel_text.encode("utf-8")).hexdigest(),
                raw_content_or_path=str(tel_path),
                parsed_json=rt.model_dump_json(),
                threats_json=json.dumps([t.model_dump(mode="json") for t in threats]),
            )
        )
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
        dr = analyze_drift(workspace_id=ws_id, blueprint=bp, iac=iac, runtime=rt, policy=pol)
        db.add(
            DriftReportRow(
                id=f"dr-{uuid.uuid4().hex[:10]}",
                workspace_id=ws_id,
                report_json=dr.model_dump_json(),
                drift_score=dr.drift_score,
            )
        )
        created_ids.append(ws_id)

    db.commit()
    return created_ids
