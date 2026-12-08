"""CLI entrypoint for FAULTLINE comparative benchmark."""

import json
from pathlib import Path

from faultline.engine.benchmark_runner import run_comparative_benchmark

if __name__ == "__main__":
    out_file = Path("data/benchmark_results.json")
    res = run_comparative_benchmark(save_path=out_file)
    print(json.dumps({k: v for k, v in res.items() if k != "cases"}, indent=2))
