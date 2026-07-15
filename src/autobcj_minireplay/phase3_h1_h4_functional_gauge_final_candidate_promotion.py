"""Answer-blind promotion of the four functional-gauge family candidates.

This module is a deliberately narrow adapter between the registered H1/H2
rational candidate-map artifact, the registered H3/H4 full-functional stream,
and the integrated forty-job functional-gauge consumer.  It never evaluates a
master integral and never imports or reads a target/benchmark artifact.
Production H1/H2 input requires R2's complete public two-tree typed-attestation
closure; legacy shared candidate/clean roots alone are rejected.

The build prefix contains two typed input bindings, one H3/H4 graph-lineage
artifact, four lossless family payloads, four
``Phase3H1H4FunctionalGaugeFinalExactCandidateRoot`` envelopes, and a root-last
manifest.  A different-process replay may append one terminal clean artifact;
the registered public replay is strictly read-only.
"""

from __future__ import annotations

import ast
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path, PurePosixPath
import stat as stat_module
import sys
from typing import Any, Mapping, Sequence

import yaml

from .artifact_dag import (
    ArtifactValidationError,
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    read_artifact,
    verify_artifact,
)
from . import phase3_h1_h2_rational_function_formal as h1_formal
from . import phase3_h1_h2_cached_rational_function_formal_successor_r2 as h1_r2
from . import phase3_h1_h4_functional_gauge_hard_gate_integrated_production as integrated_gate
from . import phase3_h3_h4_full_functional_522_source_mi_stream as h3_full


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = (
    ROOT
    / "specs/phase3_h1_h4_functional_gauge_final_candidate_promotion_5pt.yaml"
)
DEFAULT_OUTPUT_ROOT = (
    ROOT / "artifacts/phase3-h1-h4-functional-gauge-final-candidate-promotion"
)

STAGE_ID = "5pt-phase3-h1-h4-functional-gauge-final-candidate-promotion-v1"
BLOCKED_STATUS = "BLOCKED_ON_REGISTERED_H1_H2_R2_AND_H3_H4_FULL_FUNCTIONAL_STREAM"
INPUT_READY_STATUS = "PHASE3_H1_H4_FUNCTIONAL_GAUGE_CANDIDATE_INPUTS_READY"
BUILD_READY_STATUS = "PHASE3_H1_H4_FUNCTIONAL_GAUGE_CANDIDATE_ROOTS_REGISTERED"
BUILD_WRITTEN_STATUS = "PHASE3_H1_H4_FUNCTIONAL_GAUGE_CANDIDATE_BUILD_WRITTEN"
REGISTERED_STATUS = "PHASE3_H1_H4_FUNCTIONAL_GAUGE_CANDIDATES_REGISTERED"
PROMOTION_PRODUCER_STATUS = REGISTERED_STATUS

FAMILY_ORDER = ("H1", "H2", "H3", "H4")
PROFILE_ORDER = {
    "H1": ("H1_positive", "H1_parity_swap"),
    "H2": ("H2_positive", "H2_parity_swap"),
    "H3": ("H3_positive", "H3_parity_swap"),
    "H4": ("H4_positive", "H4_parity_swap"),
}
H1_PROFILE_ORDER = tuple(profile for family in ("H1", "H2") for profile in PROFILE_ORDER[family])
H3_PROFILE_ORDER = tuple(profile for family in ("H3", "H4") for profile in PROFILE_ORDER[family])

INPUT_BINDING_TYPE = "Phase3H1H4FunctionalGaugeCandidateInputBinding"
H3_H4_LINEAGE_TYPE = "Phase3FinalCandidateFunctionalGraphLineage"
FAMILY_PAYLOAD_TYPE = "Phase3H1H4FunctionalGaugeFamilyExactCandidatePayload"
FINAL_CANDIDATE_TYPE = "Phase3H1H4FunctionalGaugeFinalExactCandidateRoot"
MANIFEST_TYPE = "Phase3H1H4FunctionalGaugeFinalCandidatePromotionManifest"
CLEAN_TYPE = "Phase3H1H4FunctionalGaugeFinalCandidatePromotionCleanReplay"

MEMBER_COUNT = 11
PREFIX_OBJECT_COUNT = 12
REGISTERED_OBJECT_COUNT = 13

H1_PRODUCER_STAGE_ID = (
    "5pt-phase3-h1-h2-cached-rational-function-formal-successor-r2-v1"
)
H1_PRODUCER_STATUS = h1_r2.PUBLIC_READY_STATUS
H1_ATTESTATION_ROOT = (
    "artifacts/phase3-h1-h2-cached-rational-function-formal-successor-r2-attestations"
)
H1_ATTESTATION_SHA256_FIELDS = (
    "build_execution_identity_sha256",
    "replay_execution_attestation_sha256",
    "shared_complete_strong_tree_sha256",
    "attestation_complete_strong_tree_sha256",
    "attestation_closure_sha256",
)
R2_ATTESTATION_CLOSURE_KEYS = frozenset(
    {
        "schema_version",
        "stage_id",
        "candidate_maps_sha256",
        "clean_replay_sha256",
        "build_execution_identity_sha256",
        "replay_execution_attestation_sha256",
        "shared_complete_strong_tree_sha256",
        "attestation_complete_strong_tree_sha256",
        "build_replay_kernel_identities_distinct",
        "build_replay_public_kernel_identities_pairwise_distinct",
        "entry_and_executable_content_identical",
        "legacy_shared_four_object_science_reverified",
        "public_two_tree_zero_write",
        "synthetic_protocol_fixture",
        "attestation_closure_sha256",
        "public_verifier_process_identity_sha256",
    }
)
H1_ATTESTATION_CLOSURE_ROOT_SEMANTICS = (
    "canonical_evidence_root_not_artifact_content_hash"
)
H3_PRODUCER_STAGE_ID = "5pt-phase3-h3-h4-full-functional-522-source-mi-stream-v1"
H3_PRODUCER_STATUS = "PHASE3_H3_H4_FULL_FUNCTIONAL_522_STREAM_REGISTERED"

FORBIDDEN_VALUE_FRAGMENTS = (
    "known_answer",
    "benchmark",
    "superseded",
    "bdk_adjacent_mhv_target",
    "bdk_nonadjacent_mhv_target",
    "all_plus_benchmark",
    "single_minus_bdk_target",
)
FORBIDDEN_IMPORT_FRAGMENTS = (
    "_target",
    ".target",
    "known_answer",
    "benchmark",
    "superseded",
)

EXPECTED_SOURCE_PIN_PATHS = {
    "module": "src/autobcj_minireplay/phase3_h1_h4_functional_gauge_final_candidate_promotion.py",
    "script": "scripts/build_phase3_h1_h4_functional_gauge_final_candidate_promotion.py",
    "test": "tests/test_phase3_h1_h4_functional_gauge_final_candidate_promotion.py",
    "documentation": "docs/PHASE3_H1_H4_FUNCTIONAL_GAUGE_FINAL_CANDIDATE_PROMOTION.md",
    "artifact_dag": "src/autobcj_minireplay/artifact_dag.py",
    "H1_H2_formal": "src/autobcj_minireplay/phase3_h1_h2_rational_function_formal.py",
    "H1_H2_R2": "src/autobcj_minireplay/phase3_h1_h2_cached_rational_function_formal_successor_r2.py",
    "H3_H4_full_functional": "src/autobcj_minireplay/phase3_h3_h4_full_functional_522_source_mi_stream.py",
    "H1_H2_gauge_stream": "src/autobcj_minireplay/phase3_h1_h2_functional_gauge_replacement_stream.py",
    "H3_H4_gauge_stream": "src/autobcj_minireplay/phase3_h3_h4_functional_gauge_replacement_stream.py",
    "integrated_consumer": "src/autobcj_minireplay/phase3_h1_h4_functional_gauge_hard_gate_integrated_production.py",
}


class Phase3H1H4FinalCandidatePromotionError(RuntimeError):
    """A source, typed-input, promotion, storage, or replay invariant failed."""


class _UniqueKeyLoader(yaml.SafeLoader):
    """Safe YAML loader with recursive duplicate-key rejection."""


def _construct_unique_mapping(
    loader: _UniqueKeyLoader, node: yaml.MappingNode, deep: bool = False
) -> dict[Any, Any]:
    loader.flatten_mapping(node)
    result: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        try:
            duplicate = key in result
        except TypeError as exc:
            raise Phase3H1H4FinalCandidatePromotionError(
                "unhashable StageSpec key"
            ) from exc
        if duplicate:
            raise Phase3H1H4FinalCandidatePromotionError(
                f"duplicate StageSpec key rejected recursively: {key!r}"
            )
        result[key] = loader.construct_object(value_node, deep=deep)
    return result


_UniqueKeyLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_unique_mapping
)


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise Phase3H1H4FinalCandidatePromotionError(
            f"{label} must be a string-keyed mapping"
        )
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise Phase3H1H4FinalCandidatePromotionError(f"{label} must be a sequence")
    return value


def _exact_keys(value: Any, expected: set[str], label: str) -> Mapping[str, Any]:
    record = _mapping(value, label)
    if set(record) != expected:
        raise Phase3H1H4FinalCandidatePromotionError(
            f"{label} keys changed: {sorted(record)}"
        )
    return record


def _is_hash(value: Any) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and value == value.lower()
        and all(character in "0123456789abcdef" for character in value)
    )


def _require_hash(value: Any, label: str) -> str:
    if not _is_hash(value):
        raise Phase3H1H4FinalCandidatePromotionError(
            f"{label} must be a lowercase SHA-256"
        )
    return value


def _raw_sha256(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _workspace_path(value: Any, label: str, *, must_exist: bool = False) -> Path:
    if not isinstance(value, str) or not value or value.startswith("/") or "\\" in value:
        raise Phase3H1H4FinalCandidatePromotionError(f"unsafe {label} path")
    pure = PurePosixPath(value)
    if pure.as_posix() != value or ".." in pure.parts or "__pycache__" in pure.parts:
        raise Phase3H1H4FinalCandidatePromotionError(f"noncanonical {label} path")
    lexical = (ROOT / pure).absolute()
    path = lexical.resolve(strict=must_exist)
    if not path.is_relative_to(ROOT.resolve()):
        raise Phase3H1H4FinalCandidatePromotionError(f"{label} escaped repository")
    if path != lexical:
        raise Phase3H1H4FinalCandidatePromotionError(
            f"{label} may not traverse a symlink"
        )
    return path


def _artifact_bytes(artifact: Mapping[str, Any]) -> bytes:
    verify_artifact(artifact)
    return canonical_json_bytes(artifact) + b"\n"


def _artifact_path(root: Path, artifact: Mapping[str, Any]) -> Path:
    return root / str(artifact["artifact_type"]) / f"{artifact['content_hash']}.json"


def _logical_path(artifact: Mapping[str, Any]) -> str:
    return f"{artifact['artifact_type']}/{artifact['content_hash']}.json"


def _safe_bundle_member_path(root: Path, value: Any) -> Path:
    if not isinstance(value, str) or not value or value.startswith("/") or "\\" in value:
        raise Phase3H1H4FinalCandidatePromotionError("unsafe H3/H4 manifest member path")
    pure = PurePosixPath(value)
    if pure.as_posix() != value or ".." in pure.parts:
        raise Phase3H1H4FinalCandidatePromotionError(
            "noncanonical H3/H4 manifest member path"
        )
    lexical = (root / pure).absolute()
    candidate = lexical.resolve(strict=True)
    if not candidate.is_relative_to(root.resolve(strict=True)):
        raise Phase3H1H4FinalCandidatePromotionError(
            "H3/H4 manifest member escaped artifact root"
        )
    if candidate != lexical:
        raise Phase3H1H4FinalCandidatePromotionError(
            "H3/H4 manifest member may not traverse a symlink"
        )
    return candidate


def _forbidden_provenance(value: Any, *, key: str = "") -> bool:
    lowered_key = key.lower()
    if isinstance(value, Mapping):
        return any(
            (
                (
                    any(
                        fragment in str(child_key).lower()
                        for fragment in ("target", "known", "benchmark", "superseded")
                    )
                    and child is not False
                )
                or _forbidden_provenance(child, key=str(child_key))
            )
            for child_key, child in value.items()
        )
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        return any(_forbidden_provenance(child, key=key) for child in value)
    if isinstance(value, str):
        lowered = value.lower()
        return any(fragment in lowered for fragment in FORBIDDEN_VALUE_FRAGMENTS)
    if value is True and any(
        token in lowered_key for token in ("target", "known", "benchmark", "superseded")
    ):
        return True
    return False


def _static_import_guard() -> None:
    """Reject target/known/benchmark/superseded imports in module and CLI ASTs."""

    audited = (
        Path(__file__).resolve(),
        ROOT / EXPECTED_SOURCE_PIN_PATHS["script"],
    )
    imported: set[str] = set()
    for path in audited:
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        except (OSError, UnicodeError, SyntaxError) as exc:
            raise Phase3H1H4FinalCandidatePromotionError(
                f"cannot AST-audit production source: {path}: {exc}"
            ) from exc
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    imported.add(node.module)
                imported.update(alias.name for alias in node.names)
    bad = sorted(
        name
        for name in imported
        if any(fragment in name.lower() for fragment in FORBIDDEN_IMPORT_FRAGMENTS)
    )
    if bad:
        raise Phase3H1H4FinalCandidatePromotionError(
            f"forbidden target/known/benchmark/superseded AST import: {bad}"
        )


def _runtime_import_guard(
    baseline: frozenset[str] | None = None,
    *,
    strict: bool = False,
) -> frozenset[str]:
    """Reject all forbidden production imports, plus synthetic import deltas."""

    current = frozenset(
        name
        for name in sys.modules
        if name.startswith("autobcj_minireplay")
        and any(fragment in name.lower() for fragment in FORBIDDEN_IMPORT_FRAGMENTS)
    )
    if strict:
        bad = sorted(current)
    elif baseline is not None:
        bad = sorted(current - baseline)
    else:
        bad = []
    if bad:
        raise Phase3H1H4FinalCandidatePromotionError(
            "forbidden target/known/benchmark/superseded module is present or was "
            f"newly imported during promotion: {bad}"
        )
    return current


def _current_process_identity() -> dict[str, Any]:
    """Return an OS-observed identity that cannot be supplied by a caller."""

    pid = os.getpid()
    try:
        stat_fields = Path(f"/proc/{pid}/stat").read_text(encoding="ascii").split()
        boot_id = Path("/proc/sys/kernel/random/boot_id").read_text(
            encoding="ascii"
        ).strip()
        start_ticks = int(stat_fields[21])
    except (OSError, UnicodeError, ValueError, IndexError) as exc:
        raise Phase3H1H4FinalCandidatePromotionError(
            f"cannot capture real process identity: {exc}"
        ) from exc
    if not boot_id or start_ticks < 0:
        raise Phase3H1H4FinalCandidatePromotionError(
            "real process identity is incomplete"
        )
    return {
        "pid": pid,
        "boot_id": boot_id,
        "process_start_ticks": start_ticks,
    }


def _validate_process_identity(value: Any, label: str) -> dict[str, Any]:
    record = _exact_keys(
        value, {"pid", "boot_id", "process_start_ticks"}, label
    )
    if (
        type(record["pid"]) is not int
        or record["pid"] <= 0
        or not isinstance(record["boot_id"], str)
        or not record["boot_id"]
        or type(record["process_start_ticks"]) is not int
        or record["process_start_ticks"] < 0
    ):
        raise Phase3H1H4FinalCandidatePromotionError(
            f"{label} is not a real OS process identity"
        )
    return dict(record)


def _validate_build_manifest_envelope(manifest: Mapping[str, Any]) -> dict[str, Any]:
    try:
        verify_artifact(manifest)
    except ArtifactValidationError as exc:
        raise Phase3H1H4FinalCandidatePromotionError(
            f"build manifest envelope changed: {exc}"
        ) from exc
    _exact_keys(
        manifest,
        {
            "schema_version",
            "artifact_type",
            "spec_hash",
            "payload",
            "upstream_hashes",
            "content_hash",
            "metadata",
        },
        "build manifest envelope",
    )
    metadata = _exact_keys(
        manifest["metadata"],
        {"build_process_identity"},
        "build manifest metadata",
    )
    identity = _validate_process_identity(
        metadata["build_process_identity"], "manifest build process identity"
    )
    if manifest["artifact_type"] != MANIFEST_TYPE or _forbidden_provenance(manifest):
        raise Phase3H1H4FinalCandidatePromotionError(
            "build manifest metadata or provenance changed"
        )
    return identity


def _make_process_bound_clean(
    manifest: Mapping[str, Any],
    *,
    build_process_identity: Mapping[str, Any],
    replay_process_identity: Mapping[str, Any],
    stored_manifest_file_sha256: str,
) -> dict[str, Any]:
    build = _validate_process_identity(build_process_identity, "build process identity")
    replay = _validate_process_identity(replay_process_identity, "replay process identity")
    if build == replay:
        raise Phase3H1H4FinalCandidatePromotionError(
            "fresh replay must run in a genuinely different process"
        )
    core = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "manifest_sha256": manifest["content_hash"],
        "stored_manifest_file_sha256": _require_hash(
            stored_manifest_file_sha256, "stored manifest file"
        ),
        "ordered_candidate_roots": list(
            manifest["payload"]["ordered_candidate_roots"]
        ),
        "build_process_identity": build,
        "replay_process_identity": replay,
        "fresh_typed_source_revalidation_equal": True,
        "prefix_unchanged_before_clean_append": True,
        "different_process_fresh_replay": True,
        "clean_terminal_root_last": True,
        "external_target_read": False,
        "scientific_full_numerator_certificate": False,
    }
    return make_artifact(
        artifact_type=CLEAN_TYPE,
        spec_hash=manifest["spec_hash"],
        upstream_hashes=[manifest["content_hash"]],
        payload={**core, "clean_evidence_sha256": canonical_json_hash(core)},
    )


def _validate_process_bound_clean(
    clean: Mapping[str, Any],
    *,
    manifest: Mapping[str, Any],
    stored_manifest_bytes: bytes,
) -> None:
    try:
        verify_artifact(clean)
    except ArtifactValidationError as exc:
        raise Phase3H1H4FinalCandidatePromotionError(
            f"process-bound clean envelope changed: {exc}"
        ) from exc
    _exact_keys(
        clean,
        {
            "schema_version",
            "artifact_type",
            "spec_hash",
            "payload",
            "upstream_hashes",
            "content_hash",
        },
        "process-bound clean envelope",
    )
    manifest_identity = _validate_build_manifest_envelope(manifest)
    payload = _mapping(clean["payload"], "process-bound clean payload")
    expected_keys = {
        "schema_version",
        "stage_id",
        "manifest_sha256",
        "stored_manifest_file_sha256",
        "ordered_candidate_roots",
        "build_process_identity",
        "replay_process_identity",
        "fresh_typed_source_revalidation_equal",
        "prefix_unchanged_before_clean_append",
        "different_process_fresh_replay",
        "clean_terminal_root_last",
        "external_target_read",
        "scientific_full_numerator_certificate",
        "clean_evidence_sha256",
    }
    _exact_keys(payload, expected_keys, "process-bound clean payload")
    build = _validate_process_identity(
        payload["build_process_identity"], "clean build process identity"
    )
    replay = _validate_process_identity(
        payload["replay_process_identity"], "clean replay process identity"
    )
    core = {key: value for key, value in payload.items() if key != "clean_evidence_sha256"}
    if (
        clean["artifact_type"] != CLEAN_TYPE
        or clean["spec_hash"] != manifest["spec_hash"]
        or clean["upstream_hashes"] != [manifest["content_hash"]]
        or payload["schema_version"] != 1
        or payload["stage_id"] != STAGE_ID
        or payload["manifest_sha256"] != manifest["content_hash"]
        or payload["stored_manifest_file_sha256"]
        != sha256(stored_manifest_bytes).hexdigest()
        or payload["ordered_candidate_roots"]
        != manifest["payload"]["ordered_candidate_roots"]
        or build != manifest_identity
        or build == replay
        or payload["fresh_typed_source_revalidation_equal"] is not True
        or payload["prefix_unchanged_before_clean_append"] is not True
        or payload["different_process_fresh_replay"] is not True
        or payload["clean_terminal_root_last"] is not True
        or payload["external_target_read"] is not False
        or payload["scientific_full_numerator_certificate"] is not False
        or payload["clean_evidence_sha256"] != canonical_json_hash(core)
        or _forbidden_provenance(clean)
    ):
        raise Phase3H1H4FinalCandidatePromotionError(
            "process-bound clean evidence changed"
        )


def _scientific_spec_view(spec: Mapping[str, Any]) -> dict[str, Any]:
    view = deepcopy(dict(spec))
    view["status"] = "REGISTRATION_STATE_NORMALIZED"
    for record in view["upstream_inputs"]:
        record["ready"] = False
        for key in tuple(record):
            if key.endswith("_sha256"):
                record[key] = "REGISTRATION_NORMALIZED"
    registry = view["formal_registry"]
    registry["state"] = "REGISTRATION_STATE_NORMALIZED"
    for key in tuple(registry):
        if key.endswith("authorized"):
            registry[key] = False
        elif key.endswith("_sha256"):
            registry[key] = "REGISTRATION_NORMALIZED"
        elif key == "candidate_roots":
            registry[key] = {family: "REGISTRATION_NORMALIZED" for family in FAMILY_ORDER}
    claim = view["claim_boundary"]
    for key, value in tuple(claim.items()):
        if key == "status":
            claim[key] = "REGISTRATION_STATE_NORMALIZED"
        elif isinstance(value, bool) and key not in {
            "external_target_read",
            "known_answer_read",
            "master_integrals_evaluated",
            "scientific_full_numerator_certificate",
        }:
            claim[key] = False
    return view


def scientific_stage_spec_hash(spec: Mapping[str, Any]) -> str:
    return canonical_json_hash(_scientific_spec_view(spec))


def _validate_source_pins(source_pins: Mapping[str, Any]) -> None:
    if set(source_pins) != set(EXPECTED_SOURCE_PIN_PATHS):
        raise Phase3H1H4FinalCandidatePromotionError("source-pin registry changed")
    for pin_id, expected_path in EXPECTED_SOURCE_PIN_PATHS.items():
        record = _exact_keys(
            source_pins[pin_id], {"path", "raw_sha256"}, f"source pin {pin_id}"
        )
        if record["path"] != expected_path:
            raise Phase3H1H4FinalCandidatePromotionError(
                f"source pin path changed: {pin_id}"
            )
        path = _workspace_path(record["path"], f"source pin {pin_id}", must_exist=True)
        if _raw_sha256(path) != _require_hash(record["raw_sha256"], f"source pin {pin_id}"):
            raise Phase3H1H4FinalCandidatePromotionError(
                f"stale raw source pin: {pin_id}"
            )


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    _exact_keys(
        spec,
        {
            "schema_version",
            "stage_id",
            "status",
            "scope",
            "source_pins",
            "answer_blind_boundary",
            "upstream_inputs",
            "family_contract",
            "formal_protocol",
            "formal_registry",
            "claim_boundary",
        },
        "StageSpec",
    )
    if (
        spec["schema_version"] != 1
        or spec["stage_id"] != STAGE_ID
        or spec["status"]
        not in {
            BLOCKED_STATUS,
            INPUT_READY_STATUS,
            BUILD_READY_STATUS,
            BUILD_WRITTEN_STATUS,
            REGISTERED_STATUS,
        }
        or spec["scope"]
        != "answer_blind_typed_H1_H4_functional_gauge_family_candidate_promotion"
    ):
        raise Phase3H1H4FinalCandidatePromotionError("StageSpec identity changed")
    _validate_source_pins(_mapping(spec["source_pins"], "source pins"))
    if dict(_mapping(spec["answer_blind_boundary"], "answer-blind boundary")) != {
        "external_target_read": False,
        "known_answer_read": False,
        "superseded_lineage_consumed": False,
        "tree_or_point_Ward_used_as_functional_proof": False,
        "master_integrals_evaluated": False,
    }:
        raise Phase3H1H4FinalCandidatePromotionError("answer-blind boundary changed")
    inputs = list(_sequence(spec["upstream_inputs"], "upstream inputs"))
    if [record.get("input_id") for record in inputs] != ["H1_H2", "H3_H4"]:
        raise Phase3H1H4FinalCandidatePromotionError("upstream input order changed")
    shared_input_keys = {
        "input_id",
        "ready",
        "producer_stage_id",
        "producer_status",
        "producer_spec_path",
        "artifact_root",
        "primary_sha256",
        "clean_sha256",
        "missing_root_id",
    }
    H1_attestation_input_keys = {
        "attestation_root",
        *H1_ATTESTATION_SHA256_FIELDS,
    }
    expected_pairs = (
        (H1_PRODUCER_STAGE_ID, H1_PRODUCER_STATUS),
        (H3_PRODUCER_STAGE_ID, H3_PRODUCER_STATUS),
    )
    expected_locations = (
        (
            "specs/phase3_h1_h2_cached_rational_function_formal_successor_r2_5pt.yaml",
            "artifacts/phase3-h1-h2-current-formula-rational-function-theorem",
        ),
        (
            "specs/phase3_h3_h4_full_functional_522_source_mi_stream_5pt.yaml",
            "artifacts/phase3-h3-h4-full-functional-522-source-mi-stream",
        ),
    )
    for record, pair, location in zip(inputs, expected_pairs, expected_locations, strict=True):
        expected_input_keys = (
            shared_input_keys | H1_attestation_input_keys
            if record.get("input_id") == "H1_H2"
            else shared_input_keys
        )
        _exact_keys(record, expected_input_keys, f"upstream input {record.get('input_id')}")
        if (
            type(record["ready"]) is not bool
            or (record["producer_stage_id"], record["producer_status"]) != pair
            or (record["producer_spec_path"], record["artifact_root"]) != location
            or not isinstance(record["missing_root_id"], str)
            or not record["missing_root_id"]
        ):
            raise Phase3H1H4FinalCandidatePromotionError("upstream input contract changed")
        if (
            record["input_id"] == "H1_H2"
            and record["attestation_root"] != H1_ATTESTATION_ROOT
        ):
            raise Phase3H1H4FinalCandidatePromotionError(
                "H1/H2 R2 attestation-root contract changed"
            )
        _workspace_path(record["producer_spec_path"], "producer spec")
        _workspace_path(record["artifact_root"], "producer artifact root")
        if record["input_id"] == "H1_H2":
            _workspace_path(record["attestation_root"], "producer attestation root")
        registered_root_fields = ["primary_sha256", "clean_sha256"]
        if record["input_id"] == "H1_H2":
            registered_root_fields.extend(H1_ATTESTATION_SHA256_FIELDS)
        if record["ready"]:
            for field in registered_root_fields:
                _require_hash(record[field], f"registered {record['input_id']} {field}")
        elif any(
            record[field] != "PENDING_REGISTERED_ROOT"
            for field in registered_root_fields
        ):
            raise Phase3H1H4FinalCandidatePromotionError("pending upstream registry changed")
    family = _mapping(spec["family_contract"], "family contract")
    if dict(family) != {
        "family_order": list(FAMILY_ORDER),
        "profile_order": {key: list(value) for key, value in PROFILE_ORDER.items()},
        "H1_H2_source_artifact_type": h1_formal.CANDIDATE_MAPS_TYPE,
        "H3_H4_source_manifest_type": h3_full.MANIFEST_TYPE,
        "H3_H4_lineage_artifact_type": H3_H4_LINEAGE_TYPE,
        "family_payload_artifact_type": FAMILY_PAYLOAD_TYPE,
        "integrated_candidate_artifact_type": FINAL_CANDIDATE_TYPE,
        "graph_assembly_content_sha256": (
            "63c460900b7faceb6f1d96605ccca0b7509019dcb87239f65fb56d5e3b628951"
        ),
        "four_roots_pairwise_distinct": True,
    }:
        raise Phase3H1H4FinalCandidatePromotionError("family contract changed")
    protocol = _mapping(spec["formal_protocol"], "formal protocol")
    if dict(protocol) != {
        "artifact_root": DEFAULT_OUTPUT_ROOT.relative_to(ROOT).as_posix(),
        "member_count": MEMBER_COUNT,
        "prefix_object_count": PREFIX_OBJECT_COUNT,
        "registered_object_count": REGISTERED_OBJECT_COUNT,
        "create_once": True,
        "manifest_root_last": True,
        "different_process_fresh_replay": True,
        "clean_terminal_root_last": True,
        "public_replay_zero_write": True,
        "recursive_inventory_exact": True,
    }:
        raise Phase3H1H4FinalCandidatePromotionError("formal protocol changed")
    registry = _mapping(spec["formal_registry"], "formal registry")
    _exact_keys(
        registry,
        {
            "state",
            "build_authorized",
            "fresh_replay_authorized",
            "public_replay_authorized",
            "candidate_roots",
            "H3_H4_lineage_sha256",
            "manifest_sha256",
            "clean_sha256",
        },
        "formal registry",
    )
    roots = _mapping(registry["candidate_roots"], "candidate roots")
    if tuple(roots) != FAMILY_ORDER:
        raise Phase3H1H4FinalCandidatePromotionError("candidate root order changed")
    state = registry["state"]
    expected_status = {
        "INPUTS_PENDING": BLOCKED_STATUS,
        "INPUTS_REGISTERED_DISCOVERY_READY": INPUT_READY_STATUS,
        "BUILD_ROOTS_REGISTERED": BUILD_READY_STATUS,
        "BUILD_WRITTEN_REPLAY_REGISTERED": BUILD_WRITTEN_STATUS,
        "REGISTERED_PUBLIC_ZERO_WRITE": REGISTERED_STATUS,
    }
    if state not in expected_status or spec["status"] != expected_status[state]:
        raise Phase3H1H4FinalCandidatePromotionError(
            "formal registry state/status changed"
        )
    inputs_ready = all(record["ready"] is True for record in inputs)
    authorization = (
        registry["build_authorized"],
        registry["fresh_replay_authorized"],
        registry["public_replay_authorized"],
    )
    scientific_roots = [
        *roots.values(),
        registry["H3_H4_lineage_sha256"],
        registry["manifest_sha256"],
    ]
    if state == "INPUTS_PENDING":
        if (
            inputs_ready
            or authorization != (False, False, False)
            or any(value != "PENDING_REGISTERED_ROOT" for value in scientific_roots)
            or registry["clean_sha256"] != "PENDING_FRESH_REPLAY"
        ):
            raise Phase3H1H4FinalCandidatePromotionError(
                "pending formal registry contains premature authority"
            )
    elif state == "INPUTS_REGISTERED_DISCOVERY_READY":
        if (
            not inputs_ready
            or authorization != (False, False, False)
            or any(value != "PENDING_NO_STORE_DISCOVERY" for value in scientific_roots)
            or registry["clean_sha256"] != "PENDING_FRESH_REPLAY"
        ):
            raise Phase3H1H4FinalCandidatePromotionError(
                "input-ready formal registry changed"
            )
    elif state == "BUILD_ROOTS_REGISTERED":
        if (
            not inputs_ready
            or authorization != (True, False, False)
            or not all(_is_hash(value) for value in scientific_roots)
            or registry["clean_sha256"] != "PENDING_FRESH_REPLAY"
        ):
            raise Phase3H1H4FinalCandidatePromotionError(
                "build-root formal registry changed"
            )
    elif state == "BUILD_WRITTEN_REPLAY_REGISTERED":
        if (
            not inputs_ready
            or authorization != (False, True, False)
            or not all(_is_hash(value) for value in scientific_roots)
            or registry["clean_sha256"] != "PENDING_FRESH_REPLAY"
        ):
            raise Phase3H1H4FinalCandidatePromotionError(
                "fresh-replay formal registry changed"
            )
    elif (
        not inputs_ready
        or authorization != (False, False, True)
        or not all(_is_hash(value) for value in scientific_roots)
        or not _is_hash(registry["clean_sha256"])
    ):
        raise Phase3H1H4FinalCandidatePromotionError(
            "registered public formal registry changed"
        )
    roots_registered = state in {
        "BUILD_ROOTS_REGISTERED",
        "BUILD_WRITTEN_REPLAY_REGISTERED",
        "REGISTERED_PUBLIC_ZERO_WRITE",
    }
    claim = _exact_keys(
        spec["claim_boundary"],
        {
            "status",
            "H1_H4_family_candidate_roots_registered",
            "H3_H4_functional_graph_lineage_registered",
            "integrated_functional_gauge_hard_gate_executed",
            "external_target_read",
            "known_answer_read",
            "master_integrals_evaluated",
            "scientific_full_numerator_certificate",
        },
        "claim boundary",
    )
    if dict(claim) != {
        "status": spec["status"],
        "H1_H4_family_candidate_roots_registered": roots_registered,
        "H3_H4_functional_graph_lineage_registered": roots_registered,
        "integrated_functional_gauge_hard_gate_executed": False,
        "external_target_read": False,
        "known_answer_read": False,
        "master_integrals_evaluated": False,
        "scientific_full_numerator_certificate": False,
    }:
        raise Phase3H1H4FinalCandidatePromotionError(
            "claim boundary changed or overclaims scientific completion"
        )


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> tuple[dict[str, Any], str, str]:
    _static_import_guard()
    runtime_baseline = _runtime_import_guard(strict=True)
    source = Path(path)
    try:
        spec = yaml.load(source.read_text(encoding="utf-8"), Loader=_UniqueKeyLoader)
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise Phase3H1H4FinalCandidatePromotionError(
            f"cannot load StageSpec: {exc}"
        ) from exc
    if not isinstance(spec, dict):
        raise Phase3H1H4FinalCandidatePromotionError("StageSpec must be a mapping")
    validate_stage_spec(spec)
    result = (spec, _raw_sha256(source), scientific_stage_spec_hash(spec))
    _runtime_import_guard(runtime_baseline)
    return result


def missing_input_roots(spec: Mapping[str, Any]) -> list[dict[str, str]]:
    return [
        {
            "kind": "registered_producer",
            "input_id": str(record["input_id"]),
            "missing_root_id": str(record["missing_root_id"]),
        }
        for record in spec["upstream_inputs"]
        if record["ready"] is not True
    ]


def inspect_readiness(
    *, spec_path: str | Path = DEFAULT_SPEC_PATH, output_root: str | Path = DEFAULT_OUTPUT_ROOT
) -> dict[str, Any]:
    spec, raw_hash, science_hash = load_stage_spec(spec_path)
    blockers = missing_input_roots(spec)
    root = Path(output_root)
    artifact_count = sum(1 for path in root.rglob("*") if path.is_file()) if root.exists() else 0
    return {
        "ok": True,
        "stage_id": STAGE_ID,
        "status": spec["status"],
        "stage_spec_raw_sha256": raw_hash,
        "stage_spec_scientific_sha256": science_hash,
        "ordered_blockers": blockers,
        "missing_input_root_count": len(blockers),
        "family_order": list(FAMILY_ORDER),
        "candidate_artifact_type": FINAL_CANDIDATE_TYPE,
        "persistent_write_count": 0,
        "persistent_artifact_count": artifact_count,
        "formal_build_authorized": spec["formal_registry"]["build_authorized"],
        "scientific_full_numerator_certificate": False,
        "external_target_read": False,
    }


def _validate_candidate_maps(envelope: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
    try:
        root = verify_artifact(envelope)
    except ArtifactValidationError as exc:
        raise Phase3H1H4FinalCandidatePromotionError(
            f"H1/H2 candidate-map envelope changed: {exc}"
        ) from exc
    if envelope["artifact_type"] != h1_formal.CANDIDATE_MAPS_TYPE:
        raise Phase3H1H4FinalCandidatePromotionError("H1/H2 candidate-map type changed")
    payload = _exact_keys(
        envelope["payload"],
        {
            "schema_version",
            "stage_id",
            "source_theorem_stage_id",
            "predecessor_no_store_observation_sha256",
            "status",
            "rational_chart_contract_sha256",
            "candidate_freeze_sha256",
            "candidate_evidence",
            "ordered_profiles",
            "ordered_profile_candidate_sha256",
            "profile_summaries_sha256",
            "target_modules_imported_before_candidate_freeze",
            "formal_CAS_written_during_candidate_construction",
        },
        "H1/H2 candidate-map payload",
    )
    profiles = list(_sequence(payload["ordered_profiles"], "H1/H2 profiles"))
    if (
        payload["schema_version"] != 1
        or payload["stage_id"] != h1_formal.STAGE_ID
        or payload["source_theorem_stage_id"] != h1_formal.SOURCE_THEOREM_STAGE_ID
        or payload["status"]
        != "PHASE3_H1_H2_CURRENT_FORMULA_RATIONAL_CANDIDATES_FROZEN"
        or not _is_hash(payload["predecessor_no_store_observation_sha256"])
        or payload["candidate_evidence"] != h1_formal._FREEZE_EVIDENCE
        or envelope["upstream_hashes"] != [payload["rational_chart_contract_sha256"]]
        or payload["target_modules_imported_before_candidate_freeze"] is not False
        or payload["formal_CAS_written_during_candidate_construction"] is not False
        or [record.get("profile_id") for record in profiles] != list(H1_PROFILE_ORDER)
        or _forbidden_provenance(envelope)
    ):
        raise Phase3H1H4FinalCandidatePromotionError(
            "H1/H2 candidate-map identity, order, or proof boundary changed"
        )
    by_profile: dict[str, Mapping[str, Any]] = {}
    candidate_hashes = []
    summaries = []
    for profile_id, raw in zip(H1_PROFILE_ORDER, profiles, strict=True):
        record = _exact_keys(
            raw, {"profile_id", "candidate", "candidate_sha256", "summary"},
            f"candidate profile {profile_id}",
        )
        candidate = _mapping(record["candidate"], f"candidate {profile_id}")
        h1_formal._candidate_payload(candidate, f"candidate {profile_id}")
        candidate_hash = canonical_json_hash(candidate)
        if record["profile_id"] != profile_id or record["candidate_sha256"] != candidate_hash:
            raise Phase3H1H4FinalCandidatePromotionError(
                f"candidate profile is not content-addressed: {profile_id}"
            )
        candidate_hashes.append(candidate_hash)
        summaries.append(record["summary"])
        by_profile[profile_id] = deepcopy(dict(record))
    freeze_payload = {
        "stage_id": h1_formal.SOURCE_THEOREM_STAGE_ID,
        "profiles": [
            {"profile_id": profile, "candidate": by_profile[profile]["candidate"]}
            for profile in H1_PROFILE_ORDER
        ],
        "evidence": payload["candidate_evidence"],
    }
    if (
        payload["candidate_freeze_sha256"] != canonical_json_hash(freeze_payload)
        or payload["ordered_profile_candidate_sha256"] != canonical_json_hash(candidate_hashes)
        or payload["profile_summaries_sha256"] != canonical_json_hash(summaries)
        or root != envelope["content_hash"]
    ):
        raise Phase3H1H4FinalCandidatePromotionError("H1/H2 profile commitments changed")
    return by_profile


def _validate_h3_members(
    manifest: Mapping[str, Any], members: Mapping[str, Mapping[str, Any]]
) -> dict[str, dict[str, Mapping[str, Any]]]:
    try:
        verify_artifact(manifest)
    except ArtifactValidationError as exc:
        raise Phase3H1H4FinalCandidatePromotionError(
            f"H3/H4 manifest envelope changed: {exc}"
        ) from exc
    if manifest["artifact_type"] != h3_full.MANIFEST_TYPE:
        raise Phase3H1H4FinalCandidatePromotionError("H3/H4 manifest type changed")
    payload = _mapping(manifest["payload"], "H3/H4 manifest payload")
    records = list(_sequence(payload.get("members"), "H3/H4 manifest members"))
    if (
        payload.get("schema_version") != 1
        or payload.get("stage_id") != h3_full.STAGE_ID
        or payload.get("member_count") != len(records)
        or payload.get("profile_count") != 4
        or payload.get("graph_chunk_count") != 124
        or payload.get("manifest_root_last") is not True
        or payload.get("external_target_read") is not False
        or payload.get("finite_candidate_manifest_consumed") is not False
        or _forbidden_provenance(manifest)
    ):
        raise Phase3H1H4FinalCandidatePromotionError(
            "H3/H4 manifest identity or answer-blind boundary changed"
        )
    record_paths = [str(record.get("path")) for record in records]
    record_hashes = [str(record.get("content_hash")) for record in records]
    if (
        record_paths != sorted(record_paths)
        or len(set(record_paths)) != len(record_paths)
        or len(set(record_hashes)) != len(record_hashes)
        or set(members) != set(record_paths)
    ):
        raise Phase3H1H4FinalCandidatePromotionError("H3/H4 manifest inventory changed")
    selected: dict[str, dict[str, Mapping[str, Any]]] = {
        profile: {} for profile in H3_PROFILE_ORDER
    }
    type_to_key = {
        h3_full.PROFILE_SOURCE_TYPE: "source",
        h3_full.PROFILE_MI_TYPE: "MI",
        h3_full.PROFILE_VALIDATION_TYPE: "validation",
    }
    for raw_record in records:
        record = _mapping(raw_record, "H3/H4 member record")
        logical = str(record.get("path"))
        artifact = _mapping(members[logical], f"H3/H4 member {logical}")
        try:
            root = verify_artifact(artifact)
        except ArtifactValidationError as exc:
            raise Phase3H1H4FinalCandidatePromotionError(
                f"H3/H4 member changed: {logical}: {exc}"
            ) from exc
        if (
            root != record.get("content_hash")
            or artifact["artifact_type"] != record.get("artifact_type")
            or artifact["spec_hash"] != manifest["spec_hash"]
            or artifact["upstream_hashes"] != record.get("upstream_hashes")
        ):
            raise Phase3H1H4FinalCandidatePromotionError(
                f"H3/H4 member record changed: {logical}"
            )
        if _forbidden_provenance(artifact):
            raise Phase3H1H4FinalCandidatePromotionError(
                "target/known/superseded provenance is forbidden"
            )
        kind = type_to_key.get(str(artifact["artifact_type"]))
        if kind is None:
            continue
        member_payload = _mapping(artifact["payload"], f"{kind} payload")
        profile_id = member_payload.get("profile_id")
        if profile_id not in selected or kind in selected[profile_id]:
            raise Phase3H1H4FinalCandidatePromotionError(
                "H3/H4 typed profile coverage changed"
            )
        if kind == "source" and (
            member_payload.get("graph_count") != 31
            or member_payload.get("formal_source_count") != 522
            or member_payload.get("route_scaleless_slot_count") != 296
            or member_payload.get("ordinary_slot_count") != 226
            or member_payload.get("exact_affine_u") is not True
            or member_payload.get("lossless_factored_denominator_transport") is not True
            or member_payload.get("profile_source_root_sha256")
            != canonical_json_hash(
                {
                    key: value
                    for key, value in member_payload.items()
                    if key != "profile_source_root_sha256"
                }
            )
        ):
            raise Phase3H1H4FinalCandidatePromotionError("H3/H4 source payload changed")
        if kind == "MI" and (
            member_payload.get("canonical_shifted_master_count") != 11
            or len(member_payload.get("canonical_shifted_master_ids", ())) != 11
            or len(member_payload.get("master_components", ())) != 11
            or member_payload.get("ordinary_sources_summed_before_any_zero_test") is not True
            or member_payload.get("exact_affine_u") is not True
            or member_payload.get("lossless_two_denominator_layer_transport") is not True
            or member_payload.get("master_integrals_evaluated") is not False
            or member_payload.get("ordered_master_component_hashes_sha256")
            != canonical_json_hash(
                [canonical_json_hash(item) for item in member_payload["master_components"]]
            )
            or member_payload.get("profile_MI_root_sha256")
            != canonical_json_hash(
                {
                    key: value
                    for key, value in member_payload.items()
                    if key != "profile_MI_root_sha256"
                }
            )
        ):
            raise Phase3H1H4FinalCandidatePromotionError("H3/H4 MI payload changed")
        if kind == "validation" and (
            member_payload.get("graph_count") != 31
            or member_payload.get("exact_fit_state_counts") != [0, 1]
            or member_payload.get("independent_holdout_state_counts") != [2, 3]
            or member_payload.get("all_31_graphs_pass_u0_u1_endpoint_checks") is not True
            or member_payload.get("all_31_graphs_pass_u2_u3_independent_holdouts") is not True
            or member_payload.get("all_functional_u_degrees_at_most_one") is not True
            or len(member_payload.get("finite_field_checks", ())) != 4
            or len(member_payload.get("graph_records", ())) != 31
            or member_payload.get("profile_validation_root_sha256")
            != canonical_json_hash(
                {
                    key: value
                    for key, value in member_payload.items()
                    if key != "profile_validation_root_sha256"
                }
            )
        ):
            raise Phase3H1H4FinalCandidatePromotionError(
                "H3/H4 validation payload changed"
            )
        selected[profile_id][kind] = artifact
    known_hashes = set(record_hashes)
    if (
        any(
            upstream not in known_hashes
            for artifact in members.values()
            for upstream in artifact["upstream_hashes"]
        )
        or any(root not in known_hashes for root in manifest["upstream_hashes"])
    ):
        raise Phase3H1H4FinalCandidatePromotionError(
            "H3/H4 manifest dependency closure changed"
        )
    if any(set(record) != {"source", "MI", "validation"} for record in selected.values()):
        raise Phase3H1H4FinalCandidatePromotionError(
            "H3/H4 source/MI/validation profile coverage changed"
        )
    return selected


def _validate_clean(
    clean: Mapping[str, Any], *, manifest_sha256: str, artifact_type: str,
    exact_single_upstream: bool = True,
) -> None:
    try:
        verify_artifact(clean)
    except ArtifactValidationError as exc:
        raise Phase3H1H4FinalCandidatePromotionError(f"upstream clean changed: {exc}") from exc
    upstream_ok = (
        clean["upstream_hashes"] == [manifest_sha256]
        if exact_single_upstream
        else manifest_sha256 in clean["upstream_hashes"]
    )
    if clean["artifact_type"] != artifact_type or not upstream_ok:
        raise Phase3H1H4FinalCandidatePromotionError("upstream clean lineage changed")
    payload = _mapping(clean["payload"], "upstream clean payload")
    if artifact_type == h1_formal.CLEAN_REPLAY_TYPE and (
        payload.get("candidate_maps_sha256") != manifest_sha256
        or payload.get("independent_fresh_three_object_recomputation_completed") is not True
        or payload.get("stored_three_objects_match_live_canonical_bytes") is not True
        or payload.get("artifact_write_count_before_terminal_clean_append") != 0
        or payload.get("scientific_full_numerator_certificate") is not False
    ):
        raise Phase3H1H4FinalCandidatePromotionError("H1/H2 clean replay contract changed")
    if artifact_type == h3_full.CLEAN_TYPE and (
        payload.get("manifest_sha256") != manifest_sha256
        or payload.get("zero_write_rebuild_before_clean") is not True
        or payload.get("clean_replay_root_last") is not True
        or payload.get("external_target_read") is not False
        or payload.get("finite_candidate_manifest_consumed") is not False
    ):
        raise Phase3H1H4FinalCandidatePromotionError("H3/H4 clean replay contract changed")
    if _forbidden_provenance(clean):
        raise Phase3H1H4FinalCandidatePromotionError(
            "target/known/superseded provenance is forbidden"
        )


def _validated_R2_attestation_closure(
    closure: Any, H1_record: Mapping[str, Any]
) -> dict[str, Any]:
    """Validate the complete public R2 closure consumed by this promotion."""

    result = _exact_keys(
        closure,
        set(R2_ATTESTATION_CLOSURE_KEYS),
        "H1/H2 R2 successor-promotion attestation closure",
    )
    for key in {
        "candidate_maps_sha256",
        "clean_replay_sha256",
        *H1_ATTESTATION_SHA256_FIELDS,
        "public_verifier_process_identity_sha256",
    }:
        _require_hash(result[key], f"R2 closure {key}")
    closure_core = {
        key: value
        for key, value in result.items()
        if key
        not in {
            "attestation_closure_sha256",
            "public_verifier_process_identity_sha256",
        }
    }
    direct_upstream_roots = {
        result["candidate_maps_sha256"],
        result["clean_replay_sha256"],
        result["build_execution_identity_sha256"],
        result["replay_execution_attestation_sha256"],
        result["attestation_closure_sha256"],
    }
    if (
        result["schema_version"] != 1
        or result["stage_id"] != h1_r2.STAGE_ID
        or result["candidate_maps_sha256"] != H1_record["primary_sha256"]
        or result["clean_replay_sha256"] != H1_record["clean_sha256"]
        or any(
            result[key] != H1_record[key]
            for key in H1_ATTESTATION_SHA256_FIELDS
        )
        or result["attestation_closure_sha256"]
        != canonical_json_hash(closure_core)
        or len(direct_upstream_roots) != 5
        or result["build_replay_kernel_identities_distinct"] is not True
        or result["build_replay_public_kernel_identities_pairwise_distinct"]
        is not True
        or result["entry_and_executable_content_identical"] is not True
        or result["legacy_shared_four_object_science_reverified"] is not True
        or result["public_two_tree_zero_write"] is not True
        or result["synthetic_protocol_fixture"] is not False
    ):
        raise Phase3H1H4FinalCandidatePromotionError(
            "H1/H2 R2 public typed-attestation closure changed or is incomplete"
        )
    return dict(result)


def _synthetic_R2_attestation_closure(
    *, candidate_maps_sha256: str, clean_replay_sha256: str
) -> dict[str, Any]:
    """Build a deterministic, explicitly non-production protocol fixture."""

    build_root = canonical_json_hash(
        {
            "fixture": "synthetic_R2_build_execution_identity",
            "candidate_maps_sha256": candidate_maps_sha256,
        }
    )
    replay_root = canonical_json_hash(
        {
            "fixture": "synthetic_R2_replay_execution_attestation",
            "clean_replay_sha256": clean_replay_sha256,
        }
    )
    shared_tree_root = canonical_json_hash(
        {
            "fixture": "synthetic_R2_shared_complete_strong_tree",
            "candidate_maps_sha256": candidate_maps_sha256,
            "clean_replay_sha256": clean_replay_sha256,
        }
    )
    attestation_tree_root = canonical_json_hash(
        {
            "fixture": "synthetic_R2_attestation_complete_strong_tree",
            "build_execution_identity_sha256": build_root,
            "replay_execution_attestation_sha256": replay_root,
        }
    )
    core = {
        "schema_version": 1,
        "stage_id": h1_r2.STAGE_ID,
        "candidate_maps_sha256": candidate_maps_sha256,
        "clean_replay_sha256": clean_replay_sha256,
        "build_execution_identity_sha256": build_root,
        "replay_execution_attestation_sha256": replay_root,
        "shared_complete_strong_tree_sha256": shared_tree_root,
        "attestation_complete_strong_tree_sha256": attestation_tree_root,
        "build_replay_kernel_identities_distinct": False,
        "build_replay_public_kernel_identities_pairwise_distinct": False,
        "entry_and_executable_content_identical": False,
        "legacy_shared_four_object_science_reverified": False,
        "public_two_tree_zero_write": False,
        "synthetic_protocol_fixture": True,
    }
    return {
        **core,
        "attestation_closure_sha256": canonical_json_hash(core),
        "public_verifier_process_identity_sha256": canonical_json_hash(
            {
                "fixture": "synthetic_R2_public_verifier_process_identity",
                "candidate_maps_sha256": candidate_maps_sha256,
                "clean_replay_sha256": clean_replay_sha256,
            }
        ),
    }


def _validate_live_producer_registries(
    spec: Mapping[str, Any],
) -> dict[str, Any]:
    """Bind registered roots to both live producer StageSpecs without targets."""

    h1_record, h3_record = spec["upstream_inputs"]
    h1_path = _workspace_path(h1_record["producer_spec_path"], "H1/H2 producer spec", must_exist=True)
    try:
        h1_spec = h1_r2.load_stage_spec(h1_path)
        h1_r2.require_cached_path_ready(h1_spec)
    except Exception as exc:
        raise Phase3H1H4FinalCandidatePromotionError(
            f"H1/H2 R2 complete registered validation failed: {exc}"
        ) from exc
    h1_registration = _mapping(
        h1_spec.get("formal_registration"), "H1/H2 formal registration"
    )
    h1_roots = _mapping(h1_registration.get("registered_roots"), "H1/H2 registered roots")
    h1_attestations = _mapping(
        h1_registration.get("registered_attestation_roots"),
        "H1/H2 registered attestation roots",
    )
    h1_artifact_plan = _mapping(h1_spec.get("artifact_plan"), "H1/H2 artifact plan")
    h1_claims = _mapping(h1_spec.get("claim_boundary"), "H1/H2 claim boundary")
    if (
        h1_spec.get("stage_id") != H1_PRODUCER_STAGE_ID
        or h1_spec.get("status") != H1_PRODUCER_STATUS
        or h1_registration.get("state") != h1_r2.FORMAL_PUBLIC_READY
        or h1_roots.get("candidate_maps_sha256") != h1_record["primary_sha256"]
        or h1_roots.get("clean_replay_sha256") != h1_record["clean_sha256"]
        or h1_attestations.get("build_execution_identity_sha256")
        != h1_record["build_execution_identity_sha256"]
        or h1_attestations.get("replay_execution_attestation_sha256")
        != h1_record["replay_execution_attestation_sha256"]
        or h1_artifact_plan.get("formal_root") != h1_record["artifact_root"]
        or h1_artifact_plan.get("attestation_root")
        != h1_record["attestation_root"]
        or h1_registration.get("formal_artifact_write_authorized") is not True
        or h1_claims.get("successor_scoped_identity_attestation_complete")
        is not True
        or h1_claims.get("public_zero_write_replay_complete") is not True
    ):
        raise Phase3H1H4FinalCandidatePromotionError(
            "H1/H2 live producer is not the complete R2 public attestation state"
        )
    try:
        h1_closure = h1_r2.successor_promotion_attestation_closure(
            spec_path=h1_path,
            output_root=_workspace_path(
                h1_record["artifact_root"], "H1/H2 producer artifact root"
            ),
            attestation_root=_workspace_path(
                h1_record["attestation_root"],
                "H1/H2 producer attestation root",
            ),
        )
    except Exception as exc:
        raise Phase3H1H4FinalCandidatePromotionError(
            f"H1/H2 R2 public attestation closure validation failed: {exc}"
        ) from exc
    validated_h1_closure = _validated_R2_attestation_closure(
        h1_closure, h1_record
    )
    h3_path = _workspace_path(h3_record["producer_spec_path"], "H3/H4 producer spec", must_exist=True)
    h3_spec = h3_full.load_stage_spec(h3_path)
    h3_registry = _mapping(h3_spec.get("formal_registry"), "H3/H4 formal registry")
    if (
        h3_spec.get("stage_id") != H3_PRODUCER_STAGE_ID
        or h3_spec.get("status") != H3_PRODUCER_STATUS
        or h3_registry.get("registration_state") != "REGISTERED"
        or h3_registry.get("registered_manifest_sha256") != h3_record["primary_sha256"]
        or h3_registry.get("registered_clean_sha256") != h3_record["clean_sha256"]
    ):
        raise Phase3H1H4FinalCandidatePromotionError(
            "H3/H4 live registered producer roots changed"
        )
    try:
        h3_verification = h3_full.verify_registered_formal_stream(
            spec_path=h3_path,
            artifact_root=_workspace_path(
                h3_record["artifact_root"],
                "H3/H4 producer artifact root",
                must_exist=True,
            ),
        )
    except Exception as exc:
        raise Phase3H1H4FinalCandidatePromotionError(
            f"H3/H4 own public verifier failed: {exc}"
        ) from exc
    if (
        h3_verification.get("manifest_sha256") != h3_record["primary_sha256"]
        or h3_verification.get("clean_sha256") != h3_record["clean_sha256"]
        or h3_verification.get("zero_write_public_verification") is not True
    ):
        raise Phase3H1H4FinalCandidatePromotionError(
            "H3/H4 own public verification roots changed"
        )
    return validated_h1_closure


def derive_formal_artifacts(
    spec: Mapping[str, Any],
    *,
    H1_H2_candidate_maps: Mapping[str, Any],
    H1_H2_clean: Mapping[str, Any],
    H3_H4_manifest: Mapping[str, Any],
    H3_H4_members: Mapping[str, Mapping[str, Any]],
    H3_H4_clean: Mapping[str, Any],
    synthetic_only: bool = False,
) -> tuple[dict[str, Mapping[str, Any]], Mapping[str, Any], None]:
    """Derive the complete build prefix without writes.

    The process-bound clean root cannot exist until a genuinely separate replay
    process observes the stored build manifest.
    """

    _static_import_guard()
    runtime_baseline = _runtime_import_guard(strict=not synthetic_only)
    H1_attestation_closure: dict[str, Any] | None = None
    if not synthetic_only:
        validate_stage_spec(spec)
        if missing_input_roots(spec):
            raise Phase3H1H4FinalCandidatePromotionError(
                "production derivation requires both registered live inputs"
            )
        h1_record, h3_record = spec["upstream_inputs"]
        h1_candidate_envelope = _mapping(
            H1_H2_candidate_maps, "production H1/H2 candidate-map envelope"
        )
        h1_clean_envelope = _mapping(
            H1_H2_clean, "production H1/H2 clean envelope"
        )
        h3_manifest_envelope = _mapping(
            H3_H4_manifest, "production H3/H4 manifest envelope"
        )
        h3_clean_envelope = _mapping(
            H3_H4_clean, "production H3/H4 clean envelope"
        )
        if (
            h1_record["primary_sha256"] != h1_candidate_envelope.get("content_hash")
            or h1_record["clean_sha256"] != h1_clean_envelope.get("content_hash")
            or h3_record["primary_sha256"] != h3_manifest_envelope.get("content_hash")
            or h3_record["clean_sha256"] != h3_clean_envelope.get("content_hash")
        ):
            raise Phase3H1H4FinalCandidatePromotionError(
                "production envelopes differ from registered input roots"
            )
        H1_attestation_closure = _validate_live_producer_registries(spec)
    science = scientific_stage_spec_hash(spec)
    h1_profiles = _validate_candidate_maps(H1_H2_candidate_maps)
    _validate_clean(
        H1_H2_clean,
        manifest_sha256=H1_H2_candidate_maps["content_hash"],
        artifact_type=h1_formal.CLEAN_REPLAY_TYPE,
        exact_single_upstream=False,
    )
    if H1_H2_clean["spec_hash"] != H1_H2_candidate_maps["spec_hash"]:
        raise Phase3H1H4FinalCandidatePromotionError(
            "H1/H2 candidate-map and clean scientific specs differ"
        )
    h3_profiles = _validate_h3_members(H3_H4_manifest, H3_H4_members)
    _validate_clean(
        H3_H4_clean,
        manifest_sha256=H3_H4_manifest["content_hash"],
        artifact_type=h3_full.CLEAN_TYPE,
    )
    if H3_H4_clean["spec_hash"] != H3_H4_manifest["spec_hash"]:
        raise Phase3H1H4FinalCandidatePromotionError(
            "H3/H4 manifest and clean scientific specs differ"
        )
    graph_assembly_root = _require_hash(
        spec["family_contract"]["graph_assembly_content_sha256"],
        "graph assembly root",
    )
    if H1_attestation_closure is None:
        H1_attestation_closure = _synthetic_R2_attestation_closure(
            candidate_maps_sha256=H1_H2_candidate_maps["content_hash"],
            clean_replay_sha256=H1_H2_clean["content_hash"],
        )
    H1_binding_upstream_roots = [
        H1_H2_candidate_maps["content_hash"],
        H1_H2_clean["content_hash"],
        H1_attestation_closure["build_execution_identity_sha256"],
        H1_attestation_closure["replay_execution_attestation_sha256"],
        H1_attestation_closure["attestation_closure_sha256"],
    ]
    if len(set(H1_binding_upstream_roots)) != 5:
        raise Phase3H1H4FinalCandidatePromotionError(
            "H1/H2 candidate, clean, build, replay, and closure roots must be distinct"
        )
    h1_binding = make_artifact(
        artifact_type=INPUT_BINDING_TYPE,
        spec_hash=science,
        upstream_hashes=H1_binding_upstream_roots,
        payload={
            "schema_version": 2,
            "input_id": "H1_H2",
            "producer_stage_id": (
                f"synthetic-{H1_PRODUCER_STAGE_ID}" if synthetic_only else H1_PRODUCER_STAGE_ID
            ),
            "producer_status": (
                "SYNTHETIC_REGISTERED" if synthetic_only else H1_PRODUCER_STATUS
            ),
            "candidate_maps_sha256": H1_H2_candidate_maps["content_hash"],
            "clean_sha256": H1_H2_clean["content_hash"],
            "build_execution_identity_sha256": H1_attestation_closure[
                "build_execution_identity_sha256"
            ],
            "replay_execution_attestation_sha256": H1_attestation_closure[
                "replay_execution_attestation_sha256"
            ],
            "shared_complete_strong_tree_sha256": H1_attestation_closure[
                "shared_complete_strong_tree_sha256"
            ],
            "attestation_complete_strong_tree_sha256": H1_attestation_closure[
                "attestation_complete_strong_tree_sha256"
            ],
            "attestation_closure_sha256": H1_attestation_closure[
                "attestation_closure_sha256"
            ],
            "attestation_closure_root_semantics": (
                H1_ATTESTATION_CLOSURE_ROOT_SEMANTICS
            ),
            "R2_typed_identity_attestation_closure_reverified": (
                not synthetic_only
            ),
            "R2_public_two_tree_zero_write_reverified": (
                H1_attestation_closure["public_two_tree_zero_write"]
            ),
            "typed_envelopes_reverified": True,
            "naked_hash_accepted": False,
            "synthetic_protocol_fixture": H1_attestation_closure[
                "synthetic_protocol_fixture"
            ],
            "external_target_read": False,
        },
    )
    h3_binding = make_artifact(
        artifact_type=INPUT_BINDING_TYPE,
        spec_hash=science,
        upstream_hashes=[
            H3_H4_manifest["content_hash"],
            H3_H4_clean["content_hash"],
        ],
        payload={
            "schema_version": 1,
            "input_id": "H3_H4",
            "producer_stage_id": (
                f"synthetic-{H3_PRODUCER_STAGE_ID}" if synthetic_only else H3_PRODUCER_STAGE_ID
            ),
            "producer_status": (
                "SYNTHETIC_REGISTERED" if synthetic_only else H3_PRODUCER_STATUS
            ),
            "manifest_sha256": H3_H4_manifest["content_hash"],
            "clean_sha256": H3_H4_clean["content_hash"],
            "typed_member_count": len(H3_H4_members),
            "typed_envelopes_reverified": True,
            "naked_hash_accepted": False,
            "external_target_read": False,
        },
    )
    profile_triplets = {
        profile: {
            "profile_id": profile,
            "source_sha256": h3_profiles[profile]["source"]["content_hash"],
            "MI_sha256": h3_profiles[profile]["MI"]["content_hash"],
            "validation_sha256": h3_profiles[profile]["validation"]["content_hash"],
        }
        for profile in H3_PROFILE_ORDER
    }
    h3_lineage = make_artifact(
        artifact_type=H3_H4_LINEAGE_TYPE,
        spec_hash=science,
        upstream_hashes=[
            h3_binding["content_hash"],
            *(
                h3_profiles[profile][kind]["content_hash"]
                for profile in H3_PROFILE_ORDER
                for kind in ("source", "MI", "validation")
            ),
        ],
        payload={
            "schema_version": 1,
            "families": ["H3", "H4"],
            "parity_sheets": ["positive", "parity_swap"],
            "functional_gauge_replacement_authorized": True,
            "affine_u_graph_source_ready": True,
            "regular_graph_ids_sha256": h3_full.REGULAR_GRAPH_IDS_SHA256,
            "P_LSZ_formal_graph_ids_sha256": h3_full.FORMAL_GRAPH_IDS_SHA256,
            "scientific_full_candidate_lineage": True,
            "graph_assembly_content_sha256": graph_assembly_root,
            "source_manifest_sha256": H3_H4_manifest["content_hash"],
            "source_clean_sha256": H3_H4_clean["content_hash"],
            "ordered_profile_triplets": [profile_triplets[p] for p in H3_PROFILE_ORDER],
            "ordered_profile_triplets_sha256": canonical_json_hash(
                [profile_triplets[p] for p in H3_PROFILE_ORDER]
            ),
            "external_target_read": False,
            "master_integrals_evaluated": False,
        },
    )
    members: dict[str, Mapping[str, Any]] = {
        _logical_path(h1_binding): h1_binding,
        _logical_path(h3_binding): h3_binding,
        _logical_path(h3_lineage): h3_lineage,
    }
    candidates: list[Mapping[str, Any]] = []
    payload_roots: list[str] = []
    for family in FAMILY_ORDER:
        if family in ("H1", "H2"):
            lineage = H1_H2_candidate_maps["content_hash"]
            source_records = [h1_profiles[profile] for profile in PROFILE_ORDER[family]]
            source_kind = "registered_rational_candidate_maps"
            source_root = H1_H2_candidate_maps["content_hash"]
            producer_stage = H1_PRODUCER_STAGE_ID
            producer_status = H1_PRODUCER_STATUS
            binding_root = h1_binding["content_hash"]
        else:
            lineage = h3_lineage["content_hash"]
            source_records = [profile_triplets[profile] for profile in PROFILE_ORDER[family]]
            source_kind = "registered_full_functional_profile_triplets"
            source_root = H3_H4_manifest["content_hash"]
            producer_stage = H3_PRODUCER_STAGE_ID
            producer_status = H3_PRODUCER_STATUS
            binding_root = h3_binding["content_hash"]
        family_payload = make_artifact(
            artifact_type=FAMILY_PAYLOAD_TYPE,
            spec_hash=science,
            upstream_hashes=[binding_root, lineage, source_root],
            payload={
                "schema_version": 1,
                "family_id": family,
                "ordered_profile_ids": list(PROFILE_ORDER[family]),
                "source_kind": source_kind,
                "source_root_sha256": source_root,
                "source_candidate_lineage_sha256": lineage,
                "ordered_profile_records": source_records,
                "ordered_profile_records_sha256": canonical_json_hash(source_records),
                "lossless_typed_source_consumed": True,
                "naked_hash_accepted": False,
                "external_target_read": False,
                "known_answer_read": False,
                "master_integrals_evaluated": False,
            },
        )
        final = make_artifact(
            artifact_type=FINAL_CANDIDATE_TYPE,
            spec_hash=science,
            upstream_hashes=[lineage, family_payload["content_hash"]],
            payload={
                "schema_version": 1,
                "family_id": family,
                "producer_stage_id": STAGE_ID,
                "producer_status": PROMOTION_PRODUCER_STATUS,
                "source_producer_stage_id": producer_stage,
                "source_producer_status": producer_status,
                "synthetic_only": synthetic_only,
                "registered_final_exact_candidate": True,
                "source_candidate_lineage_sha256": lineage,
                "candidate_payload_sha256": family_payload["content_hash"],
                "target_or_known_answer_read_before_freeze": False,
                "superseded_lineage_consumed": False,
                "tree_or_point_Ward_used_as_functional_proof": False,
                "external_target_read": False,
            },
        )
        members[_logical_path(family_payload)] = family_payload
        members[_logical_path(final)] = final
        integrated_gate.validate_final_candidate(
            final,
            family_id=family,
            synthetic_allowed=synthetic_only,
            candidate_payload_envelope=family_payload,
        )
        payload_roots.append(family_payload["content_hash"])
        candidates.append(final)
    candidate_roots = [candidate["content_hash"] for candidate in candidates]
    if len(set(candidate_roots)) != 4 or len(set(payload_roots)) != 4:
        raise Phase3H1H4FinalCandidatePromotionError(
            "family candidate or payload roots are not pairwise distinct"
        )
    if len(members) != MEMBER_COUNT:
        raise Phase3H1H4FinalCandidatePromotionError("formal member count changed")
    inventory = [
        {
            "relative_path": path,
            "artifact_type": artifact["artifact_type"],
            "content_hash": artifact["content_hash"],
            "file_sha256": sha256(_artifact_bytes(artifact)).hexdigest(),
            "size_bytes": len(_artifact_bytes(artifact)),
        }
        for path, artifact in sorted(members.items())
    ]
    manifest = make_artifact(
        artifact_type=MANIFEST_TYPE,
        spec_hash=science,
        upstream_hashes=candidate_roots,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "member_count": MEMBER_COUNT,
            "member_inventory": inventory,
            "member_inventory_sha256": canonical_json_hash(inventory),
            "family_order": list(FAMILY_ORDER),
            "ordered_candidate_roots": candidate_roots,
            "ordered_family_payload_roots": payload_roots,
            "H3_H4_lineage_sha256": h3_lineage["content_hash"],
            "manifest_root_last": True,
            "external_target_read": False,
            "scientific_full_numerator_certificate": False,
        },
        metadata={"build_process_identity": _current_process_identity()},
    )
    _runtime_import_guard(runtime_baseline)
    return members, manifest, None


def _load_registered_inputs(
    spec: Mapping[str, Any],
) -> tuple[Mapping[str, Any], Mapping[str, Any], Mapping[str, Any], dict[str, Mapping[str, Any]], Mapping[str, Any]]:
    if missing_input_roots(spec):
        raise Phase3H1H4FinalCandidatePromotionError(
            "registered upstream inputs are incomplete"
        )
    h1_record, h3_record = spec["upstream_inputs"]
    h1_root = _workspace_path(h1_record["artifact_root"], "H1/H2 artifact root", must_exist=True)
    h3_root = _workspace_path(h3_record["artifact_root"], "H3/H4 artifact root", must_exist=True)
    h1_candidate = read_artifact(
        h1_root / h1_formal.CANDIDATE_MAPS_TYPE / f"{h1_record['primary_sha256']}.json",
        expected_content_hash=h1_record["primary_sha256"],
    )
    h1_clean = read_artifact(
        h1_root / h1_formal.CLEAN_REPLAY_TYPE / f"{h1_record['clean_sha256']}.json",
        expected_content_hash=h1_record["clean_sha256"],
    )
    h3_manifest = read_artifact(
        h3_root / h3_full.MANIFEST_TYPE / f"{h3_record['primary_sha256']}.json",
        expected_content_hash=h3_record["primary_sha256"],
    )
    records = list(_sequence(h3_manifest["payload"].get("members"), "H3/H4 manifest members"))
    h3_members = {
        str(record["path"]): read_artifact(
            _safe_bundle_member_path(h3_root, record["path"]),
            expected_content_hash=record["content_hash"],
        )
        for record in records
    }
    h3_clean = read_artifact(
        h3_root / h3_full.CLEAN_TYPE / f"{h3_record['clean_sha256']}.json",
        expected_content_hash=h3_record["clean_sha256"],
    )
    return h1_candidate, h1_clean, h3_manifest, h3_members, h3_clean


def _write_create_once(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    except FileExistsError:
        if path.read_bytes() != data:
            raise Phase3H1H4FinalCandidatePromotionError(
                f"create-once collision: {path}"
            )
        return
    with os.fdopen(descriptor, "wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())


def _strong_tree_snapshot(root: Path) -> dict[str, tuple[Any, ...]]:
    """Snapshot root, directories and regular files; reject every exotic entry."""

    if not root.exists() and not root.is_symlink():
        return {}
    try:
        root_stat = root.lstat()
    except OSError as exc:
        raise Phase3H1H4FinalCandidatePromotionError(
            f"cannot stat formal root: {exc}"
        ) from exc
    if stat_module.S_ISLNK(root_stat.st_mode) or not stat_module.S_ISDIR(
        root_stat.st_mode
    ):
        raise Phase3H1H4FinalCandidatePromotionError(
            "formal root must be a real directory, not a symlink"
        )
    result: dict[str, tuple[Any, ...]] = {
        ".": (
            "directory",
            stat_module.S_IMODE(root_stat.st_mode),
            root_stat.st_mtime_ns,
            root_stat.st_ino,
        )
    }
    for current, directory_names, file_names in os.walk(root, followlinks=False):
        current_path = Path(current)
        for name in sorted([*directory_names, *file_names]):
            path = current_path / name
            logical = path.relative_to(root).as_posix()
            try:
                entry_stat = path.lstat()
            except OSError as exc:
                raise Phase3H1H4FinalCandidatePromotionError(
                    f"cannot stat formal entry {logical}: {exc}"
                ) from exc
            if stat_module.S_ISLNK(entry_stat.st_mode):
                raise Phase3H1H4FinalCandidatePromotionError(
                    f"formal tree symlink is forbidden: {logical}"
                )
            if stat_module.S_ISDIR(entry_stat.st_mode):
                result[logical] = (
                    "directory",
                    stat_module.S_IMODE(entry_stat.st_mode),
                    entry_stat.st_mtime_ns,
                    entry_stat.st_ino,
                )
            elif stat_module.S_ISREG(entry_stat.st_mode):
                raw = path.read_bytes()
                result[logical] = (
                    "file",
                    stat_module.S_IMODE(entry_stat.st_mode),
                    len(raw),
                    entry_stat.st_mtime_ns,
                    entry_stat.st_ino,
                    sha256(raw).hexdigest(),
                )
            else:
                raise Phase3H1H4FinalCandidatePromotionError(
                    f"non-regular formal entry is forbidden: {logical}"
                )
    return dict(sorted(result.items()))


def _tree_snapshot(root: Path) -> dict[str, tuple[str, int, int]]:
    strong = _strong_tree_snapshot(root)
    return {
        logical: (record[5], record[2], record[3])
        for logical, record in strong.items()
        if record[0] == "file"
    }


def _verify_tree(
    root: Path,
    members: Mapping[str, Mapping[str, Any]],
    manifest: Mapping[str, Any],
    clean: Mapping[str, Any] | None,
) -> dict[str, tuple[str, int, int]]:
    expected = {**members, _logical_path(manifest): manifest}
    if clean is not None:
        expected[_logical_path(clean)] = clean
    strong = _strong_tree_snapshot(root)
    expected_directories: set[str] = set()
    for logical in expected:
        parts = PurePosixPath(logical).parts[:-1]
        for depth in range(1, len(parts) + 1):
            expected_directories.add(PurePosixPath(*parts[:depth]).as_posix())
    expected_entries = {".", *expected_directories, *expected}
    if set(strong) != expected_entries:
        raise Phase3H1H4FinalCandidatePromotionError(
            "formal root/directory/file inventory changed: "
            f"extra={sorted(set(strong) - expected_entries)} "
            f"missing={sorted(expected_entries - set(strong))}"
        )
    for logical, artifact in expected.items():
        path = root / PurePosixPath(logical)
        expected_bytes = _artifact_bytes(artifact)
        if path.read_bytes() != expected_bytes:
            raise Phase3H1H4FinalCandidatePromotionError(
                f"formal artifact is not exact canonical JSON+LF: {logical}"
            )
        loaded = read_artifact(path, expected_content_hash=artifact["content_hash"])
        if loaded != artifact:
            raise Phase3H1H4FinalCandidatePromotionError(
                f"formal artifact envelope changed: {logical}"
            )
        if loaded["artifact_type"] == MANIFEST_TYPE:
            _validate_build_manifest_envelope(loaded)
        elif "metadata" in loaded:
            raise Phase3H1H4FinalCandidatePromotionError(
                f"unhashed formal artifact metadata is forbidden: {logical}"
            )
        if _forbidden_provenance(loaded):
            raise Phase3H1H4FinalCandidatePromotionError(
                f"forbidden formal artifact provenance: {logical}"
            )
    inventory = [
        {
            "relative_path": path,
            "artifact_type": artifact["artifact_type"],
            "content_hash": artifact["content_hash"],
            "file_sha256": sha256(_artifact_bytes(artifact)).hexdigest(),
            "size_bytes": len(_artifact_bytes(artifact)),
        }
        for path, artifact in sorted(members.items())
    ]
    if (
        manifest["payload"].get("member_inventory") != inventory
        or manifest["payload"].get("member_inventory_sha256")
        != canonical_json_hash(inventory)
    ):
        raise Phase3H1H4FinalCandidatePromotionError(
            "manifest member byte inventory changed"
        )
    manifest_mtime = (root / _logical_path(manifest)).stat().st_mtime_ns
    if any((root / logical).stat().st_mtime_ns > manifest_mtime for logical in members):
        raise Phase3H1H4FinalCandidatePromotionError("manifest is not root-last")
    if clean is not None and (root / _logical_path(clean)).stat().st_mtime_ns < manifest_mtime:
        raise Phase3H1H4FinalCandidatePromotionError("clean replay is not terminal")
    return _tree_snapshot(root)


def _registry_matches(
    registry: Mapping[str, Any], manifest: Mapping[str, Any], clean: Mapping[str, Any] | None
) -> None:
    expected_candidates = dict(
        zip(FAMILY_ORDER, manifest["payload"]["ordered_candidate_roots"], strict=True)
    )
    if (
        registry["candidate_roots"] != expected_candidates
        or registry["H3_H4_lineage_sha256"] != manifest["payload"]["H3_H4_lineage_sha256"]
        or registry["manifest_sha256"] != manifest["content_hash"]
        or (clean is not None and registry["clean_sha256"] != clean["content_hash"])
    ):
        raise Phase3H1H4FinalCandidatePromotionError("registered formal roots changed")


def _append_clean_transaction(
    root: Path,
    members: Mapping[str, Mapping[str, Any]],
    manifest: Mapping[str, Any],
) -> tuple[dict[str, tuple[str, int, int]], Mapping[str, Any]]:
    """Verify a different-process recomputation and append exactly one clean."""

    manifest_path = _artifact_path(root, manifest)
    stored_manifest_bytes = manifest_path.read_bytes()
    stored_manifest = read_artifact(
        manifest_path,
        expected_content_hash=manifest["content_hash"],
    )
    build_identity = _validate_build_manifest_envelope(stored_manifest)
    if {key: value for key, value in stored_manifest.items() if key != "metadata"} != {
        key: value for key, value in manifest.items() if key != "metadata"
    }:
        raise Phase3H1H4FinalCandidatePromotionError(
            "fresh replay manifest root changed"
        )
    before = _verify_tree(root, members, stored_manifest, None)
    strong_before = _strong_tree_snapshot(root)
    if _tree_snapshot(root) != before:
        raise Phase3H1H4FinalCandidatePromotionError(
            "prefix changed during fresh replay"
        )
    replay_identity = _current_process_identity()
    clean = _make_process_bound_clean(
        stored_manifest,
        build_process_identity=build_identity,
        replay_process_identity=replay_identity,
        stored_manifest_file_sha256=sha256(stored_manifest_bytes).hexdigest(),
    )
    if _strong_tree_snapshot(root) != strong_before:
        raise Phase3H1H4FinalCandidatePromotionError(
            "prefix strong snapshot changed before clean append"
        )
    _write_create_once(_artifact_path(root, clean), _artifact_bytes(clean))
    after = _verify_tree(root, members, stored_manifest, clean)
    _validate_process_bound_clean(
        clean,
        manifest=stored_manifest,
        stored_manifest_bytes=stored_manifest_bytes,
    )
    return after, clean


def _public_zero_write_transaction(
    root: Path,
    members: Mapping[str, Mapping[str, Any]],
    manifest: Mapping[str, Any],
    clean: Mapping[str, Any],
) -> dict[str, tuple[str, int, int]]:
    """Verify a registered tree twice and require an identical strong snapshot."""

    stored_manifest = read_artifact(
        _artifact_path(root, manifest),
        expected_content_hash=manifest["content_hash"],
    )
    _validate_build_manifest_envelope(stored_manifest)
    if {key: value for key, value in stored_manifest.items() if key != "metadata"} != {
        key: value for key, value in manifest.items() if key != "metadata"
    }:
        raise Phase3H1H4FinalCandidatePromotionError(
            "public replay manifest science changed"
        )
    stored_manifest_bytes = _artifact_bytes(stored_manifest)
    _validate_process_bound_clean(
        clean,
        manifest=stored_manifest,
        stored_manifest_bytes=stored_manifest_bytes,
    )
    strong_before = _strong_tree_snapshot(root)
    before = _verify_tree(root, members, stored_manifest, clean)
    after = _verify_tree(root, members, stored_manifest, clean)
    if before != after or _strong_tree_snapshot(root) != strong_before:
        raise Phase3H1H4FinalCandidatePromotionError(
            "public replay changed formal tree"
        )
    return after


def discover_no_store(
    *, spec_path: str | Path = DEFAULT_SPEC_PATH,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
) -> dict[str, Any]:
    """Revalidate registered inputs and compute every future root with no writes."""

    spec, _raw, science = load_stage_spec(spec_path)
    registry = spec["formal_registry"]
    if (
        spec["status"] != INPUT_READY_STATUS
        or registry["state"] != "INPUTS_REGISTERED_DISCOVERY_READY"
    ):
        blockers = missing_input_roots(spec)
        return {
            "ok": True,
            "stage_id": STAGE_ID,
            "status": spec["status"],
            "stage_spec_scientific_sha256": science,
            "formal_root_discovery_executed": False,
            "ordered_blockers": blockers,
            "missing_input_root_count": len(blockers),
            "formal_roots": None,
            "persistent_write_count": 0,
            "formal_CAS_written": False,
        }
    root = Path(output_root)
    before = _strong_tree_snapshot(root)
    evidence = _load_registered_inputs(spec)
    members, manifest, _clean_pending = derive_formal_artifacts(
        spec,
        H1_H2_candidate_maps=evidence[0],
        H1_H2_clean=evidence[1],
        H3_H4_manifest=evidence[2],
        H3_H4_members=evidence[3],
        H3_H4_clean=evidence[4],
    )
    if _strong_tree_snapshot(root) != before:
        raise Phase3H1H4FinalCandidatePromotionError(
            "no-store discovery changed the formal root"
        )
    return {
        "ok": True,
        "stage_id": STAGE_ID,
        "status": BUILD_READY_STATUS,
        "stage_spec_scientific_sha256": science,
        "formal_root_discovery_executed": True,
        "formal_roots": {
            "candidate_roots": dict(
                zip(
                    FAMILY_ORDER,
                    manifest["payload"]["ordered_candidate_roots"],
                    strict=True,
                )
            ),
            "H3_H4_lineage_sha256": manifest["payload"]["H3_H4_lineage_sha256"],
            "manifest_sha256": manifest["content_hash"],
            "clean_sha256": "PENDING_FRESH_REPLAY_PROCESS_BOUND",
        },
        "member_count": len(members),
        "prefix_object_count": PREFIX_OBJECT_COUNT,
        "registered_object_count": REGISTERED_OBJECT_COUNT,
        "persistent_write_count": 0,
        "formal_CAS_written": False,
        "external_target_read": False,
        "scientific_full_numerator_certificate": False,
    }


def build_registered(
    *, spec_path: str | Path = DEFAULT_SPEC_PATH, output_root: str | Path = DEFAULT_OUTPUT_ROOT
) -> dict[str, Any]:
    spec, _raw, _science = load_stage_spec(spec_path)
    registry = spec["formal_registry"]
    if (
        spec["status"] != BUILD_READY_STATUS
        or registry["state"] != "BUILD_ROOTS_REGISTERED"
        or registry["build_authorized"] is not True
    ):
        raise Phase3H1H4FinalCandidatePromotionError("formal build is not registered or authorized")
    evidence = _load_registered_inputs(spec)
    members, manifest, _clean_pending = derive_formal_artifacts(
        spec,
        H1_H2_candidate_maps=evidence[0], H1_H2_clean=evidence[1],
        H3_H4_manifest=evidence[2], H3_H4_members=evidence[3], H3_H4_clean=evidence[4],
    )
    _registry_matches(registry, manifest, None)
    if registry["clean_sha256"] != "PENDING_FRESH_REPLAY":
        raise Phase3H1H4FinalCandidatePromotionError("build registry clean root changed")
    root = Path(output_root)
    existing = _strong_tree_snapshot(root)
    if any(logical != "." for logical in existing):
        raise Phase3H1H4FinalCandidatePromotionError("formal build root is not empty")
    for logical, artifact in sorted(members.items()):
        _write_create_once(root / PurePosixPath(logical), _artifact_bytes(artifact))
    _write_create_once(_artifact_path(root, manifest), _artifact_bytes(manifest))
    snapshot = _verify_tree(root, members, manifest, None)
    return {
        "ok": True,
        "stage_id": STAGE_ID,
        "status": BUILD_WRITTEN_STATUS,
        "candidate_roots": dict(zip(FAMILY_ORDER, manifest["payload"]["ordered_candidate_roots"], strict=True)),
        "H3_H4_lineage_sha256": manifest["payload"]["H3_H4_lineage_sha256"],
        "manifest_sha256": manifest["content_hash"],
        "expected_clean_sha256": "PENDING_FRESH_REPLAY_PROCESS_BOUND",
        "object_count": len(snapshot),
        "manifest_root_last": True,
        "formal_CAS_written": True,
    }


def append_fresh_clean_replay(
    *, spec_path: str | Path = DEFAULT_SPEC_PATH,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
) -> dict[str, Any]:
    spec, _raw, _science = load_stage_spec(spec_path)
    registry = spec["formal_registry"]
    if (
        spec["status"] != BUILD_WRITTEN_STATUS
        or registry["state"] != "BUILD_WRITTEN_REPLAY_REGISTERED"
        or registry["fresh_replay_authorized"] is not True
    ):
        raise Phase3H1H4FinalCandidatePromotionError("fresh replay is not registered or authorized")
    evidence = _load_registered_inputs(spec)
    members, manifest, _clean_pending = derive_formal_artifacts(
        spec,
        H1_H2_candidate_maps=evidence[0], H1_H2_clean=evidence[1],
        H3_H4_manifest=evidence[2], H3_H4_members=evidence[3], H3_H4_clean=evidence[4],
    )
    _registry_matches(registry, manifest, None)
    root = Path(output_root)
    after, clean = _append_clean_transaction(root, members, manifest)
    return {
        "ok": True,
        "stage_id": STAGE_ID,
        "status": REGISTERED_STATUS,
        "manifest_sha256": manifest["content_hash"],
        "clean_sha256": clean["content_hash"],
        "object_count": len(after),
        "fresh_typed_source_revalidation_equal": True,
        "prefix_unchanged_before_clean_append": True,
        "different_process_fresh_replay": True,
        "formal_CAS_written": True,
    }


def public_zero_write_replay(
    *, spec_path: str | Path = DEFAULT_SPEC_PATH, output_root: str | Path = DEFAULT_OUTPUT_ROOT
) -> dict[str, Any]:
    spec, _raw, _science = load_stage_spec(spec_path)
    registry = spec["formal_registry"]
    if (
        spec["status"] != REGISTERED_STATUS
        or registry["state"] != "REGISTERED_PUBLIC_ZERO_WRITE"
        or registry["public_replay_authorized"] is not True
    ):
        raise Phase3H1H4FinalCandidatePromotionError("public replay is not registered")
    evidence = _load_registered_inputs(spec)
    members, manifest, _clean_pending = derive_formal_artifacts(
        spec,
        H1_H2_candidate_maps=evidence[0], H1_H2_clean=evidence[1],
        H3_H4_manifest=evidence[2], H3_H4_members=evidence[3], H3_H4_clean=evidence[4],
    )
    _registry_matches(registry, manifest, None)
    root = Path(output_root)
    clean = read_artifact(
        root / CLEAN_TYPE / f"{registry['clean_sha256']}.json",
        expected_content_hash=registry["clean_sha256"],
    )
    _registry_matches(registry, manifest, clean)
    after = _public_zero_write_transaction(root, members, manifest, clean)
    return {
        "ok": True,
        "stage_id": STAGE_ID,
        "status": REGISTERED_STATUS,
        "candidate_roots": dict(registry["candidate_roots"]),
        "manifest_sha256": manifest["content_hash"],
        "clean_sha256": clean["content_hash"],
        "object_count": len(after),
        "registered_public_replay_zero_write": True,
        "persistent_write_count": 0,
        "external_target_read": False,
        "scientific_full_numerator_certificate": False,
    }


__all__ = [
    "BLOCKED_STATUS",
    "BUILD_READY_STATUS",
    "BUILD_WRITTEN_STATUS",
    "CLEAN_TYPE",
    "DEFAULT_OUTPUT_ROOT",
    "DEFAULT_SPEC_PATH",
    "FAMILY_ORDER",
    "FAMILY_PAYLOAD_TYPE",
    "FINAL_CANDIDATE_TYPE",
    "H3_H4_LINEAGE_TYPE",
    "INPUT_BINDING_TYPE",
    "MANIFEST_TYPE",
    "Phase3H1H4FinalCandidatePromotionError",
    "REGISTERED_STATUS",
    "STAGE_ID",
    "append_fresh_clean_replay",
    "build_registered",
    "derive_formal_artifacts",
    "discover_no_store",
    "inspect_readiness",
    "load_stage_spec",
    "public_zero_write_replay",
    "scientific_stage_spec_hash",
]
