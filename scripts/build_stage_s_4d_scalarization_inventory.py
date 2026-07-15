#!/usr/bin/env python3
"""Build or clean-replay the answer-blind Stage-S 4D inventory."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.stage_s_4d_scalarization_inventory import (
    DEFAULT_ARTIFACT_ROOT,
    DEFAULT_SPEC_PATH,
    build_stage_s_4d_scalarization_inventory,
    replay_stage_s_4d_scalarization_inventory,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Build or live-replay the fixed all-plus Stage-S descriptor and "
            "direction-zero scalarization inventory."
        )
    )
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--artifact-root", type=Path, default=DEFAULT_ARTIFACT_ROOT)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--build", action="store_true")
    action.add_argument("--replay-certificate", metavar="CERTIFICATE_SHA256")
    arguments = parser.parse_args()
    if arguments.build:
        result = build_stage_s_4d_scalarization_inventory(
            spec_path=arguments.spec,
            artifact_root=arguments.artifact_root,
        )
    else:
        result = replay_stage_s_4d_scalarization_inventory(
            arguments.replay_certificate,
            spec_path=arguments.spec,
            artifact_root=arguments.artifact_root,
        )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("ok") is True else 2


if __name__ == "__main__":
    raise SystemExit(main())
