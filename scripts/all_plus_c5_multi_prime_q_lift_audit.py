#!/usr/bin/env python3
"""Build or strictly verify the five-prime all-plus C5 Q-lift DAG."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.all_plus_c5_multi_prime import (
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
                "CRT_hash": result.CRT_hash,
                "validation_hash": result.validation_hash,
                "post_audit_hash": result.post_audit_hash,
                "CRT_modulus": result.CRT_modulus,
                "Q_coefficients": result.Q_coefficients,
                "reconstruction_holdout_residual_count": (
                    result.reconstruction_holdout_residual_count
                ),
                "validation_residual_count": result.validation_residual_count,
                "post_audit_residual_count": result.post_audit_residual_count,
                "gate1a_within_declared_class": result.gate1a_within_class,
                "global_unconditional_gate1a_complete": (
                    result.global_gate1a_complete
                ),
                "gate1_complete": result.gate1_complete,
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
