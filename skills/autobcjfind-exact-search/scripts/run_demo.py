#!/usr/bin/env python3
"""Run the two tiny exact feedback demonstrations shipped with AutoBCJFind."""

from __future__ import annotations

import subprocess
import sys
import os
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]


def main() -> int:
    specs = (
        ROOT / "examples" / "stagespec_left_obstruction.yaml",
        ROOT / "examples" / "stagespec_right_kernel.yaml",
    )
    environment = os.environ.copy()
    source_root = str(ROOT / "src")
    previous = environment.get("PYTHONPATH")
    environment["PYTHONPATH"] = (
        source_root if not previous else os.pathsep.join((source_root, previous))
    )
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    for spec in specs:
        if not spec.is_file():
            raise SystemExit(f"missing demonstration StageSpec: {spec}")
        subprocess.run(
            [sys.executable, "-m", "autobcjfind", "run", str(spec)],
            cwd=ROOT,
            env=environment,
            check=True,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
