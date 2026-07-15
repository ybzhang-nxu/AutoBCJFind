"""Small built-in counterparts of the public YAML examples."""

from __future__ import annotations

from typing import Any


DEMO_SPECS: dict[str, dict[str, Any]] = {
    "left-obstruction": {
        "schema_version": 1,
        "stage_id": "left-obstruction-column-demo",
        "variables": ["x"],
        "equations": ["c0", "c1"],
        "matrix": [[1], [1]],
        "target": [0, 1],
        "proposals": [
            {
                "id": "introduce-slack-column",
                "action": "add_column",
                "name": "slack",
                "coefficients": [0, 1],
            }
        ],
        "max_steps": 3,
    },
    "right-kernel": {
        "schema_version": 1,
        "stage_id": "right-kernel-row-demo",
        "variables": ["x", "y"],
        "equations": ["c0"],
        "matrix": [[1, 0]],
        "target": [1],
        "proposals": [
            {
                "id": "fix-y-row",
                "action": "add_row",
                "name": "normalization",
                "coefficients": [0, 1],
                "rhs": 2,
            }
        ],
        "max_steps": 3,
    },
}


__all__ = ["DEMO_SPECS"]
