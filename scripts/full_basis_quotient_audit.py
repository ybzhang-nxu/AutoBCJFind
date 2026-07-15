#!/usr/bin/env python3
"""Build or strictly verify the frozen five-point FullBasis quotient bundle."""

from __future__ import annotations

import argparse
import json

from autobcj_minireplay.full_basis_quotient import verify_bundle, write_bundle


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify-only", action="store_true")
    arguments = parser.parse_args()
    if not arguments.verify_only:
        print(write_bundle())
    result = verify_bundle()
    print(json.dumps(result.__dict__, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
