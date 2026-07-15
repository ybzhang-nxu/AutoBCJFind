#!/usr/bin/env python3
"""Build or clean-replay the Stage-S residual zero-tree LSZ projection."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.stage_s_lsz_zero_tree_projection import (
    DEFAULT_ARTIFACT_ROOT,
    DEFAULT_SPEC_PATH,
    build_stage_s_lsz_zero_tree_projection,
    replay_stage_s_lsz_zero_tree_projection,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Build or live-replay the graph-kernel and complete 906,315-record "
            "coverage proof for the Stage-S residual zero-tree LSZ projection."
        )
    )
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--artifact-root", type=Path, default=DEFAULT_ARTIFACT_ROOT)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--build", action="store_true")
    action.add_argument("--replay-certificate", metavar="CERTIFICATE_SHA256")
    arguments = parser.parse_args()
    if arguments.build:
        result = build_stage_s_lsz_zero_tree_projection(
            spec_path=arguments.spec,
            artifact_root=arguments.artifact_root,
        )
    else:
        result = replay_stage_s_lsz_zero_tree_projection(
            arguments.replay_certificate,
            spec_path=arguments.spec,
            artifact_root=arguments.artifact_root,
        )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("ok") is True else 2


if __name__ == "__main__":
    raise SystemExit(main())
