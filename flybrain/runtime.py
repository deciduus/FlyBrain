"""Thread-owned FlyGym simulation used by the local browser experiment."""

from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
import os
from pathlib import Path
from queue import Empty, Full, Queue
import threading
import time
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CACHE_ROOT = PROJECT_ROOT / ".runtime" / ".cache"
os.environ.setdefault("FLYGYM_ASSET_CACHE_DIR", str(CACHE_ROOT / "flygym_assets"))
os.environ.setdefault("MPLCONFIGDIR", str(CACHE_ROOT / "matplotlib"))

SEED = 0
CAMERA_RESOLUTION = (480, 640)
FRAME_INTERVAL_WALL_S = 1 / 8
MAX_SIM_TIME_S = 3.0
MAX_ACTIVE_WALL_TIME_S = 45.0
PHYSICS_STEPS_PER_BATCH = 25


@dataclass
class _QueuedCommand:
    payload: dict[str, Any]
    done: threading.Event
    result: dict[str, Any] | None = None
    error: Exception | None = None
    cancelled: threading.Event | None = None


class FlyRuntime:
    """Own MuJoCo state, controller state, and OpenGL rendering on one thread."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._commands: Queue[_QueuedCommand] = Queue(maxsize=16)
        self._stop = threading.Event()
        self._thread = threading.Thread(
            target=self._run, name="flygym-simulation", daemon=True
        )
        self._frame_jpeg: bytes | None = None
        self._state: dict[str, Any] = {
            "status": "initializing",
            "paused": True,
            "sim_time_s": 0.0,
            "wall_time_s": 0.0,
            "real_time_factor": 0.0,
            "fly_position_mm": [0.0, 0.0, 0.0],
            "distance_mm": 0.0,
            "control": "idle",
            "controller_label": "FlyGym hybrid turning controller",
            "physics_label": "MuJoCo 3.9 CPU physics",
            "connectome_loaded": False,
            "seed": SEED,
            "trial_complete": False,
            "pause_reason": "reset",
        }
        self._sim = None
        self._fly = None
        self._camera = None
        self._renderer = None
        self._controller = None
        self._preprogrammed = None
        self._thorax_idx = None
        self._trial_time_origin = 0.0
        self._trial_position_origin = None
        self._active_wall_s = 0.0
        self._last_frame_wall = 0.0

    def start(self) -> None:
        CACHE_ROOT.mkdir(parents=True, exist_ok=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=5)

    def get_state(self) -> dict[str, Any]:
        with self._lock:
            return dict(self._state)

    def get_frame(self) -> bytes | None:
        with self._lock:
            return self._frame_jpeg

    def command(self, payload: dict[str, Any], timeout: float = 4.5) -> dict[str, Any]:
        with self._lock:
            if self._state["status"] != "ready":
                raise RuntimeError(self._state.get("error", "Simulator is not ready."))
        queued = _QueuedCommand(
            payload=payload, done=threading.Event(), cancelled=threading.Event()
        )
        try:
            self._commands.put_nowait(queued)
        except Full as exc:
            raise RuntimeError("The simulator action queue is full; try again.") from exc
        if not queued.done.wait(timeout):
            queued.cancelled.set()
            raise TimeoutError("The simulator did not apply the action in time.")
        if queued.error is not None:
            raise queued.error
        if queued.result is None:
            raise RuntimeError("The simulator returned no action result.")
        return queued.result

    def _run(self) -> None:
        try:
            self._initialize()
            while not self._stop.is_set():
                if self.get_state()["paused"]:
                    try:
                        command = self._commands.get(timeout=0.05)
                    except Empty:
                        continue
                    self._apply_command(command)
                    continue

                self._drain_commands()
                if self.get_state()["paused"]:
                    continue
                self._advance_batch()
        except Exception as exc:
            with self._lock:
                self._state.update(status="error", paused=True, error=str(exc))
            self._fail_pending(exc)
        finally:
            if self._renderer is not None:
                self._renderer.close()

    def _initialize(self) -> None:
        import mujoco
        import numpy as np
        from flygym import Simulation
        from flygym.anatomy import BodySegment, ContactBodiesPreset
        from flygym.compose import FlatGroundWorld
        from flygym.utils.math import Rotation3D
        from flygym_demo.complex_terrain import (
            HybridTurningController,
            PreprogrammedSteps,
            make_locomotion_fly,
        )

        self._np = np
        fly = make_locomotion_fly(name="ergod_fly", add_adhesion=True, colorize=True)
        camera = fly.add_tracking_camera(
            name="observation_camera",
            pos_offset=(-0.5, -7.5, 0.0),
            rotation=Rotation3D("euler", (1.57, 0.0, 0.0)),
            fovy=35.0,
        )
        world = FlatGroundWorld()
        world.add_fly(
            fly,
            [0, 0, 0.8],
            Rotation3D("quat", [1, 0, 0, 0]),
            bodysegs_with_ground_contact=ContactBodiesPreset.TIBIA_TARSUS_ONLY,
            add_ground_contact_sensors=False,
        )
        sim = Simulation(world)
        renderer = mujoco.Renderer(
            sim.mj_model,
            height=CAMERA_RESOLUTION[0],
            width=CAMERA_RESOLUTION[1],
        )
        preprogrammed = PreprogrammedSteps()
        controller = HybridTurningController(
            timestep=sim.timestep,
            preprogrammed_steps=preprogrammed,
        )
        thorax_idx = fly.get_bodysegs_order().index(BodySegment("c_thorax"))

        self._fly = fly
        self._camera = camera
        self._camera_id = mujoco.mj_name2id(
            sim.mj_model, mujoco.mjtObj.mjOBJ_CAMERA, camera.name
        )
        self._sim = sim
        self._renderer = renderer
        self._controller = controller
        self._preprogrammed = preprogrammed
        self._thorax_idx = thorax_idx
        self._reset_trial()
        # Ready means a real frame is already available, not merely that imports worked.
        with self._lock:
            self._state["status"] = "ready"

    def _reset_trial(self) -> None:
        from flygym_demo.complex_terrain import LocomotionAction, apply_locomotion_action

        sim = self._sim
        fly = self._fly
        sim.reset()
        self._controller.reset(seed=SEED)
        initial_action = LocomotionAction(
            joint_angles=self._preprogrammed.default_pose,
            adhesion_onoff=self._np.ones(6, dtype=bool),
        )
        apply_locomotion_action(sim, fly.name, initial_action)
        sim.warmup()
        self._trial_time_origin = float(sim.mj_data.time)
        self._trial_position_origin = self._position().copy()
        self._active_wall_s = 0.0
        self._last_frame_wall = 0.0
        self._publish_frame(force=True)
        self._publish_state(
            paused=True,
            control="idle",
            trial_complete=False,
            pause_reason="reset",
        )

    def _advance_batch(self) -> None:
        from flygym_demo.complex_terrain import (
            HybridControllerObservation,
            apply_locomotion_action,
        )

        signal = {
            "idle": self._np.array([0.0, 0.0]),
            "forward": self._np.array([1.0, 1.0]),
            # The signal order is left-side, right-side CPG amplitude. Driving the
            # right side harder produces +Y/left motion in the fixed-seed probe.
            "left": self._np.array([0.4, 1.2]),
            "right": self._np.array([1.2, 0.4]),
        }[self.get_state()["control"]]

        started = time.perf_counter()
        for _ in range(PHYSICS_STEPS_PER_BATCH):
            obs = HybridControllerObservation.from_sim(self._sim, self._fly.name)
            action = self._controller.step(signal, obs)
            apply_locomotion_action(self._sim, self._fly.name, action)
            self._sim.step()
        sim_time = float(self._sim.mj_data.time) - self._trial_time_origin
        hits_sim_limit = sim_time >= MAX_SIM_TIME_S
        self._publish_frame(force=hits_sim_limit)
        self._active_wall_s += time.perf_counter() - started
        sim_time = float(self._sim.mj_data.time) - self._trial_time_origin
        auto_pause = (
            sim_time >= MAX_SIM_TIME_S
            or self._active_wall_s >= MAX_ACTIVE_WALL_TIME_S
        )
        if auto_pause and not hits_sim_limit:
            started = time.perf_counter()
            self._publish_frame(force=True)
            self._active_wall_s += time.perf_counter() - started
        if auto_pause:
            self._publish_state(
                paused=True, trial_complete=True, pause_reason="trial_limit"
            )
        else:
            self._publish_state()

    def _position(self):
        return self._sim.get_body_positions(self._fly.name)[self._thorax_idx]

    def _publish_state(
        self,
        *,
        paused: bool | None = None,
        control: str | None = None,
        trial_complete: bool | None = None,
        pause_reason: str | None = None,
    ) -> None:
        position = self._position()
        sim_time = max(0.0, float(self._sim.mj_data.time) - self._trial_time_origin)
        distance = float(self._np.linalg.norm(position[:2] - self._trial_position_origin[:2]))
        rtf = sim_time / self._active_wall_s if self._active_wall_s > 0 else 0.0
        with self._lock:
            if paused is not None:
                self._state["paused"] = paused
            if control is not None:
                self._state["control"] = control
            if trial_complete is not None:
                self._state["trial_complete"] = trial_complete
            if pause_reason is not None:
                self._state["pause_reason"] = pause_reason
            self._state.update(
                sim_time_s=sim_time,
                wall_time_s=self._active_wall_s,
                real_time_factor=rtf,
                fly_position_mm=[float(x) for x in position],
                distance_mm=distance,
            )

    def _publish_frame(self, *, force: bool) -> None:
        now = time.monotonic()
        if not force and now - self._last_frame_wall < FRAME_INTERVAL_WALL_S:
            return
        from PIL import Image

        self._renderer.update_scene(self._sim.mj_data, self._camera_id)
        frame = self._renderer.render()
        out = BytesIO()
        Image.fromarray(frame).save(out, format="JPEG", quality=86)
        self._last_frame_wall = now
        with self._lock:
            self._frame_jpeg = out.getvalue()

    def _drain_commands(self) -> None:
        while True:
            try:
                command = self._commands.get_nowait()
            except Empty:
                return
            self._apply_command(command)

    def _apply_command(self, command: _QueuedCommand) -> None:
        if command.cancelled is not None and command.cancelled.is_set():
            command.done.set()
            return
        try:
            action = command.payload.get("action")
            if action == "pause":
                self._publish_frame(force=True)
                self._publish_state(paused=True, pause_reason="user")
            elif action == "resume":
                if self.get_state()["trial_complete"]:
                    raise ValueError("Trial complete; reset to begin again.")
                self._publish_state(paused=False, pause_reason="running")
            elif action == "reset":
                self._reset_trial()
            elif action == "control":
                control = command.payload.get("control")
                if not isinstance(control, str) or control not in {
                    "idle",
                    "forward",
                    "left",
                    "right",
                }:
                    raise ValueError("Unknown control. Use idle, forward, left, or right.")
                if self.get_state()["trial_complete"]:
                    raise ValueError("Trial complete; reset to begin again.")
                # Selecting a locomotion control starts the trial immediately.
                self._publish_state(
                    paused=False, control=control, pause_reason="running"
                )
            else:
                raise ValueError("Unknown action. Use pause, resume, reset, or control.")
            command.result = self.get_state()
        except Exception as exc:
            command.error = exc
        finally:
            command.done.set()

    def _fail_pending(self, exc: Exception) -> None:
        while True:
            try:
                command = self._commands.get_nowait()
            except Empty:
                return
            command.error = exc
            command.done.set()
