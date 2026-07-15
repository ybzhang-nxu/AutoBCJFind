#!/usr/bin/env python3
"""Build or strictly verify the ten-point MHV pole/scheme gate bundle."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.mhv_pole_scheme_gate import (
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
                "certificate_hash": result.certificate_hash,
                "prediction_hash": result.prediction_hash,
                "target_snapshot_hash": result.target_snapshot_hash,
                "point_count": result.point_count,
                "residual_manifest_hash": result.residual_manifest_hash,
                "Euclidean_finite_smoke_complete": (
                    result.euclidean_finite_smoke_complete
                ),
                "gate1b_complete": result.gate1b_complete,
                "gate1_complete": result.gate1_complete,
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
