#!/usr/bin/env python3
"""Inspect, build, or fresh-replay the integrated H6 full-color hard gate."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.phase3_h6_full_color_amplitude_hard_gate_production import (
    DEFAULT_ARTIFACT_ROOT,
    DEFAULT_SPEC_PATH,
    build_and_write_phase3_h6_full_color_amplitude,
    replay_and_promote_phase3_h6_full_color_amplitude,
    run_phase3_h6_full_color_amplitude_no_store,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument(
        "--inspect-no-store",
        action="store_true",
        help="verify registered prerequisites and list every missing production root",
    )
    actions.add_argument(
        "--build-formal",
        action="store_true",
        help="run the 96GiB/swap/conflict gate and write the authorized manifest-last build",
    )
    actions.add_argument(
        "--replay-formal",
        action="store_true",
        help="freshly rederive all function equalities and append/verify the clean root",
    )
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--artifact-root", type=Path, default=DEFAULT_ARTIFACT_ROOT)
    parser.add_argument(
        "--workers",
        type=int,
        default=None,
        help="ring-pair workers (1..12); execution-only and absent from scientific roots",
    )
    arguments = parser.parse_args()
    if arguments.inspect_no_store:
        result = run_phase3_h6_full_color_amplitude_no_store(
            arguments.spec, workers=arguments.workers
        )
    elif arguments.build_formal:
        result = build_and_write_phase3_h6_full_color_amplitude(
            arguments.spec,
            artifact_root=arguments.artifact_root,
            workers=arguments.workers,
        )
    else:
        result = replay_and_promote_phase3_h6_full_color_amplitude(
            arguments.spec,
            artifact_root=arguments.artifact_root,
            workers=arguments.workers,
        )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
