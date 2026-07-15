"""Bridge registered H1--H4 exact functions into the twelve-ring H6 contract.

The checked-in state is deliberately blocked and write-free.  In the future
registered state this stage reads four ``Phase3ExactHelicityFunction`` roots,
their four exact H5 function streams, the registered H5 160/3200 hard-gate
root, and the twelve coefficient-free all-ring route maps.  It then derives
the twelve sparse rational function records consumed by the H6 producer.

No target, benchmark, known answer, or superseded artifact is imported or
read.  In particular, hashes of structural objects are never substituted for
the exact stream terms: every output coefficient is copied from an audited
registered function record and every ring selection is driven by the stored
all-ring permutation.
"""

from __future__ import annotations

import ast
from copy import deepcopy
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
import json
import os
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

import yaml

from . import phase3_h5_integrated_symmetry_routing_hard_gate_successor as h5_gate
from . import phase3_h5_symmetry_routing_hard_gate_successor as h5_routes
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


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/phase3_h5_twelve_ring_function_routing_interface_5pt.yaml"
DEFAULT_OUTPUT_ROOT = ROOT / "artifacts/phase3-h5-twelve-ring-function-routing-interface"

STAGE_ID = "5pt-phase3-h5-twelve-ring-function-routing-interface-v1"
BLOCKED_STATUS = "BLOCKED_ON_REGISTERED_H1_H4_EXACT_FUNCTION_STREAMS_AND_H5_HARD_GATE_ROOT"
DISCOVERY_STATUS = "PHASE3_H5_TWELVE_RING_FUNCTION_ROUTING_INPUTS_REGISTERED"
BUILD_STATUS = "PHASE3_H5_TWELVE_RING_FUNCTION_ROUTING_BUILD_ROOTS_REGISTERED"
REGISTERED_STATUS = "PHASE3_H5_TWELVE_RING_FUNCTION_ROUTING_INTERFACE_REGISTERED"

EXACT_FUNCTION_TYPE = "Phase3ExactHelicityFunction"
STREAM_TYPE = h5_gate.FUNCTION_STREAM_TYPE
H5_READY_TYPE = h5_gate.READY_TYPE
CONTRACT_TYPE = "Phase3H5TwelveRingFunctionRoutingContract"
INTERFACE_TYPE = "Phase3H5TwelveRingFunctionRoutingInterface"
SEAL_TYPE = "Phase3H5TwelveRingFunctionRoutingInterfaceManifestSeal"
CLEAN_TYPE = "Phase3H5TwelveRingFunctionRoutingInterfaceCleanReplay"

FAMILY_ORDER = ("H1", "H2", "H3", "H4")
RING_ORDER = (
    "R_12345", "R_12354", "R_12435", "R_12453", "R_12534", "R_12543",
    "R_13245", "R_13254", "R_13425", "R_13524", "R_14235", "R_14325",
)
RING_COUNT = 12
ROUTE_COMPARISON_COUNT = 160
FUNCTION_COMPOSITION_CHECK_COUNT = 3200
BUILD_OBJECT_COUNT = 4
REGISTERED_OBJECT_COUNT = 5
GIB = 1 << 30

FORBIDDEN_PATH_TOKENS = (
    "known-answer", "known_answer", "benchmark", "target-root", "superseded"
)
FORBIDDEN_IMPORTS = (
    "autobcj_minireplay.bdk_adjacent_mhv_target",
    "autobcj_minireplay.bdk_nonadjacent_mhv_target",
    "autobcj_minireplay.phase3_h1_h2_bdk_chart_target",
    "autobcj_minireplay.all_plus_benchmark",
    "autobcj_minireplay.single_minus_bdk_target",
)
SOURCE_PIN_PATHS = {
    "module": "src/autobcj_minireplay/phase3_h5_twelve_ring_function_routing_interface.py",
    "script": "scripts/build_phase3_h5_twelve_ring_function_routing_interface.py",
    "test": "tests/test_phase3_h5_twelve_ring_function_routing_interface.py",
    "documentation": "docs/PHASE3_H5_TWELVE_RING_FUNCTION_ROUTING_INTERFACE.md",
    "artifact_dag": "src/autobcj_minireplay/artifact_dag.py",
    "H5_gate_module": "src/autobcj_minireplay/phase3_h5_integrated_symmetry_routing_hard_gate_successor.py",
    "H5_gate_spec": "specs/phase3_h5_integrated_symmetry_routing_hard_gate_successor_5pt.yaml",
    "H5_route_module": "src/autobcj_minireplay/phase3_h5_symmetry_routing_hard_gate_successor.py",
    "H5_route_spec": "specs/phase3_h5_symmetry_routing_hard_gate_successor_5pt.yaml",
}
SOURCE_CODE_PIN_IDS = frozenset(
    pin_id for pin_id, path in SOURCE_PIN_PATHS.items() if path.endswith(".py")
)


class Phase3H5TwelveRingInterfaceError(RuntimeError):
    """A source, registration, exact-function, route, resource, or replay gate failed."""


class _UniqueLoader(yaml.SafeLoader):
    pass


def _construct_unique_mapping(
    loader: _UniqueLoader, node: yaml.MappingNode, deep: bool = False
) -> dict[Any, Any]:
    loader.flatten_mapping(node)
    output: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in output:
            raise Phase3H5TwelveRingInterfaceError(
                f"duplicate YAML key at line {key_node.start_mark.line + 1}: {key!r}"
            )
        output[key] = loader.construct_object(value_node, deep=deep)
    return output


_UniqueLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_unique_mapping
)


def _load_yaml(path: Path) -> dict[str, Any]:
    try:
        value = yaml.load(path.read_text(encoding="utf-8"), Loader=_UniqueLoader)
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise Phase3H5TwelveRingInterfaceError(f"cannot read StageSpec {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise Phase3H5TwelveRingInterfaceError("StageSpec must be a mapping")
    return value


def _sha256_file(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _require_hash(value: Any, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or value != value.lower()
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise Phase3H5TwelveRingInterfaceError(f"invalid {label} SHA-256")
    return value


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise Phase3H5TwelveRingInterfaceError(f"{label} must be a string-keyed mapping")
    return value


def _sequence(value: Any, label: str) -> list[Any]:
    if not isinstance(value, list):
        raise Phase3H5TwelveRingInterfaceError(f"{label} must be a list")
    return value


def _exact_keys(value: Any, keys: Sequence[str] | set[str], label: str) -> Mapping[str, Any]:
    row = _mapping(value, label)
    if set(row) != set(keys):
        raise Phase3H5TwelveRingInterfaceError(
            f"{label} keys changed: expected={sorted(keys)}, actual={sorted(row)}"
        )
    return row


def _resolve_path(value: Any) -> Path:
    path = Path(str(value))
    return path if path.is_absolute() else ROOT / path


def _safe_path(value: Any, label: str, *, must_exist: bool = True) -> Path:
    path = _resolve_path(value)
    if any(token in path.as_posix().lower() for token in FORBIDDEN_PATH_TOKENS):
        raise Phase3H5TwelveRingInterfaceError(f"forbidden {label} path: {path}")
    if path.is_symlink():
        raise Phase3H5TwelveRingInterfaceError(f"{label} path is a symlink")
    if must_exist:
        try:
            resolved = path.resolve(strict=True)
        except OSError as exc:
            raise Phase3H5TwelveRingInterfaceError(f"missing {label}: {path}") from exc
        try:
            resolved.relative_to(ROOT.resolve())
        except ValueError as exc:
            raise Phase3H5TwelveRingInterfaceError(f"{label} escapes the workspace") from exc
        return resolved
    return path


def _lookup_dotted(root: Mapping[str, Any], key: str) -> Any:
    value: Any = root
    for component in key.split("."):
        if not isinstance(value, Mapping) or component not in value:
            raise Phase3H5TwelveRingInterfaceError(f"producer root key missing: {key}")
        value = value[component]
    return value


def _audit_imports(path: Path) -> None:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except (OSError, UnicodeError, SyntaxError) as exc:
        raise Phase3H5TwelveRingInterfaceError(
            f"cannot audit imports in {path}"
        ) from exc
    imports: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if module:
                imports.add(module)
            imports.update(f"{module}.{alias.name}".strip(".") for alias in node.names)
    for forbidden in FORBIDDEN_IMPORTS:
        suffix = forbidden.rsplit(".", 1)[-1]
        if any(
            name == forbidden
            or name.startswith(forbidden + ".")
            or name == suffix
            or name.endswith("." + suffix)
            for name in imports
        ):
            raise Phase3H5TwelveRingInterfaceError(
                f"forbidden target import: {forbidden}"
            )


def _canonical_source_pin_path(
    value: Any, *, pin_id: str, expected_path: str, code_pin: bool
) -> Path:
    if not isinstance(value, str):
        raise Phase3H5TwelveRingInterfaceError(
            f"source pin path must be repository-relative text: {pin_id}"
        )
    normalized_parts = tuple(
        part.casefold() for part in value.replace("\\", "/").split("/") if part
    )
    suffix = Path(value).suffix.casefold()
    if "__pycache__" in normalized_parts or suffix in {".pyc", ".pyo"}:
        raise Phase3H5TwelveRingInterfaceError(
            f"compiled source pin path is forbidden: {pin_id}"
        )
    if code_pin and suffix != ".py":
        raise Phase3H5TwelveRingInterfaceError(
            f"code source pin must name a .py file: {pin_id}"
        )
    if Path(value).is_absolute() or value != expected_path:
        raise Phase3H5TwelveRingInterfaceError(
            f"source pin canonical path changed: {pin_id}"
        )
    return _safe_path(value, f"source pin {pin_id}")


def _scientific_view(spec: Mapping[str, Any]) -> dict[str, Any]:
    view = deepcopy(dict(spec))
    view["status"] = "REGISTRATION_STATE_NORMALIZED"
    for key in tuple(view["source_pins"]):
        if key.endswith("_sha256"):
            view["source_pins"][key] = "SOURCE_PIN_NORMALIZED"
    for row in view["function_inputs"]:
        row.update(
            {
                "ready": False,
                "stream_producer_spec_raw_sha256": "REGISTRATION_NORMALIZED",
                "stream_artifact_path": "REGISTRATION_NORMALIZED",
                "stream_artifact_sha256": "REGISTRATION_NORMALIZED",
                "exact_function_artifact_path": "REGISTRATION_NORMALIZED",
                "exact_function_artifact_sha256": "REGISTRATION_NORMALIZED",
            }
        )
    view["H5_integrated_hard_gate"].update(
        {
            "ready": False,
            "producer_stage_spec_raw_sha256": "REGISTRATION_NORMALIZED",
            "artifact_path": "REGISTRATION_NORMALIZED",
            "artifact_sha256": "REGISTRATION_NORMALIZED",
        }
    )
    registry = view["formal_promotion_registry"]
    registry.update(
        {
            "registration_state": "REGISTRATION_NORMALIZED",
            "formal_build_authorized": False,
            "fresh_replay_authorized": False,
            "public_zero_write_replay_authorized": False,
            "contract_sha256": "REGISTRATION_NORMALIZED",
            "interface_sha256": "REGISTRATION_NORMALIZED",
            "manifest_sha256": "REGISTRATION_NORMALIZED",
            "clean_replay_sha256": "REGISTRATION_NORMALIZED",
        }
    )
    view["claim_boundary"].update(
        {
            "status": "REGISTRATION_STATE_NORMALIZED",
            "registered_exact_function_and_stream_count": 0,
            "H5_hard_gate_root_ready": False,
            "ordered_ring_function_record_count": 0,
            "interface_registered": False,
            "persistent_artifact_count": 0,
        }
    )
    return view


def scientific_stage_spec_hash(spec: Mapping[str, Any]) -> str:
    return canonical_json_hash(_scientific_view(spec))


def _validate_source_pins(spec: Mapping[str, Any]) -> None:
    pins = _mapping(spec["source_pins"], "source_pins")
    expected_keys = {
        key
        for pin_id in SOURCE_PIN_PATHS
        for key in (f"{pin_id}_path", f"{pin_id}_sha256")
    }
    if set(pins) != expected_keys:
        raise Phase3H5TwelveRingInterfaceError("source pin schema changed")
    for pin_id, expected_path in SOURCE_PIN_PATHS.items():
        path_key = f"{pin_id}_path"
        hash_key = f"{pin_id}_sha256"
        path = _canonical_source_pin_path(
            pins[path_key],
            pin_id=pin_id,
            expected_path=expected_path,
            code_pin=pin_id in SOURCE_CODE_PIN_IDS,
        )
        if _sha256_file(path) != _require_hash(pins[hash_key], hash_key):
            raise Phase3H5TwelveRingInterfaceError(f"stale source pin: {path_key}")
        if pin_id in SOURCE_CODE_PIN_IDS:
            _audit_imports(path)


def _expected_claim(state: str) -> dict[str, Any]:
    if state == "INPUTS_PENDING":
        status, count, gate, rings, registered, persistent = BLOCKED_STATUS, 0, False, 0, False, 0
    elif state == "INPUTS_REGISTERED_DISCOVERY_READY":
        status, count, gate, rings, registered, persistent = DISCOVERY_STATUS, 4, True, 0, False, 0
    elif state == "BUILD_ROOTS_REGISTERED":
        status, count, gate, rings, registered, persistent = BUILD_STATUS, 4, True, 12, False, BUILD_OBJECT_COUNT
    elif state == "FULLY_REGISTERED":
        status, count, gate, rings, registered, persistent = REGISTERED_STATUS, 4, True, 12, True, REGISTERED_OBJECT_COUNT
    else:
        raise Phase3H5TwelveRingInterfaceError("unknown registration state")
    return {
        "status": status,
        "registered_exact_function_and_stream_count": count,
        "H5_hard_gate_root_ready": gate,
        "ordered_ring_function_record_count": rings,
        "all_160_exact_route_residuals_zero": rings == 12,
        "all_3200_function_compositions_exact": rings == 12,
        "exact_stream_terms_used": rings == 12,
        "structural_hash_substitution_used": False,
        "external_target_read": False,
        "known_answer_consumed": False,
        "superseded_root_consumed": False,
        "interface_registered": registered,
        "scientific_full_numerator_certificate": False,
        "persistent_artifact_count": persistent,
    }


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    _exact_keys(
        spec,
        {
            "schema_version", "stage_id", "status", "scope", "source_pins",
            "function_inputs", "H5_integrated_hard_gate", "all_ring_maps",
            "interface_contract", "execution_gate", "formal_artifact_contract",
            "formal_promotion_registry", "claim_boundary",
        },
        "StageSpec",
    )
    if (
        spec["schema_version"] != 1
        or spec["stage_id"] != STAGE_ID
        or spec["scope"] != "registered_exact_function_streams_to_twelve_ring_H6_interface"
    ):
        raise Phase3H5TwelveRingInterfaceError("StageSpec identity changed")
    _validate_source_pins(spec)

    inputs = _sequence(spec["function_inputs"], "function_inputs")
    if len(inputs) != 4:
        raise Phase3H5TwelveRingInterfaceError("function input count changed")
    input_keys = {
        "function_ordinal", "family_id", "ready", "stream_kind",
        "stream_producer_spec_path", "stream_producer_spec_raw_sha256",
        "stream_required_producer_status", "stream_producer_root_key",
        "stream_artifact_path", "stream_artifact_sha256", "stream_artifact_type",
        "exact_function_artifact_path", "exact_function_artifact_sha256",
        "exact_function_artifact_type", "missing_root_id",
    }
    for ordinal, value in enumerate(inputs):
        row = _exact_keys(value, input_keys, f"function input {ordinal}")
        family = FAMILY_ORDER[ordinal]
        if (
            row["function_ordinal"] != ordinal
            or row["family_id"] != family
            or row["stream_kind"]
            != ("rational_function" if family in {"H1", "H2"} else "full_functional_MI")
            or row["stream_artifact_type"] != STREAM_TYPE
            or row["exact_function_artifact_type"] != EXACT_FUNCTION_TYPE
            or not isinstance(row["ready"], bool)
            or not isinstance(row["missing_root_id"], str)
            or not row["missing_root_id"].endswith("_PENDING")
        ):
            raise Phase3H5TwelveRingInterfaceError("function input identity/order changed")
        _safe_path(row["stream_producer_spec_path"], "stream producer spec")
        if row["ready"]:
            for key in (
                "stream_producer_spec_raw_sha256", "stream_artifact_sha256",
                "exact_function_artifact_sha256",
            ):
                _require_hash(row[key], key)
            _safe_path(row["stream_artifact_path"], "stream artifact")
            _safe_path(row["exact_function_artifact_path"], "exact function artifact")

    gate = _exact_keys(
        spec["H5_integrated_hard_gate"],
        {
            "ready", "producer_stage_spec_path", "producer_stage_spec_raw_sha256",
            "required_producer_status", "producer_root_key", "artifact_path",
            "artifact_sha256", "artifact_type", "missing_root_id",
        },
        "H5 integrated hard gate",
    )
    if (
        not isinstance(gate["ready"], bool)
        or gate["required_producer_status"] != h5_gate.REGISTERED_STATUS
        or gate["producer_root_key"] != "formal_promotion_registry.ready_sha256"
        or gate["artifact_type"] != H5_READY_TYPE
        or gate["missing_root_id"] != "H5_INTEGRATED_SYMMETRY_ROUTING_FORMAL_ROOT_PENDING"
    ):
        raise Phase3H5TwelveRingInterfaceError("H5 hard-gate contract changed")
    _safe_path(gate["producer_stage_spec_path"], "H5 producer spec")
    if gate["ready"]:
        _require_hash(gate["producer_stage_spec_raw_sha256"], "H5 producer spec")
        _require_hash(gate["artifact_sha256"], "H5 ready root")
        _safe_path(gate["artifact_path"], "H5 ready artifact")

    maps = _sequence(spec["all_ring_maps"], "all_ring_maps")
    if len(maps) != 12:
        raise Phase3H5TwelveRingInterfaceError("all-ring map count changed")
    for ordinal, value in enumerate(maps):
        row = _exact_keys(
            value,
            {
                "ring_ordinal", "ring_id", "artifact_path", "artifact_sha256",
                "artifact_type", "natural_denominator_basis_sha256",
            },
            f"all-ring map {ordinal}",
        )
        if (
            row["ring_ordinal"] != ordinal
            or row["ring_id"] != RING_ORDER[ordinal]
            or row["artifact_type"] != "FullBasisAllRingRouteSourceMap"
        ):
            raise Phase3H5TwelveRingInterfaceError("all-ring map order changed")
        _require_hash(row["artifact_sha256"], "all-ring map")
        _require_hash(row["natural_denominator_basis_sha256"], "natural denominator")
        _safe_path(row["artifact_path"], "all-ring map")

    contract = _exact_keys(
        spec["interface_contract"],
        {
            "family_order", "ring_basis_order", "ring_count", "route_comparison_count",
            "function_composition_check_count", "coefficient_domain",
            "basis_atom_derivation", "ring_selection_derivation",
            "exact_stream_terms_required", "H5_formal_hard_gate_required",
            "all_ring_map_and_natural_denominator_required", "interface_artifact_type",
            "target_known_answer_superseded_forbidden",
        },
        "interface contract",
    )
    if (
        contract["family_order"] != list(FAMILY_ORDER)
        or contract["ring_basis_order"] != list(RING_ORDER)
        or contract["ring_count"] != 12
        or contract["route_comparison_count"] != 160
        or contract["function_composition_check_count"] != 3200
        or contract["coefficient_domain"] != "Q"
        or contract["basis_atom_derivation"]
        != "namespace_and_vector_component_domain_separated_registered_exact_atom_payload"
        or contract["ring_selection_derivation"]
        != "all_ring_base_to_channel_permutation_matched_to_audited_D5xP_function_record"
        or contract["interface_artifact_type"] != INTERFACE_TYPE
        or any(
            contract[key] is not True
            for key in (
                "exact_stream_terms_required", "H5_formal_hard_gate_required",
                "all_ring_map_and_natural_denominator_required",
                "target_known_answer_superseded_forbidden",
            )
        )
    ):
        raise Phase3H5TwelveRingInterfaceError("interface contract changed")

    execution = _exact_keys(
        spec["execution_gate"],
        {
            "start_method", "worker_count", "child_thread_count",
            "minimum_MemAvailable_bytes", "maximum_SwapUsed_bytes",
            "conflicting_process_tokens", "read_only_inputs",
            "execution_tuning_has_no_effect_on_scientific_payload",
        },
        "execution gate",
    )
    if (
        execution["start_method"] != "serial_read_only_bridge"
        or execution["worker_count"] != 1
        or execution["child_thread_count"] != 1
        or execution["minimum_MemAvailable_bytes"] != 96 * GIB
        or execution["maximum_SwapUsed_bytes"] != 1_048_576
        or not execution["conflicting_process_tokens"]
        or execution["read_only_inputs"] is not True
        or execution["execution_tuning_has_no_effect_on_scientific_payload"] is not True
    ):
        raise Phase3H5TwelveRingInterfaceError("execution gate changed")

    formal = _exact_keys(
        spec["formal_artifact_contract"],
        {
            "artifact_root", "ordered_artifact_types", "build_object_count",
            "persistent_object_count_after_clean", "content_addressed_create_once",
            "build_manifest_root_last", "fresh_replay_separate_process_clean_root_last",
            "registered_public_replay_zero_write", "recursive_inventory_exact",
        },
        "formal artifact contract",
    )
    if (
        formal["artifact_root"]
        != "artifacts/phase3-h5-twelve-ring-function-routing-interface"
        or formal["ordered_artifact_types"]
        != [CONTRACT_TYPE, INTERFACE_TYPE, SEAL_TYPE, BUNDLE_MANIFEST_TYPE, CLEAN_TYPE]
        or formal["build_object_count"] != BUILD_OBJECT_COUNT
        or formal["persistent_object_count_after_clean"] != REGISTERED_OBJECT_COUNT
        or any(
            formal[key] is not True
            for key in (
                "content_addressed_create_once", "build_manifest_root_last",
                "fresh_replay_separate_process_clean_root_last",
                "registered_public_replay_zero_write", "recursive_inventory_exact",
            )
        )
    ):
        raise Phase3H5TwelveRingInterfaceError("formal artifact contract changed")

    registry = _exact_keys(
        spec["formal_promotion_registry"],
        {
            "registration_state", "formal_build_authorized", "fresh_replay_authorized",
            "public_zero_write_replay_authorized", "contract_sha256", "interface_sha256",
            "manifest_sha256", "clean_replay_sha256",
        },
        "formal promotion registry",
    )
    state = registry["registration_state"]
    roots = ("contract_sha256", "interface_sha256", "manifest_sha256")
    if state == "INPUTS_PENDING":
        if any(registry[key] != "PENDING_REGISTERED_INPUTS" for key in roots):
            raise Phase3H5TwelveRingInterfaceError("pending root placeholders changed")
        flags = (False, False, False)
    elif state == "INPUTS_REGISTERED_DISCOVERY_READY":
        if any(registry[key] != "PENDING_NO_STORE_DISCOVERY" for key in roots):
            raise Phase3H5TwelveRingInterfaceError("discovery root placeholders changed")
        flags = (False, False, False)
    elif state == "BUILD_ROOTS_REGISTERED":
        for key in roots:
            _require_hash(registry[key], key)
        flags = (True, False, False)
    elif state == "FULLY_REGISTERED":
        for key in (*roots, "clean_replay_sha256"):
            _require_hash(registry[key], key)
        flags = (False, True, True)
    else:
        raise Phase3H5TwelveRingInterfaceError("unknown registration state")
    if registry["clean_replay_sha256"] == "PENDING_FRESH_REPLAY":
        pass
    elif state != "FULLY_REGISTERED":
        raise Phase3H5TwelveRingInterfaceError("clean replay root state changed")
    actual_flags = (
        registry["formal_build_authorized"], registry["fresh_replay_authorized"],
        registry["public_zero_write_replay_authorized"],
    )
    if actual_flags != flags:
        raise Phase3H5TwelveRingInterfaceError("formal authorization flags changed")
    ready_count = sum(row["ready"] is True for row in inputs)
    gate_ready = gate["ready"] is True
    if state == "INPUTS_PENDING":
        if ready_count != 0 or gate_ready:
            raise Phase3H5TwelveRingInterfaceError("pending state contains promoted inputs")
    elif ready_count != 4 or not gate_ready:
        raise Phase3H5TwelveRingInterfaceError("registered state is missing exact inputs")
    expected_claim = _expected_claim(state)
    if dict(_mapping(spec["claim_boundary"], "claim boundary")) != expected_claim:
        raise Phase3H5TwelveRingInterfaceError("claim boundary disagrees with registration state")
    if spec["status"] != expected_claim["status"]:
        raise Phase3H5TwelveRingInterfaceError("top-level status disagrees with registry")


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    spec = _load_yaml(Path(path))
    validate_stage_spec(spec)
    return spec


def ordered_blockers(spec: Mapping[str, Any]) -> list[dict[str, str]]:
    blockers = [
        {
            "blocker_id": row["missing_root_id"],
            "family_id": row["family_id"],
            "required_artifact_types": f"{EXACT_FUNCTION_TYPE}+{STREAM_TYPE}",
        }
        for row in spec["function_inputs"]
        if row["ready"] is not True
    ]
    gate = spec["H5_integrated_hard_gate"]
    if gate["ready"] is not True:
        blockers.append(
            {
                "blocker_id": gate["missing_root_id"],
                "family_id": "H5",
                "required_artifact_types": H5_READY_TYPE,
            }
        )
    return blockers


def _meminfo() -> tuple[int, int]:
    values: dict[str, int] = {}
    try:
        for line in Path("/proc/meminfo").read_text(encoding="ascii").splitlines():
            key, raw = line.split(":", 1)
            values[key] = int(raw.strip().split()[0]) * 1024
        return values["MemAvailable"], values["SwapTotal"] - values["SwapFree"]
    except (OSError, UnicodeError, ValueError, KeyError) as exc:
        raise Phase3H5TwelveRingInterfaceError(f"cannot inspect Linux memory state: {exc}") from exc


def inspect_resource_gate(spec: Mapping[str, Any]) -> dict[str, Any]:
    execution = spec["execution_gate"]
    available, swap_used = _meminfo()
    conflicts: list[dict[str, Any]] = []
    tokens = execution["conflicting_process_tokens"]
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit() or int(entry.name) == os.getpid():
            continue
        try:
            command = (entry / "cmdline").read_bytes().replace(b"\0", b" ").decode(
                errors="replace"
            )
        except OSError:
            continue
        matches = [token for token in tokens if token in command]
        if matches:
            conflicts.append({"pid": int(entry.name), "matching_tokens": matches})
    return {
        "MemAvailable_bytes": available,
        "minimum_MemAvailable_bytes": execution["minimum_MemAvailable_bytes"],
        "memory_gate_passed": available >= execution["minimum_MemAvailable_bytes"],
        "SwapUsed_bytes": swap_used,
        "maximum_SwapUsed_bytes": execution["maximum_SwapUsed_bytes"],
        "swap_gate_passed": swap_used <= execution["maximum_SwapUsed_bytes"],
        "conflicting_processes": sorted(conflicts, key=lambda row: row["pid"]),
        "conflict_gate_passed": not conflicts,
        "resource_gate_passed": (
            available >= execution["minimum_MemAvailable_bytes"]
            and swap_used <= execution["maximum_SwapUsed_bytes"]
            and not conflicts
        ),
    }


def enforce_resource_gate(spec: Mapping[str, Any]) -> dict[str, Any]:
    result = inspect_resource_gate(spec)
    if not result["resource_gate_passed"]:
        raise Phase3H5TwelveRingInterfaceError(
            "96-GiB/swap/conflicting-process gate failed: "
            + json.dumps(result, sort_keys=True)
        )
    return result


def inspect_readiness(
    *, spec_path: str | Path = DEFAULT_SPEC_PATH, include_resource_probe: bool = False
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    blockers = ordered_blockers(spec)
    output = {
        "stage_id": STAGE_ID,
        "status": spec["status"],
        "ordered_blockers": blockers,
        "blocker_count": len(blockers),
        "registered_exact_function_and_stream_count": 4
        - sum(row["family_id"] != "H5" for row in blockers),
        "H5_hard_gate_root_ready": spec["H5_integrated_hard_gate"]["ready"],
        "interface_artifact_root": None,
        "persistent_write_count": 0,
        "persistent_artifact_count": spec["claim_boundary"]["persistent_artifact_count"],
        "external_target_read": False,
        "known_answer_consumed": False,
        "superseded_root_consumed": False,
        "scientific_stage_spec_sha256": scientific_stage_spec_hash(spec),
    }
    if include_resource_probe:
        output["resource_gate"] = inspect_resource_gate(spec)
    return output


def estimate_resources(*, spec_path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    return {
        "production_only_estimate": True,
        "start_method": "serial_read_only_bridge",
        "worker_count": 1,
        "child_thread_count": 1,
        "required_MemAvailable_GiB": 96,
        "maximum_SwapUsed_MiB": 1,
        "registered_streams_read_only": True,
        "all_ring_maps_read_only": True,
        "heavy_run_executed": False,
        "persistent_write_count": 0,
        "production_authorized": spec["formal_promotion_registry"]["formal_build_authorized"],
    }


def _read_canonical_artifact(path_value: Any, root: str, expected_type: str, label: str) -> dict[str, Any]:
    path = _safe_path(path_value, label)
    try:
        artifact = read_artifact(path, expected_content_hash=root)
    except ArtifactValidationError as exc:
        raise Phase3H5TwelveRingInterfaceError(f"{label} artifact binding failed: {exc}") from exc
    if artifact["artifact_type"] != expected_type:
        raise Phase3H5TwelveRingInterfaceError(f"{label} artifact type changed")
    if path.read_bytes() != canonical_json_bytes(artifact) + b"\n":
        raise Phase3H5TwelveRingInterfaceError(f"{label} artifact bytes are noncanonical")
    return artifact


def _validate_exact_function(artifact: Mapping[str, Any], ordinal: int, family: str) -> None:
    payload = _exact_keys(
        artifact["payload"],
        {
            "schema_version", "status", "function_ordinal", "function_id",
            "canonical_function_basis_sha256", "canonical_exact_function_terms_sha256",
            "epsilon_orders", "scheme_profiles", "exact_full_function",
            "endpoint_samples_only", "ordinary_reducer_singular_endpoint_substitution",
            "physical_plus_i0_compatible", "external_target_read", "benchmark_target_read",
            "known_answer_consumed", "superseded_root_consumed",
        },
        f"{family} exact function payload",
    )
    if (
        payload["schema_version"] != 1
        or payload["status"] != "PHASE3_EXACT_HELICITY_FUNCTION_REGISTERED"
        or payload["function_ordinal"] != ordinal
        or payload["function_id"] != family
        or payload["epsilon_orders"] != [-2, -1, 0]
        or payload["scheme_profiles"] != ["FDH", "HV"]
        or payload["exact_full_function"] is not True
        or payload["endpoint_samples_only"] is not False
        or payload["ordinary_reducer_singular_endpoint_substitution"] is not False
        or payload["physical_plus_i0_compatible"] is not True
        or any(
            payload[key] is not False
            for key in (
                "external_target_read", "benchmark_target_read", "known_answer_consumed",
                "superseded_root_consumed",
            )
        )
    ):
        raise Phase3H5TwelveRingInterfaceError(f"{family} exact function contract failed")
    _require_hash(payload["canonical_function_basis_sha256"], "canonical function basis")
    _require_hash(payload["canonical_exact_function_terms_sha256"], "canonical function terms")


def _frozen_roots(gate_spec: Mapping[str, Any]) -> dict[str, str]:
    frozen = gate_spec["frozen_algebra"]
    return {
        "readiness_route_contract_sha256": frozen["route_contract_sha256"],
        "structural_H5_certificate_sha256": frozen["structural_H5_certificate"]["content_sha256"],
        "graph_color_assembly_sha256": frozen["graph_color_assembly"]["content_sha256"],
        "promoted_Kira_522_table_sha256": frozen["promoted_Kira_522_table"]["content_sha256"],
    }


def _read_registered_inputs(
    spec: Mapping[str, Any]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any], dict[str, Any]]:
    gate_row = spec["H5_integrated_hard_gate"]
    gate_spec_path = _safe_path(gate_row["producer_stage_spec_path"], "H5 producer spec")
    if _sha256_file(gate_spec_path) != gate_row["producer_stage_spec_raw_sha256"]:
        raise Phase3H5TwelveRingInterfaceError("H5 producer StageSpec pin is stale")
    gate_spec = _load_yaml(gate_spec_path)
    if gate_spec.get("status") != gate_row["required_producer_status"]:
        raise Phase3H5TwelveRingInterfaceError("H5 integrated hard gate is not registered")
    if _lookup_dotted(gate_spec, gate_row["producer_root_key"]) != gate_row["artifact_sha256"]:
        raise Phase3H5TwelveRingInterfaceError("H5 ready root-key binding changed")
    gate_artifact = _read_canonical_artifact(
        gate_row["artifact_path"], gate_row["artifact_sha256"], H5_READY_TYPE, "H5 ready"
    )
    ready = _mapping(gate_artifact["payload"], "H5 ready payload")
    if (
        ready.get("route_comparison_count") != ROUTE_COMPARISON_COUNT
        or ready.get("function_composition_check_count") != FUNCTION_COMPOSITION_CHECK_COUNT
        or ready.get("all_160_exact_route_residuals_zero") is not True
        or ready.get("all_3200_function_compositions_exact") is not True
        or ready.get("all_atom_maps_bijective_and_namespace_preserving") is not True
        or ready.get("point_values_used_as_proof") is not False
        or ready.get("structural_roots_used_as_function_equality") is not False
        or ready.get("external_target_or_benchmark_read") is not False
        or ready.get("superseded_root_consumed") is not False
        or ready.get("H5_final_hard_gate_scientifically_passed") is not True
    ):
        raise Phase3H5TwelveRingInterfaceError("H5 ready formal payload changed")

    exact_functions: list[dict[str, Any]] = []
    streams: list[dict[str, Any]] = []
    route_contract = h5_routes.build_routing_contract()
    if canonical_json_hash(route_contract) != gate_spec["frozen_algebra"]["route_contract_sha256"]:
        raise Phase3H5TwelveRingInterfaceError("H5 frozen route contract changed")
    gate_rows = gate_spec["function_stream_inputs"]
    for ordinal, row in enumerate(spec["function_inputs"]):
        family = FAMILY_ORDER[ordinal]
        producer_path = _safe_path(row["stream_producer_spec_path"], f"{family} producer spec")
        if _sha256_file(producer_path) != row["stream_producer_spec_raw_sha256"]:
            raise Phase3H5TwelveRingInterfaceError(f"{family} producer StageSpec pin is stale")
        producer = _load_yaml(producer_path)
        if producer.get("status") != row["stream_required_producer_status"]:
            raise Phase3H5TwelveRingInterfaceError(f"{family} stream producer is not registered")
        if _lookup_dotted(producer, row["stream_producer_root_key"]) != row["stream_artifact_sha256"]:
            raise Phase3H5TwelveRingInterfaceError(f"{family} stream producer root changed")
        stream = _read_canonical_artifact(
            row["stream_artifact_path"], row["stream_artifact_sha256"], STREAM_TYPE,
            f"{family} stream",
        )
        exact = _read_canonical_artifact(
            row["exact_function_artifact_path"], row["exact_function_artifact_sha256"],
            EXACT_FUNCTION_TYPE, f"{family} exact function",
        )
        _validate_exact_function(exact, ordinal, family)
        if stream["content_hash"] not in exact["upstream_hashes"]:
            raise Phase3H5TwelveRingInterfaceError(
                f"{family} exact-function root lacks registered stream lineage"
            )
        gate_input = gate_rows[ordinal]
        if (
            gate_input["family_id"] != family
            or gate_input["ready"] is not True
            or gate_input["function_artifact_sha256"] != stream["content_hash"]
        ):
            raise Phase3H5TwelveRingInterfaceError(
                f"{family} stream is not the one registered by the H5 hard gate"
            )
        try:
            h5_gate.audit_family_stream(
                stream,
                family_id=family,
                stream_kind=row["stream_kind"],
                required_producer_status=row["stream_required_producer_status"],
                route_contract=route_contract,
                frozen_algebra_roots=_frozen_roots(gate_spec),
            )
        except h5_gate.Phase3H5IntegratedRoutingError as exc:
            raise Phase3H5TwelveRingInterfaceError(
                f"{family} exact stream audit failed: {exc}"
            ) from exc
        exact_functions.append(exact)
        streams.append(stream)
    return exact_functions, streams, gate_artifact, route_contract


def _read_ring_maps(spec: Mapping[str, Any]) -> list[dict[str, Any]]:
    output = []
    for ordinal, row in enumerate(spec["all_ring_maps"]):
        artifact = _read_canonical_artifact(
            row["artifact_path"], row["artifact_sha256"], row["artifact_type"],
            f"all-ring map {ordinal}",
        )
        payload = _mapping(artifact["payload"], f"all-ring map {ordinal} payload")
        permutation = payload.get("base_to_channel_permutation")
        if (
            payload.get("schema_version") != 1
            or payload.get("ring_id") != row["ring_id"]
            or not isinstance(permutation, list)
            or sorted(permutation) != [1, 2, 3, 4, 5]
            or payload.get("natural_denominator_basis_sha256")
            != row["natural_denominator_basis_sha256"]
            or canonical_json_hash(payload.get("natural_denominator_basis"))
            != row["natural_denominator_basis_sha256"]
            or payload.get("Kira_known_numerator_or_benchmark_consumed") is not False
            or payload.get("Q_lift_particular_or_kernel_coefficients_consumed") is not False
        ):
            raise Phase3H5TwelveRingInterfaceError(f"all-ring map contract failed: {row['ring_id']}")
        output.append(artifact)
    return output


def _parse_fraction(value: Any, label: str) -> Fraction:
    row = _exact_keys(value, {"numerator", "denominator"}, label)
    numerator, denominator = row["numerator"], row["denominator"]
    if (
        not isinstance(numerator, int) or isinstance(numerator, bool)
        or not isinstance(denominator, int) or isinstance(denominator, bool)
        or numerator == 0 or denominator <= 0
    ):
        raise Phase3H5TwelveRingInterfaceError(f"{label} is not a nonzero rational")
    fraction = Fraction(numerator, denominator)
    if fraction.numerator != numerator or fraction.denominator != denominator:
        raise Phase3H5TwelveRingInterfaceError(f"{label} is not canonical")
    return fraction


def derive_interface_payload(
    exact_functions: Sequence[Mapping[str, Any]],
    streams: Sequence[Mapping[str, Any]],
    gate_artifact: Mapping[str, Any],
    route_contract: Mapping[str, Any],
    ring_maps: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Derive twelve records from exact sparse terms and stored ring permutations."""

    if len(exact_functions) != 4 or len(streams) != 4 or len(ring_maps) != 12:
        raise Phase3H5TwelveRingInterfaceError("registered input cardinality changed")
    stream_by_family = {
        family: _mapping(streams[index]["payload"], f"{family} stream payload")
        for index, family in enumerate(FAMILY_ORDER)
    }
    atom_by_family: dict[str, dict[str, Mapping[str, Any]]] = {}
    function_by_family: dict[str, dict[tuple[str, str], Mapping[str, Any]]] = {}
    for family in FAMILY_ORDER:
        payload = stream_by_family[family]
        atoms = _sequence(payload["atoms"], f"{family} atoms")
        atom_by_family[family] = {str(row["atom_id"]): _mapping(row, "atom") for row in atoms}
        functions = _sequence(payload["functions"], f"{family} functions")
        function_by_family[family] = {
            (str(row["seed_profile_id"]), str(row["transformation_id"])): _mapping(row, "function")
            for row in functions
        }

    seed_records = _sequence(route_contract["seed_records"], "route seed records")
    if [row["seed_profile_id"] for row in seed_records] != list(h5_gate.SEED_PROFILE_ORDER):
        raise Phase3H5TwelveRingInterfaceError("route seed profile order changed")
    route_records = _sequence(route_contract["route_records"], "route records")
    candidates: dict[tuple[tuple[int, ...], str], list[Mapping[str, Any]]] = {}
    for raw in route_records:
        row = _mapping(raw, "route record")
        if row["parity_power"] == 0:
            key = (tuple(row["output_helicities"]), str(row["output_sheet"]))
            candidates.setdefault(key, []).append(row)
    family_index = {family: index for index, family in enumerate(FAMILY_ORDER)}
    transform_index = {
        transformation: index for index, transformation in enumerate(h5_gate.TRANSFORMATION_ORDER)
    }
    for rows in candidates.values():
        rows.sort(key=lambda row: (family_index[row["family_id"]], transform_index[row["transformation_id"]]))

    raw_records: list[dict[str, Any]] = []
    basis_atoms: set[str] = set()
    for ordinal, ring_map in enumerate(ring_maps):
        payload = _mapping(ring_map["payload"], "ring map payload")
        permutation = [int(value) - 1 for value in payload["base_to_channel_permutation"]]
        terms: dict[str, Fraction] = {}
        selections: list[dict[str, Any]] = []
        for component in seed_records:
            component_id = str(component["seed_profile_id"])
            input_word = tuple(component["helicities"])
            output_word = tuple(input_word[index] for index in permutation)
            key = (output_word, str(component["sheet"]))
            if key not in candidates or not candidates[key]:
                raise Phase3H5TwelveRingInterfaceError(
                    f"ring permutation left the registered H1--H4 orbit: {RING_ORDER[ordinal]}"
                )
            route = candidates[key][0]
            source_family = str(route["family_id"])
            function_key = (str(route["seed_profile_id"]), str(route["transformation_id"]))
            try:
                function = function_by_family[source_family][function_key]
            except KeyError as exc:
                raise Phase3H5TwelveRingInterfaceError("audited routed function is absent") from exc
            if (
                function["output_helicities"] != list(output_word)
                or function["output_sheet"] != component["sheet"]
                or function["terms_sha256"] != canonical_json_hash(function["terms"])
            ):
                raise Phase3H5TwelveRingInterfaceError("routed function metadata changed")
            selected_term_roots: list[str] = []
            for term in _sequence(function["terms"], "exact function terms"):
                term = _exact_keys(term, {"atom_id", "coefficient"}, "exact function term")
                atom_id = str(term["atom_id"])
                if atom_id not in atom_by_family[source_family]:
                    raise Phase3H5TwelveRingInterfaceError("function term escaped its atom namespace")
                atom = atom_by_family[source_family][atom_id]
                if not atom_id.startswith(source_family + "::"):
                    raise Phase3H5TwelveRingInterfaceError("atom namespace changed")
                atom_payload_hash = _require_hash(atom["canonical_payload_sha256"], "atom payload")
                if atom_payload_hash != canonical_json_hash(atom["canonical_payload"]):
                    raise Phase3H5TwelveRingInterfaceError("atom payload hash changed")
                basis_atom = canonical_json_hash(
                    {
                        "schema_version": 1,
                        "vector_component_id": component_id,
                        "source_family_id": source_family,
                        "source_seed_profile_id": route["seed_profile_id"],
                        "source_atom_id": atom_id,
                        "source_atom_payload_sha256": atom_payload_hash,
                    }
                )
                coefficient = _parse_fraction(term["coefficient"], "exact coefficient")
                terms[basis_atom] = terms.get(basis_atom, Fraction(0)) + coefficient
                selected_term_roots.append(
                    canonical_json_hash(
                        {
                            "basis_atom": basis_atom,
                            "numerator": coefficient.numerator,
                            "denominator": coefficient.denominator,
                        }
                    )
                )
            selections.append(
                {
                    "vector_component_id": component_id,
                    "input_helicities": list(input_word),
                    "ring_permuted_helicities": list(output_word),
                    "source_family_id": source_family,
                    "source_seed_profile_id": route["seed_profile_id"],
                    "transformation_id": route["transformation_id"],
                    "leg_permutation": route["leg_permutation"],
                    "loop_orientation": route["loop_orientation"],
                    "loop_shift_coefficients_mod_momentum_conservation": route[
                        "loop_shift_coefficients_mod_momentum_conservation"
                    ],
                    "selected_exact_term_roots": selected_term_roots,
                }
            )
        terms = {atom: coefficient for atom, coefficient in terms.items() if coefficient}
        if not terms:
            raise Phase3H5TwelveRingInterfaceError("derived ring function is empty")
        basis_atoms.update(terms)
        exact_term_records = [
            {
                "function_atom_sha256": atom,
                "coefficient_numerator": coefficient.numerator,
                "coefficient_denominator": coefficient.denominator,
            }
            for atom, coefficient in terms.items()
        ]
        term_root = canonical_json_hash(sorted(exact_term_records, key=lambda row: row["function_atom_sha256"]))
        denominator_root = payload["natural_denominator_basis_sha256"]
        map_root = ring_map["content_hash"]
        affine_root = canonical_json_hash(
            {
                "ring_id": RING_ORDER[ordinal], "all_ring_route_map_sha256": map_root,
                "base_to_channel_permutation": payload["base_to_channel_permutation"],
                "selected_affine_routes": [
                    {
                        key: selection[key]
                        for key in (
                            "vector_component_id", "source_family_id", "transformation_id",
                            "leg_permutation", "loop_orientation",
                            "loop_shift_coefficients_mod_momentum_conservation",
                        )
                    }
                    for selection in selections
                ],
            }
        )
        parity_root = canonical_json_hash(
            {
                "ring_id": RING_ORDER[ordinal], "H5_ready_sha256": gate_artifact["content_hash"],
                "selected_profile_routes": [
                    {
                        key: selection[key]
                        for key in (
                            "vector_component_id", "input_helicities", "ring_permuted_helicities",
                            "source_family_id", "source_seed_profile_id", "transformation_id",
                        )
                    }
                    for selection in selections
                ],
            }
        )
        scheme_root = canonical_json_hash(
            {
                "ring_id": RING_ORDER[ordinal], "scheme_profiles": ["FDH", "HV"],
                "ordered_exact_function_roots": [row["content_hash"] for row in exact_functions],
                "canonical_exact_terms_sha256": term_root,
            }
        )
        physical_root = canonical_json_hash(
            {
                "ring_id": RING_ORDER[ordinal],
                "natural_denominator_basis_sha256": denominator_root,
                "feynman_prescription": "+i0",
                "all_exact_functions_physical_plus_i0_compatible": all(
                    row["payload"]["physical_plus_i0_compatible"] is True
                    for row in exact_functions
                ),
                "selected_exact_term_roots": [
                    root for selection in selections for root in selection["selected_exact_term_roots"]
                ],
            }
        )
        raw_records.append(
            {
                "ring_ordinal": ordinal,
                "ring_id": RING_ORDER[ordinal],
                "terms": terms,
                "canonical_function_terms_sha256": term_root,
                "affine_u_lineage_sha256": affine_root,
                "parity_lineage_sha256": parity_root,
                "scheme_lineage_sha256": scheme_root,
                "physical_branch_lineage_sha256": physical_root,
            }
        )

    basis = sorted(basis_atoms)
    basis_index = {atom: index for index, atom in enumerate(basis)}
    records: list[dict[str, Any]] = []
    for raw in raw_records:
        term_records = [
            {
                "function_atom_sha256": atom,
                "coefficient_numerator": coefficient.numerator,
                "coefficient_denominator": coefficient.denominator,
            }
            for atom, coefficient in sorted(raw["terms"].items(), key=lambda pair: basis_index[pair[0]])
        ]
        if canonical_json_hash(term_records) != raw["canonical_function_terms_sha256"]:
            raise Phase3H5TwelveRingInterfaceError("canonical ring term order/hash changed")
        records.append(
            {
                "ring_ordinal": raw["ring_ordinal"],
                "ring_id": raw["ring_id"],
                "canonical_function_terms": term_records,
                "canonical_function_terms_sha256": raw["canonical_function_terms_sha256"],
                "affine_u_lineage_sha256": raw["affine_u_lineage_sha256"],
                "parity_lineage_sha256": raw["parity_lineage_sha256"],
                "scheme_lineage_sha256": raw["scheme_lineage_sha256"],
                "physical_branch_lineage_sha256": raw["physical_branch_lineage_sha256"],
            }
        )
    return {
        "schema_version": 1,
        "status": REGISTERED_STATUS,
        "ordered_exact_function_roots": [row["content_hash"] for row in exact_functions],
        "canonical_function_basis_order": basis,
        "canonical_function_basis_sha256": canonical_json_hash(basis),
        "ordered_ring_function_records": records,
        "ring_count": 12,
        "route_comparison_count": 160,
        "function_composition_check_count": 3200,
        "all_exact_route_residuals_zero": True,
        "all_function_compositions_exact": True,
        "affine_u_lineage_complete": True,
        "parity_lineage_complete": True,
        "scheme_lineage_complete": True,
        "physical_branch_lineage_complete": True,
        "external_target_read": False,
        "known_answer_consumed": False,
        "superseded_root_consumed": False,
    }


def _snapshot(paths: Sequence[Path]) -> dict[str, tuple[int, int, int, str]]:
    output = {}
    for path in sorted(set(paths)):
        stat = path.stat()
        output[str(path)] = (stat.st_size, stat.st_mtime_ns, stat.st_ino, _sha256_file(path))
    return output


def _input_paths(spec: Mapping[str, Any]) -> list[Path]:
    paths = [_safe_path(row["artifact_path"], "all-ring map") for row in spec["all_ring_maps"]]
    paths.extend(_safe_path(value, key) for key, value in spec["source_pins"].items() if key.endswith("_path"))
    for row in spec["function_inputs"]:
        if row["ready"]:
            paths.extend(
                (
                    _safe_path(row["stream_producer_spec_path"], "stream producer spec"),
                    _safe_path(row["stream_artifact_path"], "stream artifact"),
                    _safe_path(row["exact_function_artifact_path"], "exact function artifact"),
                )
            )
    gate = spec["H5_integrated_hard_gate"]
    if gate["ready"]:
        paths.extend(
            (
                _safe_path(gate["producer_stage_spec_path"], "H5 producer spec"),
                _safe_path(gate["artifact_path"], "H5 ready artifact"),
            )
        )
    return paths


def build_formal_artifacts(
    spec: Mapping[str, Any], payload: Mapping[str, Any], *, process_id: int | None = None
) -> tuple[dict[str, dict[str, Any]], dict[str, Any], dict[str, Any]]:
    science_hash = scientific_stage_spec_hash(spec)
    exact_roots = list(payload["ordered_exact_function_roots"])
    stream_roots = [row["stream_artifact_sha256"] for row in spec["function_inputs"]]
    gate_root = spec["H5_integrated_hard_gate"]["artifact_sha256"]
    map_roots = [row["artifact_sha256"] for row in spec["all_ring_maps"]]
    contract = make_artifact(
        artifact_type=CONTRACT_TYPE,
        spec_hash=science_hash,
        payload={
            "stage_id": STAGE_ID,
            "family_order": list(FAMILY_ORDER),
            "ring_basis_order": list(RING_ORDER),
            "coefficient_domain": "Q",
            "exact_function_roots": exact_roots,
            "exact_function_stream_roots": stream_roots,
            "H5_integrated_hard_gate_sha256": gate_root,
            "all_ring_route_map_sha256s": map_roots,
            "exact_stream_terms_required": True,
            "structural_hash_substitution_forbidden": True,
            "target_known_answer_superseded_forbidden": True,
        },
    )
    interface = make_artifact(
        artifact_type=INTERFACE_TYPE,
        spec_hash=science_hash,
        payload=dict(payload),
        upstream_hashes=[*exact_roots, *stream_roots, gate_root, *map_roots, contract["content_hash"]],
    )
    seal = make_artifact(
        artifact_type=SEAL_TYPE,
        spec_hash=science_hash,
        payload={
            "interface_path": f"{INTERFACE_TYPE}/{interface['content_hash']}.json",
            "interface_sha256": interface["content_hash"],
            "ordered_exact_function_roots": exact_roots,
            "exact_external_lineage_is_carried_by_interface_upstream_hashes": True,
        },
        upstream_hashes=[contract["content_hash"]],
    )
    members = {
        f"{CONTRACT_TYPE}/{contract['content_hash']}.json": contract,
        f"{INTERFACE_TYPE}/{interface['content_hash']}.json": interface,
        f"{SEAL_TYPE}/{seal['content_hash']}.json": seal,
    }
    manifest_members = {
        f"{CONTRACT_TYPE}/{contract['content_hash']}.json": contract,
        f"{SEAL_TYPE}/{seal['content_hash']}.json": seal,
    }
    manifest = make_bundle_manifest(
        manifest_members,
        spec_hash=science_hash,
        root_hashes=[seal["content_hash"]],
        metadata={"build_process_id": process_id if process_id is not None else os.getpid()},
    )
    verify_bundle_manifest(manifest, manifest_members)
    clean = make_artifact(
        artifact_type=CLEAN_TYPE,
        spec_hash=science_hash,
        payload={
            "manifest_sha256": manifest["content_hash"],
            "interface_sha256": interface["content_hash"],
            "fresh_exact_stream_science_recomputed": True,
            "fresh_manifest_identical": True,
            "build_prefix_bytes_sizes_mtimes_inodes_unchanged": True,
            "fresh_replay_executed_in_different_process": True,
            "registered_public_replay_zero_write": True,
            "external_target_read": False,
            "known_answer_consumed": False,
            "superseded_root_consumed": False,
        },
        upstream_hashes=[manifest["content_hash"]],
        metadata={"fresh_replay_process_id": os.getpid()},
    )
    return members, manifest, clean


def _root_map(
    members: Mapping[str, Mapping[str, Any]], manifest: Mapping[str, Any], clean: Mapping[str, Any]
) -> dict[str, str]:
    typed = {artifact["artifact_type"]: artifact for artifact in members.values()}
    return {
        "contract_sha256": typed[CONTRACT_TYPE]["content_hash"],
        "interface_sha256": typed[INTERFACE_TYPE]["content_hash"],
        "manifest_sha256": manifest["content_hash"],
        "clean_replay_sha256": clean["content_hash"],
    }


def run_no_store(
    *, spec_path: str | Path = DEFAULT_SPEC_PATH, enforce_resources: bool = True
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    blockers = ordered_blockers(spec)
    if blockers:
        return {
            **inspect_readiness(spec_path=spec_path),
            "formal_root_discovery_executed": False,
            "formal_roots": None,
            "interface_artifact_root": None,
            "persistent_write_count": 0,
        }
    if enforce_resources:
        enforce_resource_gate(spec)
    paths = _input_paths(spec)
    before = _snapshot(paths)
    exact, streams, gate, route_contract = _read_registered_inputs(spec)
    maps = _read_ring_maps(spec)
    payload = derive_interface_payload(exact, streams, gate, route_contract, maps)
    members, manifest, clean = build_formal_artifacts(spec, payload)
    if _snapshot(paths) != before:
        raise Phase3H5TwelveRingInterfaceError("read-only inputs changed during no-store derivation")
    roots = _root_map(members, manifest, clean)
    return {
        "status": spec["status"],
        "formal_root_discovery_executed": True,
        "formal_roots": roots,
        "interface_artifact_root": roots["interface_sha256"],
        "ordered_exact_function_roots": payload["ordered_exact_function_roots"],
        "canonical_function_basis_sha256": payload["canonical_function_basis_sha256"],
        "ordered_ring_function_record_count": 12,
        "route_comparison_count": 160,
        "function_composition_check_count": 3200,
        "external_target_read": False,
        "known_answer_consumed": False,
        "superseded_root_consumed": False,
        "persistent_write_count": 0,
    }


def _artifact_path(root: Path, artifact: Mapping[str, Any]) -> Path:
    return root / artifact["artifact_type"] / f"{artifact['content_hash']}.json"


def _bytes(artifact: Mapping[str, Any]) -> bytes:
    verify_artifact(artifact)
    return json.dumps(artifact, ensure_ascii=False, allow_nan=False, indent=2, sort_keys=True).encode() + b"\n"


def _write_once(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("xb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
    except FileExistsError as exc:
        raise Phase3H5TwelveRingInterfaceError(f"create-once conflict: {path}") from exc


def _tree_snapshot(root: Path) -> dict[str, tuple[str, int, int, int]]:
    if not root.exists():
        return {}
    output = {}
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        raw = path.read_bytes()
        stat = path.stat()
        output[path.relative_to(root).as_posix()] = (
            sha256(raw).hexdigest(), len(raw), stat.st_mtime_ns, stat.st_ino
        )
    return output


def _assert_registered_roots(
    spec: Mapping[str, Any], members: Mapping[str, Mapping[str, Any]],
    manifest: Mapping[str, Any], clean: Mapping[str, Any], *, require_clean: bool
) -> None:
    roots = _root_map(members, manifest, clean)
    registry = spec["formal_promotion_registry"]
    for key in ("contract_sha256", "interface_sha256", "manifest_sha256"):
        if registry[key] != roots[key]:
            raise Phase3H5TwelveRingInterfaceError(f"registered formal root mismatch: {key}")
    if require_clean and registry["clean_replay_sha256"] != roots["clean_replay_sha256"]:
        raise Phase3H5TwelveRingInterfaceError("registered clean replay root mismatch")


def _verify_tree(
    root: Path, members: Mapping[str, Mapping[str, Any]], manifest: Mapping[str, Any],
    clean: Mapping[str, Any] | None,
) -> dict[str, tuple[str, int, int, int]]:
    try:
        verification = verify_bundle_manifest(
            _artifact_path(root, manifest), bundle_root=root,
            expected_manifest_hash=manifest["content_hash"],
        )
    except BundleValidationError as exc:
        raise Phase3H5TwelveRingInterfaceError(f"formal bundle verification failed: {exc}") from exc
    if verification.artifact_count != 2:
        raise Phase3H5TwelveRingInterfaceError("formal member count changed")
    expected_interface = next(
        artifact for artifact in members.values() if artifact["artifact_type"] == INTERFACE_TYPE
    )
    interface_path = _artifact_path(root, expected_interface)
    try:
        stored_interface = read_artifact(
            interface_path, expected_content_hash=expected_interface["content_hash"]
        )
    except ArtifactValidationError as exc:
        raise Phase3H5TwelveRingInterfaceError(
            f"sealed H6 interface artifact changed: {exc}"
        ) from exc
    if stored_interface != expected_interface or interface_path.read_bytes() != _bytes(
        expected_interface
    ):
        raise Phase3H5TwelveRingInterfaceError("sealed H6 interface bytes changed")
    expected_seal = next(
        artifact for artifact in members.values() if artifact["artifact_type"] == SEAL_TYPE
    )
    if expected_seal["payload"] != {
        "interface_path": interface_path.relative_to(root).as_posix(),
        "interface_sha256": expected_interface["content_hash"],
        "ordered_exact_function_roots": expected_interface["payload"][
            "ordered_exact_function_roots"
        ],
        "exact_external_lineage_is_carried_by_interface_upstream_hashes": True,
    }:
        raise Phase3H5TwelveRingInterfaceError("interface manifest seal changed")
    expected = set(members) | {f"{BUNDLE_MANIFEST_TYPE}/{manifest['content_hash']}.json"}
    if clean is not None:
        expected.add(f"{CLEAN_TYPE}/{clean['content_hash']}.json")
    snapshot = _tree_snapshot(root)
    if set(snapshot) != expected:
        raise Phase3H5TwelveRingInterfaceError("formal recursive inventory changed")
    manifest_mtime = _artifact_path(root, manifest).stat().st_mtime_ns
    if any((root / path).stat().st_mtime_ns > manifest_mtime for path in members):
        raise Phase3H5TwelveRingInterfaceError("manifest is not build-root-last")
    if clean is not None:
        clean_path = _artifact_path(root, clean)
        loaded = read_artifact(clean_path, expected_content_hash=clean["content_hash"])
        if loaded["artifact_type"] != CLEAN_TYPE or loaded["upstream_hashes"] != [manifest["content_hash"]]:
            raise Phase3H5TwelveRingInterfaceError("clean replay dependency changed")
        if clean_path.stat().st_mtime_ns < manifest_mtime:
            raise Phase3H5TwelveRingInterfaceError("clean replay is not root-last")
    return snapshot


@dataclass(frozen=True, slots=True)
class ReplayResult:
    status: str
    interface_sha256: str
    manifest_sha256: str
    clean_replay_sha256: str | None
    file_count: int
    write_count: int
    ring_record_count: int
    route_comparison_count: int
    function_composition_check_count: int


def _recompute(spec: Mapping[str, Any]) -> tuple[dict[str, dict[str, Any]], dict[str, Any], dict[str, Any]]:
    enforce_resource_gate(spec)
    paths = _input_paths(spec)
    before = _snapshot(paths)
    exact, streams, gate, route_contract = _read_registered_inputs(spec)
    payload = derive_interface_payload(exact, streams, gate, route_contract, _read_ring_maps(spec))
    result = build_formal_artifacts(spec, payload)
    if _snapshot(paths) != before:
        raise Phase3H5TwelveRingInterfaceError("read-only inputs changed")
    return result


def build_registered(
    *, output_root: str | Path = DEFAULT_OUTPUT_ROOT, spec_path: str | Path = DEFAULT_SPEC_PATH
) -> ReplayResult:
    spec = load_stage_spec(spec_path)
    registry = spec["formal_promotion_registry"]
    if registry["registration_state"] != "BUILD_ROOTS_REGISTERED" or registry["formal_build_authorized"] is not True:
        raise Phase3H5TwelveRingInterfaceError("formal build is not registered or authorized")
    root = Path(output_root)
    if _tree_snapshot(root):
        raise Phase3H5TwelveRingInterfaceError("formal build requires an empty artifact root")
    members, manifest, clean = _recompute(spec)
    _assert_registered_roots(spec, members, manifest, clean, require_clean=False)
    for path, artifact in members.items():
        _write_once(root / path, _bytes(artifact))
    manifest = dict(manifest)
    manifest["metadata"] = {"build_process_id": os.getpid()}
    _write_once(_artifact_path(root, manifest), _bytes(manifest))
    _verify_tree(root, members, manifest, None)
    roots = _root_map(members, manifest, clean)
    return ReplayResult(BUILD_STATUS, roots["interface_sha256"], roots["manifest_sha256"], None, 4, 4, 12, 160, 3200)


def append_fresh_clean_replay(
    *, output_root: str | Path = DEFAULT_OUTPUT_ROOT, spec_path: str | Path = DEFAULT_SPEC_PATH
) -> ReplayResult:
    spec = load_stage_spec(spec_path)
    registry = spec["formal_promotion_registry"]
    if registry["registration_state"] != "FULLY_REGISTERED" or registry["fresh_replay_authorized"] is not True:
        raise Phase3H5TwelveRingInterfaceError("fresh replay is not registered or authorized")
    root = Path(output_root)
    stored_manifest = read_artifact(
        root / BUNDLE_MANIFEST_TYPE / f"{registry['manifest_sha256']}.json",
        expected_content_hash=registry["manifest_sha256"],
    )
    build_pid = _mapping(stored_manifest.get("metadata"), "manifest metadata").get("build_process_id")
    if type(build_pid) is not int or build_pid <= 0 or build_pid == os.getpid():
        raise Phase3H5TwelveRingInterfaceError("fresh replay must use a different process")
    members, manifest, clean = _recompute(spec)
    if manifest["content_hash"] != stored_manifest["content_hash"]:
        raise Phase3H5TwelveRingInterfaceError("fresh science changed the manifest root")
    _assert_registered_roots(spec, members, manifest, clean, require_clean=True)
    before = _verify_tree(root, members, stored_manifest, None)
    clean = dict(clean)
    clean["metadata"] = {"fresh_replay_process_id": os.getpid()}
    _write_once(_artifact_path(root, clean), _bytes(clean))
    _verify_tree(root, members, stored_manifest, clean)
    if any(before[path] != _tree_snapshot(root)[path] for path in before):
        raise Phase3H5TwelveRingInterfaceError("build prefix changed during fresh replay")
    roots = _root_map(members, manifest, clean)
    return ReplayResult(REGISTERED_STATUS, roots["interface_sha256"], roots["manifest_sha256"], roots["clean_replay_sha256"], 5, 1, 12, 160, 3200)


def public_zero_write_replay(
    *, output_root: str | Path = DEFAULT_OUTPUT_ROOT, spec_path: str | Path = DEFAULT_SPEC_PATH
) -> ReplayResult:
    spec = load_stage_spec(spec_path)
    registry = spec["formal_promotion_registry"]
    if registry["registration_state"] != "FULLY_REGISTERED" or registry["public_zero_write_replay_authorized"] is not True:
        raise Phase3H5TwelveRingInterfaceError("public zero-write replay is not registered")
    root = Path(output_root)
    before = _tree_snapshot(root)
    members, manifest, clean = _recompute(spec)
    _assert_registered_roots(spec, members, manifest, clean, require_clean=True)
    verified = _verify_tree(root, members, manifest, clean)
    after = _tree_snapshot(root)
    if before != verified or verified != after:
        raise Phase3H5TwelveRingInterfaceError("registered public replay was not zero-write")
    roots = _root_map(members, manifest, clean)
    return ReplayResult(REGISTERED_STATUS, roots["interface_sha256"], roots["manifest_sha256"], roots["clean_replay_sha256"], 5, 0, 12, 160, 3200)


__all__ = [
    "BLOCKED_STATUS", "BUILD_OBJECT_COUNT", "BUILD_STATUS", "CLEAN_TYPE", "CONTRACT_TYPE",
    "DEFAULT_OUTPUT_ROOT", "DEFAULT_SPEC_PATH", "DISCOVERY_STATUS", "EXACT_FUNCTION_TYPE",
    "FAMILY_ORDER", "FUNCTION_COMPOSITION_CHECK_COUNT", "H5_READY_TYPE", "INTERFACE_TYPE",
    "Phase3H5TwelveRingInterfaceError", "REGISTERED_OBJECT_COUNT", "REGISTERED_STATUS", "SEAL_TYPE",
    "RING_ORDER", "ROUTE_COMPARISON_COUNT", "ReplayResult", "STAGE_ID", "STREAM_TYPE",
    "append_fresh_clean_replay", "build_formal_artifacts", "build_registered",
    "derive_interface_payload", "enforce_resource_gate", "estimate_resources",
    "inspect_readiness", "inspect_resource_gate", "load_stage_spec", "ordered_blockers",
    "public_zero_write_replay", "run_no_store", "scientific_stage_spec_hash",
    "validate_stage_spec",
]
