#!/usr/bin/env python3
"""Run or replay reconstruction-only layered full-numerator artifacts."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.layered_full_numerator_production import (
    DEFAULT_PRODUCTION_SPEC_PATH,
    replay_reconstruction_batch,
    replay_reconstruction_group,
    run_all_reconstruction_groups,
    run_reconstruction_group,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Build answer-blind reconstruction-only modular affine candidates; "
            "Q lift, sealed validation, and S remain closed."
        )
    )
    parser.add_argument(
        "--artifact-root",
        type=Path,
        required=True,
        help="runtime root for base caches and independent reconstruction CAS objects",
    )
    parser.add_argument(
        "--spec",
        type=Path,
        default=DEFAULT_PRODUCTION_SPEC_PATH,
        help="independent production StageSpec",
    )
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument(
        "--group-index",
        type=int,
        help="run one reconstruction group (0..11), including strict clean replay",
    )
    action.add_argument(
        "--all-reconstruction",
        action="store_true",
        help="run all 12 groups in the fixed 20-worker outer pool",
    )
    action.add_argument(
        "--replay-candidate",
        help="strictly replay an existing candidate content hash",
    )
    action.add_argument(
        "--replay-batch",
        help="dependency-close and live replay an existing 12-group batch hash",
    )
    arguments = parser.parse_args()
    if arguments.group_index is not None:
        result = run_reconstruction_group(
            arguments.group_index,
            artifact_root=arguments.artifact_root,
            spec_path=arguments.spec,
            clean_replay=True,
        )
    elif arguments.all_reconstruction:
        result = run_all_reconstruction_groups(
            artifact_root=arguments.artifact_root,
            spec_path=arguments.spec,
        )
    elif arguments.replay_candidate is not None:
        result = replay_reconstruction_group(
            arguments.replay_candidate,
            artifact_root=arguments.artifact_root,
            spec_path=arguments.spec,
        )
    else:
        result = replay_reconstruction_batch(
            arguments.replay_batch,
            artifact_root=arguments.artifact_root,
            spec_path=arguments.spec,
        )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
