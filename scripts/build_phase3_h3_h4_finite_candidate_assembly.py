#!/usr/bin/env python3
"""Inspect, run, build, or fresh-replay the H3/H4 endpoint assembly."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.phase3_h3_h4_finite_candidate_assembly import (
    DEFAULT_ARTIFACT_ROOT,
    DEFAULT_SPEC_PATH,
    inspect_readiness_v2,
    promote_phase3_h3_h4_finite_candidate_assembly,
    replay_and_promote_phase3_h3_h4_finite_candidate_assembly,
    run_phase3_h3_h4_finite_candidate_assembly_no_store,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--artifact-root", type=Path, default=DEFAULT_ARTIFACT_ROOT)
    parser.add_argument("--source-workers", type=int)
    parser.add_argument("--reader-workers", type=int)
    parser.add_argument("--scalar-workers", type=int)
    parser.add_argument("--cache-entries", type=int)
    parser.add_argument("--authorize-formal-write", action="store_true")
    parser.add_argument("--compact", action="store_true")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--check-only", action="store_true")
    action.add_argument("--run-no-store", action="store_true")
    action.add_argument("--build-formal", action="store_true")
    action.add_argument("--replay-formal", metavar="MANIFEST_SHA256")
    arguments = parser.parse_args()
    common = {
        "source_workers": arguments.source_workers,
        "reader_workers": arguments.reader_workers,
        "scalar_workers": arguments.scalar_workers,
        "cache_entries": arguments.cache_entries,
    }
    if arguments.check_only:
        result = inspect_readiness_v2(arguments.spec)
    elif arguments.run_no_store:
        result = run_phase3_h3_h4_finite_candidate_assembly_no_store(
            arguments.spec, **common
        )
    elif arguments.build_formal:
        result = promote_phase3_h3_h4_finite_candidate_assembly(
            arguments.spec,
            artifact_root=arguments.artifact_root,
            formal_write_authorized=arguments.authorize_formal_write,
            **common,
        )
    else:
        result = replay_and_promote_phase3_h3_h4_finite_candidate_assembly(
            arguments.replay_formal,
            arguments.spec,
            artifact_root=arguments.artifact_root,
            formal_write_authorized=arguments.authorize_formal_write,
            **common,
        )
    print(
        json.dumps(
            result,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":") if arguments.compact else None,
            indent=None if arguments.compact else 2,
        )
    )
    return 0 if result.get("ok") is True else 2


if __name__ == "__main__":
    raise SystemExit(main())
