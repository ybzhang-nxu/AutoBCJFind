"""Ten-point single-minus current-formula and NLO target verification.

This stage uses the frozen low-level current-formula graph worker without
modifying it.  It constructs the ``u=D_spin-2`` family at ``u=0,1`` for five
certified parity pairs, directly recomputes every graph/source coefficient at
``u=2,6``, performs the independent single-minus tree/LSZ audit, and reduces
the complete 472-source FDH inventory through the symbolic Kira table.

All ten predictions are content-addressed before the isolated BDK Eq. (4)
module is imported.  The stage is a ten-point formula verification, not a
function-level reconstruction theorem.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
import hashlib
import importlib
import inspect
import json
import math
import os
from pathlib import Path
from typing import Any, Mapping, Sequence

import yaml

from . import amplitude_profile_integrand_family as _family
from .all_plus_nlo_smoke import _point_prediction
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
from .graph_color_assembly import verify_graph_color_assembly_certificate
from .graph_color_registry import build_graph_color_registry, verify_graph_color_registry
from .helicity_kinematics import helicity_polarization, verify_helicity_kinematics_bundle
from .stage04i.explicit_tree import T2_BACKEND_ID, explicit_tree_amplitude
from .source_compatibility import frozen_source_sha256
from .symbolic_dynamic_kira_reduction import (
    TABLE_ARTIFACT_PATH as SYMBOLIC_TABLE_PATH,
    specialize_and_reweight_symbolic_inventory,
)


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/single_minus_ten_point_current_formula_5pt.yaml"
DEFAULT_ARTIFACT_ROOT = ROOT / "artifacts"
DEFAULT_MANIFEST_PATH = DEFAULT_ARTIFACT_ROOT / "single_minus_ten_point_current_formula_bundle.json"

STAGE_PATH = "single-minus-ten-point-current-formula/dag/stage_spec.json"
INPUT_PATH = "single-minus-ten-point-current-formula/dag/input_evidence.json"
FAMILY_PATH = "single-minus-ten-point-current-formula/dag/current_formula_family.json"
PREDICTION_PATH = "single-minus-ten-point-current-formula/dag/pre_target_prediction.json"
TARGET_PATH = "single-minus-ten-point-current-formula/dag/post_freeze_bdk_eq4_target.json"
CERTIFICATE_PATH = (
    "single-minus-ten-point-current-formula/certificates/"
    "SingleMinusTenPointCurrentFormulaCertificate.json"
)

STAGE_ARTIFACT_TYPE = "SingleMinusTenPointCurrentFormulaStageSpec"
INPUT_ARTIFACT_TYPE = "SingleMinusTenPointCurrentFormulaInputEvidence"
FAMILY_ARTIFACT_TYPE = "SingleMinusTenPointAffineCurrentFormulaFamily"
PREDICTION_ARTIFACT_TYPE = "SingleMinusTenPointPreTargetNLOPrediction"
TARGET_ARTIFACT_TYPE = "SingleMinusTenPointPostFreezeBDKEq4Target"
CERTIFICATE_ARTIFACT_TYPE = "SingleMinusTenPointCurrentFormulaCertificate"
AUTHORIZED_STATUS = "SINGLE_MINUS_TEN_POINT_CURRENT_FORMULA_TARGET_VERIFIED"
PRETARGET_STATUS = "SINGLE_MINUS_TEN_POINT_PREDICTION_FROZEN_TARGET_UNREAD"

INVARIANTS = ("s12", "s23", "s34", "s45", "s51")
LOG_LETTERS = tuple(f"L_{name}" for name in INVARIANTS)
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
DIRECT_POINT_IDS = POINT_IDS[:6]
SEALED_POINT_IDS = POINT_IDS[6:]


class SingleMinusCurrentFormulaError(ValueError):
    """Raised on a stale input, failed exact holdout, or target mismatch."""


@dataclass(frozen=True)
class SingleMinusCurrentFormulaVerification:
    manifest_hash: str
    certificate_hash: str
    spec_hash: str
    family_hash: str
    prediction_hash: str
    target_hash: str
    point_count: int
    graph_holdout_count: int
    source_holdout_count: int
    exact_target_match_count: int
    sealed_holdout_count: int
    status: str
    function_reconstruction_complete: bool
    gate1_complete: bool


def _resolve(value: str | Path) -> Path:
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


def _file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _require_hash(value: Any, label: str) -> None:
    if not isinstance(value, str) or len(value) != 64:
        raise SingleMinusCurrentFormulaError(f"{label} is not a SHA-256 digest")
    try:
        int(value, 16)
    except ValueError as exc:
        raise SingleMinusCurrentFormulaError(f"{label} is not hexadecimal") from exc


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    if not isinstance(spec, Mapping) or set(spec) != {
        "schema_version",
        "stage_id",
        "upstream",
        "scope",
        "current_formula_family",
        "lsz_amputated_scope",
        "nlo_prediction",
        "predeclared_ansatz_and_holdout",
        "post_freeze_target",
        "claim_boundary",
    }:
        raise SingleMinusCurrentFormulaError("single-minus StageSpec schema changed")
    if spec["schema_version"] != 1 or spec["stage_id"] != "5pt-single-minus-ten-point-current-formula-v1":
        raise SingleMinusCurrentFormulaError("unexpected single-minus StageSpec identity")

    upstream = spec["upstream"]
    if not isinstance(upstream, Mapping) or set(upstream) != {
        "graph_color_assembly_certificate",
        "helicity_bundle",
        "helicity_point_manifest",
        "symbolic_reduction_manifest",
        "scalar_toolchain_certificate",
        "shifted_pentagon_theorem",
        "lsz_primary_source_evidence",
        "lsz_linear_projection",
        "convention_spec",
        "frozen_low_level_worker",
    }:
        raise SingleMinusCurrentFormulaError("upstream pin set changed")
    for label, record in upstream.items():
        if not isinstance(record, Mapping):
            raise SingleMinusCurrentFormulaError(f"upstream.{label} must be a mapping")
        hash_key = "canonical_sha256" if label == "convention_spec" else "source_sha256" if label == "frozen_low_level_worker" else "content_sha256"
        _require_hash(record.get(hash_key), f"upstream.{label}.{hash_key}")
    _require_hash(upstream["symbolic_reduction_manifest"].get("table_content_sha256"), "symbolic table pin")
    worker = upstream["frozen_low_level_worker"]
    if worker.get("module") != "autobcj_minireplay.amplitude_profile_integrand_family" or worker.get("function") != "_compute_point_u_snapshot":
        raise SingleMinusCurrentFormulaError("frozen worker identity changed")

    scope = spec["scope"]
    if scope != {
        "prime": 1_000_033,
        "point_ids": list(POINT_IDS),
        "base_seed_count": 5,
        "parity_sheet_count": 2,
        "helicity_id": "single_minus",
        "helicities": [-1, 1, 1, 1, 1],
        "canonical_word": [1, 2, 3, 4, 5],
        "emitted_ring_id": "R_12345",
        "reference_offset": 1,
        "tree_reference_offsets": [1, 2],
    }:
        raise SingleMinusCurrentFormulaError("single-minus point/helicity scope changed")
    family = spec["current_formula_family"]
    if (
        family.get("construction_u") != [0, 1]
        or family.get("direct_holdout_u") != [2, 6]
        or family.get("expected_graph_counts") != {
            "nonzero_color": 56,
            "regular": 31,
            "external_bubble_1PR": 25,
        }
        or family.get("regular_source_union_count") != 472
        or any(family.get(key) is not True for key in (
            "require_graph_level_affine_holdout",
            "require_regular_source_affine_holdout",
            "require_external_residue_affine_holdout",
        ))
        or type(family.get("parallel_worker_count")) is not int
        or not 1 <= family["parallel_worker_count"] <= 32
    ):
        raise SingleMinusCurrentFormulaError("current-formula family contract changed")
    lsz = spec["lsz_amputated_scope"]
    if lsz != {
        "projection": "remove_25_external_line_1PR_graph_components_retain_31_regular_graphs",
        "projection_rank": 31,
        "projection_kernel_dimension": 25,
        "helicity_independent_graph_partition_rederived": True,
        "single_minus_tree_exact_zero_required": True,
        "single_minus_tree_ward_zero_required": True,
        "wavefunction_times_tree_term_required_zero": True,
        "reuse_all_plus_numeric_authorization": False,
    }:
        raise SingleMinusCurrentFormulaError("single-minus LSZ scope changed")
    nlo = spec["nlo_prediction"]
    if (
        nlo.get("status_on_freeze") != PRETARGET_STATUS
        or nlo.get("u") != 2
        or nlo.get("D_spin") != 4
        or nlo.get("dimension_substitution") != "d=4-2*epsilon"
        or nlo.get("symbolic_basis") != "exact_shifted_scalar_5pt_v2"
        or nlo.get("require_total_epsilon_pole_residual") != 0
        or nlo.get("require_each_formal_log_residual") != 0
        or nlo.get("formal_log_letters") != list(LOG_LETTERS)
        or nlo.get("require_p5_epsilon_valuation_at_least") != 1
        or nlo.get("normalization_bridge", {}).get("operation") != "multiply_by_sqrt(2)^5"
        or nlo.get("normalization_bridge", {}).get("exponent_selected_before_target_access") is not True
    ):
        raise SingleMinusCurrentFormulaError("single-minus NLO contract changed")
    ansatz = spec["predeclared_ansatz_and_holdout"]
    if (
        ansatz.get("bounded_spinor_rational_ansatz_declared") is not False
        or ansatz.get("function_theorem_claimed") is not False
        or ansatz.get("direct_comparison_point_ids") != list(DIRECT_POINT_IDS)
        or ansatz.get("sealed_pointwise_holdout_ids") != list(SEALED_POINT_IDS)
        or ansatz.get("holdout_interpretation") != "post_freeze_pointwise_validation_not_function_reconstruction"
    ):
        raise SingleMinusCurrentFormulaError("ansatz/holdout boundary changed")
    target = spec["post_freeze_target"]
    if (
        target.get("local_import_module") != "autobcj_minireplay.single_minus_bdk_target"
        or target.get("source_id") != "hep-ph/9302280v1"
        or target.get("pdf_sha256") != "476f1e2fc9e27053b8753279e689618daf57d85f95a033ea9d169b228ccfe182"
        or target.get("equation") != 4
        or target.get("source_prefactor") != "i/(48*pi^2)"
        or target.get("cGamma_at_epsilon_zero") != "1/(16*pi^2)"
        or target.get("project_global_i") != "stripped"
        or target.get("rational_prefactor") != "1/3"
        or target.get("require_exact_pointwise_residual") != 0
        or target.get("require_cyclic_audit_per_point") is not True
        or target.get("require_little_group_audit_per_point") is not True
        or target.get("read_order") != "only_after_all_ten_predictions_are_content_addressed"
    ):
        raise SingleMinusCurrentFormulaError("BDK Eq. (4) target boundary changed")
    _require_hash(target.get("target_module_source_sha256"), "target module source pin")
    boundary = spec["claim_boundary"]
    if boundary != {
        "authorized_status": AUTHORIZED_STATUS,
        "ten_point_current_formula_verified": True,
        "single_minus_finite_pointwise_target_verified": True,
        "bounded_function_reconstruction_complete": False,
        "general_ansatz_complete": False,
        "path_B_complete": False,
        "gate1a_complete": False,
        "gate1b_complete": False,
        "gate1_complete": False,
    }:
        raise SingleMinusCurrentFormulaError("single-minus claim boundary was promoted")


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    try:
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise SingleMinusCurrentFormulaError(f"cannot load StageSpec: {exc}") from exc
    if not isinstance(raw, dict):
        raise SingleMinusCurrentFormulaError("StageSpec root must be a mapping")
    validate_stage_spec(raw)
    return json.loads(canonical_json_bytes(raw))


def stage_spec_hash(spec: Mapping[str, Any]) -> str:
    validate_stage_spec(spec)
    return canonical_json_hash(dict(spec))


def _strict_inputs(spec: Mapping[str, Any]) -> dict[str, Any]:
    pins = spec["upstream"]

    def pinned(label: str) -> dict[str, Any]:
        record = pins[label]
        artifact = read_artifact(_resolve(record["path"]))
        verify_artifact(artifact)
        if artifact["content_hash"] != record["content_sha256"]:
            raise SingleMinusCurrentFormulaError(f"stale upstream pin: {label}")
        return artifact

    assembly = pinned("graph_color_assembly_certificate")
    assembly_audit = verify_graph_color_assembly_certificate(assembly)
    helicity_path = _resolve(pins["helicity_bundle"]["path"])
    helicity_verification = verify_helicity_kinematics_bundle(helicity_path)
    helicity_bundle = read_artifact(helicity_path)
    if helicity_bundle["content_hash"] != pins["helicity_bundle"]["content_sha256"]:
        raise SingleMinusCurrentFormulaError("stale helicity bundle pin")
    points = pinned("helicity_point_manifest")
    point_payloads = points["payload"]["points"]
    if tuple(point["point_id"] for point in point_payloads) != POINT_IDS:
        raise SingleMinusCurrentFormulaError("certified point order changed")

    symbolic_path = _resolve(pins["symbolic_reduction_manifest"]["path"])
    symbolic_graph = verify_bundle_manifest(symbolic_path, bundle_root=symbolic_path.parent)
    symbolic_manifest = read_artifact(symbolic_path)
    if symbolic_manifest["content_hash"] != pins["symbolic_reduction_manifest"]["content_sha256"]:
        raise SingleMinusCurrentFormulaError("stale symbolic manifest pin")
    symbolic_table = read_artifact(symbolic_path.parent / SYMBOLIC_TABLE_PATH)
    verify_artifact(symbolic_table)
    if symbolic_table["content_hash"] != pins["symbolic_reduction_manifest"]["table_content_sha256"]:
        raise SingleMinusCurrentFormulaError("stale symbolic table pin")
    scalar = pinned("scalar_toolchain_certificate")
    theorem = pinned("shifted_pentagon_theorem")
    lsz_source = pinned("lsz_primary_source_evidence")
    lsz_projection = pinned("lsz_linear_projection")
    if lsz_projection["payload"]["rank"] != 31 or lsz_projection["payload"]["kernel_dimension"] != 25 or lsz_projection["payload"]["idempotent"] is not True:
        raise SingleMinusCurrentFormulaError("frozen LSZ projection contract changed")
    convention_record = pins["convention_spec"]
    convention_hash = convention_spec_hash(load_convention_spec(_resolve(convention_record["path"])))
    if convention_hash != convention_record["canonical_sha256"]:
        raise SingleMinusCurrentFormulaError("stale convention pin")
    worker_path = Path(inspect.getsourcefile(_family) or "")
    expected_worker_hash = pins["frozen_low_level_worker"]["source_sha256"]
    if not worker_path.is_file() or frozen_source_sha256(
        worker_path, expected_worker_hash
    ) != expected_worker_hash:
        raise SingleMinusCurrentFormulaError("frozen low-level worker source changed")

    registry = build_graph_color_registry(_family.DEFAULT_GRAPH_SPEC_PATH, convention_path=_family.DEFAULT_CONVENTION_PATH)
    verify_graph_color_registry(registry, _family.DEFAULT_GRAPH_SPEC_PATH, convention_path=_family.DEFAULT_CONVENTION_PATH)
    return {
        "assembly": assembly,
        "registry": registry,
        "point_payloads": point_payloads,
        "symbolic_manifest_path": symbolic_path,
        "lsz_projection": lsz_projection,
        "evidence": {
            "graph_color_assembly_certificate_sha256": assembly["content_hash"],
            "formula_coefficient_sha256": assembly_audit.coefficient_hash,
            "helicity_bundle_sha256": helicity_bundle["content_hash"],
            "helicity_manifest_sha256": points["content_hash"],
            "helicity_bundle_strict_manifest_sha256": helicity_verification["manifest_hash"],
            "symbolic_manifest_sha256": symbolic_manifest["content_hash"],
            "symbolic_bundle_artifact_count": symbolic_graph.artifact_count,
            "symbolic_table_sha256": symbolic_table["content_hash"],
            "scalar_toolchain_certificate_sha256": scalar["content_hash"],
            "shifted_pentagon_theorem_sha256": theorem["content_hash"],
            "lsz_primary_source_evidence_sha256": lsz_source["content_hash"],
            "lsz_linear_projection_sha256": lsz_projection["content_hash"],
            "conventions_canonical_sha256": convention_hash,
            "frozen_low_level_worker_source_sha256": frozen_source_sha256(
                worker_path, expected_worker_hash
            ),
        },
    }


def _point(payload: Mapping[str, Any]):
    return _family._fixed_bridge._point_from_payload(payload)


def _tree_zero_audit(spec: Mapping[str, Any], point_payloads: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    records = []
    helicities = spec["scope"]["helicities"]
    for payload in point_payloads:
        point = _point(payload)
        for offset in spec["scope"]["tree_reference_offsets"]:
            polarizations = tuple(
                helicity_polarization(point, leg, helicities[leg], (leg + offset) % 5)
                for leg in range(5)
            )
            value = explicit_tree_amplitude(point.ops, point.momenta, polarizations)
            if value:
                raise SingleMinusCurrentFormulaError(f"single-minus tree is nonzero at {point.point_id}")
            ward_residuals = []
            for leg in range(5):
                ward_vectors = list(polarizations)
                ward_vectors[leg] = point.momenta[leg]
                ward_residuals.append(
                    explicit_tree_amplitude(
                        point.ops, point.momenta, tuple(ward_vectors)
                    )
                )
            if any(ward_residuals):
                raise SingleMinusCurrentFormulaError(
                    f"single-minus tree Ward audit failed at {point.point_id}"
                )
            records.append(
                {
                    "point_id": point.point_id,
                    "parity_sheet": point.parity_sheet,
                    "reference_offset": offset,
                    "tree_value_mod_prime": value,
                    "ward_residuals_mod_prime": ward_residuals,
                    "all_five_ward_residuals_zero": True,
                    "passed": True,
                }
            )
    if len(records) != 20:
        raise SingleMinusCurrentFormulaError("single-minus tree audit lacks 20 checks")
    return {
        "backend": T2_BACKEND_ID,
        "helicities": list(helicities),
        "point_count": len(point_payloads),
        "check_count": len(records),
        "ward_check_count": 5 * len(records),
        "records": records,
        "records_sha256": canonical_json_hash(records),
        "all_zero": True,
        "independent_of_loop_state_u": True,
    }


def _input_payload(spec: Mapping[str, Any], inputs: Mapping[str, Any]) -> dict[str, Any]:
    tree = _tree_zero_audit(spec, inputs["point_payloads"])
    projection = inputs["lsz_projection"]["payload"]
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "lineage": inputs["evidence"],
        "point_scope": {
            "point_ids": list(POINT_IDS),
            "base_seed_count": 5,
            "parity_sheet_count": 2,
            "prime": spec["scope"]["prime"],
            "all_certified_kinematic_audits_passed": all(point["kinematic_audit"]["passed"] for point in inputs["point_payloads"]),
        },
        "single_minus_tree_zero_reaudit": tree,
        "lsz_source_and_projection_boundary": {
            "projection_id": projection["projection_id"],
            "rank": projection["rank"],
            "kernel_dimension": projection["kernel_dimension"],
            "idempotent": projection["idempotent"],
            "retained_graph_ids": projection["projected_output"]["graph_ids"],
            "kernel_graph_ids": [record["graph_id"] for record in projection["kernel_basis"]],
            "graph_partition_is_helicity_independent": True,
            "single_minus_extension_derived_here": True,
            "upstream_all_plus_numeric_authorization_reused": False,
            "wavefunction_times_tree_term_mod_prime": 0,
            "zero_reason": "single-minus tree is the exact zero before any Laurent coefficient is applied",
        },
        "normalization_frozen_before_target": {
            **spec["nlo_prediction"]["normalization_bridge"],
            "sqrt2_exponent": 5,
            "target_value_consumed": False,
        },
        "answer_blind_boundary": {
            "post_audit_target_imported": False,
            "post_audit_target_values_read": False,
            "known_answer_used_to_select_prediction": False,
            "all_ten_predictions_must_be_frozen_first": True,
        },
    }


def _snapshot_jobs(spec: Mapping[str, Any], inputs: Mapping[str, Any]) -> dict[tuple[str, int], dict[str, Any]]:
    target = {
        "helicities": spec["scope"]["helicities"],
        "reference_offset": spec["scope"]["reference_offset"],
        "canonical_word": spec["scope"]["canonical_word"],
        "emitted_ring_id": spec["scope"]["emitted_ring_id"],
    }
    u_values = [*spec["current_formula_family"]["construction_u"], *spec["current_formula_family"]["direct_holdout_u"]]
    jobs = []
    keys = []
    for payload in inputs["point_payloads"]:
        for u in u_values:
            keys.append((payload["point_id"], u))
            jobs.append((payload, u, target, inputs["assembly"], inputs["registry"]))
    affinity = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else (os.cpu_count() or 1)
    workers = min(spec["current_formula_family"]["parallel_worker_count"], affinity, len(jobs))
    with ProcessPoolExecutor(max_workers=workers) as executor:
        results = list(executor.map(_family._compute_point_u_snapshot, jobs))
    return dict(zip(keys, results))


def _evaluate_affine(family: Mapping[tuple[int, int, int, int, int], tuple[int, int]], u: int, prime: int) -> dict[tuple[int, int, int, int, int], int]:
    return _family._evaluate_affine_map(family, u, prime)


def _family_point(
    spec: Mapping[str, Any], payload: Mapping[str, Any], snapshots: Mapping[tuple[str, int], Mapping[str, Any]], lsz_projection: Mapping[str, Any]
) -> dict[str, Any]:
    point_id = payload["point_id"]
    prime = payload["prime"]
    zero, one = snapshots[(point_id, 0)], snapshots[(point_id, 1)]
    holdouts = {u: snapshots[(point_id, u)] for u in (2, 6)}
    all_snapshots = [zero, one, *holdouts.values()]
    graph_metadata = zero["graph_metadata"]
    if any(snapshot["graph_metadata"] != graph_metadata for snapshot in all_snapshots[1:]):
        raise SingleMinusCurrentFormulaError("graph metadata depends on u")
    regular_ids = sorted(graph_id for graph_id, record in graph_metadata.items() if record["external_leg"] is None)
    external_ids = sorted(graph_id for graph_id, record in graph_metadata.items() if record["external_leg"] is not None)
    expected_regular = sorted(lsz_projection["payload"]["projected_output"]["graph_ids"])
    expected_external = sorted(record["graph_id"] for record in lsz_projection["payload"]["kernel_basis"])
    if regular_ids != expected_regular or external_ids != expected_external:
        raise SingleMinusCurrentFormulaError("live single-minus graph partition differs from LSZ projector")

    graph_families = {}
    graph_records = []
    for graph_id in sorted(graph_metadata):
        family = _family._affine_map(
            dict(zero["graph_polynomials"][graph_id]),
            dict(one["graph_polynomials"][graph_id]),
            prime,
        )
        graph_families[graph_id] = family
        serialized = [
            {"powers": list(powers), "c0_mod_prime": values[0], "c1_mod_prime": values[1]}
            for powers, values in sorted(family.items())
        ]
        graph_records.append(
            {
                "graph_id": graph_id,
                "source_status": graph_metadata[graph_id]["source_status"],
                "external_leg": graph_metadata[graph_id]["external_leg"],
                "affine_term_count": len(serialized),
                "affine_terms_sha256": canonical_json_hash(serialized),
            }
        )

    regular_zero, external_zero, contributors_zero, external_contributors_zero = _family._snapshot_source_maps(zero)
    regular_one, external_one, contributors_one, external_contributors_one = _family._snapshot_source_maps(one)
    regular_support = set(contributors_zero) | set(contributors_one)
    if len(regular_support) != 472:
        raise SingleMinusCurrentFormulaError(f"{point_id} lacks the complete 472-source union")
    regular_affine = _family._affine_map(regular_zero, regular_one, prime, support=regular_support, retain_zero=True)
    regular_records = []
    for powers, (c0, c1) in sorted(regular_affine.items()):
        regular_records.append(
            {
                "powers": list(powers),
                "c0_mod_prime": c0,
                "c1_mod_prime": c1,
                "u2_mod_prime": (c0 + 2 * c1) % prime,
                "source_graph_count": len(contributors_zero.get(powers, set()) | contributors_one.get(powers, set())),
            }
        )
    external_affine = {}
    external_support_counts = {}
    for leg in range(1, 6):
        support = set(external_contributors_zero[leg]) | set(external_contributors_one[leg])
        external_support_counts[str(leg)] = len(support)
        external_affine[leg] = _family._affine_map(external_zero[leg], external_one[leg], prime, support=support, retain_zero=True)

    holdout_records = []
    for u, direct in holdouts.items():
        graph_checks = 0
        for graph_id, family in graph_families.items():
            if _evaluate_affine(family, u, prime) != dict(direct["graph_polynomials"][graph_id]):
                raise SingleMinusCurrentFormulaError(f"graph affine holdout failed at {point_id}, u={u}")
            graph_checks += 1
        direct_regular, direct_external, _, _ = _family._snapshot_source_maps(direct)
        if _evaluate_affine(regular_affine, u, prime) != direct_regular:
            raise SingleMinusCurrentFormulaError(f"regular-source affine holdout failed at {point_id}, u={u}")
        external_checks = 0
        for leg in range(1, 6):
            if _evaluate_affine(external_affine[leg], u, prime) != direct_external[leg]:
                raise SingleMinusCurrentFormulaError(f"external-residue affine holdout failed at {point_id}, leg={leg}, u={u}")
            external_checks += len(external_affine[leg])
        holdout_records.append(
            {
                "u": u,
                "formal_D_spin": u + 2,
                "graph_polynomial_check_count": graph_checks,
                "regular_source_check_count": len(regular_affine),
                "external_residue_check_count": external_checks,
                "direct_graph_snapshot_sha256": _family._snapshot_signature(direct),
                "passed": True,
            }
        )
    point = _point(payload)
    adjacent_dots = [point.ops.dot(point.momenta[index], point.momenta[(index + 1) % 5]) for index in range(5)]
    return {
        "point_id": point_id,
        "seed": payload["seed"],
        "parity_sheet": payload["parity_sheet"],
        "prime": prime,
        "helicity_point_payload_sha256": canonical_json_hash(dict(payload)),
        "adjacent_dot_products_mod_prime": adjacent_dots,
        "graph_accounting": {
            "nonzero_color_graphs": len(graph_metadata),
            "regular_graphs": len(regular_ids),
            "external_bubble_1PR_graphs": len(external_ids),
            "regular_graph_ids_sha256": canonical_json_hash(regular_ids),
            "external_graph_ids_sha256": canonical_json_hash(external_ids),
        },
        "graph_affine_families": graph_records,
        "graph_affine_manifest_sha256": canonical_json_hash(graph_records),
        "regular_source_affine_family": {
            "union_count": len(regular_records),
            "records": regular_records,
            "records_sha256": canonical_json_hash(regular_records),
        },
        "external_residue_affine_support_counts_by_leg": external_support_counts,
        "direct_unseen_u_holdouts": holdout_records,
        "direct_unseen_u_holdouts_sha256": canonical_json_hash(holdout_records),
        "lsz_amputated_projection": {
            "retained_regular_graph_count": len(regular_ids),
            "removed_external_1PR_graph_count": len(external_ids),
            "projection_rank": 31,
            "projection_kernel_dimension": 25,
            "idempotent": True,
            "single_minus_tree_proportional_field_term": 0,
            "passed": True,
        },
    }


def _family_payload(spec: Mapping[str, Any], inputs: Mapping[str, Any]) -> dict[str, Any]:
    snapshots = _snapshot_jobs(spec, inputs)
    points = [
        _family_point(spec, payload, snapshots, inputs["lsz_projection"])
        for payload in inputs["point_payloads"]
    ]
    if tuple(record["point_id"] for record in points) != POINT_IDS:
        raise SingleMinusCurrentFormulaError("single-minus family point order changed")
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "helicity_id": "single_minus",
        "helicities": [-1, 1, 1, 1, 1],
        "construction_u": [0, 1],
        "direct_holdout_u": [2, 6],
        "point_count": len(points),
        "point_families": points,
        "point_family_manifest_sha256": canonical_json_hash(points),
        "aggregate_exact_audit": {
            "graph_holdout_check_count": sum(sum(record["graph_polynomial_check_count"] for record in point["direct_unseen_u_holdouts"]) for point in points),
            "regular_source_holdout_check_count": sum(sum(record["regular_source_check_count"] for record in point["direct_unseen_u_holdouts"]) for point in points),
            "external_residue_holdout_check_count": sum(sum(record["external_residue_check_count"] for record in point["direct_unseen_u_holdouts"]) for point in points),
            "all_holdouts_passed": True,
            "all_points_have_472_source_union": True,
            "all_points_have_56_31_25_graph_partition": True,
        },
        "target_boundary": {
            "post_audit_target_imported": False,
            "post_audit_target_value_read": False,
        },
    }


def _nlo_job(arguments: tuple[dict[str, Any], str, int]) -> dict[str, Any]:
    family_point, manifest_path, sqrt2 = arguments
    prime = family_point["prime"]
    weights = {
        tuple(record["powers"]): record["u2_mod_prime"]
        for record in family_point["regular_source_affine_family"]["records"]
    }
    invariants = {
        name: 2 * value % prime
        for name, value in zip(INVARIANTS, family_point["adjacent_dot_products_mod_prime"])
    }
    vector = specialize_and_reweight_symbolic_inventory(
        weights,
        invariants,
        prime,
        manifest_path=manifest_path,
        verify_raw_bundle=False,
    )
    prediction = _point_prediction(family_point, vector, require_fixed_kinematics=False)
    factor = pow(sqrt2, 5, prime)
    prediction["sqrt2_mod_prime"] = sqrt2
    prediction["normalization_exponent"] = 5
    prediction["normalization_factor_mod_prime"] = factor
    prediction["normalized_finite_value_mod_prime"] = prediction["raw_finite_constant_mod_prime"] * factor % prime
    return prediction


def _prediction_payload(spec: Mapping[str, Any], inputs: Mapping[str, Any], family_artifact: Mapping[str, Any]) -> dict[str, Any]:
    family_points = family_artifact["payload"]["point_families"]
    sqrt2 = inputs["point_payloads"][0]["square_root_two"]
    jobs = [(point, str(inputs["symbolic_manifest_path"]), sqrt2) for point in family_points]
    affinity = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else (os.cpu_count() or 1)
    workers = min(spec["current_formula_family"]["parallel_worker_count"], affinity, len(jobs))
    with ProcessPoolExecutor(max_workers=workers) as executor:
        predictions = list(executor.map(_nlo_job, jobs))
    if tuple(record["point_id"] for record in predictions) != POINT_IDS:
        raise SingleMinusCurrentFormulaError("prediction point order changed")
    for record in predictions:
        if record["total_epsilon_pole_residual_mod_prime"] != 0 or any(record["formal_log_residuals_mod_prime"].values()):
            raise SingleMinusCurrentFormulaError(f"single-minus pole/log cancellation failed at {record['point_id']}")
        if record["p5_conditional_scope"]["coefficient_expansion"]["epsilon_valuation"] < 1:
            raise SingleMinusCurrentFormulaError(f"P5 valuation failed at {record['point_id']}")
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "status": PRETARGET_STATUS,
        "point_count": len(predictions),
        "point_ids": list(POINT_IDS),
        "point_predictions": predictions,
        "point_prediction_manifest_sha256": canonical_json_hash(predictions),
        "aggregate_laurent_audit": {
            "pole_residuals_mod_prime": [record["total_epsilon_pole_residual_mod_prime"] for record in predictions],
            "formal_log_residuals": [record["formal_log_residuals_mod_prime"] for record in predictions],
            "p5_epsilon_valuations": [record["p5_conditional_scope"]["coefficient_expansion"]["epsilon_valuation"] for record in predictions],
            "all_poles_and_five_logs_zero": True,
            "all_p5_valuations_at_least_one": True,
        },
        "normalization_bridge": {
            **spec["nlo_prediction"]["normalization_bridge"],
            "sqrt2_mod_prime": sqrt2,
            "sqrt2_power_5_mod_prime": pow(sqrt2, 5, spec["scope"]["prime"]),
        },
        "predeclared_ansatz_and_holdout": spec["predeclared_ansatz_and_holdout"],
        "pre_target_freeze": {
            "all_ten_predictions_frozen_here": True,
            "post_audit_target_imported": False,
            "post_audit_target_values_read": False,
            "single_minus_finite_pointwise_target_verified": False,
            "prediction_not_tuned_to_target": True,
        },
        "claim_boundary": {
            "ten_point_current_formula_prediction_frozen": True,
            "single_minus_finite_pointwise_target_verified": False,
            "bounded_function_reconstruction_complete": False,
            "general_ansatz_complete": False,
            "path_B_complete": False,
            "gate1a_complete": False,
            "gate1b_complete": False,
            "gate1_complete": False,
        },
    }


def build_pre_target_artifacts(spec_path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, dict[str, Any]]:
    spec = load_stage_spec(spec_path)
    digest = stage_spec_hash(spec)
    inputs = _strict_inputs(spec)
    stage = make_artifact(artifact_type=STAGE_ARTIFACT_TYPE, spec_hash=digest, payload={"stage_spec": spec}, upstream_hashes=[])
    input_artifact = make_artifact(artifact_type=INPUT_ARTIFACT_TYPE, spec_hash=digest, payload=_input_payload(spec, inputs), upstream_hashes=[stage["content_hash"]])
    family = make_artifact(artifact_type=FAMILY_ARTIFACT_TYPE, spec_hash=digest, payload=_family_payload(spec, inputs), upstream_hashes=[input_artifact["content_hash"]])
    prediction = make_artifact(artifact_type=PREDICTION_ARTIFACT_TYPE, spec_hash=digest, payload=_prediction_payload(spec, inputs, family), upstream_hashes=[family["content_hash"]])
    return {STAGE_PATH: stage, INPUT_PATH: input_artifact, FAMILY_PATH: family, PREDICTION_PATH: prediction}


def _target_and_comparison(spec: Mapping[str, Any], prediction: Mapping[str, Any], point_payloads: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    module_name = spec["post_freeze_target"]["local_import_module"]
    target_source = (ROOT / "src" / Path(*module_name.split("."))).with_suffix(".py")
    source_hash = _file_hash(target_source)
    if source_hash != spec["post_freeze_target"]["target_module_source_sha256"]:
        raise SingleMinusCurrentFormulaError("isolated BDK Eq. (4) target source changed")
    target_module = importlib.import_module(module_name)
    targets = [target_module.evaluate_single_minus_bdk_target(payload) for payload in point_payloads]
    predicted = prediction["payload"]["point_predictions"]
    comparisons = []
    for index, (prediction_record, target_record) in enumerate(zip(predicted, targets)):
        if prediction_record["point_id"] != target_record["point_id"]:
            raise SingleMinusCurrentFormulaError("prediction/target point order mismatch")
        residual = (prediction_record["normalized_finite_value_mod_prime"] - target_record["normalized_target_mod_prime"]) % prediction_record["prime"]
        role = "direct_post_freeze_comparison" if prediction_record["point_id"] in DIRECT_POINT_IDS else "sealed_pointwise_holdout"
        record = {
            "point_index": index,
            "point_id": prediction_record["point_id"],
            "seed": target_record["seed"],
            "parity_sheet": target_record["parity_sheet"],
            "role": role,
            "prediction_mod_prime": prediction_record["normalized_finite_value_mod_prime"],
            "target_mod_prime": target_record["normalized_target_mod_prime"],
            "residual_mod_prime": residual,
            "cyclic_audit_passed": target_record["cyclic_audit"]["passed"],
            "little_group_audit_passed": target_record["little_group_audit"]["passed"],
            "passed": residual == 0,
        }
        if residual:
            raise SingleMinusCurrentFormulaError(
                f"first BDK Eq. (4) mismatch at component {index} {record['point_id']}: residual={residual}"
            )
        comparisons.append(record)
    return {
        "schema_version": 1,
        "prediction_content_sha256_frozen_before_target_import": prediction["content_hash"],
        "target_module": module_name,
        "target_module_source_sha256": source_hash,
        "source": targets[0]["source"],
        "point_targets": targets,
        "point_target_manifest_sha256": canonical_json_hash(targets),
        "comparisons": comparisons,
        "comparison_manifest_sha256": canonical_json_hash(comparisons),
        "exact_match_count": sum(record["passed"] for record in comparisons),
        "direct_comparison_count": sum(record["role"] == "direct_post_freeze_comparison" for record in comparisons),
        "sealed_pointwise_holdout_count": sum(record["role"] == "sealed_pointwise_holdout" for record in comparisons),
        "cyclic_check_count": sum(record["cyclic_audit"]["record_count"] for record in targets),
        "little_group_check_count": sum(record["little_group_audit"]["record_count"] for record in targets),
        "all_exact_comparisons_passed": True,
        "all_cyclic_audits_passed": True,
        "all_little_group_audits_passed": True,
        "read_order_contract_satisfied": True,
    }


def build_bundle_artifacts(spec_path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, dict[str, Any]]:
    artifacts = build_pre_target_artifacts(spec_path)
    spec = artifacts[STAGE_PATH]["payload"]["stage_spec"]
    point_manifest = read_artifact(_resolve(spec["upstream"]["helicity_point_manifest"]["path"]))
    prediction = artifacts[PREDICTION_PATH]
    target = make_artifact(
        artifact_type=TARGET_ARTIFACT_TYPE,
        spec_hash=prediction["spec_hash"],
        payload=_target_and_comparison(spec, prediction, point_manifest["payload"]["points"]),
        upstream_hashes=[prediction["content_hash"]],
    )
    family = artifacts[FAMILY_PATH]
    family_audit = family["payload"]["aggregate_exact_audit"]
    certificate = make_artifact(
        artifact_type=CERTIFICATE_ARTIFACT_TYPE,
        spec_hash=prediction["spec_hash"],
        payload={
            "schema_version": 1,
            "stage_id": spec["stage_id"],
            "status": AUTHORIZED_STATUS,
            "family_content_sha256": family["content_hash"],
            "prediction_content_sha256": prediction["content_hash"],
            "target_content_sha256": target["content_hash"],
            "point_count": 10,
            "graph_holdout_check_count": family_audit["graph_holdout_check_count"],
            "regular_source_holdout_check_count": family_audit["regular_source_holdout_check_count"],
            "external_residue_holdout_check_count": family_audit["external_residue_holdout_check_count"],
            "tree_zero_check_count": artifacts[INPUT_PATH]["payload"]["single_minus_tree_zero_reaudit"]["check_count"],
            "tree_ward_check_count": artifacts[INPUT_PATH]["payload"]["single_minus_tree_zero_reaudit"]["ward_check_count"],
            "exact_target_match_count": target["payload"]["exact_match_count"],
            "sealed_pointwise_holdout_count": target["payload"]["sealed_pointwise_holdout_count"],
            "cyclic_check_count": target["payload"]["cyclic_check_count"],
            "little_group_check_count": target["payload"]["little_group_check_count"],
            "all_pole_and_formal_log_residuals_zero": True,
            "all_p5_valuations_at_least_one": True,
            "authorization": {
                "ten_point_current_formula_verified": True,
                "single_minus_finite_pointwise_target_verified": True,
                "bounded_function_reconstruction_complete": False,
                "path_B_complete": False,
                "gate1_complete": False,
            },
            "claim_boundary": spec["claim_boundary"],
        },
        upstream_hashes=[target["content_hash"]],
    )
    artifacts[TARGET_PATH] = target
    artifacts[CERTIFICATE_PATH] = certificate
    return artifacts


def build_bundle(spec_path: str | Path = DEFAULT_SPEC_PATH) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    artifacts = build_bundle_artifacts(spec_path)
    certificate = artifacts[CERTIFICATE_PATH]
    manifest = make_bundle_manifest(
        artifacts,
        spec_hash=certificate["spec_hash"],
        root_hashes=[certificate["content_hash"]],
        metadata={"stage_id": "5pt-single-minus-ten-point-current-formula-v1"},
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


def _semantic_verify(artifacts: Mapping[str, Mapping[str, Any]], spec: Mapping[str, Any]) -> None:
    types = {
        STAGE_PATH: STAGE_ARTIFACT_TYPE,
        INPUT_PATH: INPUT_ARTIFACT_TYPE,
        FAMILY_PATH: FAMILY_ARTIFACT_TYPE,
        PREDICTION_PATH: PREDICTION_ARTIFACT_TYPE,
        TARGET_PATH: TARGET_ARTIFACT_TYPE,
        CERTIFICATE_PATH: CERTIFICATE_ARTIFACT_TYPE,
    }
    for path, artifact_type in types.items():
        verify_artifact(artifacts[path])
        if artifacts[path]["artifact_type"] != artifact_type:
            raise SingleMinusCurrentFormulaError(f"wrong artifact type at {path}")
    if artifacts[STAGE_PATH]["payload"]["stage_spec"] != spec:
        raise SingleMinusCurrentFormulaError("bundled StageSpec differs from source truth")
    family = artifacts[FAMILY_PATH]["payload"]
    if family.get("point_count") != 10 or family.get("aggregate_exact_audit") != {
        "graph_holdout_check_count": 1120,
        "regular_source_holdout_check_count": 9440,
        "external_residue_holdout_check_count": 12600,
        "all_holdouts_passed": True,
        "all_points_have_472_source_union": True,
        "all_points_have_56_31_25_graph_partition": True,
    }:
        raise SingleMinusCurrentFormulaError("affine family aggregate audit changed")
    for point in family.get("point_families", []):
        if point["graph_accounting"]["nonzero_color_graphs"] != 56 or point["graph_accounting"]["regular_graphs"] != 31 or point["graph_accounting"]["external_bubble_1PR_graphs"] != 25 or point["regular_source_affine_family"]["union_count"] != 472:
            raise SingleMinusCurrentFormulaError("point graph/source accounting changed")
        if len(point["direct_unseen_u_holdouts"]) != 2 or any(record["passed"] is not True for record in point["direct_unseen_u_holdouts"]):
            raise SingleMinusCurrentFormulaError("direct u holdout evidence changed")
    prediction = artifacts[PREDICTION_PATH]["payload"]
    if prediction.get("status") != PRETARGET_STATUS:
        raise SingleMinusCurrentFormulaError("pre-target prediction status was promoted")
    if prediction.get("claim_boundary") != {
        "ten_point_current_formula_prediction_frozen": True,
        "single_minus_finite_pointwise_target_verified": False,
        "bounded_function_reconstruction_complete": False,
        "general_ansatz_complete": False,
        "path_B_complete": False,
        "gate1a_complete": False,
        "gate1b_complete": False,
        "gate1_complete": False,
    }:
        raise SingleMinusCurrentFormulaError("pre-target prediction claim boundary was promoted")
    if prediction.get("point_count") != 10 or prediction["aggregate_laurent_audit"]["all_poles_and_five_logs_zero"] is not True or prediction["aggregate_laurent_audit"]["all_p5_valuations_at_least_one"] is not True:
        raise SingleMinusCurrentFormulaError("NLO Laurent audit changed")
    target = artifacts[TARGET_PATH]["payload"]
    if target.get("prediction_content_sha256_frozen_before_target_import") != artifacts[PREDICTION_PATH]["content_hash"] or target.get("read_order_contract_satisfied") is not True:
        raise SingleMinusCurrentFormulaError("target read-order boundary changed")
    if target.get("exact_match_count") != 10 or target.get("sealed_pointwise_holdout_count") != 4 or target.get("cyclic_check_count") != 50 or target.get("little_group_check_count") != 50:
        raise SingleMinusCurrentFormulaError("target comparison/audit count changed")
    if any(record["residual_mod_prime"] != 0 or record["passed"] is not True for record in target.get("comparisons", [])):
        raise SingleMinusCurrentFormulaError("a stored target comparison is nonzero")
    certificate = artifacts[CERTIFICATE_PATH]["payload"]
    if certificate.get("status") != AUTHORIZED_STATUS or certificate.get("claim_boundary") != spec["claim_boundary"]:
        raise SingleMinusCurrentFormulaError("certificate status or scope changed")
    if certificate.get("authorization") != {
        "ten_point_current_formula_verified": True,
        "single_minus_finite_pointwise_target_verified": True,
        "bounded_function_reconstruction_complete": False,
        "path_B_complete": False,
        "gate1_complete": False,
    }:
        raise SingleMinusCurrentFormulaError("certificate promoted an unauthorized claim")


def verify_bundle(
    manifest_path: str | Path = DEFAULT_MANIFEST_PATH,
    *,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    strict_regeneration: bool = True,
) -> SingleMinusCurrentFormulaVerification:
    paths = (STAGE_PATH, INPUT_PATH, FAMILY_PATH, PREDICTION_PATH, TARGET_PATH, CERTIFICATE_PATH)
    root = Path(artifact_root)
    actual = {path: read_artifact(root / path) for path in paths}
    manifest = read_artifact(manifest_path)
    verify_bundle_manifest(manifest, actual)
    spec = load_stage_spec(spec_path)
    _semantic_verify(actual, spec)
    if strict_regeneration:
        expected, expected_manifest = build_bundle(spec_path)
        if canonical_json_bytes(manifest) != canonical_json_bytes(expected_manifest):
            raise SingleMinusCurrentFormulaError("manifest differs from strict regeneration")
        for path, artifact in expected.items():
            if canonical_json_bytes(actual[path]) != canonical_json_bytes(artifact):
                raise SingleMinusCurrentFormulaError(f"{path} differs from strict regeneration")
    certificate = actual[CERTIFICATE_PATH]["payload"]
    return SingleMinusCurrentFormulaVerification(
        manifest_hash=manifest["content_hash"],
        certificate_hash=actual[CERTIFICATE_PATH]["content_hash"],
        spec_hash=actual[CERTIFICATE_PATH]["spec_hash"],
        family_hash=actual[FAMILY_PATH]["content_hash"],
        prediction_hash=actual[PREDICTION_PATH]["content_hash"],
        target_hash=actual[TARGET_PATH]["content_hash"],
        point_count=certificate["point_count"],
        graph_holdout_count=certificate["graph_holdout_check_count"],
        source_holdout_count=certificate["regular_source_holdout_check_count"],
        exact_target_match_count=certificate["exact_target_match_count"],
        sealed_holdout_count=certificate["sealed_pointwise_holdout_count"],
        status=certificate["status"],
        function_reconstruction_complete=certificate["authorization"]["bounded_function_reconstruction_complete"],
        gate1_complete=certificate["authorization"]["gate1_complete"],
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    generate = subparsers.add_parser("generate")
    generate.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST_PATH)
    generate.add_argument("--artifact-root", type=Path, default=DEFAULT_ARTIFACT_ROOT)
    generate.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    verify = subparsers.add_parser("verify")
    verify.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST_PATH)
    verify.add_argument("--artifact-root", type=Path, default=DEFAULT_ARTIFACT_ROOT)
    verify.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    verify.add_argument("--no-regenerate", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "generate":
        print(write_bundle(args.manifest, artifact_root=args.artifact_root, spec_path=args.spec))
    else:
        result = verify_bundle(args.manifest, artifact_root=args.artifact_root, spec_path=args.spec, strict_regeneration=not args.no_regenerate)
        print(json.dumps(result.__dict__, sort_keys=True))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())


__all__ = [
    "AUTHORIZED_STATUS",
    "CERTIFICATE_PATH",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_MANIFEST_PATH",
    "DEFAULT_SPEC_PATH",
    "FAMILY_PATH",
    "INPUT_PATH",
    "PREDICTION_PATH",
    "STAGE_PATH",
    "TARGET_PATH",
    "SingleMinusCurrentFormulaError",
    "SingleMinusCurrentFormulaVerification",
    "build_bundle",
    "build_bundle_artifacts",
    "build_pre_target_artifacts",
    "load_stage_spec",
    "stage_spec_hash",
    "validate_stage_spec",
    "verify_bundle",
    "write_bundle",
]
