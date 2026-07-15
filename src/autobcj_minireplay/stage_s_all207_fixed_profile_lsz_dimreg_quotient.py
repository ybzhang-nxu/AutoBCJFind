"""Close the 207 Stage-S residual directions in one fixed-profile quotient.

The execution order is part of the scientific contract.  The formal Stage-A
batch, its clean replay, and all 207 direction-map artifacts are opened and
validated first.  Only after their independently reconstructed exponent union
is frozen may this module open DynamicKira.  The resulting 296 rows require
three simultaneous witnesses: a literal zero in the raw Kira rules, empty
same-D and shifted rows in the normalized table, and an independent scaleless
theorem derived from the live canonical routes.

The direct-row proof is then composed with the frozen P_LSZ certificate for
the zero-tree support.  This proves only the pinned all-plus GF(1000273)
profile in the stated LSZ plus dimensional-regularization quotient.  It does
not use a nonzero GF(1000033) coefficient, perform cross-prime arithmetic, or
make a generic-helicity/full-numerator claim.
"""

from __future__ import annotations

import ast
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import tempfile
from typing import Any, Mapping, Sequence

import yaml

from .artifact_dag import (
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    read_artifact,
    verify_artifact,
    verify_bundle_manifest,
)


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = (
    ROOT / "specs/stage_s_all207_fixed_profile_lsz_dimreg_quotient_5pt.yaml"
)
DEFAULT_ARTIFACT_ROOT = (
    ROOT / "artifacts/stage-s-all207-fixed-profile-lsz-dimreg-quotient"
)
DEFAULT_STAGE_A_ARTIFACT_ROOT = (
    ROOT / "artifacts/stage-s-all207-direct-scalar-map-batch"
)
DEFAULT_LSZ_ARTIFACT_ROOT = ROOT / "artifacts/stage-s-lsz-zero-tree-projection"
DEFAULT_DYNAMIC_KIRA_ARTIFACT_ROOT = ROOT / "artifacts"

STAGE_ID = "5pt-stage-s-all207-fixed-profile-lsz-dimreg-quotient-v1"
STATUS = "S_ALL207_FIXED_ALL_PLUS_LSZ_DIMREG_QUOTIENT_ZERO_GENERIC_PROFILES_PENDING"

MAP_AUDIT_TYPE = "StageSAll207FormalMapConsumptionAudit"
KIRA_WITNESS_TYPE = "StageSAll207DynamicKira296ZeroWitness"
ROUTE_WITNESS_TYPE = "StageSAll207CanonicalRoute296ScalelessWitness"
DIRECTION_QUOTIENT_TYPE = "StageSAll207FixedProfileDirectionQuotient"
BLOCKER_TYPE = "StageSAll207GenericProfileExtensionBlocker"
CERTIFICATE_TYPE = "StageSAll207FixedProfileLSZDimregQuotientCertificate"
CLEAN_REPLAY_TYPE = "StageSAll207FixedProfileLSZDimregQuotientCleanReplay"

STRICT_ENVELOPE_KEYS = {
    "schema_version",
    "artifact_type",
    "spec_hash",
    "payload",
    "upstream_hashes",
    "content_hash",
}
_HASH_RE = re.compile(r"[0-9a-f]{64}\Z")
_KIRA_HEAD_RE = re.compile(
    r"pentagon_adjacent_5pt\[(?P<indices>[+-]?\d+(?:\s*,\s*[+-]?\d+){4})\]\s*->"
)
_KIRA_TARGET_RE = re.compile(
    r"pentagon_adjacent_5pt\[(?P<indices>[+-]?\d+(?:\s*,\s*[+-]?\d+){4})\]"
)

Exponent = tuple[int, int, int, int, int]


class StageSAll207FixedProfileLSZDimregQuotientError(ValueError):
    """A pin, ordering barrier, zero witness, quotient, or claim widened."""


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            f"{label} must be an object"
        )
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            f"{label} must be an array"
        )
    return value


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            f"{label} schema mismatch: missing={missing}, extra={extra}"
        )


def _require_hash(value: Any, label: str) -> str:
    if not isinstance(value, str) or _HASH_RE.fullmatch(value) is None:
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            f"{label} must be a lowercase SHA-256"
        )
    return value


def _sha256_file(path: Path) -> str:
    digest = sha256()
    try:
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(block)
    except OSError as exc:
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            f"cannot hash {path}: {exc}"
        ) from exc
    return digest.hexdigest()


def _source_sha256(relative_path: str) -> str:
    return _sha256_file(ROOT / relative_path)


def _imported_modules(source: str) -> set[str]:
    tree = ast.parse(source)
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
    return modules


def stage_spec_hash(spec: Mapping[str, Any]) -> str:
    return canonical_json_hash(dict(spec))


def _expected_claim_boundary() -> dict[str, Any]:
    return {
        "status": STATUS,
        "S_layer_fixed_profile_quotient_complete": True,
        "all_207_residual_directions_fixed_all_plus_quotient_zero": True,
        "fixed_all_plus_profile_current_207_dimensional_kernel_eliminated": True,
        "all_296_actual_rows_raw_and_normalized_kira_zero": True,
        "all_296_actual_rows_independently_dimreg_scaleless": True,
        "all_zero_tree_support_projected_by_P_LSZ": True,
        "formal_external_graphs_called_scaleless_or_IBP_zero": False,
        "GF1000033_nonzero_coefficients_consumed": False,
        "cross_prime_arithmetic_performed": False,
        "generic_profile_or_helicity_inventory_complete": False,
        "generic_or_unqualified_207_dimensional_kernel_eliminated": False,
        "MHV_physical_amplitude_authorized": False,
        "full_integration_complete": False,
        "known_numerator_formula_or_benchmark_consumed": False,
        "scientific_full_numerator_certificate": False,
    }


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    _exact_keys(
        spec,
        {
            "schema_version",
            "stage_id",
            "scope",
            "source_pins",
            "upstream_stage_a",
            "stage_a_actual_map_contract",
            "upstream_lsz_projection",
            "upstream_dynamic_kira",
            "canonical_route_scaleless_theorem",
            "fixed_profile_quotient_contract",
            "artifact_plan",
            "claim_boundary",
        },
        "all-207 fixed-profile quotient StageSpec",
    )
    if (
        spec["schema_version"] != 1
        or spec["stage_id"] != STAGE_ID
        or spec["scope"]
        != "fixed_all_plus_all207_residual_directions_zero_in_P_LSZ_plus_dimreg_quotient_with_generic_extension_blocked"
    ):
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            "StageSpec identity changed"
        )

    pins = _mapping(spec["source_pins"], "source pins")
    _exact_keys(
        pins,
        {
            "module_path",
            "module_sha256",
            "script_path",
            "script_sha256",
            "artifact_dag_path",
            "artifact_dag_sha256",
            "forbidden_production_imports",
        },
        "source pins",
    )
    for path_key in ("module_path", "script_path", "artifact_dag_path"):
        hash_key = path_key.replace("path", "sha256")
        if _source_sha256(pins[path_key]) != pins[hash_key]:
            raise StageSAll207FixedProfileLSZDimregQuotientError(
                f"source pin changed: {path_key}"
            )
    forbidden = set(
        _sequence(pins["forbidden_production_imports"], "forbidden imports")
    )
    source = (ROOT / pins["module_path"]).read_text(encoding="utf-8")
    imports = _imported_modules(source)
    if imports & forbidden:
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            f"forbidden production import opened: {sorted(imports & forbidden)}"
        )

    stage_a = _mapping(spec["upstream_stage_a"], "Stage-A upstream")
    _exact_keys(
        stage_a,
        {
            "stage_spec_path",
            "stage_spec_raw_sha256",
            "stage_spec_sha256",
            "artifact_root",
            "batch_type",
            "batch_sha256",
            "clean_replay_type",
            "clean_replay_sha256",
            "direction_map_type",
            "direction_count",
            "direction_map_sha256s_sha256",
            "required_status",
            "formal_batch_and_clean_must_be_consumed_before_dynamic_kira_open",
        },
        "Stage-A upstream",
    )
    for key in stage_a:
        if key.endswith("sha256"):
            _require_hash(stage_a[key], key)
    if (
        stage_a["artifact_root"]
        != "artifacts/stage-s-all207-direct-scalar-map-batch"
        or stage_a["batch_type"] != "StageSAll207DirectScalarMapBatch"
        or stage_a["clean_replay_type"]
        != "StageSAll207DirectScalarMapBatchCleanReplay"
        or stage_a["direction_map_type"] != "StageSAll207DirectScalarMap"
        or stage_a["direction_count"] != 207
        or stage_a["required_status"]
        != "S_ALL207_DIRECT_SCALAR_MAP_BATCH_READY_REDUCTION_UNOPENED_OFFSHELL_LSZ_PENDING"
        or stage_a["formal_batch_and_clean_must_be_consumed_before_dynamic_kira_open"]
        is not True
    ):
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            "Stage-A lineage or ordering barrier changed"
        )

    actual = _mapping(spec["stage_a_actual_map_contract"], "actual-map contract")
    _exact_keys(
        actual,
        {
            "fixed_profile_id",
            "fixed_profile_prime",
            "actual_union_count",
            "actual_union_sha256",
            "direction_row_occurrence_count",
            "direct_support_record_total",
            "zero_tree_blocked_support_record_total",
            "category_expanded_support_record_total",
            "conservative_union_count",
            "conservative_union_sha256",
            "conservative_route_scaleless_count",
            "conservative_non_scaleless_possible_count",
            "conservative_non_scaleless_possible_sha256",
            "conservative_outside_pre_registered_472_count",
            "direction_count_requiring_multiple_profiles_or_symbolic_proof",
            "every_direction_actual_rows_must_be_subset_of_actual_union",
        },
        "actual-map contract",
    )
    if (
        actual["fixed_profile_id"]
        != "GF1000273_seed73100273_positive_all_plus_reference_plus_1"
        or actual["fixed_profile_prime"] != 1_000_273
        or actual["actual_union_count"] != 296
        or actual["actual_union_sha256"]
        != "53e7edb2ca5adda2aff43bb4ac7a77dc30fdafbd7854fdff26af32c23adb9ef3"
        or actual["direction_row_occurrence_count"] != 15_703
        or actual["direct_support_record_total"] != 21_166_505
        or actual["zero_tree_blocked_support_record_total"] != 27_551_440
        or actual["category_expanded_support_record_total"] != 48_717_945
        or actual["conservative_union_count"] != 646
        or actual["conservative_union_sha256"]
        != "2c8572c6c33c27556bf58ac0ba0aa7202bde1d61e96d97734221ba6255627a33"
        or actual["conservative_route_scaleless_count"] != 296
        or actual["conservative_non_scaleless_possible_count"] != 350
        or actual["conservative_non_scaleless_possible_sha256"]
        != "e888bb7252c816b6f69491db21ec3d276c6c6b614c72e1ad4a70f6f9efc4bca2"
        or actual["conservative_outside_pre_registered_472_count"] != 175
        or actual["direction_count_requiring_multiple_profiles_or_symbolic_proof"]
        != 207
        or actual["every_direction_actual_rows_must_be_subset_of_actual_union"]
        is not True
    ):
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            "Stage-A actual/conservative support contract changed"
        )

    lsz = _mapping(spec["upstream_lsz_projection"], "LSZ upstream")
    _exact_keys(
        lsz,
        {
            "stage_spec_path",
            "stage_spec_raw_sha256",
            "stage_spec_sha256",
            "artifact_root",
            "certificate_type",
            "certificate_sha256",
            "clean_replay_type",
            "clean_replay_sha256",
            "descriptor_dictionary_sha256",
            "fixed_profile_id",
            "blocked_descriptor_count",
            "projection_id",
            "required_status",
        },
        "LSZ upstream",
    )
    for key in lsz:
        if key.endswith("sha256"):
            _require_hash(lsz[key], key)
    if (
        lsz["artifact_root"] != "artifacts/stage-s-lsz-zero-tree-projection"
        or lsz["certificate_type"] != "StageSLSZZeroTreeProjectionCertificate"
        or lsz["clean_replay_type"] != "StageSLSZZeroTreeProjectionCleanReplay"
        or lsz["fixed_profile_id"] != actual["fixed_profile_id"]
        or lsz["blocked_descriptor_count"] != 906_315
        or lsz["projection_id"] != "P_LSZ_R_12345_all_plus_u6"
        or lsz["required_status"]
        != "S_RESIDUAL_ZERO_TREE_P_LSZ_RESOLVED_DIRECT_REDUCTION_PENDING"
    ):
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            "LSZ projection lineage changed"
        )

    kira = _mapping(spec["upstream_dynamic_kira"], "DynamicKira upstream")
    required_kira_keys = {
        "artifact_root",
        "manifest_path",
        "manifest_sha256",
        "spec_sha256",
        "spec_snapshot_path",
        "spec_snapshot_sha256",
        "input_artifact_path",
        "input_artifact_sha256",
        "raw_output_artifact_path",
        "raw_output_artifact_sha256",
        "reduction_table_path",
        "reduction_table_sha256",
        "family_id",
        "coefficient_field",
        "preserved_dimension_symbol",
        "raw_integralfamilies_path",
        "raw_integralfamilies_sha256",
        "raw_kinematics_path",
        "raw_kinematics_sha256",
        "raw_targets_path",
        "raw_targets_sha256",
        "raw_reduction_rules_path",
        "raw_reduction_rules_sha256",
        "raw_masters_path",
        "raw_masters_sha256",
        "raw_kira_log_path",
        "raw_kira_log_sha256",
        "raw_stdout_log_path",
        "raw_stdout_log_sha256",
        "source_count",
        "raw_rule_count",
        "explicit_zero_count",
        "source_exponents_sha256",
        "explicit_zero_exponents_sha256",
        "nonzero_GF1000033_coefficients_must_not_be_accessed_for_scientific_arithmetic",
        "cross_prime_arithmetic_forbidden",
    }
    _exact_keys(kira, required_kira_keys, "DynamicKira upstream")
    for key in kira:
        if key.endswith("sha256"):
            _require_hash(kira[key], key)
    if (
        kira["artifact_root"] != "artifacts"
        or kira["family_id"] != "pentagon_adjacent_5pt"
        or kira["coefficient_field"] != "GF(1000033)(d)"
        or kira["preserved_dimension_symbol"] != "d"
        or kira["source_count"] != 472
        or kira["raw_rule_count"] != 461
        or kira["explicit_zero_count"] != 296
        or kira["source_exponents_sha256"]
        != "dcb8c1107b66b06cf4c22d822d4c86fa231d3cbce9ee62366696f3975cbf7111"
        or kira["explicit_zero_exponents_sha256"] != actual["actual_union_sha256"]
        or kira[
            "nonzero_GF1000033_coefficients_must_not_be_accessed_for_scientific_arithmetic"
        ]
        is not True
        or kira["cross_prime_arithmetic_forbidden"] is not True
    ):
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            "DynamicKira zero-only boundary changed"
        )

    theorem = _mapping(
        spec["canonical_route_scaleless_theorem"], "route theorem"
    )
    _exact_keys(
        theorem,
        {
            "canonical_Y_order",
            "canonical_route_shift_coefficients_in_k1_to_k5_basis",
            "momentum_conservation_relation",
            "masslessness_relations",
            "cyclic_adjacent_pairs_zero_based",
            "class_counts",
            "theorem_scope",
            "negative_numerator_powers_allowed",
            "raw_routes_and_kinematics_parsed_live",
            "independent_of_normalized_kira_scaleless_witness",
        },
        "route theorem",
    )
    if (
        theorem["canonical_Y_order"] != ["Y1", "Y2", "Y3", "Y4", "Y5"]
        or theorem["canonical_route_shift_coefficients_in_k1_to_k5_basis"]
        != [
            [0, 0, 0, 0, 0],
            [1, 0, 0, 0, 0],
            [1, 1, 0, 0, 0],
            [1, 1, 1, 0, 0],
            [1, 1, 1, 1, 0],
        ]
        or theorem["cyclic_adjacent_pairs_zero_based"]
        != [[0, 1], [1, 2], [2, 3], [3, 4], [0, 4]]
        or theorem["class_counts"]
        != {
            "polynomial_no_loop_denominator": 21,
            "massless_tadpole_after_loop_shift": 175,
            "adjacent_massless_external_bubble_after_loop_shift": 100,
        }
        or theorem["negative_numerator_powers_allowed"] is not True
        or theorem["raw_routes_and_kinematics_parsed_live"] is not True
        or theorem["independent_of_normalized_kira_scaleless_witness"] is not True
    ):
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            "canonical-route theorem changed"
        )

    quotient = _mapping(
        spec["fixed_profile_quotient_contract"], "quotient contract"
    )
    _exact_keys(
        quotient,
        {
            "direct_operation",
            "blocked_operation",
            "combined_statement",
            "direction_count",
            "raw_normalized_and_route_witnesses_required_simultaneously",
            "rowwise_zero_makes_stage_a_coefficients_irrelevant_to_kira_field",
            "LSZ_projection_is_applied_before_scalar_reduction",
            "claim_is_fixed_all_plus_profile_only",
            "conservative_350_and_all207_multi_profile_blocker_preserved",
        },
        "quotient contract",
    )
    if (
        quotient["direction_count"] != 207
        or quotient["combined_statement"]
        != "207 residual directions -> fixed-profile P_LSZ plus dimensional-regularization quotient zero"
        or any(
            quotient[key] is not True
            for key in (
                "raw_normalized_and_route_witnesses_required_simultaneously",
                "rowwise_zero_makes_stage_a_coefficients_irrelevant_to_kira_field",
                "LSZ_projection_is_applied_before_scalar_reduction",
                "claim_is_fixed_all_plus_profile_only",
                "conservative_350_and_all207_multi_profile_blocker_preserved",
            )
        )
    ):
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            "fixed-profile quotient contract changed"
        )

    artifacts = _mapping(spec["artifact_plan"], "artifact plan")
    if artifacts != {
        "map_audit_type": MAP_AUDIT_TYPE,
        "kira_witness_type": KIRA_WITNESS_TYPE,
        "route_witness_type": ROUTE_WITNESS_TYPE,
        "direction_quotient_type": DIRECTION_QUOTIENT_TYPE,
        "blocker_type": BLOCKER_TYPE,
        "certificate_type": CERTIFICATE_TYPE,
        "clean_replay_type": CLEAN_REPLAY_TYPE,
        "direction_artifact_count": 207,
        "content_addressed_create_once": True,
        "strict_clean_replay_reopens_stage_a_all207_kira_and_lsz": True,
    }:
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            "artifact plan changed"
        )
    if dict(_mapping(spec["claim_boundary"], "claim boundary")) != (
        _expected_claim_boundary()
    ):
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            "claim boundary widened or narrowed"
        )


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    source = Path(path)
    try:
        parsed = yaml.safe_load(source.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            f"cannot read StageSpec {source}: {exc}"
        ) from exc
    spec = dict(_mapping(parsed, "StageSpec"))
    validate_stage_spec(spec)
    return spec


def _strict_artifact_path(
    path: Path,
    *,
    artifact_type: str,
    content_hash: str,
    spec_hash: str,
) -> dict[str, Any]:
    artifact = read_artifact(path, expected_content_hash=content_hash)
    if (
        set(artifact) != STRICT_ENVELOPE_KEYS
        or artifact["artifact_type"] != artifact_type
        or artifact["spec_hash"] != spec_hash
    ):
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            f"foreign or malformed {artifact_type} artifact"
        )
    return artifact


def _strict_cas_read(
    root: Path,
    artifact_type: str,
    content_hash: str,
    spec_hash: str,
) -> dict[str, Any]:
    return _strict_artifact_path(
        root / artifact_type / f"{_require_hash(content_hash, artifact_type)}.json",
        artifact_type=artifact_type,
        content_hash=content_hash,
        spec_hash=spec_hash,
    )


def _load_yaml_and_hash(path: Path, raw_hash: str, scientific_hash: str) -> dict[str, Any]:
    if _sha256_file(path) != raw_hash:
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            f"upstream StageSpec raw bytes changed: {path}"
        )
    try:
        parsed = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            f"cannot parse upstream StageSpec {path}: {exc}"
        ) from exc
    value = dict(_mapping(parsed, f"upstream StageSpec {path}"))
    scientific_value = json.loads(canonical_json_bytes(value).decode("utf-8"))
    # Stage-A explicitly excludes process tuning from its scientific hash;
    # the LSZ StageSpec has no execution section and is unchanged by this.
    scientific_value.pop("execution", None)
    if canonical_json_hash(scientific_value) != scientific_hash:
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            f"upstream StageSpec scientific hash changed: {path}"
        )
    return value


@dataclass(frozen=True, slots=True)
class _DirectionMap:
    direction_index: int
    artifact_sha256: str
    actual_exponents: tuple[Exponent, ...]
    actual_records_sha256: str
    direct_support_count: int
    blocked_support_count: int
    blocked_support_sha256: str
    conservative_non_scaleless_count: int
    conservative_non_scaleless_sha256: str


@dataclass(frozen=True, slots=True)
class _StageAConsumption:
    audit: dict[str, Any]
    batch: dict[str, Any]
    clean: dict[str, Any]
    directions: tuple[_DirectionMap, ...]
    actual_union: tuple[Exponent, ...]
    descriptor_dictionary_sha256: str


def _as_exponent(value: Any, label: str) -> Exponent:
    row = list(_sequence(value, label))
    if len(row) != 5 or any(type(component) is not int for component in row):
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            f"{label} is not a five-integer exponent"
        )
    return tuple(row)  # type: ignore[return-value]


def _consume_stage_a_formal_maps(
    spec: Mapping[str, Any], stage_a_root: Path, spec_hash: str
) -> _StageAConsumption:
    """Validate and freeze all Stage-A evidence before any Kira path is opened."""

    upstream = spec["upstream_stage_a"]
    expected = spec["stage_a_actual_map_contract"]
    stage_a_spec = _load_yaml_and_hash(
        ROOT / upstream["stage_spec_path"],
        upstream["stage_spec_raw_sha256"],
        upstream["stage_spec_sha256"],
    )
    batch = _strict_cas_read(
        stage_a_root,
        upstream["batch_type"],
        upstream["batch_sha256"],
        upstream["stage_spec_sha256"],
    )
    clean = _strict_cas_read(
        stage_a_root,
        upstream["clean_replay_type"],
        upstream["clean_replay_sha256"],
        upstream["stage_spec_sha256"],
    )
    payload = _mapping(batch["payload"], "Stage-A batch payload")
    clean_payload = _mapping(clean["payload"], "Stage-A clean payload")
    map_hashes = list(
        _sequence(payload.get("direction_scalar_map_sha256s"), "direction maps")
    )
    if (
        stage_a_spec.get("stage_id")
        != "5pt-stage-s-all207-direct-scalar-map-batch-v1"
        or stage_a_spec["upstream_residual_support"][
            "descriptor_dictionary_sha256"
        ]
        != spec["upstream_lsz_projection"]["descriptor_dictionary_sha256"]
        or payload.get("stage_id") != stage_a_spec.get("stage_id")
        or payload.get("status") != upstream["required_status"]
        or payload.get("direction_count") != 207
        or len(map_hashes) != 207
        or len(set(map_hashes)) != 207
        or canonical_json_hash(map_hashes)
        != upstream["direction_map_sha256s_sha256"]
        or payload.get("direction_scalar_map_sha256s_sha256")
        != upstream["direction_map_sha256s_sha256"]
        or payload.get("fixed_profile_prime") != expected["fixed_profile_prime"]
        or payload.get("actual_scalar_exponent_union_count") != 296
        or payload.get("actual_scalar_exponent_union_sha256")
        != expected["actual_union_sha256"]
        or payload.get("actual_scalar_exponent_union_outside_pre_registered_472_count")
        != 0
        or payload.get("direct_support_record_total")
        != expected["direct_support_record_total"]
        or payload.get("zero_tree_blocked_support_record_total")
        != expected["zero_tree_blocked_support_record_total"]
        or payload.get("category_expanded_support_record_total")
        != expected["category_expanded_support_record_total"]
        or payload.get("coefficient_independent_conservative_union_count")
        != expected["conservative_union_count"]
        or payload.get("coefficient_independent_conservative_union_sha256")
        != expected["conservative_union_sha256"]
        or payload.get("conservative_route_scaleless_record_count")
        != expected["conservative_route_scaleless_count"]
        or payload.get("conservative_non_scaleless_possible_record_count")
        != expected["conservative_non_scaleless_possible_count"]
        or payload.get("conservative_non_scaleless_possible_records_sha256")
        != expected["conservative_non_scaleless_possible_sha256"]
        or payload.get("conservative_union_outside_pre_registered_472_count")
        != expected["conservative_outside_pre_registered_472_count"]
        or payload.get(
            "direction_count_requiring_multiple_pre_registered_profiles_or_symbolic_proof"
        )
        != 207
        or payload.get("blocked_support_never_entered_any_scalar_map") is not True
        or payload.get("integration_reduction_backend_opened") is not False
        or payload.get("IBP_or_reduction_table_consumed") is not False
        or payload.get("known_numerator_formula_or_benchmark_consumed") is not False
        or clean_payload.get("batch_sha256") != upstream["batch_sha256"]
        or clean_payload.get("all_207_scalar_maps_rebuilt_byte_identical") is not True
        or clean_payload.get("all_48717945_support_records_reclassified") is not True
        or clean_payload.get("actual_scalar_exponent_union_sha256")
        != expected["actual_union_sha256"]
        or clean_payload.get("current_207_dimensional_kernel_eliminated") is not False
    ):
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            "formal Stage-A batch or clean replay boundary changed"
        )

    stored_union_records = list(
        _sequence(
            payload["actual_scalar_exponent_union_records"],
            "stored Stage-A actual union",
        )
    )
    stored_union = tuple(
        _as_exponent(value, "stored Stage-A union row")
        for value in stored_union_records
    )
    if (
        stored_union != tuple(sorted(set(stored_union)))
        or canonical_json_hash(stored_union_records) != expected["actual_union_sha256"]
    ):
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            "stored Stage-A actual union is malformed"
        )

    directions: list[_DirectionMap] = []
    reconstructed_union: set[Exponent] = set()
    direct_total = 0
    blocked_total = 0
    row_occurrences = 0
    multi_profile_directions = 0
    commitments: list[dict[str, Any]] = []
    for direction_index, map_hash in enumerate(map_hashes):
        _require_hash(map_hash, "direction map hash")
        artifact = _strict_cas_read(
            stage_a_root,
            upstream["direction_map_type"],
            map_hash,
            upstream["stage_spec_sha256"],
        )
        map_payload = _mapping(artifact["payload"], "direction map payload")
        scalar_records = list(
            _sequence(map_payload.get("scalar_exponent_records"), "scalar records")
        )
        exponents: list[Exponent] = []
        for record in scalar_records:
            values = list(_sequence(record, "scalar exponent record"))
            if len(values) != 2:
                raise StageSAll207FixedProfileLSZDimregQuotientError(
                    "scalar exponent record width changed"
                )
            exponent = _as_exponent(values[0], "direction exponent")
            coefficient = values[1]
            if type(coefficient) is not int or not 0 < coefficient < 1_000_273:
                raise StageSAll207FixedProfileLSZDimregQuotientError(
                    "Stage-A GF1000273 coefficient shape changed"
                )
            exponents.append(exponent)
        direct_count = map_payload.get("direct_support_record_count")
        blocked_count = map_payload.get("zero_tree_blocked_support_record_count")
        non_scaleless_count = map_payload.get(
            "conservative_non_scaleless_possible_record_count"
        )
        if (
            map_payload.get("direction_index") != direction_index
            or map_payload.get("status") != upstream["required_status"]
            or scalar_records != sorted(scalar_records)
            or len(exponents) != len(set(exponents))
            or map_payload.get("scalar_exponent_nonzero_record_count")
            != len(exponents)
            or map_payload.get("scalar_exponent_records_sha256")
            != canonical_json_hash(scalar_records)
            or map_payload.get("scalar_exponent_map_is_nonzero") is not True
            or type(direct_count) is not int
            or direct_count < 0
            or type(blocked_count) is not int
            or blocked_count < 0
            or type(non_scaleless_count) is not int
            or non_scaleless_count <= 0
            or map_payload.get("actual_map_outside_pre_registered_472_count") != 0
            or map_payload.get("blocked_support_not_emitted_as_scalar_integrals")
            is not True
            or map_payload.get("blocked_support_not_called_zero_or_integration_reducible")
            is not True
            or map_payload.get("fixed_profile_scope_only") is not True
            or map_payload.get("generic_profile_or_helicity_claim") is not False
            or map_payload.get("integration_reduction_backend_opened") is not False
            or map_payload.get("IBP_or_reduction_table_consumed") is not False
            or map_payload.get("current_207_dimensional_kernel_eliminated") is not False
        ):
            raise StageSAll207FixedProfileLSZDimregQuotientError(
                f"Stage-A direction map {direction_index} changed"
            )
        exponent_hash = canonical_json_hash([list(value) for value in exponents])
        reconstructed_union.update(exponents)
        direct_total += direct_count
        blocked_total += blocked_count
        row_occurrences += len(exponents)
        multi_profile_directions += 1
        direction = _DirectionMap(
            direction_index=direction_index,
            artifact_sha256=map_hash,
            actual_exponents=tuple(exponents),
            actual_records_sha256=map_payload["scalar_exponent_records_sha256"],
            direct_support_count=direct_count,
            blocked_support_count=blocked_count,
            blocked_support_sha256=map_payload[
                "zero_tree_blocked_support_records_sha256"
            ],
            conservative_non_scaleless_count=non_scaleless_count,
            conservative_non_scaleless_sha256=map_payload[
                "conservative_non_scaleless_possible_records_sha256"
            ],
        )
        directions.append(direction)
        commitments.append(
            {
                "direction_index": direction_index,
                "direction_map_sha256": map_hash,
                "actual_exponent_count": len(exponents),
                "actual_exponents_sha256": exponent_hash,
                "actual_scalar_records_sha256": direction.actual_records_sha256,
                "direct_support_record_count": direct_count,
                "zero_tree_blocked_support_record_count": blocked_count,
                "zero_tree_blocked_support_records_sha256": direction.blocked_support_sha256,
                "conservative_non_scaleless_possible_record_count": non_scaleless_count,
                "conservative_non_scaleless_possible_records_sha256": direction.conservative_non_scaleless_sha256,
            }
        )

    rebuilt_union = tuple(sorted(reconstructed_union))
    rebuilt_records = [list(value) for value in rebuilt_union]
    stored_set = set(stored_union)
    if (
        rebuilt_union != stored_union
        or len(rebuilt_union) != expected["actual_union_count"]
        or canonical_json_hash(rebuilt_records) != expected["actual_union_sha256"]
        or any(not set(direction.actual_exponents) <= stored_set for direction in directions)
        or row_occurrences != expected["direction_row_occurrence_count"]
        or direct_total != expected["direct_support_record_total"]
        or blocked_total != expected["zero_tree_blocked_support_record_total"]
        or direct_total + blocked_total
        != expected["category_expanded_support_record_total"]
        or multi_profile_directions != 207
    ):
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            "live 207-map union/subset/totals differ from the exact 296 contract"
        )

    audit_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "execution_barrier": "STAGE_A_BATCH_CLEAN_AND_ALL_207_MAPS_VALIDATED_BEFORE_DYNAMIC_KIRA_OPEN",
        "stage_a_batch_sha256": upstream["batch_sha256"],
        "stage_a_clean_replay_sha256": upstream["clean_replay_sha256"],
        "direction_map_count": len(directions),
        "direction_map_sha256s_sha256": canonical_json_hash(map_hashes),
        "direction_map_commitments": commitments,
        "direction_map_commitments_sha256": canonical_json_hash(commitments),
        "direction_row_occurrence_count": row_occurrences,
        "actual_scalar_exponent_union_count": len(rebuilt_union),
        "actual_scalar_exponent_union_records": rebuilt_records,
        "actual_scalar_exponent_union_sha256": canonical_json_hash(rebuilt_records),
        "every_direction_actual_rows_are_subset_of_exact_union": True,
        "actual_union_outside_pre_registered_472_count": 0,
        "direct_support_record_total": direct_total,
        "zero_tree_blocked_support_record_total": blocked_total,
        "category_expanded_support_record_total": direct_total + blocked_total,
        "fixed_profile_id": expected["fixed_profile_id"],
        "fixed_profile_prime": expected["fixed_profile_prime"],
        "dynamic_kira_artifact_opened_during_map_consumption": False,
        "known_numerator_formula_or_benchmark_consumed": False,
    }
    audit = make_artifact(
        artifact_type=MAP_AUDIT_TYPE,
        spec_hash=spec_hash,
        payload=audit_payload,
        upstream_hashes=[upstream["batch_sha256"], upstream["clean_replay_sha256"], *map_hashes],
    )
    return _StageAConsumption(
        audit=audit,
        batch=batch,
        clean=clean,
        directions=tuple(directions),
        actual_union=rebuilt_union,
        descriptor_dictionary_sha256=stage_a_spec["upstream_residual_support"][
            "descriptor_dictionary_sha256"
        ],
    )


@dataclass(frozen=True, slots=True)
class _LSZEvidence:
    certificate: dict[str, Any]
    clean: dict[str, Any]
    certificate_hash: str
    clean_hash: str


def _consume_lsz_projection(
    spec: Mapping[str, Any], lsz_root: Path
) -> _LSZEvidence:
    upstream = spec["upstream_lsz_projection"]
    lsz_spec = _load_yaml_and_hash(
        ROOT / upstream["stage_spec_path"],
        upstream["stage_spec_raw_sha256"],
        upstream["stage_spec_sha256"],
    )
    certificate = _strict_cas_read(
        lsz_root,
        upstream["certificate_type"],
        upstream["certificate_sha256"],
        upstream["stage_spec_sha256"],
    )
    clean = _strict_cas_read(
        lsz_root,
        upstream["clean_replay_type"],
        upstream["clean_replay_sha256"],
        upstream["stage_spec_sha256"],
    )
    payload = _mapping(certificate["payload"], "LSZ certificate payload")
    clean_payload = _mapping(clean["payload"], "LSZ clean payload")
    resolution = _mapping(payload.get("P_LSZ_resolution"), "P_LSZ resolution")
    difference = _mapping(
        payload.get("residual_direction_difference"), "LSZ residual difference"
    )
    field = _mapping(payload.get("external_field_factor"), "external field")
    claim = _mapping(payload.get("claim_boundary"), "LSZ claim boundary")
    if (
        lsz_spec["upstream_descriptor_dictionary"]["dictionary_sha256"]
        != upstream["descriptor_dictionary_sha256"]
        or lsz_spec["upstream_lsz_projection"]["projection_id"]
        != upstream["projection_id"]
        or payload.get("status") != upstream["required_status"]
        or payload.get("fixed_profile_id") != upstream["fixed_profile_id"]
        or payload.get("blocked_descriptor_count") != 906_315
        or payload.get("P_LSZ_kernel_dimension") != 25
        or resolution.get(
            "all_906315_zero_tree_descriptors_have_only_kernel_graph_preimages"
        )
        is not True
        or resolution.get("all_formal_graph_sources_projected") is not True
        or resolution.get("scaleless_IBP_offshell_or_integration_zero_rule_used")
        is not False
        or difference.get("helicity_independent_zero_tree_projection_complete")
        is not True
        or difference.get("full_MHV_physical_amplitude_authorized") is not False
        or field.get("all_plus_tree_is_zero_element") is not True
        or field.get("all_plus_wavefunction_times_tree_term") != 0
        or field.get("MHV_authorized") is not False
        or claim.get("fixed_all_plus_zero_tree_blocker_resolved") is not True
        or claim.get("all_906315_blocked_descriptors_in_P_LSZ_kernel") is not True
        or claim.get("formal_external_bubbles_called_scaleless_or_IBP_zero") is not False
        or claim.get("scientific_full_numerator_certificate") is not False
        or clean_payload.get("certificate_sha256") != upstream["certificate_sha256"]
        or clean_payload.get("all_906315_blocked_descriptor_records_live_rebuilt")
        is not True
        or clean_payload.get("formal_external_graphs_called_scaleless_IBP_or_integration_zero")
        is not False
        or clean_payload.get("MHV_authorized") is not False
    ):
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            "formal LSZ certificate/clean boundary changed"
        )
    return _LSZEvidence(
        certificate=certificate,
        clean=clean,
        certificate_hash=upstream["certificate_sha256"],
        clean_hash=upstream["clean_replay_sha256"],
    )


def _safe_dynamic_path(root: Path, relative: str) -> Path:
    if not isinstance(relative, str) or not relative or "\\" in relative:
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            "unsafe DynamicKira path"
        )
    candidate = (root / relative).resolve(strict=True)
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            "DynamicKira path escaped its artifact root"
        ) from exc
    return candidate


def _parse_indices(text: str) -> Exponent:
    values = tuple(int(value.strip()) for value in text.split(","))
    if len(values) != 5:
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            "Kira index width changed"
        )
    return values  # type: ignore[return-value]


def _raw_rule_zero_map(text: str) -> dict[Exponent, bool]:
    matches = list(_KIRA_HEAD_RE.finditer(text))
    rows: dict[Exponent, bool] = {}
    for offset, match in enumerate(matches):
        indices = _parse_indices(match.group("indices"))
        if indices in rows:
            raise StageSAll207FixedProfileLSZDimregQuotientError(
                "raw Kira output repeats a rule head"
            )
        end = matches[offset + 1].start() if offset + 1 < len(matches) else len(text)
        body = text[match.end() : end].strip()
        body = re.sub(r"[,}]\s*\Z", "", body).strip()
        rows[indices] = re.fullmatch(r"\+\s*0", body) is not None
    return rows


def _select_normalized_zero_rows(
    rows: Sequence[Mapping[str, Any]], expected: set[Exponent]
) -> tuple[list[dict[str, Any]], set[Exponent], Counter[str]]:
    """Select zero rows without touching any nonzero coefficient payload."""

    selected: list[dict[str, Any]] = []
    all_indices: set[Exponent] = set()
    zero_indices: set[Exponent] = set()
    statuses: Counter[str] = Counter()
    for row in rows:
        indices = _as_exponent(row.get("indices"), "normalized Kira indices")
        if indices in all_indices:
            raise StageSAll207FixedProfileLSZDimregQuotientError(
                "normalized Kira table repeats indices"
            )
        all_indices.add(indices)
        status = row.get("raw_kira_status")
        if not isinstance(status, str):
            raise StageSAll207FixedProfileLSZDimregQuotientError(
                "normalized Kira status changed"
            )
        statuses[status] += 1
        if status == "KIRA_EXPLICIT_ZERO":
            zero_indices.add(indices)
        if indices not in expected:
            # Deliberately do not read same_D_terms, shifted_terms,
            # bridge_coefficient_mod_prime, source_residuals, or any coefficient.
            continue
        same_d = row.get("same_D_terms")
        shifted = row.get("shifted_terms")
        if status != "KIRA_EXPLICIT_ZERO" or same_d != [] or shifted != []:
            raise StageSAll207FixedProfileLSZDimregQuotientError(
                "selected normalized Kira row is not an empty explicit zero"
            )
        selected.append(
            {
                "source_ordinal": row.get("source_ordinal"),
                "indices": list(indices),
                "raw_kira_status": status,
                "same_D_terms": [],
                "shifted_terms": [],
            }
        )
    selected.sort(key=lambda record: record["indices"])
    return selected, zero_indices, statuses


@dataclass(frozen=True, slots=True)
class _KiraEvidence:
    artifact: dict[str, Any]
    selected_source_records: tuple[dict[str, Any], ...]
    integralfamilies: Mapping[str, Any]
    kinematics: Mapping[str, Any]
    manifest_hash: str
    input_hash: str
    raw_output_hash: str
    table_hash: str


def _verify_dynamic_kira_after_stage_a(
    spec: Mapping[str, Any],
    dynamic_root_argument: str | Path,
    stage_a: _StageAConsumption,
    spec_hash: str,
) -> _KiraEvidence:
    """First DynamicKira access; requires a completed immutable Stage-A audit."""

    audit_payload = stage_a.audit["payload"]
    expected_union = set(stage_a.actual_union)
    if (
        audit_payload.get("execution_barrier")
        != "STAGE_A_BATCH_CLEAN_AND_ALL_207_MAPS_VALIDATED_BEFORE_DYNAMIC_KIRA_OPEN"
        or audit_payload.get("direction_map_count") != 207
        or audit_payload.get("actual_scalar_exponent_union_count") != 296
        or audit_payload.get("every_direction_actual_rows_are_subset_of_exact_union")
        is not True
        or canonical_json_hash([list(value) for value in stage_a.actual_union])
        != spec["stage_a_actual_map_contract"]["actual_union_sha256"]
    ):
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            "DynamicKira was not handed a complete frozen Stage-A audit"
        )

    # Resolving the DynamicKira root is intentionally delayed until this line.
    try:
        dynamic_root = Path(dynamic_root_argument).resolve(strict=True)
    except OSError as exc:
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            f"cannot open DynamicKira root after Stage-A barrier: {exc}"
        ) from exc
    kira = spec["upstream_dynamic_kira"]
    manifest_path = _safe_dynamic_path(dynamic_root, kira["manifest_path"])
    graph = verify_bundle_manifest(manifest_path, bundle_root=dynamic_root)
    manifest = read_artifact(
        manifest_path, expected_content_hash=kira["manifest_sha256"]
    )
    if graph.manifest_hash != kira["manifest_sha256"] or graph.artifact_count != 7:
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            "DynamicKira bundle closure changed"
        )
    spec_snapshot = _strict_artifact_path(
        _safe_dynamic_path(dynamic_root, kira["spec_snapshot_path"]),
        artifact_type="DynamicKiraReductionSpec",
        content_hash=kira["spec_snapshot_sha256"],
        spec_hash=kira["spec_sha256"],
    )
    inputs = _strict_artifact_path(
        _safe_dynamic_path(dynamic_root, kira["input_artifact_path"]),
        artifact_type="DynamicKiraReductionInputs",
        content_hash=kira["input_artifact_sha256"],
        spec_hash=kira["spec_sha256"],
    )
    raw_output = _strict_artifact_path(
        _safe_dynamic_path(dynamic_root, kira["raw_output_artifact_path"]),
        artifact_type="DynamicKiraRawOutputs",
        content_hash=kira["raw_output_artifact_sha256"],
        spec_hash=kira["spec_sha256"],
    )
    table = _strict_artifact_path(
        _safe_dynamic_path(dynamic_root, kira["reduction_table_path"]),
        artifact_type="DynamicKiraSourceReductionTable",
        content_hash=kira["reduction_table_sha256"],
        spec_hash=kira["spec_sha256"],
    )
    if (
        spec_snapshot["payload"].get("dynamic_kira_spec", {}).get("stage_id")
        != "5pt-graph-summed-dynamic-kira-reduction-v1"
        or manifest["content_hash"] != kira["manifest_sha256"]
    ):
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            "DynamicKira spec snapshot changed"
        )

    raw_specs = (
        ("raw_integralfamilies_path", "raw_integralfamilies_sha256"),
        ("raw_kinematics_path", "raw_kinematics_sha256"),
        ("raw_targets_path", "raw_targets_sha256"),
        ("raw_reduction_rules_path", "raw_reduction_rules_sha256"),
        ("raw_masters_path", "raw_masters_sha256"),
        ("raw_kira_log_path", "raw_kira_log_sha256"),
        ("raw_stdout_log_path", "raw_stdout_log_sha256"),
    )
    raw_paths: dict[str, Path] = {}
    for path_key, hash_key in raw_specs:
        path = _safe_dynamic_path(dynamic_root, kira[path_key])
        if _sha256_file(path) != kira[hash_key]:
            raise StageSAll207FixedProfileLSZDimregQuotientError(
                f"raw DynamicKira file changed: {path_key}"
            )
        raw_paths[path_key] = path

    input_payload = _mapping(inputs["payload"], "DynamicKira inputs")
    sources = list(_sequence(input_payload.get("sources"), "Kira sources"))
    source_indices: list[Exponent] = []
    selected_sources: list[dict[str, Any]] = []
    for expected_ordinal, source in enumerate(sources):
        source = _mapping(source, "Kira source")
        indices = _as_exponent(source.get("indices"), "Kira source indices")
        if source.get("source_ordinal") != expected_ordinal:
            raise StageSAll207FixedProfileLSZDimregQuotientError(
                "DynamicKira source ordinal changed"
            )
        source_indices.append(indices)
        if indices in expected_union:
            if source.get("scaleless") is not True:
                raise StageSAll207FixedProfileLSZDimregQuotientError(
                    "one exact Stage-A row is not marked scaleless in Kira inputs"
                )
            selected_sources.append(
                {
                    "source_ordinal": expected_ordinal,
                    "indices": list(indices),
                    "topology": source.get("topology"),
                    "scaleless": True,
                }
            )
            # bridge_coefficient_mod_prime is intentionally never accessed.
        elif source.get("scaleless") is True:
            raise StageSAll207FixedProfileLSZDimregQuotientError(
                "DynamicKira scaleless set exceeds the exact Stage-A union"
            )
    if (
        len(sources) != 472
        or len(set(source_indices)) != 472
        or canonical_json_hash([list(value) for value in source_indices])
        != kira["source_exponents_sha256"]
        or len(selected_sources) != 296
        or canonical_json_hash([record["indices"] for record in selected_sources])
        != kira["explicit_zero_exponents_sha256"]
    ):
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            "DynamicKira input exponent inventory changed"
        )

    raw_run = _mapping(raw_output["payload"].get("run"), "raw Kira run")
    stored_rules = list(_sequence(raw_run.get("rules"), "stored Kira rules"))
    stored_rule_indices: set[Exponent] = set()
    for rule in stored_rules:
        rule = _mapping(rule, "stored Kira rule")
        indices = _as_exponent(rule.get("lhs_indices"), "stored rule indices")
        if indices in stored_rule_indices:
            raise StageSAll207FixedProfileLSZDimregQuotientError(
                "stored Kira rules repeat a head"
            )
        stored_rule_indices.add(indices)
        if indices in expected_union and rule.get("terms") != []:
            raise StageSAll207FixedProfileLSZDimregQuotientError(
                "selected stored Kira rule is nonzero"
            )
        # Terms of nonselected rules are never accessed.
    output_hashes = _mapping(
        raw_run.get("output_files_sha256"), "raw Kira output hashes"
    )
    if (
        len(stored_rules) != 461
        or raw_run.get("exit_code") != 0
        or dict(output_hashes)
        != {
            "masters": kira["raw_masters_sha256"],
            "reduction_rules": kira["raw_reduction_rules_sha256"],
            "kira_log": kira["raw_kira_log_sha256"],
            "stdout_log": kira["raw_stdout_log_sha256"],
        }
    ):
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            "stored raw Kira output boundary changed"
        )

    raw_text = raw_paths["raw_reduction_rules_path"].read_text(encoding="utf-8")
    raw_zero_map = _raw_rule_zero_map(raw_text)
    raw_zero_set = {indices for indices, is_zero in raw_zero_map.items() if is_zero}
    if len(raw_zero_map) != 461 or raw_zero_set != expected_union:
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            "live raw Kira explicit-zero set is not exactly the 296 Stage-A rows"
        )
    raw_zero_records = [
        {
            "source_ordinal": selected_sources[offset]["source_ordinal"],
            "indices": list(indices),
            "literal_raw_rule": "+ 0",
        }
        for offset, indices in enumerate(stage_a.actual_union)
    ]
    if [record["indices"] for record in raw_zero_records] != [
        record["indices"] for record in selected_sources
    ]:
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            "raw zero rows and Kira input order disagree"
        )

    target_text = raw_paths["raw_targets_path"].read_text(encoding="utf-8")
    targets = [
        _parse_indices(match.group("indices"))
        for match in _KIRA_TARGET_RE.finditer(target_text)
    ]
    if targets != source_indices or len(set(targets)) != 472:
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            "raw Kira targets differ from the 472 input rows"
        )

    table_payload = _mapping(table["payload"], "normalized Kira table")
    coefficient_field = _mapping(
        table_payload.get("coefficient_field"), "Kira coefficient field"
    )
    coverage = _mapping(table_payload.get("source_coverage"), "Kira coverage")
    rows = list(_sequence(table_payload.get("rows"), "normalized Kira rows"))
    selected_rows, normalized_zero_set, statuses = _select_normalized_zero_rows(
        rows, expected_union
    )
    if (
        len(rows) != 472
        or normalized_zero_set != expected_union
        or statuses
        != Counter(
            {
                "KIRA_EXPLICIT_ZERO": 296,
                "KIRA_BACKSUBSTITUTED_RULE": 165,
                "KIRA_MASTER_IDENTITY": 11,
            }
        )
        or coefficient_field.get("field") != "GF(1000033)(d)"
        or coefficient_field.get("preserved_symbol") != "d"
        or coverage.get("explicit_kira_zero_count") != 296
        or coverage.get("source_count") != 472
        or [record["indices"] for record in selected_rows]
        != [record["indices"] for record in selected_sources]
        or [record["source_ordinal"] for record in selected_rows]
        != [record["source_ordinal"] for record in selected_sources]
    ):
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            "normalized Kira exact-zero set changed"
        )

    try:
        integralfamilies = yaml.safe_load(
            raw_paths["raw_integralfamilies_path"].read_text(encoding="utf-8")
        )
        kinematics = yaml.safe_load(
            raw_paths["raw_kinematics_path"].read_text(encoding="utf-8")
        )
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            f"cannot parse live Kira routes/kinematics: {exc}"
        ) from exc
    if not isinstance(integralfamilies, Mapping) or not isinstance(kinematics, Mapping):
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            "live Kira route configuration is not an object"
        )

    witness_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "opened_after_stage_a_consumption_audit_sha256": stage_a.audit["content_hash"],
        "manifest_sha256": kira["manifest_sha256"],
        "bundle_artifact_count": graph.artifact_count,
        "input_artifact_sha256": kira["input_artifact_sha256"],
        "raw_output_artifact_sha256": kira["raw_output_artifact_sha256"],
        "reduction_table_sha256": kira["reduction_table_sha256"],
        "source_count": len(sources),
        "raw_rule_count": len(raw_zero_map),
        "selected_row_count": len(selected_rows),
        "selected_source_records": selected_sources,
        "selected_source_records_sha256": canonical_json_hash(selected_sources),
        "raw_explicit_zero_records": raw_zero_records,
        "raw_explicit_zero_records_sha256": canonical_json_hash(raw_zero_records),
        "normalized_empty_zero_records": selected_rows,
        "normalized_empty_zero_records_sha256": canonical_json_hash(selected_rows),
        "raw_explicit_zero_exponent_set_equals_stage_a_actual_union": True,
        "normalized_explicit_zero_exponent_set_equals_stage_a_actual_union": True,
        "all_296_raw_rules_are_literal_zero": True,
        "all_296_same_D_rows_are_empty": True,
        "all_296_shifted_rows_are_empty": True,
        "dimension_symbol_preserved": "d",
        "stage_a_coefficient_field": "GF(1000273)",
        "dynamic_kira_coefficient_field": "GF(1000033)(d)",
        "whole_artifact_content_hashes_verified_cryptographically": True,
        "GF1000033_nonzero_coefficient_values_accessed_for_scientific_arithmetic": False,
        "bridge_coefficient_mod_prime_accessed": False,
        "nonselected_same_D_or_shifted_coefficient_terms_accessed": False,
        "cross_prime_arithmetic_performed": False,
        "known_numerator_formula_or_benchmark_consumed": False,
    }
    artifact = make_artifact(
        artifact_type=KIRA_WITNESS_TYPE,
        spec_hash=spec_hash,
        payload=witness_payload,
        upstream_hashes=[
            stage_a.audit["content_hash"],
            kira["manifest_sha256"],
            kira["input_artifact_sha256"],
            kira["raw_output_artifact_sha256"],
            kira["reduction_table_sha256"],
        ],
    )
    return _KiraEvidence(
        artifact=artifact,
        selected_source_records=tuple(selected_sources),
        integralfamilies=integralfamilies,
        kinematics=kinematics,
        manifest_hash=kira["manifest_sha256"],
        input_hash=kira["input_artifact_sha256"],
        raw_output_hash=kira["raw_output_artifact_sha256"],
        table_hash=kira["reduction_table_sha256"],
    )


def independent_route_scaleless_class(exponent: Sequence[int]) -> str | None:
    """Classify a row without consulting any Kira status or coefficient."""

    if len(exponent) != 5 or any(type(value) is not int for value in exponent):
        return None
    if any(value > 1 for value in exponent):
        return None
    positive = [index for index, value in enumerate(exponent) if value > 0]
    if not positive:
        return "polynomial_no_loop_denominator"
    if len(positive) == 1:
        return "massless_tadpole_after_loop_shift"
    if len(positive) == 2 and tuple(positive) in {
        (0, 1),
        (1, 2),
        (2, 3),
        (3, 4),
        (0, 4),
    }:
        return "adjacent_massless_external_bubble_after_loop_shift"
    return None


def _canonical_route_records(
    spec: Mapping[str, Any],
    exponents: Sequence[Exponent],
    integralfamilies: Mapping[str, Any],
    kinematics_wrapper: Mapping[str, Any],
) -> list[dict[str, Any]]:
    theorem = spec["canonical_route_scaleless_theorem"]
    families = list(
        _sequence(integralfamilies.get("integralfamilies"), "integral families")
    )
    if len(families) != 1:
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            "live integral-family count changed"
        )
    family = _mapping(families[0], "integral family")
    if set(kinematics_wrapper) != {"kinematics"}:
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            "live kinematics wrapper changed"
        )
    kinematics = _mapping(kinematics_wrapper["kinematics"], "kinematics")
    propagators = list(_sequence(family.get("propagators"), "propagators"))
    expected_momenta = [
        "ell_1",
        "ell_1+k1",
        "ell_1+k1+k2",
        "ell_1+k1+k2+k3",
        "ell_1+k1+k2+k3+k4",
    ]
    if (
        family.get("name") != spec["upstream_dynamic_kira"]["family_id"]
        or family.get("loop_momenta") != ["ell_1"]
        or family.get("top_level_sectors") != [31]
        or len(propagators) != 5
        or [record[0] for record in propagators] != expected_momenta
        or any(record[1] != 0 for record in propagators)
        or kinematics.get("incoming_momenta") != ["k1", "k2", "k3", "k4", "k5"]
        or kinematics.get("momentum_conservation") != ["k5", "-k1-k2-k3-k4"]
    ):
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            "canonical live propagator routes changed"
        )
    scalar_rules = list(
        _sequence(kinematics.get("scalarproduct_rules"), "scalar-product rules")
    )
    massless = {
        tuple(rule[0]): rule[1]
        for rule in scalar_rules
        if isinstance(rule, list)
        and len(rule) == 2
        and isinstance(rule[0], list)
        and len(rule[0]) == 2
        and rule[0][0] == rule[0][1]
    }
    if any(massless.get((f"k{leg}", f"k{leg}")) != 0 for leg in range(1, 6)):
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            "external masslessness relations changed"
        )

    shifts = theorem["canonical_route_shift_coefficients_in_k1_to_k5_basis"]
    records: list[dict[str, Any]] = []
    for exponent in exponents:
        classification = independent_route_scaleless_class(exponent)
        positive = [index for index, value in enumerate(exponent) if value > 0]
        negative_power = sum(-value for value in exponent if value < 0)
        base = {
            "indices": list(exponent),
            "positive_denominator_positions_zero_based": positive,
            "negative_numerator_power": negative_power,
            "route_scaleless_class": classification,
        }
        if classification == "polynomial_no_loop_denominator":
            proof = {
                **base,
                "canonical_route_shifts": [],
                "scale_witness": "no_loop_denominator",
                "massless_external_leg_one_based": None,
                "independent_dimreg_conclusion": "SCALELESS_ZERO",
            }
        elif classification == "massless_tadpole_after_loop_shift":
            position = positive[0]
            proof = {
                **base,
                "canonical_route_shifts": [shifts[position]],
                "scale_witness": "single_massless_propagator_after_loop_shift",
                "massless_external_leg_one_based": None,
                "independent_dimreg_conclusion": "SCALELESS_ZERO",
            }
        elif classification == "adjacent_massless_external_bubble_after_loop_shift":
            left, right = positive
            if (left, right) == (0, 4):
                difference_before = [
                    shifts[left][index] - shifts[right][index]
                    for index in range(5)
                ]
                difference_after = [0, 0, 0, 0, 1]
                leg = 5
            else:
                difference_before = [
                    shifts[right][index] - shifts[left][index]
                    for index in range(5)
                ]
                difference_after = list(difference_before)
                leg = right
            expected_unit = [1 if index == leg - 1 else 0 for index in range(5)]
            if difference_after != expected_unit:
                raise StageSAll207FixedProfileLSZDimregQuotientError(
                    "adjacent route difference is not one massless external momentum"
                )
            proof = {
                **base,
                "canonical_route_shifts": [shifts[left], shifts[right]],
                "oriented_difference_before_momentum_conservation": difference_before,
                "difference_after_momentum_conservation": difference_after,
                "scale_witness": f"only_external_scale_k{leg}^2_equals_0",
                "massless_external_leg_one_based": leg,
                "independent_dimreg_conclusion": "SCALELESS_ZERO",
            }
        else:
            raise StageSAll207FixedProfileLSZDimregQuotientError(
                f"exact Stage-A row lacks a registered route theorem: {exponent}"
            )
        records.append(proof)
    return records


def _build_route_witness(
    spec: Mapping[str, Any],
    stage_a: _StageAConsumption,
    kira: _KiraEvidence,
    spec_hash: str,
) -> dict[str, Any]:
    records = _canonical_route_records(
        spec,
        stage_a.actual_union,
        kira.integralfamilies,
        kira.kinematics,
    )
    counts = Counter(record["route_scaleless_class"] for record in records)
    expected_counts = spec["canonical_route_scaleless_theorem"]["class_counts"]
    if (
        len(records) != 296
        or dict(counts) != expected_counts
        or [record["indices"] for record in records]
        != [list(value) for value in stage_a.actual_union]
        or any(record["independent_dimreg_conclusion"] != "SCALELESS_ZERO" for record in records)
    ):
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            "independent canonical-route 296-row theorem changed"
        )
    payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "stage_a_map_consumption_audit_sha256": stage_a.audit["content_hash"],
        "dynamic_kira_zero_witness_sha256": kira.artifact["content_hash"],
        "theorem_scope": spec["canonical_route_scaleless_theorem"]["theorem_scope"],
        "actual_row_count": len(records),
        "actual_rows_sha256": canonical_json_hash([record["indices"] for record in records]),
        "route_proof_records": records,
        "route_proof_records_sha256": canonical_json_hash(records),
        "route_scaleless_class_counts": dict(counts),
        "raw_integralfamily_routes_and_kinematics_parsed_live": True,
        "normalized_kira_scaleless_witness_consumed": False,
        "negative_numerator_powers_allowed_by_scaleless_tensor_theorem": True,
        "all_296_independently_dimreg_scaleless_zero": True,
        "formal_external_graphs_called_scaleless_or_IBP_zero": False,
    }
    return make_artifact(
        artifact_type=ROUTE_WITNESS_TYPE,
        spec_hash=spec_hash,
        payload=payload,
        upstream_hashes=[
            stage_a.audit["content_hash"],
            kira.artifact["content_hash"],
            spec["upstream_dynamic_kira"]["raw_integralfamilies_sha256"],
            spec["upstream_dynamic_kira"]["raw_kinematics_sha256"],
        ],
    )


@dataclass(frozen=True, slots=True)
class _Computed:
    map_audit: dict[str, Any]
    kira_witness: dict[str, Any]
    route_witness: dict[str, Any]
    blocker: dict[str, Any]
    direction_quotients: tuple[dict[str, Any], ...]
    certificate: dict[str, Any]


def _build_quotient_artifacts(
    spec: Mapping[str, Any],
    stage_a: _StageAConsumption,
    lsz: _LSZEvidence,
    kira: _KiraEvidence,
    route: dict[str, Any],
    spec_hash: str,
) -> _Computed:
    expected = spec["stage_a_actual_map_contract"]
    exact_union = set(stage_a.actual_union)
    direction_artifacts: list[dict[str, Any]] = []
    for direction in stage_a.directions:
        if not set(direction.actual_exponents) <= exact_union:
            raise StageSAll207FixedProfileLSZDimregQuotientError(
                "direction row escaped the exact triple-zero set"
            )
        exponent_records = [list(value) for value in direction.actual_exponents]
        payload = {
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": STATUS,
            "direction_index": direction.direction_index,
            "stage_a_direction_map_sha256": direction.artifact_sha256,
            "stage_a_scalar_records_sha256": direction.actual_records_sha256,
            "direct_support_record_count": direction.direct_support_count,
            "actual_exponent_count": len(exponent_records),
            "actual_exponent_records": exponent_records,
            "actual_exponent_records_sha256": canonical_json_hash(exponent_records),
            "all_actual_exponents_are_subset_of_296_triple_zero_rows": True,
            "direct_classification": "DIRECT_ROWS_ZERO_BY_RAW_KIRA_PLUS_NORMALIZED_EMPTY_ROWS_PLUS_INDEPENDENT_DIMREG_SCALELESS_THEOREM",
            "zero_tree_blocked_support_record_count": direction.blocked_support_count,
            "zero_tree_blocked_support_records_sha256": direction.blocked_support_sha256,
            "blocked_classification": "ZERO_TREE_SUPPORT_PROJECTED_BY_FORMAL_P_LSZ_CERTIFICATE_BEFORE_SCALAR_REDUCTION",
            "LSZ_certificate_sha256": lsz.certificate_hash,
            "combined_direction_classification": "FIXED_ALL_PLUS_PROFILE_P_LSZ_PLUS_DIMREG_QUOTIENT_ZERO",
            "stage_a_GF1000273_coefficients_used_to_select_or_reweight_kira_rows": False,
            "GF1000033_nonzero_coefficients_consumed": False,
            "cross_prime_arithmetic_performed": False,
            "formal_external_graphs_called_scaleless_or_IBP_zero": False,
            "fixed_all_plus_profile_only": True,
            "generic_profile_or_helicity_claim": False,
            "scientific_full_numerator_certificate": False,
        }
        direction_artifacts.append(
            make_artifact(
                artifact_type=DIRECTION_QUOTIENT_TYPE,
                spec_hash=spec_hash,
                payload=payload,
                upstream_hashes=[
                    direction.artifact_sha256,
                    stage_a.audit["content_hash"],
                    kira.artifact["content_hash"],
                    route["content_hash"],
                    lsz.certificate_hash,
                    lsz.clean_hash,
                ],
            )
        )

    blocker_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "blocker_scope": "EXTENDING_THE_FIXED_ALL_PLUS_RESULT_TO_GENERIC_PROFILES_OR_HELICITIES",
        "coefficient_independent_conservative_union_count": expected[
            "conservative_union_count"
        ],
        "coefficient_independent_conservative_union_sha256": expected[
            "conservative_union_sha256"
        ],
        "conservative_route_scaleless_record_count": expected[
            "conservative_route_scaleless_count"
        ],
        "conservative_non_scaleless_possible_record_count": expected[
            "conservative_non_scaleless_possible_count"
        ],
        "conservative_non_scaleless_possible_records_sha256": expected[
            "conservative_non_scaleless_possible_sha256"
        ],
        "conservative_union_outside_pre_registered_472_count": expected[
            "conservative_outside_pre_registered_472_count"
        ],
        "direction_count_requiring_multiple_pre_registered_profiles_or_symbolic_proof": 207,
        "all_207_directions_remain_blocked_for_generic_profile_extension": True,
        "fixed_profile_actual_union_is_still_exactly_296_and_fully_zero": True,
        "generic_profile_or_helicity_inventory_complete": False,
        "generic_or_unqualified_207_dimensional_kernel_eliminated": False,
        "scientific_full_numerator_certificate": False,
    }
    blocker = make_artifact(
        artifact_type=BLOCKER_TYPE,
        spec_hash=spec_hash,
        payload=blocker_payload,
        upstream_hashes=[
            spec["upstream_stage_a"]["batch_sha256"],
            spec["upstream_stage_a"]["clean_replay_sha256"],
            stage_a.audit["content_hash"],
        ],
    )

    direction_hashes = [artifact["content_hash"] for artifact in direction_artifacts]
    certificate_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "fixed_profile_id": expected["fixed_profile_id"],
        "fixed_profile_prime": expected["fixed_profile_prime"],
        "execution_order": [
            "formal_stage_a_batch_clean_and_all_207_maps_validated",
            "formal_P_LSZ_certificate_and_clean_replay_validated",
            "DynamicKira_opened_after_stage_a_barrier",
            "all_296_raw_normalized_and_route_witnesses_reconciled",
            "all_207_fixed_profile_direction_quotients_classified",
        ],
        "map_consumption_audit_sha256": stage_a.audit["content_hash"],
        "dynamic_kira_296_zero_witness_sha256": kira.artifact["content_hash"],
        "canonical_route_296_scaleless_witness_sha256": route["content_hash"],
        "LSZ_zero_tree_projection_certificate_sha256": lsz.certificate_hash,
        "LSZ_zero_tree_projection_clean_replay_sha256": lsz.clean_hash,
        "generic_profile_extension_blocker_sha256": blocker["content_hash"],
        "direction_quotient_count": len(direction_artifacts),
        "direction_quotient_sha256s": direction_hashes,
        "direction_quotient_sha256s_sha256": canonical_json_hash(direction_hashes),
        "direct_support_record_total": expected["direct_support_record_total"],
        "zero_tree_blocked_support_record_total": expected[
            "zero_tree_blocked_support_record_total"
        ],
        "actual_scalar_exponent_union_count": 296,
        "actual_scalar_exponent_union_sha256": expected["actual_union_sha256"],
        "direct_zero_mechanism": {
            "raw_Kira_literal_zero_required_for_every_row": True,
            "normalized_same_D_and_shifted_empty_required_for_every_row": True,
            "independent_canonical_route_dimreg_scaleless_theorem_required_for_every_row": True,
            "rowwise_annihilation_is_coefficient_independent": True,
            "GF1000033_nonzero_coefficient_values_consumed": False,
            "cross_prime_arithmetic_performed": False,
        },
        "blocked_zero_mechanism": {
            "operation": "P_LSZ_graph_space_projection_before_scalar_reduction",
            "blocked_descriptor_count": 906_315,
            "all_blocked_descriptors_have_only_P_LSZ_kernel_graph_preimages": True,
            "formal_external_graphs_called_scaleless_or_IBP_zero": False,
        },
        "combined_statement": "207 residual directions -> fixed-profile P_LSZ plus dimensional-regularization quotient zero",
        "claim_boundary": _expected_claim_boundary(),
    }
    certificate = make_artifact(
        artifact_type=CERTIFICATE_TYPE,
        spec_hash=spec_hash,
        payload=certificate_payload,
        upstream_hashes=[
            stage_a.audit["content_hash"],
            kira.artifact["content_hash"],
            route["content_hash"],
            blocker["content_hash"],
            lsz.certificate_hash,
            lsz.clean_hash,
            *direction_hashes,
        ],
    )
    return _Computed(
        map_audit=stage_a.audit,
        kira_witness=kira.artifact,
        route_witness=route,
        blocker=blocker,
        direction_quotients=tuple(direction_artifacts),
        certificate=certificate,
    )


def _compute(
    spec: Mapping[str, Any],
    *,
    stage_a_artifact_root: Path,
    lsz_artifact_root: Path,
    dynamic_kira_artifact_root: str | Path,
) -> _Computed:
    spec_hash = stage_spec_hash(spec)
    stage_a = _consume_stage_a_formal_maps(spec, stage_a_artifact_root, spec_hash)
    lsz = _consume_lsz_projection(spec, lsz_artifact_root)
    if stage_a.descriptor_dictionary_sha256 != spec["upstream_lsz_projection"][
        "descriptor_dictionary_sha256"
    ]:
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            "Stage-A and LSZ descriptor dictionaries differ"
        )
    kira = _verify_dynamic_kira_after_stage_a(
        spec, dynamic_kira_artifact_root, stage_a, spec_hash
    )
    route = _build_route_witness(spec, stage_a, kira, spec_hash)
    return _build_quotient_artifacts(spec, stage_a, lsz, kira, route, spec_hash)


def _atomic_store(root: Path, artifact: Mapping[str, Any]) -> Path:
    content_hash = verify_artifact(artifact)
    path = root / artifact["artifact_type"] / f"{content_hash}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = canonical_json_bytes(dict(artifact)) + b"\n"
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
        except FileExistsError:
            existing = read_artifact(path, expected_content_hash=content_hash)
            if canonical_json_bytes(existing) != canonical_json_bytes(dict(artifact)):
                raise StageSAll207FixedProfileLSZDimregQuotientError(
                    f"immutable artifact conflict at {path}"
                )
    finally:
        temporary.unlink(missing_ok=True)
    return path


def _all_artifacts(computed: _Computed) -> list[dict[str, Any]]:
    return [
        computed.map_audit,
        computed.kira_witness,
        computed.route_witness,
        computed.blocker,
        *computed.direction_quotients,
        computed.certificate,
    ]


def _store_computed(root: Path, computed: _Computed) -> None:
    for artifact in _all_artifacts(computed):
        _atomic_store(root, artifact)


def _verify_stored(root: Path, computed: _Computed, spec_hash: str) -> None:
    for artifact in _all_artifacts(computed):
        stored = _strict_cas_read(
            root,
            artifact["artifact_type"],
            artifact["content_hash"],
            spec_hash,
        )
        if canonical_json_bytes(stored) != canonical_json_bytes(artifact):
            raise StageSAll207FixedProfileLSZDimregQuotientError(
                f"strict replay differs for {artifact['artifact_type']}"
            )


def _resolve_non_kira_root(path: str | Path, label: str) -> Path:
    try:
        return Path(path).resolve(strict=True)
    except OSError as exc:
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            f"cannot resolve {label}: {exc}"
        ) from exc


def build_stage_s_all207_fixed_profile_lsz_dimreg_quotient(
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    stage_a_artifact_root: str | Path = DEFAULT_STAGE_A_ARTIFACT_ROOT,
    lsz_artifact_root: str | Path = DEFAULT_LSZ_ARTIFACT_ROOT,
    dynamic_kira_artifact_root: str | Path = DEFAULT_DYNAMIC_KIRA_ARTIFACT_ROOT,
) -> dict[str, Any]:
    resolved_spec = _resolve_non_kira_root(spec_path, "StageSpec")
    frozen_spec_bytes = resolved_spec.read_bytes()
    spec = load_stage_spec(resolved_spec)
    output = Path(artifact_root).resolve(strict=False)
    stage_a_root = _resolve_non_kira_root(stage_a_artifact_root, "Stage-A CAS")
    lsz_root = _resolve_non_kira_root(lsz_artifact_root, "LSZ CAS")
    computed = _compute(
        spec,
        stage_a_artifact_root=stage_a_root,
        lsz_artifact_root=lsz_root,
        dynamic_kira_artifact_root=dynamic_kira_artifact_root,
    )
    if resolved_spec.read_bytes() != frozen_spec_bytes:
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            "StageSpec changed during build"
        )
    _store_computed(output, computed)
    return {
        "ok": True,
        "status": STATUS,
        "spec_sha256": stage_spec_hash(spec),
        "map_consumption_audit_sha256": computed.map_audit["content_hash"],
        "dynamic_kira_296_zero_witness_sha256": computed.kira_witness[
            "content_hash"
        ],
        "canonical_route_296_scaleless_witness_sha256": computed.route_witness[
            "content_hash"
        ],
        "generic_profile_extension_blocker_sha256": computed.blocker[
            "content_hash"
        ],
        "direction_quotient_count": len(computed.direction_quotients),
        "certificate_sha256": computed.certificate["content_hash"],
        "fixed_all_plus_profile_207_quotient_zero": True,
        "formal_CAS_promotion_authorized_by_builder": False,
    }


def replay_stage_s_all207_fixed_profile_lsz_dimreg_quotient(
    certificate_sha256: str,
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    stage_a_artifact_root: str | Path = DEFAULT_STAGE_A_ARTIFACT_ROOT,
    lsz_artifact_root: str | Path = DEFAULT_LSZ_ARTIFACT_ROOT,
    dynamic_kira_artifact_root: str | Path = DEFAULT_DYNAMIC_KIRA_ARTIFACT_ROOT,
) -> dict[str, Any]:
    certificate_sha256 = _require_hash(certificate_sha256, "certificate")
    resolved_spec = _resolve_non_kira_root(spec_path, "StageSpec")
    frozen_spec_bytes = resolved_spec.read_bytes()
    spec = load_stage_spec(resolved_spec)
    spec_hash = stage_spec_hash(spec)
    output = _resolve_non_kira_root(artifact_root, "quotient CAS")
    stage_a_root = _resolve_non_kira_root(stage_a_artifact_root, "Stage-A CAS")
    lsz_root = _resolve_non_kira_root(lsz_artifact_root, "LSZ CAS")
    computed = _compute(
        spec,
        stage_a_artifact_root=stage_a_root,
        lsz_artifact_root=lsz_root,
        dynamic_kira_artifact_root=dynamic_kira_artifact_root,
    )
    if computed.certificate["content_hash"] != certificate_sha256:
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            "requested certificate differs from live recomputation"
        )
    _verify_stored(output, computed, spec_hash)
    if resolved_spec.read_bytes() != frozen_spec_bytes:
        raise StageSAll207FixedProfileLSZDimregQuotientError(
            "StageSpec changed during replay"
        )
    clean_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "certificate_sha256": certificate_sha256,
        "formal_stage_a_batch_and_clean_live_reopened": True,
        "all_207_formal_stage_a_direction_maps_live_reopened": True,
        "actual_296_union_and_every_direction_subset_live_revalidated": True,
        "DynamicKira_opened_only_after_stage_a_validation_barrier": True,
        "all_296_raw_literal_zero_rules_live_reparsed": True,
        "all_296_normalized_same_D_and_shifted_empty_rows_live_revalidated": True,
        "all_296_independent_canonical_route_scaleless_proofs_live_rebuilt": True,
        "formal_LSZ_certificate_and_clean_replay_live_reopened": True,
        "all_207_direction_quotients_rebuilt_byte_identical": True,
        "GF1000033_nonzero_coefficients_consumed": False,
        "cross_prime_arithmetic_performed": False,
        "generic_profile_or_helicity_claim": False,
        "scientific_full_numerator_certificate": False,
    }
    clean = make_artifact(
        artifact_type=CLEAN_REPLAY_TYPE,
        spec_hash=spec_hash,
        payload=clean_payload,
        upstream_hashes=[
            certificate_sha256,
            computed.map_audit["content_hash"],
            computed.kira_witness["content_hash"],
            computed.route_witness["content_hash"],
            computed.blocker["content_hash"],
            *[artifact["content_hash"] for artifact in computed.direction_quotients],
        ],
    )
    _atomic_store(output, clean)
    return {
        "ok": True,
        "status": STATUS,
        "certificate_sha256": certificate_sha256,
        "clean_replay_sha256": clean["content_hash"],
        "direction_quotient_count": 207,
        "fixed_all_plus_profile_207_quotient_zero": True,
        "formal_CAS_promotion_authorized_by_replay": False,
    }


__all__ = [
    "BLOCKER_TYPE",
    "CERTIFICATE_TYPE",
    "CLEAN_REPLAY_TYPE",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_DYNAMIC_KIRA_ARTIFACT_ROOT",
    "DEFAULT_LSZ_ARTIFACT_ROOT",
    "DEFAULT_SPEC_PATH",
    "DEFAULT_STAGE_A_ARTIFACT_ROOT",
    "DIRECTION_QUOTIENT_TYPE",
    "KIRA_WITNESS_TYPE",
    "MAP_AUDIT_TYPE",
    "ROUTE_WITNESS_TYPE",
    "STAGE_ID",
    "STATUS",
    "StageSAll207FixedProfileLSZDimregQuotientError",
    "build_stage_s_all207_fixed_profile_lsz_dimreg_quotient",
    "independent_route_scaleless_class",
    "load_stage_spec",
    "replay_stage_s_all207_fixed_profile_lsz_dimreg_quotient",
    "stage_spec_hash",
    "validate_stage_spec",
]
