"""Compatibility launcher for the modular controller reference experiment."""

from __future__ import annotations

import json
from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[2]
PLAN_PATH = PROJECT_ROOT / "benchmarks" / "controller-reference.json"
sys.path.insert(0, str(PROJECT_ROOT))

from flybrain.bench.core import run_plan  # noqa: E402


def main() -> None:
    run_dir = run_plan(PLAN_PATH)
    print(json.dumps({"run_dir": str(run_dir)}, indent=2))


if __name__ == "__main__":
    main()
