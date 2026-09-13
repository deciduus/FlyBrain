"""Fresh-process continuation probe for the fixed native neural engine.

The probe uses a predeclared changing luminance schedule, saves after a prefix
with pending delayed events, then resumes the checkpoint in a separate process.
The uninterrupted suffix and restored suffix are compared by exact hashes of
counts and every mutable native state array.  No body, decoder, reward, or
learning state is involved.
"""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import uuid
from typing import Any

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
STATE_ARRAYS = (
    "v", "g", "refractory", "drive", "previous_drive", "queue",
    "queue_count", "counts", "luminance", "active", "active_flag",
    "nactive", "last",
)


def digest(value: Any) -> str:
    array = np.ascontiguousarray(np.asarray(value))
    result = hashlib.sha256()
    result.update(array.dtype.str.encode("ascii"))
    result.update(json.dumps(list(array.shape), separators=(",", ":")).encode("ascii"))
    result.update(array.tobytes(order="C"))
    return result.hexdigest()


def file_sha256(path: Path) -> str:
    result = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def schedule() -> list[tuple[float, bool]]:
    # Frozen before execution: changing luminance frames are engine inputs, not
    # a fitted or learned stimulus schedule. Sugar/reward input stays off.
    return [(0.0, False), (1.0, False), (0.2, False), (0.8, False),
            (0.05, False), (0.65, False), (0.35, False), (1.0, False)]


def state_digests(brain: Any) -> dict[str, str]:
    result = {name: digest(getattr(brain, name)) for name in STATE_ARRAYS}
    result.update({
        "cursor": digest(np.asarray([brain.cursor], dtype=np.int64)),
        "sim_ms": digest(np.asarray([brain.sim_ms], dtype=np.float64)),
        "total_spikes": digest(np.asarray([brain.total_spikes], dtype=np.int64)),
    })
    return result


def load_native(source_root: Path, graph: Path):
    import sys as _sys
    if str(source_root) not in _sys.path:
        _sys.path.insert(0, str(source_root))
    os.environ["DOOM_KERNEL_PATH"] = str((source_root / "outputs" / "doom" / "libneural.dll").resolve())
    from doom.native import NativeBrain
    return NativeBrain(str(graph))


def run_child(mode: str, source_root: Path, graph: Path, checkpoint: Path, record: Path,
              reference: Path | None = None) -> dict[str, Any]:
    from flybrain.neural_checkpoint import checkpoint_identity, load_checkpoint, save_checkpoint

    brain = load_native(source_root, graph)
    identity = checkpoint_identity(brain)
    artifact_hashes = {
        "engine_py": file_sha256(source_root / "doom" / "engine.py"),
        "native_py": file_sha256(source_root / "doom" / "native.py"),
        "kernel_cpp": file_sha256(source_root / "doom" / "kernel.cpp"),
        "checkpoint_py": file_sha256(ROOT / "flybrain" / "neural_checkpoint.py"),
        "probe_py": file_sha256(Path(__file__).resolve()),
    }
    graph_summary = {
        "neurons": int(brain.n),
        "edges": int(len(brain.post)),
        "retina": int(len(brain.retina)),
    }
    input_schedule = [
        {"level": float(level), "sugar": bool(sugar),
         "retina_input_sha256": digest(np.full(len(brain.retina), level, dtype=np.float32))}
        for level, sugar in schedule()
    ]
    if mode == "capture":
        prefix = schedule()
        for level, sugar in prefix:
            brain.step(np.full(len(brain.retina), level, dtype=np.float32), 5.0,
                       sugar=sugar, lamina_bias=12.0)
        pending_slots = int(np.count_nonzero(brain.queue_count))
        if pending_slots <= 0:
            raise RuntimeError("fixed checkpoint schedule left no pending delayed events")
        save_checkpoint(brain, checkpoint)
        suffix_records = []
        for level, sugar in schedule()[::-1]:
            counts, _ = brain.step(np.full(len(brain.retina), level, dtype=np.float32), 5.0,
                                   sugar=sugar, lamina_bias=12.0)
            suffix_records.append({
                "counts_sha256": digest(counts),
                "counts_total": int(counts.sum()),
                "sim_ms": float(brain.sim_ms),
            })
        payload = {
            "mode": "capture",
            "pid": os.getpid(),
            "pending_queue_slots": pending_slots,
            "checkpoint": str(checkpoint),
            "suffix": suffix_records,
            "final_state": state_digests(brain),
            "graph": str(graph),
            "graph_summary": graph_summary,
            "identity": identity,
            "artifact_hashes": artifact_hashes,
            "input_schedule": input_schedule,
        }
        record.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        return payload
    if mode != "resume":
        raise ValueError(f"unknown child mode: {mode}")
    if reference is None:
        raise ValueError("resume child requires a capture reference")
    reference_data = json.loads(reference.read_text(encoding="utf-8"))
    load_checkpoint(brain, checkpoint)
    suffix_records = []
    for level, sugar in schedule()[::-1]:
        counts, _ = brain.step(np.full(len(brain.retina), level, dtype=np.float32), 5.0,
                               sugar=sugar, lamina_bias=12.0)
        suffix_records.append({
            "counts_sha256": digest(counts),
            "counts_total": int(counts.sum()),
            "sim_ms": float(brain.sim_ms),
        })
    if suffix_records != reference_data["suffix"]:
        raise AssertionError("restored suffix counts or neural clock differs from uninterrupted run")
    restored_state = state_digests(brain)
    if restored_state != reference_data["final_state"]:
        raise AssertionError("restored final native state differs from uninterrupted run")
    payload = {"mode": "resume", "pid": os.getpid(), "exact_suffix_match": True,
               "final_state": restored_state, "suffix": suffix_records,
               "graph_summary": graph_summary, "identity": identity,
               "artifact_hashes": artifact_hashes, "input_schedule": input_schedule}
    record.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return payload


def run(args: argparse.Namespace) -> dict[str, Any]:
    source_root = Path(args.source_root).resolve()
    graph = Path(args.graph).resolve() if args.graph else source_root / "outputs" / "doom" / "malecns_v1" / "graph.npz"
    if not graph.is_file():
        raise FileNotFoundError(f"graph not found: {graph}")
    if args.output:
        run_dir = Path(args.output).resolve()
        if run_dir.exists():
            raise FileExistsError(f"output run directory already exists: {run_dir}")
    else:
        run_dir = ROOT / "outputs" / "neural-checkpoint" / (
            datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ") + "-" + uuid.uuid4().hex[:8]
        )
    run_dir.mkdir(parents=True, exist_ok=False)
    checkpoint = run_dir / "checkpoint.npz"
    capture_record = run_dir / "capture.json"
    resume_record = run_dir / "resume.json"
    result_path = run_dir / "result.json"
    failure_path = run_dir / "failure.json"
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT) + os.pathsep + str(source_root) + os.pathsep + env.get("PYTHONPATH", "")
    env["DOOM_KERNEL_PATH"] = str((source_root / "outputs" / "doom" / "libneural.dll").resolve())
    common = [sys.executable, str(Path(__file__).resolve()), "--child"]
    try:
        capture = subprocess.run(common + ["capture", "--source-root", str(source_root), "--graph", str(graph),
                                           "--checkpoint", str(checkpoint), "--record", str(capture_record)],
                                 env=env, capture_output=True, text=True, check=False)
        if capture.returncode:
            raise RuntimeError(f"capture child failed ({capture.returncode}): {capture.stderr[-4000:]}")
        resume = subprocess.run(common + ["resume", "--source-root", str(source_root), "--graph", str(graph),
                                          "--checkpoint", str(checkpoint), "--record", str(resume_record),
                                          "--reference", str(capture_record)],
                                env=env, capture_output=True, text=True, check=False)
        if resume.returncode:
            raise RuntimeError(f"resume child failed ({resume.returncode}): {resume.stderr[-4000:]}")
        capture_payload = json.loads(capture_record.read_text(encoding="utf-8"))
        resume_payload = json.loads(resume_record.read_text(encoding="utf-8")) if resume_record.exists() else None
        if not isinstance(resume_payload, dict):
            raise AssertionError("resume child did not leave a result record")
        if len({os.getpid(), int(capture_payload.get("pid", -1)), int(resume_payload.get("pid", -1))}) != 3:
            raise AssertionError("parent, capture, and resume processes were not distinct")
        if capture_payload.get("identity") != resume_payload.get("identity"):
            raise AssertionError("capture and resume NativeBrain identities differ")
        if capture_payload.get("artifact_hashes") != resume_payload.get("artifact_hashes"):
            raise AssertionError("capture and resume source artifacts differ")
        if capture_payload.get("graph_summary") != resume_payload.get("graph_summary"):
            raise AssertionError("capture and resume graph summaries differ")
        if capture_payload.get("input_schedule") != resume_payload.get("input_schedule"):
            raise AssertionError("capture and resume input schedules differ")
        result = {"status": "pass", "fresh_process": True, "parent_pid": os.getpid(), "graph": str(graph),
                  "capture": capture_payload, "resume": resume_payload,
                  "checkpoint_path": str(checkpoint),
                  "checkpoint_file_sha256": file_sha256(checkpoint),
                  "checkpoint_byte_digest": digest(np.frombuffer(checkpoint.read_bytes(), dtype=np.uint8))}
        result_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        return result
    except Exception as error:
        failure_path.write_text(json.dumps({"status": "failed", "parent_pid": os.getpid(),
                                             "error": str(error)}, indent=2) + "\n", encoding="utf-8")
        raise


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-root", default=str(ROOT / ".runtime" / "brain" / "source"))
    parser.add_argument("--graph", default=None)
    parser.add_argument("--output", default=None, help="New immutable run directory; default creates a timestamped directory")
    parser.add_argument("--child", nargs="?", choices=("capture", "resume"), default=None)
    parser.add_argument("--checkpoint", default=None)
    parser.add_argument("--record", default=None)
    parser.add_argument("--reference", default=None)
    args = parser.parse_args()
    if args.child:
        if not args.checkpoint or not args.record:
            parser.error("child mode requires --checkpoint and --record")
        result = run_child(args.child, Path(args.source_root).resolve(), Path(args.graph).resolve(),
                           Path(args.checkpoint), Path(args.record),
                           Path(args.reference) if args.reference else None)
    else:
        result = run(args)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
