#!/usr/bin/env python3
"""Run, formally build, or replay the answer-blind Phase-4 GF decision."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.phase4_p2_gf_first_decision import (
    DEFAULT_OUTPUT_ROOT,
    DEFAULT_SPEC_PATH,
    build_formal,
    build_no_store,
    readiness,
    replay_formal,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--pair-source-scratch-root", type=Path)
    parser.add_argument("--global-source-scratch-root", type=Path)
    parser.add_argument("--inventory-source-scratch-root", type=Path)
    parser.add_argument("--kira-source-scratch-root", type=Path)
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
        required = {
            "--pair-source-scratch-root": args.pair_source_scratch_root,
            "--global-source-scratch-root": args.global_source_scratch_root,
            "--inventory-source-scratch-root": args.inventory_source_scratch_root,
            "--kira-source-scratch-root": args.kira_source_scratch_root,
        }
        missing = [name for name, value in required.items() if value is None]
        if missing:
            parser.error("this action requires " + ", ".join(missing))
        common = {
            "spec_path": args.spec,
            "pair_source_scratch_root": args.pair_source_scratch_root,
            "global_source_scratch_root": args.global_source_scratch_root,
            "inventory_source_scratch_root": args.inventory_source_scratch_root,
            "kira_source_scratch_root": args.kira_source_scratch_root,
        }
        if args.no_store:
            result = build_no_store(allow_draft=args.allow_draft, **common)
        elif args.build:
            result = build_formal(
                output_root=args.output_root,
                authorize_formal_cas=args.authorize_formal_cas,
                **common,
            )
        else:
            result = replay_formal(
                args.replay_ready,
                output_root=args.output_root,
                **common,
            )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("ok") is True else 2


if __name__ == "__main__":
    raise SystemExit(main())
