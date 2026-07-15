#!/usr/bin/env python3
"""CLI for the full H3/H4 four-profile functional 522-source stream."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.phase3_h3_h4_full_functional_522_source_mi_stream import (
    DEFAULT_ARTIFACT_ROOT,
    DEFAULT_SPEC_PATH,
    build_phase3_h3_h4_full_functional_stream,
    build_synthetic_output_protocol_bundle,
    replay_phase3_h3_h4_full_functional_stream,
    replay_synthetic_output_protocol_bundle,
    run_lightweight_audit,
    verify_registered_formal_stream,
    verify_synthetic_output_protocol_bundle,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Build or replay the exact four-profile H3/H4 31-graph affine-u "
            "522-source to 11MI stream. Production modes enforce the 96-GiB "
            "and heavy-job exclusion gate."
        )
    )
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument(
        "--check-only",
        action="store_true",
        help="validate source pins and typed partitions without graph extraction",
    )
    modes.add_argument(
        "--build",
        action="store_true",
        help="run both production lanes and write a manifest-last prefix",
    )
    modes.add_argument(
        "--replay",
        metavar="MANIFEST_SHA256",
        help="freshly recompute the full prefix and append a clean root",
    )
    modes.add_argument(
        "--verify-registered",
        action="store_true",
        help="verify registered manifest and clean roots without recomputation",
    )
    modes.add_argument(
        "--synthetic-protocol-build",
        action="store_true",
        help="write a tiny explicitly non-promotable formal-protocol test prefix",
    )
    modes.add_argument(
        "--synthetic-protocol-replay",
        metavar="MANIFEST_SHA256",
        help="append process-bound clean to a synthetic test prefix",
    )
    modes.add_argument(
        "--synthetic-protocol-public",
        metavar="MANIFEST_SHA256",
        help="strong-tree zero-write verification of a synthetic test bundle",
    )
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--artifact-root", type=Path, default=DEFAULT_ARTIFACT_ROOT)
    parser.add_argument(
        "--lanes",
        type=int,
        default=2,
        help="must remain two for the registered production decomposition",
    )
    parser.add_argument(
        "--clean-sha256",
        help="clean root required by --synthetic-protocol-public",
    )
    return parser


def main() -> int:
    arguments = _parser().parse_args()
    if arguments.check_only:
        result = run_lightweight_audit(arguments.spec)
    elif arguments.build:
        result = build_phase3_h3_h4_full_functional_stream(
            spec_path=arguments.spec,
            artifact_root=arguments.artifact_root,
            lanes=arguments.lanes,
        )
    elif arguments.replay:
        result = replay_phase3_h3_h4_full_functional_stream(
            arguments.replay,
            spec_path=arguments.spec,
            artifact_root=arguments.artifact_root,
            lanes=arguments.lanes,
        )
    elif arguments.verify_registered:
        result = verify_registered_formal_stream(
            spec_path=arguments.spec,
            artifact_root=arguments.artifact_root,
        )
    elif arguments.synthetic_protocol_build:
        result = build_synthetic_output_protocol_bundle(arguments.artifact_root)
    elif arguments.synthetic_protocol_replay:
        result = replay_synthetic_output_protocol_bundle(
            arguments.artifact_root, arguments.synthetic_protocol_replay
        )
    else:
        if not arguments.clean_sha256:
            raise SystemExit(
                "--synthetic-protocol-public requires --clean-sha256"
            )
        result = verify_synthetic_output_protocol_bundle(
            arguments.artifact_root,
            arguments.synthetic_protocol_public,
            arguments.clean_sha256,
        )
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
