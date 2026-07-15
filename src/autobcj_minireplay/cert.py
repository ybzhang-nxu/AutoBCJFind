from __future__ import annotations

import datetime as dt
import hashlib
import json
from pathlib import Path
from typing import Any


def stable_json_hash(value: Any) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def write_json(path: Path, value: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def certificate(
    *,
    certificate_type: str,
    stage_id: str,
    claims: dict[str, Any],
    spec_hash: str,
    producer: str = "autobcj-minireplay",
    notes: str = "",
) -> dict[str, Any]:
    payload = {
        "schema_version": 1,
        "certificate_type": certificate_type,
        "stage_id": stage_id,
        "created_at": utc_now(),
        "producer": producer,
        "spec_hash": spec_hash,
        "claims": claims,
        "notes": notes,
    }
    return {**payload, "payload_hash": stable_json_hash(payload)}
