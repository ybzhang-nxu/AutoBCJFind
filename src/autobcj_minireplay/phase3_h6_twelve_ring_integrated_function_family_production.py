"""Produce the twelve integrated ring functions consumed by the H6 hard gate.

The stage joins the registered coefficient-free all-ring routing, global
dictionary, promoted symbolic 522->11-MI table, helicity-independent P_LSZ
graph projector, future exact H1--H4 functions, and a future H5 routing
interface.  Its formal output types and payload keys are the direct input
contract of :mod:`phase3_h6_full_color_amplitude_hard_gate_production`.

The checked-in spec is fail-closed: future function/routing/functional-lineage
roots are pending, formal writes are unauthorized, and no output root exists.
"""

from __future__ import annotations

import ast
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
import json
import multiprocessing
import os
from pathlib import Path
import sys
import tempfile
from typing import Any, Callable, Mapping, Sequence

import yaml

from . import phase3_h6_full_color_amplitude_hard_gate_production as h6_consumer
from . import phase3_h6_subleading_trace_full_color_successor as h6_readiness
from .artifact_dag import (
    BUNDLE_MANIFEST_TYPE,
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    make_bundle_manifest,
    read_artifact,
    verify_artifact,
    verify_bundle_manifest,
)


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = (
    ROOT / "specs/phase3_h6_twelve_ring_integrated_function_family_production_5pt.yaml"
)
DEFAULT_ARTIFACT_ROOT = (
    ROOT / "artifacts/phase3-h6-twelve-ring-integrated-function-family-production"
)

STAGE_ID = "5pt-phase3-h6-twelve-ring-integrated-function-family-production-v1"
BLOCKED_STATUS = "BLOCKED_ON_H1_H4_EXACT_FUNCTION_H5_ROUTING_AND_POST_IBP_LINEAGE_ROOTS"
REGISTERED_STATUS = "PHASE3_H6_TWELVE_RING_INTEGRATED_FUNCTION_FAMILY_REGISTERED"
PROOF_STATUS = "PHASE3_H6_TWELVE_RING_INTEGRATED_FUNCTION_NO_STORE_VERIFIED"
READY_STATUS = "PHASE3_H6_TWELVE_RING_INTEGRATED_FUNCTION_FAMILY_READY"

EXACT_FUNCTION_TYPE = "Phase3ExactHelicityFunction"
H5_INTERFACE_TYPE = "Phase3H5TwelveRingFunctionRoutingInterface"
LINEAGE_TYPE = "Phase3TwelveRingPostIBPFunctionalLineage"
CONTRACT_TYPE = "Phase3H6TwelveRingIntegratedFunctionProductionContract"
FUNCTION_TYPE = h6_consumer.RING_FUNCTION_TYPE
FUNCTION_FAMILY_TYPE = h6_consumer.FUNCTION_FAMILY_TYPE
ROUTE_TYPE = h6_consumer.RING_ROUTE_TYPE
LEDGER_TYPE = h6_consumer.GLOBAL_ROUTE_TYPE
READY_TYPE = "Phase3H6TwelveRingIntegratedFunctionProductionReady"
CLEAN_TYPE = "Phase3H6TwelveRingIntegratedFunctionProductionCleanReplay"

FUNCTION_IDS = ("H1", "H2", "H3", "H4")
RING_COUNT = 12
SOURCE_COUNT = 522
SYMBOLIC_ZERO_COUNT = 296
ORDINARY_SOURCE_COUNT = 226
MASTER_COUNT = 11
REGULAR_GRAPH_COUNT = 31
FORMAL_EXTERNAL_GRAPH_COUNT = 25
GRAPH_COUNT = 297
TRACE_COUNT = 22
GIB = 1 << 30

CONFLICT_PROCESS_TOKENS = (
    "build_phase3_h1_h2_current_formula_rational_function_theorem.py",
    "build_stage_s",
    "build_phase3_h3_h4_finite_candidate_assembly.py",
    "build_phase3_h3_h4_mixed_sign_target_extension.py",
    "build_phase3_h6_twelve_ring_integrated_function_family_production.py",
    "build_phase3_h6_full_color_amplitude_hard_gate_production.py",
)

FORBIDDEN_IMPORTS = (
    "autobcj_minireplay.bdk_adjacent_mhv_target",
    "autobcj_minireplay.bdk_nonadjacent_mhv_target",
    "autobcj_minireplay.phase3_h1_h2_bdk_chart_target",
    "autobcj_minireplay.all_plus_benchmark",
    "autobcj_minireplay.single_minus_bdk_target",
)
FORBIDDEN_PATH_TOKENS = (
    "superseded",
    "known-answer",
    "known_answer",
    "benchmark",
    "target-root",
)
SOURCE_PIN_PATHS = {
    "module": "src/autobcj_minireplay/phase3_h6_twelve_ring_integrated_function_family_production.py",
    "script": "scripts/build_phase3_h6_twelve_ring_integrated_function_family_production.py",
    "test": "tests/test_phase3_h6_twelve_ring_integrated_function_family_production.py",
    "documentation": "docs/PHASE3_H6_TWELVE_RING_INTEGRATED_FUNCTION_FAMILY_PRODUCTION.md",
    "artifact_dag": "src/autobcj_minireplay/artifact_dag.py",
    "H6_readiness_module": "src/autobcj_minireplay/phase3_h6_subleading_trace_full_color_successor.py",
    "H6_readiness_spec": "specs/phase3_h6_subleading_trace_full_color_successor_5pt.yaml",
    "H6_consumer_module": "src/autobcj_minireplay/phase3_h6_full_color_amplitude_hard_gate_production.py",
    "H6_consumer_spec": "specs/phase3_h6_full_color_amplitude_hard_gate_production_5pt.yaml",
    "dictionary_module": "src/autobcj_minireplay/full_basis_all_ring_physical_descriptor_dictionary_extension_promotion.py",
    "dictionary_spec": "specs/full_basis_all_ring_physical_descriptor_dictionary_extension_promotion_5pt.yaml",
    "all_ring_module": "src/autobcj_minireplay/full_basis_all_ring_regular_integrand_map.py",
    "all_ring_spec": "specs/full_basis_all_ring_regular_integrand_map_5pt.yaml",
    "Kira_module": "src/autobcj_minireplay/phase4_symbolic_dynamic_kira_522_inventory_extension_promotion.py",
    "Kira_spec": "specs/phase4_symbolic_dynamic_kira_522_inventory_extension_promotion_5pt.yaml",
    "P_LSZ_module": "src/autobcj_minireplay/stage_s_lsz_zero_tree_projection.py",
    "P_LSZ_spec": "specs/stage_s_lsz_zero_tree_projection_5pt.yaml",
}
SOURCE_CODE_PIN_IDS = frozenset(
    pin_id for pin_id, path in SOURCE_PIN_PATHS.items() if path.endswith(".py")
)


class Phase3H6TwelveRingProductionError(RuntimeError):
    """An upstream, channel, consumer-schema, resource, or formal gate failed."""


class _UniqueKeySafeLoader(yaml.SafeLoader):
    pass


def _construct_unique_mapping(
    loader: _UniqueKeySafeLoader, node: yaml.MappingNode, deep: bool = False
) -> dict[Any, Any]:
    loader.flatten_mapping(node)
    output: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in output:
            raise Phase3H6TwelveRingProductionError(
                f"duplicate YAML key at line {key_node.start_mark.line + 1}: {key!r}"
            )
        output[key] = loader.construct_object(value_node, deep=deep)
    return output


_UniqueKeySafeLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_unique_mapping
)


def _load_yaml_unique(path: Path) -> dict[str, Any]:
    try:
        value = yaml.load(path.read_text(encoding="utf-8"), Loader=_UniqueKeySafeLoader)
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise Phase3H6TwelveRingProductionError(f"cannot read StageSpec {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise Phase3H6TwelveRingProductionError("StageSpec must be a mapping")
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
        raise Phase3H6TwelveRingProductionError(f"invalid {label} hash")
    return value


def _exact_keys(value: Any, expected: Sequence[str], label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or set(value) != set(expected):
        raise Phase3H6TwelveRingProductionError(f"{label} keys changed")
    return value


def _resolve_path(value: Any) -> Path:
    path = Path(str(value))
    return path if path.is_absolute() else ROOT / path


def _reject_path(path: Path, label: str) -> None:
    lowered = path.as_posix().lower()
    if any(token in lowered for token in FORBIDDEN_PATH_TOKENS):
        raise Phase3H6TwelveRingProductionError(f"forbidden {label} path: {path}")


def _audit_imports(path: Path) -> None:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except (OSError, UnicodeError, SyntaxError) as exc:
        raise Phase3H6TwelveRingProductionError(f"cannot audit imports in {path}") from exc
    imports: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if module:
                imports.add(module)
            imports.update(f"{module}.{alias.name}".strip(".") for alias in node.names)
        elif isinstance(node, ast.Dict):
            literal_keys = [
                key.value
                for key in node.keys
                if isinstance(key, ast.Constant) and isinstance(key.value, str)
            ]
            duplicates = sorted(
                {key for key in literal_keys if literal_keys.count(key) > 1}
            )
            if duplicates:
                raise Phase3H6TwelveRingProductionError(
                    f"duplicate Python dict literal keys in {path}: {duplicates}"
                )
    for forbidden in FORBIDDEN_IMPORTS:
        suffix = forbidden.rsplit(".", 1)[-1]
        if any(
            name == forbidden
            or name.startswith(forbidden + ".")
            or name == suffix
            or name.endswith("." + suffix)
            for name in imports
        ):
            raise Phase3H6TwelveRingProductionError(f"forbidden target import: {forbidden}")


def _canonical_source_pin_path(
    value: Any, *, pin_id: str, expected_path: str, code_pin: bool
) -> Path:
    if not isinstance(value, str):
        raise Phase3H6TwelveRingProductionError(
            f"source pin path must be repository-relative text: {pin_id}"
        )
    normalized_parts = tuple(
        part.casefold() for part in value.replace("\\", "/").split("/") if part
    )
    suffix = Path(value).suffix.casefold()
    if "__pycache__" in normalized_parts or suffix in {".pyc", ".pyo"}:
        raise Phase3H6TwelveRingProductionError(
            f"compiled source pin path is forbidden: {pin_id}"
        )
    if code_pin and suffix != ".py":
        raise Phase3H6TwelveRingProductionError(
            f"code source pin must name a .py file: {pin_id}"
        )
    if Path(value).is_absolute() or value != expected_path:
        raise Phase3H6TwelveRingProductionError(
            f"source pin canonical path changed: {pin_id}"
        )
    path = (ROOT / expected_path).resolve(strict=True)
    if not path.is_relative_to(ROOT.resolve()):
        raise Phase3H6TwelveRingProductionError(
            f"source pin escaped repository: {pin_id}"
        )
    return path


def _ring_order() -> list[str]:
    spec, _raw, _science = h6_readiness.load_spec()
    return list(spec["color_hard_gate_contract"]["ring_basis_order"])


def _normalize_future_input_registration(row: Mapping[str, Any]) -> None:
    """Normalize registration location/state while preserving scientific identity."""

    mutable = row
    if "ready" in mutable:
        mutable["ready"] = False
    for key in tuple(mutable):
        if (
            key == "artifact_path"
            or key.endswith("producer_spec_path")
            or key.endswith("producer_stage_spec_path")
            or key.endswith("producer_spec_raw_sha256")
            or key.endswith("producer_stage_spec_raw_sha256")
        ):
            mutable[key] = "REGISTRATION_NORMALIZED"


def _scientific_spec_view(spec: Mapping[str, Any]) -> dict[str, Any]:
    view = deepcopy(dict(spec))
    view["status"] = "REGISTRATION_STATE_NORMALIZED"
    for key in tuple(view["source_pins"]):
        if key.endswith("_sha256"):
            view["source_pins"][key] = "SOURCE_PIN_NORMALIZED"
    future = view["future_input_registry"]
    for row in future["exact_function_roots"]:
        _normalize_future_input_registration(row)
    _normalize_future_input_registration(future["H5_twelve_ring_routing_interface"])
    _normalize_future_input_registration(future["post_IBP_functional_lineage"])
    view["execution"]["worker_count"] = 0
    registry = view["formal_promotion_registry"]
    registry.update(
        {
            "promotion_authorized": False,
            "formal_replay_authorized": False,
            "contract_sha256": "REGISTRATION_NORMALIZED",
            "ordered_function_sha256s": ["REGISTRATION_NORMALIZED"] * RING_COUNT,
            "function_family_sha256": "REGISTRATION_NORMALIZED",
            "ordered_route_sha256s": ["REGISTRATION_NORMALIZED"] * RING_COUNT,
            "route_ledger_sha256": "REGISTRATION_NORMALIZED",
            "ready_sha256": "REGISTRATION_NORMALIZED",
            "manifest_sha256": "REGISTRATION_NORMALIZED",
            "clean_replay_sha256": "REGISTRATION_NORMALIZED",
        }
    )
    claim = view["claim_boundary"]
    claim.update(
        {
            "status": "REGISTRATION_STATE_NORMALIZED",
            "exact_function_root_count_ready": 0,
            "H5_twelve_ring_interface_ready": False,
            "post_IBP_functional_lineage_ready": False,
            "integrated_ring_function_count": 0,
            "post_IBP_route_count": 0,
            "aggregate_family_ready": False,
            "aggregate_route_ledger_ready": False,
            "H6_consumer_26_blocker_slots_satisfied": False,
            "registered_formal_production": False,
            "persistent_artifact_count": 0,
        }
    )
    return view


def _input_row(value: Any, expected_type: str, label: str) -> Mapping[str, Any]:
    row = _exact_keys(
        value, ("ready", "artifact_path", "artifact_sha256", "artifact_type"), label
    )
    if row["artifact_type"] != expected_type or not isinstance(row["ready"], bool):
        raise Phase3H6TwelveRingProductionError(f"{label} type/readiness changed")
    if row["ready"]:
        _require_hash(row["artifact_sha256"], label)
        _reject_path(_resolve_path(row["artifact_path"]), label)
    return row


def _validate_spec(spec: Mapping[str, Any]) -> None:
    _exact_keys(
        spec,
        (
            "schema_version",
            "stage_id",
            "status",
            "scope",
            "source_pins",
            "registered_upstreams",
            "future_input_registry",
            "production_contract",
            "execution",
            "formal_artifact_contract",
            "formal_promotion_registry",
            "claim_boundary",
        ),
        "top-level twelve-ring StageSpec",
    )
    status = spec.get("status")
    if (
        spec.get("schema_version") != 1
        or spec.get("stage_id") != STAGE_ID
        or status not in {BLOCKED_STATUS, REGISTERED_STATUS}
        or spec.get("scope")
        != "twelve_channel_natural_denominator_522_to_11MI_integrated_function_and_postIBP_routes"
    ):
        raise Phase3H6TwelveRingProductionError("stage identity changed")
    pins = spec["source_pins"]
    if not isinstance(pins, Mapping):
        raise Phase3H6TwelveRingProductionError("source pins must be a mapping")
    expected_pin_keys = {
        key
        for pin_id in SOURCE_PIN_PATHS
        for key in (f"{pin_id}_path", f"{pin_id}_sha256")
    }
    if set(pins) != expected_pin_keys:
        raise Phase3H6TwelveRingProductionError("source pin schema changed")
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
            raise Phase3H6TwelveRingProductionError(f"source pin changed: {path_key}")
        if pin_id in SOURCE_CODE_PIN_IDS:
            _audit_imports(path)

    upstreams = _exact_keys(
        spec["registered_upstreams"],
        ("dictionary", "all_ring_map", "Kira_522", "P_LSZ", "H6_structural"),
        "registered upstreams",
    )
    dictionary = _exact_keys(
        upstreams["dictionary"],
        (
            "promotion_path",
            "promotion_sha256",
            "promotion_type",
            "clean_path",
            "clean_sha256",
            "clean_type",
            "required_status",
        ),
        "dictionary upstream",
    )
    all_ring = _exact_keys(
        upstreams["all_ring_map"],
        (
            "certificate_path",
            "certificate_sha256",
            "certificate_type",
            "clean_path",
            "clean_sha256",
            "clean_type",
            "ordered_channel_maps",
        ),
        "all-ring upstream",
    )
    Kira = _exact_keys(
        upstreams["Kira_522"],
        (
            "READY_path",
            "READY_sha256",
            "READY_type",
            "table_path",
            "table_sha256",
            "table_type",
            "clean_path",
            "clean_sha256",
            "clean_type",
        ),
        "Kira upstream",
    )
    plsz = _exact_keys(
        upstreams["P_LSZ"],
        (
            "graph_audit_path",
            "graph_audit_sha256",
            "graph_audit_type",
            "certificate_path",
            "certificate_sha256",
            "certificate_type",
            "clean_path",
            "clean_sha256",
            "clean_type",
        ),
        "P_LSZ upstream",
    )
    structural = _exact_keys(
        upstreams["H6_structural"],
        (
            "readiness_spec_path",
            "structural_bundle_sha256",
            "H6_contract_sha256",
            "color_projection_sha256",
        ),
        "H6 structural upstream",
    )
    for row, keys in (
        (dictionary, ("promotion_sha256", "clean_sha256")),
        (all_ring, ("certificate_sha256", "clean_sha256")),
        (Kira, ("READY_sha256", "table_sha256", "clean_sha256")),
        (plsz, ("graph_audit_sha256", "certificate_sha256", "clean_sha256")),
        (structural, ("structural_bundle_sha256", "H6_contract_sha256", "color_projection_sha256")),
    ):
        for key in keys:
            _require_hash(row[key], key)
    maps = all_ring["ordered_channel_maps"]
    ring_order = _ring_order()
    if not isinstance(maps, list) or len(maps) != RING_COUNT:
        raise Phase3H6TwelveRingProductionError("channel map count changed")
    for ordinal, value in enumerate(maps):
        row = _exact_keys(
            value,
            (
                "ring_ordinal",
                "ring_id",
                "path",
                "content_sha256",
                "artifact_type",
                "natural_denominator_basis_sha256",
            ),
            f"channel map {ordinal}",
        )
        if (
            row["ring_ordinal"] != ordinal
            or row["ring_id"] != ring_order[ordinal]
            or row["artifact_type"] != "FullBasisAllRingRouteSourceMap"
        ):
            raise Phase3H6TwelveRingProductionError("channel map order changed")
        _require_hash(row["content_sha256"], "channel map")
        _require_hash(row["natural_denominator_basis_sha256"], "natural denominator")

    future = _exact_keys(
        spec["future_input_registry"],
        ("exact_function_roots", "H5_twelve_ring_routing_interface", "post_IBP_functional_lineage"),
        "future input registry",
    )
    functions = future["exact_function_roots"]
    if not isinstance(functions, list) or len(functions) != 4:
        raise Phase3H6TwelveRingProductionError("exact function input count changed")
    for ordinal, value in enumerate(functions):
        row = _exact_keys(
            value,
            (
                "function_ordinal",
                "function_id",
                "ready",
                "artifact_path",
                "artifact_sha256",
                "artifact_type",
            ),
            f"function input {ordinal}",
        )
        if (
            row["function_ordinal"] != ordinal
            or row["function_id"] != FUNCTION_IDS[ordinal]
            or row["artifact_type"] != EXACT_FUNCTION_TYPE
            or not isinstance(row["ready"], bool)
        ):
            raise Phase3H6TwelveRingProductionError("function input order changed")
        if row["ready"]:
            _require_hash(row["artifact_sha256"], "function input")
            _reject_path(_resolve_path(row["artifact_path"]), "function input")
    _input_row(future["H5_twelve_ring_routing_interface"], H5_INTERFACE_TYPE, "H5 interface")
    _input_row(future["post_IBP_functional_lineage"], LINEAGE_TYPE, "functional lineage")

    contract = _exact_keys(
        spec["production_contract"],
        (
            "ring_count",
            "ring_basis_order",
            "channel_natural_denominator_required",
            "source_count",
            "symbolic_zero_count",
            "ordinary_source_count",
            "master_count",
            "regular_graph_count_per_ring",
            "formal_external_graph_count_per_ring",
            "P_LSZ_applied_before_helicity_scalarization",
            "formal_external_graphs_not_called_scaleless_or_IBP_zero",
            "affine_u_lineage_required",
            "parity_lineage_required",
            "scheme_profiles",
            "physical_branch_lineage_required",
            "function_artifact_type",
            "route_artifact_type",
            "function_family_artifact_type",
            "route_ledger_artifact_type",
            "H6_consumer_blocker_slot_count",
            "target_known_answer_superseded_forbidden",
        ),
        "production contract",
    )
    if (
        contract["ring_count"] != RING_COUNT
        or contract["ring_basis_order"] != ring_order
        or contract["source_count"] != SOURCE_COUNT
        or contract["symbolic_zero_count"] != SYMBOLIC_ZERO_COUNT
        or contract["ordinary_source_count"] != ORDINARY_SOURCE_COUNT
        or contract["master_count"] != MASTER_COUNT
        or contract["regular_graph_count_per_ring"] != REGULAR_GRAPH_COUNT
        or contract["formal_external_graph_count_per_ring"] != FORMAL_EXTERNAL_GRAPH_COUNT
        or contract["scheme_profiles"] != ["FDH", "HV"]
        or contract["function_artifact_type"] != FUNCTION_TYPE
        or contract["route_artifact_type"] != ROUTE_TYPE
        or contract["function_family_artifact_type"] != FUNCTION_FAMILY_TYPE
        or contract["route_ledger_artifact_type"] != LEDGER_TYPE
        or contract["H6_consumer_blocker_slot_count"] != 26
        or any(
            contract[key] is not True
            for key in (
                "channel_natural_denominator_required",
                "P_LSZ_applied_before_helicity_scalarization",
                "formal_external_graphs_not_called_scaleless_or_IBP_zero",
                "affine_u_lineage_required",
                "parity_lineage_required",
                "physical_branch_lineage_required",
                "target_known_answer_superseded_forbidden",
            )
        )
    ):
        raise Phase3H6TwelveRingProductionError("production contract changed")

    execution = _exact_keys(
        spec["execution"],
        (
            "process_start_method",
            "worker_count",
            "parallel_partition",
            "read_only_upstream_cache",
            "minimum_mem_available_gib",
            "maximum_swap_used_bytes",
            "conflicting_command_tokens",
            "execution_tuning_has_no_effect_on_scientific_payload",
        ),
        "execution",
    )
    if (
        execution["process_start_method"] != "fork"
        or not isinstance(execution["worker_count"], int)
        or not 1 <= execution["worker_count"] <= RING_COUNT
        or execution["parallel_partition"] != "one_immutable_ring_routing_lineage_pair_per_worker"
        or execution["read_only_upstream_cache"] is not True
        or execution["minimum_mem_available_gib"] != 96
        or execution["maximum_swap_used_bytes"] != 1_048_576
        or tuple(execution["conflicting_command_tokens"]) != CONFLICT_PROCESS_TOKENS
        or execution["execution_tuning_has_no_effect_on_scientific_payload"] is not True
    ):
        raise Phase3H6TwelveRingProductionError("execution contract changed")

    formal = _exact_keys(
        spec["formal_artifact_contract"],
        (
            "artifact_root",
            "ordered_artifact_types",
            "function_object_count",
            "route_object_count",
            "build_object_count",
            "persistent_object_count_after_clean",
            "content_addressed_create_once",
            "build_manifest_root_last",
            "clean_replay_separate_fresh_run_root_last",
            "registered_public_replay_zero_write",
            "recursive_inventory_exact",
        ),
        "formal contract",
    )
    if (
        formal["artifact_root"]
        != "artifacts/phase3-h6-twelve-ring-integrated-function-family-production"
        or formal["ordered_artifact_types"]
        != [
            CONTRACT_TYPE,
            FUNCTION_TYPE,
            FUNCTION_FAMILY_TYPE,
            ROUTE_TYPE,
            LEDGER_TYPE,
            READY_TYPE,
            BUNDLE_MANIFEST_TYPE,
            CLEAN_TYPE,
        ]
        or formal["function_object_count"] != 12
        or formal["route_object_count"] != 12
        or formal["build_object_count"] != 29
        or formal["persistent_object_count_after_clean"] != 30
        or any(
            formal[key] is not True
            for key in (
                "content_addressed_create_once",
                "build_manifest_root_last",
                "clean_replay_separate_fresh_run_root_last",
                "registered_public_replay_zero_write",
                "recursive_inventory_exact",
            )
        )
    ):
        raise Phase3H6TwelveRingProductionError("formal contract changed")

    formal_registry = _exact_keys(
        spec["formal_promotion_registry"],
        (
            "promotion_authorized",
            "formal_replay_authorized",
            "contract_sha256",
            "ordered_function_sha256s",
            "function_family_sha256",
            "ordered_route_sha256s",
            "route_ledger_sha256",
            "ready_sha256",
            "manifest_sha256",
            "clean_replay_sha256",
        ),
        "formal registry",
    )
    if (
        not isinstance(formal_registry["promotion_authorized"], bool)
        or not isinstance(formal_registry["formal_replay_authorized"], bool)
        or not isinstance(formal_registry["ordered_function_sha256s"], list)
        or len(formal_registry["ordered_function_sha256s"]) != 12
        or not isinstance(formal_registry["ordered_route_sha256s"], list)
        or len(formal_registry["ordered_route_sha256s"]) != 12
    ):
        raise Phase3H6TwelveRingProductionError("formal registry shape changed")

    claim = _exact_keys(
        spec["claim_boundary"],
        (
            "status",
            "registered_dictionary_READY",
            "all_ring_coefficient_free_map_ready",
            "Kira_522_to_11MI_ready",
            "P_LSZ_graph_separation_ready",
            "exact_function_root_count_ready",
            "H5_twelve_ring_interface_ready",
            "post_IBP_functional_lineage_ready",
            "integrated_ring_function_count",
            "post_IBP_route_count",
            "aggregate_family_ready",
            "aggregate_route_ledger_ready",
            "H6_consumer_26_blocker_slots_satisfied",
            "formal_external_graphs_called_scaleless_or_IBP_zero",
            "external_target_read",
            "known_answer_consumed",
            "superseded_root_consumed",
            "registered_formal_production",
            "scientific_full_numerator_certificate",
            "persistent_artifact_count",
        ),
        "claim boundary",
    )
    function_ready_count = sum(bool(row["ready"]) for row in functions)
    if (
        claim["status"] != status
        or claim["registered_dictionary_READY"] is not True
        or claim["all_ring_coefficient_free_map_ready"] is not True
        or claim["Kira_522_to_11MI_ready"] is not True
        or claim["P_LSZ_graph_separation_ready"] is not True
        or claim["exact_function_root_count_ready"] != function_ready_count
        or any(
            claim[key] is not False
            for key in (
                "formal_external_graphs_called_scaleless_or_IBP_zero",
                "external_target_read",
                "known_answer_consumed",
                "superseded_root_consumed",
                "scientific_full_numerator_certificate",
            )
        )
    ):
        raise Phase3H6TwelveRingProductionError("claim boundary changed")
    all_ready = (
        function_ready_count == 4
        and future["H5_twelve_ring_routing_interface"]["ready"]
        and future["post_IBP_functional_lineage"]["ready"]
    )
    completed = (
        "H5_twelve_ring_interface_ready",
        "post_IBP_functional_lineage_ready",
        "aggregate_family_ready",
        "aggregate_route_ledger_ready",
        "H6_consumer_26_blocker_slots_satisfied",
        "registered_formal_production",
    )
    if status == REGISTERED_STATUS:
        if (
            not all_ready
            or not all(claim[key] is True for key in completed)
            or claim["integrated_ring_function_count"] != 12
            or claim["post_IBP_route_count"] != 12
            or formal_registry["promotion_authorized"] is not True
            or formal_registry["formal_replay_authorized"] is not True
            or claim["persistent_artifact_count"] != 30
        ):
            raise Phase3H6TwelveRingProductionError("registered claim incomplete")
        for key in (
            "contract_sha256",
            "function_family_sha256",
            "route_ledger_sha256",
            "ready_sha256",
            "manifest_sha256",
        ):
            _require_hash(formal_registry[key], f"registered {key}")
        for key in ("ordered_function_sha256s", "ordered_route_sha256s"):
            for value in formal_registry[key]:
                _require_hash(value, key)
        if formal_registry["clean_replay_sha256"] != "DRAFT_PENDING_REPLAY":
            _require_hash(formal_registry["clean_replay_sha256"], "clean replay")
    else:
        if (
            all_ready
            or any(claim[key] is not False for key in completed)
            or claim["integrated_ring_function_count"] != 0
            or claim["post_IBP_route_count"] != 0
            or formal_registry["promotion_authorized"]
            or formal_registry["formal_replay_authorized"]
            or formal_registry["contract_sha256"] != "DRAFT_PENDING_BUILD"
            or formal_registry["ordered_function_sha256s"]
            != ["DRAFT_PENDING_BUILD"] * 12
            or formal_registry["function_family_sha256"] != "DRAFT_PENDING_BUILD"
            or formal_registry["ordered_route_sha256s"] != ["DRAFT_PENDING_BUILD"] * 12
            or formal_registry["route_ledger_sha256"] != "DRAFT_PENDING_BUILD"
            or formal_registry["ready_sha256"] != "DRAFT_PENDING_BUILD"
            or formal_registry["manifest_sha256"] != "DRAFT_PENDING_BUILD"
            or formal_registry["clean_replay_sha256"] != "DRAFT_PENDING_REPLAY"
            or claim["persistent_artifact_count"] != 0
        ):
            raise Phase3H6TwelveRingProductionError("blocked claim overreach")


def load_spec(
    spec_path: Path = DEFAULT_SPEC_PATH,
) -> tuple[dict[str, Any], str, str]:
    spec = _load_yaml_unique(spec_path)
    _validate_spec(spec)
    raw_hash = _sha256_file(spec_path)
    science_hash = canonical_json_hash(_scientific_spec_view(spec))
    return spec, raw_hash, science_hash


def _source_audit(spec: Mapping[str, Any], *, registered: bool) -> list[dict[str, str]]:
    output = []
    for path_key in sorted(key for key in spec["source_pins"] if key.endswith("_path")):
        hash_key = path_key.removesuffix("_path") + "_sha256"
        path = _resolve_path(spec["source_pins"][path_key]).resolve(strict=True)
        actual = _sha256_file(path)
        expected = spec["source_pins"][hash_key]
        if registered and expected == "DRAFT":
            raise Phase3H6TwelveRingProductionError(f"unfrozen source: {path_key}")
        if expected != "DRAFT" and actual != expected:
            raise Phase3H6TwelveRingProductionError(f"source pin changed: {path_key}")
        if path.suffix == ".py":
            _audit_imports(path)
        output.append({"path": str(path), "file_sha256": actual})
    return output


def _read_artifact_row(path_value: Any, expected_hash: str, expected_type: str, label: str) -> dict[str, Any]:
    raw = _resolve_path(path_value)
    if raw.is_symlink():
        raise Phase3H6TwelveRingProductionError(f"{label} path is symlink")
    path = raw.resolve(strict=True)
    artifact = read_artifact(path, expected_content_hash=expected_hash)
    if artifact["artifact_type"] != expected_type:
        raise Phase3H6TwelveRingProductionError(f"{label} type changed")
    return artifact


def _audit_registered_upstreams(spec: Mapping[str, Any], *, deep: bool) -> dict[str, Any]:
    rows = spec["registered_upstreams"]
    dictionary = rows["dictionary"]
    promotion = _read_artifact_row(
        dictionary["promotion_path"], dictionary["promotion_sha256"],
        dictionary["promotion_type"], "dictionary promotion"
    )
    dictionary_clean = _read_artifact_row(
        dictionary["clean_path"], dictionary["clean_sha256"], dictionary["clean_type"],
        "dictionary clean"
    )
    if (
        promotion["payload"].get("status") != dictionary["required_status"]
        or promotion["payload"].get("extension_ready_for_downstream") is not True
        or dictionary_clean["payload"].get("promotion_sha256") != promotion["content_hash"]
    ):
        raise Phase3H6TwelveRingProductionError("dictionary READY lineage changed")

    all_ring = rows["all_ring_map"]
    map_certificate = _read_artifact_row(
        all_ring["certificate_path"], all_ring["certificate_sha256"],
        all_ring["certificate_type"], "all-ring certificate"
    )
    map_clean = _read_artifact_row(
        all_ring["clean_path"], all_ring["clean_sha256"], all_ring["clean_type"],
        "all-ring clean"
    )
    expected_map_roots = [row["content_sha256"] for row in all_ring["ordered_channel_maps"]]
    if (
        map_certificate["payload"].get("channel_map_sha256s") != expected_map_roots
        or map_certificate["payload"].get("all_channel_maps_and_unions_replayable") is not True
        or map_clean["payload"].get("certificate_sha256") != map_certificate["content_hash"]
        or map_clean["payload"].get("channel_map_replay_count") != 12
    ):
        raise Phase3H6TwelveRingProductionError("all-ring structural lineage changed")

    Kira = rows["Kira_522"]
    Kira_ready = _read_artifact_row(
        Kira["READY_path"], Kira["READY_sha256"], Kira["READY_type"], "Kira READY"
    )
    Kira_clean = _read_artifact_row(
        Kira["clean_path"], Kira["clean_sha256"], Kira["clean_type"], "Kira clean"
    )
    audit = Kira_ready["payload"].get("live_source_audit", {})
    if (
        Kira_ready["payload"].get("status")
        != "PHASE4_SYMBOLIC_DYNAMIC_KIRA_522_INVENTORY_EXTENSION_PROMOTED_READY"
        or audit.get("source_count") != 522
        or audit.get("symbolic_zero_count") != 296
        or audit.get("ordinary_nonzero_count") != 226
        or audit.get("master_count") != 11
        or Kira_ready["payload"].get("source_table_sha256") != Kira["table_sha256"]
        or Kira_clean["payload"].get("READY_sha256") != Kira_ready["content_hash"]
    ):
        raise Phase3H6TwelveRingProductionError("Kira 522 READY changed")

    plsz = rows["P_LSZ"]
    graph_audit = _read_artifact_row(
        plsz["graph_audit_path"], plsz["graph_audit_sha256"], plsz["graph_audit_type"],
        "P_LSZ graph audit"
    )
    plsz_certificate = _read_artifact_row(
        plsz["certificate_path"], plsz["certificate_sha256"], plsz["certificate_type"],
        "P_LSZ certificate"
    )
    plsz_clean = _read_artifact_row(
        plsz["clean_path"], plsz["clean_sha256"], plsz["clean_type"], "P_LSZ clean"
    )
    gp = graph_audit["payload"]
    if (
        gp.get("P_LSZ_domain_dimension") != 56
        or gp.get("P_LSZ_rank") != 31
        or gp.get("P_LSZ_kernel_dimension") != 25
        or gp.get("P_LSZ_is_applied_before_helicity_scalarization") is not True
        or gp.get("every_formal_graph_is_in_P_LSZ_kernel") is not True
        or gp.get("every_regular_graph_is_retained_by_P_LSZ") is not True
        or gp.get("formal_external_bubbles_called_scaleless_IBP_or_integration_zero")
        is not False
        or plsz_certificate["payload"].get("graph_kernel_audit_sha256")
        != graph_audit["content_hash"]
        or plsz_clean["payload"].get("certificate_sha256")
        != plsz_certificate["content_hash"]
    ):
        raise Phase3H6TwelveRingProductionError("P_LSZ graph separation changed")

    structural_spec_path = _resolve_path(rows["H6_structural"]["readiness_spec_path"])
    structural_spec, _raw, _science = h6_readiness.load_spec(structural_spec_path)
    structural = h6_readiness.audit_registered_structural_color(structural_spec)
    expected_structural = rows["H6_structural"]
    if (
        structural.payload["structural_bundle_sha256"]
        != expected_structural["structural_bundle_sha256"]
        or structural.payload["H6_structural_contract_sha256"]
        != expected_structural["H6_contract_sha256"]
        or structural.payload["color_projection_certificate_sha256"]
        != expected_structural["color_projection_sha256"]
    ):
        raise Phase3H6TwelveRingProductionError("H6 structural roots changed")

    channel_maps = None
    Kira_table = None
    if deep:
        channel_maps = []
        for row in all_ring["ordered_channel_maps"]:
            artifact = _read_artifact_row(
                row["path"], row["content_sha256"], row["artifact_type"], row["ring_id"]
            )
            payload = artifact["payload"]
            if (
                payload.get("ring_id") != row["ring_id"]
                or payload.get("natural_denominator_basis_sha256")
                != row["natural_denominator_basis_sha256"]
                or payload.get("channel_class_counts", {}).get("REGULAR_RETAINED") != 31
                or payload.get("channel_class_counts", {}).get("FORMAL_EXTERNAL_BUBBLE_RETAINED")
                != 25
            ):
                raise Phase3H6TwelveRingProductionError(
                    f"natural channel map changed: {row['ring_id']}"
                )
            channel_maps.append(artifact)
        Kira_table = _read_artifact_row(
            Kira["table_path"], Kira["table_sha256"], Kira["table_type"], "Kira table"
        )
        table_payload = Kira_table["payload"]
        if (
            len(table_payload.get("rows", [])) != 522
            or len(table_payload.get("bases", {}).get("shifted_master_ids", [])) != 11
            or table_payload.get("reuse_boundary", {}).get("exact_522_inventory_required")
            is not True
        ):
            raise Phase3H6TwelveRingProductionError("Kira table cardinality changed")
    core = {
        "dictionary_promotion_sha256": promotion["content_hash"],
        "dictionary_clean_sha256": dictionary_clean["content_hash"],
        "all_ring_map_sha256": map_certificate["content_hash"],
        "all_ring_clean_sha256": map_clean["content_hash"],
        "ordered_channel_map_sha256s": expected_map_roots,
        "Kira_522_READY_sha256": Kira_ready["content_hash"],
        "Kira_522_table_sha256": Kira["table_sha256"],
        "Kira_522_clean_sha256": Kira_clean["content_hash"],
        "P_LSZ_graph_audit_sha256": graph_audit["content_hash"],
        "P_LSZ_certificate_sha256": plsz_certificate["content_hash"],
        "P_LSZ_clean_sha256": plsz_clean["content_hash"],
        "H6_structural_bundle_sha256": structural.payload["structural_bundle_sha256"],
        "H6_contract_sha256": structural.payload["H6_structural_contract_sha256"],
        "color_projection_sha256": structural.payload["color_projection_certificate_sha256"],
        "registered_upstream_science_only_not_integrated_amplitude": True,
    }
    return {
        **core,
        "registered_upstream_audit_sha256": canonical_json_hash(core),
        "channel_maps": channel_maps,
        "Kira_table": Kira_table,
        "structural": structural,
        "structural_spec": structural_spec,
    }


def _blockers(spec: Mapping[str, Any]) -> list[str]:
    future = spec["future_input_registry"]
    output = []
    for row in future["exact_function_roots"]:
        if not row["ready"]:
            output.append(f"{row['function_id']}_EXACT_FUNCTION_ROOT_PENDING")
    if not future["H5_twelve_ring_routing_interface"]["ready"]:
        output.append("H5_TWELVE_RING_FUNCTION_ROUTING_INTERFACE_ROOT_PENDING")
    if not future["post_IBP_functional_lineage"]["ready"]:
        output.append("TWELVE_RING_POST_IBP_FUNCTIONAL_LINEAGE_ROOT_PENDING")
    return output


@dataclass(frozen=True)
class ResourceState:
    mem_available_bytes: int
    swap_used_bytes: int
    conflicting_processes: tuple[str, ...]


def _ancestor_process_ids(
    *, current_pid: int | None = None, proc_root: Path = Path("/proc")
) -> set[int]:
    """Identify the current process plus launch wrappers in one procfs snapshot."""

    ancestors: set[int] = set()
    pid = os.getpid() if current_pid is None else current_pid
    while pid > 0 and pid not in ancestors:
        ancestors.add(pid)
        try:
            status = (proc_root / str(pid) / "status").read_text(
                encoding="ascii", errors="replace"
            )
        except OSError:
            break
        parent_line = next(
            (line for line in status.splitlines() if line.startswith("PPid:")), None
        )
        if parent_line is None:
            break
        try:
            pid = int(parent_line.split(":", 1)[1].strip())
        except ValueError:
            break
    return ancestors


def inspect_resource_state(
    tokens: Sequence[str],
    *,
    proc_root: Path = Path("/proc"),
    current_pid: int | None = None,
) -> ResourceState:
    values: dict[str, int] = {}
    for line in (proc_root / "meminfo").read_text(encoding="utf-8").splitlines():
        key, remainder = line.split(":", 1)
        if key in {"MemAvailable", "SwapTotal", "SwapFree"}:
            values[key] = int(remainder.strip().split()[0]) * 1024
    excluded_pids = _ancestor_process_ids(
        current_pid=current_pid, proc_root=proc_root
    )
    conflicts = []
    for proc in proc_root.glob("[0-9]*"):
        if int(proc.name) in excluded_pids:
            continue
        try:
            command = (proc / "cmdline").read_bytes().replace(b"\0", b" ").decode(
                errors="replace"
            )
        except OSError:
            continue
        if command and any(token in command for token in tokens):
            conflicts.append(f"pid={proc.name}:{command[:240]}")
    return ResourceState(
        values["MemAvailable"], values["SwapTotal"] - values["SwapFree"], tuple(conflicts)
    )


def _enforce_resource_gate(
    execution: Mapping[str, Any], probe: Callable[[Sequence[str]], ResourceState] | None
) -> ResourceState:
    state = (probe or inspect_resource_state)(execution["conflicting_command_tokens"])
    if state.mem_available_bytes < execution["minimum_mem_available_gib"] * GIB:
        raise Phase3H6TwelveRingProductionError("96GiB MemAvailable gate failed")
    if state.swap_used_bytes > execution["maximum_swap_used_bytes"]:
        raise Phase3H6TwelveRingProductionError("swap gate failed")
    if state.conflicting_processes:
        raise Phase3H6TwelveRingProductionError("conflicting heavy process gate failed")
    return state


def _read_future(row: Mapping[str, Any], expected_type: str, label: str) -> dict[str, Any]:
    path = _resolve_path(row["artifact_path"])
    if path.is_symlink():
        raise Phase3H6TwelveRingProductionError(f"{label} path is symlink")
    path = path.resolve(strict=True)
    _reject_path(path, label)
    artifact = read_artifact(path, expected_content_hash=row["artifact_sha256"])
    if artifact["artifact_type"] != expected_type:
        raise Phase3H6TwelveRingProductionError(f"{label} type changed")
    if path.read_bytes() != canonical_json_bytes(artifact) + b"\n":
        raise Phase3H6TwelveRingProductionError(f"{label} bytes noncanonical")
    return artifact


def _validate_exact_functions(spec: Mapping[str, Any]) -> list[dict[str, Any]]:
    output = []
    for ordinal, row in enumerate(spec["future_input_registry"]["exact_function_roots"]):
        artifact = _read_future(row, EXACT_FUNCTION_TYPE, row["function_id"])
        payload = artifact["payload"]
        required = (
            "schema_version",
            "status",
            "function_ordinal",
            "function_id",
            "canonical_function_basis_sha256",
            "canonical_exact_function_terms_sha256",
            "epsilon_orders",
            "scheme_profiles",
            "exact_full_function",
            "endpoint_samples_only",
            "ordinary_reducer_singular_endpoint_substitution",
            "physical_plus_i0_compatible",
            "external_target_read",
            "benchmark_target_read",
            "known_answer_consumed",
            "superseded_root_consumed",
        )
        _exact_keys(payload, required, f"{row['function_id']} payload")
        if (
            payload["schema_version"] != 1
            or payload["status"] != "PHASE3_EXACT_HELICITY_FUNCTION_REGISTERED"
            or payload["function_ordinal"] != ordinal
            or payload["function_id"] != FUNCTION_IDS[ordinal]
            or payload["epsilon_orders"] != [-2, -1, 0]
            or payload["scheme_profiles"] != ["FDH", "HV"]
            or payload["exact_full_function"] is not True
            or payload["endpoint_samples_only"] is not False
            or payload["ordinary_reducer_singular_endpoint_substitution"] is not False
            or payload["physical_plus_i0_compatible"] is not True
            or any(
                payload[key] is not False
                for key in (
                    "external_target_read",
                    "benchmark_target_read",
                    "known_answer_consumed",
                    "superseded_root_consumed",
                )
            )
        ):
            raise Phase3H6TwelveRingProductionError(
                f"{row['function_id']} exact function failed"
            )
        for key in ("canonical_function_basis_sha256", "canonical_exact_function_terms_sha256"):
            _require_hash(payload[key], key)
        output.append(
            {
                "function_id": row["function_id"],
                "content_sha256": artifact["content_hash"],
            }
        )
    return output


def _canonical_terms(
    value: Any, basis_index: Mapping[str, int], label: str
) -> tuple[tuple[str, int, int], ...]:
    if not isinstance(value, list) or not value:
        raise Phase3H6TwelveRingProductionError(f"{label} terms must be nonempty")
    output = []
    previous = -1
    for item in value:
        row = _exact_keys(
            item,
            ("function_atom_sha256", "coefficient_numerator", "coefficient_denominator"),
            f"{label} term",
        )
        atom = _require_hash(row["function_atom_sha256"], "function atom")
        numerator = row["coefficient_numerator"]
        denominator = row["coefficient_denominator"]
        if atom not in basis_index or basis_index[atom] <= previous:
            raise Phase3H6TwelveRingProductionError(f"{label} term order changed")
        if (
            not isinstance(numerator, int)
            or isinstance(numerator, bool)
            or not isinstance(denominator, int)
            or isinstance(denominator, bool)
            or numerator == 0
            or denominator <= 0
            or Fraction(numerator, denominator).numerator != numerator
            or Fraction(numerator, denominator).denominator != denominator
        ):
            raise Phase3H6TwelveRingProductionError(f"{label} rational noncanonical")
        output.append((atom, numerator, denominator))
        previous = basis_index[atom]
    return tuple(output)


def _term_records(terms: Sequence[tuple[str, int, int]]) -> list[dict[str, Any]]:
    return [
        {
            "function_atom_sha256": atom,
            "coefficient_numerator": numerator,
            "coefficient_denominator": denominator,
        }
        for atom, numerator, denominator in terms
    ]


def _validate_future_interfaces(
    spec: Mapping[str, Any], functions: Sequence[Mapping[str, Any]], upstream: Mapping[str, Any]
) -> tuple[dict[str, Any], dict[str, Any], list[str]]:
    future = spec["future_input_registry"]
    H5 = _read_future(
        future["H5_twelve_ring_routing_interface"], H5_INTERFACE_TYPE, "H5 interface"
    )
    lineage = _read_future(
        future["post_IBP_functional_lineage"], LINEAGE_TYPE, "functional lineage"
    )
    roots = [row["content_sha256"] for row in functions]
    hp = _exact_keys(
        H5["payload"],
        (
            "schema_version",
            "status",
            "ordered_exact_function_roots",
            "canonical_function_basis_order",
            "canonical_function_basis_sha256",
            "ordered_ring_function_records",
            "ring_count",
            "route_comparison_count",
            "function_composition_check_count",
            "all_exact_route_residuals_zero",
            "all_function_compositions_exact",
            "affine_u_lineage_complete",
            "parity_lineage_complete",
            "scheme_lineage_complete",
            "physical_branch_lineage_complete",
            "external_target_read",
            "known_answer_consumed",
            "superseded_root_consumed",
        ),
        "H5 interface payload",
    )
    basis = hp["canonical_function_basis_order"]
    if (
        hp["schema_version"] != 1
        or hp["status"] != "PHASE3_H5_TWELVE_RING_FUNCTION_ROUTING_INTERFACE_REGISTERED"
        or hp["ordered_exact_function_roots"] != roots
        or not isinstance(basis, list)
        or not basis
        or len(set(basis)) != len(basis)
        or any(_require_hash(value, "function basis atom") != value for value in basis)
        or canonical_json_hash(basis) != hp["canonical_function_basis_sha256"]
        or not isinstance(hp["ordered_ring_function_records"], list)
        or len(hp["ordered_ring_function_records"]) != 12
        or hp["ring_count"] != 12
        or hp["route_comparison_count"] != 160
        or hp["function_composition_check_count"] != 3200
        or any(
            hp[key] is not True
            for key in (
                "all_exact_route_residuals_zero",
                "all_function_compositions_exact",
                "affine_u_lineage_complete",
                "parity_lineage_complete",
                "scheme_lineage_complete",
                "physical_branch_lineage_complete",
            )
        )
        or any(
            hp[key] is not False
            for key in ("external_target_read", "known_answer_consumed", "superseded_root_consumed")
        )
    ):
        raise Phase3H6TwelveRingProductionError("H5 interface contract failed")
    if not set(roots).issubset(set(H5["upstream_hashes"])):
        raise Phase3H6TwelveRingProductionError("H5 interface exact-function lineage failed")

    lp = _exact_keys(
        lineage["payload"],
        (
            "schema_version",
            "status",
            "dictionary_promotion_sha256",
            "all_ring_map_sha256",
            "Kira_522_READY_sha256",
            "Kira_522_table_sha256",
            "P_LSZ_graph_audit_sha256",
            "P_LSZ_certificate_sha256",
            "H5_interface_sha256",
            "canonical_MI_basis_sha256",
            "ordered_channel_records",
            "ring_count",
            "source_count",
            "symbolic_zero_count",
            "ordinary_source_count",
            "master_count",
            "source_522_to_11MI_complete",
            "P_LSZ_25_formal_graphs_separated_before_helicity_scalarization",
            "formal_external_graphs_called_scaleless_or_IBP_zero",
            "affine_u_lineage_complete",
            "parity_lineage_complete",
            "scheme_lineage_complete",
            "physical_plus_i0_branch_lineage_complete",
            "external_target_read",
            "known_answer_consumed",
            "superseded_root_consumed",
        ),
        "functional lineage payload",
    )
    if (
        lp["schema_version"] != 1
        or lp["status"] != "PHASE3_TWELVE_RING_POST_IBP_FUNCTIONAL_LINEAGE_REGISTERED"
        or lp["dictionary_promotion_sha256"] != upstream["dictionary_promotion_sha256"]
        or lp["all_ring_map_sha256"] != upstream["all_ring_map_sha256"]
        or lp["Kira_522_READY_sha256"] != upstream["Kira_522_READY_sha256"]
        or lp["Kira_522_table_sha256"] != upstream["Kira_522_table_sha256"]
        or lp["P_LSZ_graph_audit_sha256"] != upstream["P_LSZ_graph_audit_sha256"]
        or lp["P_LSZ_certificate_sha256"] != upstream["P_LSZ_certificate_sha256"]
        or lp["H5_interface_sha256"] != H5["content_hash"]
        or _require_hash(lp["canonical_MI_basis_sha256"], "canonical MI basis")
        != lp["canonical_MI_basis_sha256"]
        or not isinstance(lp["ordered_channel_records"], list)
        or len(lp["ordered_channel_records"]) != 12
        or lp["ring_count"] != 12
        or lp["source_count"] != 522
        or lp["symbolic_zero_count"] != 296
        or lp["ordinary_source_count"] != 226
        or lp["master_count"] != 11
        or any(
            lp[key] is not True
            for key in (
                "source_522_to_11MI_complete",
                "P_LSZ_25_formal_graphs_separated_before_helicity_scalarization",
                "affine_u_lineage_complete",
                "parity_lineage_complete",
                "scheme_lineage_complete",
                "physical_plus_i0_branch_lineage_complete",
            )
        )
        or lp["formal_external_graphs_called_scaleless_or_IBP_zero"] is not False
        or any(
            lp[key] is not False
            for key in ("external_target_read", "known_answer_consumed", "superseded_root_consumed")
        )
    ):
        raise Phase3H6TwelveRingProductionError("functional lineage contract failed")
    if not {H5["content_hash"], upstream["dictionary_promotion_sha256"], upstream["Kira_522_READY_sha256"]}.issubset(
        set(lineage["upstream_hashes"])
    ):
        raise Phase3H6TwelveRingProductionError("functional lineage DAG incomplete")
    return H5, lineage, basis


_FORK_JOBS: tuple[Mapping[str, Any], ...] | None = None


def _channel_worker(index: int) -> dict[str, Any]:
    if _FORK_JOBS is None:
        raise Phase3H6TwelveRingProductionError("fork channel cache unavailable")
    job = _FORK_JOBS[index]
    ring_id = job["ring_id"]
    H5 = _exact_keys(
        job["H5_record"],
        (
            "ring_ordinal",
            "ring_id",
            "canonical_function_terms",
            "canonical_function_terms_sha256",
            "affine_u_lineage_sha256",
            "parity_lineage_sha256",
            "scheme_lineage_sha256",
            "physical_branch_lineage_sha256",
        ),
        f"H5 ring record {ring_id}",
    )
    lineage = _exact_keys(
        job["lineage_record"],
        (
            "ring_ordinal",
            "ring_id",
            "all_ring_route_map_sha256",
            "natural_denominator_basis_sha256",
            "source_522_inventory_sha256",
            "canonical_MI_vector_sha256",
            "integrated_MI_root_sha256",
            "post_IBP_reduction_root_sha256",
            "routed_function_terms_sha256",
            "regular_graph_count",
            "formal_external_graph_count",
            "graph_contribution_count",
            "source_count",
            "master_count",
            "channel_natural_denominator_used",
            "source_522_to_11MI_complete",
            "P_LSZ_formal_graphs_separated",
            "formal_external_graphs_called_scaleless_or_IBP_zero",
            "affine_u_lineage_sha256",
            "parity_lineage_sha256",
            "scheme_lineage_sha256",
            "physical_branch_lineage_sha256",
            "feynman_prescription",
        ),
        f"lineage ring record {ring_id}",
    )
    basis_index = {value: ordinal for ordinal, value in enumerate(job["basis_order"])}
    terms = _canonical_terms(H5["canonical_function_terms"], basis_index, ring_id)
    term_root = canonical_json_hash(_term_records(terms))
    if (
        H5["ring_ordinal"] != index
        or lineage["ring_ordinal"] != index
        or H5["ring_id"] != ring_id
        or lineage["ring_id"] != ring_id
        or H5["canonical_function_terms_sha256"] != term_root
        or lineage["routed_function_terms_sha256"] != term_root
        or lineage["all_ring_route_map_sha256"] != job["route_map_sha256"]
        or lineage["natural_denominator_basis_sha256"]
        != job["natural_denominator_basis_sha256"]
        or any(
            _require_hash(lineage[key], key) != lineage[key]
            for key in (
                "source_522_inventory_sha256",
                "canonical_MI_vector_sha256",
                "integrated_MI_root_sha256",
                "post_IBP_reduction_root_sha256",
            )
        )
        or lineage["regular_graph_count"] != 31
        or lineage["formal_external_graph_count"] != 25
        or lineage["graph_contribution_count"] != 31
        or lineage["source_count"] != 522
        or lineage["master_count"] != 11
        or lineage["channel_natural_denominator_used"] is not True
        or lineage["source_522_to_11MI_complete"] is not True
        or lineage["P_LSZ_formal_graphs_separated"] is not True
        or lineage["formal_external_graphs_called_scaleless_or_IBP_zero"] is not False
        or lineage["feynman_prescription"] != "+i0"
    ):
        raise Phase3H6TwelveRingProductionError(f"channel production contract failed: {ring_id}")
    for key in (
        "affine_u_lineage_sha256",
        "parity_lineage_sha256",
        "scheme_lineage_sha256",
        "physical_branch_lineage_sha256",
    ):
        if H5[key] != lineage[key] or _require_hash(H5[key], key) != H5[key]:
            raise Phase3H6TwelveRingProductionError(f"channel lineage split: {ring_id}/{key}")
    core = {
        "ring_ordinal": index,
        "ring_id": ring_id,
        "all_ring_route_map_sha256": lineage["all_ring_route_map_sha256"],
        "natural_denominator_basis_sha256": lineage[
            "natural_denominator_basis_sha256"
        ],
        "source_522_inventory_sha256": lineage["source_522_inventory_sha256"],
        "canonical_MI_vector_sha256": lineage["canonical_MI_vector_sha256"],
        "integrated_MI_root_sha256": lineage["integrated_MI_root_sha256"],
        "post_IBP_reduction_root_sha256": lineage["post_IBP_reduction_root_sha256"],
        "canonical_function_terms_sha256": term_root,
        "function_term_count": len(terms),
        "graph_contribution_count": 31,
        "affine_u_lineage_sha256": H5["affine_u_lineage_sha256"],
        "parity_lineage_sha256": H5["parity_lineage_sha256"],
        "scheme_lineage_sha256": H5["scheme_lineage_sha256"],
        "physical_branch_lineage_sha256": H5["physical_branch_lineage_sha256"],
        "channel_natural_denominator_522_to_11MI_PLSZ_function_route_complete": True,
        "terms": [list(value) for value in terms],
    }
    return {**core, "channel_audit_sha256": canonical_json_hash(core)}


def _run_channels(
    spec: Mapping[str, Any], H5: Mapping[str, Any], lineage: Mapping[str, Any],
    basis: Sequence[str], workers: int
) -> list[dict[str, Any]]:
    global _FORK_JOBS
    ring_order = _ring_order()
    maps = spec["registered_upstreams"]["all_ring_map"]["ordered_channel_maps"]
    H5_records = H5["payload"]["ordered_ring_function_records"]
    lineage_records = lineage["payload"]["ordered_channel_records"]
    jobs = tuple(
        {
            "ring_id": ring_order[index],
            "route_map_sha256": maps[index]["content_sha256"],
            "natural_denominator_basis_sha256": maps[index][
                "natural_denominator_basis_sha256"
            ],
            "H5_record": H5_records[index],
            "lineage_record": lineage_records[index],
            "basis_order": list(basis),
        }
        for index in range(12)
    )
    if workers == 1:
        _FORK_JOBS = jobs
        try:
            results = [_channel_worker(index) for index in range(12)]
        finally:
            _FORK_JOBS = None
    else:
        if _FORK_JOBS is not None:
            raise Phase3H6TwelveRingProductionError("fork cache already active")
        _FORK_JOBS = jobs
        try:
            context = multiprocessing.get_context("fork")
            with ProcessPoolExecutor(max_workers=workers, mp_context=context) as pool:
                results = list(pool.map(_channel_worker, range(12)))
        finally:
            _FORK_JOBS = None
    if [row["ring_ordinal"] for row in results] != list(range(12)):
        raise Phase3H6TwelveRingProductionError("parallel channel order changed")
    return results


def _snapshot_paths(spec: Mapping[str, Any], spec_path: Path) -> tuple[Path, ...]:
    paths = {
        _resolve_path(value).resolve(strict=True)
        for key, value in spec["source_pins"].items()
        if key.endswith("_path")
    }
    paths.add(spec_path.resolve(strict=True))
    future = spec["future_input_registry"]
    for row in future["exact_function_roots"]:
        if row["ready"]:
            paths.add(_resolve_path(row["artifact_path"]).resolve(strict=True))
    for key in ("H5_twelve_ring_routing_interface", "post_IBP_functional_lineage"):
        if future[key]["ready"]:
            paths.add(_resolve_path(future[key]["artifact_path"]).resolve(strict=True))
    return tuple(sorted(paths))


def _input_snapshot(
    spec: Mapping[str, Any], spec_path: Path, science_hash: str
) -> tuple[tuple[Any, ...], ...]:
    active = spec_path.resolve(strict=True)
    output = []
    for path in _snapshot_paths(spec, spec_path):
        if path == active:
            output.append((str(path), "scientific_spec_sha256", science_hash))
        else:
            stat = path.stat()
            output.append((str(path), stat.st_size, _sha256_file(path)))
    return tuple(output)


def run_phase3_h6_twelve_ring_no_store(
    spec_path: Path = DEFAULT_SPEC_PATH,
    *,
    workers: int | None = None,
    resource_probe: Callable[[Sequence[str]], ResourceState] | None = None,
) -> dict[str, Any]:
    spec, raw_hash, science_hash = load_spec(spec_path)
    registered = spec["status"] == REGISTERED_STATUS
    before = _input_snapshot(spec, spec_path, science_hash)
    source_records = _source_audit(spec, registered=registered)
    loaded = sorted(set(sys.modules).intersection(FORBIDDEN_IMPORTS))
    if loaded:
        raise Phase3H6TwelveRingProductionError(f"forbidden target module loaded: {loaded}")
    upstream = _audit_registered_upstreams(spec, deep=False)
    blockers = _blockers(spec)
    complete = not blockers
    if registered != complete:
        raise Phase3H6TwelveRingProductionError("StageSpec status disagrees with readiness")
    resource = None
    functions = None
    channels = None
    interface_evidence = None
    if complete:
        state = _enforce_resource_gate(spec["execution"], resource_probe)
        resource = {
            "minimum_mem_available_gib": 96,
            "maximum_swap_used_bytes": 1_048_576,
            "conflicting_process_count": len(state.conflicting_processes),
            "resource_gate_passed": True,
        }
        upstream = _audit_registered_upstreams(spec, deep=True)
        functions = _validate_exact_functions(spec)
        H5, lineage, basis = _validate_future_interfaces(spec, functions, upstream)
        worker_count = workers if workers is not None else spec["execution"]["worker_count"]
        if not isinstance(worker_count, int) or not 1 <= worker_count <= 12:
            raise Phase3H6TwelveRingProductionError("worker count must be in [1, 12]")
        channels = _run_channels(spec, H5, lineage, basis, worker_count)
        interface_core = {
            "exact_function_roots_sha256": canonical_json_hash(
                [row["content_sha256"] for row in functions]
            ),
            "H5_interface_sha256": H5["content_hash"],
            "functional_lineage_sha256": lineage["content_hash"],
            "canonical_function_basis_order": list(basis),
            "canonical_function_basis_sha256": canonical_json_hash(list(basis)),
            "canonical_MI_basis_sha256": lineage["payload"]["canonical_MI_basis_sha256"],
            "channel_count": len(channels),
            "channel_natural_denominator_check_count": 12,
            "source_522_to_11MI_check_count": 12,
            "P_LSZ_25_formal_graph_separation_check_count": 12,
            "affine_u_parity_scheme_branch_lineage_check_count": 48,
            "external_target_read": False,
            "known_answer_consumed": False,
            "superseded_root_consumed": False,
        }
        interface_evidence = {
            **interface_core,
            "production_interface_sha256": canonical_json_hash(interface_core),
        }
    after = _input_snapshot(spec, spec_path, science_hash)
    if before != after:
        raise Phase3H6TwelveRingProductionError("inputs changed during no-store run")
    core = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": PROOF_STATUS if complete else BLOCKED_STATUS,
        "stage_spec_scientific_sha256": science_hash,
        "source_pin_records_sha256": canonical_json_hash(source_records),
        "input_snapshot_sha256": canonical_json_hash([list(row) for row in before]),
        "registered_upstream_audit_sha256": upstream["registered_upstream_audit_sha256"],
        "ordered_blockers": blockers,
        "blocker_count": len(blockers),
        "resource_gate": resource,
        "exact_function_evidence": functions,
        "parallel_channel_results": channels,
        "production_interface_evidence": interface_evidence,
        "H6_consumer_26_blocker_slots_satisfied": complete,
        "external_target_read": False,
        "known_answer_consumed": False,
        "superseded_root_consumed": False,
        "current_build_authorized": bool(
            complete and spec["formal_promotion_registry"]["promotion_authorized"]
        ),
        "formal_write_count": 0,
        "persistent_artifact_count": 0,
        "scientific_full_numerator_certificate": False,
    }
    return {
        "ok": True,
        **core,
        "stage_spec_raw_sha256": raw_hash,
        "no_store_total_root_sha256": canonical_json_hash(core),
    }


def _artifact_path(root: Path, artifact: Mapping[str, Any]) -> Path:
    return root / str(artifact["artifact_type"]) / f"{artifact['content_hash']}.json"


def _artifact_bytes(artifact: Mapping[str, Any]) -> bytes:
    verify_artifact(artifact)
    return canonical_json_bytes(dict(artifact)) + b"\n"


def _function_maps(
    channels: Sequence[Mapping[str, Any]], basis: Sequence[str]
) -> list[list[Fraction]]:
    index = {atom: ordinal for ordinal, atom in enumerate(basis)}
    output = []
    for channel in channels:
        row = [Fraction(0)] * len(basis)
        for atom, numerator, denominator in channel["terms"]:
            row[index[atom]] = Fraction(numerator, denominator)
        output.append(row)
    return output


def _direct_trace_commitments(
    channels: Sequence[Mapping[str, Any]], basis: Sequence[str], structural_spec: Mapping[str, Any]
) -> list[dict[str, Any]]:
    structural = h6_readiness.audit_registered_structural_color(structural_spec)
    trace, _explicit = h6_consumer._trace_projection_payload(structural_spec)  # noqa: SLF001
    trace_ids, matrix = h6_readiness._dense_trace_matrix(trace)  # noqa: SLF001
    ring_rows = _function_maps(channels, basis)
    output = []
    for column, trace_id in enumerate(trace_ids):
        coordinates = [
            sum(
                (ring_rows[ring][atom] * matrix[ring][column] for ring in range(12)),
                Fraction(0),
            )
            for atom in range(len(basis))
        ]
        terms = h6_consumer._map_terms(coordinates, basis)  # noqa: SLF001
        output.append(
            {
                "trace_ordinal": column,
                "trace_id": trace_id,
                "canonical_function_terms_sha256": h6_consumer._terms_root(terms),  # noqa: SLF001
            }
        )
    if len(output) != TRACE_COUNT or list(structural.matrix) == []:
        raise Phase3H6TwelveRingProductionError("direct trace commitment coverage changed")
    return output


def _build_formal_objects(
    spec: Mapping[str, Any], science_hash: str, run: Mapping[str, Any]
) -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, Any]]:
    if run.get("H6_consumer_26_blocker_slots_satisfied") is not True:
        raise Phase3H6TwelveRingProductionError("blocked run cannot build outputs")
    upstream = _audit_registered_upstreams(spec, deep=False)
    evidence = run["production_interface_evidence"]
    basis = evidence["canonical_function_basis_order"]
    channels = run["parallel_channel_results"]
    contract = make_artifact(
        artifact_type=CONTRACT_TYPE,
        spec_hash=science_hash,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": READY_STATUS,
            "production_contract": spec["production_contract"],
            "registered_upstream_audit_sha256": run["registered_upstream_audit_sha256"],
            "H6_consumer_module_sha256": spec["source_pins"]["H6_consumer_module_sha256"],
        },
    )
    functions = []
    for channel in channels:
        terms = _term_records([tuple(value) for value in channel["terms"]])
        functions.append(
            make_artifact(
                artifact_type=FUNCTION_TYPE,
                spec_hash=science_hash,
                payload={
                    "schema_version": 1,
                    "status": "PHASE3_INTEGRATED_RING_CHANNEL_FUNCTIONAL_MI_AMPLITUDE_REGISTERED",
                    "ring_ordinal": channel["ring_ordinal"],
                    "ring_id": channel["ring_id"],
                    "dictionary_promotion_sha256": upstream["dictionary_promotion_sha256"],
                    "integrated_MI_root_sha256": channel["integrated_MI_root_sha256"],
                    "canonical_MI_basis_sha256": evidence["canonical_MI_basis_sha256"],
                    "canonical_function_basis_sha256": evidence[
                        "canonical_function_basis_sha256"
                    ],
                    "canonical_function_terms": terms,
                    "canonical_function_terms_sha256": canonical_json_hash(terms),
                    "function_term_count": len(terms),
                    "full_function_identity": True,
                    "endpoint_sample_only": False,
                    "integrand_substitute": False,
                    "external_target_read": False,
                    "known_answer_consumed": False,
                    "superseded_root_consumed": False,
                },
                upstream_hashes=[contract["content_hash"]],
            )
        )
    family = make_artifact(
        artifact_type=FUNCTION_FAMILY_TYPE,
        spec_hash=science_hash,
        payload={
            "status": "H1_H5_INTEGRATED_TWELVE_RING_FUNCTION_FAMILY_REGISTERED",
            "ring_component_count": 12,
            "ring_basis_order": _ring_order(),
            "ordered_ring_function_roots": [artifact["content_hash"] for artifact in functions],
            "canonical_MI_basis_sha256": evidence["canonical_MI_basis_sha256"],
            "canonical_function_basis_order": list(basis),
            "canonical_function_basis_sha256": evidence["canonical_function_basis_sha256"],
            "H1_H4_integrated_functional_hard_gates_complete": True,
            "H5_all_cyclic_reflection_parity_image_routes_complete": True,
            "all_required_scheme_sheet_epsilon_orders_complete": True,
            "full_function_not_endpoint_samples": True,
            "integrated_amplitude_not_integrand": True,
            "external_target_read": False,
            "known_answer_consumed": False,
            "superseded_root_consumed": False,
        },
        upstream_hashes=[artifact["content_hash"] for artifact in functions],
    )
    routes = []
    for function, channel in zip(functions, channels, strict=True):
        routes.append(
            make_artifact(
                artifact_type=ROUTE_TYPE,
                spec_hash=science_hash,
                payload={
                    "schema_version": 1,
                    "status": "PHASE3_RING_CHANNEL_POST_IBP_FUNCTION_ROUTE_REGISTERED",
                    "ring_ordinal": channel["ring_ordinal"],
                    "ring_id": channel["ring_id"],
                    "ring_function_sha256": function["content_hash"],
                    "function_family_sha256": family["content_hash"],
                    "dictionary_promotion_sha256": upstream["dictionary_promotion_sha256"],
                    "H6_structural_contract_sha256": upstream["H6_contract_sha256"],
                    "post_IBP_reduction_root_sha256": channel[
                        "post_IBP_reduction_root_sha256"
                    ],
                    "canonical_MI_basis_sha256": evidence["canonical_MI_basis_sha256"],
                    "canonical_function_basis_sha256": evidence[
                        "canonical_function_basis_sha256"
                    ],
                    "routed_function_terms_sha256": channel[
                        "canonical_function_terms_sha256"
                    ],
                    "graph_contribution_count": channel["graph_contribution_count"],
                    "post_IBP_graph_to_ring_route_complete": True,
                    "canonical_MI_to_function_linearity_complete": True,
                    "graph_normalization_complete": True,
                    "integrand_structure_not_used_as_integrated_substitute": True,
                    "external_target_read": False,
                    "known_answer_consumed": False,
                    "superseded_root_consumed": False,
                },
                upstream_hashes=[function["content_hash"], family["content_hash"]],
            )
        )
    direct = _direct_trace_commitments(channels, basis, upstream["structural_spec"])
    ledger = make_artifact(
        artifact_type=LEDGER_TYPE,
        spec_hash=science_hash,
        payload={
            "status": "POST_IBP_297_GRAPH_TO_TWELVE_RING_ROUTE_LEDGER_REGISTERED",
            "function_family_sha256": family["content_hash"],
            "structural_bundle_sha256": upstream["H6_structural_bundle_sha256"],
            "H6_structural_contract_sha256": upstream["H6_contract_sha256"],
            "color_projection_certificate_sha256": upstream["color_projection_sha256"],
            "graph_count": 297,
            "ring_count": 12,
            "ring_basis_order": _ring_order(),
            "ordered_ring_route_roots": [artifact["content_hash"] for artifact in routes],
            "direct_post_IBP_trace_function_commitments": direct,
            "post_IBP_graph_sum_to_ring_complete": True,
            "canonical_MI_to_integrated_function_linearity_complete": True,
            "H5_functional_image_routing_complete": True,
            "graph_routing_and_normalization_complete": True,
            "integrand_structure_not_used_as_integrated_substitute": True,
            "external_target_read": False,
            "known_answer_consumed": False,
            "superseded_root_consumed": False,
        },
        upstream_hashes=[family["content_hash"], *[artifact["content_hash"] for artifact in routes]],
    )
    ready = make_artifact(
        artifact_type=READY_TYPE,
        spec_hash=science_hash,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": READY_STATUS,
            "contract_sha256": contract["content_hash"],
            "ordered_function_sha256s": [artifact["content_hash"] for artifact in functions],
            "function_family_sha256": family["content_hash"],
            "ordered_route_sha256s": [artifact["content_hash"] for artifact in routes],
            "route_ledger_sha256": ledger["content_hash"],
            "H6_consumer_26_blocker_slots_satisfied": True,
            "external_target_read": False,
            "scientific_full_numerator_certificate": False,
        },
        upstream_hashes=[ledger["content_hash"]],
    )
    objects = [contract, *functions, family, *routes, ledger, ready]
    alignment = _consumer_schema_alignment(objects, basis, evidence, upstream)
    mapping = {
        _artifact_path(Path("."), artifact).as_posix().removeprefix("./"): artifact
        for artifact in objects
    }
    manifest = make_bundle_manifest(
        mapping,
        spec_hash=science_hash,
        root_hashes=[ready["content_hash"]],
        metadata={"stage_id": STAGE_ID, "phase": "twelve_ring_integrated_function_production"},
    )
    verify_bundle_manifest(manifest, mapping)
    return objects, manifest, alignment


def _consumer_schema_alignment(
    objects: Sequence[Mapping[str, Any]], basis: Sequence[str], evidence: Mapping[str, Any],
    upstream: Mapping[str, Any]
) -> dict[str, Any]:
    functions = list(objects[1:13])
    family = objects[13]
    routes = list(objects[14:26])
    ledger = objects[26]
    if (
        [artifact["artifact_type"] for artifact in functions] != [FUNCTION_TYPE] * 12
        or family["artifact_type"] != FUNCTION_FAMILY_TYPE
        or [artifact["artifact_type"] for artifact in routes] != [ROUTE_TYPE] * 12
        or ledger["artifact_type"] != LEDGER_TYPE
    ):
        raise Phase3H6TwelveRingProductionError("H6 consumer artifact type alignment failed")
    common = {
        "function_basis_order": list(basis),
        "function_basis_sha256": evidence["canonical_function_basis_sha256"],
        "MI_basis_sha256": evidence["canonical_MI_basis_sha256"],
        "function_family_sha256": family["content_hash"],
        "dictionary_sha256": upstream["dictionary_promotion_sha256"],
        "H6_structural_sha256": upstream["H6_contract_sha256"],
    }
    for ordinal, (function, route) in enumerate(zip(functions, routes, strict=True)):
        h6_consumer._validate_channel_worker(  # noqa: SLF001
            {
                "ring_ordinal": ordinal,
                "ring_id": _ring_order()[ordinal],
                "function_sha256": function["content_hash"],
                "route_sha256": route["content_hash"],
                "function_bytes": _artifact_bytes(function),
                "route_bytes": _artifact_bytes(route),
                **common,
            }
        )
    fp = family["payload"]
    lp = ledger["payload"]
    if (
        fp["ordered_ring_function_roots"] != [artifact["content_hash"] for artifact in functions]
        or lp["ordered_ring_route_roots"] != [artifact["content_hash"] for artifact in routes]
        or len(lp["direct_post_IBP_trace_function_commitments"]) != 22
        or fp["canonical_function_basis_order"] != list(basis)
    ):
        raise Phase3H6TwelveRingProductionError("H6 aggregate consumer alignment failed")
    core = {
        "H6_consumer_module_sha256": _sha256_file(
            Path(h6_consumer.__file__).resolve()
        ),
        "aggregate_blocker_slot_count": 2,
        "ring_component_blocker_slot_count": 24,
        "total_blocker_slot_count": 26,
        "function_schema_validation_count": 12,
        "route_schema_validation_count": 12,
        "function_family_schema_aligned": True,
        "route_ledger_schema_aligned": True,
        "all_H6_consumer_blocker_slots_satisfied": True,
    }
    return {**core, "consumer_schema_alignment_sha256": canonical_json_hash(core)}


def _formal_roots(
    objects: Sequence[Mapping[str, Any]], manifest: Mapping[str, Any]
) -> dict[str, Any]:
    return {
        "contract_sha256": objects[0]["content_hash"],
        "ordered_function_sha256s": [artifact["content_hash"] for artifact in objects[1:13]],
        "function_family_sha256": objects[13]["content_hash"],
        "ordered_route_sha256s": [artifact["content_hash"] for artifact in objects[14:26]],
        "route_ledger_sha256": objects[26]["content_hash"],
        "ready_sha256": objects[27]["content_hash"],
        "manifest_sha256": manifest["content_hash"],
    }


def _atomic_create_once(path: Path, encoded: bytes) -> bool:
    if path.is_symlink():
        raise Phase3H6TwelveRingProductionError(f"artifact path is symlink: {path}")
    if path.exists():
        if not path.is_file() or path.read_bytes() != encoded:
            raise Phase3H6TwelveRingProductionError(f"create-once conflict: {path}")
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(temporary, path)
            return True
        except FileExistsError:
            if path.is_symlink() or not path.is_file() or path.read_bytes() != encoded:
                raise Phase3H6TwelveRingProductionError(f"create-once conflict: {path}")
            return False
    finally:
        temporary.unlink(missing_ok=True)


def _formal_inventory(root: Path) -> tuple[str, ...]:
    if not root.exists():
        return ()
    allowed = {
        CONTRACT_TYPE,
        FUNCTION_TYPE,
        FUNCTION_FAMILY_TYPE,
        ROUTE_TYPE,
        LEDGER_TYPE,
        READY_TYPE,
        BUNDLE_MANIFEST_TYPE,
        CLEAN_TYPE,
    }
    files = []
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise Phase3H6TwelveRingProductionError("formal tree contains symlink")
        relative = path.relative_to(root)
        if path.is_dir():
            if len(relative.parts) != 1 or path.name not in allowed:
                raise Phase3H6TwelveRingProductionError(f"unexpected directory: {relative}")
        elif path.is_file():
            files.append(relative.as_posix())
        else:
            raise Phase3H6TwelveRingProductionError("unexpected formal entry")
    return tuple(files)


def _tree_snapshot(root: Path) -> tuple[tuple[Any, ...], ...]:
    output = []
    for path in sorted(root.rglob("*")):
        stat = path.stat()
        relative = path.relative_to(root).as_posix()
        if path.is_dir():
            output.append(("dir", relative, stat.st_mode, stat.st_mtime_ns))
        else:
            output.append(
                ("file", relative, stat.st_mode, stat.st_size, stat.st_mtime_ns, _sha256_file(path))
            )
    return tuple(output)


def _validate_tree(
    root: Path, objects: Sequence[Mapping[str, Any]], manifest: Mapping[str, Any],
    clean_sha256: str | None = None
) -> None:
    expected = {
        _artifact_path(root, artifact).relative_to(root).as_posix()
        for artifact in (*objects, manifest)
    }
    if clean_sha256 is not None:
        expected.add((Path(CLEAN_TYPE) / f"{clean_sha256}.json").as_posix())
    if set(_formal_inventory(root)) != expected:
        raise Phase3H6TwelveRingProductionError("formal inventory changed")
    for artifact in (*objects, manifest):
        stored = read_artifact(
            _artifact_path(root, artifact), expected_content_hash=artifact["content_hash"]
        )
        if canonical_json_bytes(stored) != canonical_json_bytes(dict(artifact)):
            raise Phase3H6TwelveRingProductionError("stored object changed")
    verify_bundle_manifest(_artifact_path(root, manifest), bundle_root=root)


def build_and_write_phase3_h6_twelve_ring(
    spec_path: Path = DEFAULT_SPEC_PATH,
    *,
    artifact_root: Path = DEFAULT_ARTIFACT_ROOT,
    workers: int | None = None,
    resource_probe: Callable[[Sequence[str]], ResourceState] | None = None,
) -> dict[str, Any]:
    spec, _raw, science_hash = load_spec(spec_path)
    registry = spec["formal_promotion_registry"]
    if spec["status"] != REGISTERED_STATUS or registry["promotion_authorized"] is not True:
        raise Phase3H6TwelveRingProductionError("formal build is not authorized")
    run = run_phase3_h6_twelve_ring_no_store(
        spec_path, workers=workers, resource_probe=resource_probe
    )
    objects, manifest, alignment = _build_formal_objects(spec, science_hash, run)
    roots = _formal_roots(objects, manifest)
    if any(registry[key] != value for key, value in roots.items()):
        raise Phase3H6TwelveRingProductionError("registered roots changed")
    root = artifact_root.resolve()
    if _formal_inventory(root):
        _validate_tree(root, objects, manifest)
    writes = 0
    order = []
    for artifact in (*objects, manifest):
        if _atomic_create_once(_artifact_path(root, artifact), _artifact_bytes(artifact)):
            writes += 1
            order.append(artifact["artifact_type"])
    _validate_tree(root, objects, manifest)
    if order and order[-1] != BUNDLE_MANIFEST_TYPE:
        raise Phase3H6TwelveRingProductionError("manifest was not root-last")
    return {
        "ok": True,
        "status": READY_STATUS,
        **roots,
        "consumer_schema_alignment": alignment,
        "formal_write_count": writes,
        "write_order": order,
        "build_manifest_root_last": True,
        "clean_replay_written": False,
    }


def _make_clean(
    science_hash: str, run: Mapping[str, Any], objects: Sequence[Mapping[str, Any]],
    manifest: Mapping[str, Any]
) -> dict[str, Any]:
    roots = _formal_roots(objects, manifest)
    return make_artifact(
        artifact_type=CLEAN_TYPE,
        spec_hash=science_hash,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": READY_STATUS,
            "fresh_no_store_total_root_sha256": run["no_store_total_root_sha256"],
            **roots,
            "fresh_registered_upstreams_and_future_inputs_reopened": True,
            "fresh_12_functions_12_routes_family_ledger_rederived": True,
            "fresh_H6_consumer_schema_alignment_reproved": True,
            "clean_replay_root_last": True,
        },
        upstream_hashes=[manifest["content_hash"], roots["ready_sha256"]],
    )


def replay_and_promote_phase3_h6_twelve_ring(
    spec_path: Path = DEFAULT_SPEC_PATH,
    *,
    artifact_root: Path = DEFAULT_ARTIFACT_ROOT,
    workers: int | None = None,
    resource_probe: Callable[[Sequence[str]], ResourceState] | None = None,
) -> dict[str, Any]:
    spec, _raw, science_hash = load_spec(spec_path)
    registry = spec["formal_promotion_registry"]
    if spec["status"] != REGISTERED_STATUS or registry["formal_replay_authorized"] is not True:
        raise Phase3H6TwelveRingProductionError("formal replay is not authorized")
    root = artifact_root.resolve(strict=True)
    run = run_phase3_h6_twelve_ring_no_store(
        spec_path, workers=workers, resource_probe=resource_probe
    )
    objects, manifest, _alignment = _build_formal_objects(spec, science_hash, run)
    roots = _formal_roots(objects, manifest)
    if any(registry[key] != value for key, value in roots.items()):
        raise Phase3H6TwelveRingProductionError("fresh replay roots changed")
    registered_clean = registry["clean_replay_sha256"]
    clean_is_registered = registered_clean != "DRAFT_PENDING_REPLAY"
    _validate_tree(root, objects, manifest, registered_clean if clean_is_registered else None)
    before = _tree_snapshot(root)
    clean = _make_clean(science_hash, run, objects, manifest)
    if clean_is_registered and _require_hash(registered_clean, "clean") != clean["content_hash"]:
        raise Phase3H6TwelveRingProductionError("registered clean changed")
    wrote = False
    if clean_is_registered:
        stored = read_artifact(
            _artifact_path(root, clean), expected_content_hash=clean["content_hash"]
        )
        if canonical_json_bytes(stored) != canonical_json_bytes(clean):
            raise Phase3H6TwelveRingProductionError("stored clean changed")
    else:
        wrote = _atomic_create_once(_artifact_path(root, clean), _artifact_bytes(clean))
        if not wrote:
            raise Phase3H6TwelveRingProductionError("fresh clean not appended")
    _validate_tree(root, objects, manifest, clean["content_hash"])
    after = _tree_snapshot(root)
    if clean_is_registered and before != after:
        raise Phase3H6TwelveRingProductionError("public replay mutated tree")
    if not clean_is_registered:
        before_files = {row[1] for row in before if row[0] == "file"}
        new_files = set(_formal_inventory(root)) - before_files
        expected = (Path(CLEAN_TYPE) / f"{clean['content_hash']}.json").as_posix()
        if new_files != {expected}:
            raise Phase3H6TwelveRingProductionError("clean not sole root-last append")
    return {
        "ok": True,
        "status": READY_STATUS,
        "clean_replay_sha256": clean["content_hash"],
        "formal_write_count": int(wrote),
        "clean_replay_root_last": True,
        "registered_public_replay_zero_write": clean_is_registered,
    }


__all__ = [
    "BLOCKED_STATUS",
    "CLEAN_TYPE",
    "CONTRACT_TYPE",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_SPEC_PATH",
    "EXACT_FUNCTION_TYPE",
    "FUNCTION_FAMILY_TYPE",
    "FUNCTION_TYPE",
    "H5_INTERFACE_TYPE",
    "LEDGER_TYPE",
    "LINEAGE_TYPE",
    "Phase3H6TwelveRingProductionError",
    "READY_TYPE",
    "REGISTERED_STATUS",
    "ROUTE_TYPE",
    "ResourceState",
    "STAGE_ID",
    "build_and_write_phase3_h6_twelve_ring",
    "load_spec",
    "replay_and_promote_phase3_h6_twelve_ring",
    "run_phase3_h6_twelve_ring_no_store",
]
