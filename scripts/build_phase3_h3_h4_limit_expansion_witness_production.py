#!/usr/bin/env python3
"""Inspect, build, or fresh-replay H3/H4 exact limit sidecars."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.phase3_h3_h4_limit_expansion_witness_production import (
    DEFAULT_ARTIFACT_ROOT,
    DEFAULT_SPEC_PATH,
    build_and_write_phase3_h3_h4_limit_expansion_witnesses,
    replay_and_promote_phase3_h3_h4_limit_expansion_witnesses,
    run_phase3_h3_h4_limit_expansion_witness_no_store,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument(
        "--inspect-no-store",
        action="store_true",
        help="verify the public charts and list missing exact-function roots",
    )
    actions.add_argument(
        "--build-formal",
        action="store_true",
        help="apply the resource/exact-algebra gates and write a manifest-last build",
    )
    actions.add_argument(
        "--replay-formal",
        action="store_true",
        help="freshly rederive both sidecars and append or verify the clean root",
    )
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--artifact-root", type=Path, default=DEFAULT_ARTIFACT_ROOT)
    parser.add_argument(
        "--workers",
        type=int,
        default=None,
        help="function lanes (1..2); execution-only and absent from scientific roots",
    )
    arguments = parser.parse_args()
    if arguments.inspect_no_store:
        result = run_phase3_h3_h4_limit_expansion_witness_no_store(
            arguments.spec, workers=arguments.workers
        )
    elif arguments.build_formal:
        result = build_and_write_phase3_h3_h4_limit_expansion_witnesses(
            arguments.spec,
            artifact_root=arguments.artifact_root,
            workers=arguments.workers,
        )
    else:
        result = replay_and_promote_phase3_h3_h4_limit_expansion_witnesses(
            arguments.spec,
            artifact_root=arguments.artifact_root,
            workers=arguments.workers,
        )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
