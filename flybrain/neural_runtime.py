"""Persistent full-MaleCNS neural runtime with explicit sensory and body adapters."""

from __future__ import annotations

import copy
from collections import deque
from dataclasses import dataclass
from datetime import UTC, datetime
import gc
import hashlib
import json
import math
import os
from pathlib import Path
from queue import Empty, Full, Queue
import sys
import threading
import time
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import uuid

import numpy as np


PROJECT_ROOT = Path(__file__).resolve().parents[1]
BRAIN_SOURCE = PROJECT_ROOT / ".runtime" / "brain" / "source"
GRAPH_PATH = BRAIN_SOURCE / "outputs" / "doom" / "malecns_v1" / "graph.npz"
KERNEL_PATH = BRAIN_SOURCE / "outputs" / "doom" / "libneural.dll"
MODEL_MANIFEST_PATH = BRAIN_SOURCE / "outputs" / "doom" / "malecns_v1" / "manifest.json"
SETUP_MANIFEST_PATH = PROJECT_ROOT / "outputs" / "brain-setup" / "setup-manifest.json"
ANNOTATIONS_PATH = PROJECT_ROOT / ".runtime" / "brain" / "data" / "annotations.feather"
RUNS_ROOT = PROJECT_ROOT / "outputs" / "brain-runs"

NEURAL_STEP_MS = 5.0
OBSERVATION_INTERVAL_MS = 20.0
STEPS_PER_OBSERVATION = 4
READOUT_TAU_S = 0.1
BODY_STEP_S = 0.02
MAX_HISTORY = 300
MAX_RECORD_SAMPLES = 1_000_000
STARTED_COMMAND_GRACE_S = 2.0
BODY_URL = "http://127.0.0.1:8765"
STIMULUS_TYPES = {"background", "left", "right", "moving_pattern", "beacon", "world_beacon", "landmark"}
DEFAULT_STIMULUS = {
    "type": "background",
    "parameters": {
        "background": 0.0,
        "intensity": 1.0,
        "contrast": 1.0,
        "spatial_cycles": 2.0,
        "temporal_hz": 1.0,
        "beacon_angle_rad": 0.0,
        "beacon_width": 0.12,
    },
}
DEFAULT_EXPERIMENT = {"enabled": False, "id": None, "feedback_mode": "live",
                      "motor_mode": "normal", "fixed_heading_rad": 0.0,
                      "observation_index": 0, "replay_length": 0}


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _finite_number(value: Any, name: str, low: float, high: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number")
    result = float(value)
    if not math.isfinite(result) or result < low or result > high:
        raise ValueError(f"{name} must be finite and between {low} and {high}")
    return result


def validate_stimulus(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError("stimulus must be a JSON object")
    unknown = set(value) - {"type", "parameters"}
    if unknown:
        raise ValueError(f"unknown stimulus fields: {sorted(unknown)}")
    kind = value.get("type")
    if kind not in STIMULUS_TYPES:
        raise ValueError(f"stimulus type must be one of {sorted(STIMULUS_TYPES)}")
    supplied = value.get("parameters", {})
    if not isinstance(supplied, dict):
        raise ValueError("stimulus.parameters must be a JSON object")
    allowed = set(DEFAULT_STIMULUS["parameters"])
    unknown_parameters = set(supplied) - allowed
    if unknown_parameters:
        raise ValueError(f"unknown stimulus parameters: {sorted(unknown_parameters)}")
    parameters = dict(DEFAULT_STIMULUS["parameters"])
    parameters.update(supplied)
    bounds = {
        "background": (0.0, 1.0),
        "intensity": (0.0, 1.0),
        "contrast": (0.0, 1.0),
        "spatial_cycles": (0.1, 10.0),
        "temporal_hz": (-10.0, 10.0),
        "beacon_angle_rad": (-math.pi, math.pi),
        "beacon_width": (0.01, 1.0),
    }
    return {
        "type": kind,
        "parameters": {
            name: _finite_number(parameters[name], name, *bounds[name]) for name in bounds
        },
    }


def validate_action(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("action body must be a JSON object")
    action = payload.get("action")
    if action == "experiment_config":
        if set(payload) != {"action", "config"} or not isinstance(payload["config"], dict):
            raise ValueError("experiment_config requires action and config")
        config = payload["config"]
        if set(config) - {"feedback_mode", "motor_mode", "fixed_heading_rad", "replay_headings"}:
            raise ValueError("unknown experiment configuration field")
        mode = config.get("feedback_mode", "live")
        motor = config.get("motor_mode", "normal")
        if mode not in {"live", "fixed", "replay"} or motor not in {"normal", "zero"}:
            raise ValueError("invalid experiment feedback or motor mode")
        headings = config.get("replay_headings", [])
        if not isinstance(headings, list) or len(headings) > 1000:
            raise ValueError("replay_headings must be a list of at most 1000 headings")
        if (mode == "replay") != bool(headings):
            raise ValueError("only replay feedback requires a nonempty heading sequence")
        return {"action": action, "config": {
            "feedback_mode": mode, "motor_mode": motor,
            "fixed_heading_rad": _finite_number(config.get("fixed_heading_rad", 0.0), "fixed_heading_rad", -math.pi, math.pi),
            "replay_headings": [_finite_number(x, "replay heading", -math.pi, math.pi) for x in headings],
        }}
    if action == "step":
        if set(payload) != {"action", "observations", "experiment_id"}:
            raise ValueError("step requires observations and experiment_id")
        count = payload["observations"]
        if isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= 10:
            raise ValueError("observations must be an integer from 1 to 10")
        if not isinstance(payload["experiment_id"], str) or not 1 <= len(payload["experiment_id"]) <= 64:
            raise ValueError("invalid experiment_id")
        return dict(payload)
    if action in {"resume", "pause", "reset"}:
        if set(payload) != {"action"}:
            raise ValueError(f"{action} does not accept additional fields")
        return {"action": action}
    if action == "stimulus":
        if set(payload) != {"action", "stimulus"}:
            raise ValueError("stimulus action requires only action and stimulus")
        return {"action": action, "stimulus": validate_stimulus(payload["stimulus"])}
    if action == "pulse":
        if set(payload) != {"action", "stimulus", "duration_ms"}:
            raise ValueError("pulse requires action, stimulus, and duration_ms")
        duration = _finite_number(payload["duration_ms"], "duration_ms", NEURAL_STEP_MS, 10_000.0)
        if abs(duration / NEURAL_STEP_MS - round(duration / NEURAL_STEP_MS)) > 1e-9:
            raise ValueError("pulse duration_ms must be a multiple of 5 ms")
        return {"action": action, "stimulus": validate_stimulus(payload["stimulus"]), "duration_ms": duration}
    if action == "body_connect":
        if set(payload) != {"action", "enabled"} or not isinstance(payload.get("enabled"), bool):
            raise ValueError("body_connect requires a boolean enabled field")
        return {"action": action, "enabled": payload["enabled"]}
    if action == "recording":
        if set(payload) != {"action", "enabled"} or not isinstance(payload.get("enabled"), bool):
            raise ValueError("recording requires a boolean enabled field")
        return {"action": action, "enabled": payload["enabled"]}
    raise ValueError("unknown action")


class FixedReadoutDecoder:
    """Upstream DOOMFLY BCI equations plus a declared FlyGym amplitude adapter."""

    def __init__(self, readouts: list[dict[str, Any]]) -> None:
        self.readouts = copy.deepcopy(readouts)
        self.rates = np.zeros(len(readouts), dtype=np.float64)

    def reset(self) -> None:
        self.rates.fill(0.0)

    def decode(self, counts: np.ndarray, seconds: float) -> dict[str, Any]:
        raw = np.asarray([counts[item["index"]] / seconds for item in self.readouts], dtype=np.float64)
        decay = math.exp(-seconds / READOUT_TAU_S)
        self.rates = self.rates * decay + raw * (1.0 - decay)

        def rate(cell_type: str, side: str | None = None) -> float:
            return float(sum(value for value, item in zip(self.rates, self.readouts, strict=True)
                             if item["type"] == cell_type and (side is None or item["side"] == side)))

        # Exact public DOOMFLY fixed BCI equations.
        bci_turn = float(np.clip((rate("DNp20", "R") - rate("DNp20", "L")) * 0.12, -6.0, 6.0))
        bci_forward = float(np.clip(rate("DNpe017") * 0.4, 0.0, 20.0))
        # Declared adapter: convert public BCI ranges to FlyGym CPG amplitudes.
        forward = bci_forward / 20.0
        turn = bci_turn / 6.0
        body_drive = [
            float(np.clip(forward * (1.0 + turn), 0.0, 1.4)),
            float(np.clip(forward * (1.0 - turn), 0.0, 1.4)),
        ]
        biological_turn = float(np.clip((rate("DNa02", "R") - rate("DNa02", "L")) * 0.06, -6.0, 6.0))
        biological_forward = float(np.clip((rate("DNp09") - rate("MDN")) * 0.3, -20.0, 20.0))
        records = [
            {**item, "spikes_interval": int(counts[item["index"]]), "rate_hz_ema": round(float(value), 6)}
            for value, item in zip(self.rates, self.readouts, strict=True)
        ]
        return {
            "mode": "experimental_bci_adapter",
            "label": "Fixed DOOMFLY visual-neuron BCI adapted to FlyGym CPG amplitude",
            "forward": forward,
            "turn": turn,
            "body_drive": body_drive,
            "bci_raw": {"forward_0_to_20": bci_forward, "turn_minus6_to6": bci_turn},
            "biological_role_comparator": {
                "forward": biological_forward,
                "turn": biological_turn,
                "observed_viability": "silent in the initial 100 ms side-population audit",
            },
            "readouts": records,
            "caveat": "Measured neurons, approximate fixed dynamics, and an engineered body adapter; no validated natural walking competence.",
        }


class BodyBridge:
    def __init__(self, base_url: str = BODY_URL, timeout_s: float = 1.25) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout_s = timeout_s
        self.bridge_id: str | None = None
        self.sequence = 0

    def _post(self, payload: dict[str, Any]) -> dict[str, Any]:
        request = Request(
            self.base_url + "/api/action",
            data=json.dumps(payload, separators=(",", ":")).encode("utf-8"),
            headers={"Content-Type": "application/json", "User-Agent": "FlyBrain-neural-bridge/1"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout_s) as response:
                result = json.loads(response.read(2 * 1024 * 1024))
        except HTTPError as error:
            detail = error.read(16_384).decode("utf-8", "replace")
            raise RuntimeError(f"body service rejected bridge request ({error.code}): {detail}") from error
        except (URLError, TimeoutError, json.JSONDecodeError) as error:
            raise RuntimeError(f"body service unavailable: {error}") from error
        if not isinstance(result, dict):
            raise RuntimeError("body service returned a non-object response")
        return result

    def attach(self) -> dict[str, Any]:
        self.bridge_id = str(uuid.uuid4())
        self.sequence = 0
        result = self._post({"action": "neural_attach", "bridge_id": self.bridge_id})
        self._validate_ack(result, expected_sequence=0)
        return result

    def step(self, drive: list[float]) -> dict[str, Any]:
        if self.bridge_id is None:
            raise RuntimeError("body bridge is not attached")
        self.sequence += 1
        result = self._post({
            "action": "neural_step",
            "bridge_id": self.bridge_id,
            "sequence": self.sequence,
            "drive": drive,
            "duration_s": BODY_STEP_S,
        })
        self._validate_ack(result, expected_sequence=self.sequence)
        return result

    def _validate_ack(self, result: dict[str, Any], *, expected_sequence: int) -> None:
        bridge = result.get("bridge")
        if not isinstance(bridge, dict):
            raise RuntimeError("body response omitted bridge acknowledgement")
        if bridge.get("id") != self.bridge_id:
            raise RuntimeError("body bridge ID acknowledgement mismatch")
        if bridge.get("connected") is not True:
            raise RuntimeError("body did not acknowledge a connected lease")
        if bridge.get("last_sequence") != expected_sequence:
            raise RuntimeError("body bridge sequence acknowledgement mismatch")

    def detach(self) -> bool:
        bridge_id = self.bridge_id
        if bridge_id is None:
            return True
        try:
            result = self._post({"action": "neural_detach", "bridge_id": bridge_id})
            bridge = result.get("bridge")
            if not isinstance(bridge, dict):
                raise RuntimeError("body detach response omitted bridge acknowledgement")
            if bridge.get("connected") is not False or bridge.get("id") is not None:
                raise RuntimeError("body did not acknowledge lease detachment")
            return True
        except RuntimeError:
            return False
        finally:
            self.bridge_id = None

    def reset_body(self) -> dict[str, Any]:
        return self._post({"action": "reset"})

    def observe(self) -> dict[str, Any]:
        try:
            with urlopen(self.base_url + "/api/state", timeout=self.timeout_s) as response:
                value = json.loads(response.read(2 * 1024 * 1024))
        except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as error:
            raise RuntimeError(f"body observation unavailable: {error}") from error
        if not isinstance(value, dict) or value.get("status") != "ready":
            raise RuntimeError("body observation is not ready")
        return value

    def frame(self, *, arena: bool = False) -> tuple[bytes, str]:
        route = "/api/arena-frame.jpg" if arena else "/api/frame.jpg"
        request = Request(self.base_url + route, headers={"User-Agent": "FlyBrain-neural-bridge/1"})
        try:
            with urlopen(request, timeout=self.timeout_s) as response:
                content_type = response.headers.get("Content-Type", "image/jpeg")
                body = response.read(5 * 1024 * 1024 + 1)
        except (HTTPError, URLError, TimeoutError) as error:
            raise RuntimeError(f"body frame unavailable: {error}") from error
        if len(body) > 5 * 1024 * 1024:
            raise RuntimeError("body frame exceeded 5 MiB limit")
        return body, content_type


@dataclass
class _Command:
    payload: dict[str, Any]
    done: threading.Event
    result: dict[str, Any] | None = None
    error: Exception | None = None
    cancelled: threading.Event | None = None
    started: threading.Event | None = None


class NeuralRuntime:
    """Own the full native graph and its persistent state on one thread."""

    def __init__(
        self,
        *,
        brain_factory: Callable[[], Any] | None = None,
        body_bridge: BodyBridge | None = None,
    ) -> None:
        self._brain_factory = brain_factory
        self._body_bridge = body_bridge or BodyBridge()
        self._lock = threading.RLock()
        self._commands: Queue[_Command] = Queue(maxsize=32)
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="malecns-neural-runtime", daemon=True)
        self._brain = None
        self._decoder: FixedReadoutDecoder | None = None
        self._readouts: list[dict[str, Any]] = []
        self._retina_sides = np.empty(0, dtype="U1")
        self._left_positions = np.empty(0, dtype=np.int32)
        self._right_positions = np.empty(0, dtype=np.int32)
        self._preview_bins = np.empty(0, dtype=np.int32)
        self._preview_counts = np.empty(0, dtype=np.int32)
        self._history: deque[dict[str, Any]] = deque(maxlen=MAX_HISTORY)
        self._stimulus = copy.deepcopy(DEFAULT_STIMULUS)
        self._pulse_restore: dict[str, Any] | None = None
        self._pulse_until_ms: float | None = None
        self._sample_id = 0
        self._trial_id = 0
        self._active_wall_accum = 0.0
        self._active_segment_start: float | None = None
        self._trial_sim_origin_ms = 0.0
        self._cumulative_spikes = 0
        self._record_handle = None
        self._record_run_dir: Path | None = None
        self._record_samples = 0
        self._latest_run: dict[str, Any] | None = None
        self._body_state: dict[str, Any] | None = None
        self._last_body_wall_seconds = 0.0
        self._process = None
        self._source_hashes: dict[str, str] = {}
        self._experiment = copy.deepcopy(DEFAULT_EXPERIMENT)
        self._replay_headings: list[float] = []
        self._anatomy = None
        self._anatomy_activity: dict[str, Any] | None = None
        self._anatomy_error = "Anatomy has not been initialized"
        self._sensory_geometry = None
        self._state: dict[str, Any] = {
            "status": "initializing",
            "paused": True,
            "trial_id": 0,
            "sim_time_s": 0.0,
            "active_wall_s": 0.0,
            "real_time_factor": 0.0,
            "sample_id": 0,
            "observation_interval_ms": OBSERVATION_INTERVAL_MS,
            "neural_step_ms": NEURAL_STEP_MS,
            "stimulus": copy.deepcopy(self._stimulus),
            "last_applied_input_steps": [],
            "experiment": copy.deepcopy(self._experiment),
            "stepping": False,
            "sensory_preview": {"sample_id": 0, "width": 32, "height": 16, "values": [0.0] * 512,
                                "source": "retinal_luminance_binned_from_inferred_uv"},
            "activity": {"spikes_interval": 0, "active_neurons_interval": 0, "cumulative_spikes": 0, "readouts": []},
            "decoder": None,
            "body": self._body_payload(requested=False, status="off"),
            "recording": {"active": False, "run_id": None, "samples": 0, "latest_run": None},
            "resource": {"rss_mib": 0.0, "process_cpu_seconds": 0.0},
            "source": {"neurons": 0, "edges": 0, "synaptic_contacts": 0,
                       "commit": "71ecf53d78eaffaf1a57ed7b0ccf5d458abc9f33", "learning_active": False},
        }

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=5.0)

    def get_state(self) -> dict[str, Any]:
        with self._lock:
            return copy.deepcopy(self._state)

    def get_history(self, limit: int = 120) -> dict[str, Any]:
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1 or limit > MAX_HISTORY:
            raise ValueError(f"history limit must be an integer from 1 to {MAX_HISTORY}")
        with self._lock:
            return {"observation_interval_ms": OBSERVATION_INTERVAL_MS,
                    "samples": copy.deepcopy(list(self._history)[-limit:])}

    def get_anatomy_manifest(self) -> dict[str, Any]:
        if self._anatomy is None:
            raise RuntimeError(self._anatomy_error)
        return self._anatomy.manifest

    def get_anatomy_asset(self, filename: str) -> bytes:
        manifest = self.get_anatomy_manifest()
        allowed = {item["path"] for item in manifest["assets"].values()}
        if filename not in allowed or Path(filename).name != filename:
            raise ValueError("unknown anatomical asset")
        from flybrain.anatomy import DEFAULT_OUTPUT_DIR
        path = (DEFAULT_OUTPUT_DIR / filename).resolve()
        if path.parent != DEFAULT_OUTPUT_DIR.resolve():
            raise ValueError("invalid anatomical asset path")
        return path.read_bytes()

    def get_anatomy_activity(self) -> dict[str, Any]:
        with self._lock:
            if self._anatomy_activity is None:
                raise RuntimeError(self._anatomy_error)
            return {**copy.deepcopy(self._anatomy_activity),
                    "runtime_status": self._state["status"], "paused": self._state["paused"],
                    "stepping": self._state["stepping"]}

    def get_info(self) -> dict[str, Any]:
        setup = json.loads(SETUP_MANIFEST_PATH.read_text(encoding="utf-8")) if SETUP_MANIFEST_PATH.is_file() else None
        return {
            "service": "FlyBrain full MaleCNS neural runtime",
            "source": self.get_state()["source"],
            "setup": setup,
            "timing": {"native_dt_ms": 0.1, "neural_input_step_ms": NEURAL_STEP_MS,
                       "observation_and_optional_body_step_ms": OBSERVATION_INTERVAL_MS},
            "decoder": {
                "source": "Pinned DOOMFLY NeuralControls BCI equations",
                "fixed_equations": {"turn": "clip((DNp20_R-DNp20_L)*0.12,-6,6)",
                                    "forward": "clip(sum(DNpe017)*0.4,0,20)"},
                "body_adapter": "forward/20; [forward*(1+turn/6), forward*(1-turn/6)] clipped to 0..1.4",
                "learning_active": False,
            },
            "sensory_frames": {
                "beacon": "Preserved legacy overlapping-UV beacon: u=0.5+relative/(2pi)",
                "world_beacon": "Declared world +Y left, image u right: u=0.5-relative/(2pi); uncalibrated retinal angles",
                "landmark": "Finite physical cylinder intersections with inferred UV rays at measured thorax pose; uncalibrated eye mount/optics",
            },
        }

    def get_body_frame(self, *, arena: bool = False) -> tuple[bytes, str]:
        with self._lock:
            requested = bool(self._state["body"]["requested"])
        if not requested:
            raise RuntimeError("body connection is off")
        return self._body_bridge.frame(arena=True) if arena else self._body_bridge.frame()

    def command(self, payload: Any, timeout: float = 3.0) -> dict[str, Any]:
        parsed = validate_action(payload)
        with self._lock:
            if self._state["status"] != "ready":
                raise RuntimeError(self._state.get("error", "neural runtime is not ready"))
        command = _Command(parsed, threading.Event(), cancelled=threading.Event(), started=threading.Event())
        try:
            self._commands.put_nowait(command)
        except Full as error:
            raise RuntimeError("neural action queue is full") from error
        if not command.done.wait(timeout):
            command.cancelled.set()
            if command.started and command.started.is_set():
                if not command.done.wait(STARTED_COMMAND_GRACE_S):
                    raise TimeoutError(
                        "neural action started but its bounded body cleanup did not finish; check state before retrying"
                    )
            else:
                raise TimeoutError("neural action was cancelled before it started")
        if command.error:
            raise command.error
        if command.result is None:
            raise RuntimeError("neural runtime returned no action result")
        return command.result

    def _body_payload(self, *, requested: bool, status: str, error: str | None = None) -> dict[str, Any]:
        state = self._body_state or {}
        acknowledged = state.get("bridge") if isinstance(state.get("bridge"), dict) else {}
        connected = bool(
            self._body_bridge.bridge_id is not None
            and acknowledged.get("id") == self._body_bridge.bridge_id
            and acknowledged.get("connected") is True
        )
        position = state.get("fly_position_mm", state.get("position"))
        return {
            "requested": requested,
            "connected": connected,
            "status": status,
            "bridge_id": self._body_bridge.bridge_id,
            "sequence": self._body_bridge.sequence,
            "frame_url": "/api/body-frame.jpg",
            "heading_rad": state.get("heading_rad"),
            "position_mm": position,
            "sim_time_s": state.get("sim_time_s"),
            "step_wall_seconds": self._last_body_wall_seconds,
            "error": error,
            "environment": copy.deepcopy(state.get("environment")) if requested else None,
            "arena_frame_url": "/api/body-arena-frame.jpg" if requested and (state.get("environment") or {}).get("name") == "landmark_arena" else None,
        }

    def _native_factory(self) -> Any:
        if not GRAPH_PATH.is_file() or not KERNEL_PATH.is_file():
            raise RuntimeError("isolated brain runtime is missing; run scripts/brain_runtime_setup/setup.ps1")
        source = str(BRAIN_SOURCE.resolve())
        if source not in sys.path:
            sys.path.insert(0, source)
        os.environ["DOOM_KERNEL_PATH"] = str(KERNEL_PATH.resolve())
        from doom.native import NativeBrain
        return NativeBrain(GRAPH_PATH)

    def _initialize(self) -> None:
        import psutil
        model = json.loads(MODEL_MANIFEST_PATH.read_text(encoding="utf-8"))
        setup = json.loads(SETUP_MANIFEST_PATH.read_text(encoding="utf-8"))
        expected_commit = "71ecf53d78eaffaf1a57ed7b0ccf5d458abc9f33"
        marker = BRAIN_SOURCE / ".flybrain-pinned-commit"
        if setup.get("upstream", {}).get("commit") != expected_commit:
            raise RuntimeError("setup manifest does not identify the pinned DOOMFLY commit")
        if not marker.is_file() or marker.read_text(encoding="ascii").strip() != expected_commit:
            raise RuntimeError("isolated source tree does not identify the pinned DOOMFLY commit")
        actual_graph_sha256 = file_sha256(GRAPH_PATH)
        if actual_graph_sha256 != setup.get("graph_artifact", {}).get("sha256"):
            raise RuntimeError("loaded MaleCNS graph differs from the verified setup manifest")
        self._source_hashes = {
            "graph_sha256": setup["graph_artifact"]["sha256"],
            "kernel_binary_sha256": setup["build"]["binary_sha256"],
            "kernel_source_sha256": setup["build"]["kernel_source_sha256"],
            "runtime_source_sha256": file_sha256(Path(__file__)),
            "landmark_vision_source_sha256": file_sha256(PROJECT_ROOT / "flybrain" / "landmark_vision.py"),
            "landmark_geometry_source_sha256": file_sha256(PROJECT_ROOT / "flybrain" / "landmark.py"),
        }
        self._process = psutil.Process()
        self._readouts = copy.deepcopy(model["readouts"])
        self._brain = (self._brain_factory or self._native_factory)()
        if int(self._brain.n) != int(setup["graph_artifact"]["neurons"]):
            raise RuntimeError("loaded MaleCNS neuron count differs from the setup manifest")
        if int(self._brain.ptr[-1]) != int(setup["graph_artifact"]["edges"]):
            raise RuntimeError("loaded MaleCNS edge count differs from the setup manifest")
        self._decoder = FixedReadoutDecoder(self._readouts)
        try:
            from flybrain.anatomy import AnatomyObserver
            observer = AnatomyObserver()
            if observer.manifest["source"]["graph_sha256"] != actual_graph_sha256:
                raise RuntimeError("Anatomy export does not match the loaded neural graph")
            if observer.manifest["source"]["annotations_sha256"] != file_sha256(ANNOTATIONS_PATH):
                raise RuntimeError("Anatomy export does not match the local annotation table")
            self._anatomy = observer
            self._anatomy_activity = observer.summarize(np.zeros(self._brain.n, dtype=np.int32),
                                                       self._sample_id, self._trial_id, 0.0)
            self._anatomy_error = ""
        except (OSError, ValueError, RuntimeError) as error:
            self._anatomy_error = f"Anatomy unavailable: {error}"
        self._load_retina_metadata()
        self._trial_sim_origin_ms = float(self._brain.sim_ms)
        source = {"neurons": int(self._brain.n), "edges": int(self._brain.ptr[-1]),
                  "synaptic_contacts": int(model["synaptic_contacts"]),
                  "commit": "71ecf53d78eaffaf1a57ed7b0ccf5d458abc9f33", "learning_active": False}
        luminance = self._make_luminance(0.0)
        decoded = self._decoder.decode(np.zeros(self._brain.n, dtype=np.int32),
                                       OBSERVATION_INTERVAL_MS / 1000.0)
        with self._lock:
            self._state.update(status="ready", source=source, stimulus=copy.deepcopy(self._stimulus),
                               sensory_preview=self._preview(luminance), activity={
                                   "spikes_interval": 0, "active_neurons_interval": 0,
                                   "cumulative_spikes": 0, "readouts": decoded["readouts"]},
                               decoder=decoded)

    def _resource(self) -> dict[str, float]:
        if self._process is None:
            return {"rss_mib": 0.0, "process_cpu_seconds": 0.0}
        memory = self._process.memory_info()
        cpu = self._process.cpu_times()
        return {"rss_mib": float(memory.rss / 1_048_576),
                "process_cpu_seconds": float(cpu.user + cpu.system)}

    def _load_retina_metadata(self) -> None:
        import pyarrow.feather as feather
        annotations = feather.read_table(ANNOTATIONS_PATH, columns=["bodyId", "rootSide"]).to_pandas().set_index("bodyId")
        retina_ids = np.asarray(self._brain.ids)[np.asarray(self._brain.retina)]
        sides = annotations.loc[retina_ids, "rootSide"].astype(str).to_numpy()
        if set(sides) != {"L", "R"}:
            raise RuntimeError(f"unexpected MaleCNS retinal rootSide labels: {sorted(set(sides))}")
        self._retina_sides = sides
        self._left_positions = np.flatnonzero(sides == "L").astype(np.int32)
        self._right_positions = np.flatnonzero(sides == "R").astype(np.int32)
        uv = np.asarray(self._brain.uv, dtype=np.float64)
        x = np.clip((uv[:, 0] * 32).astype(np.int32), 0, 31)
        y = np.clip((uv[:, 1] * 16).astype(np.int32), 0, 15)
        self._preview_bins = y * 32 + x
        self._preview_counts = np.bincount(self._preview_bins, minlength=512)

    def _make_luminance(self, sim_time_s: float) -> np.ndarray:
        self._sensory_geometry = None
        stimulus = self._stimulus
        parameters = stimulus["parameters"]
        kind = stimulus["type"]
        luminance = np.full(len(self._brain.retina), parameters["background"], dtype=np.float32)
        if kind == "left":
            luminance[self._left_positions] = parameters["intensity"]
        elif kind == "right":
            luminance[self._right_positions] = parameters["intensity"]
        elif kind == "moving_pattern":
            phase = 2 * math.pi * (parameters["spatial_cycles"] * self._brain.uv[:, 0]
                                   - parameters["temporal_hz"] * sim_time_s)
            luminance = np.clip(parameters["background"] + parameters["contrast"] * (0.5 + 0.5 * np.sin(phase)),
                                0.0, 1.0).astype(np.float32)
        elif kind in {"beacon", "world_beacon"}:
            heading = self._feedback_heading()
            relative = (parameters["beacon_angle_rad"] - heading + math.pi) % (2 * math.pi) - math.pi
            # Preserve the original experiment as 'beacon'. The new frame uses
            # world-left positive azimuth and image-right positive horizontal u.
            sign = 1.0 if kind == "beacon" else -1.0
            center_x = (0.5 + sign * relative / (2 * math.pi)) % 1.0
            dx = np.abs(self._brain.uv[:, 0] - center_x)
            dx = np.minimum(dx, 1.0 - dx)
            dy = self._brain.uv[:, 1] - 0.5
            width = parameters["beacon_width"]
            field = np.exp(-(dx * dx + dy * dy) / (2 * width * width))
            luminance = np.clip(parameters["background"] + (parameters["intensity"] - parameters["background"]) * field,
                                0.0, 1.0).astype(np.float32)
        elif kind == "landmark":
            self._check_landmark_available(validate_geometry=False)
            from flybrain.landmark_vision import sample_landmark
            environment = copy.deepcopy(self._body_state["environment"])
            luminance, detail = sample_landmark(self._brain.uv, environment, parameters["background"])
            # The selected light level is a documented sensory attenuation. Its
            # default 1 leaves the physical object's assigned radiance intact.
            luminance = (parameters["background"] + parameters["intensity"] *
                         (luminance - parameters["background"])).astype(np.float32)
            self._sensory_geometry = {"environment": environment, "rays": detail,
                                      "sensory_attenuation": parameters["intensity"]}
        return luminance

    def _check_landmark_available(self, *, validate_geometry: bool = True) -> None:
        if not self._state["body"]["requested"]:
            raise ValueError("Connect the physical body before selecting arena light")
        if self._experiment["enabled"] and self._experiment["feedback_mode"] != "live":
            raise ValueError("Arena light requires live full-body pose; heading-only replay/fixed feedback is not a pose replay")
        environment = (self._body_state or {}).get("environment")
        if not isinstance(environment, dict) or environment.get("name") != "landmark_arena":
            raise ValueError("The physical landmark arena is not available")
        if validate_geometry:
            from flybrain.landmark_vision import sample_landmark
            sample_landmark(self._brain.uv, environment)

    def _feedback_heading(self) -> float:
        mode = self._experiment["feedback_mode"] if self._experiment["enabled"] else "live"
        if mode == "fixed":
            return float(self._experiment["fixed_heading_rad"])
        if mode == "replay":
            index = self._experiment["observation_index"]
            if index >= len(self._replay_headings):
                raise ValueError("recorded heading sequence exhausted; reset before another trial")
            return self._replay_headings[index]
        heading = (self._body_state or {}).get("heading_rad", 0.0)
        if isinstance(heading, bool) or not isinstance(heading, (int, float)) or not math.isfinite(heading):
            raise RuntimeError("body returned an invalid feedback heading")
        return float(heading)

    def _configure_experiment(self, config: dict[str, Any]) -> None:
        if self._record_handle is not None:
            raise ValueError("configure the experiment before starting its recording")
        if not self._is_paused() or self._state["sim_time_s"] != 0.0:
            raise ValueError("experiment configuration requires a paused, freshly reset model")
        if self._stimulus["type"] == "landmark" and config["feedback_mode"] != "live":
            raise ValueError("Arena light requires full-pose feedback, not a heading-only replay")
        self._replay_headings = list(config["replay_headings"])
        self._experiment = {**DEFAULT_EXPERIMENT, "enabled": True, "id": str(uuid.uuid4()),
                            "feedback_mode": config["feedback_mode"], "motor_mode": config["motor_mode"],
                            "fixed_heading_rad": config["fixed_heading_rad"],
                            "replay_length": len(self._replay_headings)}
        with self._lock:
            self._state["experiment"] = copy.deepcopy(self._experiment)

    def _step_experiment(self, payload: dict[str, Any], cancelled: threading.Event | None) -> dict[str, Any]:
        if (not self._is_paused() or not self._experiment["enabled"]
                or payload["experiment_id"] != self._experiment["id"]):
            raise ValueError("step requires the current paused experiment ID")
        if not self._state["body"]["requested"]:
            raise ValueError("behavior experiment requires the body connection")
        count = payload["observations"]
        if (self._experiment["feedback_mode"] == "replay" and
                self._experiment["observation_index"] + count > len(self._replay_headings)):
            raise ValueError("step exceeds the available recorded heading sequence")
        samples = []
        self._active_segment_start = time.perf_counter()
        with self._lock:
            self._state["stepping"] = True
            self._state["last_step"] = {"experiment_id": self._experiment["id"],
                                        "requested": count, "completed": 0, "sample_ids": [], "status": "running"}
        try:
            for _ in range(count):
                if self._stop.is_set() or (cancelled and cancelled.is_set()):
                    raise RuntimeError("bounded step interrupted; inspect completed samples before retrying")
                self._advance_observation()
                samples.append(copy.deepcopy(self._history[-1]))
                with self._lock:
                    self._state["last_step"].update(completed=len(samples), sample_ids=[x["sample_id"] for x in samples])
                if not self._state["body"]["connected"]:
                    raise RuntimeError("body connection failed during the experiment")
        except Exception as error:
            with self._lock:
                self._state["last_step"].update(status="failed", error=str(error))
            self._experiment["enabled"] = False
            self._pause(detach=True)
            raise
        finally:
            if self._active_segment_start is not None:
                self._active_wall_accum += time.perf_counter() - self._active_segment_start
                self._active_segment_start = None
            with self._lock:
                self._state["stepping"] = False
                self._state["active_wall_s"] = self._active_wall_accum
                self._state["experiment"] = copy.deepcopy(self._experiment)
                if self._state["last_step"]["status"] == "running":
                    self._state["last_step"]["status"] = "completed"
        result = self.get_state()
        result["step_samples"] = samples
        return result

    def _preview(self, luminance: np.ndarray) -> dict[str, Any]:
        sums = np.bincount(self._preview_bins, weights=luminance, minlength=512)
        values = np.divide(sums, self._preview_counts, out=np.zeros(512), where=self._preview_counts > 0)
        return {"sample_id": self._sample_id, "width": 32, "height": 16,
                "values": np.round(values, 4).tolist(),
                "geometry": copy.deepcopy(self._sensory_geometry),
                "source": "retinal_luminance_binned_from_inferred_uv"}

    @staticmethod
    def _input_step_record(
        luminance: np.ndarray,
        stimulus: dict[str, Any],
        start_sim_time_s: float,
        end_sim_time_s: float,
    ) -> dict[str, Any]:
        values = np.ascontiguousarray(luminance, dtype=np.float32)
        digest = hashlib.sha256()
        digest.update(str(values.dtype).encode("ascii"))
        digest.update(str(tuple(values.shape)).encode("ascii"))
        digest.update(memoryview(values).cast("B"))
        return {
            "start_sim_time_s": start_sim_time_s,
            "end_sim_time_s": end_sim_time_s,
            "stimulus": copy.deepcopy(stimulus),
            "retina_luminance_sha256": digest.hexdigest(),
            "retina_luminance": {
                "dtype": str(values.dtype),
                "count": int(values.size),
                "minimum": float(values.min()),
                "maximum": float(values.max()),
                "mean": float(values.mean(dtype=np.float64)),
            },
            "pulse_ended_after_step": False,
        }

    def _run(self) -> None:
        try:
            self._initialize()
            while not self._stop.is_set():
                if self._is_paused():
                    try:
                        self._apply_command(self._commands.get(timeout=0.1))
                    except Empty:
                        continue
                else:
                    self._drain_commands()
                    if not self._is_paused():
                        self._advance_observation()
        except Exception as error:
            with self._lock:
                self._state.update(status="error", paused=True, error=str(error))
            self._fail_pending(error)
        finally:
            self._body_bridge.detach()
            self._finish_recording("service_stopped")

    def _is_paused(self) -> bool:
        with self._lock:
            return bool(self._state["paused"])

    def _drain_commands(self) -> None:
        while True:
            try:
                command = self._commands.get_nowait()
            except Empty:
                return
            self._apply_command(command)

    def _apply_command(self, command: _Command) -> None:
        if command.started:
            command.started.set()
        if command.cancelled and command.cancelled.is_set():
            command.done.set()
            return
        try:
            payload, action = command.payload, command.payload["action"]
            if action == "resume":
                if self._experiment["enabled"]:
                    raise ValueError("a bench experiment uses bounded steps; Pause or Reset to leave it")
                if self._is_paused():
                    self._active_segment_start = time.perf_counter()
                with self._lock:
                    self._state["paused"] = False
                    if self._state["body"]["requested"]:
                        self._state["body"] = self._body_payload(requested=True, status="waiting")
            elif action == "pause":
                self._experiment["enabled"] = False
                with self._lock:
                    self._state["experiment"] = copy.deepcopy(self._experiment)
                self._pause(detach=True)
            elif action == "reset":
                self._reset()
            elif action == "stimulus":
                if payload["stimulus"]["type"] == "landmark":
                    self._check_landmark_available()
                self._stimulus = payload["stimulus"]
                self._pulse_restore = None
                self._pulse_until_ms = None
                self._publish_stimulus_preview()
            elif action == "pulse":
                if payload["stimulus"]["type"] == "landmark":
                    self._check_landmark_available()
                self._pulse_restore = copy.deepcopy(self._stimulus)
                self._stimulus = payload["stimulus"]
                self._pulse_until_ms = float(self._brain.sim_ms) + payload["duration_ms"]
                self._publish_stimulus_preview()
            elif action == "body_connect":
                if payload["enabled"]:
                    self._body_state = self._body_bridge.observe()
                    with self._lock:
                        self._state["body"] = self._body_payload(requested=True, status="waiting")
                else:
                    cleanup_confirmed = self._body_bridge.detach()
                    with self._lock:
                        status = "off" if cleanup_confirmed else "lease_cleanup_uncertain"
                        error = None if cleanup_confirmed else "matching detach was not acknowledged"
                        self._state["body"] = self._body_payload(
                            requested=False, status=status, error=error
                        )
                    if self._stimulus["type"] == "landmark" or (self._pulse_restore or {}).get("type") == "landmark":
                        self._stimulus = copy.deepcopy(DEFAULT_STIMULUS)
                        self._pulse_restore = None
                        self._pulse_until_ms = None
                        self._publish_stimulus_preview()
            elif action == "recording":
                self._start_recording() if payload["enabled"] else self._finish_recording("manual_stop")
            elif action == "experiment_config":
                self._configure_experiment(payload["config"])
            elif action == "step":
                command.result = self._step_experiment(payload, command.cancelled)
            if command.result is None:
                command.result = self.get_state()
        except Exception as error:
            command.error = error
        finally:
            command.done.set()

    def _pause(self, *, detach: bool) -> None:
        if self._active_segment_start is not None:
            self._active_wall_accum += time.perf_counter() - self._active_segment_start
            self._active_segment_start = None
        cleanup_confirmed = not detach or self._body_bridge.detach()
        with self._lock:
            requested = bool(self._state["body"]["requested"]) and cleanup_confirmed
            self._state["paused"] = True
            self._state["active_wall_s"] = self._active_wall_accum
            status = "waiting" if requested else ("off" if cleanup_confirmed else "lease_cleanup_uncertain")
            error = None if cleanup_confirmed else "matching detach was not acknowledged"
            self._state["body"] = self._body_payload(requested=requested, status=status, error=error)

    def _reset(self) -> None:
        self._pause(detach=True)
        requested = self._state["body"]["requested"]
        if requested:
            try:
                self._body_state = self._body_bridge.reset_body()
            except RuntimeError as error:
                with self._lock:
                    self._state["body"] = self._body_payload(requested=False, status="error", error=str(error))
                requested = False
        self._finish_recording("reset")
        self._brain = None
        gc.collect()
        self._brain = (self._brain_factory or self._native_factory)()
        self._decoder.reset()
        self._trial_id += 1
        self._trial_sim_origin_ms = float(self._brain.sim_ms)
        self._active_wall_accum = 0.0
        self._cumulative_spikes = 0
        self._experiment = copy.deepcopy(DEFAULT_EXPERIMENT)
        self._replay_headings = []
        self._history.clear()
        self._stimulus = copy.deepcopy(DEFAULT_STIMULUS)
        self._pulse_restore = None
        self._pulse_until_ms = None
        luminance = self._make_luminance(0.0)
        decoded = self._decoder.decode(np.zeros(self._brain.n, dtype=np.int32), OBSERVATION_INTERVAL_MS / 1000.0)
        anatomy = (self._anatomy.summarize(np.zeros(self._brain.n, dtype=np.int32), self._sample_id,
                                          self._trial_id, 0.0) if self._anatomy is not None else None)
        with self._lock:
            self._anatomy_activity = anatomy
            self._state.update(paused=True, trial_id=self._trial_id, sim_time_s=0.0, active_wall_s=0.0,
                               real_time_factor=0.0, stimulus=copy.deepcopy(self._stimulus),
                               sensory_preview=self._preview(luminance),
                               activity={"spikes_interval": 0, "active_neurons_interval": 0,
                                         "cumulative_spikes": 0, "readouts": decoded["readouts"]},
                               decoder=decoded,
                               last_applied_input_steps=[],
                               experiment=copy.deepcopy(self._experiment), stepping=False, last_step=None,
                               motor_applied_drive=[0.0, 0.0],
                               body=self._body_payload(requested=requested, status="waiting" if requested else "off"))

    def _publish_stimulus_preview(self) -> None:
        sim_s = (float(self._brain.sim_ms) - self._trial_sim_origin_ms) / 1000.0
        preview = self._preview(self._make_luminance(sim_s))
        with self._lock:
            self._state["stimulus"] = copy.deepcopy(self._stimulus)
            self._state["sensory_preview"] = preview

    def _advance_observation(self) -> None:
        interval_start = time.perf_counter()
        feedback = {"mode": self._experiment["feedback_mode"] if self._experiment["enabled"] else "live",
                    "heading_rad": self._feedback_heading(),
                    "observation_index": self._experiment["observation_index"]}
        counts_total: np.ndarray | None = None
        last_luminance = None
        kernel_wall = 0.0
        applied_input_steps: list[dict[str, Any]] = []
        for _ in range(STEPS_PER_OBSERVATION):
            sim_s = (float(self._brain.sim_ms) - self._trial_sim_origin_ms) / 1000.0
            applied_stimulus = copy.deepcopy(self._stimulus)
            last_luminance = self._make_luminance(sim_s)
            counts, wall = self._brain.step(last_luminance, NEURAL_STEP_MS, sugar=False, lamina_bias=12.0)
            counts_total = counts if counts_total is None else counts_total + counts
            kernel_wall += float(wall)
            step_record = self._input_step_record(
                last_luminance,
                applied_stimulus,
                sim_s,
                (float(self._brain.sim_ms) - self._trial_sim_origin_ms) / 1000.0,
            )
            step_record["feedback"] = copy.deepcopy(feedback)
            if self._sensory_geometry is not None:
                step_record["sensory_geometry"] = copy.deepcopy(self._sensory_geometry)
            if self._pulse_until_ms is not None and float(self._brain.sim_ms) >= self._pulse_until_ms:
                self._stimulus = self._pulse_restore or copy.deepcopy(DEFAULT_STIMULUS)
                self._pulse_restore = None
                self._pulse_until_ms = None
                step_record["pulse_ended_after_step"] = True
                step_record["stimulus_after_step"] = copy.deepcopy(self._stimulus)
            applied_input_steps.append(step_record)
        assert counts_total is not None and last_luminance is not None
        self._sample_id += 1
        self._cumulative_spikes += int(counts_total.sum(dtype=np.int64))
        decoded = self._decoder.decode(counts_total, OBSERVATION_INTERVAL_MS / 1000.0)
        applied_drive = ([0.0, 0.0] if self._experiment["enabled"] and self._experiment["motor_mode"] == "zero"
                         else list(decoded["body_drive"]))
        body = self._advance_body(applied_drive)
        sim_time_s = (float(self._brain.sim_ms) - self._trial_sim_origin_ms) / 1000.0
        activity = {"spikes_interval": int(counts_total.sum(dtype=np.int64)),
                    "active_neurons_interval": int(np.count_nonzero(counts_total)),
                    "cumulative_spikes": self._cumulative_spikes,
                    "kernel_wall_seconds": kernel_wall,
                    "readouts": decoded["readouts"]}
        anatomy = (self._anatomy.summarize(counts_total, self._sample_id, self._trial_id, sim_time_s)
                   if self._anatomy is not None else None)
        remaining = OBSERVATION_INTERVAL_MS / 1000.0 - (time.perf_counter() - interval_start)
        if remaining > 0:
            self._stop.wait(remaining)
        interval_wall = time.perf_counter() - interval_start
        resource = self._resource()
        active_wall = self._active_wall_accum
        if self._active_segment_start is not None:
            active_wall += time.perf_counter() - self._active_segment_start
        sample = {
            "sample_id": self._sample_id,
            "trial_id": self._trial_id,
            "experiment_id": self._experiment["id"] if self._experiment["enabled"] else None,
            "recorded_utc": utc_now(),
            "sim_time_s": sim_time_s,
            "spikes_interval": activity["spikes_interval"],
            "active_neurons_interval": activity["active_neurons_interval"],
            "readout_rates": {f"{item['type']}:{item['side']}": item["rate_hz_ema"] for item in decoded["readouts"]},
            "decoder": {"forward": decoded["forward"], "turn": decoded["turn"],
                        "body_drive": decoded["body_drive"]},
            "feedback": feedback,
            "motor_mode": self._experiment["motor_mode"] if self._experiment["enabled"] else "normal",
            "motor_applied_drive": applied_drive,
            "stimulus": copy.deepcopy(applied_input_steps[-1]["stimulus"]),
            "stimulus_after_observation": copy.deepcopy(self._stimulus),
            "applied_input_steps": applied_input_steps,
            "body": {"connected": body["connected"], "heading_rad": body["heading_rad"],
                     "position_mm": body["position_mm"], "sequence": body["sequence"],
                     "sim_time_s": body["sim_time_s"], "step_wall_seconds": body["step_wall_seconds"],
                     "tilt_rad": self._body_tilt(),
                     "environment": copy.deepcopy(body.get("environment")),
                     "height_mm": (self._body_state or {}).get("observability", {}).get("body_height_mm")},
            "timing": {"kernel_wall_seconds": kernel_wall,
                       "observation_wall_seconds": interval_wall},
            "resource": resource,
            "source_hashes": self._source_hashes,
        }
        self._history.append(sample)
        self._record_sample(sample)
        if self._experiment["enabled"]:
            self._experiment["observation_index"] += 1
        preview = self._preview(last_luminance)
        preview["applied_stimulus"] = copy.deepcopy(applied_input_steps[-1]["stimulus"])
        preview["end_sim_time_s"] = applied_input_steps[-1]["end_sim_time_s"]
        with self._lock:
            self._anatomy_activity = anatomy
            self._state.update(sim_time_s=sim_time_s, active_wall_s=active_wall,
                               real_time_factor=sim_time_s / active_wall if active_wall > 0 else 0.0,
                               sample_id=self._sample_id, stimulus=copy.deepcopy(self._stimulus),
                               sensory_preview=preview, activity=activity,
                               decoder=decoded, body=body, resource=resource,
                               experiment=copy.deepcopy(self._experiment), motor_applied_drive=applied_drive,
                               last_applied_input_steps=applied_input_steps)

    def _body_tilt(self) -> float | None:
        value = (self._body_state or {}).get("observability", {}).get("body_tilt_deg")
        return math.radians(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) else None

    def _advance_body(self, drive: list[float]) -> dict[str, Any]:
        with self._lock:
            requested = bool(self._state["body"]["requested"])
            prior_body = copy.deepcopy(self._state["body"])
        if not requested:
            self._last_body_wall_seconds = 0.0
            if prior_body.get("status") in {"lease_revoked", "lease_cleanup_uncertain", "error"}:
                return prior_body
            return self._body_payload(requested=False, status="off")
        started = time.perf_counter()
        try:
            if self._body_bridge.bridge_id is None:
                self._body_state = self._body_bridge.attach()
            self._body_state = self._body_bridge.step(drive)
            self._last_body_wall_seconds = time.perf_counter() - started
            return self._body_payload(requested=True, status="connected")
        except RuntimeError as error:
            self._last_body_wall_seconds = time.perf_counter() - started
            cleanup_confirmed = self._body_bridge.detach()
            # Manual body actions revoke the lease. Require a fresh user toggle;
            # never silently reacquire and continue stepping.
            status = "lease_revoked" if cleanup_confirmed else "lease_cleanup_uncertain"
            detail = str(error) if cleanup_confirmed else f"{error}; matching detach was not acknowledged"
            return self._body_payload(requested=False, status=status, error=detail)

    def _start_recording(self) -> None:
        if self._record_handle is not None:
            return
        RUNS_ROOT.mkdir(parents=True, exist_ok=True)
        run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
        run_dir = RUNS_ROOT / run_id
        run_dir.mkdir()
        manifest = {"run_id": run_id, "started_utc": utc_now(), "source": self._state["source"],
                    "source_hashes": self._source_hashes,
                    "stimulus_at_start": self._stimulus, "neural_step_ms": NEURAL_STEP_MS,
                    "observation_interval_ms": OBSERVATION_INTERVAL_MS,
                    "decoder": self.get_info()["decoder"], "max_samples": MAX_RECORD_SAMPLES,
                    "experiment": copy.deepcopy(self._experiment),
                    "replay_headings": list(self._replay_headings)}
        (run_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        self._record_handle = (run_dir / "samples.jsonl").open("x", encoding="utf-8", buffering=1)
        self._record_run_dir = run_dir
        self._record_samples = 0
        self._latest_run = {"run_id": run_id, "started_utc": manifest["started_utc"],
                            "report_path": f"/runs/{run_id}/report"}
        with self._lock:
            self._state["recording"] = {"active": True, "run_id": run_id, "samples": 0,
                                        "latest_run": copy.deepcopy(self._latest_run)}

    def _record_sample(self, sample: dict[str, Any]) -> None:
        if self._record_handle is None:
            return
        self._record_handle.write(json.dumps(sample, separators=(",", ":"), allow_nan=False) + "\n")
        self._record_samples += 1
        with self._lock:
            self._state["recording"]["samples"] = self._record_samples
        if self._record_samples >= MAX_RECORD_SAMPLES:
            self._finish_recording("sample_limit")

    def _finish_recording(self, reason: str) -> None:
        if self._record_handle is None or self._record_run_dir is None:
            return
        self._record_handle.close()
        ended = utc_now()
        report = {"run_id": self._record_run_dir.name, "status": "completed", "end_reason": reason,
                  "ended_utc": ended, "samples": self._record_samples,
                  "sim_time_s": self._state.get("sim_time_s", 0.0),
                  "boundary": "Fixed full graph and fixed readout; no learning or natural-behavior validation claim."}
        (self._record_run_dir / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        self._latest_run = {**(self._latest_run or {}), "ended_utc": ended,
                            "report_path": f"/runs/{self._record_run_dir.name}/report"}
        self._record_handle = None
        self._record_run_dir = None
        with self._lock:
            self._state["recording"] = {"active": False, "run_id": None, "samples": self._record_samples,
                                        "latest_run": copy.deepcopy(self._latest_run)}

    def report(self, run_id: str) -> dict[str, Any]:
        if not run_id or any(character not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for character in run_id):
            raise ValueError("invalid run id")
        path = (RUNS_ROOT / run_id / "report.json").resolve()
        if path.parent.parent != RUNS_ROOT.resolve() or not path.is_file():
            raise FileNotFoundError(run_id)
        return json.loads(path.read_text(encoding="utf-8"))

    def _fail_pending(self, error: Exception) -> None:
        while True:
            try:
                command = self._commands.get_nowait()
            except Empty:
                return
            command.error = error
            command.done.set()
