#!/usr/bin/env python3
"""Audit, pilot, build, or replay the bounded 16-profile composition."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.stage_s_all207_physical_helicity_bounded_lsz_dimreg_quotient_composition import (
    DEFAULT_ARTIFACT_ROOT,
    DEFAULT_LSZ_ARTIFACT_ROOT,
    DEFAULT_MATRIX_ARTIFACT_ROOT,
    DEFAULT_SPEC_PATH,
    DEFAULT_STAGE_B_ARTIFACT_ROOT,
    audit_stage_s_all207_physical_helicity_matrix_readonly,
    build_stage_s_all207_physical_helicity_bounded_composition,
    pilot_stage_s_all207_physical_helicity_bounded_composition,
    replay_stage_s_all207_physical_helicity_bounded_composition,
)


def _profile_direction(value: str) -> tuple[int, int]:
    try:
        profile, direction = (int(item) for item in value.split(":", 1))
    except (TypeError, ValueError) as exc:
        raise argparse.ArgumentTypeError("pilot must be PROFILE:DIRECTION") from exc
    if not 0 <= profile < 16 or not 0 <= direction < 207:
        raise argparse.ArgumentTypeError(
            "profile must lie in [0,15] and direction in [0,206]"
        )
    return profile, direction


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Compose the formal 16-profile matrix with formal Stage-B and "
            "helicity-independent P_LSZ evidence without a generic claim."
        )
    )
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--artifact-root", type=Path, default=DEFAULT_ARTIFACT_ROOT)
    parser.add_argument(
        "--matrix-artifact-root", type=Path, default=DEFAULT_MATRIX_ARTIFACT_ROOT
    )
    parser.add_argument(
        "--stage-b-artifact-root", type=Path, default=DEFAULT_STAGE_B_ARTIFACT_ROOT
    )
    parser.add_argument(
        "--lsz-artifact-root", type=Path, default=DEFAULT_LSZ_ARTIFACT_ROOT
    )
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--audit-matrix", action="store_true")
    action.add_argument("--pilot-profile-direction", type=_profile_direction)
    action.add_argument("--build", action="store_true")
    action.add_argument("--replay-certificate", metavar="CERTIFICATE_SHA256")
    arguments = parser.parse_args()
    if arguments.audit_matrix:
        result = audit_stage_s_all207_physical_helicity_matrix_readonly(
            spec_path=arguments.spec,
            matrix_artifact_root=arguments.matrix_artifact_root,
        )
    elif arguments.pilot_profile_direction is not None:
        profile, direction = arguments.pilot_profile_direction
        result = pilot_stage_s_all207_physical_helicity_bounded_composition(
            profile_index=profile,
            direction_index=direction,
            spec_path=arguments.spec,
            matrix_artifact_root=arguments.matrix_artifact_root,
            stage_b_artifact_root=arguments.stage_b_artifact_root,
            lsz_artifact_root=arguments.lsz_artifact_root,
        )
    elif arguments.build:
        result = build_stage_s_all207_physical_helicity_bounded_composition(
            spec_path=arguments.spec,
            artifact_root=arguments.artifact_root,
            matrix_artifact_root=arguments.matrix_artifact_root,
            stage_b_artifact_root=arguments.stage_b_artifact_root,
            lsz_artifact_root=arguments.lsz_artifact_root,
        )
    else:
        result = replay_stage_s_all207_physical_helicity_bounded_composition(
            arguments.replay_certificate,
            spec_path=arguments.spec,
            artifact_root=arguments.artifact_root,
            matrix_artifact_root=arguments.matrix_artifact_root,
            stage_b_artifact_root=arguments.stage_b_artifact_root,
            lsz_artifact_root=arguments.lsz_artifact_root,
        )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("ok") is True else 2


if __name__ == "__main__":
    raise SystemExit(main())
