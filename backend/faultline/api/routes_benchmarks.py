"""Benchmark execution and retrieval routes."""

import importlib.util
import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends

from faultline.config import settings
from faultline.security.auth import ActorContext, require_role, resolve_actor

router = APIRouter(prefix="/api/benchmarks", tags=["benchmarks"])


def _load_benchmark_fn():
    bench_file = Path(__file__).resolve().parents[3] / "benchmarks" / "run_benchmark.py"
    spec = importlib.util.spec_from_file_location("faultline_benchmark", bench_file)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.run_comparative_benchmark


@router.post("/run")
def execute_benchmark_suite(
    actor: ActorContext = Depends(resolve_actor),
) -> dict[str, Any]:
    require_role(actor, "operator")
    out_path = settings.data_dir / "benchmark_results.json"
    fn = _load_benchmark_fn()
    return fn(save_path=out_path)


@router.get("/latest")
def get_latest_benchmark() -> dict[str, Any]:
    out_path = settings.data_dir / "benchmark_results.json"
    if out_path.exists():
        return json.loads(out_path.read_text(encoding="utf-8"))
    fn = _load_benchmark_fn()
    return fn(save_path=out_path)
