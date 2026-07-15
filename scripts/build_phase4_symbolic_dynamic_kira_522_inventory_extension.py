#!/usr/bin/env python3
"""Discover, build, or clean-replay the scratch-only Phase-4 522 Kira table."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.phase4_symbolic_dynamic_kira_522_inventory_extension import (
    DEFAULT_SCRATCH_ROOT,
    DEFAULT_SPEC_PATH,
    FreshPointInputDenominatorBlocker,
    build_scratch,
    discover_no_store,
    replay_scratch,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--discover-no-store", action="store_true")
    action.add_argument("--build-scratch", action="store_true")
    action.add_argument("--replay-scratch", metavar="CERTIFICATE_SHA256")
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--artifact-root", type=Path, default=DEFAULT_SCRATCH_ROOT)
    parser.add_argument("--allow-draft", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()

    try:
        if args.discover_no_store:
            result = discover_no_store(spec_path=args.spec, allow_draft=args.allow_draft)
        elif args.build_scratch:
            result = build_scratch(
                spec_path=args.spec,
                artifact_root=args.artifact_root,
                allow_draft=args.allow_draft,
            )
        else:
            result = replay_scratch(
                args.replay_scratch,
                spec_path=args.spec,
                artifact_root=args.artifact_root,
                allow_draft=args.allow_draft,
            )
    except FreshPointInputDenominatorBlocker as blocker:
        print(json.dumps(blocker.evidence, sort_keys=True))
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
