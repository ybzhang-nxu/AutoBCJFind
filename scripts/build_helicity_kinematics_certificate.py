#!/usr/bin/env python3
"""Build or strict-verify the exact five-point helicity certificate bundle."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.helicity_kinematics import (
    DEFAULT_CONVENTION_SPEC,
    DEFAULT_STAGE_SPEC,
    build_helicity_kinematics_bundle,
    verify_helicity_kinematics_bundle,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)

    build = subparsers.add_parser("build", help="regenerate and strict-verify the bundle")
    build.add_argument(
        "--output",
        type=Path,
        default=Path("artifacts/helicity-kinematics"),
    )
    build.add_argument("--stage-spec", type=Path, default=DEFAULT_STAGE_SPEC)
    build.add_argument("--conventions", type=Path, default=DEFAULT_CONVENTION_SPEC)

    verify = subparsers.add_parser("verify", help="strictly regenerate a saved bundle")
    verify.add_argument(
        "bundle",
        nargs="?",
        type=Path,
        default=Path("artifacts/helicity-kinematics"),
    )
    verify.add_argument("--stage-spec", type=Path, default=DEFAULT_STAGE_SPEC)
    verify.add_argument("--conventions", type=Path, default=DEFAULT_CONVENTION_SPEC)
    verify.add_argument("--expected-manifest-hash")
    return parser


def main() -> int:
    args = _parser().parse_args()
    if args.command == "build":
        result = build_helicity_kinematics_bundle(
            args.output,
            stage_spec_path=args.stage_spec,
            convention_spec_path=args.conventions,
        )
    else:
        result = verify_helicity_kinematics_bundle(
            args.bundle,
            stage_spec_path=args.stage_spec,
            convention_spec_path=args.conventions,
            expected_manifest_hash=args.expected_manifest_hash,
        )
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
