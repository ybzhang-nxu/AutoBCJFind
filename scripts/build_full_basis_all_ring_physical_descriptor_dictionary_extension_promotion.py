#!/usr/bin/env python3
"""Build or replay the all-ring descriptor-extension promotion certificate."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.full_basis_all_ring_physical_descriptor_dictionary_extension_promotion import (
    DEFAULT_ARTIFACT_ROOT,
    DEFAULT_EXTENSION_ARTIFACT_ROOT,
    DEFAULT_SPEC_PATH,
    build_promotion,
    replay_promotion,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--build", action="store_true")
    mode.add_argument("--replay-promotion")
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--artifact-root", type=Path, default=DEFAULT_ARTIFACT_ROOT)
    parser.add_argument(
        "--extension-artifact-root",
        type=Path,
        default=DEFAULT_EXTENSION_ARTIFACT_ROOT,
    )
    parser.add_argument("--no-clean-replay", action="store_true")
    parser.add_argument(
        "--audit-workers",
        type=int,
        default=None,
        help="parallel chunk-audit workers (defaults to the non-scientific StageSpec tuning)",
    )
    return parser


def main() -> int:
    args = _parser().parse_args()
    if args.build:
        result = build_promotion(
            spec_path=args.spec,
            artifact_root=args.artifact_root,
            extension_artifact_root=args.extension_artifact_root,
            clean_replay=not args.no_clean_replay,
            audit_workers=args.audit_workers,
        )
    else:
        result = replay_promotion(
            args.replay_promotion,
            spec_path=args.spec,
            artifact_root=args.artifact_root,
            extension_artifact_root=args.extension_artifact_root,
            audit_workers=args.audit_workers,
        )
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
