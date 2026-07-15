#!/usr/bin/env python3
"""Pilot, build, or replay the affine-particular graph-space P_LSZ projection."""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from pathlib import Path

from autobcj_minireplay.full_basis_affine_particular_p_lsz_projection import (
    DEFAULT_OUTPUT_ROOT,
    DEFAULT_SPEC_PATH,
    build_full_basis_affine_particular_p_lsz_projection,
    pilot_full_basis_affine_particular_p_lsz_projection,
    replay_full_basis_affine_particular_p_lsz_projection,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--pilot", action="store_true", help="two-pass, no-store pilot")
    action.add_argument("--build", action="store_true", help="promote formal CAS roots")
    action.add_argument("--verify", metavar="CERTIFICATE_SHA256")
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT_ROOT)
    parser.add_argument("--authorize-formal-cas", action="store_true")
    parser.add_argument("--store-clean-replay", action="store_true")
    arguments = parser.parse_args()

    if arguments.pilot:
        if arguments.authorize_formal_cas or arguments.store_clean_replay:
            parser.error("the no-store pilot accepts no CAS authorization flags")
        result = pilot_full_basis_affine_particular_p_lsz_projection(
            spec_path=arguments.spec
        )
    elif arguments.build:
        if arguments.store_clean_replay:
            parser.error("build first; clean replay is a separate strict replay")
        result = build_full_basis_affine_particular_p_lsz_projection(
            output_root=arguments.output_root,
            spec_path=arguments.spec,
            authorize_formal_cas=arguments.authorize_formal_cas,
        )
    else:
        if arguments.authorize_formal_cas and not arguments.store_clean_replay:
            parser.error("--authorize-formal-cas requires --store-clean-replay")
        result = asdict(
            replay_full_basis_affine_particular_p_lsz_projection(
                arguments.verify,
                output_root=arguments.output_root,
                spec_path=arguments.spec,
                store_clean_replay=arguments.store_clean_replay,
                authorize_formal_cas=arguments.authorize_formal_cas,
            )
        )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
