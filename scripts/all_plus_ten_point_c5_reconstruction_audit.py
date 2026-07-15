#!/usr/bin/env python3
"""Build or strictly verify the ten-point all-plus C5 reconstruction DAG."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.all_plus_c5_reconstruction import (
    DEFAULT_ARTIFACT_ROOT,
    DEFAULT_MANIFEST_PATH,
    DEFAULT_SPEC_PATH,
    verify_bundle,
    write_bundle,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST_PATH)
    parser.add_argument("--artifact-root", type=Path, default=DEFAULT_ARTIFACT_ROOT)
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--verify-only", action="store_true")
    arguments = parser.parse_args()
    if not arguments.verify_only:
        write_bundle(
            arguments.manifest,
            artifact_root=arguments.artifact_root,
            spec_path=arguments.spec,
        )
    result = verify_bundle(
        arguments.manifest,
        artifact_root=arguments.artifact_root,
        spec_path=arguments.spec,
    )
    print(
        json.dumps(
            {
                "status": result.status,
                "spec_hash": result.spec_hash,
                "manifest_hash": result.manifest_hash,
                "final_certificate_hash": result.final_certificate_hash,
                "pretarget_certificate_hash": result.pretarget_certificate_hash,
                "prediction_hash": result.prediction_hash,
                "reconstruction_hash": result.reconstruction_hash,
                "holdout_hash": result.holdout_hash,
                "target_snapshot_hash": result.target_snapshot_hash,
                "raw_values_mod_prime": result.raw_values,
                "normalized_values_mod_prime": result.normalized_values,
                "coefficient_residues_mod_prime": result.coefficient_residues,
                "coefficient_fractions": result.coefficient_fractions,
                "training_rank": result.training_rank,
                "training_nullity": result.training_nullity,
                "holdout_residuals_mod_prime": result.holdout_residuals,
                "target_residuals_mod_prime": result.target_residuals,
                "gate1a_complete": result.gate1a_complete,
                "gate1_complete": result.gate1_complete,
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
