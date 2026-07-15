#!/usr/bin/env python3
"""Build or replay the exact structural classification of 207 kernel images."""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from pathlib import Path

from autobcj_minireplay.full_basis_residual_support_classification import (
    DEFAULT_ARTIFACT_ROOT,
    DEFAULT_SPEC_PATH,
    build_residual_support_classification,
    replay_residual_support_classification,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Classify the exact factorized-map images of the 207 canonical "
            "Q[D_spin] kernel directions. S, validation, IBP, scaleless and "
            "integration rules remain inaccessible."
        )
    )
    parser.add_argument(
        "--artifact-root", type=Path, default=DEFAULT_ARTIFACT_ROOT
    )
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument(
        "--build",
        action="store_true",
        help="build 207 classifications and run strict clean replay",
    )
    action.add_argument(
        "--replay-certificate",
        metavar="SHA256",
        help="strictly regenerate an existing classification certificate",
    )
    arguments = parser.parse_args()
    if arguments.build:
        result = asdict(
            build_residual_support_classification(
                spec_path=arguments.spec,
                artifact_root=arguments.artifact_root,
                clean_replay=True,
            )
        )
    else:
        result = replay_residual_support_classification(
            arguments.replay_certificate,
            spec_path=arguments.spec,
            artifact_root=arguments.artifact_root,
        )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
