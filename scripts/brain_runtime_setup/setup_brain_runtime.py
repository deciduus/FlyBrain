"""Reproduce the isolated pinned DOOMFLY MaleCNS neural runtime on Windows."""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import time
import urllib.request
import venv
import zipfile
from pathlib import Path


PROJECT = Path(__file__).resolve().parents[2]
RUNTIME = PROJECT / ".runtime" / "brain"
SOURCE = RUNTIME / "source"
DATA = RUNTIME / "data"
OUTPUT = PROJECT / "outputs" / "brain-setup"
COMMIT = "71ecf53d78eaffaf1a57ed7b0ccf5d458abc9f33"
ARCHIVE = {
    "name": f"doomfly-{COMMIT}.zip",
    "url": f"https://codeload.github.com/nftechie/doomfly/zip/{COMMIT}",
    "bytes": 25_670_802,
    "sha256": "4dedaf75970e0b0c9238ae7fe23fe526179950eb7d83b142995cd86a758cfa7c",
}
FILES = {
    "annotations.feather": {
        "url": "https://storage.googleapis.com/flyem-male-cns/v1.0/connectome-data/flat-connectome/body-annotations-male-cns-v1.0-minconf-0.5.feather",
        "bytes": 14_483_314,
        "sha256": "2177e246113e4cfbf1e7772ec37c6da1955ff22e8063d0b1f833101f99a9a3b2",
    },
    "neurotransmitters.feather": {
        "url": "https://storage.googleapis.com/flyem-male-cns/v1.0/connectome-data/flat-connectome/body-neurotransmitters-male-cns-v1.0.feather",
        "bytes": 43_282_834,
        "sha256": "95c9289220663abeb3409f3ad9e5a7f8a53f8093f5139d15502cd08da8879621",
    },
    "edges.feather": {
        "url": "https://storage.googleapis.com/flyem-male-cns/v1.0/connectome-data/flat-connectome/connectome-weights-male-cns-v1.0-minconf-0.5.feather",
        "bytes": 1_051_241_946,
        "sha256": "e35da783d1c686b2b58b3b87cd6a403ae43bfcfba8bff28e08ef752c1a56afc1",
    },
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _assert_runtime_child(path: Path) -> None:
    runtime = RUNTIME.resolve(strict=True)
    resolved = path.resolve(strict=False)
    if resolved == runtime:
        raise RuntimeError(f"Refusing destructive operation on runtime root: {runtime}")
    try:
        resolved.relative_to(runtime)
    except ValueError as error:
        raise RuntimeError(f"Refusing operation outside isolated brain runtime: {resolved}") from error


def _is_link_or_junction(path: Path) -> bool:
    return path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction())


def safe_rmtree(path: Path) -> None:
    """Delete only a real directory below .runtime/brain; never follow reparse points."""
    _assert_runtime_child(path)
    if not path.exists():
        return
    if _is_link_or_junction(path):
        raise RuntimeError(f"Refusing recursive delete of link or junction: {path}")
    pending = [path]
    while pending:
        directory = pending.pop()
        with os.scandir(directory) as entries:
            for entry in entries:
                item = Path(entry.path)
                if _is_link_or_junction(item):
                    raise RuntimeError(f"Refusing recursive delete because tree contains link or junction: {item}")
                if entry.is_dir(follow_symlinks=False):
                    pending.append(item)
    shutil.rmtree(path)


def safe_extract(archive: Path, destination: Path) -> None:
    _assert_runtime_child(destination)
    with zipfile.ZipFile(archive) as package:
        for member in package.infolist():
            relative = Path(member.filename.replace("\\", "/"))
            if relative.is_absolute() or ".." in relative.parts or (relative.parts and ":" in relative.parts[0]):
                raise RuntimeError(f"Unsafe path in pinned source archive: {member.filename}")
            mode = (member.external_attr >> 16) & 0xFFFF
            if stat.S_ISLNK(mode):
                raise RuntimeError(f"Symlink is not allowed in pinned source archive: {member.filename}")
            target = (destination / relative).resolve(strict=False)
            try:
                target.relative_to(destination.resolve(strict=False))
            except ValueError as error:
                raise RuntimeError(f"Archive member escapes staging directory: {member.filename}") from error
        package.extractall(destination)


def validate(path: Path, record: dict[str, object]) -> bool:
    return (
        path.is_file()
        and path.stat().st_size == record["bytes"]
        and sha256(path) == record["sha256"]
    )


def download(path: Path, record: dict[str, object]) -> None:
    if validate(path, record):
        print(f"verified cached {path.name}")
        return
    partial = path.with_suffix(path.suffix + ".partial")
    partial.unlink(missing_ok=True)
    request = urllib.request.Request(str(record["url"]), headers={"User-Agent": "FlyBrain-MaleCNS-setup/1"})
    with urllib.request.urlopen(request, timeout=60) as response, partial.open("wb") as output:
        while block := response.read(8 * 1024 * 1024):
            output.write(block)
    if not validate(partial, record):
        raise RuntimeError(f"Downloaded file failed pinned size/SHA-256 validation: {path.name}")
    partial.replace(path)
    print(f"downloaded and verified {path.name}")


def install_environment(bootstrap: Path) -> Path:
    python = RUNTIME / "venv" / "Scripts" / "python.exe"
    if not python.exists():
        subprocess.run([str(bootstrap), "-m", "venv", str(RUNTIME / "venv")], check=True)
    subprocess.run(
        [str(python), "-m", "pip", "install", "--disable-pip-version-check", "-r", str(Path(__file__).with_name("requirements.txt"))],
        check=True,
    )
    return python


def extract_source(archive: Path, rebuild: bool) -> None:
    marker = SOURCE / ".flybrain-pinned-commit"
    if SOURCE.is_dir() and marker.is_file() and marker.read_text(encoding="ascii").strip() == COMMIT and not rebuild:
        return
    staging = RUNTIME / "source.partial"
    if staging.exists():
        safe_rmtree(staging)
    safe_extract(archive, staging)
    roots = [path for path in staging.iterdir() if path.is_dir()]
    if len(roots) != 1 or not (roots[0] / "doom" / "kernel.cpp").is_file():
        raise RuntimeError("Pinned source archive has an unexpected layout")
    if SOURCE.exists():
        safe_rmtree(SOURCE)
    _assert_runtime_child(roots[0])
    _assert_runtime_child(SOURCE)
    roots[0].replace(SOURCE)
    safe_rmtree(staging)
    marker.write_text(COMMIT + "\n", encoding="ascii")


def link_data() -> None:
    target = SOURCE / "connectome_data" / "malecns_v1"
    target.mkdir(parents=True, exist_ok=True)
    for name, record in FILES.items():
        source_file, target_file = DATA / name, target / name
        if target_file.exists() and validate(target_file, record):
            continue
        target_file.unlink(missing_ok=True)
        os.link(source_file, target_file)


def run_module(python: Path, module: str) -> float:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(SOURCE)
    started = time.perf_counter()
    subprocess.run([str(python), "-m", module], cwd=SOURCE, env=env, check=True)
    return time.perf_counter() - started


def build_kernel(python: Path) -> tuple[Path, dict[str, object]]:
    zig = python.parent.parent / "Lib" / "site-packages" / "ziglang" / "zig.exe"
    source = SOURCE / "doom" / "kernel.cpp"
    output = SOURCE / "outputs" / "doom" / "libneural.dll"
    output.parent.mkdir(parents=True, exist_ok=True)
    local_cache, global_cache = RUNTIME / "zig-cache", RUNTIME / "zig-global-cache"
    local_cache.mkdir(exist_ok=True)
    global_cache.mkdir(exist_ok=True)
    env = os.environ.copy()
    env["ZIG_LOCAL_CACHE_DIR"] = str(local_cache)
    env["ZIG_GLOBAL_CACHE_DIR"] = str(global_cache)
    command = [str(zig), "c++", "-O3", "-std=c++17", "-shared", "-Wl,--export-all-symbols", str(source), "-o", str(output)]
    subprocess.run(command, env=env, check=True)
    build = {
        "kernel_source_sha256": sha256(source),
        "binary_sha256": sha256(output),
        "model_revision": "lif-r2-refractory-write-protection",
        "compile_flags": command[2:6],
        "compiler": "ziglang 0.14.1 clang-compatible C++ driver",
        "platform": "win32-x86_64",
        "upstream_commit": COMMIT,
        "equations_modified": False,
    }
    output.with_suffix(output.suffix + ".json").write_text(json.dumps(build, indent=2) + "\n", encoding="utf-8")
    ctypes.CDLL(str(output)).neural_advance
    return output, build


def smoke(python: Path, kernel: Path) -> dict[str, object]:
    code = """import json, os, time, psutil, numpy as np
from doom.native import NativeBrain
graph=os.path.join(os.environ['PYTHONPATH'],'outputs','doom','malecns_v1','graph.npz')
process=psutil.Process(); started=time.perf_counter(); brain=NativeBrain(graph); load=time.perf_counter()-started
counts,wall=brain.step(np.zeros(len(brain.retina),dtype=np.float32),1.0,sugar=False,lamina_bias=12.0)
print(json.dumps({'neurons':brain.n,'edges':int(brain.ptr[-1]),'retina_mapped':len(brain.retina),'graph_load_seconds':load,'rss_mib':process.memory_info().rss/1048576,'simulated_ms':brain.sim_ms,'kernel_wall_seconds':wall,'spikes':int(counts.sum())}))
"""
    env = os.environ.copy()
    env["PYTHONPATH"] = str(SOURCE)
    env["DOOM_KERNEL_PATH"] = str(kernel)
    result = subprocess.run([str(python), "-c", code], env=env, check=True, text=True, capture_output=True)
    return json.loads(result.stdout)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bootstrap-python", type=Path, required=True)
    parser.add_argument("--rebuild", action="store_true")
    args = parser.parse_args()
    RUNTIME.mkdir(parents=True, exist_ok=True)
    DATA.mkdir(exist_ok=True)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    download_dir = RUNTIME / "source-download"
    download_dir.mkdir(exist_ok=True)
    archive = download_dir / str(ARCHIVE["name"])
    download(archive, ARCHIVE)
    for name, record in FILES.items():
        download(DATA / name, record)
    python = install_environment(args.bootstrap_python.resolve())
    extract_source(archive, args.rebuild)
    link_data()
    normalized = SOURCE / "connectome_data" / "malecns_v1" / "normalized" / "report.json"
    graph = SOURCE / "outputs" / "doom" / "malecns_v1" / "graph.npz"
    import_seconds = run_module(python, "doom.connectome") if args.rebuild or not normalized.exists() else None
    prepare_seconds = run_module(python, "doom.prepare") if args.rebuild or not graph.exists() else None
    kernel, build = build_kernel(python)
    probe = smoke(python, kernel)
    timing_files = {
        "connectome_import_seconds": OUTPUT / "connectome-import-timing.json",
        "graph_prepare_seconds": OUTPUT / "graph-prepare-timing.json",
    }
    recorded_timings: dict[str, float | None] = {
        "connectome_import_seconds": import_seconds,
        "graph_prepare_seconds": prepare_seconds,
    }
    for key, path in timing_files.items():
        if recorded_timings[key] is None and path.is_file():
            recorded_timings[key] = float(json.loads(path.read_text(encoding="utf-8"))["wall_seconds"])
    package_code = "import importlib.metadata as m,json; print(json.dumps({n:m.version(n) for n in ['numpy','pandas','scipy','pyarrow','numba','psutil','ziglang']}))"
    versions = json.loads(subprocess.run([str(python), "-c", package_code], check=True, text=True, capture_output=True).stdout)
    manifest = {
        "status": "ready",
        "upstream": {"repository": "https://github.com/nftechie/doomfly", "commit": COMMIT, "archive": ARCHIVE},
        "male_cns": {
            "release": "v1.0",
            "license": "CC BY 4.0",
            "files": FILES,
            "import_report": json.loads(normalized.read_text(encoding="utf-8")),
        },
        "paths": {
            "python": str(python),
            "source": str(SOURCE),
            "kernel": str(kernel),
            "graph": str(graph),
            "model_manifest": str(SOURCE / "outputs" / "doom" / "malecns_v1" / "manifest.json"),
        },
        "graph_artifact": {
            "bytes": graph.stat().st_size,
            "sha256": sha256(graph),
            "neurons": probe["neurons"],
            "edges": probe["edges"],
            "synaptic_contacts": json.loads(normalized.read_text(encoding="utf-8"))["graph"]["retained_synaptic_contacts"],
        },
        "build": build,
        "versions": versions,
        "setup_timings": recorded_timings,
        "smoke": probe,
        "api": {
            "import": "from doom.native import NativeBrain",
            "construct": "NativeBrain(graph_path)",
            "step": "counts, kernel_wall_seconds = brain.step(luminance, duration_ms, sugar=False, lamina_bias=12.0)",
            "reset": "construct a fresh NativeBrain from the same graph",
            "spike_counts": "int32 array aligned to brain.ids, per step call",
        },
        "boundary": "Full retained graph with fixed approximate LIF dynamics; no game, body, learning, or calibrated sensory model.",
    }
    (OUTPUT / "setup-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest["smoke"], indent=2))


if __name__ == "__main__":
    main()
