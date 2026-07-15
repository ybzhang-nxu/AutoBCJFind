#!/usr/bin/env python3
"""Build or strict-replay the answer-blind all-207 direct scalar-map batch."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.stage_s_all207_direct_scalar_map_batch import (
    DEFAULT_ARTIFACT_ROOT,
    DEFAULT_SPEC_PATH,
    DEFAULT_STAGE_S_ARTIFACT_ROOT,
    build_stage_s_all207_direct_scalar_map_batch,
    replay_stage_s_all207_direct_scalar_map_batch,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--artifact-root", type=Path, default=DEFAULT_ARTIFACT_ROOT)
    parser.add_argument(
        "--stage-s-artifact-root",
        type=Path,
        default=DEFAULT_STAGE_S_ARTIFACT_ROOT,
    )
    parser.add_argument(
        "--worker-count",
        type=int,
        default=None,
        help="execution-only direction worker override; excluded from scientific hash",
    )
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--build", action="store_true")
    action.add_argument("--replay-batch", metavar="BATCH_SHA256")
    arguments = parser.parse_args()
    common = {
        "spec_path": arguments.spec,
        "artifact_root": arguments.artifact_root,
        "stage_s_artifact_root": arguments.stage_s_artifact_root,
        "worker_count": arguments.worker_count,
    }
    if arguments.build:
        result = build_stage_s_all207_direct_scalar_map_batch(**common)
    else:
        result = replay_stage_s_all207_direct_scalar_map_batch(
            arguments.replay_batch,
            **common,
        )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("ok") is True else 2


if __name__ == "__main__":
    raise SystemExit(main())
