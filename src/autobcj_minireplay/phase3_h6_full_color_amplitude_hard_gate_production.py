"""Production hard gate for the integrated five-point H6 full-color amplitude.

This stage consumes twelve *function-valued* ring-channel artifacts and twelve
post-IBP routing artifacts.  It reconstructs all twelve leading- and ten
subleading-trace functions over an exact canonical function basis, compares
the result with the independently registered post-IBP trace commitments, and
checks the same functions at every sealed SU(2)/SU(3) color-index sample.

The registered structural color proof is a prerequisite, never a substitute
for those integrated-function equalities.  The default StageSpec is blocked,
does no formal writes, and names every missing root.  Publication is
content-addressed/create-once, writes the manifest last, requires a separate
fresh replay, and makes the subsequent public replay strictly zero-write.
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

from . import color_projection
from . import phase3_h6_subleading_trace_full_color_successor as readiness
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
    ROOT / "specs/phase3_h6_full_color_amplitude_hard_gate_production_5pt.yaml"
)
DEFAULT_ARTIFACT_ROOT = (
    ROOT / "artifacts/phase3-h6-full-color-amplitude-hard-gate-production"
)

STAGE_ID = "5pt-phase3-h6-full-color-amplitude-hard-gate-production-v1"
BLOCKED_STATUS = (
    "BLOCKED_ON_TWELVE_INTEGRATED_RING_FUNCTION_AND_POST_IBP_ROUTE_ROOT_PAIRS"
)
REGISTERED_STATUS = "PHASE3_H6_FULL_COLOR_AMPLITUDE_HARD_GATE_REGISTERED"
PROOF_STATUS = "PHASE3_H6_FULL_COLOR_AMPLITUDE_NO_STORE_VERIFIED"
READY_STATUS = "PHASE3_H6_FULL_COLOR_AMPLITUDE_HARD_GATE_READY"

FUNCTION_FAMILY_TYPE = readiness.FUNCTION_TYPE
GLOBAL_ROUTE_TYPE = readiness.ROUTE_TYPE
RING_FUNCTION_TYPE = "Phase3IntegratedRingChannelFunctionalMIAmplitude"
RING_ROUTE_TYPE = "Phase3RingChannelPostIBPFunctionRoute"
CONTRACT_TYPE = "Phase3H6FullColorAmplitudeHardGateContract"
RING_AUDIT_TYPE = "Phase3H6FullColorRingChannelFunctionAudit"
ASSEMBLY_TYPE = "Phase3H6FullColorIntegratedTraceFunctionAssembly"
READY_TYPE = "Phase3H6FullColorAmplitudeHardGateReady"
CLEAN_TYPE = "Phase3H6FullColorAmplitudeHardGateCleanReplay"

RING_COUNT = 12
LEADING_TRACE_COUNT = 12
SUBLEADING_TRACE_COUNT = 10
TRACE_COUNT = 22
GRAPH_COUNT = 297
GIB = 1 << 30

FORBIDDEN_TARGET_MODULES = (
    "autobcj_minireplay.bdk_adjacent_mhv_target",
    "autobcj_minireplay.bdk_nonadjacent_mhv_target",
    "autobcj_minireplay.phase3_h1_h2_bdk_chart_target",
    "autobcj_minireplay.all_plus_benchmark",
    "autobcj_minireplay.single_minus_bdk_target",
)
FORBIDDEN_INPUT_PATH_TOKENS = (
    "target",
    "superseded",
    "known-answer",
    "known_answer",
    "knownanswer",
    "benchmark-target",
    "target-root",
)


class Phase3H6FullColorProductionError(RuntimeError):
    """A production contract, resource gate, equality, or formal root failed."""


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
            raise Phase3H6FullColorProductionError(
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
        raise Phase3H6FullColorProductionError(f"cannot read StageSpec {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise Phase3H6FullColorProductionError("StageSpec must be a mapping")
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
        raise Phase3H6FullColorProductionError(f"invalid {label} hash")
    return value


def _exact_keys(value: Any, expected: Sequence[str], label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or set(value) != set(expected):
        raise Phase3H6FullColorProductionError(f"{label} keys changed")
    return value


def _resolve_path(value: Any) -> Path:
    path = Path(str(value))
    return path if path.is_absolute() else ROOT / path


def _reject_forbidden_input_path(path: Path, label: str) -> None:
    lowered = path.as_posix().lower()
    if any(token in lowered for token in FORBIDDEN_INPUT_PATH_TOKENS):
        raise Phase3H6FullColorProductionError(f"forbidden {label} root: {path}")


def _audit_forbidden_imports(path: Path) -> None:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, SyntaxError) as exc:
        raise Phase3H6FullColorProductionError(f"cannot audit imports in {path}") from exc
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if module:
                imported.add(module)
            imported.update(f"{module}.{alias.name}".strip(".") for alias in node.names)
    for forbidden in FORBIDDEN_TARGET_MODULES:
        suffix = forbidden.rsplit(".", 1)[-1]
        if any(
            name == forbidden
            or name.startswith(forbidden + ".")
            or name == suffix
            or name.endswith("." + suffix)
            for name in imported
        ):
            raise Phase3H6FullColorProductionError(
                f"forbidden amplitude-target import in {path}: {forbidden}"
            )


def _scientific_spec_view(spec: Mapping[str, Any]) -> dict[str, Any]:
    view = deepcopy(dict(spec))
    view["status"] = "REGISTRATION_STATE_NORMALIZED"
    for key in tuple(view["source_pins"]):
        if key.endswith("_sha256"):
            view["source_pins"][key] = "SOURCE_PIN_NORMALIZED"
    view["execution"]["worker_count"] = 0
    registry = view["formal_promotion_registry"]
    registry.update(
        {
            "promotion_authorized": False,
            "formal_replay_authorized": False,
            "contract_sha256": "REGISTRATION_NORMALIZED",
            "ordered_ring_audit_sha256s": ["REGISTRATION_NORMALIZED"] * RING_COUNT,
            "assembly_sha256": "REGISTRATION_NORMALIZED",
            "ready_sha256": "REGISTRATION_NORMALIZED",
            "manifest_sha256": "REGISTRATION_NORMALIZED",
            "clean_replay_sha256": "REGISTRATION_NORMALIZED",
        }
    )
    claim = view["claim_boundary"]
    claim.update(
        {
            "status": "REGISTRATION_STATE_NORMALIZED",
            "readiness_contract_ready": False,
            "integrated_ring_function_root_count_ready": 0,
            "post_IBP_ring_route_root_count_ready": 0,
            "integrated_function_equality_verified": False,
            "leading_and_subleading_trace_functions_constructed": False,
            "exact_basis_transform_verified": False,
            "functional_COP_U1_decoupling_verified": False,
            "explicit_color_index_function_equality_verified": False,
            "H6_final_hard_gate_complete": False,
            "registered_formal_hard_gate": False,
            "persistent_artifact_count": 0,
        }
    )
    return view


def _validate_spec(spec: Mapping[str, Any]) -> None:
    _exact_keys(
        spec,
        (
            "schema_version",
            "stage_id",
            "status",
            "scope",
            "source_pins",
            "readiness_contract",
            "registered_ring_dictionary",
            "integrated_input_registry",
            "amplitude_hard_gate_contract",
            "execution",
            "formal_artifact_contract",
            "formal_promotion_registry",
            "claim_boundary",
        ),
        "top-level H6 production StageSpec",
    )
    status = spec.get("status")
    if (
        spec.get("schema_version") != 1
        or spec.get("stage_id") != STAGE_ID
        or status not in {BLOCKED_STATUS, REGISTERED_STATUS}
        or spec.get("scope")
        != "target_unread_integrated_function_level_full_color_amplitude_hard_gate"
    ):
        raise Phase3H6FullColorProductionError("H6 production identity changed")

    pins = _exact_keys(
        spec["source_pins"],
        (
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
            "readiness_module_path",
            "readiness_module_sha256",
            "readiness_spec_path",
            "readiness_spec_sha256",
            "dictionary_module_path",
            "dictionary_module_sha256",
            "dictionary_spec_path",
            "dictionary_spec_sha256",
        ),
        "source pins",
    )
    for path_key in sorted(key for key in pins if key.endswith("_path")):
        hash_key = path_key.removesuffix("_path") + "_sha256"
        path = _resolve_path(pins[path_key]).resolve(strict=True)
        expected = pins[hash_key]
        if expected != "DRAFT" and _sha256_file(path) != _require_hash(expected, hash_key):
            raise Phase3H6FullColorProductionError(f"source pin changed: {path_key}")

    readiness_row = _exact_keys(
        spec["readiness_contract"],
        (
            "stage_spec_path",
            "stage_spec_raw_sha256",
            "stage_spec_scientific_sha256",
            "no_store_total_root_sha256",
            "required_no_store_status",
            "required_ordered_blockers",
            "required_H6_final_hard_gate_complete",
        ),
        "readiness contract",
    )
    for key in (
        "stage_spec_raw_sha256",
        "stage_spec_scientific_sha256",
        "no_store_total_root_sha256",
    ):
        _require_hash(readiness_row[key], f"readiness {key}")
    if (
        not isinstance(readiness_row["required_ordered_blockers"], list)
        or not isinstance(readiness_row["required_H6_final_hard_gate_complete"], bool)
    ):
        raise Phase3H6FullColorProductionError("readiness claim shape changed")
    readiness_path = _resolve_path(readiness_row["stage_spec_path"]).resolve(strict=True)
    if readiness_path != _resolve_path(pins["readiness_spec_path"]).resolve(strict=True):
        raise Phase3H6FullColorProductionError("readiness source/contract path split")

    dictionary = _exact_keys(
        spec["registered_ring_dictionary"],
        (
            "promotion_path",
            "promotion_sha256",
            "promotion_type",
            "clean_replay_path",
            "clean_replay_sha256",
            "clean_replay_type",
            "required_status",
            "extension_sha256",
            "extension_clean_replay_sha256",
            "dictionary_ready",
        ),
        "registered ring dictionary",
    )
    for key in (
        "promotion_sha256",
        "clean_replay_sha256",
        "extension_sha256",
        "extension_clean_replay_sha256",
    ):
        _require_hash(dictionary[key], f"dictionary {key}")
    if dictionary["dictionary_ready"] is not True:
        raise Phase3H6FullColorProductionError("registered ring dictionary is not READY")

    inputs = _exact_keys(
        spec["integrated_input_registry"],
        (
            "function_family",
            "global_post_IBP_route_ledger",
            "ordered_ring_channels",
        ),
        "integrated input registry",
    )
    aggregate_keys = ("ready", "artifact_path", "artifact_sha256", "artifact_type")
    family = _exact_keys(inputs["function_family"], aggregate_keys, "function family")
    global_route = _exact_keys(
        inputs["global_post_IBP_route_ledger"], aggregate_keys, "global route ledger"
    )
    if (
        family["artifact_type"] != FUNCTION_FAMILY_TYPE
        or global_route["artifact_type"] != GLOBAL_ROUTE_TYPE
        or not isinstance(family["ready"], bool)
        or not isinstance(global_route["ready"], bool)
    ):
        raise Phase3H6FullColorProductionError("aggregate integrated input type changed")
    for aggregate, label in ((family, "function family"), (global_route, "global route")):
        if aggregate["ready"]:
            _require_hash(aggregate["artifact_sha256"], label)
            _reject_forbidden_input_path(_resolve_path(aggregate["artifact_path"]), label)
    channels = inputs["ordered_ring_channels"]
    contract = spec["amplitude_hard_gate_contract"]
    if not isinstance(channels, list) or len(channels) != RING_COUNT:
        raise Phase3H6FullColorProductionError("ordered ring channel count changed")
    expected_ring_order = contract.get("ring_basis_order")
    if not isinstance(expected_ring_order, list) or len(expected_ring_order) != RING_COUNT:
        raise Phase3H6FullColorProductionError("ring basis order changed")
    for ordinal, row_value in enumerate(channels):
        row = _exact_keys(
            row_value, ("ring_ordinal", "ring_id", "functional_root", "route_root"),
            f"ring channel {ordinal}",
        )
        if row["ring_ordinal"] != ordinal or row["ring_id"] != expected_ring_order[ordinal]:
            raise Phase3H6FullColorProductionError("ring channel order changed")
        function = _exact_keys(row["functional_root"], aggregate_keys, "ring function root")
        route = _exact_keys(row["route_root"], aggregate_keys, "ring route root")
        if (
            function["artifact_type"] != RING_FUNCTION_TYPE
            or route["artifact_type"] != RING_ROUTE_TYPE
            or not isinstance(function["ready"], bool)
            or not isinstance(route["ready"], bool)
        ):
            raise Phase3H6FullColorProductionError("ring input type changed")
        for input_row, label in ((function, "function"), (route, "route")):
            if input_row["ready"]:
                _require_hash(input_row["artifact_sha256"], f"ring {label}")
                _reject_forbidden_input_path(_resolve_path(input_row["artifact_path"]), label)

    hard = _exact_keys(
        contract,
        (
            "graph_count",
            "ring_count",
            "leading_trace_count",
            "subleading_trace_count",
            "trace_count",
            "ring_basis_order",
            "exact_rational_function_coordinates_required",
            "direct_post_IBP_trace_commitment_count",
            "COP_U1_coefficient_check_count",
            "registered_explicit_ring_trace_index_check_count",
            "registered_explicit_amplitude_probe_check_count",
            "explicit_function_color_groups",
            "structural_algebra_is_not_integrated_function_equality",
            "external_target_forbidden",
            "known_answer_forbidden",
            "superseded_root_forbidden",
        ),
        "amplitude hard-gate contract",
    )
    if (
        hard["graph_count"] != GRAPH_COUNT
        or hard["ring_count"] != RING_COUNT
        or hard["leading_trace_count"] != LEADING_TRACE_COUNT
        or hard["subleading_trace_count"] != SUBLEADING_TRACE_COUNT
        or hard["trace_count"] != TRACE_COUNT
        or hard["direct_post_IBP_trace_commitment_count"] != TRACE_COUNT
        or hard["COP_U1_coefficient_check_count"] != 120
        or hard["registered_explicit_ring_trace_index_check_count"] != 336
        or hard["registered_explicit_amplitude_probe_check_count"] != 84
        or hard["explicit_function_color_groups"] != [2, 3]
        or any(
            hard[key] is not True
            for key in (
                "exact_rational_function_coordinates_required",
                "structural_algebra_is_not_integrated_function_equality",
                "external_target_forbidden",
                "known_answer_forbidden",
                "superseded_root_forbidden",
            )
        )
    ):
        raise Phase3H6FullColorProductionError("amplitude hard-gate scope changed")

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
        "execution contract",
    )
    if (
        execution["process_start_method"] != "fork"
        or not isinstance(execution["worker_count"], int)
        or not 1 <= execution["worker_count"] <= RING_COUNT
        or execution["parallel_partition"] != "one_immutable_function_route_pair_per_ring"
        or execution["read_only_upstream_cache"] is not True
        or execution["minimum_mem_available_gib"] != 96
        or execution["maximum_swap_used_bytes"] != 1_048_576
        or not isinstance(execution["conflicting_command_tokens"], list)
        or not execution["conflicting_command_tokens"]
        or execution["execution_tuning_has_no_effect_on_scientific_payload"] is not True
    ):
        raise Phase3H6FullColorProductionError("execution/resource contract changed")

    formal = _exact_keys(
        spec["formal_artifact_contract"],
        (
            "artifact_root",
            "ordered_artifact_types",
            "ring_audit_object_count",
            "content_addressed_create_once",
            "build_manifest_root_last",
            "clean_replay_separate_fresh_run_root_last",
            "registered_public_replay_zero_write",
            "recursive_inventory_exact",
        ),
        "formal artifact contract",
    )
    if (
        formal["artifact_root"]
        != "artifacts/phase3-h6-full-color-amplitude-hard-gate-production"
        or formal["ordered_artifact_types"]
        != [CONTRACT_TYPE, RING_AUDIT_TYPE, ASSEMBLY_TYPE, READY_TYPE, BUNDLE_MANIFEST_TYPE, CLEAN_TYPE]
        or formal["ring_audit_object_count"] != RING_COUNT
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
        raise Phase3H6FullColorProductionError("formal artifact contract changed")

    registry = _exact_keys(
        spec["formal_promotion_registry"],
        (
            "promotion_authorized",
            "formal_replay_authorized",
            "contract_sha256",
            "ordered_ring_audit_sha256s",
            "assembly_sha256",
            "ready_sha256",
            "manifest_sha256",
            "clean_replay_sha256",
        ),
        "formal promotion registry",
    )
    if (
        not isinstance(registry["promotion_authorized"], bool)
        or not isinstance(registry["formal_replay_authorized"], bool)
        or not isinstance(registry["ordered_ring_audit_sha256s"], list)
        or len(registry["ordered_ring_audit_sha256s"]) != RING_COUNT
    ):
        raise Phase3H6FullColorProductionError("formal registry shape changed")

    claim = _exact_keys(
        spec["claim_boundary"],
        (
            "status",
            "readiness_contract_ready",
            "registered_ring_dictionary_ready",
            "integrated_ring_function_root_count_ready",
            "post_IBP_ring_route_root_count_ready",
            "integrated_function_equality_verified",
            "leading_and_subleading_trace_functions_constructed",
            "exact_basis_transform_verified",
            "functional_COP_U1_decoupling_verified",
            "explicit_color_index_function_equality_verified",
            "structural_algebra_used_as_integrated_function_substitute",
            "external_target_read",
            "known_answer_consumed",
            "superseded_root_consumed",
            "H6_final_hard_gate_complete",
            "registered_formal_hard_gate",
            "scientific_full_numerator_certificate",
            "persistent_artifact_count",
        ),
        "claim boundary",
    )
    function_ready_count = sum(bool(row["functional_root"]["ready"]) for row in channels)
    route_ready_count = sum(bool(row["route_root"]["ready"]) for row in channels)
    if (
        claim["status"] != status
        or claim["registered_ring_dictionary_ready"] is not True
        or claim["integrated_ring_function_root_count_ready"] != function_ready_count
        or claim["post_IBP_ring_route_root_count_ready"] != route_ready_count
        or any(
            claim[key] is not False
            for key in (
                "structural_algebra_used_as_integrated_function_substitute",
                "external_target_read",
                "known_answer_consumed",
                "superseded_root_consumed",
                "scientific_full_numerator_certificate",
            )
        )
    ):
        raise Phase3H6FullColorProductionError("claim boundary changed")
    all_inputs_ready = (
        family["ready"]
        and global_route["ready"]
        and function_ready_count == RING_COUNT
        and route_ready_count == RING_COUNT
    )
    completed_claims = (
        "readiness_contract_ready",
        "integrated_function_equality_verified",
        "leading_and_subleading_trace_functions_constructed",
        "exact_basis_transform_verified",
        "functional_COP_U1_decoupling_verified",
        "explicit_color_index_function_equality_verified",
        "H6_final_hard_gate_complete",
        "registered_formal_hard_gate",
    )
    if status == REGISTERED_STATUS:
        if (
            not all_inputs_ready
            or not all(claim[key] is True for key in completed_claims)
            or registry["promotion_authorized"] is not True
            or registry["formal_replay_authorized"] is not True
            or claim["persistent_artifact_count"] != 17
        ):
            raise Phase3H6FullColorProductionError("registered production claims incomplete")
        for key in ("contract_sha256", "assembly_sha256", "ready_sha256", "manifest_sha256"):
            _require_hash(registry[key], f"registered {key}")
        for value in registry["ordered_ring_audit_sha256s"]:
            _require_hash(value, "registered ring audit")
        if registry["clean_replay_sha256"] != "DRAFT_PENDING_REPLAY":
            _require_hash(registry["clean_replay_sha256"], "registered clean replay")
    else:
        if (
            all_inputs_ready
            or any(claim[key] is not False for key in completed_claims)
            or registry["promotion_authorized"]
            or registry["formal_replay_authorized"]
            or claim["persistent_artifact_count"] != 0
            or registry["contract_sha256"] != "DRAFT_PENDING_BUILD"
            or registry["assembly_sha256"] != "DRAFT_PENDING_BUILD"
            or registry["ready_sha256"] != "DRAFT_PENDING_BUILD"
            or registry["manifest_sha256"] != "DRAFT_PENDING_BUILD"
            or registry["clean_replay_sha256"] != "DRAFT_PENDING_REPLAY"
            or registry["ordered_ring_audit_sha256s"] != ["DRAFT_PENDING_BUILD"] * RING_COUNT
        ):
            raise Phase3H6FullColorProductionError("blocked production claims overreach")


def load_spec(
    spec_path: Path = DEFAULT_SPEC_PATH,
) -> tuple[dict[str, Any], str, str]:
    spec = _load_yaml_unique(spec_path)
    _validate_spec(spec)
    raw_hash = _sha256_file(spec_path)
    scientific_hash = canonical_json_hash(_scientific_spec_view(spec))
    return spec, raw_hash, scientific_hash


def _source_audit(spec: Mapping[str, Any], *, require_registered: bool) -> list[dict[str, str]]:
    records = []
    pins = spec["source_pins"]
    for path_key in sorted(key for key in pins if key.endswith("_path")):
        hash_key = path_key.removesuffix("_path") + "_sha256"
        path = _resolve_path(pins[path_key]).resolve(strict=True)
        actual = _sha256_file(path)
        expected = pins[hash_key]
        if require_registered and expected == "DRAFT":
            raise Phase3H6FullColorProductionError(f"unfrozen registered source: {path_key}")
        if expected != "DRAFT" and actual != expected:
            raise Phase3H6FullColorProductionError(f"source pin changed: {path_key}")
        if path.suffix == ".py":
            _audit_forbidden_imports(path)
        records.append({"path": str(path), "file_sha256": actual})
    return records


def _audit_readiness_contract(spec: Mapping[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    row = spec["readiness_contract"]
    path = _resolve_path(row["stage_spec_path"]).resolve(strict=True)
    readiness_spec, raw_hash, scientific_hash = readiness.load_spec(path)
    run = readiness.run_phase3_h6_subleading_trace_full_color_no_store(path)
    if (
        raw_hash != row["stage_spec_raw_sha256"]
        or scientific_hash != row["stage_spec_scientific_sha256"]
        or run["no_store_total_root_sha256"] != row["no_store_total_root_sha256"]
        or run["status"] != row["required_no_store_status"]
        or run["ordered_blockers"] != row["required_ordered_blockers"]
        or run["H6_final_hard_gate_complete"]
        is not row["required_H6_final_hard_gate_complete"]
    ):
        raise Phase3H6FullColorProductionError("readiness contract changed")
    return readiness_spec, run


def _audit_ring_dictionary(spec: Mapping[str, Any]) -> dict[str, Any]:
    row = spec["registered_ring_dictionary"]
    promotion = read_artifact(
        _resolve_path(row["promotion_path"]).resolve(strict=True),
        expected_content_hash=row["promotion_sha256"],
    )
    clean = read_artifact(
        _resolve_path(row["clean_replay_path"]).resolve(strict=True),
        expected_content_hash=row["clean_replay_sha256"],
    )
    if (
        promotion["artifact_type"] != row["promotion_type"]
        or clean["artifact_type"] != row["clean_replay_type"]
        or promotion["payload"].get("status") != row["required_status"]
        or promotion["payload"].get("extension_ready_for_downstream") is not True
        or promotion["payload"].get("complete_extension_CAS_audit", {}).get("extension_sha256")
        != row["extension_sha256"]
        or promotion["payload"].get("complete_extension_CAS_audit", {}).get(
            "extension_clean_replay_sha256"
        )
        != row["extension_clean_replay_sha256"]
        or clean["payload"].get("status") != row["required_status"]
        or clean["payload"].get("promotion_sha256") != promotion["content_hash"]
        or clean["payload"].get("all_1099_chunks_reopened_and_verified") is not True
        or clean["payload"].get("all_1101_extension_objects_reaudited") is not True
    ):
        raise Phase3H6FullColorProductionError("registered ring dictionary changed")
    return {
        "promotion_sha256": promotion["content_hash"],
        "clean_replay_sha256": clean["content_hash"],
        "extension_sha256": row["extension_sha256"],
        "extension_clean_replay_sha256": row["extension_clean_replay_sha256"],
        "registered_12_ring_dictionary_READY": True,
    }


def _blockers(spec: Mapping[str, Any], readiness_run: Mapping[str, Any]) -> list[str]:
    blockers = [f"READINESS_CONTRACT::{value}" for value in readiness_run["ordered_blockers"]]
    for row in spec["integrated_input_registry"]["ordered_ring_channels"]:
        ring_id = row["ring_id"]
        if not row["functional_root"]["ready"]:
            blockers.append(f"{ring_id}::INTEGRATED_FUNCTIONAL_MI_AMPLITUDE_ROOT_PENDING")
        if not row["route_root"]["ready"]:
            blockers.append(f"{ring_id}::POST_IBP_FUNCTION_ROUTE_ROOT_PENDING")
    return blockers


@dataclass(frozen=True)
class ResourceState:
    mem_available_bytes: int
    swap_used_bytes: int
    conflicting_processes: tuple[str, ...]


def inspect_resource_state(conflicting_tokens: Sequence[str]) -> ResourceState:
    values: dict[str, int] = {}
    for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
        key, remainder = line.split(":", 1)
        if key in {"MemAvailable", "SwapTotal", "SwapFree"}:
            values[key] = int(remainder.strip().split()[0]) * 1024
    if set(values) != {"MemAvailable", "SwapTotal", "SwapFree"}:
        raise Phase3H6FullColorProductionError("cannot read Linux memory resource state")
    conflicts = []
    own_pid = os.getpid()
    for proc in sorted(Path("/proc").glob("[0-9]*"), key=lambda item: int(item.name)):
        if int(proc.name) == own_pid:
            continue
        try:
            command = (proc / "cmdline").read_bytes().replace(b"\0", b" ").decode(
                "utf-8", errors="replace"
            )
        except (FileNotFoundError, PermissionError, ProcessLookupError, OSError):
            continue
        if command and any(token in command for token in conflicting_tokens):
            conflicts.append(f"pid={proc.name}:{command[:240]}")
    return ResourceState(
        mem_available_bytes=values["MemAvailable"],
        swap_used_bytes=values["SwapTotal"] - values["SwapFree"],
        conflicting_processes=tuple(conflicts),
    )


def _enforce_resource_gate(
    execution: Mapping[str, Any],
    probe: Callable[[Sequence[str]], ResourceState] | None = None,
) -> ResourceState:
    state = (probe or inspect_resource_state)(execution["conflicting_command_tokens"])
    minimum = int(execution["minimum_mem_available_gib"]) * GIB
    maximum_swap = int(execution["maximum_swap_used_bytes"])
    if state.mem_available_bytes < minimum:
        raise Phase3H6FullColorProductionError(
            f"96GiB MemAvailable gate failed: {state.mem_available_bytes} < {minimum}"
        )
    if state.swap_used_bytes > maximum_swap:
        raise Phase3H6FullColorProductionError(
            f"swap gate failed: {state.swap_used_bytes} > {maximum_swap}"
        )
    if state.conflicting_processes:
        raise Phase3H6FullColorProductionError(
            "conflicting heavy process gate failed: " + "; ".join(state.conflicting_processes)
        )
    return state


def _decode_artifact_bytes(data: bytes, expected_hash: str, expected_type: str) -> dict[str, Any]:
    try:
        artifact = json.loads(data)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise Phase3H6FullColorProductionError("invalid cached artifact JSON") from exc
    if not isinstance(artifact, dict):
        raise Phase3H6FullColorProductionError("cached artifact is not a mapping")
    if verify_artifact(artifact) != expected_hash:
        raise Phase3H6FullColorProductionError("cached artifact content hash changed")
    if artifact["artifact_type"] != expected_type:
        raise Phase3H6FullColorProductionError("cached artifact type changed")
    if data != canonical_json_bytes(artifact) + b"\n":
        raise Phase3H6FullColorProductionError("cached artifact bytes are noncanonical")
    return artifact


def _canonical_terms(
    terms: Any, basis_index: Mapping[str, int], label: str
) -> tuple[tuple[str, int, int], ...]:
    if not isinstance(terms, list) or not terms:
        raise Phase3H6FullColorProductionError(f"{label} must contain exact function terms")
    output = []
    previous = -1
    for ordinal, value in enumerate(terms):
        row = _exact_keys(
            value,
            ("function_atom_sha256", "coefficient_numerator", "coefficient_denominator"),
            f"{label} term {ordinal}",
        )
        atom = _require_hash(row["function_atom_sha256"], "function atom")
        if atom not in basis_index or basis_index[atom] <= previous:
            raise Phase3H6FullColorProductionError(f"{label} term order changed")
        numerator = row["coefficient_numerator"]
        denominator = row["coefficient_denominator"]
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
            raise Phase3H6FullColorProductionError(f"{label} has noncanonical rational")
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


def _validate_channel_worker(argument: Mapping[str, Any]) -> dict[str, Any]:
    ring_id = str(argument["ring_id"])
    ordinal = int(argument["ring_ordinal"])
    function = _decode_artifact_bytes(
        argument["function_bytes"], argument["function_sha256"], RING_FUNCTION_TYPE
    )
    route = _decode_artifact_bytes(
        argument["route_bytes"], argument["route_sha256"], RING_ROUTE_TYPE
    )
    fp = _exact_keys(
        function["payload"],
        (
            "schema_version",
            "status",
            "ring_ordinal",
            "ring_id",
            "dictionary_promotion_sha256",
            "integrated_MI_root_sha256",
            "canonical_MI_basis_sha256",
            "canonical_function_basis_sha256",
            "canonical_function_terms",
            "canonical_function_terms_sha256",
            "function_term_count",
            "full_function_identity",
            "endpoint_sample_only",
            "integrand_substitute",
            "external_target_read",
            "known_answer_consumed",
            "superseded_root_consumed",
        ),
        f"{ring_id} function payload",
    )
    basis_order = argument["function_basis_order"]
    basis_index = {value: index for index, value in enumerate(basis_order)}
    terms = _canonical_terms(fp["canonical_function_terms"], basis_index, ring_id)
    terms_root = canonical_json_hash(_term_records(terms))
    if (
        fp["schema_version"] != 1
        or fp["status"] != "PHASE3_INTEGRATED_RING_CHANNEL_FUNCTIONAL_MI_AMPLITUDE_REGISTERED"
        or fp["ring_ordinal"] != ordinal
        or fp["ring_id"] != ring_id
        or fp["dictionary_promotion_sha256"] != argument["dictionary_sha256"]
        or fp["canonical_MI_basis_sha256"] != argument["MI_basis_sha256"]
        or fp["canonical_function_basis_sha256"] != argument["function_basis_sha256"]
        or _require_hash(fp["integrated_MI_root_sha256"], "integrated MI")
        != fp["integrated_MI_root_sha256"]
        or fp["canonical_function_terms_sha256"] != terms_root
        or fp["function_term_count"] != len(terms)
        or fp["full_function_identity"] is not True
        or fp["endpoint_sample_only"] is not False
        or fp["integrand_substitute"] is not False
        or fp["external_target_read"] is not False
        or fp["known_answer_consumed"] is not False
        or fp["superseded_root_consumed"] is not False
    ):
        raise Phase3H6FullColorProductionError(f"{ring_id} functional root contract failed")
    rp = _exact_keys(
        route["payload"],
        (
            "schema_version",
            "status",
            "ring_ordinal",
            "ring_id",
            "ring_function_sha256",
            "function_family_sha256",
            "dictionary_promotion_sha256",
            "H6_structural_contract_sha256",
            "post_IBP_reduction_root_sha256",
            "canonical_MI_basis_sha256",
            "canonical_function_basis_sha256",
            "routed_function_terms_sha256",
            "graph_contribution_count",
            "post_IBP_graph_to_ring_route_complete",
            "canonical_MI_to_function_linearity_complete",
            "graph_normalization_complete",
            "integrand_structure_not_used_as_integrated_substitute",
            "external_target_read",
            "known_answer_consumed",
            "superseded_root_consumed",
        ),
        f"{ring_id} route payload",
    )
    if (
        rp["schema_version"] != 1
        or rp["status"] != "PHASE3_RING_CHANNEL_POST_IBP_FUNCTION_ROUTE_REGISTERED"
        or rp["ring_ordinal"] != ordinal
        or rp["ring_id"] != ring_id
        or rp["ring_function_sha256"] != function["content_hash"]
        or rp["function_family_sha256"] != argument["function_family_sha256"]
        or rp["dictionary_promotion_sha256"] != argument["dictionary_sha256"]
        or rp["H6_structural_contract_sha256"] != argument["H6_structural_sha256"]
        or _require_hash(rp["post_IBP_reduction_root_sha256"], "post-IBP reduction")
        != rp["post_IBP_reduction_root_sha256"]
        or rp["canonical_MI_basis_sha256"] != argument["MI_basis_sha256"]
        or rp["canonical_function_basis_sha256"] != argument["function_basis_sha256"]
        or rp["routed_function_terms_sha256"] != terms_root
        or not isinstance(rp["graph_contribution_count"], int)
        or rp["graph_contribution_count"] < 0
        or any(
            rp[key] is not True
            for key in (
                "post_IBP_graph_to_ring_route_complete",
                "canonical_MI_to_function_linearity_complete",
                "graph_normalization_complete",
                "integrand_structure_not_used_as_integrated_substitute",
            )
        )
        or rp["external_target_read"] is not False
        or rp["known_answer_consumed"] is not False
        or rp["superseded_root_consumed"] is not False
    ):
        raise Phase3H6FullColorProductionError(f"{ring_id} post-IBP route contract failed")
    # Bundle DAGs are closed over artifacts produced by the twelve-ring stage.
    # The registered dictionary and structural H6 roots are immutable external
    # capabilities pinned (and checked above) in the route payload, while the
    # function and family are actual members of the producer bundle.
    required_upstreams = {
        function["content_hash"],
        argument["function_family_sha256"],
    }
    if not required_upstreams.issubset(set(route["upstream_hashes"])):
        raise Phase3H6FullColorProductionError(f"{ring_id} route lineage incomplete")
    return {
        "ring_ordinal": ordinal,
        "ring_id": ring_id,
        "ring_function_sha256": function["content_hash"],
        "ring_route_sha256": route["content_hash"],
        "integrated_MI_root_sha256": fp["integrated_MI_root_sha256"],
        "post_IBP_reduction_root_sha256": rp["post_IBP_reduction_root_sha256"],
        "canonical_function_terms_sha256": terms_root,
        "function_term_count": len(terms),
        "graph_contribution_count": rp["graph_contribution_count"],
        "terms": [list(value) for value in terms],
        "full_integrated_function_and_route_verified": True,
    }


def _load_aggregate_inputs(
    spec: Mapping[str, Any], readiness_spec: Mapping[str, Any], structural: Any
) -> tuple[dict[str, Any], dict[str, Any]]:
    inputs = spec["integrated_input_registry"]
    family_row = inputs["function_family"]
    route_row = inputs["global_post_IBP_route_ledger"]
    readiness_inputs = readiness_spec["minimum_function_routing_upstreams"]
    readiness_family = readiness_inputs["integrated_twelve_ring_function_family"]
    readiness_route = readiness_inputs["post_IBP_full_color_route_ledger"]
    for production_row, readiness_row, label in (
        (family_row, readiness_family, "function family"),
        (route_row, readiness_route, "global route ledger"),
    ):
        if (
            production_row["ready"] is not True
            or readiness_row["ready"] is not True
            or production_row["artifact_path"] != readiness_row["artifact_path"]
            or production_row["artifact_sha256"] != readiness_row["artifact_sha256"]
            or production_row["artifact_type"] != readiness_row["artifact_type"]
        ):
            raise Phase3H6FullColorProductionError(f"readiness/{label} registry split")
        _reject_forbidden_input_path(_resolve_path(production_row["artifact_path"]), label)
    family = read_artifact(
        _resolve_path(family_row["artifact_path"]).resolve(strict=True),
        expected_content_hash=family_row["artifact_sha256"],
    )
    route = read_artifact(
        _resolve_path(route_row["artifact_path"]).resolve(strict=True),
        expected_content_hash=route_row["artifact_sha256"],
    )
    if family["artifact_type"] != FUNCTION_FAMILY_TYPE or route["artifact_type"] != GLOBAL_ROUTE_TYPE:
        raise Phase3H6FullColorProductionError("aggregate input type changed")
    fp = family["payload"]
    rp = route["payload"]
    function_basis = fp.get("canonical_function_basis_order")
    if (
        not isinstance(function_basis, list)
        or not function_basis
        or len(set(function_basis)) != len(function_basis)
        or any(_require_hash(value, "function basis atom") != value for value in function_basis)
        or canonical_json_hash(function_basis) != fp.get("canonical_function_basis_sha256")
        or _require_hash(fp.get("canonical_MI_basis_sha256"), "canonical MI basis")
        != fp.get("canonical_MI_basis_sha256")
        or fp.get("known_answer_consumed") is not False
        or fp.get("superseded_root_consumed") is not False
    ):
        raise Phase3H6FullColorProductionError("aggregate canonical function basis changed")
    channels = spec["integrated_input_registry"]["ordered_ring_channels"]
    function_roots = [row["functional_root"]["artifact_sha256"] for row in channels]
    route_roots = [row["route_root"]["artifact_sha256"] for row in channels]
    if (
        fp.get("ordered_ring_function_roots") != function_roots
        or fp.get("ring_basis_order") != list(structural.ring_order)
        or rp.get("ordered_ring_route_roots") != route_roots
        or rp.get("function_family_sha256") != family["content_hash"]
        or rp.get("ring_basis_order") != list(structural.ring_order)
        or rp.get("graph_count") != GRAPH_COUNT
        or rp.get("ring_count") != RING_COUNT
        or rp.get("known_answer_consumed") is not False
        or rp.get("superseded_root_consumed") is not False
    ):
        raise Phase3H6FullColorProductionError("aggregate ring/route order changed")
    direct = rp.get("direct_post_IBP_trace_function_commitments")
    if not isinstance(direct, list) or len(direct) != TRACE_COUNT:
        raise Phase3H6FullColorProductionError("direct post-IBP trace commitments missing")
    return family, route


def _read_only_channel_cache(spec: Mapping[str, Any]) -> list[dict[str, Any]]:
    cache = []
    for row in spec["integrated_input_registry"]["ordered_ring_channels"]:
        function_path = _resolve_path(row["functional_root"]["artifact_path"]).resolve(strict=True)
        route_path = _resolve_path(row["route_root"]["artifact_path"]).resolve(strict=True)
        _reject_forbidden_input_path(function_path, "ring function")
        _reject_forbidden_input_path(route_path, "ring route")
        cache.append(
            {
                "ring_ordinal": row["ring_ordinal"],
                "ring_id": row["ring_id"],
                "function_sha256": row["functional_root"]["artifact_sha256"],
                "route_sha256": row["route_root"]["artifact_sha256"],
                "function_bytes": function_path.read_bytes(),
                "route_bytes": route_path.read_bytes(),
            }
        )
    return cache


_FORK_READ_ONLY_CHANNEL_CACHE: tuple[Mapping[str, Any], ...] | None = None
_FORK_READ_ONLY_CHANNEL_COMMON: Mapping[str, Any] | None = None


def _validate_channel_from_fork_cache(index: int) -> dict[str, Any]:
    """Read one immutable cache entry inherited through ``fork``.

    Only the small integer index crosses the process queue.  Potentially large
    function/route bytes stay in copy-on-write parent pages instead of being
    pickled and copied once per worker.
    """

    if _FORK_READ_ONLY_CHANNEL_CACHE is None or _FORK_READ_ONLY_CHANNEL_COMMON is None:
        raise Phase3H6FullColorProductionError("fork read-only channel cache is unavailable")
    return _validate_channel_worker(
        {
            **dict(_FORK_READ_ONLY_CHANNEL_CACHE[index]),
            **dict(_FORK_READ_ONLY_CHANNEL_COMMON),
        }
    )


def _validate_channels_parallel(
    cache: Sequence[Mapping[str, Any]],
    *,
    workers: int,
    common: Mapping[str, Any],
) -> list[dict[str, Any]]:
    arguments = [{**dict(row), **dict(common)} for row in cache]
    if workers == 1:
        results = [_validate_channel_worker(argument) for argument in arguments]
    else:
        global _FORK_READ_ONLY_CHANNEL_CACHE, _FORK_READ_ONLY_CHANNEL_COMMON
        if _FORK_READ_ONLY_CHANNEL_CACHE is not None:
            raise Phase3H6FullColorProductionError("fork read-only cache is already active")
        _FORK_READ_ONLY_CHANNEL_CACHE = tuple(dict(row) for row in cache)
        _FORK_READ_ONLY_CHANNEL_COMMON = dict(common)
        try:
            context = multiprocessing.get_context("fork")
            with ProcessPoolExecutor(max_workers=workers, mp_context=context) as pool:
                results = list(
                    pool.map(_validate_channel_from_fork_cache, range(len(cache)))
                )
        finally:
            _FORK_READ_ONLY_CHANNEL_CACHE = None
            _FORK_READ_ONLY_CHANNEL_COMMON = None
    if [row["ring_ordinal"] for row in results] != list(range(RING_COUNT)):
        raise Phase3H6FullColorProductionError("parallel ring result order changed")
    return results


def _map_terms(
    coefficients: Sequence[Fraction], basis_order: Sequence[str]
) -> tuple[tuple[str, int, int], ...]:
    output = []
    for atom, coefficient in zip(basis_order, coefficients):
        if coefficient:
            output.append((atom, coefficient.numerator, coefficient.denominator))
    return tuple(output)


def _terms_root(terms: Sequence[tuple[str, int, int]]) -> str:
    return canonical_json_hash(_term_records(terms))


def _trace_projection_payload(readiness_spec: Mapping[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    row = readiness_spec["registered_structural_upstreams"]["color_projection"]
    artifact = read_artifact(
        _resolve_path(row["path"]).resolve(strict=True), expected_content_hash=row["content_sha256"]
    )
    payload = artifact["payload"]
    trace = deepcopy(payload["trace_projection"])
    trace["ring_basis_binding"] = deepcopy(payload["ring_projection"]["basis"])
    return trace, payload["explicit_suN_audit"]


def _explicit_function_color_check(
    basis_order: Sequence[str],
    ring_coordinate_rows: Sequence[Sequence[Fraction]],
    matrix: Sequence[Sequence[int]],
    trace: Mapping[str, Any],
    explicit: Mapping[str, Any],
) -> dict[str, Any]:
    raw_by_id = {entry["trace_id"]: entry for entry in trace["raw_basis"]}
    reduced_basis = trace["reduced_basis"]
    groups = {int(group["N_c"]): group for group in explicit["groups"]}
    if set(groups) != {2, 3}:
        raise Phase3H6FullColorProductionError("explicit color groups changed")
    ring_by_atom = [
        tuple(row[atom] for row in ring_coordinate_rows)
        for atom in range(len(basis_order))
    ]
    trace_by_atom = [
        readiness.trace_coefficients_from_ring(coefficients, matrix)
        for coefficients in ring_by_atom
    ]
    checks = 0
    per_group: dict[str, int] = {}
    for n in (2, 3):
        generators = color_projection._rational_generators(n)  # noqa: SLF001
        group_checks = 0
        for sample in groups[n]["samples"]:
            assignment = tuple(int(value) for value in sample["external_indices"])
            ring_values = [Fraction(value) for value in sample["ring_values"]]
            trace_values = []
            for reduced in reduced_basis:
                total = Fraction(0)
                for definition in reduced["definition"]:
                    raw = raw_by_id[str(definition["raw_trace_id"])]
                    total += int(definition["coefficient"]) * readiness._raw_trace_value(  # noqa: SLF001
                        raw, generators, assignment
                    )
                trace_values.append(total)
            for atom_ordinal, _atom in enumerate(basis_order):
                ring_coefficients = ring_by_atom[atom_ordinal]
                trace_coefficients = trace_by_atom[atom_ordinal]
                ring_side = sum(
                    (coefficient * value for coefficient, value in zip(ring_coefficients, ring_values)),
                    Fraction(0),
                )
                trace_side = sum(
                    (coefficient * value for coefficient, value in zip(trace_coefficients, trace_values)),
                    Fraction(0),
                )
                if ring_side != trace_side:
                    raise Phase3H6FullColorProductionError(
                        f"integrated function color-index equality failed in SU({n})"
                    )
                checks += 1
                group_checks += 1
        per_group[f"SU{n}_function_atom_check_count"] = group_checks
    expected = len(basis_order) * (len(groups[2]["samples"]) + len(groups[3]["samples"]))
    if checks != expected:
        raise Phase3H6FullColorProductionError("explicit function color coverage changed")
    return {
        **per_group,
        "function_basis_atom_count": len(basis_order),
        "explicit_function_color_index_check_count": checks,
        "all_integrated_function_color_residuals_zero": True,
        "structural_336_ring_trace_checks_reused": True,
        "structural_84_amplitude_probe_checks_reused": True,
    }


def _assemble_full_color_functions(
    channel_results: Sequence[Mapping[str, Any]],
    family: Mapping[str, Any],
    global_route: Mapping[str, Any],
    structural: Any,
    readiness_spec: Mapping[str, Any],
) -> dict[str, Any]:
    basis_order = list(family["payload"]["canonical_function_basis_order"])
    basis_index = {atom: ordinal for ordinal, atom in enumerate(basis_order)}
    ring_rows: list[list[Fraction]] = []
    for channel in channel_results:
        row = [Fraction(0)] * len(basis_order)
        for atom, numerator, denominator in channel["terms"]:
            row[basis_index[atom]] = Fraction(numerator, denominator)
        ring_rows.append(row)
    matrix = [list(row) for row in structural.matrix]
    trace, explicit = _trace_projection_payload(readiness_spec)
    trace_ids, live_matrix = readiness._dense_trace_matrix(trace)  # noqa: SLF001
    if live_matrix != matrix:
        raise Phase3H6FullColorProductionError("readiness trace matrix changed")
    cop = readiness.audit_COP_U1_decoupling_transform(trace, matrix)
    trace_coordinate_rows: list[list[Fraction]] = []
    for column in range(TRACE_COUNT):
        trace_coordinate_rows.append(
            [
                sum(
                    (ring_rows[ring][atom] * int(matrix[ring][column]) for ring in range(RING_COUNT)),
                    Fraction(0),
                )
                for atom in range(len(basis_order))
            ]
        )
    functional_cop_checks = 0
    for double_ordinal, relation in enumerate(cop["ordered_relation_records"]):
        coefficients = relation["standard_cyclic_COP_signed_single_trace_coefficients"]
        for atom in range(len(basis_order)):
            independent = sum(
                (Fraction(coefficients[ring]) * ring_rows[ring][atom] for ring in range(RING_COUNT)),
                Fraction(0),
            )
            if independent != trace_coordinate_rows[LEADING_TRACE_COUNT + double_ordinal][atom]:
                raise Phase3H6FullColorProductionError("functional COP/U(1) equality failed")
            functional_cop_checks += 1
    trace_terms = [_map_terms(row, basis_order) for row in trace_coordinate_rows]
    trace_roots = [_terms_root(value) for value in trace_terms]
    direct = global_route["payload"]["direct_post_IBP_trace_function_commitments"]
    direct_checks = 0
    for ordinal, (expected_id, computed_root, commitment) in enumerate(
        zip(trace_ids, trace_roots, direct)
    ):
        row = _exact_keys(
            commitment,
            ("trace_ordinal", "trace_id", "canonical_function_terms_sha256"),
            f"direct trace commitment {ordinal}",
        )
        if (
            row["trace_ordinal"] != ordinal
            or row["trace_id"] != expected_id
            or row["canonical_function_terms_sha256"] != computed_root
        ):
            raise Phase3H6FullColorProductionError(
                f"post-IBP integrated trace function mismatch at {expected_id}"
            )
        direct_checks += 1
    color = _explicit_function_color_check(
        basis_order, ring_rows, matrix, trace, explicit
    )
    output = {
        "canonical_MI_basis_sha256": family["payload"]["canonical_MI_basis_sha256"],
        "canonical_function_basis_sha256": family["payload"][
            "canonical_function_basis_sha256"
        ],
        "function_basis_atom_count": len(basis_order),
        "ordered_leading_trace_ids": trace_ids[:LEADING_TRACE_COUNT],
        "ordered_leading_trace_function_sha256s": trace_roots[:LEADING_TRACE_COUNT],
        "ordered_subleading_trace_ids": trace_ids[LEADING_TRACE_COUNT:],
        "ordered_subleading_trace_function_sha256s": trace_roots[LEADING_TRACE_COUNT:],
        "exact_12x22_function_basis_transform_check_count": len(basis_order) * TRACE_COUNT,
        "functional_COP_U1_check_count": functional_cop_checks,
        "direct_post_IBP_trace_function_commitment_check_count": direct_checks,
        "explicit_color_index_function_audit": color,
        "all_exact_function_residuals_zero": True,
        "structural_algebra_used_as_integrated_function_substitute": False,
        "external_target_read": False,
        "known_answer_consumed": False,
        "superseded_root_consumed": False,
    }
    return {**output, "full_color_integrated_function_assembly_sha256": canonical_json_hash(output)}


def _snapshot_paths(spec: Mapping[str, Any], spec_path: Path) -> tuple[Path, ...]:
    paths = {_resolve_path(value).resolve(strict=True) for key, value in spec["source_pins"].items() if key.endswith("_path")}
    paths.add(spec_path.resolve(strict=True))
    dictionary = spec["registered_ring_dictionary"]
    paths.add(_resolve_path(dictionary["promotion_path"]).resolve(strict=True))
    paths.add(_resolve_path(dictionary["clean_replay_path"]).resolve(strict=True))
    inputs = spec["integrated_input_registry"]
    for row in (inputs["function_family"], inputs["global_post_IBP_route_ledger"]):
        if row["ready"]:
            paths.add(_resolve_path(row["artifact_path"]).resolve(strict=True))
    for channel in inputs["ordered_ring_channels"]:
        for row in (channel["functional_root"], channel["route_root"]):
            if row["ready"]:
                paths.add(_resolve_path(row["artifact_path"]).resolve(strict=True))
    return tuple(sorted(paths))


def _input_snapshot(
    spec: Mapping[str, Any], spec_path: Path, scientific_hash: str
) -> tuple[tuple[Any, ...], ...]:
    rows = []
    active_spec = spec_path.resolve(strict=True)
    for path in _snapshot_paths(spec, spec_path):
        if path == active_spec:
            rows.append((str(path), "scientific_spec_sha256", scientific_hash))
            continue
        stat = path.stat()
        rows.append((str(path), stat.st_size, _sha256_file(path)))
    return tuple(rows)


def run_phase3_h6_full_color_amplitude_no_store(
    spec_path: Path = DEFAULT_SPEC_PATH,
    *,
    workers: int | None = None,
    resource_probe: Callable[[Sequence[str]], ResourceState] | None = None,
) -> dict[str, Any]:
    spec, raw_hash, scientific_hash = load_spec(spec_path)
    registered = spec["status"] == REGISTERED_STATUS
    before = _input_snapshot(spec, spec_path, scientific_hash)
    source_records = _source_audit(spec, require_registered=registered)
    loaded_before = sorted(set(sys.modules).intersection(FORBIDDEN_TARGET_MODULES))
    if loaded_before:
        raise Phase3H6FullColorProductionError(
            f"external amplitude target loaded before H6 production: {loaded_before}"
        )
    readiness_spec, readiness_run = _audit_readiness_contract(spec)
    dictionary = _audit_ring_dictionary(spec)
    blockers = _blockers(spec, readiness_run)
    complete = not blockers
    if registered != complete:
        raise Phase3H6FullColorProductionError("StageSpec status disagrees with live production readiness")
    resource_payload = None
    channel_results = None
    assembly = None
    if complete:
        state = _enforce_resource_gate(spec["execution"], resource_probe)
        resource_payload = {
            "conflicting_process_count": len(state.conflicting_processes),
            "minimum_mem_available_gib": 96,
            "maximum_swap_used_bytes": 1_048_576,
            "resource_gate_passed": True,
        }
        structural = readiness.audit_registered_structural_color(readiness_spec)
        family, global_route = _load_aggregate_inputs(spec, readiness_spec, structural)
        common = {
            "function_basis_order": family["payload"]["canonical_function_basis_order"],
            "function_basis_sha256": family["payload"]["canonical_function_basis_sha256"],
            "MI_basis_sha256": family["payload"]["canonical_MI_basis_sha256"],
            "function_family_sha256": family["content_hash"],
            "dictionary_sha256": dictionary["promotion_sha256"],
            "H6_structural_sha256": structural.payload["H6_structural_contract_sha256"],
        }
        cache = _read_only_channel_cache(spec)
        worker_count = workers if workers is not None else spec["execution"]["worker_count"]
        if not isinstance(worker_count, int) or not 1 <= worker_count <= RING_COUNT:
            raise Phase3H6FullColorProductionError("worker count must be in [1, 12]")
        channel_results = _validate_channels_parallel(
            cache, workers=worker_count, common=common
        )
        if global_route["payload"].get("ordered_ring_route_roots") != [
            row["ring_route_sha256"] for row in channel_results
        ]:
            raise Phase3H6FullColorProductionError("global route ledger changed after ring audit")
        assembly = _assemble_full_color_functions(
            channel_results, family, global_route, structural, readiness_spec
        )
    loaded_after = sorted(set(sys.modules).intersection(FORBIDDEN_TARGET_MODULES))
    if loaded_after:
        raise Phase3H6FullColorProductionError(
            f"external amplitude target loaded during H6 production: {loaded_after}"
        )
    after = _input_snapshot(spec, spec_path, scientific_hash)
    if before != after:
        raise Phase3H6FullColorProductionError("H6 production inputs changed during no-store run")
    core = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": PROOF_STATUS if complete else BLOCKED_STATUS,
        "stage_spec_scientific_sha256": scientific_hash,
        "source_pin_records_sha256": canonical_json_hash(source_records),
        "input_snapshot_sha256": canonical_json_hash([list(row) for row in before]),
        "readiness_no_store_total_root_sha256": readiness_run["no_store_total_root_sha256"],
        "registered_ring_dictionary": dictionary,
        "ordered_blockers": blockers,
        "blocker_count": len(blockers),
        "resource_gate": resource_payload,
        "parallel_ring_channel_results": channel_results,
        "full_color_integrated_function_assembly": assembly,
        "read_only_upstream_cache": True,
        "structural_algebra_used_as_integrated_function_substitute": False,
        "external_target_read": False,
        "known_answer_consumed": False,
        "superseded_root_consumed": False,
        "H6_final_hard_gate_complete": complete,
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


def _build_formal_objects(
    spec: Mapping[str, Any], scientific_hash: str, run: Mapping[str, Any]
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if run.get("H6_final_hard_gate_complete") is not True or run.get("blocker_count") != 0:
        raise Phase3H6FullColorProductionError("blocked production cannot build H6 artifacts")
    contract = make_artifact(
        artifact_type=CONTRACT_TYPE,
        spec_hash=scientific_hash,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": READY_STATUS,
            "amplitude_hard_gate_contract": spec["amplitude_hard_gate_contract"],
            "readiness_no_store_total_root_sha256": run[
                "readiness_no_store_total_root_sha256"
            ],
            "registered_ring_dictionary": run["registered_ring_dictionary"],
            "execution_science_independent_of_worker_count": True,
            "target_unread": True,
        },
    )
    ring_audits = []
    for channel in run["parallel_ring_channel_results"]:
        payload = {key: value for key, value in channel.items() if key != "terms"}
        payload.update(
            {
                "status": READY_STATUS,
                "read_only_upstream_cache": True,
                "external_target_read": False,
            }
        )
        ring_audits.append(
            make_artifact(
                artifact_type=RING_AUDIT_TYPE,
                spec_hash=scientific_hash,
                payload=payload,
                # The external function/route roots are pinned in the payload;
                # bundle DAG dependencies remain closed over bundle members.
                upstream_hashes=[contract["content_hash"]],
            )
        )
    assembly = make_artifact(
        artifact_type=ASSEMBLY_TYPE,
        spec_hash=scientific_hash,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": READY_STATUS,
            "no_store_total_root_sha256": run["no_store_total_root_sha256"],
            "assembly": run["full_color_integrated_function_assembly"],
            "structural_algebra_used_as_integrated_function_substitute": False,
            "external_target_read": False,
        },
        upstream_hashes=[contract["content_hash"]]
        + [artifact["content_hash"] for artifact in ring_audits],
    )
    ready = make_artifact(
        artifact_type=READY_TYPE,
        spec_hash=scientific_hash,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": READY_STATUS,
            "contract_sha256": contract["content_hash"],
            "ordered_ring_audit_sha256s": [
                artifact["content_hash"] for artifact in ring_audits
            ],
            "assembly_sha256": assembly["content_hash"],
            "integrated_function_equality_verified": True,
            "leading_and_subleading_trace_functions_constructed": True,
            "exact_basis_transform_verified": True,
            "functional_COP_U1_decoupling_verified": True,
            "explicit_color_index_function_equality_verified": True,
            "structural_algebra_used_as_integrated_function_substitute": False,
            "external_target_read": False,
            "H6_final_hard_gate_complete": True,
            "scientific_full_numerator_certificate": False,
        },
        upstream_hashes=[assembly["content_hash"]],
    )
    objects = [contract, *ring_audits, assembly, ready]
    mapping = {
        _artifact_path(Path("."), artifact).as_posix().removeprefix("./"): artifact
        for artifact in objects
    }
    manifest = make_bundle_manifest(
        mapping,
        spec_hash=scientific_hash,
        root_hashes=[ready["content_hash"]],
        metadata={"stage_id": STAGE_ID, "phase": "H6_full_color_integrated_function_hard_gate"},
    )
    verify_bundle_manifest(manifest, mapping)
    return objects, manifest


def _atomic_create_once(path: Path, encoded: bytes) -> bool:
    if path.is_symlink():
        raise Phase3H6FullColorProductionError(f"artifact path is symlink: {path}")
    if path.exists():
        if not path.is_file() or path.read_bytes() != encoded:
            raise Phase3H6FullColorProductionError(f"create-once conflict at {path}")
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.parent.is_symlink():
        raise Phase3H6FullColorProductionError(f"artifact parent is symlink: {path.parent}")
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
                raise Phase3H6FullColorProductionError(f"create-once conflict at {path}")
            return False
    finally:
        temporary.unlink(missing_ok=True)


def _formal_inventory(root: Path) -> tuple[str, ...]:
    if not root.exists():
        return ()
    if root.is_symlink() or not root.is_dir():
        raise Phase3H6FullColorProductionError("formal root is not a real directory")
    allowed = {
        CONTRACT_TYPE,
        RING_AUDIT_TYPE,
        ASSEMBLY_TYPE,
        READY_TYPE,
        BUNDLE_MANIFEST_TYPE,
        CLEAN_TYPE,
    }
    files = []
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise Phase3H6FullColorProductionError("formal tree contains a symlink")
        relative = path.relative_to(root)
        if path.is_dir():
            if len(relative.parts) != 1 or path.name not in allowed:
                raise Phase3H6FullColorProductionError(
                    f"unexpected formal directory: {relative.as_posix()}"
                )
        elif path.is_file():
            files.append(relative.as_posix())
        else:
            raise Phase3H6FullColorProductionError("unexpected formal tree entry")
    return tuple(files)


def _tree_snapshot(root: Path) -> tuple[tuple[Any, ...], ...]:
    if not root.exists():
        return ()
    _formal_inventory(root)
    rows = []
    for path in sorted(root.rglob("*")):
        stat = path.stat()
        relative = path.relative_to(root).as_posix()
        if path.is_dir():
            rows.append(("dir", relative, stat.st_mode, stat.st_mtime_ns))
        else:
            rows.append(
                ("file", relative, stat.st_mode, stat.st_size, stat.st_mtime_ns, _sha256_file(path))
            )
    return tuple(rows)


def _validate_build_tree(
    root: Path,
    objects: Sequence[Mapping[str, Any]],
    manifest: Mapping[str, Any],
    clean_sha256: str | None = None,
) -> None:
    expected = {
        _artifact_path(root, artifact).relative_to(root).as_posix()
        for artifact in (*objects, manifest)
    }
    if clean_sha256 is not None:
        expected.add((Path(CLEAN_TYPE) / f"{clean_sha256}.json").as_posix())
    if set(_formal_inventory(root)) != expected:
        raise Phase3H6FullColorProductionError("formal inventory changed")
    for artifact in (*objects, manifest):
        stored = read_artifact(
            _artifact_path(root, artifact), expected_content_hash=artifact["content_hash"]
        )
        if canonical_json_bytes(stored) != canonical_json_bytes(dict(artifact)):
            raise Phase3H6FullColorProductionError("stored formal object changed")
    verify_bundle_manifest(_artifact_path(root, manifest), bundle_root=root)


def _registered_build_roots(objects: Sequence[Mapping[str, Any]], manifest: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "contract_sha256": objects[0]["content_hash"],
        "ordered_ring_audit_sha256s": [
            artifact["content_hash"] for artifact in objects[1 : 1 + RING_COUNT]
        ],
        "assembly_sha256": objects[1 + RING_COUNT]["content_hash"],
        "ready_sha256": objects[2 + RING_COUNT]["content_hash"],
        "manifest_sha256": manifest["content_hash"],
    }


def build_and_write_phase3_h6_full_color_amplitude(
    spec_path: Path = DEFAULT_SPEC_PATH,
    *,
    artifact_root: Path = DEFAULT_ARTIFACT_ROOT,
    workers: int | None = None,
    resource_probe: Callable[[Sequence[str]], ResourceState] | None = None,
) -> dict[str, Any]:
    spec, _raw, scientific_hash = load_spec(spec_path)
    registry = spec["formal_promotion_registry"]
    if spec["status"] != REGISTERED_STATUS or registry["promotion_authorized"] is not True:
        raise Phase3H6FullColorProductionError("H6 production formal build is not authorized")
    run = run_phase3_h6_full_color_amplitude_no_store(
        spec_path, workers=workers, resource_probe=resource_probe
    )
    objects, manifest = _build_formal_objects(spec, scientific_hash, run)
    roots = _registered_build_roots(objects, manifest)
    if any(registry[key] != value for key, value in roots.items()):
        raise Phase3H6FullColorProductionError("registered formal build roots changed")
    root = artifact_root.resolve()
    if _formal_inventory(root):
        _validate_build_tree(root, objects, manifest)
    writes = 0
    write_order = []
    for artifact in (*objects, manifest):
        if _atomic_create_once(_artifact_path(root, artifact), _artifact_bytes(artifact)):
            writes += 1
            write_order.append(artifact["artifact_type"])
    _validate_build_tree(root, objects, manifest)
    if write_order and write_order[-1] != BUNDLE_MANIFEST_TYPE:
        raise Phase3H6FullColorProductionError("build manifest was not written root-last")
    return {
        "ok": True,
        "status": READY_STATUS,
        **roots,
        "formal_write_count": writes,
        "write_order": write_order,
        "build_manifest_root_last": True,
        "clean_replay_written": False,
        "external_target_read": False,
    }


def _make_clean(
    scientific_hash: str,
    run: Mapping[str, Any],
    objects: Sequence[Mapping[str, Any]],
    manifest: Mapping[str, Any],
) -> dict[str, Any]:
    roots = _registered_build_roots(objects, manifest)
    return make_artifact(
        artifact_type=CLEAN_TYPE,
        spec_hash=scientific_hash,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": READY_STATUS,
            "fresh_no_store_total_root_sha256": run["no_store_total_root_sha256"],
            **roots,
            "fresh_readiness_dictionary_12_functions_12_routes_reopened": True,
            "fresh_12x22_COP_and_explicit_color_function_checks_rederived": True,
            "stored_build_byte_identical_to_fresh_rederivation": True,
            "clean_replay_root_last": True,
            "external_target_read": False,
        },
        upstream_hashes=[manifest["content_hash"], roots["ready_sha256"]],
    )


def replay_and_promote_phase3_h6_full_color_amplitude(
    spec_path: Path = DEFAULT_SPEC_PATH,
    *,
    artifact_root: Path = DEFAULT_ARTIFACT_ROOT,
    workers: int | None = None,
    resource_probe: Callable[[Sequence[str]], ResourceState] | None = None,
) -> dict[str, Any]:
    spec, _raw, scientific_hash = load_spec(spec_path)
    registry = spec["formal_promotion_registry"]
    if spec["status"] != REGISTERED_STATUS or registry["formal_replay_authorized"] is not True:
        raise Phase3H6FullColorProductionError("H6 production formal replay is not authorized")
    root = artifact_root.resolve(strict=True)
    run = run_phase3_h6_full_color_amplitude_no_store(
        spec_path, workers=workers, resource_probe=resource_probe
    )
    objects, manifest = _build_formal_objects(spec, scientific_hash, run)
    roots = _registered_build_roots(objects, manifest)
    if any(registry[key] != value for key, value in roots.items()):
        raise Phase3H6FullColorProductionError("fresh replay changed formal build roots")
    registered_clean = registry["clean_replay_sha256"]
    clean_is_registered = registered_clean != "DRAFT_PENDING_REPLAY"
    _validate_build_tree(root, objects, manifest, registered_clean if clean_is_registered else None)
    before = _tree_snapshot(root)
    clean = _make_clean(scientific_hash, run, objects, manifest)
    if clean_is_registered and _require_hash(registered_clean, "clean replay") != clean["content_hash"]:
        raise Phase3H6FullColorProductionError("registered clean replay root changed")
    wrote = False
    if clean_is_registered:
        stored = read_artifact(
            _artifact_path(root, clean), expected_content_hash=clean["content_hash"]
        )
        if canonical_json_bytes(stored) != canonical_json_bytes(clean):
            raise Phase3H6FullColorProductionError("stored clean replay changed")
    else:
        wrote = _atomic_create_once(_artifact_path(root, clean), _artifact_bytes(clean))
        if not wrote:
            raise Phase3H6FullColorProductionError("fresh clean replay was not appended")
    _validate_build_tree(root, objects, manifest, clean["content_hash"])
    after = _tree_snapshot(root)
    if clean_is_registered and before != after:
        raise Phase3H6FullColorProductionError("registered replay mutated the formal tree")
    if not clean_is_registered:
        before_files = {row[1] for row in before if row and row[0] == "file"}
        new_files = set(_formal_inventory(root)) - before_files
        expected_new = (Path(CLEAN_TYPE) / f"{clean['content_hash']}.json").as_posix()
        if new_files != {expected_new}:
            raise Phase3H6FullColorProductionError("clean replay was not sole root-last append")
    return {
        "ok": True,
        "status": READY_STATUS,
        "clean_replay_sha256": clean["content_hash"],
        "formal_write_count": int(wrote),
        "clean_replay_root_last": True,
        "registered_public_replay_zero_write": clean_is_registered,
        "external_target_read": False,
    }


__all__ = [
    "ASSEMBLY_TYPE",
    "BLOCKED_STATUS",
    "CLEAN_TYPE",
    "CONTRACT_TYPE",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_SPEC_PATH",
    "FUNCTION_FAMILY_TYPE",
    "GLOBAL_ROUTE_TYPE",
    "Phase3H6FullColorProductionError",
    "READY_TYPE",
    "REGISTERED_STATUS",
    "RING_AUDIT_TYPE",
    "RING_FUNCTION_TYPE",
    "RING_ROUTE_TYPE",
    "ResourceState",
    "STAGE_ID",
    "build_and_write_phase3_h6_full_color_amplitude",
    "inspect_resource_state",
    "load_spec",
    "replay_and_promote_phase3_h6_full_color_amplitude",
    "run_phase3_h6_full_color_amplitude_no_store",
]
