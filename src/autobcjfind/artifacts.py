"""Minimal content-addressed artifact store with strict verification."""

from __future__ import annotations

import json
import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

from .canonical import canonical_hash, canonical_json_bytes


_KIND = re.compile(r"^[a-z][a-z0-9-]*$")
_HASH = re.compile(r"^[0-9a-f]{64}$")


class ArtifactError(ValueError):
    """Raised for malformed, replaced, or corrupted artifacts."""


@dataclass(frozen=True)
class ArtifactRef:
    kind: str
    content_hash: str
    path: Path

    def to_mapping(self) -> dict[str, str]:
        return {"kind": self.kind, "content_hash": self.content_hash}


class ArtifactStore:
    """Store immutable JSON envelopes at ``kind/sha256.json``."""

    schema_version = 1

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)

    @staticmethod
    def _validate_kind(kind: str) -> str:
        if not isinstance(kind, str) or _KIND.fullmatch(kind) is None:
            raise ArtifactError("artifact kind must match [a-z][a-z0-9-]*")
        return kind

    def put(
        self,
        kind: str,
        payload: Any,
        *,
        parents: Sequence[str] = (),
    ) -> ArtifactRef:
        kind = self._validate_kind(kind)
        parent_hashes = sorted(set(parents))
        if any(not isinstance(item, str) or _HASH.fullmatch(item) is None for item in parent_hashes):
            raise ArtifactError("parents must contain lowercase SHA-256 digests")
        scientific = {
            "schema_version": self.schema_version,
            "kind": kind,
            "payload": payload,
            "parents": parent_hashes,
        }
        digest = canonical_hash(scientific)
        envelope = dict(scientific, content_hash=digest)
        destination = self.root / kind / f"{digest}.json"
        data = json.dumps(
            envelope,
            ensure_ascii=False,
            allow_nan=False,
            indent=2,
            sort_keys=True,
        ).encode("utf-8") + b"\n"
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            existing = destination.read_bytes()
            if existing != data:
                raise ArtifactError(f"immutable artifact collision at {destination}")
        else:
            descriptor, temporary_name = tempfile.mkstemp(
                prefix=f".{digest}.", suffix=".tmp", dir=destination.parent
            )
            try:
                with os.fdopen(descriptor, "wb") as stream:
                    stream.write(data)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temporary_name, destination)
            finally:
                try:
                    os.unlink(temporary_name)
                except FileNotFoundError:
                    pass
        return ArtifactRef(kind, digest, destination)

    def get(self, kind: str, content_hash: str) -> dict[str, Any]:
        kind = self._validate_kind(kind)
        if not isinstance(content_hash, str) or _HASH.fullmatch(content_hash) is None:
            raise ArtifactError("content_hash must be a lowercase SHA-256 digest")
        path = self.root / kind / f"{content_hash}.json"
        try:
            envelope = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise ArtifactError(f"cannot read artifact {path}: {exc}") from exc
        if not isinstance(envelope, Mapping):
            raise ArtifactError("artifact envelope must be a mapping")
        required = {"schema_version", "kind", "payload", "parents", "content_hash"}
        if set(envelope) != required:
            raise ArtifactError("artifact envelope has missing or unhashed fields")
        if envelope["schema_version"] != self.schema_version:
            raise ArtifactError("unsupported artifact schema version")
        parents = envelope["parents"]
        if not isinstance(parents, list) or parents != sorted(set(parents)):
            raise ArtifactError("artifact parents must be a sorted unique JSON array")
        if any(not isinstance(item, str) or _HASH.fullmatch(item) is None for item in parents):
            raise ArtifactError("artifact parents contain an invalid hash")
        scientific = {key: envelope[key] for key in required - {"content_hash"}}
        if envelope["kind"] != kind or envelope["content_hash"] != content_hash:
            raise ArtifactError("artifact identity does not match its path")
        if canonical_hash(scientific) != content_hash:
            raise ArtifactError("artifact content hash mismatch")
        # Force validation of strict canonical-JSON eligibility as well.
        canonical_json_bytes(envelope)
        return dict(envelope)


__all__ = ["ArtifactError", "ArtifactRef", "ArtifactStore"]
