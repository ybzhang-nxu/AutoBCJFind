#!/usr/bin/env python3
"""Inspect, build, or replay the H1--H4 family-candidate promotion."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True

from autobcj_minireplay.phase3_h1_h4_functional_gauge_final_candidate_promotion import (
    DEFAULT_OUTPUT_ROOT,
    DEFAULT_SPEC_PATH,
    append_fresh_clean_replay,
    build_registered,
    discover_no_store,
    inspect_readiness,
    public_zero_write_replay,
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action",
        choices=(
            "inspect-readiness",
            "discover-no-store",
            "build-registered",
            "append-fresh-clean-replay",
            "public-zero-write-replay",
        ),
        nargs="?",
        default="inspect-readiness",
    )
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT_ROOT)
    arguments = parser.parse_args()
    if arguments.action == "inspect-readiness":
        result = inspect_readiness(
            spec_path=arguments.spec, output_root=arguments.output_root
        )
    elif arguments.action == "discover-no-store":
        result = discover_no_store(
            spec_path=arguments.spec, output_root=arguments.output_root
        )
    elif arguments.action == "build-registered":
        result = build_registered(
            spec_path=arguments.spec, output_root=arguments.output_root
        )
    elif arguments.action == "append-fresh-clean-replay":
        result = append_fresh_clean_replay(
            spec_path=arguments.spec, output_root=arguments.output_root
        )
    else:
        result = public_zero_write_replay(
            spec_path=arguments.spec, output_root=arguments.output_root
        )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
