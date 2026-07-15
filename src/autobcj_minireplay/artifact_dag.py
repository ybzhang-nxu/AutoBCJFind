"""Content-addressed artifacts and dependency-closed bundle manifests.

The artifact hash is deliberately a *scientific* hash: it covers the artifact
type, StageSpec hash, payload, and upstream artifact hashes.  Volatile run
metadata (for example ``created_at``) lives in the optional ``metadata`` field
and is not part of that hash.

This module has no dependency on the replay or certificate layers so that raw
solver outputs and every downstream audit can share the same trust primitive.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Mapping, Sequence


ARTIFACT_SCHEMA_VERSION = 1
BUNDLE_SCHEMA_VERSION = 1
BUNDLE_MANIFEST_TYPE = "artifact_bundle_manifest"

_HASH_LENGTH = 64
_SCIENTIFIC_FIELDS = (
    "schema_version",
    "artifact_type",
    "spec_hash",
    "payload",
    "upstream_hashes",
)
_REQUIRED_ARTIFACT_FIELDS = frozenset((*_SCIENTIFIC_FIELDS, "content_hash"))
_ALLOWED_ARTIFACT_FIELDS = frozenset((*_REQUIRED_ARTIFACT_FIELDS, "metadata"))
_MEMBER_FIELDS = frozenset(
    ("path", "artifact_type", "spec_hash", "content_hash", "upstream_hashes")
)


class ArtifactDAGError(ValueError):
    """Base class for malformed or cryptographically inconsistent artifacts."""


class CanonicalJSONError(ArtifactDAGError):
    """Raised when a value cannot be represented as strict canonical JSON."""


class ArtifactValidationError(ArtifactDAGError):
    """Raised when an artifact envelope does not match its content hash."""


class BundleValidationError(ArtifactDAGError):
    """Raised when a bundle is incomplete or differs from its manifest."""


@dataclass(frozen=True)
class BundleVerification:
    """Successful bundle verification result, ordered upstream-first."""

    manifest_hash: str
    artifact_count: int
    root_hashes: tuple[str, ...]
    topological_hashes: tuple[str, ...]


def _validate_json_value(value: Any, location: str = "$") -> None:
    """Reject Python extensions that have no portable JSON interpretation."""

    if value is None or isinstance(value, (str, bool, int)):
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise CanonicalJSONError(f"{location}: non-finite floats are not valid JSON")
        return
    if isinstance(value, list):
        for index, item in enumerate(value):
            _validate_json_value(item, f"{location}[{index}]")
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise CanonicalJSONError(f"{location}: JSON object keys must be strings")
            _validate_json_value(item, f"{location}.{key}")
        return
    raise CanonicalJSONError(
        f"{location}: unsupported JSON value of type {type(value).__name__}"
    )


def canonical_json_bytes(value: Any) -> bytes:
    """Return deterministic UTF-8 JSON with sorted keys and no whitespace.

    Unlike ``json.dumps`` defaults, this rejects NaN/infinity, non-string map
    keys, tuples, and custom encoders.  Thus two accepted values with the same
    JSON tree have the same bytes on every supported Python version.
    """

    _validate_json_value(value)
    try:
        encoded = json.dumps(
            value,
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        )
    except (TypeError, ValueError) as exc:  # defensive; validation is explicit above
        raise CanonicalJSONError(str(exc)) from exc
    return encoded.encode("utf-8")


def canonical_json_hash(value: Any) -> str:
    """Return the lowercase SHA-256 digest of :func:`canonical_json_bytes`."""

    return hashlib.sha256(canonical_json_bytes(value)).hexdigest()


def _json_clone(value: Any) -> Any:
    """Detach accepted JSON data from caller-owned mutable containers."""

    return json.loads(canonical_json_bytes(value).decode("utf-8"))


def _require_hash(value: Any, field: str) -> str:
    if not isinstance(value, str) or len(value) != _HASH_LENGTH:
        raise ArtifactValidationError(f"{field} must be a 64-character SHA-256 hex digest")
    if value != value.lower() or any(char not in "0123456789abcdef" for char in value):
        raise ArtifactValidationError(f"{field} must be a lowercase SHA-256 hex digest")
    return value


def _normalise_upstream_hashes(upstream_hashes: Sequence[str]) -> list[str]:
    if isinstance(upstream_hashes, (str, bytes)):
        raise ArtifactValidationError("upstream_hashes must be a sequence of hashes")
    hashes = [_require_hash(value, "upstream_hashes[]") for value in upstream_hashes]
    return sorted(set(hashes))


def _scientific_content(envelope: Mapping[str, Any]) -> dict[str, Any]:
    return {field: envelope[field] for field in _SCIENTIFIC_FIELDS}


def make_artifact(
    *,
    artifact_type: str,
    spec_hash: str,
    payload: Any,
    upstream_hashes: Sequence[str] = (),
    metadata: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Create a content-addressed artifact envelope.

    ``metadata`` is stored verbatim (after a JSON-safe clone) but excluded from
    ``content_hash``.  Scientific inputs must therefore be placed in ``payload``
    rather than metadata.
    """

    if not isinstance(artifact_type, str) or not artifact_type.strip():
        raise ArtifactValidationError("artifact_type must be a non-empty string")
    _require_hash(spec_hash, "spec_hash")
    normalised_upstreams = _normalise_upstream_hashes(upstream_hashes)
    envelope: dict[str, Any] = {
        "schema_version": ARTIFACT_SCHEMA_VERSION,
        "artifact_type": artifact_type,
        "spec_hash": spec_hash,
        "payload": _json_clone(payload),
        "upstream_hashes": normalised_upstreams,
    }
    envelope["content_hash"] = canonical_json_hash(_scientific_content(envelope))
    if metadata is not None:
        if not isinstance(metadata, Mapping):
            raise ArtifactValidationError("metadata must be a JSON object")
        cloned_metadata = _json_clone(dict(metadata))
        if not isinstance(cloned_metadata, dict):  # pragma: no cover - guarded above
            raise ArtifactValidationError("metadata must be a JSON object")
        envelope["metadata"] = cloned_metadata
    return envelope


def verify_artifact(envelope: Mapping[str, Any]) -> str:
    """Validate an envelope and recompute its scientific content hash.

    Returns the verified content hash.  Unknown top-level fields are rejected so
    that unhashed scientific data cannot accidentally be added to the envelope.
    """

    if not isinstance(envelope, Mapping):
        raise ArtifactValidationError("artifact envelope must be a JSON object")
    fields = frozenset(envelope)
    missing = sorted(_REQUIRED_ARTIFACT_FIELDS - fields)
    unknown = sorted(fields - _ALLOWED_ARTIFACT_FIELDS)
    if missing:
        raise ArtifactValidationError(f"artifact envelope is missing fields: {missing}")
    if unknown:
        raise ArtifactValidationError(f"artifact envelope has unhashed fields: {unknown}")
    if envelope["schema_version"] != ARTIFACT_SCHEMA_VERSION:
        raise ArtifactValidationError(
            f"unsupported artifact schema_version: {envelope['schema_version']!r}"
        )
    if not isinstance(envelope["artifact_type"], str) or not envelope["artifact_type"].strip():
        raise ArtifactValidationError("artifact_type must be a non-empty string")
    _require_hash(envelope["spec_hash"], "spec_hash")
    if not isinstance(envelope["upstream_hashes"], list):
        raise ArtifactValidationError("upstream_hashes must be a JSON array")
    normalised = _normalise_upstream_hashes(envelope["upstream_hashes"])
    if envelope["upstream_hashes"] != normalised:
        raise ArtifactValidationError("upstream_hashes must be sorted and unique")
    _validate_json_value(envelope["payload"], "$.payload")
    if "metadata" in envelope:
        if not isinstance(envelope["metadata"], dict):
            raise ArtifactValidationError("metadata must be a JSON object")
        _validate_json_value(envelope["metadata"], "$.metadata")

    claimed_hash = _require_hash(envelope["content_hash"], "content_hash")
    computed_hash = canonical_json_hash(_scientific_content(envelope))
    if claimed_hash != computed_hash:
        raise ArtifactValidationError(
            f"content hash mismatch: claimed {claimed_hash}, computed {computed_hash}"
        )
    return computed_hash


def write_artifact(path: str | Path, envelope: Mapping[str, Any]) -> Path:
    """Validate and write an artifact as readable, deterministic JSON."""

    verify_artifact(envelope)
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(envelope, ensure_ascii=False, allow_nan=False, indent=2, sort_keys=True)
        + "\n",
        encoding="utf-8",
    )
    return output


def read_artifact(
    path: str | Path, *, expected_content_hash: str | None = None
) -> dict[str, Any]:
    """Read an artifact and always recompute its scientific content hash."""

    source = Path(path)
    try:
        value = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ArtifactValidationError(f"cannot read artifact {source}: {exc}") from exc
    if not isinstance(value, dict):
        raise ArtifactValidationError(f"artifact {source} must contain a JSON object")
    try:
        verified_hash = verify_artifact(value)
    except ArtifactValidationError as exc:
        raise ArtifactValidationError(f"artifact {source} failed validation: {exc}") from exc
    if expected_content_hash is not None:
        _require_hash(expected_content_hash, "expected_content_hash")
        if verified_hash != expected_content_hash:
            raise ArtifactValidationError(
                f"artifact {source} replacement detected: expected "
                f"{expected_content_hash}, found {verified_hash}"
            )
    return value


def _normalise_logical_path(value: Any) -> str:
    if not isinstance(value, str) or not value or "\\" in value:
        raise BundleValidationError("artifact paths must be non-empty POSIX relative paths")
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts or path.as_posix() != value or value == ".":
        raise BundleValidationError(f"unsafe or non-canonical artifact path: {value!r}")
    return value


def _member_record(path: str, artifact: Mapping[str, Any]) -> dict[str, Any]:
    verify_artifact(artifact)
    return {
        "path": _normalise_logical_path(path),
        "artifact_type": artifact["artifact_type"],
        "spec_hash": artifact["spec_hash"],
        "content_hash": artifact["content_hash"],
        "upstream_hashes": list(artifact["upstream_hashes"]),
    }


def _validate_graph(
    members: Sequence[Mapping[str, Any]], root_hashes: Sequence[str]
) -> tuple[str, ...]:
    by_hash: dict[str, Mapping[str, Any]] = {}
    for member in members:
        content_hash = member["content_hash"]
        if content_hash in by_hash:
            raise BundleValidationError(
                f"duplicate artifact content hash in bundle: {content_hash}"
            )
        by_hash[content_hash] = member

    missing_dependencies = sorted(
        {
            upstream
            for member in members
            for upstream in member["upstream_hashes"]
            if upstream not in by_hash
        }
    )
    if missing_dependencies:
        raise BundleValidationError(
            f"dependency closure is missing upstream hashes: {missing_dependencies}"
        )
    missing_roots = sorted(set(root_hashes) - set(by_hash))
    if missing_roots:
        raise BundleValidationError(f"bundle roots are missing: {missing_roots}")

    visiting: set[str] = set()
    visited: set[str] = set()
    ordered: list[str] = []

    def visit(content_hash: str) -> None:
        if content_hash in visited:
            return
        if content_hash in visiting:
            raise BundleValidationError(f"artifact dependency cycle at {content_hash}")
        visiting.add(content_hash)
        for upstream in by_hash[content_hash]["upstream_hashes"]:
            visit(upstream)
        visiting.remove(content_hash)
        visited.add(content_hash)
        ordered.append(content_hash)

    for root_hash in root_hashes:
        visit(root_hash)
    unreachable = sorted(set(by_hash) - visited)
    if unreachable:
        raise BundleValidationError(
            f"bundle contains artifacts outside the root dependency closure: {unreachable}"
        )
    return tuple(ordered)


def make_bundle_manifest(
    artifacts: Mapping[str, Mapping[str, Any]],
    *,
    spec_hash: str,
    root_hashes: Sequence[str] | None = None,
    metadata: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Create a manifest that path-binds a complete artifact dependency DAG.

    Mapping keys are bundle-relative POSIX paths.  If ``root_hashes`` is omitted,
    every artifact not consumed by another artifact is treated as a root.  All
    members must be reachable from those roots and share ``spec_hash``.
    """

    _require_hash(spec_hash, "spec_hash")
    if not artifacts:
        raise BundleValidationError("a bundle must contain at least one artifact")
    members = sorted(
        (_member_record(path, artifact) for path, artifact in artifacts.items()),
        key=lambda member: member["path"],
    )
    paths = [member["path"] for member in members]
    if len(paths) != len(set(paths)):
        raise BundleValidationError("bundle artifact paths must be unique")
    wrong_specs = [member["path"] for member in members if member["spec_hash"] != spec_hash]
    if wrong_specs:
        raise BundleValidationError(
            f"bundle artifacts do not match manifest spec_hash: {wrong_specs}"
        )

    all_hashes = {member["content_hash"] for member in members}
    consumed_hashes = {
        upstream for member in members for upstream in member["upstream_hashes"]
    }
    if root_hashes is None:
        roots = sorted(all_hashes - consumed_hashes)
    else:
        roots = _normalise_upstream_hashes(root_hashes)
    if not roots:
        raise BundleValidationError("bundle must have at least one dependency root")
    _validate_graph(members, roots)

    payload = {
        "bundle_schema_version": BUNDLE_SCHEMA_VERSION,
        "members": members,
        "root_hashes": roots,
    }
    return make_artifact(
        artifact_type=BUNDLE_MANIFEST_TYPE,
        spec_hash=spec_hash,
        payload=payload,
        upstream_hashes=roots,
        metadata=metadata,
    )


def _parse_manifest(manifest: Mapping[str, Any]) -> tuple[list[dict[str, Any]], list[str]]:
    verify_artifact(manifest)
    if manifest["artifact_type"] != BUNDLE_MANIFEST_TYPE:
        raise BundleValidationError(
            f"expected {BUNDLE_MANIFEST_TYPE!r}, found {manifest['artifact_type']!r}"
        )
    payload = manifest["payload"]
    if not isinstance(payload, dict) or set(payload) != {
        "bundle_schema_version",
        "members",
        "root_hashes",
    }:
        raise BundleValidationError("bundle manifest payload has an invalid shape")
    if payload["bundle_schema_version"] != BUNDLE_SCHEMA_VERSION:
        raise BundleValidationError(
            f"unsupported bundle schema_version: {payload['bundle_schema_version']!r}"
        )
    if not isinstance(payload["members"], list) or not payload["members"]:
        raise BundleValidationError("bundle manifest members must be a non-empty array")
    if not isinstance(payload["root_hashes"], list):
        raise BundleValidationError("bundle manifest root_hashes must be an array")
    roots = _normalise_upstream_hashes(payload["root_hashes"])
    if payload["root_hashes"] != roots or manifest["upstream_hashes"] != roots:
        raise BundleValidationError(
            "manifest upstream_hashes and sorted payload root_hashes must agree"
        )

    members: list[dict[str, Any]] = []
    for index, raw_member in enumerate(payload["members"]):
        if not isinstance(raw_member, dict) or set(raw_member) != _MEMBER_FIELDS:
            raise BundleValidationError(f"manifest member {index} has an invalid shape")
        member = dict(raw_member)
        member["path"] = _normalise_logical_path(member["path"])
        if not isinstance(member["artifact_type"], str) or not member["artifact_type"].strip():
            raise BundleValidationError(f"manifest member {index} has invalid artifact_type")
        _require_hash(member["spec_hash"], f"members[{index}].spec_hash")
        _require_hash(member["content_hash"], f"members[{index}].content_hash")
        if not isinstance(member["upstream_hashes"], list):
            raise BundleValidationError(
                f"manifest member {index} upstream_hashes must be an array"
            )
        normalised = _normalise_upstream_hashes(member["upstream_hashes"])
        if member["upstream_hashes"] != normalised:
            raise BundleValidationError(
                f"manifest member {index} upstream_hashes must be sorted and unique"
            )
        members.append(member)

    if [member["path"] for member in members] != sorted(
        member["path"] for member in members
    ):
        raise BundleValidationError("manifest members must be sorted by path")
    if len({member["path"] for member in members}) != len(members):
        raise BundleValidationError("manifest member paths must be unique")
    wrong_specs = [
        member["path"]
        for member in members
        if member["spec_hash"] != manifest["spec_hash"]
    ]
    if wrong_specs:
        raise BundleValidationError(
            f"manifest members do not match manifest spec_hash: {wrong_specs}"
        )
    return members, roots


def _verify_bundle_objects(
    manifest: Mapping[str, Any], artifacts: Mapping[str, Mapping[str, Any]]
) -> BundleVerification:
    members, roots = _parse_manifest(manifest)
    expected_paths = {member["path"] for member in members}
    actual_paths = {_normalise_logical_path(path) for path in artifacts}
    missing_paths = sorted(expected_paths - actual_paths)
    unexpected_paths = sorted(actual_paths - expected_paths)
    if missing_paths:
        raise BundleValidationError(f"bundle is missing artifacts: {missing_paths}")
    if unexpected_paths:
        raise BundleValidationError(f"bundle has unlisted artifacts: {unexpected_paths}")

    for member in members:
        path = member["path"]
        artifact = artifacts[path]
        try:
            verify_artifact(artifact)
        except ArtifactValidationError as exc:
            raise BundleValidationError(f"artifact {path!r} was tampered with: {exc}") from exc
        mismatches = [
            field
            for field in ("artifact_type", "spec_hash", "content_hash", "upstream_hashes")
            if artifact[field] != member[field]
        ]
        if mismatches:
            raise BundleValidationError(
                f"artifact {path!r} was replaced; manifest fields differ: {mismatches}"
            )

    ordered = _validate_graph(members, roots)
    return BundleVerification(
        manifest_hash=manifest["content_hash"],
        artifact_count=len(members),
        root_hashes=tuple(roots),
        topological_hashes=ordered,
    )


def verify_bundle_manifest(
    manifest: Mapping[str, Any] | str | Path,
    artifacts: Mapping[str, Mapping[str, Any]] | None = None,
    *,
    bundle_root: str | Path | None = None,
    expected_manifest_hash: str | None = None,
) -> BundleVerification:
    """Verify manifest integrity, path bindings, and full dependency closure.

    For an in-memory manifest, pass the corresponding ``artifacts`` mapping.  If
    ``manifest`` is a path, member files are loaded relative to its parent (or to
    ``bundle_root``).  Every file load recomputes its content hash.
    """

    if isinstance(manifest, Mapping):
        if expected_manifest_hash is not None:
            _require_hash(expected_manifest_hash, "expected_manifest_hash")
            if verify_artifact(manifest) != expected_manifest_hash:
                raise BundleValidationError("bundle manifest does not match its pinned hash")
        if artifacts is None:
            raise BundleValidationError("artifacts mapping is required for an in-memory manifest")
        if bundle_root is not None:
            raise BundleValidationError("bundle_root is only valid for a manifest path")
        return _verify_bundle_objects(manifest, artifacts)

    if artifacts is not None:
        raise BundleValidationError("artifacts mapping cannot be used with a manifest path")
    manifest_path = Path(manifest)
    try:
        loaded_manifest = read_artifact(
            manifest_path, expected_content_hash=expected_manifest_hash
        )
    except ArtifactValidationError as exc:
        raise BundleValidationError(f"bundle manifest failed validation: {exc}") from exc
    members, _ = _parse_manifest(loaded_manifest)
    root = Path(bundle_root) if bundle_root is not None else manifest_path.parent
    resolved_root = root.resolve()
    loaded_artifacts: dict[str, Mapping[str, Any]] = {}
    for member in members:
        logical_path = member["path"]
        candidate = root / PurePosixPath(logical_path)
        try:
            resolved_candidate = candidate.resolve(strict=True)
        except OSError as exc:
            raise BundleValidationError(
                f"bundle is missing artifact {logical_path!r}: {exc}"
            ) from exc
        if not resolved_candidate.is_relative_to(resolved_root):
            raise BundleValidationError(
                f"artifact path escapes the bundle root: {logical_path!r}"
            )
        try:
            loaded_artifacts[logical_path] = read_artifact(resolved_candidate)
        except ArtifactValidationError as exc:
            raise BundleValidationError(
                f"artifact {logical_path!r} was tampered with: {exc}"
            ) from exc
    return _verify_bundle_objects(loaded_manifest, loaded_artifacts)


__all__ = [
    "ARTIFACT_SCHEMA_VERSION",
    "BUNDLE_MANIFEST_TYPE",
    "BUNDLE_SCHEMA_VERSION",
    "ArtifactDAGError",
    "ArtifactValidationError",
    "BundleValidationError",
    "BundleVerification",
    "CanonicalJSONError",
    "canonical_json_bytes",
    "canonical_json_hash",
    "make_artifact",
    "make_bundle_manifest",
    "read_artifact",
    "verify_artifact",
    "verify_bundle_manifest",
    "write_artifact",
]
