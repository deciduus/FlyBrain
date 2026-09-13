"""Capture a short local body/neural bridge demo without issuing commands.

Every JSONL row contains the full state objects returned by the body and
neural services, plus the wall-clock time at which each sequential GET
completed. JPEGs are saved when the body frame id changes; later rows point
to the most recent saved frame so a compositor can preserve observed timing.
"""

from __future__ import annotations

import argparse
import json
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.request import Request, urlopen


def get_json(url: str) -> dict:
    request = Request(url, headers={"Accept": "application/json"})
    with urlopen(request, timeout=2.0) as response:
        value = json.loads(response.read().decode("utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"Expected JSON object from {url}")
    return value


def get_frame(url: str) -> tuple[bytes, str | None]:
    request = Request(url, headers={"Accept": "image/jpeg"})
    with urlopen(request, timeout=2.0) as response:
        return response.read(), response.headers.get("X-Frame-Id")


def _new_run_dir(output_root: Path) -> Path:
    stem = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ-live")
    run_dir = output_root / stem
    suffix = 1
    while run_dir.exists():
        run_dir = output_root / f"{stem}-{suffix}"
        suffix += 1
    return run_dir


def record(base_url: str, neural_url: str, output_root: Path, duration_s: float, fps: float) -> Path:
    if duration_s <= 0 or fps <= 0:
        raise ValueError("duration_s and fps must be positive")
    base_url = base_url.rstrip("/")
    neural_url = neural_url.rstrip("/")
    started = time.monotonic()
    run_dir = _new_run_dir(output_root)
    frames_dir = run_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=False)
    states_path = run_dir / "states.jsonl"
    errors: list[dict] = []
    frame_count = 0
    sample_count = 0
    last_frame_id: str | None = None
    last_frame_file: str | None = None
    saw_frame_id = False
    next_sample = started
    interval = 1.0 / fps

    with states_path.open("w", encoding="utf-8") as states:
        while time.monotonic() - started < duration_s:
            sample_started = time.monotonic()
            sample_started_elapsed = sample_started - started
            try:
                neural = get_json(f"{neural_url}/api/state")
                neural_elapsed = time.monotonic() - started
                body = get_json(f"{base_url}/api/state")
                body_elapsed = time.monotonic() - started
                frame, frame_id = get_frame(f"{base_url}/api/frame.jpg")
                frame_elapsed = time.monotonic() - started

                if frame_id is None or not saw_frame_id or frame_id != last_frame_id:
                    frame_file = Path("frames") / f"frame-{frame_count:06d}.jpg"
                    (run_dir / frame_file).write_bytes(frame)
                    frame_count += 1
                    last_frame_id = frame_id
                    saw_frame_id = True
                    last_frame_file = frame_file.as_posix()

                row = {
                    "sample_id": sample_count,
                    "wall_elapsed_s": frame_elapsed,
                    "sample_started_wall_elapsed_s": sample_started_elapsed,
                    "neural_observed_wall_elapsed_s": neural_elapsed,
                    "body_observed_wall_elapsed_s": body_elapsed,
                    "frame_observed_wall_elapsed_s": frame_elapsed,
                    "captured_at_utc": datetime.now(UTC).isoformat(),
                    "neural": neural,
                    "body": body,
                    "frame_id": frame_id,
                    "frame_file": last_frame_file,
                }
                states.write(json.dumps(row, allow_nan=False) + "\n")
                states.flush()
                sample_count += 1
            except Exception as exc:  # Preserve gaps without inventing samples.
                errors.append({
                    "sample_started_wall_elapsed_s": sample_started_elapsed,
                    "error": str(exc),
                })
            next_sample += interval
            time.sleep(max(0.0, next_sample - time.monotonic()))

    manifest = {
        "schema": "flybrain.live_demo_capture.v2",
        "source": "sequential local GET /api/state (body and neural) and GET /api/frame.jpg",
        "base_url": base_url,
        "neural_url": neural_url,
        "duration_requested_s": duration_s,
        "target_poll_fps": fps,
        "samples": sample_count,
        "frames": frame_count,
        "errors": errors,
        "frame_policy": "Save on changed X-Frame-Id; each row references the latest saved frame, so repeated rows may share frame_file.",
        "timing_note": "Body, neural, and frame GETs are sequential observations with separate wall-clock timestamps; they are not an atomic sample. Preserve wall_elapsed gaps during composition and do not describe playback as accelerated simulation.",
    }
    (run_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return run_dir


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8765")
    parser.add_argument("--neural-url", default="http://127.0.0.1:8767")
    parser.add_argument("--output-root", type=Path, default=Path("outputs/live-demo"))
    parser.add_argument("--duration-s", type=float, default=10.0)
    parser.add_argument("--fps", type=float, default=12.0, help="Target polling rate, not encoded movie FPS.")
    args = parser.parse_args()
    run_dir = record(args.base_url, args.neural_url, args.output_root, args.duration_s, args.fps)
    print(run_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
