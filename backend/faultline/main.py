"""FAULTLINE FastAPI application entrypoint, WebSocket stream, and MCP HTTP mount."""

import asyncio
import threading
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Depends, FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from faultline import __version__
from faultline.agents.orchestrator import stream_hub
from faultline.api import (
    routes_analysis,
    routes_benchmarks,
    routes_governance,
    routes_investigations,
    routes_workspaces,
)
from faultline.config import settings
from faultline.llm.router import llm_router
from faultline.mcp_server.server import handle_mcp_request
from faultline.models.db import SessionLocal, get_db, init_db
from faultline.security.auth import ActorContext, require_role, resolve_actor
from faultline.seeds.bootstrap import ensure_seed_workspaces

_bootstrap_lock = threading.Lock()
_bootstrapped_db_url: str | None = None


def _ensure_bootstrapped() -> None:
    global _bootstrapped_db_url
    if _bootstrapped_db_url == settings.database_url:
        return
    with _bootstrap_lock:
        if _bootstrapped_db_url == settings.database_url:
            return
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        settings.artifacts_dir.mkdir(parents=True, exist_ok=True)
        init_db()
        with SessionLocal() as db:
            ensure_seed_workspaces(db)
        _bootstrapped_db_url = settings.database_url


@asynccontextmanager
async def lifespan(_app: FastAPI):
    _ensure_bootstrapped()
    yield


app = FastAPI(
    title="FAULTLINE API",
    description=(
        "Multimodal Architecture-to-Runtime Drift, Counterfactual Chaos Twin & "
        "Multi-Agent Causal Forensics Ecosystem"
    ),
    version=__version__,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=settings.cors_origin_list != ["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def ensure_serverless_cold_start(request: Request, call_next):
    _ensure_bootstrapped()
    return await call_next(request)


app.include_router(routes_workspaces.router)
app.include_router(routes_analysis.router)
app.include_router(routes_investigations.router)
app.include_router(routes_governance.router)
app.include_router(routes_benchmarks.router)


@app.get("/health")
def health_check() -> dict[str, Any]:
    return {
        "status": "ok",
        "version": __version__,
        "llm_mode": settings.llm_mode,
        "gemini_key_configured": bool(settings.gemini_api_key),
        "circuit_breaker_state": llm_router.breaker.state,
    }


@app.post("/mcp/rpc")
def mcp_http_rpc(
    body: dict[str, Any],
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(resolve_actor),
) -> dict[str, Any]:
    """Model Context Protocol JSON-RPC 2.0 endpoint over HTTP."""
    require_role(actor, "operator")
    return handle_mcp_request(body, db)


@app.websocket("/ws/investigations/{investigation_id}")
async def investigation_ws(websocket: WebSocket, investigation_id: str) -> None:
    await websocket.accept()
    q = stream_hub.subscribe(investigation_id)
    try:
        while True:
            try:
                event = await asyncio.wait_for(q.get(), timeout=25.0)
                await websocket.send_json(event)
            except asyncio.TimeoutError:
                await websocket.send_json({"type": "heartbeat", "investigation_id": investigation_id})
    except WebSocketDisconnect:
        stream_hub.unsubscribe(investigation_id, q)
    except Exception:
        stream_hub.unsubscribe(investigation_id, q)
