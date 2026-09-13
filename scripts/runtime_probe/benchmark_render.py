"""Measure offscreen MuJoCo render and JPEG costs at candidate resolutions."""

from __future__ import annotations

from io import BytesIO
import json
import os
from pathlib import Path
import time


PROJECT_ROOT = Path(__file__).resolve().parents[2]
CACHE_DIR = PROJECT_ROOT / ".runtime" / ".cache"
OUTPUT_DIR = PROJECT_ROOT / "outputs" / "probe"
os.environ.setdefault("MPLCONFIGDIR", str(CACHE_DIR / "matplotlib"))

import mujoco
from PIL import Image

from smoke_flygym import make_simulation, reset_trial


def main() -> None:
    fly, camera, sim, _renderer, steps, controller, _thorax = make_simulation(
        render=False
    )
    reset_trial(fly, sim, steps, controller)
    camera_id = mujoco.mj_name2id(
        sim.mj_model, mujoco.mjtObj.mjOBJ_CAMERA, camera.name
    )
    report = {}
    for height, width in ((240, 320), (360, 480), (480, 640)):
        renderer = mujoco.Renderer(sim.mj_model, height=height, width=width)
        renderer.update_scene(sim.mj_data, camera_id)
        renderer.render()
        render_started = time.perf_counter()
        frames = []
        for _ in range(30):
            renderer.update_scene(sim.mj_data, camera_id)
            frames.append(renderer.render().copy())
        render_s = time.perf_counter() - render_started
        encode_started = time.perf_counter()
        byte_counts = []
        for frame in frames:
            out = BytesIO()
            Image.fromarray(frame).save(out, format="JPEG", quality=86)
            byte_counts.append(out.tell())
        encode_s = time.perf_counter() - encode_started
        renderer.close()
        report[f"{width}x{height}"] = {
            "render_mean_ms": render_s / len(frames) * 1000,
            "jpeg_mean_ms": encode_s / len(frames) * 1000,
            "combined_max_fps": len(frames) / (render_s + encode_s),
            "jpeg_mean_bytes": sum(byte_counts) / len(byte_counts),
        }
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUTPUT_DIR / "render_benchmark.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
