"""Walking plan, step 2: a leg joint moved by the brain's own motor neurons.

Causal test of the motor-output map (docs/research/2026-09-14-motor-output-spec.md).
The connectome brain runs with the damped kernel; the front-left leg's seven joint
actuators are driven by that leg's mapped motor neurons (all other legs held at the
neutral pose). We inject current into the front-left TIBIA FLEXOR motor neurons and
measure whether the front-left tibia joint flexes, in the sign the map predicts.

A leg settling to a brain-set posture, and moving when its motor neurons are driven,
is the step-2 milestone: leg motion caused by neural activity, not a scripted gait.
Run in the FlyGym venv:

    .runtime/flygym/Scripts/python.exe scripts/body_step2.py

Depends on .runtime/brain/derived/motor_map.npz (built by the brain venv).
"""
from __future__ import annotations

import os
from pathlib import Path
import sys
import time

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("FLYGYM_ASSET_CACHE_DIR", str(ROOT / ".runtime/.cache/flygym_assets"))
os.environ.setdefault("NUMBA_CACHE_DIR", str(ROOT / ".runtime/.cache/numba"))
os.environ.setdefault("MPLCONFIGDIR", str(ROOT / ".runtime/.cache/matplotlib"))

TARGET_LEG = "lf"                 # front-left
BRAIN_BIN_MS = 5.0                # damped-kernel step
BODY_STEPS_PER_BIN = 50           # 0.1 ms timestep -> 5 ms per brain bin
BASELINE_S = 0.4
DRIVE_S = 1.0
FLEXOR_CURRENT = 35.0             # injected into the front-left tibia-flexor motor neurons
GAIN = 0.9                        # motor-rate (kHz) -> radians offset from neutral (declared stand-in)


def build_brain():
    from flybrain.brain_probe import import_native_brain
    from flybrain.damped import Damping
    src = ROOT / ".runtime/brain/source"
    NB = import_native_brain(src, src / "outputs/doom/libneural.dll")
    brain = NB(src / "outputs/doom/malecns_v1/graph.npz")
    return brain, Damping(brain)


def build_body():
    import mujoco
    from flygym import Simulation
    from flygym.compose import FlatGroundWorld
    from flygym.anatomy import ContactBodiesPreset
    from flygym.utils.math import Rotation3D
    from flygym_demo.complex_terrain import make_locomotion_fly
    fly = make_locomotion_fly(name="f", add_adhesion=True)
    world = FlatGroundWorld()
    world.add_fly(fly, [0, 0, 0.8], Rotation3D("quat", [1, 0, 0, 0]),
                  bodysegs_with_ground_contact=ContactBodiesPreset.TIBIA_TARSUS_ONLY,
                  add_ground_contact_sensors=False)
    sim = Simulation(world)
    return mujoco, fly, sim


def main() -> int:
    mm = np.load(ROOT / ".runtime/brain/derived/motor_map.npz", allow_pickle=False)
    cell_index = mm["cell_index"]; actuator = mm["actuator"].astype(str); sign = mm["sign"]
    lf_ti_flex = mm["lf_ti_flex"]
    print(f"motor map: {len(cell_index)} mapped leg motor neurons; front-left tibia flexors {len(lf_ti_flex)}")

    brain, damping = build_brain()
    mujoco, fly, sim = build_body()
    m, d = sim.mj_model, sim.mj_data

    # neutral control vector, and the ctrl index of each mapped actuator on the TARGET leg
    neutral = np.asarray(fly._get_neutral_ctrl(m), dtype=np.float64).copy()
    d.ctrl[:] = neutral

    def ctrl_index(name: str) -> int:
        return mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_ACTUATOR, f"f/{name}-position")

    # group mapped motor neurons by the target-leg actuator they drive
    per_actuator: dict[int, list[tuple[int, int]]] = {}
    for cell, act, sg in zip(cell_index, actuator, sign):
        if not act.startswith(f"{TARGET_LEG}_") and not act.startswith(f"c_thorax-{TARGET_LEG}_"):
            continue
        idx = ctrl_index(act)
        if idx < 0:
            continue
        per_actuator.setdefault(idx, []).append((int(cell), int(sg)))
    print(f"target leg {TARGET_LEG}: {len(per_actuator)} actuators driven by "
          f"{sum(len(v) for v in per_actuator.values())} motor neurons")

    # the tibia joint qpos, for readout
    tibia_jid = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_JOINT, f"f/{TARGET_LEG}_trochanterfemur-{TARGET_LEG}_tibia-pitch")
    tibia_adr = m.jnt_qposadr[tibia_jid]
    neutral_tibia = float(d.qpos[tibia_adr])

    n = int(brain.n)
    base_current = np.zeros(n, dtype=np.float32)
    drive_current = base_current.copy(); drive_current[lf_ti_flex] = FLEXOR_CURRENT

    def run_phase(label: str, seconds: float, current: np.ndarray) -> list[float]:
        bins = int(seconds * 1000 / BRAIN_BIN_MS)
        angles = []
        for _ in range(bins):
            counts, _ = damping.step_with_current(current, BRAIN_BIN_MS)
            # motor rate (kHz) per actuator -> target angle offset from neutral
            for idx, group in per_actuator.items():
                net = sum(sg * int(counts[c]) for c, sg in group) / (BRAIN_BIN_MS)  # spikes/ms = kHz
                d.ctrl[idx] = neutral[idx] + GAIN * net
            for _ in range(BODY_STEPS_PER_BIN):
                mujoco.mj_step(m, d)
            angles.append(float(d.qpos[tibia_adr]))
        mean = float(np.mean(angles[-len(angles) // 2:]))  # settle: last half
        print(f"  {label}: tibia angle mean(last half) {mean:+.4f} rad "
              f"(offset from neutral {mean - neutral_tibia:+.4f})")
        return angles

    print(f"neutral tibia angle {neutral_tibia:+.4f} rad; flexor drive should DECREASE it")
    started = time.perf_counter()
    base = run_phase("baseline (rest)", BASELINE_S, base_current)
    driven = run_phase("front-left tibia flexor driven", DRIVE_S, drive_current)
    dt = np.mean(driven[-len(driven) // 2:]) - np.mean(base[-len(base) // 2:])
    verdict = "FLEXED (map sign correct)" if dt < -0.02 else ("extended" if dt > 0.02 else "no clear move")
    print(f"\nresult: driving the front-left tibia flexors moved the tibia by {dt:+.4f} rad -> {verdict}")
    print(f"wall {time.perf_counter() - started:.1f}s for {BASELINE_S + DRIVE_S:.1f}s simulated")
    out = ROOT / "outputs/body-step2"; out.mkdir(parents=True, exist_ok=True)
    np.savez(out / (time.strftime("%Y%m%dT%H%M%SZ") + ".npz"),
             baseline=np.asarray(base), driven=np.asarray(driven),
             neutral_tibia=neutral_tibia, delta=dt)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
