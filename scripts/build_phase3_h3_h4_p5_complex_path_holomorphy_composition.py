#!/usr/bin/env python3
"""Run or inspect the target-unread P5 complex-path composition layer."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.phase3_h3_h4_p5_complex_path_holomorphy_composition import (
    DEFAULT_SPEC_PATH,
    load_spec,
    run_phase3_h3_h4_p5_complex_path_holomorphy_composition_no_store,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--source-workers", type=int)
    parser.add_argument("--reader-workers", type=int)
    parser.add_argument("--cache-entries", type=int)
    parser.add_argument("--check-only", action="store_true")
    parser.add_argument("--compact", action="store_true")
    args = parser.parse_args()
    if args.check_only:
        spec, raw_hash, scientific_hash = load_spec(args.spec)
        result = {
            "ok": True,
            "stage_id": spec["stage_id"],
            "status": spec["status"],
            "stage_spec_raw_sha256": raw_hash,
            "stage_spec_scientific_sha256": scientific_hash,
            "check_only": True,
        }
    else:
        result = run_phase3_h3_h4_p5_complex_path_holomorphy_composition_no_store(
            args.spec,
            source_workers=args.source_workers,
            reader_workers=args.reader_workers,
            cache_entries=args.cache_entries,
        )
    print(
        json.dumps(
            result,
            sort_keys=True,
            separators=(",", ":") if args.compact else None,
            indent=None if args.compact else 2,
        )
    )
    return 0 if result.get("ok") else 2


if __name__ == "__main__":
    raise SystemExit(main())
