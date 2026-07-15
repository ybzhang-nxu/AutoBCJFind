#!/usr/bin/env python3
"""Audit, build, or replay the root-last affine profile-matrix promotion."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay import (
    full_basis_affine_particular_physical_helicity_profile_matrix as discovery,
)
from autobcj_minireplay.full_basis_affine_particular_physical_helicity_profile_matrix_promotion import (
    DEFAULT_ARTIFACT_ROOT,
    DEFAULT_SPEC_PATH,
    audit_no_store,
    build_formal_discovery_objects,
    replay_and_promote_formal,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Root-last promotion of 16 exact affine profile maps. Formal build "
            "depends only on repository upstreams and never reads scratch."
        )
    )
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--artifact-root", type=Path, default=DEFAULT_ARTIFACT_ROOT)
    parser.add_argument(
        "--promotion-artifact-root",
        type=Path,
        default=discovery.DEFAULT_PROMOTION_ARTIFACT_ROOT,
    )
    parser.add_argument(
        "--particular-p-lsz-artifact-root",
        type=Path,
        default=discovery.DEFAULT_PARTICULAR_PLSZ_ARTIFACT_ROOT,
    )
    parser.add_argument(
        "--base-dictionary-artifact-root",
        type=Path,
        default=discovery.DEFAULT_BASE_DICTIONARY_ARTIFACT_ROOT,
    )
    parser.add_argument(
        "--extension-artifact-root",
        type=Path,
        default=discovery.DEFAULT_EXTENSION_ARTIFACT_ROOT,
    )
    parser.add_argument(
        "--profile-artifact-root",
        type=Path,
        default=discovery.DEFAULT_PROFILE_ARTIFACT_ROOT,
    )
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--audit-no-store", action="store_true")
    action.add_argument("--build-formal", action="store_true")
    action.add_argument("--replay-and-promote", action="store_true")
    arguments = parser.parse_args()
    common = {
        "spec_path": arguments.spec,
        "artifact_root": arguments.artifact_root,
        "promotion_artifact_root": arguments.promotion_artifact_root,
        "particular_p_lsz_artifact_root": arguments.particular_p_lsz_artifact_root,
        "base_dictionary_artifact_root": arguments.base_dictionary_artifact_root,
        "extension_artifact_root": arguments.extension_artifact_root,
        "profile_artifact_root": arguments.profile_artifact_root,
    }
    if arguments.audit_no_store:
        result = audit_no_store(spec_path=arguments.spec)
    elif arguments.build_formal:
        result = build_formal_discovery_objects(**common)
    else:
        result = replay_and_promote_formal(**common)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("ok") is True else 2


if __name__ == "__main__":
    raise SystemExit(main())
