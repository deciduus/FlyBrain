"""Recorded, short full-graph probes for the isolated DOOMFLY NativeBrain.

This module intentionally has one narrow dependency boundary: it imports the
pinned runtime only when a probe is requested.  It never supplies a game
decoder, changes FlyGym, or invokes a learning rule.
"""

from __future__ import annotations

import hashlib
import html
import json
import os
import sys
import time
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np


def utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def json_ready(value: Any) -> Any:
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(key): json_ready(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_ready(item) for item in value]
    return value


def write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(json_ready(value), indent=2, sort_keys=True) + "\n", encoding="utf-8")


def array_sha256(value: np.ndarray) -> str:
    contiguous = np.ascontiguousarray(value)
    digest = hashlib.sha256()
    digest.update(str(contiguous.dtype).encode("ascii"))
    digest.update(str(tuple(contiguous.shape)).encode("ascii"))
    digest.update(memoryview(contiguous).cast("B"))
    return digest.hexdigest()


def import_native_brain(source_root: Path, kernel_path: Path):
    source_root = source_root.resolve()
    if not source_root.is_dir():
        raise FileNotFoundError(f"DOOMFLY source root does not exist: {source_root}")
    if not kernel_path.is_file():
        raise FileNotFoundError(f"native kernel does not exist: {kernel_path}")
    # The pinned upstream wrapper defaults to a Unix shared-library path. Set
    # the inspected Windows DLL before importing its native wrapper.
    os.environ["DOOM_KERNEL_PATH"] = str(kernel_path.resolve())
    source_text = str(source_root)
    if source_text not in sys.path:
        sys.path.insert(0, source_text)
    try:
        from doom.native import NativeBrain
    except ImportError as error:
        raise RuntimeError(
            "Could not import doom.native.NativeBrain. Run this with the isolated "
            "brain runtime and pass --source-root to the pinned source tree."
        ) from error
    return NativeBrain


def _bounded_indexes(raw: Any, n_neurons: int, name: str) -> np.ndarray:
    indexes = np.asarray(raw, dtype=np.int64).reshape(-1)
    if indexes.size and (indexes.min() < 0 or indexes.max() >= n_neurons):
        raise ValueError(f"NativeBrain.{name} includes an index outside [0, {n_neurons})")
    if np.unique(indexes).size != indexes.size:
        raise ValueError(f"NativeBrain.{name} has duplicate indexes; order-preserving input mapping is ambiguous")
    return indexes


def state_fingerprint(brain: Any) -> dict[str, str]:
    """Hash native state arrays without writing a second giant state snapshot."""
    fingerprints: dict[str, str] = {}
    for name in ("v", "g", "refractory"):
        value = getattr(brain, name, None)
        if value is not None:
            fingerprints[name] = array_sha256(np.asarray(value))
    return fingerprints


def _side_map_from_json(path: Path) -> dict[int, str]:
    """Load a keyed map or the runtime's aligned rootSide item list."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, list):
        return {int(row["root_id"]): str(row["root_side"]) for row in data}
    if not isinstance(data, dict):
        raise ValueError("retina side map must be a JSON object")
    if isinstance(data.get("items"), list):
        return {int(row["root_id"]): str(row["root_side"]) for row in data["items"]}
    rows = data.get("by_root_id", data)
    if not isinstance(rows, dict):
        raise ValueError("retina side map `by_root_id` must be a JSON object")
    return {int(root_id): str(side) for root_id, side in rows.items()}


def _side_map_from_annotations(path: Path) -> dict[int, str]:
    """Read only the source annotation fields used for the declared side mapping."""
    try:
        import pyarrow.feather as feather
    except ImportError as error:
        raise RuntimeError("pyarrow is required to read --annotations-path") from error
    table = feather.read_table(path, columns=["bodyId", "rootSide"])
    body_ids = table.column("bodyId").to_pylist()
    sides = table.column("rootSide").to_pylist()
    by_root_id: dict[int, str] = {}
    for root_id, side in zip(body_ids, sides, strict=True):
        if root_id is not None:
            by_root_id[int(root_id)] = "unknown" if side is None else str(side)
    return by_root_id


def resolve_retina_sides(
    brain: Any,
    retina_indexes: np.ndarray,
    side_map_path: Path | None,
    annotations_path: Path | None,
) -> np.ndarray:
    """Return annotation values aligned with `brain.retina`, never inferred from IDs."""
    for attribute in ("retina_root_side", "retina_rootside"):
        values = getattr(brain, attribute, None)
        if values is not None:
            sides = np.asarray(values).reshape(-1).astype(str)
            if sides.size == retina_indexes.size:
                return sides
            raise ValueError(f"NativeBrain.{attribute} is not aligned with NativeBrain.retina")

    root_sides = getattr(brain, "root_side", None)
    if root_sides is not None:
        values = np.asarray(root_sides).reshape(-1).astype(str)
        if values.size == len(brain.ids):
            return values[retina_indexes]
        raise ValueError("NativeBrain.root_side is neither neuron-aligned nor absent")

    if side_map_path is not None:
        by_root_id = _side_map_from_json(side_map_path)
    elif annotations_path is not None:
        by_root_id = _side_map_from_annotations(annotations_path)
    else:
        raise RuntimeError(
            "No retinal rootSide mapping is exposed by NativeBrain. Pass "
            "--annotations-path or --retina-sides-json; this probe "
            "will not infer left/right from neuron IDs."
        )
    retina_ids = np.asarray(brain.ids)[retina_indexes]
    missing = [int(root_id) for root_id in retina_ids if int(root_id) not in by_root_id]
    if missing:
        raise ValueError(f"side map is missing {len(missing)} retinal root IDs (first: {missing[0]})")
    return np.asarray([by_root_id[int(root_id)] for root_id in retina_ids], dtype=str)


@dataclass(frozen=True)
class ProbeConfig:
    graph_path: str
    source_root: str
    kernel_path: str
    output_root: str
    duration_ms: float
    steps: int
    background_luminance: float
    pulse_luminance: float
    lamina_bias: float
    sugar: bool
    left_side: str
    right_side: str
    retina_sides_json: str | None
    annotations_path: str | None
    manifest_path: str | None


def validate_config(config: ProbeConfig) -> None:
    if config.duration_ms <= 0 or not np.isfinite(config.duration_ms):
        raise ValueError("duration_ms must be a positive finite value")
    if config.steps < 1:
        raise ValueError("steps must be at least one")
    for name in ("background_luminance", "pulse_luminance", "lamina_bias"):
        if not np.isfinite(getattr(config, name)):
            raise ValueError(f"{name} must be finite")
    if not config.left_side or not config.right_side or config.left_side == config.right_side:
        raise ValueError("left_side and right_side must be distinct non-empty annotation values")


def _population_summaries(
    counts: np.ndarray, groups: dict[str, np.ndarray]
) -> dict[str, dict[str, int]]:
    summary: dict[str, dict[str, int]] = {}
    for name, indexes in groups.items():
        selected = counts[:, indexes] if indexes.size else np.zeros((counts.shape[0], 0), dtype=counts.dtype)
        summary[name] = {
            "neurons": int(indexes.size),
            "spikes": int(selected.sum(dtype=np.int64)),
            "active_neurons": int(np.count_nonzero(selected.sum(axis=0))),
        }
    return summary


def _condition_input(
    retina_size: int,
    active_retina_positions: np.ndarray,
    config: ProbeConfig,
) -> np.ndarray:
    luminance = np.full(retina_size, config.background_luminance, dtype=np.float64)
    if active_retina_positions.size:
        luminance[active_retina_positions] = config.pulse_luminance
    return luminance


def _condition(
    *,
    name: str,
    NativeBrain: Any,
    config: ProbeConfig,
    active_retina_positions: np.ndarray,
    groups: dict[str, np.ndarray],
    run_dir: Path,
) -> tuple[dict[str, Any], np.ndarray, np.ndarray]:
    brain = NativeBrain(config.graph_path)
    ids = np.asarray(brain.ids, dtype=np.int64)
    if ids.ndim != 1 or not ids.size:
        raise ValueError("NativeBrain.ids must be a non-empty one-dimensional array")
    retina = _bounded_indexes(brain.retina, len(ids), "retina")
    input_luminance = _condition_input(retina.size, active_retina_positions, config)
    if not np.isfinite(input_luminance).all():
        raise ValueError("constructed luminance has a non-finite value")

    before = state_fingerprint(brain)
    counts_by_step: list[np.ndarray] = []
    kernel_wall_seconds: list[float] = []
    condition_wall_start = time.perf_counter()
    for step_number in range(config.steps):
        counts, kernel_wall = brain.step(
            input_luminance,
            config.duration_ms,
            sugar=config.sugar,
            lamina_bias=config.lamina_bias,
        )
        counts_array = np.asarray(counts, dtype=np.int32).reshape(-1)
        if counts_array.size != ids.size or np.any(counts_array < 0):
            raise ValueError("NativeBrain.step returned invalid per-neuron spike counts")
        if not np.isfinite(float(kernel_wall)) or float(kernel_wall) < 0:
            raise ValueError("NativeBrain.step returned an invalid kernel wall time")
        counts_by_step.append(counts_array.copy())
        kernel_wall_seconds.append(float(kernel_wall))

        progress = {
            "status": "running",
            "condition": name,
            "completed_steps": step_number + 1,
            "total_steps": config.steps,
            "recorded_at_utc": utc_now(),
        }
        write_json(run_dir / "progress.json", progress)
        (run_dir / "progress.html").write_text(progress_html(progress), encoding="utf-8")

    recorded = np.stack(counts_by_step)
    summary = {
        "name": name,
        "reset": "fresh NativeBrain construction before this condition",
        "initial_state_sha256": before,
        "input": {
            "retinal_neurons_stimulated": int(active_retina_positions.size),
            "background_luminance": config.background_luminance,
            "pulse_luminance": config.pulse_luminance,
            "sugar": config.sugar,
            "lamina_bias": config.lamina_bias,
        },
        "timing": {
            "steps": config.steps,
            "duration_ms_per_step": config.duration_ms,
            "simulated_ms": config.steps * config.duration_ms,
            "kernel_wall_seconds": kernel_wall_seconds,
            "kernel_wall_seconds_total": float(sum(kernel_wall_seconds)),
            "outer_wall_seconds": time.perf_counter() - condition_wall_start,
        },
        "activity": {
            "spikes_by_step": [int(step.sum(dtype=np.int64)) for step in recorded],
            "total_spikes": int(recorded.sum(dtype=np.int64)),
            "active_neurons": int(np.count_nonzero(recorded.sum(axis=0))),
            "population_summaries": _population_summaries(recorded, groups),
        },
    }
    return summary, recorded, input_luminance


def _svg_chart(conditions: list[dict[str, Any]], config: ProbeConfig) -> str:
    plotted = [condition for condition in conditions if condition["name"] != "left_repeat"]
    maxima = max(1, *(max(item["activity"]["spikes_by_step"], default=0) for item in plotted))
    width, height = 760, 242
    left, top, right, bottom = 52, 20, 18, 38
    plot_width, plot_height = width - left - right, height - top - bottom
    palette = {"background_only": "#858c72", "left": "#486a7a", "right": "#9b6547"}
    pieces = [
        f'<svg class="chart" viewBox="0 0 {width} {height}" role="img" aria-label="Recorded full-graph spikes per kernel step">',
        f'<line x1="{left}" y1="{top + plot_height}" x2="{width - right}" y2="{top + plot_height}" class="axis"/>',
        f'<line x1="{left}" y1="{top}" x2="{left}" y2="{top + plot_height}" class="axis"/>',
        f'<text x="{left}" y="{top - 5}" class="tick">spikes per {config.duration_ms:g} ms</text>',
        f'<text x="{left - 7}" y="{top + 5}" text-anchor="end" class="tick">{maxima}</text>',
        f'<text x="{left - 7}" y="{top + plot_height}" text-anchor="end" class="tick">0</text>',
    ]
    denominator = max(1, config.steps - 1)
    for condition in plotted:
        points = []
        for index, value in enumerate(condition["activity"]["spikes_by_step"]):
            x = left + plot_width * index / denominator
            y = top + plot_height * (1 - value / maxima)
            points.append(f"{x:.1f},{y:.1f}")
        colour = palette.get(condition["name"], "#333")
        pieces.append(f'<polyline fill="none" stroke="{colour}" stroke-width="3" points="{" ".join(points)}"/>')
    for index in range(config.steps):
        x = left + plot_width * index / denominator
        label = f"{(index + 1) * config.duration_ms:g}"
        pieces.append(f'<text x="{x:.1f}" y="{height - 13}" text-anchor="middle" class="tick">{label}</text>')
    pieces.append(f'<text x="{left + plot_width / 2:.1f}" y="{height - 1}" text-anchor="middle" class="tick">simulated time (ms)</text>')
    pieces.append("</svg>")
    return "".join(pieces)


def _condition_card(condition: dict[str, Any]) -> str:
    activity = condition["activity"]
    timing = condition["timing"]
    populations = "".join(
        "<tr><td>{}</td><td>{:,}</td><td>{:,}</td></tr>".format(
            html.escape(name.replace("_", " ").title()), values["spikes"], values["active_neurons"]
        )
        for name, values in activity["population_summaries"].items()
    )
    return f"""
      <article class=\"condition\">
        <h3>{html.escape(condition["name"].replace("_", " ").title())}</h3>
        <p class=\"subtle\">{html.escape(condition["reset"])} · {timing["simulated_ms"]:g} ms recorded</p>
        <div class=\"numbers\"><span><b>{activity["total_spikes"]:,}</b> spikes</span><span><b>{activity["active_neurons"]:,}</b> active neurons</span></div>
        <p class=\"subtle\">Native kernel {timing["kernel_wall_seconds_total"]:.3f} s · outer wall {timing["outer_wall_seconds"]:.3f} s</p>
        <table><thead><tr><th>Recorded native group</th><th>Spikes</th><th>Active</th></tr></thead><tbody>{populations}</tbody></table>
      </article>"""


def progress_html(progress: dict[str, Any]) -> str:
    return f"""<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\"><meta http-equiv=\"refresh\" content=\"3\"><title>MaleCNS probe running</title><style>body{{font:16px system-ui;margin:3rem;max-width:42rem;background:#f6f4ec;color:#26352e}}code{{background:#e5eadf;padding:.2rem .35rem}}</style></head><body><h1>MaleCNS probe is recording</h1><p>This page reports progress only. It contains no inferred neural activity.</p><p>Condition: <code>{html.escape(str(progress.get("condition", "preparing")))}</code><br>Recorded steps: <code>{progress.get("completed_steps", 0)} / {progress.get("total_steps", "?")}</code></p></body></html>"""


def report_html(run: dict[str, Any]) -> str:
    config = run["config"]
    conditions = run["conditions"]
    reset = run["reset_check"]
    chart = _svg_chart(conditions, ProbeConfig(**config))
    cards = "".join(_condition_card(condition) for condition in conditions)
    repeat_status = "passed" if reset["counts_exactly_equal"] and reset["initial_state_hashes_equal"] else "failed"
    graph = run["graph"]
    return f"""<!doctype html>
<html lang=\"en\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\"><title>Recorded MaleCNS probe</title>
<style>
:root{{color-scheme:light;--ink:#27352e;--sage:#637665;--paper:#f6f4ec;--line:#cbd3c5;--card:#fffdf7;--accent:#486a7a}}*{{box-sizing:border-box}}body{{margin:0;background:var(--paper);color:var(--ink);font:16px/1.5 system-ui,sans-serif}}main{{max-width:1050px;margin:auto;padding:26px 20px 50px}}header{{border-bottom:1px solid var(--line);padding-bottom:18px}}h1{{font:600 clamp(1.8rem,4vw,3rem)/1.1 Georgia,serif;margin:0 0 8px}}h2{{font:600 1.2rem Georgia,serif;margin:30px 0 10px}}h3{{margin:0;font-size:1rem}}.eyebrow{{color:var(--sage);font-size:.76rem;font-weight:700;letter-spacing:.1em;text-transform:uppercase}}.subtle{{color:#556058;font-size:.9rem;margin:.3rem 0 0}}.notice{{margin:20px 0;padding:14px 16px;border-left:4px solid var(--accent);background:#eaf0ee}}.grid{{display:grid;gap:14px;grid-template-columns:repeat(auto-fit,minmax(220px,1fr))}}.condition{{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:15px;min-width:0}}.numbers{{display:flex;gap:18px;margin:12px 0}}.numbers b{{display:block;font-size:1.3rem}}table{{border-collapse:collapse;width:100%;font-size:.82rem;margin-top:12px}}th,td{{border-top:1px solid var(--line);padding:5px;text-align:right}}th:first-child,td:first-child{{text-align:left}}.chart-wrap{{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px;overflow:auto}}.chart{{min-width:620px;width:100%;height:auto}}.legend{{display:flex;gap:16px;flex-wrap:wrap;margin:10px 2px 0;font-size:.9rem}}.swatch{{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:5px}}.axis{{stroke:#879286;stroke-width:1}}.tick{{fill:#5c665c;font:12px system-ui}}details{{margin-top:22px;padding:12px 15px;background:#eef1e9;border:1px solid var(--line);border-radius:8px}}summary{{cursor:pointer;font-weight:650}}a{{color:#24536b}}code{{font-size:.85em;background:#e5eadf;padding:.12em .3em;border-radius:3px}}@media(max-width:520px){{main{{padding:20px 13px}}.numbers{{gap:10px}}}}</style></head>
<body><main><header><p class=\"eyebrow\">Recorded full-graph observation · not live</p><h1>Fly brain responses</h1><p class=\"subtle\">MaleCNS · {graph["neurons"]:,} neurons · {graph["edges"] / 1_000_000:.2f} M connections · Recorded trial · Learning off</p><p class=\"subtle\">Fresh-construction repeat: <b>{repeat_status}</b> · <a href=\"http://127.0.0.1:8765/\">Back to the fly body</a></p></header>
<section class=\"notice\"><b>Recorded inputs:</b> background-only, left retinal population, right retinal population, and a repeated left trial after a fresh construction. <a href=\"run.json\">Run record</a> · <a href=\"activity.npz\">Exact activity arrays</a> · <a href=\"stimulated-neurons.json\">Stimulated neuron IDs</a>.</section>
<h2>Recorded activity</h2><div class=\"chart-wrap\">{chart}</div><div class=\"legend\"><span><i class=\"swatch\" style=\"background:#858c72\"></i>Background</span><span><i class=\"swatch\" style=\"background:#486a7a\"></i>Left input</span><span><i class=\"swatch\" style=\"background:#9b6547\"></i>Right input</span></div><p class=\"subtle\">Lines show recorded total spikes across all retained nodes. No interpolated activity is shown.</p>
<h2>Conditions</h2><div class=\"grid\">{cards}</div>
<h2>Fresh-construction reset check</h2><p>The left condition and its repeat each begin with a new <code>NativeBrain</code>. Selected initial native state hashes (<code>v</code>, <code>g</code>, and <code>refractory</code>) were <b>{"identical" if reset["initial_state_hashes_equal"] else "different"}</b>; recorded spike arrays were <b>{repeat_status}</b>.</p>
<details><summary>About this recorded trial</summary><p>Input is a fixed retinal-luminance array with source-annotation side labels. The engine uses a pinned native graph and fixed dynamics. The background condition has zero retinal luminance with the recorded native lamina bias, so it is not zero current. Retinal low-pass input updates once per native step; the displayed 5 ms bin stays fixed across conditions because changing it changes the input transform.</p><p>The source-defined left and right groups have different sizes, so their raw totals are not a lateral-preference measure. This probe does not call a plasticity, training, game, FlyGym, or motor-decoding interface, and spikes here do not establish perception or behavior. <a href=\"progress.json\">Progress log</a> · <a href=\"runtime-manifest.json\">Runtime manifest</a>.</p></details>
</main></body></html>"""


def run_probe(config: ProbeConfig) -> Path:
    validate_config(config)
    graph_path = Path(config.graph_path).resolve()
    if not graph_path.is_file():
        raise FileNotFoundError(f"graph path does not exist: {graph_path}")
    output_root = Path(config.output_root).resolve()
    output_root.mkdir(parents=True, exist_ok=True)
    run_dir = output_root / f"{datetime.now(UTC):%Y%m%dT%H%M%SZ}-{hashlib.sha256(str(time.time_ns()).encode()).hexdigest()[:8]}"
    run_dir.mkdir()

    started_at = utc_now()
    write_json(run_dir / "progress.json", {"status": "running", "condition": "preparing", "recorded_at_utc": started_at})
    (run_dir / "progress.html").write_text(progress_html({"condition": "preparing"}), encoding="utf-8")
    NativeBrain = import_native_brain(Path(config.source_root), Path(config.kernel_path))
    probe_brain = NativeBrain(str(graph_path))
    ids = np.asarray(probe_brain.ids, dtype=np.int64)
    superclass = np.asarray(probe_brain.superclass).reshape(-1).astype(str)
    if superclass.size != ids.size:
        raise ValueError("NativeBrain.superclass must align with NativeBrain.ids")
    retina = _bounded_indexes(probe_brain.retina, ids.size, "retina")
    if not retina.size:
        raise ValueError("NativeBrain.retina is empty; no natural retinal input is available")
    side_path = Path(config.retina_sides_json).resolve() if config.retina_sides_json else None
    annotations_path = Path(config.annotations_path).resolve() if config.annotations_path else None
    retina_sides = resolve_retina_sides(probe_brain, retina, side_path, annotations_path)
    left_positions = np.flatnonzero(retina_sides == config.left_side).astype(np.int64)
    right_positions = np.flatnonzero(retina_sides == config.right_side).astype(np.int64)
    if not left_positions.size or not right_positions.size:
        observed = sorted(set(retina_sides.tolist()))
        raise ValueError(f"rootSide labels {config.left_side!r}/{config.right_side!r} did not both map retinal neurons; observed {observed}")

    groups = {
        "all_retained_nodes": np.arange(ids.size, dtype=np.int64),
        "retina": retina,
        "lamina": _bounded_indexes(probe_brain.lamina, ids.size, "lamina"),
        "sugar": _bounded_indexes(probe_brain.sugar, ids.size, "sugar"),
    }
    stimulated = []
    for condition_name, positions in (("left", left_positions), ("right", right_positions)):
        for retina_position in positions:
            node_index = int(retina[retina_position])
            stimulated.append({
                "condition": condition_name,
                "retina_position": int(retina_position),
                "node_index": node_index,
                "root_id": int(ids[node_index]),
                "superclass": str(superclass[node_index]),
                "rootSide": str(retina_sides[retina_position]),
            })
    write_json(run_dir / "stimulated-neurons.json", {"count": len(stimulated), "neurons": stimulated})

    conditions_spec = [
        ("background_only", np.array([], dtype=np.int64)),
        ("left", left_positions),
        ("right", right_positions),
        ("left_repeat", left_positions),
    ]
    conditions: list[dict[str, Any]] = []
    all_counts: list[np.ndarray] = []
    all_inputs: list[np.ndarray] = []
    for name, positions in conditions_spec:
        condition, counts, luminance = _condition(
            name=name,
            NativeBrain=NativeBrain,
            config=config,
            active_retina_positions=positions,
            groups=groups,
            run_dir=run_dir,
        )
        conditions.append(condition)
        all_counts.append(counts)
        all_inputs.append(luminance)

    repeat = {
        "method": "fresh NativeBrain construction; NativeBrain exposes no seed setter",
        "compared_conditions": ["left", "left_repeat"],
        "initial_state_hashes_equal": conditions[1]["initial_state_sha256"] == conditions[3]["initial_state_sha256"],
        "counts_exactly_equal": bool(np.array_equal(all_counts[1], all_counts[3])),
    }
    manifest_path = Path(config.manifest_path).resolve() if config.manifest_path else None
    manifest = None
    manifest_copy = None
    if manifest_path and manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest_copy = "runtime-manifest.json"
        (run_dir / manifest_copy).write_bytes(manifest_path.read_bytes())

    np.savez_compressed(
        run_dir / "activity.npz",
        neuron_ids=ids,
        spike_counts=np.stack(all_counts),
        input_luminance=np.stack(all_inputs),
        retina_node_indexes=retina,
        retina_root_side=retina_sides,
        lamina_node_indexes=groups["lamina"],
        sugar_node_indexes=groups["sugar"],
    )
    run = {
        "schema": "flybrain.brain_probe.v1",
        "status": "completed" if repeat["counts_exactly_equal"] and repeat["initial_state_hashes_equal"] else "repeatability_failed",
        "started_at_utc": started_at,
        "completed_at_utc": utc_now(),
        "config": asdict(config),
        "graph": {
            "path": str(graph_path),
            "sha256": file_sha256(graph_path),
            "neurons": int(ids.size),
            "edges": int(len(probe_brain.post)),
            "retina_neurons": int(retina.size),
            "native_kernel_path": str(Path(config.kernel_path).resolve()),
            "native_kernel_sha256": file_sha256(Path(config.kernel_path).resolve()),
            "native_manifest": manifest,
            "runtime_manifest_file": manifest_copy,
            "runtime_manifest_sha256": file_sha256(manifest_path) if manifest_path and manifest_path.is_file() else None,
        },
        "assumptions": {
            "engine": "pinned DOOMFLY NativeBrain fixed native dynamics",
            "learning": "not invoked by this probe",
            "input": "retinal luminance plus optional sugar boolean; no arbitrary neuron stimulation",
            "background_condition": "zero retinal luminance with the declared native lamina_bias, not zero current",
            "sampling": "retinal low-pass input is updated once per NativeBrain.step; duration_ms is fixed across conditions and changing it changes the input transform",
            "reset": "fresh NativeBrain construction for every condition",
        },
        "conditions": conditions,
        "reset_check": repeat,
        "raw_data": {
            "activity_file": "activity.npz",
            "activity_sha256": file_sha256(run_dir / "activity.npz"),
            "stimulated_neurons_file": "stimulated-neurons.json",
        },
    }
    write_json(run_dir / "run.json", run)
    (run_dir / "report.html").write_text(report_html(run), encoding="utf-8")
    (run_dir / "progress.html").write_text(
        "<!doctype html><meta charset=\"utf-8\"><title>Probe complete</title><p>Recorded trial complete. <a href=\"report.html\">Open report</a>.</p>",
        encoding="utf-8",
    )
    write_json(run_dir / "progress.json", {"status": run["status"], "completed_at_utc": run["completed_at_utc"]})
    redirect = f'<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="0; url={run_dir.name}/report.html"><a href="{run_dir.name}/report.html">Open latest recorded probe</a>'
    (output_root / "latest.html").write_text(redirect, encoding="utf-8")
    (output_root / "index.html").write_text(redirect, encoding="utf-8")
    if run["status"] != "completed":
        raise RuntimeError(f"Probe retained its report, but reset check failed: {run_dir}")
    return run_dir
