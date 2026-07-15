#!/usr/bin/env python3
"""Pilot, scratch-scan, build, and replay the all-ring structural map."""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from pathlib import Path

from autobcj_minireplay.full_basis_all_ring_regular_integrand_map import (
    DEFAULT_ARTIFACT_ROOT,
    DEFAULT_DICTIONARY_ARTIFACT_ROOT,
    DEFAULT_MAP_ARTIFACT_ROOT,
    DEFAULT_SPEC_PATH,
    build_all_ring_regular_integrand_map,
    replay_all_ring_regular_integrand_map,
    run_pilot,
    run_scratch_full_scan,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pilot", action="store_true")
    mode.add_argument("--scratch-full-scan", action="store_true")
    mode.add_argument("--build", action="store_true")
    mode.add_argument("--replay-certificate")
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--artifact-root", type=Path, default=DEFAULT_ARTIFACT_ROOT)
    parser.add_argument(
        "--map-artifact-root", type=Path, default=DEFAULT_MAP_ARTIFACT_ROOT
    )
    parser.add_argument(
        "--dictionary-artifact-root",
        type=Path,
        default=DEFAULT_DICTIONARY_ARTIFACT_ROOT,
    )
    parser.add_argument("--workers", type=int)
    parser.add_argument("--channel-count", type=int, default=12)
    parser.add_argument("--no-clean-replay", action="store_true")
    return parser


def main() -> int:
    args = _parser().parse_args()
    if args.pilot:
        result = run_pilot(
            spec_path=args.spec,
            map_artifact_root=args.map_artifact_root,
        )
    elif args.scratch_full_scan:
        result = run_scratch_full_scan(
            spec_path=args.spec,
            map_artifact_root=args.map_artifact_root,
            dictionary_artifact_root=args.dictionary_artifact_root,
            workers=args.workers,
            channel_count=args.channel_count,
        )
    elif args.build:
        result = build_all_ring_regular_integrand_map(
            spec_path=args.spec,
            artifact_root=args.artifact_root,
            map_artifact_root=args.map_artifact_root,
            dictionary_artifact_root=args.dictionary_artifact_root,
            workers=args.workers,
            clean_replay=not args.no_clean_replay,
        )
        result = asdict(result)
    else:
        result = replay_all_ring_regular_integrand_map(
            args.replay_certificate,
            spec_path=args.spec,
            artifact_root=args.artifact_root,
            map_artifact_root=args.map_artifact_root,
            dictionary_artifact_root=args.dictionary_artifact_root,
            workers=args.workers,
        )
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
