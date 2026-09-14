"""Batched GPU damped kernel: K independent brains advanced in one dispatch.

Same kernel as flybrain.damped_gpu (flybrain/native/kernel_damped.cl), launched
with one 256-lane work-group per brain. Every brain runs the whole bin (steps
ticks) inside the kernel with work-group barriers only; brains do not interact,
so no global barrier is needed and the host does one enqueue per bin. All brains
share the read-only graph (ptr, post, gap and flag arrays, tables) and have
private mutable state and a private weight array (plastic weights differ per
brain). The arithmetic and event order are those of the single-brain port, so
every brain is bit-exact with the CPU kernel run of the same brain
(tests/test_damped_gpu_batch_parity.py).

Configuration: build one brain on the CPU with configure_brain (a plain Damping)
and pass it as the template; every slot starts as a copy of its state and
weights. Per-slot differences are made with set_weights (plastic weights) and
the per-slot external current passed to step.

powf: the kernel evaluates UCRT powf(ratio, 1.5f) as ratio*sqrt(ratio) in double
and logs every tick; the host verifies each brain's 50 values against UCRT after
the bin and replays just that brain's bin (device-side snapshot taken inside the
kernel at the bin start) with the UCRT value when one differs.
"""
from __future__ import annotations

import math
import time
from typing import Any, Sequence

import numpy as np

from flybrain.damped import Damping
from flybrain.damped_gpu import (MAX_GRADED, TABLE_FLOATS, WORK_GROUP, base_params, context_and_program,
                                 gap_lane_order, opencl_device, ucrt_powf)

MODE_SNAPSHOT = 1
MODE_RESTORE = 2


def _align8(x: int) -> int:
    return (int(x) + 7) & ~7


def snapshot_layout(n: int, slots: int) -> tuple[int, dict[str, tuple[int, np.dtype, int]]]:
    """Byte layout of one brain's bin-start snapshot: the same section order as the kernel."""
    sections = [("v", np.float32, n), ("g", np.float32, n), ("g2", np.float32, n), ("refractory", np.int16, n),
                ("last", np.int64, n), ("adapt", np.float32, n), ("resource", np.float32, n), ("resource_time", np.int64, n),
                ("gap_current", np.float32, n), ("flags", np.uint8, n), ("active", np.int32, n), ("queue", np.int32, slots * n),
                ("queue_count", np.int32, slots), ("ln_trace", np.float32, 3), ("clock", np.int64, 1), ("drive", np.float32, n),
                ("clist", np.int32, n), ("cflag", np.uint8, n), ("nactive", np.int32, 1), ("ccount", np.int32, 1)]
    layout = {}
    offset = 0
    for name, dtype, count in sections:
        layout[name] = (offset, np.dtype(dtype), count)
        offset += _align8(np.dtype(dtype).itemsize * count)
    return offset, layout


class DampingGPUBatch:
    """K brains on the GPU, one work-group each, stepped together by ``step``."""

    def __init__(self, template: Damping, slots: int, *, device: Any = None, dmax: int = 1 << 20, verify_powf: bool = True) -> None:
        import pyopencl as cl
        self.cl = cl
        if slots < 1:
            raise ValueError("slots must be positive")
        if len(template.graded_cells) > MAX_GRADED:
            raise ValueError(f"the GPU kernel supports at most {MAX_GRADED} graded cells")
        self.template = template
        self.brain = template.brain
        self.K = int(slots)
        self.n = int(self.brain.n)
        self.m = int(len(self.brain.weight))
        self.dmax = int(dmax)
        self.verify_powf = bool(verify_powf)
        self.device = device if device is not None else opencl_device()
        self.ctx, self.program = context_and_program(self.device)
        self.queue = cl.CommandQueue(self.ctx)
        self._advance = cl.Kernel(self.program, "advance_bin")
        self._scatter = cl.Kernel(self.program, "scatter_weights")
        self.params = base_params(template, self.dmax)
        self.slots_count = int(self.params["slots"][0])
        self.presyn = bool(self.params["presyn"][0])
        self.bins = 0
        self.replays = 0
        self.powf_mismatches = 0
        self.powf_checked = 0
        self.kernel_wall = 0.0
        self.max_deliveries = 0
        self._buffers: dict[str, Any] = {}
        self._stride: dict[str, int] = {}  # bytes per brain for private buffers
        self._upload()

    # ---- device memory
    def _shared(self, name: str, host: np.ndarray) -> Any:
        cl = self.cl
        host = np.ascontiguousarray(host)
        if host.nbytes == 0:
            host = np.zeros(1, dtype=host.dtype)
        self._buffers[name] = cl.Buffer(self.ctx, cl.mem_flags.READ_WRITE | cl.mem_flags.COPY_HOST_PTR, hostbuf=host)
        return self._buffers[name]

    def _private(self, name: str, itemsize: int, count: int, fill: Any = None) -> Any:
        """One buffer holding K brains' copies of an array of ``count`` items, brain b at b * stride."""
        cl = self.cl
        stride = int(itemsize) * int(count)  # exact: the kernel offsets every private array by brain * count
        self._stride[name] = stride
        size = max(stride * self.K, 8)
        buffer = cl.Buffer(self.ctx, cl.mem_flags.READ_WRITE, size=size)
        if fill is not None:
            cl.enqueue_fill_buffer(self.queue, buffer, fill, 0, size)
        self._buffers[name] = buffer
        return buffer

    def _put(self, name: str, slot: int, host: np.ndarray) -> None:
        host = np.ascontiguousarray(host)
        self.cl.enqueue_copy(self.queue, self._buffers[name], host, dst_offset=slot * self._stride[name])

    def _get(self, name: str, slot: int, host: np.ndarray) -> None:
        self.cl.enqueue_copy(self.queue, host, self._buffers[name], src_offset=slot * self._stride[name])

    def _template_state(self) -> dict[str, np.ndarray]:
        t, brain, n = self.template, self.brain, self.n
        conductance = t.slow_fraction > 0.0 and t.slow_conductance > 0.0
        clist = np.flatnonzero(t.g2 != 0).astype(np.int32) if conductance else np.zeros(0, dtype=np.int32)
        cflag = np.zeros(n, dtype=np.uint8)
        cflag[clist] = 1
        return {"v": np.array(brain.v, dtype=np.float32), "g": np.array(brain.g, dtype=np.float32), "g2": np.array(t.g2, dtype=np.float32),
                "refractory": np.array(brain.refractory, dtype=np.int16), "last": np.array(brain.last, dtype=np.int64),
                "adapt": np.array(t.adapt, dtype=np.float32), "resource": np.array(t.resource, dtype=np.float32),
                "resource_time": np.array(t.resource_time, dtype=np.int64), "gap_current": np.array(t.gap_current, dtype=np.float32),
                "flags": np.array(brain.active_flag, dtype=np.uint8), "active": np.array(brain.active, dtype=np.int32),
                "nactive": np.asarray(brain.nactive, dtype=np.int32).reshape(1), "queue": np.array(brain.queue, dtype=np.int32).reshape(-1),
                "queue_count": np.array(brain.queue_count, dtype=np.int32), "ln_trace": np.array(t.ln_trace, dtype=np.float32),
                "clock": np.asarray([brain.cursor], dtype=np.int64), "drive": np.array(brain.previous_drive, dtype=np.float32),
                "clist": np.concatenate((clist, np.zeros(n - len(clist), dtype=np.int32))), "ccount": np.asarray([len(clist)], dtype=np.int32),
                "cflag": cflag}

    def _upload(self) -> None:
        cl = self.cl
        t, brain, n, K = self.template, self.brain, self.n, self.K
        # shared graph and declarations
        self._shared("ptr", np.asarray(brain.ptr, dtype=np.int64))
        self._shared("post", np.asarray(brain.post, dtype=np.int32))
        self._shared("adapt_b_cell", t.adapt_b_cell if t.adapt_b_cell is not None else np.zeros(1, dtype=np.float32))
        self._shared("gap_cells", t.gap_cells); self._shared("gap_ptr", t.gap_ptr); self._shared("gap_post", t.gap_post); self._shared("gap_coef", t.gap_coef)
        self._shared("gap_order", gap_lane_order(t.gap_ptr))
        self._shared("gap_cell_of_edge", np.repeat(t.gap_cells, np.diff(t.gap_ptr)).astype(np.int32))
        self._shared("slow_flag", t.slow_flag)
        self._shared("presyn_edge", t.presyn_edge if t.presyn_edge is not None else np.zeros(1, dtype=np.uint8))
        self._shared("ln_cell", t.ln_cell if t.ln_cell is not None else np.zeros(1, dtype=np.uint8))
        self._shared("graded_cells", t.graded_cells); self._shared("graded_flag", t.graded_flag)
        degrees = np.diff(np.asarray(brain.ptr, dtype=np.int64))[t.graded_cells] if len(t.graded_cells) else np.zeros(0, dtype=np.int64)
        self._shared("graded_off", np.concatenate(([0], np.cumsum(1 + degrees))).astype(np.int64))
        # tables
        self._shared("params", self.params)
        self._shared("tables", np.zeros(TABLE_FLOATS, dtype=np.float32))
        self._shared("extra", np.asarray([t.presyn["tau_rise_ms"], t.presyn["tau_decay_ms"]], dtype=np.float32))
        self.program.init_tables(self.queue, (1024,), None, self._buffers["params"], self._buffers["tables"], self._buffers["extra"])
        tables = np.zeros(TABLE_FLOATS, dtype=np.float32)
        cl.enqueue_copy(self.queue, tables, self._buffers["tables"]).wait()
        self.params["er"], self.params["ed"] = tables[4096], tables[4097]
        self.params["one_minus_er"] = np.float32(1.0) - np.float32(tables[4096])
        # private state, one copy of the template per slot
        self.state0 = self._template_state()
        for name, host in self.state0.items():
            self._private(name, host.dtype.itemsize, len(host))
        self._private("counts", 4, n)
        self._private("akey", 8, n, np.uint8(0))
        self._private("head", 4, n, np.int32(-1))
        for name, size in (("nxt", 4), ("touched", 4), ("del_j", 4), ("del_w", 4), ("del_s", 1), ("del_e", 8), ("del_q", 4)):
            self._private(name, size, self.dmax)
        self._private("qoff", 8, n + 1)
        self._private("xq", 4, n)
        self._private("gap_x", 4, len(t.gap_post))
        self._private("status", 4, 2, np.uint8(0))
        self._private("prof", 8, 32, np.uint8(0))
        self._trace_capacity = 0
        self._ensure_trace_capacity(64)
        self._private("weight", 4, self.m)
        self.snap_stride, self.snap_layout = snapshot_layout(n, self.slots_count)
        self.params["snap_stride"] = self.snap_stride
        if self.verify_powf and self.presyn:
            self._buffers["snap"] = cl.Buffer(self.ctx, cl.mem_flags.READ_WRITE, size=self.snap_stride * K)
        else:
            self._buffers["snap"] = cl.Buffer(self.ctx, cl.mem_flags.READ_WRITE, size=8)
        self._shared("slot_map", np.arange(K, dtype=np.int32))
        self._shared("changed_off", np.zeros(K + 1, dtype=np.int32))
        self._changed_capacity = 0
        self._ensure_changed_capacity(n)
        self._scatter_capacity = 0
        self.drive_host = np.zeros((K, n), dtype=np.float32)
        self.template_weight = np.ascontiguousarray(brain.weight, dtype=np.float32)
        for slot in range(K):
            self.reset_slot(slot)
        self.queue.finish()

    def _ensure_trace_capacity(self, steps: int) -> None:
        if steps > self._trace_capacity:
            self._private("trace_log", 4, 2 * steps)
            self._private("f_override", 4, steps)
            self._trace_capacity = steps

    def _ensure_changed_capacity(self, count: int) -> None:
        if count > self._changed_capacity:
            cl = self.cl
            self._buffers["changed"] = cl.Buffer(self.ctx, cl.mem_flags.READ_WRITE, size=4 * max(count, 1))
            self._buffers["changed_drive"] = cl.Buffer(self.ctx, cl.mem_flags.READ_WRITE, size=4 * max(count, 1))
            self._changed_capacity = count

    # ---- per-slot configuration
    def reset_slot(self, slot: int) -> None:
        """Return a slot to the template: fresh state, template weights, no pending events."""
        cl = self.cl
        self._check_slot(slot)
        for name, host in self.state0.items():
            self._put(name, slot, host)
        cl.enqueue_fill_buffer(self.queue, self._buffers["akey"], np.uint8(0), slot * self._stride["akey"], self._stride["akey"])
        cl.enqueue_fill_buffer(self.queue, self._buffers["head"], np.int32(-1), slot * self._stride["head"], self._stride["head"])
        self._put("weight", slot, self.template_weight)
        self.drive_host[slot] = self.state0["drive"]

    def set_weights(self, slot: int, edge_indices: np.ndarray, values: np.ndarray) -> None:
        """Overwrite this slot's weights on the given edges (plastic weights; the graph is shared)."""
        cl = self.cl
        self._check_slot(slot)
        idx = np.ascontiguousarray(np.asarray(edge_indices, dtype=np.int64).ravel())
        val = np.ascontiguousarray(np.asarray(values, dtype=np.float32).ravel())
        if len(idx) != len(val):
            raise ValueError("edge_indices and values must align")
        if len(idx) == 0:
            return
        if idx.min() < 0 or idx.max() >= self.m:
            raise ValueError("edge index outside the graph")
        if len(idx) > self._scatter_capacity:
            self._buffers["scatter_idx"] = cl.Buffer(self.ctx, cl.mem_flags.READ_WRITE, size=8 * len(idx))
            self._buffers["scatter_val"] = cl.Buffer(self.ctx, cl.mem_flags.READ_WRITE, size=4 * len(idx))
            self._scatter_capacity = len(idx)
        cl.enqueue_copy(self.queue, self._buffers["scatter_idx"], idx)
        cl.enqueue_copy(self.queue, self._buffers["scatter_val"], val)
        gsize = (len(idx) + WORK_GROUP - 1) // WORK_GROUP * WORK_GROUP
        self._scatter(self.queue, (gsize,), (WORK_GROUP,), self._buffers["weight"], self._buffers["scatter_idx"], self._buffers["scatter_val"],
                      np.int32(len(idx)), np.int64(slot * self.m))

    def slot_weights(self, slot: int) -> np.ndarray:
        self._check_slot(slot)
        out = np.zeros(self.m, dtype=np.float32)
        self._get("weight", slot, out)
        self.queue.finish()
        return out

    def slot_state(self, slot: int) -> dict[str, Any]:
        """The slot's state in the CPU layout (for parity checks)."""
        self._check_slot(slot)
        out = {name: np.zeros_like(host) for name, host in self.state0.items()}
        for name, host in out.items():
            self._get(name, slot, host)
        self.queue.finish()
        nactive = int(out["nactive"][0])
        return {"v": out["v"], "g": out["g"], "g2": out["g2"], "refractory": out["refractory"], "last": out["last"], "adapt": out["adapt"],
                "resource": out["resource"], "gap_current": out["gap_current"], "active_flag": out["flags"], "active": out["active"][:nactive],
                "queue_count": out["queue_count"], "ln_trace": out["ln_trace"], "clock": int(out["clock"][0]), "drive": out["drive"]}

    def _check_slot(self, slot: int) -> None:
        if not 0 <= int(slot) < self.K:
            raise ValueError("slot outside the batch")

    # ---- stepping
    def _launch(self, active: Sequence[int], mode: int) -> None:
        cl = self.cl
        b = self._buffers
        cl.enqueue_copy(self.queue, b["slot_map"], np.asarray(active, dtype=np.int32))
        self._advance(
            self.queue, (len(active) * WORK_GROUP,), (WORK_GROUP,),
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
            np.int32(0), b["slot_map"], np.int32(mode), b["changed_off"], b["snap"])

    def _read(self, slots: Sequence[int], counts: np.ndarray, rows: Sequence[int], steps: int) -> tuple[np.ndarray, np.ndarray]:
        """Counts (into the given rows of ``counts``), status (len x 2) and trace (len x 2 steps) of the given slots."""
        cl = self.cl
        b = self._buffers
        status = np.zeros((len(slots), 2), dtype=np.int32)
        trace = np.zeros((len(slots), 2 * steps), dtype=np.float32)
        for k, slot in enumerate(slots):
            self._get("counts", slot, counts[rows[k]])
            self._get("status", slot, status[k])
            if self.presyn:
                cl.enqueue_copy(self.queue, trace[k], b["trace_log"], src_offset=slot * 8 * steps)
        self.queue.finish()
        return status, trace

    def step(self, active: Sequence[int], currents: np.ndarray, duration_ms: float = 5.0) -> tuple[np.ndarray, float]:
        """Advance the given slots by one bin under per-slot currents (len(active) x n float32).
        Returns the per-slot per-cell spike counts (len(active) x n int32) and the wall time."""
        active = [int(s) for s in active]
        if len(active) == 0 or len(set(active)) != len(active):
            raise ValueError("active must be a non-empty list of distinct slots")
        for slot in active:
            self._check_slot(slot)
        if not isinstance(currents, np.ndarray) or currents.dtype != np.float32 or currents.shape != (len(active), self.n):
            raise ValueError("currents must be a float32 array of shape (len(active), n)")
        if not np.isfinite(currents).all():
            raise ValueError("currents must be finite")
        quotient = float(duration_ms) / float(self.brain.dt)
        steps = int(round(quotient))
        if steps < 1 or not math.isclose(quotient, steps, rel_tol=0.0, abs_tol=1e-9):
            raise ValueError("duration_ms must be a positive exact multiple of dt")
        started = time.perf_counter()
        cl = self.cl
        b = self._buffers
        self._ensure_trace_capacity(steps)
        # per-slot drive changes, concatenated with offsets per brain (index order within a brain)
        lengths = np.zeros(self.K, dtype=np.int64)
        pieces_i, pieces_d = [], []
        for k, slot in enumerate(active):
            changed = np.flatnonzero(self.drive_host[slot] != currents[k]).astype(np.int32)
            lengths[slot] = len(changed)
            if len(changed):
                pieces_i.append(changed)
                pieces_d.append(np.ascontiguousarray(currents[k][changed]))
        offsets = np.zeros(self.K + 1, dtype=np.int32)
        offsets[1:] = np.cumsum(lengths)
        total = int(offsets[-1])
        self._ensure_changed_capacity(total)
        if total:
            cl.enqueue_copy(self.queue, b["changed"], np.concatenate(pieces_i))
            cl.enqueue_copy(self.queue, b["changed_drive"], np.concatenate(pieces_d))
        cl.enqueue_copy(self.queue, b["changed_off"], offsets)
        params = self.params.copy()
        params["steps"] = steps
        cl.enqueue_copy(self.queue, b["params"], params)
        f_override = np.full((self.K, steps), np.nan, dtype=np.float32)
        cl.enqueue_copy(self.queue, b["f_override"], f_override)
        verify = self.verify_powf and self.presyn
        self._launch(active, MODE_SNAPSHOT if verify else 0)
        counts = np.zeros((len(active), self.n), dtype=np.int32)
        status, trace = self._read(active, counts, range(len(active)), steps)
        if verify:
            powf = ucrt_powf()
            for k, slot in enumerate(active):
                row_trace = trace[k]
                for _ in range(steps + 1):
                    if status[k, 0] != 0:
                        break
                    mismatch = -1
                    for t in range(steps):
                        expected = np.float32(powf(float(row_trace[2 * t]), 1.5))
                        self.powf_checked += 1
                        if expected.view(np.uint32) != np.float32(row_trace[2 * t + 1]).view(np.uint32):
                            mismatch = t
                            f_override[slot, t] = expected
                            break
                        f_override[slot, t] = expected
                    if mismatch < 0:
                        break
                    self.powf_mismatches += 1
                    self.replays += 1
                    f_override[slot, mismatch + 1:] = np.nan
                    cl.enqueue_copy(self.queue, b["f_override"], np.ascontiguousarray(f_override[slot]), dst_offset=slot * 4 * steps)
                    self._launch([slot], MODE_RESTORE)
                    s1, t1 = self._read([slot], counts, [k], steps)
                    status[k] = s1[0]
                    row_trace = t1[0]
        bad = np.flatnonzero(status[:, 0] != 0)
        if len(bad):
            raise RuntimeError(f"GPU kernel aborted with status {status[bad[0], 0]} on slot {active[bad[0]]} (delivery scratch overflow; raise dmax)")
        self.max_deliveries = max(self.max_deliveries, int(status[:, 1].max()))
        for k, slot in enumerate(active):
            self.drive_host[slot] = currents[k]
        self.bins += 1
        wall = time.perf_counter() - started
        self.kernel_wall += wall
        return counts, wall

    def parameters(self) -> dict[str, Any]:
        result = self.template.parameters()
        result.update({"backend": "opencl-batch", "device": self.device.name, "slots": self.K, "bins": self.bins, "replays": self.replays,
                       "powf_checked": self.powf_checked, "powf_mismatches": self.powf_mismatches, "max_deliveries": self.max_deliveries,
                       "dmax": self.dmax})
        return result
