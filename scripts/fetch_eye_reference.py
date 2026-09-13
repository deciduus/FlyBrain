"""Fetch compact, pinned eyemap calibration inputs with provenance.

The Figshare release contains only microscopy volumes and archives (the smallest
is hundreds of MiB), so this fetcher deliberately retrieves the compact
derived geometry files published in the accompanying public analysis repository.
It does not establish a MaleCNS correspondence or register the eye to a body.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from urllib.request import Request, urlopen


REPOSITORY = "https://github.com/reiserlab/eyemap_T4"
COMMIT = "99d2a43123db636cedb55af9ff31a59657e7d17e"
SOURCE_RELEASE = "eyemap-t4-99d2a43123db"
BASE_URL = f"https://raw.githubusercontent.com/reiserlab/eyemap_T4/{COMMIT}"
FILES = {
    "eyemap.RData": "data/eyemap.RData",
    "microCT-20240701.RData": "data/microCT/20240701.RData",
    "lens.csv": "data/microCT/20240701_position/lens.csv",
    "cone.csv": "data/microCT/20240701_position/cone.csv",
    "proc_eyemap.R": "proc_eyemap.R",
    "LICENSE": "LICENSE",
    "README.md": "README.md",
}
EXPECTED = {
    "eyemap.RData": {
        "bytes": 182218,
        "sha256": "c3f63c69afdc3f381cdafabb1d376b8e25ec5a71bce67550ae42fcdd79cf618e",
    },
    "microCT-20240701.RData": {
        "bytes": 310361,
        "sha256": "8408447f8c5798fbc6d751de79ef4983d08c342a500c9a55b2a3b4b38d92deec",
    },
    "lens.csv": {
        "bytes": 82071,
        "sha256": "477fbef0bd60c0a340aded55770c73ddae9fb4a5baf73738bf7ea9c128599c0f",
    },
    "cone.csv": {
        "bytes": 84009,
        "sha256": "a2d1b6f5b8296e6fb6a26a7d0bdf96ccba1260923ca2a81fb0b1123f2557c355",
    },
    "proc_eyemap.R": {
        "bytes": 16098,
        "sha256": "35c0d8d48a67ea6bd11237464f01a6e87f13146e07baef7ad863ec1e8795df6d",
    },
    "LICENSE": {
        "bytes": 35149,
        "sha256": "3972dc9744f6499f0f9b2dbf76696f2ae7ad8af9b23dde66d6af86c9dfb36986",
    },
    "README.md": {
        "bytes": 966,
        "sha256": "450860e6a1291b465b8969ecc5b44c4b3ca9083df3b61313e9b19328efd03896",
    },
}
FIGSHARE = {
    "doi": "https://doi.org/10.25378/janelia.29111339.v1",
    "license": "CC BY 4.0",
    "license_url": "https://creativecommons.org/licenses/by/4.0/",
    "total_bytes": 6439185102,
    "unfetched_files": [
        {"name": "nc82 Rh3 Mil 25x 5th.lsm", "bytes": 4377161939},
        {"name": "2023110_PTA7.zip", "bytes": 642959529},
        {"name": "20240530_PTA.zip", "bytes": 719844487},
        {"name": "20240710_PTA.zip", "bytes": 699219147},
    ],
}


def digest(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(block)
    return hasher.hexdigest()


def verify(path: Path, name: str) -> None:
    expected = EXPECTED[name]
    observed_size = path.stat().st_size
    observed_hash = digest(path)
    if observed_size != expected["bytes"] or observed_hash != expected["sha256"]:
        raise ValueError(
            f"refusing {path}: expected {expected['bytes']} bytes / "
            f"{expected['sha256']}, observed {observed_size} bytes / {observed_hash}"
        )


def fetch(url: str, destination: Path, name: str) -> None:
    request = Request(url, headers={"User-Agent": "FlyBrain-eye-reference/1"})
    temporary = destination.with_suffix(destination.suffix + ".part")
    with urlopen(request, timeout=60) as response, temporary.open("wb") as output:
        while block := response.read(1024 * 1024):
            output.write(block)
    verify(temporary, name)
    temporary.replace(destination)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-root",
        type=Path,
        default=Path(".runtime/eye-reference"),
        help="directory containing source-release folders",
    )
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    destination = args.output_root / SOURCE_RELEASE
    urls = {name: f"{BASE_URL}/{source_path}" for name, source_path in FILES.items()}
    if args.dry_run:
        print(json.dumps({"destination": str(destination), "files": urls}, indent=2))
        return 0

    destination.mkdir(parents=True, exist_ok=True)
    records = []
    for name, url in urls.items():
        path = destination / name
        if not path.exists():
            fetch(url, path, name)
        verify(path, name)
        records.append(
            {
                "name": name,
                "repository_path": FILES[name],
                "url": url,
                "bytes": EXPECTED[name]["bytes"],
                "sha256": EXPECTED[name]["sha256"],
            }
        )

    manifest = {
        "schema": "flybrain.eye-reference.v1",
        "source_release": SOURCE_RELEASE,
        "repository": REPOSITORY,
        "commit": COMMIT,
        "repository_license": {
            "name": "GNU GPL v3.0",
            "spdx": "GPL-3.0-only",
            "terms": "The repository LICENSE is GPL-3.0. Commercial use is permitted under that license, with its source and copyleft obligations when conveying covered work. No separate data license was found in this repository tree.",
        },
        "figshare_source": {
            **FIGSHARE,
            "terms": "The raw whole-head dataset is CC BY 4.0: commercial reuse is permitted with required attribution and the license terms. Its microscopy volumes and archives are intentionally not downloaded here.",
        },
        "files": records,
        "scope": {
            "contains": "Derived eyemap geometry, 20240701 micro-CT coordinates, lens/cone positions, and source processing code.",
            "does_not_establish": [
                "a MaleCNS neuron-to-facet correspondence",
                "a rigid head/body registration",
                "a measured acceptance-angle or phototransduction model",
                "permission to relabel the source geometry as MaleCNS-native",
            ],
        },
    }
    (destination / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(destination / "manifest.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
