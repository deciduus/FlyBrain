"""Run a short, recorded full-MaleCNS NativeBrain observation experiment."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from flybrain.brain_probe import ProbeConfig, run_probe


def parser() -> argparse.ArgumentParser:
    default_source = PROJECT_ROOT / ".runtime" / "brain" / "source"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, default=default_source)
    parser.add_argument(
        "--graph-path",
        type=Path,
        default=default_source / "outputs" / "doom" / "malecns_v1" / "graph.npz",
    )
    parser.add_argument(
        "--kernel-path",
        type=Path,
        default=default_source / "outputs" / "doom" / "libneural.dll",
        help="Pinned Windows kernel; the runner sets DOOM_KERNEL_PATH explicitly.",
    )
    parser.add_argument("--output-root", type=Path, default=PROJECT_ROOT / "outputs" / "brain-probe")
    parser.add_argument(
        "--manifest-path",
        type=Path,
        default=PROJECT_ROOT / "outputs" / "brain-setup" / "setup-manifest.json",
        help="Pinned runtime setup provenance manifest.",
    )
    parser.add_argument(
        "--retina-sides-json",
        type=Path,
        default=PROJECT_ROOT / "outputs" / "brain-setup" / "retina-root-sides.json",
        help="Needed only when NativeBrain does not expose annotation rootSide values.",
    )
    parser.add_argument(
        "--annotations-path",
        type=Path,
        default=PROJECT_ROOT / ".runtime" / "brain" / "data" / "annotations.feather",
        help="Source annotations with bodyId and rootSide; used unless NativeBrain exposes sides.",
    )
    parser.add_argument("--left-side", default="L", help="Verified source-annotation rootSide value for left retina.")
    parser.add_argument("--right-side", default="R", help="Verified source-annotation rootSide value for right retina.")
    parser.add_argument("--duration-ms", type=float, default=5.0, help="Simulated duration of each native step.")
    parser.add_argument("--steps", type=int, default=20, help="Short recorded steps per condition.")
    parser.add_argument("--background-luminance", type=float, default=0.0)
    parser.add_argument("--pulse-luminance", type=float, default=1.0)
    parser.add_argument("--lamina-bias", type=float, default=12.0)
    parser.add_argument("--sugar", action="store_true", help="Pass the native sugar boolean equally to all conditions.")
    return parser


def main() -> int:
    args = parser().parse_args()
    config = ProbeConfig(
        graph_path=str(args.graph_path),
        source_root=str(args.source_root),
        kernel_path=str(args.kernel_path),
        output_root=str(args.output_root),
        duration_ms=args.duration_ms,
        steps=args.steps,
        background_luminance=args.background_luminance,
        pulse_luminance=args.pulse_luminance,
        lamina_bias=args.lamina_bias,
        sugar=args.sugar,
        left_side=args.left_side,
        right_side=args.right_side,
        retina_sides_json=str(args.retina_sides_json) if args.retina_sides_json else None,
        annotations_path=str(args.annotations_path) if args.annotations_path else None,
        manifest_path=str(args.manifest_path) if args.manifest_path else None,
    )
    try:
        run_dir = run_probe(config)
    except Exception as error:
        print(f"brain probe failed: {error}", file=sys.stderr)
        return 1
    print(f"recorded MaleCNS probe: {run_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
