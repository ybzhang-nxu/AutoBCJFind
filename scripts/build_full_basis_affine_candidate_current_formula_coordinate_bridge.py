#!/usr/bin/env python3
"""Build or replay the postfreeze current-formula coordinate bridge."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.full_basis_affine_candidate_current_formula_coordinate_bridge import (
    DEFAULT_FORMAL_ARTIFACT_ROOT,
    DEFAULT_SPEC_PATH,
    bridge_stage_spec_scientific_hash,
    build_coordinate_bridge_cas,
    load_bridge_stage_spec,
    replay_coordinate_bridge_cas,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Freeze answer-blind inputs in a fresh interpreter before lazily "
            "opening and symbolically embedding the known representative."
        )
    )
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument(
        "--artifact-root", type=Path, default=DEFAULT_FORMAL_ARTIFACT_ROOT
    )
    parser.add_argument("--authorize-formal-cas", action="store_true")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--status", action="store_true")
    action.add_argument("--build", action="store_true")
    action.add_argument("--replay-certificate", metavar="SHA256")
    args = parser.parse_args()

    if args.status:
        spec = load_bridge_stage_spec(args.spec)
        result = {
            "ok": True,
            "status": spec["status"],
            "stage_spec_scientific_sha256": bridge_stage_spec_scientific_hash(spec),
            "formal_CAS_authorized": spec["formal_CAS"][
                "authorized_to_write_formal_CAS"
            ],
            "current_formula_imported": False,
            "artifact_write_count": 0,
        }
    elif args.build:
        result = build_coordinate_bridge_cas(
            artifact_root=args.artifact_root,
            spec_path=args.spec,
            authorize_formal_cas=args.authorize_formal_cas,
        )
    else:
        result = replay_coordinate_bridge_cas(
            args.replay_certificate,
            artifact_root=args.artifact_root,
            spec_path=args.spec,
            authorize_formal_cas=args.authorize_formal_cas,
        )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("ok") is True else 2


if __name__ == "__main__":
    raise SystemExit(main())
