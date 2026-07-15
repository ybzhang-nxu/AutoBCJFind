#!/usr/bin/env python3
"""Inspect or run the integrated Phase-3 H1--H4 functional gauge hard gate."""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json
import os
from pathlib import Path
import sys

sys.dont_write_bytecode = True
os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")

from autobcj_minireplay.phase3_h1_h4_functional_gauge_hard_gate_integrated_production import (
    DEFAULT_OUTPUT_ROOT,
    DEFAULT_SPEC_PATH,
    append_fresh_clean_replay,
    build_registered,
    discover_no_store,
    estimate_resources,
    inspect_readiness,
    public_zero_write_replay,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        choices=(
            "inspect-readiness",
            "estimate-resources",
            "discover-no-store",
            "build-registered",
            "append-fresh-clean-replay",
            "public-zero-write-replay",
        ),
    )
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT_ROOT)
    parser.add_argument("--workers", type=int, choices=(4, 8), default=4)
    parser.add_argument(
        "--include-resource-probe",
        action="store_true",
        help="include live memory, swap, and conflicting-process state",
    )
    parser.add_argument(
        "--skip-live-resource-gate",
        action="store_true",
        help="allowed only for no-store root discovery diagnostics",
    )
    arguments = parser.parse_args()

    if arguments.action == "inspect-readiness":
        result = inspect_readiness(
            spec_path=arguments.spec,
            include_resource_probe=arguments.include_resource_probe,
        )
    elif arguments.action == "estimate-resources":
        result = estimate_resources(spec_path=arguments.spec)
    elif arguments.action == "discover-no-store":
        result = discover_no_store(
            spec_path=arguments.spec,
            workers=arguments.workers,
            enforce_resources=not arguments.skip_live_resource_gate,
        )
    elif arguments.action == "build-registered":
        if arguments.skip_live_resource_gate:
            parser.error("production build cannot bypass the live resource gate")
        result = asdict(
            build_registered(
                output_root=arguments.output_root,
                spec_path=arguments.spec,
                workers=arguments.workers,
            )
        )
    elif arguments.action == "append-fresh-clean-replay":
        if arguments.skip_live_resource_gate:
            parser.error("fresh replay cannot bypass the live resource gate")
        result = asdict(
            append_fresh_clean_replay(
                output_root=arguments.output_root,
                spec_path=arguments.spec,
                workers=arguments.workers,
            )
        )
    else:
        if arguments.skip_live_resource_gate:
            parser.error("public replay cannot bypass the live resource gate")
        result = asdict(
            public_zero_write_replay(
                output_root=arguments.output_root,
                spec_path=arguments.spec,
                workers=arguments.workers,
            )
        )
    print(json.dumps(result, allow_nan=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
