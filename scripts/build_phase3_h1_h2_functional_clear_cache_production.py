#!/usr/bin/env python3
"""CLI for the target-unread H1/H2 exact cached functional production path."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys


for _key in (
    "OMP_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "MKL_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
):
    os.environ[_key] = "1"
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
sys.dont_write_bytecode = True

from autobcj_minireplay.phase3_h1_h2_current_formula_rational_function_theorem import (  # noqa: E402
    PROFILE_IDS,
)
from autobcj_minireplay.phase3_h1_h2_functional_clear_cache_production import (  # noqa: E402
    DEFAULT_SPEC_PATH,
    combine_full_profile_AB_evidence,
    inspect_resource_gate,
    run_full_profile_AB_unprivileged,
    run_two_lane_full_profile_AB_unprivileged,
    run_real_H1_lightweight_equivalence,
    run_synthetic_batch_equivalence,
    status,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        choices=(
            "status",
            "resource-status",
            "synthetic-batch-AB",
            "real-H1-lightweight-AB",
            "full-profile-AB",
            "full-profile-AB-two-lane",
            "combine-full-profile-AB",
        ),
    )
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--profile", choices=PROFILE_IDS)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--future-two-lane", action="store_true")
    parser.add_argument("--authorize-real-lightweight-probe", action="store_true")
    parser.add_argument("--authorize-full-profile-AB", action="store_true")
    parser.add_argument("--authorize-expensive-31-graph", action="store_true")
    parser.add_argument("--authorize-two-lane-spawn", action="store_true")
    parser.add_argument("--campaign-id")
    parser.add_argument("--campaign-run-id")
    parser.add_argument("--progress-path", type=Path)
    parser.add_argument("--progress-run-id")
    parser.add_argument(
        "--evidence-records-json",
        "--profile-records-json",
        dest="evidence_records_json",
        type=Path,
    )
    parser.add_argument("--authorize-progress-write", action="store_true")
    arguments = parser.parse_args()

    if arguments.action == "status":
        result = status(spec_path=arguments.spec)
    elif arguments.action == "resource-status":
        result = inspect_resource_gate(future_two_lane=arguments.future_two_lane)
    elif arguments.action == "synthetic-batch-AB":
        result = run_synthetic_batch_equivalence(repeats=arguments.repeats)
    elif arguments.action == "real-H1-lightweight-AB":
        result = run_real_H1_lightweight_equivalence(
            authorize_real_lightweight_probe=(
                arguments.authorize_real_lightweight_probe
            ),
            repeats=arguments.repeats,
        )
    elif arguments.action == "full-profile-AB":
        if arguments.profile is None:
            parser.error("full-profile-AB requires --profile")
        result = run_full_profile_AB_unprivileged(
            arguments.profile,
            spec_path=arguments.spec,
            authorize_full_profile_AB=arguments.authorize_full_profile_AB,
            authorize_expensive_31_graph=arguments.authorize_expensive_31_graph,
            campaign_id=arguments.campaign_id,
            campaign_run_id=arguments.campaign_run_id,
            progress_path=arguments.progress_path,
            progress_run_id=arguments.progress_run_id,
            authorize_progress_write=arguments.authorize_progress_write,
        )
    elif arguments.action == "full-profile-AB-two-lane":
        result = run_two_lane_full_profile_AB_unprivileged(
            spec_path=arguments.spec,
            authorize_full_profile_AB=arguments.authorize_full_profile_AB,
            authorize_expensive_31_graph=arguments.authorize_expensive_31_graph,
            authorize_two_lane_spawn=arguments.authorize_two_lane_spawn,
            authorize_progress_write=arguments.authorize_progress_write,
            campaign_id=arguments.campaign_id,
            campaign_run_id=arguments.campaign_run_id,
        )
    else:
        if arguments.evidence_records_json is None:
            parser.error("combine-full-profile-AB requires --evidence-records-json")
        try:
            records = json.loads(
                arguments.evidence_records_json.read_text(encoding="utf-8")
            )
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            parser.error(f"cannot read profile A/B evidence pins: {exc}")
        result = combine_full_profile_AB_evidence(records)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
