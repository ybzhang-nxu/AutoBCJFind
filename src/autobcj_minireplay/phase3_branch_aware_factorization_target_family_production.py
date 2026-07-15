"""Freeze-first producer for the factorization target family.

The checked-in stage is target-unread and blocked on the registered closure of
the target-independent limit-input producer.  Once that chart closure exists,
the stage first creates an in-memory prediction-freeze artifact, then and only
then dynamically loads a pinned, data-only primary-source transcription.  The
result is the exact ``Phase3BranchAwareFactorizationTargetFamily`` payload
consumed by ``phase3_adjacent_factorization_hard_gate_production``.

No physical-branch lineage is read or claimed here; that downstream binding is
performed only after this target is registered.  Target coefficients are canonical rationals over the dedicated symbolic limit
basis.  No endpoint point value, known-answer module, benchmark, or superseded
root is an admissible substitute.  Formal publication is create-once and
manifest-last, followed by a separate fresh clean replay and a public replay
which must perform zero writes.
"""

from __future__ import annotations

import ast
from copy import deepcopy
from fractions import Fraction
from hashlib import sha256
import importlib.util
import json
import os
from pathlib import Path
import sys
from typing import Any, Mapping, Sequence

import yaml

from . import phase3_adjacent_factorization_hard_gate_production as gate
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
    ROOT / "specs/phase3_branch_aware_factorization_target_family_production_5pt.yaml"
)
DEFAULT_ARTIFACT_ROOT = (
    ROOT / "artifacts/phase3-branch-aware-factorization-target-family-production"
)

STAGE_ID = "5pt-phase3-branch-aware-factorization-target-family-production-v1"
BLOCKED_STATUS = "BLOCKED_ON_REGISTERED_FACTORIZATION_LIMIT_CHART_CLOSURE"
BUILD_STATUS = "PHASE3_BRANCH_AWARE_FACTORIZATION_TARGET_FAMILY_BUILD_AUTHORIZED"
REGISTERED_STATUS = "PHASE3_BRANCH_AWARE_FACTORIZATION_TARGET_FAMILY_REGISTERED"
NO_STORE_STATUS = "PHASE3_BRANCH_AWARE_FACTORIZATION_TARGET_FAMILY_NO_STORE_VERIFIED"

TARGET_FAMILY_TYPE = gate.TARGET_FAMILY_TYPE
LIMIT_CHART_TYPE = gate.LIMIT_CHART_TYPE
LIMIT_INPUT_READY_TYPE = "Phase3FactorizationLimitInputFamilyReady"
LIMIT_INPUT_MANIFEST_TYPE = "Phase3FactorizationLimitInputFamilyManifest"
LIMIT_INPUT_CLEAN_TYPE = "Phase3FactorizationLimitInputFamilyCleanReplay"
CONTRACT_TYPE = "Phase3BranchAwareFactorizationTargetContract"
FREEZE_TYPE = "Phase3BranchAwareFactorizationPredictionFreeze"
SOURCE_AUDIT_TYPE = "Phase3BranchAwareFactorizationTargetSourceAudit"
READY_TYPE = "Phase3BranchAwareFactorizationTargetReady"
CLEAN_TYPE = "Phase3BranchAwareFactorizationTargetCleanReplay"

ADAPTER_MODULE = (
    "autobcj_minireplay.phase3_branch_aware_factorization_target_source"
)
ADAPTER_FUNCTION = "build_coefficient_skeletons"
ADAPTER_ID = "phase3-branch-aware-factorization-primary-transcription-v1"
REQUEST_COUNT = 40
ADJACENT_COUNT = 20
SOFT_COUNT = 20
EPSILON_ORDERS = (-2, -1, 0)
SCHEME_PROFILES = ("FDH", "HV")

FORBIDDEN_TARGET_MODULES = (
    "autobcj_minireplay.phase3_h3_h4_four_point_splitting_postfreeze_target",
    "autobcj_minireplay.bdk_adjacent_mhv_target",
    "autobcj_minireplay.bdk_nonadjacent_mhv_target",
    "autobcj_minireplay.phase3_h1_h2_bdk_chart_target",
    "autobcj_minireplay.mhv_universal_pole_target",
)
FORBIDDEN_PROVENANCE_TOKENS = (
    "superseded",
    "known-answer",
    "known_answer",
    "benchmark",
    "legacy-target",
)
BLOCKERS = (
    "FACTORIZATION_LIMIT_CHART_BASIS_ROOT_PENDING",
    "FACTORIZATION_LIMIT_INPUT_READY_ROOT_PENDING",
    "FACTORIZATION_LIMIT_INPUT_MANIFEST_ROOT_PENDING",
    "FACTORIZATION_LIMIT_INPUT_CLEAN_REPLAY_ROOT_PENDING",
)

EXPECTED_SOURCE_PATHS = {
    "module": "src/autobcj_minireplay/phase3_branch_aware_factorization_target_family_production.py",
    "target_source": "src/autobcj_minireplay/phase3_branch_aware_factorization_target_source.py",
    "script": "scripts/build_phase3_branch_aware_factorization_target_family_production.py",
    "test": "tests/test_phase3_branch_aware_factorization_target_family_production.py",
    "documentation": "docs/PHASE3_BRANCH_AWARE_FACTORIZATION_TARGET_FAMILY_PRODUCTION.md",
    "artifact_dag": "src/autobcj_minireplay/artifact_dag.py",
    "adjacent_gate": "src/autobcj_minireplay/phase3_adjacent_factorization_hard_gate_production.py",
    "readiness_module": "src/autobcj_minireplay/phase3_h3_h4_four_point_splitting_target_readiness.py",
    "readiness_spec": "specs/phase3_h3_h4_four_point_splitting_target_readiness_5pt.yaml",
}


class Phase3BranchAwareFactorizationTargetError(RuntimeError):
    """A freeze, source, branch, coefficient, or formal invariant failed."""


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
            raise Phase3BranchAwareFactorizationTargetError(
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
        raise Phase3BranchAwareFactorizationTargetError(
            f"cannot read StageSpec {path}: {exc}"
        ) from exc
    if not isinstance(value, dict):
        raise Phase3BranchAwareFactorizationTargetError("StageSpec must be a mapping")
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
        raise Phase3BranchAwareFactorizationTargetError(f"invalid {label} hash")
    return value


def _exact_keys(value: Any, expected: Sequence[str], label: str) -> Mapping[str, Any]:
    if len(expected) != len(set(expected)):
        raise Phase3BranchAwareFactorizationTargetError(f"{label} validator declares duplicate keys")
    if not isinstance(value, Mapping) or set(value) != set(expected):
        raise Phase3BranchAwareFactorizationTargetError(f"{label} keys changed")
    return value


def _resolve_path(value: Any) -> Path:
    path = Path(str(value))
    return path if path.is_absolute() else ROOT / path


def _reject_forbidden_path(path: Path, label: str) -> None:
    lowered = path.as_posix().lower()
    if any(token in lowered for token in FORBIDDEN_PROVENANCE_TOKENS):
        raise Phase3BranchAwareFactorizationTargetError(
            f"forbidden {label} provenance path: {path}"
        )


def _audit_orchestrator_static_imports(path: Path) -> None:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, SyntaxError) as exc:
        raise Phase3BranchAwareFactorizationTargetError(
            "cannot audit production-module imports"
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
    forbidden = {ADAPTER_MODULE, *FORBIDDEN_TARGET_MODULES}
    for name in imports:
        if any(
            name == item
            or name.startswith(item + ".")
            or name.endswith("." + item.rsplit(".", 1)[-1])
            for item in forbidden
        ):
            raise Phase3BranchAwareFactorizationTargetError(
                f"target source statically imported before prediction freeze: {name}"
            )


def _audit_adapter_ast(source: str) -> None:
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        raise Phase3BranchAwareFactorizationTargetError(
            "target adapter source is not valid Python"
        ) from exc
    forbidden_calls = {
        "open",
        "exec",
        "eval",
        "compile",
        "__import__",
        "getattr",
        "setattr",
        "delattr",
        "input",
    }
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            raise Phase3BranchAwareFactorizationTargetError(
                "target adapter imports are forbidden"
            )
        if isinstance(node, ast.ImportFrom) and node.module != "__future__":
            raise Phase3BranchAwareFactorizationTargetError(
                "target adapter imports are forbidden"
            )
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in forbidden_calls:
                raise Phase3BranchAwareFactorizationTargetError(
                    f"target adapter forbidden call: {node.func.id}"
                )
        if isinstance(node, ast.Attribute) and node.attr in {
            "read_text",
            "read_bytes",
            "write_text",
            "write_bytes",
            "unlink",
            "mkdir",
            "replace",
            "rename",
            "system",
            "popen",
            "getenv",
        }:
            raise Phase3BranchAwareFactorizationTargetError(
                f"target adapter side-effect attribute forbidden: {node.attr}"
            )


def _expected_requests() -> list[dict[str, Any]]:
    output = []
    for ordinal, row in enumerate(gate._expected_requests()):
        forced_zero = bool(row.get("forced_zero", False))
        kind = (
            "HELICITY_FORCED_ZERO_AT_TAU_MINUS_1"
            if forced_zero
            else (
                "NONZERO_MHV_PARENT_TARGET"
                if row["request_kind"] == "adjacent"
                else "NONZERO_SOFT_TARGET"
            )
        )
        output.append(
            {
                "request_ordinal": ordinal,
                "request_id": row["request_id"],
                "request_kind": row["request_kind"],
                "profile_id": row["profile_id"],
                "branch_family": row["branch_family"],
                "leading_power": row["leading_power"],
                "forced_zero": forced_zero,
                "expected_target_kind": kind,
            }
        )
    return output


def _primary_sources_view() -> list[dict[str, Any]]:
    source_spec, _raw = readiness.load_spec()
    return deepcopy(source_spec["primary_sources"])


def _target_artifact_spec_material(spec: Mapping[str, Any]) -> dict[str, Any]:
    adapter = spec["postfreeze_adapter_contract"]
    return {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "artifact_type": TARGET_FAMILY_TYPE,
        "adapter_id": ADAPTER_ID,
        "adapter_source_sha256": adapter["source_sha256"],
        "primary_source_pdf_sha256s": [
            row["pdf_sha256"] for row in spec["primary_sources"]
        ],
        "frozen_readiness_contract": spec["frozen_readiness_contract"],
        "request_contract": spec["request_contract"],
        "branch_scheme_normalization_contract": spec[
            "branch_scheme_normalization_contract"
        ],
    }


def _scientific_spec_view(spec: Mapping[str, Any]) -> dict[str, Any]:
    view = deepcopy(dict(spec))
    view["status"] = "REGISTRATION_STATE_NORMALIZED"
    for row in view["source_pins"].values():
        row["raw_sha256"] = "SOURCE_PIN_NORMALIZED"
    for row in view["future_input_registry"].values():
        row["ready"] = False
        row["artifact_path"] = "INPUT_PATH_NORMALIZED"
    registry = view["formal_promotion_registry"]
    registry.update(
        {
            "promotion_authorized": False,
            "formal_replay_authorized": False,
            "contract_sha256": "REGISTRATION_NORMALIZED",
            "prediction_freeze_sha256": "REGISTRATION_NORMALIZED",
            "source_audit_sha256": "REGISTRATION_NORMALIZED",
            "target_family_sha256": "REGISTRATION_NORMALIZED",
            "ready_sha256": "REGISTRATION_NORMALIZED",
            "manifest_sha256": "REGISTRATION_NORMALIZED",
            "clean_replay_sha256": "REGISTRATION_NORMALIZED",
        }
    )
    view["claim_boundary"].update(
        {
            "status": "REGISTRATION_STATE_NORMALIZED",
            "limit_chart_basis_ready": False,
            "limit_input_registered_closure_ready": False,
            "prediction_frozen": False,
            "target_read_count": 0,
            "target_family_ready": False,
            "registered_formal_target": False,
            "persistent_artifact_count": 0,
        }
    )
    return view


def _validate_source_pins(spec: Mapping[str, Any]) -> None:
    expected = (
        "module",
        "target_source",
        "script",
        "test",
        "documentation",
        "artifact_dag",
        "adjacent_gate",
        "readiness_module",
        "readiness_spec",
    )
    pins = _exact_keys(spec["source_pins"], expected, "source pins")
    for name, raw in pins.items():
        row = _exact_keys(raw, ("path", "raw_sha256"), f"source pin {name}")
        _require_hash(row["raw_sha256"], f"source pin {name}")
        expected_path = EXPECTED_SOURCE_PATHS[name]
        candidate = Path(str(row["path"]))
        if (
            row["path"] != expected_path
            or candidate.is_absolute()
            or ".." in candidate.parts
            or "__pycache__" in candidate.parts
            or candidate.suffix in {".pyc", ".pyo"}
        ):
            raise Phase3BranchAwareFactorizationTargetError(
                f"source pin {name} is not the canonical repo-relative path"
            )
        path = ROOT / candidate
        _reject_forbidden_path(path, f"source pin {name}")
        if name == "target_source":
            if path != _resolve_path(
                spec["postfreeze_adapter_contract"]["source_path"]
            ):
                raise Phase3BranchAwareFactorizationTargetError(
                    "target source path/pin disagreement"
                )
            continue
        resolved = path.resolve(strict=True)
        try:
            resolved.relative_to(ROOT.resolve())
        except ValueError as exc:
            raise Phase3BranchAwareFactorizationTargetError(
                f"source pin escaped repository: {name}"
            ) from exc
        if _sha256_file(resolved) != row["raw_sha256"]:
            raise Phase3BranchAwareFactorizationTargetError(
                f"source pin changed: {name}"
            )
        if name in {
            "module", "script", "test", "artifact_dag", "adjacent_gate", "readiness_module"
        }:
            if resolved.suffix != ".py" or "__pycache__" in resolved.parts:
                raise Phase3BranchAwareFactorizationTargetError(
                    f"source pin {name} code pin must be .py source"
                )
            try:
                ast.parse(resolved.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, SyntaxError) as exc:
                raise Phase3BranchAwareFactorizationTargetError(
                    f"source pin {name} AST audit failed"
                ) from exc
        if name == "module":
            _audit_orchestrator_static_imports(resolved)


def _validate_input_row(value: Any, expected_type: str, label: str) -> None:
    row = _exact_keys(
        value,
        ("ready", "artifact_path", "artifact_sha256", "artifact_type"),
        label,
    )
    if row["artifact_type"] != expected_type or not isinstance(row["ready"], bool):
        raise Phase3BranchAwareFactorizationTargetError(f"{label} contract changed")
    if row["ready"]:
        _require_hash(row["artifact_sha256"], label)
        _reject_forbidden_path(_resolve_path(row["artifact_path"]), label)


def _validate_spec(spec: Mapping[str, Any]) -> None:
    _exact_keys(
        spec,
        (
            "schema_version",
            "stage_id",
            "status",
            "scope",
            "source_pins",
            "primary_sources",
            "frozen_readiness_contract",
            "future_input_registry",
            "request_contract",
            "branch_scheme_normalization_contract",
            "postfreeze_adapter_contract",
            "formal_artifact_contract",
            "formal_promotion_registry",
            "claim_boundary",
        ),
        "top-level target-family StageSpec",
    )
    status = spec["status"]
    if (
        spec["schema_version"] != 1
        or spec["stage_id"] != STAGE_ID
        or status not in {BLOCKED_STATUS, BUILD_STATUS, REGISTERED_STATUS}
        or spec["scope"]
        != "freeze_first_primary_source_branch_aware_adjacent_and_soft_target_family"
    ):
        raise Phase3BranchAwareFactorizationTargetError("stage identity changed")

    adapter = _exact_keys(
        spec["postfreeze_adapter_contract"],
        (
            "adapter_id",
            "module_name",
            "source_path",
            "source_sha256",
            "entrypoint",
            "target_artifact_spec_sha256",
            "static_import_forbidden",
            "load_only_after_prediction_freeze",
            "read_only_source",
            "point_value_api_forbidden",
            "known_answer_source_forbidden",
            "superseded_source_forbidden",
        ),
        "post-freeze adapter contract",
    )
    if (
        adapter["adapter_id"] != ADAPTER_ID
        or adapter["module_name"] != ADAPTER_MODULE
        or adapter["entrypoint"] != ADAPTER_FUNCTION
        or any(
            adapter[key] is not True
            for key in (
                "static_import_forbidden",
                "load_only_after_prediction_freeze",
                "read_only_source",
                "point_value_api_forbidden",
                "known_answer_source_forbidden",
                "superseded_source_forbidden",
            )
        )
    ):
        raise Phase3BranchAwareFactorizationTargetError("adapter policy changed")
    _require_hash(adapter["source_sha256"], "target source")
    _require_hash(adapter["target_artifact_spec_sha256"], "target artifact spec")

    _validate_source_pins(spec)
    if spec["primary_sources"] != _primary_sources_view():
        raise Phase3BranchAwareFactorizationTargetError(
            "versioned primary-source registry changed"
        )

    frozen = _exact_keys(
        spec["frozen_readiness_contract"],
        (
            "readiness_spec_raw_sha256",
            "readiness_no_store_sha256",
            "primary_source_root_sha256",
            "adjacent_obligation_root_sha256",
            "soft_obligation_root_sha256",
            "normalization_scheme_root_sha256",
            "branch_readiness_root_sha256",
        ),
        "frozen readiness contract",
    )
    for key, value in frozen.items():
        _require_hash(value, key)

    inputs = _exact_keys(
        spec["future_input_registry"],
        (
            "limit_chart_basis",
            "limit_input_ready",
            "limit_input_manifest",
            "limit_input_clean_replay",
        ),
        "future input registry",
    )
    _validate_input_row(inputs["limit_chart_basis"], LIMIT_CHART_TYPE, "limit chart")
    _validate_input_row(
        inputs["limit_input_ready"], LIMIT_INPUT_READY_TYPE, "limit-input ready"
    )
    _validate_input_row(
        inputs["limit_input_manifest"], LIMIT_INPUT_MANIFEST_TYPE, "limit-input manifest"
    )
    _validate_input_row(
        inputs["limit_input_clean_replay"], LIMIT_INPUT_CLEAN_TYPE, "limit-input clean replay"
    )

    expected = _expected_requests()
    request = _exact_keys(
        spec["request_contract"],
        (
            "request_count",
            "adjacent_request_count",
            "adjacent_nonzero_MHV_count",
            "adjacent_forced_zero_count",
            "soft_request_count",
            "ordered_request_ids",
            "ordered_target_kinds",
            "epsilon_orders",
            "leading_power_by_kind",
            "scheme_profiles",
            "canonical_rational_leading_log_coefficients_required",
        ),
        "request contract",
    )
    if (
        request["request_count"] != REQUEST_COUNT
        or request["adjacent_request_count"] != ADJACENT_COUNT
        or request["adjacent_nonzero_MHV_count"] != 18
        or request["adjacent_forced_zero_count"] != 2
        or request["soft_request_count"] != SOFT_COUNT
        or request["ordered_request_ids"] != [row["request_id"] for row in expected]
        or request["ordered_target_kinds"]
        != [row["expected_target_kind"] for row in expected]
        or request["epsilon_orders"] != list(EPSILON_ORDERS)
        or request["leading_power_by_kind"] != {"adjacent": -1, "soft": -2}
        or request["scheme_profiles"] != list(SCHEME_PROFILES)
        or request["canonical_rational_leading_log_coefficients_required"] is not True
    ):
        raise Phase3BranchAwareFactorizationTargetError("request order/inventory changed")

    branch = _exact_keys(
        spec["branch_scheme_normalization_contract"],
        (
            "tau_direction",
            "feynman_prescription",
            "log_coordinate",
            "epsilon_then_limit_operation_order",
            "invariant_log_rule",
            "normalization_scheme_root_sha256",
            "amplitude_object",
            "loop_prefactor",
            "renormalization",
            "scheme_profiles",
            "physical_plus_i0_binding_deferred",
            "branch_sheet_binding_deferred",
            "finite_field_log_comparison_forbidden",
        ),
        "branch/scheme/normalization contract",
    )
    normalization = readiness.normalization_scheme_audit()
    if (
        branch["tau_direction"] != "positive_real"
        or branch["feynman_prescription"] != "+i0"
        or branch["log_coordinate"] != "principal_Log_tau"
        or branch["epsilon_then_limit_operation_order"]
        != "expand_epsilon_first_then_tau_to_zero_plus"
        or branch["invariant_log_rule"]
        != "Log((-s_ab(tau)-i0)/mu_R^2)=Log(tau)+Log((-s_ab(1)-i0)/mu_R^2)"
        or branch["normalization_scheme_root_sha256"]
        != frozen["normalization_scheme_root_sha256"]
        or branch["amplitude_object"]
        != "global_i_stripped_leading_color_partial_amplitude"
        or branch["loop_prefactor"] != "cGamma"
        or branch["renormalization"] != "MSbar"
        or branch["scheme_profiles"] != list(SCHEME_PROFILES)
        or normalization["normalization_scheme_root_sha256"]
        != branch["normalization_scheme_root_sha256"]
        or any(
            branch[key] is not True
            for key in (
                "physical_plus_i0_binding_deferred",
                "branch_sheet_binding_deferred",
                "finite_field_log_comparison_forbidden",
            )
        )
    ):
        raise Phase3BranchAwareFactorizationTargetError(
            "branch/scheme/normalization binding changed"
        )

    if canonical_json_hash(_target_artifact_spec_material(spec)) != adapter[
        "target_artifact_spec_sha256"
    ]:
        raise Phase3BranchAwareFactorizationTargetError(
            "target artifact spec commitment changed"
        )
    if adapter["source_sha256"] != spec["source_pins"]["target_source"]["raw_sha256"]:
        raise Phase3BranchAwareFactorizationTargetError("adapter source hash disagreement")

    formal = _exact_keys(
        spec["formal_artifact_contract"],
        (
            "artifact_root",
            "ordered_artifact_types",
            "build_file_count",
            "registered_file_count",
            "content_addressed_create_once",
            "manifest_written_last",
            "fresh_clean_replay_appended_last",
            "registered_public_replay_zero_write",
            "recursive_inventory_exact_no_symlinks",
        ),
        "formal artifact contract",
    )
    if (
        formal["artifact_root"]
        != "artifacts/phase3-branch-aware-factorization-target-family-production"
        or formal["ordered_artifact_types"]
        != [
            CONTRACT_TYPE,
            FREEZE_TYPE,
            SOURCE_AUDIT_TYPE,
            TARGET_FAMILY_TYPE,
            READY_TYPE,
            BUNDLE_MANIFEST_TYPE,
            CLEAN_TYPE,
        ]
        or formal["build_file_count"] != 6
        or formal["registered_file_count"] != 7
        or any(
            formal[key] is not True
            for key in (
                "content_addressed_create_once",
                "manifest_written_last",
                "fresh_clean_replay_appended_last",
                "registered_public_replay_zero_write",
                "recursive_inventory_exact_no_symlinks",
            )
        )
    ):
        raise Phase3BranchAwareFactorizationTargetError("formal protocol changed")

    registry = _exact_keys(
        spec["formal_promotion_registry"],
        (
            "promotion_authorized",
            "formal_replay_authorized",
            "contract_sha256",
            "prediction_freeze_sha256",
            "source_audit_sha256",
            "target_family_sha256",
            "ready_sha256",
            "manifest_sha256",
            "clean_replay_sha256",
        ),
        "formal promotion registry",
    )
    if not isinstance(registry["promotion_authorized"], bool) or not isinstance(
        registry["formal_replay_authorized"], bool
    ):
        raise Phase3BranchAwareFactorizationTargetError("formal authorization changed")

    claim = _exact_keys(
        spec["claim_boundary"],
        (
            "status",
            "versioned_primary_source_count_verified",
            "frozen_adjacent_soft_normalization_obligations_verified",
            "limit_chart_basis_ready",
            "limit_input_registered_closure_ready",
            "prediction_frozen",
            "target_read_count_before_prediction_freeze",
            "target_read_count",
            "adjacent_target_count",
            "soft_target_count",
            "target_family_ready",
            "point_value_target_used",
            "known_answer_provenance_consumed",
            "superseded_root_consumed",
            "registered_formal_target",
            "scientific_factorization_theorem_claimed",
            "scientific_full_numerator_certificate",
            "persistent_artifact_count",
        ),
        "claim boundary",
    )
    chart_ready = bool(inputs["limit_chart_basis"]["ready"])
    closure_ready = all(
        bool(inputs[key]["ready"])
        for key in (
            "limit_input_ready",
            "limit_input_manifest",
            "limit_input_clean_replay",
        )
    )
    complete = chart_ready and closure_ready
    if (
        claim["status"] != status
        or claim["versioned_primary_source_count_verified"] != 4
        or claim["frozen_adjacent_soft_normalization_obligations_verified"] is not True
        or claim["limit_chart_basis_ready"] is not chart_ready
        or claim["limit_input_registered_closure_ready"] is not closure_ready
        or claim["target_read_count_before_prediction_freeze"] != 0
        or any(
            claim[key] is not False
            for key in (
                "point_value_target_used",
                "known_answer_provenance_consumed",
                "superseded_root_consumed",
                "scientific_factorization_theorem_claimed",
                "scientific_full_numerator_certificate",
            )
        )
    ):
        raise Phase3BranchAwareFactorizationTargetError("claim boundary changed")
    if status == BLOCKED_STATUS:
        if (
            complete
            or claim["prediction_frozen"]
            or claim["target_read_count"] != 0
            or claim["adjacent_target_count"] != 0
            or claim["soft_target_count"] != 0
            or claim["target_family_ready"]
            or claim["registered_formal_target"]
            or registry["promotion_authorized"]
            or registry["formal_replay_authorized"]
            or claim["persistent_artifact_count"] != 0
        ):
            raise Phase3BranchAwareFactorizationTargetError("blocked claim overreaches")
    elif status == BUILD_STATUS:
        if (
            not complete
            or not claim["prediction_frozen"]
            or claim["target_read_count"] != REQUEST_COUNT
            or claim["adjacent_target_count"] != ADJACENT_COUNT
            or claim["soft_target_count"] != SOFT_COUNT
            or not claim["target_family_ready"]
            or claim["registered_formal_target"]
            or registry["promotion_authorized"] is not True
            or registry["formal_replay_authorized"]
            or claim["persistent_artifact_count"] != 0
        ):
            raise Phase3BranchAwareFactorizationTargetError(
                "build authorization incomplete"
            )
    else:
        if (
            not complete
            or not claim["prediction_frozen"]
            or claim["target_read_count"] != REQUEST_COUNT
            or claim["adjacent_target_count"] != ADJACENT_COUNT
            or claim["soft_target_count"] != SOFT_COUNT
            or not claim["target_family_ready"]
            or not claim["registered_formal_target"]
            or registry["promotion_authorized"] is not True
            or registry["formal_replay_authorized"] is not True
            or claim["persistent_artifact_count"] != 7
        ):
            raise Phase3BranchAwareFactorizationTargetError("registered claim incomplete")
        for key in (
            "contract_sha256",
            "prediction_freeze_sha256",
            "source_audit_sha256",
            "target_family_sha256",
            "ready_sha256",
            "manifest_sha256",
        ):
            _require_hash(registry[key], key)
        if registry["clean_replay_sha256"] != "DRAFT_PENDING_REPLAY":
            _require_hash(registry["clean_replay_sha256"], "clean replay")


def load_spec(
    spec_path: Path = DEFAULT_SPEC_PATH,
) -> tuple[dict[str, Any], str, str]:
    spec = _load_yaml_unique(spec_path)
    _validate_spec(spec)
    raw_hash = _sha256_file(spec_path)
    return spec, raw_hash, canonical_json_hash(_scientific_spec_view(spec))


def _loaded_target_modules() -> list[str]:
    names = {ADAPTER_MODULE, *FORBIDDEN_TARGET_MODULES}
    return sorted(name for name in names if name in sys.modules)


def _audit_readiness(spec: Mapping[str, Any]) -> dict[str, Any]:
    result = readiness.run_no_store_readiness(
        _resolve_path(spec["source_pins"]["readiness_spec"]["path"])
    )
    frozen = spec["frozen_readiness_contract"]
    comparisons = {
        "raw_spec_sha256": "readiness_spec_raw_sha256",
        "no_store_success_root_sha256": "readiness_no_store_sha256",
        "primary_source_root_sha256": "primary_source_root_sha256",
        "adjacent_obligation_root_sha256": "adjacent_obligation_root_sha256",
        "soft_obligation_root_sha256": "soft_obligation_root_sha256",
        "normalization_scheme_root_sha256": "normalization_scheme_root_sha256",
        "branch_readiness_root_sha256": "branch_readiness_root_sha256",
    }
    if any(result[live] != frozen[pinned] for live, pinned in comparisons.items()):
        raise Phase3BranchAwareFactorizationTargetError(
            "frozen readiness roots changed"
        )
    if (
        result["external_target_read"] is not False
        or result["persistent_artifact_count"] != 0
        or result["scientific_factorization_theorem"] is not False
    ):
        raise Phase3BranchAwareFactorizationTargetError(
            "readiness target-unread boundary changed"
        )
    return result


def _blockers(spec: Mapping[str, Any]) -> list[str]:
    inputs = spec["future_input_registry"]
    keys = (
        "limit_chart_basis",
        "limit_input_ready",
        "limit_input_manifest",
        "limit_input_clean_replay",
    )
    return [label for key, label in zip(keys, BLOCKERS) if not inputs[key]["ready"]]


def _read_canonical_artifact(
    row: Mapping[str, Any], expected_type: str, label: str
) -> dict[str, Any]:
    raw_path = _resolve_path(row["artifact_path"])
    if raw_path.is_symlink():
        raise Phase3BranchAwareFactorizationTargetError(f"{label} path is a symlink")
    path = raw_path.resolve(strict=True)
    _reject_forbidden_path(path, label)
    artifact = read_artifact(path, expected_content_hash=row["artifact_sha256"])
    if artifact["artifact_type"] != expected_type:
        raise Phase3BranchAwareFactorizationTargetError(
            f"{label} artifact type changed"
        )
    if path.read_bytes() != canonical_json_bytes(artifact) + b"\n":
        raise Phase3BranchAwareFactorizationTargetError(
            f"{label} artifact bytes are noncanonical"
        )
    return artifact


def _validate_limit_input_closure(
    spec: Mapping[str, Any], chart: Mapping[str, Any]
) -> dict[str, Any]:
    """Read and verify the complete registered A-stage closure, never bare hashes."""

    inputs = spec["future_input_registry"]
    ready = _read_canonical_artifact(
        inputs["limit_input_ready"], LIMIT_INPUT_READY_TYPE, "limit-input ready"
    )
    manifest = _read_canonical_artifact(
        inputs["limit_input_manifest"],
        LIMIT_INPUT_MANIFEST_TYPE,
        "limit-input manifest",
    )
    clean = _read_canonical_artifact(
        inputs["limit_input_clean_replay"],
        LIMIT_INPUT_CLEAN_TYPE,
        "limit-input clean replay",
    )
    rp = _exact_keys(
        ready["payload"],
        (
            "schema_version",
            "stage_id",
            "status",
            "anti_holomorphic_soft_family_sha256",
            "limit_chart_basis_sha256",
            "physical_branch_witness_family_sha256",
            "request_count",
            "physical_branch_witness_record_count",
            "target_family_consumed",
            "prediction_freeze_consumed",
            "all_upstream_artifacts_structurally_verified",
        ),
        "limit-input ready payload",
    )
    if (
        rp["schema_version"] != 1
        or rp["status"] != "PHASE3_FACTORIZATION_LIMIT_INPUT_FAMILY_REGISTERED"
        or rp["limit_chart_basis_sha256"] != chart["content_hash"]
        or rp["request_count"] != REQUEST_COUNT
        or rp["physical_branch_witness_record_count"] != REQUEST_COUNT
        or rp["target_family_consumed"] is not False
        or rp["prediction_freeze_consumed"] is not False
        or rp["all_upstream_artifacts_structurally_verified"] is not True
        or chart["content_hash"] not in ready["upstream_hashes"]
    ):
        raise Phase3BranchAwareFactorizationTargetError(
            "registered limit-input ready closure failed"
        )
    mp = _exact_keys(
        manifest["payload"],
        (
            "schema_version",
            "stage_id",
            "status",
            "ordered_members",
            "root_sha256",
            "external_upstream_root_commitment_sha256",
            "production_artifact_count",
            "manifest_written_last",
            "target_artifact_read",
        ),
        "limit-input manifest payload",
    )
    members = mp["ordered_members"]
    expected_member_hashes = {
        rp["anti_holomorphic_soft_family_sha256"],
        chart["content_hash"],
        rp["physical_branch_witness_family_sha256"],
        ready["content_hash"],
    }
    if (
        mp["schema_version"] != 1
        or mp["status"] != "PHASE3_FACTORIZATION_LIMIT_INPUT_FAMILY_REGISTERED"
        or mp["root_sha256"] != ready["content_hash"]
        or mp["production_artifact_count"] != 4
        or mp["manifest_written_last"] is not True
        or mp["target_artifact_read"] is not False
        or not isinstance(members, list)
        or len(members) != 4
        or {row.get("content_hash") for row in members} != expected_member_hashes
        or set(manifest["upstream_hashes"]) != expected_member_hashes
    ):
        raise Phase3BranchAwareFactorizationTargetError(
            "registered limit-input manifest closure failed"
        )
    manifest_path = _resolve_path(inputs["limit_input_manifest"]["artifact_path"])
    if manifest_path.is_symlink():
        raise Phase3BranchAwareFactorizationTargetError("limit-input manifest path is a symlink")
    artifact_root = manifest_path.resolve(strict=True).parents[1]
    structured_members: dict[str, dict[str, Any]] = {}
    for row in members:
        _exact_keys(row, ("artifact_type", "content_hash", "path"), "limit-input member")
        relative = Path(str(row["path"]))
        if relative.is_absolute() or ".." in relative.parts:
            raise Phase3BranchAwareFactorizationTargetError("unsafe limit-input member path")
        member_path = artifact_root / relative
        member = read_artifact(member_path, expected_content_hash=row["content_hash"])
        if (
            member["artifact_type"] != row["artifact_type"]
            or member_path.read_bytes() != canonical_json_bytes(member) + b"\n"
        ):
            raise Phase3BranchAwareFactorizationTargetError(
                "limit-input manifest member changed"
            )
        structured_members[member["artifact_type"]] = member
    cp = clean["payload"]
    if (
        cp.get("manifest_sha256") != manifest["content_hash"]
        or cp.get("ready_sha256") != ready["content_hash"]
        or cp.get("byte_identical_live_scientific_rebuild") is not True
        or manifest["content_hash"] not in clean["upstream_hashes"]
        or ready["content_hash"] not in clean["upstream_hashes"]
    ):
        raise Phase3BranchAwareFactorizationTargetError(
            "registered limit-input clean replay closure failed"
        )
    return {
        "ready": ready,
        "manifest": manifest,
        "clean": clean,
        "members": structured_members,
    }


def _validate_chart(spec: Mapping[str, Any], artifact: Mapping[str, Any]) -> list[str]:
    payload = _exact_keys(
        artifact["payload"],
        (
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
        ),
        "limit chart payload",
    )
    frozen = spec["frozen_readiness_contract"]
    if (
        payload["schema_version"] != 1
        or payload["status"] != "PHASE3_FACTORIZATION_LIMIT_CHART_BASIS_REGISTERED"
        or payload["readiness_no_store_sha256"] != frozen["readiness_no_store_sha256"]
        or payload["adjacent_obligation_root_sha256"]
        != frozen["adjacent_obligation_root_sha256"]
        or payload["soft_obligation_root_sha256"] != frozen["soft_obligation_root_sha256"]
        or not isinstance(payload["ordered_exact_function_roots"], list)
        or len(payload["ordered_exact_function_roots"]) != 4
        or any(
            _require_hash(value, "exact function") != value
            for value in payload["ordered_exact_function_roots"]
        )
        or _require_hash(payload["anti_holomorphic_soft_family_sha256"], "anti-soft")
        != payload["anti_holomorphic_soft_family_sha256"]
        or payload["request_count"] != REQUEST_COUNT
        or not isinstance(payload["ordered_extractions"], list)
        or len(payload["ordered_extractions"]) != REQUEST_COUNT
        or any(
            payload[key] is not True
            for key in (
                "dedicated_chart_limit_basis_used",
                "asymptotic_expansion_before_endpoint",
                "exact_rational_limit_coordinates",
            )
        )
        or any(
            payload[key] is not False
            for key in (
                "ordinary_reducer_direct_singular_substitution",
                "external_target_read",
                "benchmark_target_read",
                "known_answer_consumed",
                "superseded_root_consumed",
            )
        )
    ):
        raise Phase3BranchAwareFactorizationTargetError("limit chart contract failed")

    chart_hashes = []
    for expected, extraction in zip(_expected_requests(), payload["ordered_extractions"]):
        row = _exact_keys(
            extraction,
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
            f"chart extraction {expected['request_ordinal']}",
        )
        if (
            row["request_ordinal"] != expected["request_ordinal"]
            or row["request_id"] != expected["request_id"]
            or row["request_kind"] != expected["request_kind"]
            or row["profile_id"] != expected["profile_id"]
            or row["branch_family"] != expected["branch_family"]
            or row["leading_power"] != expected["leading_power"]
            or row["epsilon_orders"] != list(EPSILON_ORDERS)
            or _require_hash(row["limit_chart_sha256"], "request chart")
            != row["limit_chart_sha256"]
            or row["asymptotic_limit_basis_used"] is not True
            or row["ordinary_reducer_direct_singular_substitution"] is not False
        ):
            raise Phase3BranchAwareFactorizationTargetError(
                f"limit chart request order/binding failed at {expected['request_id']}"
            )
        chart_hashes.append(row["limit_chart_sha256"])
    return chart_hashes


def _make_prediction_freeze(
    spec: Mapping[str, Any],
    chart: Mapping[str, Any],
    closure: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    artifact_spec_hash = spec["postfreeze_adapter_contract"][
        "target_artifact_spec_sha256"
    ]
    return make_artifact(
        artifact_type=FREEZE_TYPE,
        spec_hash=artifact_spec_hash,
        payload={
            "schema_version": 1,
            "status": "PHASE3_FACTORIZATION_PREDICTION_FROZEN_BEFORE_TARGET_ACCESS",
            "limit_chart_basis_sha256": chart["content_hash"],
            "readiness_no_store_sha256": spec["frozen_readiness_contract"][
                "readiness_no_store_sha256"
            ],
            "adjacent_obligation_root_sha256": spec["frozen_readiness_contract"][
                "adjacent_obligation_root_sha256"
            ],
            "soft_obligation_root_sha256": spec["frozen_readiness_contract"][
                "soft_obligation_root_sha256"
            ],
            "normalization_scheme_root_sha256": spec["frozen_readiness_contract"][
                "normalization_scheme_root_sha256"
            ],
            "ordered_request_ids": spec["request_contract"]["ordered_request_ids"],
            "epsilon_orders": list(EPSILON_ORDERS),
            "scheme_profiles": list(SCHEME_PROFILES),
            "feynman_prescription": "+i0",
            "log_coordinate": "principal_Log_tau",
            "prediction_root_last": True,
            "prediction_frozen_before_target_access": True,
            "target_read_count_before_freeze": 0,
        },
    )


def _load_adapter_after_freeze(
    spec: Mapping[str, Any], freeze: Mapping[str, Any]
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if freeze["artifact_type"] != FREEZE_TYPE or freeze["payload"].get(
        "target_read_count_before_freeze"
    ) != 0:
        raise Phase3BranchAwareFactorizationTargetError(
            "prediction freeze missing before target source read"
        )
    if _loaded_target_modules():
        raise Phase3BranchAwareFactorizationTargetError(
            "target module loaded before prediction freeze"
        )
    adapter = spec["postfreeze_adapter_contract"]
    path = _resolve_path(adapter["source_path"])
    if path.is_symlink():
        raise Phase3BranchAwareFactorizationTargetError(
            "target adapter path is a symlink"
        )
    resolved = path.resolve(strict=True)
    _reject_forbidden_path(resolved, "target adapter")
    before = resolved.read_bytes()
    source_hash = sha256(before).hexdigest()
    if source_hash != adapter["source_sha256"]:
        raise Phase3BranchAwareFactorizationTargetError(
            "target adapter source pin changed"
        )
    source = before.decode("utf-8")
    _audit_adapter_ast(source)
    dynamic_name = f"_autobcj_postfreeze_factorization_target_{source_hash}"
    module_spec = importlib.util.spec_from_file_location(dynamic_name, resolved)
    if module_spec is None or module_spec.loader is None:
        raise Phase3BranchAwareFactorizationTargetError(
            "cannot create target adapter loader"
        )
    module = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(module)
    if getattr(module, "ADAPTER_ID", None) != ADAPTER_ID:
        raise Phase3BranchAwareFactorizationTargetError("target adapter id changed")
    expected_pdfs = tuple(row["pdf_sha256"] for row in spec["primary_sources"])
    if getattr(module, "PRIMARY_SOURCE_PDF_SHA256S", None) != expected_pdfs:
        raise Phase3BranchAwareFactorizationTargetError(
            "target adapter primary-source binding changed"
        )
    entrypoint = getattr(module, adapter["entrypoint"], None)
    if not callable(entrypoint):
        raise Phase3BranchAwareFactorizationTargetError(
            "target adapter entrypoint missing"
        )
    requests = deepcopy(_expected_requests())
    skeletons = entrypoint(requests)
    after = resolved.read_bytes()
    if before != after:
        raise Phase3BranchAwareFactorizationTargetError(
            "target adapter source changed during read"
        )
    if _loaded_target_modules():
        raise Phase3BranchAwareFactorizationTargetError(
            "canonical target module leaked into sys.modules"
        )
    audit = {
        "adapter_id": ADAPTER_ID,
        "adapter_source_sha256": source_hash,
        "prediction_freeze_sha256": freeze["content_hash"],
        "target_read_count_before_prediction_freeze": 0,
        "authorized_postfreeze_target_read_count": REQUEST_COUNT,
        "source_unchanged": True,
        "read_only_adapter": True,
        "point_value_api_used": False,
        "known_answer_provenance_consumed": False,
        "superseded_root_consumed": False,
    }
    return _validate_skeletons(skeletons), audit


def _validate_skeletons(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list) or len(value) != REQUEST_COUNT:
        raise Phase3BranchAwareFactorizationTargetError(
            "target coefficient skeleton coverage changed"
        )
    output = []
    for expected, raw in zip(_expected_requests(), value):
        row = _exact_keys(
            raw,
            ("request_ordinal", "request_id", "expected_target_kind", "coefficients"),
            f"target skeleton {expected['request_ordinal']}",
        )
        if (
            row["request_ordinal"] != expected["request_ordinal"]
            or row["request_id"] != expected["request_id"]
            or row["expected_target_kind"] != expected["expected_target_kind"]
            or not isinstance(row["coefficients"], list)
        ):
            raise Phase3BranchAwareFactorizationTargetError(
                f"target skeleton order changed at {expected['request_id']}"
            )
        coefficients = []
        previous = None
        epsilon_seen = set()
        for raw_coefficient in row["coefficients"]:
            coefficient = _exact_keys(
                raw_coefficient,
                (
                    "epsilon_order",
                    "log_power",
                    "component",
                    "coefficient_numerator",
                    "coefficient_denominator",
                ),
                f"coefficient skeleton {expected['request_id']}",
            )
            epsilon = coefficient["epsilon_order"]
            log_power = coefficient["log_power"]
            component = coefficient["component"]
            numerator = coefficient["coefficient_numerator"]
            denominator = coefficient["coefficient_denominator"]
            if (
                epsilon not in EPSILON_ORDERS
                or not isinstance(log_power, int)
                or isinstance(log_power, bool)
                or not 0 <= log_power <= 8
                or component not in {"one", "i"}
                or not isinstance(numerator, int)
                or isinstance(numerator, bool)
                or numerator == 0
                or not isinstance(denominator, int)
                or isinstance(denominator, bool)
                or denominator <= 0
            ):
                raise Phase3BranchAwareFactorizationTargetError(
                    f"invalid coefficient skeleton at {expected['request_id']}"
                )
            fraction = Fraction(numerator, denominator)
            if fraction.numerator != numerator or fraction.denominator != denominator:
                raise Phase3BranchAwareFactorizationTargetError(
                    f"noncanonical target rational at {expected['request_id']}"
                )
            key = (EPSILON_ORDERS.index(epsilon), log_power, component)
            if previous is not None and key <= previous:
                raise Phase3BranchAwareFactorizationTargetError(
                    f"target coefficient order changed at {expected['request_id']}"
                )
            coefficients.append(dict(coefficient))
            epsilon_seen.add(epsilon)
            previous = key
        if expected["forced_zero"]:
            if coefficients:
                raise Phase3BranchAwareFactorizationTargetError(
                    f"forced-zero target is nonzero at {expected['request_id']}"
                )
        elif epsilon_seen != set(EPSILON_ORDERS):
            raise Phase3BranchAwareFactorizationTargetError(
                f"epsilon coverage incomplete at {expected['request_id']}"
            )
        output.append(
            {
                "request_ordinal": expected["request_ordinal"],
                "request_id": expected["request_id"],
                "expected_target_kind": expected["expected_target_kind"],
                "coefficients": coefficients,
            }
        )
    return output


def limit_basis_atom_sha256(
    chart_hash: str, epsilon_order: int, log_power: int, component: str
) -> str:
    """Match the public atom constructor of the answer-blind chart producer."""

    _require_hash(chart_hash, "request chart")
    if (
        epsilon_order not in EPSILON_ORDERS
        or not isinstance(log_power, int)
        or isinstance(log_power, bool)
        or not 0 <= log_power <= 8
        or component not in {"one", "i"}
    ):
        raise Phase3BranchAwareFactorizationTargetError("invalid limit basis grading")
    return canonical_json_hash(
        {
            "basis": "tau_asymptotic_leading_log_atom_v1",
            "limit_chart_sha256": chart_hash,
            "epsilon_order": epsilon_order,
            "log_power": log_power,
            "Q_i_component": component,
        }
    )


def _make_target_family(
    spec: Mapping[str, Any],
    chart: Mapping[str, Any],
    freeze: Mapping[str, Any],
    chart_hashes: Sequence[str],
    skeletons: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    targets = []
    for expected, chart_hash, skeleton in zip(
        _expected_requests(), chart_hashes, skeletons
    ):
        terms = [
            {
                "epsilon_order": row["epsilon_order"],
                "log_power": row["log_power"],
                "limit_basis_atom_sha256": limit_basis_atom_sha256(
                    chart_hash,
                    row["epsilon_order"],
                    row["log_power"],
                    row["component"],
                ),
                "coefficient_numerator": row["coefficient_numerator"],
                "coefficient_denominator": row["coefficient_denominator"],
            }
            for row in skeleton["coefficients"]
        ]
        canonical = gate._canonical_limit_terms(terms, f"target {expected['request_id']}")
        records = gate._limit_term_records(canonical)
        targets.append(
            {
                "request_ordinal": expected["request_ordinal"],
                "request_id": expected["request_id"],
                "request_kind": expected["request_kind"],
                "profile_id": expected["profile_id"],
                "branch_family": expected["branch_family"],
                "leading_power": expected["leading_power"],
                "epsilon_orders": list(EPSILON_ORDERS),
                "expected_target_kind": expected["expected_target_kind"],
                "expected_leading_log_coefficients": records,
                "expected_leading_log_coefficients_sha256": canonical_json_hash(records),
                "physical_plus_i0_branch_aware": False,
                "branch_lineage_deferred": True,
            }
        )
    return make_artifact(
        artifact_type=TARGET_FAMILY_TYPE,
        spec_hash=spec["postfreeze_adapter_contract"][
            "target_artifact_spec_sha256"
        ],
        payload={
            "schema_version": 1,
            "status": "PHASE3_BRANCH_AWARE_FACTORIZATION_TARGET_FAMILY_REGISTERED",
            "prediction_freeze_sha256": freeze["content_hash"],
            "prediction_frozen_before_target_access": True,
            "target_read_count_before_prediction_freeze": 0,
            "authorized_primary_source_pdf_sha256s": [
                row["pdf_sha256"] for row in spec["primary_sources"]
            ],
            "ordered_targets": targets,
            "request_count": REQUEST_COUNT,
            "physical_plus_i0_branch_aware": False,
            "branch_lineage_deferred_to_physical_lineage_stage": True,
            "target_values_embedded_in_readiness": False,
            "authorized_postfreeze_target_read": True,
            "benchmark_target_read": False,
            "known_answer_provenance_consumed": False,
            "superseded_root_consumed": False,
        },
        upstream_hashes=[freeze["content_hash"]],
    )


def _complete_target_for_chart(
    spec: Mapping[str, Any],
    chart: Mapping[str, Any],
    closure: Mapping[str, Any] | None = None,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], list[str]]:
    """Internal prebinding primitive used after a registered chart exists."""

    chart_hashes = _validate_chart(spec, chart)
    freeze = _make_prediction_freeze(spec, chart, closure)
    skeletons, source_audit = _load_adapter_after_freeze(spec, freeze)
    target = _make_target_family(spec, chart, freeze, chart_hashes, skeletons)
    return target, freeze, source_audit, chart_hashes


def run_phase3_branch_aware_factorization_target_no_store(
    spec_path: Path = DEFAULT_SPEC_PATH,
    *,
    artifact_root: Path | None = None,
) -> dict[str, Any]:
    spec, raw_hash, science_hash = load_spec(spec_path)
    loaded_before = _loaded_target_modules()
    if loaded_before:
        raise Phase3BranchAwareFactorizationTargetError(
            f"target module loaded before prediction freeze: {loaded_before}"
        )
    readiness_result = _audit_readiness(spec)
    blockers = _blockers(spec)
    complete = not blockers
    expected_status = (
        BLOCKED_STATUS
        if not complete
        else (REGISTERED_STATUS if spec["status"] == REGISTERED_STATUS else BUILD_STATUS)
    )
    if spec["status"] != expected_status:
        raise Phase3BranchAwareFactorizationTargetError(
            "StageSpec status disagrees with live target readiness"
        )

    chart = None
    limit_input_closure = None
    freeze = None
    target = None
    source_audit = None
    if complete:
        chart = _read_canonical_artifact(
            spec["future_input_registry"]["limit_chart_basis"],
            LIMIT_CHART_TYPE,
            "limit chart",
        )
        chart_hashes = _validate_chart(spec, chart)
        limit_input_closure = _validate_limit_input_closure(spec, chart)
        freeze = _make_prediction_freeze(spec, chart, limit_input_closure)
        skeletons, source_audit = _load_adapter_after_freeze(spec, freeze)
        target = _make_target_family(
            spec, chart, freeze, chart_hashes, skeletons
        )
        if target["payload"]["prediction_freeze_sha256"] not in target[
            "upstream_hashes"
        ]:
            raise Phase3BranchAwareFactorizationTargetError(
                "target prediction-freeze DAG link missing"
            )

    loaded_after = _loaded_target_modules()
    if loaded_after:
        raise Phase3BranchAwareFactorizationTargetError(
            f"target module leaked during no-store execution: {loaded_after}"
        )
    root = artifact_root or _resolve_path(spec["formal_artifact_contract"]["artifact_root"])
    core = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": NO_STORE_STATUS if complete else BLOCKED_STATUS,
        "stage_spec_raw_sha256": raw_hash,
        "stage_spec_scientific_sha256": science_hash,
        "target_artifact_spec_sha256": spec["postfreeze_adapter_contract"][
            "target_artifact_spec_sha256"
        ],
        "readiness_no_store_sha256": readiness_result["no_store_success_root_sha256"],
        "ordered_blockers": blockers,
        "blocker_count": len(blockers),
        "limit_chart_basis_sha256": chart["content_hash"] if chart else None,
        "limit_input_ready_sha256": (
            limit_input_closure["ready"]["content_hash"] if limit_input_closure else None
        ),
        "limit_input_manifest_sha256": (
            limit_input_closure["manifest"]["content_hash"] if limit_input_closure else None
        ),
        "limit_input_clean_replay_sha256": (
            limit_input_closure["clean"]["content_hash"] if limit_input_closure else None
        ),
        "prediction_freeze_sha256": freeze["content_hash"] if freeze else None,
        "target_family_sha256": target["content_hash"] if target else None,
        "source_audit": source_audit,
        "target_payload": target["payload"] if target else None,
        "prediction_frozen_before_target_access": complete,
        "target_read_count_before_prediction_freeze": 0,
        "authorized_postfreeze_target_read_count": REQUEST_COUNT if complete else 0,
        "target_module_imported_before_freeze": False,
        "target_module_static_imported": False,
        "point_value_target_used": False,
        "benchmark_target_read": False,
        "known_answer_provenance_consumed": False,
        "superseded_root_consumed": False,
        "target_family_complete": complete,
        "physical_plus_i0_lineage_consumed": False,
        "branch_lineage_deferred": True,
        "current_build_authorized": bool(
            complete and spec["formal_promotion_registry"]["promotion_authorized"]
        ),
        "formal_write_count": 0,
        "persistent_artifact_count": 0,
        "artifact_root_absent": not root.exists(),
        "scientific_factorization_theorem_claimed": False,
        "scientific_full_numerator_certificate": False,
    }
    return {
        "ok": True,
        **core,
        "no_store_total_root_sha256": canonical_json_hash(core),
    }


def _make_formal_objects(
    spec: Mapping[str, Any], science_hash: str, run: Mapping[str, Any]
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if run.get("target_family_complete") is not True or run.get("blocker_count") != 0:
        raise Phase3BranchAwareFactorizationTargetError(
            "blocked run cannot build target family"
        )
    artifact_spec_hash = spec["postfreeze_adapter_contract"][
        "target_artifact_spec_sha256"
    ]
    freeze = make_artifact(
        artifact_type=FREEZE_TYPE,
        spec_hash=artifact_spec_hash,
        payload={
            "schema_version": 1,
            "status": "PHASE3_FACTORIZATION_PREDICTION_FROZEN_BEFORE_TARGET_ACCESS",
            "limit_chart_basis_sha256": run["limit_chart_basis_sha256"],
            "readiness_no_store_sha256": spec["frozen_readiness_contract"][
                "readiness_no_store_sha256"
            ],
            "adjacent_obligation_root_sha256": spec["frozen_readiness_contract"][
                "adjacent_obligation_root_sha256"
            ],
            "soft_obligation_root_sha256": spec["frozen_readiness_contract"][
                "soft_obligation_root_sha256"
            ],
            "normalization_scheme_root_sha256": spec["frozen_readiness_contract"][
                "normalization_scheme_root_sha256"
            ],
            "ordered_request_ids": spec["request_contract"]["ordered_request_ids"],
            "epsilon_orders": list(EPSILON_ORDERS),
            "scheme_profiles": list(SCHEME_PROFILES),
            "feynman_prescription": "+i0",
            "log_coordinate": "principal_Log_tau",
            "prediction_root_last": True,
            "prediction_frozen_before_target_access": True,
            "target_read_count_before_freeze": 0,
        },
    )
    if freeze["content_hash"] != run["prediction_freeze_sha256"]:
        raise Phase3BranchAwareFactorizationTargetError(
            "prediction freeze recomputation changed"
        )
    target = make_artifact(
        artifact_type=TARGET_FAMILY_TYPE,
        spec_hash=artifact_spec_hash,
        payload=run["target_payload"],
        upstream_hashes=[freeze["content_hash"]],
    )
    if target["content_hash"] != run["target_family_sha256"]:
        raise Phase3BranchAwareFactorizationTargetError(
            "target family recomputation changed"
        )
    contract = make_artifact(
        artifact_type=CONTRACT_TYPE,
        spec_hash=artifact_spec_hash,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": REGISTERED_STATUS,
            "stage_spec_scientific_sha256": science_hash,
            "primary_source_root_sha256": spec["frozen_readiness_contract"][
                "primary_source_root_sha256"
            ],
            "adjacent_obligation_root_sha256": spec["frozen_readiness_contract"][
                "adjacent_obligation_root_sha256"
            ],
            "soft_obligation_root_sha256": spec["frozen_readiness_contract"][
                "soft_obligation_root_sha256"
            ],
            "normalization_scheme_root_sha256": spec["frozen_readiness_contract"][
                "normalization_scheme_root_sha256"
            ],
            "limit_chart_basis_sha256": run["limit_chart_basis_sha256"],
            "limit_input_ready_sha256": run["limit_input_ready_sha256"],
            "limit_input_manifest_sha256": run["limit_input_manifest_sha256"],
            "limit_input_clean_replay_sha256": run[
                "limit_input_clean_replay_sha256"
            ],
            "request_count": REQUEST_COUNT,
            "adjacent_nonzero_MHV_count": 18,
            "adjacent_forced_zero_count": 2,
            "soft_target_count": SOFT_COUNT,
            "epsilon_orders": list(EPSILON_ORDERS),
            "scheme_profiles": list(SCHEME_PROFILES),
            "feynman_prescription": "+i0",
            "log_coordinate": "principal_Log_tau",
            "prediction_freeze_before_target_read": True,
            "physical_plus_i0_lineage_consumed": False,
            "branch_lineage_deferred": True,
            "point_value_target_used": False,
        },
    )
    source_audit = make_artifact(
        artifact_type=SOURCE_AUDIT_TYPE,
        spec_hash=artifact_spec_hash,
        payload={"schema_version": 1, "status": REGISTERED_STATUS, **run["source_audit"]},
        upstream_hashes=[freeze["content_hash"]],
    )
    ready = make_artifact(
        artifact_type=READY_TYPE,
        spec_hash=artifact_spec_hash,
        payload={
            "schema_version": 1,
            "status": REGISTERED_STATUS,
            "target_family_sha256": target["content_hash"],
            "prediction_freeze_sha256": freeze["content_hash"],
            "limit_chart_basis_sha256": run["limit_chart_basis_sha256"],
            "request_count": REQUEST_COUNT,
            "canonical_coefficient_record_count": sum(
                len(row["expected_leading_log_coefficients"])
                for row in target["payload"]["ordered_targets"]
            ),
            "prediction_frozen_before_first_target_read": True,
            "all_branch_sheet_scheme_normalization_bindings_verified": False,
            "branch_lineage_deferred_to_physical_lineage_stage": True,
            "hard_gate_private_payload_contract_compatible": True,
            "point_value_target_used": False,
            "known_answer_provenance_consumed": False,
            "superseded_root_consumed": False,
        },
        upstream_hashes=[
            contract["content_hash"],
            freeze["content_hash"],
            source_audit["content_hash"],
            target["content_hash"],
        ],
    )
    objects = [contract, freeze, source_audit, target, ready]
    members = {
        f"objects/{item['artifact_type']}/{item['content_hash']}.json": item
        for item in objects
    }
    manifest = make_bundle_manifest(
        members,
        spec_hash=artifact_spec_hash,
        root_hashes=[ready["content_hash"]],
    )
    return objects, manifest


def _formal_roots(
    objects: Sequence[Mapping[str, Any]], manifest: Mapping[str, Any]
) -> dict[str, str]:
    by_type = {item["artifact_type"]: item["content_hash"] for item in objects}
    return {
        "contract_sha256": by_type[CONTRACT_TYPE],
        "prediction_freeze_sha256": by_type[FREEZE_TYPE],
        "source_audit_sha256": by_type[SOURCE_AUDIT_TYPE],
        "target_family_sha256": by_type[TARGET_FAMILY_TYPE],
        "ready_sha256": by_type[READY_TYPE],
        "manifest_sha256": manifest["content_hash"],
    }


def _object_path(root: Path, artifact: Mapping[str, Any]) -> Path:
    return (
        root
        / "objects"
        / artifact["artifact_type"]
        / f"{artifact['content_hash']}.json"
    )


def _write_create_once(path: Path, artifact: Mapping[str, Any]) -> None:
    verify_artifact(artifact)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = canonical_json_bytes(artifact) + b"\n"
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    except FileExistsError as exc:
        raise Phase3BranchAwareFactorizationTargetError(
            f"create-once artifact already exists: {path}"
        ) from exc
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def _tree_files(root: Path) -> list[Path]:
    if root.is_symlink():
        raise Phase3BranchAwareFactorizationTargetError("artifact root is a symlink")
    if not root.exists():
        return []
    output = []
    for path in root.rglob("*"):
        if path.is_symlink():
            raise Phase3BranchAwareFactorizationTargetError(
                f"artifact tree symlink rejected: {path}"
            )
        if path.is_file():
            output.append(path)
        elif not path.is_dir():
            raise Phase3BranchAwareFactorizationTargetError(
                f"non-regular artifact entry rejected: {path}"
            )
    return sorted(output)


def _tree_snapshot(root: Path) -> tuple[tuple[str, str], ...]:
    return tuple(
        (path.relative_to(root).as_posix(), _sha256_file(path))
        for path in _tree_files(root)
    )


def _expected_build_paths(
    root: Path, objects: Sequence[Mapping[str, Any]]
) -> set[Path]:
    return {_object_path(root, item) for item in objects} | {root / "bundle.json"}


def _verify_formal_build(
    root: Path,
    objects: Sequence[Mapping[str, Any]],
    manifest: Mapping[str, Any],
    registry: Mapping[str, Any],
) -> None:
    expected_roots = _formal_roots(objects, manifest)
    if any(registry[key] != value for key, value in expected_roots.items()):
        raise Phase3BranchAwareFactorizationTargetError(
            "registered formal roots changed"
        )
    expected_paths = _expected_build_paths(root, objects)
    actual_paths = set(_tree_files(root))
    allowed_clean = None
    if registry["clean_replay_sha256"] != "DRAFT_PENDING_REPLAY":
        allowed_clean = root / "clean" / f"{registry['clean_replay_sha256']}.json"
        expected_paths.add(allowed_clean)
    if actual_paths != expected_paths:
        raise Phase3BranchAwareFactorizationTargetError(
            "formal recursive inventory changed"
        )
    for item in objects:
        path = _object_path(root, item)
        loaded = read_artifact(path, expected_content_hash=item["content_hash"])
        if path.read_bytes() != canonical_json_bytes(item) + b"\n" or loaded != item:
            raise Phase3BranchAwareFactorizationTargetError(
                f"formal object replacement detected: {item['artifact_type']}"
            )
    manifest_path = root / "bundle.json"
    loaded_manifest = read_artifact(
        manifest_path, expected_content_hash=manifest["content_hash"]
    )
    if manifest_path.read_bytes() != canonical_json_bytes(manifest) + b"\n":
        raise Phase3BranchAwareFactorizationTargetError("manifest bytes changed")
    if loaded_manifest != manifest:
        raise Phase3BranchAwareFactorizationTargetError("manifest replacement detected")
    verify_bundle_manifest(
        manifest_path,
        bundle_root=root,
        expected_manifest_hash=manifest["content_hash"],
    )


def build_phase3_branch_aware_factorization_target(
    spec_path: Path = DEFAULT_SPEC_PATH,
    *,
    artifact_root: Path | None = None,
) -> dict[str, Any]:
    spec, _raw, science_hash = load_spec(spec_path)
    if spec["status"] != BUILD_STATUS or not spec["formal_promotion_registry"][
        "promotion_authorized"
    ]:
        raise Phase3BranchAwareFactorizationTargetError(
            "formal target build is not authorized"
        )
    root = artifact_root or _resolve_path(spec["formal_artifact_contract"]["artifact_root"])
    if root.exists():
        raise Phase3BranchAwareFactorizationTargetError(
            "formal target root must be absent before build"
        )
    run = run_phase3_branch_aware_factorization_target_no_store(
        spec_path, artifact_root=root
    )
    objects, manifest = _make_formal_objects(spec, science_hash, run)
    write_order = []
    try:
        for item in objects:
            _write_create_once(_object_path(root, item), item)
            write_order.append(item["artifact_type"])
        _write_create_once(root / "bundle.json", manifest)
        write_order.append(BUNDLE_MANIFEST_TYPE)
    except BaseException:
        raise
    if set(_tree_files(root)) != _expected_build_paths(root, objects):
        raise Phase3BranchAwareFactorizationTargetError(
            "formal build inventory changed"
        )
    return {
        "ok": True,
        "status": BUILD_STATUS,
        **_formal_roots(objects, manifest),
        "artifact_root": str(root),
        "formal_write_count": 6,
        "persistent_artifact_count": 6,
        "write_order": write_order,
        "manifest_written_last": write_order[-1] == BUNDLE_MANIFEST_TYPE,
        "registered_public_replay_zero_write": False,
    }


def _make_clean_replay(
    spec: Mapping[str, Any],
    science_hash: str,
    run: Mapping[str, Any],
    manifest: Mapping[str, Any],
    ready: Mapping[str, Any],
) -> dict[str, Any]:
    stable_recompute_root = canonical_json_hash(
        {
            "stage_spec_scientific_sha256": science_hash,
            "prediction_freeze_sha256": run["prediction_freeze_sha256"],
            "target_family_sha256": run["target_family_sha256"],
            "limit_chart_basis_sha256": run["limit_chart_basis_sha256"],
            "limit_input_ready_sha256": run["limit_input_ready_sha256"],
            "limit_input_manifest_sha256": run["limit_input_manifest_sha256"],
            "limit_input_clean_replay_sha256": run[
                "limit_input_clean_replay_sha256"
            ],
            "source_audit": run["source_audit"],
        }
    )
    return make_artifact(
        artifact_type=CLEAN_TYPE,
        spec_hash=spec["postfreeze_adapter_contract"][
            "target_artifact_spec_sha256"
        ],
        payload={
            "schema_version": 1,
            "status": REGISTERED_STATUS,
            "stage_spec_scientific_sha256": science_hash,
            "manifest_sha256": manifest["content_hash"],
            "ready_sha256": ready["content_hash"],
            "target_family_sha256": run["target_family_sha256"],
            "fresh_chart_closure_and_adapter_reopened": True,
            "fresh_scientific_recompute_root_sha256": stable_recompute_root,
            "target_read_count_before_prediction_freeze": 0,
            "clean_replay_appended_last": True,
        },
        upstream_hashes=[manifest["content_hash"], ready["content_hash"]],
    )


def replay_phase3_branch_aware_factorization_target(
    spec_path: Path = DEFAULT_SPEC_PATH,
    *,
    artifact_root: Path | None = None,
) -> dict[str, Any]:
    spec, _raw, science_hash = load_spec(spec_path)
    registry = spec["formal_promotion_registry"]
    if spec["status"] != REGISTERED_STATUS or not registry[
        "formal_replay_authorized"
    ]:
        raise Phase3BranchAwareFactorizationTargetError(
            "formal target replay is not authorized"
        )
    root = artifact_root or _resolve_path(spec["formal_artifact_contract"]["artifact_root"])
    run = run_phase3_branch_aware_factorization_target_no_store(
        spec_path, artifact_root=root
    )
    objects, manifest = _make_formal_objects(spec, science_hash, run)
    _verify_formal_build(root, objects, manifest, registry)
    ready = next(item for item in objects if item["artifact_type"] == READY_TYPE)
    clean = _make_clean_replay(spec, science_hash, run, manifest, ready)
    if registry["clean_replay_sha256"] == "DRAFT_PENDING_REPLAY":
        clean_path = root / "clean" / f"{clean['content_hash']}.json"
        before = _tree_snapshot(root)
        _write_create_once(clean_path, clean)
        after = _tree_snapshot(root)
        if (
            len(after) != len(before) + 1
            or set(after) - set(before)
            != {
                (
                    clean_path.relative_to(root).as_posix(),
                    _sha256_file(clean_path),
                )
            }
        ):
            raise Phase3BranchAwareFactorizationTargetError(
                "fresh clean replay was not the terminal append"
            )
        return {
            "ok": True,
            "status": REGISTERED_STATUS,
            "clean_replay_sha256": clean["content_hash"],
            "formal_write_count": 1,
            "persistent_artifact_count": 7,
            "registered_public_replay_zero_write": False,
            "fresh_clean_replay_appended_last": True,
        }

    if clean["content_hash"] != registry["clean_replay_sha256"]:
        raise Phase3BranchAwareFactorizationTargetError(
            "registered clean replay root changed"
        )
    clean_path = root / "clean" / f"{clean['content_hash']}.json"
    before = _tree_snapshot(root)
    loaded = read_artifact(clean_path, expected_content_hash=clean["content_hash"])
    if clean_path.read_bytes() != canonical_json_bytes(clean) + b"\n" or loaded != clean:
        raise Phase3BranchAwareFactorizationTargetError(
            "clean replay replacement detected"
        )
    after = _tree_snapshot(root)
    if before != after or len(after) != 7:
        raise Phase3BranchAwareFactorizationTargetError(
            "registered public replay changed the formal tree"
        )
    return {
        "ok": True,
        "status": REGISTERED_STATUS,
        "clean_replay_sha256": clean["content_hash"],
        "formal_write_count": 0,
        "persistent_artifact_count": 7,
        "registered_public_replay_zero_write": True,
        "fresh_clean_replay_appended_last": True,
    }


def main(argv: Sequence[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(
        description="Build or replay the branch-aware factorization target family."
    )
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--artifact-root", type=Path, default=None)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--build-formal", action="store_true")
    mode.add_argument("--replay-formal", action="store_true")
    args = parser.parse_args(argv)
    if args.build_formal:
        result = build_phase3_branch_aware_factorization_target(
            args.spec, artifact_root=args.artifact_root
        )
    elif args.replay_formal:
        result = replay_phase3_branch_aware_factorization_target(
            args.spec, artifact_root=args.artifact_root
        )
    else:
        result = run_phase3_branch_aware_factorization_target_no_store(
            args.spec, artifact_root=args.artifact_root
        )
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


__all__ = [
    "ADAPTER_ID",
    "ADAPTER_MODULE",
    "BLOCKED_STATUS",
    "BUILD_STATUS",
    "CLEAN_TYPE",
    "CONTRACT_TYPE",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_SPEC_PATH",
    "EPSILON_ORDERS",
    "FREEZE_TYPE",
    "LIMIT_CHART_TYPE",
    "LIMIT_INPUT_CLEAN_TYPE",
    "LIMIT_INPUT_MANIFEST_TYPE",
    "LIMIT_INPUT_READY_TYPE",
    "NO_STORE_STATUS",
    "Phase3BranchAwareFactorizationTargetError",
    "READY_TYPE",
    "REGISTERED_STATUS",
    "REQUEST_COUNT",
    "SOURCE_AUDIT_TYPE",
    "STAGE_ID",
    "TARGET_FAMILY_TYPE",
    "_complete_target_for_chart",
    "_formal_roots",
    "_make_formal_objects",
    "_target_artifact_spec_material",
    "_tree_snapshot",
    "build_phase3_branch_aware_factorization_target",
    "limit_basis_atom_sha256",
    "load_spec",
    "main",
    "replay_phase3_branch_aware_factorization_target",
    "run_phase3_branch_aware_factorization_target_no_store",
]
