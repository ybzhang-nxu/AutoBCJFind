#!/usr/bin/env python3
"""Build or replay the affine-particular descriptor-coverage blocker."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.full_basis_affine_particular_support import (
    DEFAULT_ARTIFACT_ROOT,
    DEFAULT_DICTIONARY_ARTIFACT_ROOT,
    DEFAULT_MAP_ARTIFACT_ROOT,
    DEFAULT_QDS_ARTIFACT_ROOT,
    DEFAULT_SPEC_PATH,
    build_full_basis_affine_particular_support,
    replay_full_basis_affine_particular_support_blocker,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Transcribe the frozen affine intercept/slope and fail closed if "
            "the frozen physical-descriptor dictionary lacks coverage."
        )
    )
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--artifact-root", type=Path, default=DEFAULT_ARTIFACT_ROOT)
    parser.add_argument(
        "--map-artifact-root", type=Path, default=DEFAULT_MAP_ARTIFACT_ROOT
    )
    parser.add_argument(
        "--qds-artifact-root", type=Path, default=DEFAULT_QDS_ARTIFACT_ROOT
    )
    parser.add_argument(
        "--dictionary-artifact-root",
        type=Path,
        default=DEFAULT_DICTIONARY_ARTIFACT_ROOT,
    )
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--build", action="store_true")
    action.add_argument("--replay-blocker", metavar="BLOCKER_SHA256")
    arguments = parser.parse_args()
    common = {
        "spec_path": arguments.spec,
        "artifact_root": arguments.artifact_root,
        "map_artifact_root": arguments.map_artifact_root,
        "qds_artifact_root": arguments.qds_artifact_root,
        "dictionary_artifact_root": arguments.dictionary_artifact_root,
    }
    if arguments.build:
        result = build_full_basis_affine_particular_support(**common)
    else:
        result = replay_full_basis_affine_particular_support_blocker(
            arguments.replay_blocker,
            **common,
        )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
