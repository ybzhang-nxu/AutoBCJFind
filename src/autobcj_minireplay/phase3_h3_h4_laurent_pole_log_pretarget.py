"""Target-unread H3/H4 coefficient and formal Laurent pre-target layer.

The registered affine-u/HV stage intentionally exposes only commitments.  This
successor installs a temporary in-process tee around its pinned MI reducer: the
registered reducer still runs unchanged, while the tee independently rebuilds
and hashes the exact FDH/HV ``Q(i)(d)`` components from the same already
materialized arguments.  The original function is restored before returning.

The captured coefficients are expanded at ``d=4-2*epsilon`` and contracted
with frozen one-mass-box and massless-bubble Laurent formulae.  Box finite
parts remain named functions.  The certified bubble epsilon-one term closes
the finite projection when a bubble coefficient has a simple ``1/(d-4)``
pole.  No scalar integral is evaluated numerically and no target module or
target value is read.

The shifted six-dimensional pentagon is deliberately retained as a formal
remainder.  Its actual coefficient has epsilon valuation at least one, so it
would be absent through epsilon zero *if* the integral were holomorphic at the
frozen point.  The current theorem proves that premise only in the generic
Euclidean domain; none of the twelve frozen points carries that domain
certificate.  Consequently this layer records the conditional implication but
does not authorize P5 omission or claim a complete amplitude Laurent series.
"""
from __future__ import annotations

import ast
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import resource
import sys
from time import perf_counter, process_time
from typing import Any, Mapping, Sequence

import sympy as sp
import yaml

from .artifact_dag import canonical_json_bytes, canonical_json_hash, read_artifact
from . import phase3_h3_h4_affine_u_hv_source_mi_stream as affine
from . import phase3_h3_h4_complete_source_mi_stream as fdh
from . import phase3_h3_h4_frozen_profile_adapter_522_reader as reader
from .symbolic_dynamic_kira_reduction import CanonicalRational


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/phase3_h3_h4_laurent_pole_log_pretarget_5pt.yaml"
STAGE_ID = "5pt-phase3-h3-h4-laurent-pole-log-pretarget-v1"
DRAFT_STATUS = "DRAFT_TARGET_UNREAD_LAURENT_PRETARGET_UNREGISTERED"
REGISTERED_STATUS = (
    "PHASE3_H3_H4_LAURENT_POLE_LOG_PRETARGET_NO_STORE_REGISTERED"
)
PROOF_STATUS = "PHASE3_H3_H4_TARGET_UNREAD_COEFFICIENT_LAURENT_PRETARGET_VERIFIED"
COEFFICIENT_BLOCKER_STATUS = "H3_H4_LAURENT_COEFFICIENT_VALUATION_BLOCKER"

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
INVARIANTS = ("s12", "s23", "s34", "s45", "s51")
LOG_LETTERS = tuple(f"L_{name}" for name in INVARIANTS)
SQUARED_LOG_LETTERS = tuple(f"L_{name}^2" for name in INVARIANTS)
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
BOX_FUNCTIONS = tuple(f"F_{master}" for master in BOX_KINEMATICS)

FORBIDDEN_TARGET_MODULES = (
    "autobcj_minireplay.bdk_adjacent_mhv_target",
    "autobcj_minireplay.bdk_nonadjacent_mhv_target",
    "autobcj_minireplay.mhv_universal_pole_target",
    "autobcj_minireplay.phase3_h1_h2_bdk_chart_target",
)


class Phase3H3H4LaurentPretargetError(RuntimeError):
    """Raised when a pinned boundary or exact Laurent identity changes."""


def _sha256_file(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _exact_keys(value: Any, expected: Sequence[str], label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or set(value) != set(expected):
        raise Phase3H3H4LaurentPretargetError(f"{label} keys changed")
    return value


def _is_sha256(value: Any) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(character in "0123456789abcdef" for character in value)
    )


def _scientific_spec_view(spec: Mapping[str, Any]) -> dict[str, Any]:
    view = json.loads(canonical_json_bytes(dict(spec)).decode("utf-8"))
    view["source_pins"] = {
        key: value
        for key, value in view["source_pins"].items()
        if not key.endswith("_sha256")
    }
    view["status"] = "NO_STORE_REGISTRATION_STATE_EXCLUDED"
    view.pop("registration", None)
    view["claim_boundary"]["status"] = "NO_STORE_REGISTRATION_STATE_EXCLUDED"
    view["claim_boundary"].pop("registered_no_store_proof", None)
    view["execution"].pop("default_source_workers", None)
    view["execution"].pop("default_reader_workers", None)
    view["execution"].pop("master_polynomial_cache_entries", None)
    return view


def _audit_forbidden_imports(path: Path) -> None:
    tree = ast.parse(path.read_text())
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
    if imported.intersection(FORBIDDEN_TARGET_MODULES):
        raise Phase3H3H4LaurentPretargetError(
            f"target import present in {path.relative_to(ROOT)}"
        )


def _validate_spec(spec: Mapping[str, Any]) -> None:
    _exact_keys(
        spec,
        (
            "schema_version",
            "stage_id",
            "status",
            "scope",
            "source_pins",
            "registered_affine_predecessor",
            "execution",
            "laurent_contract",
            "p5_contract",
            "residue_readiness_contract",
            "no_store_contract",
            "registration",
            "claim_boundary",
        ),
        "StageSpec",
    )
    if (
        spec.get("schema_version") != 1
        or spec.get("stage_id") != STAGE_ID
        or spec.get("status") not in {DRAFT_STATUS, REGISTERED_STATUS}
        or spec.get("scope")
        != "target_unread_exact_FDH_HV_coefficient_Laurent_and_residue_readiness"
    ):
        raise Phase3H3H4LaurentPretargetError("StageSpec identity changed")
    pins = spec["source_pins"]
    required_paths = {
        "module_path": "src/autobcj_minireplay/phase3_h3_h4_laurent_pole_log_pretarget.py",
        "script_path": "scripts/build_phase3_h3_h4_laurent_pole_log_pretarget.py",
        "test_path": "tests/test_phase3_h3_h4_laurent_pole_log_pretarget.py",
        "documentation_path": "docs/PHASE3_H3_H4_LAURENT_POLE_LOG_PRETARGET.md",
        "affine_spec_path": "specs/phase3_h3_h4_affine_u_hv_source_mi_stream_5pt.yaml",
        "affine_module_path": "src/autobcj_minireplay/phase3_h3_h4_affine_u_hv_source_mi_stream.py",
        "reader_spec_path": "specs/phase3_h3_h4_frozen_profile_adapter_522_reader_5pt.yaml",
        "validation_protocol_path": "specs/phase3_h1_h4_validation_protocol_selection_stage_5pt.yaml",
        "conventions_spec_path": "specs/conventions_5pt.yaml",
        "box_formula_source_path": "src/autobcj_minireplay/mhv_pole_scheme_gate.py",
        "bubble_formula_source_path": "src/autobcj_minireplay/nonadjacent_mhv_bubble_eps1_projection.py",
        "bubble_certificate_path": "artifacts/nonadjacent-mhv-bubble-eps1-projection/certificates/NonadjacentMHVBubbleEpsilonOneProjectionCertificate.json",
        "scalar_certificate_path": "artifacts/scalar-toolchain/certificates/ScalarIntegralToolchainCertificate.json",
        "p5_conditional_theorem_path": "artifacts/shifted-pentagon-nlo/certificates/ShiftedPentagonNLOOmissionConditionalTheoremCertificate.json",
        "p5_holomorphy_path": "artifacts/shifted-pentagon-nlo/certificates/ShiftedPentagonSixDimensionalFinitenessCertificate.json",
    }
    expected_keys = set(required_paths)
    expected_keys.update(
        key.removesuffix("_path") + "_sha256" for key in required_paths
    )
    expected_keys.add("forbidden_target_modules")
    _exact_keys(pins, tuple(sorted(expected_keys)), "source pins")
    if any(pins.get(key) != value for key, value in required_paths.items()):
        raise Phase3H3H4LaurentPretargetError("source path registry changed")
    if pins.get("forbidden_target_modules") != list(FORBIDDEN_TARGET_MODULES):
        raise Phase3H3H4LaurentPretargetError("forbidden target registry changed")
    for path_key, path_text in required_paths.items():
        hash_key = path_key.removesuffix("_path") + "_sha256"
        path = ROOT / path_text
        if not path.is_file() or _sha256_file(path) != pins.get(hash_key):
            raise Phase3H3H4LaurentPretargetError(f"pinned input changed: {path_text}")
    predecessor = spec["registered_affine_predecessor"]
    if predecessor != {
        "stage_id": affine.STAGE_ID,
        "status": affine.REGISTERED_STATUS,
        "scientific_spec_sha256": "1fef3841680979af87a1534da71e794ef29165a95dbd13b1b09118daeadf0631",
        "ordered_profile_affine_source_roots_sha256": "9b79fffe81f3459d52421d00e4fa5833ab097e1b7bb686d004e19bd8a1a20a15",
        "ordered_profile_HV_source_roots_sha256": "c191454e8d49f225803635f7c590606286ac244d2dcb1d73ab668c1b7b5c507a",
        "ordered_profile_affine_MI_roots_sha256": "894a572f62b1365aef3aab2937e20ca214f0663ddb0668de5af71fbc63a69724",
        "ordered_profile_HV_MI_roots_sha256": "b99c0f0001eded5ef4fa44eb67a3f9eba5e016a3556c9c1a3a7eebdf0c01e80f",
        "third_u_holdout_root_sha256": "d8492d80bb301b4ce5177f13accdfc1ced8d4e9c17844efacb91d163aebbe8ca",
        "P5_valuation_audit_root_sha256": "3d7315dbcc8b63c55e6c51646c6cebdd55bf5b8e410e26b08a8e7a1115740088",
        "input_snapshots_sha256": "95718f446a5519ffe8878682e47762e481eba3cb20a55fcbe5d753466e8f23a1",
        "total_root_sha256": "f11f71aa4cb17047252efc711ff1ede2020480d04d653fbd8562377ea98af269",
        "live_registered_replay_required": True,
    }:
        raise Phase3H3H4LaurentPretargetError("registered affine roots changed")
    execution = spec["execution"]
    if (
        execution.get("point_count") != 12
        or execution.get("profile_count") != 24
        or execution.get("scheme_order") != ["FDH", "HV"]
        or execution.get("master_order") != list(MASTER_IDS)
        or not 1 <= execution.get("default_source_workers", 0) <= 24
        or not 1 <= execution.get("default_reader_workers", 0) <= 32
        or not 1 <= execution.get("master_polynomial_cache_entries", 0) <= 256
        or execution.get("registered_reducer_tee_call_count") != 1
    ):
        raise Phase3H3H4LaurentPretargetError("execution contract changed")
    if spec["laurent_contract"] != {
        "D_loop_substitution": "d=4-2*epsilon",
        "orders": [-2, -1, 0],
        "one_mass_box": "2/(s*t)*(epsilon^-2+(L_M-L_s-L_t)*epsilon^-1+F_box)+O(epsilon)",
        "massless_bubble_exact": "exp(-epsilon*L_s)/(epsilon*(1-2*epsilon))",
        "massless_bubble_epsilon1": "4-2*L_s+L_s^2/2",
        "box_coefficient_minimum_valuation": 0,
        "bubble_coefficient_minimum_valuation": -1,
        "box_finite_functions_retained_formally": True,
        "bubble_squared_logs_retained_formally": True,
        "numerical_MI_evaluation": False,
    }:
        raise Phase3H3H4LaurentPretargetError("Laurent contract changed")
    if spec["p5_contract"] != {
        "actual_coefficient_minimum_epsilon_valuation": 1,
        "conditional_implication": "coefficient_O_epsilon_times_holomorphic_P5_is_O_epsilon",
        "current_holomorphy_domain": "generic_Euclidean_only",
        "frozen_complex_or_physical_domain_extension_present": False,
        "P5_formal_remainder_retained": True,
        "P5_omission_authorized": False,
    }:
        raise Phase3H3H4LaurentPretargetError("P5 boundary changed")
    if spec["residue_readiness_contract"] != {
        "factor_alphabet_sha256": "e22da45ee5df357beaa0111d88bac82e5bfdce4c655dc513b3fecc2e7ffc43fb",
        "dimension_factor_ids": ["f01", "f02", "f03", "f04"],
        "kinematic_factor_ids": [f"f{index:02d}" for index in range(5, 20)],
        "pointwise_nonzero_factor_check": True,
        "point_specialized_vectors_can_prove_functional_residues": False,
        "kinematic_residue_or_spurious_cancellation_executed": False,
    }:
        raise Phase3H3H4LaurentPretargetError("residue readiness changed")
    no_store = spec["no_store_contract"]
    if (
        no_store.get("proof_status") != PROOF_STATUS
        or no_store.get("persistent_artifact_count") != 0
        or no_store.get("coefficient_blocker_status") != COEFFICIENT_BLOCKER_STATUS
        or no_store.get("input_snapshot_commitment_kind")
        != "content_only_registration_normalized_active_spec_scientific_v1"
        or any(
            no_store.get(key) is not False
            for key in (
                "external_target_or_target_value_read",
                "numerical_MI_evaluation",
                "amplitude_assembled",
                "kinematic_residue_or_spurious_gate_executed",
                "P5_omission_authorized",
                "formal_CAS_written",
            )
        )
    ):
        raise Phase3H3H4LaurentPretargetError("no-store boundary changed")
    registration = _exact_keys(
        spec["registration"],
        (
            "registration_state",
            "no_store_registration_authorized",
            "scientific_spec_sha256",
            "input_snapshots_sha256",
            "registered_reducer_tee_evidence_sha256",
            "ordered_profile_coefficient_Laurent_roots_sha256",
            "ordered_profile_box_bubble_formal_roots_sha256",
            "ordered_profile_P5_conditional_roots_sha256",
            "ordered_profile_universal_pole_scheme_audit_roots_sha256",
            "residue_readiness_root_sha256",
            "target_independent_evidence_sha256",
            "registered_total_root_sha256",
            "formal_promotion_authorized",
            "formal_artifact_root",
        ),
        "registration",
    )
    registered_root_keys = (
        "scientific_spec_sha256",
        "input_snapshots_sha256",
        "registered_reducer_tee_evidence_sha256",
        "ordered_profile_coefficient_Laurent_roots_sha256",
        "ordered_profile_box_bubble_formal_roots_sha256",
        "ordered_profile_P5_conditional_roots_sha256",
        "ordered_profile_universal_pole_scheme_audit_roots_sha256",
        "residue_readiness_root_sha256",
        "target_independent_evidence_sha256",
        "registered_total_root_sha256",
    )
    draft_registration = {
        "registration_state": "UNREGISTERED",
        "no_store_registration_authorized": False,
        **{key: "UNAUTHORIZED" for key in registered_root_keys},
        "formal_promotion_authorized": False,
        "formal_artifact_root": "FORBIDDEN_UNREGISTERED",
    }
    registered_shape = (
        registration["registration_state"] == "REGISTERED_NO_STORE"
        and registration["no_store_registration_authorized"] is True
        and all(_is_sha256(registration[key]) for key in registered_root_keys)
        and registration["formal_promotion_authorized"] is False
        and registration["formal_artifact_root"] == "FORBIDDEN_REGISTERED_NO_STORE"
    )
    if dict(registration) != draft_registration and not registered_shape:
        raise Phase3H3H4LaurentPretargetError("registration boundary changed")
    if (spec["status"] == REGISTERED_STATUS) != registered_shape:
        raise Phase3H3H4LaurentPretargetError("status/registration state mismatch")
    boundary = spec["claim_boundary"]
    if (
        boundary.get("status") != spec["status"]
        or boundary.get("registered_no_store_proof")
        != (spec["status"] == REGISTERED_STATUS)
        or boundary.get("coefficient_Laurent_expansion_computed") is not True
        or boundary.get("box_bubble_formal_projection_computed") is not True
        or boundary.get("universal_pole_and_scheme_algebra_checked") is not True
        or any(
            boundary.get(key) is not False
            for key in (
                "full_11MI_Laurent_series_unconditionally_complete",
                "P5_omission_authorized",
                "complex_box_functions_numerically_evaluated",
                "kinematic_residue_or_spurious_gate_executed",
                "external_target_read",
                "amplitude_complete",
                "formal_CAS_written",
            )
        )
    ):
        raise Phase3H3H4LaurentPretargetError("claim boundary changed")


def load_spec(spec_path: Path = DEFAULT_SPEC_PATH) -> tuple[dict[str, Any], str, str]:
    raw = spec_path.resolve(strict=True).read_bytes()
    try:
        spec = yaml.safe_load(raw)
    except yaml.YAMLError as exc:
        raise Phase3H3H4LaurentPretargetError("invalid Laurent StageSpec") from exc
    _validate_spec(spec)
    return dict(spec), sha256(raw).hexdigest(), canonical_json_hash(
        _scientific_spec_view(spec)
    )


def _snapshot_paths(spec: Mapping[str, Any], active_spec: Path) -> list[str]:
    paths = {
        value
        for key, value in spec["source_pins"].items()
        if key.endswith("_path") and isinstance(value, str)
    }
    try:
        paths.add(active_spec.resolve(strict=True).relative_to(ROOT).as_posix())
    except ValueError as exc:
        raise Phase3H3H4LaurentPretargetError(
            "active StageSpec must remain inside the workspace"
        ) from exc
    return sorted(paths)


def _snapshots(paths: Sequence[str]) -> list[dict[str, Any]]:
    output = []
    for path_text in paths:
        path = ROOT / path_text
        stat = path.stat()
        output.append(
            {
                "path": path_text,
                "size_bytes": stat.st_size,
                "mtime_ns": stat.st_mtime_ns,
                "file_sha256": _sha256_file(path),
            }
        )
    return output


def _normalized_snapshot_root(
    snapshots: Sequence[Mapping[str, Any]],
    *,
    active_spec: Path,
    scientific_spec_sha256: str,
) -> str:
    active = active_spec.resolve(strict=True).relative_to(ROOT).as_posix()
    normalized = []
    active_count = 0
    for row in snapshots:
        if row["path"] == active:
            active_count += 1
            normalized.append(
                {
                    "path": active,
                    "scientific_spec_sha256": scientific_spec_sha256,
                }
            )
        else:
            normalized.append(
                {"path": row["path"], "file_sha256": row["file_sha256"]}
            )
    if active_count != 1:
        raise Phase3H3H4LaurentPretargetError("active StageSpec snapshot changed")
    return canonical_json_hash(normalized)


def _load_target_independent_evidence(spec: Mapping[str, Any]) -> dict[str, Any]:
    pins = spec["source_pins"]
    bubble = read_artifact(
        ROOT / pins["bubble_certificate_path"],
        expected_content_hash="47b31c50705dfb2adb4b7c7efbdbf8c6dc84e5a239a1df8e87f1d6c9073a5049",
    )
    scalar = read_artifact(
        ROOT / pins["scalar_certificate_path"],
        expected_content_hash="e05b3dc05cfba9f299d0b78dd5e597d30da70ca2d4f9ac2e2065924b9e7ec606",
    )
    theorem = read_artifact(
        ROOT / pins["p5_conditional_theorem_path"],
        expected_content_hash="ed71ad19b09450f33f6c09ef3181b309d8a3f2e87776323637b7603eff12a554",
    )
    holomorphy = read_artifact(
        ROOT / pins["p5_holomorphy_path"],
        expected_content_hash="773dbd35f052b7b075861ef6f35f86c535b3c9034afbc820d4c034d7c88d19a5",
    )
    if (
        bubble["payload"].get("status")
        != "NONADJACENT_MHV_INDIVIDUAL_FDH_HV_EPSILON0_FORMAL_PROJECTION_VERIFIED"
        or bubble["payload"].get("acceptance", {}).get(
            "qcdloop_rGamma_divided_bubble_through_epsilon1_derived"
        )
        is not True
        or bubble["payload"].get("target_and_observable_boundary", {}).get(
            "finite_BDK_target_imported"
        )
        is not False
        or scalar["payload"].get("status")
        != "SCALAR_BUBBLE_TRIANGLE_BOX_EVALUATOR_DEPLOYED"
        or scalar["payload"].get("capabilities", {}).get("direct_pentagon")
        is not False
        or theorem["payload"].get("status") != "CONDITIONAL_THEOREM_VERIFIED"
        or theorem["payload"].get("theorem", {}).get(
            "shifted_integral_holomorphic_at_epsilon_zero"
        )
        is not True
        or holomorphy["payload"].get("status")
        != "P5_6_MINUS_2EPS_HOLOMORPHIC_AT_EPSILON_ZERO_GENERIC_EUCLIDEAN"
        or holomorphy["payload"].get("proof_boundary", {}).get(
            "non_euclidean_continuation_claimed"
        )
        is not False
    ):
        raise Phase3H3H4LaurentPretargetError(
            "target-independent Laurent/P5 evidence changed"
        )
    return {
        "bubble_certificate_content_hash": bubble["content_hash"],
        "scalar_certificate_content_hash": scalar["content_hash"],
        "p5_conditional_theorem_content_hash": theorem["content_hash"],
        "p5_holomorphy_content_hash": holomorphy["content_hash"],
        "P5_non_euclidean_continuation_claimed": False,
        "finite_target_value_consumed": False,
    }


def _capture_exact_mi_vectors(
    completed_profiles: Sequence[Mapping[str, Any]],
    rows: Sequence[Mapping[str, Any]],
    masters: Sequence[str],
    specializations: Mapping[str, Sequence[Mapping[str, Any]]],
    predecessor_mi_summaries: Sequence[Mapping[str, Any]],
    upstream_summaries: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Independently tee exact FDH/HV components from registered reducer inputs."""

    if tuple(masters) != MASTER_IDS or not (
        len(completed_profiles)
        == len(predecessor_mi_summaries)
        == len(upstream_summaries)
        == 24
    ):
        raise Phase3H3H4LaurentPretargetError("tee reducer scope changed")
    d = sp.Symbol("d")
    parsed: dict[tuple[int, str], sp.Expr] = {}
    captured = []
    for profile, predecessor, upstream in zip(
        completed_profiles,
        predecessor_mi_summaries,
        upstream_summaries,
        strict=True,
    ):
        record = profile["profile_record"]
        point_ordinal = record["point_ordinal"]
        intercept_sums: dict[str, list[sp.Expr]] = {master: [] for master in masters}
        slope_sums: dict[str, list[sp.Expr]] = {master: [] for master in masters}
        for source_ordinal in profile["nonzero_source_ordinals"]:
            row = rows[source_ordinal]
            source = profile["affine_source"][tuple(row["indices"])]
            intercept = fdh._sympy_gaussian(source.intercept)
            slope = fdh._sympy_gaussian(source.slope)
            for term in row["shifted_terms"]:
                source_text = term["coefficient"]["canonical_expression"]
                specialized = specializations[source_text][point_ordinal][
                    "canonical_expression"
                ]
                key = (point_ordinal, specialized)
                qd = parsed.get(key)
                if qd is None:
                    qd = CanonicalRational.from_text(specialized).as_expr()
                    parsed[key] = qd
                master = term["target_master"]
                if intercept:
                    intercept_sums[master].append(intercept * qd)
                if slope:
                    slope_sums[master].append(slope * qd)
        affine_hashes = []
        fdh_hashes = []
        hv_hashes = []
        vectors = {"FDH": {}, "HV": {}}
        for master in masters:
            A = (
                sp.Add(*intercept_sums[master])
                if intercept_sums[master]
                else sp.Integer(0)
            )
            B = (
                sp.Add(*slope_sums[master])
                if slope_sums[master]
                else sp.Integer(0)
            )
            A_payload = fdh._qi_d_rational_payload(A)
            B_payload = fdh._qi_d_rational_payload(B)
            # Preserve the exact expression construction used by the pinned
            # reducer.  Canonicalization happens once inside the shared
            # serializer; pre-cancelling here can choose a different Gaussian
            # unit representative before that normalization.
            fdh_expression = A + 2 * B
            hv_expression = A + (d - 2) * B
            fdh_payload = fdh._qi_d_rational_payload(fdh_expression)
            hv_payload = fdh._qi_d_rational_payload(hv_expression)
            affine_hashes.append(
                canonical_json_hash(
                    {
                        "master": master,
                        "coefficient_affine_u": {
                            "intercept_A_of_d": A_payload,
                            "slope_B_of_d": B_payload,
                        },
                    }
                )
            )
            fdh_hashes.append(
                canonical_json_hash({"master": master, "coefficient": fdh_payload})
            )
            hv_hashes.append(
                canonical_json_hash(
                    {"master": master, "HV_coefficient": hv_payload}
                )
            )
            vectors["FDH"][master] = fdh_expression
            vectors["HV"][master] = hv_expression
        actual_roots = {
            "affine": canonical_json_hash(affine_hashes),
            "FDH": canonical_json_hash(fdh_hashes),
            "HV": canonical_json_hash(hv_hashes),
        }
        expected_roots = {
            "affine": upstream["ordered_affine_MI_component_sha256s_sha256"],
            "FDH": predecessor["ordered_master_component_sha256s_sha256"],
            "HV": upstream["HV_summary"][
                "ordered_HV_MI_component_sha256s_sha256"
            ],
        }
        if actual_roots != expected_roots:
            raise Phase3H3H4LaurentPretargetError(
                "tee component root mismatch at profile "
                f"{record['profile_ordinal']}: actual={actual_roots}, "
                f"expected={expected_roots}"
            )
        captured.append(
            {
                "profile_record": dict(record),
                "vectors": vectors,
                "affine_component_root_sha256": actual_roots["affine"],
                "FDH_component_root_sha256": actual_roots["FDH"],
                "HV_component_root_sha256": actual_roots["HV"],
            }
        )
    return captured


def _run_registered_affine_with_component_tee(
    spec: Mapping[str, Any],
    *,
    source_workers: int,
    reader_workers: int,
    cache_entries: int,
) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any]]:
    """Run the pinned affine proof and tee its reducer arguments exactly once."""

    original = affine.reduce_affine_profiles_to_affine_and_hv_mi
    capture: list[list[dict[str, Any]]] = []

    def tee(*args: Any, **kwargs: Any) -> list[dict[str, Any]]:
        upstream = original(*args, **kwargs)
        capture.append(_capture_exact_mi_vectors(*args, upstream))
        return upstream

    affine.reduce_affine_profiles_to_affine_and_hv_mi = tee
    try:
        run = affine.run_phase3_h3_h4_affine_u_hv_source_mi_no_store(
            ROOT / spec["source_pins"]["affine_spec_path"],
            source_workers=source_workers,
            reader_workers=reader_workers,
            cache_entries=cache_entries,
        )
    finally:
        affine.reduce_affine_profiles_to_affine_and_hv_mi = original
    if affine.reduce_affine_profiles_to_affine_and_hv_mi is not original:
        raise Phase3H3H4LaurentPretargetError("registered reducer was not restored")
    predecessor = spec["registered_affine_predecessor"]
    expected = {
        "stage_spec_scientific_sha256": predecessor["scientific_spec_sha256"],
        "ordered_profile_affine_source_roots_sha256": predecessor[
            "ordered_profile_affine_source_roots_sha256"
        ],
        "ordered_profile_HV_source_roots_sha256": predecessor[
            "ordered_profile_HV_source_roots_sha256"
        ],
        "ordered_profile_affine_MI_roots_sha256": predecessor[
            "ordered_profile_affine_MI_roots_sha256"
        ],
        "ordered_profile_HV_MI_roots_sha256": predecessor[
            "ordered_profile_HV_MI_roots_sha256"
        ],
        "third_u_holdout_root_sha256": predecessor["third_u_holdout_root_sha256"],
        "ordered_profile_P5_Dplus2_d4_valuation_audits_sha256": predecessor[
            "P5_valuation_audit_root_sha256"
        ],
        "input_snapshots_sha256": predecessor["input_snapshots_sha256"],
        "no_store_total_root_sha256": predecessor["total_root_sha256"],
    }
    if (
        run.get("ok") is not True
        or run.get("registration_state") != "REGISTERED_NO_STORE"
        or run.get("registered_no_store_proof") is not True
        or any(run.get(key) != value for key, value in expected.items())
        or len(capture) != spec["execution"]["registered_reducer_tee_call_count"]
    ):
        raise Phase3H3H4LaurentPretargetError("registered affine tee replay failed")
    tee_evidence = {
        "registered_reducer_called_unchanged": True,
        "tee_call_count": len(capture),
        "original_reducer_restored": True,
        "captured_profile_count": len(capture[0]),
        "registered_total_root_sha256": run["no_store_total_root_sha256"],
    }
    return run, capture[0], tee_evidence


def _series_order(poly: sp.Poly) -> int:
    return min(int(monomial[0]) for monomial, coefficient in poly.terms() if coefficient)


def exact_epsilon_series(expression: sp.Expr, *, through_power: int) -> dict[str, Any]:
    """Expand one exact ``Q(i)(d)`` coefficient at ``d=4-2*epsilon``."""

    d = sp.Symbol("d")
    epsilon = sp.Symbol("epsilon")
    substituted = sp.cancel(expression.subs(d, 4 - 2 * epsilon), extension=sp.I)
    numerator, denominator = sp.fraction(substituted)
    numerator_poly = sp.Poly(numerator, epsilon, extension=sp.I)
    denominator_poly = sp.Poly(denominator, epsilon, extension=sp.I)
    if numerator_poly.is_zero:
        return {
            "status": "ZERO_RATIONAL_FUNCTION",
            "epsilon_valuation": None,
            "coefficients": {},
            "_exact_coefficients": {},
        }
    if denominator_poly.is_zero:
        raise Phase3H3H4LaurentPretargetError("zero epsilon-series denominator")
    numerator_order = _series_order(numerator_poly)
    denominator_order = _series_order(denominator_poly)
    valuation = numerator_order - denominator_order
    coefficients: dict[int, sp.Expr] = {}
    if valuation <= through_power:
        reduced = sp.cancel(
            (numerator / epsilon**numerator_order)
            / (denominator / epsilon**denominator_order),
            extension=sp.I,
        )
        count = through_power - valuation + 1
        expanded = sp.series(reduced, epsilon, 0, count).removeO().expand()
        for offset in range(count):
            value = sp.expand(expanded).coeff(epsilon, offset)
            coefficients[valuation + offset] = value
    return {
        "status": "NONZERO_RATIONAL_FUNCTION",
        "epsilon_valuation": valuation,
        "coefficients": {
            f"epsilon^{power}": fdh._sympy_gaussian_payload(value)
            for power, value in coefficients.items()
        },
        "_exact_coefficients": coefficients,
    }


def _series_coefficient(series: Mapping[str, Any], power: int) -> sp.Expr:
    return series["_exact_coefficients"].get(power, sp.Integer(0))


def _formal_zero() -> dict[str, Any]:
    return {
        "epsilon^-2": {"rational_constant": sp.Integer(0)},
        "epsilon^-1": {
            "rational_constant": sp.Integer(0),
            "single_logs": {letter: sp.Integer(0) for letter in LOG_LETTERS},
        },
        "epsilon^0": {
            "rational_constant": sp.Integer(0),
            "single_logs": {letter: sp.Integer(0) for letter in LOG_LETTERS},
            "squared_logs": {
                letter: sp.Integer(0) for letter in SQUARED_LOG_LETTERS
            },
            "one_mass_box_finite_functions": {
                function: sp.Integer(0) for function in BOX_FUNCTIONS
            },
        },
    }


def _formal_payload(formal: Mapping[str, Any]) -> dict[str, Any]:
    output = {}
    for power, record in formal.items():
        output[power] = {}
        for key, value in record.items():
            if isinstance(value, Mapping):
                output[power][key] = {
                    name: fdh._sympy_gaussian_payload(coefficient)
                    for name, coefficient in value.items()
                }
            else:
                output[power][key] = fdh._sympy_gaussian_payload(value)
    return output


def _public_series(series: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "status": series["status"],
        "epsilon_valuation": series["epsilon_valuation"],
        "coefficients": series["coefficients"],
    }


def extract_box_bubble_formal_laurent(
    vector: Mapping[str, sp.Expr],
    adjacent_invariants: Mapping[str, str],
    *,
    point_class: str,
) -> dict[str, Any]:
    """Build the exact formal box/bubble Laurent projection through epsilon zero."""

    if tuple(vector) != MASTER_IDS or set(adjacent_invariants) != set(INVARIANTS):
        raise Phase3H3H4LaurentPretargetError("formal Laurent input order changed")
    invariants = {name: sp.Rational(value) for name, value in adjacent_invariants.items()}
    formal = _formal_zero()
    records = []
    simple_bubble_poles = 0
    for master, (s_name, t_name, mass_name) in BOX_KINEMATICS.items():
        series = exact_epsilon_series(vector[master], through_power=2)
        valuation = series["epsilon_valuation"]
        if valuation is not None and valuation < 0:
            raise Phase3H3H4LaurentPretargetError(
                f"{COEFFICIENT_BLOCKER_STATUS}: {master} valuation {valuation}"
            )
        c0 = _series_coefficient(series, 0)
        c1 = _series_coefficient(series, 1)
        c2 = _series_coefficient(series, 2)
        scale = sp.Rational(2) / (invariants[s_name] * invariants[t_name])
        double = sp.expand(scale * c0)
        single = sp.expand(scale * c1)
        finite = sp.expand(scale * c2)
        formal["epsilon^-2"]["rational_constant"] += double
        formal["epsilon^-1"]["rational_constant"] += single
        formal["epsilon^0"]["rational_constant"] += finite
        for letter, sign in {
            f"L_{mass_name}": 1,
            f"L_{s_name}": -1,
            f"L_{t_name}": -1,
        }.items():
            formal["epsilon^-1"]["single_logs"][letter] += sign * double
            formal["epsilon^0"]["single_logs"][letter] += sign * single
        formal["epsilon^0"]["one_mass_box_finite_functions"][
            f"F_{master}"
        ] += double
        records.append(
            {
                "master": master,
                "topology": "one_mass_box",
                "coefficient_series": _public_series(series),
                "kinematics": {"s": s_name, "t": t_name, "M": mass_name},
            }
        )
    for master, invariant_name in BUBBLE_KINEMATICS.items():
        series = exact_epsilon_series(vector[master], through_power=1)
        valuation = series["epsilon_valuation"]
        if valuation is not None and valuation < -1:
            raise Phase3H3H4LaurentPretargetError(
                f"{COEFFICIENT_BLOCKER_STATUS}: {master} valuation {valuation}"
            )
        c_minus_one = _series_coefficient(series, -1)
        c0 = _series_coefficient(series, 0)
        c1 = _series_coefficient(series, 1)
        if c_minus_one:
            simple_bubble_poles += 1
        letter = f"L_{invariant_name}"
        squared = f"L_{invariant_name}^2"
        formal["epsilon^-2"]["rational_constant"] += c_minus_one
        formal["epsilon^-1"]["rational_constant"] += c0 + 2 * c_minus_one
        formal["epsilon^-1"]["single_logs"][letter] -= c_minus_one
        formal["epsilon^0"]["rational_constant"] += c1 + 2 * c0 + 4 * c_minus_one
        formal["epsilon^0"]["single_logs"][letter] -= c0 + 2 * c_minus_one
        formal["epsilon^0"]["squared_logs"][squared] += c_minus_one / 2
        records.append(
            {
                "master": master,
                "topology": "massless_bubble",
                "coefficient_series": _public_series(series),
                "kinematics": {"s": invariant_name},
                "bubble_epsilon1_consumed": bool(c_minus_one),
            }
        )
    p5_series = exact_epsilon_series(vector["P5_Dplus2"], through_power=1)
    p5_valuation = p5_series["epsilon_valuation"]
    if p5_valuation is None or p5_valuation < 1:
        raise Phase3H3H4LaurentPretargetError(
            f"{COEFFICIENT_BLOCKER_STATUS}: P5 valuation {p5_valuation}"
        )
    payload = _formal_payload(formal)
    p5 = {
        "master": "P5_Dplus2",
        "coefficient_series": _public_series(p5_series),
        "actual_coefficient_is_O_epsilon": True,
        "integral_holomorphy_theorem_domain": "generic_Euclidean_only",
        "frozen_point_class": point_class,
        "frozen_point_in_certified_holomorphy_domain": False,
        "conditional_epsilon0_omission_implication_valid": True,
        "P5_omission_authorized": False,
        "formal_remainder_retained": "C_P5(epsilon)*P5_Dplus2(epsilon)",
    }
    return {
        "formal": formal,
        "formal_payload": payload,
        "formal_root_sha256": canonical_json_hash(payload),
        "master_records": records,
        "master_records_sha256": canonical_json_hash(records),
        "simple_bubble_coefficient_pole_count": simple_bubble_poles,
        "P5": p5,
        "P5_root_sha256": canonical_json_hash(p5),
        "box_bubble_projection_complete_through_epsilon0": True,
        "full_11MI_projection_unconditionally_complete": False,
    }


def _formal_difference(left: Mapping[str, Any], right: Mapping[str, Any]) -> dict[str, Any]:
    output = _formal_zero()
    for power, record in output.items():
        for key in record:
            if isinstance(record[key], Mapping):
                for name in record[key]:
                    record[key][name] = left[power][key][name] - right[power][key][name]
            else:
                record[key] = left[power][key] - right[power][key]
    return output


def _angle(lambdas: Sequence[Sequence[fdh.GaussianRational]], i: int, j: int) -> fdh.GaussianRational:
    return lambdas[i][0] * lambdas[j][1] - lambdas[i][1] * lambdas[j][0]


def parke_taylor_tree(
    spinors: Mapping[str, Any], helicities: Sequence[int]
) -> sp.Expr:
    """Exact five-point Parke--Taylor tree in the source normalization."""

    negative = [index for index, helicity in enumerate(helicities) if helicity == -1]
    if len(negative) != 2:
        raise Phase3H3H4LaurentPretargetError("MHV tree requires two negative legs")
    lambdas = fdh._spinor_matrix(spinors, "lambda")
    numerator = _angle(lambdas, negative[0], negative[1]) ** 4
    denominator = fdh.GaussianRational(Fraction(1), Fraction(0))
    for left in range(5):
        denominator *= _angle(lambdas, left, (left + 1) % 5)
    return fdh._sympy_gaussian(numerator / denominator)


def _zero_residual(value: sp.Expr) -> bool:
    return sp.cancel(value, extension=sp.I) == 0


def audit_universal_poles_and_scheme(
    fdh_formal: Mapping[str, Any],
    hv_formal: Mapping[str, Any],
    tree: sp.Expr,
) -> dict[str, Any]:
    """Check target-independent universal poles and the FDH/HV finite algebra."""

    difference = _formal_difference(hv_formal, fdh_formal)
    residuals: dict[str, sp.Expr] = {
        "FDH_bare_double": fdh_formal["epsilon^-2"]["rational_constant"] + 5 * tree,
        "HV_bare_double": hv_formal["epsilon^-2"]["rational_constant"] + 5 * tree,
        "FDH_bare_single_constant": fdh_formal["epsilon^-1"][
            "rational_constant"
        ]
        + sp.Rational(11, 3) * tree,
        "HV_bare_single_constant": hv_formal["epsilon^-1"][
            "rational_constant"
        ]
        + sp.Rational(11, 3) * tree,
        "FDH_MSbar_single_constant": fdh_formal["epsilon^-1"][
            "rational_constant"
        ]
        - sp.Rational(11, 2) * tree
        + sp.Rational(55, 6) * tree,
        "HV_MSbar_single_constant": hv_formal["epsilon^-1"][
            "rational_constant"
        ]
        - sp.Rational(11, 2) * tree
        + sp.Rational(55, 6) * tree,
        "HV_minus_FDH_double": difference["epsilon^-2"]["rational_constant"],
        "HV_minus_FDH_single_constant": difference["epsilon^-1"][
            "rational_constant"
        ],
        "HV_minus_FDH_finite_rational": difference["epsilon^0"][
            "rational_constant"
        ]
        + sp.Rational(1, 3) * tree,
    }
    for letter in LOG_LETTERS:
        residuals[f"FDH_single_{letter}"] = (
            fdh_formal["epsilon^-1"]["single_logs"][letter] - tree
        )
        residuals[f"HV_single_{letter}"] = (
            hv_formal["epsilon^-1"]["single_logs"][letter] - tree
        )
        residuals[f"HV_minus_FDH_single_{letter}"] = difference["epsilon^-1"][
            "single_logs"
        ][letter]
        residuals[f"HV_minus_FDH_finite_{letter}"] = difference["epsilon^0"][
            "single_logs"
        ][letter]
    for letter in SQUARED_LOG_LETTERS:
        residuals[f"HV_minus_FDH_finite_{letter}"] = difference["epsilon^0"][
            "squared_logs"
        ][letter]
    for function in BOX_FUNCTIONS:
        residuals[f"HV_minus_FDH_finite_{function}"] = difference["epsilon^0"][
            "one_mass_box_finite_functions"
        ][function]
    nonzero = {
        name: fdh._sympy_gaussian_payload(value)
        for name, value in residuals.items()
        if not _zero_residual(value)
    }
    if nonzero:
        raise Phase3H3H4LaurentPretargetError(
            f"target-independent pole/scheme algebra failed: {nonzero}"
        )
    payload = {
        "residual_count": len(residuals),
        "all_box_bubble_residuals_zero": True,
        "bare_FDH_HV_poles_match_universal_MHV_formula_conditionally_on_P5_holomorphy": True,
        "bare_to_MSbar_single_pole_shift": "-11/2*tree",
        "FDH_to_HV_finite_shift": "-1/3*tree",
        "FDH_to_HV_formal_box_log_log2_functions_cancel": True,
        "P5_remainder_not_used_in_residuals": True,
        "full_11MI_claim_unconditional": False,
        "external_finite_target_read": False,
    }
    return {**payload, "audit_root_sha256": canonical_json_hash(payload)}


def _factor_values(adjacent: Mapping[str, str]) -> dict[str, str]:
    s12, s23, s34, s45, s51 = (sp.Rational(adjacent[name]) for name in INVARIANTS)
    values = {
        "f05": s12,
        "f06": s12 + s23 - s45,
        "f07": s12 - s34,
        "f08": s12 - s34 + s51,
        "f09": s12 - s34 - s45,
        "f10": s12 - s45,
        "f11": s23,
        "f12": s23 + s34 - s51,
        "f13": s23 - s45,
        "f14": s23 - s45 - s51,
        "f15": s23 - s51,
        "f16": s34,
        "f17": s34 - s51,
        "f18": s45,
        "f19": s51,
    }
    if any(value == 0 for value in values.values()):
        raise Phase3H3H4LaurentPretargetError(
            "frozen point lies on a registered kinematic factor"
        )
    return {name: str(value) for name, value in values.items()}


def _residue_readiness(adapter: Mapping[str, Any]) -> dict[str, Any]:
    records = []
    for point in adapter["point_records"]:
        values = _factor_values(point["adjacent_invariants"])
        records.append(
            {
                "point_ordinal": point["point_ordinal"],
                "point_id": point["point_id"],
                "point_class": point["point_class"],
                "kinematic_factor_values": values,
                "all_f05_f19_nonzero": True,
            }
        )
    core = {
        "point_count": len(records),
        "dimension_factors_at_d4": {"f01": "3", "f02": "2", "f03": "1", "f04": "0"},
        "pointwise_kinematic_factor_records_sha256": canonical_json_hash(records),
        "all_f05_f19_nonzero_at_frozen_points": True,
        "point_specialized_MI_vectors": True,
        "functional_kinematic_residue_proof_possible_from_these_vectors": False,
        "kinematic_residue_or_spurious_cancellation_executed": False,
        "required_successor_interface": "kinematic_dependent_MI_vector_or_candidate_re_evaluation_on_registered_factor_paths",
    }
    return {**core, "residue_readiness_root_sha256": canonical_json_hash(core)}


def run_phase3_h3_h4_laurent_pole_log_pretarget_no_store(
    spec_path: Path = DEFAULT_SPEC_PATH,
    *,
    source_workers: int | None = None,
    reader_workers: int | None = None,
    cache_entries: int | None = None,
) -> dict[str, Any]:
    """Run the target-unread exact coefficient/formal-Laurent prelayer."""

    spec, raw_hash, scientific_hash = load_spec(spec_path)
    execution = spec["execution"]
    source_worker_count = (
        execution["default_source_workers"] if source_workers is None else source_workers
    )
    reader_worker_count = (
        execution["default_reader_workers"] if reader_workers is None else reader_workers
    )
    cache_count = (
        execution["master_polynomial_cache_entries"]
        if cache_entries is None
        else cache_entries
    )
    started_wall = perf_counter()
    started_cpu = process_time()
    paths = _snapshot_paths(spec, spec_path)
    before = _snapshots(paths)
    for path_key in ("module_path", "script_path"):
        _audit_forbidden_imports(ROOT / spec["source_pins"][path_key])
    forbidden_before = sorted(set(sys.modules).intersection(FORBIDDEN_TARGET_MODULES))
    if forbidden_before:
        raise Phase3H3H4LaurentPretargetError(
            f"target module already loaded before pretarget run: {forbidden_before}"
        )
    evidence = _load_target_independent_evidence(spec)
    affine_run, captured, tee_evidence = _run_registered_affine_with_component_tee(
        spec,
        source_workers=source_worker_count,
        reader_workers=reader_worker_count,
        cache_entries=cache_count,
    )
    reader_spec, _reader_raw, _reader_scientific = reader.load_spec(
        ROOT / spec["source_pins"]["reader_spec_path"]
    )
    adapter = reader.materialize_frozen_profile_adapter(reader_spec)
    spinors = fdh.materialize_frozen_spinor_payloads(reader_spec, adapter)
    spinors_by_point = {row["point_id"]: row["spinors"] for row in spinors}
    point_by_ordinal = {
        point["point_ordinal"]: point for point in adapter["point_records"]
    }
    profile_summaries = []
    coefficient_roots = []
    formal_roots = []
    p5_roots = []
    universal_roots = []
    total_simple_bubble_poles = 0
    for capture in captured:
        record = capture["profile_record"]
        point = point_by_ordinal[record["point_ordinal"]]
        fdh_projection = extract_box_bubble_formal_laurent(
            capture["vectors"]["FDH"],
            point["adjacent_invariants"],
            point_class=point["point_class"],
        )
        hv_projection = extract_box_bubble_formal_laurent(
            capture["vectors"]["HV"],
            point["adjacent_invariants"],
            point_class=point["point_class"],
        )
        tree = parke_taylor_tree(
            spinors_by_point[record["point_id"]], record["helicities"]
        )
        universal = audit_universal_poles_and_scheme(
            fdh_projection["formal"], hv_projection["formal"], tree
        )
        coefficient_core = {
            "profile_ordinal": record["profile_ordinal"],
            "point_id": record["point_id"],
            "helicity_id": record["helicity_id"],
            "FDH_component_root_sha256": capture["FDH_component_root_sha256"],
            "HV_component_root_sha256": capture["HV_component_root_sha256"],
            "affine_component_root_sha256": capture["affine_component_root_sha256"],
        }
        coefficient_root = canonical_json_hash(coefficient_core)
        formal_core = {
            "profile_ordinal": record["profile_ordinal"],
            "FDH_formal_root_sha256": fdh_projection["formal_root_sha256"],
            "HV_formal_root_sha256": hv_projection["formal_root_sha256"],
            "universal_audit_root_sha256": universal["audit_root_sha256"],
            "tree_Parke_Taylor": fdh._sympy_gaussian_payload(tree),
        }
        formal_root = canonical_json_hash(formal_core)
        p5_core = {
            "profile_ordinal": record["profile_ordinal"],
            "FDH_P5_root_sha256": fdh_projection["P5_root_sha256"],
            "HV_P5_root_sha256": hv_projection["P5_root_sha256"],
            "P5_omission_authorized": False,
        }
        p5_root = canonical_json_hash(p5_core)
        simple_poles = (
            fdh_projection["simple_bubble_coefficient_pole_count"]
            + hv_projection["simple_bubble_coefficient_pole_count"]
        )
        total_simple_bubble_poles += simple_poles
        coefficient_roots.append(coefficient_root)
        formal_roots.append(formal_root)
        p5_roots.append(p5_root)
        universal_roots.append(universal["audit_root_sha256"])
        profile_summaries.append(
            {
                **coefficient_core,
                "coefficient_Laurent_root_sha256": coefficient_root,
                **formal_core,
                "formal_profile_root_sha256": formal_root,
                **p5_core,
                "P5_profile_root_sha256": p5_root,
                "simple_bubble_coefficient_pole_count_FDH_HV": simple_poles,
                "box_bubble_projection_complete_through_epsilon0": True,
                "full_11MI_projection_unconditionally_complete": False,
                "external_target_read": False,
            }
        )
    if len(profile_summaries) != 24:
        raise Phase3H3H4LaurentPretargetError("profile Laurent count changed")
    residue = _residue_readiness(adapter)
    after = _snapshots(paths)
    if before != after:
        raise Phase3H3H4LaurentPretargetError(
            "pretarget input content hash or metadata changed during run"
        )
    forbidden_after = sorted(set(sys.modules).intersection(FORBIDDEN_TARGET_MODULES))
    if forbidden_after:
        raise Phase3H3H4LaurentPretargetError(
            f"target module loaded during pretarget run: {forbidden_after}"
        )
    normalized_snapshots = _normalized_snapshot_root(
        before,
        active_spec=spec_path,
        scientific_spec_sha256=scientific_hash,
    )
    proof_core = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": PROOF_STATUS,
        "stage_spec_scientific_sha256": scientific_hash,
        "registered_affine_total_root_sha256": affine_run[
            "no_store_total_root_sha256"
        ],
        "registered_affine_live_replayed": True,
        "registered_reducer_tee_evidence_sha256": canonical_json_hash(tee_evidence),
        "profile_count": 24,
        "scheme_order": ["FDH", "HV"],
        "master_count": 11,
        "ordered_profile_coefficient_Laurent_roots_sha256": canonical_json_hash(
            coefficient_roots
        ),
        "ordered_profile_box_bubble_formal_roots_sha256": canonical_json_hash(
            formal_roots
        ),
        "ordered_profile_P5_conditional_roots_sha256": canonical_json_hash(p5_roots),
        "ordered_profile_universal_pole_scheme_audit_roots_sha256": canonical_json_hash(
            universal_roots
        ),
        "total_simple_bubble_coefficient_pole_count_FDH_HV": total_simple_bubble_poles,
        "bubble_epsilon1_formula_consumed": True,
        "box_finite_functions_retained_formally": True,
        "all_box_bubble_universal_pole_and_scheme_residuals_zero": True,
        "P5_actual_coefficient_minimum_epsilon_valuation": 1,
        "P5_holomorphy_generic_Euclidean_theorem_consumed_conditionally": True,
        "P5_non_euclidean_domain_extension_present": False,
        "P5_omission_authorized": False,
        "full_11MI_Laurent_series_unconditionally_complete": False,
        "residue_readiness_root_sha256": residue["residue_readiness_root_sha256"],
        "kinematic_residue_or_spurious_gate_executed": False,
        "input_snapshot_record_count": len(before),
        "input_snapshot_commitment_kind": (
            "content_only_registration_normalized_active_spec_scientific_v1"
        ),
        "input_snapshots_sha256": normalized_snapshots,
        "input_content_hashes_recomputed_at_end": True,
        "target_independent_evidence_sha256": canonical_json_hash(evidence),
        "external_target_or_target_value_read": False,
        "numerical_MI_evaluation": False,
        "amplitude_assembled": False,
        "formal_CAS_written": False,
        "persistent_artifact_count": 0,
        "registration_state_excluded_from_root": True,
    }
    total_root = canonical_json_hash(proof_core)
    if spec["status"] == REGISTERED_STATUS:
        registration = spec["registration"]
        live_roots = {
            "scientific_spec_sha256": proof_core["stage_spec_scientific_sha256"],
            "input_snapshots_sha256": proof_core["input_snapshots_sha256"],
            "registered_reducer_tee_evidence_sha256": proof_core[
                "registered_reducer_tee_evidence_sha256"
            ],
            "ordered_profile_coefficient_Laurent_roots_sha256": proof_core[
                "ordered_profile_coefficient_Laurent_roots_sha256"
            ],
            "ordered_profile_box_bubble_formal_roots_sha256": proof_core[
                "ordered_profile_box_bubble_formal_roots_sha256"
            ],
            "ordered_profile_P5_conditional_roots_sha256": proof_core[
                "ordered_profile_P5_conditional_roots_sha256"
            ],
            "ordered_profile_universal_pole_scheme_audit_roots_sha256": proof_core[
                "ordered_profile_universal_pole_scheme_audit_roots_sha256"
            ],
            "residue_readiness_root_sha256": proof_core[
                "residue_readiness_root_sha256"
            ],
            "target_independent_evidence_sha256": proof_core[
                "target_independent_evidence_sha256"
            ],
            "registered_total_root_sha256": total_root,
        }
        mismatches = {
            key: {"registered": registration.get(key), "live": value}
            for key, value in live_roots.items()
            if registration.get(key) != value
        }
        if mismatches:
            raise Phase3H3H4LaurentPretargetError(
                f"registered Laurent pretarget roots differ from live proof: {mismatches}"
            )
    return {
        "ok": True,
        **proof_core,
        "stage_spec_raw_sha256": raw_hash,
        "registration_state": spec["registration"]["registration_state"],
        "registered_no_store_proof": spec["claim_boundary"][
            "registered_no_store_proof"
        ],
        "no_store_total_root_sha256": total_root,
        "profile_summaries": profile_summaries,
        "tee_evidence": tee_evidence,
        "residue_readiness": residue,
        "target_independent_evidence": evidence,
        "live_full_snapshot_sha256": canonical_json_hash(before),
        "performance": {
            "source_worker_count": source_worker_count,
            "reader_worker_count": reader_worker_count,
            "master_polynomial_cache_entries": cache_count,
            "wall_seconds": round(perf_counter() - started_wall, 6),
            "parent_process_cpu_seconds": round(process_time() - started_cpu, 6),
            "parent_process_maxrss_kib": resource.getrusage(
                resource.RUSAGE_SELF
            ).ru_maxrss,
            "registered_affine_replay_wall_seconds": affine_run["performance"][
                "wall_seconds"
            ],
        },
    }


__all__ = [
    "BUBBLE_KINEMATICS",
    "BOX_KINEMATICS",
    "COEFFICIENT_BLOCKER_STATUS",
    "DEFAULT_SPEC_PATH",
    "DRAFT_STATUS",
    "MASTER_IDS",
    "PROOF_STATUS",
    "REGISTERED_STATUS",
    "Phase3H3H4LaurentPretargetError",
    "audit_universal_poles_and_scheme",
    "exact_epsilon_series",
    "extract_box_bubble_formal_laurent",
    "load_spec",
    "parke_taylor_tree",
    "run_phase3_h3_h4_laurent_pole_log_pretarget_no_store",
]
