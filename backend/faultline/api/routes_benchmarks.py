"""Benchmark execution and retrieval routes."""

import json
from typing import Any

from fastapi import APIRouter, Depends

from faultline.config import settings
from faultline.engine.benchmark_runner import run_comparative_benchmark
from faultline.security.auth import ActorContext, require_role, resolve_actor

router = APIRouter(prefix="/api/benchmarks", tags=["benchmarks"])


@router.post("/run")
def execute_benchmark_suite(
    actor: ActorContext = Depends(resolve_actor),
) -> dict[str, Any]:
    require_role(actor, "operator")
    out_path = settings.data_dir / "benchmark_results.json"
    return run_comparative_benchmark(save_path=out_path)


@router.get("/latest")
def get_latest_benchmark() -> dict[str, Any]:
    out_path = settings.data_dir / "benchmark_results.json"
    if out_path.exists():
        return json.loads(out_path.read_text(encoding="utf-8"))
    return run_comparative_benchmark(save_path=out_path)
