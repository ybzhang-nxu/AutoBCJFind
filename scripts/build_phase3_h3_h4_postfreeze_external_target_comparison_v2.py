#!/usr/bin/env python3
"""Inspect or run the freeze-first H3/H4 mixed-sign comparison v2."""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from pathlib import Path

from autobcj_minireplay.phase3_h3_h4_postfreeze_external_target_comparison_v2 import (
    DEFAULT_OUTPUT_ROOT,
    DEFAULT_SPEC_PATH,
    append_fresh_clean_replay,
    build_registered,
    inspect_readiness,
    public_zero_write_replay,
    run_comparison_no_store,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        choices=(
            "inspect-readiness",
            "compare-no-store",
            "build-registered",
            "append-fresh-clean-replay",
            "public-zero-write-replay",
        ),
    )
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--candidate-root", type=Path)
    parser.add_argument("--target-root", type=Path)
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT_ROOT)
    parser.add_argument("--compact", action="store_true")
    arguments = parser.parse_args()

    common = {
        "spec_path": arguments.spec,
        "candidate_root": arguments.candidate_root,
        "target_root": arguments.target_root,
    }
    if arguments.action == "inspect-readiness":
        result = inspect_readiness(spec_path=arguments.spec)
    elif arguments.action == "compare-no-store":
        result = run_comparison_no_store(**common)
        result = {key: value for key, value in result.items() if key != "outcomes"}
    elif arguments.action == "build-registered":
        result = asdict(
            build_registered(output_root=arguments.output_root, **common)
        )
    elif arguments.action == "append-fresh-clean-replay":
        result = asdict(
            append_fresh_clean_replay(output_root=arguments.output_root, **common)
        )
    else:
        result = asdict(
            public_zero_write_replay(
                spec_path=arguments.spec, output_root=arguments.output_root
            )
        )
    print(
        json.dumps(
            result,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":") if arguments.compact else None,
            indent=None if arguments.compact else 2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
