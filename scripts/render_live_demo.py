"""Compose a shareable, data-bound FlyBrain live-capture video.

The input is a ``flybrain.live_demo_capture.v2`` directory produced by
``record_live_demo.py``.  This renderer only composites captured JPEG frames
and recorded state. It fails if the capture lacks the stimulus, activity, or
frame-timestamp fields needed to make an honest neural/body presentation.
"""

from __future__ import annotations

import argparse
import bisect
import json
import math
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont


CREAM = "#f2eedf"
PAPER = "#fcfaf2"
INK = "#183c33"
MUTED = "#5e7268"
SAGE = "#b9c8ab"
MOSS = "#35604e"
BLUE = "#416c80"
AMBER = "#b47a3c"
LINE = "#c4cfbd"


@dataclass(frozen=True)
class CaptureSample:
    wall_s: float
    sim_s: float | None
    frame_file: Path
    state: dict[str, Any]
    raw: dict[str, Any]


def json_value(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"Expected JSON object: {path}")
    return value


def load_font(size: int, *, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        Path("C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf"),
        Path("C:/Windows/Fonts/georgiab.ttf" if bold else "C:/Windows/Fonts/georgia.ttf"),
    ]
    for candidate in candidates:
        if candidate.exists():
            return ImageFont.truetype(str(candidate), size=size)
    return ImageFont.load_default()


def fit(image: Image.Image, width: int, height: int) -> Image.Image:
    scale = min(width / image.width, height / image.height)
    return image.resize((max(1, round(image.width * scale)), max(1, round(image.height * scale))), Image.Resampling.LANCZOS)


def draw_text(draw: ImageDraw.ImageDraw, xy: tuple[int, int], text: str, font, fill=INK) -> None:
    draw.text(xy, text, font=font, fill=fill)


def rounded_panel(draw: ImageDraw.ImageDraw, box: tuple[int, int, int, int], *, fill=PAPER, outline=LINE) -> None:
    draw.rounded_rectangle(box, radius=16, fill=fill, outline=outline, width=2)


def state_payload(row: dict[str, Any]) -> dict[str, Any]:
    """Accept the recorder's documented nested brain state, never infer fields."""
    candidate = row.get("neural", row.get("brain_state", row.get("brain", row)))
    if isinstance(candidate, dict) and isinstance(candidate.get("state"), dict):
        candidate = candidate["state"]
    if not isinstance(candidate, dict):
        raise ValueError("Capture row has no brain state object")
    required = ("stimulus", "sensory_preview", "activity", "decoder")
    absent = [key for key in required if key not in candidate]
    if absent:
        raise ValueError("Capture lacks required brain fields: " + ", ".join(absent))
    return candidate


def frame_path(capture_dir: Path, row: dict[str, Any]) -> Path:
    value = row.get("frame_file")
    if not isinstance(value, str) or not value:
        raise ValueError("Capture row lacks frame_file; cannot map actual JPEG timing to state")
    path = capture_dir / value
    if not path.is_file():
        raise FileNotFoundError(f"Captured body JPEG is missing: {path}")
    return path


def load_capture(capture_dir: Path) -> tuple[dict[str, Any], list[CaptureSample]]:
    manifest = json_value(capture_dir / "manifest.json")
    if manifest.get("schema") != "flybrain.live_demo_capture.v2":
        raise ValueError("Unsupported capture manifest schema")
    samples: list[CaptureSample] = []
    for line_number, line in enumerate((capture_dir / "states.jsonl").read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        row = json.loads(line)
        if not isinstance(row, dict) or not isinstance(row.get("wall_elapsed_s"), (int, float)):
            raise ValueError(f"Invalid state row {line_number}")
        neural_state = state_payload(row)
        samples.append(CaptureSample(
            wall_s=float(row["wall_elapsed_s"]),
            sim_s=(
                float(neural_state["sim_time_s"])
                if isinstance(neural_state.get("sim_time_s"), (int, float))
                else None
            ),
            frame_file=frame_path(capture_dir, row),
            state=neural_state,
            raw=row,
        ))
    if len(samples) < 2:
        raise ValueError("Capture needs at least two complete state/frame samples")
    samples.sort(key=lambda sample: sample.wall_s)
    if any(right.wall_s <= left.wall_s for left, right in zip(samples, samples[1:])):
        raise ValueError("Capture wall timestamps must be strictly increasing")
    return manifest, samples


def as_number(value: Any, default: float = 0.0) -> float:
    return float(value) if isinstance(value, (int, float)) and math.isfinite(value) else default


def nested_text(value: Any, fallback: str = "—") -> str:
    return value if isinstance(value, str) and value else fallback


def draw_preview(canvas: Image.Image, preview: dict[str, Any], box: tuple[int, int, int, int]) -> None:
    width, height = preview.get("width"), preview.get("height")
    values = preview.get("values")
    draw = ImageDraw.Draw(canvas)
    rounded_panel(draw, box, fill="#e8ede4")
    if not isinstance(width, int) or not isinstance(height, int) or not isinstance(values, list) or len(values) != width * height:
        draw_text(draw, (box[0] + 16, box[1] + 18), "Preview unavailable", load_font(16), MUTED)
        return
    pixels = Image.new("L", (width, height))
    pixels.putdata([max(0, min(255, round(as_number(value) * 255))) for value in values])
    image = pixels.convert("RGB").resize((box[2] - box[0] - 20, box[3] - box[1] - 38), Image.Resampling.NEAREST)
    canvas.paste(image, (box[0] + 10, box[1] + 24))
    draw_text(draw, (box[0] + 11, box[1] + 6), "LIVE RETINAL INPUT", load_font(11, bold=True), MOSS)


def draw_trace(draw: ImageDraw.ImageDraw, box: tuple[int, int, int, int], samples: list[CaptureSample], current_index: int) -> None:
    rounded_panel(draw, box, fill="#edf1e9")
    values = [as_number(sample.state["activity"].get("spikes_interval")) for sample in samples[max(0, current_index - 54):current_index + 1]]
    if not values:
        return
    low, high = min(values), max(values)
    if low == high:
        low, high = max(0, low - 1), high + 1
    x0, y0, x1, y1 = box[0] + 12, box[1] + 24, box[2] - 12, box[3] - 18
    points = []
    for index, value in enumerate(values):
        x = x0 + (x1 - x0) * index / max(1, len(values) - 1)
        y = y1 - (y1 - y0) * (value - low) / (high - low)
        points.append((round(x), round(y)))
    if len(points) > 1:
        draw.line(points, fill=BLUE, width=3, joint="curve")
    draw_text(draw, (box[0] + 11, box[1] + 6), "ACTIVITY · SPIKES / SAMPLE", load_font(11, bold=True), MOSS)
    draw_text(draw, (box[2] - 58, box[1] + 6), f"{high:,.0f}", load_font(10), MUTED)


def draw_readouts(draw: ImageDraw.ImageDraw, state: dict[str, Any], box: tuple[int, int, int, int]) -> None:
    rounded_panel(draw, box)
    draw_text(draw, (box[0] + 12, box[1] + 10), "NEURAL READOUT", load_font(11, bold=True), MOSS)
    readouts = state["activity"].get("readouts")
    if not isinstance(readouts, list) or not readouts:
        draw_text(draw, (box[0] + 12, box[1] + 37), "No reported readout", load_font(15), MUTED)
        return
    keys = ("DNp20:R", "DNp20:L", "DNpe017:R", "DNpe017:L")
    by_key = {f"{item.get('type', '')}:{item.get('side', '')}": item for item in readouts if isinstance(item, dict)}
    adapter_readouts = [by_key[key] for key in keys if key in by_key]
    if not adapter_readouts:
        draw_text(draw, (box[0] + 12, box[1] + 37), "Declared adapter cells unavailable", load_font(15), MUTED)
        return
    rates = [as_number(item.get("rate_hz_ema")) for item in adapter_readouts]
    peak = max(1.0, *rates)
    for index, item in enumerate(adapter_readouts):
        if not isinstance(item, dict):
            continue
        y = box[1] + 35 + index * 31
        label = nested_text(item.get("type")) + (f" {item['side']}" if item.get("side") else "")
        draw_text(draw, (box[0] + 12, y), label, load_font(13), INK)
        track_x, track_w = box[0] + 122, box[2] - box[0] - 192
        draw.rounded_rectangle((track_x, y + 4, track_x + track_w, y + 13), radius=4, fill="#ced8cf")
        rate = as_number(item.get("rate_hz_ema"))
        draw.rounded_rectangle((track_x, y + 4, track_x + round(track_w * rate / peak), y + 13), radius=4, fill=BLUE)
        draw_text(draw, (box[2] - 61, y), f"{rate:.1f} Hz", load_font(12), MUTED)


def draw_body_path(draw: ImageDraw.ImageDraw, samples: list[CaptureSample], current_index: int, box: tuple[int, int, int, int]) -> None:
    """Show only recorded bridge positions, when the capture contains them."""
    all_positions: list[tuple[float, float]] = []
    observed_positions: list[tuple[float, float]] = []
    for sample_index, sample in enumerate(samples):
        body = sample.raw.get("body")
        value = body.get("fly_position_mm") if isinstance(body, dict) else None
        if isinstance(value, list) and len(value) >= 2 and all(isinstance(item, (int, float)) and math.isfinite(item) for item in value[:2]):
            point = (float(value[0]), float(value[1]))
            all_positions.append(point)
            if sample_index <= current_index:
                observed_positions.append(point)
    if len(observed_positions) < 2:
        return
    rounded_panel(draw, box, fill="#fffdf6", outline="#cad5c8")
    xs, ys = [point[0] for point in all_positions], [point[1] for point in all_positions]
    span_x, span_y = max(xs) - min(xs), max(ys) - min(ys)
    draw_text(draw, (box[0] + 7, box[1] + 6), f"BODY PATH · {max(span_x, span_y):.1f} mm", load_font(9, bold=True), MOSS)
    left, top, right, bottom = box[0] + 9, box[1] + 24, box[2] - 9, box[3] - 9
    square_span = max(span_x, span_y, 0.5)
    center_x, center_y = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    scale = min((right - left) / square_span, (bottom - top) / square_span)
    midpoint_x, midpoint_y = (left + right) / 2, (top + bottom) / 2
    points = [(midpoint_x + (x - center_x) * scale, midpoint_y - (y - center_y) * scale) for x, y in observed_positions]
    if len(points) > 1:
        draw.line([(round(x), round(y)) for x, y in points], fill=BLUE, width=2)
    x, y = points[-1]
    draw.ellipse((round(x) - 3, round(y) - 3, round(x) + 3, round(y) + 3), fill=AMBER)


def compose_frame(sample: CaptureSample, samples: list[CaptureSample], index: int, size: tuple[int, int]) -> Image.Image:
    width, height = size
    canvas = Image.new("RGB", size, CREAM)
    draw = ImageDraw.Draw(canvas)
    title = load_font(31, bold=True)
    small = load_font(13)
    body_box = (34, 100, 784, height - 36)
    rounded_panel(draw, body_box)
    brain = sample.state
    stimulus_name = nested_text(brain.get("stimulus", {}).get("type") if isinstance(brain.get("stimulus"), dict) else None).replace("_", " ").upper()
    draw_text(draw, (42, 28), f"ERGOD FLY · {stimulus_name} INPUT", load_font(13, bold=True), MOSS)
    chapter = f"{stimulus_name} CUE → RESPONSE"
    draw_text(draw, (42, 49), chapter, title, INK)
    source = brain.get("source") if isinstance(brain.get("source"), dict) else {}
    neurons = as_number(source.get("neurons"), 0)
    count_text = f"{neurons:,.0f} neurons" if neurons else "neuron count unavailable"
    draw_text(draw, (42, 82), f"Captured local run · {count_text} · fixed neural model · engineered gait adapter", small, MUTED)
    with Image.open(sample.frame_file) as source:
        body = fit(source.convert("RGB"), body_box[2] - body_box[0] - 28, body_box[3] - body_box[1] - 61)
    body_x = body_box[0] + (body_box[2] - body_box[0] - body.width) // 2
    body_y = body_box[1] + 36 + (body_box[3] - body_box[1] - 48 - body.height) // 2
    canvas.paste(body, (body_x, body_y))
    draw_text(draw, (body_box[0] + 14, body_box[1] + 12), "ACTUAL FLYGYM FRAME", load_font(11, bold=True), MOSS)
    draw_body_path(draw, samples, index, (body_box[2] - 139, body_box[3] - 105, body_box[2] - 14, body_box[3] - 14))
    right_x = 812
    draw_preview(canvas, brain["sensory_preview"], (right_x, 100, width - 34, 290))
    draw_readouts(draw, brain, (right_x, 305, width - 34, 462))
    draw_trace(draw, (right_x, 477, width - 34, 584), samples, index)
    rounded_panel(draw, (right_x, 599, width - 34, height - 36), fill="#e8eee1")
    activity = brain["activity"]
    decoder = brain["decoder"]
    active = as_number(activity.get("active_neurons_interval"))
    spikes = as_number(activity.get("spikes_interval"))
    sim = sample.sim_s
    draw_text(draw, (right_x + 13, 611), f"{spikes:,.0f} spikes · {active:,.0f} active", load_font(16, bold=True), INK)
    draw_text(draw, (right_x + 13, 636), f"wall {sample.wall_s:05.2f} s · neural {sim:05.2f} s" if sim is not None else f"wall {sample.wall_s:05.2f} s · neural time unavailable", small, MUTED)
    forward, turn = as_number(decoder.get("forward")), as_number(decoder.get("turn"))
    draw_text(draw, (right_x + 13, 659), f"motor readout  forward {forward:+.2f} · turn {turn:+.2f}", small, BLUE)
    return canvas


def ffmpeg_path() -> str:
    direct = shutil.which("ffmpeg")
    if direct:
        return direct
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def render(capture_dir: Path, output: Path, *, fps: int, max_duration_s: float) -> Path:
    manifest, samples = load_capture(capture_dir)
    if fps <= 0 or max_duration_s <= 0:
        raise ValueError("fps and max_duration_s must be positive")
    started, ended = samples[0].wall_s, samples[-1].wall_s
    duration = min(ended - started, max_duration_s)
    if duration <= 0:
        raise ValueError("Capture has no positive elapsed duration")
    size = (1280, 720)
    output.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg = ffmpeg_path()
    command = [ffmpeg, "-y", "-loglevel", "error", "-nostats", "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "rgb24", "-s", "1280x720", "-r", str(fps), "-i", "-", "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(output)]
    process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    if process.stdin is None:
        raise RuntimeError("Could not open ffmpeg input")
    wall_times = [sample.wall_s for sample in samples]
    contacts: list[Image.Image] = []
    frame_total = max(1, round(duration * fps))
    try:
        for frame_index in range(frame_total):
            wall_time = started + min(duration, frame_index / fps)
            sample_index = max(0, bisect.bisect_right(wall_times, wall_time) - 1)
            image = compose_frame(samples[sample_index], samples, sample_index, size)
            process.stdin.write(image.tobytes())
            if len(contacts) < 6 and frame_index in {round((frame_total - 1) * fraction / 5) for fraction in range(6)}:
                contacts.append(image.copy())
    finally:
        if not process.stdin.closed:
            process.stdin.close()
    stderr = process.stderr.read() if process.stderr else b""
    returncode = process.wait()
    if returncode:
        raise RuntimeError("ffmpeg encoding failed: " + stderr.decode("utf-8", errors="replace")[-1200:])
    contact_sheet = Image.new("RGB", (960, 360), CREAM)
    for index, image in enumerate(contacts):
        thumb = image.resize((320, 180), Image.Resampling.LANCZOS)
        contact_sheet.paste(thumb, ((index % 3) * 320, (index // 3) * 180))
    contact_sheet.save(output.with_name(output.stem + "-contact-sheet.jpg"), quality=92)
    render_manifest = {
        "schema": "flybrain.live_demo_render.v1",
        "capture_manifest": str(capture_dir / "manifest.json"),
        "capture_schema": manifest.get("schema"),
        "output": str(output),
        "contact_sheet": str(output.with_name(output.stem + "-contact-sheet.jpg")),
        "size": list(size), "fps": fps, "frames": frame_total,
        "captured_wall_duration_s": ended - started,
        "rendered_wall_window_s": duration,
        "timing": "Constant-FPS encoding uses the nearest preceding captured state and holds it until a later capture. It does not claim accelerated simulation playback.",
        "data_boundary": "All body JPEGs, stimulus pixels, activity values, readouts, clocks, and motor values originate in the capture. No neural mesh or generated activity is added.",
    }
    output.with_name(output.stem + "-render.json").write_text(json.dumps(render_manifest, indent=2) + "\n", encoding="utf-8")
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture_dir", type=Path)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--fps", type=int, default=24)
    parser.add_argument("--max-duration-s", type=float, default=26.0)
    args = parser.parse_args()
    output = args.output or args.capture_dir / "flybrain-live-highlight.mp4"
    try:
        rendered = render(args.capture_dir, output, fps=args.fps, max_duration_s=args.max_duration_s)
    except Exception as error:
        parser.error(str(error))
    print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
