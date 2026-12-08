"""Model Context Protocol (MCP) JSON-RPC 2.0 server over stdio and HTTP."""

import json
import sys
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from faultline.agents.orchestrator import execute_investigation
from faultline.engine.causal import run_causal_rca
from faultline.engine.drift import analyze_drift
from faultline.engine.simulator import simulate_chaos_twin
from faultline.ingestion.diagram_parser import parse_diagram
from faultline.ingestion.iac_parser import parse_iac_yaml
from faultline.ingestion.policy_parser import parse_policy_yaml
from faultline.ingestion.telemetry_parser import parse_telemetry_jsonl
from faultline.models.db import ProvRecordRow, SessionLocal, WorkspaceRow, init_db
from faultline.models.schemas import FaultInjectionRequest
from faultline.seeds.bootstrap import ensure_seed_workspaces

MCP_TOOLS: list[dict[str, Any]] = [
    {
        "name": "list_workspaces",
        "description": "List available FAULTLINE system workspaces and scenarios.",
        "inputSchema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "analyze_drift",
        "description": "Run 3-layer cross-modal drift analysis (Blueprint vs IaC vs Runtime).",
        "inputSchema": {
            "type": "object",
            "properties": {"workspace_id": {"type": "string"}},
            "required": ["workspace_id"],
        },
    },
    {
        "name": "run_causal_rca",
        "description": "Run lag-aware spatio-temporal causal RCA on workspace telemetry.",
        "inputSchema": {
            "type": "object",
            "properties": {"workspace_id": {"type": "string"}},
            "required": ["workspace_id"],
        },
    },
    {
        "name": "simulate_fault",
        "description": "Run counterfactual Chaos Twin simulation for a target service and fault type.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "workspace_id": {"type": "string"},
                "target_service": {"type": "string"},
                "fault_type": {"type": "string", "default": "pool_exhaustion"},
                "severity": {"type": "number", "default": 0.85},
            },
            "required": ["workspace_id", "target_service"],
        },
    },
    {
        "name": "run_investigation",
        "description": "Execute the full 6-agent durable forensics council on a workspace.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "workspace_id": {"type": "string"},
                "llm_mode": {"type": "string", "default": "deterministic"},
            },
            "required": ["workspace_id"],
        },
    },
    {
        "name": "export_provenance",
        "description": "Export W3C PROV-AGENT lineage JSON for an investigation.",
        "inputSchema": {
            "type": "object",
            "properties": {"investigation_id": {"type": "string"}},
            "required": ["investigation_id"],
        },
    },
]


def _load_workspace_graphs(db: Session, workspace_id: str):
    ws = db.get(WorkspaceRow, workspace_id)
    if not ws:
        raise ValueError(f"Workspace '{workspace_id}' not found.")
    png = Path(ws.diagram_path) if ws.diagram_path else None
    svg = Path(ws.diagram_svg_path) if ws.diagram_svg_path else None
    bp = parse_diagram(png_path=png, svg_path=svg)
    iac = parse_iac_yaml(ws.iac_yaml)
    pol = parse_policy_yaml(ws.policy_yaml)
    tel_text = Path(ws.telemetry_path).read_text(encoding="utf-8") if ws.telemetry_path and Path(ws.telemetry_path).exists() else ""
    spans, rt, threats = parse_telemetry_jsonl(tel_text)
    return ws, bp, iac, rt, pol, spans, threats


def handle_mcp_request(req: dict[str, Any], db: Session) -> dict[str, Any]:
    """Process a single MCP JSON-RPC 2.0 request dictionary."""
    req_id = req.get("id")
    method = req.get("method", "")
    params = req.get("params") or {}

    try:
        if method == "initialize":
            result = {
                "protocolVersion": "2024-11-05",
                "serverInfo": {"name": "faultline-mcp", "version": "0.1.0"},
                "capabilities": {"tools": {}, "resources": {}},
            }
        elif method == "tools/list":
            result = {"tools": MCP_TOOLS}
        elif method == "tools/call":
            name = params.get("name")
            args = params.get("arguments") or {}
            tool_out = _call_tool(db, name, args)
            result = {
                "content": [{"type": "text", "text": json.dumps(tool_out, indent=2)}],
                "structuredContent": tool_out,
                "isError": False,
            }
        elif method == "resources/list":
            rows = list(db.execute(select(WorkspaceRow)).scalars())
            result = {
                "resources": [
                    {
                        "uri": f"faultline://workspace/{r.id}/iac",
                        "name": f"{r.name} IaC YAML",
                        "mimeType": "text/yaml",
                    }
                    for r in rows
                ]
            }
        elif method == "resources/read":
            uri = str(params.get("uri", ""))
            if uri.startswith("faultline://workspace/") and uri.endswith("/iac"):
                ws_id = uri.split("/")[3]
                ws = db.get(WorkspaceRow, ws_id)
                if not ws:
                    raise ValueError(f"Workspace '{ws_id}' not found.")
                result = {
                    "contents": [{"uri": uri, "mimeType": "text/yaml", "text": ws.iac_yaml}]
                }
            else:
                raise ValueError(f"Unsupported resource URI: {uri}")
        else:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32601, "message": f"Method not found: {method}"},
            }

        return {"jsonrpc": "2.0", "id": req_id, "result": result}
    except Exception as exc:
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32000, "message": str(exc)},
        }


def _call_tool(db: Session, name: str | None, args: dict[str, Any]) -> dict[str, Any]:
    if name == "list_workspaces":
        rows = list(db.execute(select(WorkspaceRow)).scalars())
        return {
            "workspaces": [
                {"id": r.id, "name": r.name, "scenario_key": r.scenario_key}
                for r in rows
            ]
        }
    if name == "analyze_drift":
        ws, bp, iac, rt, pol, _, _ = _load_workspace_graphs(db, args["workspace_id"])
        dr = analyze_drift(workspace_id=ws.id, blueprint=bp, iac=iac, runtime=rt, policy=pol)
        return dr.model_dump(mode="json")
    if name == "run_causal_rca":
        ws, bp, iac, rt, pol, spans, _ = _load_workspace_graphs(db, args["workspace_id"])
        dr = analyze_drift(workspace_id=ws.id, blueprint=bp, iac=iac, runtime=rt, policy=pol)
        cr = run_causal_rca(workspace_id=ws.id, spans=spans, edges=dr.merged_edges)
        return cr.model_dump(mode="json")
    if name == "simulate_fault":
        ws, bp, iac, rt, pol, _, _ = _load_workspace_graphs(db, args["workspace_id"])
        dr = analyze_drift(workspace_id=ws.id, blueprint=bp, iac=iac, runtime=rt, policy=pol)
        req = FaultInjectionRequest(
            target_service=args["target_service"],
            fault_type=args.get("fault_type", "pool_exhaustion"),
            severity=float(args.get("severity", 0.85)),
        )
        sim = simulate_chaos_twin(
            scenario_label=f"mcp_{ws.id}",
            nodes=dr.merged_nodes,
            edges=dr.merged_edges,
            policy=pol,
            request=req,
        )
        return sim.model_dump(mode="json")
    if name == "run_investigation":
        inv = execute_investigation(
            db,
            workspace_id=args["workspace_id"],
            actor="mcp-client",
            llm_mode=args.get("llm_mode", "deterministic"),
        )
        return {
            "investigation_id": inv.id,
            "status": inv.status,
            "root_cause_service": inv.root_cause_service,
            "confidence": inv.confidence,
        }
    if name == "export_provenance":
        prov = db.get(ProvRecordRow, args["investigation_id"])
        if not prov:
            raise ValueError(f"Provenance for '{args['investigation_id']}' not found.")
        return json.loads(prov.prov_json)
    raise ValueError(f"Unknown MCP tool: {name}")


def run_stdio_server() -> None:
    """Run MCP JSON-RPC 2.0 server over stdin/stdout (newline-delimited JSON)."""
    init_db()
    with SessionLocal() as db:
        ensure_seed_workspaces(db)
        for line in sys.stdin:
            raw = line.strip()
            if not raw:
                continue
            try:
                req = json.loads(raw)
            except json.JSONDecodeError as exc:
                resp = {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32700, "message": f"Parse error: {exc}"},
                }
            else:
                resp = handle_mcp_request(req, db)
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    run_stdio_server()
