#!/usr/bin/env python3
"""CLI for the independent read-only verification of registered Stage-S."""

from __future__ import annotations

import os
import sys

# These controls precede every project import.  The environment flag protects
# child interpreters; the runtime flag protects this already-started process.
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
sys.dont_write_bytecode = True

import argparse  # noqa: E402
import json  # noqa: E402
from pathlib import Path  # noqa: E402

from autobcj_minireplay.stage_s_generic_registered_tree_read_only_reproof import (  # noqa: E402
    DEFAULT_SPEC_PATH,
    DEFAULT_TARGET_ROOT,
    reprove_all207_read_only,
    validate_external_log_path,
    verify_tree_read_only,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Verify the registered 209-object Stage-S tree, optionally after a "
            "fresh all-207 no-store reproof"
        )
    )
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--verify-tree-read-only", action="store_true")
    action.add_argument("--reprove-all207-read-only", action="store_true")
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--workers", type=int, default=24)
    parser.add_argument("--emit-progress", action="store_true")
    parser.add_argument(
        "--log-path",
        type=Path,
        help="optional JSONL log; it must resolve outside the registered target tree",
    )
    parser.add_argument("--compact", action="store_true")
    args = parser.parse_args()

    external_log = None
    if args.log_path is not None:
        external_log = validate_external_log_path(args.log_path, DEFAULT_TARGET_ROOT)
    if args.verify_tree_read_only:
        result = verify_tree_read_only(args.spec)
    else:
        result = reprove_all207_read_only(
            args.spec,
            workers=args.workers,
            emit_progress=args.emit_progress,
        )
    encoded = json.dumps(
        result,
        ensure_ascii=False,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":") if args.compact else None,
        indent=None if args.compact else 2,
    )
    if external_log is not None:
        with external_log.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(result, sort_keys=True, separators=(",", ":")))
            handle.write("\n")
    print(encoded)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
