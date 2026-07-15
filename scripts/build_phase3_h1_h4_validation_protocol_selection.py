#!/usr/bin/env python3
"""Build or clean-replay the fail-closed Phase-3 H1--H4 selection stage."""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from pathlib import Path

from autobcj_minireplay.phase3_h1_h4_validation_protocol_selection import (
    DEFAULT_OUTPUT_ROOT,
    DEFAULT_SPEC_PATH,
    build_phase3_h1_h4_validation_protocol_selection,
    verify_phase3_h1_h4_validation_protocol_selection,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--build", action="store_true")
    action.add_argument("--verify", metavar="BUNDLE_SHA256")
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT_ROOT)
    arguments = parser.parse_args()
    if arguments.build:
        built = build_phase3_h1_h4_validation_protocol_selection(
            output_root=arguments.output_root,
            spec_path=arguments.spec,
        )
        verified = verify_phase3_h1_h4_validation_protocol_selection(
            built["bundle_sha256"],
            output_root=arguments.output_root,
            spec_path=arguments.spec,
        )
        result = {"build": built, "clean_replay": asdict(verified)}
    else:
        result = asdict(
            verify_phase3_h1_h4_validation_protocol_selection(
                arguments.verify,
                output_root=arguments.output_root,
                spec_path=arguments.spec,
            )
        )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
