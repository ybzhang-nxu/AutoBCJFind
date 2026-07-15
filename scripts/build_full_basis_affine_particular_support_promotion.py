#!/usr/bin/env python3
"""Build or full-replay the affine-particular support promotion."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.full_basis_affine_particular_support_promotion import (
    DEFAULT_ARTIFACT_ROOT,
    DEFAULT_BASE_DICTIONARY_ARTIFACT_ROOT,
    DEFAULT_BLOCKER_ARTIFACT_ROOT,
    DEFAULT_EXTENSION_ARTIFACT_ROOT,
    DEFAULT_MAP_ARTIFACT_ROOT,
    DEFAULT_QDS_ARTIFACT_ROOT,
    DEFAULT_SPEC_PATH,
    build_full_basis_affine_particular_support_promotion,
    replay_full_basis_affine_particular_support_promotion,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Promote exact affine-intercept and affine-slope physical support "
            "after replaying complete base-plus-extension descriptor coverage."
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
        "--base-dictionary-artifact-root",
        type=Path,
        default=DEFAULT_BASE_DICTIONARY_ARTIFACT_ROOT,
    )
    parser.add_argument(
        "--extension-artifact-root",
        type=Path,
        default=DEFAULT_EXTENSION_ARTIFACT_ROOT,
    )
    parser.add_argument(
        "--blocker-artifact-root",
        type=Path,
        default=DEFAULT_BLOCKER_ARTIFACT_ROOT,
    )
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--build", action="store_true")
    action.add_argument("--replay-certificate", metavar="CERTIFICATE_SHA256")
    arguments = parser.parse_args()
    common = {
        "spec_path": arguments.spec,
        "artifact_root": arguments.artifact_root,
        "map_artifact_root": arguments.map_artifact_root,
        "qds_artifact_root": arguments.qds_artifact_root,
        "base_dictionary_artifact_root": arguments.base_dictionary_artifact_root,
        "extension_artifact_root": arguments.extension_artifact_root,
        "blocker_artifact_root": arguments.blocker_artifact_root,
    }
    if arguments.build:
        result = build_full_basis_affine_particular_support_promotion(**common)
    else:
        result = replay_full_basis_affine_particular_support_promotion(
            arguments.replay_certificate,
            **common,
        )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("ok") is True else 2


if __name__ == "__main__":
    raise SystemExit(main())
