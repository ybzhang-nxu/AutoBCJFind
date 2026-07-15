"""Production successor for exact adjacent/soft factorization hard gates.

The frozen readiness layer establishes kinematics, channel order,
normalization, and the target-unread boundary.  This module consumes later
exact H1--H4 functions, a dedicated asymptotic chart/limit-basis extraction,
an authorized post-freeze target family, physical ``+i0`` branch lineage,
the missing anti-holomorphic soft family, and independent H5/H6 interfaces.

It never substitutes a regular reducer directly at a singular endpoint.
Every leading-power/log comparison is exact over a canonical limit basis.
The checked-in StageSpec is blocked, performs no formal writes, and lists each
missing capability.  Formal publication is create-once, manifest-last, and
requires a separate fresh replay followed by a strictly zero-write public
replay.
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

from . import phase3_h3_h4_four_point_splitting_target_readiness as readiness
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
    ROOT / "specs/phase3_adjacent_factorization_hard_gate_production_5pt.yaml"
)
DEFAULT_ARTIFACT_ROOT = (
    ROOT / "artifacts/phase3-adjacent-factorization-hard-gate-production"
)

STAGE_ID = "5pt-phase3-adjacent-factorization-hard-gate-production-v1"
BLOCKED_STATUS = "BLOCKED_ON_EXACT_FUNCTION_LIMIT_TARGET_BRANCH_AND_H5_H6_INTERFACES"
REGISTERED_STATUS = "PHASE3_ADJACENT_FACTORIZATION_HARD_GATE_REGISTERED"
PROOF_STATUS = "PHASE3_ADJACENT_FACTORIZATION_NO_STORE_VERIFIED"
READY_STATUS = "PHASE3_ADJACENT_FACTORIZATION_HARD_GATE_READY"

EXACT_FUNCTION_TYPE = "Phase3ExactHelicityFunction"
LIMIT_CHART_TYPE = "Phase3FactorizationLimitChartBasisFamily"
TARGET_FAMILY_TYPE = "Phase3BranchAwareFactorizationTargetFamily"
BRANCH_LINEAGE_TYPE = "Phase3FactorizationPhysicalPlusI0Lineage"
ANTI_SOFT_TYPE = "Phase3AntiHolomorphicSoftKinematicsFamily"
H5_INTERFACE_TYPE = "Phase3H5FactorizationFunctionalInterface"
H6_INTERFACE_TYPE = "Phase3H6FactorizationFullColorInterface"

CONTRACT_TYPE = "Phase3AdjacentFactorizationProductionContract"
ADJACENT_AUDIT_TYPE = "Phase3AdjacentFactorizationExactRequestAudit"
SOFT_AUDIT_TYPE = "Phase3SoftFactorizationExactRequestAudit"
THEOREM_TYPE = "Phase3AdjacentSoftFactorizationExactTheorem"
READY_TYPE = "Phase3AdjacentFactorizationHardGateReady"
CLEAN_TYPE = "Phase3AdjacentFactorizationHardGateCleanReplay"

FUNCTION_IDS = ("H1", "H2", "H3", "H4")
ADJACENT_COUNT = 20
SOFT_HOLOMORPHIC_COUNT = 12
SOFT_ANTI_HOLOMORPHIC_COUNT = 8
SOFT_COUNT = SOFT_HOLOMORPHIC_COUNT + SOFT_ANTI_HOLOMORPHIC_COUNT
REQUEST_COUNT = ADJACENT_COUNT + SOFT_COUNT
GIB = 1 << 30

FORBIDDEN_IMPORTS = (
    "autobcj_minireplay.phase3_h3_h4_four_point_splitting_postfreeze_target",
    "autobcj_minireplay.bdk_adjacent_mhv_target",
    "autobcj_minireplay.bdk_nonadjacent_mhv_target",
    "autobcj_minireplay.phase3_h1_h2_bdk_chart_target",
    "autobcj_minireplay.mhv_universal_pole_target",
)
FORBIDDEN_PROVENANCE_PATH_TOKENS = (
    "superseded",
    "known-answer",
    "known_answer",
    "benchmark",
    "legacy-target",
)

EXPECTED_SOURCE_PATHS = {
    "module_path": "src/autobcj_minireplay/phase3_adjacent_factorization_hard_gate_production.py",
    "script_path": "scripts/build_phase3_adjacent_factorization_hard_gate_production.py",
    "test_path": "tests/test_phase3_adjacent_factorization_hard_gate_production.py",
    "documentation_path": "docs/PHASE3_ADJACENT_FACTORIZATION_HARD_GATE_PRODUCTION.md",
    "artifact_dag_path": "src/autobcj_minireplay/artifact_dag.py",
    "readiness_module_path": "src/autobcj_minireplay/phase3_h3_h4_four_point_splitting_target_readiness.py",
    "readiness_spec_path": "specs/phase3_h3_h4_four_point_splitting_target_readiness_5pt.yaml",
    "kinematics_module_path": "src/autobcj_minireplay/factorization_kinematics.py",
    "kinematics_spec_path": "specs/factorization_kinematics_family_5pt.yaml",
    "kinematics_certificate_path": "artifacts/factorization-kinematics-family/certificates/KinematicsFamilyCertificate.json",
    "kinematics_bundle_path": "artifacts/factorization-kinematics-family/bundle.json",
}


class Phase3AdjacentFactorizationProductionError(RuntimeError):
    """A source, input, exact limit, resource, or formal invariant failed."""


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
            raise Phase3AdjacentFactorizationProductionError(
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
        raise Phase3AdjacentFactorizationProductionError(
            f"cannot read StageSpec {path}: {exc}"
        ) from exc
    if not isinstance(value, dict):
        raise Phase3AdjacentFactorizationProductionError("StageSpec must be a mapping")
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
        raise Phase3AdjacentFactorizationProductionError(f"invalid {label} hash")
    return value


def _exact_keys(value: Any, expected: Sequence[str], label: str) -> Mapping[str, Any]:
    if len(expected) != len(set(expected)):
        raise Phase3AdjacentFactorizationProductionError(f"{label} validator declares duplicate keys")
    if not isinstance(value, Mapping) or set(value) != set(expected):
        raise Phase3AdjacentFactorizationProductionError(f"{label} keys changed")
    return value


def _resolve_path(value: Any) -> Path:
    path = Path(str(value))
    return path if path.is_absolute() else ROOT / path


def _reject_forbidden_provenance_path(path: Path, label: str) -> None:
    lowered = path.as_posix().lower()
    if any(token in lowered for token in FORBIDDEN_PROVENANCE_PATH_TOKENS):
        raise Phase3AdjacentFactorizationProductionError(
            f"forbidden {label} provenance path: {path}"
        )


def _audit_imports(path: Path) -> None:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, SyntaxError) as exc:
        raise Phase3AdjacentFactorizationProductionError(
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
            raise Phase3AdjacentFactorizationProductionError(
                f"forbidden target import before prediction freeze: {forbidden}"
            )


def _request_inventories() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    adjacent = readiness.adjacent_obligation_audit()["records"]
    soft = readiness.soft_obligation_audit()["records"]
    if len(adjacent) != ADJACENT_COUNT or len(soft) != SOFT_COUNT:
        raise Phase3AdjacentFactorizationProductionError("readiness request count changed")
    return adjacent, soft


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
            "ordered_request_audit_sha256s": ["REGISTRATION_NORMALIZED"] * REQUEST_COUNT,
            "theorem_sha256": "REGISTRATION_NORMALIZED",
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
            "limit_chart_basis_ready": False,
            "branch_aware_target_family_ready": False,
            "physical_plus_i0_lineage_ready": False,
            "anti_holomorphic_soft_family_ready": False,
            "H5_independent_interface_ready": False,
            "H6_independent_interface_ready": False,
            "exact_adjacent_request_count_verified": 0,
            "exact_holomorphic_soft_request_count_verified": 0,
            "exact_anti_holomorphic_soft_request_count_verified": 0,
            "exact_leading_power_log_coefficients_equal": False,
            "authorized_postfreeze_target_read": False,
            "factorization_hard_gate_complete": False,
            "registered_formal_hard_gate": False,
            "persistent_artifact_count": 0,
        }
    )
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
            "readiness_module_path",
            "readiness_module_sha256",
            "readiness_spec_path",
            "readiness_spec_sha256",
            "kinematics_module_path",
            "kinematics_module_sha256",
            "kinematics_spec_path",
            "kinematics_spec_sha256",
            "kinematics_certificate_path",
            "kinematics_certificate_sha256",
            "kinematics_bundle_path",
            "kinematics_bundle_sha256",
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
            raise Phase3AdjacentFactorizationProductionError(
                f"source pin is not canonical: {path_key}"
            )
        path = (ROOT / candidate).resolve(strict=True)
        try:
            path.relative_to(ROOT.resolve())
        except ValueError as exc:
            raise Phase3AdjacentFactorizationProductionError(
                f"source pin escaped repository: {path_key}"
            ) from exc
        expected = pins[hash_key]
        if expected != "DRAFT" and _sha256_file(path) != _require_hash(expected, hash_key):
            raise Phase3AdjacentFactorizationProductionError(
                f"source pin changed: {path_key}"
            )
        if path_key in {
            "module_path", "script_path", "test_path", "artifact_dag_path",
            "readiness_module_path", "kinematics_module_path",
        }:
            if path.suffix != ".py" or "__pycache__" in path.parts:
                raise Phase3AdjacentFactorizationProductionError(
                    f"code pin must be canonical .py source: {path_key}"
                )
            _audit_imports(path)


def _input_row(value: Any, expected_type: str, label: str) -> Mapping[str, Any]:
    row = _exact_keys(
        value, ("ready", "artifact_path", "artifact_sha256", "artifact_type"), label
    )
    if row["artifact_type"] != expected_type or not isinstance(row["ready"], bool):
        raise Phase3AdjacentFactorizationProductionError(f"{label} type/readiness changed")
    if row["ready"]:
        _require_hash(row["artifact_sha256"], label)
        _reject_forbidden_provenance_path(_resolve_path(row["artifact_path"]), label)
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
            "readiness_contract",
            "future_input_registry",
            "request_contract",
            "limit_branch_contract",
            "execution",
            "formal_artifact_contract",
            "formal_promotion_registry",
            "claim_boundary",
        ),
        "top-level factorization production StageSpec",
    )
    status = spec.get("status")
    if (
        spec.get("schema_version") != 1
        or spec.get("stage_id") != STAGE_ID
        or status not in {BLOCKED_STATUS, REGISTERED_STATUS}
        or spec.get("scope")
        != "exact_function_level_adjacent_and_soft_factorization_with_physical_plus_i0"
    ):
        raise Phase3AdjacentFactorizationProductionError("production identity changed")
    _validate_source_pins(spec["source_pins"])

    frozen = _exact_keys(
        spec["readiness_contract"],
        (
            "stage_spec_raw_sha256",
            "no_store_success_root_sha256",
            "primary_source_root_sha256",
            "registered_upstream_root_sha256",
            "projective_parent_root_sha256",
            "adjacent_obligation_root_sha256",
            "soft_obligation_root_sha256",
            "normalization_scheme_root_sha256",
            "branch_readiness_root_sha256",
            "kinematics_certificate_content_sha256",
            "kinematics_bundle_content_sha256",
            "required_blockers",
        ),
        "readiness contract",
    )
    for key, value in frozen.items():
        if key.endswith("_sha256"):
            _require_hash(value, f"readiness {key}")
    if frozen["required_blockers"] != [
        "PRIMARY_TARGET_TRANSCRIPTION_NOT_IMPLEMENTED",
        "SCIENTIFIC_POSTFREEZE_TARGET_ADAPTER_ABSENT",
        "FUNCTIONAL_LIMIT_FAMILY_NOT_BOUND_TO_H3_H4_CHART",
        "LIMIT_LOG_BRANCH_PATH_CERTIFICATE_ABSENT",
        "NEGATIVE_HELICITY_ANTI_HOLOMORPHIC_SOFT_FAMILY_ABSENT",
        "FULL_FUNCTIONAL_H3_H4_CANDIDATE_ABSENT",
    ]:
        raise Phase3AdjacentFactorizationProductionError("readiness blockers changed")

    registry = _exact_keys(
        spec["future_input_registry"],
        (
            "exact_function_roots",
            "limit_chart_basis",
            "branch_aware_target_family",
            "physical_plus_i0_lineage",
            "anti_holomorphic_soft_family",
            "H5_independent_functional_interface",
            "H6_independent_full_color_interface",
        ),
        "future input registry",
    )
    functions = registry["exact_function_roots"]
    if not isinstance(functions, list) or len(functions) != len(FUNCTION_IDS):
        raise Phase3AdjacentFactorizationProductionError("exact function root count changed")
    for ordinal, value in enumerate(functions):
        row = _exact_keys(
            value,
            ("function_ordinal", "function_id", "ready", "artifact_path", "artifact_sha256", "artifact_type"),
            f"exact function {ordinal}",
        )
        if (
            row["function_ordinal"] != ordinal
            or row["function_id"] != FUNCTION_IDS[ordinal]
            or row["artifact_type"] != EXACT_FUNCTION_TYPE
            or not isinstance(row["ready"], bool)
        ):
            raise Phase3AdjacentFactorizationProductionError("exact function order changed")
        if row["ready"]:
            _require_hash(row["artifact_sha256"], "exact function")
            _reject_forbidden_provenance_path(_resolve_path(row["artifact_path"]), "function")
    _input_row(registry["limit_chart_basis"], LIMIT_CHART_TYPE, "limit chart")
    _input_row(registry["branch_aware_target_family"], TARGET_FAMILY_TYPE, "target family")
    _input_row(registry["physical_plus_i0_lineage"], BRANCH_LINEAGE_TYPE, "branch lineage")
    _input_row(registry["anti_holomorphic_soft_family"], ANTI_SOFT_TYPE, "anti-soft family")
    _input_row(
        registry["H5_independent_functional_interface"], H5_INTERFACE_TYPE, "H5 interface"
    )
    _input_row(
        registry["H6_independent_full_color_interface"], H6_INTERFACE_TYPE, "H6 interface"
    )

    adjacent, soft = _request_inventories()
    request = _exact_keys(
        spec["request_contract"],
        (
            "adjacent_request_count",
            "adjacent_nonzero_MHV_count",
            "adjacent_forced_zero_count",
            "ordered_adjacent_request_ids",
            "soft_request_count",
            "holomorphic_soft_request_count",
            "anti_holomorphic_soft_request_count",
            "ordered_soft_request_ids",
            "ordered_holomorphic_soft_request_ids",
            "ordered_anti_holomorphic_soft_request_ids",
            "epsilon_orders",
            "scheme_profiles",
            "adjacent_leading_power",
            "soft_leading_power",
            "exact_leading_log_polynomial_required",
        ),
        "request contract",
    )
    holo_ids = [row["obligation_id"] for row in soft if row["helicity"] == 1]
    anti_ids = [row["obligation_id"] for row in soft if row["helicity"] == -1]
    if (
        request["adjacent_request_count"] != ADJACENT_COUNT
        or request["adjacent_nonzero_MHV_count"] != 18
        or request["adjacent_forced_zero_count"] != 2
        or request["ordered_adjacent_request_ids"]
        != [row["obligation_id"] for row in adjacent]
        or request["soft_request_count"] != SOFT_COUNT
        or request["holomorphic_soft_request_count"] != SOFT_HOLOMORPHIC_COUNT
        or request["anti_holomorphic_soft_request_count"] != SOFT_ANTI_HOLOMORPHIC_COUNT
        or request["ordered_soft_request_ids"] != [row["obligation_id"] for row in soft]
        or request["ordered_holomorphic_soft_request_ids"] != holo_ids
        or request["ordered_anti_holomorphic_soft_request_ids"] != anti_ids
        or request["epsilon_orders"] != [-2, -1, 0]
        or request["scheme_profiles"] != ["FDH", "HV"]
        or request["adjacent_leading_power"] != -1
        or request["soft_leading_power"] != -2
        or request["exact_leading_log_polynomial_required"] is not True
    ):
        raise Phase3AdjacentFactorizationProductionError("request inventory changed")

    limit = _exact_keys(
        spec["limit_branch_contract"],
        (
            "limit_coordinate",
            "tau_direction",
            "epsilon_then_limit_operation_order",
            "log_coordinate",
            "feynman_prescription",
            "invariant_log_rule",
            "dedicated_chart_limit_basis_required",
            "ordinary_reducer_direct_singular_substitution_forbidden",
            "finite_field_log_comparison_forbidden",
            "prediction_freeze_before_target_access_required",
            "target_read_count_before_freeze",
            "authorized_primary_source_pdf_sha256s",
            "benchmark_target_forbidden",
            "known_answer_provenance_forbidden",
            "superseded_provenance_forbidden",
        ),
        "limit/branch contract",
    )
    expected_pdfs = [row["pdf_sha256"] for row in readiness.load_spec()[0]["primary_sources"]]
    if (
        limit["limit_coordinate"] != "tau_to_zero_plus"
        or limit["tau_direction"] != "positive_real"
        or limit["epsilon_then_limit_operation_order"] != "expand_epsilon_first_then_tau_to_zero_plus"
        or limit["log_coordinate"] != "principal_Log_tau"
        or limit["feynman_prescription"] != "+i0"
        or limit["invariant_log_rule"]
        != "Log((-s_ab(tau)-i0)/mu_R^2)=Log(tau)+Log((-s_ab(1)-i0)/mu_R^2)"
        or limit["target_read_count_before_freeze"] != 0
        or limit["authorized_primary_source_pdf_sha256s"] != expected_pdfs
        or any(
            limit[key] is not True
            for key in (
                "dedicated_chart_limit_basis_required",
                "ordinary_reducer_direct_singular_substitution_forbidden",
                "finite_field_log_comparison_forbidden",
                "prediction_freeze_before_target_access_required",
                "benchmark_target_forbidden",
                "known_answer_provenance_forbidden",
                "superseded_provenance_forbidden",
            )
        )
    ):
        raise Phase3AdjacentFactorizationProductionError("limit/branch contract changed")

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
        or not 1 <= execution["worker_count"] <= REQUEST_COUNT
        or execution["parallel_partition"] != "one_immutable_limit_target_branch_triple_per_request"
        or execution["read_only_upstream_cache"] is not True
        or execution["minimum_mem_available_gib"] != 96
        or execution["maximum_swap_used_bytes"] != 1_048_576
        or not isinstance(execution["conflicting_command_tokens"], list)
        or not execution["conflicting_command_tokens"]
        or execution["execution_tuning_has_no_effect_on_scientific_payload"] is not True
    ):
        raise Phase3AdjacentFactorizationProductionError("execution contract changed")

    formal = _exact_keys(
        spec["formal_artifact_contract"],
        (
            "artifact_root",
            "ordered_artifact_types",
            "adjacent_audit_object_count",
            "soft_audit_object_count",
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
        != "artifacts/phase3-adjacent-factorization-hard-gate-production"
        or formal["ordered_artifact_types"]
        != [
            CONTRACT_TYPE,
            ADJACENT_AUDIT_TYPE,
            SOFT_AUDIT_TYPE,
            THEOREM_TYPE,
            READY_TYPE,
            BUNDLE_MANIFEST_TYPE,
            CLEAN_TYPE,
        ]
        or formal["adjacent_audit_object_count"] != ADJACENT_COUNT
        or formal["soft_audit_object_count"] != SOFT_COUNT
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
        raise Phase3AdjacentFactorizationProductionError("formal contract changed")

    formal_registry = _exact_keys(
        spec["formal_promotion_registry"],
        (
            "promotion_authorized",
            "formal_replay_authorized",
            "contract_sha256",
            "ordered_request_audit_sha256s",
            "theorem_sha256",
            "ready_sha256",
            "manifest_sha256",
            "clean_replay_sha256",
        ),
        "formal promotion registry",
    )
    if (
        not isinstance(formal_registry["promotion_authorized"], bool)
        or not isinstance(formal_registry["formal_replay_authorized"], bool)
        or not isinstance(formal_registry["ordered_request_audit_sha256s"], list)
        or len(formal_registry["ordered_request_audit_sha256s"]) != REQUEST_COUNT
    ):
        raise Phase3AdjacentFactorizationProductionError("formal registry changed")

    claim = _exact_keys(
        spec["claim_boundary"],
        (
            "status",
            "frozen_readiness_contract_verified",
            "exact_kinematics_family_ready",
            "exact_function_root_count_ready",
            "limit_chart_basis_ready",
            "branch_aware_target_family_ready",
            "physical_plus_i0_lineage_ready",
            "anti_holomorphic_soft_family_ready",
            "H5_independent_interface_ready",
            "H6_independent_interface_ready",
            "exact_adjacent_request_count_verified",
            "exact_holomorphic_soft_request_count_verified",
            "exact_anti_holomorphic_soft_request_count_verified",
            "exact_leading_power_log_coefficients_equal",
            "ordinary_reducer_direct_singular_substitution_used",
            "finite_field_log_comparison_used",
            "authorized_postfreeze_target_read",
            "benchmark_target_read",
            "known_answer_provenance_consumed",
            "superseded_provenance_consumed",
            "factorization_hard_gate_complete",
            "registered_formal_hard_gate",
            "scientific_full_numerator_certificate",
            "persistent_artifact_count",
        ),
        "claim boundary",
    )
    function_ready_count = sum(bool(row["ready"]) for row in functions)
    if (
        claim["status"] != status
        or claim["frozen_readiness_contract_verified"] is not True
        or claim["exact_kinematics_family_ready"] is not True
        or claim["exact_function_root_count_ready"] != function_ready_count
        or any(
            claim[key] is not False
            for key in (
                "ordinary_reducer_direct_singular_substitution_used",
                "finite_field_log_comparison_used",
                "benchmark_target_read",
                "known_answer_provenance_consumed",
                "superseded_provenance_consumed",
                "scientific_full_numerator_certificate",
            )
        )
    ):
        raise Phase3AdjacentFactorizationProductionError("claim boundary changed")
    all_ready = function_ready_count == 4 and all(
        registry[key]["ready"]
        for key in (
            "limit_chart_basis",
            "branch_aware_target_family",
            "physical_plus_i0_lineage",
            "anti_holomorphic_soft_family",
            "H5_independent_functional_interface",
            "H6_independent_full_color_interface",
        )
    )
    completed = (
        "limit_chart_basis_ready",
        "branch_aware_target_family_ready",
        "physical_plus_i0_lineage_ready",
        "anti_holomorphic_soft_family_ready",
        "H5_independent_interface_ready",
        "H6_independent_interface_ready",
        "exact_leading_power_log_coefficients_equal",
        "authorized_postfreeze_target_read",
        "factorization_hard_gate_complete",
        "registered_formal_hard_gate",
    )
    if status == REGISTERED_STATUS:
        if (
            not all_ready
            or not all(claim[key] is True for key in completed)
            or claim["exact_adjacent_request_count_verified"] != ADJACENT_COUNT
            or claim["exact_holomorphic_soft_request_count_verified"]
            != SOFT_HOLOMORPHIC_COUNT
            or claim["exact_anti_holomorphic_soft_request_count_verified"]
            != SOFT_ANTI_HOLOMORPHIC_COUNT
            or formal_registry["promotion_authorized"] is not True
            or formal_registry["formal_replay_authorized"] is not True
            or claim["persistent_artifact_count"] != 45
        ):
            raise Phase3AdjacentFactorizationProductionError("registered claims incomplete")
        for key in ("contract_sha256", "theorem_sha256", "ready_sha256", "manifest_sha256"):
            _require_hash(formal_registry[key], f"registered {key}")
        for value in formal_registry["ordered_request_audit_sha256s"]:
            _require_hash(value, "registered request audit")
        if formal_registry["clean_replay_sha256"] != "DRAFT_PENDING_REPLAY":
            _require_hash(formal_registry["clean_replay_sha256"], "registered clean replay")
    else:
        if (
            all_ready
            or any(claim[key] is not False for key in completed)
            or claim["exact_adjacent_request_count_verified"] != 0
            or claim["exact_holomorphic_soft_request_count_verified"] != 0
            or claim["exact_anti_holomorphic_soft_request_count_verified"] != 0
            or formal_registry["promotion_authorized"]
            or formal_registry["formal_replay_authorized"]
            or formal_registry["contract_sha256"] != "DRAFT_PENDING_BUILD"
            or formal_registry["ordered_request_audit_sha256s"]
            != ["DRAFT_PENDING_BUILD"] * REQUEST_COUNT
            or formal_registry["theorem_sha256"] != "DRAFT_PENDING_BUILD"
            or formal_registry["ready_sha256"] != "DRAFT_PENDING_BUILD"
            or formal_registry["manifest_sha256"] != "DRAFT_PENDING_BUILD"
            or formal_registry["clean_replay_sha256"] != "DRAFT_PENDING_REPLAY"
            or claim["persistent_artifact_count"] != 0
        ):
            raise Phase3AdjacentFactorizationProductionError("blocked claims overreach")


def load_spec(
    spec_path: Path = DEFAULT_SPEC_PATH,
) -> tuple[dict[str, Any], str, str]:
    spec = _load_yaml_unique(spec_path)
    _validate_spec(spec)
    raw_hash = _sha256_file(spec_path)
    science_hash = canonical_json_hash(_scientific_spec_view(spec))
    return spec, raw_hash, science_hash


def _source_audit(spec: Mapping[str, Any], *, registered: bool) -> list[dict[str, str]]:
    rows = []
    for path_key in sorted(key for key in spec["source_pins"] if key.endswith("_path")):
        hash_key = path_key.removesuffix("_path") + "_sha256"
        path = _resolve_path(spec["source_pins"][path_key]).resolve(strict=True)
        actual = _sha256_file(path)
        expected = spec["source_pins"][hash_key]
        if registered and expected == "DRAFT":
            raise Phase3AdjacentFactorizationProductionError(
                f"unfrozen registered source: {path_key}"
            )
        if expected != "DRAFT" and actual != expected:
            raise Phase3AdjacentFactorizationProductionError(f"source pin changed: {path_key}")
        if path.suffix == ".py":
            _audit_imports(path)
        rows.append({"path": str(path), "file_sha256": actual})
    return rows


def _audit_readiness(spec: Mapping[str, Any]) -> dict[str, Any]:
    result = readiness.run_no_store_readiness(
        _resolve_path(spec["source_pins"]["readiness_spec_path"])
    )
    frozen = spec["readiness_contract"]
    comparisons = {
        "raw_spec_sha256": "stage_spec_raw_sha256",
        "no_store_success_root_sha256": "no_store_success_root_sha256",
        "primary_source_root_sha256": "primary_source_root_sha256",
        "registered_upstream_root_sha256": "registered_upstream_root_sha256",
        "projective_parent_root_sha256": "projective_parent_root_sha256",
        "adjacent_obligation_root_sha256": "adjacent_obligation_root_sha256",
        "soft_obligation_root_sha256": "soft_obligation_root_sha256",
        "normalization_scheme_root_sha256": "normalization_scheme_root_sha256",
        "branch_readiness_root_sha256": "branch_readiness_root_sha256",
    }
    if any(result[live] != frozen[contract] for live, contract in comparisons.items()):
        raise Phase3AdjacentFactorizationProductionError("frozen readiness roots changed")
    if (
        result["blockers"] != frozen["required_blockers"]
        or result["upstream"]["kinematics_certificate_content_sha256"]
        != frozen["kinematics_certificate_content_sha256"]
        or result["upstream"]["kinematics_bundle_content_sha256"]
        != frozen["kinematics_bundle_content_sha256"]
        or result["external_target_read"] is not False
        or result["persistent_artifact_count"] != 0
        or result["scientific_factorization_theorem"] is not False
    ):
        raise Phase3AdjacentFactorizationProductionError("frozen readiness boundary changed")
    return result


def _blockers(spec: Mapping[str, Any]) -> list[str]:
    registry = spec["future_input_registry"]
    blockers = []
    for row in registry["exact_function_roots"]:
        if not row["ready"]:
            blockers.append(f"{row['function_id']}_EXACT_FUNCTION_ROOT_PENDING")
    names = (
        ("limit_chart_basis", "FACTORIZATION_LIMIT_CHART_BASIS_ROOT_PENDING"),
        ("branch_aware_target_family", "BRANCH_AWARE_POSTFREEZE_TARGET_FAMILY_ROOT_PENDING"),
        ("physical_plus_i0_lineage", "PHYSICAL_PLUS_I0_BRANCH_LINEAGE_ROOT_PENDING"),
        ("anti_holomorphic_soft_family", "ANTI_HOLOMORPHIC_SOFT_KINEMATICS_ROOT_PENDING"),
        ("H5_independent_functional_interface", "H5_INDEPENDENT_FUNCTIONAL_INTERFACE_ROOT_PENDING"),
        ("H6_independent_full_color_interface", "H6_INDEPENDENT_FULL_COLOR_INTERFACE_ROOT_PENDING"),
    )
    blockers.extend(label for key, label in names if not registry[key]["ready"])
    return blockers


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
        raise Phase3AdjacentFactorizationProductionError("cannot inspect Linux memory")
    conflicts = []
    own_pid = os.getpid()
    for proc in sorted(Path("/proc").glob("[0-9]*"), key=lambda item: int(item.name)):
        if int(proc.name) == own_pid:
            continue
        try:
            command = (proc / "cmdline").read_bytes().replace(b"\0", b" ").decode(
                errors="replace"
            )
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
    execution: Mapping[str, Any],
    probe: Callable[[Sequence[str]], ResourceState] | None,
) -> ResourceState:
    state = (probe or inspect_resource_state)(execution["conflicting_command_tokens"])
    minimum = execution["minimum_mem_available_gib"] * GIB
    if state.mem_available_bytes < minimum:
        raise Phase3AdjacentFactorizationProductionError(
            f"96GiB MemAvailable gate failed: {state.mem_available_bytes} < {minimum}"
        )
    if state.swap_used_bytes > execution["maximum_swap_used_bytes"]:
        raise Phase3AdjacentFactorizationProductionError("swap gate failed")
    if state.conflicting_processes:
        raise Phase3AdjacentFactorizationProductionError(
            "conflicting heavy process gate failed: " + "; ".join(state.conflicting_processes)
        )
    return state


def _read_input(row: Mapping[str, Any], expected_type: str, label: str) -> dict[str, Any]:
    raw_path = _resolve_path(row["artifact_path"])
    if raw_path.is_symlink():
        raise Phase3AdjacentFactorizationProductionError(f"{label} path is a symlink")
    path = raw_path.resolve(strict=True)
    _reject_forbidden_provenance_path(path, label)
    artifact = read_artifact(path, expected_content_hash=row["artifact_sha256"])
    if artifact["artifact_type"] != expected_type:
        raise Phase3AdjacentFactorizationProductionError(f"{label} artifact type changed")
    if path.read_bytes() != canonical_json_bytes(artifact) + b"\n":
        raise Phase3AdjacentFactorizationProductionError(f"{label} artifact bytes noncanonical")
    return artifact


def _validate_exact_functions(registry: Mapping[str, Any]) -> list[dict[str, Any]]:
    output = []
    for ordinal, row in enumerate(registry["exact_function_roots"]):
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
            f"{row['function_id']} function payload",
        )
        function_id = FUNCTION_IDS[ordinal]
        if (
            payload["schema_version"] != 1
            or payload["status"] != "PHASE3_EXACT_HELICITY_FUNCTION_REGISTERED"
            or payload["function_ordinal"] != ordinal
            or payload["function_id"] != function_id
            or _require_hash(payload["canonical_function_basis_sha256"], "function basis")
            != payload["canonical_function_basis_sha256"]
            or _require_hash(payload["canonical_exact_function_terms_sha256"], "function terms")
            != payload["canonical_exact_function_terms_sha256"]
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
            raise Phase3AdjacentFactorizationProductionError(
                f"{function_id} exact function contract failed"
            )
        output.append(
            {
                "function_ordinal": ordinal,
                "function_id": function_id,
                "content_sha256": artifact["content_hash"],
                "canonical_function_basis_sha256": payload[
                    "canonical_function_basis_sha256"
                ],
                "canonical_exact_function_terms_sha256": payload[
                    "canonical_exact_function_terms_sha256"
                ],
            }
        )
    return output


def _validate_supporting_inputs(
    spec: Mapping[str, Any], functions: Sequence[Mapping[str, Any]]
) -> dict[str, Any]:
    registry = spec["future_input_registry"]
    function_roots = [row["content_sha256"] for row in functions]
    anti = _read_input(
        registry["anti_holomorphic_soft_family"], ANTI_SOFT_TYPE, "anti-soft family"
    )
    ap = _exact_keys(
        anti["payload"],
        (
            "schema_version",
            "status",
            "ordered_request_ids",
            "kinematics_certificate_content_sha256",
            "family_branch",
            "exact_massless_momentum_conserving_family",
            "tau_to_zero_plus",
            "physical_plus_i0_compatible",
            "ordinary_reducer_singular_endpoint_substitution",
            "external_target_read",
            "benchmark_target_read",
            "known_answer_consumed",
            "superseded_root_consumed",
        ),
        "anti-soft payload",
    )
    anti_ids = spec["request_contract"]["ordered_anti_holomorphic_soft_request_ids"]
    if (
        ap["schema_version"] != 1
        or ap["status"] != "PHASE3_ANTI_HOLOMORPHIC_SOFT_KINEMATICS_REGISTERED"
        or ap["ordered_request_ids"] != anti_ids
        or ap["kinematics_certificate_content_sha256"]
        != spec["readiness_contract"]["kinematics_certificate_content_sha256"]
        or ap["family_branch"] != "anti_holomorphic_tilde_lambda_soft"
        or any(
            ap[key] is not True
            for key in (
                "exact_massless_momentum_conserving_family",
                "tau_to_zero_plus",
                "physical_plus_i0_compatible",
            )
        )
        or any(
            ap[key] is not False
            for key in (
                "ordinary_reducer_singular_endpoint_substitution",
                "external_target_read",
                "benchmark_target_read",
                "known_answer_consumed",
                "superseded_root_consumed",
            )
        )
    ):
        raise Phase3AdjacentFactorizationProductionError("anti-soft contract failed")
    if spec["readiness_contract"]["kinematics_certificate_content_sha256"] not in set(
        anti["upstream_hashes"]
    ):
        raise Phase3AdjacentFactorizationProductionError("anti-soft kinematics lineage failed")

    chart = _read_input(registry["limit_chart_basis"], LIMIT_CHART_TYPE, "limit chart")
    cp = chart["payload"]
    required_chart = (
        "schema_version",
        "status",
        "readiness_no_store_sha256",
        "adjacent_obligation_root_sha256",
        "soft_obligation_root_sha256",
        "kinematics_certificate_content_sha256",
        "ordered_exact_function_roots",
        "anti_holomorphic_soft_family_sha256",
        "ordered_extractions",
        "request_count",
        "dedicated_chart_limit_basis_used",
        "asymptotic_expansion_before_endpoint",
        "ordinary_reducer_direct_singular_substitution",
        "exact_rational_limit_coordinates",
        "external_target_read",
        "benchmark_target_read",
        "known_answer_consumed",
        "superseded_root_consumed",
    )
    _exact_keys(cp, required_chart, "limit chart payload")
    if (
        cp["schema_version"] != 1
        or cp["status"] != "PHASE3_FACTORIZATION_LIMIT_CHART_BASIS_REGISTERED"
        or cp["readiness_no_store_sha256"]
        != spec["readiness_contract"]["no_store_success_root_sha256"]
        or cp["adjacent_obligation_root_sha256"]
        != spec["readiness_contract"]["adjacent_obligation_root_sha256"]
        or cp["soft_obligation_root_sha256"]
        != spec["readiness_contract"]["soft_obligation_root_sha256"]
        or cp["kinematics_certificate_content_sha256"]
        != spec["readiness_contract"]["kinematics_certificate_content_sha256"]
        or cp["ordered_exact_function_roots"] != function_roots
        or cp["anti_holomorphic_soft_family_sha256"] != anti["content_hash"]
        or cp["request_count"] != REQUEST_COUNT
        or not isinstance(cp["ordered_extractions"], list)
        or len(cp["ordered_extractions"]) != REQUEST_COUNT
        or any(
            cp[key] is not True
            for key in (
                "dedicated_chart_limit_basis_used",
                "asymptotic_expansion_before_endpoint",
                "exact_rational_limit_coordinates",
            )
        )
        or any(
            cp[key] is not False
            for key in (
                "ordinary_reducer_direct_singular_substitution",
                "external_target_read",
                "benchmark_target_read",
                "known_answer_consumed",
                "superseded_root_consumed",
            )
        )
    ):
        raise Phase3AdjacentFactorizationProductionError("limit chart contract failed")
    required_chart_upstreams = {anti["content_hash"], *function_roots}
    if not required_chart_upstreams.issubset(set(chart["upstream_hashes"])):
        raise Phase3AdjacentFactorizationProductionError("limit chart lineage failed")

    target = _read_input(
        registry["branch_aware_target_family"], TARGET_FAMILY_TYPE, "target family"
    )
    tp = _exact_keys(
        target["payload"],
        (
            "schema_version",
            "status",
            "prediction_freeze_sha256",
            "prediction_frozen_before_target_access",
            "target_read_count_before_prediction_freeze",
            "authorized_primary_source_pdf_sha256s",
            "ordered_targets",
            "request_count",
            "physical_plus_i0_branch_aware",
            "branch_lineage_deferred_to_physical_lineage_stage",
            "target_values_embedded_in_readiness",
            "authorized_postfreeze_target_read",
            "benchmark_target_read",
            "known_answer_provenance_consumed",
            "superseded_root_consumed",
        ),
        "target family payload",
    )
    if (
        tp["schema_version"] != 1
        or tp["status"] != "PHASE3_BRANCH_AWARE_FACTORIZATION_TARGET_FAMILY_REGISTERED"
        or _require_hash(tp["prediction_freeze_sha256"], "prediction freeze")
        != tp["prediction_freeze_sha256"]
        or tp["prediction_frozen_before_target_access"] is not True
        or tp["target_read_count_before_prediction_freeze"] != 0
        or tp["authorized_primary_source_pdf_sha256s"]
        != spec["limit_branch_contract"]["authorized_primary_source_pdf_sha256s"]
        or not isinstance(tp["ordered_targets"], list)
        or len(tp["ordered_targets"]) != REQUEST_COUNT
        or tp["request_count"] != REQUEST_COUNT
        or tp["physical_plus_i0_branch_aware"] is not False
        or tp["branch_lineage_deferred_to_physical_lineage_stage"] is not True
        or tp["target_values_embedded_in_readiness"] is not False
        or tp["authorized_postfreeze_target_read"] is not True
        or tp["benchmark_target_read"] is not False
        or tp["known_answer_provenance_consumed"] is not False
        or tp["superseded_root_consumed"] is not False
    ):
        raise Phase3AdjacentFactorizationProductionError("target provenance failed")
    if tp["prediction_freeze_sha256"] not in set(target["upstream_hashes"]):
        raise Phase3AdjacentFactorizationProductionError("target freeze lineage failed")

    branch = _read_input(
        registry["physical_plus_i0_lineage"], BRANCH_LINEAGE_TYPE, "branch lineage"
    )
    bp = _exact_keys(
        branch["payload"],
        (
            "schema_version",
            "status",
            "limit_chart_basis_sha256",
            "physical_branch_witness_family_sha256",
            "target_family_sha256",
            "target_ready_sha256",
            "prediction_freeze_sha256",
            "ordered_branch_records",
            "request_count",
            "feynman_prescription",
            "tau_direction",
            "log_coordinate",
            "epsilon_then_limit_operation_order",
            "physical_region_lineage_complete",
            "all_sheet_transports_complete",
            "structured_upstream_closure_verified",
            "target_registered_before_lineage",
            "branch_crossing_count",
            "finite_field_log_comparison_used",
            "benchmark_target_read",
            "known_answer_provenance_consumed",
            "superseded_root_consumed",
        ),
        "branch lineage payload",
    )
    if (
        bp["schema_version"] != 1
        or bp["status"] != "PHASE3_FACTORIZATION_PHYSICAL_PLUS_I0_LINEAGE_REGISTERED"
        or bp["limit_chart_basis_sha256"] != chart["content_hash"]
        or _require_hash(bp["physical_branch_witness_family_sha256"], "branch witness")
        != bp["physical_branch_witness_family_sha256"]
        or bp["target_family_sha256"] != target["content_hash"]
        or _require_hash(bp["target_ready_sha256"], "target ready")
        != bp["target_ready_sha256"]
        or bp["prediction_freeze_sha256"] != tp["prediction_freeze_sha256"]
        or not isinstance(bp["ordered_branch_records"], list)
        or len(bp["ordered_branch_records"]) != REQUEST_COUNT
        or bp["request_count"] != REQUEST_COUNT
        or bp["feynman_prescription"] != "+i0"
        or bp["tau_direction"] != "positive_real"
        or bp["log_coordinate"] != "principal_Log_tau"
        or bp["epsilon_then_limit_operation_order"]
        != "expand_epsilon_first_then_tau_to_zero_plus"
        or bp["physical_region_lineage_complete"] is not True
        or bp["all_sheet_transports_complete"] is not True
        or bp["structured_upstream_closure_verified"] is not True
        or bp["target_registered_before_lineage"] is not True
        or bp["branch_crossing_count"] != 0
        or any(
            bp[key] is not False
            for key in (
                "finite_field_log_comparison_used",
                "benchmark_target_read",
                "known_answer_provenance_consumed",
                "superseded_root_consumed",
            )
        )
    ):
        raise Phase3AdjacentFactorizationProductionError("physical +i0 lineage failed")
    if not {
        chart["content_hash"],
        target["content_hash"],
        bp["physical_branch_witness_family_sha256"],
        bp["target_ready_sha256"],
    }.issubset(
        set(branch["upstream_hashes"])
    ):
        raise Phase3AdjacentFactorizationProductionError("physical +i0 DAG lineage failed")

    h5 = _read_input(
        registry["H5_independent_functional_interface"], H5_INTERFACE_TYPE, "H5 interface"
    )
    h5p = _exact_keys(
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
    if (
        h5p["schema_version"] != 1
        or h5p["status"] != "PHASE3_H5_FACTORIZATION_FUNCTIONAL_INTERFACE_REGISTERED"
        or h5p["ordered_exact_function_roots"] != function_roots
        or any(
            h5p[key] is not True
            for key in (
                "cyclic_reflection_parity_function_routes_complete",
                "interface_frozen_before_factorization_target_access",
                "factorization_target_not_used_to_construct_interface",
            )
        )
        or any(
            h5p[key] is not False
            for key in (
                "external_target_read",
                "benchmark_target_read",
                "known_answer_consumed",
                "superseded_root_consumed",
            )
        )
    ):
        raise Phase3AdjacentFactorizationProductionError("H5 interface failed")
    if not set(function_roots).issubset(set(h5["upstream_hashes"])):
        raise Phase3AdjacentFactorizationProductionError("H5 interface lineage failed")

    h6 = _read_input(
        registry["H6_independent_full_color_interface"], H6_INTERFACE_TYPE, "H6 interface"
    )
    h6p = _exact_keys(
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
    if (
        h6p["schema_version"] != 1
        or h6p["status"] != "PHASE3_H6_FACTORIZATION_FULL_COLOR_INTERFACE_REGISTERED"
        or h6p["ordered_exact_function_roots"] != function_roots
        or h6p["H5_interface_sha256"] != h5["content_hash"]
        or any(
            h6p[key] is not True
            for key in (
                "leading_and_subleading_trace_functions_complete",
                "full_color_function_assembly_complete",
                "interface_frozen_before_factorization_target_access",
                "factorization_target_not_used_to_construct_interface",
            )
        )
        or any(
            h6p[key] is not False
            for key in (
                "external_target_read",
                "benchmark_target_read",
                "known_answer_consumed",
                "superseded_root_consumed",
            )
        )
    ):
        raise Phase3AdjacentFactorizationProductionError("H6 interface failed")
    if not {h5["content_hash"], *function_roots}.issubset(set(h6["upstream_hashes"])):
        raise Phase3AdjacentFactorizationProductionError("H6 interface lineage failed")
    return {
        "anti": anti,
        "chart": chart,
        "target": target,
        "branch": branch,
        "H5": h5,
        "H6": h6,
    }


def _canonical_limit_terms(value: Any, label: str) -> tuple[tuple[Any, ...], ...]:
    if not isinstance(value, list):
        raise Phase3AdjacentFactorizationProductionError(f"{label} terms must be a list")
    output = []
    previous: tuple[Any, ...] | None = None
    epsilon_index = {-2: 0, -1: 1, 0: 2}
    for ordinal, item in enumerate(value):
        row = _exact_keys(
            item,
            (
                "epsilon_order",
                "log_power",
                "limit_basis_atom_sha256",
                "coefficient_numerator",
                "coefficient_denominator",
            ),
            f"{label} term {ordinal}",
        )
        epsilon = row["epsilon_order"]
        log_power = row["log_power"]
        atom = _require_hash(row["limit_basis_atom_sha256"], "limit basis atom")
        numerator = row["coefficient_numerator"]
        denominator = row["coefficient_denominator"]
        if (
            epsilon not in epsilon_index
            or not isinstance(log_power, int)
            or isinstance(log_power, bool)
            or not 0 <= log_power <= 8
            or not isinstance(numerator, int)
            or isinstance(numerator, bool)
            or not isinstance(denominator, int)
            or isinstance(denominator, bool)
            or numerator == 0
            or denominator <= 0
        ):
            raise Phase3AdjacentFactorizationProductionError(f"{label} term is invalid")
        fraction = Fraction(numerator, denominator)
        if fraction.numerator != numerator or fraction.denominator != denominator:
            raise Phase3AdjacentFactorizationProductionError(
                f"{label} rational is not canonical"
            )
        key = (epsilon_index[epsilon], log_power, atom)
        if previous is not None and key <= previous:
            raise Phase3AdjacentFactorizationProductionError(f"{label} term order changed")
        output.append((epsilon, log_power, atom, numerator, denominator))
        previous = key
    return tuple(output)


def _limit_term_records(terms: Sequence[tuple[Any, ...]]) -> list[dict[str, Any]]:
    return [
        {
            "epsilon_order": epsilon,
            "log_power": log_power,
            "limit_basis_atom_sha256": atom,
            "coefficient_numerator": numerator,
            "coefficient_denominator": denominator,
        }
        for epsilon, log_power, atom, numerator, denominator in terms
    ]


def _validate_request_worker(job: Mapping[str, Any]) -> dict[str, Any]:
    ordinal = int(job["request_ordinal"])
    expected = job["expected"]
    extraction = _exact_keys(
        job["extraction"],
        (
            "request_ordinal",
            "request_id",
            "request_kind",
            "profile_id",
            "source_function_id",
            "source_function_sha256",
            "branch_family",
            "leading_power",
            "epsilon_orders",
            "candidate_leading_log_coefficients",
            "candidate_leading_log_coefficients_sha256",
            "limit_chart_sha256",
            "asymptotic_limit_basis_used",
            "ordinary_reducer_direct_singular_substitution",
        ),
        f"extraction {ordinal}",
    )
    target = _exact_keys(
        job["target"],
        (
            "request_ordinal",
            "request_id",
            "request_kind",
            "profile_id",
            "branch_family",
            "leading_power",
            "epsilon_orders",
            "expected_target_kind",
            "expected_leading_log_coefficients",
            "expected_leading_log_coefficients_sha256",
            "physical_plus_i0_branch_aware",
            "branch_lineage_deferred",
        ),
        f"target {ordinal}",
    )
    branch = _exact_keys(
        job["branch"],
        (
            "request_ordinal",
            "request_id",
            "branch_family",
            "sheet_id",
            "physical_region_root_sha256",
            "physical_branch_witness_record_sha256",
            "target_record_sha256",
            "feynman_prescription",
            "tau_direction",
            "principal_log_transport_complete",
            "branch_crossing_count",
        ),
        f"branch {ordinal}",
    )
    request_id = expected["request_id"]
    request_kind = expected["request_kind"]
    expected_branch = expected["branch_family"]
    expected_power = expected["leading_power"]
    expected_function = expected["source_function_id"]
    function_root = job["function_roots_by_id"][expected_function]
    if (
        extraction["request_ordinal"] != ordinal
        or target["request_ordinal"] != ordinal
        or branch["request_ordinal"] != ordinal
        or extraction["request_id"] != request_id
        or target["request_id"] != request_id
        or branch["request_id"] != request_id
        or extraction["request_kind"] != request_kind
        or target["request_kind"] != request_kind
        or extraction["profile_id"] != expected["profile_id"]
        or target["profile_id"] != expected["profile_id"]
        or extraction["source_function_id"] != expected_function
        or extraction["source_function_sha256"] != function_root
        or extraction["branch_family"] != expected_branch
        or target["branch_family"] != expected_branch
        or branch["branch_family"] != expected_branch
        or extraction["leading_power"] != expected_power
        or target["leading_power"] != expected_power
        or extraction["epsilon_orders"] != [-2, -1, 0]
        or target["epsilon_orders"] != [-2, -1, 0]
        or extraction["asymptotic_limit_basis_used"] is not True
        or extraction["ordinary_reducer_direct_singular_substitution"] is not False
        or target["physical_plus_i0_branch_aware"] is not False
        or target["branch_lineage_deferred"] is not True
        or _require_hash(extraction["limit_chart_sha256"], "limit chart")
        != extraction["limit_chart_sha256"]
        or _require_hash(branch["sheet_id"], "sheet") != branch["sheet_id"]
        or _require_hash(branch["physical_region_root_sha256"], "physical region")
        != branch["physical_region_root_sha256"]
        or _require_hash(branch["physical_branch_witness_record_sha256"], "branch witness record")
        != branch["physical_branch_witness_record_sha256"]
        or branch["target_record_sha256"] != canonical_json_hash(dict(target))
        or branch["feynman_prescription"] != "+i0"
        or branch["tau_direction"] != "positive_real"
        or branch["principal_log_transport_complete"] is not True
        or branch["branch_crossing_count"] != 0
    ):
        raise Phase3AdjacentFactorizationProductionError(
            f"request chart/branch metadata failed at {request_id}"
        )
    candidate = _canonical_limit_terms(
        extraction["candidate_leading_log_coefficients"], f"candidate {request_id}"
    )
    target_terms = _canonical_limit_terms(
        target["expected_leading_log_coefficients"], f"target {request_id}"
    )
    if (
        canonical_json_hash(_limit_term_records(candidate))
        != extraction["candidate_leading_log_coefficients_sha256"]
        or canonical_json_hash(_limit_term_records(target_terms))
        != target["expected_leading_log_coefficients_sha256"]
    ):
        raise Phase3AdjacentFactorizationProductionError(
            f"limit coefficient commitment failed at {request_id}"
        )
    forced_zero = expected.get("forced_zero", False)
    expected_kind = (
        "HELICITY_FORCED_ZERO_AT_TAU_MINUS_1"
        if forced_zero
        else ("NONZERO_MHV_PARENT_TARGET" if request_kind == "adjacent" else "NONZERO_SOFT_TARGET")
    )
    if target["expected_target_kind"] != expected_kind:
        raise Phase3AdjacentFactorizationProductionError(
            f"target kind changed at {request_id}"
        )
    if forced_zero:
        if candidate or target_terms:
            raise Phase3AdjacentFactorizationProductionError(
                f"forced-zero channel is nonzero at {request_id}"
            )
    elif not candidate or not target_terms:
        raise Phase3AdjacentFactorizationProductionError(
            f"nonzero factorization channel is vacuous at {request_id}"
        )
    if candidate != target_terms:
        raise Phase3AdjacentFactorizationProductionError(
            f"exact leading-power/log coefficient mismatch at {request_id}"
        )
    core = {
        "request_ordinal": ordinal,
        "request_id": request_id,
        "request_kind": request_kind,
        "profile_id": expected["profile_id"],
        "branch_family": expected_branch,
        "leading_power": expected_power,
        "forced_zero": forced_zero,
        "coefficient_record_count": len(candidate),
        "exact_leading_power_log_coefficients_equal": True,
        "ordinary_reducer_direct_singular_substitution_used": False,
        "physical_plus_i0_branch_verified": True,
    }
    return {**core, "request_audit_sha256": canonical_json_hash(core)}


_FORK_JOBS: tuple[Mapping[str, Any], ...] | None = None


def _request_from_fork_cache(index: int) -> dict[str, Any]:
    if _FORK_JOBS is None:
        raise Phase3AdjacentFactorizationProductionError("fork request cache unavailable")
    return _validate_request_worker(_FORK_JOBS[index])


def _expected_requests() -> list[dict[str, Any]]:
    adjacent, soft = _request_inventories()
    output = []
    for row in adjacent:
        output.append(
            {
                "request_id": row["obligation_id"],
                "request_kind": "adjacent",
                "profile_id": row["profile_id"],
                "source_function_id": row["profile_id"].split("_", 1)[0],
                "branch_family": "angle_bracket_zero_with_square_bracket_fixed",
                "leading_power": -1,
                "forced_zero": row["expected_leading_target_kind"]
                == "HELICITY_FORCED_ZERO_AT_TAU_MINUS_1",
            }
        )
    for row in soft:
        output.append(
            {
                "request_id": row["obligation_id"],
                "request_kind": "soft",
                "profile_id": row["profile_id"],
                "source_function_id": row["profile_id"].split("_", 1)[0],
                "branch_family": (
                    "holomorphic_lambda_soft"
                    if row["helicity"] == 1
                    else "anti_holomorphic_tilde_lambda_soft"
                ),
                "leading_power": -2,
                "forced_zero": False,
            }
        )
    return output


def _run_request_jobs(
    supporting: Mapping[str, Any],
    functions: Sequence[Mapping[str, Any]],
    workers: int,
) -> list[dict[str, Any]]:
    chart = supporting["chart"]["payload"]["ordered_extractions"]
    target = supporting["target"]["payload"]["ordered_targets"]
    branch = supporting["branch"]["payload"]["ordered_branch_records"]
    roots = {row["function_id"]: row["content_sha256"] for row in functions}
    jobs = [
        {
            "request_ordinal": ordinal,
            "expected": expected,
            "extraction": chart[ordinal],
            "target": target[ordinal],
            "branch": branch[ordinal],
            "function_roots_by_id": roots,
        }
        for ordinal, expected in enumerate(_expected_requests())
    ]
    if workers == 1:
        results = [_validate_request_worker(job) for job in jobs]
    else:
        global _FORK_JOBS
        if _FORK_JOBS is not None:
            raise Phase3AdjacentFactorizationProductionError("fork request cache already active")
        _FORK_JOBS = tuple(jobs)
        try:
            context = multiprocessing.get_context("fork")
            with ProcessPoolExecutor(max_workers=workers, mp_context=context) as pool:
                results = list(pool.map(_request_from_fork_cache, range(len(jobs))))
        finally:
            _FORK_JOBS = None
    if [row["request_ordinal"] for row in results] != list(range(REQUEST_COUNT)):
        raise Phase3AdjacentFactorizationProductionError("parallel request order changed")
    return results


def _snapshot_paths(spec: Mapping[str, Any], spec_path: Path) -> tuple[Path, ...]:
    paths = {
        _resolve_path(value).resolve(strict=True)
        for key, value in spec["source_pins"].items()
        if key.endswith("_path")
    }
    paths.add(spec_path.resolve(strict=True))
    registry = spec["future_input_registry"]
    for row in registry["exact_function_roots"]:
        if row["ready"]:
            paths.add(_resolve_path(row["artifact_path"]).resolve(strict=True))
    for key in (
        "limit_chart_basis",
        "branch_aware_target_family",
        "physical_plus_i0_lineage",
        "anti_holomorphic_soft_family",
        "H5_independent_functional_interface",
        "H6_independent_full_color_interface",
    ):
        if registry[key]["ready"]:
            paths.add(_resolve_path(registry[key]["artifact_path"]).resolve(strict=True))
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


def run_phase3_adjacent_factorization_no_store(
    spec_path: Path = DEFAULT_SPEC_PATH,
    *,
    workers: int | None = None,
    resource_probe: Callable[[Sequence[str]], ResourceState] | None = None,
) -> dict[str, Any]:
    spec, raw_hash, science_hash = load_spec(spec_path)
    registered = spec["status"] == REGISTERED_STATUS
    before = _input_snapshot(spec, spec_path, science_hash)
    source_records = _source_audit(spec, registered=registered)
    loaded_before = sorted(set(sys.modules).intersection(FORBIDDEN_IMPORTS))
    if loaded_before:
        raise Phase3AdjacentFactorizationProductionError(
            f"forbidden target module loaded before prediction audit: {loaded_before}"
        )
    readiness_result = _audit_readiness(spec)
    blockers = _blockers(spec)
    complete = not blockers
    if registered != complete:
        raise Phase3AdjacentFactorizationProductionError(
            "StageSpec status disagrees with live factorization readiness"
        )
    resource = None
    functions = None
    supporting = None
    request_results = None
    theorem = None
    if complete:
        state = _enforce_resource_gate(spec["execution"], resource_probe)
        resource = {
            "minimum_mem_available_gib": 96,
            "maximum_swap_used_bytes": 1_048_576,
            "conflicting_process_count": len(state.conflicting_processes),
            "resource_gate_passed": True,
        }
        functions = _validate_exact_functions(spec["future_input_registry"])
        supporting = _validate_supporting_inputs(spec, functions)
        worker_count = workers if workers is not None else spec["execution"]["worker_count"]
        if not isinstance(worker_count, int) or not 1 <= worker_count <= REQUEST_COUNT:
            raise Phase3AdjacentFactorizationProductionError("worker count must be in [1, 40]")
        request_results = _run_request_jobs(supporting, functions, worker_count)
        adjacent_results = request_results[:ADJACENT_COUNT]
        soft_results = request_results[ADJACENT_COUNT:]
        theorem_core = {
            "exact_function_roots_sha256": canonical_json_hash(
                [row["content_sha256"] for row in functions]
            ),
            "limit_chart_basis_sha256": supporting["chart"]["content_hash"],
            "branch_aware_target_family_sha256": supporting["target"]["content_hash"],
            "physical_plus_i0_lineage_sha256": supporting["branch"]["content_hash"],
            "anti_holomorphic_soft_family_sha256": supporting["anti"]["content_hash"],
            "H5_independent_interface_sha256": supporting["H5"]["content_hash"],
            "H6_independent_interface_sha256": supporting["H6"]["content_hash"],
            "exact_adjacent_request_count": len(adjacent_results),
            "adjacent_nonzero_MHV_count": sum(not row["forced_zero"] for row in adjacent_results),
            "adjacent_forced_zero_count": sum(row["forced_zero"] for row in adjacent_results),
            "exact_holomorphic_soft_request_count": sum(
                row["branch_family"] == "holomorphic_lambda_soft" for row in soft_results
            ),
            "exact_anti_holomorphic_soft_request_count": sum(
                row["branch_family"] == "anti_holomorphic_tilde_lambda_soft"
                for row in soft_results
            ),
            "exact_coefficient_record_comparison_count": sum(
                row["coefficient_record_count"] for row in request_results
            ),
            "all_exact_leading_power_log_coefficients_equal": True,
            "ordinary_reducer_direct_singular_substitution_used": False,
            "finite_field_log_comparison_used": False,
            "authorized_postfreeze_target_read": True,
            "benchmark_target_read": False,
            "known_answer_provenance_consumed": False,
            "superseded_provenance_consumed": False,
        }
        if (
            theorem_core["exact_adjacent_request_count"] != 20
            or theorem_core["adjacent_nonzero_MHV_count"] != 18
            or theorem_core["adjacent_forced_zero_count"] != 2
            or theorem_core["exact_holomorphic_soft_request_count"] != 12
            or theorem_core["exact_anti_holomorphic_soft_request_count"] != 8
        ):
            raise Phase3AdjacentFactorizationProductionError("theorem coverage changed")
        theorem = {
            **theorem_core,
            "factorization_theorem_sha256": canonical_json_hash(theorem_core),
        }
    loaded_after = sorted(set(sys.modules).intersection(FORBIDDEN_IMPORTS))
    if loaded_after:
        raise Phase3AdjacentFactorizationProductionError(
            f"forbidden target module loaded during factorization production: {loaded_after}"
        )
    after = _input_snapshot(spec, spec_path, science_hash)
    if before != after:
        raise Phase3AdjacentFactorizationProductionError("production inputs changed")
    core = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": PROOF_STATUS if complete else BLOCKED_STATUS,
        "stage_spec_scientific_sha256": science_hash,
        "source_pin_records_sha256": canonical_json_hash(source_records),
        "input_snapshot_sha256": canonical_json_hash([list(row) for row in before]),
        "frozen_readiness_no_store_sha256": readiness_result[
            "no_store_success_root_sha256"
        ],
        "ordered_blockers": blockers,
        "blocker_count": len(blockers),
        "resource_gate": resource,
        "exact_function_evidence": functions,
        "parallel_request_results": request_results,
        "exact_factorization_theorem": theorem,
        "read_only_upstream_cache": True,
        "ordinary_reducer_direct_singular_substitution_used": False,
        "finite_field_log_comparison_used": False,
        "authorized_postfreeze_target_read": complete,
        "benchmark_target_read": False,
        "known_answer_provenance_consumed": False,
        "superseded_provenance_consumed": False,
        "factorization_hard_gate_complete": complete,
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
    spec: Mapping[str, Any], science_hash: str, run: Mapping[str, Any]
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if run.get("factorization_hard_gate_complete") is not True or run.get("blocker_count") != 0:
        raise Phase3AdjacentFactorizationProductionError("blocked run cannot build formal artifacts")
    contract = make_artifact(
        artifact_type=CONTRACT_TYPE,
        spec_hash=science_hash,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": READY_STATUS,
            "readiness_contract": spec["readiness_contract"],
            "request_contract": spec["request_contract"],
            "limit_branch_contract": spec["limit_branch_contract"],
            "target_modules_imported": False,
        },
    )
    request_artifacts = []
    for row in run["parallel_request_results"]:
        artifact_type = (
            ADJACENT_AUDIT_TYPE if row["request_kind"] == "adjacent" else SOFT_AUDIT_TYPE
        )
        request_artifacts.append(
            make_artifact(
                artifact_type=artifact_type,
                spec_hash=science_hash,
                payload={**row, "status": READY_STATUS},
                upstream_hashes=[contract["content_hash"]],
            )
        )
    theorem = make_artifact(
        artifact_type=THEOREM_TYPE,
        spec_hash=science_hash,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": READY_STATUS,
            "no_store_total_root_sha256": run["no_store_total_root_sha256"],
            "theorem": run["exact_factorization_theorem"],
        },
        upstream_hashes=[contract["content_hash"]]
        + [artifact["content_hash"] for artifact in request_artifacts],
    )
    ready = make_artifact(
        artifact_type=READY_TYPE,
        spec_hash=science_hash,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": READY_STATUS,
            "contract_sha256": contract["content_hash"],
            "ordered_request_audit_sha256s": [
                artifact["content_hash"] for artifact in request_artifacts
            ],
            "theorem_sha256": theorem["content_hash"],
            "exact_adjacent_request_count": 20,
            "exact_holomorphic_soft_request_count": 12,
            "exact_anti_holomorphic_soft_request_count": 8,
            "ordinary_reducer_direct_singular_substitution_used": False,
            "authorized_postfreeze_target_read": True,
            "factorization_hard_gate_complete": True,
            "scientific_full_numerator_certificate": False,
        },
        upstream_hashes=[theorem["content_hash"]],
    )
    objects = [contract, *request_artifacts, theorem, ready]
    mapping = {
        _artifact_path(Path("."), artifact).as_posix().removeprefix("./"): artifact
        for artifact in objects
    }
    manifest = make_bundle_manifest(
        mapping,
        spec_hash=science_hash,
        root_hashes=[ready["content_hash"]],
        metadata={"stage_id": STAGE_ID, "phase": "exact_adjacent_soft_factorization"},
    )
    verify_bundle_manifest(manifest, mapping)
    return objects, manifest


def _formal_roots(
    objects: Sequence[Mapping[str, Any]], manifest: Mapping[str, Any]
) -> dict[str, Any]:
    return {
        "contract_sha256": objects[0]["content_hash"],
        "ordered_request_audit_sha256s": [
            artifact["content_hash"] for artifact in objects[1 : 1 + REQUEST_COUNT]
        ],
        "theorem_sha256": objects[1 + REQUEST_COUNT]["content_hash"],
        "ready_sha256": objects[2 + REQUEST_COUNT]["content_hash"],
        "manifest_sha256": manifest["content_hash"],
    }


def _atomic_create_once(path: Path, encoded: bytes) -> bool:
    if path.is_symlink():
        raise Phase3AdjacentFactorizationProductionError(f"artifact path is symlink: {path}")
    if path.exists():
        if not path.is_file() or path.read_bytes() != encoded:
            raise Phase3AdjacentFactorizationProductionError(f"create-once conflict: {path}")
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
                raise Phase3AdjacentFactorizationProductionError(
                    f"create-once conflict: {path}"
                )
            return False
    finally:
        temporary.unlink(missing_ok=True)


def _formal_inventory(root: Path) -> tuple[str, ...]:
    if not root.exists():
        return ()
    if root.is_symlink() or not root.is_dir():
        raise Phase3AdjacentFactorizationProductionError("formal root is not a directory")
    allowed = {
        CONTRACT_TYPE,
        ADJACENT_AUDIT_TYPE,
        SOFT_AUDIT_TYPE,
        THEOREM_TYPE,
        READY_TYPE,
        BUNDLE_MANIFEST_TYPE,
        CLEAN_TYPE,
    }
    files = []
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise Phase3AdjacentFactorizationProductionError("formal tree contains symlink")
        relative = path.relative_to(root)
        if path.is_dir():
            if len(relative.parts) != 1 or path.name not in allowed:
                raise Phase3AdjacentFactorizationProductionError(
                    f"unexpected formal directory: {relative}"
                )
        elif path.is_file():
            files.append(relative.as_posix())
        else:
            raise Phase3AdjacentFactorizationProductionError("unexpected formal entry")
    return tuple(files)


def _tree_snapshot(root: Path) -> tuple[tuple[Any, ...], ...]:
    if not root.exists():
        return ()
    _formal_inventory(root)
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
        raise Phase3AdjacentFactorizationProductionError("formal inventory changed")
    for artifact in (*objects, manifest):
        stored = read_artifact(
            _artifact_path(root, artifact), expected_content_hash=artifact["content_hash"]
        )
        if canonical_json_bytes(stored) != canonical_json_bytes(dict(artifact)):
            raise Phase3AdjacentFactorizationProductionError("stored artifact changed")
    verify_bundle_manifest(_artifact_path(root, manifest), bundle_root=root)


def build_and_write_phase3_adjacent_factorization(
    spec_path: Path = DEFAULT_SPEC_PATH,
    *,
    artifact_root: Path = DEFAULT_ARTIFACT_ROOT,
    workers: int | None = None,
    resource_probe: Callable[[Sequence[str]], ResourceState] | None = None,
) -> dict[str, Any]:
    spec, _raw, science_hash = load_spec(spec_path)
    registry = spec["formal_promotion_registry"]
    if spec["status"] != REGISTERED_STATUS or registry["promotion_authorized"] is not True:
        raise Phase3AdjacentFactorizationProductionError("formal build is not authorized")
    run = run_phase3_adjacent_factorization_no_store(
        spec_path, workers=workers, resource_probe=resource_probe
    )
    objects, manifest = _build_formal_objects(spec, science_hash, run)
    roots = _formal_roots(objects, manifest)
    if any(registry[key] != value for key, value in roots.items()):
        raise Phase3AdjacentFactorizationProductionError("registered build roots changed")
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
        raise Phase3AdjacentFactorizationProductionError("manifest was not root-last")
    return {
        "ok": True,
        "status": READY_STATUS,
        **roots,
        "formal_write_count": writes,
        "write_order": order,
        "build_manifest_root_last": True,
        "clean_replay_written": False,
    }


def _make_clean(
    science_hash: str,
    run: Mapping[str, Any],
    objects: Sequence[Mapping[str, Any]],
    manifest: Mapping[str, Any],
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
            "fresh_H1_H6_chart_target_branch_inputs_reopened": True,
            "fresh_20_adjacent_12_holomorphic_8_anti_holomorphic_rederived": True,
            "stored_build_byte_identical_to_fresh_rederivation": True,
            "clean_replay_root_last": True,
        },
        upstream_hashes=[manifest["content_hash"], roots["ready_sha256"]],
    )


def replay_and_promote_phase3_adjacent_factorization(
    spec_path: Path = DEFAULT_SPEC_PATH,
    *,
    artifact_root: Path = DEFAULT_ARTIFACT_ROOT,
    workers: int | None = None,
    resource_probe: Callable[[Sequence[str]], ResourceState] | None = None,
) -> dict[str, Any]:
    spec, _raw, science_hash = load_spec(spec_path)
    registry = spec["formal_promotion_registry"]
    if spec["status"] != REGISTERED_STATUS or registry["formal_replay_authorized"] is not True:
        raise Phase3AdjacentFactorizationProductionError("formal replay is not authorized")
    root = artifact_root.resolve(strict=True)
    run = run_phase3_adjacent_factorization_no_store(
        spec_path, workers=workers, resource_probe=resource_probe
    )
    objects, manifest = _build_formal_objects(spec, science_hash, run)
    roots = _formal_roots(objects, manifest)
    if any(registry[key] != value for key, value in roots.items()):
        raise Phase3AdjacentFactorizationProductionError("fresh replay changed build roots")
    registered_clean = registry["clean_replay_sha256"]
    clean_is_registered = registered_clean != "DRAFT_PENDING_REPLAY"
    _validate_tree(root, objects, manifest, registered_clean if clean_is_registered else None)
    before = _tree_snapshot(root)
    clean = _make_clean(science_hash, run, objects, manifest)
    if clean_is_registered and _require_hash(registered_clean, "clean replay") != clean["content_hash"]:
        raise Phase3AdjacentFactorizationProductionError("registered clean root changed")
    wrote = False
    if clean_is_registered:
        stored = read_artifact(
            _artifact_path(root, clean), expected_content_hash=clean["content_hash"]
        )
        if canonical_json_bytes(stored) != canonical_json_bytes(clean):
            raise Phase3AdjacentFactorizationProductionError("stored clean changed")
    else:
        wrote = _atomic_create_once(_artifact_path(root, clean), _artifact_bytes(clean))
        if not wrote:
            raise Phase3AdjacentFactorizationProductionError("fresh clean was not appended")
    _validate_tree(root, objects, manifest, clean["content_hash"])
    after = _tree_snapshot(root)
    if clean_is_registered and before != after:
        raise Phase3AdjacentFactorizationProductionError("public replay mutated formal tree")
    if not clean_is_registered:
        before_files = {row[1] for row in before if row[0] == "file"}
        new_files = set(_formal_inventory(root)) - before_files
        expected = (Path(CLEAN_TYPE) / f"{clean['content_hash']}.json").as_posix()
        if new_files != {expected}:
            raise Phase3AdjacentFactorizationProductionError("clean was not sole root-last append")
    return {
        "ok": True,
        "status": READY_STATUS,
        "clean_replay_sha256": clean["content_hash"],
        "formal_write_count": int(wrote),
        "clean_replay_root_last": True,
        "registered_public_replay_zero_write": clean_is_registered,
    }


__all__ = [
    "ADJACENT_AUDIT_TYPE",
    "ANTI_SOFT_TYPE",
    "BLOCKED_STATUS",
    "BRANCH_LINEAGE_TYPE",
    "CLEAN_TYPE",
    "CONTRACT_TYPE",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_SPEC_PATH",
    "EXACT_FUNCTION_TYPE",
    "H5_INTERFACE_TYPE",
    "H6_INTERFACE_TYPE",
    "LIMIT_CHART_TYPE",
    "Phase3AdjacentFactorizationProductionError",
    "READY_TYPE",
    "REGISTERED_STATUS",
    "ResourceState",
    "SOFT_AUDIT_TYPE",
    "STAGE_ID",
    "TARGET_FAMILY_TYPE",
    "THEOREM_TYPE",
    "build_and_write_phase3_adjacent_factorization",
    "inspect_resource_state",
    "load_spec",
    "replay_and_promote_phase3_adjacent_factorization",
    "run_phase3_adjacent_factorization_no_store",
]
