#!/usr/bin/env python3
"""Build or replay the coefficient-free all-orbit descriptor extension."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.full_basis_all_orbit_physical_descriptor_dictionary_extension import (
    DEFAULT_ARTIFACT_ROOT,
    DEFAULT_BASE_DICTIONARY_ARTIFACT_ROOT,
    DEFAULT_MAP_ARTIFACT_ROOT,
    DEFAULT_PARTICULAR_ARTIFACT_ROOT,
    DEFAULT_QDS_ARTIFACT_ROOT,
    DEFAULT_SPEC_PATH,
    build_full_basis_all_orbit_physical_descriptor_dictionary_extension,
    replay_full_basis_all_orbit_physical_descriptor_dictionary_extension,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Build the create-once exact difference between the coefficient-free "
            "all-orbit descriptor union and the frozen base dictionary."
        )
    )
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--artifact-root", type=Path, default=DEFAULT_ARTIFACT_ROOT)
    parser.add_argument(
        "--map-artifact-root", type=Path, default=DEFAULT_MAP_ARTIFACT_ROOT
    )
    parser.add_argument(
        "--base-dictionary-artifact-root",
        type=Path,
        default=DEFAULT_BASE_DICTIONARY_ARTIFACT_ROOT,
    )
    parser.add_argument(
        "--particular-artifact-root",
        type=Path,
        default=DEFAULT_PARTICULAR_ARTIFACT_ROOT,
    )
    parser.add_argument(
        "--qds-artifact-root", type=Path, default=DEFAULT_QDS_ARTIFACT_ROOT
    )
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--build", action="store_true")
    action.add_argument("--replay-extension", metavar="EXTENSION_SHA256")
    arguments = parser.parse_args()
    common = {
        "spec_path": arguments.spec,
        "artifact_root": arguments.artifact_root,
        "map_artifact_root": arguments.map_artifact_root,
        "base_dictionary_artifact_root": arguments.base_dictionary_artifact_root,
        "particular_artifact_root": arguments.particular_artifact_root,
        "qds_artifact_root": arguments.qds_artifact_root,
    }
    if arguments.build:
        result = build_full_basis_all_orbit_physical_descriptor_dictionary_extension(
            **common
        )
    else:
        result = replay_full_basis_all_orbit_physical_descriptor_dictionary_extension(
            arguments.replay_extension,
            **common,
        )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("ok") is True else 2


if __name__ == "__main__":
    raise SystemExit(main())
