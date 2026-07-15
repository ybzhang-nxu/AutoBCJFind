"""Exact two-sheet all-plus five-point NLO amplitude smoke certificate.

This stage starts from the LSZ-authorized regular graph target, reweights the
complete 472-source affine ``u=2`` family through the reusable dynamic Kira
table, and performs the minimum Laurent algebra needed for the finite term.
The prediction, including its independently derived ``sqrt(2)^5`` bridge, is
frozen in a DAG node before the post-audit benchmark target is read.

The calculation is deliberately a two-point finite-field smoke test.  It does
not claim function reconstruction, Path B, five further point pairs, or Gate 1.
The shifted pentagon is omitted only in the explicit conditional scope stated
by the upstream holomorphy theorem and the observed GF(p)(d) valuation.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import math
from pathlib import Path
from typing import Any, Callable, Mapping, Protocol, Sequence

import yaml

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
from .dynamic_kira_reduction import GFRational, reweight_dynamic_source_inventory


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/all_plus_two_point_parity_nlo_smoke_5pt.yaml"
DEFAULT_ARTIFACT_ROOT = ROOT / "artifacts"
DEFAULT_MANIFEST_PATH = (
    DEFAULT_ARTIFACT_ROOT / "all_plus_two_point_parity_nlo_smoke_bundle.json"
)

STAGE_PATH = "all-plus-two-point-parity-nlo-smoke/dag/stage_spec.json"
INPUT_EVIDENCE_PATH = (
    "all-plus-two-point-parity-nlo-smoke/dag/input_evidence.json"
)
PREDICTION_PATH = (
    "all-plus-two-point-parity-nlo-smoke/dag/pre_target_prediction.json"
)
TARGET_SNAPSHOT_PATH = (
    "all-plus-two-point-parity-nlo-smoke/dag/post_audit_target_snapshot.json"
)
CERTIFICATE_PATH = (
    "all-plus-two-point-parity-nlo-smoke/certificates/"
    "AllPlusTwoPointParityNLOSmokeCertificate.json"
)

STAGE_ARTIFACT_TYPE = "AllPlusTwoPointParityNLOSmokeStageSpec"
INPUT_ARTIFACT_TYPE = "AllPlusTwoPointParityNLOSmokeInputEvidence"
PREDICTION_ARTIFACT_TYPE = "AllPlusTwoPointParityNLOPreTargetPrediction"
TARGET_ARTIFACT_TYPE = "AllPlusTwoPointParityNLOPostAuditTargetSnapshot"
CERTIFICATE_ARTIFACT_TYPE = "AllPlusTwoPointParityNLOSmokeCertificate"

AUTHORIZED_STATUS = "ALL_PLUS_TWO_POINT_PARITY_NLO_SMOKE_VERIFIED"
PRIME = 1_000_033
INVARIANTS = ("s12", "s23", "s34", "s45", "s51")
LOG_LETTERS = tuple(f"L_{name}" for name in INVARIANTS)
POINT_IDS = (
    "seed-3101-sheet-positive",
    "seed-3101-sheet-negative",
)
MASTER_IDS = (
    "P5_Dplus2",
    "B4_hat1",
    "B4_hat2",
    "B4_hat3",
    "B4_hat4",
    "B4_hat5",
    "U2_13",
    "U2_24",
    "U2_35",
    "U2_14",
    "U2_25",
)
BOX_KINEMATICS = {
    "B4_hat1": ("s23", "s34", "s51"),
    "B4_hat2": ("s34", "s45", "s12"),
    "B4_hat3": ("s45", "s51", "s23"),
    "B4_hat4": ("s51", "s12", "s34"),
    "B4_hat5": ("s12", "s23", "s45"),
}
BUBBLE_KINEMATICS = {
    "U2_13": "s12",
    "U2_24": "s23",
    "U2_35": "s34",
    "U2_14": "s45",
    "U2_25": "s51",
}


class AllPlusNLOSmokeError(ValueError):
    """Raised for stale inputs, Laurent failures, or scope expansion."""


class ReweightProvider(Protocol):
    """Adapter accepted by :func:`predict_regular_nlo_points`.

    A future symbolic reduction table can be supplied through ``symbolic_table``
    and interpreted by the provider.  The returned mapping must have the same
    canonical-vector interface as ``reweight_dynamic_source_inventory``.
    """

    def __call__(
        self,
        source_weights: Mapping[tuple[int, int, int, int, int], int],
        *,
        point: Mapping[str, Any],
        symbolic_table: Mapping[str, Any] | None,
    ) -> Mapping[str, Any]: ...


@dataclass(frozen=True)
class AllPlusNLOSmokeVerification:
    manifest_hash: str
    certificate_hash: str
    spec_hash: str
    prediction_hash: str
    target_snapshot_hash: str
    raw_values: tuple[int, int]
    normalized_values: tuple[int, int]
    pole_residuals: tuple[int, int]
    log_residual_hash: str
    parity_residuals: tuple[int, int]
    status: str
    gate1a_complete: bool
    gate1_complete: bool


def _plain(value: Any) -> Any:
    return json.loads(canonical_json_bytes(value).decode("utf-8"))


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise AllPlusNLOSmokeError(
            f"{label} schema mismatch: missing={missing}, extra={extra}"
        )


def _require_hash(value: Any, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or value != value.lower()
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise AllPlusNLOSmokeError(f"{label} must be a lowercase SHA-256")
    return value


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    _exact_keys(
        spec,
        {
            "schema_version",
            "stage_id",
            "upstream",
            "post_audit_target",
            "scope",
            "integral_contract",
            "normalization_contract",
            "claim_boundary",
            "artifact_chain",
        },
        "AllPlusTwoPointParityNLOSmokeStageSpec",
    )
    if spec["schema_version"] != 1 or spec["stage_id"] != (
        "5pt-all-plus-two-point-parity-nlo-smoke-v1"
    ):
        raise AllPlusNLOSmokeError("unsupported all-plus NLO smoke StageSpec")

    upstream = spec["upstream"]
    if not isinstance(upstream, Mapping):
        raise AllPlusNLOSmokeError("upstream must be a mapping")
    expected_upstream = {
        "lsz_authorization",
        "affine_integrand_family",
        "dynamic_reduction_table",
        "dynamic_reduction_manifest",
        "shifted_pentagon_theorem",
        "scalar_toolchain",
        "color_assembly",
        "helicity_points",
        "conventions",
    }
    _exact_keys(upstream, expected_upstream, "upstream")
    pinned_hashes = {
        "lsz_authorization": "84a6b22c0b640d9c3de0de544deaff8f1339ec32ddbaba4c2eb3d30070b6b245",
        "affine_integrand_family": "c54c379562e40c9e97630b0a64a7d7b9b1975dfc9608f302a14c6fefb2c50e5d",
        "dynamic_reduction_table": "d4fd8b05e8d03aa6984309bc37638beec57d767364f025ac43b1e41d60a9aeba",
        "dynamic_reduction_manifest": "9ad5e543f7ad3c65e12f131b2424fb9b19f9526ac376fcbe1dfd43bd4267da21",
        "shifted_pentagon_theorem": "ed71ad19b09450f33f6c09ef3181b309d8a3f2e87776323637b7603eff12a554",
        "scalar_toolchain": "e05b3dc05cfba9f299d0b78dd5e597d30da70ca2d4f9ac2e2065924b9e7ec606",
        "color_assembly": "63c460900b7fa417c3c07c3c4eb748b5b29ebe818225cd91f34a94bda428b5a1",
        "helicity_points": "e8e644775766d0bc8c6a57858534eecd9a639954b1ec647181ff77fa68939f8c",
    }
    for label, expected_hash in pinned_hashes.items():
        record = upstream[label]
        if not isinstance(record, Mapping):
            raise AllPlusNLOSmokeError(f"upstream.{label} must be a mapping")
        if label != "helicity_points" and set(record) != {
            "path",
            "artifact_type",
            "spec_sha256",
            "content_sha256",
        }:
            raise AllPlusNLOSmokeError(f"upstream.{label} schema changed")
        for key in ("path", "artifact_type", "spec_sha256", "content_sha256"):
            if key not in record:
                raise AllPlusNLOSmokeError(f"upstream.{label}.{key} is required")
        if record["content_sha256"] != expected_hash:
            raise AllPlusNLOSmokeError(f"upstream.{label} content pin changed")
        _require_hash(record["spec_sha256"], f"upstream.{label}.spec_sha256")
    helicity = upstream["helicity_points"]
    if set(helicity) != {
        "path",
        "artifact_type",
        "spec_sha256",
        "content_sha256",
        "bundle_path",
        "bundle_sha256",
    } or helicity["bundle_sha256"] != (
        "b8863b42cdec7b63af772b9031babaf7f2095ca552791d007ef6b086781ad3d9"
    ):
        raise AllPlusNLOSmokeError("helicity bundle pin changed")
    conventions = upstream["conventions"]
    if dict(conventions) != {
        "path": "specs/conventions_5pt.yaml",
        "canonical_sha256": "0717c04379ae9013feded17b5e462fd25debef52d2b36d521238c619b924424f",
    }:
        raise AllPlusNLOSmokeError("convention source pin changed")

    target = spec["post_audit_target"]
    if not isinstance(target, Mapping) or dict(target) != {
        "path": "artifacts/all-plus-benchmark/AllPlusPostAuditTargetCertificate.json",
        "artifact_type": "five_point_all_plus_post_audit_target_certificate",
        "spec_sha256": "55531d32d41bb3aecb9a129b7da1641c46dc994dff964e3d9b4d0005bc400fa3",
        "content_sha256": "5c55f2a05267af9fb4a6660f34e5bec8fa3cd9cbc1566bbd023c4dc7286a703e",
        "read_order": "only_after_pre_target_prediction_artifact_is_frozen",
    }:
        raise AllPlusNLOSmokeError("post-audit target pin or read-order contract changed")

    expected_scope = {
        "color_ring_column": "R_12345",
        "leading_single_trace_column": "S_12345",
        "expected_termwise_graph_count": 56,
        "point_ids": list(POINT_IDS),
        "parity_sheets": ["positive", "negative"],
        "prime": PRIME,
        "helicity_id": "all_plus",
        "helicities": [1, 1, 1, 1, 1],
        "u": 2,
        "D_spin": 4,
        "source_inventory_count": 472,
        "canonical_master_count": 11,
        "future_point_api_maximum": 10,
        "lsz_u2_projection_extension_required": True,
    }
    if not isinstance(spec["scope"], Mapping) or dict(spec["scope"]) != expected_scope:
        raise AllPlusNLOSmokeError("two-point NLO smoke scope changed")

    integral = spec["integral_contract"]
    if not isinstance(integral, Mapping):
        raise AllPlusNLOSmokeError("integral_contract must be a mapping")
    _exact_keys(
        integral,
        {
            "dimension_substitution",
            "formal_log_letters",
            "one_mass_box",
            "massless_bubble",
            "p5",
            "required_residuals",
        },
        "integral_contract",
    )
    if (
        integral.get("dimension_substitution") != "d=4-2*epsilon"
        or tuple(integral.get("formal_log_letters", ())) != LOG_LETTERS
        or integral.get("one_mass_box")
        != {
            "c_minus_2": "2/(s*t)",
            "c_minus_1": "2/(s*t)*(L_M-L_s-L_t)",
            "coefficient_expansion_through": "epsilon^2",
        }
        or integral.get("massless_bubble")
        != {
            "c_minus_1": 1,
            "c_0": "2-L_s",
            "coefficient_expansion_through": "epsilon^1",
        }
        or integral.get("required_residuals")
        != {"total_epsilon_pole": 0, "every_formal_log_letter": 0}
    ):
        raise AllPlusNLOSmokeError("QCDLoop Laurent contract changed")
    p5 = integral.get("p5")
    if not isinstance(p5, Mapping) or dict(p5) != {
        "exact_basis_element": "P5_Dplus2",
        "require_coefficient_valuation_at_least": 1,
        "shifted_integral_holomorphic_source": "shifted_pentagon_theorem",
        "unconditional_function_level_omission": False,
        "fixed_GF_smoke_omission": (
            "conditional_on_nonsingular_kinematic_lift_and_no_inverse_epsilon_mixing"
        ),
    }:
        raise AllPlusNLOSmokeError("shifted-pentagon boundary changed")

    normalization = spec["normalization_contract"]
    if not isinstance(normalization, Mapping) or dict(normalization) != {
        "source_graph_coupling": "(g/sqrt(2))^(n-2+2L)",
        "tree_exponent_formula": "n-2",
        "loop_coupling_power_formula": "n-2+2L",
        "n": 5,
        "L": 1,
        "derived_sqrt2_exponent": 5,
        "target_object": "A_all_plus/(i*cGamma)|epsilon0_with_common_i_stripped",
        "exponent_selected_without_target": True,
        "negative_control_exponents": [4, 6],
        "negative_controls_run_only_after_target_read": True,
    }:
        raise AllPlusNLOSmokeError("normalization bridge contract changed")

    boundary = spec["claim_boundary"]
    if not isinstance(boundary, Mapping) or dict(boundary) != {
        "authorized_status": AUTHORIZED_STATUS,
        "exact_two_point_parity_smoke_complete": True,
        "lsz_projection_extended_to_u2_two_point_scope": True,
        "target_used_to_select_normalization_exponent": False,
        "p5_unconditional_function_level_omission_authorized": False,
        "fixed_GF_p5_scope_is_conditional": True,
        "exact_in_epsilon_complete": False,
        "required_five_base_points_complete": False,
        "path_B_complete": False,
        "function_reconstruction_complete": False,
        "general_ansatz_complete": False,
        "gate1a_complete": False,
        "gate1_complete": False,
    }:
        raise AllPlusNLOSmokeError("claim boundary changed")
    if list(spec["artifact_chain"]) != [
        STAGE_ARTIFACT_TYPE,
        INPUT_ARTIFACT_TYPE,
        PREDICTION_ARTIFACT_TYPE,
        TARGET_ARTIFACT_TYPE,
        CERTIFICATE_ARTIFACT_TYPE,
    ]:
        raise AllPlusNLOSmokeError("artifact chain changed")


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    try:
        parsed = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise AllPlusNLOSmokeError(f"cannot load NLO smoke StageSpec: {exc}") from exc
    if not isinstance(parsed, Mapping):
        raise AllPlusNLOSmokeError("NLO smoke StageSpec must be a mapping")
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
        raise AllPlusNLOSmokeError(f"path escapes repository root: {path}") from exc
    return candidate


def _read_pinned_artifact(record: Mapping[str, Any]) -> dict[str, Any]:
    artifact = read_artifact(
        _resolve(str(record["path"])),
        expected_content_hash=str(record["content_sha256"]),
    )
    if artifact["artifact_type"] != record["artifact_type"]:
        raise AllPlusNLOSmokeError(f"wrong artifact type at {record['path']}")
    if artifact["spec_hash"] != record["spec_sha256"]:
        raise AllPlusNLOSmokeError(f"wrong spec hash at {record['path']}")
    return artifact


def _column_equality_audit(color_artifact: Mapping[str, Any]) -> dict[str, Any]:
    static = color_artifact["payload"]["static_assembly"]
    rings = [row for row in static["ring_channels"] if row.get("ring_id") == "R_12345"]
    traces = [
        row
        for row in static["trace_channels"]
        if row.get("trace_structure_id") == "S_12345"
    ]
    if len(rings) != 1 or len(traces) != 1:
        raise AllPlusNLOSmokeError("R_12345 or S_12345 is not a unique color column")
    ring_terms = rings[0]["contributions"]
    trace_terms = traces[0]["contributions"]
    if len(ring_terms) != 56 or len(trace_terms) != 56:
        raise AllPlusNLOSmokeError("color-column support is not the expected 56 graphs")
    records = []
    for ordinal, (ring, trace) in enumerate(zip(ring_terms, trace_terms)):
        if set(ring) != {"graph_id", "graph_assembly_hash", "color_coefficient"}:
            raise AllPlusNLOSmokeError("ring contribution schema changed")
        if set(trace) != set(ring):
            raise AllPlusNLOSmokeError("trace contribution schema changed")
        record = {
            "ordinal": ordinal,
            "graph_id": ring["graph_id"],
            "graph_assembly_hash": ring["graph_assembly_hash"],
            "ring_coefficient": ring["color_coefficient"],
            "trace_coefficient": trace["color_coefficient"],
            "coefficient_residual": ring["color_coefficient"]
            - trace["color_coefficient"],
            "graph_id_equal": ring["graph_id"] == trace["graph_id"],
            "graph_assembly_hash_equal": (
                ring["graph_assembly_hash"] == trace["graph_assembly_hash"]
            ),
        }
        if (
            not record["graph_id_equal"]
            or not record["graph_assembly_hash_equal"]
            or record["coefficient_residual"] != 0
        ):
            raise AllPlusNLOSmokeError(f"color columns differ at ordinal {ordinal}")
        records.append(record)
    normalized_ring = [
        {"graph_id": row["graph_id"], "color_coefficient": row["color_coefficient"]}
        for row in ring_terms
    ]
    normalized_trace = [
        {"graph_id": row["graph_id"], "color_coefficient": row["color_coefficient"]}
        for row in trace_terms
    ]
    if normalized_ring != normalized_trace:
        raise AllPlusNLOSmokeError("R_12345 and S_12345 columns differ termwise")
    return {
        "ring_column": "R_12345",
        "leading_single_trace_column": "S_12345",
        "term_count": 56,
        "records": records,
        "records_sha256": canonical_json_hash(records),
        "normalized_ring_column_sha256": canonical_json_hash(normalized_ring),
        "normalized_trace_column_sha256": canonical_json_hash(normalized_trace),
        "all_graph_ids_equal_termwise": True,
        "all_coefficients_equal_termwise": True,
        "ring_equals_leading_single_trace": True,
    }


def audit_R12345_S12345_column_equality(
    color_artifact: Mapping[str, Any],
) -> dict[str, Any]:
    """Public exact audit of the ring/leading-trace 56-graph columns."""

    return _column_equality_audit(color_artifact)


def _u2_lsz_projection_extension(
    family_points: Sequence[Mapping[str, Any]],
    lsz_certificate: Mapping[str, Any],
    lsz_input: Mapping[str, Any],
    lsz_projection: Mapping[str, Any],
) -> dict[str, Any]:
    """Extend the topology-only LSZ graph projection from u=6 to u=2.

    The upstream certificate evaluated its selected numerator at ``u=6``.
    Here the *same ordered graph space* is proved live, and the diagonal
    topology projection is applied separately to every ``c0`` and ``c1`` of
    every affine graph term.  No numerical inference from u=6 to u=2 is used.
    """

    input_payload = lsz_input["payload"]
    projection_payload = lsz_projection["payload"]
    basis = input_payload["input_basis"]
    diagonal = projection_payload["diagonal"]
    sparse = projection_payload["sparse_diagonal_records"]
    if (
        len(basis) != 56
        or len(diagonal) != 56
        or len(sparse) != 56
        or projection_payload["rank"] != 31
        or projection_payload["kernel_dimension"] != 25
        or sum(diagonal) != 31
        or any(value not in (0, 1) for value in diagonal)
    ):
        raise AllPlusNLOSmokeError("LSZ graph projector rank/nullity changed")
    for index, (basis_record, sparse_record, value) in enumerate(
        zip(basis, sparse, diagonal)
    ):
        if set(sparse_record) != {"row_and_column", "coefficient", "graph_id"}:
            raise AllPlusNLOSmokeError("LSZ sparse projector gained non-topological data")
        if sparse_record != {
            "row_and_column": index,
            "coefficient": value,
            "graph_id": basis_record["graph_id"],
        }:
            raise AllPlusNLOSmokeError("LSZ sparse projector no longer matches its basis")
    basis_ids = [record["graph_id"] for record in basis]
    point_records: list[dict[str, Any]] = []
    total_affine_terms = 0
    for point in family_points:
        graph_families = point.get("graph_numerator_families")
        if not isinstance(graph_families, list) or len(graph_families) != 56:
            raise AllPlusNLOSmokeError("affine point must contain 56 graph families")
        graph_ids = [record.get("graph_id") for record in graph_families]
        if graph_ids != basis_ids:
            raise AllPlusNLOSmokeError(
                "affine graph IDs differ termwise from the LSZ ordered basis"
            )
        coefficient_action_records: list[dict[str, Any]] = []
        point_term_count = 0
        for index, (graph, basis_record, projector_value) in enumerate(
            zip(graph_families, basis, diagonal)
        ):
            external_leg = graph.get("external_leg")
            expected_class = (
                "regular_graph"
                if external_leg is None
                else "external_line_self_energy_1PR_graph"
            )
            if basis_record["graph_class"] != expected_class:
                raise AllPlusNLOSmokeError(
                    f"affine/LSZ topology class mismatch at graph {index}"
                )
            if projector_value != (1 if external_leg is None else 0):
                raise AllPlusNLOSmokeError(
                    f"LSZ diagonal is not topology-only at graph {index}"
                )
            polynomial = graph.get("numerator_affine_polynomial")
            if not isinstance(polynomial, Mapping) or polynomial.get(
                "coefficient_domain"
            ) != "GF(1000033)[u] with degree <= 1":
                raise AllPlusNLOSmokeError("graph numerator is not an affine u family")
            terms = polynomial.get("terms")
            if not isinstance(terms, list) or len(terms) != polynomial.get(
                "term_union_count"
            ):
                raise AllPlusNLOSmokeError("affine graph term count changed")
            input_pairs: list[dict[str, Any]] = []
            projected_pairs: list[dict[str, Any]] = []
            for term in terms:
                if term.get("coefficient_form") != "c0+c1*u":
                    raise AllPlusNLOSmokeError("non-affine graph coefficient encountered")
                c0 = term.get("c0_mod_prime")
                c1 = term.get("c1_mod_prime")
                powers = term.get("powers_Y1_to_Y5")
                if (
                    type(c0) is not int
                    or type(c1) is not int
                    or not isinstance(powers, list)
                    or len(powers) != 5
                    or any(type(power) is not int for power in powers)
                ):
                    raise AllPlusNLOSmokeError("malformed affine graph coefficient")
                if term.get("value_at_u6_mod_prime") != (c0 + 6 * c1) % PRIME:
                    raise AllPlusNLOSmokeError("stored u=6 affine value is stale")
                projected_c0 = projector_value * c0 % PRIME
                projected_c1 = projector_value * c1 % PRIME
                # This is checked at both the new u=2 value and the original
                # u=6 witness; it is an identity in the affine polynomial ring.
                for u_value in (2, 6):
                    left = projector_value * (c0 + u_value * c1) % PRIME
                    right = (projected_c0 + u_value * projected_c1) % PRIME
                    if left != right:
                        raise AllPlusNLOSmokeError("P_LSZ failed coefficientwise linearity")
                input_pairs.append({"powers": powers, "c0": c0, "c1": c1})
                projected_pairs.append(
                    {
                        "powers": powers,
                        "projected_c0": projected_c0,
                        "projected_c1": projected_c1,
                    }
                )
            point_term_count += len(terms)
            coefficient_action_records.append(
                {
                    "ordinal": index,
                    "graph_id": graph["graph_id"],
                    "graph_class": expected_class,
                    "P_LSZ_diagonal_entry": projector_value,
                    "affine_term_count": len(terms),
                    "input_c0_c1_pairs_sha256": canonical_json_hash(input_pairs),
                    "projected_c0_c1_pairs_sha256": canonical_json_hash(
                        projected_pairs
                    ),
                    "coefficientwise_identity": (
                        "P_LSZ(c0+c1*u)=P_LSZ(c0)+P_LSZ(c1)*u"
                    ),
                    "coefficientwise_residual_at_u2": 0,
                    "coefficientwise_residual_at_u6": 0,
                }
            )
        total_affine_terms += point_term_count
        point_records.append(
            {
                "point_id": point["point_id"],
                "parity_sheet": point["parity_sheet"],
                "ordered_graph_ids_sha256": canonical_json_hash(graph_ids),
                "ordered_graph_ids_equal_LSZ_basis_termwise": True,
                "graph_count": 56,
                "affine_coefficient_term_count": point_term_count,
                "coefficient_action_records": coefficient_action_records,
                "coefficient_action_records_sha256": canonical_json_hash(
                    coefficient_action_records
                ),
                "all_c0_and_c1_actions_verified": True,
            }
        )
    tree = input_payload["all_plus_tree_zero_audit"]
    if (
        tree["backend"] != "T2"
        or tree["check_count"] != 4
        or tree["all_zero"] is not True
        or any(record["tree_value_mod_prime"] != 0 for record in tree["records"])
    ):
        raise AllPlusNLOSmokeError("all-plus tree-zero audit changed")
    if lsz_certificate["payload"]["lsz_projection"]["projection_matrix_hash"] != (
        projection_payload["projection_matrix_hash"]
    ):
        raise AllPlusNLOSmokeError("LSZ certificate/projection matrix hash mismatch")
    return {
        "upstream_authorization_scope": "all_plus_R_12345_at_u6",
        "extension_scope": "same_two_parity_points_all_plus_R_12345_at_u2",
        "extension_method": (
            "topology-only diagonal graph projection applied coefficientwise in GF(p)[u]"
        ),
        "ordered_LSZ_basis_graph_ids": basis_ids,
        "ordered_LSZ_basis_graph_ids_sha256": canonical_json_hash(basis_ids),
        "ordered_basis_count": 56,
        "rank": 31,
        "kernel_dimension": 25,
        "diagonal": diagonal,
        "projection_matrix_hash": projection_payload["projection_matrix_hash"],
        "sparse_matrix_records_have_no_u_or_numerator_fields": True,
        "projection_depends_only_on_graph_topology": True,
        "point_records": point_records,
        "point_records_sha256": canonical_json_hash(point_records),
        "total_affine_coefficient_terms_checked": total_affine_terms,
        "all_c0_and_c1_coefficients_checked": True,
        "all_u2_and_u6_commutation_residuals_zero": True,
        "all_plus_tree_zero": {
            "backend": tree["backend"],
            "record_count": tree["check_count"],
            "records_sha256": tree["records_hash"],
            "tree_value_independent_of_loop_state_parameter_u": True,
            "reason": "the T2 object is tree-level and contains no loop-state trace",
        },
        "u2_two_point_LSZ_projection_authorized_by_this_extension": True,
        "general_u_or_general_kinematics_authorized": False,
    }


def audit_u2_lsz_projection_extension(
    family_points: Sequence[Mapping[str, Any]],
    lsz_certificate: Mapping[str, Any],
    lsz_input: Mapping[str, Any],
    lsz_projection: Mapping[str, Any],
) -> dict[str, Any]:
    """Public coefficientwise topology audit for one-to-ten affine points."""

    return _u2_lsz_projection_extension(
        family_points,
        lsz_certificate,
        lsz_input,
        lsz_projection,
    )


def _load_pre_target_inputs(spec: Mapping[str, Any]) -> dict[str, Any]:
    """Load every scientific input except the post-audit amplitude target."""

    upstream = spec["upstream"]
    artifacts = {
        label: _read_pinned_artifact(record)
        for label, record in upstream.items()
        if label not in {"conventions"}
        and isinstance(record, Mapping)
        and "content_sha256" in record
    }
    dynamic_manifest_path = _resolve(upstream["dynamic_reduction_manifest"]["path"])
    verify_bundle_manifest(dynamic_manifest_path, bundle_root=dynamic_manifest_path.parent)
    helicity_bundle_path = _resolve(upstream["helicity_points"]["bundle_path"])
    helicity_bundle = read_artifact(
        helicity_bundle_path,
        expected_content_hash=upstream["helicity_points"]["bundle_sha256"],
    )
    verify_bundle_manifest(helicity_bundle_path, bundle_root=helicity_bundle_path.parent)
    helicity_stage = read_artifact(
        helicity_bundle_path.parent / "artifacts/helicity_kinematics_stage_spec.json"
    )
    if helicity_stage["content_hash"] not in {
        member["content_hash"] for member in helicity_bundle["payload"]["members"]
    }:
        raise AllPlusNLOSmokeError("helicity StageSpec is not bound by its bundle")

    convention_record = upstream["conventions"]
    convention = load_convention_spec(_resolve(convention_record["path"]))
    if convention_spec_hash(convention) != convention_record["canonical_sha256"]:
        raise AllPlusNLOSmokeError("live convention spec hash changed")

    lsz = artifacts["lsz_authorization"]["payload"]
    if lsz.get("status") != "ALL_PLUS_LSZ_AMPUTATED_PROJECTION_AUTHORIZED":
        raise AllPlusNLOSmokeError("external-bubble LSZ authorization is absent")
    lsz_root = _resolve("artifacts/external-bubble-lsz-projection")
    lsz_input = read_artifact(
        lsz_root / "dag/graph_and_tree_input_evidence.json",
        expected_content_hash=lsz["lineage"]["graph_tree_input_evidence_sha256"],
    )
    lsz_projection = read_artifact(
        lsz_root / "dag/lsz_linear_projection.json",
        expected_content_hash=lsz["lineage"]["projection_sha256"],
    )
    family = artifacts["affine_integrand_family"]["payload"]
    points = family.get("point_families")
    if not isinstance(points, list) or [point.get("point_id") for point in points] != list(
        POINT_IDS
    ):
        raise AllPlusNLOSmokeError("affine family does not contain the frozen parity pair")
    table = artifacts["dynamic_reduction_table"]["payload"]
    if (
        table["coefficient_field"]["field"] != f"GF({PRIME})(d)"
        or table["source_coverage"]["source_count"] != 472
        or len(table["rows"]) != 472
    ):
        raise AllPlusNLOSmokeError("dynamic reduction table scope changed")
    scalar = artifacts["scalar_toolchain"]["payload"]
    if (
        scalar.get("status") != "SCALAR_BUBBLE_TRIANGLE_BOX_EVALUATOR_DEPLOYED"
        or scalar["normalization"]["normalization_id"]
        != "qcdloop_native_rGamma_divided"
        or scalar["normalization"]["integral_basis_bridge"]
        != "I_n^normalized_i_pi_D_over_2=rGamma*I_n^QCDLoop"
    ):
        raise AllPlusNLOSmokeError("QCDLoop normalization evidence changed")
    theorem = artifacts["shifted_pentagon_theorem"]["payload"]
    if (
        theorem.get("status") != "CONDITIONAL_THEOREM_VERIFIED"
        or theorem["theorem"]["shifted_integral_holomorphic_at_epsilon_zero"] is not True
        or theorem["exact_basis_boundary"]["P5_Dplus2_retained_exact"] is not True
        or theorem["default_actual_coefficient_assessment"]["omission_authorized"]
        is not False
    ):
        raise AllPlusNLOSmokeError("shifted-pentagon conditional theorem changed")
    helicity_payload = artifacts["helicity_points"]["payload"]
    field = helicity_payload["field"]
    if field["prime"] != PRIME or field["square_root_two"] != 95913:
        raise AllPlusNLOSmokeError("helicity finite-field roots changed")
    stripping = convention.section("stripping")
    expected_coupling = (
        "with tilde_f graph vertices strip (g/sqrt(2))^(n-2+2L); "
        "at L=1 strip (g/sqrt(2))^n"
    )
    if stripping["coupling"] != expected_coupling:
        raise AllPlusNLOSmokeError("source graph coupling convention changed")
    tree_normalization = helicity_stage["payload"]["stage_spec"]["tree_audit"][
        "backend_normalization"
    ]
    if tree_normalization != "sqrt(2)^3*A5_T2=ParkeTaylor_--+++":
        raise AllPlusNLOSmokeError("independent tree sqrt(2)^3 audit changed")

    return {
        "artifacts": artifacts,
        "convention": convention,
        "helicity_bundle": helicity_bundle,
        "helicity_stage": helicity_stage,
        "family_points": points,
        "dynamic_manifest_path": dynamic_manifest_path,
        "lsz_input": lsz_input,
        "lsz_projection": lsz_projection,
    }


def _normalization_bridge(inputs: Mapping[str, Any]) -> dict[str, Any]:
    convention = inputs["convention"]
    stripping = convention.section("stripping")
    helicity_stage = inputs["helicity_stage"]
    tree_evidence = helicity_stage["payload"]["stage_spec"]["tree_audit"][
        "backend_normalization"
    ]
    n = 5
    loop_order = 1
    tree_exponent = n - 2
    loop_coupling_power = n - 2 + 2 * loop_order
    if tree_exponent != 3 or loop_coupling_power != 5:
        raise AllPlusNLOSmokeError("normalization exponent arithmetic failed")
    if "sqrt(2)^3" not in tree_evidence or "(g/sqrt(2))^(n-2+2L)" not in stripping[
        "coupling"
    ]:
        raise AllPlusNLOSmokeError("normalization exponent lacks independent evidence")
    return {
        "derivation_order": [
            "read frozen source conventions",
            "confirm independent tree sqrt(2)^(n-2) normalization",
            "evaluate one-loop coupling power n-2+2L",
            "freeze exponent before target access",
        ],
        "n": n,
        "L": loop_order,
        "tree_exponent_n_minus_2": tree_exponent,
        "loop_vertex_increment_2L": 2 * loop_order,
        "loop_coupling_power_n_minus_2_plus_2L": loop_coupling_power,
        "derived_sqrt2_exponent": loop_coupling_power,
        "source_coupling_convention": stripping["coupling"],
        "source_global_i_convention": stripping["global_i"],
        "source_leading_color_convention": stripping["leading_color"],
        "independent_tree_normalization_evidence": tree_evidence,
        "bridge_direction": (
            "multiply graph coefficient stripped in (g/sqrt(2))^5 by sqrt(2)^5 "
            "to compare with target stripped in g^5"
        ),
        "target_value_consumed_during_derivation": False,
        "exponent_selected_without_target": True,
    }


def _input_evidence_payload(
    spec: Mapping[str, Any], inputs: Mapping[str, Any]
) -> dict[str, Any]:
    artifacts = inputs["artifacts"]
    scalar = artifacts["scalar_toolchain"]["payload"]
    theorem = artifacts["shifted_pentagon_theorem"]["payload"]
    color_audit = _column_equality_audit(artifacts["color_assembly"])
    normalization = _normalization_bridge(inputs)
    u2_lsz_extension = _u2_lsz_projection_extension(
        inputs["family_points"],
        artifacts["lsz_authorization"],
        inputs["lsz_input"],
        inputs["lsz_projection"],
    )
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "lineage": {
            label: artifact["content_hash"] for label, artifact in artifacts.items()
        }
        | {
            "helicity_bundle_sha256": inputs["helicity_bundle"]["content_hash"],
            "helicity_stage_sha256": inputs["helicity_stage"]["content_hash"],
            "conventions_canonical_sha256": convention_spec_hash(inputs["convention"]),
            "lsz_graph_tree_input_evidence_sha256": inputs["lsz_input"][
                "content_hash"
            ],
            "lsz_linear_projection_sha256": inputs["lsz_projection"][
                "content_hash"
            ],
        },
        "lsz_scope": {
            "upstream_u6_status": artifacts["lsz_authorization"]["payload"]["status"],
            "regular_projected_graph_count": artifacts["lsz_authorization"]["payload"][
                "projected_integrand"
            ]["graph_count"],
            "upstream_u6_external_bubble_blocker_resolved": artifacts[
                "lsz_authorization"
            ]["payload"]["authorization"][
                "gate1a_external_bubble_blocker_resolved"
            ],
            "u2_projection_extension": u2_lsz_extension,
            "u2_two_point_external_bubble_projection_authorized": True,
            "u6_authorization_used_without_extension": False,
        },
        "color_column_equality": color_audit,
        "qcdloop_normalization": {
            "normalization_id": scalar["normalization"]["normalization_id"],
            "native_integral": scalar["normalization"]["native_integral"],
            "integral_basis_bridge": scalar["normalization"]["integral_basis_bridge"],
            "measure_bridge": scalar["normalization"]["convention_measure_bridge"],
            "global_i_policy": scalar["normalization"]["global_i_policy"],
            "bubble_live_smoke": scalar["smoke"]["euclidean_massless_bubble"],
            "formal_box_coefficients": {
                "epsilon^-2": "2/(s*t)",
                "epsilon^-1": "2/(s*t)*(L_M-L_s-L_t)",
            },
            "formal_bubble_coefficients": {
                "epsilon^-1": 1,
                "epsilon^0": "2-L_s",
            },
        },
        "shifted_pentagon_scope": {
            "source_status": theorem["status"],
            "shifted_integral_holomorphic_at_epsilon_zero": theorem["theorem"][
                "shifted_integral_holomorphic_at_epsilon_zero"
            ],
            "conditional_conclusion": theorem["theorem"]["conditional_conclusion"],
            "exact_basis_retains_P5_Dplus2": theorem["exact_basis_boundary"][
                "P5_Dplus2_retained_exact"
            ],
            "persistent_default_omission_authorized": theorem[
                "default_actual_coefficient_assessment"
            ]["omission_authorized"],
            "fixed_GF_kinematic_specialization_is_not_function_reconstruction": True,
        },
        "normalization_bridge_derived_before_target": normalization,
        "pre_target_boundary": {
            "post_audit_target_artifact_read": False,
            "post_audit_target_value_consumed": False,
            "normalization_exponent_frozen": True,
            "negative_controls_run": False,
        },
    }


def _epsilon_polynomial(coefficients: Sequence[int], prime: int) -> list[int]:
    """Substitute ``d=4-2 epsilon`` in a low-to-high polynomial."""

    output = [0] * len(coefficients)
    for degree, coefficient in enumerate(coefficients):
        for epsilon_power in range(degree + 1):
            output[epsilon_power] = (
                output[epsilon_power]
                + coefficient
                * math.comb(degree, epsilon_power)
                * pow(4, degree - epsilon_power, prime)
                * pow(-2, epsilon_power, prime)
            ) % prime
    return output


def epsilon_series(
    rational: GFRational, *, through_power: int
) -> dict[str, Any]:
    """Return exact GF(p) Laurent coefficients after ``d=4-2 epsilon``."""

    prime = rational.prime
    numerator = _epsilon_polynomial(rational.numerator, prime)
    denominator = _epsilon_polynomial(rational.denominator, prime)
    numerator_order = next(
        (index for index, value in enumerate(numerator) if value % prime), None
    )
    if numerator_order is None:
        return {
            "status": "ZERO_RATIONAL_FUNCTION",
            "epsilon_valuation": 0,
            "coefficients_mod_prime": {
                f"epsilon^{power}": 0 for power in range(through_power + 1)
            },
        }
    denominator_order = next(
        (index for index, value in enumerate(denominator) if value % prime), None
    )
    if denominator_order is None:  # impossible for a GFRational, defensive here
        raise AllPlusNLOSmokeError("zero denominator after epsilon substitution")
    valuation = numerator_order - denominator_order
    if valuation > through_power:
        return {
            "status": "NONZERO_RATIONAL_FUNCTION",
            "epsilon_valuation": valuation,
            "coefficients_mod_prime": {},
        }
    reduced_num = numerator[numerator_order:]
    reduced_den = denominator[denominator_order:]
    quotient: list[int] = []
    for index in range(through_power - valuation + 1):
        rhs = reduced_num[index] if index < len(reduced_num) else 0
        for offset in range(1, min(index, len(reduced_den) - 1) + 1):
            rhs = (rhs - reduced_den[offset] * quotient[index - offset]) % prime
        quotient.append(rhs * pow(reduced_den[0], -1, prime) % prime)
    coefficients = {
        f"epsilon^{valuation + index}": value
        for index, value in enumerate(quotient)
    }
    return {
        "status": "NONZERO_RATIONAL_FUNCTION",
        "epsilon_valuation": valuation,
        "coefficients_mod_prime": coefficients,
    }


def _coefficient(series: Mapping[str, Any], power: int) -> int:
    value = series["coefficients_mod_prime"].get(f"epsilon^{power}", 0)
    if type(value) is not int:
        raise AllPlusNLOSmokeError("epsilon coefficient must be an integer residue")
    return value


def _point_prediction(
    point: Mapping[str, Any],
    vector_payload: Mapping[str, Any],
    *,
    require_fixed_kinematics: bool,
) -> dict[str, Any]:
    prime = point.get("prime")
    if type(prime) is not int or prime < 3:
        raise AllPlusNLOSmokeError("point prime must be an odd-prime residue field")
    if vector_payload.get("basis_id") != "exact_shifted_scalar_5pt_v2":
        raise AllPlusNLOSmokeError("reweight provider returned the wrong canonical basis")
    if vector_payload.get("coefficient_field") != f"GF({prime})(d)":
        raise AllPlusNLOSmokeError("reweight provider returned the wrong coefficient field")
    components = vector_payload.get("components")
    if not isinstance(components, Mapping) or set(components) != set(MASTER_IDS):
        raise AllPlusNLOSmokeError("canonical reweighted vector must contain 11 masters")
    vector = {
        master: GFRational.from_payload(components[master]) for master in MASTER_IDS
    }
    if any(value.prime != prime for value in vector.values()):
        raise AllPlusNLOSmokeError("canonical vector mixes finite fields")

    dots = point.get("adjacent_dot_products_mod_prime")
    if not isinstance(dots, list) or len(dots) != 5 or any(type(x) is not int for x in dots):
        raise AllPlusNLOSmokeError("point lacks five adjacent dot products")
    invariants = {name: (2 * value) % prime for name, value in zip(INVARIANTS, dots)}
    expected_invariants = {
        "s12": 79969,
        "s23": 915322,
        "s34": 32710,
        "s45": 465741,
        "s51": 621609,
    }
    if require_fixed_kinematics and (prime != PRIME or invariants != expected_invariants):
        raise AllPlusNLOSmokeError(
            "fixed dynamic table cannot be reused at a different kinematic point; "
            "supply a symbolic-table ReweightProvider"
        )

    pole = 0
    finite_constant = 0
    logs = {letter: 0 for letter in LOG_LETTERS}
    master_records: list[dict[str, Any]] = []
    for master, (s_name, t_name, mass_name) in BOX_KINEMATICS.items():
        expansion = epsilon_series(vector[master], through_power=2)
        if expansion["epsilon_valuation"] != 1:
            raise AllPlusNLOSmokeError(f"{master} coefficient must start at epsilon^1")
        b1 = _coefficient(expansion, 1)
        b2 = _coefficient(expansion, 2)
        scale = (
            2
            * pow(invariants[s_name] * invariants[t_name] % prime, -1, prime)
        ) % prime
        pole_term = b1 * scale % prime
        finite_term = b2 * scale % prime
        log_terms = {letter: 0 for letter in LOG_LETTERS}
        log_terms[f"L_{mass_name}"] = (log_terms[f"L_{mass_name}"] + pole_term) % prime
        log_terms[f"L_{s_name}"] = (log_terms[f"L_{s_name}"] - pole_term) % prime
        log_terms[f"L_{t_name}"] = (log_terms[f"L_{t_name}"] - pole_term) % prime
        pole = (pole + pole_term) % prime
        finite_constant = (finite_constant + finite_term) % prime
        for letter in LOG_LETTERS:
            logs[letter] = (logs[letter] + log_terms[letter]) % prime
        master_records.append(
            {
                "master": master,
                "topology": "one_mass_box",
                "kinematics": {"s": s_name, "t": t_name, "M": mass_name},
                "coefficient_rational": components[master],
                "coefficient_expansion": expansion,
                "qcdloop_scale_2_over_s_t_mod_prime": scale,
                "epsilon_pole_contribution_mod_prime": pole_term,
                "formal_log_contributions_mod_prime": log_terms,
                "finite_constant_contribution_mod_prime": finite_term,
            }
        )

    for master, invariant_name in BUBBLE_KINEMATICS.items():
        expansion = epsilon_series(vector[master], through_power=1)
        if expansion["epsilon_valuation"] != 0:
            raise AllPlusNLOSmokeError(f"{master} coefficient must start at epsilon^0")
        u0 = _coefficient(expansion, 0)
        u1 = _coefficient(expansion, 1)
        pole_term = u0
        finite_term = (2 * u0 + u1) % prime
        log_terms = {letter: 0 for letter in LOG_LETTERS}
        log_terms[f"L_{invariant_name}"] = (-u0) % prime
        pole = (pole + pole_term) % prime
        finite_constant = (finite_constant + finite_term) % prime
        for letter in LOG_LETTERS:
            logs[letter] = (logs[letter] + log_terms[letter]) % prime
        master_records.append(
            {
                "master": master,
                "topology": "massless_bubble",
                "kinematics": {"s": invariant_name},
                "coefficient_rational": components[master],
                "coefficient_expansion": expansion,
                "epsilon_pole_contribution_mod_prime": pole_term,
                "formal_log_contributions_mod_prime": log_terms,
                "finite_constant_contribution_mod_prime": finite_term,
            }
        )

    p5_expansion = epsilon_series(vector["P5_Dplus2"], through_power=2)
    if p5_expansion["epsilon_valuation"] < 1:
        raise AllPlusNLOSmokeError("P5_Dplus2 coefficient is not epsilon suppressed")
    p5_record = {
        "master": "P5_Dplus2",
        "topology": "shifted_six_dimensional_pentagon",
        "coefficient_rational": components["P5_Dplus2"],
        "coefficient_expansion": p5_expansion,
        "fixed_GF_coefficient_valuation_at_least_one": True,
        "upstream_shifted_integral_holomorphic_at_epsilon_zero": True,
        "finite_contribution_mod_prime_under_declared_condition": 0,
        "unconditional_function_level_omission_authorized": False,
        "conditional_scope": (
            "nonsingular kinematic lift of this GF point and no unlisted inverse-epsilon mixing"
        ),
    }
    master_records.append(p5_record)
    if pole != 0 or any(logs.values()):
        raise AllPlusNLOSmokeError(
            f"Laurent cancellation failed: pole={pole}, logs={logs}"
        )
    return {
        "point_id": point["point_id"],
        "parity_sheet": point["parity_sheet"],
        "prime": prime,
        "adjacent_invariants_mod_prime": invariants,
        "weight_vector_sha256": vector_payload["weight_vector_sha256"],
        "canonical_vector_sha256": canonical_json_hash(components),
        "canonical_vector": components,
        "master_expansion_records": master_records,
        "master_expansion_records_sha256": canonical_json_hash(master_records),
        "total_epsilon_pole_residual_mod_prime": pole,
        "formal_log_residuals_mod_prime": logs,
        "formal_log_residuals_sha256": canonical_json_hash(logs),
        "all_formal_logs_cancel": True,
        "raw_finite_constant_mod_prime": finite_constant,
        "p5_conditional_scope": p5_record,
    }


def predict_regular_nlo_points(
    point_families: Sequence[Mapping[str, Any]],
    *,
    reweight_provider: ReweightProvider,
    symbolic_table: Mapping[str, Any] | None = None,
    square_root_two: int,
    normalization_exponent: int,
) -> list[dict[str, Any]]:
    """Predict between one and ten point families through a reduction adapter.

    The checked-in run uses the fixed reusable dynamic table at two parity
    sheets.  A future caller may pass up to ten point families together with a
    provider that evaluates ``symbolic_table`` at each point.  No target data is
    accepted by this API.
    """

    if isinstance(point_families, (str, bytes)) or not isinstance(
        point_families, Sequence
    ):
        raise AllPlusNLOSmokeError("point_families must be a sequence")
    if not 1 <= len(point_families) <= 10:
        raise AllPlusNLOSmokeError("prediction API accepts between one and ten points")
    primes = {point.get("prime") for point in point_families}
    if len(primes) != 1 or any(type(prime) is not int or prime < 3 for prime in primes):
        raise AllPlusNLOSmokeError("one prediction call requires one declared prime")
    prime = next(iter(primes))
    if type(square_root_two) is not int or square_root_two * square_root_two % prime != 2:
        raise AllPlusNLOSmokeError("square_root_two is not a root of two")
    if type(normalization_exponent) is not int or normalization_exponent < 0:
        raise AllPlusNLOSmokeError("normalization exponent must be nonnegative")
    point_ids = [point.get("point_id") for point in point_families]
    if any(not isinstance(point_id, str) for point_id in point_ids) or len(
        set(point_ids)
    ) != len(point_ids):
        raise AllPlusNLOSmokeError("point IDs must be unique strings")

    factor = pow(square_root_two, normalization_exponent, prime)
    predictions: list[dict[str, Any]] = []
    for point in point_families:
        materialized = point.get("regular_source_exponent_union", {}).get(
            "u2_FDH_materialization"
        )
        if not isinstance(materialized, Mapping):
            raise AllPlusNLOSmokeError("point lacks a u=2 FDH source materialization")
        if (
            materialized.get("u") != 2
            or materialized.get("formal_D_spin") != 4
            or materialized.get("nonzero_source_term_count") != 472
        ):
            raise AllPlusNLOSmokeError("u=2 FDH materialization scope changed")
        terms = materialized.get("terms")
        if not isinstance(terms, list) or len(terms) != 472:
            raise AllPlusNLOSmokeError("u=2 source table must contain 472 terms")
        weights: dict[tuple[int, int, int, int, int], int] = {}
        for term in terms:
            if not isinstance(term, Mapping) or set(term) != {
                "powers",
                "coefficient_mod_prime",
            }:
                raise AllPlusNLOSmokeError("source-weight term schema changed")
            powers = term["powers"]
            if (
                not isinstance(powers, list)
                or len(powers) != 5
                or any(type(value) is not int for value in powers)
                or tuple(powers) in weights
            ):
                raise AllPlusNLOSmokeError("source powers must be unique integer 5-tuples")
            coefficient = term["coefficient_mod_prime"]
            if type(coefficient) is not int:
                raise AllPlusNLOSmokeError("source weight must be an integer residue")
            weights[tuple(powers)] = coefficient
        provider_result = reweight_provider(
            weights, point=point, symbolic_table=symbolic_table
        )
        prediction = _point_prediction(
            point,
            provider_result,
            require_fixed_kinematics=symbolic_table is None,
        )
        prediction["source_weight_table_sha256"] = materialized[
            "source_weight_table_sha256"
        ]
        prediction["sqrt2_mod_prime"] = square_root_two
        prediction["normalization_exponent"] = normalization_exponent
        prediction["normalization_factor_mod_prime"] = factor
        prediction["normalized_finite_value_mod_prime"] = (
            prediction["raw_finite_constant_mod_prime"] * factor % prime
        )
        predictions.append(prediction)
    return predictions


def _fixed_reweight_provider(
    manifest_path: Path,
) -> Callable[..., Mapping[str, Any]]:
    def provider(
        source_weights: Mapping[tuple[int, int, int, int, int], int],
        *,
        point: Mapping[str, Any],
        symbolic_table: Mapping[str, Any] | None,
    ) -> Mapping[str, Any]:
        if symbolic_table is not None:
            raise AllPlusNLOSmokeError(
                "the checked-in provider is fixed-kinematic; pass a symbolic provider"
            )
        return reweight_dynamic_source_inventory(
            source_weights,
            manifest_path=manifest_path,
            verify_raw_bundle=False,
        )

    return provider


def _prediction_payload(
    spec: Mapping[str, Any], inputs: Mapping[str, Any], input_evidence: Mapping[str, Any]
) -> dict[str, Any]:
    normalization = input_evidence["payload"]["normalization_bridge_derived_before_target"]
    u2_extension = input_evidence["payload"]["lsz_scope"]["u2_projection_extension"]
    if (
        u2_extension["u2_two_point_LSZ_projection_authorized_by_this_extension"]
        is not True
        or u2_extension["rank"] != 31
        or u2_extension["kernel_dimension"] != 25
    ):
        raise AllPlusNLOSmokeError("u=2 LSZ projection extension is incomplete")
    exponent = normalization["derived_sqrt2_exponent"]
    if exponent != 5 or normalization["target_value_consumed_during_derivation"] is not False:
        raise AllPlusNLOSmokeError("normalization exponent was not independently frozen")
    square_root_two = inputs["artifacts"]["helicity_points"]["payload"]["field"][
        "square_root_two"
    ]
    predictions = predict_regular_nlo_points(
        inputs["family_points"],
        reweight_provider=_fixed_reweight_provider(inputs["dynamic_manifest_path"]),
        symbolic_table=None,
        square_root_two=square_root_two,
        normalization_exponent=exponent,
    )
    if [record["point_id"] for record in predictions] != list(POINT_IDS):
        raise AllPlusNLOSmokeError("prediction point order changed")
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "prediction_scope": {
            "point_count": 2,
            "point_ids": list(POINT_IDS),
            "parity_sheets": ["positive", "negative"],
            "u": 2,
            "D_spin": 4,
            "source_inventory_count_per_point": 472,
            "future_api_maximum_point_count": 10,
            "future_symbolic_table_adapter_supported": True,
            "lsz_projection_scope": "u2_two_point_extension",
            "lsz_u2_extension_records_sha256": u2_extension[
                "point_records_sha256"
            ],
        },
        "normalization_bridge": normalization,
        "normalization_factor_mod_prime": pow(square_root_two, exponent, PRIME),
        "point_predictions": predictions,
        "point_prediction_manifest_sha256": canonical_json_hash(predictions),
        "aggregate_laurent_audit": {
            "pole_residuals_mod_prime": [
                record["total_epsilon_pole_residual_mod_prime"] for record in predictions
            ],
            "formal_log_residuals": [
                record["formal_log_residuals_mod_prime"] for record in predictions
            ],
            "formal_log_residuals_sha256": canonical_json_hash(
                [record["formal_log_residuals_mod_prime"] for record in predictions]
            ),
            "all_poles_zero": True,
            "all_formal_log_coefficients_zero": True,
        },
        "raw_finite_values_mod_prime": [
            record["raw_finite_constant_mod_prime"] for record in predictions
        ],
        "normalized_values_mod_prime": [
            record["normalized_finite_value_mod_prime"] for record in predictions
        ],
        "p5_scope": {
            "coefficient_valuations": [
                record["p5_conditional_scope"]["coefficient_expansion"][
                    "epsilon_valuation"
                ]
                for record in predictions
            ],
            "fixed_GF_valuation_at_least_one": True,
            "shifted_integral_holomorphic_at_epsilon_zero": True,
            "finite_contribution_zero_in_declared_conditional_scope": True,
            "unconditional_function_level_omission_authorized": False,
            "conditional_field": (
                "GF(1000033) coefficient valuation plus upstream analytic holomorphy; "
                "requires a nonsingular kinematic lift and no inverse-epsilon mixing"
            ),
        },
        "pre_target_freeze": {
            "post_audit_target_read": False,
            "target_value_consumed": False,
            "normalization_exponent_selected_from_target": False,
            "negative_controls_run": False,
            "prediction_is_complete_before_target_snapshot": True,
        },
    }


def build_pre_target_artifacts(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> dict[str, dict[str, Any]]:
    """Build the target-independent prefix of the scientific DAG."""

    spec = load_stage_spec(spec_path)
    spec_hash = stage_spec_hash(spec)
    inputs = _load_pre_target_inputs(spec)
    stage = make_artifact(
        artifact_type=STAGE_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload={"stage_spec": spec, "stage_spec_hash": spec_hash},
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
    return {
        STAGE_PATH: stage,
        INPUT_EVIDENCE_PATH: input_evidence,
        PREDICTION_PATH: prediction,
    }


def _post_audit_target_payload(
    spec: Mapping[str, Any], prediction: Mapping[str, Any]
) -> dict[str, Any]:
    """Read the target only after a complete prediction artifact exists."""

    verify_artifact(prediction)
    if prediction["artifact_type"] != PREDICTION_ARTIFACT_TYPE:
        raise AllPlusNLOSmokeError("post-audit target requires a prediction artifact")
    if prediction["payload"]["pre_target_freeze"]["target_value_consumed"] is not False:
        raise AllPlusNLOSmokeError("prediction was contaminated by target data")
    record = spec["post_audit_target"]
    target = _read_pinned_artifact(record)
    payload = target["payload"]
    normalization = payload["normalization_bridge"]
    if (
        normalization["target_object"]
        != "A_all_plus/(i*cGamma)|epsilon0 with common i stripped"
        or normalization["project_global_i"] != "stripped"
        or normalization["project_leading_color"]
        != "strip N_c*Tr(T^a1...T^a5)"
    ):
        raise AllPlusNLOSmokeError("post-audit target normalization changed")
    selected = [row for row in payload["records"] if row.get("point_id") in POINT_IDS]
    selected.sort(key=lambda row: POINT_IDS.index(row["point_id"]))
    if [row["point_id"] for row in selected] != list(POINT_IDS):
        raise AllPlusNLOSmokeError("post-audit target lacks the frozen parity pair")
    target_records = [
        {
            "point_id": row["point_id"],
            "parity_sheet": row["parity_sheet"],
            "normalized_target_mod_prime": row["normalized_target_mod_prime"],
            "source_record_passed": row["passed"],
        }
        for row in selected
    ]
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "read_order_proof": {
            "prediction_artifact_content_hash": prediction["content_hash"],
            "prediction_artifact_verified_before_target_read": True,
            "prediction_upstream_of_this_snapshot": True,
            "normalization_exponent_already_frozen": prediction["payload"][
                "normalization_bridge"
            ]["derived_sqrt2_exponent"],
            "negative_controls_not_yet_run": True,
        },
        "target_lineage": {
            "content_sha256": target["content_hash"],
            "spec_sha256": target["spec_hash"],
            "artifact_type": target["artifact_type"],
            "source": payload["source"],
        },
        "target_normalization": normalization,
        "target_records": target_records,
        "target_records_sha256": canonical_json_hash(target_records),
    }


def _certificate_payload(
    spec: Mapping[str, Any],
    input_evidence: Mapping[str, Any],
    prediction: Mapping[str, Any],
    target_snapshot: Mapping[str, Any],
) -> dict[str, Any]:
    predicted = prediction["payload"]
    target = target_snapshot["payload"]
    sqrt2 = predicted["point_predictions"][0]["sqrt2_mod_prime"]
    comparisons = []
    for prediction_record, target_record in zip(
        predicted["point_predictions"], target["target_records"]
    ):
        if prediction_record["point_id"] != target_record["point_id"]:
            raise AllPlusNLOSmokeError("prediction/target point order differs")
        normalized = prediction_record["normalized_finite_value_mod_prime"]
        target_value = target_record["normalized_target_mod_prime"]
        residual = (normalized - target_value) % PRIME
        negative_controls = []
        for exponent in (4, 6):
            value = (
                prediction_record["raw_finite_constant_mod_prime"]
                * pow(sqrt2, exponent, PRIME)
                % PRIME
            )
            negative_controls.append(
                {
                    "exponent": exponent,
                    "value_mod_prime": value,
                    "target_residual_mod_prime": (value - target_value) % PRIME,
                    "does_not_match_target": value != target_value,
                }
            )
        if residual != 0 or not all(
            record["does_not_match_target"] for record in negative_controls
        ):
            raise AllPlusNLOSmokeError("post-audit parity comparison failed")
        comparisons.append(
            {
                "point_id": prediction_record["point_id"],
                "parity_sheet": prediction_record["parity_sheet"],
                "raw_finite_value_mod_prime": prediction_record[
                    "raw_finite_constant_mod_prime"
                ],
                "normalization_exponent": prediction_record[
                    "normalization_exponent"
                ],
                "normalization_factor_mod_prime": prediction_record[
                    "normalization_factor_mod_prime"
                ],
                "normalized_prediction_mod_prime": normalized,
                "post_audit_target_mod_prime": target_value,
                "parity_residual_mod_prime": residual,
                "negative_controls_run_after_target_read": negative_controls,
            }
        )
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "status": AUTHORIZED_STATUS,
        "lineage": {
            "input_evidence_sha256": input_evidence["content_hash"],
            "pre_target_prediction_sha256": prediction["content_hash"],
            "post_audit_target_snapshot_sha256": target_snapshot["content_hash"],
            "affine_integrand_family_sha256": input_evidence["payload"]["lineage"][
                "affine_integrand_family"
            ],
            "dynamic_reduction_table_sha256": input_evidence["payload"]["lineage"][
                "dynamic_reduction_table"
            ],
            "dynamic_reduction_manifest_sha256": input_evidence["payload"]["lineage"][
                "dynamic_reduction_manifest"
            ],
            "shifted_pentagon_theorem_sha256": input_evidence["payload"]["lineage"][
                "shifted_pentagon_theorem"
            ],
            "scalar_toolchain_sha256": input_evidence["payload"]["lineage"][
                "scalar_toolchain"
            ],
            "lsz_authorization_sha256": input_evidence["payload"]["lineage"][
                "lsz_authorization"
            ],
            "color_assembly_sha256": input_evidence["payload"]["lineage"][
                "color_assembly"
            ],
            "helicity_points_sha256": input_evidence["payload"]["lineage"][
                "helicity_points"
            ],
            "post_audit_target_source_sha256": target["target_lineage"][
                "content_sha256"
            ],
        },
        "color_projection": {
            "ring_column": "R_12345",
            "leading_single_trace_column": "S_12345",
            "termwise_graph_count": 56,
            "termwise_equality_records_sha256": input_evidence["payload"][
                "color_column_equality"
            ]["records_sha256"],
            "all_graph_ids_and_coefficients_equal_termwise": True,
        },
        "lsz_u2_projection_extension": {
            "upstream_u6_authorization_not_reused_numerically": True,
            "ordered_graph_basis_count": input_evidence["payload"]["lsz_scope"][
                "u2_projection_extension"
            ]["ordered_basis_count"],
            "rank": input_evidence["payload"]["lsz_scope"]["u2_projection_extension"][
                "rank"
            ],
            "kernel_dimension": input_evidence["payload"]["lsz_scope"][
                "u2_projection_extension"
            ]["kernel_dimension"],
            "point_records_sha256": input_evidence["payload"]["lsz_scope"][
                "u2_projection_extension"
            ]["point_records_sha256"],
            "all_c0_and_c1_coefficients_checked": True,
            "all_plus_tree_zero_independent_of_u": True,
            "u2_two_point_scope_authorized": True,
            "general_u_or_general_kinematics_authorized": False,
        },
        "laurent_result": predicted["aggregate_laurent_audit"]
        | {
            "raw_finite_values_mod_prime": predicted["raw_finite_values_mod_prime"],
            "p5_scope": predicted["p5_scope"],
        },
        "normalization": predicted["normalization_bridge"]
        | {
            "sqrt2_mod_prime": sqrt2,
            "sqrt2_power_5_mod_prime": predicted["normalization_factor_mod_prime"],
            "negative_controls_were_not_used_to_select_exponent": True,
        },
        "post_audit_comparisons": comparisons,
        "post_audit_comparisons_sha256": canonical_json_hash(comparisons),
        "authorization": {
            "exact_two_point_parity_smoke_complete": True,
            "lsz_projection_extended_to_u2_two_point_scope": True,
            "both_parity_residuals_zero": True,
            "all_pole_and_formal_log_residuals_zero": True,
            "p5_fixed_GF_smoke_scope_conditional": True,
            "p5_unconditional_function_level_omission_authorized": False,
            "gate1a_complete": False,
            "gate1_complete": False,
        },
        "first_missing_conditions": [
            "four additional parity pairs (eight points) to reach five base points",
            "independent Path B",
            "function reconstruction",
        ],
        "claim_boundary": {
            "target_used_to_select_normalization_exponent": False,
            "lsz_projection_extended_to_u2_two_point_scope": True,
            "exact_in_epsilon_complete": False,
            "required_five_base_points_complete": False,
            "path_B_complete": False,
            "function_reconstruction_complete": False,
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
    prediction = artifacts[PREDICTION_PATH]
    target_snapshot = make_artifact(
        artifact_type=TARGET_ARTIFACT_TYPE,
        spec_hash=prediction["spec_hash"],
        payload=_post_audit_target_payload(spec, prediction),
        upstream_hashes=[prediction["content_hash"]],
    )
    certificate = make_artifact(
        artifact_type=CERTIFICATE_ARTIFACT_TYPE,
        spec_hash=prediction["spec_hash"],
        payload=_certificate_payload(
            spec,
            artifacts[INPUT_EVIDENCE_PATH],
            prediction,
            target_snapshot,
        ),
        upstream_hashes=[target_snapshot["content_hash"]],
    )
    artifacts[TARGET_SNAPSHOT_PATH] = target_snapshot
    artifacts[CERTIFICATE_PATH] = certificate
    return artifacts


def build_bundle(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    artifacts = build_bundle_artifacts(spec_path)
    certificate = artifacts[CERTIFICATE_PATH]
    manifest = make_bundle_manifest(
        artifacts,
        spec_hash=certificate["spec_hash"],
        root_hashes=[certificate["content_hash"]],
        metadata={"stage_id": "5pt-all-plus-two-point-parity-nlo-smoke-v1"},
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


def verify_certificate(
    certificate: Mapping[str, Any],
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> str:
    verify_artifact(certificate)
    if certificate["artifact_type"] != CERTIFICATE_ARTIFACT_TYPE:
        raise AllPlusNLOSmokeError("wrong all-plus NLO smoke certificate type")
    expected = build_bundle_artifacts(spec_path)[CERTIFICATE_PATH]
    if canonical_json_bytes(dict(certificate)) != canonical_json_bytes(expected):
        raise AllPlusNLOSmokeError(
            "all-plus NLO smoke certificate differs from strict live regeneration"
        )
    return certificate["content_hash"]


def verify_bundle(
    manifest_path: str | Path = DEFAULT_MANIFEST_PATH,
    *,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> AllPlusNLOSmokeVerification:
    expected_artifacts, expected_manifest = build_bundle(spec_path)
    root = Path(artifact_root)
    actual = {
        logical_path: read_artifact(root / logical_path)
        for logical_path in expected_artifacts
    }
    manifest = read_artifact(manifest_path)
    verify_bundle_manifest(manifest, actual)
    if canonical_json_bytes(manifest) != canonical_json_bytes(expected_manifest):
        raise AllPlusNLOSmokeError("NLO smoke manifest differs from live regeneration")
    for logical_path, expected in expected_artifacts.items():
        if canonical_json_bytes(actual[logical_path]) != canonical_json_bytes(expected):
            raise AllPlusNLOSmokeError(
                f"{logical_path} differs from strict live regeneration"
            )
    certificate = actual[CERTIFICATE_PATH]
    prediction = actual[PREDICTION_PATH]
    target_snapshot = actual[TARGET_SNAPSHOT_PATH]
    payload = certificate["payload"]
    comparisons = payload["post_audit_comparisons"]
    return AllPlusNLOSmokeVerification(
        manifest_hash=manifest["content_hash"],
        certificate_hash=certificate["content_hash"],
        spec_hash=certificate["spec_hash"],
        prediction_hash=prediction["content_hash"],
        target_snapshot_hash=target_snapshot["content_hash"],
        raw_values=tuple(payload["laurent_result"]["raw_finite_values_mod_prime"]),
        normalized_values=tuple(
            record["normalized_prediction_mod_prime"] for record in comparisons
        ),
        pole_residuals=tuple(
            payload["laurent_result"]["pole_residuals_mod_prime"]
        ),
        log_residual_hash=payload["laurent_result"][
            "formal_log_residuals_sha256"
        ],
        parity_residuals=tuple(
            record["parity_residual_mod_prime"] for record in comparisons
        ),
        status=payload["status"],
        gate1a_complete=payload["authorization"]["gate1a_complete"],
        gate1_complete=payload["authorization"]["gate1_complete"],
    )


__all__ = [
    "AUTHORIZED_STATUS",
    "CERTIFICATE_PATH",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_MANIFEST_PATH",
    "DEFAULT_SPEC_PATH",
    "INPUT_EVIDENCE_PATH",
    "PREDICTION_PATH",
    "STAGE_PATH",
    "TARGET_SNAPSHOT_PATH",
    "AllPlusNLOSmokeError",
    "AllPlusNLOSmokeVerification",
    "ReweightProvider",
    "audit_R12345_S12345_column_equality",
    "audit_u2_lsz_projection_extension",
    "build_bundle",
    "build_bundle_artifacts",
    "build_pre_target_artifacts",
    "epsilon_series",
    "load_stage_spec",
    "predict_regular_nlo_points",
    "stage_spec_hash",
    "validate_stage_spec",
    "verify_bundle",
    "verify_certificate",
    "write_bundle",
]
