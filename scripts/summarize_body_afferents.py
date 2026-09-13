"""Count the declared body-afferent populations in the retained graph.

Reads annotations.feather and graph.npz ids only; no neural simulation runs.
Writes outputs/body-afferents/<stamp>/summary.json. Run in .runtime/brain/venv.
"""
from __future__ import annotations

from datetime import UTC, datetime
import json
from pathlib import Path
import sys
import uuid

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from flybrain.anatomy import DEFAULT_ANNOTATIONS_PATH, DEFAULT_GRAPH_PATH, _sha256
from flybrain.body_afferents import BodyAfferentMap, BodyAfferentSample


def main() -> None:
    import pyarrow.feather as feather

    plan = json.loads((ROOT / "benchmarks" / "body-afferents.json").read_text(encoding="utf-8"))
    ids = np.load(DEFAULT_GRAPH_PATH)["ids"]
    frame = feather.read_table(DEFAULT_ANNOTATIONS_PATH).to_pandas()
    mapping = BodyAfferentMap(ids, frame, peak_rate_hz=plan["parameters"]["peak_rate_hz"])
    summary = mapping.summary()
    still = mapping.current(
        BodyAfferentSample(np.full(6, 180.0), np.zeros(6), np.zeros(6), np.zeros(6, dtype=bool))
    )
    summary["example_straight_still_unloaded"] = {
        "nonzero_cells": int(np.count_nonzero(still)),
        "current": float(still.max()),
    }
    summary["sources"] = {
        "graph": {"path": str(DEFAULT_GRAPH_PATH), "sha256": _sha256(DEFAULT_GRAPH_PATH)},
        "annotations": {"path": str(DEFAULT_ANNOTATIONS_PATH), "sha256": _sha256(DEFAULT_ANNOTATIONS_PATH)},
        "plan": plan["name"],
    }
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ") + "-" + uuid.uuid4().hex[:8]
    out = ROOT / "outputs" / "body-afferents" / stamp
    out.mkdir(parents=True, exist_ok=True)
    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(out / "summary.json")
    keys = ("candidate_count", "mapped_count", "unmapped_count", "populations", "unmapped")
    print(json.dumps({k: summary[k] for k in keys}, indent=2))


if __name__ == "__main__":
    main()