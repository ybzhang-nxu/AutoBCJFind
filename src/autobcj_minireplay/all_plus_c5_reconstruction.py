"""Ten-point all-plus NLO prediction and finite-field C5 reconstruction.

The production path is answer-blind.  It specializes the symbolic Kira table
at five parity pairs, freezes all ten integrated predictions, solves a
predeclared four-column C5 ansatz on the first three pairs, and only then
unseals two holdout pairs.  The isolated BDK target is read in a later DAG
node, after the complete pre-target certificate exists.

The reconstruction is a theorem only inside the declared four-dimensional
ansatz over GF(1000033).  Locality, absence of extra Mandelstam denominators,
and a rational-function identity over Q remain assumptions, not conclusions.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from math import isqrt
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

import yaml

from .all_plus_nlo_smoke import (
    LOG_LETTERS,
    PRIME,
    audit_R12345_S12345_column_equality,
    audit_u2_lsz_projection_extension,
    predict_regular_nlo_points,
)
from .artifact_dag import (
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    make_bundle_manifest,
    read_artifact,
    verify_artifact,
    verify_bundle_manifest,
    write_artifact,
)
from .conventions import convention_spec_hash, load_convention_spec
from .helicity_kinematics import (
    SpinorPoint,
    angle_bracket,
    helicity_polarization,
    tr5,
)
from .rational_reconstruction import reconstruct_rational_vector
from .stage04i.explicit_tree import T2_BACKEND_ID, explicit_tree_amplitude
from .stage04i.finite_field import FFOps
from .symbolic_dynamic_kira_reduction import (
    specialize_and_reweight_symbolic_inventory,
)


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/all_plus_ten_point_c5_reconstruction_5pt.yaml"
DEFAULT_ARTIFACT_ROOT = ROOT / "artifacts"
DEFAULT_MANIFEST_PATH = (
    DEFAULT_ARTIFACT_ROOT / "all_plus_ten_point_c5_reconstruction_bundle.json"
)

STAGE_PATH = "all-plus-ten-point-c5-reconstruction/dag/stage_spec.json"
INPUT_EVIDENCE_PATH = (
    "all-plus-ten-point-c5-reconstruction/dag/input_evidence.json"
)
PREDICTION_PATH = (
    "all-plus-ten-point-c5-reconstruction/dag/ten_point_prediction.json"
)
TRAINING_VIEW_PATH = (
    "all-plus-ten-point-c5-reconstruction/dag/training_view.json"
)
RECONSTRUCTION_PATH = (
    "all-plus-ten-point-c5-reconstruction/dag/gf_reconstruction_solution.json"
)
HOLDOUT_PATH = (
    "all-plus-ten-point-c5-reconstruction/dag/sealed_holdout_audit.json"
)
PRETARGET_CERTIFICATE_PATH = (
    "all-plus-ten-point-c5-reconstruction/certificates/"
    "AllPlusTenPointC5PreTargetCertificate.json"
)
TARGET_SNAPSHOT_PATH = (
    "all-plus-ten-point-c5-reconstruction/dag/post_audit_target_snapshot.json"
)
FINAL_CERTIFICATE_PATH = (
    "all-plus-ten-point-c5-reconstruction/certificates/"
    "AllPlusTenPointC5FinalCertificate.json"
)

STAGE_ARTIFACT_TYPE = "AllPlusTenPointC5StageSpec"
INPUT_ARTIFACT_TYPE = "AllPlusTenPointC5InputEvidence"
PREDICTION_ARTIFACT_TYPE = "AllPlusTenPointNLOPredictionCommitment"
TRAINING_ARTIFACT_TYPE = "AllPlusC5TrainingView"
RECONSTRUCTION_ARTIFACT_TYPE = "AllPlusC5GFReconstructionSolution"
HOLDOUT_ARTIFACT_TYPE = "AllPlusC5SealedHoldoutAudit"
PRETARGET_ARTIFACT_TYPE = "AllPlusTenPointC5PreTargetCertificate"
TARGET_ARTIFACT_TYPE = "AllPlusTenPointPostAuditTargetSnapshot"
FINAL_ARTIFACT_TYPE = "AllPlusTenPointC5FinalCertificate"

PRETARGET_STATUS = (
    "ALL_PLUS_TEN_POINT_C5_GF_RECONSTRUCTION_HOLDOUT_VERIFIED_TARGET_UNREAD"
)
AUTHORIZED_STATUS = (
    "ALL_PLUS_TEN_POINT_C5_GF_RECONSTRUCTION_HOLDOUT_TARGET_VERIFIED"
)
INVARIANTS = ("s12", "s23", "s34", "s45", "s51")
POINT_IDS = (
    "seed-3101-sheet-positive",
    "seed-3101-sheet-negative",
    "seed-3253-sheet-positive",
    "seed-3253-sheet-negative",
    "seed-3469-sheet-positive",
    "seed-3469-sheet-negative",
    "seed-3671-sheet-positive",
    "seed-3671-sheet-negative",
    "seed-3907-sheet-positive",
    "seed-3907-sheet-negative",
)
TRAINING_POINT_IDS = POINT_IDS[:6]
HOLDOUT_POINT_IDS = POINT_IDS[6:]
BASIS_ORDER = (
    "cyclic_sum_s_i_squared",
    "cyclic_sum_s_i_s_i_plus_1",
    "cyclic_sum_s_i_s_i_plus_2",
    "tr5",
)


class AllPlusC5ReconstructionError(ValueError):
    """Raised for stale inputs, rank failure, leakage, or overclaiming."""


@dataclass(frozen=True)
class AllPlusC5ReconstructionVerification:
    manifest_hash: str
    final_certificate_hash: str
    pretarget_certificate_hash: str
    prediction_hash: str
    reconstruction_hash: str
    holdout_hash: str
    target_snapshot_hash: str
    spec_hash: str
    raw_values: tuple[int, ...]
    normalized_values: tuple[int, ...]
    coefficient_residues: tuple[int, ...]
    coefficient_fractions: tuple[str, ...]
    training_rank: int
    training_nullity: int
    holdout_residuals: tuple[int, ...]
    target_residuals: tuple[int, ...]
    status: str
    gate1a_complete: bool
    gate1_complete: bool


def _plain(value: Any) -> Any:
    return json.loads(canonical_json_bytes(value).decode("utf-8"))


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise AllPlusC5ReconstructionError(
            f"{label} schema mismatch: missing={missing}, extra={extra}"
        )


def _require_hash(value: Any, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or value != value.lower()
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise AllPlusC5ReconstructionError(f"{label} must be a lowercase SHA-256")
    return value


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    _exact_keys(
        spec,
        {
            "schema_version",
            "stage_id",
            "upstream",
            "post_audit_target",
            "prediction_scope",
            "sampling_schema",
            "function_ansatz",
            "integral_contract",
            "normalization_contract",
            "claim_boundary",
            "artifact_chain",
        },
        "AllPlusTenPointC5StageSpec",
    )
    if spec["schema_version"] != 1 or spec["stage_id"] != (
        "5pt-all-plus-ten-point-c5-gf-reconstruction-v1"
    ):
        raise AllPlusC5ReconstructionError("unsupported ten-point C5 StageSpec")

    upstream = spec["upstream"]
    if not isinstance(upstream, Mapping):
        raise AllPlusC5ReconstructionError("upstream must be a mapping")
    _exact_keys(
        upstream,
        {
            "ten_point_affine_family_data",
            "ten_point_affine_family_certificate",
            "symbolic_reduction_table",
            "symbolic_reduction_certificate",
            "symbolic_reduction_manifest",
            "lsz_authorization",
            "shifted_pentagon_theorem",
            "scalar_toolchain",
            "color_assembly",
            "helicity_points",
            "conventions",
        },
        "upstream",
    )
    pins = {
        "ten_point_affine_family_data": "433bc29d929a1bc981de00b1d7156143374dd1b1ae6c5949c7d33fd9fae38036",
        "ten_point_affine_family_certificate": "7105b031bc3c61a85770b5560d7ccc4530c8dd4558dfa71abdfa8ca6ad8a0c0f",
        "symbolic_reduction_table": "5b7ce38dd7cafceb6f1d96605ccca0b7509019dcb87239f65fb56d5e3b628951",
        "symbolic_reduction_certificate": "b0e1da15e52cf19e58ca0c2415ad2b10745b0cc6947bb8b8b7ac1e02637a4c1c",
        "symbolic_reduction_manifest": "7cbd306025e28b93d34fc883450f00e552170095533024a797cedff9130457bf",
        "lsz_authorization": "84a6b22c0b640d9c3de0de544deaff8f1339ec32ddbaba4c2eb3d30070b6b245",
        "shifted_pentagon_theorem": "ed71ad19b09450f33f6c09ef3181b309d8a3f2e87776323637b7603eff12a554",
        "scalar_toolchain": "e05b3dc05cfba9f299d0b78dd5e597d30da70ca2d4f9ac2e2065924b9e7ec606",
        "color_assembly": "63c460900b7fa417c3c07c3c4eb748b5b29ebe818225cd91f34a94bda428b5a1",
        "helicity_points": "e8e644775766d0bc8c6a57858534eecd9a639954b1ec647181ff77fa68939f8c",
    }
    for label, content_hash in pins.items():
        record = upstream[label]
        if not isinstance(record, Mapping):
            raise AllPlusC5ReconstructionError(f"upstream.{label} must be a mapping")
        required = {"path", "artifact_type", "spec_sha256", "content_sha256"}
        if label == "helicity_points":
            required |= {"bundle_path", "bundle_sha256"}
        if set(record) != required:
            raise AllPlusC5ReconstructionError(f"upstream.{label} schema changed")
        if record["content_sha256"] != content_hash:
            raise AllPlusC5ReconstructionError(f"upstream.{label} content pin changed")
        _require_hash(record["spec_sha256"], f"upstream.{label}.spec_sha256")
    if upstream["helicity_points"]["bundle_sha256"] != (
        "b8863b42cdec7b63af772b9031babaf7f2095ca552791d007ef6b086781ad3d9"
    ):
        raise AllPlusC5ReconstructionError("helicity bundle pin changed")
    if dict(upstream["conventions"]) != {
        "path": "specs/conventions_5pt.yaml",
        "canonical_sha256": "0717c04379ae9013feded17b5e462fd25debef52d2b36d521238c619b924424f",
    }:
        raise AllPlusC5ReconstructionError("convention pin changed")

    target = spec["post_audit_target"]
    if not isinstance(target, Mapping) or dict(target) != {
        "path": "artifacts/all-plus-benchmark/AllPlusPostAuditTargetCertificate.json",
        "artifact_type": "five_point_all_plus_post_audit_target_certificate",
        "spec_sha256": "55531d32d41bb3aecb9a129b7da1641c46dc994dff964e3d9b4d0005bc400fa3",
        "content_sha256": "5c55f2a05267af9fb4a6660f34e5bec8fa3cd9cbc1566bbd023c4dc7286a703e",
        "read_order": (
            "only_after_ten_predictions_reconstruction_and_sealed_holdout_are_frozen"
        ),
    }:
        raise AllPlusC5ReconstructionError("post-audit target contract changed")

    prediction = spec["prediction_scope"]
    if (
        not isinstance(prediction, Mapping)
        or tuple(prediction.get("point_ids", ())) != POINT_IDS
        or prediction.get("base_seeds") != [3101, 3253, 3469, 3671, 3907]
        or prediction.get("parity_sheets") != ["positive", "negative"]
        or prediction.get("prime") != PRIME
        or prediction.get("u") != 2
        or prediction.get("D_spin") != 4
        or prediction.get("source_inventory_count_per_point") != 472
        or prediction.get("canonical_master_count") != 11
        or prediction.get("color_ring_column") != "R_12345"
        or prediction.get("leading_single_trace_column") != "S_12345"
    ):
        raise AllPlusC5ReconstructionError("prediction scope changed")

    sampling = spec["sampling_schema"]
    if not isinstance(sampling, Mapping):
        raise AllPlusC5ReconstructionError("sampling_schema must be a mapping")
    _exact_keys(
        sampling, {"original_requested_design", "pre_prediction_amendment"}, "sampling"
    )
    original = sampling["original_requested_design"]
    amendment = sampling["pre_prediction_amendment"]
    if (
        original.get("training_base_seeds") != [3101, 3253]
        or original.get("training_sheet_count") != 4
        or original.get("declared_basis_dimension") != 4
        or original.get("theoretical_rank_upper_bound") != 3
        or original.get("accepted_for_production") is not False
    ):
        raise AllPlusC5ReconstructionError("two-seed obstruction record changed")
    if (
        amendment.get("amendment_id")
        != "two_seed_rank_obstruction_to_three_seed_full_rank_v1"
        or amendment.get("timing")
        != "before_any_ten_point_finite_prediction_or_post_audit_target_read"
        or tuple(amendment.get("training_point_ids", ())) != TRAINING_POINT_IDS
        or tuple(amendment.get("sealed_holdout_point_ids", ())) != HOLDOUT_POINT_IDS
        or amendment.get("training_base_seeds") != [3101, 3253, 3469]
        or amendment.get("sealed_holdout_base_seeds") != [3671, 3907]
        or amendment.get("required_training_rank") != 4
        or amendment.get("required_training_nullity") != 0
        or amendment.get("holdout_values_visible_to_solver") is not False
    ):
        raise AllPlusC5ReconstructionError("pre-prediction sampling amendment changed")

    ansatz = spec["function_ansatz"]
    assumptions = {
        "after_PT_stripping_the_finite_answer_is_a_homogeneous_dimension_four_C5_invariant_polynomial",
        "no_additional_Mandelstam_denominators_occur",
        "coefficient_vector_is_constant_over_the_declared_five_point_family",
        "no_basis_terms_outside_the_predeclared_four_columns_occur",
    }
    if (
        not isinstance(ansatz, Mapping)
        or ansatz.get("ansatz_id") != "C5_invariant_dimension_four_polynomial_v1"
        or ansatz.get("strip_factor")
        != "PT_denominator_product_angle_12_23_34_45_51"
        or ansatz.get("strip_operation")
        != "stripped_finite=normalized_finite*PT_denominator"
        or tuple(ansatz.get("basis_order", ())) != BASIS_ORDER
        or set(ansatz.get("assumptions", ())) != assumptions
        or ansatz.get("assumptions_proved_by_this_stage") is not False
        or ansatz.get("coefficient_domain") != "GF(1000033)"
    ):
        raise AllPlusC5ReconstructionError("C5 ansatz or assumption boundary changed")

    integral = spec["integral_contract"]
    if (
        integral.get("dimension_substitution") != "d=4-2*epsilon"
        or tuple(integral.get("formal_log_letters", ())) != LOG_LETTERS
        or integral.get("box_coefficient_expansion_through") != "epsilon^2"
        or integral.get("bubble_coefficient_expansion_through") != "epsilon^1"
        or integral.get("required_pole_residual") != 0
        or integral.get("required_each_formal_log_residual") != 0
        or integral["p5_scope"]["unconditional_function_level_omission"] is not False
    ):
        raise AllPlusC5ReconstructionError("integral or P5 scope changed")
    normalization = spec["normalization_contract"]
    if dict(normalization) != {
        "source_graph_coupling": "(g/sqrt(2))^(n-2+2L)",
        "independent_tree_exponent": "n-2",
        "n": 5,
        "L": 1,
        "derived_sqrt2_exponent": 5,
        "exponent_selected_without_target": True,
    }:
        raise AllPlusC5ReconstructionError("normalization contract changed")

    boundary = spec["claim_boundary"]
    required_true = {
        "ten_sheet_NLO_prediction_complete",
        "five_base_points_complete",
        "u2_LSZ_projection_reaudited_for_all_ten_points",
        "all_plus_tree_zero_reaudited_for_all_ten_points",
        "C5_GF_reconstruction_unique_within_declared_ansatz",
        "sealed_holdout_complete",
        "all_ten_post_audit_target_residuals_zero",
    }
    required_false = {
        "locality_or_no_extra_denominator_assumptions_proved",
        "rational_function_completeness_outside_declared_basis",
        "function_identity_over_Q_proved",
        "exact_in_epsilon_complete",
        "path_B_complete",
        "general_ansatz_complete",
        "gate1a_complete",
        "gate1_complete",
    }
    if (
        boundary.get("authorized_status") != AUTHORIZED_STATUS
        or any(boundary.get(key) is not True for key in required_true)
        or any(boundary.get(key) is not False for key in required_false)
        or set(boundary) != {"authorized_status", *required_true, *required_false}
    ):
        raise AllPlusC5ReconstructionError("claim boundary changed")
    if list(spec["artifact_chain"]) != [
        STAGE_ARTIFACT_TYPE,
        INPUT_ARTIFACT_TYPE,
        PREDICTION_ARTIFACT_TYPE,
        TRAINING_ARTIFACT_TYPE,
        RECONSTRUCTION_ARTIFACT_TYPE,
        HOLDOUT_ARTIFACT_TYPE,
        PRETARGET_ARTIFACT_TYPE,
        TARGET_ARTIFACT_TYPE,
        FINAL_ARTIFACT_TYPE,
    ]:
        raise AllPlusC5ReconstructionError("artifact chain changed")


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    try:
        parsed = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise AllPlusC5ReconstructionError(f"cannot load C5 StageSpec: {exc}") from exc
    if not isinstance(parsed, Mapping):
        raise AllPlusC5ReconstructionError("C5 StageSpec must be a mapping")
    spec = _plain(dict(parsed))
    validate_stage_spec(spec)
    return spec


def stage_spec_hash(spec: Mapping[str, Any]) -> str:
    validate_stage_spec(spec)
    return canonical_json_hash(dict(spec))


def _resolve(path: str) -> Path:
    candidate = (ROOT / path).resolve()
    try:
        candidate.relative_to(ROOT)
    except ValueError as exc:
        raise AllPlusC5ReconstructionError(f"path escapes repository: {path}") from exc
    return candidate


def _read_pinned_artifact(record: Mapping[str, Any]) -> dict[str, Any]:
    artifact = read_artifact(
        _resolve(str(record["path"])),
        expected_content_hash=str(record["content_sha256"]),
    )
    if artifact["artifact_type"] != record["artifact_type"]:
        raise AllPlusC5ReconstructionError(f"wrong artifact type at {record['path']}")
    if artifact["spec_hash"] != record["spec_sha256"]:
        raise AllPlusC5ReconstructionError(f"wrong spec hash at {record['path']}")
    return artifact


def _point_from_payload(payload: Mapping[str, Any]) -> SpinorPoint:
    return SpinorPoint(
        prime=payload["prime"],
        square_root_two=payload["square_root_two"],
        imaginary_unit=payload["imaginary_unit"],
        seed=payload["seed"],
        attempt=payload["attempt"],
        parity_sheet=payload["parity_sheet"],
        lambdas=tuple(tuple(value) for value in payload["lambdas"]),
        tilde_lambdas=tuple(tuple(value) for value in payload["tilde_lambdas"]),
    )


def _rank_rref(
    matrix: Sequence[Sequence[int]],
    rhs: Sequence[int] | None = None,
    *,
    prime: int = PRIME,
) -> dict[str, Any]:
    if not matrix or any(len(row) != len(matrix[0]) for row in matrix):
        raise AllPlusC5ReconstructionError("matrix must be nonempty and rectangular")
    if rhs is not None and len(rhs) != len(matrix):
        raise AllPlusC5ReconstructionError("RHS length differs from matrix")
    width = len(matrix[0])
    rows = [
        [value % prime for value in row]
        + ([] if rhs is None else [rhs[index] % prime])
        for index, row in enumerate(matrix)
    ]
    labels = list(range(len(rows)))
    pivot_columns: list[int] = []
    pivot_source_rows: list[int] = []
    pivot_row = 0
    for column in range(width):
        selected = next(
            (index for index in range(pivot_row, len(rows)) if rows[index][column]),
            None,
        )
        if selected is None:
            continue
        rows[pivot_row], rows[selected] = rows[selected], rows[pivot_row]
        labels[pivot_row], labels[selected] = labels[selected], labels[pivot_row]
        inverse = pow(rows[pivot_row][column], -1, prime)
        rows[pivot_row] = [value * inverse % prime for value in rows[pivot_row]]
        for index in range(len(rows)):
            if index == pivot_row or rows[index][column] == 0:
                continue
            factor = rows[index][column]
            rows[index] = [
                (left - factor * right) % prime
                for left, right in zip(rows[index], rows[pivot_row])
            ]
        pivot_columns.append(column)
        pivot_source_rows.append(labels[pivot_row])
        pivot_row += 1
        if pivot_row == len(rows):
            break
    rank = len(pivot_columns)
    return {
        "rank": rank,
        "nullity": width - rank,
        "pivot_columns": pivot_columns,
        "pivot_source_rows": pivot_source_rows,
        "rref": rows,
    }


def _determinant_mod(matrix: Sequence[Sequence[int]], prime: int = PRIME) -> int:
    size = len(matrix)
    if size == 0 or any(len(row) != size for row in matrix):
        raise AllPlusC5ReconstructionError("determinant requires a square matrix")
    rows = [[value % prime for value in row] for row in matrix]
    determinant = 1
    for column in range(size):
        selected = next(
            (index for index in range(column, size) if rows[index][column]), None
        )
        if selected is None:
            return 0
        if selected != column:
            rows[column], rows[selected] = rows[selected], rows[column]
            determinant = -determinant
        pivot = rows[column][column]
        determinant = determinant * pivot % prime
        inverse = pow(pivot, -1, prime)
        for index in range(column + 1, size):
            factor = rows[index][column] * inverse % prime
            for offset in range(column, size):
                rows[index][offset] = (
                    rows[index][offset] - factor * rows[column][offset]
                ) % prime
    return determinant % prime


def _kinematic_record(
    family_point: Mapping[str, Any], point_payload: Mapping[str, Any]
) -> dict[str, Any]:
    if family_point["point_id"] != point_payload["point_id"]:
        raise AllPlusC5ReconstructionError("family/helicity point mismatch")
    if family_point["helicity_point_payload_sha256"] != canonical_json_hash(
        dict(point_payload)
    ):
        raise AllPlusC5ReconstructionError("family point helicity hash changed")
    point = _point_from_payload(point_payload)
    invariants = [
        2 * value % PRIME for value in family_point["adjacent_dot_products_mod_prime"]
    ]
    pt_denominator = 1
    for index in range(5):
        pt_denominator = (
            pt_denominator * angle_bracket(point, index, (index + 1) % 5)
        ) % PRIME
    if pt_denominator == 0:
        raise AllPlusC5ReconstructionError("PT denominator vanished")
    tr5_value = tr5(point)
    if tr5_value != point_payload["kinematic_audit"]["levi_civita_tr5"]:
        raise AllPlusC5ReconstructionError("live tr5 differs from point audit")
    basis = [
        sum(value * value for value in invariants) % PRIME,
        sum(invariants[i] * invariants[(i + 1) % 5] for i in range(5)) % PRIME,
        sum(invariants[i] * invariants[(i + 2) % 5] for i in range(5)) % PRIME,
        tr5_value,
    ]
    return {
        "point_id": family_point["point_id"],
        "seed": family_point["seed"],
        "parity_sheet": family_point["parity_sheet"],
        "adjacent_invariants_mod_prime": dict(zip(INVARIANTS, invariants)),
        "tr5_mod_prime": tr5_value,
        "PT_denominator_mod_prime": pt_denominator,
        "basis_order": list(BASIS_ORDER),
        "basis_row_mod_prime": basis,
        "basis_row_sha256": canonical_json_hash(basis),
        "helicity_point_payload_sha256": family_point[
            "helicity_point_payload_sha256"
        ],
    }


def _tree_zero_audit(point_payloads: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    records = []
    for payload in point_payloads:
        point = _point_from_payload(payload)
        ops = FFOps(point.prime, 4)
        for offset in (1, 2):
            polarizations = tuple(
                helicity_polarization(point, leg, 1, (leg + offset) % 5)
                for leg in range(5)
            )
            value = explicit_tree_amplitude(ops, point.momenta, polarizations)
            if value:
                raise AllPlusC5ReconstructionError("all-plus tree check is nonzero")
            records.append(
                {
                    "point_id": point.point_id,
                    "seed": point.seed,
                    "parity_sheet": point.parity_sheet,
                    "reference_offset": offset,
                    "tree_value_mod_prime": value,
                    "passed": True,
                }
            )
    return {
        "backend": T2_BACKEND_ID,
        "helicities": [1, 1, 1, 1, 1],
        "point_count": len(point_payloads),
        "check_count": len(records),
        "records": records,
        "records_sha256": canonical_json_hash(records),
        "all_zero": True,
        "independent_of_loop_state_parameter_u": True,
        "reason": "the exact T2 tree object contains no loop-state trace",
    }


def _load_pre_target_inputs(spec: Mapping[str, Any]) -> dict[str, Any]:
    """Load and validate every input except the isolated all-plus target."""

    upstream = spec["upstream"]
    artifacts = {
        label: _read_pinned_artifact(record)
        for label, record in upstream.items()
        if label != "conventions"
        and isinstance(record, Mapping)
        and "content_sha256" in record
    }
    family_data = artifacts["ten_point_affine_family_data"]
    family_certificate = artifacts["ten_point_affine_family_certificate"]
    if family_certificate["upstream_hashes"] != [family_data["content_hash"]] or (
        family_certificate["payload"]["data_artifact_sha256"]
        != family_data["content_hash"]
    ):
        raise AllPlusC5ReconstructionError("ten-point family certificate does not bind data")
    family_points = family_data["payload"]["point_families"]
    if (
        len(family_points) != 10
        or tuple(point["point_id"] for point in family_points) != POINT_IDS
        or any(point["prime"] != PRIME for point in family_points)
    ):
        raise AllPlusC5ReconstructionError("ten-point family order or field changed")
    if family_data["payload"]["aggregate_exact_audit"]["point_count"] != 10:
        raise AllPlusC5ReconstructionError("ten-point aggregate audit changed")

    symbolic_table = artifacts["symbolic_reduction_table"]
    symbolic_certificate = artifacts["symbolic_reduction_certificate"]
    table_payload = symbolic_table["payload"]
    if (
        table_payload["status"] != "SYMBOLIC_SINGLE_KIRA_REDUCTION_TABLE_VERIFIED"
        or table_payload["source_coverage"]["source_count"] != 472
        or table_payload["reuse_boundary"][
            "arbitrary_generic_adjacent_invariant_specialization_supported"
        ]
        is not True
        or symbolic_certificate["payload"]["table"]["content_sha256"]
        != symbolic_table["content_hash"]
        or symbolic_certificate["payload"]["API"]["function"]
        != "specialize_and_reweight_symbolic_inventory"
    ):
        raise AllPlusC5ReconstructionError("symbolic reduction API evidence changed")
    symbolic_manifest_path = _resolve(upstream["symbolic_reduction_manifest"]["path"])
    verify_bundle_manifest(
        symbolic_manifest_path, bundle_root=symbolic_manifest_path.parent
    )

    helicity_record = upstream["helicity_points"]
    helicity_bundle_path = _resolve(helicity_record["bundle_path"])
    helicity_bundle = read_artifact(
        helicity_bundle_path,
        expected_content_hash=helicity_record["bundle_sha256"],
    )
    verify_bundle_manifest(helicity_bundle_path, bundle_root=helicity_bundle_path.parent)
    helicity_stage = read_artifact(
        helicity_bundle_path.parent / "artifacts/helicity_kinematics_stage_spec.json"
    )
    if helicity_stage["content_hash"] not in {
        member["content_hash"] for member in helicity_bundle["payload"]["members"]
    }:
        raise AllPlusC5ReconstructionError("helicity StageSpec is outside its bundle")
    point_payloads = artifacts["helicity_points"]["payload"]["points"]
    point_by_id = {point["point_id"]: point for point in point_payloads}
    if tuple(point_by_id) != POINT_IDS:
        raise AllPlusC5ReconstructionError("helicity point order changed")

    convention = load_convention_spec(_resolve(upstream["conventions"]["path"]))
    if convention_spec_hash(convention) != upstream["conventions"][
        "canonical_sha256"
    ]:
        raise AllPlusC5ReconstructionError("live convention hash changed")
    stripping = convention.section("stripping")
    if stripping["coupling"] != (
        "with tilde_f graph vertices strip (g/sqrt(2))^(n-2+2L); "
        "at L=1 strip (g/sqrt(2))^n"
    ):
        raise AllPlusC5ReconstructionError("source coupling convention changed")

    lsz = artifacts["lsz_authorization"]
    if lsz["payload"]["status"] != "ALL_PLUS_LSZ_AMPUTATED_PROJECTION_AUTHORIZED":
        raise AllPlusC5ReconstructionError("upstream LSZ authorization is absent")
    lsz_root = _resolve("artifacts/external-bubble-lsz-projection")
    lsz_input = read_artifact(
        lsz_root / "dag/graph_and_tree_input_evidence.json",
        expected_content_hash=lsz["payload"]["lineage"][
            "graph_tree_input_evidence_sha256"
        ],
    )
    lsz_projection = read_artifact(
        lsz_root / "dag/lsz_linear_projection.json",
        expected_content_hash=lsz["payload"]["lineage"]["projection_sha256"],
    )
    scalar = artifacts["scalar_toolchain"]["payload"]
    if (
        scalar["status"] != "SCALAR_BUBBLE_TRIANGLE_BOX_EVALUATOR_DEPLOYED"
        or scalar["normalization"]["normalization_id"]
        != "qcdloop_native_rGamma_divided"
    ):
        raise AllPlusC5ReconstructionError("scalar toolchain evidence changed")
    theorem = artifacts["shifted_pentagon_theorem"]["payload"]
    if (
        theorem["status"] != "CONDITIONAL_THEOREM_VERIFIED"
        or theorem["theorem"]["shifted_integral_holomorphic_at_epsilon_zero"]
        is not True
        or theorem["exact_basis_boundary"]["P5_Dplus2_retained_exact"] is not True
        or theorem["default_actual_coefficient_assessment"]["omission_authorized"]
        is not False
    ):
        raise AllPlusC5ReconstructionError("P5 conditional theorem changed")
    return {
        "artifacts": artifacts,
        "family_points": family_points,
        "point_payloads": point_payloads,
        "point_by_id": point_by_id,
        "symbolic_manifest_path": symbolic_manifest_path,
        "symbolic_table": symbolic_table,
        "helicity_bundle": helicity_bundle,
        "helicity_stage": helicity_stage,
        "convention": convention,
        "lsz_input": lsz_input,
        "lsz_projection": lsz_projection,
    }


def _normalization_audit(inputs: Mapping[str, Any]) -> dict[str, Any]:
    stripping = inputs["convention"].section("stripping")
    tree_normalization = inputs["helicity_stage"]["payload"]["stage_spec"][
        "tree_audit"
    ]["backend_normalization"]
    if tree_normalization != "sqrt(2)^3*A5_T2=ParkeTaylor_--+++":
        raise AllPlusC5ReconstructionError("independent tree normalization changed")
    n = 5
    loop_order = 1
    tree_exponent = n - 2
    loop_power = n - 2 + 2 * loop_order
    if tree_exponent != 3 or loop_power != 5:
        raise AllPlusC5ReconstructionError("sqrt(2) exponent arithmetic failed")
    return {
        "n": n,
        "L": loop_order,
        "tree_exponent_n_minus_2": tree_exponent,
        "loop_vertex_increment_2L": 2 * loop_order,
        "loop_coupling_power": loop_power,
        "derived_sqrt2_exponent": loop_power,
        "source_coupling_convention": stripping["coupling"],
        "source_global_i_convention": stripping["global_i"],
        "source_leading_color_convention": stripping["leading_color"],
        "independent_tree_normalization": tree_normalization,
        "target_consumed": False,
        "known_coefficient_consumed": False,
    }


def _sampling_and_kinematic_audit(
    spec: Mapping[str, Any], inputs: Mapping[str, Any]
) -> dict[str, Any]:
    kinematic_records = [
        _kinematic_record(family, inputs["point_by_id"][family["point_id"]])
        for family in inputs["family_points"]
    ]
    first_two_matrix = [record["basis_row_mod_prime"] for record in kinematic_records[:4]]
    original_rank = _rank_rref(first_two_matrix)
    if original_rank["rank"] != 3 or original_rank["nullity"] != 1:
        raise AllPlusC5ReconstructionError("two-seed rank obstruction changed")
    training_matrix = [record["basis_row_mod_prime"] for record in kinematic_records[:6]]
    amended_rank = _rank_rref(training_matrix)
    if amended_rank["rank"] != 4 or amended_rank["nullity"] != 0:
        raise AllPlusC5ReconstructionError("three-seed training basis is not full rank")
    independent_rows = amended_rank["pivot_source_rows"][:4]
    minor = [training_matrix[index] for index in independent_rows]
    determinant = _determinant_mod(minor)
    if determinant == 0:
        raise AllPlusC5ReconstructionError("rank witness minor is singular")
    amendment = spec["sampling_schema"]["pre_prediction_amendment"]
    amendment_hash = canonical_json_hash(amendment)
    return {
        "basis_order": list(BASIS_ORDER),
        "kinematic_records": kinematic_records,
        "kinematic_records_sha256": canonical_json_hash(kinematic_records),
        "original_two_seed_obstruction": {
            "point_ids": list(POINT_IDS[:4]),
            "matrix": first_two_matrix,
            "matrix_sha256": canonical_json_hash(first_two_matrix),
            "theoretical_rank_upper_bound": 3,
            "live_rank": original_rank["rank"],
            "live_nullity": original_rank["nullity"],
            "pivot_columns": original_rank["pivot_columns"],
            "reason": spec["sampling_schema"]["original_requested_design"][
                "obstruction"
            ],
            "rejected_before_finite_outputs": True,
        },
        "pre_prediction_schema_amendment": {
            "record": amendment,
            "record_sha256": amendment_hash,
            "stage_spec_binds_amendment": True,
            "finite_predictions_read_before_amendment": False,
            "post_audit_target_read_before_amendment": False,
        },
        "amended_training_basis_rank_feasibility": {
            "point_ids": list(TRAINING_POINT_IDS),
            "matrix": training_matrix,
            "matrix_sha256": canonical_json_hash(training_matrix),
            "rank": amended_rank["rank"],
            "nullity": amended_rank["nullity"],
            "pivot_columns": amended_rank["pivot_columns"],
            "independent_source_rows": independent_rows,
            "nonzero_minor": minor,
            "nonzero_minor_determinant_mod_prime": determinant,
            "passed_before_finite_outputs": True,
        },
        "sealed_holdout_point_ids": list(HOLDOUT_POINT_IDS),
    }


def _input_evidence_payload(
    spec: Mapping[str, Any], inputs: Mapping[str, Any]
) -> dict[str, Any]:
    artifacts = inputs["artifacts"]
    sampling = _sampling_and_kinematic_audit(spec, inputs)
    color = audit_R12345_S12345_column_equality(artifacts["color_assembly"])
    u2_lsz = audit_u2_lsz_projection_extension(
        inputs["family_points"],
        artifacts["lsz_authorization"],
        inputs["lsz_input"],
        inputs["lsz_projection"],
    )
    if len(u2_lsz["point_records"]) != 10:
        raise AllPlusC5ReconstructionError("u=2 LSZ audit lacks ten points")
    tree = _tree_zero_audit(inputs["point_payloads"])
    if tree["check_count"] != 20:
        raise AllPlusC5ReconstructionError("tree-zero re-audit lacks 20 checks")
    normalization = _normalization_audit(inputs)
    scalar = artifacts["scalar_toolchain"]["payload"]
    theorem = artifacts["shifted_pentagon_theorem"]["payload"]
    table = artifacts["symbolic_reduction_table"]["payload"]
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "lineage": {
            label: artifact["content_hash"] for label, artifact in artifacts.items()
        }
        | {
            "helicity_bundle_sha256": inputs["helicity_bundle"]["content_hash"],
            "helicity_stage_sha256": inputs["helicity_stage"]["content_hash"],
            "conventions_canonical_sha256": convention_spec_hash(
                inputs["convention"]
            ),
            "lsz_graph_tree_input_evidence_sha256": inputs["lsz_input"][
                "content_hash"
            ],
            "lsz_linear_projection_sha256": inputs["lsz_projection"][
                "content_hash"
            ],
        },
        "sampling_schema_audit": sampling,
        "color_column_equality": color,
        "u2_lsz_projection_reaudit": u2_lsz,
        "all_plus_tree_zero_reaudit": tree,
        "normalization_derived_before_prediction_and_target": normalization,
        "symbolic_reweight_API": {
            "function": "specialize_and_reweight_symbolic_inventory",
            "table_status": table["status"],
            "table_content_sha256": artifacts["symbolic_reduction_table"][
                "content_hash"
            ],
            "source_count": table["source_coverage"]["source_count"],
            "symbolic_zero_count": table["source_coverage"]["symbolic_zero_count"],
            "arbitrary_generic_adjacent_invariant_specialization_supported": table[
                "reuse_boundary"
            ]["arbitrary_generic_adjacent_invariant_specialization_supported"],
            "dimension_symbol_preserved": table["coefficient_field"][
                "dimension_symbol_was_not_specialized"
            ],
        },
        "qcdloop_contract": {
            "normalization_id": scalar["normalization"]["normalization_id"],
            "integral_basis_bridge": scalar["normalization"][
                "integral_basis_bridge"
            ],
            "box": spec["integral_contract"]["qcdloop_one_mass_box"],
            "bubble": spec["integral_contract"]["qcdloop_massless_bubble"],
        },
        "p5_conditional_scope": {
            "source_status": theorem["status"],
            "shifted_integral_holomorphic_at_epsilon_zero": theorem["theorem"][
                "shifted_integral_holomorphic_at_epsilon_zero"
            ],
            "exact_basis_retains_P5_Dplus2": theorem["exact_basis_boundary"][
                "P5_Dplus2_retained_exact"
            ],
            "persistent_default_omission_authorized": theorem[
                "default_actual_coefficient_assessment"
            ]["omission_authorized"],
            "unconditional_function_level_omission": False,
        },
        "answer_blind_boundary": {
            "ten_point_finite_predictions_read": False,
            "known_coefficient_read": False,
            "post_audit_target_read": False,
            "sampling_amendment_frozen": True,
            "basis_frozen": True,
        },
    }


def _symbolic_reweight_provider(manifest_path: Path):
    def provider(
        source_weights: Mapping[tuple[int, int, int, int, int], int],
        *,
        point: Mapping[str, Any],
        symbolic_table: Mapping[str, Any] | None,
    ) -> Mapping[str, Any]:
        if symbolic_table is None or symbolic_table.get("content_sha256") != (
            "5b7ce38dd7cafceb6f1d96605ccca0b7509019dcb87239f65fb56d5e3b628951"
        ):
            raise AllPlusC5ReconstructionError("symbolic table marker changed")
        invariants = {
            name: 2 * value % point["prime"]
            for name, value in zip(
                INVARIANTS, point["adjacent_dot_products_mod_prime"]
            )
        }
        result = specialize_and_reweight_symbolic_inventory(
            source_weights,
            invariants,
            point["prime"],
            manifest_path=manifest_path,
            verify_raw_bundle=False,
        )
        if result["adjacent_invariants"] != invariants:
            raise AllPlusC5ReconstructionError("symbolic API specialized wrong invariants")
        return result

    return provider


def _prediction_payload(
    spec: Mapping[str, Any],
    inputs: Mapping[str, Any],
    input_evidence: Mapping[str, Any],
) -> dict[str, Any]:
    evidence = input_evidence["payload"]
    if evidence["answer_blind_boundary"] != {
        "basis_frozen": True,
        "known_coefficient_read": False,
        "post_audit_target_read": False,
        "sampling_amendment_frozen": True,
        "ten_point_finite_predictions_read": False,
    }:
        raise AllPlusC5ReconstructionError("pre-prediction answer-blind boundary changed")
    normalization = evidence["normalization_derived_before_prediction_and_target"]
    if normalization["derived_sqrt2_exponent"] != 5:
        raise AllPlusC5ReconstructionError("normalization exponent is not five")
    square_root_two = inputs["artifacts"]["helicity_points"]["payload"]["field"][
        "square_root_two"
    ]
    predictions = predict_regular_nlo_points(
        inputs["family_points"],
        reweight_provider=_symbolic_reweight_provider(
            inputs["symbolic_manifest_path"]
        ),
        symbolic_table={
            "content_sha256": inputs["symbolic_table"]["content_hash"],
            "artifact_type": inputs["symbolic_table"]["artifact_type"],
        },
        square_root_two=square_root_two,
        normalization_exponent=5,
    )
    if tuple(record["point_id"] for record in predictions) != POINT_IDS:
        raise AllPlusC5ReconstructionError("ten prediction order changed")
    if any(
        record["total_epsilon_pole_residual_mod_prime"] != 0
        or any(record["formal_log_residuals_mod_prime"].values())
        for record in predictions
    ):
        raise AllPlusC5ReconstructionError("a ten-point pole/log audit failed")
    if any(
        record["p5_conditional_scope"]["coefficient_expansion"][
            "epsilon_valuation"
        ]
        < 1
        for record in predictions
    ):
        raise AllPlusC5ReconstructionError("a P5 coefficient lacks epsilon suppression")
    kinematics = evidence["sampling_schema_audit"]["kinematic_records"]
    reconstruction_records = []
    for prediction, kinematic in zip(predictions, kinematics):
        if prediction["point_id"] != kinematic["point_id"]:
            raise AllPlusC5ReconstructionError("prediction/kinematic order changed")
        stripped = (
            prediction["normalized_finite_value_mod_prime"]
            * kinematic["PT_denominator_mod_prime"]
            % PRIME
        )
        reconstruction_records.append(
            {
                "point_id": prediction["point_id"],
                "seed": kinematic["seed"],
                "parity_sheet": prediction["parity_sheet"],
                "basis_row_mod_prime": kinematic["basis_row_mod_prime"],
                "basis_row_sha256": kinematic["basis_row_sha256"],
                "PT_denominator_mod_prime": kinematic[
                    "PT_denominator_mod_prime"
                ],
                "raw_finite_value_mod_prime": prediction[
                    "raw_finite_constant_mod_prime"
                ],
                "normalized_finite_value_mod_prime": prediction[
                    "normalized_finite_value_mod_prime"
                ],
                "PT_stripped_finite_value_mod_prime": stripped,
                "prediction_record_sha256": canonical_json_hash(prediction),
            }
        )
    raw_values = [record["raw_finite_constant_mod_prime"] for record in predictions]
    normalized_values = [
        record["normalized_finite_value_mod_prime"] for record in predictions
    ]
    pole_residuals = [
        record["total_epsilon_pole_residual_mod_prime"] for record in predictions
    ]
    log_residuals = [record["formal_log_residuals_mod_prime"] for record in predictions]
    p5_valuations = [
        record["p5_conditional_scope"]["coefficient_expansion"][
            "epsilon_valuation"
        ]
        for record in predictions
    ]
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "status": "TEN_POINT_SYMBOLIC_REWEIGHT_NLO_PREDICTIONS_FROZEN",
        "point_count": 10,
        "point_ids": list(POINT_IDS),
        "symbolic_table_content_sha256": inputs["symbolic_table"]["content_hash"],
        "source_inventory_count_per_point": 472,
        "canonical_master_count": 11,
        "normalization": normalization
        | {
            "sqrt2_mod_prime": square_root_two,
            "sqrt2_power_5_mod_prime": pow(square_root_two, 5, PRIME),
        },
        "point_predictions": predictions,
        "point_predictions_sha256": canonical_json_hash(predictions),
        "raw_finite_values_mod_prime": raw_values,
        "normalized_finite_values_mod_prime": normalized_values,
        "pole_residuals_mod_prime": pole_residuals,
        "formal_log_residuals": log_residuals,
        "formal_log_residuals_sha256": canonical_json_hash(log_residuals),
        "p5_coefficient_epsilon_valuations": p5_valuations,
        "all_poles_zero": True,
        "all_formal_log_coefficients_zero": True,
        "all_p5_coefficients_epsilon_suppressed": True,
        "p5_unconditional_function_level_omission": False,
        "reconstruction_records": reconstruction_records,
        "reconstruction_records_sha256": canonical_json_hash(
            reconstruction_records
        ),
        "prediction_commitment": {
            "all_ten_values_frozen": True,
            "basis_was_predeclared": True,
            "sampling_amendment_was_predeclared": True,
            "known_coefficient_read": False,
            "post_audit_target_read": False,
            "holdout_used_in_training": False,
        },
    }


def _training_view_payload(
    spec: Mapping[str, Any], prediction: Mapping[str, Any]
) -> dict[str, Any]:
    payload = prediction["payload"]
    if payload["prediction_commitment"]["post_audit_target_read"] is not False:
        raise AllPlusC5ReconstructionError("prediction was contaminated by target")
    records = payload["reconstruction_records"]
    training = [record for record in records if record["point_id"] in TRAINING_POINT_IDS]
    holdout = [record for record in records if record["point_id"] in HOLDOUT_POINT_IDS]
    if tuple(record["point_id"] for record in training) != TRAINING_POINT_IDS:
        raise AllPlusC5ReconstructionError("training view order changed")
    if tuple(record["point_id"] for record in holdout) != HOLDOUT_POINT_IDS:
        raise AllPlusC5ReconstructionError("holdout commitment order changed")
    training_rows = [
        {
            "point_id": record["point_id"],
            "seed": record["seed"],
            "parity_sheet": record["parity_sheet"],
            "basis_row_mod_prime": record["basis_row_mod_prime"],
            "PT_stripped_finite_value_mod_prime": record[
                "PT_stripped_finite_value_mod_prime"
            ],
        }
        for record in training
    ]
    sealed_commitments = [
        {
            "point_id": record["point_id"],
            "sealed_record_sha256": canonical_json_hash(record),
        }
        for record in holdout
    ]
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "status": "THREE_SEED_SIX_SHEET_TRAINING_VIEW_FROZEN",
        "basis_order": list(BASIS_ORDER),
        "training_point_ids": list(TRAINING_POINT_IDS),
        "training_rows": training_rows,
        "training_rows_sha256": canonical_json_hash(training_rows),
        "sealed_holdout": {
            "point_ids": list(HOLDOUT_POINT_IDS),
            "record_commitments": sealed_commitments,
            "record_commitments_sha256": canonical_json_hash(sealed_commitments),
            "finite_values_in_training_payload": False,
            "unseal_authorized_only_after_solution_artifact": True,
        },
        "solver_boundary": {
            "input_point_count": 6,
            "holdout_point_count": 4,
            "holdout_values_read": False,
            "known_coefficient_read": False,
            "post_audit_target_read": False,
        },
    }


def _reconstruction_payload(
    spec: Mapping[str, Any], training_view: Mapping[str, Any]
) -> dict[str, Any]:
    view = training_view["payload"]
    if view["solver_boundary"] != {
        "holdout_point_count": 4,
        "holdout_values_read": False,
        "input_point_count": 6,
        "known_coefficient_read": False,
        "post_audit_target_read": False,
    }:
        raise AllPlusC5ReconstructionError("training solver boundary changed")
    rows = view["training_rows"]
    matrix = [record["basis_row_mod_prime"] for record in rows]
    targets = [record["PT_stripped_finite_value_mod_prime"] for record in rows]
    elimination = _rank_rref(matrix, targets)
    if (
        elimination["rank"] != 4
        or elimination["nullity"] != 0
        or elimination["pivot_columns"] != [0, 1, 2, 3]
    ):
        raise AllPlusC5ReconstructionError("training system is not uniquely solvable")
    solution = [0] * 4
    for row_index, column in enumerate(elimination["pivot_columns"]):
        solution[column] = elimination["rref"][row_index][-1]
    residuals = [
        (sum(coefficient * entry for coefficient, entry in zip(solution, row)) - target)
        % PRIME
        for row, target in zip(matrix, targets)
    ]
    if any(residuals):
        raise AllPlusC5ReconstructionError("training reconstruction residual is nonzero")
    fractions = reconstruct_rational_vector(solution, PRIME)
    if fractions is None or len(fractions) != 4:
        raise AllPlusC5ReconstructionError("bounded rational reconstruction failed")
    fraction_records = []
    for basis_id, residue, pair in zip(BASIS_ORDER, solution, fractions):
        numerator, denominator = pair
        value = Fraction(numerator, denominator)
        fraction_records.append(
            {
                "basis_id": basis_id,
                "residue_mod_prime": residue,
                "numerator": value.numerator,
                "denominator": value.denominator,
                "fraction": str(value),
                "congruence_residual": (
                    residue * value.denominator - value.numerator
                )
                % PRIME,
            }
        )
    if any(record["congruence_residual"] for record in fraction_records):
        raise AllPlusC5ReconstructionError("rational reconstruction congruence failed")
    independent_rows = elimination["pivot_source_rows"][:4]
    minor = [matrix[index] for index in independent_rows]
    determinant = _determinant_mod(minor)
    if determinant == 0:
        raise AllPlusC5ReconstructionError("solution rank witness vanished")
    bound = isqrt((PRIME - 1) // 2)
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "status": "C5_FOUR_COLUMN_GF_SOLUTION_UNIQUE_WITHIN_DECLARED_ANSATZ",
        "ansatz_id": spec["function_ansatz"]["ansatz_id"],
        "assumptions": spec["function_ansatz"]["assumptions"],
        "assumptions_proved": False,
        "training_point_ids": list(TRAINING_POINT_IDS),
        "training_matrix": matrix,
        "training_targets": targets,
        "training_system_sha256": canonical_json_hash(
            {"matrix": matrix, "targets": targets}
        ),
        "rank_certificate": {
            "field": f"GF({PRIME})",
            "row_count": 6,
            "column_count": 4,
            "rank": elimination["rank"],
            "nullity": elimination["nullity"],
            "pivot_columns": elimination["pivot_columns"],
            "pivot_source_rows": elimination["pivot_source_rows"],
            "rref_augmented": elimination["rref"],
            "independent_source_rows": independent_rows,
            "nonzero_minor": minor,
            "nonzero_minor_determinant_mod_prime": determinant,
            "unique_solution_within_declared_GF_basis": True,
            "completeness_outside_declared_basis": False,
        },
        "solution_mod_prime": solution,
        "coefficient_records": fraction_records,
        "coefficient_records_sha256": canonical_json_hash(fraction_records),
        "training_residuals_mod_prime": residuals,
        "rational_reconstruction": {
            "method": "bounded extended-Euclidean componentwise",
            "numerator_bound": bound,
            "denominator_bound": bound,
            "uniqueness_inequality_2AB_lt_p": 2 * bound * bound < PRIME,
            "single_prime_Q_function_theorem": False,
        },
        "solver_boundary": {
            "holdout_values_read": False,
            "known_coefficient_read": False,
            "post_audit_target_read": False,
            "free_coordinate_policy_used": False,
        },
    }


def _holdout_payload(
    spec: Mapping[str, Any],
    prediction: Mapping[str, Any],
    training_view: Mapping[str, Any],
    reconstruction: Mapping[str, Any],
) -> dict[str, Any]:
    solution = reconstruction["payload"]["solution_mod_prime"]
    if reconstruction["payload"]["solver_boundary"]["holdout_values_read"] is not False:
        raise AllPlusC5ReconstructionError("solution leaked holdout values")
    all_records = prediction["payload"]["reconstruction_records"]
    holdout = [record for record in all_records if record["point_id"] in HOLDOUT_POINT_IDS]
    commitments = training_view["payload"]["sealed_holdout"]["record_commitments"]
    if len(holdout) != 4 or len(commitments) != 4:
        raise AllPlusC5ReconstructionError("sealed holdout count changed")
    records = []
    for record, commitment in zip(holdout, commitments):
        if (
            record["point_id"] != commitment["point_id"]
            or canonical_json_hash(record) != commitment["sealed_record_sha256"]
        ):
            raise AllPlusC5ReconstructionError("holdout commitment mismatch")
        reconstructed = sum(
            coefficient * entry
            for coefficient, entry in zip(solution, record["basis_row_mod_prime"])
        ) % PRIME
        observed = record["PT_stripped_finite_value_mod_prime"]
        residual = (reconstructed - observed) % PRIME
        if residual:
            raise AllPlusC5ReconstructionError("sealed holdout reconstruction failed")
        records.append(
            {
                "point_id": record["point_id"],
                "seed": record["seed"],
                "parity_sheet": record["parity_sheet"],
                "sealed_record_sha256": commitment["sealed_record_sha256"],
                "basis_row_mod_prime": record["basis_row_mod_prime"],
                "observed_PT_stripped_value_mod_prime": observed,
                "reconstructed_PT_stripped_value_mod_prime": reconstructed,
                "residual_mod_prime": residual,
                "passed": True,
            }
        )
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "status": "FOUR_SHEET_SEALED_HOLDOUT_VERIFIED",
        "solution_artifact_sha256": reconstruction["content_hash"],
        "holdout_point_ids": list(HOLDOUT_POINT_IDS),
        "records": records,
        "records_sha256": canonical_json_hash(records),
        "residuals_mod_prime": [record["residual_mod_prime"] for record in records],
        "all_residuals_zero": True,
        "unseal_order": {
            "solution_artifact_verified_before_unseal": True,
            "commitments_matched_before_values_used": True,
            "holdout_used_to_select_basis": False,
            "holdout_used_to_select_sampling_split": False,
            "holdout_used_to_select_coefficients": False,
        },
        "claim_boundary": {
            "GF_holdout_inside_declared_ansatz_verified": True,
            "function_identity_over_Q_proved": False,
            "locality_assumption_proved": False,
            "no_extra_denominator_assumption_proved": False,
        },
    }


def _pretarget_certificate_payload(
    spec: Mapping[str, Any],
    input_evidence: Mapping[str, Any],
    prediction: Mapping[str, Any],
    training_view: Mapping[str, Any],
    reconstruction: Mapping[str, Any],
    holdout: Mapping[str, Any],
) -> dict[str, Any]:
    predicted = prediction["payload"]
    solution = reconstruction["payload"]
    held = holdout["payload"]
    if not (
        predicted["all_poles_zero"]
        and predicted["all_formal_log_coefficients_zero"]
        and predicted["all_p5_coefficients_epsilon_suppressed"]
        and solution["rank_certificate"]["rank"] == 4
        and solution["rank_certificate"]["nullity"] == 0
        and held["all_residuals_zero"]
    ):
        raise AllPlusC5ReconstructionError("pre-target acceptance conditions failed")
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "status": PRETARGET_STATUS,
        "lineage": {
            "input_evidence_sha256": input_evidence["content_hash"],
            "ten_point_prediction_sha256": prediction["content_hash"],
            "training_view_sha256": training_view["content_hash"],
            "GF_reconstruction_sha256": reconstruction["content_hash"],
            "sealed_holdout_sha256": holdout["content_hash"],
            "ten_point_family_data_sha256": input_evidence["payload"]["lineage"][
                "ten_point_affine_family_data"
            ],
            "symbolic_reduction_table_sha256": input_evidence["payload"][
                "lineage"
            ]["symbolic_reduction_table"],
            "symbolic_reduction_certificate_sha256": input_evidence["payload"][
                "lineage"
            ]["symbolic_reduction_certificate"],
            "lsz_authorization_sha256": input_evidence["payload"]["lineage"][
                "lsz_authorization"
            ],
            "shifted_pentagon_theorem_sha256": input_evidence["payload"][
                "lineage"
            ]["shifted_pentagon_theorem"],
            "scalar_toolchain_sha256": input_evidence["payload"]["lineage"][
                "scalar_toolchain"
            ],
        },
        "sampling_amendment": input_evidence["payload"]["sampling_schema_audit"][
            "pre_prediction_schema_amendment"
        ],
        "ten_point_NLO_result": {
            "point_ids": list(POINT_IDS),
            "raw_finite_values_mod_prime": predicted["raw_finite_values_mod_prime"],
            "normalized_finite_values_mod_prime": predicted[
                "normalized_finite_values_mod_prime"
            ],
            "pole_residuals_mod_prime": predicted["pole_residuals_mod_prime"],
            "formal_log_residuals_sha256": predicted[
                "formal_log_residuals_sha256"
            ],
            "p5_coefficient_epsilon_valuations": predicted[
                "p5_coefficient_epsilon_valuations"
            ],
            "all_poles_and_formal_logs_zero": True,
            "p5_scope_conditional": True,
            "p5_unconditional_function_level_omission": False,
        },
        "C5_reconstruction": {
            "ansatz_id": solution["ansatz_id"],
            "basis_order": list(BASIS_ORDER),
            "training_point_ids": list(TRAINING_POINT_IDS),
            "sealed_holdout_point_ids": list(HOLDOUT_POINT_IDS),
            "training_rank": solution["rank_certificate"]["rank"],
            "training_nullity": solution["rank_certificate"]["nullity"],
            "rank_witness_determinant_mod_prime": solution["rank_certificate"][
                "nonzero_minor_determinant_mod_prime"
            ],
            "solution_mod_prime": solution["solution_mod_prime"],
            "coefficient_records": solution["coefficient_records"],
            "training_residuals_mod_prime": solution[
                "training_residuals_mod_prime"
            ],
            "holdout_residuals_mod_prime": held["residuals_mod_prime"],
            "unique_within_declared_GF_basis": True,
            "assumptions": solution["assumptions"],
            "assumptions_proved": False,
            "function_identity_over_Q_proved": False,
        },
        "reaudits": {
            "R12345_equals_S12345_termwise": input_evidence["payload"][
                "color_column_equality"
            ]["ring_equals_leading_single_trace"],
            "u2_LSZ_point_count": len(
                input_evidence["payload"]["u2_lsz_projection_reaudit"][
                    "point_records"
                ]
            ),
            "u2_LSZ_rank": input_evidence["payload"][
                "u2_lsz_projection_reaudit"
            ]["rank"],
            "u2_LSZ_kernel_dimension": input_evidence["payload"][
                "u2_lsz_projection_reaudit"
            ]["kernel_dimension"],
            "tree_zero_check_count": input_evidence["payload"][
                "all_plus_tree_zero_reaudit"
            ]["check_count"],
            "tree_zero_all": input_evidence["payload"][
                "all_plus_tree_zero_reaudit"
            ]["all_zero"],
        },
        "answer_blind_freeze": {
            "known_coefficient_read": False,
            "post_audit_target_read": False,
            "all_ten_predictions_frozen": True,
            "unique_solution_frozen": True,
            "sealed_holdout_unsealed_after_solution": True,
            "production_module_imports_known_answer": False,
        },
        "claim_boundary": {
            "GF_reconstruction_complete_within_declared_basis": True,
            "five_base_points_complete": True,
            "sealed_holdout_complete": True,
            "locality_or_no_extra_denominator_assumptions_proved": False,
            "rational_function_completeness_outside_declared_basis": False,
            "function_identity_over_Q_proved": False,
            "exact_in_epsilon_complete": False,
            "path_B_complete": False,
            "general_ansatz_complete": False,
            "gate1a_complete": False,
            "gate1_complete": False,
        },
    }


def build_pre_target_artifacts(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> dict[str, dict[str, Any]]:
    """Build the complete answer-blind prefix through sealed holdout audit."""

    spec = load_stage_spec(spec_path)
    spec_hash = stage_spec_hash(spec)
    inputs = _load_pre_target_inputs(spec)
    stage = make_artifact(
        artifact_type=STAGE_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload={
            "stage_spec": spec,
            "stage_spec_hash": spec_hash,
            "sampling_amendment_sha256": canonical_json_hash(
                spec["sampling_schema"]["pre_prediction_amendment"]
            ),
        },
    )
    input_evidence = make_artifact(
        artifact_type=INPUT_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload=_input_evidence_payload(spec, inputs),
        upstream_hashes=[stage["content_hash"]],
    )
    prediction = make_artifact(
        artifact_type=PREDICTION_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload=_prediction_payload(spec, inputs, input_evidence),
        upstream_hashes=[input_evidence["content_hash"]],
    )
    training_view = make_artifact(
        artifact_type=TRAINING_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload=_training_view_payload(spec, prediction),
        upstream_hashes=[prediction["content_hash"]],
    )
    reconstruction = make_artifact(
        artifact_type=RECONSTRUCTION_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload=_reconstruction_payload(spec, training_view),
        upstream_hashes=[training_view["content_hash"]],
    )
    holdout = make_artifact(
        artifact_type=HOLDOUT_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload=_holdout_payload(spec, prediction, training_view, reconstruction),
        upstream_hashes=[prediction["content_hash"], reconstruction["content_hash"]],
    )
    pretarget = make_artifact(
        artifact_type=PRETARGET_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload=_pretarget_certificate_payload(
            spec,
            input_evidence,
            prediction,
            training_view,
            reconstruction,
            holdout,
        ),
        upstream_hashes=[holdout["content_hash"]],
    )
    return {
        STAGE_PATH: stage,
        INPUT_EVIDENCE_PATH: input_evidence,
        PREDICTION_PATH: prediction,
        TRAINING_VIEW_PATH: training_view,
        RECONSTRUCTION_PATH: reconstruction,
        HOLDOUT_PATH: holdout,
        PRETARGET_CERTIFICATE_PATH: pretarget,
    }


def _post_audit_target_payload(
    spec: Mapping[str, Any],
    pretarget: Mapping[str, Any],
) -> dict[str, Any]:
    verify_artifact(pretarget)
    if pretarget["artifact_type"] != PRETARGET_ARTIFACT_TYPE:
        raise AllPlusC5ReconstructionError("target read requires pre-target certificate")
    boundary = pretarget["payload"]["answer_blind_freeze"]
    if (
        boundary["post_audit_target_read"] is not False
        or boundary["all_ten_predictions_frozen"] is not True
        or boundary["unique_solution_frozen"] is not True
        or boundary["sealed_holdout_unsealed_after_solution"] is not True
    ):
        raise AllPlusC5ReconstructionError("pre-target freeze is incomplete")
    target = _read_pinned_artifact(spec["post_audit_target"])
    payload = target["payload"]
    records_by_id = {record["point_id"]: record for record in payload["records"]}
    if tuple(records_by_id) != POINT_IDS:
        raise AllPlusC5ReconstructionError("isolated target point order changed")
    records = [
        {
            "point_id": point_id,
            "seed": records_by_id[point_id]["seed"],
            "parity_sheet": records_by_id[point_id]["parity_sheet"],
            "normalized_target_mod_prime": records_by_id[point_id][
                "normalized_target_mod_prime"
            ],
            "source_record_passed": records_by_id[point_id]["passed"],
        }
        for point_id in POINT_IDS
    ]
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "read_order_proof": {
            "pretarget_certificate_sha256": pretarget["content_hash"],
            "pretarget_certificate_verified_before_target_read": True,
            "all_ten_predictions_frozen_before_target_read": True,
            "GF_solution_frozen_before_target_read": True,
            "sealed_holdout_completed_before_target_read": True,
        },
        "target_lineage": {
            "content_sha256": target["content_hash"],
            "spec_sha256": target["spec_hash"],
            "artifact_type": target["artifact_type"],
            "status": payload["status"],
        },
        "target_normalization": payload["normalization_bridge"],
        "records": records,
        "records_sha256": canonical_json_hash(records),
    }


def _final_certificate_payload(
    spec: Mapping[str, Any],
    input_evidence: Mapping[str, Any],
    prediction: Mapping[str, Any],
    reconstruction: Mapping[str, Any],
    holdout: Mapping[str, Any],
    pretarget: Mapping[str, Any],
    target_snapshot: Mapping[str, Any],
) -> dict[str, Any]:
    predicted = prediction["payload"]
    targets = target_snapshot["payload"]["records"]
    comparisons = []
    for prediction_record, target_record in zip(
        predicted["point_predictions"], targets
    ):
        if prediction_record["point_id"] != target_record["point_id"]:
            raise AllPlusC5ReconstructionError("prediction/target order mismatch")
        residual = (
            prediction_record["normalized_finite_value_mod_prime"]
            - target_record["normalized_target_mod_prime"]
        ) % PRIME
        if residual:
            raise AllPlusC5ReconstructionError("post-audit target residual is nonzero")
        comparisons.append(
            {
                "point_id": prediction_record["point_id"],
                "seed": target_record["seed"],
                "parity_sheet": prediction_record["parity_sheet"],
                "raw_finite_value_mod_prime": prediction_record[
                    "raw_finite_constant_mod_prime"
                ],
                "normalized_prediction_mod_prime": prediction_record[
                    "normalized_finite_value_mod_prime"
                ],
                "post_audit_target_mod_prime": target_record[
                    "normalized_target_mod_prime"
                ],
                "residual_mod_prime": residual,
                "passed": True,
            }
        )
    solution = reconstruction["payload"]
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "status": AUTHORIZED_STATUS,
        "lineage": {
            "input_evidence_sha256": input_evidence["content_hash"],
            "prediction_sha256": prediction["content_hash"],
            "reconstruction_sha256": reconstruction["content_hash"],
            "sealed_holdout_sha256": holdout["content_hash"],
            "pretarget_certificate_sha256": pretarget["content_hash"],
            "target_snapshot_sha256": target_snapshot["content_hash"],
            "isolated_target_source_sha256": target_snapshot["payload"][
                "target_lineage"
            ]["content_sha256"],
        },
        "sampling_amendment_sha256": pretarget["payload"]["sampling_amendment"][
            "record_sha256"
        ],
        "ten_point_result": {
            "point_ids": list(POINT_IDS),
            "raw_finite_values_mod_prime": predicted["raw_finite_values_mod_prime"],
            "normalized_finite_values_mod_prime": predicted[
                "normalized_finite_values_mod_prime"
            ],
            "pole_residuals_mod_prime": predicted["pole_residuals_mod_prime"],
            "formal_log_residuals_sha256": predicted[
                "formal_log_residuals_sha256"
            ],
            "p5_coefficient_epsilon_valuations": predicted[
                "p5_coefficient_epsilon_valuations"
            ],
        },
        "C5_GF_reconstruction": {
            "basis_order": list(BASIS_ORDER),
            "solution_mod_prime": solution["solution_mod_prime"],
            "coefficient_records": solution["coefficient_records"],
            "rank": solution["rank_certificate"]["rank"],
            "nullity": solution["rank_certificate"]["nullity"],
            "training_point_ids": list(TRAINING_POINT_IDS),
            "holdout_point_ids": list(HOLDOUT_POINT_IDS),
            "training_residuals_mod_prime": solution[
                "training_residuals_mod_prime"
            ],
            "holdout_residuals_mod_prime": holdout["payload"][
                "residuals_mod_prime"
            ],
            "unique_within_declared_GF_basis": True,
            "locality_or_no_extra_denominator_assumptions_proved": False,
            "function_identity_over_Q_proved": False,
        },
        "post_audit_comparisons": comparisons,
        "post_audit_comparisons_sha256": canonical_json_hash(comparisons),
        "authorization": {
            "ten_sheet_NLO_prediction_complete": True,
            "five_base_points_complete": True,
            "u2_LSZ_projection_reaudited_for_all_ten_points": True,
            "all_plus_tree_zero_reaudited_for_all_ten_points": True,
            "C5_GF_reconstruction_unique_within_declared_ansatz": True,
            "sealed_holdout_complete": True,
            "all_ten_post_audit_target_residuals_zero": True,
            "gate1a_complete": False,
            "gate1_complete": False,
        },
        "claim_boundary": {
            "production_answer_blind": True,
            "target_read_only_after_pretarget_freeze": True,
            "locality_or_no_extra_denominator_assumptions_proved": False,
            "rational_function_completeness_outside_declared_basis": False,
            "function_identity_over_Q_proved": False,
            "exact_in_epsilon_complete": False,
            "path_B_complete": False,
            "general_ansatz_complete": False,
            "gate1a_complete": False,
            "gate1_complete": False,
        },
    }


def build_bundle_artifacts(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> dict[str, dict[str, Any]]:
    artifacts = build_pre_target_artifacts(spec_path)
    spec = artifacts[STAGE_PATH]["payload"]["stage_spec"]
    pretarget = artifacts[PRETARGET_CERTIFICATE_PATH]
    target_snapshot = make_artifact(
        artifact_type=TARGET_ARTIFACT_TYPE,
        spec_hash=pretarget["spec_hash"],
        payload=_post_audit_target_payload(spec, pretarget),
        upstream_hashes=[pretarget["content_hash"]],
    )
    final = make_artifact(
        artifact_type=FINAL_ARTIFACT_TYPE,
        spec_hash=pretarget["spec_hash"],
        payload=_final_certificate_payload(
            spec,
            artifacts[INPUT_EVIDENCE_PATH],
            artifacts[PREDICTION_PATH],
            artifacts[RECONSTRUCTION_PATH],
            artifacts[HOLDOUT_PATH],
            pretarget,
            target_snapshot,
        ),
        upstream_hashes=[target_snapshot["content_hash"]],
    )
    artifacts[TARGET_SNAPSHOT_PATH] = target_snapshot
    artifacts[FINAL_CERTIFICATE_PATH] = final
    return artifacts


def build_bundle(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    artifacts = build_bundle_artifacts(spec_path)
    final = artifacts[FINAL_CERTIFICATE_PATH]
    manifest = make_bundle_manifest(
        artifacts,
        spec_hash=final["spec_hash"],
        root_hashes=[final["content_hash"]],
        metadata={"stage_id": "5pt-all-plus-ten-point-c5-gf-reconstruction-v1"},
    )
    return artifacts, manifest


def write_bundle(
    manifest_path: str | Path = DEFAULT_MANIFEST_PATH,
    *,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> Path:
    artifacts, manifest = build_bundle(spec_path)
    root = Path(artifact_root)
    for logical_path, artifact in artifacts.items():
        write_artifact(root / logical_path, artifact)
    return write_artifact(manifest_path, manifest)


def verify_bundle(
    manifest_path: str | Path = DEFAULT_MANIFEST_PATH,
    *,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> AllPlusC5ReconstructionVerification:
    expected_artifacts, expected_manifest = build_bundle(spec_path)
    root = Path(artifact_root)
    actual = {
        logical_path: read_artifact(root / logical_path)
        for logical_path in expected_artifacts
    }
    manifest = read_artifact(manifest_path)
    verify_bundle_manifest(manifest, actual)
    if canonical_json_bytes(manifest) != canonical_json_bytes(expected_manifest):
        raise AllPlusC5ReconstructionError("C5 manifest differs from live regeneration")
    for logical_path, expected in expected_artifacts.items():
        if canonical_json_bytes(actual[logical_path]) != canonical_json_bytes(expected):
            raise AllPlusC5ReconstructionError(
                f"{logical_path} differs from live regeneration"
            )
    final = actual[FINAL_CERTIFICATE_PATH]
    payload = final["payload"]
    solution = actual[RECONSTRUCTION_PATH]["payload"]
    return AllPlusC5ReconstructionVerification(
        manifest_hash=manifest["content_hash"],
        final_certificate_hash=final["content_hash"],
        pretarget_certificate_hash=actual[PRETARGET_CERTIFICATE_PATH]["content_hash"],
        prediction_hash=actual[PREDICTION_PATH]["content_hash"],
        reconstruction_hash=actual[RECONSTRUCTION_PATH]["content_hash"],
        holdout_hash=actual[HOLDOUT_PATH]["content_hash"],
        target_snapshot_hash=actual[TARGET_SNAPSHOT_PATH]["content_hash"],
        spec_hash=final["spec_hash"],
        raw_values=tuple(payload["ten_point_result"]["raw_finite_values_mod_prime"]),
        normalized_values=tuple(
            payload["ten_point_result"]["normalized_finite_values_mod_prime"]
        ),
        coefficient_residues=tuple(solution["solution_mod_prime"]),
        coefficient_fractions=tuple(
            record["fraction"] for record in solution["coefficient_records"]
        ),
        training_rank=solution["rank_certificate"]["rank"],
        training_nullity=solution["rank_certificate"]["nullity"],
        holdout_residuals=tuple(
            actual[HOLDOUT_PATH]["payload"]["residuals_mod_prime"]
        ),
        target_residuals=tuple(
            record["residual_mod_prime"]
            for record in payload["post_audit_comparisons"]
        ),
        status=payload["status"],
        gate1a_complete=payload["authorization"]["gate1a_complete"],
        gate1_complete=payload["authorization"]["gate1_complete"],
    )


__all__ = [
    "AUTHORIZED_STATUS",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_MANIFEST_PATH",
    "DEFAULT_SPEC_PATH",
    "FINAL_CERTIFICATE_PATH",
    "HOLDOUT_PATH",
    "INPUT_EVIDENCE_PATH",
    "PRETARGET_CERTIFICATE_PATH",
    "PREDICTION_PATH",
    "PRETARGET_STATUS",
    "RECONSTRUCTION_PATH",
    "STAGE_PATH",
    "TARGET_SNAPSHOT_PATH",
    "TRAINING_VIEW_PATH",
    "AllPlusC5ReconstructionError",
    "AllPlusC5ReconstructionVerification",
    "build_bundle",
    "build_bundle_artifacts",
    "build_pre_target_artifacts",
    "load_stage_spec",
    "stage_spec_hash",
    "validate_stage_spec",
    "verify_bundle",
    "write_bundle",
]
