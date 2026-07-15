#!/usr/bin/env python3
"""Build or default-live-verify the layered canonical Q[D_s] affine lift."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.layered_qds_affine_lift import (
    DEFAULT_PRODUCTION_SPEC_PATH,
    DEFAULT_SPEC_PATH,
    build_qds_affine_lift,
    verify_qds_affine_blocker,
    verify_qds_affine_lift,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Lift one final 12-group reconstruction batch to the canonical "
            "bounded Q[D_s] affine family. Validation, S, and known answers "
            "remain inaccessible."
        )
    )
    parser.add_argument("--artifact-root", type=Path, required=True)
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument(
        "--production-spec", type=Path, default=DEFAULT_PRODUCTION_SPEC_PATH
    )
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--build-batch", help="final production batch SHA-256")
    action.add_argument("--verify-lift", help="Q[D_s] lift manifest SHA-256")
    action.add_argument("--verify-blocker", help="Q[D_s] blocker SHA-256")
    arguments = parser.parse_args()
    common = {
        "artifact_root": arguments.artifact_root,
        "spec_path": arguments.spec,
        "production_spec_path": arguments.production_spec,
    }
    if arguments.build_batch is not None:
        result = build_qds_affine_lift(arguments.build_batch, **common)
    elif arguments.verify_lift is not None:
        result = verify_qds_affine_lift(arguments.verify_lift, **common)
    else:
        result = verify_qds_affine_blocker(arguments.verify_blocker, **common)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
