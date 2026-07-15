#!/usr/bin/env python3
"""Build or replay the read-only H1--H4 physical-gate composition."""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from pathlib import Path

from autobcj_minireplay.phase3_h1_h4_validation_physical_gate_composition import (
    DEFAULT_OUTPUT_ROOT,
    DEFAULT_SPEC_PATH,
    build_phase3_h1_h4_validation_physical_gate_composition,
    verify_phase3_h1_h4_validation_physical_gate_composition,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--scratch-build", action="store_true")
    action.add_argument("--build", action="store_true")
    action.add_argument("--verify", metavar="COMPOSITION_SHA256")
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT_ROOT)
    parser.add_argument("--authorize-formal-cas", action="store_true")
    arguments = parser.parse_args()
    if arguments.scratch_build or arguments.build:
        built = build_phase3_h1_h4_validation_physical_gate_composition(
            output_root=arguments.output_root,
            spec_path=arguments.spec,
            authorize_formal_cas=arguments.authorize_formal_cas,
            scratch=arguments.scratch_build,
        )
        replay = verify_phase3_h1_h4_validation_physical_gate_composition(
            built["composition_sha256"],
            output_root=arguments.output_root,
            spec_path=arguments.spec,
        )
        result = {"build": built, "clean_replay": asdict(replay)}
    else:
        if arguments.authorize_formal_cas:
            parser.error("--authorize-formal-cas is only valid with --build")
        result = asdict(
            verify_phase3_h1_h4_validation_physical_gate_composition(
                arguments.verify,
                output_root=arguments.output_root,
                spec_path=arguments.spec,
            )
        )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
