#!/usr/bin/env python3
"""Inspect, formally build, or fresh-replay the target-unread Phase-3 H6 gate."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.phase3_h6_subleading_trace_full_color_successor import (
    DEFAULT_ARTIFACT_ROOT,
    DEFAULT_SPEC_PATH,
    build_and_write_phase3_h6_subleading_trace_full_color,
    replay_and_promote_phase3_h6_subleading_trace_full_color,
    run_phase3_h6_subleading_trace_full_color_no_store,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument(
        "--inspect-no-store",
        action="store_true",
        help="audit structural color science and report integrated-root blockers",
    )
    actions.add_argument(
        "--build-formal",
        action="store_true",
        help="write the authorized content-addressed build, manifest last",
    )
    actions.add_argument(
        "--replay-formal",
        action="store_true",
        help="freshly rederive the build and append/verify the clean root",
    )
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--artifact-root", type=Path, default=DEFAULT_ARTIFACT_ROOT)
    arguments = parser.parse_args()
    if arguments.inspect_no_store:
        result = run_phase3_h6_subleading_trace_full_color_no_store(arguments.spec)
    elif arguments.build_formal:
        result = build_and_write_phase3_h6_subleading_trace_full_color(
            arguments.spec, artifact_root=arguments.artifact_root
        )
    else:
        result = replay_and_promote_phase3_h6_subleading_trace_full_color(
            arguments.spec, artifact_root=arguments.artifact_root
        )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
