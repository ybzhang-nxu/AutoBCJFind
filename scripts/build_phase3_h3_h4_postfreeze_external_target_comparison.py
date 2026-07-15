#!/usr/bin/env python3
"""CLI for the fail-closed H3/H4 post-freeze target successor."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.phase3_h3_h4_postfreeze_external_target_comparison import (
    DEFAULT_ARTIFACT_ROOT,
    DEFAULT_FINITE_ARTIFACT_ROOT,
    DEFAULT_SPEC_PATH,
    inspect_readiness,
    promote_postfreeze_target_blocker,
    replay_and_register_postfreeze_target_blocker,
    run_postfreeze_external_target_comparison_no_store,
)


def main() -> int:
    parser = argparse.ArgumentParser()
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--check-only", action="store_true")
    actions.add_argument("--run-no-store", action="store_true")
    actions.add_argument("--build-formal", action="store_true")
    actions.add_argument("--replay-formal", metavar="FINAL_MANIFEST_SHA256")
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument(
        "--finite-artifact-root", type=Path, default=DEFAULT_FINITE_ARTIFACT_ROOT
    )
    parser.add_argument("--artifact-root", type=Path, default=DEFAULT_ARTIFACT_ROOT)
    parser.add_argument("--authorize-formal-write", action="store_true")
    arguments = parser.parse_args()

    if arguments.check_only:
        result = inspect_readiness(arguments.spec)
    elif arguments.run_no_store:
        result = run_postfreeze_external_target_comparison_no_store(
            arguments.spec, finite_artifact_root=arguments.finite_artifact_root
        )
    elif arguments.build_formal:
        result = promote_postfreeze_target_blocker(
            arguments.spec,
            finite_artifact_root=arguments.finite_artifact_root,
            artifact_root=arguments.artifact_root,
            formal_write_authorized=arguments.authorize_formal_write,
        )
    else:
        result = replay_and_register_postfreeze_target_blocker(
            arguments.replay_formal,
            arguments.spec,
            finite_artifact_root=arguments.finite_artifact_root,
            artifact_root=arguments.artifact_root,
            formal_write_authorized=arguments.authorize_formal_write,
        )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
