#!/usr/bin/env python3
"""Verify the separately pinned FIRE 6.5.2 and Wolfram deployment."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.fire_independent_reduction import inspect_fire_toolchain


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config", type=Path, default=Path("config/fire_ibp_toolchain.json")
    )
    parser.add_argument("--no-version", action="store_true")
    args = parser.parse_args()
    result = inspect_fire_toolchain(args.config, run_versions=not args.no_version)
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if result["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
