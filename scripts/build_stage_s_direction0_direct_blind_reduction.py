#!/usr/bin/env python3
"""Build or clean-replay the Stage-S direction-zero blind reduction."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.stage_s_direction0_direct_blind_reduction import (
    DEFAULT_ARTIFACT_ROOT,
    DEFAULT_DYNAMIC_KIRA_ARTIFACT_ROOT,
    DEFAULT_SPEC_PATH,
    DEFAULT_STAGE_S_ARTIFACT_ROOT,
    build_stage_s_direction0_direct_blind_reduction,
    replay_stage_s_direction0_direct_blind_reduction,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Build or live-replay the fixed all-plus Stage-S direction-zero "
            "direct-image dimensional-regularization reduction."
        )
    )
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--artifact-root", type=Path, default=DEFAULT_ARTIFACT_ROOT)
    parser.add_argument(
        "--stage-s-artifact-root",
        type=Path,
        default=DEFAULT_STAGE_S_ARTIFACT_ROOT,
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
        "stage_s_artifact_root": arguments.stage_s_artifact_root,
        "dynamic_kira_artifact_root": arguments.dynamic_kira_artifact_root,
    }
    if arguments.build:
        result = build_stage_s_direction0_direct_blind_reduction(**common)
    else:
        result = replay_stage_s_direction0_direct_blind_reduction(
            arguments.replay_certificate,
            **common,
        )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("ok") is True else 2


if __name__ == "__main__":
    raise SystemExit(main())
