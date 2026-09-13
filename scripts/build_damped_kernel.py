"""Build the FlyBrain damped kernel with the same compiler and flags as the pinned one.

Run in .runtime/brain/venv. Output goes to .runtime/brain/flybrain-native/ (ignored)
with a JSON record binding the binary to its exact source hash.
"""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "flybrain/native/kernel_damped.cpp"
OUTPUT = ROOT / ".runtime/brain/flybrain-native/libneural_damped.dll"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default=str(OUTPUT),
                        help="Binary destination; the JSON build record is written next to it")
    args = parser.parse_args()
    output = Path(args.output).resolve()
    zig = Path(sys.executable).parent.parent / "Lib" / "site-packages" / "ziglang" / "zig.exe"
    if not zig.is_file():
        raise FileNotFoundError(f"ziglang compiler not found at {zig}")
    output.parent.mkdir(parents=True, exist_ok=True)
    runtime = ROOT / ".runtime"
    env = os.environ.copy()
    env["ZIG_LOCAL_CACHE_DIR"] = str(runtime / "zig-cache")
    env["ZIG_GLOBAL_CACHE_DIR"] = str(runtime / "zig-global-cache")
    partial = output.with_suffix(".dll.partial")
    command = [str(zig), "c++", "-O3", "-std=c++17", "-shared", "-Wl,--export-all-symbols", str(SOURCE), "-o", str(partial)]
    subprocess.run(command, env=env, check=True)
    record = {"kernel_source_sha256": sha256(SOURCE), "binary_sha256": sha256(partial),
              "model_revision": "lif-r2-plus-universal-damping-v1", "compile_flags": command[2:6],
              "compiler": "ziglang clang-compatible C++ driver", "platform": "win32-x86_64",
              "spec": "docs/research/2026-09-13-damping-spec.md"}
    partial.replace(output)
    output.with_suffix(".dll.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    ctypes.CDLL(str(output)).neural_advance_damped
    print(json.dumps(record))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
