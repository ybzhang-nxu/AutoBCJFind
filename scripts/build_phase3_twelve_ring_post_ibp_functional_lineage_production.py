#!/usr/bin/env python3
"""Inspect, derive, build, or replay the twelve-ring post-IBP lineage."""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from pathlib import Path

from autobcj_minireplay.phase3_twelve_ring_post_ibp_functional_lineage_production import (
    DEFAULT_OUTPUT_ROOT,
    DEFAULT_SPEC_PATH,
    append_fresh_clean_replay,
    build_registered,
    estimate_resources,
    inspect_readiness,
    public_zero_write_replay,
    run_no_store,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        choices=(
            "inspect-readiness",
            "estimate-resources",
            "run-no-store",
            "build-registered",
            "append-fresh-clean-replay",
            "public-zero-write-replay",
        ),
    )
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT_ROOT)
    parser.add_argument("--include-resource-probe", action="store_true")
    parser.add_argument(
        "--skip-live-resource-gate",
        action="store_true",
        help="fixture/no-store diagnostics only; production writes can never bypass it",
    )
    arguments = parser.parse_args()

    if arguments.action == "inspect-readiness":
        result = inspect_readiness(
            spec_path=arguments.spec,
            include_resource_probe=arguments.include_resource_probe,
        )
    elif arguments.action == "estimate-resources":
        result = estimate_resources(spec_path=arguments.spec)
    elif arguments.action == "run-no-store":
        result = run_no_store(
            spec_path=arguments.spec,
            enforce_resources=not arguments.skip_live_resource_gate,
        )
    elif arguments.action == "build-registered":
        if arguments.skip_live_resource_gate:
            parser.error("production build cannot bypass the live resource gate")
        result = asdict(
            build_registered(output_root=arguments.output_root, spec_path=arguments.spec)
        )
    elif arguments.action == "append-fresh-clean-replay":
        if arguments.skip_live_resource_gate:
            parser.error("fresh replay cannot bypass the live resource gate")
        result = asdict(
            append_fresh_clean_replay(
                output_root=arguments.output_root, spec_path=arguments.spec
            )
        )
    else:
        if arguments.skip_live_resource_gate:
            parser.error("public replay cannot bypass the live resource gate")
        result = asdict(
            public_zero_write_replay(
                output_root=arguments.output_root, spec_path=arguments.spec
            )
        )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
