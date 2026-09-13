"""Render a self-contained orientation-bench evidence report from saved JSON.

The renderer reads a completed ``outputs/orientation-bench/<run>`` directory.
It does not rerun an experiment or infer a behavioral conclusion.  Charts and
the paired replay-input gate are derived directly from ``results.json`` and
the saved ``attempt-*.json`` payloads.
"""

from __future__ import annotations

import argparse
import html
import json
import math
import os
from pathlib import Path
from typing import Any


WIDTH = 720
HEIGHT = 230
COLORS = {"live": "#35604e", "fixed": "#a66c33", "replay": "#416c80", "replay_zero": "#7a658a"}


def strict_json(path: Path) -> dict[str, Any]:
    def reject_constant(value: str) -> None:
        raise ValueError(f"{path.name} contains non-finite JSON token {value!r}")

    value = json.loads(path.read_text(encoding="utf-8"), parse_constant=reject_constant)
    if not isinstance(value, dict):
        raise ValueError(f"{path.name} must contain a JSON object")
    return value


def escape(value: Any) -> str:
    return html.escape(str(value), quote=True)


def finite(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) else None


def format_number(value: Any, digits: int = 2, suffix: str = "") -> str:
    number = finite(value)
    return "not reported" if number is None else f"{number:.{digits}f}{suffix}"


def list_of_dicts(value: Any) -> list[dict[str, Any]]:
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def sample_hashes(attempt: dict[str, Any]) -> list[str] | None:
    hashes: list[str] = []
    for sample in list_of_dicts(attempt.get("step_samples")):
        for step in list_of_dicts(sample.get("applied_input_steps")):
            digest = step.get("retina_luminance_sha256")
            if not isinstance(digest, str) or len(digest) != 64:
                return None
            hashes.append(digest)
    return hashes


def attempt_failures(attempt: dict[str, Any], metrics: dict[str, Any]) -> list[str]:
    failures: list[str] = []
    for source in (attempt, metrics):
        for key in ("failures", "errors"):
            value = source.get(key)
            if isinstance(value, list):
                failures.extend(str(item) for item in value if item is not None)
            elif isinstance(value, str) and value:
                failures.append(value)
    if attempt.get("status") not in {None, "completed"}:
        failures.append(f"attempt status: {attempt['status']}")
    return failures


def path(points: list[tuple[float, float]], x_min: float, x_max: float, y_min: float, y_max: float, *, break_wrap: bool = False) -> str:
    if not points:
        return ""
    if len(points) > 240:
        step = math.ceil(len(points) / 240)
        points = points[::step] + ([points[-1]] if points[-1] != points[::step][-1] else [])
    span_x, span_y = max(x_max - x_min, 1e-9), max(y_max - y_min, 1e-9)
    converted = []
    previous_y: float | None = None
    for index, (x, y) in enumerate(points):
        px = 55 + (x - x_min) / span_x * (WIDTH - 75)
        py = HEIGHT - 36 - (y - y_min) / span_y * (HEIGHT - 64)
        command = "M" if index == 0 or (break_wrap and previous_y is not None and abs(y - previous_y) > 180) else "L"
        converted.append(f"{command}{px:.1f},{py:.1f}")
        previous_y = y
    return "".join(converted)


def traces(conditions: list[dict[str, Any]], field: str, title: str, unit: str, *, include_target: bool = False) -> str:
    series: list[tuple[str, list[tuple[float, float]], list[tuple[float, float]]]] = []
    values: list[float] = []
    times: list[float] = []
    for condition in conditions:
        metrics = condition.get("metrics") if isinstance(condition.get("metrics"), dict) else {}
        trajectory = list_of_dicts(metrics.get("trajectory"))
        points = [(finite(row.get("sim_time_s")), finite(row.get(field))) for row in trajectory]
        clean = [(x, y) for x, y in points if x is not None and y is not None]
        target = [(finite(row.get("sim_time_s")), finite(row.get("target_rad"))) for row in trajectory] if include_target else []
        target_clean = [(x, y) for x, y in target if x is not None and y is not None]
        if field.endswith("_rad"):
            clean = [(x, math.degrees(y)) for x, y in clean]
            target_clean = [(x, math.degrees(y)) for x, y in target_clean]
        values.extend(y for _, y in clean); values.extend(y for _, y in target_clean); times.extend(x for x, _ in clean)
        series.append((str(condition.get("condition", "unknown")), clean, target_clean))
    if not times or not values:
        return f'<figure class="chart"><figcaption>{escape(title)}</figcaption><p class="missing">No usable saved trajectory.</p></figure>'
    x_min, x_max = min(times), max(times)
    if field == "heading_rad":
        y_min, y_max = -180.0, 180.0
    elif field == "error_rad":
        y_min, y_max = 0.0, 180.0
    else:
        y_min, y_max = min(values), max(values)
        pad = max((y_max - y_min) * .08, .05)
        y_min, y_max = y_min - pad, y_max + pad
    lines = []
    target_drawn = False
    for name, points, target in series:
        color = COLORS.get(name, "#596b63")
        if points:
            lines.append(f'<path d="{path(points, x_min, x_max, y_min, y_max, break_wrap=field == "heading_rad")}" stroke="{color}" />')
        if target and not target_drawn:
            lines.append(f'<path d="{path(target, x_min, x_max, y_min, y_max, break_wrap=field == "heading_rad")}" class="target" />')
            target_drawn = True
    legend = "".join(f'<span><i style="background:{COLORS.get(name, "#596b63")}"></i>{escape(name.replace("_", " "))}</span>' for name, _, _ in series)
    if include_target:
        legend += '<span><i class="target-key"></i>held cue target</span>'
    svg = f'''<svg viewBox="0 0 {WIDTH} {HEIGHT}" role="img" aria-label="{escape(title)}">
      <line class="axis" x1="55" y1="{HEIGHT - 36}" x2="{WIDTH - 20}" y2="{HEIGHT - 36}" /><line class="axis" x1="55" y1="20" x2="55" y2="{HEIGHT - 36}" />
      <text x="55" y="{HEIGHT - 14}">{x_min:.2f} s</text><text x="{WIDTH - 75}" y="{HEIGHT - 14}">{x_max:.2f} s</text>
      <text x="7" y="28">{y_max:.1f} {escape(unit)}</text><text x="7" y="{HEIGHT - 39}">{y_min:.1f} {escape(unit)}</text>{''.join(lines)}</svg>'''
    return f'<figure class="chart"><figcaption>{escape(title)}</figcaption>{svg}<div class="legend">{legend}</div></figure>'


def acquisition(metrics: dict[str, Any]) -> str:
    times = metrics.get("first_sustained_acquisition_s")
    reached = metrics.get("acquisition_reached")
    if not isinstance(times, list) or not isinstance(reached, list):
        return "not reported"
    values = []
    for index, value in enumerate(times):
        status = reached[index] if index < len(reached) else None
        values.append(f"cue {index + 1}: {format_number(value, 2, ' s') if status is True else 'not reached'}")
    return "; ".join(values) if values else "not reported"


def table_rows(conditions: list[dict[str, Any]], attempts: dict[str, tuple[Path, dict[str, Any]]]) -> str:
    rows = []
    for condition in conditions:
        name = str(condition.get("condition", "unknown"))
        metrics = condition.get("metrics") if isinstance(condition.get("metrics"), dict) else {}
        attempt_path, attempt = attempts.get(name, (None, {}))
        failures = attempt_failures(attempt, metrics)
        raw = f'<a href="{escape(attempt_path.name)}">raw attempt</a>' if attempt_path else "raw attempt missing"
        rows.append("<tr>" + "".join((
            f"<th>{escape(name.replace('_', ' '))}<br><small>{raw}</small></th>",
            f"<td>{escape(str(condition.get('status') or attempt.get('status', 'not reported')))}</td>",
            f"<td>{format_number(metrics.get('sample_count'), 0)} / {format_number(metrics.get('usable_heading_samples'), 0)} usable<br><small>{format_number(metrics.get('missing_heading_samples'), 0)} missing</small></td>",
            f"<td>{format_number(metrics.get('angular_mae_deg'), 1, '°')}</td>",
            f"<td>{format_number(finite(metrics.get('on_target_fraction')) * 100 if finite(metrics.get('on_target_fraction')) is not None else None, 1, '%')}</td>",
            f"<td>{escape(acquisition(metrics))}</td>",
            f"<td>{escape('; '.join(failures) if failures else 'none reported')}</td>",
        )) + "</tr>")
    return "".join(rows)


def report(run_dir: Path, output: Path, metrics_path: Path | None = None) -> Path:
    run_dir = run_dir.resolve()
    output = output.resolve()
    raw_results_path = run_dir / "results.json"
    results = strict_json(raw_results_path)
    plan = strict_json(run_dir / "plan.json")
    if results.get("schema") != "flybrain.orientation.aggregate.v1" or results.get("status") != "completed":
        raise ValueError("report requires a completed flybrain.orientation.aggregate.v1 results.json")
    metrics_path = (metrics_path or raw_results_path).resolve()
    metrics_source = strict_json(metrics_path)
    result_conditions = list_of_dicts(metrics_source.get("conditions"))
    if not result_conditions:
        raise ValueError("metrics file has no condition records")
    attempts: dict[str, tuple[Path, dict[str, Any]]] = {}
    for path_item in sorted(run_dir.glob("attempt-*.json")):
        attempt = strict_json(path_item)
        name = attempt.get("condition")
        if isinstance(name, str) and name not in attempts:
            attempts[name] = (path_item, attempt)
    result_by_name = {item.get("condition"): item for item in result_conditions if isinstance(item.get("condition"), str)}
    raw_result_names = [item.get("condition") for item in list_of_dicts(results.get("conditions"))]
    expected = plan.get("parameters", {}).get("conditions", []) if isinstance(plan.get("parameters"), dict) else []
    names: list[str] = []
    for name in [*expected, *raw_result_names, *result_by_name, *attempts]:
        if isinstance(name, str) and name not in names:
            names.append(name)
    conditions = [result_by_name.get(name, {"condition": name, "status": "missing from results", "metrics": {}}) for name in names]
    live = attempts.get("live")
    live_hashes = sample_hashes(live[1]) if live else None
    gates = []
    for paired_name in ("replay", "replay_zero"):
        paired = attempts.get(paired_name)
        paired_hashes = sample_hashes(paired[1]) if paired else None
        exact = bool(live_hashes is not None and paired_hashes is not None and live_hashes == paired_hashes and len(live_hashes) > 0)
        detail = (f"{len(live_hashes)} live and {len(paired_hashes)} {paired_name} 5 ms luminance hashes match in order."
                  if exact else f"live hashes: {'missing' if live_hashes is None else len(live_hashes)}; {paired_name} hashes: {'missing' if paired_hashes is None else len(paired_hashes)}. This is not a matched comparison.")
        gates.append((paired_name, exact, detail))
    research = plan.get("research") if isinstance(plan.get("research"), dict) else {}
    limitations = research.get("limitations") if isinstance(research.get("limitations"), list) else []
    criteria = research.get("success_criteria") if isinstance(research.get("success_criteria"), list) else []
    def href(path: Path) -> str:
        return escape(os.path.relpath(path, output.parent).replace("\\", "/"))

    links = f'<a href="plan.json">plan.json</a> · <a href="{href(raw_results_path)}">results.json (raw)</a> · <a href="{href(metrics_path)}">{escape(metrics_path.name)} (metrics)</a>'
    if live: links += f' · <a href="{escape(live[0].name)}">live attempt</a>'
    for paired_name in ("replay", "replay_zero"):
        if paired_name in attempts:
            links += f' · <a href="{escape(attempts[paired_name][0].name)}">{escape(paired_name)} attempt</a>'
    output.parent.mkdir(parents=True, exist_ok=True)
    document = f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Orientation bench · saved run</title><style>
:root{{--paper:#f4f0e3;--card:#fffdf6;--ink:#173c33;--moss:#35604e;--line:#c9d3c2;--muted:#617469;--blue:#416c80;--warn:#a66c33}}*{{box-sizing:border-box}}body{{margin:0;background:var(--paper);color:var(--ink);font:16px/1.45 Arial,sans-serif}}main{{width:min(1120px,100%);margin:auto;padding:28px 18px 44px}}.eyebrow{{margin:0;color:var(--moss);font-size:.72rem;font-weight:700;letter-spacing:.1em;text-transform:uppercase}}h1,h2{{font-family:Georgia,serif;letter-spacing:-.025em}}h1{{margin:.15rem 0 .4rem;font-size:clamp(2rem,5vw,3.4rem);line-height:1}}h2{{margin:0 0 .5rem;font-size:1.25rem}}.lede,.muted{{color:var(--muted)}}.run-note{{margin:.5rem 0 0;color:var(--moss);font-size:.83rem;font-weight:700}}.card{{margin-top:16px;padding:17px;border:1px solid var(--line);border-radius:15px;background:var(--card);box-shadow:0 7px 24px #253a2a12}}.boundary{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:9px}}.boundary div{{padding:10px;border-radius:9px;background:#f1f5ed}}.boundary b{{display:block;font-size:.73rem;text-transform:uppercase;letter-spacing:.06em;color:var(--moss)}}.boundary span{{display:block;margin-top:4px;font-size:.87rem}}.gate{{border-left:5px solid var(--moss)}}.gate.warn{{border-left-color:var(--warn)}}details summary{{cursor:pointer;color:var(--moss);font-weight:700}}details[open] summary{{margin-bottom:10px}}table{{width:100%;border-collapse:collapse;font-size:.82rem}}th,td{{padding:9px 7px;border-top:1px solid var(--line);vertical-align:top;text-align:left}}th{{font-family:Georgia,serif;text-transform:capitalize}}small{{color:var(--muted)}}.charts{{display:grid;grid-template-columns:1fr 1fr;gap:14px}}figure{{min-width:0;margin:0;padding:10px;border:1px solid var(--line);border-radius:10px;background:#fafbf6}}figcaption{{font-weight:700;font-size:.88rem}}svg{{display:block;width:100%;height:auto;margin-top:4px}}svg path{{fill:none;stroke-width:2.5;stroke-linejoin:round;stroke-linecap:round}}svg .target{{stroke:#85958b;stroke-width:1.5;stroke-dasharray:6 5}}svg .axis{{stroke:#bdc9bd;stroke-width:1}}svg text{{fill:#617469;font:12px Arial,sans-serif}}.legend{{display:flex;flex-wrap:wrap;gap:8px;margin:4px 0 0;font-size:.7rem;color:var(--muted)}}.legend i{{display:inline-block;width:11px;height:3px;margin:0 3px 2px 0;vertical-align:middle}}.target-key{{background:repeating-linear-gradient(90deg,#85958b 0 4px,transparent 4px 7px)}}ul{{margin:.4rem 0 0;padding-left:1.15rem}}a{{color:var(--moss);font-weight:700;text-underline-offset:3px}}.missing{{color:var(--muted)}}@media(max-width:720px){{.boundary,.charts{{grid-template-columns:1fr}}table{{display:block;overflow:auto}}}}
</style></head><body><main>
<p class="eyebrow">Saved local orientation experiment · {escape(plan.get('name', run_dir.name))}</p><h1>Orientation comparison</h1><p class="lede">{escape(research.get('question', 'Question not recorded.'))}</p><p class="run-note">Fixed neural dynamics · learning off · engineered body adapter</p>
<section class="card"><p class="eyebrow">Condition record</p><h2>Condition comparison</h2><table><thead><tr><th>Condition</th><th>Status</th><th>Samples</th><th>Angular MAE</th><th>On target %</th><th>Sustained acquisition</th><th>Failures</th></tr></thead><tbody>{table_rows(conditions, attempts)}</tbody></table></section>
<section class="card"><p class="eyebrow">Recorded trajectories</p><div class="charts">{traces(conditions, 'heading_rad', 'Heading and held cue target', '°', include_target=True)}{traces(conditions, 'error_rad', 'Angular error', '°')}</div></section>
<details class="card"><summary>Evidence and provenance</summary><section class="boundary"><div><b>Metrics source</b><span>{escape(metrics_path.name)} · {escape(metrics_source.get('schema', 'schema not recorded'))}</span></div><div><b>Raw results</b><span>{escape(raw_results_path.name)} · {escape(results.get('status', 'status not recorded'))}</span></div><div><b>Generated</b><span>{escape(metrics_source.get('generated_utc', results.get('generated_utc', 'time not recorded')))}</span></div></section><section class="gate{' ' if all(item[1] for item in gates) else ' warn'}"><p class="eyebrow">Paired replay input-hash gates</p><h2>{escape('all available gates passed' if all(item[1] for item in gates) else 'one or more gates not passed / not evaluable')}</h2>{''.join(f'<p><b>{escape(name.replace("_", " "))}:</b> {escape(detail)}</p>' for name, _, detail in gates)}<p>This gate is derived from <code>applied_input_steps[].retina_luminance_sha256</code> in saved attempt payloads.</p><p class="muted">{links}</p></section></details>
<section class="card"><p class="eyebrow">Saved research frame</p><h2>Criteria and limits</h2><p><b>Hypothesis:</b> {escape(research.get('hypothesis', 'not recorded'))}</p><p><b>Success criteria:</b></p><ul>{''.join(f'<li>{escape(item)}</li>' for item in criteria) or '<li>not recorded</li>'}</ul><p><b>Limitations:</b></p><ul>{''.join(f'<li>{escape(item)}</li>' for item in limitations) or '<li>not recorded</li>'}</ul><p class="muted">Interpretation remains pending. This page reports saved controls and measurements; it does not establish natural orientation, perception, learning, or general competence.</p></section>
</main></body></html>'''
    output.write_text(document, encoding="utf-8")
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=Path, help="Completed outputs/orientation-bench run directory")
    parser.add_argument("--output", type=Path, help="Defaults to report.html in the run directory")
    parser.add_argument("--metrics", type=Path, help="Optional corrected derived metrics JSON; raw results.json remains linked")
    args = parser.parse_args()
    output = args.output or args.run_dir / "report.html"
    print(report(args.run_dir, output, args.metrics))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
