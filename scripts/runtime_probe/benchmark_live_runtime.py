"""Measure the running local viewer against an independent wall clock."""

from __future__ import annotations

import json
from pathlib import Path
import time
from urllib.request import Request, urlopen

import psutil


ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "outputs" / "probe" / "live_runtime_benchmark.json"
BASE_URL = "http://127.0.0.1:8765"


def request_json(path: str, payload: dict | None = None) -> dict:
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    request = Request(
        BASE_URL + path,
        data=body,
        headers={"Content-Type": "application/json"} if body else {},
        method="POST" if body else "GET",
    )
    with urlopen(request, timeout=10) as response:
        return json.load(response)


def listener_process() -> psutil.Process:
    for connection in psutil.net_connections(kind="tcp"):
        if (
            connection.status == psutil.CONN_LISTEN
            and connection.laddr.ip == "127.0.0.1"
            and connection.laddr.port == 8765
            and connection.pid is not None
        ):
            return psutil.Process(connection.pid)
    raise RuntimeError("No FlyBrain listener found on 127.0.0.1:8765")


def main() -> None:
    deadline = time.perf_counter() + 30
    while True:
        state = request_json("/api/state")
        if state["status"] == "ready":
            break
        if state["status"] == "error" or time.perf_counter() >= deadline:
            raise RuntimeError(f"Runtime did not become ready: {state}")
        time.sleep(0.05)

    process = listener_process()
    reset = request_json("/api/action", {"action": "reset"})
    starting_frame_id = reset["frame_id"]
    cpu_start = process.cpu_times()
    wall_start = time.perf_counter()
    action_started = time.perf_counter()
    request_json(
        "/api/action", {"action": "control", "control": "forward"}
    )
    action_latency_s = time.perf_counter() - action_started
    time.sleep(5.0)
    paused = request_json("/api/action", {"action": "pause"})
    external_wall_s = time.perf_counter() - wall_start
    cpu_end = process.cpu_times()
    cpu_s = (cpu_end.user + cpu_end.system) - (cpu_start.user + cpu_start.system)
    logical_cores = psutil.cpu_count(logical=True) or 1

    with urlopen(BASE_URL + "/api/frame.jpg", timeout=10) as response:
        frame_header_id = int(response.headers["X-Frame-Id"])
        response.read()

    paused_frame_id = paused["frame_id"]
    time.sleep(0.35)
    held = request_json("/api/state")
    after_reset = request_json("/api/action", {"action": "reset"})
    result = {
        "duration_target_s": 5.0,
        "external_wall_s": external_wall_s,
        "sim_time_s": paused["sim_time_s"],
        "external_real_time_factor": paused["sim_time_s"] / external_wall_s,
        "reported_active_wall_s": paused["wall_time_s"],
        "reported_real_time_factor": paused["real_time_factor"],
        "reported_vs_external_rtf_difference": (
            paused["real_time_factor"] - paused["sim_time_s"] / external_wall_s
        ),
        "published_frames": paused_frame_id - starting_frame_id,
        "published_frames_per_external_s": (
            (paused_frame_id - starting_frame_id) / external_wall_s
        ),
        "control_action_latency_ms": action_latency_s * 1000,
        "process_cpu_s": cpu_s,
        "process_cpu_percent_one_logical_core": cpu_s / external_wall_s * 100,
        "logical_cpu_count": logical_cores,
        "process_cpu_percent_machine": (
            cpu_s / external_wall_s / logical_cores * 100
        ),
        "process_rss_mb": process.memory_info().rss / 1024**2,
        "frame_id": {
            "start": starting_frame_id,
            "paused": paused_frame_id,
            "jpeg_header": frame_header_id,
            "held_after_350ms": held["frame_id"],
            "after_reset": after_reset["frame_id"],
        },
        "reset_state": {
            key: after_reset[key]
            for key in (
                "paused",
                "sim_time_s",
                "wall_time_s",
                "control",
                "trial_complete",
                "pause_reason",
            )
        },
    }

    if frame_header_id != paused_frame_id:
        raise AssertionError("JPEG frame ID does not match the paused state")
    if held["frame_id"] != paused_frame_id:
        raise AssertionError("Frame ID advanced while paused")
    if after_reset["frame_id"] <= paused_frame_id:
        raise AssertionError("Frame ID was not monotonic across reset")
    if not after_reset["paused"] or after_reset["trial_complete"]:
        raise AssertionError("Reset did not restore an available paused trial")
    if abs(result["reported_vs_external_rtf_difference"]) > 0.03:
        raise AssertionError("Reported real-time factor disagrees with external wall time")

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
