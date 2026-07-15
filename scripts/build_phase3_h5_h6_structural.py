#!/usr/bin/env python3
"""Build or strictly clean-replay the Phase-3 H5/H6 structural bundle."""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from pathlib import Path

from autobcj_minireplay.phase3_h5_h6_structural import (
    DEFAULT_OUTPUT_ROOT,
    DEFAULT_SPEC_PATH,
    build_phase3_h5_h6_structural,
    verify_phase3_h5_h6_structural,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument(
        "--build",
        action="store_true",
        help="build the content-addressed bundle and immediately clean-replay it",
    )
    action.add_argument(
        "--verify",
        metavar="BUNDLE_SHA256",
        help="strictly regenerate and verify an existing bundle",
    )
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT_ROOT)
    arguments = parser.parse_args()
    if arguments.build:
        built = build_phase3_h5_h6_structural(
            output_root=arguments.output_root,
            spec_path=arguments.spec,
        )
        verified = verify_phase3_h5_h6_structural(
            built["bundle_sha256"],
            output_root=arguments.output_root,
            spec_path=arguments.spec,
        )
        result = {"build": built, "clean_replay": asdict(verified)}
    else:
        result = asdict(
            verify_phase3_h5_h6_structural(
                arguments.verify,
                output_root=arguments.output_root,
                spec_path=arguments.spec,
            )
        )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
