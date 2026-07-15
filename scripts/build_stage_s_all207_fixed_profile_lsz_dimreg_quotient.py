#!/usr/bin/env python3
"""Build or strict-replay the all-207 fixed-profile LSZ+dimreg quotient."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.stage_s_all207_fixed_profile_lsz_dimreg_quotient import (
    DEFAULT_ARTIFACT_ROOT,
    DEFAULT_DYNAMIC_KIRA_ARTIFACT_ROOT,
    DEFAULT_LSZ_ARTIFACT_ROOT,
    DEFAULT_SPEC_PATH,
    DEFAULT_STAGE_A_ARTIFACT_ROOT,
    build_stage_s_all207_fixed_profile_lsz_dimreg_quotient,
    replay_stage_s_all207_fixed_profile_lsz_dimreg_quotient,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--artifact-root", type=Path, default=DEFAULT_ARTIFACT_ROOT)
    parser.add_argument(
        "--stage-a-artifact-root",
        type=Path,
        default=DEFAULT_STAGE_A_ARTIFACT_ROOT,
    )
    parser.add_argument(
        "--lsz-artifact-root", type=Path, default=DEFAULT_LSZ_ARTIFACT_ROOT
    )
    parser.add_argument(
        "--dynamic-kira-artifact-root",
        type=Path,
        default=DEFAULT_DYNAMIC_KIRA_ARTIFACT_ROOT,
    )
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--build", action="store_true")
    action.add_argument("--replay-certificate", metavar="CERTIFICATE_SHA256")
    arguments = parser.parse_args()
    common = {
        "spec_path": arguments.spec,
        "artifact_root": arguments.artifact_root,
        "stage_a_artifact_root": arguments.stage_a_artifact_root,
        "lsz_artifact_root": arguments.lsz_artifact_root,
        "dynamic_kira_artifact_root": arguments.dynamic_kira_artifact_root,
    }
    if arguments.build:
        result = build_stage_s_all207_fixed_profile_lsz_dimreg_quotient(**common)
    else:
        result = replay_stage_s_all207_fixed_profile_lsz_dimreg_quotient(
            arguments.replay_certificate, **common
        )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("ok") is True else 2


if __name__ == "__main__":
    raise SystemExit(main())
