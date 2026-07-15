#!/usr/bin/env python3
"""Discover, build, or replay the root-last global-difference LSZ promotion."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.phase4_b6_reference_pair_promotion import (
    DEFAULT_OUTPUT_ROOT as DEFAULT_PAIR_FORMAL_ROOT,
)
from autobcj_minireplay.phase4_global_difference_lsz_promotion import (
    DEFAULT_OUTPUT_ROOT,
    DEFAULT_SPEC_PATH,
    build_no_store,
    build_promotion,
    readiness,
    replay_promotion,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--source-scratch-root", type=Path)
    parser.add_argument("--pair-source-scratch-root", type=Path)
    parser.add_argument(
        "--pair-formal-root", type=Path, default=DEFAULT_PAIR_FORMAL_ROOT
    )
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT_ROOT)
    parser.add_argument("--authorize-formal-cas", action="store_true")
    parser.add_argument("--allow-draft", action="store_true", help=argparse.SUPPRESS)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--status", action="store_true")
    action.add_argument("--no-store", action="store_true")
    action.add_argument("--build", action="store_true")
    action.add_argument("--replay-ready", metavar="SHA256")
    args = parser.parse_args()

    if args.status:
        result = readiness(args.spec)
    else:
        if args.source_scratch_root is None or args.pair_source_scratch_root is None:
            parser.error(
                "this action requires --source-scratch-root and "
                "--pair-source-scratch-root"
            )
        common = {
            "spec_path": args.spec,
            "source_scratch_root": args.source_scratch_root,
            "pair_source_scratch_root": args.pair_source_scratch_root,
            "pair_formal_root": args.pair_formal_root,
        }
        if args.no_store:
            result = build_no_store(allow_draft=args.allow_draft, **common)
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
