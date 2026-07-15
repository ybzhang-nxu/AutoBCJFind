#!/usr/bin/env python3
"""Build or strictly verify the full five-point contact-basis quotient."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.full_basis_quotient import (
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
    args = parser.parse_args()
    if not args.verify_only:
        write_bundle(args.manifest, artifact_root=args.artifact_root, spec_path=args.spec)
    result = verify_bundle(
        args.manifest, artifact_root=args.artifact_root, spec_path=args.spec
    )
    print(json.dumps(result.__dict__, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
