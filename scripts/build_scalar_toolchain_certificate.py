#!/usr/bin/env python3
"""Build or strictly verify the ScalarIntegralToolchainCertificate bundle."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from autobcj_minireplay.scalar_toolchain_certificate import (  # noqa: E402
    run_scalar_toolchain_certificate,
    verify_scalar_toolchain_bundle,
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--config",
        type=Path,
        default=ROOT / "config/scalar_toolchain.json",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "artifacts/scalar-toolchain",
    )
    parser.add_argument(
        "--verify-only",
        action="store_true",
        help="strictly verify the existing --output bundle without rebuilding it",
    )
    args = parser.parse_args()
    if args.verify_only:
        result = verify_scalar_toolchain_bundle(args.output, repo_root=ROOT)
    else:
        result = run_scalar_toolchain_certificate(
            args.config, args.output, repo_root=ROOT
        )
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
