"""Retina-only comparison of the source retinal encoder and the measured photoreceptor drive.

Declared in benchmarks/photoreceptor.json (section 7 of the photoreceptor
spec).  Every condition builds a fresh pinned NativeBrain, optionally
configured by flybrain.brain_configuration.configure_brain, and drives only
the mapped R1-R6 cells plus the source's 12-unit lamina bias.  No body,
learning rule, decoder, reward or action takes part.
"""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
import gc
import json
import os
from pathlib import Path
import sys
import time
from typing import Any
import uuid

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from flybrain.brain_configuration import configure_brain, load_configuration  # noqa: E402
from flybrain.brain_probe import array_sha256, file_sha256, import_native_brain, write_json  # noqa: E402
from flybrain.conditioning import step_with_current  # noqa: E402
from flybrain.landmark_vision import retinal_rays  # noqa: E402
from flybrain.photoreceptor import (  # noqa: E402
    MODEL, PhotoreceptorTransduction, SourceEncoderDrive, pattern_luminance, ray_azimuth_deg,
)
from scripts.probe_olfactory_route import load_annotations  # noqa: E402


PLAN_SCHEMA = "flybrain.photoreceptor.plan.v1"
RUN_SCHEMA = "flybrain.photoreceptor.compare.v1"
DEFAULT_PLAN = ROOT / "benchmarks/photoreceptor.json"
DEFAULT_OUTPUT = ROOT / "outputs/photoreceptor-compare"
SOURCE = ROOT / ".runtime/brain/source"
GRAPH = SOURCE / "outputs/doom/malecns_v1/graph.npz"
KERNEL = SOURCE / "outputs/doom/libneural.dll"


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def load_plan(path: Path) -> dict[str, Any]:
    plan = json.loads(path.read_text(encoding="utf-8"))
    if plan.get("schema") != PLAN_SCHEMA:
        raise ValueError("plan must be a flybrain.photoreceptor.plan.v1 document")
    comparison = plan["comparison"]
    if comparison["step_ms"] != 5 or comparison["lamina_bias"] != 12.0:
        raise ValueError("the declared comparison uses 5 ms bins and the source lamina bias of 12")
    if comparison["drives"] != ["source_encoder", "measured_photoreceptor"]:
        raise ValueError("the declared drives are the source encoder and the measured photoreceptor")
    return plan


def windows(comparison: dict[str, Any]) -> dict[str, tuple[int, int]]:
    dt = int(comparison["step_ms"])
    pre, stim, post = (int(comparison[k]) // dt for k in ("prestimulus_ms", "stimulus_ms", "poststimulus_ms"))
    return {"pre": (0, pre), "stimulus": (pre, pre + stim), "post_early": (pre + stim, pre + stim + post // 2),
            "post_late": (pre + stim + post // 2, pre + stim + post)}


def settling_ms(totals: np.ndarray, win: dict[str, tuple[int, int]], dt: int) -> float | None:
    """First post-offset time at which the 100 ms moving mean of whole-graph spikes
    per bin is within 10 percent of the mean over the last 200 ms of the pre window."""

    pre_lo, pre_hi = win["pre"]
    reference = float(totals[max(pre_lo, pre_hi - 200 // dt):pre_hi].mean())
    offset = win["stimulus"][1]
    taps = 100 // dt
    for row in range(offset, len(totals) - taps + 1):
        moving = float(totals[row:row + taps].mean())
        if abs(moving - reference) <= 0.1 * max(reference, 1.0):
            return float((row - offset) * dt)
    return None


def type_indices(types: np.ndarray, names: list[str]) -> dict[str, np.ndarray]:
    return {name: np.flatnonzero(types == name).astype(np.int64) for name in names}


def run(plan_path: Path, output_root: Path, only_brains: list[str] | None, only_stimuli: list[str] | None) -> Path:
    plan = load_plan(plan_path)
    comparison = plan["comparison"]
    dt = int(comparison["step_ms"])
    win = windows(comparison)
    rows = win["post_late"][1]
    run_id = f"{utc_now().replace(':', '').replace('-', '').replace('.', '')}-{uuid.uuid4().hex[:8]}"
    output = output_root / run_id
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / "protocol.json", plan)
    provenance_paths = [Path(__file__).resolve(), ROOT / "flybrain/photoreceptor.py", ROOT / "flybrain/landmark_vision.py",
                        ROOT / "flybrain/brain_configuration.py", ROOT / "flybrain/damped.py", ROOT / "flybrain/conditioning.py",
                        plan_path, GRAPH, KERNEL, SOURCE / "doom/engine.py", SOURCE / "doom/native.py"]
    provenance = {str(p.relative_to(ROOT)): file_sha256(p) for p in provenance_paths}
    write_json(output / "provenance.json", provenance)

    NativeBrain = import_native_brain(SOURCE, KERNEL)
    probe = NativeBrain(GRAPH)
    ids = np.asarray(probe.ids)
    n = int(probe.n)
    retina = np.asarray(probe.retina, dtype=np.int64)
    lamina = np.asarray(probe.lamina, dtype=np.int64)
    uv = np.asarray(probe.uv, dtype=np.float64)
    del probe
    gc.collect()
    types, _, _ = load_annotations(ROOT, ids)
    readouts = comparison["readouts"]
    groups = {"t4": type_indices(types, readouts["t4"]), "t5": type_indices(types, readouts["t5"]),
              "lamina": type_indices(types, readouts["lamina"])}
    azimuth = ray_azimuth_deg(retinal_rays(uv))
    background = float(comparison["background_luminance"])
    intensity = float(comparison["stimulus_luminance"])
    stimulus_ms = float(comparison["stimulus_ms"])
    pre_ms = float(comparison["prestimulus_ms"])
    bias = float(comparison["lamina_bias"])

    result: dict[str, Any] = {
        "schema": RUN_SCHEMA, "run_id": run_id, "started": utc_now(), "plan": str(plan_path.relative_to(ROOT)),
        "model": MODEL, "neurons": n, "retina_cells": int(len(retina)), "lamina_bias_cells": int(len(lamina)),
        "group_cells": {g: {k: int(len(v)) for k, v in members.items()} for g, members in groups.items()},
        "windows_bins": win, "conditions": {}, "status": "running",
    }
    started = time.perf_counter()
    for brain_spec in comparison["brains"]:
        if only_brains and brain_spec["id"] not in only_brains:
            continue
        for stimulus in comparison["stimuli"]:
            if only_stimuli and stimulus["id"] not in only_stimuli:
                continue
            for drive_name in comparison["drives"]:
                name = f"{brain_spec['id']}__{stimulus['id']}__{drive_name}"
                model = NativeBrain(GRAPH)
                damping = None
                configuration = None
                if brain_spec.get("configuration"):
                    configuration = load_configuration(ROOT / brain_spec["configuration"])
                    damping, applied = configure_brain(configuration, model, GRAPH)
                else:
                    applied = None
                encoder: Any = (SourceEncoderDrive(len(retina), step_ms=dt) if drive_name == "source_encoder"
                                else PhotoreceptorTransduction(len(retina), step_ms=dt, initial_luminance=background))
                totals = np.zeros(rows, dtype=np.int64)
                group_counts = {g: {k: np.zeros(rows, dtype=np.int64) for k in members} for g, members in groups.items()}
                retina_counts = np.zeros(rows, dtype=np.int64)
                drive_stats = np.zeros((rows, 3), dtype=np.float64)
                luminance_hashes = []
                wall = 0.0
                current = np.zeros(n, dtype=np.float32)
                for row in range(rows):
                    t_in = row * dt - pre_ms
                    lum = pattern_luminance(stimulus, azimuth, t_in, stimulus_ms, background=background, intensity=intensity)
                    luminance_hashes.append(array_sha256(lum.astype(np.float32)))
                    retina_drive = encoder.current(lum)
                    current.fill(0.0)
                    current[lamina] = np.float32(bias)
                    current[retina] = retina_drive.astype(np.float32)
                    drive_stats[row] = (retina_drive.mean(), retina_drive.min(), retina_drive.max())
                    if damping is None:
                        observed, elapsed = step_with_current(model, current, float(dt))
                    else:
                        observed, elapsed = damping.step_with_current(current, float(dt))
                    wall += elapsed
                    totals[row] = observed.sum(dtype=np.int64)
                    retina_counts[row] = observed[retina].sum(dtype=np.int64)
                    for g, members in groups.items():
                        for k, idx in members.items():
                            group_counts[g][k][row] = observed[idx].sum(dtype=np.int64)
                path = output / f"{name}.npz"
                np.savez_compressed(path, totals=totals, retina_counts=retina_counts, drive_mean_min_max=drive_stats,
                                    luminance_sha256=np.asarray(luminance_hashes),
                                    **{f"{g}_{k}": v for g, members in group_counts.items() for k, v in members.items()})
                summary: dict[str, Any] = {
                    "brain": brain_spec["id"], "stimulus": stimulus["id"], "drive": drive_name,
                    "configuration_applied": applied, "file": os.path.relpath(path, ROOT), "sha256": file_sha256(path),
                    "native_wall_seconds": wall, "encoder_state": encoder.state() if hasattr(encoder, "state") else None,
                    "settling_ms_after_offset": settling_ms(totals, win, dt), "windows": {},
                }
                for key, (lo, hi) in win.items():
                    summary["windows"][key] = {
                        "duration_ms": (hi - lo) * dt,
                        "graph_spikes_per_bin": float(totals[lo:hi].mean()),
                        "graph_spikes": int(totals[lo:hi].sum()),
                        "retina_spikes_per_cell_per_s": float(retina_counts[lo:hi].sum() / len(retina) / ((hi - lo) * dt / 1000.0)),
                        "retina_drive_mean": float(drive_stats[lo:hi, 0].mean()),
                        "retina_drive_max": float(drive_stats[lo:hi, 2].max()),
                        **{f"{g}_spikes": {k: int(v[lo:hi].sum()) for k, v in members.items()} for g, members in group_counts.items()},
                    }
                stim = summary["windows"]["stimulus"]
                summary["t4_total_stimulus"] = int(sum(stim["t4_spikes"].values()))
                summary["t5_total_stimulus"] = int(sum(stim["t5_spikes"].values()))
                result["conditions"][name] = summary
                write_json(output / "run.json", result)
                print(json.dumps({"condition": name, "pre": round(summary["windows"]["pre"]["graph_spikes_per_bin"], 1),
                                  "stim": round(stim["graph_spikes_per_bin"], 1),
                                  "post_late": round(summary["windows"]["post_late"]["graph_spikes_per_bin"], 1),
                                  "t4": summary["t4_total_stimulus"], "t5": summary["t5_total_stimulus"],
                                  "settle_ms": summary["settling_ms_after_offset"], "drive_max": round(stim["retina_drive_max"], 1),
                                  "wall": round(wall, 1)}), flush=True)
                del model, damping, encoder
                gc.collect()
    result["checks"] = {"sources_unchanged": all(file_sha256(ROOT / p) == c for p, c in provenance.items())}
    result.update(status="complete" if all(result["checks"].values()) else "technical_failure",
                  wall_seconds=time.perf_counter() - started, finished=utc_now())
    write_json(output / "run.json", result)
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, default=DEFAULT_PLAN)
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--brains", nargs="*", default=None, help="restrict to these brain ids (timing checks only)")
    parser.add_argument("--stimuli", nargs="*", default=None, help="restrict to these stimulus ids (timing checks only)")
    args = parser.parse_args()
    output = run(args.plan.resolve(), args.output_root, args.brains, args.stimuli)
    print(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
