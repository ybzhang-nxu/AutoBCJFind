#!/usr/bin/env python3
"""Build or strictly replay the answer-blind full-basis structural map."""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from pathlib import Path

from autobcj_minireplay.full_basis_regular_integrand_map import (
    DEFAULT_ARTIFACT_ROOT,
    DEFAULT_SPEC_PATH,
    build_regular_integrand_map_bundle,
    replay_regular_integrand_map,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Build the factorized 1127-orbit-to-raw-integral-source structural "
            "map, or clean-replay an existing map certificate. No Q[D_spin] "
            "kernel direction, solved numerator, or integration-zero rule is used."
        )
    )
    parser.add_argument(
        "--artifact-root",
        type=Path,
        default=DEFAULT_ARTIFACT_ROOT,
        help="content-addressed output root",
    )
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument(
        "--build",
        action="store_true",
        help="build all factorized inventories and run a strict clean replay",
    )
    action.add_argument(
        "--replay-certificate",
        metavar="SHA256",
        help="strictly regenerate and compare an existing map certificate",
    )
    arguments = parser.parse_args()
    if arguments.build:
        result = asdict(
            build_regular_integrand_map_bundle(
                spec_path=arguments.spec,
                artifact_root=arguments.artifact_root,
                clean_replay=True,
            )
        )
    else:
        result = replay_regular_integrand_map(
            arguments.replay_certificate,
            spec_path=arguments.spec,
            artifact_root=arguments.artifact_root,
        )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
