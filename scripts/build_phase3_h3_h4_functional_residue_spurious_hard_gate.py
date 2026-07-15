#!/usr/bin/env python3
"""CLI for the exact H3/H4 functional residue/spurious hard gate."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.phase3_h3_h4_functional_residue_spurious_hard_gate import (
    DEFAULT_ARTIFACT_ROOT,
    DEFAULT_SPEC_PATH,
    build_registered_formal_gate,
    public_registered_formal_gate,
    replay_registered_formal_gate,
    run_readiness_audit,
)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Exact four-function H3/H4 residue and 19-factor spurious gate"
    )
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--build-formal", action="store_true")
    action.add_argument("--replay-formal", metavar="MANIFEST_SHA256")
    action.add_argument("--public-zero-write-replay", action="store_true")
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--artifact-root", type=Path, default=DEFAULT_ARTIFACT_ROOT)
    parser.add_argument("--compact", action="store_true")
    args = parser.parse_args()

    if args.build_formal:
        result = build_registered_formal_gate(
            spec_path=args.spec, artifact_root=args.artifact_root
        )
    elif args.replay_formal:
        result = replay_registered_formal_gate(
            args.replay_formal,
            spec_path=args.spec,
            artifact_root=args.artifact_root,
        )
    elif args.public_zero_write_replay:
        result = public_registered_formal_gate(
            spec_path=args.spec, artifact_root=args.artifact_root
        )
    else:
        result = run_readiness_audit(args.spec)
    print(
        json.dumps(
            result,
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":") if args.compact else None,
            indent=None if args.compact else 2,
            default=str,
        )
    )


if __name__ == "__main__":
    main()
