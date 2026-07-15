#!/usr/bin/env python3
"""Pilot and gated scratch entry points for the all-ring dictionary extension."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.full_basis_all_ring_physical_descriptor_dictionary_extension import (
    DEFAULT_ALL_RING_ARTIFACT_ROOT,
    DEFAULT_ARTIFACT_ROOT,
    DEFAULT_BASE_DICTIONARY_ARTIFACT_ROOT,
    DEFAULT_MAP_ARTIFACT_ROOT,
    DEFAULT_R_EXTENSION_ARTIFACT_ROOT,
    DEFAULT_SPEC_PATH,
    build_full_basis_all_ring_physical_descriptor_dictionary_extension,
    replay_full_basis_all_ring_physical_descriptor_dictionary_extension,
    run_pilot,
    run_scratch_full_scan,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pilot", action="store_true")
    mode.add_argument("--scratch-full-scan", action="store_true")
    mode.add_argument("--build", action="store_true")
    mode.add_argument("--replay-extension")
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--artifact-root", type=Path, default=DEFAULT_ARTIFACT_ROOT)
    parser.add_argument(
        "--all-ring-artifact-root", type=Path, default=DEFAULT_ALL_RING_ARTIFACT_ROOT
    )
    parser.add_argument(
        "--map-artifact-root", type=Path, default=DEFAULT_MAP_ARTIFACT_ROOT
    )
    parser.add_argument(
        "--base-dictionary-artifact-root",
        type=Path,
        default=DEFAULT_BASE_DICTIONARY_ARTIFACT_ROOT,
    )
    parser.add_argument(
        "--R-extension-artifact-root",
        type=Path,
        default=DEFAULT_R_EXTENSION_ARTIFACT_ROOT,
    )
    parser.add_argument("--workers", type=int)
    parser.add_argument("--chunk-workers", type=int)
    parser.add_argument("--no-clean-replay", action="store_true")
    return parser


def main() -> int:
    args = _parser().parse_args()
    if args.pilot:
        result = run_pilot(
            spec_path=args.spec,
            all_ring_artifact_root=args.all_ring_artifact_root,
            map_artifact_root=args.map_artifact_root,
            workers=args.workers,
        )
    elif args.scratch_full_scan:
        result = run_scratch_full_scan(
            spec_path=args.spec,
            all_ring_artifact_root=args.all_ring_artifact_root,
            map_artifact_root=args.map_artifact_root,
            base_dictionary_artifact_root=args.base_dictionary_artifact_root,
            R_extension_artifact_root=args.R_extension_artifact_root,
            workers=args.workers,
            chunk_workers=args.chunk_workers,
        )
    elif args.build:
        result = build_full_basis_all_ring_physical_descriptor_dictionary_extension(
            spec_path=args.spec,
            artifact_root=args.artifact_root,
            all_ring_artifact_root=args.all_ring_artifact_root,
            map_artifact_root=args.map_artifact_root,
            base_dictionary_artifact_root=args.base_dictionary_artifact_root,
            R_extension_artifact_root=args.R_extension_artifact_root,
            workers=args.workers,
            chunk_workers=args.chunk_workers,
            clean_replay=not args.no_clean_replay,
        )
    else:
        result = replay_full_basis_all_ring_physical_descriptor_dictionary_extension(
            args.replay_extension,
            spec_path=args.spec,
            artifact_root=args.artifact_root,
            all_ring_artifact_root=args.all_ring_artifact_root,
            map_artifact_root=args.map_artifact_root,
            base_dictionary_artifact_root=args.base_dictionary_artifact_root,
            R_extension_artifact_root=args.R_extension_artifact_root,
            workers=args.workers,
            chunk_workers=args.chunk_workers,
        )
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
