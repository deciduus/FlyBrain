"""Render a self-contained directional-calibration report from saved raw runs."""

from __future__ import annotations

import argparse
from html import escape
import json
import math
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_NEURAL = PROJECT_ROOT / "outputs" / "neural-calibration" / "20260913T074744706284Z-a8545de4"
DEFAULT_MOTOR = PROJECT_ROOT / "outputs" / "motor-calibration" / "20260913T074349-960594600Z"
DEFAULT_OUTPUT = PROJECT_ROOT / "outputs" / "direction-calibration" / "report.html"


def read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path} is not a JSON object")
    return value


def number(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
        raise ValueError(f"{name} must be finite")
    return float(value)


def link(target: Path, destination: Path, label: str) -> str:
    del destination
    # Report lives in outputs/direction-calibration; all linked artifacts are
    # beneath outputs, so a single parent step reaches their shared root.
    href = Path("..") / target.relative_to(PROJECT_ROOT / "outputs")
    return f'<a href="{escape(href.as_posix())}">{escape(label)}</a>'


def rate(condition: dict[str, Any], key: str) -> float:
    values = condition["late_window"]["readout_rate_sums_mean"]
    return number(values[key]["rate_hz_ema_sum_mean"], f"{condition['name']} {key}")


def turn(condition: dict[str, Any]) -> float:
    return number(condition["late_window"]["decoder_mean"]["turn"], f"{condition['name']} turn")


def svg_direction(beacons: list[dict[str, Any]]) -> str:
    width, height = 830, 420
    left, right = 58, 24
    first_top, first_bottom = 32, 202
    second_top, second_bottom = 260, 380
    xs = [number(item["bearing_deg"], "bearing") for item in beacons]
    left_rates = [rate(item, "DNp20:L") for item in beacons]
    right_rates = [rate(item, "DNp20:R") for item in beacons]
    turns = [turn(item) for item in beacons]
    x_min, x_max = min(xs), max(xs)
    rate_max = max(1.0, max(left_rates + right_rates) * 1.1)
    turn_min, turn_max = min(0.0, min(turns)), max(0.1, max(turns) * 1.15)

    def x(value: float) -> float:
        return left + (value - x_min) / (x_max - x_min) * (width - left - right)

    def y_rate(value: float) -> float:
        return first_bottom - value / rate_max * (first_bottom - first_top)

    def y_turn(value: float) -> float:
        return second_bottom - (value - turn_min) / (turn_max - turn_min) * (second_bottom - second_top)

    def points(values: list[float], y_fn) -> str:
        return " ".join(f"{x(bearing):.1f},{y_fn(value):.1f}" for bearing, value in zip(xs, values, strict=True))

    ticks = "".join(
        f'<text class="tick" x="{x(bearing):.1f}" y="{height - 10}" text-anchor="middle">{bearing:+g}°</text>'
        for bearing in xs
    )
    circles = "".join(
        f'<circle class="left-dot" cx="{x(bearing):.1f}" cy="{y_rate(value):.1f}" r="3.5"/>'
        for bearing, value in zip(xs, left_rates, strict=True)
    ) + "".join(
        f'<circle class="right-dot" cx="{x(bearing):.1f}" cy="{y_rate(value):.1f}" r="3.5"/>'
        for bearing, value in zip(xs, right_rates, strict=True)
    ) + "".join(
        f'<circle class="turn-dot" cx="{x(bearing):.1f}" cy="{y_turn(value):.1f}" r="3.5"/>'
        for bearing, value in zip(xs, turns, strict=True)
    )
    return f'''<svg class="direction-chart" viewBox="0 0 {width} {height}" role="img" aria-label="Recorded DNp20 rates and fixed decoded turn by beacon bearing">
      <line class="axis" x1="{left}" y1="{first_bottom}" x2="{width-right}" y2="{first_bottom}"/>
      <line class="axis" x1="{left}" y1="{first_top}" x2="{left}" y2="{first_bottom}"/>
      <text class="axis-label" x="{left}" y="18">DNp20 late rate, Hz</text>
      <text class="tick" x="{left-8}" y="{first_top+5}" text-anchor="end">{rate_max:.0f}</text>
      <text class="tick" x="{left-8}" y="{first_bottom}" text-anchor="end">0</text>
      <polyline class="left-line" points="{points(left_rates, y_rate)}"/>
      <polyline class="right-line" points="{points(right_rates, y_rate)}"/>
      <line class="axis" x1="{left}" y1="{second_bottom}" x2="{width-right}" y2="{second_bottom}"/>
      <line class="axis" x1="{left}" y1="{second_top}" x2="{left}" y2="{second_bottom}"/>
      <text class="axis-label" x="{left}" y="{second_top-10}">Fixed decoded turn, normalized</text>
      <text class="tick" x="{left-8}" y="{second_top+5}" text-anchor="end">{turn_max:.2f}</text>
      <text class="tick" x="{left-8}" y="{second_bottom}" text-anchor="end">{turn_min:.2f}</text>
      <polyline class="turn-line" points="{points(turns, y_turn)}"/>{circles}{ticks}
      <text class="axis-label" x="{width/2:.1f}" y="{height-1}" text-anchor="middle">Predeclared beacon bearing</text>
    </svg>'''


def svg_motor(left_rate: float, right_rate: float) -> str:
    width, height, center, scale = 620, 158, 310, 150
    maximum = max(abs(left_rate), abs(right_rate), 0.1) * 1.14
    def endpoint(value: float) -> float:
        return center + value / maximum * scale
    return f'''<svg class="motor-chart" viewBox="0 0 {width} {height}" role="img" aria-label="Recorded physical yaw rates for left and right side stronger body drives">
      <line class="axis" x1="{center-scale}" y1="45" x2="{center+scale}" y2="45"/>
      <line class="axis" x1="{center}" y1="20" x2="{center}" y2="132"/>
      <text class="tick" x="{center-scale}" y="15" text-anchor="start">negative yaw</text><text class="tick" x="{center+scale}" y="15" text-anchor="end">positive yaw</text>
      <line class="motor-left" x1="{center}" y1="73" x2="{endpoint(left_rate):.1f}" y2="73"/><circle class="motor-left" cx="{endpoint(left_rate):.1f}" cy="73" r="7"/>
      <text class="label" x="{center-scale}" y="78">left side stronger [1, 0.5]</text><text class="value" x="{endpoint(left_rate)-10:.1f}" y="61" text-anchor="end">{left_rate:+.3f} rad/s</text>
      <line class="motor-right" x1="{center}" y1="112" x2="{endpoint(right_rate):.1f}" y2="112"/><circle class="motor-right" cx="{endpoint(right_rate):.1f}" cy="112" r="7"/>
      <text class="label" x="{center-scale}" y="117">right side stronger [0.5, 1]</text><text class="value" x="{endpoint(right_rate)+10:.1f}" y="100">{right_rate:+.3f} rad/s</text>
    </svg>'''


def render(neural_dir: Path, motor_dir: Path, output: Path) -> Path:
    neural_dir, motor_dir, output = neural_dir.resolve(), motor_dir.resolve(), output.resolve()
    neural = read_json(neural_dir / "run.json")
    motor = read_json(motor_dir / "report.json")
    manifest = read_json(motor_dir / "manifest.json")
    if neural.get("schema") != "flybrain.neural_calibration.run.v1" or neural.get("status") != "completed":
        raise ValueError("neural run must be a completed neural calibration")
    if motor.get("schema") != "flybrain.motor_calibration.report.v1":
        raise ValueError("motor report has an unexpected schema")
    conditions = neural.get("conditions")
    if not isinstance(conditions, list):
        raise ValueError("neural run has no conditions")
    by_name = {str(item["name"]): item for item in conditions}
    background, side_left, side_right = (by_name[name] for name in ("background", "annotation_left_population", "annotation_right_population"))
    beacons = sorted((item for item in conditions if item.get("kind") == "beacon"), key=lambda item: number(item["bearing_deg"], "bearing"))
    if len(beacons) != 8:
        raise ValueError("expected eight canonical beacon conditions")
    turns = [turn(background)] + [turn(item) for item in beacons]
    natural_quiet = all(
        number(item["late_window"]["decoder_mean"][f"biological_role_{field}"], field) == 0.0
        for item in conditions for field in ("turn", "forward")
    )
    motor_cases = motor["analysis"]["case_summaries"]
    left_yaw = number(motor_cases["left_side_stronger"]["settled_yaw_rate_rad_s"], "left motor yaw")
    right_yaw = number(motor_cases["right_side_stronger"]["settled_yaw_rate_rad_s"], "right motor yaw")
    neural_links = " · ".join([
        link(neural_dir / "run.json", output, "neural run"), link(neural_dir / "submitted-plan.json", output, "neural plan"),
        link(neural_dir / "inputs.npz", output, "input arrays"), link(neural_dir / "retina-source-sides.json", output, "source-side map"),
    ])
    motor_links = " · ".join([
        link(motor_dir / "report.json", output, "motor report"), link(motor_dir / "manifest.json", output, "motor manifest"),
        link(motor_dir / "raw-trials.jsonl", output, "motor raw trials"), link(motor_dir / "resolved-plan.json", output, "motor plan"),
    ])
    sources = neural["provenance"]["before"]
    motor_sources = manifest["provenance"]["sources"]
    rows = []
    for item in [background, side_left, side_right] + beacons:
        label = item["name"].replace("annotation_", "").replace("_population", " population").replace("_", " ")
        rows.append(f"<tr><th>{escape(label)}</th><td>{rate(item, 'DNp20:L'):.2f}</td><td>{rate(item, 'DNp20:R'):.2f}</td><td>{turn(item):+.3f}</td><td>{number(item['late_window']['decoder_mean']['forward'], 'forward'):.3f}</td></tr>")
    question = escape(str(neural["plan"]["research"]["question"]))
    html = f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Directional calibration</title><style>
:root{{--ink:#26362d;--muted:#617068;--sage:#dfe7dc;--paper:#f6f3ea;--card:#fffdf8;--line:#cad5c8;--blue:#2d7186;--orange:#b76040;--turn:#5c4d91;--red:#9e4238}}*{{box-sizing:border-box}}body{{margin:0;background:var(--paper);color:var(--ink);font:16px/1.5 system-ui,sans-serif}}main{{max-width:1080px;margin:auto;padding:28px 20px 60px}}header{{border-bottom:1px solid var(--line);padding-bottom:20px}}h1,h2{{font-family:Georgia,serif;line-height:1.08}}h1{{font-size:clamp(2rem,5vw,3.4rem);margin:0 0 9px}}h2{{font-size:1.35rem;margin:28px 0 11px}}.eyebrow{{color:#4e6756;font-size:.76rem;font-weight:750;letter-spacing:.11em;text-transform:uppercase}}.lede{{font-size:1.1rem;max-width:52rem;margin:.4rem 0 0}}.alert{{margin:20px 0;padding:16px 18px;background:#f7e9df;border-left:4px solid var(--red);border-radius:5px}}.alert b{{display:block;font-size:1.08rem}}.grid{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:13px}}.card{{background:var(--card);border:1px solid var(--line);border-radius:11px;padding:16px;min-width:0}}.metric{{font:700 1.75rem Georgia,serif;margin:.2rem 0}}.muted{{color:var(--muted)}}.plot{{background:var(--card);border:1px solid var(--line);border-radius:11px;padding:13px;overflow:auto}}svg{{display:block;width:100%;height:auto;min-width:620px}}.axis{{stroke:#a7b1a5;stroke-width:1}}.axis-label,.label{{fill:#35453b;font:12px system-ui}}.tick{{fill:#657167;font:11px system-ui}}.value{{fill:#243128;font:600 12px system-ui}}.left-line,.left-dot{{fill:none;stroke:var(--blue);stroke-width:3}}.left-dot{{fill:var(--blue)}}.right-line,.right-dot{{fill:none;stroke:var(--orange);stroke-width:3}}.right-dot{{fill:var(--orange)}}.turn-line,.turn-dot{{fill:none;stroke:var(--turn);stroke-width:3}}.turn-dot{{fill:var(--turn)}}.motor-left{{stroke:var(--blue);fill:var(--blue);stroke-width:7}}.motor-right{{stroke:var(--orange);fill:var(--orange);stroke-width:7}}.legend{{display:flex;flex-wrap:wrap;gap:16px;margin:9px 2px 0;color:var(--muted);font-size:.9rem}}.dot{{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:5px}}table{{width:100%;border-collapse:collapse;font-size:.9rem}}th,td{{border-top:1px solid var(--line);padding:7px;text-align:right}}th:first-child{{text-align:left}}details{{margin-top:25px;background:#eef2eb;border:1px solid var(--line);border-radius:9px;padding:12px 15px}}summary{{cursor:pointer;font-weight:700}}code{{font-size:.84em;overflow-wrap:anywhere}}a{{color:#24556a}}@media(max-width:720px){{main{{padding:22px 13px}}.grid{{grid-template-columns:1fr}}}}
</style></head><body><main><header><p class="eyebrow">Saved calibration · not live</p><h1>Directional calibration</h1><p class="lede">{question}</p></header>
<section class="alert"><b>The fixed BCI turn output is positive for the dark-retina background and every canonical beacon.</b>Background is {turn(background):+.3f}; the eight predeclared beacons span {min(turns[1:]):+.3f} to {max(turns[1:]):+.3f}. A coordinate-sign correction alone therefore cannot remove the directional bias. The natural-role comparator was {"quiet" if natural_quiet else "not uniformly quiet"} in these saved conditions.</section>
<section class="grid"><article class="card"><p class="eyebrow">Neural baseline</p><p class="metric">{turn(background):+.3f}</p><p class="muted">fixed BCI turn under dark retinal luminance</p></article><article class="card"><p class="eyebrow">Left / right light controls</p><p class="metric">{turn(side_left):+.3f} / {turn(side_right):+.3f}</p><p class="muted">fixed BCI turn; controls do separate the selected adapter response</p></article><article class="card"><p class="eyebrow">Physical motor pair</p><p class="metric">{left_yaw:+.3f} / {right_yaw:+.3f}</p><p class="muted">settled yaw rad/s for left-side / right-side stronger CPG drives</p></article></section>
<h2>Canonical beacon response</h2><div class="plot">{svg_direction(beacons)}</div><p class="legend"><span><i class="dot" style="background:#2d7186"></i>DNp20 L late rate</span><span><i class="dot" style="background:#b76040"></i>DNp20 R late rate</span><span><i class="dot" style="background:#5c4d91"></i>Fixed decoded turn</span></p><p class="muted">Each point is the mean over the saved final 0.5 s of a fresh 1 s NativeBrain condition. Rates and turn have separate vertical scales.</p>
<h2>Side-population controls versus dark background</h2><div class="card"><table><thead><tr><th>Input</th><th>DNp20 L Hz</th><th>DNp20 R Hz</th><th>Fixed turn</th><th>Fixed forward</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div>
<h2>Physical direction of the current gait adapter</h2><div class="plot">{svg_motor(left_yaw, right_yaw)}</div><p class="muted">This separate open-loop FlyGym calibration establishes the physical side-to-yaw sign for fixed CPG amplitudes. It does not establish a natural descending-neuron-to-muscle relation.</p>
<h2>What this supports now</h2><div class="card"><p>Selected annotation-side light controls change the fixed visual-neuron BCI. The present canonical beacon protocol still carries a positive baseline and no sign reversal. The natural-role DNa02/DNp09/MDN comparator remains zero here. These are fixed-dynamics calibration observations, not evidence of natural vision, learning, target orientation, or behavioral competence.</p><p>The next world-beacon convention can be evaluated on the separately reserved ±22.5° and ±67.5° bearings after that convention is frozen. This report makes no claim that it solves the observed bias.</p></div>
<details><summary>Evidence and provenance</summary><p><b>Saved neural inputs:</b> {neural_links}</p><p><b>Saved motor inputs:</b> {motor_links}</p><p><b>Neural plan SHA-256:</b> <code>{escape(neural['plan_sha256'])}</code>. Source/provenance was unchanged during the recorded run: <b>{escape(str(neural['provenance']['unchanged_during_run']))}</b>.</p><p><b>Key neural artifact hashes:</b> graph <code>{escape(sources['graph']['sha256'])}</code>; kernel <code>{escape(sources['kernel']['sha256'])}</code>; annotations <code>{escape(sources['annotations']['sha256'])}</code>; runtime <code>{escape(sources['neural_runtime']['sha256'])}</code>.</p><p><b>Motor plan SHA-256:</b> <code>{escape(manifest['raw_plan_sha256'])}</code>; FlyGym turning-controller source <code>{escape(motor_sources['flygym_upstream_controller']['sha256'])}</code>.</p><p class="muted">The background has zero retinal luminance and drive in this record, but the native call retains lamina bias 12. It is not a no-external-neuron-drive control.</p></details>
</main></body></html>'''
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(html, encoding="utf-8")
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--neural-run", type=Path, default=DEFAULT_NEURAL)
    parser.add_argument("--motor-run", type=Path, default=DEFAULT_MOTOR)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    try:
        report = render(args.neural_run, args.motor_run, args.output)
    except Exception as error:
        print(f"calibration report failed: {error}")
        return 1
    print(f"rendered calibration report: {report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
