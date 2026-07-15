"""Answer-blind Phase-3 H5/H6 algebraic structural certificates.

This module deliberately stops before tensor reduction, IBP, integration, or
helicity amplitudes.  H5 binds the complete FullBasis signed D5 interface,
checks an orientation-reversing finite-field isometry live on both frozen
fresh-vector profiles, and proves that all 209 rational Q[D_spin] vectors use
the same 1,127-coordinate restricted interface.  H6 independently rebuilds
the exact graph/ring/trace color algebra and publishes a factorized affine
assembly contract without a dense graph-by-coordinate matrix.

No known-amplitude target or solved closed-form numerator is read here.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
from math import gcd
import json
import os
from pathlib import Path
import tempfile
from typing import Any, Mapping, Sequence

import yaml

from .artifact_dag import (
    ArtifactValidationError,
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    read_artifact,
    verify_artifact,
)
from .color_projection import verify_color_projection_certificate
from .full_basis_evaluator import evaluate_basis_columns
from .graph_color_registry import (
    build_graph_color_registry,
    verify_graph_color_registry,
)
from .rational_reconstruction import chinese_remainder
from .stage04i.finite_field import FFOps
from . import layered_full_numerator_solver as frozen
from . import color_projection as color_projection_module


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/phase3_h5_h6_structural_5pt.yaml"
DEFAULT_OUTPUT_ROOT = ROOT / "artifacts/phase3-h5-h6-structural"

STAGE_ID = "5pt-phase3-h5-h6-algebraic-structural-prerequisite-v1"
STATUS = "H5_H6_ALGEBRAIC_INTEGRAND_COLOR_STRUCTURAL_PREREQUISITE_ONLY"

H5_TYPE = "Phase3H5D5ParityAffineInterfaceCertificate"
H6_TYPE = "Phase3H6FullColorAffineAssemblyContract"
BUNDLE_TYPE = "Phase3H5H6StructuralBundle"
CLEAN_REPLAY_TYPE = "Phase3H5H6StructuralCleanReplay"
Q_VECTOR_TYPE = "LayeredQDsAffineSparseRationalVector"


class Phase3H5H6StructuralError(ValueError):
    """Raised when a pin, algebraic identity, or claim boundary changes."""


@dataclass(frozen=True, slots=True)
class Phase3H5H6Verification:
    bundle_sha256: str
    H5_certificate_sha256: str
    H6_certificate_sha256: str
    clean_replay_sha256: str
    standard_column_count: int
    orbit_coordinate_count: int
    rational_vector_count: int
    graph_count: int
    double_trace_relation_count: int
    status: str


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise Phase3H5H6StructuralError(f"{label} must be a string-keyed mapping")
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise Phase3H5H6StructuralError(f"{label} must be a sequence")
    return value


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise Phase3H5H6StructuralError(
            f"{label} schema mismatch: missing={missing}, extra={extra}"
        )


def _require_hash(value: Any, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or value != value.lower()
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise Phase3H5H6StructuralError(f"{label} is not a lowercase SHA-256 digest")
    return value


def _source_sha256(relative_path: str) -> str:
    try:
        return sha256((ROOT / relative_path).read_bytes()).hexdigest()
    except OSError as exc:
        raise Phase3H5H6StructuralError(
            f"cannot read source-pinned path {relative_path}: {exc}"
        ) from exc


def _claim_boundary() -> dict[str, Any]:
    return {
        "status": STATUS,
        "H5_final_hard_gate_complete": False,
        "H6_final_hard_gate_complete": False,
        "IBP_reduction_complete": False,
        "integration_complete": False,
        "helicity_amplitudes_computed": False,
        "full_numerator_scientific_certificate": False,
        "S_layer_complete": False,
        "factorization_limits_verified": False,
        "known_amplitude_targets_consumed": False,
    }


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    root = _mapping(spec, "Phase3 H5/H6 StageSpec")
    _exact_keys(
        root,
        {
            "schema_version",
            "stage_id",
            "scope",
            "source_pins",
            "upstream",
            "H5_contract",
            "H6_contract",
            "artifact_plan",
            "claim_boundary",
        },
        "Phase3 H5/H6 StageSpec",
    )
    if (
        root["schema_version"] != 1
        or root["stage_id"] != STAGE_ID
        or root["scope"]
        != "answer_blind_nonintegrated_D5_parity_and_full_color_affine_assembly_contract"
    ):
        raise Phase3H5H6StructuralError("StageSpec identity or scope changed")

    pins = _mapping(root["source_pins"], "source pins")
    expected_pin_paths = {
        "module": "src/autobcj_minireplay/phase3_h5_h6_structural.py",
        "script": "scripts/build_phase3_h5_h6_structural.py",
        "artifact_dag": "src/autobcj_minireplay/artifact_dag.py",
        "full_basis_evaluator": "src/autobcj_minireplay/full_basis_evaluator.py",
        "frozen_solver": "src/autobcj_minireplay/layered_full_numerator_solver.py",
        "color_projection": "src/autobcj_minireplay/color_projection.py",
        "graph_color_registry": "src/autobcj_minireplay/graph_color_registry.py",
    }
    expected_pin_keys = {
        item
        for stem in expected_pin_paths
        for item in (f"{stem}_path", f"{stem}_sha256")
    }
    _exact_keys(pins, expected_pin_keys, "source pins")
    for stem, path in expected_pin_paths.items():
        if pins[f"{stem}_path"] != path:
            raise Phase3H5H6StructuralError(f"source pin path changed for {stem}")
        digest = _require_hash(pins[f"{stem}_sha256"], f"{stem} source hash")
        if _source_sha256(path) != digest:
            raise Phase3H5H6StructuralError(f"source pin is stale for {stem}")

    upstream = _mapping(root["upstream"], "upstream")
    expected_upstream_keys = {
        "frozen_solver_stage_spec_path",
        "frozen_solver_stage_spec_raw_sha256",
        "frozen_solver_stage_spec_sha256",
        "full_basis_bundle_path",
        "full_basis_bundle_sha256",
        "full_basis_certificate_path",
        "full_basis_certificate_sha256",
        "full_basis_spec_sha256",
        "basis_interface_path",
        "basis_interface_sha256",
        "basis_columns_sha256",
        "evaluator_audit_path",
        "evaluator_audit_sha256",
        "evaluator_profiles_sha256",
        "orbit_coordinates_sha256",
        "Q_lift_root",
        "Q_lift_manifest_path",
        "Q_lift_manifest_sha256",
        "Q_lift_clean_replay_path",
        "Q_lift_clean_replay_sha256",
        "Q_lift_spec_sha256",
        "regular_map_certificate_path",
        "regular_map_certificate_sha256",
        "regular_map_clean_replay_path",
        "regular_map_clean_replay_sha256",
        "regular_map_spec_sha256",
        "graph_inventory_path",
        "graph_inventory_sha256",
        "orbit_inventory_path",
        "orbit_inventory_sha256",
        "support_inventory_path",
        "support_inventory_sha256",
        "color_projection_certificate_path",
        "color_projection_certificate_sha256",
        "color_projection_spec_sha256",
        "graph_registry_sha256",
    }
    _exact_keys(upstream, expected_upstream_keys, "upstream")
    for key, value in upstream.items():
        if key.endswith("sha256"):
            _require_hash(value, f"upstream.{key}")
    for key in (
        "frozen_solver_stage_spec_path",
        "full_basis_bundle_path",
        "full_basis_certificate_path",
        "basis_interface_path",
        "evaluator_audit_path",
        "Q_lift_root",
        "Q_lift_manifest_path",
        "Q_lift_clean_replay_path",
        "regular_map_certificate_path",
        "regular_map_clean_replay_path",
        "graph_inventory_path",
        "orbit_inventory_path",
        "support_inventory_path",
        "color_projection_certificate_path",
    ):
        if not isinstance(upstream[key], str) or not upstream[key]:
            raise Phase3H5H6StructuralError(f"upstream.{key} must be a path")

    H5 = _mapping(root["H5_contract"], "H5 contract")
    _exact_keys(
        H5,
        {
            "standard_column_count",
            "active_required_character_orbit_count",
            "active_standard_member_count",
            "forced_zero_orbit_count",
            "forced_zero_standard_member_count",
            "required_character",
            "group_relations",
            "routes",
            "live_profile_ids",
            "parity_isometry",
            "affine_coordinate_count",
            "affine_vector_count",
            "affine_intercept_count",
            "affine_slope_count",
            "canonical_kernel_direction_count",
            "dense_expansion_matrix_serialized",
        },
        "H5 contract",
    )
    if (
        H5["standard_column_count"] != 10_724
        or H5["active_required_character_orbit_count"] != 1_127
        or H5["active_standard_member_count"] != 10_463
        or H5["forced_zero_orbit_count"] != 53
        or H5["forced_zero_standard_member_count"] != 261
        or H5["required_character"] != {"cyclic": 1, "rooted_reflection": -1}
        or H5["group_relations"]
        != ["C5_equals_identity", "R2_equals_identity", "R_C_R_equals_C_inverse"]
        or H5["live_profile_ids"]
        != [
            "GF1000033_Dmom4_Dpol6_Dl6_Ds8",
            "GF1000121_Dmom4_Dpol8_Dl8_Ds10",
        ]
        or H5["affine_coordinate_count"] != 1_127
        or H5["affine_vector_count"] != 209
        or H5["affine_intercept_count"] != 1
        or H5["affine_slope_count"] != 1
        or H5["canonical_kernel_direction_count"] != 207
        or H5["dense_expansion_matrix_serialized"] is not False
    ):
        raise Phase3H5H6StructuralError("H5 frozen counts or character changed")
    expected_routes = {
        "canonical": {
            "master_word": [0, 1, 2, 3, 4],
            "loop_orientation": 1,
            "loop_shift_coefficients": [0, 0, 0, 0, 0],
        },
        "C": {
            "master_word": [1, 2, 3, 4, 0],
            "loop_orientation": 1,
            "loop_shift_coefficients": [1, 0, 0, 0, 0],
        },
        "C2": {
            "master_word": [2, 3, 4, 0, 1],
            "loop_orientation": 1,
            "loop_shift_coefficients": [1, 1, 0, 0, 0],
        },
        "R": {
            "master_word": [0, 4, 3, 2, 1],
            "loop_orientation": -1,
            "loop_shift_coefficients": [-1, 0, 0, 0, 0],
        },
    }
    if H5["routes"] != expected_routes:
        raise Phase3H5H6StructuralError("H5 routing contract changed")
    if H5["parity_isometry"] != {
        "formula": "P(x0,x1,x2,x3,x4,...)=x3,-x1,-x2,x0,x4,...",
        "involution": True,
        "determinant": -1,
        "preserves_split_signature_metric": True,
        "acts_on": ["momenta", "polarizations", "loop_momentum"],
    }:
        raise Phase3H5H6StructuralError("H5 parity-isometry contract changed")

    H6 = _mapping(root["H6_contract"], "H6 contract")
    _exact_keys(
        H6,
        {
            "graph_count",
            "graph_to_ring_shape",
            "graph_to_ring_rank",
            "graph_to_ring_zero_rows",
            "jacobi_triplet_count",
            "ring_to_reduced_trace_shape",
            "single_trace_count",
            "double_trace_count",
            "single_trace_block",
            "reduced_trace_rank",
            "arbitrary_ring_double_trace_relation_count",
            "arbitrary_ring_relation_exact_check_count",
            "precomputed_relation_crosscheck_sha256",
            "explicit_SU2_sample_count",
            "explicit_SU2_ring_rank",
            "explicit_SU3_sample_count",
            "explicit_SU3_ring_rank",
            "full_color_dense_matrix_serialized",
        },
        "H6 contract",
    )
    expected_H6 = {
        "graph_count": 297,
        "graph_to_ring_shape": [297, 12],
        "graph_to_ring_rank": 12,
        "graph_to_ring_zero_rows": 105,
        "jacobi_triplet_count": 265,
        "ring_to_reduced_trace_shape": [12, 22],
        "single_trace_count": 12,
        "double_trace_count": 10,
        "single_trace_block": "ordered_identity_12",
        "reduced_trace_rank": 12,
        "arbitrary_ring_double_trace_relation_count": 10,
        "arbitrary_ring_relation_exact_check_count": 120,
        "precomputed_relation_crosscheck_sha256": (
            "06506c82e213c3e7e9e1d694f5549407d767c606362459baf220141a3dfaf5a5"
        ),
        "explicit_SU2_sample_count": 12,
        "explicit_SU2_ring_rank": 6,
        "explicit_SU3_sample_count": 16,
        "explicit_SU3_ring_rank": 12,
        "full_color_dense_matrix_serialized": False,
    }
    if dict(H6) != expected_H6:
        raise Phase3H5H6StructuralError("H6 frozen color contract changed")

    plan = _mapping(root["artifact_plan"], "artifact plan")
    if dict(plan) != {
        "H5_certificate_type": H5_TYPE,
        "H6_certificate_type": H6_TYPE,
        "bundle_type": BUNDLE_TYPE,
        "clean_replay_type": CLEAN_REPLAY_TYPE,
        "content_addressed_create_once": True,
    }:
        raise Phase3H5H6StructuralError("artifact plan changed")
    if dict(_mapping(root["claim_boundary"], "claim boundary")) != _claim_boundary():
        raise Phase3H5H6StructuralError("claim boundary widened")


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    try:
        parsed = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise Phase3H5H6StructuralError(f"cannot load H5/H6 StageSpec: {exc}") from exc
    if not isinstance(parsed, dict):
        raise Phase3H5H6StructuralError("H5/H6 StageSpec must contain a mapping")
    validate_stage_spec(parsed)
    return json.loads(canonical_json_bytes(parsed).decode("utf-8"))


def stage_spec_hash(spec: Mapping[str, Any]) -> str:
    validate_stage_spec(spec)
    return canonical_json_hash(dict(spec))


def _read_bound_artifact(
    spec: Mapping[str, Any], path_key: str, hash_key: str, artifact_type: str
) -> dict[str, Any]:
    upstream = spec["upstream"]
    try:
        artifact = read_artifact(
            ROOT / upstream[path_key], expected_content_hash=upstream[hash_key]
        )
    except ArtifactValidationError as exc:
        raise Phase3H5H6StructuralError(f"{artifact_type} binding failed: {exc}") from exc
    if artifact["artifact_type"] != artifact_type:
        raise Phase3H5H6StructuralError(f"wrong artifact type for {path_key}")
    return artifact


def _load_inputs(spec: Mapping[str, Any]) -> dict[str, Any]:
    upstream = spec["upstream"]
    raw_solver_spec = (ROOT / upstream["frozen_solver_stage_spec_path"]).read_bytes()
    if sha256(raw_solver_spec).hexdigest() != upstream["frozen_solver_stage_spec_raw_sha256"]:
        raise Phase3H5H6StructuralError("frozen solver StageSpec raw hash changed")
    solver_spec = frozen.load_stage_spec(ROOT / upstream["frozen_solver_stage_spec_path"])
    if canonical_json_hash(solver_spec) != upstream["frozen_solver_stage_spec_sha256"]:
        raise Phase3H5H6StructuralError("frozen solver StageSpec canonical hash changed")

    basis_bundle = _read_bound_artifact(
        spec, "full_basis_bundle_path", "full_basis_bundle_sha256", "artifact_bundle_manifest"
    )
    basis_certificate = _read_bound_artifact(
        spec,
        "full_basis_certificate_path",
        "full_basis_certificate_sha256",
        "FullBasisQuotientCertificate",
    )
    basis_interface = _read_bound_artifact(
        spec, "basis_interface_path", "basis_interface_sha256", "FullBasisInterface"
    )
    evaluator_audit = _read_bound_artifact(
        spec, "evaluator_audit_path", "evaluator_audit_sha256", "FullBasisEvaluatorAudit"
    )
    if any(
        artifact["spec_hash"] != upstream["full_basis_spec_sha256"]
        for artifact in (basis_certificate, basis_interface, evaluator_audit)
    ):
        raise Phase3H5H6StructuralError("FullBasis artifacts use a different StageSpec")
    if (
        evaluator_audit["upstream_hashes"] != [basis_interface["content_hash"]]
        or basis_certificate["upstream_hashes"] != [evaluator_audit["content_hash"]]
    ):
        raise Phase3H5H6StructuralError("FullBasis detached DAG lineage changed")
    interface_payload = basis_interface["payload"]
    if (
        interface_payload["basis_columns_sha256"] != upstream["basis_columns_sha256"]
        or evaluator_audit["payload"]["profiles_sha256"]
        != upstream["evaluator_profiles_sha256"]
    ):
        raise Phase3H5H6StructuralError("FullBasis column/profile commitment changed")
    sanitized_basis = frozen.sanitize_full_basis_quotient_artifact(
        basis_certificate,
        solver_spec,
        basis_interface_artifact=basis_interface,
        evaluator_audit_artifact=evaluator_audit,
        bundle_artifact=basis_bundle,
    )
    if sanitized_basis["orbit_coordinates_sha256"] != upstream["orbit_coordinates_sha256"]:
        raise Phase3H5H6StructuralError("sanitized orbit-coordinate order changed")

    q_manifest = _read_bound_artifact(
        spec,
        "Q_lift_manifest_path",
        "Q_lift_manifest_sha256",
        "LayeredQDsAffineLiftManifest",
    )
    q_clean = _read_bound_artifact(
        spec,
        "Q_lift_clean_replay_path",
        "Q_lift_clean_replay_sha256",
        "LayeredQDsAffineLiftCleanReplay",
    )
    if (
        q_manifest["spec_hash"] != upstream["Q_lift_spec_sha256"]
        or q_clean["spec_hash"] != upstream["Q_lift_spec_sha256"]
        or upstream["Q_lift_manifest_sha256"] not in q_clean["upstream_hashes"]
        or q_clean["payload"]["lift_manifest_sha256"]
        != upstream["Q_lift_manifest_sha256"]
        or q_clean["payload"]["stored_manifest_exactly_equal_to_live_scientific_rebuild"]
        is not True
        or q_clean["payload"]["all_sparse_rational_vectors_default_live_rebuilt"]
        is not True
    ):
        raise Phase3H5H6StructuralError("Q[D_spin] manifest/clean-replay binding changed")

    regular_map = _read_bound_artifact(
        spec,
        "regular_map_certificate_path",
        "regular_map_certificate_sha256",
        "FullBasisRegularIntegrandMap",
    )
    regular_clean = _read_bound_artifact(
        spec,
        "regular_map_clean_replay_path",
        "regular_map_clean_replay_sha256",
        "FullBasisRegularIntegrandMapCleanReplay",
    )
    graph_inventory = _read_bound_artifact(
        spec,
        "graph_inventory_path",
        "graph_inventory_sha256",
        "FullBasisRegularGraphRouteInventory",
    )
    orbit_inventory = _read_bound_artifact(
        spec,
        "orbit_inventory_path",
        "orbit_inventory_sha256",
        "FullBasisOrbitDescriptorInventory",
    )
    support_inventory = _read_bound_artifact(
        spec,
        "support_inventory_path",
        "support_inventory_sha256",
        "FullBasisContactSupportInventory",
    )
    map_artifacts = (regular_map, regular_clean, graph_inventory, orbit_inventory, support_inventory)
    if any(artifact["spec_hash"] != upstream["regular_map_spec_sha256"] for artifact in map_artifacts):
        raise Phase3H5H6StructuralError("regular-integrand-map StageSpec binding changed")
    if regular_map["upstream_hashes"] != sorted(
        [
            graph_inventory["content_hash"],
            orbit_inventory["content_hash"],
            support_inventory["content_hash"],
        ]
    ) or regular_clean["upstream_hashes"] != [regular_map["content_hash"]]:
        raise Phase3H5H6StructuralError("regular-integrand-map DAG lineage changed")
    map_payload = regular_map["payload"]
    graph_payload = graph_inventory["payload"]
    orbit_payload = orbit_inventory["payload"]
    support_payload = support_inventory["payload"]
    if (
        map_payload["graph_inventory_sha256"] != graph_inventory["content_hash"]
        or map_payload["orbit_inventory_sha256"] != orbit_inventory["content_hash"]
        or map_payload["support_inventory_sha256"] != support_inventory["content_hash"]
        or orbit_payload["orbit_coordinate_count"] != 1_127
        or orbit_payload["orbit_coordinates_sha256"]
        != upstream["orbit_coordinates_sha256"]
        or orbit_payload["basis_interface_sha256"] != basis_interface["content_hash"]
        or orbit_payload["full_basis_evaluator_audit_sha256"]
        != evaluator_audit["content_hash"]
        or graph_payload["graph_count"] != 297
        or graph_payload["color_projection_certificate_sha256"]
        != upstream["color_projection_certificate_sha256"]
        or support_payload["dense_source_matrix_serialized"] is not False
        or support_payload["integration_zero_claim"] is not False
        or regular_clean["payload"]["certificate_sha256"] != regular_map["content_hash"]
    ):
        raise Phase3H5H6StructuralError("regular-integrand-map structural binding changed")

    color = _read_bound_artifact(
        spec,
        "color_projection_certificate_path",
        "color_projection_certificate_sha256",
        "five_point_color_projection_certificate",
    )
    if (
        color["spec_hash"] != upstream["color_projection_spec_sha256"]
        or color["payload"]["upstream"]["graph_registry_hash"]
        != upstream["graph_registry_sha256"]
    ):
        raise Phase3H5H6StructuralError("ColorProjection binding changed")

    return {
        "solver_spec": solver_spec,
        "basis_bundle": basis_bundle,
        "basis_certificate": basis_certificate,
        "basis_interface": basis_interface,
        "evaluator_audit": evaluator_audit,
        "sanitized_basis": sanitized_basis,
        "q_manifest": q_manifest,
        "q_clean": q_clean,
        "regular_map": regular_map,
        "regular_clean": regular_clean,
        "graph_inventory": graph_inventory,
        "orbit_inventory": orbit_inventory,
        "support_inventory": support_inventory,
        "color": color,
    }


def parity_orientation_reversal(vector: Sequence[int], prime: int) -> tuple[int, ...]:
    """Apply the explicit determinant-minus-one split-signature isometry."""

    if len(vector) < 4 or (len(vector) - 4) % 2:
        raise Phase3H5H6StructuralError("parity vector dimension must be 4+2m")
    return (
        int(vector[3]) % prime,
        -int(vector[1]) % prime,
        -int(vector[2]) % prime,
        int(vector[0]) % prime,
        *(int(value) % prime for value in vector[4:]),
    )


def _signed_permutation_determinant(dimension: int) -> int:
    sources = [3, 1, 2, 0, *range(4, dimension)]
    signs = [1, -1, -1, 1, *([1] * (dimension - 4))]
    inversions = sum(
        sources[left] > sources[right]
        for left in range(dimension)
        for right in range(left + 1, dimension)
    )
    return (-1 if inversions % 2 else 1) * (-1 if signs.count(-1) % 2 else 1)


def _parity_isometry_audit(prime: int, dimension: int) -> dict[str, Any]:
    ops = FFOps(prime, dimension)
    if _signed_permutation_determinant(dimension) != -1:
        raise Phase3H5H6StructuralError("declared parity map is not orientation reversing")
    pair_values = []
    involution_checks = 0
    for left in range(dimension):
        basis_left = ops.basis(left)
        transformed_left = parity_orientation_reversal(basis_left, prime)
        if parity_orientation_reversal(transformed_left, prime) != basis_left:
            raise Phase3H5H6StructuralError("parity map is not an involution")
        involution_checks += 1
        for right in range(dimension):
            basis_right = ops.basis(right)
            residual = (
                ops.dot(
                    transformed_left,
                    parity_orientation_reversal(basis_right, prime),
                )
                - ops.dot(basis_left, basis_right)
            ) % prime
            if residual:
                raise Phase3H5H6StructuralError("parity map does not preserve the metric")
            pair_values.append(residual)
    return {
        "ambient_dimension": dimension,
        "metric_basis_pair_check_count": dimension * dimension,
        "involution_basis_check_count": involution_checks,
        "all_metric_residuals_zero": True,
        "determinant_over_integers": -1,
        "orientation_reversing": True,
        "metric_residuals_sha256": canonical_json_hash(pair_values),
    }


def _group_and_orbit_audit(
    basis_interface: Mapping[str, Any], sanitized_basis: Mapping[str, Any]
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    payload = basis_interface["payload"]
    columns = list(payload["basis_columns"])
    if len(columns) != 10_724:
        raise Phase3H5H6StructuralError("FullBasis column count changed")
    by_id = {column["column_id"]: column for column in columns}
    if len(by_id) != len(columns):
        raise Phase3H5H6StructuralError("duplicate FullBasis column ID")
    action_ledger = []
    C2_ledger = []
    for index, column in enumerate(columns):
        if column["basis_index"] != index:
            raise Phase3H5H6StructuralError("FullBasis order changed")
        C = column["cyclic"]
        R = column["rooted_reflection"]
        if (
            C["required_master_character"] != 1
            or R["required_master_character"] != -1
            or C["coefficient_transport_sign"]
            != C["representation_action_sign"] * C["required_master_character"]
            or R["coefficient_transport_sign"]
            != R["representation_action_sign"] * R["required_master_character"]
        ):
            raise Phase3H5H6StructuralError("signed action character transport changed")
        current = column["column_id"]
        C5_sign = 1
        for _ in range(5):
            action = by_id[current]["cyclic"]
            C5_sign *= action["representation_action_sign"]
            current = action["target_column_id"]
        if current != column["column_id"] or C5_sign != 1:
            raise Phase3H5H6StructuralError("C^5 identity failed")
        first_R = R
        second_R = by_id[first_R["target_column_id"]]["rooted_reflection"]
        if (
            second_R["target_column_id"] != column["column_id"]
            or first_R["representation_action_sign"]
            * second_R["representation_action_sign"]
            != 1
        ):
            raise Phase3H5H6StructuralError("R^2 identity failed")
        left_id = column["column_id"]
        left_sign = 1
        for name in ("rooted_reflection", "cyclic", "rooted_reflection"):
            action = by_id[left_id][name]
            left_sign *= action["representation_action_sign"]
            left_id = action["target_column_id"]
        right_id = column["column_id"]
        right_sign = 1
        for _ in range(4):
            action = by_id[right_id]["cyclic"]
            right_sign *= action["representation_action_sign"]
            right_id = action["target_column_id"]
        if (left_id, left_sign) != (right_id, right_sign):
            raise Phase3H5H6StructuralError("R C R = C^-1 failed")
        C_once = C
        C_twice = by_id[C_once["target_column_id"]]["cyclic"]
        C2_target = C_twice["target_column_id"]
        C2_sign = (
            C_once["representation_action_sign"]
            * C_twice["representation_action_sign"]
        )
        action_ledger.append(
            [
                column["column_id"],
                C["target_column_id"],
                C["representation_action_sign"],
                R["target_column_id"],
                R["representation_action_sign"],
            ]
        )
        C2_ledger.append([column["column_id"], C2_target, C2_sign])

    projection = payload["symmetry_restricted_projection"]
    active = list(projection["active_required_character_orbit_expansions"])
    forced = list(projection["symmetry_forced_zero_orbits"])
    if len(active) != 1_127 or len(forced) != 53:
        raise Phase3H5H6StructuralError("D5 active/forced orbit count changed")
    active_member_ids: set[str] = set()
    orbit_ledgers: list[dict[str, Any]] = []
    C_checks = C2_checks = R_checks = 0
    for coordinate_index, coordinate in enumerate(active):
        if coordinate["required_character"] != {"cyclic": 1, "rooted_reflection": -1}:
            raise Phase3H5H6StructuralError("active orbit character changed")
        expansion = list(coordinate["expansion"])
        coefficients = {entry["column_id"]: entry["coefficient"] for entry in expansion}
        if len(coefficients) != len(expansion) or any(value not in (-1, 1) for value in coefficients.values()):
            raise Phase3H5H6StructuralError("active orbit expansion is malformed")
        active_member_ids.update(coefficients)
        for column_id, coefficient in coefficients.items():
            column = by_id[column_id]
            C = column["cyclic"]
            R = column["rooted_reflection"]
            C_once_target = C["target_column_id"]
            if coefficients.get(C_once_target) != coefficient * C["coefficient_transport_sign"]:
                raise Phase3H5H6StructuralError("active orbit C transport failed")
            C_checks += 1
            C_next = by_id[C_once_target]["cyclic"]
            C2_target = C_next["target_column_id"]
            C2_transport = (
                C["coefficient_transport_sign"]
                * C_next["coefficient_transport_sign"]
            )
            if coefficients.get(C2_target) != coefficient * C2_transport:
                raise Phase3H5H6StructuralError("active orbit C2 transport failed")
            C2_checks += 1
            if coefficients.get(R["target_column_id"]) != (
                coefficient * R["coefficient_transport_sign"]
            ):
                raise Phase3H5H6StructuralError("active orbit R transport failed")
            R_checks += 1
        sanitized = sanitized_basis["orbit_coordinates"][coordinate_index]
        source_members = [
            {"standard_column_id": item["column_id"], "coefficient": item["coefficient"]}
            for item in expansion
        ]
        if (
            sanitized["coordinate_id"] != coordinate["coordinate_id"]
            or sanitized["member_expansion"] != source_members
        ):
            raise Phase3H5H6StructuralError("sanitized orbit coordinate differs from FullBasis")
        orbit_ledgers.append(
            {
                "coordinate_index": coordinate_index,
                "coordinate_id": coordinate["coordinate_id"],
                "member_expansion_sha256": canonical_json_hash(source_members),
                "member_count": len(source_members),
            }
        )
    forced_member_ids = {
        column_id
        for orbit in forced
        for column_id in orbit["member_column_ids"]
    }
    if (
        len(active_member_ids) != 10_463
        or len(forced_member_ids) != 261
        or active_member_ids & forced_member_ids
        or active_member_ids | forced_member_ids != set(by_id)
    ):
        raise Phase3H5H6StructuralError("active plus forced D5 ledger is not a partition")
    audit = {
        "standard_column_count": len(columns),
        "C5_column_identity_check_count": len(columns),
        "R2_column_identity_check_count": len(columns),
        "R_C_R_equals_C_inverse_column_check_count": len(columns),
        "C2_composed_action_check_count": len(columns),
        "all_signed_group_relations_exact": True,
        "signed_action_ledger_sha256": canonical_json_hash(action_ledger),
        "C2_action_ledger_sha256": canonical_json_hash(C2_ledger),
        "active_required_character_orbit_count": len(active),
        "active_standard_member_count": len(active_member_ids),
        "forced_zero_orbit_count": len(forced),
        "forced_zero_standard_member_count": len(forced_member_ids),
        "C_character_transport_check_count": C_checks,
        "C2_character_transport_check_count": C2_checks,
        "R_character_transport_check_count": R_checks,
        "all_active_orbit_character_transports_exact": True,
        "active_plus_forced_partition_all_standard_columns": True,
        "orbit_factor_ledger_sha256": canonical_json_hash(orbit_ledgers),
        "sanitized_orbit_coordinates_sha256": sanitized_basis["orbit_coordinates_sha256"],
    }
    return audit, orbit_ledgers


def _route_arguments(profile: Mapping[str, Any], route: Mapping[str, Any]) -> dict[str, Any]:
    vectors = profile["vector_arguments"]
    return {
        "prime": profile["prime"],
        "D_mom_ext": profile["D_mom_ext"],
        "D_pol_ext": profile["D_pol_ext"],
        "D_loop": profile["D_loop"],
        "D_spin": profile["D_spin"],
        "momenta": tuple(tuple(vector) for vector in vectors["momenta"]),
        "polarizations": tuple(tuple(vector) for vector in vectors["polarizations"]),
        "loop_momentum": tuple(vectors["loop_momentum"]),
        "master_word": tuple(route["master_word"]),
        "loop_orientation": route["loop_orientation"],
        "loop_shift_coefficients": tuple(route["loop_shift_coefficients"]),
    }


def _parity_route_arguments(arguments: Mapping[str, Any]) -> dict[str, Any]:
    prime = arguments["prime"]
    return dict(arguments) | {
        "momenta": tuple(
            parity_orientation_reversal(vector, prime) for vector in arguments["momenta"]
        ),
        "polarizations": tuple(
            parity_orientation_reversal(vector, prime)
            for vector in arguments["polarizations"]
        ),
        "loop_momentum": parity_orientation_reversal(arguments["loop_momentum"], prime),
    }


def _orbit_values(
    active: Sequence[Mapping[str, Any]], values: Sequence[int], prime: int
) -> list[int]:
    return [
        sum(
            entry["coefficient"] * values[entry["basis_index"]]
            for entry in coordinate["expansion"]
        )
        % prime
        for coordinate in active
    ]


def _live_profile_audit(
    spec: Mapping[str, Any], basis_interface: Mapping[str, Any], evaluator_audit: Mapping[str, Any]
) -> list[dict[str, Any]]:
    columns = list(basis_interface["payload"]["basis_columns"])
    by_id = {column["column_id"]: column for column in columns}
    index_by_id = {column["column_id"]: column["basis_index"] for column in columns}
    active = basis_interface["payload"]["symmetry_restricted_projection"][
        "active_required_character_orbit_expansions"
    ]
    stored_profiles = evaluator_audit["payload"]["profiles"]
    profiles_by_id = {profile["profile_id"]: profile for profile in stored_profiles}
    required_ids = spec["H5_contract"]["live_profile_ids"]
    if list(profiles_by_id) != required_ids:
        raise Phase3H5H6StructuralError("fresh evaluator profile order changed")
    routes = spec["H5_contract"]["routes"]
    records = []
    for profile_id in required_ids:
        profile = profiles_by_id[profile_id]
        prime = profile["prime"]
        live: dict[str, tuple[int, ...]] = {}
        parity: dict[str, tuple[int, ...]] = {}
        for route_name in ("canonical", "C", "C2", "R"):
            arguments = _route_arguments(profile, routes[route_name])
            live[route_name] = evaluate_basis_columns(columns, **arguments)
            parity[route_name] = evaluate_basis_columns(
                columns, **_parity_route_arguments(arguments)
            )
            if parity[route_name] != live[route_name]:
                raise Phase3H5H6StructuralError(
                    f"all-column parity invariance failed for {profile_id}/{route_name}"
                )
        stored_hashes = {
            "canonical": profile["canonical_routing"]["basis_values_sha256"],
            "C": profile["cyclic_route_holdout"]["values_sha256"],
            "C2": profile["alternate_two_step_route_holdout"]["values_sha256"],
            "R": profile["rooted_reflection_route_holdout"]["values_sha256"],
        }
        live_hashes = {name: canonical_json_hash(list(values)) for name, values in live.items()}
        if live_hashes != stored_hashes:
            raise Phase3H5H6StructuralError("live evaluator profile differs from frozen audit")

        route_column_checks = 0
        for column in columns:
            index = column["basis_index"]
            C = column["cyclic"]
            C_once_target = C["target_column_id"]
            expected_C = (
                C["representation_action_sign"]
                * live["canonical"][index_by_id[C_once_target]]
            ) % prime
            if live["C"][index] != expected_C:
                raise Phase3H5H6StructuralError("live all-column C covariance failed")
            route_column_checks += 1
            C_next = by_id[C_once_target]["cyclic"]
            expected_C2 = (
                C["representation_action_sign"]
                * C_next["representation_action_sign"]
                * live["canonical"][index_by_id[C_next["target_column_id"]]]
            ) % prime
            if live["C2"][index] != expected_C2:
                raise Phase3H5H6StructuralError("live all-column C2 covariance failed")
            route_column_checks += 1
            R = column["rooted_reflection"]
            expected_R = (
                R["representation_action_sign"]
                * live["canonical"][index_by_id[R["target_column_id"]]]
            ) % prime
            if live["R"][index] != expected_R:
                raise Phase3H5H6StructuralError("live all-column rooted reflection failed")
            route_column_checks += 1
        canonical_orbits = _orbit_values(active, live["canonical"], prime)
        orbit_character_checks = 0
        for route_name, character in (("C", 1), ("C2", 1), ("R", -1)):
            routed = _orbit_values(active, live[route_name], prime)
            expected = [(character * value) % prime for value in canonical_orbits]
            if routed != expected:
                raise Phase3H5H6StructuralError(
                    f"live orbit character failed for {profile_id}/{route_name}"
                )
            orbit_character_checks += len(active)
        parity_audit = _parity_isometry_audit(prime, profile["ambient_dimension"])
        records.append(
            {
                "profile_id": profile_id,
                "prime": prime,
                "seed": profile["seed"],
                "ambient_dimension": profile["ambient_dimension"],
                "D_mom_ext": profile["D_mom_ext"],
                "D_pol_ext": profile["D_pol_ext"],
                "D_loop": profile["D_loop"],
                "D_spin": profile["D_spin"],
                "reused_frozen_vector_arguments_sha256": canonical_json_hash(
                    profile["vector_arguments"]
                ),
                "live_route_value_sha256s": live_hashes,
                "all_column_route_covariance_check_count": route_column_checks,
                "all_column_parity_invariance_check_count": 4 * len(columns),
                "all_orbit_character_check_count": orbit_character_checks,
                "all_route_parity_and_character_residuals_zero": True,
                "parity_isometry": parity_audit,
            }
        )
    return records


_Q_VECTOR_PAYLOAD_KEYS = {
    "schema_version",
    "vector_kind",
    "vector_index",
    "free_coordinate_index",
    "coordinate_count",
    "reconstruction_prime_order",
    "CRT_numerator_bound_A",
    "CRT_denominator_bound_B",
    "CRT_modulus_M",
    "sparse_entries",
    "sparse_entries_sha256",
    "nonzero_entry_count",
    "dense_rational_vector_sha256",
    "source_modular_vector_sha256_by_prime",
    "exact_remap_sha256_by_prime",
    "all_coordinates_uniquely_reconstructed_within_bound",
    "exact_remap_to_all_reconstruction_primes_verified",
}


def _strict_q_vector(
    artifact: Mapping[str, Any],
    *,
    expected_hash: str,
    expected_kind: str,
    expected_index: int,
    expected_free_coordinate: int | None,
    expected_spec_hash: str,
) -> dict[str, Any]:
    if (
        verify_artifact(artifact) != expected_hash
        or artifact["artifact_type"] != Q_VECTOR_TYPE
        or artifact["spec_hash"] != expected_spec_hash
    ):
        raise Phase3H5H6StructuralError("Q[D_spin] rational vector envelope changed")
    payload = _mapping(artifact["payload"], "Q[D_spin] rational vector")
    _exact_keys(payload, _Q_VECTOR_PAYLOAD_KEYS, "Q[D_spin] rational vector")
    if (
        payload["schema_version"] != 1
        or payload["vector_kind"] != expected_kind
        or payload["vector_index"] != expected_index
        or payload["free_coordinate_index"] != expected_free_coordinate
        or payload["coordinate_count"] != 1_127
        or payload["reconstruction_prime_order"] != [1_000_033, 1_000_121, 1_100_009]
        or payload["CRT_numerator_bound_A"] != 100_000_000
        or payload["CRT_denominator_bound_B"] != 100_000_000
        or payload["CRT_modulus_M"] != 1_100_178_405_778_335_937
        or payload["all_coordinates_uniquely_reconstructed_within_bound"] is not True
        or payload["exact_remap_to_all_reconstruction_primes_verified"] is not True
    ):
        raise Phase3H5H6StructuralError("Q[D_spin] rational vector semantics changed")
    entries = list(_sequence(payload["sparse_entries"], "rational sparse entries"))
    if (
        payload["sparse_entries_sha256"] != canonical_json_hash(entries)
        or payload["nonzero_entry_count"] != len(entries)
    ):
        raise Phase3H5H6StructuralError("Q[D_spin] sparse-entry commitment changed")
    primes = payload["reconstruction_prime_order"]
    dense = [[0, 1] for _ in range(1_127)]
    remaps = [[0] * 1_127 for _ in primes]
    previous = -1
    for entry in entries:
        if set(entry) != {
            "coordinate_index",
            "numerator",
            "denominator",
            "residues_in_reconstruction_prime_order",
            "CRT_residue",
        }:
            raise Phase3H5H6StructuralError("Q[D_spin] sparse-entry schema changed")
        index = entry["coordinate_index"]
        numerator = entry["numerator"]
        denominator = entry["denominator"]
        residues = entry["residues_in_reconstruction_prime_order"]
        if (
            type(index) is not int
            or not previous < index < 1_127
            or type(numerator) is not int
            or numerator == 0
            or abs(numerator) > 100_000_000
            or type(denominator) is not int
            or not 0 < denominator <= 100_000_000
            or gcd(abs(numerator), denominator) != 1
            or not isinstance(residues, list)
            or len(residues) != 3
        ):
            raise Phase3H5H6StructuralError("Q[D_spin] sparse rational entry changed")
        computed_residues = [
            numerator % prime * pow(denominator, prime - 2, prime) % prime
            for prime in primes
        ]
        CRT_residue, modulus = chinese_remainder(computed_residues, primes)
        if (
            residues != computed_residues
            or entry["CRT_residue"] != CRT_residue
            or modulus != payload["CRT_modulus_M"]
        ):
            raise Phase3H5H6StructuralError("Q[D_spin] rational residue/CRT binding changed")
        dense[index] = [numerator, denominator]
        for remap, residue in zip(remaps, residues):
            remap[index] = residue
        previous = index
    dense_hash = canonical_json_hash(dense)
    remap_hashes = {
        str(prime): canonical_json_hash(remap) for prime, remap in zip(primes, remaps)
    }
    if (
        payload["dense_rational_vector_sha256"] != dense_hash
        or payload["exact_remap_sha256_by_prime"] != remap_hashes
        or payload["source_modular_vector_sha256_by_prime"] != remap_hashes
    ):
        raise Phase3H5H6StructuralError("Q[D_spin] dense/remap commitment changed")
    return {
        "vector_sha256": expected_hash,
        "vector_kind": expected_kind,
        "vector_index": expected_index,
        "free_coordinate_index": expected_free_coordinate,
        "coordinate_count": 1_127,
        "nonzero_entry_count": len(entries),
        "dense_rational_vector_sha256": dense_hash,
    }


def _q_affine_interface_audit(
    spec: Mapping[str, Any], inputs: Mapping[str, Any], orbit_ledgers: Sequence[Mapping[str, Any]]
) -> dict[str, Any]:
    manifest = inputs["q_manifest"]
    payload = manifest["payload"]
    basis = payload["basis_binding"]
    gauge = payload["canonical_affine_gauge"]
    rational = payload["rational_reconstruction"]
    if (
        basis
        != {
            "orbit_coordinate_count": 1_127,
            "orbit_coordinates_sha256": spec["upstream"]["orbit_coordinates_sha256"],
        }
        or gauge["rank"] != 920
        or gauge["nullity"] != 207
        or len(gauge["pivots"]) != 920
        or len(gauge["free_coordinates"]) != 207
        or gauge["pivots_sha256"] != canonical_json_hash(gauge["pivots"])
        or gauge["free_coordinates_sha256"]
        != canonical_json_hash(gauge["free_coordinates"])
        or set(gauge["pivots"]) | set(gauge["free_coordinates"]) != set(range(1_127))
        or set(gauge["pivots"]) & set(gauge["free_coordinates"])
        or rational["rational_vector_count"] != 209
        or rational["rational_coordinate_reconstruction_count"] != 235_543
        or len(rational["canonical_kernel_vector_sha256s"]) != 207
    ):
        raise Phase3H5H6StructuralError("Q[D_spin] coordinate/gauge structure changed")
    hashes = [
        rational["affine_intercept_vector_sha256"],
        rational["affine_slope_vector_sha256"],
        *rational["canonical_kernel_vector_sha256s"],
    ]
    if len(set(hashes)) != 209 or any(value not in manifest["upstream_hashes"] for value in hashes):
        raise Phase3H5H6StructuralError("Q[D_spin] rational vector manifest coverage changed")
    root = ROOT / spec["upstream"]["Q_lift_root"] / Q_VECTOR_TYPE
    vector_ledger = []
    for index, content_hash in enumerate(hashes):
        if index == 0:
            kind, vector_index, free = "AFFINE_INTERCEPT", 0, None
        elif index == 1:
            kind, vector_index, free = "AFFINE_SLOPE", 0, None
        else:
            vector_index = index - 2
            kind = "CANONICAL_KERNEL_DIRECTION"
            free = gauge["free_coordinates"][vector_index]
        try:
            artifact = read_artifact(
                root / f"{content_hash}.json", expected_content_hash=content_hash
            )
        except ArtifactValidationError as exc:
            raise Phase3H5H6StructuralError(f"Q vector {index} failed: {exc}") from exc
        vector_ledger.append(
            _strict_q_vector(
                artifact,
                expected_hash=content_hash,
                expected_kind=kind,
                expected_index=vector_index,
                expected_free_coordinate=free,
                expected_spec_hash=spec["upstream"]["Q_lift_spec_sha256"],
            )
        )
    if sum(record["nonzero_entry_count"] for record in vector_ledger) != 15_686:
        raise Phase3H5H6StructuralError("Q[D_spin] sparse support total changed")
    factorized_binding = {
        "coordinate_order_sha256": basis["orbit_coordinates_sha256"],
        "coordinate_factor_ledger_sha256": canonical_json_hash(list(orbit_ledgers)),
        "rational_vector_ledger_sha256": canonical_json_hash(vector_ledger),
        "coordinate_count": 1_127,
        "standard_column_count": 10_724,
        "matrix_shape_if_materialized": [10_724, 1_127],
        "matrix_materialized": False,
        "proof": (
            "Every rational vector is indexed by the exact sanitized orbit-coordinate "
            "commitment; every such coordinate has a hash-bound signed FullBasis expansion "
            "satisfying cyclic character +1 and rooted-reflection character -1. Linearity "
            "therefore places intercept, slope, and every kernel direction in the same "
            "D5-restricted standard-column interface."
        ),
    }
    return {
        "Q_lift_manifest_sha256": manifest["content_hash"],
        "Q_lift_clean_replay_sha256": inputs["q_clean"]["content_hash"],
        "orbit_coordinate_count": 1_127,
        "orbit_coordinates_sha256": basis["orbit_coordinates_sha256"],
        "rank": 920,
        "kernel_dimension": 207,
        "affine_intercept_count": 1,
        "affine_slope_count": 1,
        "canonical_kernel_direction_count": 207,
        "rational_vector_count": 209,
        "rational_vector_ledger": vector_ledger,
        "rational_vector_ledger_sha256": canonical_json_hash(vector_ledger),
        "factorized_D5_coordinate_binding": factorized_binding,
        "all_209_vectors_share_exact_D5_restricted_coordinate_interface": True,
    }


def _compute_H5_payload(spec: Mapping[str, Any], inputs: Mapping[str, Any]) -> dict[str, Any]:
    group_audit, orbit_ledgers = _group_and_orbit_audit(
        inputs["basis_interface"], inputs["sanitized_basis"]
    )
    profiles = _live_profile_audit(spec, inputs["basis_interface"], inputs["evaluator_audit"])
    affine = _q_affine_interface_audit(spec, inputs, orbit_ledgers)
    return {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "full_basis_binding": {
            "certificate_sha256": inputs["basis_certificate"]["content_hash"],
            "basis_interface_sha256": inputs["basis_interface"]["content_hash"],
            "evaluator_audit_sha256": inputs["evaluator_audit"]["content_hash"],
            "basis_columns_sha256": inputs["basis_interface"]["payload"][
                "basis_columns_sha256"
            ],
            "orbit_coordinates_sha256": inputs["sanitized_basis"][
                "orbit_coordinates_sha256"
            ],
        },
        "regular_integrand_map_binding": {
            "certificate_sha256": inputs["regular_map"]["content_hash"],
            "clean_replay_sha256": inputs["regular_clean"]["content_hash"],
            "graph_inventory_sha256": inputs["graph_inventory"]["content_hash"],
            "orbit_inventory_sha256": inputs["orbit_inventory"]["content_hash"],
            "support_inventory_sha256": inputs["support_inventory"]["content_hash"],
            "selected_source_atom_count": inputs["regular_map"]["payload"][
                "selected_source_atom_count"
            ],
            "integration_zero_claim": False,
        },
        "signed_D5_group_and_orbit_audit": group_audit,
        "fresh_profile_live_route_parity_audits": profiles,
        "fresh_profile_count": len(profiles),
        "total_live_all_column_route_checks": sum(
            record["all_column_route_covariance_check_count"] for record in profiles
        ),
        "total_live_all_column_parity_checks": sum(
            record["all_column_parity_invariance_check_count"] for record in profiles
        ),
        "total_live_orbit_character_checks": sum(
            record["all_orbit_character_check_count"] for record in profiles
        ),
        "Q_Dspin_affine_interface_audit": affine,
        "dense_orbit_expansion_matrix_serialized": False,
        "known_amplitude_targets_or_closed_form_numerator_consumed": False,
        "claim_boundary": _claim_boundary(),
    }


def _rank_exact(matrix: Sequence[Sequence[int]]) -> int:
    rows = [[Fraction(value) for value in row] for row in matrix]
    if not rows:
        return 0
    rank = 0
    for column in range(len(rows[0])):
        pivot = next((row for row in range(rank, len(rows)) if rows[row][column]), None)
        if pivot is None:
            continue
        rows[rank], rows[pivot] = rows[pivot], rows[rank]
        pivot_value = rows[rank][column]
        rows[rank] = [value / pivot_value for value in rows[rank]]
        for row in range(len(rows)):
            if row == rank or not rows[row][column]:
                continue
            factor = rows[row][column]
            rows[row] = [
                value - factor * pivot_entry
                for value, pivot_entry in zip(rows[row], rows[rank])
            ]
        rank += 1
        if rank == len(rows):
            break
    return rank


def derive_double_trace_relations(
    trace_ids: Sequence[str], matrix: Sequence[Sequence[int]]
) -> list[dict[str, Any]]:
    """Derive the ten universal double-trace relations from a 12x22 map."""

    if len(trace_ids) != 22 or len(matrix) != 12 or any(len(row) != 22 for row in matrix):
        raise Phase3H5H6StructuralError("ring-to-trace matrix must have shape 12x22")
    single = [list(row[:12]) for row in matrix]
    identity = [[int(row == column) for column in range(12)] for row in range(12)]
    if single != identity:
        raise Phase3H5H6StructuralError("ordered single-trace block is not identity")
    double = [list(row[12:]) for row in matrix]
    relations = []
    for column, double_id in enumerate(trace_ids[12:]):
        relations.append(
            {
                "double_trace_id": double_id,
                "leading_single_trace_terms": [
                    {
                        "single_trace_id": trace_ids[row],
                        "coefficient": int(double[row][column]),
                    }
                    for row in range(12)
                    if double[row][column]
                ],
            }
        )
    return relations


def relation_residuals(
    trace_ids: Sequence[str],
    matrix: Sequence[Sequence[int]],
    relations: Sequence[Mapping[str, Any]],
) -> list[int]:
    """Return the 12x10 symbolic coefficient residuals for arbitrary ring data."""

    single_index = {trace_id: index for index, trace_id in enumerate(trace_ids[:12])}
    double_index = {trace_id: index for index, trace_id in enumerate(trace_ids[12:])}
    residuals = []
    if len(relations) != 10:
        raise Phase3H5H6StructuralError("exactly ten double-trace relations are required")
    for relation in relations:
        double_id = relation["double_trace_id"]
        if double_id not in double_index:
            raise Phase3H5H6StructuralError("relation has an unknown double-trace ID")
        column = double_index[double_id]
        coefficients: dict[int, int] = {}
        for term in relation["leading_single_trace_terms"]:
            single_id = term["single_trace_id"]
            if single_id not in single_index:
                raise Phase3H5H6StructuralError("relation has an unknown single-trace ID")
            index = single_index[single_id]
            if index in coefficients:
                raise Phase3H5H6StructuralError("relation repeats a single-trace term")
            coefficients[index] = int(term["coefficient"])
        for ring_row in range(12):
            predicted = sum(
                matrix[ring_row][single_column] * coefficient
                for single_column, coefficient in coefficients.items()
            )
            residuals.append(matrix[ring_row][12 + column] - predicted)
    return residuals


def _compute_H6_payload(
    spec: Mapping[str, Any], inputs: Mapping[str, Any], H5_sha256: str
) -> dict[str, Any]:
    color = inputs["color"]
    # The upstream implementation caches deterministic payload construction for
    # ordinary callers.  A clean replay must execute the finite-N index audit,
    # trace derivation, and registry projection anew in this invocation.
    color_projection_module._cached_payload_json.cache_clear()  # noqa: SLF001
    verification = verify_color_projection_certificate(color)
    if (
        verification.certificate_hash != color["content_hash"]
        or verification.ring_matrix_shape != (297, 12)
        or verification.ring_rank != 12
        or verification.reduced_trace_matrix_shape != (12, 22)
        or verification.jacobi_triplets_verified != 265
    ):
        raise Phase3H5H6StructuralError("strict ColorProjection regeneration changed")
    registry = build_graph_color_registry()
    verify_graph_color_registry(registry)
    if registry["registry_hash"] != spec["upstream"]["graph_registry_sha256"]:
        raise Phase3H5H6StructuralError("live graph registry hash changed")

    color_payload = color["payload"]
    ring_basis = color_payload["ring_projection"]["basis"]
    ring_ids = [entry["ring_id"] for entry in ring_basis]
    ring_index = {ring_id: index for index, ring_id in enumerate(ring_ids)}
    ring_sparse = color_payload["ring_projection"]["sparse_matrix"]
    graph_ids = [entry["graph_id"] for entry in ring_sparse]
    registry_graph_ids = [graph["graph_id"] for graph in registry["graphs"]]
    inventory_graphs = inputs["graph_inventory"]["payload"]["graphs"]
    inventory_graph_ids = [graph["graph_id"] for graph in inventory_graphs]
    if (
        graph_ids != registry_graph_ids
        or len(set(inventory_graph_ids)) != 297
        or set(graph_ids) != set(inventory_graph_ids)
    ):
        raise Phase3H5H6StructuralError("297-graph identity differs across bound artifacts")
    inventory_by_id = {graph["graph_id"]: graph for graph in inventory_graphs}
    graph_ring = []
    ring_rows_by_graph: dict[str, list[int]] = {}
    for row in ring_sparse:
        dense = [0] * 12
        for term in row["terms"]:
            dense[ring_index[term["ring_id"]]] = int(term["coefficient"])
        graph_ring.append(dense)
        ring_rows_by_graph[row["graph_id"]] = dense
    if (
        len(graph_ring) != 297
        or _rank_exact(graph_ring) != 12
        or sum(not any(row) for row in graph_ring) != 105
    ):
        raise Phase3H5H6StructuralError("297x12 graph-to-ring structure changed")
    jacobi_checks = 0
    for triplet in registry["jacobi_triplets"]:
        total = [0] * 12
        for term in triplet["terms"]:
            row = ring_rows_by_graph[term["graph_id"]]
            total = [
                value + int(term["coefficient"]) * entry
                for value, entry in zip(total, row)
            ]
        if any(total):
            raise Phase3H5H6StructuralError("graph-to-ring Jacobi relation failed")
        jacobi_checks += len(total)
    if len(registry["jacobi_triplets"]) != 265:
        raise Phase3H5H6StructuralError("Jacobi triplet count changed")

    trace = color_payload["trace_projection"]
    trace_ids = [entry["trace_structure_id"] for entry in trace["reduced_basis"]]
    trace_index = {trace_id: index for index, trace_id in enumerate(trace_ids)}
    reduced = []
    for row in trace["reduced_sparse_matrix"]:
        dense = [0] * 22
        for term in row["terms"]:
            dense[trace_index[term["trace_structure_id"]]] = int(term["coefficient"])
        reduced.append(dense)
    relations = derive_double_trace_relations(trace_ids, reduced)
    relation_hash = canonical_json_hash(relations)
    residuals = relation_residuals(trace_ids, reduced, relations)
    if (
        relation_hash != spec["H6_contract"]["precomputed_relation_crosscheck_sha256"]
        or len(residuals) != 120
        or any(residuals)
        or _rank_exact(reduced) != 12
    ):
        raise Phase3H5H6StructuralError("universal double-trace relation audit failed")

    explicit = color_payload["explicit_suN_audit"]
    groups = {group["N_c"]: group for group in explicit["groups"]}
    if (
        set(groups) != {2, 3}
        or groups[2]["sample_count"] != 12
        or groups[2]["ring_evaluation_rank"] != 6
        or groups[3]["sample_count"] != 16
        or groups[3]["ring_evaluation_rank"] != 12
        or groups[2]["completeness"]["completeness_components_checked"] != 16
        or groups[3]["completeness"]["completeness_components_checked"] != 81
        or explicit["total_graph_checks"] != 8_316
        or explicit["total_ring_trace_checks"] != 336
        or explicit["total_vertex_tensor_checks"] != 336
    ):
        raise Phase3H5H6StructuralError("explicit SU(2)/SU(3) audit changed")

    graph_factor_ledger = []
    for graph_id, ring_row in zip(graph_ids, graph_ring):
        graph = inventory_by_id[graph_id]
        graph_factor_ledger.append(
            {
                "graph_id": graph["graph_id"],
                "topology_family": graph["topology_family"],
                "channel_class": graph["channel_class"],
                "graph_route_sha256": graph["graph_route_sha256"],
                "descendant_master_terms_sha256": graph[
                    "descendant_master_terms_sha256"
                ],
                "graph_to_ring_row_sha256": canonical_json_hash(ring_row),
                "color_factor_zero_by_antisymmetry": graph[
                    "color_factor_zero_by_antisymmetry"
                ],
            }
        )
    factorized_contract = {
        "coefficient_domain": "Q[D_spin,lambda_0,...,lambda_206]",
        "affine_coordinate_expression": (
            "x_a(D_spin,lambda)=intercept_a+D_spin*slope_a+"
            "sum_{j=0}^{206} lambda_j*kernel_{j,a}"
        ),
        "factor_chain": [
            "209 sparse rational vectors -> 1127 ordered D5 orbit coordinates",
            "1127 orbit coordinates -> 10724 signed FullBasis standard columns",
            "standard columns -> arbitrary master-word graph descendants with affine loop routes",
            "297 graph factors -> 12 exact ring color channels",
            "12 ring channels -> 12 single plus 10 dependent double trace channels",
        ],
        "full_basis_evaluator_supports_arbitrary_master_word": True,
        "regular_graph_route_inventory_covers_all_297_graphs": True,
        "graph_factor_ledger_sha256": canonical_json_hash(graph_factor_ledger),
        "graph_factor_ledger": graph_factor_ledger,
        "graph_to_ring_sparse_matrix_sha256": canonical_json_hash(ring_sparse),
        "ring_to_trace_sparse_matrix_sha256": canonical_json_hash(
            trace["reduced_sparse_matrix"]
        ),
        "color_zero_tadpole_rows_retained_structurally": True,
        "formal_external_bubbles_retained": True,
        "dense_297_by_1127_or_297_by_10724_matrix_serialized": False,
        "contract_scope": (
            "A replayable factorization of the algebraic full-color affine assembly. "
            "It does not select the 207 kernel parameters and does not reduce or integrate "
            "any graph."
        ),
    }
    return {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "H5_certificate_sha256": H5_sha256,
        "color_projection_binding": {
            "certificate_sha256": color["content_hash"],
            "spec_sha256": color["spec_hash"],
            "graph_registry_sha256": registry["registry_hash"],
            "strict_live_regeneration_passed": True,
            "explicit_index_check_count": verification.explicit_index_checks,
        },
        "regular_graph_route_binding": {
            "regular_map_certificate_sha256": inputs["regular_map"]["content_hash"],
            "graph_inventory_sha256": inputs["graph_inventory"]["content_hash"],
            "graph_inventory_graphs_sha256": inputs["graph_inventory"]["payload"][
                "graphs_sha256"
            ],
        },
        "graph_to_ring_audit": {
            "shape": [297, 12],
            "rank_over_Q": 12,
            "zero_row_count": 105,
            "matrix_sha256": canonical_json_hash(graph_ring),
            "jacobi_triplet_count": 265,
            "jacobi_scalar_check_count": jacobi_checks,
            "all_jacobi_residuals_zero": True,
        },
        "ring_to_reduced_trace_audit": {
            "shape": [12, 22],
            "rank_over_Q": 12,
            "single_trace_ids": trace_ids[:12],
            "double_trace_ids": trace_ids[12:],
            "single_trace_block_is_ordered_identity": True,
            "matrix_sha256": canonical_json_hash(reduced),
            "arbitrary_ring_double_trace_relations": relations,
            "arbitrary_ring_double_trace_relations_sha256": relation_hash,
            "symbolic_exact_check_count": len(residuals),
            "all_symbolic_residuals_zero": True,
            "proof": (
                "For arbitrary ring coefficients r, the ordered identity single block "
                "gives s=r. Each double coefficient is d_j=sum_i r_i D_ij="
                "sum_i s_i D_ij; the stored 12x10 coefficient residual table is zero."
            ),
        },
        "explicit_finite_N_upstream_audit": {
            "SU2_sample_count": groups[2]["sample_count"],
            "SU2_ring_rank": groups[2]["ring_evaluation_rank"],
            "SU2_completeness_component_count": 16,
            "SU3_sample_count": groups[3]["sample_count"],
            "SU3_ring_rank": groups[3]["ring_evaluation_rank"],
            "SU3_completeness_component_count": 81,
            "graph_checks": explicit["total_graph_checks"],
            "ring_trace_checks": explicit["total_ring_trace_checks"],
            "vertex_tensor_checks": explicit["total_vertex_tensor_checks"],
            "finite_N_checks_are_audits_not_generic_N_proof": True,
        },
        "factorized_full_color_affine_assembly_contract": factorized_contract,
        "known_amplitude_targets_or_closed_form_numerator_consumed": False,
        "claim_boundary": _claim_boundary(),
    }


def _atomic_store(root: Path, artifact: Mapping[str, Any]) -> Path:
    content_hash = verify_artifact(artifact)
    target = root / artifact["artifact_type"] / f"{content_hash}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    encoded = (
        json.dumps(artifact, ensure_ascii=False, allow_nan=False, indent=2, sort_keys=True)
        + "\n"
    ).encode("utf-8")
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{target.name}.", suffix=".tmp", dir=target.parent
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(temporary, target)
        except FileExistsError:
            existing = read_artifact(target, expected_content_hash=content_hash)
            if canonical_json_bytes(existing) != canonical_json_bytes(dict(artifact)):
                raise Phase3H5H6StructuralError(f"immutable CAS conflict at {target}")
    finally:
        temporary.unlink(missing_ok=True)
    return target


def _compute_artifacts(
    spec: Mapping[str, Any], inputs: Mapping[str, Any]
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    spec_hash = stage_spec_hash(spec)
    H5 = make_artifact(
        artifact_type=H5_TYPE,
        spec_hash=spec_hash,
        payload=_compute_H5_payload(spec, inputs),
        upstream_hashes=[
            inputs["basis_certificate"]["content_hash"],
            inputs["basis_interface"]["content_hash"],
            inputs["evaluator_audit"]["content_hash"],
            inputs["q_manifest"]["content_hash"],
            inputs["q_clean"]["content_hash"],
            inputs["regular_map"]["content_hash"],
            inputs["regular_clean"]["content_hash"],
            inputs["graph_inventory"]["content_hash"],
            inputs["orbit_inventory"]["content_hash"],
            inputs["support_inventory"]["content_hash"],
        ],
    )
    H6 = make_artifact(
        artifact_type=H6_TYPE,
        spec_hash=spec_hash,
        payload=_compute_H6_payload(spec, inputs, H5["content_hash"]),
        upstream_hashes=[
            H5["content_hash"],
            inputs["color"]["content_hash"],
            inputs["regular_map"]["content_hash"],
            inputs["graph_inventory"]["content_hash"],
        ],
    )
    bundle_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "H5_certificate_sha256": H5["content_hash"],
        "H6_certificate_sha256": H6["content_hash"],
        "dependency_order": [H5["content_hash"], H6["content_hash"]],
        "H5_algebraic_structural_prerequisite_verified": True,
        "H6_algebraic_structural_prerequisite_verified": True,
        "H5_or_H6_final_hard_gate_complete": False,
        "known_amplitude_targets_consumed": False,
        "claim_boundary": _claim_boundary(),
    }
    bundle = make_artifact(
        artifact_type=BUNDLE_TYPE,
        spec_hash=spec_hash,
        payload=bundle_payload,
        upstream_hashes=[H5["content_hash"], H6["content_hash"]],
    )
    return H5, H6, bundle


def build_phase3_h5_h6_structural(
    *,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> dict[str, Any]:
    """Build and immutably publish the H5, H6, and root bundle artifacts."""

    spec = load_stage_spec(spec_path)
    inputs = _load_inputs(spec)
    H5, H6, bundle = _compute_artifacts(spec, inputs)
    root = Path(output_root)
    for artifact in (H5, H6, bundle):
        _atomic_store(root, artifact)
    return {
        "status": STATUS,
        "stage_spec_sha256": stage_spec_hash(spec),
        "H5_certificate_sha256": H5["content_hash"],
        "H6_certificate_sha256": H6["content_hash"],
        "bundle_sha256": bundle["content_hash"],
        "scientific_full_numerator_certificate": False,
    }


def verify_phase3_h5_h6_structural(
    bundle_sha256: str,
    *,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> Phase3H5H6Verification:
    """Strict clean replay: recompute every H5/H6 algebraic payload live."""

    _require_hash(bundle_sha256, "H5/H6 bundle hash")
    spec = load_stage_spec(spec_path)
    spec_hash = stage_spec_hash(spec)
    root = Path(output_root)
    try:
        stored_bundle = read_artifact(
            root / BUNDLE_TYPE / f"{bundle_sha256}.json",
            expected_content_hash=bundle_sha256,
        )
    except ArtifactValidationError as exc:
        raise Phase3H5H6StructuralError(f"cannot read H5/H6 bundle: {exc}") from exc
    if stored_bundle["artifact_type"] != BUNDLE_TYPE or stored_bundle["spec_hash"] != spec_hash:
        raise Phase3H5H6StructuralError("foreign H5/H6 bundle")
    stored_H5_hash = stored_bundle["payload"]["H5_certificate_sha256"]
    stored_H6_hash = stored_bundle["payload"]["H6_certificate_sha256"]
    stored_H5 = read_artifact(
        root / H5_TYPE / f"{stored_H5_hash}.json",
        expected_content_hash=stored_H5_hash,
    )
    stored_H6 = read_artifact(
        root / H6_TYPE / f"{stored_H6_hash}.json",
        expected_content_hash=stored_H6_hash,
    )
    inputs = _load_inputs(spec)
    live_H5, live_H6, live_bundle = _compute_artifacts(spec, inputs)
    for label, stored, live in (
        ("H5", stored_H5, live_H5),
        ("H6", stored_H6, live_H6),
        ("bundle", stored_bundle, live_bundle),
    ):
        if canonical_json_bytes(stored) != canonical_json_bytes(live):
            raise Phase3H5H6StructuralError(
                f"stored {label} differs from strict live regeneration"
            )
    replay_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "bundle_sha256": bundle_sha256,
        "H5_certificate_sha256": live_H5["content_hash"],
        "H6_certificate_sha256": live_H6["content_hash"],
        "all_10724_signed_D5_columns_live_rechecked": True,
        "both_fresh_profiles_all_column_parity_live_rechecked": True,
        "all_209_Q_Dspin_vectors_coordinate_bound_live_rechecked": True,
        "all_297_graph_color_rows_and_265_Jacobi_triplets_live_rechecked": True,
        "all_10_double_trace_relations_120_coefficients_live_rechecked": True,
        "strict_color_projection_with_SU2_SU3_live_regenerated": True,
        "stored_bundle_byte_identical_to_live_scientific_rebuild": True,
        "known_amplitude_targets_consumed": False,
        "claim_boundary": _claim_boundary(),
    }
    replay = make_artifact(
        artifact_type=CLEAN_REPLAY_TYPE,
        spec_hash=spec_hash,
        payload=replay_payload,
        upstream_hashes=[
            bundle_sha256,
            live_H5["content_hash"],
            live_H6["content_hash"],
        ],
    )
    _atomic_store(root, replay)
    H5_payload = live_H5["payload"]
    H6_payload = live_H6["payload"]
    return Phase3H5H6Verification(
        bundle_sha256=bundle_sha256,
        H5_certificate_sha256=live_H5["content_hash"],
        H6_certificate_sha256=live_H6["content_hash"],
        clean_replay_sha256=replay["content_hash"],
        standard_column_count=H5_payload["signed_D5_group_and_orbit_audit"][
            "standard_column_count"
        ],
        orbit_coordinate_count=H5_payload["Q_Dspin_affine_interface_audit"][
            "orbit_coordinate_count"
        ],
        rational_vector_count=H5_payload["Q_Dspin_affine_interface_audit"][
            "rational_vector_count"
        ],
        graph_count=H6_payload["graph_to_ring_audit"]["shape"][0],
        double_trace_relation_count=len(
            H6_payload["ring_to_reduced_trace_audit"][
                "arbitrary_ring_double_trace_relations"
            ]
        ),
        status=STATUS,
    )


__all__ = [
    "BUNDLE_TYPE",
    "CLEAN_REPLAY_TYPE",
    "DEFAULT_OUTPUT_ROOT",
    "DEFAULT_SPEC_PATH",
    "H5_TYPE",
    "H6_TYPE",
    "Phase3H5H6StructuralError",
    "Phase3H5H6Verification",
    "build_phase3_h5_h6_structural",
    "derive_double_trace_relations",
    "load_stage_spec",
    "parity_orientation_reversal",
    "relation_residuals",
    "stage_spec_hash",
    "verify_phase3_h5_h6_structural",
]
