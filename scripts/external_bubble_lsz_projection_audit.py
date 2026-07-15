#!/usr/bin/env python3
"""Build or strictly verify the scoped external-bubble LSZ projection."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.external_bubble_lsz_projection import (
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
                "manifest_hash": result.manifest_hash,
                "certificate_hash": result.certificate_hash,
                "spec_hash": result.spec_hash,
                "bridge_hash": result.bridge_hash,
                "tensor_leading_hash": result.tensor_leading_hash,
                "projection_rank": result.projected_rank,
                "projection_kernel_dimension": result.projected_kernel_dimension,
                "gate1a_external_bubble_blocker_resolved": (
                    result.external_bubble_blocker_resolved
                ),
                "gate1a_complete": result.gate1a_complete,
                "gate1_complete": result.gate1_complete,
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
