"""Run the bounded, genuine sensory-to-body highlight protocol.

This orchestrator only sends declared stimulus/lifecycle actions to the local
neural service. It never supplies motor drives or fabricates activity. The
body/neural state and JPEG capture are delegated to ``record_live_demo``;
command request/acknowledgement timing is saved beside that capture.
"""

from __future__ import annotations

import argparse
import json
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from record_live_demo import get_json, record


CAPTURE_S = 25.0
POLL_FPS = 12.0


def post_json(url: str, payload: dict) -> tuple[int, dict]:
    request = Request(
        url.rstrip("/") + "/api/action",
        data=json.dumps(payload, separators=(",", ":")).encode("utf-8"),
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=10.0) as response:
            body = json.loads(response.read().decode("utf-8"))
            if not isinstance(body, dict):
                raise RuntimeError("action response was not a JSON object")
            return int(response.status), body
    except HTTPError as error:
        detail = error.read(16_384).decode("utf-8", "replace")
        raise RuntimeError(f"HTTP {error.code}: {detail}") from error
    except (URLError, TimeoutError, json.JSONDecodeError) as error:
        raise RuntimeError(str(error)) from error


def _write_protocol(path: Path, protocol: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(protocol, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def _validate_capture(run_dir: Path, events: list[dict]) -> dict:
    """Reject a nominal capture that lacks actual observations or responses."""
    manifest_path = run_dir / "manifest.json"
    states_path = run_dir / "states.jsonl"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    rows = [json.loads(line) for line in states_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    stimulus_types = {
        row.get("neural", {}).get("stimulus", {}).get("type")
        for row in rows
    }
    connected_times = [
        float(row["body"]["sim_time_s"])
        for row in rows
        if row.get("body", {}).get("bridge", {}).get("connected")
        and isinstance(row.get("body", {}).get("sim_time_s"), (int, float))
    ]
    stimulus_ack_labels = {
        "select_left_stimulus", "switch_right_stimulus", "switch_beacon_stimulus"
    }
    stimulus_acks = all(
        event.get("ok") for event in events if event.get("label") in stimulus_ack_labels
    ) and all(
        any(event.get("label") == label and event.get("ok") for event in events)
        for label in stimulus_ack_labels
    )
    checks = {
        "samples_gt_1": int(manifest.get("samples", 0)) > 1 and len(rows) > 1,
        "frames_gt_1": int(manifest.get("frames", 0)) > 1,
        "capture_errors_empty": not manifest.get("errors"),
        "three_stimulus_commands_acknowledged": stimulus_acks,
        "three_stimulus_types_observed": stimulus_types >= {"left", "right", "beacon"},
        "body_connected_advancement_observed": (
            len(connected_times) > 1 and max(connected_times) - min(connected_times) > 0.02
        ),
    }
    if not all(checks.values()):
        failed = [name for name, passed in checks.items() if not passed]
        raise RuntimeError(f"Capture validation failed: {', '.join(failed)}")
    return {
        **checks,
        "observed_stimulus_types": sorted(item for item in stimulus_types if item is not None),
        "connected_body_rows": len(connected_times),
        "body_connected_sim_time_span_s": max(connected_times) - min(connected_times),
        "samples": len(rows),
        "frames": int(manifest.get("frames", 0)),
    }


def _fallback_protocol_path(output_root: Path) -> Path:
    output_root.mkdir(parents=True, exist_ok=True)
    stem = datetime.now(UTC).strftime("highlight-protocol-failed-%Y%m%dT%H%M%S%fZ")
    path = output_root / f"{stem}.json"
    suffix = 1
    while path.exists():
        path = output_root / f"{stem}-{suffix}.json"
        suffix += 1
    return path


def run_protocol(*, base_url: str, neural_url: str, output_root: Path) -> Path:
    protocol_started = time.monotonic()
    events: list[dict] = []
    capture_result: dict[str, object] = {}
    capture_thread: threading.Thread | None = None
    capture_started: float | None = None

    protocol: dict = {
        "schema": "flybrain.live_highlight_protocol.v1",
        "started_utc": datetime.now(UTC).isoformat(),
        "capture_duration_s": CAPTURE_S,
        "capture_poll_fps": POLL_FPS,
        "stimulus_schedule": [
            {"at_wall_s": 0.0, "stimulus": "left"},
            {"at_wall_s": 8.0, "stimulus": "right"},
            {"at_wall_s": 16.0, "stimulus": "beacon", "beacon_angle_rad": 0.9, "beacon_width": 0.18},
        ],
        "events": events,
        "capture": None,
        "cleanup": [],
        "errors": [],
        "timing_note": "Command timestamps use this protocol's monotonic wall clock. Capture rows use record_live_demo's monotonic clock; the clocks start within the capture-thread launch boundary. Requests and acknowledgements are sequential and are not atomic with state/frame rows.",
    }

    def action(label: str, service_url: str, payload: dict) -> dict:
        requested = time.monotonic()
        event = {
            "label": label,
            "service_url": service_url,
            "payload": payload,
            "requested_wall_elapsed_s": requested - protocol_started,
        }
        events.append(event)
        try:
            status, ack = post_json(service_url, payload)
        except Exception as error:
            event.update({
                "ok": False,
                "acknowledged_wall_elapsed_s": time.monotonic() - protocol_started,
                "error": str(error),
            })
            raise
        event.update({
            "ok": True,
            "http_status": status,
            "acknowledged_wall_elapsed_s": time.monotonic() - protocol_started,
            "ack": ack,
        })
        return ack

    def wait_until(deadline: float) -> None:
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return
            time.sleep(min(0.1, remaining))

    try:
        body_initial = get_json(base_url.rstrip("/") + "/api/state")
        neural_initial = get_json(neural_url.rstrip("/") + "/api/state")
        if body_initial.get("status") != "ready" or neural_initial.get("status") != "ready":
            raise RuntimeError("Both body and neural services must report ready before capture")

        # Establish a known paused/reset state before selecting the sensory cue.
        action("pause_before_reset", neural_url, {"action": "pause"})
        action("reset_neural_and_requested_body", neural_url, {"action": "reset"})
        action("reset_body_explicitly", base_url, {"action": "reset"})
        action("select_left_stimulus", neural_url, {
            "action": "stimulus", "stimulus": {"type": "left", "parameters": {}},
        })
        action("body_connect", neural_url, {"action": "body_connect", "enabled": True})
        action("recording_start", neural_url, {"action": "recording", "enabled": True})

        capture_started = time.monotonic()

        def capture_worker() -> None:
            try:
                capture_result["run_dir"] = str(record(
                    base_url, neural_url, output_root, CAPTURE_S, POLL_FPS
                ))
            except BaseException as error:  # Re-raise in the caller after cleanup.
                capture_result["error"] = error
                # record() creates its attempt directory before polling. Keep
                # that folder discoverable even if an unexpected write error
                # prevents it from returning normally.
                candidates = [
                    path for path in output_root.glob("*-live")
                    if path.is_dir()
                ]
                if candidates:
                    capture_result["run_dir"] = str(max(candidates, key=lambda path: path.stat().st_mtime_ns))

        capture_thread = threading.Thread(target=capture_worker, name="flybrain-live-capture")
        capture_thread.start()
        action("resume_for_capture", neural_url, {"action": "resume"})

        wait_until(capture_started + 8.0)
        action("switch_right_stimulus", neural_url, {
            "action": "stimulus", "stimulus": {"type": "right", "parameters": {}},
        })
        wait_until(capture_started + 16.0)
        action("switch_beacon_stimulus", neural_url, {
            "action": "stimulus",
            "stimulus": {"type": "beacon", "parameters": {
                "beacon_angle_rad": 0.9, "beacon_width": 0.18,
            }},
        })
        wait_until(capture_started + 24.6)
        action("pause_at_capture_end", neural_url, {"action": "pause"})
        action("recording_stop", neural_url, {"action": "recording", "enabled": False})
        capture_thread.join(timeout=10.0)
        if capture_thread.is_alive():
            raise RuntimeError("capture thread did not finish")
        if "error" in capture_result:
            raise capture_result["error"]  # type: ignore[misc]
        run_dir = Path(str(capture_result["run_dir"]))
        protocol["capture"] = {"run_dir": str(run_dir), "completed": True}
        protocol["capture"]["checks"] = _validate_capture(run_dir, events)
    except BaseException as error:
        protocol["errors"].append({"stage": "protocol", "error": str(error)})
        raise
    finally:
        # Do not reset services while the read-only recorder can still append
        # rows. An unexpected recorder failure still retains its attempt folder.
        if capture_thread is not None and capture_thread.is_alive():
            capture_thread.join()
        # Preserve each cleanup attempt and leave both services paused/reset/off.
        for label, service_url, payload in (
            ("cleanup_pause", neural_url, {"action": "pause"}),
            ("cleanup_recording_stop", neural_url, {"action": "recording", "enabled": False}),
            ("cleanup_neural_reset", neural_url, {"action": "reset"}),
            ("cleanup_body_disconnect", neural_url, {"action": "body_connect", "enabled": False}),
            ("cleanup_body_reset", base_url, {"action": "reset"}),
        ):
            try:
                status, ack = post_json(service_url, payload)
                protocol["cleanup"].append({"label": label, "ok": True, "http_status": status, "ack": ack})
            except Exception as error:
                protocol["cleanup"].append({"label": label, "ok": False, "error": str(error)})

        protocol["completed_utc"] = datetime.now(UTC).isoformat()
        run_dir_value = capture_result.get("run_dir")
        protocol_path = (
            Path(str(run_dir_value)) / "protocol.json"
            if run_dir_value else _fallback_protocol_path(output_root)
        )
        protocol["protocol_path"] = str(protocol_path)
        _write_protocol(protocol_path, protocol)

    return protocol_path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8765")
    parser.add_argument("--neural-url", default="http://127.0.0.1:8767")
    parser.add_argument("--output-root", type=Path, default=Path("outputs/live-demo"))
    args = parser.parse_args()
    print(run_protocol(base_url=args.base_url, neural_url=args.neural_url, output_root=args.output_root))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
