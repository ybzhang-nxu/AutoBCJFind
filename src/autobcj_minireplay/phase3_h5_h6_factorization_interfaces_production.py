"""Independent H5/H6 functional interfaces for adjacent/soft factorization.

This production successor sits between the registered integrated H5/H6 hard
gates and ``phase3_adjacent_factorization_hard_gate_production``.  It consumes
exact *function* and *route* artifacts only: structural D5 or color-algebra
certificates are deliberately insufficient.  The checked-in StageSpec is
blocked/no-store; publication becomes possible only after every registered
functional root is pinned.

The two public interface payloads intentionally have the exact shapes required
by the adjacent/soft consumer.  Richer evidence (forty ordered request records,
parity/scheme/+i0/normalization bindings, H5 routes, twelve-ring functions,
twenty-two traces, COP/U(1), and explicit SU(2)/SU(3) checks) lives in dedicated
audit artifacts upstream of those interfaces.
"""

from __future__ import annotations

import ast
from copy import deepcopy
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from typing import Any, Callable, Mapping, Sequence

import yaml

from . import phase3_adjacent_factorization_hard_gate_production as adjacent
from .artifact_dag import (
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    read_artifact,
    verify_artifact,
)


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = (
    ROOT / "specs/phase3_h5_h6_factorization_interfaces_production_5pt.yaml"
)
DEFAULT_ARTIFACT_ROOT = (
    ROOT / "artifacts/phase3-h5-h6-factorization-interfaces-production"
)

STAGE_ID = "5pt-phase3-h5-h6-factorization-interfaces-production-v1"
BLOCKED_STATUS = "BLOCKED_ON_REGISTERED_H5_H6_FUNCTION_AND_ROUTE_ROOTS"
REGISTERED_STATUS = "PHASE3_H5_H6_FACTORIZATION_INTERFACES_REGISTERED"
PROOF_STATUS = "PHASE3_H5_H6_FACTORIZATION_INTERFACES_NO_STORE_VERIFIED"
READY_STATUS = "PHASE3_H5_H6_FACTORIZATION_INTERFACES_READY"

EXACT_FUNCTION_TYPE = adjacent.EXACT_FUNCTION_TYPE
H5_GATE_READY_TYPE = "Phase3H5IntegratedSymmetryRoutingReady"
H5_GATE_CLEAN_TYPE = "Phase3H5IntegratedSymmetryRoutingCleanReplay"
H5_ROUTE_AUDIT_TYPE = "Phase3H5FamilyExactRoutingAudit"
H6_GATE_READY_TYPE = "Phase3H6FullColorAmplitudeHardGateReady"
H6_GATE_CLEAN_TYPE = "Phase3H6FullColorAmplitudeHardGateCleanReplay"
H6_FUNCTION_FAMILY_TYPE = "Phase3IntegratedTwelveRingFunctionFamily"
H6_ROUTE_LEDGER_TYPE = "Phase3PostIBPFullColorRouteLedger"
H6_TRACE_ASSEMBLY_TYPE = "Phase3H6FullColorIntegratedTraceFunctionAssembly"

CONTRACT_TYPE = "Phase3H5H6FactorizationInterfaceContract"
H5_AUDIT_TYPE = "Phase3H5FactorizationFunctionalInterfaceAudit"
H5_INTERFACE_TYPE = adjacent.H5_INTERFACE_TYPE
H6_AUDIT_TYPE = "Phase3H6FactorizationFullColorInterfaceAudit"
H6_INTERFACE_TYPE = adjacent.H6_INTERFACE_TYPE
READY_TYPE = "Phase3H5H6FactorizationInterfacesReady"
MANIFEST_TYPE = "Phase3H5H6FactorizationInterfacesPublicationManifest"
CLEAN_TYPE = "Phase3H5H6FactorizationInterfacesCleanReplay"

FUNCTION_IDS = ("H1", "H2", "H3", "H4")
FAMILY_IDS = FUNCTION_IDS
ADJACENT_COUNT = 20
SOFT_COUNT = 20
REQUEST_COUNT = ADJACENT_COUNT + SOFT_COUNT
RING_COUNT = 12
LEADING_TRACE_COUNT = 12
SUBLEADING_TRACE_COUNT = 10
TRACE_COUNT = LEADING_TRACE_COUNT + SUBLEADING_TRACE_COUNT
BUILD_OBJECT_COUNT = 7
REGISTERED_OBJECT_COUNT = 8
GIB = 1 << 30

FORBIDDEN_PATH_TOKENS = (
    "known-answer",
    "known_answer",
    "benchmark",
    "superseded",
    "legacy-target",
)
FORBIDDEN_IMPORT_FRAGMENTS = (
    "bdk_adjacent_mhv_target",
    "bdk_nonadjacent_mhv_target",
    "four_point_splitting_postfreeze_target",
)

EXPECTED_SOURCE_PATHS = {
    "module_path": "src/autobcj_minireplay/phase3_h5_h6_factorization_interfaces_production.py",
    "script_path": "scripts/build_phase3_h5_h6_factorization_interfaces_production.py",
    "test_path": "tests/test_phase3_h5_h6_factorization_interfaces_production.py",
    "documentation_path": "docs/PHASE3_H5_H6_FACTORIZATION_INTERFACES_PRODUCTION.md",
    "artifact_dag_path": "src/autobcj_minireplay/artifact_dag.py",
    "adjacent_consumer_module_path": "src/autobcj_minireplay/phase3_adjacent_factorization_hard_gate_production.py",
    "adjacent_consumer_spec_path": "specs/phase3_adjacent_factorization_hard_gate_production_5pt.yaml",
}


class Phase3H5H6FactorizationInterfacesError(RuntimeError):
    """A StageSpec, functional input, publication, or replay invariant failed."""


class _UniqueKeyLoader(yaml.SafeLoader):
    pass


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
            raise Phase3H5H6FactorizationInterfacesError(
                "unhashable YAML mapping key"
            ) from exc
        if duplicate:
            raise Phase3H5H6FactorizationInterfacesError(
                f"duplicate YAML key at line {key_node.start_mark.line + 1}: {key!r}"
            )
        output[key] = loader.construct_object(value_node, deep=deep)
    return output


_UniqueKeyLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_unique_mapping
)


def _load_yaml_unique(path: Path) -> dict[str, Any]:
    try:
        value = yaml.load(path.read_text(encoding="utf-8"), Loader=_UniqueKeyLoader)
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise Phase3H5H6FactorizationInterfacesError(
            f"cannot read StageSpec {path}: {exc}"
        ) from exc
    if not isinstance(value, dict):
        raise Phase3H5H6FactorizationInterfacesError("StageSpec must be a mapping")
    return value


def _exact_keys(value: Any, expected: Sequence[str], label: str) -> Mapping[str, Any]:
    if len(expected) != len(set(expected)):
        raise Phase3H5H6FactorizationInterfacesError(f"{label} validator declares duplicate keys")
    if not isinstance(value, Mapping) or set(value) != set(expected):
        raise Phase3H5H6FactorizationInterfacesError(f"{label} keys changed")
    return value


def _require_hash(value: Any, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or value != value.lower()
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise Phase3H5H6FactorizationInterfacesError(f"invalid {label} SHA-256")
    return value


def _sha256_file(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _resolve_path(value: Any) -> Path:
    path = Path(str(value))
    return path if path.is_absolute() else ROOT / path


def _reject_forbidden_path(path: Path, label: str) -> None:
    lowered = path.as_posix().lower()
    if any(token in lowered for token in FORBIDDEN_PATH_TOKENS):
        raise Phase3H5H6FactorizationInterfacesError(
            f"forbidden {label} provenance path: {path}"
        )


def _audit_imports(path: Path) -> None:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, SyntaxError) as exc:
        raise Phase3H5H6FactorizationInterfacesError(
            f"cannot audit imports in {path}"
        ) from exc
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            names.add(module)
            names.update(f"{module}.{alias.name}".strip(".") for alias in node.names)
    if any(fragment in name for fragment in FORBIDDEN_IMPORT_FRAGMENTS for name in names):
        raise Phase3H5H6FactorizationInterfacesError(
            "factorization target import detected before interface freeze"
        )


def _artifact_row(value: Any, expected_type: str, label: str) -> Mapping[str, Any]:
    row = _exact_keys(
        value,
        ("ready", "artifact_path", "artifact_sha256", "artifact_type"),
        label,
    )
    if row["artifact_type"] != expected_type or not isinstance(row["ready"], bool):
        raise Phase3H5H6FactorizationInterfacesError(f"{label} type/readiness changed")
    if row["ready"]:
        _require_hash(row["artifact_sha256"], label)
        _reject_forbidden_path(_resolve_path(row["artifact_path"]), label)
    return row


def _gate_row(
    value: Any,
    *,
    ready_type: str,
    clean_type: str,
    required_status: str,
    label: str,
) -> Mapping[str, Any]:
    row = _exact_keys(
        value,
        (
            "ready",
            "producer_stage_spec_path",
            "producer_stage_spec_sha256",
            "required_producer_status",
            "ready_artifact",
            "clean_replay_artifact",
        ),
        label,
    )
    if not isinstance(row["ready"], bool) or row["required_producer_status"] != required_status:
        raise Phase3H5H6FactorizationInterfacesError(f"{label} status contract changed")
    _artifact_row(row["ready_artifact"], ready_type, f"{label} READY")
    _artifact_row(row["clean_replay_artifact"], clean_type, f"{label} clean replay")
    if row["ready"]:
        _require_hash(row["producer_stage_spec_sha256"], f"{label} producer spec")
        if not (
            row["ready_artifact"]["ready"]
            and row["clean_replay_artifact"]["ready"]
        ):
            raise Phase3H5H6FactorizationInterfacesError(
                f"{label} cannot be ready without READY and clean replay roots"
            )
    return row


def _request_inventory() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    adjacent_rows, soft_rows = adjacent._request_inventories()  # noqa: SLF001
    if len(adjacent_rows) != ADJACENT_COUNT or len(soft_rows) != SOFT_COUNT:
        raise Phase3H5H6FactorizationInterfacesError(
            "adjacent/soft consumer request inventory changed"
        )
    return adjacent_rows, soft_rows


def _scientific_spec_view(spec: Mapping[str, Any]) -> dict[str, Any]:
    view = deepcopy(dict(spec))
    view["status"] = "REGISTRATION_STATE_NORMALIZED"
    for key in tuple(view["source_pins"]):
        if key.endswith("_sha256"):
            view["source_pins"][key] = "SOURCE_PIN_NORMALIZED"
    view["execution"]["worker_count"] = 0
    registry = view["formal_promotion_registry"]
    for key, value in tuple(registry.items()):
        if key.endswith("_sha256"):
            registry[key] = "REGISTRATION_NORMALIZED"
    claim = view["claim_boundary"]
    for key, value in tuple(claim.items()):
        if isinstance(value, bool):
            claim[key] = False
        elif isinstance(value, int):
            claim[key] = 0
        elif key == "status":
            claim[key] = "REGISTRATION_STATE_NORMALIZED"
    return view


def _validate_source_pins(pins_value: Any) -> None:
    pins = _exact_keys(
        pins_value,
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
            "adjacent_consumer_module_path",
            "adjacent_consumer_module_sha256",
            "adjacent_consumer_spec_path",
            "adjacent_consumer_spec_sha256",
        ),
        "source pins",
    )
    for path_key in sorted(key for key in pins if key.endswith("_path")):
        hash_key = path_key.removesuffix("_path") + "_sha256"
        raw = pins[path_key]
        expected_path = EXPECTED_SOURCE_PATHS[path_key]
        candidate = Path(str(raw))
        if (
            raw != expected_path
            or candidate.is_absolute()
            or ".." in candidate.parts
            or "__pycache__" in candidate.parts
            or candidate.suffix in {".pyc", ".pyo"}
        ):
            raise Phase3H5H6FactorizationInterfacesError(
                f"source pin is not canonical: {path_key}"
            )
        path = (ROOT / candidate).resolve(strict=True)
        try:
            path.relative_to(ROOT.resolve())
        except ValueError as exc:
            raise Phase3H5H6FactorizationInterfacesError(
                f"source pin escaped repository: {path_key}"
            ) from exc
        expected = pins[hash_key]
        if expected != "DRAFT" and _sha256_file(path) != _require_hash(expected, hash_key):
            raise Phase3H5H6FactorizationInterfacesError(
                f"source pin changed: {path_key}"
            )
        if path_key in {
            "module_path", "script_path", "test_path", "artifact_dag_path",
            "adjacent_consumer_module_path",
        }:
            if path.suffix != ".py" or "__pycache__" in path.parts:
                raise Phase3H5H6FactorizationInterfacesError(
                    f"code pin must be canonical .py source: {path_key}"
                )
            _audit_imports(path)


def _validate_spec(spec: Mapping[str, Any]) -> None:
    _exact_keys(
        spec,
        (
            "schema_version",
            "stage_id",
            "status",
            "scope",
            "source_pins",
            "future_input_registry",
            "interface_record_contract",
            "execution",
            "formal_artifact_contract",
            "formal_promotion_registry",
            "claim_boundary",
        ),
        "top-level StageSpec",
    )
    status = spec["status"]
    if (
        spec["schema_version"] != 1
        or spec["stage_id"] != STAGE_ID
        or status not in {BLOCKED_STATUS, REGISTERED_STATUS}
        or spec["scope"]
        != "target_unread_exact_H5_H6_functional_interfaces_for_adjacent_soft_factorization"
    ):
        raise Phase3H5H6FactorizationInterfacesError("production identity changed")
    _validate_source_pins(spec["source_pins"])

    inputs = _exact_keys(
        spec["future_input_registry"],
        (
            "exact_function_roots",
            "H5_integrated_symmetry_routing_hard_gate",
            "ordered_H5_exact_route_function_audits",
            "H6_full_color_amplitude_hard_gate",
            "H6_integrated_twelve_ring_function_family",
            "H6_post_IBP_full_color_route_ledger",
            "H6_twenty_two_trace_function_assembly",
        ),
        "future input registry",
    )
    functions = inputs["exact_function_roots"]
    if not isinstance(functions, list) or len(functions) != len(FUNCTION_IDS):
        raise Phase3H5H6FactorizationInterfacesError("exact function count changed")
    for ordinal, (row, expected_id) in enumerate(zip(functions, FUNCTION_IDS, strict=True)):
        item = _exact_keys(
            row,
            (
                "function_ordinal",
                "function_id",
                "ready",
                "artifact_path",
                "artifact_sha256",
                "artifact_type",
            ),
            f"exact function {ordinal}",
        )
        if item["function_ordinal"] != ordinal or item["function_id"] != expected_id:
            raise Phase3H5H6FactorizationInterfacesError("exact function order changed")
        _artifact_row(
            {key: item[key] for key in ("ready", "artifact_path", "artifact_sha256", "artifact_type")},
            EXACT_FUNCTION_TYPE,
            f"{expected_id} exact function",
        )

    _gate_row(
        inputs["H5_integrated_symmetry_routing_hard_gate"],
        ready_type=H5_GATE_READY_TYPE,
        clean_type=H5_GATE_CLEAN_TYPE,
        required_status="PHASE3_H5_INTEGRATED_SYMMETRY_ROUTING_HARD_GATE_REGISTERED",
        label="H5 integrated hard gate",
    )
    audits = inputs["ordered_H5_exact_route_function_audits"]
    if not isinstance(audits, list) or len(audits) != len(FAMILY_IDS):
        raise Phase3H5H6FactorizationInterfacesError("H5 route audit count changed")
    for ordinal, (row, family_id) in enumerate(zip(audits, FAMILY_IDS, strict=True)):
        item = _exact_keys(
            row,
            (
                "family_ordinal",
                "family_id",
                "ready",
                "artifact_path",
                "artifact_sha256",
                "artifact_type",
            ),
            f"H5 route audit {ordinal}",
        )
        if item["family_ordinal"] != ordinal or item["family_id"] != family_id:
            raise Phase3H5H6FactorizationInterfacesError("H5 route audit order changed")
        _artifact_row(
            {key: item[key] for key in ("ready", "artifact_path", "artifact_sha256", "artifact_type")},
            H5_ROUTE_AUDIT_TYPE,
            f"{family_id} exact route audit",
        )
    _gate_row(
        inputs["H6_full_color_amplitude_hard_gate"],
        ready_type=H6_GATE_READY_TYPE,
        clean_type=H6_GATE_CLEAN_TYPE,
        required_status="PHASE3_H6_FULL_COLOR_AMPLITUDE_HARD_GATE_REGISTERED",
        label="H6 full-color hard gate",
    )
    _artifact_row(
        inputs["H6_integrated_twelve_ring_function_family"],
        H6_FUNCTION_FAMILY_TYPE,
        "H6 twelve-ring function family",
    )
    _artifact_row(
        inputs["H6_post_IBP_full_color_route_ledger"],
        H6_ROUTE_LEDGER_TYPE,
        "H6 post-IBP route ledger",
    )
    _artifact_row(
        inputs["H6_twenty_two_trace_function_assembly"],
        H6_TRACE_ASSEMBLY_TYPE,
        "H6 twenty-two-trace assembly",
    )

    adjacent_rows, soft_rows = _request_inventory()
    contract = _exact_keys(
        spec["interface_record_contract"],
        (
            "adjacent_request_count",
            "soft_request_count",
            "ordered_adjacent_request_ids",
            "ordered_soft_request_ids",
            "scheme_profiles",
            "epsilon_orders",
            "feynman_prescription",
            "parity_routes",
            "normalization_scheme_root_sha256",
            "target_read_count",
            "known_answer_read_count",
            "superseded_root_read_count",
            "structural_D5_substitution_forbidden",
            "structural_color_substitution_forbidden",
        ),
        "interface record contract",
    )
    if (
        contract["adjacent_request_count"] != ADJACENT_COUNT
        or contract["soft_request_count"] != SOFT_COUNT
        or contract["ordered_adjacent_request_ids"]
        != [row["obligation_id"] for row in adjacent_rows]
        or contract["ordered_soft_request_ids"]
        != [row["obligation_id"] for row in soft_rows]
        or contract["scheme_profiles"] != ["FDH", "HV"]
        or contract["epsilon_orders"] != [-2, -1, 0]
        or contract["feynman_prescription"] != "+i0"
        or contract["parity_routes"] != ["P0", "P1"]
        or _require_hash(
            contract["normalization_scheme_root_sha256"], "normalization scheme root"
        )
        != contract["normalization_scheme_root_sha256"]
        or any(contract[key] != 0 for key in ("target_read_count", "known_answer_read_count", "superseded_root_read_count"))
        or contract["structural_D5_substitution_forbidden"] is not True
        or contract["structural_color_substitution_forbidden"] is not True
    ):
        raise Phase3H5H6FactorizationInterfacesError("interface record contract changed")

    execution = _exact_keys(
        spec["execution"],
        (
            "worker_count",
            "minimum_MemAvailable_bytes",
            "maximum_SwapUsed_bytes",
            "conflicting_process_tokens",
            "execution_tuning_science_independent",
        ),
        "execution",
    )
    if (
        not isinstance(execution["worker_count"], int)
        or not 1 <= execution["worker_count"] <= 8
        or not isinstance(execution["minimum_MemAvailable_bytes"], int)
        or execution["minimum_MemAvailable_bytes"] < 8 * GIB
        or not isinstance(execution["maximum_SwapUsed_bytes"], int)
        or execution["maximum_SwapUsed_bytes"] < 0
        or not isinstance(execution["conflicting_process_tokens"], list)
        or execution["execution_tuning_science_independent"] is not True
    ):
        raise Phase3H5H6FactorizationInterfacesError("execution contract changed")

    formal = _exact_keys(
        spec["formal_artifact_contract"],
        (
            "artifact_root",
            "ordered_artifact_types",
            "build_object_count",
            "registered_object_count",
            "content_addressed_create_once",
            "publication_manifest_root_last",
            "fresh_replay_separate_process_clean_root_last",
            "registered_public_replay_zero_write",
            "recursive_inventory_exact",
        ),
        "formal artifact contract",
    )
    if (
        formal["ordered_artifact_types"]
        != [CONTRACT_TYPE, H5_AUDIT_TYPE, H5_INTERFACE_TYPE, H6_AUDIT_TYPE, H6_INTERFACE_TYPE, READY_TYPE, MANIFEST_TYPE, CLEAN_TYPE]
        or formal["build_object_count"] != BUILD_OBJECT_COUNT
        or formal["registered_object_count"] != REGISTERED_OBJECT_COUNT
        or any(
            formal[key] is not True
            for key in (
                "content_addressed_create_once",
                "publication_manifest_root_last",
                "fresh_replay_separate_process_clean_root_last",
                "registered_public_replay_zero_write",
                "recursive_inventory_exact",
            )
        )
    ):
        raise Phase3H5H6FactorizationInterfacesError("formal artifact contract changed")

    registry = _exact_keys(
        spec["formal_promotion_registry"],
        (
            "promotion_authorized",
            "formal_replay_authorized",
            "contract_sha256",
            "H5_audit_sha256",
            "H5_interface_sha256",
            "H6_audit_sha256",
            "H6_interface_sha256",
            "ready_sha256",
            "manifest_sha256",
            "clean_replay_sha256",
        ),
        "formal promotion registry",
    )
    if not isinstance(registry["promotion_authorized"], bool) or not isinstance(
        registry["formal_replay_authorized"], bool
    ):
        raise Phase3H5H6FactorizationInterfacesError("formal authorization changed")

    claim = _exact_keys(
        spec["claim_boundary"],
        (
            "status",
            "exact_function_root_count_ready",
            "H5_registered_hard_gate_ready",
            "H5_exact_route_audit_count_ready",
            "H6_registered_hard_gate_ready",
            "H6_twelve_ring_function_family_ready",
            "H6_post_IBP_route_ledger_ready",
            "H6_twenty_two_trace_assembly_ready",
            "adjacent_interface_record_count",
            "soft_interface_record_count",
            "structural_D5_used_as_function_substitute",
            "structural_color_used_as_function_substitute",
            "external_target_read",
            "known_answer_consumed",
            "superseded_root_consumed",
            "interfaces_complete",
            "registered_formal_interfaces",
            "scientific_full_numerator_certificate",
            "persistent_artifact_count",
        ),
        "claim boundary",
    )
    function_ready = sum(bool(row["ready"]) for row in functions)
    audit_ready = sum(bool(row["ready"]) for row in audits)
    if (
        claim["status"] != status
        or claim["exact_function_root_count_ready"] != function_ready
        or claim["H5_exact_route_audit_count_ready"] != audit_ready
        or claim["H5_registered_hard_gate_ready"]
        is not inputs["H5_integrated_symmetry_routing_hard_gate"]["ready"]
        or claim["H6_registered_hard_gate_ready"]
        is not inputs["H6_full_color_amplitude_hard_gate"]["ready"]
        or claim["H6_twelve_ring_function_family_ready"]
        is not inputs["H6_integrated_twelve_ring_function_family"]["ready"]
        or claim["H6_post_IBP_route_ledger_ready"]
        is not inputs["H6_post_IBP_full_color_route_ledger"]["ready"]
        or claim["H6_twenty_two_trace_assembly_ready"]
        is not inputs["H6_twenty_two_trace_function_assembly"]["ready"]
        or any(
            claim[key] is not False
            for key in (
                "structural_D5_used_as_function_substitute",
                "structural_color_used_as_function_substitute",
                "external_target_read",
                "known_answer_consumed",
                "superseded_root_consumed",
                "scientific_full_numerator_certificate",
            )
        )
    ):
        raise Phase3H5H6FactorizationInterfacesError("claim boundary changed")
    all_ready = function_ready == 4 and audit_ready == 4 and all(
        (
            inputs["H5_integrated_symmetry_routing_hard_gate"]["ready"],
            inputs["H6_full_color_amplitude_hard_gate"]["ready"],
            inputs["H6_integrated_twelve_ring_function_family"]["ready"],
            inputs["H6_post_IBP_full_color_route_ledger"]["ready"],
            inputs["H6_twenty_two_trace_function_assembly"]["ready"],
        )
    )
    root_keys = (
        "contract_sha256",
        "H5_audit_sha256",
        "H5_interface_sha256",
        "H6_audit_sha256",
        "H6_interface_sha256",
        "ready_sha256",
        "manifest_sha256",
    )
    if status == REGISTERED_STATUS:
        if (
            not all_ready
            or not registry["promotion_authorized"]
            or not registry["formal_replay_authorized"]
            or claim["adjacent_interface_record_count"] != ADJACENT_COUNT
            or claim["soft_interface_record_count"] != SOFT_COUNT
            or claim["interfaces_complete"] is not True
            or claim["registered_formal_interfaces"] is not True
            or claim["persistent_artifact_count"] != REGISTERED_OBJECT_COUNT
        ):
            raise Phase3H5H6FactorizationInterfacesError("registered claims incomplete")
        for key in root_keys:
            _require_hash(registry[key], f"registered {key}")
        if registry["clean_replay_sha256"] != "DRAFT_PENDING_REPLAY":
            _require_hash(registry["clean_replay_sha256"], "registered clean replay")
    else:
        if (
            all_ready
            or registry["promotion_authorized"]
            or registry["formal_replay_authorized"]
            or any(registry[key] != "DRAFT_PENDING_BUILD" for key in root_keys)
            or registry["clean_replay_sha256"] != "DRAFT_PENDING_REPLAY"
            or claim["adjacent_interface_record_count"] != 0
            or claim["soft_interface_record_count"] != 0
            or claim["interfaces_complete"] is not False
            or claim["registered_formal_interfaces"] is not False
            or claim["persistent_artifact_count"] != 0
        ):
            raise Phase3H5H6FactorizationInterfacesError("blocked claims overreach")


def load_spec(
    spec_path: Path = DEFAULT_SPEC_PATH,
) -> tuple[dict[str, Any], str, str]:
    spec = _load_yaml_unique(spec_path)
    _validate_spec(spec)
    return spec, _sha256_file(spec_path), canonical_json_hash(_scientific_spec_view(spec))


def _source_audit(spec: Mapping[str, Any], *, registered: bool) -> list[dict[str, str]]:
    output = []
    for path_key in sorted(key for key in spec["source_pins"] if key.endswith("_path")):
        path = _resolve_path(spec["source_pins"][path_key]).resolve(strict=True)
        actual = _sha256_file(path)
        expected = spec["source_pins"][path_key.removesuffix("_path") + "_sha256"]
        if registered and expected == "DRAFT":
            raise Phase3H5H6FactorizationInterfacesError(
                f"unfrozen registered source: {path_key}"
            )
        if expected != "DRAFT" and expected != actual:
            raise Phase3H5H6FactorizationInterfacesError(f"source pin changed: {path_key}")
        if path.suffix == ".py":
            _audit_imports(path)
        output.append({"path": str(path), "file_sha256": actual})
    return output


def _read_input(row: Mapping[str, Any], expected_type: str, label: str) -> dict[str, Any]:
    if not row["ready"]:
        raise Phase3H5H6FactorizationInterfacesError(f"{label} is not registered")
    raw_path = _resolve_path(row["artifact_path"])
    if raw_path.is_symlink():
        raise Phase3H5H6FactorizationInterfacesError(f"{label} path is a symlink")
    path = raw_path.resolve(strict=True)
    _reject_forbidden_path(path, label)
    artifact = read_artifact(path, expected_content_hash=row["artifact_sha256"])
    if artifact["artifact_type"] != expected_type:
        raise Phase3H5H6FactorizationInterfacesError(
            f"{label} artifact type changed; structural substitution is forbidden"
        )
    if path.read_bytes() != canonical_json_bytes(artifact) + b"\n":
        raise Phase3H5H6FactorizationInterfacesError(f"{label} bytes are noncanonical")
    return artifact


def _blockers(spec: Mapping[str, Any]) -> list[str]:
    inputs = spec["future_input_registry"]
    output = [
        f"{row['function_id']}_EXACT_FUNCTION_ROOT_PENDING"
        for row in inputs["exact_function_roots"]
        if not row["ready"]
    ]
    if not inputs["H5_integrated_symmetry_routing_hard_gate"]["ready"]:
        output.append("REGISTERED_H5_INTEGRATED_SYMMETRY_ROUTING_HARD_GATE_PENDING")
    output.extend(
        f"H5_{row['family_id']}_EXACT_ROUTE_FUNCTION_AUDIT_ROOT_PENDING"
        for row in inputs["ordered_H5_exact_route_function_audits"]
        if not row["ready"]
    )
    if not inputs["H6_full_color_amplitude_hard_gate"]["ready"]:
        output.append("REGISTERED_H6_FULL_COLOR_AMPLITUDE_HARD_GATE_PENDING")
    for key, label in (
        ("H6_integrated_twelve_ring_function_family", "H6_INTEGRATED_TWELVE_RING_FUNCTION_FAMILY_ROOT_PENDING"),
        ("H6_post_IBP_full_color_route_ledger", "H6_POST_IBP_FULL_COLOR_ROUTE_LEDGER_ROOT_PENDING"),
        ("H6_twenty_two_trace_function_assembly", "H6_TWENTY_TWO_TRACE_FUNCTION_ASSEMBLY_ROOT_PENDING"),
    ):
        if not inputs[key]["ready"]:
            output.append(label)
    return output


@dataclass(frozen=True)
class ResourceState:
    mem_available_bytes: int
    swap_used_bytes: int
    conflicting_processes: tuple[str, ...]


def inspect_resource_state(tokens: Sequence[str]) -> ResourceState:
    values: dict[str, int] = {}
    for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
        key, remainder = line.split(":", 1)
        if key in {"MemAvailable", "SwapTotal", "SwapFree"}:
            values[key] = int(remainder.strip().split()[0]) * 1024
    if set(values) != {"MemAvailable", "SwapTotal", "SwapFree"}:
        raise Phase3H5H6FactorizationInterfacesError("cannot inspect Linux memory")
    conflicts = []
    for proc in sorted(Path("/proc").glob("[0-9]*"), key=lambda value: int(value.name)):
        if int(proc.name) == os.getpid():
            continue
        try:
            command = (proc / "cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace")
        except (OSError, PermissionError, ProcessLookupError):
            continue
        if command and any(token in command for token in tokens):
            conflicts.append(f"pid={proc.name}:{command[:240]}")
    return ResourceState(
        mem_available_bytes=values["MemAvailable"],
        swap_used_bytes=values["SwapTotal"] - values["SwapFree"],
        conflicting_processes=tuple(conflicts),
    )


def _enforce_resource_gate(
    execution: Mapping[str, Any], probe: Callable[[Sequence[str]], ResourceState]
) -> dict[str, Any]:
    state = probe(execution["conflicting_process_tokens"])
    if state.mem_available_bytes < execution["minimum_MemAvailable_bytes"]:
        raise Phase3H5H6FactorizationInterfacesError("resource gate: insufficient MemAvailable")
    if state.swap_used_bytes > execution["maximum_SwapUsed_bytes"]:
        raise Phase3H5H6FactorizationInterfacesError("resource gate: swap use exceeds limit")
    if state.conflicting_processes:
        raise Phase3H5H6FactorizationInterfacesError("resource gate: conflicting heavy process")
    return {
        "executed": True,
        "passed": True,
        "MemAvailable_bytes": state.mem_available_bytes,
        "SwapUsed_bytes": state.swap_used_bytes,
        "conflicting_process_count": 0,
    }


def _validate_exact_functions(spec: Mapping[str, Any]) -> list[dict[str, Any]]:
    output = []
    for ordinal, row in enumerate(spec["future_input_registry"]["exact_function_roots"]):
        artifact = _read_input(row, EXACT_FUNCTION_TYPE, f"{row['function_id']} exact function")
        payload = _exact_keys(
            artifact["payload"],
            (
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
            ),
            f"{row['function_id']} exact function payload",
        )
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
            raise Phase3H5H6FactorizationInterfacesError(
                f"{FUNCTION_IDS[ordinal]} exact function contract failed"
            )
        _require_hash(payload["canonical_function_basis_sha256"], "function basis")
        _require_hash(payload["canonical_exact_function_terms_sha256"], "function terms")
        output.append(artifact)
    return output


def _read_registered_gate_spec(row: Mapping[str, Any], label: str) -> dict[str, Any]:
    path = _resolve_path(row["producer_stage_spec_path"])
    if path.is_symlink():
        raise Phase3H5H6FactorizationInterfacesError(f"{label} producer spec is a symlink")
    path = path.resolve(strict=True)
    _reject_forbidden_path(path, f"{label} producer spec")
    if _sha256_file(path) != row["producer_stage_spec_sha256"]:
        raise Phase3H5H6FactorizationInterfacesError(f"{label} producer StageSpec changed")
    producer = _load_yaml_unique(path)
    if producer.get("status") != row["required_producer_status"]:
        raise Phase3H5H6FactorizationInterfacesError(f"{label} producer is not registered")
    return producer


def _validate_h5(spec: Mapping[str, Any]) -> dict[str, Any]:
    inputs = spec["future_input_registry"]
    gate_row = inputs["H5_integrated_symmetry_routing_hard_gate"]
    producer = _read_registered_gate_spec(gate_row, "H5")
    ready = _read_input(gate_row["ready_artifact"], H5_GATE_READY_TYPE, "H5 hard-gate READY")
    clean = _read_input(
        gate_row["clean_replay_artifact"], H5_GATE_CLEAN_TYPE, "H5 hard-gate clean replay"
    )
    registry = producer.get("formal_promotion_registry")
    if not isinstance(registry, Mapping):
        raise Phase3H5H6FactorizationInterfacesError("H5 producer registry missing")
    if (
        registry.get("ready_sha256") != ready["content_hash"]
        or registry.get("clean_replay_sha256") != clean["content_hash"]
    ):
        raise Phase3H5H6FactorizationInterfacesError("H5 registered roots changed")
    rp = _exact_keys(
        ready["payload"],
        (
            "family_order",
            "family_audit_roots",
            "route_comparison_count",
            "function_composition_check_count",
            "all_160_exact_route_residuals_zero",
            "all_3200_function_compositions_exact",
            "all_atom_maps_bijective_and_namespace_preserving",
            "point_values_used_as_proof",
            "structural_roots_used_as_function_equality",
            "external_target_or_benchmark_read",
            "superseded_root_consumed",
            "H5_final_hard_gate_scientifically_passed",
            "registration_and_clean_replay_still_required",
            "scientific_full_numerator_certificate",
        ),
        "H5 READY payload",
    )
    if (
        rp["family_order"] != list(FAMILY_IDS)
        or rp["route_comparison_count"] != 160
        or rp["function_composition_check_count"] != 3200
        or any(
            rp[key] is not True
            for key in (
                "all_160_exact_route_residuals_zero",
                "all_3200_function_compositions_exact",
                "all_atom_maps_bijective_and_namespace_preserving",
                "H5_final_hard_gate_scientifically_passed",
            )
        )
        or any(
            rp[key] is not False
            for key in (
                "point_values_used_as_proof",
                "structural_roots_used_as_function_equality",
                "external_target_or_benchmark_read",
                "superseded_root_consumed",
                "scientific_full_numerator_certificate",
            )
        )
    ):
        raise Phase3H5H6FactorizationInterfacesError("H5 registered hard gate failed")
    audits = []
    for row, family_id in zip(
        inputs["ordered_H5_exact_route_function_audits"], FAMILY_IDS, strict=True
    ):
        artifact = _read_input(row, H5_ROUTE_AUDIT_TYPE, f"H5 {family_id} route audit")
        payload = artifact["payload"]
        if (
            not isinstance(payload, Mapping)
            or payload.get("family_id") != family_id
            or payload.get("route_comparison_count") != 40
            or payload.get("function_composition_check_count") != 800
            or payload.get("all_exact_residuals_zero") is not True
            or payload.get("cyclic_reflection_parity_and_affine_routing_checked") is not True
            or payload.get("point_values_used_as_proof") is not False
            or payload.get("structural_roots_used_as_function_equality") is not False
            or payload.get("external_target_or_benchmark_read") is not False
            or payload.get("superseded_root_consumed") is not False
            or not isinstance(payload.get("route_comparison_records"), list)
            or len(payload["route_comparison_records"]) != 40
            or not isinstance(payload.get("composition_records"), list)
            or len(payload["composition_records"]) != 800
        ):
            raise Phase3H5H6FactorizationInterfacesError(
                f"H5 {family_id} exact route-function audit failed"
            )
        expected_root = registry.get(f"{family_id}_audit_sha256")
        if expected_root != artifact["content_hash"]:
            raise Phase3H5H6FactorizationInterfacesError(
                f"H5 {family_id} registered audit root changed"
            )
        audits.append(artifact)
    if rp["family_audit_roots"] != {
        family_id: artifact["content_hash"]
        for family_id, artifact in zip(FAMILY_IDS, audits, strict=True)
    }:
        raise Phase3H5H6FactorizationInterfacesError("H5 READY audit ordering changed")
    if set(artifact["content_hash"] for artifact in audits) - set(ready["upstream_hashes"]):
        raise Phase3H5H6FactorizationInterfacesError("H5 READY DAG lineage incomplete")
    if clean["payload"].get("H5_final_hard_gate_complete") is not True:
        raise Phase3H5H6FactorizationInterfacesError("H5 clean replay is incomplete")
    return {"ready": ready, "clean": clean, "audits": audits}


def _validate_h6(spec: Mapping[str, Any]) -> dict[str, Any]:
    inputs = spec["future_input_registry"]
    gate_row = inputs["H6_full_color_amplitude_hard_gate"]
    producer = _read_registered_gate_spec(gate_row, "H6")
    ready = _read_input(gate_row["ready_artifact"], H6_GATE_READY_TYPE, "H6 hard-gate READY")
    clean = _read_input(
        gate_row["clean_replay_artifact"], H6_GATE_CLEAN_TYPE, "H6 hard-gate clean replay"
    )
    family = _read_input(
        inputs["H6_integrated_twelve_ring_function_family"],
        H6_FUNCTION_FAMILY_TYPE,
        "H6 twelve-ring function family",
    )
    route = _read_input(
        inputs["H6_post_IBP_full_color_route_ledger"],
        H6_ROUTE_LEDGER_TYPE,
        "H6 post-IBP route ledger",
    )
    assembly = _read_input(
        inputs["H6_twenty_two_trace_function_assembly"],
        H6_TRACE_ASSEMBLY_TYPE,
        "H6 twenty-two-trace assembly",
    )
    registry = producer.get("formal_promotion_registry")
    product_inputs = producer.get("integrated_input_registry")
    if not isinstance(registry, Mapping) or not isinstance(product_inputs, Mapping):
        raise Phase3H5H6FactorizationInterfacesError("H6 producer registries missing")
    if (
        registry.get("ready_sha256") != ready["content_hash"]
        or registry.get("assembly_sha256") != assembly["content_hash"]
        or registry.get("clean_replay_sha256") != clean["content_hash"]
        or product_inputs.get("function_family", {}).get("artifact_sha256")
        != family["content_hash"]
        or product_inputs.get("global_post_IBP_route_ledger", {}).get("artifact_sha256")
        != route["content_hash"]
    ):
        raise Phase3H5H6FactorizationInterfacesError("H6 registered roots changed")
    rp = ready["payload"]
    if (
        not isinstance(rp, Mapping)
        or rp.get("status") != "PHASE3_H6_FULL_COLOR_AMPLITUDE_HARD_GATE_READY"
        or rp.get("assembly_sha256") != assembly["content_hash"]
        or rp.get("integrated_function_equality_verified") is not True
        or rp.get("leading_and_subleading_trace_functions_constructed") is not True
        or rp.get("exact_basis_transform_verified") is not True
        or rp.get("functional_COP_U1_decoupling_verified") is not True
        or rp.get("explicit_color_index_function_equality_verified") is not True
        or rp.get("structural_algebra_used_as_integrated_function_substitute") is not False
        or rp.get("external_target_read") is not False
        or rp.get("H6_final_hard_gate_complete") is not True
    ):
        raise Phase3H5H6FactorizationInterfacesError("H6 registered hard gate failed")
    fp = family["payload"]
    if (
        not isinstance(fp, Mapping)
        or fp.get("ring_component_count") != RING_COUNT
        or not isinstance(fp.get("ordered_ring_function_roots"), list)
        or len(fp["ordered_ring_function_roots"]) != RING_COUNT
        or fp.get("H1_H4_integrated_functional_hard_gates_complete") is not True
        or fp.get("H5_all_cyclic_reflection_parity_image_routes_complete") is not True
        or fp.get("all_required_scheme_sheet_epsilon_orders_complete") is not True
        or fp.get("full_function_not_endpoint_samples") is not True
        or fp.get("integrated_amplitude_not_integrand") is not True
        or any(fp.get(key) is not False for key in ("external_target_read", "known_answer_consumed", "superseded_root_consumed"))
    ):
        raise Phase3H5H6FactorizationInterfacesError("H6 twelve-ring function family failed")
    gp = route["payload"]
    if (
        not isinstance(gp, Mapping)
        or gp.get("function_family_sha256") != family["content_hash"]
        or gp.get("graph_count") != 297
        or gp.get("ring_count") != RING_COUNT
        or not isinstance(gp.get("ordered_ring_route_roots"), list)
        or len(gp["ordered_ring_route_roots"]) != RING_COUNT
        or not isinstance(gp.get("direct_post_IBP_trace_function_commitments"), list)
        or len(gp["direct_post_IBP_trace_function_commitments"]) != TRACE_COUNT
        or any(
            gp.get(key) is not True
            for key in (
                "post_IBP_graph_sum_to_ring_complete",
                "canonical_MI_to_integrated_function_linearity_complete",
                "H5_functional_image_routing_complete",
                "graph_routing_and_normalization_complete",
                "integrand_structure_not_used_as_integrated_substitute",
            )
        )
        or any(gp.get(key) is not False for key in ("external_target_read", "known_answer_consumed", "superseded_root_consumed"))
    ):
        raise Phase3H5H6FactorizationInterfacesError("H6 post-IBP route ledger failed")
    if not {family["content_hash"]}.issubset(set(route["upstream_hashes"])):
        raise Phase3H5H6FactorizationInterfacesError("H6 route DAG lineage incomplete")
    ap = assembly["payload"]
    detail = ap.get("assembly") if isinstance(ap, Mapping) else None
    color = detail.get("explicit_color_index_function_audit") if isinstance(detail, Mapping) else None
    if (
        not isinstance(ap, Mapping)
        or ap.get("status") != "PHASE3_H6_FULL_COLOR_AMPLITUDE_HARD_GATE_READY"
        or ap.get("structural_algebra_used_as_integrated_function_substitute") is not False
        or ap.get("external_target_read") is not False
        or not isinstance(detail, Mapping)
        or len(detail.get("ordered_leading_trace_function_sha256s", [])) != LEADING_TRACE_COUNT
        or len(detail.get("ordered_subleading_trace_function_sha256s", [])) != SUBLEADING_TRACE_COUNT
        or detail.get("functional_COP_U1_check_count", 0) <= 0
        or detail.get("direct_post_IBP_trace_function_commitment_check_count") != TRACE_COUNT
        or detail.get("all_exact_function_residuals_zero") is not True
        or detail.get("structural_algebra_used_as_integrated_function_substitute") is not False
        or any(detail.get(key) is not False for key in ("external_target_read", "known_answer_consumed", "superseded_root_consumed"))
        or not isinstance(color, Mapping)
        or color.get("SU2_function_atom_check_count", 0) <= 0
        or color.get("SU3_function_atom_check_count", 0) <= 0
        or color.get("all_integrated_function_color_residuals_zero") is not True
    ):
        raise Phase3H5H6FactorizationInterfacesError(
            "H6 12-ring/22-trace/COP-U1/SU2-SU3 assembly failed"
        )
    if clean["payload"].get("H6_final_hard_gate_complete") is not True:
        raise Phase3H5H6FactorizationInterfacesError("H6 clean replay is incomplete")
    return {
        "ready": ready,
        "clean": clean,
        "family": family,
        "route": route,
        "assembly": assembly,
    }


def _h5_route_function_root(audit: Mapping[str, Any], profile_id: str) -> str:
    matches = [
        row
        for row in audit["payload"]["route_comparison_records"]
        if row.get("seed_profile_id") == profile_id
        and row.get("transformation_id") == "C0P0"
        and row.get("exact_residual_term_count") == 0
    ]
    if len(matches) != 1:
        raise Phase3H5H6FactorizationInterfacesError(
            f"H5 exact identity-route function missing for {profile_id}"
        )
    return _require_hash(matches[0].get("supplied_function_sha256"), "H5 route function")


def _derive_interface_records(
    spec: Mapping[str, Any],
    functions: Sequence[Mapping[str, Any]],
    h5: Mapping[str, Any],
    h6: Mapping[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    adjacent_rows, soft_rows = _request_inventory()
    function_roots = [artifact["content_hash"] for artifact in functions]
    h5_audit_roots = [artifact["content_hash"] for artifact in h5["audits"]]
    detail = h6["assembly"]["payload"]["assembly"]
    trace_roots = list(detail["ordered_leading_trace_function_sha256s"]) + list(
        detail["ordered_subleading_trace_function_sha256s"]
    )
    if len(trace_roots) != TRACE_COUNT:
        raise Phase3H5H6FactorizationInterfacesError("H6 trace root count changed")
    cop_root = canonical_json_hash(
        {
            "functional_COP_U1_check_count": detail["functional_COP_U1_check_count"],
            "ordered_subleading_trace_function_sha256s": detail[
                "ordered_subleading_trace_function_sha256s"
            ],
        }
    )
    color_root = canonical_json_hash(detail["explicit_color_index_function_audit"])
    normalization_root = spec["interface_record_contract"][
        "normalization_scheme_root_sha256"
    ]
    h5_records: list[dict[str, Any]] = []
    h6_records: list[dict[str, Any]] = []
    for ordinal, (kind, source) in enumerate(
        [("adjacent", row) for row in adjacent_rows]
        + [("soft", row) for row in soft_rows]
    ):
        request_id = source["obligation_id"]
        profile_id = request_id.split("::", 1)[0]
        function_id = profile_id.split("_", 1)[0]
        if function_id not in {"H3", "H4"}:
            raise Phase3H5H6FactorizationInterfacesError(
                f"factorization request escaped H3/H4: {request_id}"
            )
        function_ordinal = FUNCTION_IDS.index(function_id)
        parity_route = "P1" if profile_id.endswith("parity_swap") else "P0"
        h5_root = _h5_route_function_root(h5["audits"][function_ordinal], profile_id)
        common = {
            "request_ordinal": ordinal,
            "request_kind": kind,
            "request_id": request_id,
            "function_id": function_id,
            "profile_id": profile_id,
            "parity_route": parity_route,
            "scheme_profiles": ["FDH", "HV"],
            "epsilon_orders": [-2, -1, 0],
            "feynman_prescription": "+i0",
            "normalization_scheme_root_sha256": normalization_root,
            "ordered_exact_function_roots": function_roots,
            "selected_exact_function_root_sha256": function_roots[function_ordinal],
            "H5_registered_hard_gate_sha256": h5["ready"]["content_hash"],
            "ordered_H5_exact_route_audit_roots": h5_audit_roots,
            "H5_selected_exact_route_function_sha256": h5_root,
            "interface_frozen_before_factorization_target_access": True,
            "factorization_target_not_used_to_construct_interface": True,
            "external_target_read": False,
            "benchmark_target_read": False,
            "known_answer_consumed": False,
            "superseded_root_consumed": False,
        }
        h5_record = {
            **common,
            "independent_H5_record_sha256": canonical_json_hash(common),
        }
        h5_records.append(h5_record)
        extension = {
            **h5_record,
            "H6_registered_hard_gate_sha256": h6["ready"]["content_hash"],
            "H6_twelve_ring_function_family_sha256": h6["family"]["content_hash"],
            "H6_post_IBP_route_ledger_sha256": h6["route"]["content_hash"],
            "H6_twenty_two_trace_assembly_sha256": h6["assembly"]["content_hash"],
            "H6_selected_trace_function_sha256": trace_roots[ordinal % TRACE_COUNT],
            "functional_COP_U1_commitment_sha256": cop_root,
            "explicit_SU2_SU3_function_commitment_sha256": color_root,
        }
        h6_records.append(
            {
                **extension,
                "independent_H6_record_sha256": canonical_json_hash(extension),
            }
        )
    if (
        len(h5_records) != REQUEST_COUNT
        or len(h6_records) != REQUEST_COUNT
        or [row["request_id"] for row in h5_records]
        != spec["interface_record_contract"]["ordered_adjacent_request_ids"]
        + spec["interface_record_contract"]["ordered_soft_request_ids"]
    ):
        raise Phase3H5H6FactorizationInterfacesError("interface record order changed")
    return h5_records, h6_records


def assert_adjacent_consumer_payload_compatibility(
    h5: Mapping[str, Any], h6: Mapping[str, Any], function_roots: Sequence[str]
) -> None:
    """Apply the adjacent gate's exact payload schemas to the two interfaces."""

    adjacent._exact_keys(  # noqa: SLF001
        h5["payload"],
        (
            "schema_version",
            "status",
            "ordered_exact_function_roots",
            "cyclic_reflection_parity_function_routes_complete",
            "interface_frozen_before_factorization_target_access",
            "factorization_target_not_used_to_construct_interface",
            "external_target_read",
            "benchmark_target_read",
            "known_answer_consumed",
            "superseded_root_consumed",
        ),
        "H5 interface payload",
    )
    adjacent._exact_keys(  # noqa: SLF001
        h6["payload"],
        (
            "schema_version",
            "status",
            "ordered_exact_function_roots",
            "H5_interface_sha256",
            "leading_and_subleading_trace_functions_complete",
            "full_color_function_assembly_complete",
            "interface_frozen_before_factorization_target_access",
            "factorization_target_not_used_to_construct_interface",
            "external_target_read",
            "benchmark_target_read",
            "known_answer_consumed",
            "superseded_root_consumed",
        ),
        "H6 interface payload",
    )
    roots = list(function_roots)
    if (
        h5["artifact_type"] != H5_INTERFACE_TYPE
        or h6["artifact_type"] != H6_INTERFACE_TYPE
        or h5["payload"]["status"]
        != "PHASE3_H5_FACTORIZATION_FUNCTIONAL_INTERFACE_REGISTERED"
        or h6["payload"]["status"]
        != "PHASE3_H6_FACTORIZATION_FULL_COLOR_INTERFACE_REGISTERED"
        or h5["payload"]["ordered_exact_function_roots"] != roots
        or h6["payload"]["ordered_exact_function_roots"] != roots
        or h6["payload"]["H5_interface_sha256"] != h5["content_hash"]
        or not set(roots).issubset(set(h5["upstream_hashes"]))
        or not {h5["content_hash"], *roots}.issubset(set(h6["upstream_hashes"]))
        or any(
            h5["payload"][key] is not True
            for key in (
                "cyclic_reflection_parity_function_routes_complete",
                "interface_frozen_before_factorization_target_access",
                "factorization_target_not_used_to_construct_interface",
            )
        )
        or any(
            h6["payload"][key] is not True
            for key in (
                "leading_and_subleading_trace_functions_complete",
                "full_color_function_assembly_complete",
                "interface_frozen_before_factorization_target_access",
                "factorization_target_not_used_to_construct_interface",
            )
        )
        or any(
            artifact["payload"][key] is not False
            for artifact in (h5, h6)
            for key in (
                "external_target_read",
                "benchmark_target_read",
                "known_answer_consumed",
                "superseded_root_consumed",
            )
        )
    ):
        raise Phase3H5H6FactorizationInterfacesError(
            "adjacent factorization consumer compatibility failed"
        )


def run_phase3_h5_h6_factorization_interfaces_no_store(
    spec_path: Path = DEFAULT_SPEC_PATH,
    *,
    workers: int | None = None,
    resource_probe: Callable[[Sequence[str]], ResourceState] = inspect_resource_state,
) -> dict[str, Any]:
    spec, raw_hash, science_hash = load_spec(spec_path)
    registered = spec["status"] == REGISTERED_STATUS
    source_records = _source_audit(spec, registered=registered)
    blockers = _blockers(spec)
    worker_count = spec["execution"]["worker_count"] if workers is None else workers
    if not isinstance(worker_count, int) or not 1 <= worker_count <= 8:
        raise Phase3H5H6FactorizationInterfacesError("worker count must be in [1, 8]")
    resource = {
        "executed": False,
        "passed": False,
        "reason": "blocked inputs; resource gate intentionally not entered",
    }
    h5_records: list[dict[str, Any]] = []
    h6_records: list[dict[str, Any]] = []
    roots: dict[str, Any] = {}
    if not blockers:
        resource = _enforce_resource_gate(spec["execution"], resource_probe)
        functions = _validate_exact_functions(spec)
        h5 = _validate_h5(spec)
        h6 = _validate_h6(spec)
        h5_records, h6_records = _derive_interface_records(spec, functions, h5, h6)
        roots = {
            "ordered_exact_function_roots": [artifact["content_hash"] for artifact in functions],
            "H5_registered_hard_gate_sha256": h5["ready"]["content_hash"],
            "ordered_H5_exact_route_audit_roots": [artifact["content_hash"] for artifact in h5["audits"]],
            "H6_registered_hard_gate_sha256": h6["ready"]["content_hash"],
            "H6_twelve_ring_function_family_sha256": h6["family"]["content_hash"],
            "H6_post_IBP_route_ledger_sha256": h6["route"]["content_hash"],
            "H6_twenty_two_trace_assembly_sha256": h6["assembly"]["content_hash"],
        }
    complete = not blockers
    core = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": PROOF_STATUS if complete else BLOCKED_STATUS,
        "stage_spec_scientific_sha256": science_hash,
        "source_pin_records_sha256": canonical_json_hash(source_records),
        "ordered_blockers": blockers,
        "blocker_count": len(blockers),
        "resource_gate": resource,
        "registered_functional_roots": roots,
        "ordered_H5_interface_records": h5_records,
        "ordered_H6_interface_records": h6_records,
        "adjacent_interface_record_count": ADJACENT_COUNT if complete else 0,
        "soft_interface_record_count": SOFT_COUNT if complete else 0,
        "H5_interface_record_ledger_sha256": canonical_json_hash(h5_records),
        "H6_interface_record_ledger_sha256": canonical_json_hash(h6_records),
        "structural_D5_used_as_function_substitute": False,
        "structural_color_used_as_function_substitute": False,
        "interface_frozen_before_factorization_target_access": complete,
        "external_target_read": False,
        "benchmark_target_read": False,
        "known_answer_consumed": False,
        "superseded_root_consumed": False,
        "interfaces_complete": complete,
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
    spec: Mapping[str, Any], science_hash: str, run: Mapping[str, Any], *, process_id: int
) -> list[dict[str, Any]]:
    if run.get("interfaces_complete") is not True or run.get("blocker_count") != 0:
        raise Phase3H5H6FactorizationInterfacesError("blocked run cannot build interfaces")
    roots = run["registered_functional_roots"]
    function_roots = roots["ordered_exact_function_roots"]
    contract = make_artifact(
        artifact_type=CONTRACT_TYPE,
        spec_hash=science_hash,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": READY_STATUS,
            "interface_record_contract": spec["interface_record_contract"],
            "registered_functional_roots": roots,
            "exact_function_and_route_artifacts_required": True,
            "structural_D5_or_color_substitution_forbidden": True,
            "interface_frozen_before_factorization_target_access": True,
            "external_target_read": False,
        },
    )
    h5_audit = make_artifact(
        artifact_type=H5_AUDIT_TYPE,
        spec_hash=science_hash,
        payload={
            "schema_version": 1,
            "status": READY_STATUS,
            "ordered_interface_records": run["ordered_H5_interface_records"],
            "record_count": REQUEST_COUNT,
            "adjacent_record_count": ADJACENT_COUNT,
            "soft_record_count": SOFT_COUNT,
            "record_ledger_sha256": run["H5_interface_record_ledger_sha256"],
            "all_cyclic_reflection_parity_routes_exact": True,
            "structural_D5_used_as_function_substitute": False,
            "external_target_read": False,
        },
        upstream_hashes=[contract["content_hash"]],
    )
    h5_interface = make_artifact(
        artifact_type=H5_INTERFACE_TYPE,
        spec_hash=science_hash,
        payload={
            "schema_version": 1,
            "status": "PHASE3_H5_FACTORIZATION_FUNCTIONAL_INTERFACE_REGISTERED",
            "ordered_exact_function_roots": function_roots,
            "cyclic_reflection_parity_function_routes_complete": True,
            "interface_frozen_before_factorization_target_access": True,
            "factorization_target_not_used_to_construct_interface": True,
            "external_target_read": False,
            "benchmark_target_read": False,
            "known_answer_consumed": False,
            "superseded_root_consumed": False,
        },
        upstream_hashes=[h5_audit["content_hash"], *function_roots],
    )
    h6_audit = make_artifact(
        artifact_type=H6_AUDIT_TYPE,
        spec_hash=science_hash,
        payload={
            "schema_version": 1,
            "status": READY_STATUS,
            "ordered_interface_records": run["ordered_H6_interface_records"],
            "record_count": REQUEST_COUNT,
            "adjacent_record_count": ADJACENT_COUNT,
            "soft_record_count": SOFT_COUNT,
            "record_ledger_sha256": run["H6_interface_record_ledger_sha256"],
            "twelve_ring_twenty_two_trace_COP_U1_SU2_SU3_complete": True,
            "structural_color_used_as_function_substitute": False,
            "external_target_read": False,
        },
        upstream_hashes=[contract["content_hash"]],
    )
    h6_interface = make_artifact(
        artifact_type=H6_INTERFACE_TYPE,
        spec_hash=science_hash,
        payload={
            "schema_version": 1,
            "status": "PHASE3_H6_FACTORIZATION_FULL_COLOR_INTERFACE_REGISTERED",
            "ordered_exact_function_roots": function_roots,
            "H5_interface_sha256": h5_interface["content_hash"],
            "leading_and_subleading_trace_functions_complete": True,
            "full_color_function_assembly_complete": True,
            "interface_frozen_before_factorization_target_access": True,
            "factorization_target_not_used_to_construct_interface": True,
            "external_target_read": False,
            "benchmark_target_read": False,
            "known_answer_consumed": False,
            "superseded_root_consumed": False,
        },
        upstream_hashes=[h5_interface["content_hash"], h6_audit["content_hash"], *function_roots],
    )
    assert_adjacent_consumer_payload_compatibility(h5_interface, h6_interface, function_roots)
    ready = make_artifact(
        artifact_type=READY_TYPE,
        spec_hash=science_hash,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": READY_STATUS,
            "H5_audit_sha256": h5_audit["content_hash"],
            "H5_interface_sha256": h5_interface["content_hash"],
            "H6_audit_sha256": h6_audit["content_hash"],
            "H6_interface_sha256": h6_interface["content_hash"],
            "adjacent_interface_record_count": ADJACENT_COUNT,
            "soft_interface_record_count": SOFT_COUNT,
            "adjacent_consumer_payload_compatibility_verified": True,
            "structural_substitution_used": False,
            "external_target_read": False,
            "scientific_full_numerator_certificate": False,
        },
        upstream_hashes=[h5_interface["content_hash"], h6_interface["content_hash"]],
    )
    pre_manifest = [contract, h5_audit, h5_interface, h6_audit, h6_interface, ready]
    manifest = make_artifact(
        artifact_type=MANIFEST_TYPE,
        spec_hash=science_hash,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": READY_STATUS,
            "ordered_member_records": [
                {
                    "path": _artifact_path(Path("."), artifact).as_posix().removeprefix("./"),
                    "artifact_type": artifact["artifact_type"],
                    "content_hash": artifact["content_hash"],
                    "upstream_hashes": artifact["upstream_hashes"],
                }
                for artifact in pre_manifest
            ],
            "ordered_external_input_roots": sorted(
                {
                    root
                    for artifact in pre_manifest
                    for root in artifact["upstream_hashes"]
                    if root not in {member["content_hash"] for member in pre_manifest}
                }
            ),
            "publication_root_sha256": ready["content_hash"],
            "member_count": len(pre_manifest),
            "publication_manifest_written_last": True,
        },
        upstream_hashes=[ready["content_hash"]],
        metadata={"build_process_id": process_id},
    )
    return [*pre_manifest, manifest]


def _formal_roots(objects: Sequence[Mapping[str, Any]]) -> dict[str, str]:
    if [artifact["artifact_type"] for artifact in objects] != [
        CONTRACT_TYPE,
        H5_AUDIT_TYPE,
        H5_INTERFACE_TYPE,
        H6_AUDIT_TYPE,
        H6_INTERFACE_TYPE,
        READY_TYPE,
        MANIFEST_TYPE,
    ]:
        raise Phase3H5H6FactorizationInterfacesError("formal object order changed")
    keys = (
        "contract_sha256",
        "H5_audit_sha256",
        "H5_interface_sha256",
        "H6_audit_sha256",
        "H6_interface_sha256",
        "ready_sha256",
        "manifest_sha256",
    )
    return {key: artifact["content_hash"] for key, artifact in zip(keys, objects, strict=True)}


def _validate_registered_roots(
    spec: Mapping[str, Any], objects: Sequence[Mapping[str, Any]]
) -> None:
    roots = _formal_roots(objects)
    registry = spec["formal_promotion_registry"]
    for key, root in roots.items():
        if registry[key] != root:
            raise Phase3H5H6FactorizationInterfacesError(
                f"registered formal root mismatch: {key}"
            )


def _write_create_once(path: Path, artifact: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = _artifact_bytes(artifact)
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    except FileExistsError as exc:
        raise Phase3H5H6FactorizationInterfacesError(
            f"create-once path already exists: {path}"
        ) from exc
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
    except BaseException:
        try:
            path.unlink()
        except OSError:
            pass
        raise


def _formal_inventory(root: Path) -> list[Path]:
    if not root.exists():
        return []
    return sorted(
        (path for path in root.rglob("*.json") if path.is_file()),
        key=lambda path: path.relative_to(root).as_posix(),
    )


def _tree_snapshot(root: Path) -> tuple[tuple[str, str, int, int, int], ...]:
    output = []
    for path in _formal_inventory(root):
        stat = path.stat()
        raw = path.read_bytes()
        output.append(
            (
                path.relative_to(root).as_posix(),
                sha256(raw).hexdigest(),
                len(raw),
                stat.st_mtime_ns,
                stat.st_ino,
            )
        )
    return tuple(output)


def _verify_publication(
    root: Path, objects: Sequence[Mapping[str, Any]], *, allow_clean: bool
) -> None:
    expected = {
        _artifact_path(root, artifact).resolve(): artifact for artifact in objects
    }
    actual = {path.resolve() for path in _formal_inventory(root)}
    clean_paths = {
        path for path in actual if path.parent.name == CLEAN_TYPE
    }
    if allow_clean:
        actual -= clean_paths
    if actual != set(expected):
        raise Phase3H5H6FactorizationInterfacesError("recursive publication inventory changed")
    for path, artifact in expected.items():
        loaded = read_artifact(path, expected_content_hash=artifact["content_hash"])
        if path.read_bytes() != _artifact_bytes(loaded):
            raise Phase3H5H6FactorizationInterfacesError("publication bytes changed")
    manifest = objects[-1]
    member_records = manifest["payload"]["ordered_member_records"]
    if [row["content_hash"] for row in member_records] != [
        artifact["content_hash"] for artifact in objects[:-1]
    ]:
        raise Phase3H5H6FactorizationInterfacesError("publication manifest ordering changed")
    if manifest["payload"]["publication_root_sha256"] != objects[-2]["content_hash"]:
        raise Phase3H5H6FactorizationInterfacesError("publication root changed")


def build_and_write_phase3_h5_h6_factorization_interfaces(
    spec_path: Path = DEFAULT_SPEC_PATH,
    *,
    artifact_root: Path = DEFAULT_ARTIFACT_ROOT,
    workers: int | None = None,
    resource_probe: Callable[[Sequence[str]], ResourceState] = inspect_resource_state,
    _process_id: int | None = None,
) -> dict[str, Any]:
    spec, _raw, science_hash = load_spec(spec_path)
    registry = spec["formal_promotion_registry"]
    if spec["status"] != REGISTERED_STATUS or registry["promotion_authorized"] is not True:
        raise Phase3H5H6FactorizationInterfacesError("formal interface build is not authorized")
    if artifact_root.exists() and any(artifact_root.iterdir()):
        raise Phase3H5H6FactorizationInterfacesError("formal build requires an empty artifact root")
    run = run_phase3_h5_h6_factorization_interfaces_no_store(
        spec_path, workers=workers, resource_probe=resource_probe
    )
    process_id = os.getpid() if _process_id is None else _process_id
    objects = _build_formal_objects(spec, science_hash, run, process_id=process_id)
    _validate_registered_roots(spec, objects)
    order = []
    for artifact in objects:
        _write_create_once(_artifact_path(artifact_root, artifact), artifact)
        order.append(artifact["artifact_type"])
    _verify_publication(artifact_root, objects, allow_clean=False)
    return {
        **run,
        "status": READY_STATUS,
        "formal_write_count": len(objects),
        "persistent_artifact_count": len(_formal_inventory(artifact_root)),
        "write_order": order,
        **_formal_roots(objects),
    }


def _clean_artifact(
    science_hash: str, manifest_hash: str, *, build_process_id: int, replay_process_id: int
) -> dict[str, Any]:
    return make_artifact(
        artifact_type=CLEAN_TYPE,
        spec_hash=science_hash,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": READY_STATUS,
            "manifest_sha256": manifest_hash,
            "fresh_science_recomputed": True,
            "fresh_manifest_identical": True,
            "build_prefix_bytes_sizes_mtimes_inodes_unchanged": True,
            "fresh_replay_executed_in_different_process": build_process_id != replay_process_id,
            "registered_public_replay_zero_write": True,
            "H5_H6_factorization_interfaces_complete": True,
            "external_target_read": False,
            "scientific_full_numerator_certificate": False,
        },
        upstream_hashes=[manifest_hash],
    )


def replay_and_promote_phase3_h5_h6_factorization_interfaces(
    spec_path: Path = DEFAULT_SPEC_PATH,
    *,
    artifact_root: Path = DEFAULT_ARTIFACT_ROOT,
    workers: int | None = None,
    resource_probe: Callable[[Sequence[str]], ResourceState] = inspect_resource_state,
    _process_id: int | None = None,
) -> dict[str, Any]:
    spec, _raw, science_hash = load_spec(spec_path)
    registry = spec["formal_promotion_registry"]
    if spec["status"] != REGISTERED_STATUS or registry["formal_replay_authorized"] is not True:
        raise Phase3H5H6FactorizationInterfacesError("formal interface replay is not authorized")
    manifest_path = artifact_root / MANIFEST_TYPE / f"{registry['manifest_sha256']}.json"
    manifest_on_disk = read_artifact(
        manifest_path, expected_content_hash=registry["manifest_sha256"]
    )
    build_pid = int(manifest_on_disk.get("metadata", {}).get("build_process_id", -1))
    replay_pid = os.getpid() if _process_id is None else _process_id
    if build_pid == replay_pid:
        raise Phase3H5H6FactorizationInterfacesError(
            "fresh replay must execute in a different process"
        )
    run = run_phase3_h5_h6_factorization_interfaces_no_store(
        spec_path, workers=workers, resource_probe=resource_probe
    )
    objects = _build_formal_objects(spec, science_hash, run, process_id=replay_pid)
    _validate_registered_roots(spec, objects)
    if objects[-1]["content_hash"] != manifest_on_disk["content_hash"]:
        raise Phase3H5H6FactorizationInterfacesError("fresh science changed manifest root")
    before = _tree_snapshot(artifact_root)
    _verify_publication(artifact_root, objects, allow_clean=True)
    clean = _clean_artifact(
        science_hash,
        objects[-1]["content_hash"],
        build_process_id=build_pid,
        replay_process_id=replay_pid,
    )
    registered_clean = registry["clean_replay_sha256"]
    clean_path = _artifact_path(artifact_root, clean)
    write_count = 0
    if registered_clean == "DRAFT_PENDING_REPLAY":
        if any(path.parent.name == CLEAN_TYPE for path in _formal_inventory(artifact_root)):
            raise Phase3H5H6FactorizationInterfacesError("unregistered clean replay already exists")
        _write_create_once(clean_path, clean)
        write_count = 1
    else:
        if registered_clean != clean["content_hash"]:
            raise Phase3H5H6FactorizationInterfacesError("registered clean replay root changed")
        loaded = read_artifact(clean_path, expected_content_hash=registered_clean)
        if clean_path.read_bytes() != _artifact_bytes(loaded):
            raise Phase3H5H6FactorizationInterfacesError("registered clean replay bytes changed")
    after = _tree_snapshot(artifact_root)
    if write_count == 0 and before != after:
        raise Phase3H5H6FactorizationInterfacesError("public replay was not zero-write")
    if write_count == 1:
        after_without_clean = tuple(
            row for row in after if not row[0].startswith(f"{CLEAN_TYPE}/")
        )
        if after_without_clean != before:
            raise Phase3H5H6FactorizationInterfacesError("fresh replay changed build prefix")
    if len(after) != REGISTERED_OBJECT_COUNT:
        raise Phase3H5H6FactorizationInterfacesError("registered inventory count changed")
    return {
        **run,
        "status": READY_STATUS,
        "manifest_sha256": objects[-1]["content_hash"],
        "clean_replay_sha256": clean["content_hash"],
        "formal_write_count": write_count,
        "persistent_artifact_count": len(after),
        "registered_public_replay_zero_write": write_count == 0,
    }


__all__ = [
    "ADJACENT_COUNT",
    "BLOCKED_STATUS",
    "BUILD_OBJECT_COUNT",
    "CLEAN_TYPE",
    "CONTRACT_TYPE",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_SPEC_PATH",
    "GIB",
    "H5_AUDIT_TYPE",
    "H5_INTERFACE_TYPE",
    "H6_AUDIT_TYPE",
    "H6_INTERFACE_TYPE",
    "MANIFEST_TYPE",
    "Phase3H5H6FactorizationInterfacesError",
    "PROOF_STATUS",
    "READY_STATUS",
    "READY_TYPE",
    "REGISTERED_OBJECT_COUNT",
    "REGISTERED_STATUS",
    "ResourceState",
    "SOFT_COUNT",
    "assert_adjacent_consumer_payload_compatibility",
    "build_and_write_phase3_h5_h6_factorization_interfaces",
    "inspect_resource_state",
    "load_spec",
    "replay_and_promote_phase3_h5_h6_factorization_interfaces",
    "run_phase3_h5_h6_factorization_interfaces_no_store",
]
