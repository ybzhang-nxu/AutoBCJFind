#!/usr/bin/env python3
"""Freeze-gated build/replay/status CLI for the draft or registered H3/H4 target."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.phase3_h3_h4_bdk_mixed_sign_path_target import (
    build_target_only,
    pilot_target_cell_no_store,
    readiness,
    replay_target,
    validate_euclidean_predecessors,
    validate_synthetic_branch_transports,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--status", action="store_true", help="exact 12-point readiness audit")
    action.add_argument(
        "--validate-euclidean",
        action="store_true",
        help="reproduce frozen Gate1b/q5 target values without writing artifacts",
    )
    action.add_argument(
        "--validate-synthetic-branches",
        action="store_true",
        help="run log and dilog path-versus-endpoint negative controls",
    )
    action.add_argument(
        "--pilot-cell",
        nargs="?",
        const=0,
        type=int,
        metavar="ORDINAL",
        help="evaluate one of the 48 frozen target cells in no-store mode",
    )
    action.add_argument(
        "--build-target-only",
        action="store_true",
        help="compute all 48 target cells and write the root-last formal bundle",
    )
    action.add_argument(
        "--replay-target",
        metavar="CERT",
        help="freshly recompute all 48 cells and append/verify the clean root",
    )
    parser.add_argument("--freeze-manifest-root")
    parser.add_argument("--workers", type=int, default=12)
    parser.add_argument("--bits", type=int, default=192)
    parser.add_argument("--repeat-bits", type=int, default=224)
    parser.add_argument("--goal-bits", type=int, default=150)
    parser.add_argument(
        "--artifact-root",
        type=Path,
        default=Path("artifacts/phase3-h3-h4-bdk-mixed-sign-path-target"),
    )
    parser.add_argument(
        "--finite-artifact-root",
        type=Path,
        default=Path("artifacts/phase3-h3-h4-finite-candidate-assembly"),
    )
    args = parser.parse_args()
    if args.status:
        result = readiness(allow_draft=True)
    elif args.validate_euclidean:
        result = validate_euclidean_predecessors(bits=args.bits, goal_bits=args.goal_bits)
    elif args.validate_synthetic_branches:
        result = validate_synthetic_branch_transports(bits=args.bits, goal_bits=args.goal_bits)
    elif args.pilot_cell is not None:
        if args.freeze_manifest_root is None:
            parser.error("--pilot-cell requires --freeze-manifest-root")
        result = pilot_target_cell_no_store(
            args.freeze_manifest_root,
            cell_ordinal=args.pilot_cell,
            finite_artifact_root=args.finite_artifact_root,
            bits=args.bits,
            repeat_bits=args.repeat_bits,
            goal_bits=args.goal_bits,
        )
    elif args.build_target_only:
        if args.freeze_manifest_root is None:
            parser.error("--build-target-only requires --freeze-manifest-root")
        if args.goal_bits != 150:
            parser.error("--build-target-only is frozen to --goal-bits 150")
        result = build_target_only(
            args.freeze_manifest_root,
            finite_artifact_root=args.finite_artifact_root,
            artifact_root=args.artifact_root,
            workers=args.workers,
            bits=args.bits,
            repeat_bits=args.repeat_bits,
        )
    else:
        result = replay_target(
            args.replay_target,
            finite_artifact_root=args.finite_artifact_root,
            artifact_root=args.artifact_root,
            workers=args.workers,
        )
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
