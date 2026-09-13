"""Thread-owned FlyGym simulation used by the local browser experiment."""

from __future__ import annotations

import copy
import math
from dataclasses import dataclass
from io import BytesIO
import os
from pathlib import Path
from queue import Empty, Full, Queue
import threading
import time
from typing import Any

from flybrain.landmark import CylindricalLandmark, LandmarkConfig


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CACHE_ROOT = PROJECT_ROOT / ".runtime" / ".cache"
os.environ.setdefault("FLYGYM_ASSET_CACHE_DIR", str(CACHE_ROOT / "flygym_assets"))
os.environ.setdefault("MPLCONFIGDIR", str(CACHE_ROOT / "matplotlib"))

SEED = 0
CAMERA_RESOLUTION = (480, 640)
FRAME_INTERVAL_WALL_S = 1 / 24
MAX_SIM_TIME_S = 30.0
MAX_ACTIVE_WALL_TIME_S = 60.0
PHYSICS_STEPS_PER_BATCH = 25
MAX_NEURAL_STEP_S = 0.05


def validate_neural_step(payload: dict[str, Any], timestep: float) -> tuple[tuple[float, float], int]:
    """Validate a bounded motor command before touching any simulator state."""
    if isinstance(timestep, bool) or not isinstance(timestep, (float, int)) or not math.isfinite(timestep) or timestep <= 0:
        raise ValueError("Physics timestep must be finite and positive.")
    _bridge_identifier(payload)
    drive = payload.get("drive")
    if not isinstance(drive, (list, tuple)) or len(drive) != 2:
        raise ValueError("Neural drive must contain left and right amplitudes.")
    if any(isinstance(value, bool) or not isinstance(value, (float, int))
           or not math.isfinite(value) or not 0 <= value <= 1.4 for value in drive):
        raise ValueError("Neural drive amplitudes must be finite numbers from 0 to 1.4.")
    duration = payload.get("duration_s")
    if isinstance(duration, bool) or not isinstance(duration, (float, int)):
        raise ValueError("Neural step duration must be a number of seconds.")
    if not math.isfinite(duration) or not timestep <= duration <= MAX_NEURAL_STEP_S:
        raise ValueError("Neural step duration must be at least one physics tick and at most 0.05 seconds.")
    steps = round(duration / timestep)
    if not math.isclose(steps * timestep, duration, rel_tol=0, abs_tol=1e-10):
        raise ValueError("Neural step duration must be an exact multiple of the physics timestep.")
    sequence = payload.get("sequence")
    if isinstance(sequence, bool) or not isinstance(sequence, int) or sequence < 1:
        raise ValueError("Neural step sequence must be a positive integer.")
    return (float(drive[0]), float(drive[1])), steps


def _bridge_identifier(payload: dict[str, Any]) -> str:
    bridge_id = payload.get("bridge_id")
    if not isinstance(bridge_id, str) or not bridge_id.strip() or len(bridge_id) > 128:
        raise ValueError("A nonempty bridge_id of at most 128 characters is required.")
    return bridge_id


@dataclass
class _QueuedCommand:
    payload: dict[str, Any]
    done: threading.Event
    result: dict[str, Any] | None = None
    error: Exception | None = None
    cancelled: threading.Event | None = None


class FlyRuntime:
    """Own MuJoCo state, controller state, and OpenGL rendering on one thread."""

    def __init__(self, *, landmark: LandmarkConfig | None = None) -> None:
        if landmark is not None and not isinstance(landmark, LandmarkConfig):
            raise TypeError("landmark must be a LandmarkConfig or None.")
        self._lock = threading.RLock()
        self._commands: Queue[_QueuedCommand] = Queue(maxsize=16)
        self._stop = threading.Event()
        self._thread = threading.Thread(
            target=self._run, name="flygym-simulation", daemon=True
        )
        self._frame_jpeg: bytes | None = None
        self._arena_frame_jpeg: bytes | None = None
        self._landmark_config = landmark
        self._landmark_sensor = (
            CylindricalLandmark(landmark) if landmark is not None else None
        )
        self._landmark_geometry: dict[str, Any] | None = None
        coordinate_system = {
            "position_units": "mm",
            "angle_units": "radians",
            "axes": "+X initial forward; +Y positive yaw direction; +Z up",
        }
        self._state: dict[str, Any] = {
            "status": "initializing",
            "paused": True,
            "sim_time_s": 0.0,
            "wall_time_s": 0.0,
            "real_time_factor": 0.0,
            "fly_position_mm": [0.0, 0.0, 0.0],
            "heading_rad": 0.0,
            "distance_mm": 0.0,
            "control": "idle",
            "controller_label": "FlyGym hybrid turning controller",
            "physics_label": "MuJoCo 3.9 CPU physics",
            "connectome_loaded": False,
            "control_source": "manual",
            "bridge": {"connected": False, "id": None, "last_sequence": 0,
                       "drive": [0.0, 0.0], "last_step_duration_s": 0.0},
            "seed": SEED,
            "trial_complete": False,
            "pause_reason": "reset",
            "frame_id": 0,
            "arena_frame_id": 0,
            "observability": None,
            "environment": {
                "name": "landmark_arena" if landmark is not None else "flat_ground",
                "coordinate_system": coordinate_system,
                "sensor_pose": None,
                "landmark": None,
                "geometry": None,
            },
        }
        self._sim = None
        self._fly = None
        self._camera = None
        self._render_camera = None
        self._arena_camera = None
        self._renderer = None
        self._controller = None
        self._preprogrammed = None
        self._thorax_idx = None
        self._trial_time_origin = 0.0
        self._trial_position_origin = None
        self._active_wall_s = 0.0
        self._active_segment_start = None
        self._last_frame_wall = 0.0
        self._reader = None
        self._observer = None
        self._signals = None
        self._bridge_id: str | None = None
        self._bridge_sequence = 0

    def start(self) -> None:
        CACHE_ROOT.mkdir(parents=True, exist_ok=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=5)

    def get_state(self) -> dict[str, Any]:
        with self._lock:
            return copy.deepcopy(self._state)

    def _state_value(self, key: str) -> Any:
        """Read one immutable state value without copying observability payloads."""
        with self._lock:
            return self._state[key]

    def get_frame(self) -> bytes | None:
        with self._lock:
            return self._frame_jpeg

    def get_frame_snapshot(self) -> tuple[bytes | None, int]:
        with self._lock:
            return self._frame_jpeg, self._state["frame_id"]

    def get_arena_frame_snapshot(self) -> tuple[bytes | None, int]:
        """Return the fixed arena overview when this runtime has a landmark."""
        with self._lock:
            return self._arena_frame_jpeg, self._state["arena_frame_id"]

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
                if self._state_value("paused"):
                    try:
                        command = self._commands.get(timeout=0.05)
                    except Empty:
                        continue
                    self._apply_command(command)
                    continue

                self._drain_commands()
                if self._state_value("paused"):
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
        from flybrain.controller import (
            FastHybridTurningController,
            FastObservationReader,
        )
        from flybrain.observations import SimulatorStateObserver
        from flygym import Simulation
        from flygym.anatomy import BodySegment, ContactBodiesPreset
        from flygym.compose import FlatGroundWorld
        from flygym.utils.mjcf import GEOM_TYPES, add_material
        from flygym.utils.math import Rotation3D
        from flygym_demo.complex_terrain import (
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
        landmark_geom = None
        if self._landmark_config is not None:
            add_material(
                world.mjcf_root,
                name="flybrain_landmark_amber",
                rgba=(1.0, 0.72, 0.24, 1.0),
                emission=0.35,
                specular=0.35,
                shininess=0.65,
            )
            landmark_geom = world.mjcf_root.worldbody.add_geom(
                type=GEOM_TYPES["cylinder"],
                name="flybrain_landmark_cylinder",
                material="flybrain_landmark_amber",
                pos=self._landmark_config.center_xyz_mm,
                size=(
                    self._landmark_config.radius_mm,
                    self._landmark_config.height_mm / 2.0,
                    0.0,
                ),
                contype=0,
                conaffinity=0,
            )
            # FlyGym creates explicit fly/ground contact pairs while add_fly runs.
            # The landmark must therefore be registered before that call.
            world.ground_geoms.append(landmark_geom)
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
        controller = FastHybridTurningController(
            timestep=sim.timestep,
            preprogrammed_steps=preprogrammed,
        )
        reader = FastObservationReader(sim, fly)
        render_camera = mujoco.MjvCamera()
        mujoco.mjv_defaultCamera(render_camera)
        render_camera.type = mujoco.mjtCamera.mjCAMERA_FREE
        render_camera.distance = 8.5
        render_camera.azimuth = 90.0
        render_camera.elevation = -28.0
        arena_camera = None
        if self._landmark_config is not None:
            arena_camera = mujoco.MjvCamera()
            mujoco.mjv_defaultCamera(arena_camera)
            arena_camera.type = mujoco.mjtCamera.mjCAMERA_FREE
            arena_camera.lookat[:] = np.asarray(
                self._landmark_config.center_xyz_mm, dtype=float
            ) * 0.5
            arena_camera.lookat[2] = 0.8
            arena_camera.distance = 22.0
            arena_camera.azimuth = 135.0
            arena_camera.elevation = -38.0
        controller.step(np.array([1.0, 1.0]), *reader.read())
        controller.reset(seed=SEED)
        thorax_idx = fly.get_bodysegs_order().index(BodySegment("c_thorax"))

        landmark_geometry = None
        if landmark_geom is not None and self._landmark_config is not None:
            landmark_geom_id = int(
                mujoco.mj_name2id(
                    sim.mj_model,
                    mujoco.mjtObj.mjOBJ_GEOM,
                    landmark_geom.name,
                )
            )
            if landmark_geom_id < 0:
                raise RuntimeError("The configured landmark was absent after compilation.")
            pair_names: list[str] = []
            for pair_id in range(sim.mj_model.npair):
                geom1 = int(sim.mj_model.pair_geom1[pair_id])
                geom2 = int(sim.mj_model.pair_geom2[pair_id])
                if landmark_geom_id not in (geom1, geom2):
                    continue
                name = mujoco.mj_id2name(
                    sim.mj_model, mujoco.mjtObj.mjOBJ_PAIR, pair_id
                )
                pair_names.append(name or f"pair_{pair_id}")
            compiled_position = sim.mj_model.geom_pos[landmark_geom_id].copy()
            compiled_size = sim.mj_model.geom_size[landmark_geom_id].copy()
            compiled_rgba = sim.mj_model.geom_rgba[landmark_geom_id].copy()
            material_id = int(sim.mj_model.geom_matid[landmark_geom_id])
            material_name = (
                mujoco.mj_id2name(
                    sim.mj_model, mujoco.mjtObj.mjOBJ_MATERIAL, material_id
                )
                if material_id >= 0
                else None
            )
            material_emission = (
                float(sim.mj_model.mat_emission[material_id])
                if material_id >= 0
                else 0.0
            )
            material_rgba = (
                sim.mj_model.mat_rgba[material_id].copy()
                if material_id >= 0
                else compiled_rgba
            )
            position_matches = bool(
                np.allclose(
                    compiled_position,
                    self._landmark_config.center_xyz_mm,
                    rtol=0.0,
                    atol=1e-12,
                )
            )
            size_matches = bool(
                np.allclose(
                    compiled_size[:2],
                    [
                        self._landmark_config.radius_mm,
                        self._landmark_config.height_mm / 2.0,
                    ],
                    rtol=0.0,
                    atol=1e-12,
                )
            )
            type_matches = bool(
                int(sim.mj_model.geom_type[landmark_geom_id])
                == int(mujoco.mjtGeom.mjGEOM_CYLINDER)
            )
            landmark_geometry = {
                "source": "compiled_mujoco_model",
                "geom_id": landmark_geom_id,
                "geom_name": landmark_geom.name,
                "geom_type": "cylinder",
                "center_xyz_mm": [float(value) for value in compiled_position],
                "radius_mm": float(compiled_size[0]),
                "half_height_mm": float(compiled_size[1]),
                "height_mm": float(compiled_size[1] * 2.0),
                "rgba": [float(value) for value in material_rgba],
                "geom_rgba": [float(value) for value in compiled_rgba],
                "material": {
                    "name": material_name,
                    "emission": material_emission,
                },
                "explicit_fly_contact_pair_count": len(pair_names),
                "native_contact_capable": bool(pair_names),
                "verified_matches_config": bool(
                    position_matches and size_matches and type_matches and pair_names
                ),
            }
            if not landmark_geometry["verified_matches_config"]:
                raise RuntimeError(
                    "Compiled landmark geometry or explicit contact pairs did not match its config."
                )

        self._fly = fly
        self._camera = camera
        self._render_camera = render_camera
        self._arena_camera = arena_camera
        self._camera_id = mujoco.mj_name2id(
            sim.mj_model, mujoco.mjtObj.mjOBJ_CAMERA, camera.name
        )
        self._sim = sim
        self._renderer = renderer
        self._controller = controller
        self._reader = reader
        self._observer = SimulatorStateObserver(sim, fly, reader, controller)
        self._landmark_geometry = landmark_geometry
        self._preprogrammed = preprogrammed
        self._thorax_idx = thorax_idx
        self._signals = {
            "idle": np.array([0.0, 0.0]),
            "forward": np.array([1.0, 1.0]),
            # The signal order is left-side, right-side CPG amplitude. Driving the
            # right side harder produces +Y/left motion in the fixed-seed probe.
            "left": np.array([0.4, 1.2]),
            "right": np.array([1.2, 0.4]),
        }
        self._reset_trial()
        # Ready means a real frame is already available, not merely that imports worked.
        with self._lock:
            self._state["status"] = "ready"

    def _reset_trial(self) -> None:
        self._revoke_neural()
        sim = self._sim
        sim.reset()
        self._controller.reset(seed=SEED)
        self._reader.apply(
            self._preprogrammed.default_pose,
            self._np.ones(6, dtype=bool),
        )
        sim.warmup()
        self._trial_time_origin = float(sim.mj_data.time)
        self._trial_position_origin = self._position().copy()
        self._active_wall_s = 0.0
        self._active_segment_start = None
        self._last_frame_wall = 0.0
        self._observer.begin_trial()
        self._publish_frame(force=True)
        self._publish_state(
            paused=True,
            control="idle",
            trial_complete=False,
            pause_reason="reset",
            force_observation=True,
        )

    def _advance_batch(self) -> None:
        signal = self._signals[self._state_value("control")]

        for _ in range(PHYSICS_STEPS_PER_BATCH):
            observation = self._reader.read()
            joint_angles, adhesion = self._controller.step(signal, *observation)
            self._reader.apply(joint_angles, adhesion)
            self._sim.step()
        sim_time = float(self._sim.mj_data.time) - self._trial_time_origin
        hits_sim_limit = sim_time >= MAX_SIM_TIME_S
        self._publish_frame(force=hits_sim_limit)
        sim_time = float(self._sim.mj_data.time) - self._trial_time_origin
        # When compute is faster than the model clock, wait just enough to present
        # real simulated seconds as real wall seconds. Falling behind remains visible.
        active_wall_s = self._current_active_wall()
        lead_s = sim_time - active_wall_s
        if lead_s > 0.001:
            time.sleep(lead_s - 0.0005)
            active_wall_s = self._current_active_wall()
        auto_pause = (
            sim_time >= MAX_SIM_TIME_S
            or active_wall_s >= MAX_ACTIVE_WALL_TIME_S
        )
        if auto_pause and not hits_sim_limit:
            self._publish_frame(force=True)
        if auto_pause:
            self._end_active_segment()
            self._publish_state(
                paused=True,
                trial_complete=True,
                pause_reason="trial_limit",
                force_observation=True,
            )
        else:
            self._publish_state()

    def _position(self):
        return self._sim.mj_data.xpos[self._reader.thorax_id]

    def _heading(self) -> float:
        rotation = self._sim.mj_data.xmat[self._reader.thorax_id].reshape(3, 3)
        return math.atan2(float(rotation[1, 0]), float(rotation[0, 0]))

    def _revoke_neural(self) -> None:
        """Invalidate old motor packets when a person takes over or resets."""
        self._bridge_id = None
        self._bridge_sequence = 0
        with self._lock:
            self._state.update(
                control_source="manual",
                controller_label="FlyGym hybrid turning controller",
                bridge={"connected": False, "id": None, "last_sequence": 0,
                        "drive": [0.0, 0.0], "last_step_duration_s": 0.0},
            )
            if self._state["control"] == "neural":
                self._state["control"] = "idle"

    def _attach_neural(self, payload: dict[str, Any]) -> None:
        bridge_id = _bridge_identifier(payload)
        if self._bridge_id is not None:
            if self._bridge_id != bridge_id:
                raise ValueError("Another neural connection owns the body. Detach or reset first.")
            return
        self._end_active_segment()
        self._bridge_id = bridge_id
        self._bridge_sequence = 0
        with self._lock:
            self._state.update(
                control_source="neural",
                controller_label="MaleCNS readout through procedural FlyGym gait",
                bridge={"connected": True, "id": bridge_id, "last_sequence": 0,
                        "drive": [0.0, 0.0], "last_step_duration_s": 0.0},
            )
        self._publish_frame(force=True)
        self._publish_state(paused=True, control="neural", trial_complete=False,
                            pause_reason="neural_waiting", force_observation=True)

    def _advance_neural(self, payload: dict[str, Any]) -> None:
        drive, steps = validate_neural_step(payload, float(self._sim.timestep))
        bridge_id = _bridge_identifier(payload)
        if self._bridge_id is None or bridge_id != self._bridge_id:
            raise ValueError("Neural connection is stale or detached. Attach explicitly before stepping.")
        sequence = payload["sequence"]
        if sequence != self._bridge_sequence + 1:
            raise ValueError("Neural step is repeated or out of order.")
        if not self._state_value("paused"):
            raise ValueError("Neural steps require the body to wait between commands.")
        signal = self._np.asarray(drive, dtype=float)
        self._start_active_segment()
        try:
            for _ in range(steps):
                joint_angles, adhesion = self._controller.step(signal, *self._reader.read())
                self._reader.apply(joint_angles, adhesion)
                self._sim.step()
        except Exception:
            self._revoke_neural()
            raise
        finally:
            self._end_active_segment()
        self._bridge_sequence = sequence
        with self._lock:
            self._state["bridge"].update(
                last_sequence=sequence, drive=list(drive),
                last_step_duration_s=steps * float(self._sim.timestep),
            )
        self._publish_frame(force=False)
        self._publish_state(paused=True, control="neural", pause_reason="neural_waiting",
                            force_observation=True)

    def _publish_state(
        self,
        *,
        paused: bool | None = None,
        control: str | None = None,
        trial_complete: bool | None = None,
        pause_reason: str | None = None,
        force_observation: bool = False,
    ) -> None:
        position = self._position()
        heading = self._heading()
        sim_time = max(0.0, float(self._sim.mj_data.time) - self._trial_time_origin)
        distance = float(self._np.linalg.norm(position[:2] - self._trial_position_origin[:2]))
        active_wall_s = self._current_active_wall()
        rtf = sim_time / active_wall_s if active_wall_s > 0 else 0.0
        observability = self._observer.sample(
            sim_time, force=force_observation
        )
        rotation = self._sim.mj_data.xmat[self._reader.thorax_id].reshape(3, 3)
        sensor_pose = {
            "origin_xyz_mm": [float(value) for value in position],
            "rotation_world_from_sensor": [
                [float(value) for value in row] for row in rotation
            ],
            "mount": "thorax_center_proxy",
            "calibrated_eye_pose": False,
        }
        landmark_observation = None
        if self._landmark_sensor is not None:
            landmark_observation = self._landmark_sensor.sense(
                [float(value) for value in position], heading
            ).to_record()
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
                wall_time_s=active_wall_s,
                real_time_factor=rtf,
                fly_position_mm=[float(x) for x in position],
                heading_rad=heading,
                distance_mm=distance,
                observability=observability,
            )
            self._state["environment"].update(
                sensor_pose=sensor_pose,
                landmark=landmark_observation,
                geometry=copy.deepcopy(self._landmark_geometry),
            )

    def _publish_frame(self, *, force: bool) -> None:
        now = time.monotonic()
        if not force and now - self._last_frame_wall < FRAME_INTERVAL_WALL_S:
            return
        from PIL import Image

        # A free MuJoCo camera with a refreshed world-space look-at point keeps
        # the thorax centered while retaining a stable world orientation. This
        # makes translation and turning visible without tying the view to the
        # fly's changing heading.
        self._render_camera.lookat[:] = self._sim.mj_data.xpos[self._reader.thorax_id]
        self._renderer.update_scene(self._sim.mj_data, self._render_camera)
        frame = self._renderer.render()
        out = BytesIO()
        Image.fromarray(frame).save(out, format="JPEG", quality=86)
        arena_bytes = None
        if self._arena_camera is not None:
            self._renderer.update_scene(self._sim.mj_data, self._arena_camera)
            arena_frame = self._renderer.render()
            arena_out = BytesIO()
            Image.fromarray(arena_frame).save(
                arena_out, format="JPEG", quality=88
            )
            arena_bytes = arena_out.getvalue()
        self._last_frame_wall = now
        with self._lock:
            self._frame_jpeg = out.getvalue()
            self._state["frame_id"] += 1
            if arena_bytes is not None:
                self._arena_frame_jpeg = arena_bytes
                self._state["arena_frame_id"] += 1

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
                self._revoke_neural()
                self._publish_frame(force=True)
                self._end_active_segment()
                self._publish_state(
                    paused=True, pause_reason="user", force_observation=True
                )
            elif action == "resume":
                if self._state_value("trial_complete"):
                    raise ValueError("Trial complete; reset to begin again.")
                self._revoke_neural()
                self._start_active_segment()
                self._publish_state(
                    paused=False, pause_reason="running", force_observation=True
                )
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
                if self._state_value("trial_complete"):
                    raise ValueError("Trial complete; reset to begin again.")
                self._revoke_neural()
                # Selecting a locomotion control starts the trial immediately.
                self._start_active_segment()
                self._publish_state(
                    paused=False,
                    control=control,
                    pause_reason="running",
                    force_observation=True,
                )
            elif action == "neural_attach":
                self._attach_neural(command.payload)
            elif action == "neural_step":
                self._advance_neural(command.payload)
            elif action == "neural_detach":
                if _bridge_identifier(command.payload) != self._bridge_id:
                    raise ValueError("Neural connection is stale or already detached.")
                self._revoke_neural()
                self._end_active_segment()
                self._publish_frame(force=True)
                self._publish_state(paused=True, pause_reason="neural_detached", force_observation=True)
            else:
                raise ValueError("Unknown action. Use pause, resume, reset, control, or a neural bridge action.")
            command.result = self.get_state()
        except Exception as exc:
            command.error = exc
        finally:
            command.done.set()

    def _current_active_wall(self) -> float:
        if self._active_segment_start is None:
            return self._active_wall_s
        return self._active_wall_s + time.perf_counter() - self._active_segment_start

    def _start_active_segment(self) -> None:
        if self._active_segment_start is None:
            self._active_segment_start = time.perf_counter()

    def _end_active_segment(self) -> None:
        if self._active_segment_start is not None:
            self._active_wall_s += time.perf_counter() - self._active_segment_start
            self._active_segment_start = None

    def _fail_pending(self, exc: Exception) -> None:
        while True:
            try:
                command = self._commands.get_nowait()
            except Empty:
                return
            command.error = exc
            command.done.set()
