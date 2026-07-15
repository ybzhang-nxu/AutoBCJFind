#!/usr/bin/env python3
"""Inspect or replay the target-unread Phase-3 H5 routing readiness stage."""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from pathlib import Path

from autobcj_minireplay.phase3_h5_symmetry_routing_hard_gate_successor import (
    DEFAULT_OUTPUT_ROOT,
    DEFAULT_SPEC_PATH,
    append_fresh_clean_replay,
    build_registered,
    discover_no_store,
    inspect_readiness,
    public_zero_write_replay,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        choices=(
            "inspect-readiness",
            "discover-no-store",
            "build-registered",
            "append-fresh-clean-replay",
            "public-zero-write-replay",
        ),
    )
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT_ROOT)
    arguments = parser.parse_args()

    if arguments.action == "inspect-readiness":
        result = inspect_readiness(spec_path=arguments.spec)
    elif arguments.action == "discover-no-store":
        result = discover_no_store(spec_path=arguments.spec)
    elif arguments.action == "build-registered":
        result = asdict(
            build_registered(output_root=arguments.output_root, spec_path=arguments.spec)
        )
    elif arguments.action == "append-fresh-clean-replay":
        result = asdict(
            append_fresh_clean_replay(
                output_root=arguments.output_root, spec_path=arguments.spec
            )
        )
    else:
        result = asdict(
            public_zero_write_replay(
                output_root=arguments.output_root, spec_path=arguments.spec
            )
        )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
