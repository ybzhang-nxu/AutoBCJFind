#!/usr/bin/env python3
"""Build, replay, or explicitly promote the Phase-4 50-row target."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.phase4_delta_graph_source_inventory_blocker_promotion import (
    DEFAULT_FORMAL_ROOT,
    DEFAULT_SCRATCH_ROOT,
    DEFAULT_SPEC_PATH,
    build_scratch,
    discover_no_store,
    promote_formal_create_once,
    replay_scratch,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--discover-no-store", action="store_true")
    action.add_argument("--build-scratch", action="store_true")
    action.add_argument("--replay-scratch", metavar="READY_SHA256")
    action.add_argument("--promote-formal", metavar="READY_SHA256")
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--artifact-root", type=Path, default=DEFAULT_SCRATCH_ROOT)
    parser.add_argument("--formal-artifact-root", type=Path, default=DEFAULT_FORMAL_ROOT)
    parser.add_argument("--clean-replay-sha256")
    parser.add_argument("--authorize-formal-create-once", action="store_true")
    parser.add_argument("--allow-draft", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()

    if args.discover_no_store:
        result = discover_no_store(spec_path=args.spec, allow_draft=args.allow_draft)
    elif args.build_scratch:
        result = build_scratch(
            spec_path=args.spec,
            artifact_root=args.artifact_root,
            allow_draft=args.allow_draft,
        )
    elif args.replay_scratch:
        result = replay_scratch(
            args.replay_scratch,
            spec_path=args.spec,
            artifact_root=args.artifact_root,
            allow_draft=args.allow_draft,
        )
    else:
        if not args.clean_replay_sha256:
            parser.error("--promote-formal requires --clean-replay-sha256")
        result = promote_formal_create_once(
            args.promote_formal,
            args.clean_replay_sha256,
            spec_path=args.spec,
            scratch_root=args.artifact_root,
            formal_root=args.formal_artifact_root,
            authorize=args.authorize_formal_create_once,
        )
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
