#!/usr/bin/env python3
"""Build or strictly verify the isolated BDK all-plus target certificate."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.all_plus_benchmark import (
    DEFAULT_CERTIFICATE_PATH,
    DEFAULT_CONVENTION_PATH,
    DEFAULT_HELICITY_BUNDLE,
    DEFAULT_POINT_MANIFEST,
    DEFAULT_SPEC_PATH,
    verify_all_plus_target_certificate,
    write_all_plus_target_certificate,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_CERTIFICATE_PATH)
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--conventions", type=Path, default=DEFAULT_CONVENTION_PATH)
    parser.add_argument("--helicity-bundle", type=Path, default=DEFAULT_HELICITY_BUNDLE)
    parser.add_argument("--point-manifest", type=Path, default=DEFAULT_POINT_MANIFEST)
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    kwargs = {
        "convention_path": args.conventions,
        "helicity_bundle_path": args.helicity_bundle,
        "point_manifest_path": args.point_manifest,
    }
    if args.verify_only:
        result = verify_all_plus_target_certificate(args.output, args.spec, **kwargs)
    else:
        write_all_plus_target_certificate(args.output, args.spec, **kwargs)
        result = verify_all_plus_target_certificate(args.output, args.spec, **kwargs)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
