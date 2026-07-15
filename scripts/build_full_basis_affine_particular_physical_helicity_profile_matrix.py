#!/usr/bin/env python3
"""Run the no-write affine-particular physical-helicity pilot."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.full_basis_affine_particular_physical_helicity_profile_matrix import (
    DEFAULT_ARTIFACT_ROOT,
    DEFAULT_BASE_DICTIONARY_ARTIFACT_ROOT,
    DEFAULT_EXTENSION_ARTIFACT_ROOT,
    DEFAULT_PARTICULAR_PLSZ_ARTIFACT_ROOT,
    DEFAULT_PROFILE_ARTIFACT_ROOT,
    DEFAULT_PROMOTION_ARTIFACT_ROOT,
    DEFAULT_SPEC_PATH,
    build_full_16_profile_matrix,
    build_full_16_profile_matrix_scratch,
    replay_full_16_profile_matrix_scratch,
    run_two_profile_pilot,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Run the frozen two-prime/two-vector affine-particular helicity "
            "pilot. The pilot writes no artifacts."
        )
    )
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--artifact-root", type=Path, default=DEFAULT_ARTIFACT_ROOT)
    parser.add_argument(
        "--promotion-artifact-root",
        type=Path,
        default=DEFAULT_PROMOTION_ARTIFACT_ROOT,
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
        "--profile-artifact-root",
        type=Path,
        default=DEFAULT_PROFILE_ARTIFACT_ROOT,
    )
    parser.add_argument(
        "--particular-p-lsz-artifact-root",
        type=Path,
        default=DEFAULT_PARTICULAR_PLSZ_ARTIFACT_ROOT,
    )
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--pilot", action="store_true")
    action.add_argument("--build-full16", action="store_true")
    action.add_argument("--build-scratch", action="store_true")
    action.add_argument("--replay-matrix", metavar="MATRIX_SHA256")
    arguments = parser.parse_args()
    common = {
        "spec_path": arguments.spec,
        "promotion_artifact_root": arguments.promotion_artifact_root,
        "base_dictionary_artifact_root": arguments.base_dictionary_artifact_root,
        "extension_artifact_root": arguments.extension_artifact_root,
        "profile_artifact_root": arguments.profile_artifact_root,
        "particular_p_lsz_artifact_root": arguments.particular_p_lsz_artifact_root,
    }
    if arguments.pilot:
        common.pop("particular_p_lsz_artifact_root")
        result = run_two_profile_pilot(**common)
    elif arguments.build_full16:
        result = build_full_16_profile_matrix(**common)
    elif arguments.build_scratch:
        result = build_full_16_profile_matrix_scratch(
            artifact_root=arguments.artifact_root, **common
        )
    else:
        result = replay_full_16_profile_matrix_scratch(
            arguments.replay_matrix,
            artifact_root=arguments.artifact_root,
            **common,
        )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("ok") is True else 2


if __name__ == "__main__":
    raise SystemExit(main())
