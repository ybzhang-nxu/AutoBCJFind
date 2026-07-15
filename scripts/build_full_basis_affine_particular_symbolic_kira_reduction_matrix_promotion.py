#!/usr/bin/env python3
"""Build or replay the live successor proof for the v1 affine Kira matrix."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.full_basis_affine_particular_symbolic_kira_reduction_matrix_promotion import (
    DEFAULT_OUTPUT_ROOT,
    DEFAULT_SPEC_PATH,
    build_no_store,
    build_promotion,
    readiness,
    replay_promotion,
)


ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Run the public v1 strict replay and independently promote exactly "
            "the three narrow affine-matrix claims."
        )
    )
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument(
        "--v1-artifact-root",
        type=Path,
        default=ROOT
        / "artifacts/full-basis-affine-particular-symbolic-kira-reduction-matrix",
    )
    parser.add_argument(
        "--profile-matrix-root",
        type=Path,
        default=ROOT
        / "artifacts/full-basis-affine-particular-physical-helicity-profile-matrix-promotion",
    )
    parser.add_argument(
        "--particular-promotion-root",
        type=Path,
        default=ROOT / "artifacts/full-basis-affine-particular-support-promotion",
    )
    parser.add_argument(
        "--particular-p-lsz-root",
        type=Path,
        default=ROOT / "artifacts/full-basis-affine-particular-p-lsz-projection",
    )
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT_ROOT)
    parser.add_argument("--authorize-formal-cas", action="store_true")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--status", action="store_true")
    action.add_argument("--no-store", action="store_true")
    action.add_argument("--build", action="store_true")
    action.add_argument("--replay-ready", metavar="SHA256")
    args = parser.parse_args()

    if args.status:
        result = readiness(args.spec)
    else:
        common = {
            "spec_path": args.spec,
            "v1_artifact_root": args.v1_artifact_root,
            "profile_matrix_root": args.profile_matrix_root,
            "particular_promotion_root": args.particular_promotion_root,
            "particular_p_lsz_root": args.particular_p_lsz_root,
        }
        if args.no_store:
            result = build_no_store(**common)
        elif args.build:
            result = build_promotion(
                output_root=args.output_root,
                authorize_formal_cas=args.authorize_formal_cas,
                **common,
            )
        else:
            result = replay_promotion(
                args.replay_ready,
                output_root=args.output_root,
                **common,
            )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("ok") is True else 2


if __name__ == "__main__":
    raise SystemExit(main())
