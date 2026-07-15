#!/usr/bin/env python3
"""Pilot, build, or replay the exact physical 2->3 plus-i0 path stage."""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from pathlib import Path

from autobcj_minireplay.phase3_h1_h4_physical_2to3_plus_i0_path import (
    DEFAULT_OUTPUT_ROOT,
    DEFAULT_SPEC_PATH,
    all_no_store_phase3_h1_h4_physical_2to3_plus_i0_path,
    build_phase3_h1_h4_physical_2to3_plus_i0_path,
    pilot_phase3_h1_h4_physical_2to3_plus_i0_path,
    verify_phase3_h1_h4_physical_2to3_plus_i0_path,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--pilot-index", type=int)
    action.add_argument("--all-no-store", action="store_true")
    action.add_argument("--build", action="store_true")
    action.add_argument("--verify", metavar="CERTIFICATE_SHA256")
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT_ROOT)
    parser.add_argument(
        "--authorize-formal-cas",
        action="store_true",
        help="required for --build after an explicit post-pilot authorization",
    )
    arguments = parser.parse_args()
    if arguments.pilot_index is not None:
        result = pilot_phase3_h1_h4_physical_2to3_plus_i0_path(
            arguments.pilot_index, spec_path=arguments.spec
        )
    elif arguments.all_no_store:
        result = all_no_store_phase3_h1_h4_physical_2to3_plus_i0_path(
            spec_path=arguments.spec
        )
    elif arguments.build:
        built = build_phase3_h1_h4_physical_2to3_plus_i0_path(
            output_root=arguments.output_root,
            spec_path=arguments.spec,
            authorize_formal_cas=arguments.authorize_formal_cas,
        )
        replay = verify_phase3_h1_h4_physical_2to3_plus_i0_path(
            built["certificate_sha256"],
            output_root=arguments.output_root,
            spec_path=arguments.spec,
        )
        result = {"build": built, "clean_replay": asdict(replay)}
    else:
        if arguments.authorize_formal_cas:
            parser.error("--authorize-formal-cas is only valid with --build")
        result = asdict(
            verify_phase3_h1_h4_physical_2to3_plus_i0_path(
                arguments.verify,
                output_root=arguments.output_root,
                spec_path=arguments.spec,
            )
        )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
