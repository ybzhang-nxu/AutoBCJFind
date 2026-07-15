#!/usr/bin/env python3
"""Build or strictly verify the external-bubble tensor-leading audit bundle."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.external_bubble_tensor_leading import (
    DEFAULT_ARTIFACT_ROOT,
    DEFAULT_BRIDGE_PATH,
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
    parser.add_argument("--bridge", type=Path, default=DEFAULT_BRIDGE_PATH)
    parser.add_argument("--verify-only", action="store_true")
    arguments = parser.parse_args()
    if not arguments.verify_only:
        write_bundle(
            arguments.manifest,
            artifact_root=arguments.artifact_root,
            spec_path=arguments.spec,
            bridge_path=arguments.bridge,
        )
    result = verify_bundle(
        arguments.manifest,
        artifact_root=arguments.artifact_root,
        spec_path=arguments.spec,
        bridge_path=arguments.bridge,
    )
    print(
        json.dumps(
            {
                "status": result.status,
                "manifest_hash": result.manifest_hash,
                "certificate_hash": result.certificate_hash,
                "spec_hash": result.spec_hash,
                "bridge_hash": result.bridge_hash,
                "family_count": result.family_count,
                "nonzero_leading_family_count": result.nonzero_leading_family_count,
                "gate1_complete": result.gate1_complete,
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
