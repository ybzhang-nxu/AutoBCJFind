#!/usr/bin/env python3
"""Inspect the target-unread H3/H4 factorization readiness contract."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.phase3_h3_h4_four_point_splitting_target_readiness import (
    DEFAULT_SPEC_PATH,
    run_no_store_readiness,
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--inspect-readiness", action="store_true", required=True)
    parser.add_argument("--compact", action="store_true")
    args = parser.parse_args()

    result = run_no_store_readiness(args.spec)
    print(
        json.dumps(
            result,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":") if args.compact else None,
            indent=None if args.compact else 2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
