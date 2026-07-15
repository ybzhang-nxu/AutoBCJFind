"""Answer-blind producer for target-independent factorization inputs.

This stage is deliberately narrower than the adjacent/soft hard gate.  It
constructs the anti-holomorphic soft family, a dedicated tau-limit chart, and
a complete target-independent physical-branch witness family.  Target values,
prediction freezes, and target content hashes are neither inputs nor outputs.
This is the first node in the strict ``chart -> target -> lineage`` DAG.

The checked-in state is blocked.  A ``Phase3ExactHelicityFunction`` commits to
its exact terms but does not expose an evaluable expression, so exact H3/H4
limit-expansion witnesses are required before a chart can be produced.  The
stage never invents coefficients from commitment hashes and never performs a
singular endpoint substitution with an ordinary reducer.
"""

from __future__ import annotations

import ast
from copy import deepcopy
from fractions import Fraction
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import tempfile
from typing import Any, Mapping, Sequence

import yaml

from . import phase3_adjacent_factorization_hard_gate_production as gate
from . import phase3_h3_h4_four_point_splitting_target_readiness as readiness
from .artifact_dag import (
    BUNDLE_MANIFEST_TYPE,
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    read_artifact,
)


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = (
    ROOT / "specs/phase3_factorization_limit_input_family_production_5pt.yaml"
)
DEFAULT_ARTIFACT_ROOT = (
    ROOT / "artifacts/phase3-factorization-limit-input-family-production"
)

STAGE_ID = "5pt-phase3-factorization-limit-input-family-production-v2"
BLOCKED_STATUS = "BLOCKED_ON_EXACT_FUNCTION_AND_LIMIT_EXPANSION_ARTIFACTS"
BUILD_STATUS = "PHASE3_FACTORIZATION_LIMIT_INPUT_FAMILY_BUILD_AUTHORIZED"
REGISTERED_STATUS = "PHASE3_FACTORIZATION_LIMIT_INPUT_FAMILY_REGISTERED"
NO_STORE_READY_STATUS = "PHASE3_FACTORIZATION_LIMIT_INPUT_FAMILY_NO_STORE_VERIFIED"

EXACT_FUNCTION_TYPE = gate.EXACT_FUNCTION_TYPE
LIMIT_EXPANSION_TYPE = "Phase3ExactHelicityFunctionLimitExpansion"
ANTI_SOFT_TYPE = gate.ANTI_SOFT_TYPE
LIMIT_CHART_TYPE = gate.LIMIT_CHART_TYPE
BRANCH_WITNESS_TYPE = "Phase3FactorizationPhysicalBranchWitnessFamily"
READY_TYPE = "Phase3FactorizationLimitInputFamilyReady"
CLEAN_TYPE = "Phase3FactorizationLimitInputFamilyCleanReplay"
MANIFEST_TYPE = "Phase3FactorizationLimitInputFamilyManifest"

FUNCTION_IDS = gate.FUNCTION_IDS
EXPANSION_FUNCTION_IDS = ("H3", "H4")
REQUEST_COUNT = gate.REQUEST_COUNT
ADJACENT_COUNT = gate.ADJACENT_COUNT
SOFT_COUNT = gate.SOFT_COUNT
ANTI_COUNT = gate.SOFT_ANTI_HOLOMORPHIC_COUNT
HOLO_COUNT = gate.SOFT_HOLOMORPHIC_COUNT

FORBIDDEN_MODULES = (
    "autobcj_minireplay.phase3_h3_h4_four_point_splitting_postfreeze_target",
    "autobcj_minireplay.bdk_adjacent_mhv_target",
    "autobcj_minireplay.bdk_nonadjacent_mhv_target",
    "autobcj_minireplay.phase3_h1_h2_bdk_chart_target",
    "autobcj_minireplay.mhv_universal_pole_target",
)
FORBIDDEN_PATH_TOKENS = (
    "superseded",
    "known-answer",
    "known_answer",
    "benchmark",
    "legacy-target",
)

EXPECTED_SOURCE_PATHS = {
    "module_path": "src/autobcj_minireplay/phase3_factorization_limit_input_family_production.py",
    "script_path": "scripts/build_phase3_factorization_limit_input_family_production.py",
    "test_path": "tests/test_phase3_factorization_limit_input_family_production.py",
    "documentation_path": "docs/PHASE3_FACTORIZATION_LIMIT_INPUT_FAMILY_PRODUCTION.md",
    "artifact_dag_path": "src/autobcj_minireplay/artifact_dag.py",
    "adjacent_gate_module_path": "src/autobcj_minireplay/phase3_adjacent_factorization_hard_gate_production.py",
    "readiness_module_path": "src/autobcj_minireplay/phase3_h3_h4_four_point_splitting_target_readiness.py",
    "readiness_spec_path": "specs/phase3_h3_h4_four_point_splitting_target_readiness_5pt.yaml",
    "conventions_path": "specs/conventions_5pt.yaml",
    "kinematics_certificate_path": "artifacts/factorization-kinematics-family/certificates/KinematicsFamilyCertificate.json",
    "kinematics_bundle_path": "artifacts/factorization-kinematics-family/bundle.json",
    "kinematics_samples_path": "artifacts/factorization-kinematics-family/artifacts/exact_limit_kinematics_samples.json",
    "physical_path_certificate_path": "artifacts/phase3-h1-h4-physical-2to3-plus-i0-path/Phase3H1H4Physical2to3PlusI0Path/f57b6bb78cb70ea382ffdb8c4ba777be2c10d8a061c980fa46ff56af227e9465.json",
    "physical_path_clean_replay_path": "artifacts/phase3-h1-h4-physical-2to3-plus-i0-path/Phase3H1H4Physical2to3PlusI0PathCleanReplay/3a88b053aae27a0d3b2fe358275619ce0d337cc617a36d633925750b658db65c.json",
    "physical_gate_composition_path": "artifacts/phase3-h1-h4-validation-physical-gate-composition/Phase3H1H4ValidationPhysicalGateComposition/5d037e5b0a52f4764d7d1a93461da3b3fb0b6491da2b9585787eff07814289d8.json",
}


class Phase3FactorizationLimitInputError(RuntimeError):
    """A source, exact-input, branch, or formal invariant failed."""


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
            raise Phase3FactorizationLimitInputError(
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
        raise Phase3FactorizationLimitInputError(f"cannot read StageSpec {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise Phase3FactorizationLimitInputError("StageSpec must be a mapping")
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
        raise Phase3FactorizationLimitInputError(f"invalid {label} hash")
    return value


def _exact_keys(value: Any, expected: Sequence[str], label: str) -> Mapping[str, Any]:
    if len(expected) != len(set(expected)):
        raise Phase3FactorizationLimitInputError(f"{label} validator declares duplicate keys")
    if not isinstance(value, Mapping) or set(value) != set(expected):
        raise Phase3FactorizationLimitInputError(f"{label} keys changed")
    return value


def _resolve_path(value: Any) -> Path:
    path = Path(str(value))
    return path if path.is_absolute() else ROOT / path


def _reject_forbidden_path(path: Path, label: str) -> None:
    lowered = path.as_posix().lower()
    if any(token in lowered for token in FORBIDDEN_PATH_TOKENS):
        raise Phase3FactorizationLimitInputError(
            f"forbidden {label} provenance path: {path}"
        )


def _audit_imports(path: Path) -> None:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, SyntaxError) as exc:
        raise Phase3FactorizationLimitInputError(f"cannot audit imports in {path}") from exc
    imports: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if module:
                imports.add(module)
            imports.update(f"{module}.{alias.name}".strip(".") for alias in node.names)
    for forbidden in FORBIDDEN_MODULES:
        suffix = forbidden.rsplit(".", 1)[-1]
        if any(
            item == forbidden
            or item.startswith(forbidden + ".")
            or item == suffix
            or item.endswith("." + suffix)
            for item in imports
        ):
            raise Phase3FactorizationLimitInputError(
                f"forbidden target import in answer-blind producer: {forbidden}"
            )


def _scientific_spec_view(spec: Mapping[str, Any]) -> dict[str, Any]:
    view = deepcopy(dict(spec))
    view["status"] = "REGISTRATION_STATE_NORMALIZED"
    for key in tuple(view["source_pins"]):
        if key.endswith("_sha256"):
            view["source_pins"][key] = "SOURCE_PIN_NORMALIZED"
    for group in ("exact_function_roots", "exact_limit_expansions"):
        for row in view["future_input_registry"][group]:
            row["ready"] = False
            row["artifact_path"] = "INPUT_PATH_NORMALIZED"
    registry = view["formal_promotion_registry"]
    registry.update(
        {
            "promotion_authorized": False,
            "formal_replay_authorized": False,
            "anti_holomorphic_soft_family_sha256": "REGISTRATION_NORMALIZED",
            "limit_chart_basis_sha256": "REGISTRATION_NORMALIZED",
            "physical_branch_witness_family_sha256": "REGISTRATION_NORMALIZED",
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
            "exact_limit_expansion_count_ready": 0,
            "limit_chart_basis_ready": False,
            "physical_branch_witness_family_ready": False,
            "registered_formal_inputs": False,
            "persistent_artifact_count": 0,
        }
    )
    return view


def _validate_source_pins(value: Any) -> None:
    pins = _exact_keys(
        value,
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
            "adjacent_gate_module_path",
            "adjacent_gate_module_sha256",
            "readiness_module_path",
            "readiness_module_sha256",
            "readiness_spec_path",
            "readiness_spec_sha256",
            "conventions_path",
            "conventions_sha256",
            "kinematics_certificate_path",
            "kinematics_certificate_sha256",
            "kinematics_bundle_path",
            "kinematics_bundle_sha256",
            "kinematics_samples_path",
            "kinematics_samples_sha256",
            "physical_path_certificate_path",
            "physical_path_certificate_sha256",
            "physical_path_clean_replay_path",
            "physical_path_clean_replay_sha256",
            "physical_gate_composition_path",
            "physical_gate_composition_sha256",
        ),
        "source pins",
    )
    for path_key in sorted(key for key in pins if key.endswith("_path")):
        hash_key = path_key.removesuffix("_path") + "_sha256"
        expected_path = EXPECTED_SOURCE_PATHS[path_key]
        raw = pins[path_key]
        candidate = Path(str(raw))
        if (
            raw != expected_path
            or candidate.is_absolute()
            or ".." in candidate.parts
            or "__pycache__" in candidate.parts
            or candidate.suffix in {".pyc", ".pyo"}
        ):
            raise Phase3FactorizationLimitInputError(
                f"source pin path is not canonical: {path_key}"
            )
        path = (ROOT / candidate).resolve(strict=True)
        try:
            path.relative_to(ROOT.resolve())
        except ValueError as exc:
            raise Phase3FactorizationLimitInputError(
                f"source pin escaped repository: {path_key}"
            ) from exc
        expected = pins[hash_key]
        if expected != "DRAFT" and _sha256_file(path) != _require_hash(expected, hash_key):
            raise Phase3FactorizationLimitInputError(f"source pin changed: {path_key}")
        if path_key in {
            "module_path",
            "script_path",
            "test_path",
            "artifact_dag_path",
            "adjacent_gate_module_path",
            "readiness_module_path",
        }:
            if path.suffix != ".py":
                raise Phase3FactorizationLimitInputError("code pin must be .py source")
            _audit_imports(path)


def _validate_input_row(
    value: Any, expected_type: str, *, function_id: str | None = None
) -> None:
    expected = ("ready", "artifact_path", "artifact_sha256", "artifact_type")
    if function_id is not None:
        expected = ("function_ordinal", "function_id", *expected)
    row = _exact_keys(value, expected, f"input {function_id or expected_type}")
    if row["artifact_type"] != expected_type or not isinstance(row["ready"], bool):
        raise Phase3FactorizationLimitInputError("input type/readiness changed")
    if function_id is not None and row["function_id"] != function_id:
        raise Phase3FactorizationLimitInputError("function input order changed")
    if row["ready"]:
        _require_hash(row["artifact_sha256"], "ready input")
        _reject_forbidden_path(_resolve_path(row["artifact_path"]), "input")


def _validate_spec(spec: Mapping[str, Any]) -> None:
    _exact_keys(
        spec,
        (
            "schema_version",
            "stage_id",
            "status",
            "scope",
            "source_pins",
            "frozen_upstream_contract",
            "future_input_registry",
            "answer_blind_limit_contract",
            "formal_artifact_contract",
            "formal_promotion_registry",
            "claim_boundary",
        ),
        "top-level limit input StageSpec",
    )
    status = spec["status"]
    if (
        spec["schema_version"] != 1
        or spec["stage_id"] != STAGE_ID
        or status not in {BLOCKED_STATUS, BUILD_STATUS, REGISTERED_STATUS}
        or spec["scope"]
        != "target_independent_limit_chart_and_physical_branch_witness_family"
    ):
        raise Phase3FactorizationLimitInputError("stage identity changed")
    _validate_source_pins(spec["source_pins"])

    frozen = _exact_keys(
        spec["frozen_upstream_contract"],
        (
            "readiness_no_store_sha256",
            "adjacent_obligation_root_sha256",
            "soft_obligation_root_sha256",
            "kinematics_certificate_content_sha256",
            "kinematics_bundle_content_sha256",
            "kinematics_sample_manifest_content_sha256",
            "kinematics_family_count",
            "kinematics_profile_count",
            "physical_path_certificate_content_sha256",
            "physical_path_clean_replay_content_sha256",
            "physical_gate_composition_content_sha256",
            "physical_request_count",
            "kinematic_factor_path_count",
            "Gram_path_count",
        ),
        "frozen upstream contract",
    )
    for key, item in frozen.items():
        if key.endswith("_sha256"):
            _require_hash(item, key)
    if (
        frozen["kinematics_family_count"] != 15
        or frozen["kinematics_profile_count"] != 3
        or frozen["physical_request_count"] != 5
        or frozen["kinematic_factor_path_count"] != 75
        or frozen["Gram_path_count"] != 5
    ):
        raise Phase3FactorizationLimitInputError("frozen upstream counts changed")

    inputs = _exact_keys(
        spec["future_input_registry"],
        ("exact_function_roots", "exact_limit_expansions"),
        "future input registry",
    )
    functions = inputs["exact_function_roots"]
    if not isinstance(functions, list) or len(functions) != 4:
        raise Phase3FactorizationLimitInputError("exact function registry changed")
    for ordinal, (row, function_id) in enumerate(zip(functions, FUNCTION_IDS)):
        _validate_input_row(row, EXACT_FUNCTION_TYPE, function_id=function_id)
        if row["function_ordinal"] != ordinal:
            raise Phase3FactorizationLimitInputError("exact function ordinal changed")
    expansions = inputs["exact_limit_expansions"]
    if not isinstance(expansions, list) or len(expansions) != 2:
        raise Phase3FactorizationLimitInputError("limit expansion registry changed")
    for ordinal, (row, function_id) in enumerate(
        zip(expansions, EXPANSION_FUNCTION_IDS), start=2
    ):
        _validate_input_row(row, LIMIT_EXPANSION_TYPE, function_id=function_id)
        if row["function_ordinal"] != ordinal:
            raise Phase3FactorizationLimitInputError("limit expansion ordinal changed")
    contract = _exact_keys(
        spec["answer_blind_limit_contract"],
        (
            "request_count",
            "adjacent_request_count",
            "soft_request_count",
            "holomorphic_soft_family_count",
            "anti_holomorphic_soft_family_count",
            "epsilon_orders",
            "scheme_profiles",
            "tau_values_for_exact_kinematic_proof",
            "limit_coordinate",
            "tau_direction",
            "epsilon_then_limit_operation_order",
            "log_coordinate",
            "feynman_prescription",
            "invariant_log_rule",
            "coefficient_fields",
            "ordinary_reducer_direct_singular_substitution_forbidden",
            "finite_field_log_comparison_forbidden",
            "target_artifact_read_forbidden",
            "known_answer_read_forbidden",
            "superseded_root_read_forbidden",
        ),
        "answer-blind limit contract",
    )
    if (
        contract["request_count"] != 40
        or contract["adjacent_request_count"] != 20
        or contract["soft_request_count"] != 20
        or contract["holomorphic_soft_family_count"] != 12
        or contract["anti_holomorphic_soft_family_count"] != 8
        or contract["epsilon_orders"] != [-2, -1, 0]
        or contract["scheme_profiles"] != ["FDH", "HV"]
        or contract["tau_values_for_exact_kinematic_proof"]
        != ["1", "1/2", "1/3", "1/5", "0"]
        or contract["limit_coordinate"] != "tau_to_zero_plus"
        or contract["tau_direction"] != "positive_real"
        or contract["epsilon_then_limit_operation_order"]
        != "expand_epsilon_first_then_tau_to_zero_plus"
        or contract["log_coordinate"] != "principal_Log_tau"
        or contract["feynman_prescription"] != "+i0"
        or contract["invariant_log_rule"]
        != "Log((-s_ab(tau)-i0)/mu_R^2)=Log(tau)+Log((-s_ab(1)-i0)/mu_R^2)"
        or contract["coefficient_fields"] != ["Q", "Q(i)", "symbolic_limit_basis"]
        or any(
            contract[key] is not True
            for key in (
                "ordinary_reducer_direct_singular_substitution_forbidden",
                "finite_field_log_comparison_forbidden",
                "target_artifact_read_forbidden",
                "known_answer_read_forbidden",
                "superseded_root_read_forbidden",
            )
        )
    ):
        raise Phase3FactorizationLimitInputError("answer-blind limit contract changed")

    formal = _exact_keys(
        spec["formal_artifact_contract"],
        (
            "artifact_root",
            "ordered_artifact_types",
            "production_artifact_count",
            "content_addressed_create_once",
            "manifest_written_last",
            "clean_replay_separate_fresh_run_last",
            "registered_public_replay_zero_write",
            "recursive_inventory_exact",
        ),
        "formal artifact contract",
    )
    if (
        formal["artifact_root"]
        != "artifacts/phase3-factorization-limit-input-family-production"
        or formal["ordered_artifact_types"]
        != [
            ANTI_SOFT_TYPE,
            LIMIT_CHART_TYPE,
            BRANCH_WITNESS_TYPE,
            READY_TYPE,
            MANIFEST_TYPE,
            CLEAN_TYPE,
        ]
        or formal["production_artifact_count"] != 4
        or any(
            formal[key] is not True
            for key in (
                "content_addressed_create_once",
                "manifest_written_last",
                "clean_replay_separate_fresh_run_last",
                "registered_public_replay_zero_write",
                "recursive_inventory_exact",
            )
        )
    ):
        raise Phase3FactorizationLimitInputError("formal contract changed")

    registry = _exact_keys(
        spec["formal_promotion_registry"],
        (
            "promotion_authorized",
            "formal_replay_authorized",
            "anti_holomorphic_soft_family_sha256",
            "limit_chart_basis_sha256",
            "physical_branch_witness_family_sha256",
            "ready_sha256",
            "manifest_sha256",
            "clean_replay_sha256",
        ),
        "formal promotion registry",
    )
    if not isinstance(registry["promotion_authorized"], bool) or not isinstance(
        registry["formal_replay_authorized"], bool
    ):
        raise Phase3FactorizationLimitInputError("formal authorization changed")

    claim = _exact_keys(
        spec["claim_boundary"],
        (
            "status",
            "frozen_kinematics_15_families_verified",
            "physical_plus_i0_composition_and_path_verified",
            "spinor_conventions_bound",
            "exact_function_root_count_ready",
            "exact_limit_expansion_count_ready",
            "anti_holomorphic_soft_family_verified",
            "holomorphic_soft_family_count_bound",
            "complete_soft_family_count",
            "dedicated_tau_chart_definition_count",
            "limit_chart_basis_ready",
            "physical_branch_witness_family_ready",
            "ordinary_reducer_direct_singular_substitution_used",
            "finite_field_log_comparison_used",
            "target_artifact_read",
            "known_answer_read",
            "superseded_root_read",
            "registered_formal_inputs",
            "factorization_theorem_claimed",
            "scientific_full_numerator_certificate",
            "persistent_artifact_count",
        ),
        "claim boundary",
    )
    function_count = sum(bool(row["ready"]) for row in functions)
    expansion_count = sum(bool(row["ready"]) for row in expansions)
    all_ready = function_count == 4 and expansion_count == 2
    if (
        claim["status"] != status
        or claim["frozen_kinematics_15_families_verified"] is not True
        or claim["physical_plus_i0_composition_and_path_verified"] is not True
        or claim["spinor_conventions_bound"] is not True
        or claim["exact_function_root_count_ready"] != function_count
        or claim["exact_limit_expansion_count_ready"] != expansion_count
        or claim["anti_holomorphic_soft_family_verified"] is not True
        or claim["holomorphic_soft_family_count_bound"] != 12
        or claim["complete_soft_family_count"] != 20
        or claim["dedicated_tau_chart_definition_count"] != 40
        or any(
            claim[key] is not False
            for key in (
                "ordinary_reducer_direct_singular_substitution_used",
                "finite_field_log_comparison_used",
                "target_artifact_read",
                "known_answer_read",
                "superseded_root_read",
                "factorization_theorem_claimed",
                "scientific_full_numerator_certificate",
            )
        )
    ):
        raise Phase3FactorizationLimitInputError("claim boundary changed")
    if status == BLOCKED_STATUS:
        if (
            all_ready
            or claim["limit_chart_basis_ready"]
            or claim["physical_branch_witness_family_ready"]
            or claim["registered_formal_inputs"]
            or registry["promotion_authorized"]
            or registry["formal_replay_authorized"]
            or claim["persistent_artifact_count"] != 0
        ):
            raise Phase3FactorizationLimitInputError("blocked claim overreaches")
    elif status == BUILD_STATUS:
        if (
            not all_ready
            or not claim["limit_chart_basis_ready"]
            or not claim["physical_branch_witness_family_ready"]
            or claim["registered_formal_inputs"]
            or registry["promotion_authorized"] is not True
            or registry["formal_replay_authorized"]
            or claim["persistent_artifact_count"] != 0
        ):
            raise Phase3FactorizationLimitInputError("build authorization incomplete")
    else:
        if (
            not all_ready
            or not claim["limit_chart_basis_ready"]
            or not claim["physical_branch_witness_family_ready"]
            or not claim["registered_formal_inputs"]
            or registry["promotion_authorized"] is not True
            or registry["formal_replay_authorized"] is not True
            or claim["persistent_artifact_count"] != 6
        ):
            raise Phase3FactorizationLimitInputError("registered claim incomplete")
        for key in (
            "anti_holomorphic_soft_family_sha256",
            "limit_chart_basis_sha256",
            "physical_branch_witness_family_sha256",
            "ready_sha256",
            "manifest_sha256",
        ):
            _require_hash(registry[key], key)
        if registry["clean_replay_sha256"] != "DRAFT_PENDING_REPLAY":
            _require_hash(registry["clean_replay_sha256"], "clean replay")


def load_spec(spec_path: Path = DEFAULT_SPEC_PATH) -> tuple[dict[str, Any], str, str]:
    spec = _load_yaml_unique(spec_path)
    _validate_spec(spec)
    return spec, _sha256_file(spec_path), canonical_json_hash(_scientific_spec_view(spec))


def _read_artifact_canonical(
    path_value: Any,
    expected_hash: str,
    expected_type: str,
    label: str,
    *,
    require_canonical_bytes: bool = True,
) -> dict[str, Any]:
    raw_path = _resolve_path(path_value)
    if raw_path.is_symlink():
        raise Phase3FactorizationLimitInputError(f"{label} path is a symlink")
    path = raw_path.resolve(strict=True)
    _reject_forbidden_path(path, label)
    artifact = read_artifact(path, expected_content_hash=expected_hash)
    if artifact["artifact_type"] != expected_type:
        raise Phase3FactorizationLimitInputError(f"{label} artifact type changed")
    if require_canonical_bytes and path.read_bytes() != canonical_json_bytes(artifact) + b"\n":
        raise Phase3FactorizationLimitInputError(f"{label} bytes are noncanonical")
    return artifact


def _source_audit(spec: Mapping[str, Any], *, freeze_required: bool) -> list[dict[str, str]]:
    records = []
    for path_key in sorted(key for key in spec["source_pins"] if key.endswith("_path")):
        hash_key = path_key.removesuffix("_path") + "_sha256"
        path = _resolve_path(spec["source_pins"][path_key]).resolve(strict=True)
        actual = _sha256_file(path)
        expected = spec["source_pins"][hash_key]
        if freeze_required and expected == "DRAFT":
            raise Phase3FactorizationLimitInputError(f"unfrozen source pin: {path_key}")
        if expected != "DRAFT" and actual != expected:
            raise Phase3FactorizationLimitInputError(f"source pin changed: {path_key}")
        if path.suffix == ".py":
            _audit_imports(path)
        records.append({"path": str(path), "file_sha256": actual})
    return records


def _validate_conventions(spec: Mapping[str, Any]) -> dict[str, Any]:
    path = _resolve_path(spec["source_pins"]["conventions_path"])
    conventions = _load_yaml_unique(path)
    spinors = conventions.get("spinors", {})
    analytic = conventions.get("analytic_continuation", {})
    dimensional = conventions.get("dimensional_regularization", {})
    if (
        spinors.get("momentum_bispinor")
        != "k_{alpha dotalpha}=lambda_alpha tilde_lambda_dotalpha"
        or spinors.get("invariant_relation") != "<ij>[ji]=s_ij=2*k_i.k_j"
        or analytic.get("feynman_prescription") != "+i0 in every quadratic propagator"
        or analytic.get("logarithm_branch")
        != "principal Log, continued continuously from the Euclidean region"
        or dimensional.get("regulator") != "D=4-2*epsilon"
        or list(dimensional.get("schemes", {})) != ["FDH", "HV"]
    ):
        raise Phase3FactorizationLimitInputError("spinor/branch conventions changed")
    return {
        "conventions_file_sha256": _sha256_file(path),
        "momentum_bispinor": spinors["momentum_bispinor"],
        "invariant_relation": spinors["invariant_relation"],
        "feynman_prescription": "+i0",
        "principal_log_from_euclidean_region": True,
    }


def _validate_kinematics(spec: Mapping[str, Any]) -> dict[str, Any]:
    pins = spec["source_pins"]
    frozen = spec["frozen_upstream_contract"]
    certificate = _read_artifact_canonical(
        pins["kinematics_certificate_path"],
        frozen["kinematics_certificate_content_sha256"],
        "KinematicsFamilyCertificate",
        "kinematics certificate",
        require_canonical_bytes=False,
    )
    bundle = _read_artifact_canonical(
        pins["kinematics_bundle_path"],
        frozen["kinematics_bundle_content_sha256"],
        BUNDLE_MANIFEST_TYPE,
        "kinematics bundle",
        require_canonical_bytes=False,
    )
    samples = _read_artifact_canonical(
        pins["kinematics_samples_path"],
        frozen["kinematics_sample_manifest_content_sha256"],
        "ExactLimitKinematicsSampleManifest",
        "kinematics samples",
        require_canonical_bytes=False,
    )
    cp = certificate["payload"]
    sp = samples["payload"]
    members = bundle["payload"].get("members", [])
    member_hashes = [row.get("content_hash") for row in members]
    if (
        cp.get("status") != "EXACT_LIMIT_KINEMATICS_FAMILIES_VERIFIED_ANSWER_BLIND"
        or cp.get("family_count") != 15
        or cp.get("arithmetic_profile_count") != 3
        or cp.get("sample_manifest_content_hash") != samples["content_hash"]
        or cp.get("claim_boundary", {}).get("known_one_loop_answer_consumed") is not False
        or cp.get("claim_boundary", {}).get("benchmark_target_consumed") is not False
        or sp.get("family_count") != 15
        or sp.get("profile_count") != 3
        or sp.get("sample_count") != 225
        or sp.get("all_samples_passed") is not True
        or member_hashes != [
            samples["content_hash"],
            certificate["upstream_hashes"][1],
            certificate["content_hash"],
        ]
        or bundle["payload"].get("root_hashes") != [certificate["content_hash"]]
    ):
        raise Phase3FactorizationLimitInputError("frozen kinematics family contract failed")
    families = sp.get("families")
    profiles = sp.get("profiles")
    if not isinstance(families, list) or len(families) != 15:
        raise Phase3FactorizationLimitInputError("kinematics family inventory changed")
    if [row.get("family_kind") for row in families].count("soft_holomorphic") != 5:
        raise Phase3FactorizationLimitInputError("holomorphic soft family count changed")
    rational = [row for row in profiles if row.get("kind") == "rational"]
    if len(rational) != 1 or rational[0].get("profile_id") != "Q_exact_base_r1":
        raise Phase3FactorizationLimitInputError("rational kinematics profile changed")
    return {
        "certificate": certificate,
        "bundle": bundle,
        "samples": samples,
        "families": families,
        "rational_profile": rational[0],
    }


def _validate_physical_lineage(spec: Mapping[str, Any]) -> dict[str, Any]:
    pins = spec["source_pins"]
    frozen = spec["frozen_upstream_contract"]
    certificate = _read_artifact_canonical(
        pins["physical_path_certificate_path"],
        frozen["physical_path_certificate_content_sha256"],
        "Phase3H1H4Physical2to3PlusI0Path",
        "physical path certificate",
        require_canonical_bytes=False,
    )
    clean = _read_artifact_canonical(
        pins["physical_path_clean_replay_path"],
        frozen["physical_path_clean_replay_content_sha256"],
        "Phase3H1H4Physical2to3PlusI0PathCleanReplay",
        "physical path clean replay",
        require_canonical_bytes=False,
    )
    composition = _read_artifact_canonical(
        pins["physical_gate_composition_path"],
        frozen["physical_gate_composition_content_sha256"],
        "Phase3H1H4ValidationPhysicalGateComposition",
        "physical gate composition",
        require_canonical_bytes=False,
    )
    cp = certificate["payload"]
    rp = clean["payload"]
    gp = composition["payload"]
    if (
        cp.get("status") != "PHASE3_H1_H4_PHYSICAL_2TO3_PLUS_I0_PATH_CERTIFIED"
        or cp.get("physical_requests") != 5
        or cp.get("physical_materialized") != 5
        or cp.get("kinematic_factor_path_count") != 75
        or cp.get("Gram_path_count") != 5
        or cp.get("all_Re_Im_polynomial_gcds_degree_zero") is not True
        or cp.get("all_path_endpoints_nonzero") is not True
        or cp.get("continuous_parity_sqrt_sheet_pair_transport_certified") is not True
        or cp.get("claim_boundary", {}).get("plus_i0_path_gate_complete") is not True
        or cp.get("claim_boundary", {}).get("external_target_read") is not False
        or rp.get("certificate_sha256") != certificate["content_hash"]
        or rp.get("byte_identical_live_scientific_rebuild") is not True
        or rp.get("candidate_numerator_MI_Kira_or_external_target_read") is not False
        or gp.get("gate_decision", {}).get("physical_point_branch_gate") is not True
        or gp.get("claim_boundary", {}).get("external_target_read") is not False
        or gp.get("path_closure", {}).get("kinematic_factor_path_count") != 75
        or gp.get("path_closure", {}).get("Gram_path_count") != 5
        or gp.get("upstream_roots", {}).get("physical_certificate_sha256")
        != certificate["content_hash"]
        or gp.get("upstream_roots", {}).get("physical_clean_replay_sha256")
        != clean["content_hash"]
    ):
        raise Phase3FactorizationLimitInputError("physical +i0 lineage contract failed")
    return {"certificate": certificate, "clean": clean, "composition": composition}


def _fraction(value: Any) -> Fraction:
    if not isinstance(value, str):
        raise Phase3FactorizationLimitInputError("rational spinor coordinate is not a string")
    try:
        output = Fraction(value)
    except (ValueError, ZeroDivisionError) as exc:
        raise Phase3FactorizationLimitInputError("invalid rational spinor coordinate") from exc
    if str(output) != value:
        raise Phase3FactorizationLimitInputError("noncanonical rational spinor coordinate")
    return output


def _det(left: Sequence[Fraction], right: Sequence[Fraction]) -> Fraction:
    return left[0] * right[1] - left[1] * right[0]


def _outer(left: Sequence[Fraction], right: Sequence[Fraction]) -> tuple[Fraction, ...]:
    return (left[0] * right[0], left[0] * right[1], left[1] * right[0], left[1] * right[1])


def _anti_holomorphic_family_proof(
    spec: Mapping[str, Any], kinematics: Mapping[str, Any]
) -> dict[str, Any]:
    profile = kinematics["rational_profile"]
    lambdas = [tuple(_fraction(item) for item in row) for row in profile["base_lambdas"]]
    tildes = [tuple(_fraction(item) for item in row) for row in profile["base_tilde_lambdas"]]
    base_sum = tuple(sum(_outer(lam, tilde)[index] for lam, tilde in zip(lambdas, tildes)) for index in range(4))
    if base_sum != (Fraction(0),) * 4:
        raise Phase3FactorizationLimitInputError("rational base point is not conserved")
    soft_records = readiness.soft_obligation_audit()["records"]
    anti_records = [row for row in soft_records if row["helicity"] == -1]
    anti_ids = [
        row["obligation_id"] for row in soft_records if row["helicity"] == -1
    ]
    if [row["obligation_id"] for row in anti_records] != anti_ids or len(anti_records) != 8:
        raise Phase3FactorizationLimitInputError("anti-holomorphic request order changed")
    tau_values = [Fraction(value) for value in spec["answer_blind_limit_contract"]["tau_values_for_exact_kinematic_proof"]]
    records = []
    for ordinal, request in enumerate(anti_records):
        soft = request["soft_leg"] - 1
        recoil_a = (soft + 1) % 5
        recoil_b = (soft + 2) % 5
        denominator = _det(tildes[recoil_a], tildes[recoil_b])
        if denominator == 0:
            raise Phase3FactorizationLimitInputError("anti-soft recoil square bracket vanished")
        coefficient_a = _det(tildes[soft], tildes[recoil_b]) / denominator
        coefficient_b = _det(tildes[recoil_a], tildes[soft]) / denominator
        expansion_residual = tuple(
            tildes[soft][index]
            - coefficient_a * tildes[recoil_a][index]
            - coefficient_b * tildes[recoil_b][index]
            for index in range(2)
        )
        if expansion_residual != (Fraction(0), Fraction(0)):
            raise Phase3FactorizationLimitInputError("anti-soft Schouten expansion failed")
        sample_commitments = []
        for tau in tau_values:
            deformed_lambdas = [tuple(row) for row in lambdas]
            deformed_tildes = [tuple(row) for row in tildes]
            deformed_tildes[soft] = tuple(tau * value for value in tildes[soft])
            deformed_lambdas[recoil_a] = tuple(
                lambdas[recoil_a][index]
                + (1 - tau) * coefficient_a * lambdas[soft][index]
                for index in range(2)
            )
            deformed_lambdas[recoil_b] = tuple(
                lambdas[recoil_b][index]
                + (1 - tau) * coefficient_b * lambdas[soft][index]
                for index in range(2)
            )
            momenta = [_outer(left, right) for left, right in zip(deformed_lambdas, deformed_tildes)]
            conservation = tuple(sum(row[index] for row in momenta) for index in range(4))
            soft_scaling = tuple(
                momenta[soft][index] - tau * _outer(lambdas[soft], tildes[soft])[index]
                for index in range(4)
            )
            invariant_residuals = []
            for hard in range(5):
                if hard == soft:
                    continue
                live = _det(deformed_lambdas[soft], deformed_lambdas[hard]) * _det(
                    deformed_tildes[hard], deformed_tildes[soft]
                )
                base = _det(lambdas[soft], lambdas[hard]) * _det(
                    tildes[hard], tildes[soft]
                )
                invariant_residuals.append(live - tau * base)
            if conservation != (Fraction(0),) * 4 or soft_scaling != (Fraction(0),) * 4 or any(invariant_residuals):
                raise Phase3FactorizationLimitInputError("anti-soft exact kinematics failed")
            sample_commitments.append(
                canonical_json_hash(
                    {
                        "tau": str(tau),
                        "lambdas": [[str(item) for item in row] for row in deformed_lambdas],
                        "tilde_lambdas": [[str(item) for item in row] for row in deformed_tildes],
                        "massless_outer_product_representation": True,
                        "momentum_conservation_residual": ["0"] * 4,
                        "soft_momentum_scaling_residual": ["0"] * 4,
                        "soft_invariant_scaling_residual": ["0"] * 4,
                    }
                )
            )
        core = {
            "family_ordinal": ordinal,
            "request_id": request["obligation_id"],
            "profile_id": request["profile_id"],
            "soft_leg": request["soft_leg"],
            "helicity": -1,
            "family_branch": "anti_holomorphic_tilde_lambda_soft",
            "recoil_legs": [recoil_a + 1, recoil_b + 1],
            "coefficient_a": str(coefficient_a),
            "coefficient_b": str(coefficient_b),
            "sample_commitment_sha256s": sample_commitments,
            "exact_massless_outer_product": True,
            "exact_momentum_conservation": True,
            "exact_tau_soft_normalization": True,
        }
        records.append({**core, "family_record_sha256": canonical_json_hash(core)})
    return {
        "ordered_records": records,
        "anti_holomorphic_family_proof_sha256": canonical_json_hash(records),
        "family_count": len(records),
        "sample_count": len(records) * len(tau_values),
    }


def _holo_family_bindings(kinematics: Mapping[str, Any]) -> list[dict[str, Any]]:
    family_by_id = {row["family_id"]: row for row in kinematics["families"]}
    records = []
    for request in readiness.soft_obligation_audit()["records"]:
        if request["helicity"] != 1:
            continue
        family_id = f"soft_holomorphic_leg_{request['soft_leg']}"
        family = family_by_id.get(family_id)
        if (
            not isinstance(family, Mapping)
            or family.get("family_kind") != "soft_holomorphic"
            or family.get("branch") != "holomorphic_soft_positive_helicity"
            or family.get("leading_power_metadata", {}).get("first_candidate_amplitude_power") != -2
        ):
            raise Phase3FactorizationLimitInputError("holomorphic soft family binding failed")
        core = {
            "request_id": request["obligation_id"],
            "profile_id": request["profile_id"],
            "soft_leg": request["soft_leg"],
            "helicity": 1,
            "family_id": family_id,
            "family_branch": "holomorphic_lambda_soft",
            "kinematics_sample_manifest_sha256": kinematics["samples"]["content_hash"],
        }
        records.append({**core, "binding_sha256": canonical_json_hash(core)})
    if len(records) != 12:
        raise Phase3FactorizationLimitInputError("holomorphic soft binding count changed")
    return records


def _blockers(spec: Mapping[str, Any]) -> list[str]:
    inputs = spec["future_input_registry"]
    output = [
        f"{row['function_id']}_EXACT_FUNCTION_ROOT_PENDING"
        for row in inputs["exact_function_roots"]
        if not row["ready"]
    ]
    output.extend(
        f"{row['function_id']}_EXACT_LIMIT_EXPANSION_WITNESS_PENDING"
        for row in inputs["exact_limit_expansions"]
        if not row["ready"]
    )
    return output


def _read_exact_functions(spec: Mapping[str, Any]) -> list[dict[str, Any]]:
    registry = {"exact_function_roots": spec["future_input_registry"]["exact_function_roots"]}
    try:
        return gate._validate_exact_functions(registry)
    except gate.Phase3AdjacentFactorizationProductionError as exc:
        raise Phase3FactorizationLimitInputError(str(exc)) from exc


def _chart_definition(
    expected: Mapping[str, Any],
    adjacent_by_id: Mapping[str, Mapping[str, Any]],
    soft_by_id: Mapping[str, Mapping[str, Any]],
    kinematics: Mapping[str, Any],
    anti_by_id: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    request_id = expected["request_id"]
    if expected["request_kind"] == "adjacent":
        request = adjacent_by_id[request_id]
        family_id = f"adjacent_collinear_{request['ordered_pair'][0]}_{request['ordered_pair'][1]}"
        source_family_sha256 = canonical_json_hash(
            next(row for row in kinematics["families"] if row["family_id"] == family_id)
        )
    else:
        request = soft_by_id[request_id]
        if request["helicity"] == 1:
            family_id = f"soft_holomorphic_leg_{request['soft_leg']}"
            source_family_sha256 = canonical_json_hash(
                next(row for row in kinematics["families"] if row["family_id"] == family_id)
            )
        else:
            family_id = f"anti_holomorphic::{request_id}"
            source_family_sha256 = anti_by_id[request_id]["family_record_sha256"]
    core = {
        "schema_version": 1,
        "request_id": request_id,
        "request_kind": expected["request_kind"],
        "profile_id": expected["profile_id"],
        "family_id": family_id,
        "source_family_sha256": source_family_sha256,
        "branch_family": expected["branch_family"],
        "tau_direction": "positive_real",
        "leading_power": expected["leading_power"],
        "epsilon_orders": [-2, -1, 0],
        "epsilon_then_limit_operation_order": "expand_epsilon_first_then_tau_to_zero_plus",
        "log_coordinate": "principal_Log_tau",
        "coefficient_field": "Q_coefficients_over_Q_i_symbolic_limit_atoms",
    }
    return {**core, "limit_chart_sha256": canonical_json_hash(core)}


def _allowed_limit_atom(chart_hash: str, epsilon: int, log_power: int, component: str) -> str:
    return canonical_json_hash(
        {
            "basis": "tau_asymptotic_leading_log_atom_v1",
            "limit_chart_sha256": chart_hash,
            "epsilon_order": epsilon,
            "log_power": log_power,
            "Q_i_component": component,
        }
    )


def limit_basis_atom_sha256(
    chart_hash: str, epsilon_order: int, log_power: int, component: str = "one"
) -> str:
    """Public deterministic atom constructor for upstream exact witnesses."""
    if component not in {"one", "i"}:
        raise Phase3FactorizationLimitInputError("Q(i) component must be one or i")
    _require_hash(chart_hash, "limit chart")
    if epsilon_order not in {-2, -1, 0} or not isinstance(log_power, int) or not 0 <= log_power <= 8:
        raise Phase3FactorizationLimitInputError("invalid limit atom grading")
    return _allowed_limit_atom(chart_hash, epsilon_order, log_power, component)


def _validate_expansions(
    spec: Mapping[str, Any],
    functions: Sequence[Mapping[str, Any]],
    chart_definitions: Sequence[Mapping[str, Any]],
    physical_roots: Mapping[str, str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    roots = {row["function_id"]: row["content_sha256"] for row in functions}
    expected_all = gate._expected_requests()
    expected_by_id = {row["request_id"]: (ordinal, row) for ordinal, row in enumerate(expected_all)}
    chart_by_id = {row["request_id"]: row for row in chart_definitions}
    output_by_ordinal: dict[int, dict[str, Any]] = {}
    branch_by_ordinal: dict[int, dict[str, Any]] = {}
    for input_row in spec["future_input_registry"]["exact_limit_expansions"]:
        artifact = _read_artifact_canonical(
            input_row["artifact_path"], input_row["artifact_sha256"], LIMIT_EXPANSION_TYPE,
            f"{input_row['function_id']} exact limit expansion",
        )
        payload = _exact_keys(
            artifact["payload"],
            (
                "schema_version", "status", "function_ordinal", "function_id",
                "exact_function_sha256", "canonical_exact_function_terms_sha256",
                "ordered_extractions", "extraction_count", "epsilon_orders",
                "ordered_branch_witnesses", "branch_witness_count",
                "scheme_profiles", "dedicated_tau_chart_extraction",
                "asymptotic_expansion_before_endpoint",
                "physical_plus_i0_limit_transport_complete",
                "ordinary_reducer_direct_singular_substitution",
                "finite_field_log_comparison_used", "external_target_read",
                "benchmark_target_read", "known_answer_consumed", "superseded_root_consumed",
            ),
            "exact limit expansion payload",
        )
        function_id = input_row["function_id"]
        function = next(row for row in functions if row["function_id"] == function_id)
        if (
            payload["schema_version"] != 1
            or payload["status"] != "PHASE3_EXACT_HELICITY_LIMIT_EXPANSION_REGISTERED"
            or payload["function_ordinal"] != input_row["function_ordinal"]
            or payload["function_id"] != function_id
            or payload["exact_function_sha256"] != roots[function_id]
            or payload["canonical_exact_function_terms_sha256"]
            != function["canonical_exact_function_terms_sha256"]
            or payload["extraction_count"] != 20
            or payload["branch_witness_count"] != 20
            or payload["epsilon_orders"] != [-2, -1, 0]
            or payload["scheme_profiles"] != ["FDH", "HV"]
            or payload["dedicated_tau_chart_extraction"] is not True
            or payload["asymptotic_expansion_before_endpoint"] is not True
            or payload["physical_plus_i0_limit_transport_complete"] is not True
            or any(
                payload[key] is not False
                for key in (
                    "ordinary_reducer_direct_singular_substitution",
                    "finite_field_log_comparison_used",
                    "external_target_read",
                    "benchmark_target_read",
                    "known_answer_consumed",
                    "superseded_root_consumed",
                )
            )
            or not isinstance(payload["ordered_extractions"], list)
            or len(payload["ordered_extractions"]) != 20
            or not isinstance(payload["ordered_branch_witnesses"], list)
            or len(payload["ordered_branch_witnesses"]) != 20
            or roots[function_id] not in artifact["upstream_hashes"]
        ):
            raise Phase3FactorizationLimitInputError(f"{function_id} limit expansion contract failed")
        expected_ids = [
            row["request_id"] for row in expected_all if row["source_function_id"] == function_id
        ]
        if [row.get("request_id") for row in payload["ordered_extractions"]] != expected_ids:
            raise Phase3FactorizationLimitInputError(f"{function_id} extraction order changed")
        if [row.get("request_id") for row in payload["ordered_branch_witnesses"]] != expected_ids:
            raise Phase3FactorizationLimitInputError(f"{function_id} branch witness order changed")
        for extraction in payload["ordered_extractions"]:
            ordinal, expected = expected_by_id[extraction["request_id"]]
            required = (
                "request_ordinal", "request_id", "request_kind", "profile_id",
                "source_function_id", "source_function_sha256", "branch_family",
                "leading_power", "epsilon_orders", "candidate_leading_log_coefficients",
                "candidate_leading_log_coefficients_sha256", "limit_chart_sha256",
                "asymptotic_limit_basis_used", "ordinary_reducer_direct_singular_substitution",
            )
            _exact_keys(extraction, required, f"extraction {ordinal}")
            chart_hash = chart_by_id[expected["request_id"]]["limit_chart_sha256"]
            if (
                extraction["request_ordinal"] != ordinal
                or extraction["request_kind"] != expected["request_kind"]
                or extraction["profile_id"] != expected["profile_id"]
                or extraction["source_function_id"] != function_id
                or extraction["source_function_sha256"] != roots[function_id]
                or extraction["branch_family"] != expected["branch_family"]
                or extraction["leading_power"] != expected["leading_power"]
                or extraction["epsilon_orders"] != [-2, -1, 0]
                or extraction["limit_chart_sha256"] != chart_hash
                or extraction["asymptotic_limit_basis_used"] is not True
                or extraction["ordinary_reducer_direct_singular_substitution"] is not False
            ):
                raise Phase3FactorizationLimitInputError(f"extraction metadata failed at {expected['request_id']}")
            try:
                terms = gate._canonical_limit_terms(
                    extraction["candidate_leading_log_coefficients"],
                    f"candidate {expected['request_id']}",
                )
            except gate.Phase3AdjacentFactorizationProductionError as exc:
                raise Phase3FactorizationLimitInputError(str(exc)) from exc
            if canonical_json_hash(gate._limit_term_records(terms)) != extraction[
                "candidate_leading_log_coefficients_sha256"
            ]:
                raise Phase3FactorizationLimitInputError("limit coefficient commitment failed")
            if expected.get("forced_zero"):
                if terms:
                    raise Phase3FactorizationLimitInputError("forced-zero extraction is nonzero")
            elif not terms:
                raise Phase3FactorizationLimitInputError("nonzero extraction is vacuous")
            for epsilon, log_power, atom, _numerator, _denominator in terms:
                allowed = {
                    _allowed_limit_atom(chart_hash, epsilon, log_power, "one"),
                    _allowed_limit_atom(chart_hash, epsilon, log_power, "i"),
                }
                if atom not in allowed:
                    raise Phase3FactorizationLimitInputError(
                        f"limit atom is outside dedicated chart at {expected['request_id']}"
                    )
            output_by_ordinal[ordinal] = dict(extraction)
        for witness in payload["ordered_branch_witnesses"]:
            ordinal, expected = expected_by_id[witness["request_id"]]
            _exact_keys(
                witness,
                (
                    "request_ordinal", "request_id", "branch_family",
                    "limit_chart_sha256", "physical_path_certificate_sha256",
                    "physical_gate_composition_sha256",
                    "ordered_log_letter_proofs_sha256",
                    "exact_Q_i_polynomial_nonvanishing_proof",
                    "principal_log_transport_complete", "branch_crossing_count",
                    "finite_field_log_comparison_used",
                ),
                f"branch witness {ordinal}",
            )
            chart_hash = chart_by_id[expected["request_id"]]["limit_chart_sha256"]
            if (
                witness["request_ordinal"] != ordinal
                or witness["branch_family"] != expected["branch_family"]
                or witness["limit_chart_sha256"] != chart_hash
                or witness["physical_path_certificate_sha256"]
                != physical_roots["physical_path_certificate_sha256"]
                or witness["physical_gate_composition_sha256"]
                != physical_roots["physical_gate_composition_sha256"]
                or _require_hash(
                    witness["ordered_log_letter_proofs_sha256"], "log letter proof"
                )
                != witness["ordered_log_letter_proofs_sha256"]
                or witness["exact_Q_i_polynomial_nonvanishing_proof"] is not True
                or witness["principal_log_transport_complete"] is not True
                or witness["branch_crossing_count"] != 0
                or witness["finite_field_log_comparison_used"] is not False
            ):
                raise Phase3FactorizationLimitInputError(
                    f"physical +i0 branch witness failed at {expected['request_id']}"
                )
            branch_by_ordinal[ordinal] = dict(witness)
    if sorted(output_by_ordinal) != list(range(REQUEST_COUNT)):
        raise Phase3FactorizationLimitInputError("exact extraction coverage/order incomplete")
    if sorted(branch_by_ordinal) != list(range(REQUEST_COUNT)):
        raise Phase3FactorizationLimitInputError("physical branch witness coverage/order incomplete")
    return (
        [output_by_ordinal[index] for index in range(REQUEST_COUNT)],
        [branch_by_ordinal[index] for index in range(REQUEST_COUNT)],
    )


def _build_objects(
    spec: Mapping[str, Any], science_hash: str, run: Mapping[str, Any]
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if run.get("complete") is not True or run.get("blocker_count") != 0:
        raise Phase3FactorizationLimitInputError("blocked run cannot build formal inputs")
    kinematics = run["upstream_roots"]
    anti = make_artifact(
        artifact_type=ANTI_SOFT_TYPE,
        spec_hash=science_hash,
        payload={
            "schema_version": 1,
            "status": "PHASE3_ANTI_HOLOMORPHIC_SOFT_KINEMATICS_REGISTERED",
            "ordered_request_ids": run["ordered_anti_holomorphic_request_ids"],
            "kinematics_certificate_content_sha256": kinematics["kinematics_certificate_sha256"],
            "family_branch": "anti_holomorphic_tilde_lambda_soft",
            "exact_massless_momentum_conserving_family": True,
            "tau_to_zero_plus": True,
            "physical_plus_i0_compatible": True,
            "ordinary_reducer_singular_endpoint_substitution": False,
            "external_target_read": False,
            "benchmark_target_read": False,
            "known_answer_consumed": False,
            "superseded_root_consumed": False,
        },
        upstream_hashes=[
            kinematics["kinematics_certificate_sha256"],
            run["anti_holomorphic_family_proof_sha256"],
        ],
    )
    chart = make_artifact(
        artifact_type=LIMIT_CHART_TYPE,
        spec_hash=science_hash,
        payload={
            "schema_version": 1,
            "status": "PHASE3_FACTORIZATION_LIMIT_CHART_BASIS_REGISTERED",
            "readiness_no_store_sha256": kinematics["readiness_no_store_sha256"],
            "adjacent_obligation_root_sha256": kinematics["adjacent_obligation_root_sha256"],
            "soft_obligation_root_sha256": kinematics["soft_obligation_root_sha256"],
            "kinematics_certificate_content_sha256": kinematics["kinematics_certificate_sha256"],
            "ordered_exact_function_roots": run["ordered_exact_function_roots"],
            "anti_holomorphic_soft_family_sha256": anti["content_hash"],
            "ordered_extractions": run["ordered_extractions"],
            "request_count": 40,
            "dedicated_chart_limit_basis_used": True,
            "asymptotic_expansion_before_endpoint": True,
            "ordinary_reducer_direct_singular_substitution": False,
            "exact_rational_limit_coordinates": True,
            "external_target_read": False,
            "benchmark_target_read": False,
            "known_answer_consumed": False,
            "superseded_root_consumed": False,
        },
        upstream_hashes=[
            anti["content_hash"],
            *run["ordered_exact_function_roots"],
            *run["ordered_limit_expansion_roots"],
            kinematics["kinematics_sample_manifest_sha256"],
        ],
    )
    witness_records = []
    for ordinal, (expected, definition, witness) in enumerate(
        zip(
            gate._expected_requests(),
            run["ordered_chart_definitions"],
            run["ordered_branch_witnesses"],
        )
    ):
        witness_core = {
            "request_ordinal": ordinal,
            "request_id": expected["request_id"],
            "request_kind": expected["request_kind"],
            "profile_id": expected["profile_id"],
            "branch_family": expected["branch_family"],
            "limit_chart_sha256": definition["limit_chart_sha256"],
            "physical_path_certificate_sha256": kinematics["physical_path_certificate_sha256"],
            "physical_path_clean_replay_sha256": kinematics[
                "physical_path_clean_replay_sha256"
            ],
            "physical_gate_composition_sha256": kinematics["physical_gate_composition_sha256"],
            "ordered_log_letter_proofs_sha256": witness[
                "ordered_log_letter_proofs_sha256"
            ],
            "tau_direction": "positive_real",
            "feynman_prescription": "+i0",
            "log_coordinate": "principal_Log_tau",
            "principal_log_transport_rule": "Log(tau)+physical_sheet_anchor",
            "exact_Q_i_polynomial_nonvanishing_proof": True,
            "principal_log_transport_complete": True,
            "branch_crossing_count": 0,
            "finite_field_log_comparison_used": False,
        }
        witness_records.append(
            {**witness_core, "physical_branch_witness_record_sha256": canonical_json_hash(witness_core)}
        )
    branch_witness = make_artifact(
        artifact_type=BRANCH_WITNESS_TYPE,
        spec_hash=science_hash,
        payload={
            "schema_version": 1,
            "status": "PHASE3_FACTORIZATION_PHYSICAL_BRANCH_WITNESS_FAMILY_REGISTERED",
            "limit_chart_basis_sha256": chart["content_hash"],
            "ordered_physical_branch_witness_records": witness_records,
            "request_count": 40,
            "feynman_prescription": "+i0",
            "tau_direction": "positive_real",
            "log_coordinate": "principal_Log_tau",
            "epsilon_then_limit_operation_order": "expand_epsilon_first_then_tau_to_zero_plus",
            "target_independent": True,
            "all_records_recomputable_from_structured_upstreams": True,
            "branch_crossing_count": 0,
            "finite_field_log_comparison_used": False,
            "benchmark_target_read": False,
            "known_answer_provenance_consumed": False,
            "superseded_root_consumed": False,
        },
        upstream_hashes=[
            chart["content_hash"],
            kinematics["physical_path_certificate_sha256"],
            kinematics["physical_path_clean_replay_sha256"],
            kinematics["physical_gate_composition_sha256"],
        ],
    )
    ready = make_artifact(
        artifact_type=READY_TYPE,
        spec_hash=science_hash,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": REGISTERED_STATUS,
            "anti_holomorphic_soft_family_sha256": anti["content_hash"],
            "limit_chart_basis_sha256": chart["content_hash"],
            "physical_branch_witness_family_sha256": branch_witness["content_hash"],
            "request_count": 40,
            "physical_branch_witness_record_count": 40,
            "target_family_consumed": False,
            "prediction_freeze_consumed": False,
            "all_upstream_artifacts_structurally_verified": True,
        },
        upstream_hashes=[
            anti["content_hash"],
            chart["content_hash"],
            branch_witness["content_hash"],
        ],
    )
    objects = [anti, chart, branch_witness, ready]
    manifest = make_artifact(
        artifact_type=MANIFEST_TYPE,
        spec_hash=science_hash,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": REGISTERED_STATUS,
            "ordered_members": [
                {
                    "artifact_type": artifact["artifact_type"],
                    "content_hash": artifact["content_hash"],
                    "path": f"{artifact['artifact_type']}/{artifact['content_hash']}.json",
                }
                for artifact in objects
            ],
            "root_sha256": ready["content_hash"],
            "external_upstream_root_commitment_sha256": canonical_json_hash(
                sorted(
                    {
                        upstream
                        for artifact in objects
                        for upstream in artifact["upstream_hashes"]
                        if upstream not in {item["content_hash"] for item in objects}
                    }
                )
            ),
            "production_artifact_count": 4,
            "manifest_written_last": True,
            "target_artifact_read": False,
        },
        upstream_hashes=[artifact["content_hash"] for artifact in objects],
    )
    return objects, manifest


def _formal_roots(objects: Sequence[Mapping[str, Any]], manifest: Mapping[str, Any]) -> dict[str, str]:
    return {
        "anti_holomorphic_soft_family_sha256": objects[0]["content_hash"],
        "limit_chart_basis_sha256": objects[1]["content_hash"],
        "physical_branch_witness_family_sha256": objects[2]["content_hash"],
        "ready_sha256": objects[3]["content_hash"],
        "manifest_sha256": manifest["content_hash"],
    }


def _artifact_path(root: Path, artifact: Mapping[str, Any]) -> Path:
    return root / artifact["artifact_type"] / f"{artifact['content_hash']}.json"


def _atomic_create_once(path: Path, encoded: bytes) -> bool:
    if path.is_symlink():
        raise Phase3FactorizationLimitInputError(f"artifact path is a symlink: {path}")
    if path.exists():
        if not path.is_file() or path.read_bytes() != encoded:
            raise Phase3FactorizationLimitInputError(f"create-once conflict: {path}")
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
                raise Phase3FactorizationLimitInputError(f"create-once conflict: {path}")
            return False
    finally:
        temporary.unlink(missing_ok=True)


def _inventory(root: Path) -> tuple[str, ...]:
    if not root.exists():
        return ()
    if root.is_symlink() or not root.is_dir():
        raise Phase3FactorizationLimitInputError("artifact root is not a directory")
    allowed = {
        ANTI_SOFT_TYPE,
        LIMIT_CHART_TYPE,
        BRANCH_WITNESS_TYPE,
        READY_TYPE,
        MANIFEST_TYPE,
        CLEAN_TYPE,
    }
    files = []
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise Phase3FactorizationLimitInputError(f"artifact inventory contains symlink: {path}")
        if path.is_file():
            relative = path.relative_to(root).as_posix()
            if path.parent.name not in allowed or path.suffix != ".json":
                raise Phase3FactorizationLimitInputError(f"unexpected artifact path: {relative}")
            files.append(relative)
        elif not path.is_dir():
            raise Phase3FactorizationLimitInputError("non-regular artifact inventory entry")
    return tuple(files)


def _snapshot_paths(spec: Mapping[str, Any], spec_path: Path) -> tuple[Path, ...]:
    paths = {
        _resolve_path(value).resolve(strict=True)
        for key, value in spec["source_pins"].items()
        if key.endswith("_path")
    }
    paths.add(spec_path.resolve(strict=True))
    for key in ("exact_function_roots", "exact_limit_expansions"):
        for row in spec["future_input_registry"][key]:
            if row["ready"]:
                paths.add(_resolve_path(row["artifact_path"]).resolve(strict=True))
    return tuple(sorted(paths))


def _snapshot(spec: Mapping[str, Any], spec_path: Path, science_hash: str) -> tuple[tuple[Any, ...], ...]:
    output = []
    active = spec_path.resolve(strict=True)
    for path in _snapshot_paths(spec, spec_path):
        if path == active:
            output.append((str(path), "scientific_spec_sha256", science_hash))
        else:
            output.append((str(path), path.stat().st_size, _sha256_file(path)))
    return tuple(output)


def run_phase3_factorization_limit_inputs_no_store(
    spec_path: Path = DEFAULT_SPEC_PATH,
) -> dict[str, Any]:
    spec, raw_hash, science_hash = load_spec(spec_path)
    before = _snapshot(spec, spec_path, science_hash)
    loaded_before = sorted(set(sys.modules).intersection(FORBIDDEN_MODULES))
    if loaded_before:
        raise Phase3FactorizationLimitInputError(
            f"forbidden target module loaded before answer-blind audit: {loaded_before}"
        )
    source_records = _source_audit(spec, freeze_required=spec["status"] != BLOCKED_STATUS)
    conventions = _validate_conventions(spec)
    kinematics = _validate_kinematics(spec)
    physical = _validate_physical_lineage(spec)
    anti_proof = _anti_holomorphic_family_proof(spec, kinematics)
    holo_bindings = _holo_family_bindings(kinematics)
    adjacent_records = readiness.adjacent_obligation_audit()["records"]
    soft_records = readiness.soft_obligation_audit()["records"]
    adjacent_by_id = {row["obligation_id"]: row for row in adjacent_records}
    soft_by_id = {row["obligation_id"]: row for row in soft_records}
    anti_by_id = {row["request_id"]: row for row in anti_proof["ordered_records"]}
    chart_definitions = [
        _chart_definition(row, adjacent_by_id, soft_by_id, kinematics, anti_by_id)
        for row in gate._expected_requests()
    ]
    blockers = _blockers(spec)
    complete = not blockers
    if (spec["status"] == BLOCKED_STATUS) == complete:
        raise Phase3FactorizationLimitInputError("StageSpec status disagrees with live readiness")
    functions = None
    extractions = None
    branch_witnesses = None
    expansion_roots = None
    if complete:
        functions = _read_exact_functions(spec)
        extractions, branch_witnesses = _validate_expansions(
            spec,
            functions,
            chart_definitions,
            {
                "physical_path_certificate_sha256": physical["certificate"]["content_hash"],
                "physical_gate_composition_sha256": physical["composition"]["content_hash"],
            },
        )
        expansion_roots = [
            row["artifact_sha256"]
            for row in spec["future_input_registry"]["exact_limit_expansions"]
        ]
    after = _snapshot(spec, spec_path, science_hash)
    if before != after:
        raise Phase3FactorizationLimitInputError("answer-blind production inputs changed")
    loaded_after = sorted(set(sys.modules).intersection(FORBIDDEN_MODULES))
    if loaded_after:
        raise Phase3FactorizationLimitInputError(
            f"forbidden target module loaded during answer-blind production: {loaded_after}"
        )
    frozen = spec["frozen_upstream_contract"]
    core = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": NO_STORE_READY_STATUS if complete else BLOCKED_STATUS,
        "stage_spec_scientific_sha256": science_hash,
        "source_pin_records_sha256": canonical_json_hash(source_records),
        "input_snapshot_sha256": canonical_json_hash([list(row) for row in before]),
        "ordered_blockers": blockers,
        "blocker_count": len(blockers),
        "complete": complete,
        "spinor_convention_binding": conventions,
        "upstream_roots": {
            "readiness_no_store_sha256": frozen["readiness_no_store_sha256"],
            "adjacent_obligation_root_sha256": frozen["adjacent_obligation_root_sha256"],
            "soft_obligation_root_sha256": frozen["soft_obligation_root_sha256"],
            "kinematics_certificate_sha256": kinematics["certificate"]["content_hash"],
            "kinematics_bundle_sha256": kinematics["bundle"]["content_hash"],
            "kinematics_sample_manifest_sha256": kinematics["samples"]["content_hash"],
            "physical_path_certificate_sha256": physical["certificate"]["content_hash"],
            "physical_path_clean_replay_sha256": physical["clean"]["content_hash"],
            "physical_gate_composition_sha256": physical["composition"]["content_hash"],
        },
        "anti_holomorphic_family_proof_sha256": anti_proof[
            "anti_holomorphic_family_proof_sha256"
        ],
        "ordered_anti_holomorphic_request_ids": [
            row["request_id"] for row in anti_proof["ordered_records"]
        ],
        "anti_holomorphic_family_count": anti_proof["family_count"],
        "anti_holomorphic_exact_sample_count": anti_proof["sample_count"],
        "holomorphic_soft_family_binding_sha256": canonical_json_hash(holo_bindings),
        "holomorphic_soft_family_count": len(holo_bindings),
        "complete_soft_family_count": anti_proof["family_count"] + len(holo_bindings),
        "dedicated_tau_chart_definition_count": len(chart_definitions),
        "ordered_exact_function_roots": (
            [row["content_sha256"] for row in functions] if functions is not None else None
        ),
        "ordered_limit_expansion_roots": expansion_roots,
        "ordered_chart_definitions": chart_definitions,
        "ordered_extractions": extractions,
        "ordered_branch_witnesses": branch_witnesses,
        "target_artifact_read": False,
        "known_answer_read": False,
        "superseded_root_read": False,
        "ordinary_reducer_direct_singular_substitution_used": False,
        "finite_field_log_comparison_used": False,
        "formal_write_count": 0,
        "persistent_artifact_count": 0,
        "factorization_theorem_claimed": False,
        "scientific_full_numerator_certificate": False,
    }
    return {
        "ok": True,
        **core,
        "stage_spec_raw_sha256": raw_hash,
        "no_store_total_root_sha256": canonical_json_hash(core),
    }


def build_phase3_factorization_limit_inputs(
    spec_path: Path = DEFAULT_SPEC_PATH,
    *,
    artifact_root: Path = DEFAULT_ARTIFACT_ROOT,
) -> dict[str, Any]:
    spec, _raw_hash, science_hash = load_spec(spec_path)
    if spec["status"] != BUILD_STATUS or spec["formal_promotion_registry"]["promotion_authorized"] is not True:
        raise Phase3FactorizationLimitInputError("formal build is not authorized")
    if _inventory(artifact_root):
        raise Phase3FactorizationLimitInputError("formal build requires an empty artifact root")
    run = run_phase3_factorization_limit_inputs_no_store(spec_path)
    objects, manifest = _build_objects(spec, science_hash, run)
    writes = 0
    written = []
    for artifact in objects:
        path = _artifact_path(artifact_root, artifact)
        writes += int(_atomic_create_once(path, canonical_json_bytes(artifact) + b"\n"))
        written.append(path.relative_to(artifact_root).as_posix())
    manifest_path = _artifact_path(artifact_root, manifest)
    writes += int(_atomic_create_once(manifest_path, canonical_json_bytes(manifest) + b"\n"))
    written.append(manifest_path.relative_to(artifact_root).as_posix())
    inventory = _inventory(artifact_root)
    if inventory != tuple(sorted(written)) or writes != 5:
        raise Phase3FactorizationLimitInputError("formal build inventory/write count failed")
    return {
        "ok": True,
        "status": "PHASE3_FACTORIZATION_LIMIT_INPUT_FAMILY_FORMAL_BUILD_COMPLETE",
        **_formal_roots(objects, manifest),
        "formal_write_count": writes,
        "persistent_artifact_count": len(inventory),
        "manifest_written_last": True,
        "target_artifact_read": False,
    }


def replay_phase3_factorization_limit_inputs(
    spec_path: Path = DEFAULT_SPEC_PATH,
    *,
    artifact_root: Path = DEFAULT_ARTIFACT_ROOT,
) -> dict[str, Any]:
    spec, _raw_hash, science_hash = load_spec(spec_path)
    if spec["status"] != REGISTERED_STATUS or spec["formal_promotion_registry"]["formal_replay_authorized"] is not True:
        raise Phase3FactorizationLimitInputError("formal replay is not authorized")
    run = run_phase3_factorization_limit_inputs_no_store(spec_path)
    objects, manifest = _build_objects(spec, science_hash, run)
    expected_roots = _formal_roots(objects, manifest)
    registry = spec["formal_promotion_registry"]
    if any(registry[key] != value for key, value in expected_roots.items()):
        raise Phase3FactorizationLimitInputError("registered formal root changed")
    expected_paths = [_artifact_path(artifact_root, artifact) for artifact in [*objects, manifest]]
    for path, artifact in zip(expected_paths, [*objects, manifest]):
        if path.is_symlink() or not path.is_file() or path.read_bytes() != canonical_json_bytes(artifact) + b"\n":
            raise Phase3FactorizationLimitInputError(f"registered artifact changed: {path}")
    clean = make_artifact(
        artifact_type=CLEAN_TYPE,
        spec_hash=science_hash,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": REGISTERED_STATUS,
            **expected_roots,
            "byte_identical_live_scientific_rebuild": True,
            "manifest_was_already_present": True,
            "target_artifact_read": False,
            "ordinary_reducer_direct_singular_substitution_used": False,
            "finite_field_log_comparison_used": False,
            "formal_write_count_before_clean": 0,
        },
        upstream_hashes=[manifest["content_hash"], objects[3]["content_hash"]],
    )
    clean_path = _artifact_path(artifact_root, clean)
    clean_registered = registry["clean_replay_sha256"]
    if clean_registered not in {"DRAFT_PENDING_REPLAY", clean["content_hash"]}:
        raise Phase3FactorizationLimitInputError("registered clean replay root changed")
    wrote = _atomic_create_once(clean_path, canonical_json_bytes(clean) + b"\n")
    inventory = _inventory(artifact_root)
    expected_inventory = tuple(
        sorted([path.relative_to(artifact_root).as_posix() for path in expected_paths] + [clean_path.relative_to(artifact_root).as_posix()])
    )
    if inventory != expected_inventory:
        raise Phase3FactorizationLimitInputError("replay inventory changed")
    if clean_registered == clean["content_hash"] and wrote:
        raise Phase3FactorizationLimitInputError("registered public replay wrote unexpectedly")
    return {
        "ok": True,
        "status": "PHASE3_FACTORIZATION_LIMIT_INPUT_FAMILY_CLEAN_REPLAY_VERIFIED",
        **expected_roots,
        "clean_replay_sha256": clean["content_hash"],
        "formal_write_count": int(wrote),
        "persistent_artifact_count": len(inventory),
        "registered_public_replay_zero_write": clean_registered == clean["content_hash"] and not wrote,
        "target_artifact_read": False,
    }


def main(argv: Sequence[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--artifact-root", type=Path, default=DEFAULT_ARTIFACT_ROOT)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--build-formal", action="store_true")
    mode.add_argument("--replay-formal", action="store_true")
    arguments = parser.parse_args(argv)
    if arguments.build_formal:
        result = build_phase3_factorization_limit_inputs(
            arguments.spec, artifact_root=arguments.artifact_root
        )
    elif arguments.replay_formal:
        result = replay_phase3_factorization_limit_inputs(
            arguments.spec, artifact_root=arguments.artifact_root
        )
    else:
        result = run_phase3_factorization_limit_inputs_no_store(arguments.spec)
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
