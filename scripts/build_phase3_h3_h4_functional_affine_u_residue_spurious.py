#!/usr/bin/env python3
"""Run the answer-blind H3/H4 functional-residue readiness/probe stage."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.phase3_h3_h4_functional_affine_u_residue_spurious import (
    DEFAULT_SPEC_PATH,
    PROFILE_HELICITIES,
    load_spec,
    run_no_store_readiness,
    run_selected_graph_probe,
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--inspect-readiness", action="store_true")
    mode.add_argument("--selected-probe", action="store_true")
    parser.add_argument(
        "--profile",
        choices=tuple(PROFILE_HELICITIES),
        default="H3_positive",
    )
    parser.add_argument("--compact", action="store_true")
    args = parser.parse_args()

    if args.selected_probe:
        spec, _raw = load_spec(args.spec)
        result = run_selected_graph_probe(spec, profile_id=args.profile)
    else:
        result = run_no_store_readiness(args.spec)
    print(
        json.dumps(
            result,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":") if args.compact else None,
            indent=None if args.compact else 2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
