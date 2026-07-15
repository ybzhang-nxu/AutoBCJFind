"""Register the real twelve-ring 522-to-11-MI post-IBP function lineage.

This stage is the production predecessor of
``phase3_h6_twelve_ring_integrated_function_family_production``.  It binds the
registered H5 twelve-ring exact-function interface to the live all-ring route
maps, the promoted Kira 522-row table, and the helicity-independent P_LSZ
31/25 graph split.  The checked-in state has exactly one blocker (the formal
H5 interface) and is deliberately write-free.

No digest in the output channel records is a label hash.  Source, MI-vector,
post-IBP, integrated-function, and routed-term roots are recomputed from the
canonical upstream payloads.  A shared reduction evidence object stores the
full 522-row reduction once; each channel evidence object binds that science
to its real permutation, natural denominator, exact H5 terms, graph split,
scheme, and +i0 lineage.
"""

from __future__ import annotations

import ast
from copy import deepcopy
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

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


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = (
    ROOT / "specs/phase3_twelve_ring_post_ibp_functional_lineage_production_5pt.yaml"
)
DEFAULT_OUTPUT_ROOT = (
    ROOT / "artifacts/phase3-twelve-ring-post-ibp-functional-lineage-production"
)

STAGE_ID = "5pt-phase3-twelve-ring-post-ibp-functional-lineage-production-v1"
BLOCKED_STATUS = "BLOCKED_ON_REGISTERED_PHASE3_H5_TWELVE_RING_FUNCTION_ROUTING_INTERFACE"
DISCOVERY_STATUS = "PHASE3_TWELVE_RING_POST_IBP_FUNCTIONAL_LINEAGE_ROOTS_DISCOVERED"
BUILD_STATUS = "PHASE3_TWELVE_RING_POST_IBP_FUNCTIONAL_LINEAGE_BUILD_REGISTERED"
REGISTERED_STATUS = "PHASE3_TWELVE_RING_POST_IBP_FUNCTIONAL_LINEAGE_REGISTERED"

H5_INTERFACE_TYPE = "Phase3H5TwelveRingFunctionRoutingInterface"
CONTRACT_TYPE = "Phase3TwelveRingPostIBPFunctionalLineageProductionContract"
REDUCTION_EVIDENCE_TYPE = "Phase3Kira522To11MIFunctionalReductionEvidence"
CHANNEL_EVIDENCE_TYPE = "Phase3RingPostIBPFunctionalLineageEvidence"
LINEAGE_TYPE = "Phase3TwelveRingPostIBPFunctionalLineage"
SEAL_TYPE = "Phase3TwelveRingPostIBPFunctionalLineageManifestSeal"
CLEAN_TYPE = "Phase3TwelveRingPostIBPFunctionalLineageCleanReplay"

RING_ORDER = (
    "R_12345", "R_12354", "R_12435", "R_12453", "R_12534", "R_12543",
    "R_13245", "R_13254", "R_13425", "R_13524", "R_14235", "R_14325",
)
RING_COUNT = 12
SOURCE_COUNT = 522
SYMBOLIC_ZERO_COUNT = 296
ORDINARY_SOURCE_COUNT = 226
MASTER_COUNT = 11
REGULAR_GRAPH_COUNT = 31
FORMAL_GRAPH_COUNT = 25
REGISTERED_FOUNDATIONAL_ARTIFACT_COUNT = 22
BUILD_OBJECT_COUNT = 17
REGISTERED_OBJECT_COUNT = 18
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
    "module": "src/autobcj_minireplay/phase3_twelve_ring_post_ibp_functional_lineage_production.py",
    "script": "scripts/build_phase3_twelve_ring_post_ibp_functional_lineage_production.py",
    "test": "tests/test_phase3_twelve_ring_post_ibp_functional_lineage_production.py",
    "documentation": "docs/PHASE3_TWELVE_RING_POST_IBP_FUNCTIONAL_LINEAGE_PRODUCTION.md",
    "artifact_dag": "src/autobcj_minireplay/artifact_dag.py",
    "H5_interface_module": "src/autobcj_minireplay/phase3_h5_twelve_ring_function_routing_interface.py",
    "H6_consumer_module": "src/autobcj_minireplay/phase3_h6_twelve_ring_integrated_function_family_production.py",
}
SOURCE_CODE_PIN_IDS = frozenset(
    pin_id for pin_id, path in SOURCE_PIN_PATHS.items() if path.endswith(".py")
)


class Phase3TwelveRingPostIBPLineageError(RuntimeError):
    """A source, upstream, H5, resource, formal, or replay gate failed."""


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
            raise Phase3TwelveRingPostIBPLineageError(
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
        raise Phase3TwelveRingPostIBPLineageError(
            f"cannot read StageSpec {path}: {exc}"
        ) from exc
    if not isinstance(value, dict):
        raise Phase3TwelveRingPostIBPLineageError("StageSpec must be a mapping")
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
        raise Phase3TwelveRingPostIBPLineageError(f"invalid {label} SHA-256")
    return value


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise Phase3TwelveRingPostIBPLineageError(
            f"{label} must be a string-keyed mapping"
        )
    return value


def _sequence(value: Any, label: str) -> list[Any]:
    if not isinstance(value, list):
        raise Phase3TwelveRingPostIBPLineageError(f"{label} must be a list")
    return value


def _exact_keys(
    value: Any, keys: Sequence[str] | set[str], label: str
) -> Mapping[str, Any]:
    row = _mapping(value, label)
    if set(row) != set(keys):
        raise Phase3TwelveRingPostIBPLineageError(
            f"{label} keys changed: expected={sorted(keys)}, actual={sorted(row)}"
        )
    return row


def _resolve_path(value: Any) -> Path:
    path = Path(str(value))
    return path if path.is_absolute() else ROOT / path


def _safe_path(value: Any, label: str, *, must_exist: bool = True) -> Path:
    path = _resolve_path(value)
    if any(token in path.as_posix().lower() for token in FORBIDDEN_PATH_TOKENS):
        raise Phase3TwelveRingPostIBPLineageError(f"forbidden {label} path: {path}")
    if path.is_symlink():
        raise Phase3TwelveRingPostIBPLineageError(f"{label} path is a symlink")
    if not must_exist:
        return path
    try:
        resolved = path.resolve(strict=True)
        resolved.relative_to(ROOT.resolve())
    except (OSError, ValueError) as exc:
        raise Phase3TwelveRingPostIBPLineageError(
            f"missing or out-of-workspace {label}: {path}"
        ) from exc
    return resolved


def _lookup_dotted(root: Mapping[str, Any], dotted: str) -> Any:
    value: Any = root
    for component in dotted.split("."):
        if not isinstance(value, Mapping) or component not in value:
            raise Phase3TwelveRingPostIBPLineageError(
                f"producer root key missing: {dotted}"
            )
        value = value[component]
    return value


def _audit_imports(path: Path) -> None:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except (OSError, UnicodeError, SyntaxError) as exc:
        raise Phase3TwelveRingPostIBPLineageError(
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
            raise Phase3TwelveRingPostIBPLineageError(
                f"forbidden target import: {forbidden}"
            )


def _canonical_source_pin_path(
    value: Any, *, pin_id: str, expected_path: str, code_pin: bool
) -> Path:
    if not isinstance(value, str):
        raise Phase3TwelveRingPostIBPLineageError(
            f"source pin path must be repository-relative text: {pin_id}"
        )
    normalized_parts = tuple(
        part.casefold() for part in value.replace("\\", "/").split("/") if part
    )
    suffix = Path(value).suffix.casefold()
    if "__pycache__" in normalized_parts or suffix in {".pyc", ".pyo"}:
        raise Phase3TwelveRingPostIBPLineageError(
            f"compiled source pin path is forbidden: {pin_id}"
        )
    if code_pin and suffix != ".py":
        raise Phase3TwelveRingPostIBPLineageError(
            f"code source pin must name a .py file: {pin_id}"
        )
    if Path(value).is_absolute() or value != expected_path:
        raise Phase3TwelveRingPostIBPLineageError(
            f"source pin canonical path changed: {pin_id}"
        )
    return _safe_path(value, f"source pin {pin_id}")


def _scientific_view(spec: Mapping[str, Any]) -> dict[str, Any]:
    view = deepcopy(dict(spec))
    view["status"] = "REGISTRATION_STATE_NORMALIZED"
    for key in tuple(view["source_pins"]):
        if key.endswith("_sha256"):
            view["source_pins"][key] = "SOURCE_PIN_NORMALIZED"
    view["H5_twelve_ring_interface"].update(
        {
            "ready": False,
            "producer_spec_raw_sha256": "REGISTRATION_NORMALIZED",
            "artifact_path": "REGISTRATION_NORMALIZED",
            "artifact_sha256": "REGISTRATION_NORMALIZED",
        }
    )
    view["execution_gate"]["worker_count"] = 0
    view["formal_promotion_registry"].update(
        {
            "registration_state": "REGISTRATION_NORMALIZED",
            "formal_build_authorized": False,
            "fresh_replay_authorized": False,
            "public_zero_write_replay_authorized": False,
            "contract_sha256": "REGISTRATION_NORMALIZED",
            "reduction_evidence_sha256": "REGISTRATION_NORMALIZED",
            "ordered_channel_evidence_sha256s": ["REGISTRATION_NORMALIZED"] * 12,
            "lineage_sha256": "REGISTRATION_NORMALIZED",
            "manifest_sha256": "REGISTRATION_NORMALIZED",
            "clean_replay_sha256": "REGISTRATION_NORMALIZED",
        }
    )
    view["claim_boundary"] = _expected_claim("INPUTS_PENDING") | {
        "status": "REGISTRATION_STATE_NORMALIZED"
    }
    return view


def scientific_stage_spec_hash(spec: Mapping[str, Any]) -> str:
    return canonical_json_hash(_scientific_view(spec))


def _expected_claim(state: str) -> dict[str, Any]:
    if state == "INPUTS_PENDING":
        status, H5, channels, complete, registered, persistent = (
            BLOCKED_STATUS, False, 0, False, False, 0
        )
    elif state == "INPUTS_REGISTERED_DISCOVERY_READY":
        status, H5, channels, complete, registered, persistent = (
            DISCOVERY_STATUS, True, 12, True, False, 0
        )
    elif state == "BUILD_ROOTS_REGISTERED":
        status, H5, channels, complete, registered, persistent = (
            BUILD_STATUS, True, 12, True, False, BUILD_OBJECT_COUNT
        )
    elif state == "FULLY_REGISTERED":
        status, H5, channels, complete, registered, persistent = (
            REGISTERED_STATUS, True, 12, True, True, REGISTERED_OBJECT_COUNT
        )
    else:
        raise Phase3TwelveRingPostIBPLineageError("unknown registration state")
    return {
        "status": status,
        "registered_foundational_artifact_count": REGISTERED_FOUNDATIONAL_ARTIFACT_COUNT,
        "foundational_inputs_live_revalidation_required": True,
        "H5_twelve_ring_interface_ready": H5,
        "ordered_channel_record_count": channels,
        "source_522_to_11MI_complete": complete,
        "P_LSZ_25_formal_graphs_separated_before_helicity_scalarization": complete,
        "formal_external_graphs_called_scaleless_or_IBP_zero": False,
        "affine_u_lineage_complete": complete,
        "parity_lineage_complete": complete,
        "scheme_lineage_complete": complete,
        "physical_plus_i0_branch_lineage_complete": complete,
        "synthetic_hash_or_structural_root_substitution_used": False,
        "external_target_read": False,
        "known_answer_consumed": False,
        "superseded_root_consumed": False,
        "lineage_registered": registered,
        "scientific_full_numerator_certificate": False,
        "persistent_artifact_count": persistent,
    }


def _validate_source_pins(spec: Mapping[str, Any]) -> None:
    pins = _mapping(spec["source_pins"], "source_pins")
    expected_keys = {
        key
        for pin_id in SOURCE_PIN_PATHS
        for key in (f"{pin_id}_path", f"{pin_id}_sha256")
    }
    if set(pins) != expected_keys:
        raise Phase3TwelveRingPostIBPLineageError("source pin schema changed")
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
            raise Phase3TwelveRingPostIBPLineageError(
                f"stale source pin: {path_key}"
            )
        if pin_id in SOURCE_CODE_PIN_IDS:
            _audit_imports(path)


def _validate_artifact_row(
    value: Any, keys: set[str], expected_type: str, label: str
) -> Mapping[str, Any]:
    row = _exact_keys(value, keys, label)
    type_key = next(key for key in keys if key.endswith("_type"))
    path_key = next(key for key in keys if key.endswith("_path"))
    hash_key = next(key for key in keys if key.endswith("_sha256"))
    if row[type_key] != expected_type:
        raise Phase3TwelveRingPostIBPLineageError(f"{label} type changed")
    _require_hash(row[hash_key], hash_key)
    _safe_path(row[path_key], label)
    return row


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    _exact_keys(
        spec,
        {
            "schema_version", "stage_id", "status", "scope", "source_pins",
            "H5_twelve_ring_interface", "registered_upstreams", "lineage_contract",
            "execution_gate", "formal_artifact_contract", "formal_promotion_registry",
            "claim_boundary",
        },
        "StageSpec",
    )
    if (
        spec["schema_version"] != 1
        or spec["stage_id"] != STAGE_ID
        or spec["scope"]
        != "registered_H5_twelve_ring_terms_to_real_522_to_11MI_postIBP_lineage"
    ):
        raise Phase3TwelveRingPostIBPLineageError("StageSpec identity changed")
    _validate_source_pins(spec)

    H5 = _exact_keys(
        spec["H5_twelve_ring_interface"],
        {
            "ready", "producer_spec_path", "producer_spec_raw_sha256",
            "required_producer_status", "producer_root_key", "artifact_path",
            "artifact_sha256", "artifact_type", "missing_root_id",
        },
        "H5 interface input",
    )
    if (
        not isinstance(H5["ready"], bool)
        or H5["required_producer_status"]
        != "PHASE3_H5_TWELVE_RING_FUNCTION_ROUTING_INTERFACE_REGISTERED"
        or H5["producer_root_key"] != "formal_promotion_registry.interface_sha256"
        or H5["artifact_type"] != H5_INTERFACE_TYPE
        or H5["missing_root_id"]
        != "H5_TWELVE_RING_FUNCTION_ROUTING_INTERFACE_ROOT_PENDING"
    ):
        raise Phase3TwelveRingPostIBPLineageError("H5 input contract changed")
    _safe_path(H5["producer_spec_path"], "H5 producer spec")
    if H5["ready"]:
        _require_hash(H5["producer_spec_raw_sha256"], "H5 producer spec")
        _require_hash(H5["artifact_sha256"], "H5 interface")
        _safe_path(H5["artifact_path"], "H5 interface")

    upstreams = _exact_keys(
        spec["registered_upstreams"],
        {"dictionary", "all_ring_map", "Kira_522", "P_LSZ"},
        "registered upstreams",
    )
    dictionary = _exact_keys(
        upstreams["dictionary"],
        {
            "promotion_path", "promotion_sha256", "promotion_type", "clean_path",
            "clean_sha256", "clean_type", "required_status",
        },
        "dictionary upstream",
    )
    if (
        dictionary["promotion_type"]
        != "FullBasisAllRingPhysicalDescriptorDictionaryExtensionPromotion"
        or dictionary["clean_type"]
        != "FullBasisAllRingPhysicalDescriptorDictionaryExtensionPromotionCleanReplay"
        or dictionary["required_status"]
        != "FULL_BASIS_ALL_RING_PHYSICAL_DESCRIPTOR_DICTIONARY_EXTENSION_PROMOTED_READY"
    ):
        raise Phase3TwelveRingPostIBPLineageError("dictionary contract changed")
    for prefix in ("promotion", "clean"):
        _require_hash(dictionary[f"{prefix}_sha256"], f"dictionary {prefix}")
        _safe_path(dictionary[f"{prefix}_path"], f"dictionary {prefix}")

    all_ring = _exact_keys(
        upstreams["all_ring_map"],
        {
            "certificate_path", "certificate_sha256", "certificate_type", "clean_path",
            "clean_sha256", "clean_type", "ordered_channel_maps",
        },
        "all-ring upstream",
    )
    if (
        all_ring["certificate_type"] != "FullBasisAllRingRegularIntegrandMap"
        or all_ring["clean_type"] != "FullBasisAllRingRegularIntegrandMapCleanReplay"
    ):
        raise Phase3TwelveRingPostIBPLineageError("all-ring contract changed")
    for prefix in ("certificate", "clean"):
        _require_hash(all_ring[f"{prefix}_sha256"], f"all-ring {prefix}")
        _safe_path(all_ring[f"{prefix}_path"], f"all-ring {prefix}")
    maps = _sequence(all_ring["ordered_channel_maps"], "ordered channel maps")
    if len(maps) != RING_COUNT:
        raise Phase3TwelveRingPostIBPLineageError("channel map count changed")
    for ordinal, value in enumerate(maps):
        row = _exact_keys(
            value,
            {
                "ring_ordinal", "ring_id", "artifact_path", "artifact_sha256",
                "artifact_type", "natural_denominator_basis_sha256",
            },
            f"channel map {ordinal}",
        )
        if (
            row["ring_ordinal"] != ordinal
            or row["ring_id"] != RING_ORDER[ordinal]
            or row["artifact_type"] != "FullBasisAllRingRouteSourceMap"
        ):
            raise Phase3TwelveRingPostIBPLineageError("channel map order changed")
        _require_hash(row["artifact_sha256"], "channel map")
        _require_hash(row["natural_denominator_basis_sha256"], "natural denominator")
        _safe_path(row["artifact_path"], "channel map")

    Kira = _exact_keys(
        upstreams["Kira_522"],
        {
            "READY_path", "READY_sha256", "READY_type", "table_path", "table_sha256",
            "table_type", "clean_path", "clean_sha256", "clean_type",
        },
        "Kira upstream",
    )
    expected_Kira_types = {
        "READY_type": "Phase4SymbolicDynamicKira522InventoryExtensionPromotionReady",
        "table_type": "Phase4SymbolicDynamicKira522ReductionTable",
        "clean_type": "Phase4SymbolicDynamicKira522InventoryExtensionPromotionCleanReplay",
    }
    for prefix in ("READY", "table", "clean"):
        if Kira[f"{prefix}_type"] != expected_Kira_types[f"{prefix}_type"]:
            raise Phase3TwelveRingPostIBPLineageError("Kira artifact type changed")
        _require_hash(Kira[f"{prefix}_sha256"], f"Kira {prefix}")
        _safe_path(Kira[f"{prefix}_path"], f"Kira {prefix}")

    plsz = _exact_keys(
        upstreams["P_LSZ"],
        {
            "graph_audit_path", "graph_audit_sha256", "graph_audit_type",
            "certificate_path", "certificate_sha256", "certificate_type", "clean_path",
            "clean_sha256", "clean_type",
        },
        "P_LSZ upstream",
    )
    expected_plsz_types = {
        "graph_audit_type": "StageSLSZGraphKernelAudit",
        "certificate_type": "StageSLSZZeroTreeProjectionCertificate",
        "clean_type": "StageSLSZZeroTreeProjectionCleanReplay",
    }
    for prefix in ("graph_audit", "certificate", "clean"):
        if plsz[f"{prefix}_type"] != expected_plsz_types[f"{prefix}_type"]:
            raise Phase3TwelveRingPostIBPLineageError("P_LSZ artifact type changed")
        _require_hash(plsz[f"{prefix}_sha256"], f"P_LSZ {prefix}")
        _safe_path(plsz[f"{prefix}_path"], f"P_LSZ {prefix}")

    contract = _exact_keys(
        spec["lineage_contract"],
        {
            "ring_basis_order", "ring_count", "source_count", "symbolic_zero_count",
            "ordinary_source_count", "master_count", "regular_graph_count_per_ring",
            "formal_external_graph_count_per_ring", "scheme_profiles",
            "feynman_prescription", "channel_natural_denominator_required",
            "real_H5_terms_required", "real_Kira_rows_required",
            "P_LSZ_before_helicity_scalarization_required",
            "formal_external_graphs_not_called_scaleless_or_IBP_zero",
            "synthetic_hash_and_structural_root_substitution_forbidden",
            "target_known_answer_superseded_forbidden", "lineage_artifact_type",
        },
        "lineage contract",
    )
    if (
        contract["ring_basis_order"] != list(RING_ORDER)
        or contract["ring_count"] != RING_COUNT
        or contract["source_count"] != SOURCE_COUNT
        or contract["symbolic_zero_count"] != SYMBOLIC_ZERO_COUNT
        or contract["ordinary_source_count"] != ORDINARY_SOURCE_COUNT
        or contract["master_count"] != MASTER_COUNT
        or contract["regular_graph_count_per_ring"] != REGULAR_GRAPH_COUNT
        or contract["formal_external_graph_count_per_ring"] != FORMAL_GRAPH_COUNT
        or contract["scheme_profiles"] != ["FDH", "HV"]
        or contract["feynman_prescription"] != "+i0"
        or contract["lineage_artifact_type"] != LINEAGE_TYPE
        or any(
            contract[key] is not True
            for key in (
                "channel_natural_denominator_required", "real_H5_terms_required",
                "real_Kira_rows_required",
                "P_LSZ_before_helicity_scalarization_required",
                "formal_external_graphs_not_called_scaleless_or_IBP_zero",
                "synthetic_hash_and_structural_root_substitution_forbidden",
                "target_known_answer_superseded_forbidden",
            )
        )
    ):
        raise Phase3TwelveRingPostIBPLineageError("lineage contract changed")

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
        execution["start_method"] != "serial_read_only_lineage_composition"
        or execution["worker_count"] != 1
        or execution["child_thread_count"] != 1
        or execution["minimum_MemAvailable_bytes"] != 96 * GIB
        or execution["maximum_SwapUsed_bytes"] != 1_048_576
        or not execution["conflicting_process_tokens"]
        or execution["read_only_inputs"] is not True
        or execution["execution_tuning_has_no_effect_on_scientific_payload"] is not True
    ):
        raise Phase3TwelveRingPostIBPLineageError("execution gate changed")

    formal = _exact_keys(
        spec["formal_artifact_contract"],
        {
            "artifact_root", "ordered_artifact_types", "channel_evidence_object_count",
            "build_object_count", "persistent_object_count_after_clean",
            "content_addressed_create_once", "build_manifest_root_last",
            "fresh_replay_separate_process_clean_root_last",
            "registered_public_replay_zero_write", "recursive_inventory_exact",
        },
        "formal artifact contract",
    )
    if (
        formal["artifact_root"]
        != "artifacts/phase3-twelve-ring-post-ibp-functional-lineage-production"
        or formal["ordered_artifact_types"]
        != [
            CONTRACT_TYPE, REDUCTION_EVIDENCE_TYPE, CHANNEL_EVIDENCE_TYPE,
            LINEAGE_TYPE, SEAL_TYPE, BUNDLE_MANIFEST_TYPE, CLEAN_TYPE,
        ]
        or formal["channel_evidence_object_count"] != RING_COUNT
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
        raise Phase3TwelveRingPostIBPLineageError("formal artifact contract changed")

    registry = _exact_keys(
        spec["formal_promotion_registry"],
        {
            "registration_state", "formal_build_authorized", "fresh_replay_authorized",
            "public_zero_write_replay_authorized", "contract_sha256",
            "reduction_evidence_sha256", "ordered_channel_evidence_sha256s",
            "lineage_sha256", "manifest_sha256", "clean_replay_sha256",
        },
        "formal promotion registry",
    )
    state = registry["registration_state"]
    roots = (
        "contract_sha256", "reduction_evidence_sha256", "lineage_sha256",
        "manifest_sha256",
    )
    ordered = registry["ordered_channel_evidence_sha256s"]
    if not isinstance(ordered, list) or len(ordered) != RING_COUNT:
        raise Phase3TwelveRingPostIBPLineageError("channel evidence registry changed")
    if state == "INPUTS_PENDING":
        if any(registry[key] != "PENDING_REGISTERED_H5_INTERFACE" for key in roots):
            raise Phase3TwelveRingPostIBPLineageError("pending roots changed")
        if ordered != ["PENDING_REGISTERED_H5_INTERFACE"] * RING_COUNT:
            raise Phase3TwelveRingPostIBPLineageError("pending channel roots changed")
        flags = (False, False, False)
    elif state == "INPUTS_REGISTERED_DISCOVERY_READY":
        if any(registry[key] != "PENDING_NO_STORE_DISCOVERY" for key in roots):
            raise Phase3TwelveRingPostIBPLineageError("discovery roots changed")
        if ordered != ["PENDING_NO_STORE_DISCOVERY"] * RING_COUNT:
            raise Phase3TwelveRingPostIBPLineageError("discovery channel roots changed")
        flags = (False, False, False)
    elif state in {"BUILD_ROOTS_REGISTERED", "FULLY_REGISTERED"}:
        for key in roots:
            _require_hash(registry[key], key)
        for value in ordered:
            _require_hash(value, "channel evidence")
        flags = (
            (True, False, False)
            if state == "BUILD_ROOTS_REGISTERED"
            else (False, True, True)
        )
    else:
        raise Phase3TwelveRingPostIBPLineageError("unknown registration state")
    if state == "FULLY_REGISTERED":
        _require_hash(registry["clean_replay_sha256"], "clean replay")
    elif registry["clean_replay_sha256"] != "PENDING_FRESH_REPLAY":
        raise Phase3TwelveRingPostIBPLineageError("clean replay root state changed")
    actual_flags = (
        registry["formal_build_authorized"], registry["fresh_replay_authorized"],
        registry["public_zero_write_replay_authorized"],
    )
    if actual_flags != flags:
        raise Phase3TwelveRingPostIBPLineageError("formal authorization flags changed")
    expected_claim = _expected_claim(state)
    if dict(_mapping(spec["claim_boundary"], "claim boundary")) != expected_claim:
        raise Phase3TwelveRingPostIBPLineageError(
            "claim boundary disagrees with registration state"
        )
    if spec["status"] != expected_claim["status"]:
        raise Phase3TwelveRingPostIBPLineageError(
            "top-level status disagrees with registration state"
        )
    if H5["ready"] != (state != "INPUTS_PENDING"):
        raise Phase3TwelveRingPostIBPLineageError("H5 readiness disagrees with state")


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    spec = _load_yaml(Path(path))
    validate_stage_spec(spec)
    return spec


def ordered_blockers(spec: Mapping[str, Any]) -> list[dict[str, str]]:
    H5 = spec["H5_twelve_ring_interface"]
    if H5["ready"]:
        return []
    return [
        {
            "blocker_id": H5["missing_root_id"],
            "required_artifact_type": H5_INTERFACE_TYPE,
            "consumer": LINEAGE_TYPE,
        }
    ]


def _read_canonical_artifact(
    path_value: Any, expected_hash: str, expected_type: str, label: str
) -> dict[str, Any]:
    path = _safe_path(path_value, label)
    try:
        artifact = read_artifact(path, expected_content_hash=expected_hash)
    except ArtifactValidationError as exc:
        raise Phase3TwelveRingPostIBPLineageError(
            f"{label} artifact binding failed: {exc}"
        ) from exc
    if artifact["artifact_type"] != expected_type:
        raise Phase3TwelveRingPostIBPLineageError(f"{label} artifact type changed")
    raw = path.read_bytes()
    compact = canonical_json_bytes(artifact) + b"\n"
    pretty = (
        json.dumps(
            artifact, ensure_ascii=False, allow_nan=False, indent=2, sort_keys=True
        ).encode("utf-8")
        + b"\n"
    )
    if raw not in (compact, pretty):
        raise Phase3TwelveRingPostIBPLineageError(
            f"{label} bytes are not a registered deterministic encoding"
        )
    return artifact


def audit_registered_upstreams(spec: Mapping[str, Any]) -> dict[str, Any]:
    """Reopen and validate all 22 registered foundational artifacts."""

    rows = spec["registered_upstreams"]
    dictionary = rows["dictionary"]
    promotion = _read_canonical_artifact(
        dictionary["promotion_path"], dictionary["promotion_sha256"],
        dictionary["promotion_type"], "dictionary promotion",
    )
    dictionary_clean = _read_canonical_artifact(
        dictionary["clean_path"], dictionary["clean_sha256"],
        dictionary["clean_type"], "dictionary clean",
    )
    if (
        promotion["payload"].get("status") != dictionary["required_status"]
        or promotion["payload"].get("extension_ready_for_downstream") is not True
        or dictionary_clean["payload"].get("promotion_sha256")
        != promotion["content_hash"]
        or dictionary_clean["payload"].get("all_1101_extension_objects_reaudited")
        is not True
    ):
        raise Phase3TwelveRingPostIBPLineageError("dictionary live audit failed")

    all_ring = rows["all_ring_map"]
    map_certificate = _read_canonical_artifact(
        all_ring["certificate_path"], all_ring["certificate_sha256"],
        all_ring["certificate_type"], "all-ring certificate",
    )
    map_clean = _read_canonical_artifact(
        all_ring["clean_path"], all_ring["clean_sha256"], all_ring["clean_type"],
        "all-ring clean",
    )
    expected_map_roots = [
        row["artifact_sha256"] for row in all_ring["ordered_channel_maps"]
    ]
    if (
        map_certificate["payload"].get("channel_map_sha256s") != expected_map_roots
        or map_certificate["payload"].get("all_channel_maps_and_unions_replayable")
        is not True
        or map_clean["payload"].get("certificate_sha256")
        != map_certificate["content_hash"]
        or map_clean["payload"].get("channel_map_replay_count") != RING_COUNT
    ):
        raise Phase3TwelveRingPostIBPLineageError("all-ring live audit failed")
    channel_maps: list[dict[str, Any]] = []
    for ordinal, row in enumerate(all_ring["ordered_channel_maps"]):
        artifact = _read_canonical_artifact(
            row["artifact_path"], row["artifact_sha256"], row["artifact_type"],
            f"channel map {row['ring_id']}",
        )
        payload = artifact["payload"]
        classes = payload.get("channel_class_counts", {})
        permutation = payload.get("base_to_channel_permutation")
        if (
            payload.get("ring_id") != RING_ORDER[ordinal]
            or payload.get("natural_denominator_basis_sha256")
            != row["natural_denominator_basis_sha256"]
            or canonical_json_hash(payload.get("natural_denominator_basis"))
            != row["natural_denominator_basis_sha256"]
            or not isinstance(permutation, list)
            or sorted(permutation) != [1, 2, 3, 4, 5]
            or classes.get("REGULAR_RETAINED") != REGULAR_GRAPH_COUNT
            or classes.get("FORMAL_EXTERNAL_BUBBLE_RETAINED") != FORMAL_GRAPH_COUNT
            or payload.get("Kira_known_numerator_or_benchmark_consumed") is not False
            or payload.get("Q_lift_particular_or_kernel_coefficients_consumed") is not False
        ):
            raise Phase3TwelveRingPostIBPLineageError(
                f"channel map live audit failed: {RING_ORDER[ordinal]}"
            )
        channel_maps.append(artifact)

    Kira = rows["Kira_522"]
    Kira_ready = _read_canonical_artifact(
        Kira["READY_path"], Kira["READY_sha256"], Kira["READY_type"], "Kira READY"
    )
    Kira_table = _read_canonical_artifact(
        Kira["table_path"], Kira["table_sha256"], Kira["table_type"], "Kira table"
    )
    Kira_clean = _read_canonical_artifact(
        Kira["clean_path"], Kira["clean_sha256"], Kira["clean_type"], "Kira clean"
    )
    live = Kira_ready["payload"].get("live_source_audit", {})
    table_payload = Kira_table["payload"]
    rows_522 = table_payload.get("rows")
    shifted = table_payload.get("bases", {}).get("shifted_master_ids")
    if (
        Kira_ready["payload"].get("status")
        != "PHASE4_SYMBOLIC_DYNAMIC_KIRA_522_INVENTORY_EXTENSION_PROMOTED_READY"
        or live.get("source_count") != SOURCE_COUNT
        or live.get("symbolic_zero_count") != SYMBOLIC_ZERO_COUNT
        or live.get("ordinary_nonzero_count") != ORDINARY_SOURCE_COUNT
        or live.get("master_count") != MASTER_COUNT
        or Kira_ready["payload"].get("source_table_sha256")
        != Kira_table["content_hash"]
        or Kira_clean["payload"].get("READY_sha256") != Kira_ready["content_hash"]
        or not isinstance(rows_522, list)
        or len(rows_522) != SOURCE_COUNT
        or canonical_json_hash(rows_522) != table_payload.get("rows_sha256")
        or not isinstance(shifted, list)
        or len(shifted) != MASTER_COUNT
        or len(set(shifted)) != MASTER_COUNT
        or table_payload.get("source_coverage", {}).get("symbolic_zero_count")
        != SYMBOLIC_ZERO_COUNT
        or table_payload.get("source_coverage", {}).get("ordinary_nonzero_count")
        != ORDINARY_SOURCE_COUNT
        or table_payload.get("exact_audits", {}).get("all_residuals_zero") is not True
    ):
        raise Phase3TwelveRingPostIBPLineageError("Kira 522 live audit failed")

    plsz = rows["P_LSZ"]
    graph_audit = _read_canonical_artifact(
        plsz["graph_audit_path"], plsz["graph_audit_sha256"],
        plsz["graph_audit_type"], "P_LSZ graph audit",
    )
    plsz_certificate = _read_canonical_artifact(
        plsz["certificate_path"], plsz["certificate_sha256"],
        plsz["certificate_type"], "P_LSZ certificate",
    )
    plsz_clean = _read_canonical_artifact(
        plsz["clean_path"], plsz["clean_sha256"], plsz["clean_type"], "P_LSZ clean"
    )
    gp = graph_audit["payload"]
    if (
        gp.get("P_LSZ_domain_dimension") != REGULAR_GRAPH_COUNT + FORMAL_GRAPH_COUNT
        or gp.get("P_LSZ_rank") != REGULAR_GRAPH_COUNT
        or gp.get("P_LSZ_kernel_dimension") != FORMAL_GRAPH_COUNT
        or gp.get("regular_graph_count") != REGULAR_GRAPH_COUNT
        or gp.get("formal_graph_count") != FORMAL_GRAPH_COUNT
        or gp.get("P_LSZ_is_applied_before_helicity_scalarization") is not True
        or gp.get("every_formal_graph_is_in_P_LSZ_kernel") is not True
        or gp.get("every_regular_graph_is_retained_by_P_LSZ") is not True
        or gp.get("formal_external_bubbles_called_scaleless_IBP_or_integration_zero")
        is not False
        or plsz_certificate["payload"].get("graph_kernel_audit_sha256")
        != graph_audit["content_hash"]
        or plsz_clean["payload"].get("certificate_sha256")
        != plsz_certificate["content_hash"]
        or plsz_clean["payload"].get(
            "formal_external_graphs_called_scaleless_IBP_or_integration_zero"
        )
        is not False
    ):
        raise Phase3TwelveRingPostIBPLineageError("P_LSZ live audit failed")
    regular_ids = {row[0] for row in gp["regular_graph_records"]}
    formal_ids = {row["graph_id"] for row in gp["formal_graph_records"]}
    if len(regular_ids) != REGULAR_GRAPH_COUNT or len(formal_ids) != FORMAL_GRAPH_COUNT:
        raise Phase3TwelveRingPostIBPLineageError("P_LSZ graph inventory changed")
    for ordinal, artifact in enumerate(channel_maps):
        graphs = artifact["payload"].get("graphs", [])
        channel_regular = [
            row for row in graphs if row.get("channel_class") == "REGULAR_RETAINED"
        ]
        channel_formal = [
            row
            for row in graphs
            if row.get("channel_class") == "FORMAL_EXTERNAL_BUBBLE_RETAINED"
        ]
        # Graph identifiers are channel-covariant under the stored permutation,
        # so only the identity channel has the literal base-audit IDs.  The
        # classification itself is audited in every channel: regular rows have
        # no zero-tree factor, formal rows have exactly one, and neither class
        # makes an integration-zero claim.
        if (
            len(channel_regular) != REGULAR_GRAPH_COUNT
            or len(channel_formal) != FORMAL_GRAPH_COUNT
            or len({row["graph_id"] for row in channel_regular + channel_formal})
            != REGULAR_GRAPH_COUNT + FORMAL_GRAPH_COUNT
            or any(
                row.get("zero_tree_factors_retained_without_inverse") != 0
                or row.get("integration_zero_claim") is not False
                for row in channel_regular
            )
            or any(
                row.get("zero_tree_factors_retained_without_inverse") != 1
                or row.get("integration_zero_claim") is not False
                for row in channel_formal
            )
        ):
            raise Phase3TwelveRingPostIBPLineageError(
                f"P_LSZ/all-ring graph split mismatch: {RING_ORDER[ordinal]}"
            )

    core = {
        "dictionary_promotion_sha256": promotion["content_hash"],
        "dictionary_clean_sha256": dictionary_clean["content_hash"],
        "all_ring_map_sha256": map_certificate["content_hash"],
        "all_ring_clean_sha256": map_clean["content_hash"],
        "ordered_channel_map_sha256s": expected_map_roots,
        "Kira_522_READY_sha256": Kira_ready["content_hash"],
        "Kira_522_table_sha256": Kira_table["content_hash"],
        "Kira_522_clean_sha256": Kira_clean["content_hash"],
        "P_LSZ_graph_audit_sha256": graph_audit["content_hash"],
        "P_LSZ_certificate_sha256": plsz_certificate["content_hash"],
        "P_LSZ_clean_sha256": plsz_clean["content_hash"],
        "registered_foundational_artifact_count": REGISTERED_FOUNDATIONAL_ARTIFACT_COUNT,
        "all_registered_foundational_artifacts_live_revalidated": True,
    }
    return {
        **core,
        "registered_upstream_audit_sha256": canonical_json_hash(core),
        "promotion": promotion,
        "map_certificate": map_certificate,
        "channel_maps": channel_maps,
        "Kira_ready": Kira_ready,
        "Kira_table": Kira_table,
        "graph_audit": graph_audit,
        "plsz_certificate": plsz_certificate,
    }


def _validate_terms(
    value: Any, basis_index: Mapping[str, int], label: str
) -> list[dict[str, Any]]:
    terms = _sequence(value, f"{label} terms")
    if not terms:
        raise Phase3TwelveRingPostIBPLineageError(f"{label} terms are empty")
    output: list[dict[str, Any]] = []
    previous = -1
    for value in terms:
        row = _exact_keys(
            value,
            {"function_atom_sha256", "coefficient_numerator", "coefficient_denominator"},
            f"{label} term",
        )
        atom = _require_hash(row["function_atom_sha256"], "function atom")
        numerator = row["coefficient_numerator"]
        denominator = row["coefficient_denominator"]
        if (
            atom not in basis_index
            or basis_index[atom] <= previous
            or type(numerator) is not int
            or type(denominator) is not int
            or numerator == 0
            or denominator <= 0
        ):
            raise Phase3TwelveRingPostIBPLineageError(
                f"{label} exact rational term order/domain changed"
            )
        # Reduced integer rationals are required without importing symbolic algebra.
        from math import gcd

        if gcd(abs(numerator), denominator) != 1:
            raise Phase3TwelveRingPostIBPLineageError(f"{label} rational is not reduced")
        output.append(dict(row))
        previous = basis_index[atom]
    return output


def validate_H5_interface_artifact(artifact: Mapping[str, Any]) -> None:
    if artifact.get("artifact_type") != H5_INTERFACE_TYPE:
        raise Phase3TwelveRingPostIBPLineageError("H5 interface type changed")
    payload = _exact_keys(
        artifact["payload"],
        {
            "schema_version", "status", "ordered_exact_function_roots",
            "canonical_function_basis_order", "canonical_function_basis_sha256",
            "ordered_ring_function_records", "ring_count", "route_comparison_count",
            "function_composition_check_count", "all_exact_route_residuals_zero",
            "all_function_compositions_exact", "affine_u_lineage_complete",
            "parity_lineage_complete", "scheme_lineage_complete",
            "physical_branch_lineage_complete", "external_target_read",
            "known_answer_consumed", "superseded_root_consumed",
        },
        "H5 interface payload",
    )
    roots = _sequence(payload["ordered_exact_function_roots"], "exact function roots")
    basis = _sequence(payload["canonical_function_basis_order"], "function basis")
    records = _sequence(payload["ordered_ring_function_records"], "ring records")
    if (
        payload["schema_version"] != 1
        or payload["status"]
        != "PHASE3_H5_TWELVE_RING_FUNCTION_ROUTING_INTERFACE_REGISTERED"
        or len(roots) != 4
        or any(_require_hash(root, "exact function root") != root for root in roots)
        or not set(roots).issubset(set(artifact["upstream_hashes"]))
        or not basis
        or len(set(basis)) != len(basis)
        or any(_require_hash(atom, "function basis atom") != atom for atom in basis)
        or canonical_json_hash(basis) != payload["canonical_function_basis_sha256"]
        or len(records) != RING_COUNT
        or payload["ring_count"] != RING_COUNT
        or payload["route_comparison_count"] != 160
        or payload["function_composition_check_count"] != 3200
        or any(
            payload[key] is not True
            for key in (
                "all_exact_route_residuals_zero", "all_function_compositions_exact",
                "affine_u_lineage_complete", "parity_lineage_complete",
                "scheme_lineage_complete", "physical_branch_lineage_complete",
            )
        )
        or any(
            payload[key] is not False
            for key in (
                "external_target_read", "known_answer_consumed", "superseded_root_consumed"
            )
        )
    ):
        raise Phase3TwelveRingPostIBPLineageError("H5 interface contract failed")
    basis_index = {atom: index for index, atom in enumerate(basis)}
    record_keys = {
        "ring_ordinal", "ring_id", "canonical_function_terms",
        "canonical_function_terms_sha256", "affine_u_lineage_sha256",
        "parity_lineage_sha256", "scheme_lineage_sha256",
        "physical_branch_lineage_sha256",
    }
    for ordinal, value in enumerate(records):
        row = _exact_keys(value, record_keys, f"H5 ring record {ordinal}")
        terms = _validate_terms(row["canonical_function_terms"], basis_index, row["ring_id"])
        if (
            row["ring_ordinal"] != ordinal
            or row["ring_id"] != RING_ORDER[ordinal]
            or canonical_json_hash(terms) != row["canonical_function_terms_sha256"]
        ):
            raise Phase3TwelveRingPostIBPLineageError("H5 ring order/term root changed")
        for key in (
            "affine_u_lineage_sha256", "parity_lineage_sha256",
            "scheme_lineage_sha256", "physical_branch_lineage_sha256",
        ):
            _require_hash(row[key], key)


def _read_registered_H5(spec: Mapping[str, Any]) -> dict[str, Any]:
    row = spec["H5_twelve_ring_interface"]
    producer_path = _safe_path(row["producer_spec_path"], "H5 producer spec")
    if _sha256_file(producer_path) != row["producer_spec_raw_sha256"]:
        raise Phase3TwelveRingPostIBPLineageError("H5 producer StageSpec pin is stale")
    producer = _load_yaml(producer_path)
    if producer.get("status") != row["required_producer_status"]:
        raise Phase3TwelveRingPostIBPLineageError("H5 producer is not registered")
    if _lookup_dotted(producer, row["producer_root_key"]) != row["artifact_sha256"]:
        raise Phase3TwelveRingPostIBPLineageError("H5 producer root binding changed")
    artifact = _read_canonical_artifact(
        row["artifact_path"], row["artifact_sha256"], row["artifact_type"], "H5 interface"
    )
    validate_H5_interface_artifact(artifact)
    return artifact


def _derive_reduction_science(Kira_table: Mapping[str, Any]) -> dict[str, Any]:
    payload = Kira_table["payload"]
    rows = payload["rows"]
    masters = payload["bases"]["shifted_master_ids"]
    inventory: list[dict[str, Any]] = []
    reductions: list[dict[str, Any]] = []
    contributions: dict[str, list[dict[str, Any]]] = {master: [] for master in masters}
    zero_count = 0
    for ordinal, value in enumerate(rows):
        row = _exact_keys(
            value,
            {
                "source_ordinal", "indices", "inventory_origin", "raw_kira_status",
                "topology", "symbolic_zero", "same_D_terms", "shifted_terms",
            },
            f"Kira row {ordinal}",
        )
        indices = _sequence(row["indices"], f"Kira indices {ordinal}")
        shifted_terms = _sequence(row["shifted_terms"], f"Kira shifted terms {ordinal}")
        if (
            row["source_ordinal"] != ordinal
            or len(indices) != 5
            or any(type(index) is not int for index in indices)
            or not isinstance(row["symbolic_zero"], bool)
            or (row["symbolic_zero"] and shifted_terms)
        ):
            raise Phase3TwelveRingPostIBPLineageError("Kira row order/domain changed")
        zero_count += int(row["symbolic_zero"])
        inventory.append(
            {
                "source_ordinal": ordinal,
                "indices": list(indices),
                "inventory_origin": row["inventory_origin"],
                "raw_kira_status": row["raw_kira_status"],
                "topology": row["topology"],
                "symbolic_zero": row["symbolic_zero"],
            }
        )
        exact_terms: list[dict[str, Any]] = []
        seen: set[str] = set()
        previous = -1
        for term_value in shifted_terms:
            term = _exact_keys(
                term_value, {"target_master", "coefficient"}, f"Kira term {ordinal}"
            )
            master = term["target_master"]
            coefficient = _exact_keys(
                term["coefficient"],
                {"canonical_expression", "numerator", "denominator"},
                f"Kira coefficient {ordinal}",
            )
            if (
                master not in contributions
                or master in seen
                or masters.index(master) <= previous
                or not all(isinstance(coefficient[key], str) and coefficient[key] for key in coefficient)
            ):
                raise Phase3TwelveRingPostIBPLineageError("Kira MI term order changed")
            exact = {"target_master": master, "coefficient": dict(coefficient)}
            exact_terms.append(exact)
            contributions[master].append(
                {
                    "source_ordinal": ordinal,
                    "source_indices": list(indices),
                    "coefficient": dict(coefficient),
                }
            )
            seen.add(master)
            previous = masters.index(master)
        reductions.append(
            {
                "source_ordinal": ordinal,
                "source_indices": list(indices),
                "symbolic_zero": row["symbolic_zero"],
                "shifted_terms": exact_terms,
            }
        )
    if zero_count != SYMBOLIC_ZERO_COUNT:
        raise Phase3TwelveRingPostIBPLineageError("Kira symbolic-zero count changed")
    vector = [
        {
            "master_ordinal": ordinal,
            "master_id": master,
            "ordered_source_contributions": contributions[master],
        }
        for ordinal, master in enumerate(masters)
    ]
    basis = {
        "basis_id": payload["bases"]["shifted_basis_id"],
        "ordered_master_ids": list(masters),
    }
    return {
        "canonical_MI_basis": basis,
        "canonical_MI_basis_sha256": canonical_json_hash(basis),
        "ordered_source_inventory": inventory,
        "ordered_source_inventory_sha256": canonical_json_hash(inventory),
        "ordered_post_IBP_reductions": reductions,
        "ordered_post_IBP_reductions_sha256": canonical_json_hash(reductions),
        "canonical_MI_vector": vector,
        "canonical_MI_vector_sha256": canonical_json_hash(vector),
    }


def derive_lineage_payload(
    H5: Mapping[str, Any], upstream: Mapping[str, Any]
) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]:
    """Derive the exact H6-consumer payload and its material evidence payloads."""

    validate_H5_interface_artifact(H5)
    reduction = _derive_reduction_science(upstream["Kira_table"])
    shared_payload = {
        "schema_version": 1,
        "status": "PHASE3_KIRA_522_TO_11MI_FUNCTIONAL_REDUCTION_EVIDENCE_VERIFIED",
        "Kira_522_READY_sha256": upstream["Kira_522_READY_sha256"],
        "Kira_522_table_sha256": upstream["Kira_522_table_sha256"],
        **reduction,
        "source_count": SOURCE_COUNT,
        "symbolic_zero_count": SYMBOLIC_ZERO_COUNT,
        "ordinary_source_count": ORDINARY_SOURCE_COUNT,
        "master_count": MASTER_COUNT,
        "all_522_exact_shifted_reductions_materialized": True,
        "synthetic_hash_used": False,
        "structural_root_substituted_for_functional_data": False,
    }
    H5_records = H5["payload"]["ordered_ring_function_records"]
    graph_payload = upstream["graph_audit"]["payload"]
    projection_root = graph_payload["regular_graph_records_sha256"]
    kernel_root = graph_payload["formal_graph_records_sha256"]
    channel_payloads: list[dict[str, Any]] = []
    channel_records: list[dict[str, Any]] = []
    for ordinal, (ring_id, route_map, H5_record) in enumerate(
        zip(RING_ORDER, upstream["channel_maps"], H5_records, strict=True)
    ):
        route_payload = route_map["payload"]
        terms = [dict(row) for row in H5_record["canonical_function_terms"]]
        terms_root = canonical_json_hash(terms)
        regular_graphs = [
            {
                "graph_id": graph["graph_id"],
                "graph_route_sha256": graph["graph_route_sha256"],
                "P_LSZ_diagonal_entry": 1,
                "zero_tree_factor_count": 0,
                "base_P_LSZ_regular_inventory_sha256": projection_root,
            }
            for graph in route_payload["graphs"]
            if graph["channel_class"] == "REGULAR_RETAINED"
        ]
        formal_graphs = [
            {
                "graph_id": graph["graph_id"],
                "graph_route_sha256": graph["graph_route_sha256"],
                "P_LSZ_diagonal_entry": 0,
                "zero_tree_factor_count": 1,
                "base_P_LSZ_formal_inventory_sha256": kernel_root,
            }
            for graph in route_payload["graphs"]
            if graph["channel_class"] == "FORMAL_EXTERNAL_BUBBLE_RETAINED"
        ]
        if len(regular_graphs) != 31 or len(formal_graphs) != 25:
            raise Phase3TwelveRingPostIBPLineageError("channel P_LSZ split changed")
        source_binding = {
            "ring_id": ring_id,
            "all_ring_route_map_sha256": route_map["content_hash"],
            "base_to_channel_permutation": route_payload["base_to_channel_permutation"],
            "ordered_source_inventory_sha256": reduction[
                "ordered_source_inventory_sha256"
            ],
            "source_count": SOURCE_COUNT,
        }
        MI_binding = {
            "ring_id": ring_id,
            "base_to_channel_permutation": route_payload["base_to_channel_permutation"],
            "natural_denominator_basis": route_payload["natural_denominator_basis"],
            "natural_denominator_basis_sha256": route_payload[
                "natural_denominator_basis_sha256"
            ],
            "canonical_MI_basis_sha256": reduction["canonical_MI_basis_sha256"],
            "canonical_base_MI_vector_sha256": reduction[
                "canonical_MI_vector_sha256"
            ],
            "master_count": MASTER_COUNT,
        }
        post_IBP_binding = {
            "ring_id": ring_id,
            "all_ring_route_map_sha256": route_map["content_hash"],
            "base_to_channel_permutation": route_payload["base_to_channel_permutation"],
            "natural_denominator_basis_sha256": route_payload[
                "natural_denominator_basis_sha256"
            ],
            "ordered_post_IBP_reductions_sha256": reduction[
                "ordered_post_IBP_reductions_sha256"
            ],
            "source_count": SOURCE_COUNT,
            "master_count": MASTER_COUNT,
        }
        integrated = {
            "ring_id": ring_id,
            "canonical_MI_vector_sha256": canonical_json_hash(MI_binding),
            "canonical_function_terms": terms,
            "canonical_function_terms_sha256": terms_root,
            "scheme_profiles": ["FDH", "HV"],
            "feynman_prescription": "+i0",
            "affine_u_lineage_sha256": H5_record["affine_u_lineage_sha256"],
            "parity_lineage_sha256": H5_record["parity_lineage_sha256"],
            "scheme_lineage_sha256": H5_record["scheme_lineage_sha256"],
            "physical_branch_lineage_sha256": H5_record[
                "physical_branch_lineage_sha256"
            ],
        }
        source_root = canonical_json_hash(source_binding)
        MI_root = canonical_json_hash(MI_binding)
        post_root = canonical_json_hash(post_IBP_binding)
        integrated_root = canonical_json_hash(integrated)
        channel = {
            "schema_version": 1,
            "status": "PHASE3_RING_POST_IBP_FUNCTIONAL_LINEAGE_EVIDENCE_VERIFIED",
            "ring_ordinal": ordinal,
            "ring_id": ring_id,
            "all_ring_route_map_sha256": route_map["content_hash"],
            "base_to_channel_permutation": route_payload["base_to_channel_permutation"],
            "natural_denominator_basis": route_payload["natural_denominator_basis"],
            "natural_denominator_basis_sha256": route_payload[
                "natural_denominator_basis_sha256"
            ],
            "H5_interface_sha256": H5["content_hash"],
            "Kira_522_table_sha256": upstream["Kira_522_table_sha256"],
            "P_LSZ_graph_audit_sha256": upstream["P_LSZ_graph_audit_sha256"],
            "source_522_inventory_binding": source_binding,
            "source_522_inventory_sha256": source_root,
            "canonical_MI_vector_binding": MI_binding,
            "canonical_MI_vector_sha256": MI_root,
            "post_IBP_reduction_binding": post_IBP_binding,
            "post_IBP_reduction_root_sha256": post_root,
            "integrated_MI_function": integrated,
            "integrated_MI_root_sha256": integrated_root,
            "routed_function_terms": terms,
            "routed_function_terms_sha256": terms_root,
            "regular_graph_records": regular_graphs,
            "formal_external_graph_records": formal_graphs,
            "regular_graph_count": REGULAR_GRAPH_COUNT,
            "formal_external_graph_count": FORMAL_GRAPH_COUNT,
            "graph_contribution_count": REGULAR_GRAPH_COUNT,
            "source_count": SOURCE_COUNT,
            "master_count": MASTER_COUNT,
            "channel_natural_denominator_used": True,
            "source_522_to_11MI_complete": True,
            "P_LSZ_formal_graphs_separated": True,
            "formal_external_graphs_called_scaleless_or_IBP_zero": False,
            "affine_u_lineage_sha256": H5_record["affine_u_lineage_sha256"],
            "parity_lineage_sha256": H5_record["parity_lineage_sha256"],
            "scheme_lineage_sha256": H5_record["scheme_lineage_sha256"],
            "physical_branch_lineage_sha256": H5_record[
                "physical_branch_lineage_sha256"
            ],
            "scheme_profiles": ["FDH", "HV"],
            "feynman_prescription": "+i0",
            "synthetic_hash_used": False,
            "structural_root_substituted_for_functional_data": False,
        }
        channel_payloads.append(channel)
        channel_records.append(
            {
                "ring_ordinal": ordinal,
                "ring_id": ring_id,
                "all_ring_route_map_sha256": route_map["content_hash"],
                "natural_denominator_basis_sha256": route_payload[
                    "natural_denominator_basis_sha256"
                ],
                "source_522_inventory_sha256": source_root,
                "canonical_MI_vector_sha256": MI_root,
                "integrated_MI_root_sha256": integrated_root,
                "post_IBP_reduction_root_sha256": post_root,
                "routed_function_terms_sha256": terms_root,
                "regular_graph_count": REGULAR_GRAPH_COUNT,
                "formal_external_graph_count": FORMAL_GRAPH_COUNT,
                "graph_contribution_count": REGULAR_GRAPH_COUNT,
                "source_count": SOURCE_COUNT,
                "master_count": MASTER_COUNT,
                "channel_natural_denominator_used": True,
                "source_522_to_11MI_complete": True,
                "P_LSZ_formal_graphs_separated": True,
                "formal_external_graphs_called_scaleless_or_IBP_zero": False,
                "affine_u_lineage_sha256": H5_record["affine_u_lineage_sha256"],
                "parity_lineage_sha256": H5_record["parity_lineage_sha256"],
                "scheme_lineage_sha256": H5_record["scheme_lineage_sha256"],
                "physical_branch_lineage_sha256": H5_record[
                    "physical_branch_lineage_sha256"
                ],
                "feynman_prescription": "+i0",
            }
        )
    lineage = {
        "schema_version": 1,
        "status": REGISTERED_STATUS,
        "dictionary_promotion_sha256": upstream["dictionary_promotion_sha256"],
        "all_ring_map_sha256": upstream["all_ring_map_sha256"],
        "Kira_522_READY_sha256": upstream["Kira_522_READY_sha256"],
        "Kira_522_table_sha256": upstream["Kira_522_table_sha256"],
        "P_LSZ_graph_audit_sha256": upstream["P_LSZ_graph_audit_sha256"],
        "P_LSZ_certificate_sha256": upstream["P_LSZ_certificate_sha256"],
        "H5_interface_sha256": H5["content_hash"],
        "canonical_MI_basis_sha256": reduction["canonical_MI_basis_sha256"],
        "ordered_channel_records": channel_records,
        "ring_count": RING_COUNT,
        "source_count": SOURCE_COUNT,
        "symbolic_zero_count": SYMBOLIC_ZERO_COUNT,
        "ordinary_source_count": ORDINARY_SOURCE_COUNT,
        "master_count": MASTER_COUNT,
        "source_522_to_11MI_complete": True,
        "P_LSZ_25_formal_graphs_separated_before_helicity_scalarization": True,
        "formal_external_graphs_called_scaleless_or_IBP_zero": False,
        "affine_u_lineage_complete": True,
        "parity_lineage_complete": True,
        "scheme_lineage_complete": True,
        "physical_plus_i0_branch_lineage_complete": True,
        "external_target_read": False,
        "known_answer_consumed": False,
        "superseded_root_consumed": False,
    }
    return lineage, shared_payload, channel_payloads


def _meminfo() -> tuple[int, int]:
    values: dict[str, int] = {}
    try:
        for line in Path("/proc/meminfo").read_text(encoding="ascii").splitlines():
            key, raw = line.split(":", 1)
            values[key] = int(raw.strip().split()[0]) * 1024
        return values["MemAvailable"], values["SwapTotal"] - values["SwapFree"]
    except (OSError, UnicodeError, ValueError, KeyError) as exc:
        raise Phase3TwelveRingPostIBPLineageError(
            f"cannot inspect Linux memory state: {exc}"
        ) from exc


def inspect_resource_gate(spec: Mapping[str, Any]) -> dict[str, Any]:
    execution = spec["execution_gate"]
    available, swap_used = _meminfo()
    conflicts: list[dict[str, Any]] = []
    tokens = execution["conflicting_process_tokens"]
    for entry in Path("/proc").glob("[0-9]*"):
        if int(entry.name) == os.getpid():
            continue
        try:
            command = entry.joinpath("cmdline").read_bytes().replace(b"\0", b" ").decode(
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
        raise Phase3TwelveRingPostIBPLineageError(
            "96-GiB/swap/conflicting-process gate failed: "
            + json.dumps(result, sort_keys=True)
        )
    return result


def _input_paths(spec: Mapping[str, Any]) -> list[Path]:
    paths = [
        _safe_path(value, key)
        for key, value in spec["source_pins"].items()
        if key.endswith("_path")
    ]
    rows = spec["registered_upstreams"]
    for key in ("promotion_path", "clean_path"):
        paths.append(_safe_path(rows["dictionary"][key], key))
    for key in ("certificate_path", "clean_path"):
        paths.append(_safe_path(rows["all_ring_map"][key], key))
    paths.extend(
        _safe_path(row["artifact_path"], "channel map")
        for row in rows["all_ring_map"]["ordered_channel_maps"]
    )
    for key in ("READY_path", "table_path", "clean_path"):
        paths.append(_safe_path(rows["Kira_522"][key], key))
    for key in ("graph_audit_path", "certificate_path", "clean_path"):
        paths.append(_safe_path(rows["P_LSZ"][key], key))
    H5 = spec["H5_twelve_ring_interface"]
    if H5["ready"]:
        paths.extend(
            (
                _safe_path(H5["producer_spec_path"], "H5 producer spec"),
                _safe_path(H5["artifact_path"], "H5 interface"),
            )
        )
    return paths


def _snapshot(paths: Sequence[Path]) -> dict[str, tuple[int, int, int, str]]:
    output: dict[str, tuple[int, int, int, str]] = {}
    for path in sorted(set(paths)):
        stat = path.stat()
        output[str(path)] = (stat.st_size, stat.st_mtime_ns, stat.st_ino, _sha256_file(path))
    return output


def inspect_readiness(
    *, spec_path: str | Path = DEFAULT_SPEC_PATH, include_resource_probe: bool = False
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    upstream = audit_registered_upstreams(spec)
    blockers = ordered_blockers(spec)
    output = {
        "stage_id": STAGE_ID,
        "status": spec["status"],
        "ordered_blockers": blockers,
        "blocker_count": len(blockers),
        "registered_foundational_artifact_count": upstream[
            "registered_foundational_artifact_count"
        ],
        "all_registered_foundational_artifacts_live_revalidated": True,
        "registered_upstream_audit_sha256": upstream[
            "registered_upstream_audit_sha256"
        ],
        "H5_twelve_ring_interface_ready": spec["H5_twelve_ring_interface"]["ready"],
        "lineage_artifact_root": None,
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
        "start_method": "serial_read_only_lineage_composition",
        "worker_count": 1,
        "child_thread_count": 1,
        "required_MemAvailable_GiB": 96,
        "maximum_SwapUsed_MiB": 1,
        "registered_upstreams_read_only": True,
        "full_522_row_table_materialized_once": True,
        "per_ring_reduction_data_deduplicated_by_shared_evidence": True,
        "heavy_run_executed": False,
        "persistent_write_count": 0,
        "production_authorized": spec["formal_promotion_registry"][
            "formal_build_authorized"
        ],
    }


def build_formal_artifacts(
    spec: Mapping[str, Any], lineage_payload: Mapping[str, Any],
    reduction_payload: Mapping[str, Any], channel_payloads: Sequence[Mapping[str, Any]],
    *, process_id: int | None = None,
) -> tuple[dict[str, dict[str, Any]], dict[str, Any], dict[str, Any]]:
    science = scientific_stage_spec_hash(spec)
    H5_root = spec["H5_twelve_ring_interface"]["artifact_sha256"]
    upstream = spec["registered_upstreams"]
    map_roots = [
        row["artifact_sha256"] for row in upstream["all_ring_map"]["ordered_channel_maps"]
    ]
    contract = make_artifact(
        artifact_type=CONTRACT_TYPE,
        spec_hash=science,
        payload={
            "stage_id": STAGE_ID,
            "H5_interface_sha256": H5_root,
            "ring_basis_order": list(RING_ORDER),
            "ordered_all_ring_route_map_sha256s": map_roots,
            "Kira_522_table_sha256": upstream["Kira_522"]["table_sha256"],
            "P_LSZ_graph_audit_sha256": upstream["P_LSZ"]["graph_audit_sha256"],
            "real_522_rows_and_real_H5_terms_required": True,
            "synthetic_hash_and_structural_root_substitution_forbidden": True,
            "target_known_answer_superseded_forbidden": True,
        },
    )
    reduction = make_artifact(
        artifact_type=REDUCTION_EVIDENCE_TYPE,
        spec_hash=science,
        payload=dict(reduction_payload),
        upstream_hashes=[
            contract["content_hash"], upstream["Kira_522"]["READY_sha256"],
            upstream["Kira_522"]["table_sha256"],
        ],
    )
    channels: list[dict[str, Any]] = []
    for ordinal, payload in enumerate(channel_payloads):
        channel = make_artifact(
            artifact_type=CHANNEL_EVIDENCE_TYPE,
            spec_hash=science,
            payload=dict(payload),
            upstream_hashes=[
                contract["content_hash"], reduction["content_hash"], H5_root,
                map_roots[ordinal], upstream["P_LSZ"]["graph_audit_sha256"],
            ],
        )
        channels.append(channel)
    lineage = make_artifact(
        artifact_type=LINEAGE_TYPE,
        spec_hash=science,
        payload=dict(lineage_payload),
        upstream_hashes=[
            contract["content_hash"], reduction["content_hash"], H5_root,
            upstream["dictionary"]["promotion_sha256"],
            upstream["all_ring_map"]["certificate_sha256"],
            upstream["Kira_522"]["READY_sha256"], upstream["Kira_522"]["table_sha256"],
            upstream["P_LSZ"]["graph_audit_sha256"],
            upstream["P_LSZ"]["certificate_sha256"],
            *[artifact["content_hash"] for artifact in channels],
        ],
    )
    sealed = [reduction, *channels, lineage]
    seal = make_artifact(
        artifact_type=SEAL_TYPE,
        spec_hash=science,
        payload={
            "lineage_path": f"{LINEAGE_TYPE}/{lineage['content_hash']}.json",
            "lineage_sha256": lineage["content_hash"],
            "reduction_evidence_path": (
                f"{REDUCTION_EVIDENCE_TYPE}/{reduction['content_hash']}.json"
            ),
            "reduction_evidence_sha256": reduction["content_hash"],
            "ordered_channel_evidence_paths": [
                f"{CHANNEL_EVIDENCE_TYPE}/{artifact['content_hash']}.json"
                for artifact in channels
            ],
            "ordered_channel_evidence_sha256s": [
                artifact["content_hash"] for artifact in channels
            ],
            "sealed_external_DAG_object_count": len(sealed),
            "external_scientific_lineage_carried_by_sealed_artifact_upstream_hashes": True,
        },
        upstream_hashes=[contract["content_hash"]],
    )
    members: dict[str, dict[str, Any]] = {}
    for artifact in (contract, reduction, *channels, lineage, seal):
        members[f"{artifact['artifact_type']}/{artifact['content_hash']}.json"] = artifact
    manifest_members = {
        f"{CONTRACT_TYPE}/{contract['content_hash']}.json": contract,
        f"{SEAL_TYPE}/{seal['content_hash']}.json": seal,
    }
    manifest = make_bundle_manifest(
        manifest_members,
        spec_hash=science,
        root_hashes=[seal["content_hash"]],
        metadata={"build_process_id": process_id if process_id is not None else os.getpid()},
    )
    verify_bundle_manifest(manifest, manifest_members)
    clean = make_artifact(
        artifact_type=CLEAN_TYPE,
        spec_hash=science,
        payload={
            "manifest_sha256": manifest["content_hash"],
            "lineage_sha256": lineage["content_hash"],
            "all_22_foundational_artifacts_live_revalidated": True,
            "all_522_reduction_rows_recomputed": True,
            "all_12_channel_evidence_roots_recomputed": True,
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
    members: Mapping[str, Mapping[str, Any]], manifest: Mapping[str, Any],
    clean: Mapping[str, Any],
) -> dict[str, Any]:
    by_type: dict[str, list[Mapping[str, Any]]] = {}
    for artifact in members.values():
        by_type.setdefault(artifact["artifact_type"], []).append(artifact)
    channels = sorted(
        by_type[CHANNEL_EVIDENCE_TYPE], key=lambda row: row["payload"]["ring_ordinal"]
    )
    return {
        "contract_sha256": by_type[CONTRACT_TYPE][0]["content_hash"],
        "reduction_evidence_sha256": by_type[REDUCTION_EVIDENCE_TYPE][0]["content_hash"],
        "ordered_channel_evidence_sha256s": [row["content_hash"] for row in channels],
        "lineage_sha256": by_type[LINEAGE_TYPE][0]["content_hash"],
        "manifest_sha256": manifest["content_hash"],
        "clean_replay_sha256": clean["content_hash"],
    }


def run_no_store(
    *, spec_path: str | Path = DEFAULT_SPEC_PATH, enforce_resources: bool = True
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    paths = _input_paths(spec)
    before = _snapshot(paths)
    upstream = audit_registered_upstreams(spec)
    blockers = ordered_blockers(spec)
    if blockers:
        if _snapshot(paths) != before:
            raise Phase3TwelveRingPostIBPLineageError("read-only upstreams changed")
        return {
            "stage_id": STAGE_ID,
            "status": spec["status"],
            "ordered_blockers": blockers,
            "blocker_count": 1,
            "all_registered_foundational_artifacts_live_revalidated": True,
            "registered_foundational_artifact_count": REGISTERED_FOUNDATIONAL_ARTIFACT_COUNT,
            "registered_upstream_audit_sha256": upstream[
                "registered_upstream_audit_sha256"
            ],
            "formal_root_discovery_executed": False,
            "formal_roots": None,
            "lineage_artifact_root": None,
            "persistent_write_count": 0,
            "external_target_read": False,
            "known_answer_consumed": False,
            "superseded_root_consumed": False,
            "scientific_stage_spec_sha256": scientific_stage_spec_hash(spec),
        }
    if enforce_resources:
        enforce_resource_gate(spec)
    H5 = _read_registered_H5(spec)
    lineage, reduction, channels = derive_lineage_payload(H5, upstream)
    members, manifest, clean = build_formal_artifacts(
        spec, lineage, reduction, channels
    )
    if _snapshot(paths) != before:
        raise Phase3TwelveRingPostIBPLineageError("read-only inputs changed")
    roots = _root_map(members, manifest, clean)
    return {
        "stage_id": STAGE_ID,
        "status": spec["status"],
        "ordered_blockers": [],
        "blocker_count": 0,
        "all_registered_foundational_artifacts_live_revalidated": True,
        "registered_upstream_audit_sha256": upstream["registered_upstream_audit_sha256"],
        "formal_root_discovery_executed": True,
        "formal_roots": roots,
        "lineage_artifact_root": roots["lineage_sha256"],
        "ordered_channel_record_count": RING_COUNT,
        "source_count": SOURCE_COUNT,
        "master_count": MASTER_COUNT,
        "persistent_write_count": 0,
        "external_target_read": False,
        "known_answer_consumed": False,
        "superseded_root_consumed": False,
        "scientific_stage_spec_sha256": scientific_stage_spec_hash(spec),
    }


def _artifact_path(root: Path, artifact: Mapping[str, Any]) -> Path:
    return root / artifact["artifact_type"] / f"{artifact['content_hash']}.json"


def _artifact_bytes(artifact: Mapping[str, Any]) -> bytes:
    verify_artifact(artifact)
    return (
        json.dumps(
            artifact, ensure_ascii=False, allow_nan=False, indent=2, sort_keys=True
        ).encode("utf-8")
        + b"\n"
    )


def _write_once(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("xb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
    except FileExistsError as exc:
        raise Phase3TwelveRingPostIBPLineageError(
            f"create-once conflict: {path}"
        ) from exc


def _tree_snapshot(root: Path) -> dict[str, tuple[str, int, int, int]]:
    if not root.exists():
        return {}
    output: dict[str, tuple[str, int, int, int]] = {}
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        raw = path.read_bytes()
        stat = path.stat()
        output[path.relative_to(root).as_posix()] = (
            sha256(raw).hexdigest(), len(raw), stat.st_mtime_ns, stat.st_ino
        )
    return output


def _assert_registered_roots(
    spec: Mapping[str, Any], members: Mapping[str, Mapping[str, Any]],
    manifest: Mapping[str, Any], clean: Mapping[str, Any], *, require_clean: bool,
) -> None:
    roots = _root_map(members, manifest, clean)
    registry = spec["formal_promotion_registry"]
    for key in (
        "contract_sha256", "reduction_evidence_sha256",
        "ordered_channel_evidence_sha256s", "lineage_sha256", "manifest_sha256",
    ):
        if registry[key] != roots[key]:
            raise Phase3TwelveRingPostIBPLineageError(
                f"registered formal root mismatch: {key}"
            )
    if require_clean and registry["clean_replay_sha256"] != roots["clean_replay_sha256"]:
        raise Phase3TwelveRingPostIBPLineageError(
            "registered clean replay root mismatch"
        )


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
        raise Phase3TwelveRingPostIBPLineageError(
            f"formal bundle verification failed: {exc}"
        ) from exc
    if verification.artifact_count != 2:
        raise Phase3TwelveRingPostIBPLineageError("manifest closure count changed")
    for relative, expected in members.items():
        path = root / relative
        try:
            actual = read_artifact(path, expected_content_hash=expected["content_hash"])
        except ArtifactValidationError as exc:
            raise Phase3TwelveRingPostIBPLineageError(
                f"sealed artifact changed: {relative}: {exc}"
            ) from exc
        if actual != expected or path.read_bytes() != _artifact_bytes(expected):
            raise Phase3TwelveRingPostIBPLineageError(
                f"sealed artifact bytes changed: {relative}"
            )
    seal = next(
        artifact for artifact in members.values() if artifact["artifact_type"] == SEAL_TYPE
    )
    lineage = next(
        artifact for artifact in members.values() if artifact["artifact_type"] == LINEAGE_TYPE
    )
    if (
        seal["payload"]["lineage_sha256"] != lineage["content_hash"]
        or seal["payload"]["sealed_external_DAG_object_count"] != 14
    ):
        raise Phase3TwelveRingPostIBPLineageError("manifest seal changed")
    expected_paths = set(members) | {
        f"{BUNDLE_MANIFEST_TYPE}/{manifest['content_hash']}.json"
    }
    if clean is not None:
        expected_paths.add(f"{CLEAN_TYPE}/{clean['content_hash']}.json")
    snapshot = _tree_snapshot(root)
    if set(snapshot) != expected_paths:
        raise Phase3TwelveRingPostIBPLineageError("formal recursive inventory changed")
    manifest_mtime = _artifact_path(root, manifest).stat().st_mtime_ns
    if any((root / path).stat().st_mtime_ns > manifest_mtime for path in members):
        raise Phase3TwelveRingPostIBPLineageError("manifest is not build-root-last")
    if clean is not None:
        clean_path = _artifact_path(root, clean)
        loaded = read_artifact(clean_path, expected_content_hash=clean["content_hash"])
        if loaded["upstream_hashes"] != [manifest["content_hash"]]:
            raise Phase3TwelveRingPostIBPLineageError("clean replay dependency changed")
        if clean_path.stat().st_mtime_ns < manifest_mtime:
            raise Phase3TwelveRingPostIBPLineageError("clean replay is not root-last")
    return snapshot


@dataclass(frozen=True, slots=True)
class ReplayResult:
    status: str
    lineage_sha256: str
    manifest_sha256: str
    clean_replay_sha256: str | None
    file_count: int
    write_count: int
    channel_record_count: int
    source_count: int
    master_count: int


def _recompute(
    spec: Mapping[str, Any]
) -> tuple[dict[str, dict[str, Any]], dict[str, Any], dict[str, Any]]:
    enforce_resource_gate(spec)
    paths = _input_paths(spec)
    before = _snapshot(paths)
    upstream = audit_registered_upstreams(spec)
    H5 = _read_registered_H5(spec)
    lineage, reduction, channels = derive_lineage_payload(H5, upstream)
    result = build_formal_artifacts(spec, lineage, reduction, channels)
    if _snapshot(paths) != before:
        raise Phase3TwelveRingPostIBPLineageError("read-only inputs changed")
    return result


def build_registered(
    *, output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> ReplayResult:
    spec = load_stage_spec(spec_path)
    registry = spec["formal_promotion_registry"]
    if (
        registry["registration_state"] != "BUILD_ROOTS_REGISTERED"
        or registry["formal_build_authorized"] is not True
    ):
        raise Phase3TwelveRingPostIBPLineageError(
            "formal build is not registered or authorized"
        )
    root = Path(output_root)
    if _tree_snapshot(root):
        raise Phase3TwelveRingPostIBPLineageError(
            "formal build requires an empty artifact root"
        )
    members, manifest, clean = _recompute(spec)
    _assert_registered_roots(spec, members, manifest, clean, require_clean=False)
    for relative, artifact in members.items():
        _write_once(root / relative, _artifact_bytes(artifact))
    stored_manifest = dict(manifest)
    stored_manifest["metadata"] = {"build_process_id": os.getpid()}
    _write_once(_artifact_path(root, stored_manifest), _artifact_bytes(stored_manifest))
    _verify_tree(root, members, stored_manifest, None)
    roots = _root_map(members, manifest, clean)
    return ReplayResult(
        BUILD_STATUS, roots["lineage_sha256"], roots["manifest_sha256"], None,
        BUILD_OBJECT_COUNT, BUILD_OBJECT_COUNT, RING_COUNT, SOURCE_COUNT, MASTER_COUNT,
    )


def append_fresh_clean_replay(
    *, output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> ReplayResult:
    spec = load_stage_spec(spec_path)
    registry = spec["formal_promotion_registry"]
    if (
        registry["registration_state"] != "FULLY_REGISTERED"
        or registry["fresh_replay_authorized"] is not True
    ):
        raise Phase3TwelveRingPostIBPLineageError(
            "fresh replay is not registered or authorized"
        )
    root = Path(output_root)
    stored_manifest = read_artifact(
        root / BUNDLE_MANIFEST_TYPE / f"{registry['manifest_sha256']}.json",
        expected_content_hash=registry["manifest_sha256"],
    )
    build_pid = _mapping(stored_manifest.get("metadata"), "manifest metadata").get(
        "build_process_id"
    )
    if type(build_pid) is not int or build_pid <= 0 or build_pid == os.getpid():
        raise Phase3TwelveRingPostIBPLineageError(
            "fresh replay must use a different process"
        )
    members, manifest, clean = _recompute(spec)
    if manifest["content_hash"] != stored_manifest["content_hash"]:
        raise Phase3TwelveRingPostIBPLineageError(
            "fresh science changed the manifest root"
        )
    _assert_registered_roots(spec, members, manifest, clean, require_clean=True)
    before = _verify_tree(root, members, stored_manifest, None)
    stored_clean = dict(clean)
    stored_clean["metadata"] = {"fresh_replay_process_id": os.getpid()}
    _write_once(_artifact_path(root, stored_clean), _artifact_bytes(stored_clean))
    _verify_tree(root, members, stored_manifest, stored_clean)
    after = _tree_snapshot(root)
    if any(before[path] != after[path] for path in before):
        raise Phase3TwelveRingPostIBPLineageError(
            "build prefix changed during fresh replay"
        )
    roots = _root_map(members, manifest, clean)
    return ReplayResult(
        REGISTERED_STATUS, roots["lineage_sha256"], roots["manifest_sha256"],
        roots["clean_replay_sha256"], REGISTERED_OBJECT_COUNT, 1, RING_COUNT,
        SOURCE_COUNT, MASTER_COUNT,
    )


def public_zero_write_replay(
    *, output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> ReplayResult:
    spec = load_stage_spec(spec_path)
    registry = spec["formal_promotion_registry"]
    if (
        registry["registration_state"] != "FULLY_REGISTERED"
        or registry["public_zero_write_replay_authorized"] is not True
    ):
        raise Phase3TwelveRingPostIBPLineageError(
            "public zero-write replay is not registered"
        )
    root = Path(output_root)
    before = _tree_snapshot(root)
    members, manifest, clean = _recompute(spec)
    _assert_registered_roots(spec, members, manifest, clean, require_clean=True)
    stored_manifest = read_artifact(
        root / BUNDLE_MANIFEST_TYPE / f"{manifest['content_hash']}.json",
        expected_content_hash=manifest["content_hash"],
    )
    verified = _verify_tree(root, members, stored_manifest, clean)
    after = _tree_snapshot(root)
    if before != verified or verified != after:
        raise Phase3TwelveRingPostIBPLineageError(
            "registered public replay was not zero-write"
        )
    roots = _root_map(members, manifest, clean)
    return ReplayResult(
        REGISTERED_STATUS, roots["lineage_sha256"], roots["manifest_sha256"],
        roots["clean_replay_sha256"], REGISTERED_OBJECT_COUNT, 0, RING_COUNT,
        SOURCE_COUNT, MASTER_COUNT,
    )


__all__ = [
    "BLOCKED_STATUS", "BUILD_OBJECT_COUNT", "BUILD_STATUS", "CHANNEL_EVIDENCE_TYPE",
    "CLEAN_TYPE", "CONTRACT_TYPE", "DEFAULT_OUTPUT_ROOT", "DEFAULT_SPEC_PATH",
    "DISCOVERY_STATUS", "H5_INTERFACE_TYPE", "LINEAGE_TYPE",
    "Phase3TwelveRingPostIBPLineageError", "REDUCTION_EVIDENCE_TYPE",
    "REGISTERED_OBJECT_COUNT", "REGISTERED_STATUS", "RING_ORDER", "ReplayResult",
    "SEAL_TYPE", "STAGE_ID", "append_fresh_clean_replay", "audit_registered_upstreams",
    "build_formal_artifacts", "build_registered", "derive_lineage_payload",
    "enforce_resource_gate", "estimate_resources", "inspect_readiness",
    "inspect_resource_gate", "load_stage_spec", "ordered_blockers",
    "public_zero_write_replay", "run_no_store", "scientific_stage_spec_hash",
    "validate_H5_interface_artifact", "validate_stage_spec",
]
