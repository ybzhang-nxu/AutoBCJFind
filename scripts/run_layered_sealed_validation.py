#!/usr/bin/env python3
"""Build or default-live-verify frozen-Qlift sealed M/B/T/D validation."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.layered_sealed_validation import (
    DEFAULT_BASE_SPEC_PATH,
    DEFAULT_QLIFT_SPEC_PATH,
    DEFAULT_SPEC_PATH,
    build_sealed_validation,
    verify_sealed_validation,
    verify_sealed_validation_blocker,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Default-live replay the frozen Q[D_s] lift, then build or replay "
            "the independent 8-job sealed M/B/T/D validation phase."
        )
    )
    parser.add_argument("--artifact-root", type=Path, required=True)
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--base-spec", type=Path, default=DEFAULT_BASE_SPEC_PATH)
    parser.add_argument("--Q-lift-spec", type=Path, default=DEFAULT_QLIFT_SPEC_PATH)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--build", action="store_true")
    action.add_argument("--verify", metavar="SEALED_BATCH_SHA256")
    action.add_argument(
        "--verify-blocker",
        metavar="SEALED_BLOCKER_SHA256",
        help="verify either a worker scientific blocker or its batch blocker",
    )
    arguments = parser.parse_args()
    common = {
        "artifact_root": arguments.artifact_root,
        "spec_path": arguments.spec,
        "base_spec_path": arguments.base_spec,
        "Q_lift_spec_path": arguments.Q_lift_spec,
    }
    if arguments.build:
        result = build_sealed_validation(**common)
    elif arguments.verify_blocker:
        result = verify_sealed_validation_blocker(
            arguments.verify_blocker, **common
        )
    else:
        result = verify_sealed_validation(arguments.verify, **common)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
