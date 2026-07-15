from __future__ import annotations

import json
from pathlib import Path
from typing import Any

try:
    import yaml
except Exception:  # pragma: no cover - fallback is tested through JSON-compatible specs only.
    yaml = None

from .cert import stable_json_hash


def load_spec(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() in {".yaml", ".yml"}:
        if yaml is None:
            raise RuntimeError("PyYAML is required for YAML StageSpec files")
        data = yaml.safe_load(text)
    else:
        data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("StageSpec must be a mapping")
    if not data.get("stage_id"):
        raise ValueError("StageSpec must contain stage_id")
    return data


def spec_hash(spec: dict[str, Any]) -> str:
    return stable_json_hash(spec)
