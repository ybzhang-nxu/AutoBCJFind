"""Exact integrated-function Phase-3 H5 symmetry/routing hard gate.

This successor consumes *registered function streams*, never endpoint samples.
The finite ``D5 x P`` action is imported unchanged from the registered H5
routing-readiness stage.  For every one of its 160 routed seed records this
module compares canonical sparse functions over ``Q`` exactly, and for all
3,200 ordered transformation pairs it checks both the atom-map
representation and the transformed function.

The checked-in StageSpec is intentionally blocked: the four function stream
roots do not exist yet and persistent output is unauthorized.  Once those
roots are registered, production is protected by a 96-GiB/swap/process gate,
runs one spawn worker per family, and writes a create-once manifest-last
bundle.  A different process must reproduce the bundle before appending the
terminal clean root; the public replay is strictly zero-write.
"""

from __future__ import annotations

import ast
from collections import OrderedDict
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
from dataclasses import asdict, dataclass
from fractions import Fraction
from hashlib import sha256
import json
import multiprocessing as mp
import os
from pathlib import Path, PurePosixPath
import re
import sys
from typing import Any, Mapping, Sequence

import yaml

from .artifact_dag import (
    BUNDLE_MANIFEST_TYPE,
    ArtifactValidationError,
    BundleValidationError,
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    make_bundle_manifest,
    read_artifact,
    verify_artifact,
    verify_bundle_manifest,
)
from . import phase3_h5_symmetry_routing_hard_gate_successor as routing_readiness


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = (
    ROOT / "specs/phase3_h5_integrated_symmetry_routing_hard_gate_successor_5pt.yaml"
)
DEFAULT_OUTPUT_ROOT = (
    ROOT / "artifacts/phase3-h5-integrated-symmetry-routing-hard-gate-successor"
)

STAGE_ID = "5pt-phase3-h5-integrated-symmetry-routing-hard-gate-successor-v1"
BLOCKED_STATUS = (
    "BLOCKED_ON_REGISTERED_H1_H2_RATIONAL_FUNCTION_AND_"
    "H3_H4_FULL_FUNCTIONAL_STREAM_ROOTS"
)
INPUT_READY_STATUS = "PHASE3_H5_REGISTERED_FUNCTION_INPUTS_READY_FOR_NO_STORE_AUDIT"
BUILD_READY_STATUS = "PHASE3_H5_EXACT_ROUTING_BUILD_ROOTS_REGISTERED"
REGISTERED_STATUS = "PHASE3_H5_INTEGRATED_SYMMETRY_ROUTING_HARD_GATE_REGISTERED"

FAMILY_ORDER = ("H1", "H2", "H3", "H4")
SHEET_ORDER = ("positive", "parity_swap")
SEED_PROFILE_ORDER = tuple(
    f"{family}_{sheet}" for family in FAMILY_ORDER for sheet in SHEET_ORDER
)
TRANSFORMATION_ORDER = tuple(
    f"C{k}{reflection}P{parity}"
    for reflection in ("", "R")
    for k in range(5)
    for parity in range(2)
)
ROUTE_COMPARISON_COUNT = 160
FUNCTION_COMPOSITION_CHECK_COUNT = 3_200

FUNCTION_STREAM_TYPE = "Phase3H5ExactFunctionFamilyStream"
CONTRACT_TYPE = "Phase3H5IntegratedSymmetryRoutingContract"
INPUT_AUDIT_TYPE = "Phase3H5IntegratedFunctionInputAudit"
FAMILY_AUDIT_TYPE = "Phase3H5FamilyExactRoutingAudit"
READY_TYPE = "Phase3H5IntegratedSymmetryRoutingReady"
CLEAN_TYPE = "Phase3H5IntegratedSymmetryRoutingCleanReplay"
BUILD_MEMBER_COUNT = 7
BUILD_OBJECT_COUNT = 8  # seven members plus the root-last bundle manifest
TOTAL_REGISTERED_OBJECT_COUNT = 9

MIN_AVAILABLE_MEMORY_BYTES = 96 * 1024**3
MAX_SWAP_USED_BYTES = 1024**2
CONFLICT_PROCESS_TOKENS = (
    "build_phase3_h1_h2_current_formula_rational_function_theorem.py",
    "build_phase3_h1_h2_rational_function_formal_successor.py",
    "build_phase3_h3_h4_full_functional_522_source_mi_stream.py",
    "build_stage_s",
    "build_phase3_h3_h4_finite_candidate_assembly.py",
)
FORBIDDEN_MODULE_FRAGMENTS = ("_target", ".target", "benchmark")
FORBIDDEN_SUPERSEDED_PREFIXES = ("7e431c",)

_TRANSFORMATION_RE = re.compile(r"^(C[0-4]R?)P([01])$")
_RATIONAL_KEYS = {"numerator", "denominator"}


class Phase3H5IntegratedRoutingError(RuntimeError):
    """A source pin, exact-function contract, gate, or replay invariant failed."""


class _UniqueKeyLoader(yaml.SafeLoader):
    """Safe YAML loader which rejects duplicate keys recursively."""


def _construct_unique_mapping(
    loader: _UniqueKeyLoader, node: yaml.MappingNode, deep: bool = False
) -> dict[Any, Any]:
    loader.flatten_mapping(node)
    output: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        try:
            duplicate = key in output
        except TypeError as exc:
            raise Phase3H5IntegratedRoutingError("unhashable YAML mapping key") from exc
        if duplicate:
            raise Phase3H5IntegratedRoutingError(
                f"duplicate StageSpec YAML key rejected recursively: {key!r}"
            )
        output[key] = loader.construct_object(value_node, deep=deep)
    return output


_UniqueKeyLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_unique_mapping
)


@dataclass(frozen=True, slots=True)
class FamilyAuditResult:
    family_id: str
    stream_sha256: str
    atom_namespace: str
    atom_count: int
    function_count: int
    route_map_count: int
    route_comparison_count: int
    function_composition_check_count: int
    route_comparison_records: tuple[dict[str, Any], ...]
    composition_records: tuple[dict[str, Any], ...]
    route_comparison_ledger_sha256: str
    composition_ledger_sha256: str
    all_exact_residuals_zero: bool
    point_values_used_as_proof: bool
    structural_roots_used_as_function_equality: bool


@dataclass(frozen=True, slots=True)
class ProductionAuditResult:
    family_audits: tuple[FamilyAuditResult, ...]
    route_comparison_count: int
    function_composition_check_count: int
    registered_function_stream_count: int
    pairwise_disjoint_atom_namespaces: bool
    frozen_inputs_unchanged: bool
    external_target_or_benchmark_read: bool
    superseded_root_consumed: bool
    exact_function_hard_gate_passed: bool


@dataclass(frozen=True, slots=True)
class ReplayResult:
    status: str
    manifest_sha256: str
    clean_replay_sha256: str | None
    file_count: int
    write_count: int
    route_comparison_count: int
    function_composition_check_count: int
    H5_final_hard_gate_complete: bool


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise Phase3H5IntegratedRoutingError(f"{label} must be a string-keyed mapping")
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise Phase3H5IntegratedRoutingError(f"{label} must be a sequence")
    return value


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise Phase3H5IntegratedRoutingError(
            f"{label} schema mismatch: missing={missing}, extra={extra}"
        )


def _is_hash(value: Any) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and value == value.lower()
        and all(character in "0123456789abcdef" for character in value)
    )


def _require_hash(value: Any, label: str) -> str:
    if not _is_hash(value):
        raise Phase3H5IntegratedRoutingError(f"{label} is not a lowercase SHA-256")
    return str(value)


def _raw_sha256(path: Path) -> str:
    digest = sha256()
    try:
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1 << 20), b""):
                digest.update(block)
    except OSError as exc:
        raise Phase3H5IntegratedRoutingError(f"cannot read pinned path {path}: {exc}") from exc
    return digest.hexdigest()


def _workspace_path(value: Any, label: str, *, must_exist: bool = True) -> Path:
    if not isinstance(value, str) or not value or "\\" in value:
        raise Phase3H5IntegratedRoutingError(f"{label} must be a POSIX relative path")
    pure = PurePosixPath(value)
    if pure.is_absolute() or ".." in pure.parts or pure.as_posix() != value:
        raise Phase3H5IntegratedRoutingError(f"{label} is unsafe or non-canonical")
    path = ROOT / pure
    try:
        resolved = path.resolve(strict=must_exist)
    except OSError as exc:
        raise Phase3H5IntegratedRoutingError(f"{label} does not exist: {path}") from exc
    if not resolved.is_relative_to(ROOT.resolve()):
        raise Phase3H5IntegratedRoutingError(f"{label} escapes the workspace")
    return path


def _load_unique_yaml(path: Path, label: str) -> Mapping[str, Any]:
    try:
        value = yaml.load(path.read_text(encoding="utf-8"), Loader=_UniqueKeyLoader)
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise Phase3H5IntegratedRoutingError(f"cannot read {label} {path}: {exc}") from exc
    return _mapping(value, label)


def _scientific_spec_view(spec: Mapping[str, Any]) -> dict[str, Any]:
    """Remove only registration-state fields from the scientific StageSpec hash."""

    view = deepcopy(dict(spec))
    view["status"] = "REGISTRATION_STATE_NORMALIZED"
    registry = view["formal_promotion_registry"]
    registry["registration_state"] = "REGISTRATION_STATE_NORMALIZED"
    registry["formal_build_authorized"] = False
    registry["fresh_replay_authorized"] = False
    registry["public_zero_write_replay_authorized"] = False
    for key in (
        "contract_sha256",
        "input_audit_sha256",
        "H1_audit_sha256",
        "H2_audit_sha256",
        "H3_audit_sha256",
        "H4_audit_sha256",
        "ready_sha256",
        "manifest_sha256",
        "clean_replay_sha256",
    ):
        registry[key] = "REGISTRATION_NORMALIZED"
    claim = view["claim_boundary"]
    claim["status"] = "REGISTRATION_STATE_NORMALIZED"
    claim["exact_route_comparison_executed"] = False
    claim["exact_function_composition_executed"] = False
    claim["H5_final_hard_gate_complete"] = False
    claim["registered_formal_hard_gate"] = False
    claim["persistent_artifact_count"] = 0
    return view


def scientific_stage_spec_hash(spec: Mapping[str, Any]) -> str:
    return canonical_json_hash(_scientific_spec_view(spec))


def _validate_source_pins(pins: Mapping[str, Any]) -> None:
    _exact_keys(
        pins,
        {
            "module_path",
            "module_sha256",
            "script_path",
            "script_sha256",
            "test_path",
            "test_sha256",
            "documentation_path",
            "documentation_sha256",
            "artifact_dag_path",
            "artifact_dag_sha256",
        },
        "source_pins",
    )
    for stem in ("module", "script", "test", "documentation", "artifact_dag"):
        path = _workspace_path(pins[f"{stem}_path"], f"source_pins.{stem}_path")
        expected = _require_hash(pins[f"{stem}_sha256"], f"source_pins.{stem}_sha256")
        if _raw_sha256(path) != expected:
            raise Phase3H5IntegratedRoutingError(f"stale raw source pin for {stem}")


def _validate_pinned_artifact(record: Mapping[str, Any], label: str) -> None:
    _exact_keys(
        record,
        {"path", "raw_sha256", "artifact_type", "content_sha256"},
        label,
    )
    path = _workspace_path(record["path"], f"{label}.path")
    expected_raw = _require_hash(record["raw_sha256"], f"{label}.raw_sha256")
    if _raw_sha256(path) != expected_raw:
        raise Phase3H5IntegratedRoutingError(f"stale raw source pin for {label}")
    expected_content = _require_hash(
        record["content_sha256"], f"{label}.content_sha256"
    )
    try:
        artifact = read_artifact(path, expected_content_hash=expected_content)
    except ArtifactValidationError as exc:
        raise Phase3H5IntegratedRoutingError(f"{label} artifact binding failed: {exc}") from exc
    if artifact["artifact_type"] != record["artifact_type"]:
        raise Phase3H5IntegratedRoutingError(f"{label} artifact type changed")


def _validate_frozen_algebra(frozen: Mapping[str, Any]) -> None:
    _exact_keys(
        frozen,
        {
            "readiness_module",
            "readiness_spec",
            "route_contract_sha256",
            "structural_H5_certificate",
            "graph_color_assembly",
            "promoted_Kira_522_table",
            "raw_route_record_count",
            "exact_function_composition_check_count",
            "superseded_root_prefixes_forbidden",
        },
        "frozen_algebra",
    )
    for name in ("readiness_module", "readiness_spec"):
        record = _mapping(frozen[name], f"frozen_algebra.{name}")
        _exact_keys(record, {"path", "raw_sha256"}, f"frozen_algebra.{name}")
        path = _workspace_path(record["path"], f"frozen_algebra.{name}.path")
        if _raw_sha256(path) != _require_hash(
            record["raw_sha256"], f"frozen_algebra.{name}.raw_sha256"
        ):
            raise Phase3H5IntegratedRoutingError(f"stale frozen {name} pin")
    for name in (
        "structural_H5_certificate",
        "graph_color_assembly",
        "promoted_Kira_522_table",
    ):
        _validate_pinned_artifact(
            _mapping(frozen[name], f"frozen_algebra.{name}"),
            f"frozen_algebra.{name}",
        )

    route_contract = routing_readiness.build_routing_contract()
    expected_route_hash = _require_hash(
        frozen["route_contract_sha256"], "frozen_algebra.route_contract_sha256"
    )
    if canonical_json_hash(route_contract) != expected_route_hash:
        raise Phase3H5IntegratedRoutingError("the frozen readiness route contract changed")
    if (
        frozen["raw_route_record_count"] != ROUTE_COMPARISON_COUNT
        or frozen["exact_function_composition_check_count"]
        != FUNCTION_COMPOSITION_CHECK_COUNT
    ):
        raise Phase3H5IntegratedRoutingError("frozen H5 routing counts changed")
    prefixes = _sequence(
        frozen["superseded_root_prefixes_forbidden"],
        "frozen_algebra.superseded_root_prefixes_forbidden",
    )
    if list(prefixes) != ["7e431c"]:
        raise Phase3H5IntegratedRoutingError("superseded-root denylist changed")


def _pending_input_record(record: Mapping[str, Any]) -> bool:
    family = record["family_id"]
    expected = {
        "producer_stage_spec_raw_sha256": "PENDING_REGISTERED_STAGE_SPEC",
        "producer_root_sha256": f"PENDING_{family}_REGISTERED_"
        + ("RATIONAL_FUNCTION_STREAM_ROOT" if family in {"H1", "H2"} else "FULL_FUNCTIONAL_STREAM_ROOT"),
        "function_artifact_path": f"PENDING_{family}_REGISTERED_"
        + ("RATIONAL_FUNCTION_STREAM_ARTIFACT" if family in {"H1", "H2"} else "FULL_FUNCTIONAL_STREAM_ARTIFACT"),
        "function_artifact_sha256": f"PENDING_{family}_REGISTERED_"
        + ("RATIONAL_FUNCTION_STREAM_ROOT" if family in {"H1", "H2"} else "FULL_FUNCTIONAL_STREAM_ROOT"),
    }
    return all(record[key] == value for key, value in expected.items())


def _forbidden_superseded(value: str, prefixes: Sequence[str]) -> bool:
    lowered = value.lower()
    return "superseded" in lowered or any(
        len(value) == 64 and value.startswith(prefix) for prefix in prefixes
    )


def _payload_mentions_forbidden_source(value: Any) -> bool:
    """Reject hidden target/benchmark or superseded provenance in stream data."""

    if isinstance(value, str):
        lowered = value.lower()
        return (
            "superseded" in lowered
            or "benchmark" in lowered
            or "_target" in lowered
            or any(
                len(value) == 64 and value.startswith(prefix)
                for prefix in FORBIDDEN_SUPERSEDED_PREFIXES
            )
        )
    if isinstance(value, list):
        return any(_payload_mentions_forbidden_source(item) for item in value)
    if isinstance(value, dict):
        return any(
            key != "superseded_root_consumed" and _payload_mentions_forbidden_source(item)
            for key, item in value.items()
        )
    return False


def _lookup_dotted(root: Mapping[str, Any], dotted_key: str) -> Any:
    value: Any = root
    for component in dotted_key.split("."):
        if not isinstance(value, Mapping) or component not in value:
            raise Phase3H5IntegratedRoutingError(
                f"producer root key is absent: {dotted_key}"
            )
        value = value[component]
    return value


def _validate_function_inputs(
    records: Sequence[Any], *, prefixes: Sequence[str]
) -> None:
    if len(records) != 4:
        raise Phase3H5IntegratedRoutingError("function stream registry must contain four families")
    expected_keys = {
        "family_id",
        "stream_kind",
        "ready",
        "producer_stage_spec_path",
        "producer_stage_spec_raw_sha256",
        "required_producer_status",
        "producer_root_key",
        "producer_root_sha256",
        "function_artifact_path",
        "function_artifact_sha256",
        "function_artifact_type",
        "missing_root_id",
    }
    families: list[str] = []
    paths: set[str] = set()
    roots: set[str] = set()
    for raw in records:
        record = _mapping(raw, "function stream input")
        _exact_keys(record, expected_keys, "function stream input")
        family = record["family_id"]
        families.append(family)
        expected_kind = "rational_function" if family in {"H1", "H2"} else "full_functional_MI"
        if record["stream_kind"] != expected_kind:
            raise Phase3H5IntegratedRoutingError(f"{family} stream kind changed")
        if record["function_artifact_type"] != FUNCTION_STREAM_TYPE:
            raise Phase3H5IntegratedRoutingError(f"{family} function artifact type changed")
        if not isinstance(record["missing_root_id"], str) or not record["missing_root_id"].endswith("_PENDING"):
            raise Phase3H5IntegratedRoutingError(f"{family} missing-root identifier changed")
        _workspace_path(
            record["producer_stage_spec_path"],
            f"{family}.producer_stage_spec_path",
        )
        if record["ready"] is False:
            if not _pending_input_record(record):
                raise Phase3H5IntegratedRoutingError(
                    f"{family} pending stream placeholders are inconsistent"
                )
            continue
        if record["ready"] is not True:
            raise Phase3H5IntegratedRoutingError(f"{family}.ready must be a boolean")

        producer_path = _workspace_path(
            record["producer_stage_spec_path"],
            f"{family}.producer_stage_spec_path",
        )
        producer_raw = _require_hash(
            record["producer_stage_spec_raw_sha256"],
            f"{family}.producer_stage_spec_raw_sha256",
        )
        if _raw_sha256(producer_path) != producer_raw:
            raise Phase3H5IntegratedRoutingError(f"{family} producer StageSpec pin is stale")
        producer = _load_unique_yaml(producer_path, f"{family} producer StageSpec")
        if producer.get("status") != record["required_producer_status"]:
            raise Phase3H5IntegratedRoutingError(f"{family} producer is not REGISTERED")
        root_hash = _require_hash(record["producer_root_sha256"], f"{family} producer root")
        if _lookup_dotted(producer, record["producer_root_key"]) != root_hash:
            raise Phase3H5IntegratedRoutingError(f"{family} producer root-key binding changed")
        artifact_hash = _require_hash(
            record["function_artifact_sha256"], f"{family} function artifact hash"
        )
        if artifact_hash != root_hash:
            raise Phase3H5IntegratedRoutingError(
                f"{family} function artifact must be the registered producer root"
            )
        artifact_path_value = record["function_artifact_path"]
        artifact_path = _workspace_path(
            artifact_path_value, f"{family}.function_artifact_path"
        )
        if _forbidden_superseded(str(artifact_path_value), prefixes) or _forbidden_superseded(
            artifact_hash, prefixes
        ):
            raise Phase3H5IntegratedRoutingError(f"{family} superseded root/path is forbidden")
        try:
            envelope = read_artifact(artifact_path, expected_content_hash=artifact_hash)
        except ArtifactValidationError as exc:
            raise Phase3H5IntegratedRoutingError(
                f"{family} function artifact binding failed: {exc}"
            ) from exc
        if envelope["artifact_type"] != FUNCTION_STREAM_TYPE:
            raise Phase3H5IntegratedRoutingError(f"{family} function artifact type changed")
        if artifact_path_value in paths or artifact_hash in roots:
            raise Phase3H5IntegratedRoutingError("family stream roots and paths must be distinct")
        paths.add(str(artifact_path_value))
        roots.add(artifact_hash)
    if families != list(FAMILY_ORDER):
        raise Phase3H5IntegratedRoutingError("function stream family order changed")


def _expected_claim_for_state(state: str) -> dict[str, Any]:
    if state in {"DRAFT_INPUT_ROOTS_PENDING", "INPUTS_REGISTERED_DISCOVERY_READY"}:
        compared = composed = complete = registered = False
        persistent_count = 0
    elif state == "BUILD_ROOTS_REGISTERED":
        compared = composed = True
        complete = registered = False
        persistent_count = BUILD_OBJECT_COUNT
    elif state == "FULLY_REGISTERED":
        compared = composed = complete = registered = True
        persistent_count = TOTAL_REGISTERED_OBJECT_COUNT
    else:
        raise Phase3H5IntegratedRoutingError("unknown formal promotion state")
    status = {
        "DRAFT_INPUT_ROOTS_PENDING": BLOCKED_STATUS,
        "INPUTS_REGISTERED_DISCOVERY_READY": INPUT_READY_STATUS,
        "BUILD_ROOTS_REGISTERED": BUILD_READY_STATUS,
        "FULLY_REGISTERED": REGISTERED_STATUS,
    }[state]
    return {
        "status": status,
        "readiness_contract_reused_without_expansion": True,
        "registered_function_stream_count": 0 if state == "DRAFT_INPUT_ROOTS_PENDING" else 4,
        "exact_route_comparison_executed": compared,
        "exact_function_composition_executed": composed,
        "point_values_used_as_function_proof": False,
        "structural_roots_used_as_function_equality": False,
        "external_target_or_benchmark_read": False,
        "superseded_root_consumed": False,
        "H5_final_hard_gate_complete": complete,
        "registered_formal_hard_gate": registered,
        "scientific_full_numerator_certificate": False,
        "persistent_artifact_count": persistent_count,
    }


def _validate_formal_registry(registry: Mapping[str, Any]) -> str:
    root_keys = (
        "contract_sha256",
        "input_audit_sha256",
        "H1_audit_sha256",
        "H2_audit_sha256",
        "H3_audit_sha256",
        "H4_audit_sha256",
        "ready_sha256",
        "manifest_sha256",
    )
    _exact_keys(
        registry,
        {
            "registration_state",
            "formal_build_authorized",
            "fresh_replay_authorized",
            "public_zero_write_replay_authorized",
            *root_keys,
            "clean_replay_sha256",
        },
        "formal_promotion_registry",
    )
    state = registry["registration_state"]
    if state == "DRAFT_INPUT_ROOTS_PENDING":
        expected = "PENDING_REGISTERED_INPUT_ROOTS"
        if any(registry[key] != expected for key in root_keys) or registry[
            "clean_replay_sha256"
        ] != "PENDING_FRESH_REPLAY":
            raise Phase3H5IntegratedRoutingError("draft formal root placeholders changed")
        expected_flags = (False, False, False)
    elif state == "INPUTS_REGISTERED_DISCOVERY_READY":
        if any(registry[key] != "PENDING_NO_STORE_DISCOVERY" for key in root_keys) or registry[
            "clean_replay_sha256"
        ] != "PENDING_FRESH_REPLAY":
            raise Phase3H5IntegratedRoutingError("discovery formal root placeholders changed")
        expected_flags = (False, False, False)
    elif state == "BUILD_ROOTS_REGISTERED":
        for key in root_keys:
            _require_hash(registry[key], f"formal_promotion_registry.{key}")
        if registry["clean_replay_sha256"] != "PENDING_FRESH_REPLAY":
            raise Phase3H5IntegratedRoutingError("build state clean root must remain pending")
        expected_flags = (True, False, False)
    elif state == "FULLY_REGISTERED":
        for key in (*root_keys, "clean_replay_sha256"):
            _require_hash(registry[key], f"formal_promotion_registry.{key}")
        expected_flags = (True, True, True)
    else:
        raise Phase3H5IntegratedRoutingError("unknown formal promotion state")
    actual_flags = (
        registry["formal_build_authorized"],
        registry["fresh_replay_authorized"],
        registry["public_zero_write_replay_authorized"],
    )
    if actual_flags != expected_flags:
        raise Phase3H5IntegratedRoutingError("formal promotion authorization is inconsistent")
    return str(state)


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    root = _mapping(spec, "Phase3 H5 integrated routing StageSpec")
    _exact_keys(
        root,
        {
            "schema_version",
            "stage_id",
            "status",
            "scope",
            "source_pins",
            "frozen_algebra",
            "function_stream_inputs",
            "exact_function_contract",
            "execution_gate",
            "formal_artifact_contract",
            "formal_promotion_registry",
            "claim_boundary",
        },
        "Phase3 H5 integrated routing StageSpec",
    )
    if (
        root["schema_version"] != 1
        or root["stage_id"] != STAGE_ID
        or root["scope"] != "target_unread_exact_integrated_function_D5xP_routing_hard_gate"
    ):
        raise Phase3H5IntegratedRoutingError("StageSpec identity or scope changed")
    _validate_source_pins(_mapping(root["source_pins"], "source_pins"))
    frozen = _mapping(root["frozen_algebra"], "frozen_algebra")
    _validate_frozen_algebra(frozen)
    prefixes = list(frozen["superseded_root_prefixes_forbidden"])
    inputs = _sequence(root["function_stream_inputs"], "function_stream_inputs")
    _validate_function_inputs(inputs, prefixes=prefixes)

    contract = _mapping(root["exact_function_contract"], "exact_function_contract")
    if dict(contract) != {
        "family_order": list(FAMILY_ORDER),
        "seed_profile_order": list(SEED_PROFILE_ORDER),
        "transformation_order": list(TRANSFORMATION_ORDER),
        "coefficient_domain": "Q",
        "function_representation": "canonical_sparse_Q_linear_combination_of_namespace_qualified_exact_atoms",
        "route_map_representation": "exact_bijective_atom_map_with_nonzero_Q_multiplier",
        "route_comparison_count": ROUTE_COMPARISON_COUNT,
        "function_composition_check_count": FUNCTION_COMPOSITION_CHECK_COUNT,
        "point_values_forbidden_as_proof": True,
        "structural_roots_forbidden_as_function_equality_substitute": True,
        "family_namespaces_pairwise_disjoint": True,
        "exact_zero_residual_required": True,
    }:
        raise Phase3H5IntegratedRoutingError("exact function contract changed")

    execution = _mapping(root["execution_gate"], "execution_gate")
    _exact_keys(
        execution,
        {
            "start_method",
            "family_lane_order",
            "family_lane_count",
            "child_thread_count",
            "minimum_MemAvailable_bytes",
            "maximum_SwapUsed_bytes",
            "estimated_family_peak_GiB",
            "estimated_total_peak_GiB",
            "family_local_function_cache_read_only",
            "shared_Kira_cache_read_only",
            "shared_route_map_cache_read_only",
            "conflicting_process_tokens",
        },
        "execution_gate",
    )
    if (
        execution["start_method"] != "spawn"
        or execution["family_lane_order"] != list(FAMILY_ORDER)
        or execution["family_lane_count"] != 4
        or execution["child_thread_count"] != 1
        or execution["minimum_MemAvailable_bytes"] != MIN_AVAILABLE_MEMORY_BYTES
        or execution["maximum_SwapUsed_bytes"] != MAX_SWAP_USED_BYTES
        or execution["estimated_total_peak_GiB"] != 74
        or any(
            execution[key] is not True
            for key in (
                "family_local_function_cache_read_only",
                "shared_Kira_cache_read_only",
                "shared_route_map_cache_read_only",
            )
        )
        or execution["conflicting_process_tokens"] != list(CONFLICT_PROCESS_TOKENS)
    ):
        raise Phase3H5IntegratedRoutingError("execution/resource gate changed")
    if dict(_mapping(execution["estimated_family_peak_GiB"], "family estimates")) != {
        "H1": 14,
        "H2": 18,
        "H3": 20,
        "H4": 22,
    }:
        raise Phase3H5IntegratedRoutingError("family resource estimate changed")

    formal = _mapping(root["formal_artifact_contract"], "formal_artifact_contract")
    if dict(formal) != {
        "artifact_root": "artifacts/phase3-h5-integrated-symmetry-routing-hard-gate-successor",
        "ordered_artifact_types": [
            CONTRACT_TYPE,
            INPUT_AUDIT_TYPE,
            f"4x{FAMILY_AUDIT_TYPE}",
            READY_TYPE,
            BUNDLE_MANIFEST_TYPE,
            CLEAN_TYPE,
        ],
        "build_object_count": BUILD_OBJECT_COUNT,
        "content_addressed_create_once": True,
        "build_manifest_root_last": True,
        "fresh_replay_separate_process_clean_root_last": True,
        "registered_public_replay_zero_write": True,
        "recursive_inventory_exact": True,
    }:
        raise Phase3H5IntegratedRoutingError("formal artifact contract changed")

    state = _validate_formal_registry(
        _mapping(root["formal_promotion_registry"], "formal_promotion_registry")
    )
    ready_count = sum(record["ready"] is True for record in inputs)
    if (state == "DRAFT_INPUT_ROOTS_PENDING" and ready_count != 0) or (
        state != "DRAFT_INPUT_ROOTS_PENDING" and ready_count != 4
    ):
        raise Phase3H5IntegratedRoutingError("function input readiness disagrees with formal state")
    expected_claim = _expected_claim_for_state(state)
    if dict(_mapping(root["claim_boundary"], "claim_boundary")) != expected_claim:
        raise Phase3H5IntegratedRoutingError("claim boundary is inconsistent with formal state")
    if root["status"] != expected_claim["status"]:
        raise Phase3H5IntegratedRoutingError("StageSpec status disagrees with formal state")


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    spec = dict(_load_unique_yaml(Path(path), "Phase3 H5 integrated routing StageSpec"))
    validate_stage_spec(spec)
    return spec


def _parse_fraction(value: Any, label: str) -> Fraction:
    record = _mapping(value, label)
    _exact_keys(record, _RATIONAL_KEYS, label)
    numerator = record["numerator"]
    denominator = record["denominator"]
    if type(numerator) is not int or type(denominator) is not int or denominator <= 0:
        raise Phase3H5IntegratedRoutingError(
            f"{label} must have integer numerator and positive denominator"
        )
    fraction = Fraction(numerator, denominator)
    if fraction.numerator != numerator or fraction.denominator != denominator:
        raise Phase3H5IntegratedRoutingError(f"{label} is not canonically reduced")
    return fraction


def _fraction_payload(value: Fraction) -> dict[str, int]:
    return {"numerator": value.numerator, "denominator": value.denominator}


def _reject_nonexact_json(value: Any, label: str) -> None:
    """Allow strict JSON but reject floats and proof-bypassing semantic keys."""

    forbidden_key_fragments = (
        "point_value",
        "numeric_value",
        "benchmark",
        "target_value",
        "structural_root_as_function",
    )
    if value is None or isinstance(value, (str, bool)) or type(value) is int:
        return
    if isinstance(value, float):
        raise Phase3H5IntegratedRoutingError(f"{label} contains an inexact float")
    if isinstance(value, list):
        for index, item in enumerate(value):
            _reject_nonexact_json(item, f"{label}[{index}]")
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise Phase3H5IntegratedRoutingError(f"{label} has a non-string key")
            lowered = key.lower()
            if any(fragment in lowered for fragment in forbidden_key_fragments):
                raise Phase3H5IntegratedRoutingError(
                    f"{label} contains forbidden proof-substitution key {key!r}"
                )
            _reject_nonexact_json(item, f"{label}.{key}")
        return
    raise Phase3H5IntegratedRoutingError(
        f"{label} contains unsupported exact payload type {type(value).__name__}"
    )


def _parse_function_terms(
    terms: Any, *, atom_set: set[str], label: str
) -> OrderedDict[str, Fraction]:
    records = _sequence(terms, label)
    output: OrderedDict[str, Fraction] = OrderedDict()
    previous: str | None = None
    for index, raw in enumerate(records):
        record = _mapping(raw, f"{label}[{index}]")
        _exact_keys(record, {"atom_id", "coefficient"}, f"{label}[{index}]")
        atom = record["atom_id"]
        if not isinstance(atom, str) or atom not in atom_set:
            raise Phase3H5IntegratedRoutingError(f"{label}[{index}] has an unknown atom")
        if previous is not None and atom <= previous:
            raise Phase3H5IntegratedRoutingError(f"{label} is not strictly atom-sorted")
        coefficient = _parse_fraction(record["coefficient"], f"{label}[{index}].coefficient")
        if coefficient == 0:
            raise Phase3H5IntegratedRoutingError(f"{label} contains an explicit zero term")
        output[atom] = coefficient
        previous = atom
    if not output:
        raise Phase3H5IntegratedRoutingError(f"{label} must be a nonzero exact function")
    return output


def _serialise_function(function: Mapping[str, Fraction]) -> list[dict[str, Any]]:
    return [
        {"atom_id": atom, "coefficient": _fraction_payload(function[atom])}
        for atom in sorted(function)
        if function[atom]
    ]


def _apply_atom_map(
    function: Mapping[str, Fraction], atom_map: Mapping[str, tuple[str, Fraction]]
) -> OrderedDict[str, Fraction]:
    result: dict[str, Fraction] = {}
    for source, coefficient in function.items():
        target, multiplier = atom_map[source]
        result[target] = result.get(target, Fraction(0)) + coefficient * multiplier
    return OrderedDict((atom, result[atom]) for atom in sorted(result) if result[atom])


def _residual(
    left: Mapping[str, Fraction], right: Mapping[str, Fraction]
) -> OrderedDict[str, Fraction]:
    atoms = sorted(set(left) | set(right))
    return OrderedDict(
        (atom, left.get(atom, Fraction(0)) - right.get(atom, Fraction(0)))
        for atom in atoms
        if left.get(atom, Fraction(0)) != right.get(atom, Fraction(0))
    )


def _transformation_product(
    first: str, second: str, multiplication: Mapping[tuple[str, str], str]
) -> str:
    first_match = _TRANSFORMATION_RE.fullmatch(first)
    second_match = _TRANSFORMATION_RE.fullmatch(second)
    if first_match is None or second_match is None:
        raise Phase3H5IntegratedRoutingError("malformed D5 x P transformation identifier")
    d5 = multiplication[(first_match.group(1), second_match.group(1))]
    parity = int(first_match.group(2)) ^ int(second_match.group(2))
    return f"{d5}P{parity}"


def _route_contract_indexes(route_contract: Mapping[str, Any]) -> tuple[
    dict[tuple[str, str], Mapping[str, Any]], dict[tuple[str, str], str]
]:
    if canonical_json_hash(route_contract) == "":  # pragma: no cover - hash cannot be empty
        raise Phase3H5IntegratedRoutingError("unreachable empty route contract hash")
    records = _sequence(route_contract.get("route_records"), "route contract records")
    lookup: dict[tuple[str, str], Mapping[str, Any]] = {}
    for raw in records:
        record = _mapping(raw, "route contract record")
        key = (str(record.get("seed_profile_id")), str(record.get("transformation_id")))
        if key in lookup:
            raise Phase3H5IntegratedRoutingError("duplicate frozen route record")
        lookup[key] = record
    if len(lookup) != ROUTE_COMPARISON_COUNT:
        raise Phase3H5IntegratedRoutingError("frozen route record count changed")
    multiplication: dict[tuple[str, str], str] = {}
    for raw in _sequence(
        route_contract.get("D5_multiplication_table"), "D5 multiplication table"
    ):
        row = _mapping(raw, "D5 multiplication row")
        key = (str(row.get("first")), str(row.get("second")))
        multiplication[key] = str(row.get("product"))
    if len(multiplication) != 100:
        raise Phase3H5IntegratedRoutingError("frozen D5 multiplication table changed")
    return lookup, multiplication


def audit_family_stream(
    envelope: Mapping[str, Any],
    *,
    family_id: str,
    stream_kind: str,
    required_producer_status: str,
    route_contract: Mapping[str, Any],
    frozen_algebra_roots: Mapping[str, str],
) -> FamilyAuditResult:
    """Validate and exactly audit one registered family stream in memory."""

    try:
        stream_hash = verify_artifact(envelope)
    except ArtifactValidationError as exc:
        raise Phase3H5IntegratedRoutingError(
            f"{family_id} function stream envelope failed validation: {exc}"
        ) from exc
    if envelope["artifact_type"] != FUNCTION_STREAM_TYPE:
        raise Phase3H5IntegratedRoutingError(f"{family_id} function stream type changed")
    payload = _mapping(envelope["payload"], f"{family_id} function stream payload")
    if any(
        upstream.startswith(prefix)
        for upstream in envelope["upstream_hashes"]
        for prefix in FORBIDDEN_SUPERSEDED_PREFIXES
    ) or _payload_mentions_forbidden_source(payload):
        raise Phase3H5IntegratedRoutingError(
            f"{family_id} function stream contains target/benchmark or superseded provenance"
        )
    expected_payload_keys = {
        "schema_version",
        "family_id",
        "stream_kind",
        "producer_stage_id",
        "producer_status",
        "coefficient_domain",
        "atom_namespace",
        "atoms",
        "seed_profile_order",
        "transformation_order",
        "route_contract_sha256",
        "frozen_algebra_roots",
        "route_maps",
        "functions",
        "canonical_function_payload_sha256",
        "registered_function_stream",
        "point_values_used_as_proof",
        "structural_roots_used_as_function_equality",
        "external_target_or_benchmark_read",
        "superseded_root_consumed",
        "family_local_cache_read_only",
        "shared_Kira_cache_read_only",
        "shared_route_map_cache_read_only",
    }
    _exact_keys(payload, expected_payload_keys, f"{family_id} function stream payload")
    if (
        payload["schema_version"] != 1
        or payload["family_id"] != family_id
        or payload["stream_kind"] != stream_kind
        or payload["producer_status"] != required_producer_status
        or payload["coefficient_domain"] != "Q"
        or payload["registered_function_stream"] is not True
    ):
        raise Phase3H5IntegratedRoutingError(f"{family_id} function stream identity changed")
    if not isinstance(payload["producer_stage_id"], str) or not payload["producer_stage_id"]:
        raise Phase3H5IntegratedRoutingError(f"{family_id} producer stage id is empty")
    for forbidden_flag in (
        "point_values_used_as_proof",
        "structural_roots_used_as_function_equality",
        "external_target_or_benchmark_read",
        "superseded_root_consumed",
    ):
        if payload[forbidden_flag] is not False:
            raise Phase3H5IntegratedRoutingError(
                f"{family_id} forbidden proof/read flag is set: {forbidden_flag}"
            )
    for read_only_flag in (
        "family_local_cache_read_only",
        "shared_Kira_cache_read_only",
        "shared_route_map_cache_read_only",
    ):
        if payload[read_only_flag] is not True:
            raise Phase3H5IntegratedRoutingError(
                f"{family_id} cache is not certified read-only: {read_only_flag}"
            )

    expected_route_hash = canonical_json_hash(route_contract)
    if payload["route_contract_sha256"] != expected_route_hash:
        raise Phase3H5IntegratedRoutingError(f"{family_id} route-contract binding changed")
    roots = _mapping(payload["frozen_algebra_roots"], f"{family_id} frozen roots")
    if dict(roots) != dict(frozen_algebra_roots):
        raise Phase3H5IntegratedRoutingError(f"{family_id} frozen algebra roots changed")

    namespace = payload["atom_namespace"]
    if not isinstance(namespace, str) or namespace != family_id:
        raise Phase3H5IntegratedRoutingError(f"{family_id} atom namespace changed")
    atom_records = _sequence(payload["atoms"], f"{family_id}.atoms")
    atom_order: list[str] = []
    for index, raw in enumerate(atom_records):
        atom = _mapping(raw, f"{family_id}.atoms[{index}]")
        _exact_keys(
            atom,
            {"atom_id", "atom_kind", "canonical_payload", "canonical_payload_sha256"},
            f"{family_id}.atoms[{index}]",
        )
        atom_id = atom["atom_id"]
        if not isinstance(atom_id, str) or not atom_id.startswith(f"{namespace}::"):
            raise Phase3H5IntegratedRoutingError(f"{family_id} atom escaped its namespace")
        if atom_order and atom_id <= atom_order[-1]:
            raise Phase3H5IntegratedRoutingError(f"{family_id} atoms are not strictly sorted")
        if not isinstance(atom["atom_kind"], str) or not atom["atom_kind"]:
            raise Phase3H5IntegratedRoutingError(f"{family_id} atom kind is empty")
        _reject_nonexact_json(atom["canonical_payload"], f"{family_id}.{atom_id}")
        payload_hash = canonical_json_hash(atom["canonical_payload"])
        if atom["canonical_payload_sha256"] != payload_hash:
            raise Phase3H5IntegratedRoutingError(f"{family_id} atom payload hash changed")
        expected_atom_id = f"{namespace}::{payload_hash}"
        if atom_id != expected_atom_id:
            raise Phase3H5IntegratedRoutingError(
                f"{family_id} atom id is not its namespace-qualified canonical hash"
            )
        atom_order.append(atom_id)
    if not atom_order:
        raise Phase3H5IntegratedRoutingError(f"{family_id} exact atom basis is empty")
    atom_set = set(atom_order)

    expected_profiles = [f"{family_id}_{sheet}" for sheet in SHEET_ORDER]
    if payload["seed_profile_order"] != expected_profiles:
        raise Phase3H5IntegratedRoutingError(f"{family_id} seed profile order changed")
    if payload["transformation_order"] != list(TRANSFORMATION_ORDER):
        raise Phase3H5IntegratedRoutingError(f"{family_id} transformation order changed")

    route_maps_raw = _sequence(payload["route_maps"], f"{family_id}.route_maps")
    if len(route_maps_raw) != len(TRANSFORMATION_ORDER):
        raise Phase3H5IntegratedRoutingError(f"{family_id} route map count changed")
    route_maps: OrderedDict[str, OrderedDict[str, tuple[str, Fraction]]] = OrderedDict()
    for expected_id, raw in zip(TRANSFORMATION_ORDER, route_maps_raw, strict=True):
        record = _mapping(raw, f"{family_id}.route_map.{expected_id}")
        _exact_keys(
            record,
            {"transformation_id", "entries", "entries_sha256"},
            f"{family_id}.route_map.{expected_id}",
        )
        if record["transformation_id"] != expected_id:
            raise Phase3H5IntegratedRoutingError(f"{family_id} route-map order changed")
        entries = _sequence(record["entries"], f"{family_id}.{expected_id}.entries")
        if len(entries) != len(atom_order):
            raise Phase3H5IntegratedRoutingError(f"{family_id}.{expected_id} is not total")
        if record["entries_sha256"] != canonical_json_hash(entries):
            raise Phase3H5IntegratedRoutingError(f"{family_id}.{expected_id} entry hash changed")
        atom_map: OrderedDict[str, tuple[str, Fraction]] = OrderedDict()
        targets: list[str] = []
        for source_atom, raw_entry in zip(atom_order, entries, strict=True):
            entry = _mapping(raw_entry, f"{family_id}.{expected_id}.{source_atom}")
            _exact_keys(
                entry,
                {"source_atom_id", "target_atom_id", "multiplier"},
                f"{family_id}.{expected_id}.{source_atom}",
            )
            if entry["source_atom_id"] != source_atom:
                raise Phase3H5IntegratedRoutingError(
                    f"{family_id}.{expected_id} source atom order changed"
                )
            target_atom = entry["target_atom_id"]
            if target_atom not in atom_set or not target_atom.startswith(f"{namespace}::"):
                raise Phase3H5IntegratedRoutingError(
                    f"{family_id}.{expected_id} target escaped its namespace"
                )
            multiplier = _parse_fraction(
                entry["multiplier"], f"{family_id}.{expected_id}.{source_atom}.multiplier"
            )
            if multiplier == 0:
                raise Phase3H5IntegratedRoutingError(
                    f"{family_id}.{expected_id} contains a zero map multiplier"
                )
            atom_map[source_atom] = (target_atom, multiplier)
            targets.append(target_atom)
        if set(targets) != atom_set or len(set(targets)) != len(atom_order):
            raise Phase3H5IntegratedRoutingError(f"{family_id}.{expected_id} is not bijective")
        route_maps[expected_id] = atom_map
    identity = route_maps["C0P0"]
    if any(identity[atom] != (atom, Fraction(1)) for atom in atom_order):
        raise Phase3H5IntegratedRoutingError(f"{family_id} C0P0 atom map is not identity")

    route_lookup, multiplication = _route_contract_indexes(route_contract)
    function_raw = _sequence(payload["functions"], f"{family_id}.functions")
    if len(function_raw) != 2 * len(TRANSFORMATION_ORDER):
        raise Phase3H5IntegratedRoutingError(f"{family_id} function count changed")
    functions: dict[tuple[str, str], OrderedDict[str, Fraction]] = {}
    expected_function_payload: list[Mapping[str, Any]] = []
    ordinal = 0
    for profile in expected_profiles:
        for transformation in TRANSFORMATION_ORDER:
            raw = function_raw[ordinal]
            record = _mapping(raw, f"{family_id}.functions[{ordinal}]")
            _exact_keys(
                record,
                {
                    "seed_profile_id",
                    "transformation_id",
                    "output_helicities",
                    "output_sheet",
                    "terms",
                    "terms_sha256",
                },
                f"{family_id}.functions[{ordinal}]",
            )
            if (
                record["seed_profile_id"] != profile
                or record["transformation_id"] != transformation
            ):
                raise Phase3H5IntegratedRoutingError(f"{family_id} function order changed")
            frozen_record = route_lookup[(profile, transformation)]
            if (
                record["output_helicities"] != frozen_record["output_helicities"]
                or record["output_sheet"] != frozen_record["output_sheet"]
            ):
                raise Phase3H5IntegratedRoutingError(
                    f"{family_id} function route metadata differs from frozen readiness"
                )
            terms = _parse_function_terms(
                record["terms"], atom_set=atom_set, label=f"{family_id}.{profile}.{transformation}"
            )
            if record["terms_sha256"] != canonical_json_hash(record["terms"]):
                raise Phase3H5IntegratedRoutingError(
                    f"{family_id}.{profile}.{transformation} term hash changed"
                )
            functions[(profile, transformation)] = terms
            expected_function_payload.append(record)
            ordinal += 1
    payload_subset = {
        "atoms": list(atom_records),
        "route_maps": list(route_maps_raw),
        "functions": list(expected_function_payload),
    }
    if payload["canonical_function_payload_sha256"] != canonical_json_hash(payload_subset):
        raise Phase3H5IntegratedRoutingError(f"{family_id} canonical function payload hash changed")

    route_records: list[dict[str, Any]] = []
    for profile in expected_profiles:
        base = functions[(profile, "C0P0")]
        for transformation in TRANSFORMATION_ORDER:
            routed = _apply_atom_map(base, route_maps[transformation])
            supplied = functions[(profile, transformation)]
            residual = _residual(routed, supplied)
            if residual:
                raise Phase3H5IntegratedRoutingError(
                    f"{family_id} exact route residual is nonzero for {profile}/{transformation}"
                )
            route_records.append(
                {
                    "seed_profile_id": profile,
                    "transformation_id": transformation,
                    "transformation_class": (
                        "identity"
                        if transformation == "C0P0"
                        else "parity"
                        if transformation == "C0P1"
                        else "reflection_routing"
                        if "R" in transformation
                        else "cyclic_routing"
                    ),
                    "base_function_sha256": canonical_json_hash(_serialise_function(base)),
                    "routed_function_sha256": canonical_json_hash(_serialise_function(routed)),
                    "supplied_function_sha256": canonical_json_hash(_serialise_function(supplied)),
                    "exact_residual_term_count": 0,
                }
            )
    if len(route_records) != 40:
        raise Phase3H5IntegratedRoutingError(f"{family_id} route comparison count changed")

    composition_records: list[dict[str, Any]] = []
    for profile in expected_profiles:
        base = functions[(profile, "C0P0")]
        for first in TRANSFORMATION_ORDER:
            for second in TRANSFORMATION_ORDER:
                product = _transformation_product(first, second, multiplication)
                direct_map = route_maps[product]
                first_map = route_maps[first]
                second_map = route_maps[second]
                for atom in atom_order:
                    intermediate, first_multiplier = first_map[atom]
                    sequential_target, second_multiplier = second_map[intermediate]
                    if direct_map[atom] != (
                        sequential_target,
                        first_multiplier * second_multiplier,
                    ):
                        raise Phase3H5IntegratedRoutingError(
                            f"{family_id} atom-map composition failed for {first} then {second}"
                        )
                sequential = _apply_atom_map(
                    _apply_atom_map(base, first_map), second_map
                )
                direct = _apply_atom_map(base, direct_map)
                supplied = functions[(profile, product)]
                if _residual(sequential, direct) or _residual(direct, supplied):
                    raise Phase3H5IntegratedRoutingError(
                        f"{family_id} exact function composition failed for {profile}/"
                        f"{first}/{second}"
                    )
                composition_records.append(
                    {
                        "seed_profile_id": profile,
                        "first_transformation_id": first,
                        "second_transformation_id": second,
                        "product_transformation_id": product,
                        "sequential_function_sha256": canonical_json_hash(
                            _serialise_function(sequential)
                        ),
                        "direct_function_sha256": canonical_json_hash(
                            _serialise_function(direct)
                        ),
                        "atom_map_equal": True,
                        "exact_residual_term_count": 0,
                    }
                )
    if len(composition_records) != 800:
        raise Phase3H5IntegratedRoutingError(f"{family_id} composition count changed")

    return FamilyAuditResult(
        family_id=family_id,
        stream_sha256=stream_hash,
        atom_namespace=namespace,
        atom_count=len(atom_order),
        function_count=len(function_raw),
        route_map_count=len(route_maps_raw),
        route_comparison_count=len(route_records),
        function_composition_check_count=len(composition_records),
        route_comparison_records=tuple(route_records),
        composition_records=tuple(composition_records),
        route_comparison_ledger_sha256=canonical_json_hash(route_records),
        composition_ledger_sha256=canonical_json_hash(composition_records),
        all_exact_residuals_zero=True,
        point_values_used_as_proof=False,
        structural_roots_used_as_function_equality=False,
    )


def _frozen_root_contract(spec: Mapping[str, Any]) -> dict[str, str]:
    frozen = spec["frozen_algebra"]
    return {
        "readiness_route_contract_sha256": frozen["route_contract_sha256"],
        "structural_H5_certificate_sha256": frozen["structural_H5_certificate"][
            "content_sha256"
        ],
        "graph_color_assembly_sha256": frozen["graph_color_assembly"]["content_sha256"],
        "promoted_Kira_522_table_sha256": frozen["promoted_Kira_522_table"][
            "content_sha256"
        ],
    }


def _module_guard() -> None:
    offenders = sorted(
        name
        for name in sys.modules
        if name.startswith("autobcj_minireplay")
        and any(fragment in name.lower() for fragment in FORBIDDEN_MODULE_FRAGMENTS)
    )
    if offenders:
        raise Phase3H5IntegratedRoutingError(
            f"target/benchmark module already imported in production process: {offenders}"
        )


def _static_import_guard() -> None:
    source = Path(__file__).read_text(encoding="utf-8")
    tree = ast.parse(source)
    imported: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.append(node.module or "")
    offenders = sorted(
        name
        for name in imported
        if any(fragment in name.lower() for fragment in FORBIDDEN_MODULE_FRAGMENTS)
    )
    if offenders:
        raise Phase3H5IntegratedRoutingError(
            f"production import graph contains target/benchmark modules: {offenders}"
        )


def _file_snapshot(paths: Sequence[Path]) -> dict[str, tuple[int, int, int, str]]:
    output: dict[str, tuple[int, int, int, str]] = {}
    for path in sorted(set(paths)):
        stat = path.stat()
        output[str(path.resolve())] = (
            stat.st_size,
            stat.st_mtime_ns,
            stat.st_ino,
            _raw_sha256(path),
        )
    return output


def _read_meminfo() -> tuple[int, int]:
    values: dict[str, int] = {}
    try:
        for line in Path("/proc/meminfo").read_text(encoding="ascii").splitlines():
            key, raw = line.split(":", 1)
            values[key] = int(raw.strip().split()[0]) * 1024
    except (OSError, UnicodeError, ValueError, KeyError) as exc:
        raise Phase3H5IntegratedRoutingError(f"cannot read Linux memory gate: {exc}") from exc
    available = values.get("MemAvailable")
    swap_total = values.get("SwapTotal")
    swap_free = values.get("SwapFree")
    if available is None or swap_total is None or swap_free is None:
        raise Phase3H5IntegratedRoutingError("Linux memory gate fields are incomplete")
    return available, swap_total - swap_free


def _conflicting_processes() -> list[dict[str, Any]]:
    conflicts: list[dict[str, Any]] = []
    own_pid = os.getpid()
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit() or int(entry.name) == own_pid:
            continue
        try:
            command = (entry / "cmdline").read_bytes().replace(b"\0", b" ").decode(
                "utf-8", errors="replace"
            )
        except OSError:
            continue
        matches = [token for token in CONFLICT_PROCESS_TOKENS if token in command]
        if matches:
            conflicts.append(
                {"pid": int(entry.name), "matching_tokens": matches, "command": command[:500]}
            )
    return sorted(conflicts, key=lambda record: record["pid"])


def inspect_resource_gate() -> dict[str, Any]:
    available, swap_used = _read_meminfo()
    conflicts = _conflicting_processes()
    return {
        "start_method": "spawn",
        "family_lane_count": 4,
        "family_lane_order": list(FAMILY_ORDER),
        "child_thread_count": 1,
        "MemAvailable_bytes": available,
        "minimum_MemAvailable_bytes": MIN_AVAILABLE_MEMORY_BYTES,
        "memory_gate_passed": available >= MIN_AVAILABLE_MEMORY_BYTES,
        "SwapUsed_bytes": swap_used,
        "maximum_SwapUsed_bytes": MAX_SWAP_USED_BYTES,
        "swap_gate_passed": swap_used <= MAX_SWAP_USED_BYTES,
        "conflicting_processes": conflicts,
        "conflict_gate_passed": not conflicts,
        "estimated_family_peak_GiB": {"H1": 14, "H2": 18, "H3": 20, "H4": 22},
        "estimated_total_peak_GiB": 74,
        "estimated_safe_headroom_GiB": 22,
        "resource_gate_passed": (
            available >= MIN_AVAILABLE_MEMORY_BYTES
            and swap_used <= MAX_SWAP_USED_BYTES
            and not conflicts
        ),
    }


def enforce_resource_gate() -> dict[str, Any]:
    report = inspect_resource_gate()
    if not report["resource_gate_passed"]:
        raise Phase3H5IntegratedRoutingError(
            "96-GiB/swap/conflicting-process resource gate failed: "
            + json.dumps(report, sort_keys=True)
        )
    return report


def _readonly_paths(spec: Mapping[str, Any]) -> list[Path]:
    frozen = spec["frozen_algebra"]
    paths = [
        _workspace_path(frozen["readiness_module"]["path"], "readiness module"),
        _workspace_path(frozen["readiness_spec"]["path"], "readiness spec"),
    ]
    for name in (
        "structural_H5_certificate",
        "graph_color_assembly",
        "promoted_Kira_522_table",
    ):
        paths.append(_workspace_path(frozen[name]["path"], name))
    for record in spec["function_stream_inputs"]:
        if record["ready"]:
            paths.extend(
                (
                    _workspace_path(record["producer_stage_spec_path"], "producer spec"),
                    _workspace_path(record["function_artifact_path"], "function artifact"),
                )
            )
    return paths


def _worker_initialiser() -> None:
    for name in (
        "OMP_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "MKL_NUM_THREADS",
        "NUMEXPR_NUM_THREADS",
        "FLINT_NUM_THREADS",
    ):
        os.environ[name] = "1"
    _module_guard()


def _family_worker(arguments: tuple[dict[str, Any], dict[str, Any], dict[str, str]]) -> FamilyAuditResult:
    record, route_contract, frozen_roots = arguments
    _module_guard()
    path = _workspace_path(record["function_artifact_path"], "worker function artifact")
    try:
        envelope = read_artifact(path, expected_content_hash=record["function_artifact_sha256"])
    except ArtifactValidationError as exc:
        raise Phase3H5IntegratedRoutingError(
            f"{record['family_id']} worker input failed validation: {exc}"
        ) from exc
    return audit_family_stream(
        envelope,
        family_id=record["family_id"],
        stream_kind=record["stream_kind"],
        required_producer_status=record["required_producer_status"],
        route_contract=route_contract,
        frozen_algebra_roots=frozen_roots,
    )


def audit_registered_inputs(
    spec: Mapping[str, Any], *, parallel: bool = True, enforce_resources: bool = True
) -> ProductionAuditResult:
    """Run the four exact family audits without writing persistent artifacts."""

    validate_stage_spec(spec)
    if any(record["ready"] is not True for record in spec["function_stream_inputs"]):
        raise Phase3H5IntegratedRoutingError("registered function input roots are still missing")
    _module_guard()
    _static_import_guard()
    if enforce_resources:
        enforce_resource_gate()
    readonly_paths = _readonly_paths(spec)
    before = _file_snapshot(readonly_paths)
    route_contract = routing_readiness.build_routing_contract()
    frozen_roots = _frozen_root_contract(spec)
    arguments = [
        (dict(record), route_contract, frozen_roots)
        for record in spec["function_stream_inputs"]
    ]
    if parallel:
        context = mp.get_context("spawn")
        with ProcessPoolExecutor(
            max_workers=4,
            mp_context=context,
            initializer=_worker_initialiser,
        ) as executor:
            results = list(executor.map(_family_worker, arguments))
    else:
        results = [_family_worker(argument) for argument in arguments]
    after = _file_snapshot(readonly_paths)
    if before != after:
        raise Phase3H5IntegratedRoutingError("read-only input/Kira/route caches changed")
    if [result.family_id for result in results] != list(FAMILY_ORDER):
        raise Phase3H5IntegratedRoutingError("parallel family result order changed")
    namespaces = [result.atom_namespace for result in results]
    if len(set(namespaces)) != 4:
        raise Phase3H5IntegratedRoutingError("family atom namespaces overlap")
    route_count = sum(result.route_comparison_count for result in results)
    composition_count = sum(result.function_composition_check_count for result in results)
    if route_count != ROUTE_COMPARISON_COUNT or composition_count != FUNCTION_COMPOSITION_CHECK_COUNT:
        raise Phase3H5IntegratedRoutingError("global exact H5 check count changed")
    return ProductionAuditResult(
        family_audits=tuple(results),
        route_comparison_count=route_count,
        function_composition_check_count=composition_count,
        registered_function_stream_count=4,
        pairwise_disjoint_atom_namespaces=True,
        frozen_inputs_unchanged=True,
        external_target_or_benchmark_read=False,
        superseded_root_consumed=False,
        exact_function_hard_gate_passed=True,
    )


def missing_function_roots(spec: Mapping[str, Any]) -> list[dict[str, str]]:
    blockers: list[dict[str, str]] = []
    for record in spec["function_stream_inputs"]:
        if record["ready"] is not True:
            blockers.append(
                {
                    "family_id": record["family_id"],
                    "missing_root_id": record["missing_root_id"],
                    "producer_stage_spec_path": record["producer_stage_spec_path"],
                    "producer_root_key": record["producer_root_key"],
                }
            )
    return blockers


def inspect_readiness(
    *, spec_path: str | Path = DEFAULT_SPEC_PATH, include_resource_probe: bool = False
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    blockers = missing_function_roots(spec)
    result: dict[str, Any] = {
        "status": spec["status"],
        "stage_id": STAGE_ID,
        "registered_function_stream_count": 4 - len(blockers),
        "missing_function_root_count": len(blockers),
        "ordered_missing_function_roots": blockers,
        "frozen_route_record_count": ROUTE_COMPARISON_COUNT,
        "required_function_composition_check_count": FUNCTION_COMPOSITION_CHECK_COUNT,
        "build_authorized": spec["formal_promotion_registry"]["formal_build_authorized"],
        "persistent_artifact_count": spec["claim_boundary"]["persistent_artifact_count"],
        "persistent_write_count": 0,
        "point_values_accepted_as_proof": False,
        "structural_roots_accepted_as_function_equality": False,
        "external_target_or_benchmark_read": False,
        "superseded_root_consumed": False,
        "H5_final_hard_gate_complete": spec["claim_boundary"][
            "H5_final_hard_gate_complete"
        ],
        "scientific_stage_spec_sha256": scientific_stage_spec_hash(spec),
    }
    if include_resource_probe:
        result["resource_gate"] = inspect_resource_gate()
    return result


def estimate_resources(*, spec_path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    execution = spec["execution_gate"]
    return {
        "production_only_estimate": True,
        "current_production_authorized": execution is not None
        and spec["formal_promotion_registry"]["formal_build_authorized"],
        "start_method": "spawn",
        "family_lane_order": list(FAMILY_ORDER),
        "family_lane_count": 4,
        "child_thread_count": 1,
        "family_peak_GiB": dict(execution["estimated_family_peak_GiB"]),
        "total_peak_GiB": execution["estimated_total_peak_GiB"],
        "required_MemAvailable_GiB": MIN_AVAILABLE_MEMORY_BYTES // 1024**3,
        "maximum_SwapUsed_MiB": MAX_SWAP_USED_BYTES // 1024**2,
        "safe_headroom_GiB": 22,
        "read_only_cache_policy": {
            "family_local_function_cache": True,
            "shared_Kira_522_table": True,
            "shared_readiness_route_maps": True,
        },
        "heavy_run_executed": False,
        "persistent_write_count": 0,
    }


def _artifact_path(root: Path, artifact: Mapping[str, Any]) -> Path:
    return root / str(artifact["artifact_type"]) / f"{artifact['content_hash']}.json"


def _artifact_bytes(artifact: Mapping[str, Any]) -> bytes:
    verify_artifact(artifact)
    return json.dumps(
        artifact,
        ensure_ascii=False,
        allow_nan=False,
        indent=2,
        sort_keys=True,
    ).encode("utf-8") + b"\n"


def _write_create_once(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("xb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
    except FileExistsError as exc:
        raise Phase3H5IntegratedRoutingError(f"create-once path already exists: {path}") from exc


def _tree_snapshot(root: Path) -> dict[str, tuple[str, int, int, int]]:
    if not root.exists():
        return {}
    output: dict[str, tuple[str, int, int, int]] = {}
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        raw = path.read_bytes()
        stat = path.stat()
        output[path.relative_to(root).as_posix()] = (
            sha256(raw).hexdigest(),
            len(raw),
            stat.st_mtime_ns,
            stat.st_ino,
        )
    return output


def _family_payload(result: FamilyAuditResult) -> dict[str, Any]:
    payload = asdict(result)
    payload["route_comparison_records"] = list(result.route_comparison_records)
    payload["composition_records"] = list(result.composition_records)
    payload.update(
        {
            "cyclic_reflection_parity_and_affine_routing_checked": True,
            "point_values_used_as_proof": False,
            "structural_roots_used_as_function_equality": False,
            "external_target_or_benchmark_read": False,
            "superseded_root_consumed": False,
        }
    )
    return payload


def build_formal_artifacts(
    spec: Mapping[str, Any], audit: ProductionAuditResult, *, process_id: int | None = None
) -> tuple[OrderedDict[str, dict[str, Any]], dict[str, Any], dict[str, Any]]:
    """Construct the deterministic seven-member DAG, manifest, and clean root."""

    science_hash = scientific_stage_spec_hash(spec)
    route_contract = routing_readiness.build_routing_contract()
    frozen_roots = _frozen_root_contract(spec)
    stream_roots = {
        record["family_id"]: record["function_artifact_sha256"]
        for record in spec["function_stream_inputs"]
    }
    contract = make_artifact(
        artifact_type=CONTRACT_TYPE,
        spec_hash=science_hash,
        payload={
            "stage_id": STAGE_ID,
            "coefficient_domain": "Q",
            "function_representation": spec["exact_function_contract"][
                "function_representation"
            ],
            "frozen_readiness_route_contract_sha256": canonical_json_hash(route_contract),
            "frozen_route_record_count": ROUTE_COMPARISON_COUNT,
            "required_function_composition_check_count": FUNCTION_COMPOSITION_CHECK_COUNT,
            "frozen_algebra_roots": frozen_roots,
            "readiness_contract_reused_without_expansion": True,
            "point_values_forbidden_as_proof": True,
            "structural_roots_forbidden_as_function_equality_substitute": True,
            "external_target_or_benchmark_read": False,
        },
    )
    input_audit = make_artifact(
        artifact_type=INPUT_AUDIT_TYPE,
        spec_hash=science_hash,
        payload={
            "family_order": list(FAMILY_ORDER),
            "registered_function_stream_count": 4,
            "registered_function_stream_roots": stream_roots,
            "pairwise_distinct_stream_roots": len(set(stream_roots.values())) == 4,
            "pairwise_disjoint_atom_namespaces": audit.pairwise_disjoint_atom_namespaces,
            "frozen_inputs_unchanged": audit.frozen_inputs_unchanged,
            "family_local_function_cache_read_only": True,
            "shared_Kira_cache_read_only": True,
            "shared_route_map_cache_read_only": True,
            "point_values_used_as_proof": False,
            "structural_roots_used_as_function_equality": False,
            "external_target_or_benchmark_read": False,
            "superseded_root_consumed": False,
        },
        upstream_hashes=[contract["content_hash"]],
    )
    members: OrderedDict[str, dict[str, Any]] = OrderedDict()
    for artifact in (contract, input_audit):
        members[
            f"{artifact['artifact_type']}/{artifact['content_hash']}.json"
        ] = artifact
    family_artifacts: list[dict[str, Any]] = []
    for result in audit.family_audits:
        artifact = make_artifact(
            artifact_type=FAMILY_AUDIT_TYPE,
            spec_hash=science_hash,
            payload=_family_payload(result),
            upstream_hashes=[input_audit["content_hash"]],
        )
        family_artifacts.append(artifact)
        members[f"{FAMILY_AUDIT_TYPE}/{artifact['content_hash']}.json"] = artifact
    ready = make_artifact(
        artifact_type=READY_TYPE,
        spec_hash=science_hash,
        payload={
            "family_order": list(FAMILY_ORDER),
            "family_audit_roots": {
                family: artifact["content_hash"]
                for family, artifact in zip(FAMILY_ORDER, family_artifacts, strict=True)
            },
            "route_comparison_count": audit.route_comparison_count,
            "function_composition_check_count": audit.function_composition_check_count,
            "all_160_exact_route_residuals_zero": True,
            "all_3200_function_compositions_exact": True,
            "all_atom_maps_bijective_and_namespace_preserving": True,
            "point_values_used_as_proof": False,
            "structural_roots_used_as_function_equality": False,
            "external_target_or_benchmark_read": False,
            "superseded_root_consumed": False,
            "H5_final_hard_gate_scientifically_passed": True,
            "registration_and_clean_replay_still_required": True,
            "scientific_full_numerator_certificate": False,
        },
        upstream_hashes=[artifact["content_hash"] for artifact in family_artifacts],
    )
    members[f"{READY_TYPE}/{ready['content_hash']}.json"] = ready
    manifest = make_bundle_manifest(
        members,
        spec_hash=science_hash,
        root_hashes=[ready["content_hash"]],
        metadata={"build_process_id": process_id if process_id is not None else os.getpid()},
    )
    verify_bundle_manifest(manifest, members)
    clean = make_artifact(
        artifact_type=CLEAN_TYPE,
        spec_hash=science_hash,
        payload={
            "manifest_sha256": manifest["content_hash"],
            "fresh_exact_science_recomputed": True,
            "fresh_manifest_identical": True,
            "build_prefix_bytes_sizes_mtimes_inodes_unchanged": True,
            "fresh_replay_executed_in_different_process": True,
            "route_comparison_count": ROUTE_COMPARISON_COUNT,
            "function_composition_check_count": FUNCTION_COMPOSITION_CHECK_COUNT,
            "H5_final_hard_gate_complete": True,
            "external_target_or_benchmark_read": False,
            "superseded_root_consumed": False,
            "scientific_full_numerator_certificate": False,
        },
        upstream_hashes=[manifest["content_hash"]],
        metadata={"fresh_replay_process_id": os.getpid()},
    )
    return members, manifest, clean


def _formal_root_map(
    members: Mapping[str, Mapping[str, Any]],
    manifest: Mapping[str, Any],
    clean: Mapping[str, Any],
) -> dict[str, str]:
    typed: dict[str, list[Mapping[str, Any]]] = {}
    for artifact in members.values():
        typed.setdefault(str(artifact["artifact_type"]), []).append(artifact)
    family_by_id = {
        artifact["payload"]["family_id"]: artifact
        for artifact in typed.get(FAMILY_AUDIT_TYPE, [])
    }
    return {
        "contract_sha256": typed[CONTRACT_TYPE][0]["content_hash"],
        "input_audit_sha256": typed[INPUT_AUDIT_TYPE][0]["content_hash"],
        **{
            f"{family}_audit_sha256": family_by_id[family]["content_hash"]
            for family in FAMILY_ORDER
        },
        "ready_sha256": typed[READY_TYPE][0]["content_hash"],
        "manifest_sha256": manifest["content_hash"],
        "clean_replay_sha256": clean["content_hash"],
    }


def _assert_registered_roots(
    spec: Mapping[str, Any],
    members: Mapping[str, Mapping[str, Any]],
    manifest: Mapping[str, Any],
    clean: Mapping[str, Any],
    *,
    require_clean: bool,
) -> None:
    expected = _formal_root_map(members, manifest, clean)
    registry = spec["formal_promotion_registry"]
    for key in (
        "contract_sha256",
        "input_audit_sha256",
        "H1_audit_sha256",
        "H2_audit_sha256",
        "H3_audit_sha256",
        "H4_audit_sha256",
        "ready_sha256",
        "manifest_sha256",
    ):
        if registry[key] != expected[key]:
            raise Phase3H5IntegratedRoutingError(f"registered formal root mismatch: {key}")
    if require_clean and registry["clean_replay_sha256"] != expected["clean_replay_sha256"]:
        raise Phase3H5IntegratedRoutingError("registered clean replay root mismatch")


def _expected_inventory(
    members: Mapping[str, Mapping[str, Any]],
    manifest: Mapping[str, Any],
    clean: Mapping[str, Any] | None,
) -> set[str]:
    paths = set(members)
    paths.add(f"{BUNDLE_MANIFEST_TYPE}/{manifest['content_hash']}.json")
    if clean is not None:
        paths.add(f"{CLEAN_TYPE}/{clean['content_hash']}.json")
    return paths


def _verify_formal_tree(
    root: Path,
    members: Mapping[str, Mapping[str, Any]],
    manifest: Mapping[str, Any],
    clean: Mapping[str, Any] | None,
) -> dict[str, tuple[str, int, int, int]]:
    manifest_path = _artifact_path(root, manifest)
    try:
        verification = verify_bundle_manifest(
            manifest_path,
            bundle_root=root,
            expected_manifest_hash=manifest["content_hash"],
        )
    except BundleValidationError as exc:
        raise Phase3H5IntegratedRoutingError(f"formal bundle verification failed: {exc}") from exc
    if verification.artifact_count != BUILD_MEMBER_COUNT:
        raise Phase3H5IntegratedRoutingError("formal bundle member count changed")
    snapshot = _tree_snapshot(root)
    expected_paths = _expected_inventory(members, manifest, clean)
    if set(snapshot) != expected_paths:
        raise Phase3H5IntegratedRoutingError(
            f"formal recursive inventory changed: expected={sorted(expected_paths)}, "
            f"actual={sorted(snapshot)}"
        )
    manifest_mtime = manifest_path.stat().st_mtime_ns
    if any((root / member_path).stat().st_mtime_ns > manifest_mtime for member_path in members):
        raise Phase3H5IntegratedRoutingError("bundle manifest is not build-root-last")
    if clean is not None:
        clean_path = _artifact_path(root, clean)
        try:
            loaded = read_artifact(clean_path, expected_content_hash=clean["content_hash"])
        except ArtifactValidationError as exc:
            raise Phase3H5IntegratedRoutingError(f"clean replay artifact changed: {exc}") from exc
        if loaded["artifact_type"] != CLEAN_TYPE or loaded["upstream_hashes"] != [
            manifest["content_hash"]
        ]:
            raise Phase3H5IntegratedRoutingError("clean replay dependency changed")
        if clean_path.stat().st_mtime_ns < manifest_mtime:
            raise Phase3H5IntegratedRoutingError("clean replay root is not terminal")
    return snapshot


def discover_no_store(
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    parallel: bool = True,
    enforce_resources: bool = True,
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    blockers = missing_function_roots(spec)
    if blockers:
        return {
            **inspect_readiness(spec_path=spec_path),
            "formal_root_discovery_executed": False,
            "formal_roots": None,
            "persistent_write_count": 0,
        }
    readonly_paths = _readonly_paths(spec)
    input_boundary = _file_snapshot(readonly_paths)
    audit = audit_registered_inputs(
        spec, parallel=parallel, enforce_resources=enforce_resources
    )
    members, manifest, clean = build_formal_artifacts(spec, audit)
    if _file_snapshot(readonly_paths) != input_boundary:
        raise Phase3H5IntegratedRoutingError(
            "read-only inputs changed across no-store formal-root discovery"
        )
    return {
        "status": spec["status"],
        "formal_root_discovery_executed": True,
        "formal_roots": _formal_root_map(members, manifest, clean),
        "route_comparison_count": audit.route_comparison_count,
        "function_composition_check_count": audit.function_composition_check_count,
        "H5_final_hard_gate_scientifically_passed": True,
        "H5_final_hard_gate_registered": False,
        "external_target_or_benchmark_read": False,
        "superseded_root_consumed": False,
        "persistent_write_count": 0,
    }


def build_registered(
    *,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> ReplayResult:
    spec = load_stage_spec(spec_path)
    registry = spec["formal_promotion_registry"]
    if (
        registry["registration_state"] != "BUILD_ROOTS_REGISTERED"
        or registry["formal_build_authorized"] is not True
    ):
        raise Phase3H5IntegratedRoutingError("formal H5 build is not registered or authorized")
    root = Path(output_root)
    if _tree_snapshot(root):
        raise Phase3H5IntegratedRoutingError("formal build requires an empty artifact root")
    readonly_paths = _readonly_paths(spec)
    input_boundary = _file_snapshot(readonly_paths)
    audit = audit_registered_inputs(spec, parallel=True, enforce_resources=True)
    members, manifest, clean = build_formal_artifacts(spec, audit)
    _assert_registered_roots(spec, members, manifest, clean, require_clean=False)
    if _file_snapshot(readonly_paths) != input_boundary:
        raise Phase3H5IntegratedRoutingError(
            "read-only inputs changed before the formal build write boundary"
        )

    # All science and registered roots are checked before the first write.
    for path, artifact in members.items():
        _write_create_once(root / path, _artifact_bytes(artifact))
    manifest = dict(manifest)
    manifest["metadata"] = {"build_process_id": os.getpid()}
    _write_create_once(_artifact_path(root, manifest), _artifact_bytes(manifest))
    _verify_formal_tree(root, members, manifest, None)
    return ReplayResult(
        status=BUILD_READY_STATUS,
        manifest_sha256=manifest["content_hash"],
        clean_replay_sha256=None,
        file_count=BUILD_OBJECT_COUNT,
        write_count=BUILD_OBJECT_COUNT,
        route_comparison_count=ROUTE_COMPARISON_COUNT,
        function_composition_check_count=FUNCTION_COMPOSITION_CHECK_COUNT,
        H5_final_hard_gate_complete=False,
    )


def append_fresh_clean_replay(
    *,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> ReplayResult:
    spec = load_stage_spec(spec_path)
    registry = spec["formal_promotion_registry"]
    if (
        registry["registration_state"] != "FULLY_REGISTERED"
        or registry["fresh_replay_authorized"] is not True
    ):
        raise Phase3H5IntegratedRoutingError("fresh H5 replay is not registered or authorized")
    root = Path(output_root)
    manifest_path = root / BUNDLE_MANIFEST_TYPE / f"{registry['manifest_sha256']}.json"
    try:
        stored_manifest = read_artifact(
            manifest_path, expected_content_hash=registry["manifest_sha256"]
        )
    except ArtifactValidationError as exc:
        raise Phase3H5IntegratedRoutingError(f"registered build manifest changed: {exc}") from exc
    metadata = _mapping(stored_manifest.get("metadata"), "build manifest metadata")
    _exact_keys(metadata, {"build_process_id"}, "build manifest metadata")
    build_pid = metadata["build_process_id"]
    if type(build_pid) is not int or build_pid <= 0 or build_pid == os.getpid():
        raise Phase3H5IntegratedRoutingError(
            "fresh replay must run in a process different from the registered build"
        )

    readonly_paths = _readonly_paths(spec)
    input_boundary = _file_snapshot(readonly_paths)
    audit = audit_registered_inputs(spec, parallel=True, enforce_resources=True)
    members, rebuilt_manifest, clean = build_formal_artifacts(spec, audit)
    if rebuilt_manifest["content_hash"] != stored_manifest["content_hash"]:
        raise Phase3H5IntegratedRoutingError("fresh exact science changed the manifest root")
    _assert_registered_roots(spec, members, rebuilt_manifest, clean, require_clean=True)
    before = _verify_formal_tree(root, members, stored_manifest, None)
    boundary = _verify_formal_tree(root, members, stored_manifest, None)
    if before != boundary or _file_snapshot(readonly_paths) != input_boundary:
        raise Phase3H5IntegratedRoutingError("formal build prefix changed at replay boundary")
    clean = dict(clean)
    clean["metadata"] = {"fresh_replay_process_id": os.getpid()}
    _write_create_once(_artifact_path(root, clean), _artifact_bytes(clean))
    _verify_formal_tree(root, members, stored_manifest, clean)
    return ReplayResult(
        status=REGISTERED_STATUS,
        manifest_sha256=stored_manifest["content_hash"],
        clean_replay_sha256=clean["content_hash"],
        file_count=TOTAL_REGISTERED_OBJECT_COUNT,
        write_count=1,
        route_comparison_count=ROUTE_COMPARISON_COUNT,
        function_composition_check_count=FUNCTION_COMPOSITION_CHECK_COUNT,
        H5_final_hard_gate_complete=True,
    )


def public_zero_write_replay(
    *,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> ReplayResult:
    spec = load_stage_spec(spec_path)
    registry = spec["formal_promotion_registry"]
    if (
        registry["registration_state"] != "FULLY_REGISTERED"
        or registry["public_zero_write_replay_authorized"] is not True
    ):
        raise Phase3H5IntegratedRoutingError("public H5 zero-write replay is not registered")
    root = Path(output_root)
    before = _tree_snapshot(root)
    readonly_paths = _readonly_paths(spec)
    input_boundary = _file_snapshot(readonly_paths)
    audit = audit_registered_inputs(spec, parallel=True, enforce_resources=True)
    members, manifest, clean = build_formal_artifacts(spec, audit)
    _assert_registered_roots(spec, members, manifest, clean, require_clean=True)
    verified = _verify_formal_tree(root, members, manifest, clean)
    after = _tree_snapshot(root)
    if (
        before != verified
        or verified != after
        or _file_snapshot(readonly_paths) != input_boundary
    ):
        raise Phase3H5IntegratedRoutingError("registered public replay was not zero-write")
    return ReplayResult(
        status=REGISTERED_STATUS,
        manifest_sha256=manifest["content_hash"],
        clean_replay_sha256=clean["content_hash"],
        file_count=TOTAL_REGISTERED_OBJECT_COUNT,
        write_count=0,
        route_comparison_count=ROUTE_COMPARISON_COUNT,
        function_composition_check_count=FUNCTION_COMPOSITION_CHECK_COUNT,
        H5_final_hard_gate_complete=True,
    )


__all__ = [
    "BLOCKED_STATUS",
    "BUILD_OBJECT_COUNT",
    "CLEAN_TYPE",
    "CONTRACT_TYPE",
    "DEFAULT_OUTPUT_ROOT",
    "DEFAULT_SPEC_PATH",
    "FAMILY_AUDIT_TYPE",
    "FAMILY_ORDER",
    "FUNCTION_COMPOSITION_CHECK_COUNT",
    "FUNCTION_STREAM_TYPE",
    "INPUT_AUDIT_TYPE",
    "Phase3H5IntegratedRoutingError",
    "ProductionAuditResult",
    "READY_TYPE",
    "REGISTERED_STATUS",
    "ROUTE_COMPARISON_COUNT",
    "SEED_PROFILE_ORDER",
    "STAGE_ID",
    "TRANSFORMATION_ORDER",
    "append_fresh_clean_replay",
    "audit_family_stream",
    "audit_registered_inputs",
    "build_formal_artifacts",
    "build_registered",
    "discover_no_store",
    "enforce_resource_gate",
    "estimate_resources",
    "inspect_readiness",
    "inspect_resource_gate",
    "load_stage_spec",
    "missing_function_roots",
    "public_zero_write_replay",
    "scientific_stage_spec_hash",
    "validate_stage_spec",
]
