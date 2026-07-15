#!/usr/bin/env python3
"""Build or replay the scratch-only Phase-4 B6 reference-pair prerequisite."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from autobcj_minireplay.phase4_b6_reference_pair import (
    DEFAULT_ARTIFACT_ROOT,
    DEFAULT_SPEC_PATH,
    build_pair_scratch,
    discover_no_store,
    freeze_pretarget_to_cas,
    replay_pair_scratch,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--discover-no-store", action="store_true")
    action.add_argument("--build-scratch", action="store_true")
    action.add_argument("--replay-scratch", metavar="CERTIFICATE_SHA256")
    action.add_argument("--internal-freeze", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--artifact-root", type=Path, default=DEFAULT_ARTIFACT_ROOT)
    parser.add_argument("--allow-draft", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()

    if args.internal_freeze:
        if os.environ.get("PHASE4_B6_INTERNAL_FREEZE") != "1":
            parser.error("--internal-freeze is reserved for the fresh-process gate")
        result = freeze_pretarget_to_cas(
            spec_path=args.spec,
            artifact_root=args.artifact_root,
            allow_draft=args.allow_draft,
        )
    elif args.discover_no_store:
        result = discover_no_store(
            spec_path=args.spec,
            allow_draft=args.allow_draft,
        )
    elif args.build_scratch:
        result = build_pair_scratch(
            spec_path=args.spec,
            artifact_root=args.artifact_root,
            allow_draft=args.allow_draft,
        )
    else:
        result = replay_pair_scratch(
            spec_path=args.spec,
            artifact_root=args.artifact_root,
            certificate_sha256=args.replay_scratch,
            allow_draft=args.allow_draft,
        )
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
