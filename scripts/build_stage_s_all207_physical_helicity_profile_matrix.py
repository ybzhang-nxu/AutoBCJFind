#!/usr/bin/env python3
"""Build, replay, or pilot the finite Stage-S physical-helicity matrix."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.stage_s_all207_physical_helicity_profile_matrix import (
    DEFAULT_ARTIFACT_ROOT,
    DEFAULT_SPEC_PATH,
    DEFAULT_STAGE_A_ARTIFACT_ROOT,
    build_stage_s_all207_physical_helicity_profile_matrix,
    pilot_stage_s_all207_physical_helicity_profile_matrix,
    replay_stage_s_all207_physical_helicity_profile_matrix,
)


def _direction_indices(value: str) -> tuple[int, ...]:
    try:
        values = tuple(sorted({int(item) for item in value.split(",")}))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("directions must be comma-separated integers") from exc
    if not values or any(not 0 <= item < 207 for item in values):
        raise argparse.ArgumentTypeError("directions must lie in [0,206]")
    return values


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Evaluate the independently frozen 16-profile physical-helicity "
            "matrix. Finite profiles are evidence only, never a generic tensor theorem."
        )
    )
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--artifact-root", type=Path, default=DEFAULT_ARTIFACT_ROOT)
    parser.add_argument(
        "--stage-a-artifact-root",
        type=Path,
        default=DEFAULT_STAGE_A_ARTIFACT_ROOT,
    )
    parser.add_argument("--workers", type=int)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--build", action="store_true")
    action.add_argument("--replay-matrix", metavar="MATRIX_SHA256")
    action.add_argument(
        "--pilot-directions",
        type=_direction_indices,
        metavar="I,J,...",
    )
    arguments = parser.parse_args()
    if arguments.pilot_directions is not None:
        result = pilot_stage_s_all207_physical_helicity_profile_matrix(
            direction_indices=arguments.pilot_directions,
            spec_path=arguments.spec,
            stage_a_artifact_root=arguments.stage_a_artifact_root,
        )
    elif arguments.build:
        result = build_stage_s_all207_physical_helicity_profile_matrix(
            spec_path=arguments.spec,
            artifact_root=arguments.artifact_root,
            stage_a_artifact_root=arguments.stage_a_artifact_root,
            worker_count=arguments.workers,
        )
    else:
        result = replay_stage_s_all207_physical_helicity_profile_matrix(
            arguments.replay_matrix,
            spec_path=arguments.spec,
            artifact_root=arguments.artifact_root,
            stage_a_artifact_root=arguments.stage_a_artifact_root,
            worker_count=arguments.workers,
        )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("ok") is True else 2


if __name__ == "__main__":
    raise SystemExit(main())
