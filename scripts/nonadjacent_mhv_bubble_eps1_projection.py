#!/usr/bin/env python3
"""Build or strictly verify the nonadjacent-MHV bubble-epsilon1 projection."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.nonadjacent_mhv_bubble_eps1_projection import (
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
                "evidence_hash": result.evidence_hash,
                "projection_hash": result.projection_hash,
                "certificate_hash": result.certificate_hash,
                "point_count": result.point_count,
                "scheme_projection_count": result.scheme_projection_count,
                "spurious_bubble_locus_count": result.spurious_bubble_locus_count,
                "individual_scheme_spurious_term_count": (
                    result.individual_scheme_spurious_term_count
                ),
                "finite_target_verified": result.finite_target_verified,
                "external_field_equivalence_complete": (
                    result.external_field_equivalence_complete
                ),
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
