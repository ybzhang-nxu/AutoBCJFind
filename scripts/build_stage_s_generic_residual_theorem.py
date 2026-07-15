#!/usr/bin/env python3
"""Run, promote, or strictly replay the exact generic Stage-S theorem."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from autobcj_minireplay.artifact_dag import canonical_json_hash
from autobcj_minireplay.stage_s_generic_residual_theorem import (
    DEFAULT_ARTIFACT_ROOT,
    StageSGenericResidualTheoremError,
    load_all207_weight_store,
    load_frozen_inputs,
    load_spec,
    promote_stage_s_generic_residual_theorem,
    prove_all207_global_rows_no_store,
    prove_direction0_five_variable_newton_crosscheck,
    prove_direction_explicit_sparse_crosscheck,
    replay_and_promote_stage_s_generic_residual_theorem,
)


def main() -> int:
    parser = argparse.ArgumentParser()
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--discover-no-store", action="store_true")
    action.add_argument("--build-formal", action="store_true")
    action.add_argument("--replay-formal", metavar="CERTIFICATE_SHA256")
    action.add_argument("--direction0-newton", action="store_true")
    action.add_argument("--explicit-sparse-crosscheck", action="store_true")
    parser.add_argument("--direction-index", type=int, default=0)
    parser.add_argument("--row-limit", type=int)
    parser.add_argument("--row-position", type=int)
    parser.add_argument("--workers", type=int, default=24)
    parser.add_argument("--emit-progress", action="store_true")
    parser.add_argument("--artifact-root", type=Path, default=DEFAULT_ARTIFACT_ROOT)
    args = parser.parse_args()
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
    os.environ.setdefault("MKL_NUM_THREADS", "1")
    spec, raw_hash, scientific_hash = load_spec()
    frozen = load_frozen_inputs(spec, worker_count=args.workers)
    if args.discover_no_store or args.build_formal or args.replay_formal:
        if (
            args.direction_index != 0
            or args.row_limit is not None
            or args.row_position is not None
        ):
            raise StageSGenericResidualTheoremError(
                "all207 modes do not accept direction or row filtering"
            )
        weights = load_all207_weight_store(
            spec, frozen, worker_count=args.workers
        )
        proof = prove_all207_global_rows_no_store(
            weights, emit_progress=args.emit_progress
        )
        if args.build_formal:
            result = promote_stage_s_generic_residual_theorem(
                spec,
                scientific_hash,
                frozen,
                weights,
                proof,
                artifact_root=args.artifact_root,
                formal_write_authorized=True,
            )
        elif args.replay_formal:
            result = replay_and_promote_stage_s_generic_residual_theorem(
                spec,
                scientific_hash,
                frozen,
                weights,
                proof,
                args.replay_formal,
                artifact_root=args.artifact_root,
                formal_write_authorized=True,
            )
        else:
            result = {
                "global_row_count": proof["global_row_count"],
                "direction_count": 207,
                "all207_global_proof_root_sha256": proof[
                    "all207_global_proof_root_sha256"
                ],
                "schedule_sha256": proof["schedule_sha256"],
                "global_row_proofs_sha256": canonical_json_hash(
                    proof["global_row_proofs"]
                ),
                "direction_ledgers_sha256": canonical_json_hash(
                    proof["direction_ledgers"]
                ),
                "performance_rows_sha256": canonical_json_hash(
                    proof["performance_rows"]
                ),
                "resource_gate_events": proof["resource_gate_events"],
                "formal_CAS_written": False,
            }
    elif args.direction0_newton:
        if (
            args.direction_index != 0
            or args.row_limit is not None
            or args.row_position is not None
        ):
            raise StageSGenericResidualTheoremError(
                "direction0-newton consumes all 60 registered rows without filtering"
            )
        result = prove_direction0_five_variable_newton_crosscheck(
            spec, frozen, worker_count=args.workers
        )
    else:
        result = prove_direction_explicit_sparse_crosscheck(
            spec,
            frozen,
            args.direction_index,
            row_limit=args.row_limit,
            row_position=args.row_position,
        )
    print(
        json.dumps(
            {
                "stage_id": spec["stage_id"],
                "stage_spec_raw_sha256": raw_hash,
                "stage_spec_scientific_sha256": scientific_hash,
                "formal_CAS_written": result.get("formal_CAS_written", False),
                "result": result,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
