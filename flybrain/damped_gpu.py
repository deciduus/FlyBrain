"""GPU (OpenCL) damped kernel with the same interface as flybrain.damped.Damping.

The kernel source is flybrain/native/kernel_damped.cl, a port of
flybrain/native/kernel_damped.cpp that reproduces the CPU binary's arithmetic
bit for bit (fusion sites, musl expf, correctly rounded division) and its
event order (lazy evolution, active-list order, delivery order). The one
run-time host-libm call of the CPU kernel, UCRT powf(ratio, 1.5f), is evaluated
on the GPU in double precision, logged per tick, verified against UCRT after
every bin, and replayed with the UCRT value when it differs; see
docs/findings/2026-09-14-gpu-kernel.md for the measurements.

Route: pyopencl on the AMD OpenCL runtime that ships with the Radeon driver.
One persistent 256-lane work-group advances a whole 5 ms bin per launch, so the
per-bin host cost is one launch plus the counts read-back.
"""
from __future__ import annotations

import ctypes
import math
import time
from typing import Any

import numpy as np

from flybrain.damped import Damping, ROOT

KERNEL_CL = ROOT / "flybrain/native/kernel_damped.cl"
BUILD_OPTIONS = ["-cl-std=CL2.0", "-cl-fp32-correctly-rounded-divide-sqrt"]
import os
if os.environ.get("FLYBRAIN_GPU_PROFILE"):
    BUILD_OPTIONS = BUILD_OPTIONS + ["-DPROFILE"]
WORK_GROUP = 256
MAX_GRADED = 16
TABLE_FLOATS = 4098

PARAMS_DTYPE = np.dtype([
    ("n", "<i4"), ("steps", "<i4"), ("delay", "<i4"), ("rfc", "<i4"), ("slots", "<i4"),
    ("dt", "<f4"), ("depress_factor", "<f4"), ("tau_rec", "<f4"), ("adapt_b", "<f4"), ("tau_adapt", "<f4"),
    ("adapting", "<i4"), ("has_adapt_cell", "<i4"), ("ngap", "<i4"), ("slow", "<i4"), ("conductance", "<i4"),
    ("slow_fraction", "<f4"), ("one_minus_sf", "<f4"), ("tau_slow", "<f4"), ("v_floor", "<f4"),
    ("slow_conductance", "<f4"), ("slow_conductance_max", "<f4"),
    ("presyn", "<i4"), ("er", "<f4"), ("ed", "<f4"), ("one_minus_er", "<f4"), ("f_min", "<f4"),
    ("one_minus_fmin", "<f4"), ("l_half", "<f4"), ("ln_inc", "<f4"),
    ("graded", "<i4"), ("ngraded", "<i4"), ("graded_rate", "<f4"), ("cs", "<f4"), ("cw", "<f4"),
    ("nchanged", "<i4"), ("dmax", "<i4"), ("snap_stride", "<i8"),
])
assert PARAMS_DTYPE.itemsize == 152

STATE_NAMES = ("v", "g", "g2", "refractory", "last", "adapt", "resource", "resource_time", "gap_current",
               "flags", "active", "nactive", "queue", "queue_count", "ln_trace", "clock", "drive",
               "clist", "ccount", "cflag")

_programs: dict[str, Any] = {}
_ucrt_powf: Any = None


def ucrt_powf() -> Any:
    """The powf the CPU kernel binary imports (api-ms-win-crt-math), for verification."""
    global _ucrt_powf
    if _ucrt_powf is None:
        library = ctypes.CDLL("api-ms-win-crt-math-l1-1-0.dll")
        function = library.powf
        function.restype = ctypes.c_float
        function.argtypes = [ctypes.c_float, ctypes.c_float]
        _ucrt_powf = function
    return _ucrt_powf


def opencl_device(prefer: str = "gpu") -> Any:
    import pyopencl as cl
    devices = []
    for platform in cl.get_platforms():
        for device in platform.get_devices():
            devices.append(device)
    if not devices:
        raise RuntimeError("no OpenCL device is available")
    gpus = [d for d in devices if d.type & cl.device_type.GPU]
    if prefer == "gpu" and gpus:
        return gpus[0]
    return devices[0]


def context_and_program(device: Any) -> tuple[Any, Any]:
    """One context and one compiled program per device per process (compiling takes seconds)."""
    import pyopencl as cl
    key = f"{device.name}|{device.driver_version}|{KERNEL_CL.stat().st_mtime_ns}"
    if key not in _programs:
        ctx = cl.Context(devices=[device])
        _programs[key] = (ctx, cl.Program(ctx, KERNEL_CL.read_text(encoding="utf-8")).build(options=BUILD_OPTIONS))
    return _programs[key]


def _f32(value: float) -> np.float32:
    return np.float32(value)


def base_params(self: Damping, dmax: int) -> np.ndarray:
    """Kernel parameter block from a configured Damping (shared by DampingGPU and DampingGPUBatch)."""
    brain = self.brain
    p = np.zeros(1, dtype=PARAMS_DTYPE)
    dt = _f32(brain.dt)
    p["n"] = int(brain.n)
    p["delay"] = int(round(float(_f32(1.8) / dt)))
    p["rfc"] = int(round(float(_f32(2.2) / dt)))
    p["slots"] = int(p["delay"][0]) + 1
    p["dt"] = dt
    p["depress_factor"] = _f32(self.depress_factor)
    p["tau_rec"] = _f32(self.tau_rec_ms)
    p["adapt_b"] = _f32(self.adapt_b)
    p["tau_adapt"] = _f32(self.tau_adapt_ms)
    adapting = (self.adapt_b != 0.0) or (self.adapt_b_cell is not None)
    p["adapting"] = int(adapting)
    p["has_adapt_cell"] = int(self.adapt_b_cell is not None)
    p["ngap"] = int(len(self.gap_cells))
    slow = self.slow_fraction > 0.0
    conductance = slow and self.slow_conductance > 0.0
    p["slow"] = int(slow)
    p["conductance"] = int(conductance)
    p["slow_fraction"] = _f32(self.slow_fraction)
    p["one_minus_sf"] = _f32(1.0) - _f32(self.slow_fraction)
    p["tau_slow"] = _f32(self.tau_slow_ms)
    p["v_floor"] = _f32(self.v_floor)
    p["slow_conductance"] = _f32(self.slow_conductance)
    p["slow_conductance_max"] = _f32(self.slow_conductance_max)
    presyn = self.presyn_edge is not None and self.ln_cell is not None and self.presyn["l_half_hz"] > 0.0
    p["presyn"] = int(presyn)
    p["f_min"] = _f32(self.presyn["f_min"])
    p["one_minus_fmin"] = _f32(1.0) - _f32(self.presyn["f_min"])
    p["l_half"] = _f32(self.presyn["l_half_hz"]) if presyn else _f32(0.0)
    p["ln_inc"] = (_f32(1000.0) / (_f32(self.presyn["ln_count"]) * _f32(self.presyn["tau_decay_ms"]))) if presyn else _f32(0.0)
    p["graded"] = int(len(self.graded_cells) > 0)
    p["ngraded"] = int(len(self.graded_cells))
    p["graded_rate"] = _f32(self.graded_rate)
    p["cs"] = (_f32(self.tau_slow_ms) / (_f32(20.0) - _f32(self.tau_slow_ms))) if slow else _f32(0.0)
    p["cw"] = (_f32(self.tau_adapt_ms) / (_f32(20.0) - _f32(self.tau_adapt_ms))) if adapting else _f32(0.0)
    p["dmax"] = dmax
    return p


def gap_lane_order(gap_ptr: np.ndarray) -> np.ndarray:
    """Balanced lane assignment for the coupling fma chains: rows of 256 by descending degree, alternate rows reversed."""
    gap_degree = np.diff(gap_ptr)
    order = np.argsort(-gap_degree, kind="stable").astype(np.int32)
    for row in range(1, (len(order) + WORK_GROUP - 1) // WORK_GROUP, 2):
        order[row * WORK_GROUP:(row + 1) * WORK_GROUP] = order[row * WORK_GROUP:(row + 1) * WORK_GROUP][::-1]
    return order


class DampingGPU(Damping):
    """Damping stepped on the GPU. State lives on the device after the first step;
    ``sync_to_host`` copies it back into the brain and damping arrays."""

    def __init__(self, brain: Any, *, device: Any = None, dmax: int = 1 << 22, verify_powf: bool = True, **kwargs: Any) -> None:
        super().__init__(brain, **kwargs)
        import pyopencl as cl
        self.cl = cl
        self.device = device if device is not None else opencl_device()
        self.ctx, self.program = context_and_program(self.device)
        self.queue = cl.CommandQueue(self.ctx)
        self._advance = cl.Kernel(self.program, "advance_bin")
        self.dmax = int(dmax)
        self.verify_powf = bool(verify_powf)
        self._dirty = True
        self._authoritative = False
        self._buffers: dict[str, Any] = {}
        self._snapshot: dict[str, Any] = {}
        self._drive_host = np.zeros(int(brain.n), dtype=np.float32)
        self._er = np.float32(1.0)
        self._ed = np.float32(1.0)
        self.bins = 0
        self.replays = 0
        self.powf_mismatches = 0
        self.powf_checked = 0
        self.kernel_wall = 0.0

    # ---- interface parity: every declaration re-uploads the state at the next step
    def _declare(self, method, *args, **kwargs):
        if self._authoritative:
            self._download()
        result = method(*args, **kwargs)
        self._dirty = True
        return result

    def set_graded_cells(self, *args, **kwargs):
        return self._declare(super().set_graded_cells, *args, **kwargs)

    def set_slow_conductance_cap(self, *args, **kwargs):
        return self._declare(super().set_slow_conductance_cap, *args, **kwargs)

    def set_presynaptic_inhibition(self, *args, **kwargs):
        return self._declare(super().set_presynaptic_inhibition, *args, **kwargs)

    def set_slow_conductance(self, *args, **kwargs):
        return self._declare(super().set_slow_conductance, *args, **kwargs)

    def set_inhibitory_floor(self, *args, **kwargs):
        return self._declare(super().set_inhibitory_floor, *args, **kwargs)

    def set_adaptation_per_cell(self, *args, **kwargs):
        return self._declare(super().set_adaptation_per_cell, *args, **kwargs)

    def set_slow_inhibition(self, *args, **kwargs):
        return self._declare(super().set_slow_inhibition, *args, **kwargs)

    def set_gap_junctions(self, *args, **kwargs):
        return self._declare(super().set_gap_junctions, *args, **kwargs)

    def refresh_graph(self) -> None:
        """Call after changing brain.weight in place once the GPU holds the state."""
        self._declare(lambda: None)

    # ---- device memory
    def _buf(self, name: str, host: np.ndarray, flags: Any = None) -> Any:
        cl = self.cl
        host = np.ascontiguousarray(host)
        if host.nbytes == 0:
            host = np.zeros(1, dtype=host.dtype)
        buffer = cl.Buffer(self.ctx, cl.mem_flags.READ_WRITE | cl.mem_flags.COPY_HOST_PTR, hostbuf=host)
        self._buffers[name] = buffer
        return buffer

    def _scratch(self, name: str, nbytes: int) -> Any:
        cl = self.cl
        buffer = cl.Buffer(self.ctx, cl.mem_flags.READ_WRITE, size=max(int(nbytes), 4))
        cl.enqueue_fill_buffer(self.queue, buffer, np.uint8(0), 0, max(int(nbytes), 4))
        self._buffers[name] = buffer
        return buffer

    def _base_params(self) -> np.ndarray:
        return base_params(self, self.dmax)

    def _upload(self) -> None:
        cl = self.cl
        brain = self.brain
        n = int(brain.n)
        if len(self.graded_cells) > MAX_GRADED:
            raise ValueError(f"the GPU kernel supports at most {MAX_GRADED} graded cells")
        self._buffers = {}
        self._snapshot = {}
        # graph and declarations
        self._buf("ptr", np.asarray(brain.ptr, dtype=np.int64))
        self._buf("post", np.asarray(brain.post, dtype=np.int32))
        self._buf("weight", np.asarray(brain.weight, dtype=np.float32))
        self._buf("adapt_b_cell", self.adapt_b_cell if self.adapt_b_cell is not None else np.zeros(1, dtype=np.float32))
        self._buf("gap_cells", self.gap_cells)
        self._buf("gap_ptr", self.gap_ptr)
        self._buf("gap_post", self.gap_post)
        self._buf("gap_coef", self.gap_coef)
        gap_degree = np.diff(self.gap_ptr)
        self._buf("gap_order", gap_lane_order(self.gap_ptr))
        self._buf("gap_cell_of_edge", np.repeat(self.gap_cells, gap_degree).astype(np.int32))
        self._scratch("gap_x", 4 * len(self.gap_post))
        self._buf("slow_flag", self.slow_flag)
        self._buf("presyn_edge", self.presyn_edge if self.presyn_edge is not None else np.zeros(1, dtype=np.uint8))
        self._buf("ln_cell", self.ln_cell if self.ln_cell is not None else np.zeros(1, dtype=np.uint8))
        self._buf("graded_cells", self.graded_cells)
        self._buf("graded_flag", self.graded_flag)
        degrees = np.diff(np.asarray(brain.ptr, dtype=np.int64))[self.graded_cells] if len(self.graded_cells) else np.zeros(0, dtype=np.int64)
        self._buf("graded_off", np.concatenate(([0], np.cumsum(1 + degrees))).astype(np.int64))
        # state
        self._buf("v", brain.v); self._buf("g", brain.g); self._buf("g2", self.g2)
        self._buf("refractory", brain.refractory); self._buf("last", brain.last); self._buf("adapt", self.adapt)
        self._buf("resource", self.resource); self._buf("resource_time", self.resource_time); self._buf("gap_current", self.gap_current)
        self._buf("flags", brain.active_flag); self._buf("active", brain.active)
        self._buf("nactive", np.asarray(brain.nactive, dtype=np.int32).reshape(1))
        self._buf("queue", brain.queue); self._buf("queue_count", brain.queue_count)
        self._queue_count_host = np.array(brain.queue_count, dtype=np.int32)
        self._buf("ln_trace", self.ln_trace)
        self._buf("clock", np.asarray([brain.cursor], dtype=np.int64))
        self._drive_host = np.array(brain.previous_drive, dtype=np.float32)
        self._buf("drive", self._drive_host)
        self._buf("counts", np.zeros(n, dtype=np.int32))
        # scratch
        self._scratch("akey", 8 * n)
        head = cl.Buffer(self.ctx, cl.mem_flags.READ_WRITE, size=4 * n)
        cl.enqueue_fill_buffer(self.queue, head, np.int32(-1), 0, 4 * n)
        self._buffers["head"] = head
        for name, size in (("touched", 4), ("del_j", 4), ("del_w", 4), ("del_s", 1), ("del_e", 8), ("del_q", 4), ("nxt", 4)):
            self._scratch(name, size * self.dmax)
        conductance = self.slow_fraction > 0.0 and self.slow_conductance > 0.0
        clist = np.flatnonzero(self.g2 != 0).astype(np.int32) if conductance else np.zeros(0, dtype=np.int32)
        cflag = np.zeros(n, dtype=np.uint8); cflag[clist] = 1
        self._buf("clist", np.concatenate((clist, np.zeros(n - len(clist), dtype=np.int32))))
        self._buf("ccount", np.asarray([len(clist)], dtype=np.int32))
        self._buf("cflag", cflag)
        self._scratch("qoff", 8 * (n + 1)); self._scratch("xq", 4 * n)
        self._scratch("changed", 4 * n); self._scratch("changed_drive", 4 * n)
        self._scratch("status", 8)
        self._buf("slot_map", np.zeros(1, dtype=np.int32))
        self._buf("changed_off", np.zeros(2, dtype=np.int32))
        self._scratch("snap", 8)
        self._scratch("prof", 8 * 32)
        self._scratch("trace_log", 8 * 64); self._scratch("f_override", 4 * 64)
        self._trace_capacity = 64
        # tables (musl expf on the device, same expressions as the CPU)
        params = self._base_params()
        self._buf("params", params)
        self._buf("tables", np.zeros(TABLE_FLOATS, dtype=np.float32))
        self._buf("extra", np.asarray([self.presyn["tau_rise_ms"], self.presyn["tau_decay_ms"]], dtype=np.float32))
        self.program.init_tables(self.queue, (1024,), None, self._buffers["params"], self._buffers["tables"], self._buffers["extra"])
        tables = np.zeros(TABLE_FLOATS, dtype=np.float32)
        cl.enqueue_copy(self.queue, tables, self._buffers["tables"]).wait()
        self._er, self._ed = np.float32(tables[4096]), np.float32(tables[4097])
        for name in STATE_NAMES:
            self._snapshot[name] = cl.Buffer(self.ctx, cl.mem_flags.READ_WRITE, size=self._buffers[name].size)
        self.queue.finish()
        self._dirty = False
        self._authoritative = False

    def _download(self) -> None:
        cl = self.cl
        brain = self.brain
        pairs = ((brain.v, "v"), (brain.g, "g"), (self.g2, "g2"), (brain.refractory, "refractory"), (brain.last, "last"),
                 (self.adapt, "adapt"), (self.resource, "resource"), (self.resource_time, "resource_time"),
                 (self.gap_current, "gap_current"), (brain.active_flag, "flags"), (brain.active, "active"),
                 (brain.queue, "queue"), (brain.queue_count, "queue_count"), (self.ln_trace, "ln_trace"))
        for host, name in pairs:
            cl.enqueue_copy(self.queue, host, self._buffers[name])
        nactive = np.zeros(1, dtype=np.int32); clock = np.zeros(1, dtype=np.int64)
        cl.enqueue_copy(self.queue, nactive, self._buffers["nactive"])
        cl.enqueue_copy(self.queue, clock, self._buffers["clock"])
        cl.enqueue_copy(self.queue, self._drive_host, self._buffers["drive"])
        self.queue.finish()
        brain.nactive[0] = int(nactive[0])
        brain.cursor = int(clock[0])
        brain.drive[:] = self._drive_host
        brain.previous_drive[:] = self._drive_host
        self._authoritative = False

    def sync_to_host(self) -> None:
        """Copy the device state into brain.* and the damping arrays (the CPU layout)."""
        if self._authoritative:
            self._download()
            self._authoritative = True

    def _ensure_trace_capacity(self, steps: int) -> None:
        if steps > self._trace_capacity:
            self._scratch("trace_log", 8 * steps); self._scratch("f_override", 4 * steps)
            self._trace_capacity = steps

    def _copy_state(self, src: dict[str, Any], dst: dict[str, Any], queue_counts: np.ndarray) -> None:
        """Copy the mutable state between the live buffers and the bin-start snapshot; the delivery
        queue (slots x n ints) is copied only up to each slot's count."""
        cl = self.cl
        n = int(self.brain.n)
        for name in STATE_NAMES:
            if name == "queue":
                for slot, count in enumerate(queue_counts):
                    if count > 0:
                        cl.enqueue_copy(self.queue, dst[name], src[name], byte_count=4 * int(count), src_offset=4 * n * slot, dst_offset=4 * n * slot)
            else:
                cl.enqueue_copy(self.queue, dst[name], src[name])

    def _take_snapshot(self) -> None:
        self._snapshot_queue_counts = self._queue_count_host.copy()  # counts at the bin start
        self._copy_state(self._buffers, self._snapshot, self._snapshot_queue_counts)

    def _restore_snapshot(self) -> None:
        self._copy_state(self._snapshot, self._buffers, self._snapshot_queue_counts)
        self.cl.enqueue_fill_buffer(self.queue, self._buffers["akey"], np.uint8(0), 0, self._buffers["akey"].size)

    def _launch(self, params: np.ndarray, f_override: np.ndarray, steps: int, presyn: bool) -> tuple[np.ndarray, np.ndarray, int]:
        cl = self.cl
        b = self._buffers
        n = int(self.brain.n)
        cl.enqueue_copy(self.queue, b["params"], params)
        cl.enqueue_copy(self.queue, b["f_override"], f_override)
        self._advance(
            self.queue, (WORK_GROUP,), (WORK_GROUP,),
            b["params"], b["ptr"], b["post"], b["weight"], b["v"], b["g"], b["refractory"], b["drive"],
            b["changed"], b["changed_drive"], b["queue"], b["queue_count"], b["clock"], b["counts"],
            b["active"], b["flags"], b["nactive"], b["last"], b["resource"], b["resource_time"], b["adapt"], b["adapt_b_cell"],
            b["gap_cells"], b["gap_ptr"], b["gap_post"], b["gap_coef"], b["gap_current"],
            b["gap_order"], b["gap_cell_of_edge"], b["gap_x"],
            b["slow_flag"], b["g2"], b["presyn_edge"], b["ln_cell"], b["ln_trace"],
            b["graded_cells"], b["graded_flag"], b["graded_off"], b["tables"],
            b["akey"], b["head"], b["nxt"], b["touched"],
            b["del_j"], b["del_w"], b["del_s"], b["del_e"], b["del_q"],
            b["clist"], b["ccount"], b["cflag"],
            b["qoff"], b["xq"], b["trace_log"], b["f_override"], b["status"], b["prof"],
            np.int32(0), b["slot_map"], np.int32(0), b["changed_off"], b["snap"])
        counts = np.zeros(n, dtype=np.int32)
        status = np.zeros(2, dtype=np.int32)
        trace = np.zeros(2 * steps, dtype=np.float32)
        cl.enqueue_copy(self.queue, counts, b["counts"])
        cl.enqueue_copy(self.queue, status, b["status"])
        cl.enqueue_copy(self.queue, self._queue_count_host, b["queue_count"])
        if presyn:
            cl.enqueue_copy(self.queue, trace, b["trace_log"])
        self.queue.finish()
        return counts, trace, int(status[0])

    def step_with_current(self, external_current: np.ndarray, duration_ms: float = 5.0) -> tuple[np.ndarray, float]:
        brain = self.brain
        if not isinstance(external_current, np.ndarray) or external_current.dtype != np.float32:
            raise ValueError("external_current must be a float32 numpy array")
        if external_current.shape != (int(brain.n),) or not external_current.flags.c_contiguous:
            raise ValueError("external_current must be C-contiguous with one entry per neuron")
        if not np.isfinite(external_current).all():
            raise ValueError("external_current must be finite")
        quotient = float(duration_ms) / float(brain.dt)
        steps = int(round(quotient))
        if steps < 1 or not math.isclose(quotient, steps, rel_tol=0.0, abs_tol=1e-9):
            raise ValueError("duration_ms must be a positive exact multiple of dt")
        started = time.perf_counter()
        cl = self.cl
        if self._dirty:
            self._upload()
        self._ensure_trace_capacity(steps)
        b = self._buffers
        changed = np.flatnonzero(self._drive_host != external_current).astype(np.int32)
        if len(changed):
            cl.enqueue_copy(self.queue, b["changed"], changed)
            cl.enqueue_copy(self.queue, b["changed_drive"], np.ascontiguousarray(external_current[changed]))
        params = self._base_params()
        params["steps"] = steps
        params["nchanged"] = int(len(changed))
        cl.enqueue_copy(self.queue, b["changed_off"], np.asarray([0, len(changed)], dtype=np.int32))
        params["er"], params["ed"], params["one_minus_er"] = self._er, self._ed, np.float32(1.0) - self._er
        presyn = bool(params["presyn"][0])
        f_override = np.full(steps, np.nan, dtype=np.float32)
        verify = self.verify_powf and presyn
        if verify:
            self._take_snapshot()
        counts, trace, status = self._launch(params, f_override, steps, presyn)
        if verify:
            powf = ucrt_powf()
            for _ in range(steps + 1):
                if status != 0:
                    break
                mismatch = -1
                for t in range(steps):
                    expected = np.float32(powf(float(trace[2 * t]), 1.5))
                    self.powf_checked += 1
                    if expected.view(np.uint32) != np.float32(trace[2 * t + 1]).view(np.uint32):
                        mismatch = t
                        f_override[t] = expected
                        break
                    f_override[t] = expected
                if mismatch < 0:
                    break
                self.powf_mismatches += 1
                self.replays += 1
                f_override[mismatch + 1:] = np.nan
                self._restore_snapshot()
                counts, trace, status = self._launch(params, f_override, steps, presyn)
        if status != 0:
            self._authoritative = False
            self._dirty = True
            raise RuntimeError(f"GPU kernel aborted with status {status} (delivery scratch overflow; raise dmax)")
        self._drive_host = external_current.copy()
        self._authoritative = True
        self.bins += 1
        wall = time.perf_counter() - started
        self.kernel_wall += wall
        brain.drive[:] = external_current
        brain.counts[:] = counts
        brain.cursor += steps
        brain.total_spikes += int(counts.sum(dtype=np.int64))
        brain.sim_ms += steps * brain.dt
        return counts.copy(), wall

    def parameters(self) -> dict[str, Any]:
        result = super().parameters()
        result.update({"backend": "opencl", "device": self.device.name, "bins": self.bins, "replays": self.replays,
                       "powf_checked": self.powf_checked, "powf_mismatches": self.powf_mismatches})
        return result
