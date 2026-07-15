#!/usr/bin/env python3
"""Audit or run the matrix-first affine-particular symbolic-Kira stage."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.full_basis_affine_particular_symbolic_kira_reduction_matrix import (
    DEFAULT_OUTPUT_ROOT,
    DEFAULT_SPEC_PATH,
    build_formal,
    build_no_store,
    readiness,
    replay_formal,
)


ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Verify every affine-matrix/promotion/P_LSZ root before "
            "opening the frozen symbolic Kira table."
        )
    )
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument(
        "--profile-matrix-root",
        type=Path,
        default=ROOT
        / "artifacts/full-basis-affine-particular-physical-helicity-profile-matrix",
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
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--status", action="store_true")
    action.add_argument("--no-store", action="store_true")
    action.add_argument("--build-formal", action="store_true")
    action.add_argument("--replay-matrix", metavar="SHA256")
    parser.add_argument("--authorize-formal-cas", action="store_true")
    parser.add_argument("--store-clean-replay", action="store_true")
    args = parser.parse_args()

    if args.status:
        result = readiness(args.spec)
    else:
        common = {
            "spec_path": args.spec,
            "profile_matrix_root": args.profile_matrix_root,
            "particular_promotion_root": args.particular_promotion_root,
            "particular_p_lsz_root": args.particular_p_lsz_root,
        }
        if args.no_store:
            result = build_no_store(**common)
        elif args.build_formal:
            result = build_formal(
                output_root=args.output_root,
                authorize_formal_cas=args.authorize_formal_cas,
                **common,
            )
        else:
            result = replay_formal(
                args.replay_matrix,
                output_root=args.output_root,
                store_clean_replay=args.store_clean_replay,
                authorize_formal_cas=args.authorize_formal_cas,
                **common,
            )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("ok") is True else 2


if __name__ == "__main__":
    raise SystemExit(main())
