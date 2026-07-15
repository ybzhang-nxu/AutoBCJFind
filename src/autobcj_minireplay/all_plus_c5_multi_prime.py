"""Multi-prime Q lift of the PT-stripped all-plus C5 reconstruction.

Three fixed reconstruction primes determine a bounded rational coefficient
vector by CRT and extended-Euclidean reconstruction.  Two disjoint validation
primes never enter that solve.  Every new prime is rebuilt from exact spinor
kinematics through affine ``u=0,1`` construction, direct ``u=2,6`` holdouts,
symbolic Kira specialization, and formal Laurent assembly.

Known-answer access is confined to the final post-audit node via a local
import.  The result is scoped to the explicitly bounded four-column function
class; it is not a general locality or no-denominator theorem.
"""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
import json
import multiprocessing
import os
from pathlib import Path
from typing import Any, Mapping, Sequence

import sympy as sp
import yaml

from . import amplitude_profile_integrand_family as affine
from . import helicity_kinematics as hk
from .all_plus_c5_reconstruction import (
    BASIS_ORDER,
    _determinant_mod,
    _rank_rref,
)
from .all_plus_nlo_smoke import predict_regular_nlo_points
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
from .graph_color_registry import (
    build_graph_color_registry,
    graph_color_spec_hash,
    load_graph_color_spec,
    verify_graph_color_registry,
)
from .rational_reconstruction import (
    chinese_remainder,
    rational_mod,
    rational_reconstruct,
)
from .source_compatibility import frozen_source_sha256
from .stage04i.explicit_tree import T2_BACKEND_ID, explicit_tree_amplitude
from .symbolic_dynamic_kira_reduction import (
    specialize_and_reweight_symbolic_inventory,
)


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/all_plus_c5_multi_prime_q_lift_5pt.yaml"
DEFAULT_ARTIFACT_ROOT = ROOT / "artifacts"
DEFAULT_MANIFEST_PATH = (
    DEFAULT_ARTIFACT_ROOT / "all_plus_c5_multi_prime_q_lift_bundle.json"
)

STAGE_PATH = "all-plus-c5-multi-prime/dag/stage_spec.json"
INPUT_EVIDENCE_PATH = "all-plus-c5-multi-prime/dag/input_evidence.json"
POINT_AUDIT_PATH = "all-plus-c5-multi-prime/dag/generated_point_audit.json"
AFFINE_COMMITMENT_PATH = (
    "all-plus-c5-multi-prime/dag/generated_affine_family_commitment.json"
)
PREDICTION_PATH = "all-plus-c5-multi-prime/dag/five_prime_predictions.json"
TRAINING_PATH = "all-plus-c5-multi-prime/dag/reconstruction_training_solutions.json"
HOLDOUT_PATH = "all-plus-c5-multi-prime/dag/reconstruction_sealed_holdouts.json"
CRT_PATH = "all-plus-c5-multi-prime/dag/crt_q_lift.json"
VALIDATION_PATH = "all-plus-c5-multi-prime/dag/validation_prime_audit.json"
PRETARGET_CERTIFICATE_PATH = (
    "all-plus-c5-multi-prime/certificates/AllPlusC5MultiPrimePreTargetCertificate.json"
)
POST_AUDIT_PATH = "all-plus-c5-multi-prime/dag/new_point_post_audit_target.json"
FINAL_CERTIFICATE_PATH = (
    "all-plus-c5-multi-prime/certificates/AllPlusC5MultiPrimeFinalCertificate.json"
)

STAGE_ARTIFACT_TYPE = "AllPlusC5MultiPrimeStageSpec"
INPUT_ARTIFACT_TYPE = "AllPlusC5MultiPrimeInputEvidence"
POINT_ARTIFACT_TYPE = "AllPlusC5GeneratedPointAudit"
AFFINE_ARTIFACT_TYPE = "AllPlusC5GeneratedAffineFamilyCommitment"
PREDICTION_ARTIFACT_TYPE = "AllPlusC5FivePrimePredictionCommitment"
TRAINING_ARTIFACT_TYPE = "AllPlusC5ReconstructionTrainingSolutions"
HOLDOUT_ARTIFACT_TYPE = "AllPlusC5ReconstructionSealedHoldouts"
CRT_ARTIFACT_TYPE = "AllPlusC5CRTQLift"
VALIDATION_ARTIFACT_TYPE = "AllPlusC5ValidationPrimeAudit"
PRETARGET_ARTIFACT_TYPE = "AllPlusC5MultiPrimePreTargetCertificate"
POST_AUDIT_ARTIFACT_TYPE = "AllPlusC5NewPointPostAuditTarget"
FINAL_ARTIFACT_TYPE = "AllPlusC5MultiPrimeFinalCertificate"

PRETARGET_STATUS = "ALL_PLUS_C5_MULTI_PRIME_Q_LIFT_VALIDATED_TARGET_UNREAD"
AUTHORIZED_STATUS = (
    "ALL_PLUS_C5_MULTI_PRIME_Q_LIFT_VERIFIED_WITHIN_DECLARED_BOUNDED_FUNCTION_CLASS"
)
RECONSTRUCTION_PRIMES = (1_000_033, 1_000_121, 1_100_009)
VALIDATION_PRIMES = (2_000_081, 3_000_017)
GENERATED_PRIMES = RECONSTRUCTION_PRIMES[1:] + VALIDATION_PRIMES
ALL_PRIMES = RECONSTRUCTION_PRIMES + VALIDATION_PRIMES
SEEDS = (3101, 3253, 3469, 3671, 3907)
INVARIANTS = ("s12", "s23", "s34", "s45", "s51")
U_VALUES = (0, 1, 2, 6)
MAX_WORKERS = 64
BOUND_A = 1_000_000
BOUND_B = 1_000_000


class AllPlusC5MultiPrimeError(ValueError):
    """Raised for fixed-prime obstruction, stale inputs, or failed Q lift."""


@dataclass(frozen=True)
class AllPlusC5MultiPrimeVerification:
    manifest_hash: str
    final_certificate_hash: str
    pretarget_certificate_hash: str
    prediction_hash: str
    CRT_hash: str
    validation_hash: str
    post_audit_hash: str
    spec_hash: str
    CRT_modulus: int
    Q_coefficients: tuple[str, ...]
    reconstruction_holdout_residual_count: int
    validation_residual_count: int
    post_audit_residual_count: int
    status: str
    gate1a_within_class: bool
    global_gate1a_complete: bool
    gate1_complete: bool


def _plain(value: Any) -> Any:
    return json.loads(canonical_json_bytes(value).decode("utf-8"))


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise AllPlusC5MultiPrimeError(
            f"{label} schema mismatch: missing={missing}, extra={extra}"
        )


def _sha256_file(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    _exact_keys(
        spec,
        {
            "schema_version",
            "stage_id",
            "upstream",
            "prime_plan",
            "parallel_execution",
            "kinematic_and_affine_contract",
            "per_prime_reconstruction",
            "Q_lift_contract",
            "bounded_function_class",
            "post_audit_policy",
            "claim_boundary",
            "artifact_chain",
        },
        "AllPlusC5MultiPrimeStageSpec",
    )
    if spec["schema_version"] != 1 or spec["stage_id"] != (
        "5pt-all-plus-c5-multi-prime-Q-lift-v1"
    ):
        raise AllPlusC5MultiPrimeError("unsupported multi-prime StageSpec")
    upstream = spec["upstream"]
    expected_upstream = {
        "single_prime_C5_certificate",
        "path_B_10pt_certificate",
        "symbolic_reduction_table",
        "symbolic_reduction_certificate",
        "symbolic_reduction_manifest",
        "graph_color_assembly",
        "shifted_pentagon_theorem",
        "scalar_toolchain",
        "all_plus_target_anchor",
        "conventions",
        "graph_registry",
        "live_source_modules",
    }
    if not isinstance(upstream, Mapping):
        raise AllPlusC5MultiPrimeError("upstream must be a mapping")
    _exact_keys(upstream, expected_upstream, "upstream")
    pins = {
        "single_prime_C5_certificate": "83a747bcc76d5ad147539aa2f8d133cce2fddb6055cfed22cfd7f5f19abe6a6c",
        "path_B_10pt_certificate": "765396224af0689abac13d8ca0eeb59cec3623486416f618ebd459ec221d9ec3",
        "symbolic_reduction_table": "5b7ce38dd7cafceb6f1d96605ccca0b7509019dcb87239f65fb56d5e3b628951",
        "symbolic_reduction_certificate": "b0e1da15e52cf19e58ca0c2415ad2b10745b0cc6947bb8b8b7ac1e02637a4c1c",
        "symbolic_reduction_manifest": "7cbd306025e28b93d34fc883450f00e552170095533024a797cedff9130457bf",
        "graph_color_assembly": "63c460900b7fa417c3c07c3c4eb748b5b29ebe818225cd91f34a94bda428b5a1",
        "shifted_pentagon_theorem": "ed71ad19b09450f33f6c09ef3181b309d8a3f2e87776323637b7603eff12a554",
        "scalar_toolchain": "e05b3dc05cfba9f299d0b78dd5e597d30da70ca2d4f9ac2e2065924b9e7ec606",
        "all_plus_target_anchor": "5c55f2a05267af9fb4a6660f34e5bec8fa3cd9cbc1566bbd023c4dc7286a703e",
    }
    for label, expected_hash in pins.items():
        record = upstream[label]
        if not isinstance(record, Mapping) or set(record) != {
            "path",
            "artifact_type",
            "spec_sha256",
            "content_sha256",
        }:
            raise AllPlusC5MultiPrimeError(f"upstream.{label} schema changed")
        if record["content_sha256"] != expected_hash:
            raise AllPlusC5MultiPrimeError(f"upstream.{label} content pin changed")
    if dict(upstream["conventions"]) != {
        "path": "specs/conventions_5pt.yaml",
        "canonical_sha256": "0717c04379ae9013feded17b5e462fd25debef52d2b36d521238c619b924424f",
    }:
        raise AllPlusC5MultiPrimeError("convention pin changed")
    if dict(upstream["graph_registry"]) != {
        "spec_path": "specs/graph_color_registry_5pt.yaml",
        "spec_sha256": "1996003f1946605b991db136c6d7e4f1f9ad6cacb4fcdee75b6ef6c41ed8d217",
        "registry_sha256": "53952a1c42be539dfb90fee221d059dfb198fea543f8a03ca7b3ac3166883066",
    }:
        raise AllPlusC5MultiPrimeError("graph registry pin changed")
    modules = upstream["live_source_modules"]
    if set(modules) != {
        "helicity_kinematics_sha256",
        "amplitude_profile_worker_sha256",
        "symbolic_reweight_sha256",
        "NLO_smoke_API_sha256",
        "post_audit_target_module_sha256",
    }:
        raise AllPlusC5MultiPrimeError("source module registry changed")

    prime_plan = spec["prime_plan"]
    if (
        tuple(prime_plan.get("reconstruction_primes", ())) != RECONSTRUCTION_PRIMES
        or tuple(prime_plan.get("validation_primes", ())) != VALIDATION_PRIMES
        or tuple(prime_plan.get("generated_primes", ())) != GENERATED_PRIMES
        or prime_plan.get("reused_single_prime") != RECONSTRUCTION_PRIMES[0]
        or tuple(prime_plan.get("base_seeds", ())) != SEEDS
        or prime_plan.get("parity_sheets") != ["positive", "negative"]
        or prime_plan.get("max_attempts_per_seed") != 512
        or prime_plan["bad_prime_policy"]["fixed_list_no_replacement"] is not True
        or prime_plan["bad_prime_policy"]["silent_skip_or_substitution"] is not False
    ):
        raise AllPlusC5MultiPrimeError("fixed-prime plan changed")
    parallel = spec["parallel_execution"]
    if (
        parallel.get("maximum_physical_workers") != MAX_WORKERS
        or tuple(parallel.get("affine_u_values", ())) != U_VALUES
        or parallel.get("oversubscription_beyond_physical_worker_cap") is not False
    ):
        raise AllPlusC5MultiPrimeError("parallel worker contract changed")
    affine_contract = spec["kinematic_and_affine_contract"]
    if (
        affine_contract.get("point_count_per_prime") != 10
        or affine_contract.get("helicities") != [1, 1, 1, 1, 1]
        or affine_contract.get("affine_construction_u") != [0, 1]
        or affine_contract.get("direct_holdout_u") != [2, 6]
        or affine_contract.get("required_graph_count") != 56
        or affine_contract.get("required_regular_graph_count") != 31
        or affine_contract.get("required_external_graph_count") != 25
        or affine_contract.get("required_source_union_count") != 472
        or affine_contract.get("known_answer_consumed_by_workers") is not False
    ):
        raise AllPlusC5MultiPrimeError("kinematic/affine contract changed")
    reconstruction = spec["per_prime_reconstruction"]
    if (
        tuple(reconstruction.get("basis_order", ())) != BASIS_ORDER
        or reconstruction.get("training_seeds") != [3101, 3253, 3469]
        or reconstruction.get("sealed_holdout_seeds") != [3671, 3907]
        or reconstruction.get("required_training_rank") != 4
        or reconstruction.get("required_training_nullity") != 0
        or reconstruction.get("holdout_values_visible_to_solver") is not False
    ):
        raise AllPlusC5MultiPrimeError("per-prime reconstruction contract changed")
    lift = spec["Q_lift_contract"]
    if (
        tuple(lift.get("CRT_prime_order", ())) != RECONSTRUCTION_PRIMES
        or lift.get("coefficient_count") != 4
        or lift.get("numerator_bound_A") != BOUND_A
        or lift.get("denominator_bound_B") != BOUND_B
        or lift.get("require_2AB_less_than_CRT_modulus") is not True
        or lift.get("validation_primes_participate_in_CRT_or_solve") is not False
        or lift.get("all_prediction_and_validation_commitments_frozen_before_CRT")
        is not True
    ):
        raise AllPlusC5MultiPrimeError("Q-lift contract changed")
    bounded = spec["bounded_function_class"]
    if (
        bounded.get("class_id")
        != "C5_dimension_four_PT_stripped_no_extra_Mandelstam_denominator_bound_1e6"
        or bounded.get("role") != "predeclared_Gate_test_function_class"
        or bounded.get("assumptions_promoted_to_general_locality_theorem") is not False
        or len(bounded.get("assumptions", ())) != 5
    ):
        raise AllPlusC5MultiPrimeError("bounded function class changed")
    post = spec["post_audit_policy"]
    if (
        post.get("import_target_function") != "local_import_only_after_pre_target_certificate"
        or post.get("function") != "all_plus_benchmark.all_plus_target"
        or post.get("compare_generated_new_points_only") is not True
        or post.get("generated_point_count") != 40
        or post.get("target_used_for_prediction_reconstruction_CRT_or_validation")
        is not False
    ):
        raise AllPlusC5MultiPrimeError("post-audit policy changed")
    boundary = spec["claim_boundary"]
    true_keys = {
        "five_prime_prediction_commitments_complete",
        "three_prime_CRT_Q_lift_complete",
        "two_independent_validation_primes_complete",
        "new_point_post_audit_target_residuals_zero",
        "path_B_10pt_anchor_bound",
        "single_prime_C5_anchor_bound",
        "gate1a_criteria_satisfied_within_declared_bounded_class",
    }
    false_keys = {
        "no_extra_denominator_assumption_proved_generally",
        "general_locality_theorem",
        "unbounded_Q_function_class_complete",
        "global_unconditional_gate1a_complete",
        "gate1_complete",
    }
    if (
        boundary.get("authorized_status") != AUTHORIZED_STATUS
        or any(boundary.get(key) is not True for key in true_keys)
        or any(boundary.get(key) is not False for key in false_keys)
        or set(boundary) != {"authorized_status", *true_keys, *false_keys}
    ):
        raise AllPlusC5MultiPrimeError("claim boundary changed")
    expected_chain = [
        STAGE_ARTIFACT_TYPE,
        INPUT_ARTIFACT_TYPE,
        POINT_ARTIFACT_TYPE,
        AFFINE_ARTIFACT_TYPE,
        PREDICTION_ARTIFACT_TYPE,
        TRAINING_ARTIFACT_TYPE,
        HOLDOUT_ARTIFACT_TYPE,
        CRT_ARTIFACT_TYPE,
        VALIDATION_ARTIFACT_TYPE,
        PRETARGET_ARTIFACT_TYPE,
        POST_AUDIT_ARTIFACT_TYPE,
        FINAL_ARTIFACT_TYPE,
    ]
    if list(spec["artifact_chain"]) != expected_chain:
        raise AllPlusC5MultiPrimeError("artifact chain changed")


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    try:
        parsed = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise AllPlusC5MultiPrimeError(f"cannot load multi-prime StageSpec: {exc}") from exc
    if not isinstance(parsed, Mapping):
        raise AllPlusC5MultiPrimeError("multi-prime StageSpec must be a mapping")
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
        raise AllPlusC5MultiPrimeError(f"path escapes repository: {path}") from exc
    return candidate


def _read_pinned_artifact(record: Mapping[str, Any]) -> dict[str, Any]:
    artifact = read_artifact(
        _resolve(str(record["path"])),
        expected_content_hash=str(record["content_sha256"]),
    )
    if artifact["artifact_type"] != record["artifact_type"]:
        raise AllPlusC5MultiPrimeError(f"wrong artifact type at {record['path']}")
    if artifact["spec_hash"] != record["spec_sha256"]:
        raise AllPlusC5MultiPrimeError(f"wrong spec hash at {record['path']}")
    return artifact


def _physical_worker_count(task_count: int) -> int:
    """Use physical cores when discoverable, with the frozen hard cap of 64."""

    physical: int | None = None
    try:
        import psutil  # type: ignore[import-not-found]

        physical = psutil.cpu_count(logical=False)
    except ImportError:
        physical = None
    if not physical:
        try:
            physical = len(os.sched_getaffinity(0))
        except AttributeError:  # pragma: no cover - non-POSIX fallback
            physical = os.cpu_count() or 1
    return max(1, min(task_count, int(physical), MAX_WORKERS))


def _point_from_payload(payload: Mapping[str, Any]) -> hk.SpinorPoint:
    return hk.SpinorPoint(
        prime=payload["prime"],
        square_root_two=payload["square_root_two"],
        imaginary_unit=payload["imaginary_unit"],
        seed=payload["seed"],
        attempt=payload["attempt"],
        parity_sheet=payload["parity_sheet"],
        lambdas=tuple(tuple(value) for value in payload["lambdas"]),
        tilde_lambdas=tuple(tuple(value) for value in payload["tilde_lambdas"]),
    )


def _load_inputs(spec: Mapping[str, Any]) -> dict[str, Any]:
    """Validate every upstream while keeping the known-answer function unread."""

    upstream = spec["upstream"]
    artifact_labels = (
        "single_prime_C5_certificate",
        "path_B_10pt_certificate",
        "symbolic_reduction_table",
        "symbolic_reduction_certificate",
        "graph_color_assembly",
        "shifted_pentagon_theorem",
        "scalar_toolchain",
    )
    artifacts = {
        label: _read_pinned_artifact(upstream[label]) for label in artifact_labels
    }
    symbolic_manifest_path = _resolve(upstream["symbolic_reduction_manifest"]["path"])
    symbolic_manifest = read_artifact(
        symbolic_manifest_path,
        expected_content_hash=upstream["symbolic_reduction_manifest"][
            "content_sha256"
        ],
    )
    if (
        symbolic_manifest["artifact_type"]
        != upstream["symbolic_reduction_manifest"]["artifact_type"]
        or symbolic_manifest["spec_hash"]
        != upstream["symbolic_reduction_manifest"]["spec_sha256"]
    ):
        raise AllPlusC5MultiPrimeError("symbolic bundle manifest pin changed")
    verify_bundle_manifest(
        symbolic_manifest_path, bundle_root=symbolic_manifest_path.parent
    )

    c5 = artifacts["single_prime_C5_certificate"]
    path_b = artifacts["path_B_10pt_certificate"]
    if c5["payload"]["status"] != (
        "ALL_PLUS_TEN_POINT_C5_GF_RECONSTRUCTION_HOLDOUT_TARGET_VERIFIED"
    ):
        raise AllPlusC5MultiPrimeError("single-prime C5 anchor status changed")
    if path_b["payload"]["status"] != (
        "PATH_A_B_AGREE_REGULAR_IBP_QUOTIENT_EXTERNAL_GRAPH_BUBBLE_BLOCKED"
    ):
        raise AllPlusC5MultiPrimeError("Path-B ten-point anchor status changed")
    c5_lineage = c5["payload"]["lineage"]
    c5_root = _resolve("artifacts/all-plus-ten-point-c5-reconstruction")
    reused_prediction = read_artifact(
        c5_root / "dag/ten_point_prediction.json",
        expected_content_hash=c5_lineage["prediction_sha256"],
    )
    reused_reconstruction = read_artifact(
        c5_root / "dag/gf_reconstruction_solution.json",
        expected_content_hash=c5_lineage["reconstruction_sha256"],
    )
    reused_holdout = read_artifact(
        c5_root / "dag/sealed_holdout_audit.json",
        expected_content_hash=c5_lineage["sealed_holdout_sha256"],
    )
    if (
        reused_prediction["artifact_type"] != "AllPlusTenPointNLOPredictionCommitment"
        or reused_reconstruction["artifact_type"]
        != "AllPlusC5GFReconstructionSolution"
        or reused_holdout["artifact_type"] != "AllPlusC5SealedHoldoutAudit"
        or reused_reconstruction["payload"]["rank_certificate"]["rank"] != 4
        or reused_reconstruction["payload"]["rank_certificate"]["nullity"] != 0
        or reused_holdout["payload"]["all_residuals_zero"] is not True
    ):
        raise AllPlusC5MultiPrimeError("reused single-prime chain failed strict audit")

    table = artifacts["symbolic_reduction_table"]
    table_payload = table["payload"]
    table_certificate = artifacts["symbolic_reduction_certificate"]
    if (
        table_payload["status"] != "SYMBOLIC_SINGLE_KIRA_REDUCTION_TABLE_VERIFIED"
        or table_payload["source_coverage"]["source_count"] != 472
        or table_payload["reuse_boundary"][
            "arbitrary_generic_adjacent_invariant_specialization_supported"
        ]
        is not True
        or table_payload["coefficient_field"][
            "dimension_symbol_was_not_specialized"
        ]
        is not True
        or table_certificate["payload"]["table"]["content_sha256"]
        != table["content_hash"]
    ):
        raise AllPlusC5MultiPrimeError("symbolic reduction evidence changed")
    theorem = artifacts["shifted_pentagon_theorem"]["payload"]
    scalar = artifacts["scalar_toolchain"]["payload"]
    if (
        theorem["status"] != "CONDITIONAL_THEOREM_VERIFIED"
        or theorem["theorem"]["shifted_integral_holomorphic_at_epsilon_zero"]
        is not True
        or theorem["exact_basis_boundary"]["P5_Dplus2_retained_exact"] is not True
        or theorem["default_actual_coefficient_assessment"]["omission_authorized"]
        is not False
        or scalar["status"]
        != "SCALAR_BUBBLE_TRIANGLE_BOX_EVALUATOR_DEPLOYED"
        or scalar["normalization"]["normalization_id"]
        != "qcdloop_native_rGamma_divided"
    ):
        raise AllPlusC5MultiPrimeError("integral evaluation boundary changed")

    convention_path = _resolve(upstream["conventions"]["path"])
    convention = load_convention_spec(convention_path)
    if convention_spec_hash(convention) != upstream["conventions"][
        "canonical_sha256"
    ]:
        raise AllPlusC5MultiPrimeError("live convention hash changed")
    registry_spec_path = _resolve(upstream["graph_registry"]["spec_path"])
    registry_spec = load_graph_color_spec(
        registry_spec_path, convention_path=convention_path
    )
    if graph_color_spec_hash(registry_spec) != upstream["graph_registry"][
        "spec_sha256"
    ]:
        raise AllPlusC5MultiPrimeError("graph registry StageSpec hash changed")
    registry = build_graph_color_registry(
        registry_spec_path, convention_path=convention_path
    )
    registry_verification = verify_graph_color_registry(
        registry, registry_spec_path, convention_path=convention_path
    )
    if registry_verification.registry_hash != upstream["graph_registry"][
        "registry_sha256"
    ]:
        raise AllPlusC5MultiPrimeError("live graph registry hash changed")

    module_paths = {
        "helicity_kinematics_sha256": ROOT
        / "src/autobcj_minireplay/helicity_kinematics.py",
        "amplitude_profile_worker_sha256": ROOT
        / "src/autobcj_minireplay/amplitude_profile_integrand_family.py",
        "symbolic_reweight_sha256": ROOT
        / "src/autobcj_minireplay/symbolic_dynamic_kira_reduction.py",
        "NLO_smoke_API_sha256": ROOT
        / "src/autobcj_minireplay/all_plus_nlo_smoke.py",
        "post_audit_target_module_sha256": ROOT
        / "src/autobcj_minireplay/all_plus_benchmark.py",
    }
    expected_live_hashes = upstream["live_source_modules"]
    compatibility_keys = {
        "helicity_kinematics_sha256",
        "amplitude_profile_worker_sha256",
    }
    live_hashes = {
        name: (
            frozen_source_sha256(path, expected_live_hashes[name])
            if name in compatibility_keys
            else _sha256_file(path)
        )
        for name, path in module_paths.items()
    }
    if live_hashes != expected_live_hashes:
        raise AllPlusC5MultiPrimeError(
            f"live source module pin changed: expected={expected_live_hashes}, "
            f"found={live_hashes}"
        )
    return {
        "artifacts": artifacts,
        "symbolic_manifest": symbolic_manifest,
        "symbolic_manifest_path": symbolic_manifest_path,
        "reused_prediction": reused_prediction,
        "reused_reconstruction": reused_reconstruction,
        "reused_holdout": reused_holdout,
        "convention": convention,
        "registry": registry,
        "registry_verification": registry_verification,
        "live_source_hashes": live_hashes,
    }


def _all_plus_tree_audit(point: hk.SpinorPoint) -> dict[str, Any]:
    reference_records = []
    amplitudes: list[int] = []
    all_ward: list[int] = []
    for offset in (1, 2):
        vectors = tuple(
            hk.helicity_polarization(point, leg, 1, (leg + offset) % 5)
            for leg in range(5)
        )
        amplitude = explicit_tree_amplitude(point.ops, point.momenta, vectors)
        ward = []
        for leg in range(5):
            replaced = list(vectors)
            replaced[leg] = point.momenta[leg]
            ward.append(
                explicit_tree_amplitude(
                    point.ops, point.momenta, tuple(replaced)
                )
            )
        reference_records.append(
            {
                "reference_offset": offset,
                "reference_legs": [((leg + offset) % 5) + 1 for leg in range(5)],
                "amplitude_mod_prime": amplitude,
                "ward_residuals_by_leg": ward,
                "passed": amplitude == 0 and all(value == 0 for value in ward),
            }
        )
        amplitudes.append(amplitude)
        all_ward.extend(ward)
    return {
        "backend_id": T2_BACKEND_ID,
        "helicities": [1, 1, 1, 1, 1],
        "reference_records": reference_records,
        "reference_independence_residual": (amplitudes[0] - amplitudes[1])
        % point.prime,
        "ward_check_count": len(all_ward),
        "passed": all(value == 0 for value in (*amplitudes, *all_ward)),
    }


def _generate_point_audit_payload(spec: Mapping[str, Any]) -> dict[str, Any]:
    profiles = []
    all_point_payloads = []
    for prime in GENERATED_PRIMES:
        if not sp.isprime(prime) or prime % 8 != 1:
            raise AllPlusC5MultiPrimeError(
                f"FIXED_PRIME_PROFILE_BLOCKER: {prime} is not prime and 1 mod 8"
            )
        sqrt2 = hk.canonical_modular_square_root(2, prime)
        imaginary = hk.canonical_modular_square_root(-1, prime)
        points: list[hk.SpinorPoint] = []
        records = []
        for seed in SEEDS:
            try:
                positive = hk.generate_spinor_point(
                    prime=prime,
                    square_root_two=sqrt2,
                    imaginary_unit=imaginary,
                    seed=seed,
                    max_attempts=spec["prime_plan"]["max_attempts_per_seed"],
                )
            except hk.HelicityKinematicsError as exc:
                raise AllPlusC5MultiPrimeError(
                    f"FIXED_PRIME_BAD_POINT_BLOCKER: prime={prime}, seed={seed}: {exc}"
                ) from exc
            points.extend((positive, hk.parity_conjugate(positive)))
        parity_audits = hk._parity_pair_audits(points)
        if any(record["passed"] is not True for record in parity_audits):
            raise AllPlusC5MultiPrimeError(
                f"FIXED_PRIME_BAD_POINT_BLOCKER: parity audit failed at {prime}"
            )
        for point in points:
            kinematic = hk._kinematic_audit(point)
            polarization = hk._polarization_audit(
                point,
                primary_offset=1,
                alternate_offset=2,
                little_group_scales=(2, 3, 5, 7, 11),
            )
            mhv_tree = hk._tree_audit_record(
                point,
                helicities=(-1, -1, 1, 1, 1),
                primary_offset=1,
                alternate_offset=2,
            )
            all_plus_tree = _all_plus_tree_audit(point)
            if not all(
                audit["passed"]
                for audit in (kinematic, polarization, mhv_tree, all_plus_tree)
            ):
                raise AllPlusC5MultiPrimeError(
                    "FIXED_PRIME_BAD_POINT_BLOCKER: complete point audit failed for "
                    f"prime={prime}, point={point.point_id}"
                )
            payload = point.as_payload()
            payload.update(
                {
                    "kinematic_audit": kinematic,
                    "polarization_audit": polarization,
                    "MHV_tree_audit": mhv_tree,
                    "all_plus_tree_audit": all_plus_tree,
                }
            )
            payload["audited_point_payload_sha256"] = canonical_json_hash(payload)
            records.append(payload)
            all_point_payloads.append(payload)
        profiles.append(
            {
                "prime": prime,
                "prime_mod_8": prime % 8,
                "square_root_two": sqrt2,
                "imaginary_unit": imaginary,
                "fixed_prime_no_substitution": True,
                "point_count": len(records),
                "points": records,
                "points_sha256": canonical_json_hash(records),
                "parity_pair_audits": parity_audits,
                "parity_pair_audits_sha256": canonical_json_hash(parity_audits),
                "all_audits_passed": True,
            }
        )
    if len(all_point_payloads) != 40:
        raise AllPlusC5MultiPrimeError("generated point count is not 40")
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "status": "FOUR_FIXED_PRIME_POINT_PROFILES_FULLY_AUDITED",
        "fixed_generated_primes": list(GENERATED_PRIMES),
        "seeds": list(SEEDS),
        "parity_order": ["positive", "negative"],
        "profile_count": 4,
        "point_count": 40,
        "profiles": profiles,
        "profiles_sha256": canonical_json_hash(profiles),
        "bad_prime_policy": spec["prime_plan"]["bad_prime_policy"],
        "silent_substitution_or_skip": False,
        "known_answer_consumed": False,
    }


_AFFINE_ASSEMBLY: Mapping[str, Any] | None = None
_AFFINE_REGISTRY: Mapping[str, Any] | None = None
_AFFINE_TARGET: Mapping[str, Any] | None = None


def _affine_snapshot_worker(
    task: tuple[dict[str, Any], int],
) -> dict[str, Any]:
    if _AFFINE_ASSEMBLY is None or _AFFINE_REGISTRY is None or _AFFINE_TARGET is None:
        raise AllPlusC5MultiPrimeError("affine fork worker globals were not initialized")
    point_payload, u = task
    return affine._compute_point_u_snapshot(
        (
            point_payload,
            u,
            dict(_AFFINE_TARGET),
            dict(_AFFINE_ASSEMBLY),
            dict(_AFFINE_REGISTRY),
        )
    )


def _compact_family(family: Mapping[str, Any]) -> dict[str, Any]:
    graphs = family["graph_numerator_families"]
    regular = family["regular_source_exponent_union"]
    external = family["external_leg_bubble_affine_residues"]
    holdouts = family["unseen_u_exact_holdouts"]
    graph_summaries = [
        {
            "graph_id": graph["graph_id"],
            "external_leg": graph["external_leg"],
            "source_status": graph["source_status"],
            "term_union_count": graph["numerator_affine_polynomial"][
                "term_union_count"
            ],
            "polynomial_family_sha256": graph["numerator_affine_polynomial"][
                "polynomial_family_sha256"
            ],
        }
        for graph in graphs
    ]
    compact = {
        "point_id": family["point_id"],
        "seed": family["seed"],
        "parity_sheet": family["parity_sheet"],
        "prime": family["prime"],
        "helicity_point_payload_sha256": family[
            "helicity_point_payload_sha256"
        ],
        "adjacent_dot_products_mod_prime": family[
            "adjacent_dot_products_mod_prime"
        ],
        "dimension_family": family["dimension_family"],
        "graph_accounting": family["graph_accounting"],
        "graph_numerator_summaries": graph_summaries,
        "graph_numerator_summaries_sha256": canonical_json_hash(graph_summaries),
        "regular_source_exponent_union": {
            key: regular[key]
            for key in (
                "union_definition",
                "coefficient_domain",
                "source_exponent_union_count",
                "union_exponents_a1_to_a5",
                "union_exponents_sha256",
                "nonzero_affine_coefficient_count",
                "identically_cancelled_after_graph_sum_count",
                "zero_at_u6_but_not_identically_zero_count",
                "nonzero_at_u6_count",
                "negative_exponent_union_count",
                "scaleless_union_count",
                "topology_counts",
                "inventory_sha256",
                "u2_FDH_materialization",
                "ibp_applied",
                "integration_applied",
            )
        },
        "external_leg_bubble_affine_residues": {
            "family_count": external["family_count"],
            "nonzero_affine_family_count": external[
                "nonzero_affine_family_count"
            ],
            "all_unresolved_factors_retained": external[
                "all_unresolved_factors_retained"
            ],
            "prescription_complete": external["prescription_complete"],
            "family_manifest_sha256": external["family_manifest_sha256"],
            "families": [
                {
                    "external_leg": record["external_leg"],
                    "graph_count": record["graph_count"],
                    "source_exponent_union_count": record[
                        "source_exponent_union_count"
                    ],
                    "residue_is_identically_zero": record[
                        "residue_is_identically_zero"
                    ],
                    "residue_family_sha256": record["residue_family_sha256"],
                }
                for record in external["families"]
            ],
        },
        "unseen_u_exact_holdouts": holdouts,
        "formula_lineage": family["formula_lineage"],
        "full_point_family_sha256": family["point_family_sha256"],
    }
    compact["compact_family_sha256"] = canonical_json_hash(compact)
    return compact


def _build_affine_families(
    point_audit_payload: Mapping[str, Any],
    assembly: Mapping[str, Any],
    registry: Mapping[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    global _AFFINE_ASSEMBLY, _AFFINE_REGISTRY, _AFFINE_TARGET
    points = [
        point
        for profile in point_audit_payload["profiles"]
        for point in profile["points"]
    ]
    target = {
        "helicities": [1, 1, 1, 1, 1],
        "reference_offset": 1,
        "canonical_word": [1, 2, 3, 4, 5],
        "emitted_ring_id": "R_12345",
    }
    mini_spec = {
        "target": target,
        "dimension_family": {
            "construction_u": [0, 1],
            "unseen_holdout_u": [2, 6],
        },
    }
    _AFFINE_ASSEMBLY = assembly
    _AFFINE_REGISTRY = registry
    _AFFINE_TARGET = target
    tasks = [(dict(point), u) for point in points for u in U_VALUES]
    worker_count = _physical_worker_count(len(tasks))
    compact_families: list[dict[str, Any]] = []
    try:
        context = multiprocessing.get_context("fork")
        with ProcessPoolExecutor(
            max_workers=worker_count, mp_context=context
        ) as executor:
            result_iterator = executor.map(_affine_snapshot_worker, tasks, chunksize=1)
            for point in points:
                snapshots = {u: next(result_iterator) for u in U_VALUES}
                family = affine._build_point_family(
                    point, snapshots, mini_spec, assembly
                )
                compact = _compact_family(family)
                accounting = compact["graph_accounting"]
                regular = compact["regular_source_exponent_union"]
                if (
                    accounting["nonzero_color_projection_graphs"] != 56
                    or accounting["regular_source_graphs"] != 31
                    or accounting["external_bubble_residue_graphs"] != 25
                    or regular["source_exponent_union_count"] != 472
                    or regular["u2_FDH_materialization"][
                        "nonzero_source_term_count"
                    ]
                    != 472
                    or compact["unseen_u_exact_holdouts"]["all_passed"] is not True
                ):
                    raise AllPlusC5MultiPrimeError(
                        f"affine family contract failed at prime={compact['prime']}, "
                        f"point={compact['point_id']}"
                    )
                compact_families.append(compact)
    finally:
        _AFFINE_ASSEMBLY = None
        _AFFINE_REGISTRY = None
        _AFFINE_TARGET = None
    if len(compact_families) != 40:
        raise AllPlusC5MultiPrimeError("affine family count is not 40")
    payload = {
        "schema_version": 1,
        "status": "FOUR_PRIME_AFFINE_U01_WITH_DIRECT_U2_U6_HOLDOUTS_VERIFIED",
        "task_shape": "one_point_one_u",
        "task_count": len(tasks),
        "maximum_physical_workers": MAX_WORKERS,
        "oversubscription_beyond_cap": False,
        "construction_u": [0, 1],
        "direct_holdout_u": [2, 6],
        "point_family_count": 40,
        "graph_checks_per_holdout": 56,
        "source_union_count_per_point": 472,
        "families": compact_families,
        "families_sha256": canonical_json_hash(compact_families),
        "all_holdouts_passed": True,
        "known_answer_consumed": False,
    }
    return compact_families, payload


def _symbolic_pair_prediction_worker(
    task: tuple[
        int,
        int,
        list[dict[str, Any]],
        int,
        str,
        str,
    ],
) -> dict[str, Any]:
    prime, seed, families, sqrt2, manifest_path, table_hash = task

    def provider(
        source_weights: Mapping[tuple[int, int, int, int, int], int],
        *,
        point: Mapping[str, Any],
        symbolic_table: Mapping[str, Any] | None,
    ) -> Mapping[str, Any]:
        if symbolic_table != {
            "content_sha256": table_hash,
            "artifact_type": "SymbolicDynamicKiraReductionTable",
        }:
            raise AllPlusC5MultiPrimeError("symbolic table marker changed in worker")
        invariants = {
            name: 2 * value % prime
            for name, value in zip(
                INVARIANTS, point["adjacent_dot_products_mod_prime"]
            )
        }
        result = specialize_and_reweight_symbolic_inventory(
            source_weights,
            invariants,
            prime,
            manifest_path=manifest_path,
            verify_raw_bundle=False,
        )
        if result["adjacent_invariants"] != invariants:
            raise AllPlusC5MultiPrimeError("symbolic worker specialized wrong invariants")
        return result

    predictions = predict_regular_nlo_points(
        families,
        reweight_provider=provider,
        symbolic_table={
            "content_sha256": table_hash,
            "artifact_type": "SymbolicDynamicKiraReductionTable",
        },
        square_root_two=sqrt2,
        normalization_exponent=5,
    )
    expected = [
        f"seed-{seed}-sheet-positive",
        f"seed-{seed}-sheet-negative",
    ]
    if [record["point_id"] for record in predictions] != expected:
        raise AllPlusC5MultiPrimeError("parity-pair prediction order changed")
    return {
        "prime": prime,
        "seed": seed,
        "predictions": predictions,
        "predictions_sha256": canonical_json_hash(predictions),
    }


def _kinematic_reconstruction_record(
    family: Mapping[str, Any],
    point_payload: Mapping[str, Any],
    prediction: Mapping[str, Any],
) -> dict[str, Any]:
    prime = family["prime"]
    if (
        prediction["prime"] != prime
        or prediction["point_id"] != family["point_id"]
        or family["helicity_point_payload_sha256"]
        != canonical_json_hash(dict(point_payload))
    ):
        raise AllPlusC5MultiPrimeError("point/family/prediction binding failed")
    point = _point_from_payload(point_payload)
    invariants = [
        2 * value % prime for value in family["adjacent_dot_products_mod_prime"]
    ]
    if prediction["adjacent_invariants_mod_prime"] != dict(
        zip(INVARIANTS, invariants)
    ):
        raise AllPlusC5MultiPrimeError("prediction used the wrong invariants")
    pt_denominator = 1
    for index in range(5):
        pt_denominator = (
            pt_denominator * hk.angle_bracket(point, index, (index + 1) % 5)
        ) % prime
    if pt_denominator == 0:
        raise AllPlusC5MultiPrimeError("Parke--Taylor denominator vanished")
    tr5_value = hk.tr5(point)
    if tr5_value != point_payload["kinematic_audit"]["levi_civita_tr5"]:
        raise AllPlusC5MultiPrimeError("tr5 changed after point commitment")
    basis = [
        sum(value * value for value in invariants) % prime,
        sum(invariants[i] * invariants[(i + 1) % 5] for i in range(5))
        % prime,
        sum(invariants[i] * invariants[(i + 2) % 5] for i in range(5))
        % prime,
        tr5_value,
    ]
    stripped = (
        prediction["normalized_finite_value_mod_prime"] * pt_denominator % prime
    )
    return {
        "point_id": family["point_id"],
        "prime": prime,
        "seed": family["seed"],
        "parity_sheet": family["parity_sheet"],
        "adjacent_invariants_mod_prime": dict(zip(INVARIANTS, invariants)),
        "tr5_mod_prime": tr5_value,
        "basis_order": list(BASIS_ORDER),
        "basis_row_mod_prime": basis,
        "basis_row_sha256": canonical_json_hash(basis),
        "PT_denominator_mod_prime": pt_denominator,
        "raw_finite_value_mod_prime": prediction["raw_finite_constant_mod_prime"],
        "normalized_finite_value_mod_prime": prediction[
            "normalized_finite_value_mod_prime"
        ],
        "PT_stripped_finite_value_mod_prime": stripped,
        "prediction_record_sha256": canonical_json_hash(dict(prediction)),
        "compact_family_sha256": family["compact_family_sha256"],
        "audited_point_payload_sha256": point_payload[
            "audited_point_payload_sha256"
        ],
    }


def _prediction_payload(
    spec: Mapping[str, Any],
    inputs: Mapping[str, Any],
    point_audit_payload: Mapping[str, Any],
    families: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    family_by_key = {
        (record["prime"], record["seed"], record["parity_sheet"]): record
        for record in families
    }
    point_by_key = {
        (point["prime"], point["seed"], point["parity_sheet"]): point
        for profile in point_audit_payload["profiles"]
        for point in profile["points"]
    }
    root_by_prime = {
        profile["prime"]: profile["square_root_two"]
        for profile in point_audit_payload["profiles"]
    }
    table = inputs["artifacts"]["symbolic_reduction_table"]
    tasks = []
    for prime in GENERATED_PRIMES:
        for seed in SEEDS:
            pair = [
                dict(family_by_key[(prime, seed, sheet)])
                for sheet in ("positive", "negative")
            ]
            tasks.append(
                (
                    prime,
                    seed,
                    pair,
                    root_by_prime[prime],
                    str(inputs["symbolic_manifest_path"]),
                    table["content_hash"],
                )
            )
    context = multiprocessing.get_context("fork")
    with ProcessPoolExecutor(
        max_workers=_physical_worker_count(len(tasks)), mp_context=context
    ) as executor:
        pair_results = list(
            executor.map(_symbolic_pair_prediction_worker, tasks, chunksize=1)
        )
    generated_groups = []
    for prime in GENERATED_PRIMES:
        predictions = [
            prediction
            for pair in pair_results
            if pair["prime"] == prime
            for prediction in pair["predictions"]
        ]
        reconstruction_records = []
        for prediction in predictions:
            key = (
                prime,
                int(prediction["point_id"].split("-")[1]),
                prediction["parity_sheet"],
            )
            reconstruction_records.append(
                _kinematic_reconstruction_record(
                    family_by_key[key], point_by_key[key], prediction
                )
            )
        generated_groups.append(
            {
                "prime": prime,
                "source": "new_four_prime_answer_blind_symbolic_reweight",
                "square_root_two": root_by_prime[prime],
                "point_count": 10,
                "point_predictions": predictions,
                "point_predictions_sha256": canonical_json_hash(predictions),
                "reconstruction_records": reconstruction_records,
                "reconstruction_records_sha256": canonical_json_hash(
                    reconstruction_records
                ),
            }
        )

    reused = inputs["reused_prediction"]["payload"]
    reused_group = {
        "prime": RECONSTRUCTION_PRIMES[0],
        "source": "reused_pinned_single_prime_C5_prediction_commitment",
        "square_root_two": reused["normalization"]["sqrt2_mod_prime"],
        "point_count": 10,
        "point_predictions": reused["point_predictions"],
        "point_predictions_sha256": reused["point_predictions_sha256"],
        "reconstruction_records": reused["reconstruction_records"],
        "reconstruction_records_sha256": reused[
            "reconstruction_records_sha256"
        ],
        "source_prediction_artifact_sha256": inputs["reused_prediction"][
            "content_hash"
        ],
    }
    groups_by_prime = {
        record["prime"]: record for record in (reused_group, *generated_groups)
    }
    groups = [groups_by_prime[prime] for prime in ALL_PRIMES]
    all_predictions = [
        prediction for group in groups for prediction in group["point_predictions"]
    ]
    if (
        len(all_predictions) != 50
        or any(
            record["total_epsilon_pole_residual_mod_prime"] != 0
            or any(record["formal_log_residuals_mod_prime"].values())
            or record["p5_conditional_scope"]["coefficient_expansion"][
                "epsilon_valuation"
            ]
            < 1
            for record in all_predictions
        )
    ):
        raise AllPlusC5MultiPrimeError("five-prime NLO pole/log/P5 audit failed")
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "status": "FIVE_PRIME_NLO_PREDICTION_AND_VALIDATION_COMMITMENTS_FROZEN",
        "prime_order": list(ALL_PRIMES),
        "reconstruction_primes": list(RECONSTRUCTION_PRIMES),
        "validation_primes": list(VALIDATION_PRIMES),
        "point_count": 50,
        "new_point_count": 40,
        "symbolic_pair_task_count": len(tasks),
        "symbolic_pair_task_shape": "one_prime_seed_parity_pair",
        "maximum_physical_workers": MAX_WORKERS,
        "symbolic_table_content_sha256": table["content_hash"],
        "prime_groups": groups,
        "prime_groups_sha256": canonical_json_hash(groups),
        "all_poles_zero": True,
        "all_formal_log_coefficients_zero": True,
        "all_p5_coefficients_epsilon_suppressed": True,
        "all_prediction_and_validation_commitments_frozen_before_CRT": True,
        "validation_primes_participated_in_solve": False,
        "known_answer_consumed": False,
    }


def _solve_training_system(
    prime: int, training_rows: Sequence[Mapping[str, Any]]
) -> dict[str, Any]:
    matrix = [list(record["basis_row_mod_prime"]) for record in training_rows]
    targets = [
        record["PT_stripped_finite_value_mod_prime"] for record in training_rows
    ]
    rank = _rank_rref(matrix, targets, prime=prime)
    if rank["rank"] != 4 or rank["nullity"] != 0 or rank["pivot_columns"] != [0, 1, 2, 3]:
        raise AllPlusC5MultiPrimeError(
            f"training system is not rank four at prime {prime}"
        )
    solution = [rank["rref"][index][-1] for index in range(4)]
    residuals = [
        (sum(left * right for left, right in zip(row, solution)) - target)
        % prime
        for row, target in zip(matrix, targets)
    ]
    if any(residuals):
        raise AllPlusC5MultiPrimeError(f"training residual is nonzero at {prime}")
    independent_rows = rank["pivot_source_rows"][:4]
    minor = [matrix[index] for index in independent_rows]
    determinant = _determinant_mod(minor, prime=prime)
    if determinant == 0:
        raise AllPlusC5MultiPrimeError(f"rank witness vanished at {prime}")
    return {
        "prime": prime,
        "field": f"GF({prime})",
        "basis_order": list(BASIS_ORDER),
        "training_point_ids": [record["point_id"] for record in training_rows],
        "training_rows": list(training_rows),
        "training_matrix_sha256": canonical_json_hash(matrix),
        "training_targets_sha256": canonical_json_hash(targets),
        "rank": rank["rank"],
        "nullity": rank["nullity"],
        "pivot_columns": rank["pivot_columns"],
        "pivot_source_rows": rank["pivot_source_rows"],
        "independent_source_rows": independent_rows,
        "nonzero_minor_determinant_mod_prime": determinant,
        "solution_mod_prime": solution,
        "training_residuals_mod_prime": residuals,
        "unique_within_declared_GF_basis": True,
    }


def _training_payload(
    spec: Mapping[str, Any],
    inputs: Mapping[str, Any],
    prediction: Mapping[str, Any],
) -> dict[str, Any]:
    groups = {group["prime"]: group for group in prediction["payload"]["prime_groups"]}
    solutions = []
    sealed = []
    for prime in RECONSTRUCTION_PRIMES:
        records = groups[prime]["reconstruction_records"]
        training_records = [record for record in records if record["seed"] in SEEDS[:3]]
        holdout_records = [record for record in records if record["seed"] in SEEDS[3:]]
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
            for record in training_records
        ]
        if len(training_rows) != 6 or len(holdout_records) != 4:
            raise AllPlusC5MultiPrimeError("training/holdout split changed")
        solutions.append(_solve_training_system(prime, training_rows))
        sealed.append(
            {
                "prime": prime,
                "holdout_point_ids": [record["point_id"] for record in holdout_records],
                "sealed_record_commitments": [
                    {
                        "point_id": record["point_id"],
                        "sealed_record_sha256": canonical_json_hash(record),
                    }
                    for record in holdout_records
                ],
                "holdout_values_visible_to_solver": False,
            }
        )
    reused_solution = inputs["reused_reconstruction"]["payload"]["solution_mod_prime"]
    if solutions[0]["solution_mod_prime"] != reused_solution:
        raise AllPlusC5MultiPrimeError("recomputed reused-prime solution changed")
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "status": "THREE_RECONSTRUCTION_PRIME_RANK4_SOLUTIONS_FROZEN",
        "reconstruction_prime_order": list(RECONSTRUCTION_PRIMES),
        "training_seeds": list(SEEDS[:3]),
        "sealed_holdout_seeds": list(SEEDS[3:]),
        "solutions": solutions,
        "solutions_sha256": canonical_json_hash(solutions),
        "sealed_holdout_commitments": sealed,
        "sealed_holdout_commitments_sha256": canonical_json_hash(sealed),
        "reused_prime_solution_matches_pinned_C5_artifact": True,
        "validation_primes_participated_in_solve": False,
        "known_answer_consumed": False,
    }


def _holdout_payload(
    spec: Mapping[str, Any],
    prediction: Mapping[str, Any],
    training: Mapping[str, Any],
) -> dict[str, Any]:
    groups = {group["prime"]: group for group in prediction["payload"]["prime_groups"]}
    solution_by_prime = {
        record["prime"]: record for record in training["payload"]["solutions"]
    }
    commitments_by_prime = {
        record["prime"]: record
        for record in training["payload"]["sealed_holdout_commitments"]
    }
    audits = []
    residual_count = 0
    for prime in RECONSTRUCTION_PRIMES:
        records = [
            record
            for record in groups[prime]["reconstruction_records"]
            if record["seed"] in SEEDS[3:]
        ]
        commitments = commitments_by_prime[prime]["sealed_record_commitments"]
        if [canonical_json_hash(record) for record in records] != [
            record["sealed_record_sha256"] for record in commitments
        ]:
            raise AllPlusC5MultiPrimeError("sealed holdout commitment mismatch")
        solution = solution_by_prime[prime]["solution_mod_prime"]
        comparisons = []
        for record in records:
            predicted = sum(
                left * right
                for left, right in zip(record["basis_row_mod_prime"], solution)
            ) % prime
            observed = record["PT_stripped_finite_value_mod_prime"]
            residual = (predicted - observed) % prime
            residual_count += 1
            if residual:
                raise AllPlusC5MultiPrimeError(
                    f"sealed holdout failed at prime={prime}, point={record['point_id']}"
                )
            comparisons.append(
                {
                    "point_id": record["point_id"],
                    "predicted_PT_stripped_mod_prime": predicted,
                    "observed_PT_stripped_mod_prime": observed,
                    "residual_mod_prime": residual,
                    "passed": True,
                }
            )
        audits.append(
            {
                "prime": prime,
                "solution_mod_prime": solution,
                "comparisons": comparisons,
                "comparisons_sha256": canonical_json_hash(comparisons),
                "all_residuals_zero": True,
            }
        )
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "status": "THREE_RECONSTRUCTION_PRIME_SEALED_HOLDOUTS_VERIFIED",
        "unseal_order": "after_all_three_prime_solutions_frozen",
        "audit_count": 3,
        "residual_count": residual_count,
        "audits": audits,
        "audits_sha256": canonical_json_hash(audits),
        "all_residuals_zero": True,
        "known_answer_consumed": False,
    }


def _crt_payload(
    spec: Mapping[str, Any],
    prediction: Mapping[str, Any],
    training: Mapping[str, Any],
    holdout: Mapping[str, Any],
) -> dict[str, Any]:
    if (
        prediction["payload"][
            "all_prediction_and_validation_commitments_frozen_before_CRT"
        ]
        is not True
        or holdout["payload"]["all_residuals_zero"] is not True
    ):
        raise AllPlusC5MultiPrimeError("CRT started before commitments and holdouts froze")
    solutions = {
        record["prime"]: record["solution_mod_prime"]
        for record in training["payload"]["solutions"]
    }
    modulus = 1
    for prime in RECONSTRUCTION_PRIMES:
        modulus *= prime
    uniqueness_lhs = 2 * BOUND_A * BOUND_B
    if uniqueness_lhs >= modulus:
        raise AllPlusC5MultiPrimeError("CRT modulus does not satisfy 2AB < M")
    coefficient_records = []
    q_coefficients = []
    for index, basis_id in enumerate(BASIS_ORDER):
        residues = [solutions[prime][index] for prime in RECONSTRUCTION_PRIMES]
        combined, combined_modulus = chinese_remainder(
            residues, RECONSTRUCTION_PRIMES
        )
        if combined_modulus != modulus:
            raise AllPlusC5MultiPrimeError("component CRT moduli differ")
        numerator, denominator = rational_reconstruct(
            combined,
            modulus,
            numerator_bound=BOUND_A,
            denominator_bound=BOUND_B,
        )
        fraction = Fraction(numerator, denominator)
        q_coefficients.append(str(fraction))
        congruences = [
            {
                "prime": prime,
                "source_residue": residue,
                "Q_reduction_mod_prime": rational_mod(
                    numerator, denominator, prime
                ),
                "residual_mod_prime": (
                    rational_mod(numerator, denominator, prime) - residue
                )
                % prime,
            }
            for prime, residue in zip(RECONSTRUCTION_PRIMES, residues)
        ]
        if any(record["residual_mod_prime"] for record in congruences):
            raise AllPlusC5MultiPrimeError("reconstructed Q coefficient failed congruence")
        coefficient_records.append(
            {
                "basis_id": basis_id,
                "residues_in_CRT_prime_order": residues,
                "CRT_residue": combined,
                "CRT_modulus": modulus,
                "numerator": numerator,
                "denominator": denominator,
                "fraction": str(fraction),
                "within_declared_bounds": abs(numerator) <= BOUND_A
                and 0 < denominator <= BOUND_B,
                "prime_congruence_audits": congruences,
            }
        )
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "status": "THREE_PRIME_CRT_BOUNDED_Q_LIFT_VERIFIED",
        "basis_order": list(BASIS_ORDER),
        "CRT_prime_order": list(RECONSTRUCTION_PRIMES),
        "validation_primes_excluded": list(VALIDATION_PRIMES),
        "CRT_modulus": modulus,
        "numerator_bound_A": BOUND_A,
        "denominator_bound_B": BOUND_B,
        "two_A_B": uniqueness_lhs,
        "strict_uniqueness_inequality_2AB_less_than_M": uniqueness_lhs < modulus,
        "coefficient_records": coefficient_records,
        "coefficient_records_sha256": canonical_json_hash(coefficient_records),
        "Q_coefficients": q_coefficients,
        "all_three_prime_congruences_passed": True,
        "validation_primes_participated_in_CRT_or_solve": False,
        "prediction_commitment_sha256_frozen_before_CRT": prediction[
            "content_hash"
        ],
        "known_answer_consumed": False,
        "scope": spec["bounded_function_class"],
    }


def _validation_payload(
    spec: Mapping[str, Any],
    prediction: Mapping[str, Any],
    crt: Mapping[str, Any],
) -> dict[str, Any]:
    group_by_prime = {
        group["prime"]: group for group in prediction["payload"]["prime_groups"]
    }
    coefficient_pairs = [
        (record["numerator"], record["denominator"])
        for record in crt["payload"]["coefficient_records"]
    ]
    prime_audits = []
    residual_count = 0
    for prime in VALIDATION_PRIMES:
        group = group_by_prime[prime]
        records = group["reconstruction_records"]
        first_six_matrix = [record["basis_row_mod_prime"] for record in records[:6]]
        rank_audit = _rank_rref(first_six_matrix, prime=prime)
        if rank_audit["rank"] != 4 or rank_audit["nullity"] != 0:
            raise AllPlusC5MultiPrimeError(
                f"validation basis lost rank at prime {prime}"
            )
        coefficients = [
            rational_mod(numerator, denominator, prime)
            for numerator, denominator in coefficient_pairs
        ]
        comparisons = []
        for reconstruction, point_prediction in zip(
            records, group["point_predictions"]
        ):
            predicted_stripped = sum(
                left * right
                for left, right in zip(
                    reconstruction["basis_row_mod_prime"], coefficients
                )
            ) % prime
            observed_stripped = reconstruction[
                "PT_stripped_finite_value_mod_prime"
            ]
            function_residual = (predicted_stripped - observed_stripped) % prime
            pole_residual = point_prediction[
                "total_epsilon_pole_residual_mod_prime"
            ]
            log_residuals = point_prediction["formal_log_residuals_mod_prime"]
            p5_valuation = point_prediction["p5_conditional_scope"][
                "coefficient_expansion"
            ]["epsilon_valuation"]
            residual_count += 1
            if (
                function_residual
                or pole_residual
                or any(log_residuals.values())
                or p5_valuation < 1
            ):
                raise AllPlusC5MultiPrimeError(
                    f"blind validation failed at prime={prime}, "
                    f"point={reconstruction['point_id']}"
                )
            comparisons.append(
                {
                    "point_id": reconstruction["point_id"],
                    "Q_coefficients_mod_prime": coefficients,
                    "Q_function_value_PT_stripped_mod_prime": predicted_stripped,
                    "NLO_observed_PT_stripped_mod_prime": observed_stripped,
                    "function_residual_mod_prime": function_residual,
                    "pole_residual_mod_prime": pole_residual,
                    "formal_log_residuals_mod_prime": log_residuals,
                    "P5_coefficient_epsilon_valuation": p5_valuation,
                    "P5_finite_contribution_under_declared_condition": 0,
                    "passed": True,
                }
            )
        prime_audits.append(
            {
                "prime": prime,
                "Q_coefficients_reduced_mod_prime": coefficients,
                "training_submatrix_rank_reaudit_only_no_solve": rank_audit["rank"],
                "training_submatrix_nullity_reaudit_only_no_solve": rank_audit[
                    "nullity"
                ],
                "validation_prime_participated_in_solve": False,
                "point_count": len(comparisons),
                "comparisons": comparisons,
                "comparisons_sha256": canonical_json_hash(comparisons),
                "all_coefficient_pole_log_P5_and_function_checks_passed": True,
            }
        )
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "status": "TWO_DISJOINT_VALIDATION_PRIMES_BLINDLY_VERIFY_Q_LIFT",
        "validation_prime_order": list(VALIDATION_PRIMES),
        "reconstruction_primes_excluded_from_validation_role": list(
            RECONSTRUCTION_PRIMES
        ),
        "point_count": residual_count,
        "prime_audits": prime_audits,
        "prime_audits_sha256": canonical_json_hash(prime_audits),
        "all_Q_coefficient_reductions_verified": True,
        "all_poles_zero": True,
        "all_formal_logs_zero": True,
        "all_P5_coefficients_epsilon_suppressed": True,
        "all_Q_function_residuals_zero": True,
        "validation_primes_participated_in_CRT_or_solve": False,
        "known_answer_consumed": False,
        "claim_scope": "only_the_predeclared_bounded_four_column_function_class",
    }


def _input_evidence_payload(
    spec: Mapping[str, Any], inputs: Mapping[str, Any]
) -> dict[str, Any]:
    artifacts = inputs["artifacts"]
    prime_diagnostics = []
    for prime in ALL_PRIMES:
        sqrt2 = hk.canonical_modular_square_root(2, prime)
        imaginary = hk.canonical_modular_square_root(-1, prime)
        prime_diagnostics.append(
            {
                "prime": prime,
                "is_prime": bool(sp.isprime(prime)),
                "residue_mod_8": prime % 8,
                "canonical_square_root_two": sqrt2,
                "canonical_imaginary_unit": imaginary,
                "sqrt2_residual": (sqrt2 * sqrt2 - 2) % prime,
                "imaginary_unit_residual": (imaginary * imaginary + 1) % prime,
                "passed": bool(sp.isprime(prime))
                and prime % 8 == 1
                and (sqrt2 * sqrt2 - 2) % prime == 0
                and (imaginary * imaginary + 1) % prime == 0,
            }
        )
    if any(record["passed"] is not True for record in prime_diagnostics):
        raise AllPlusC5MultiPrimeError("fixed-prime diagnostic failed")
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "status": "MULTI_PRIME_INPUTS_AND_FIXED_PROFILE_VERIFIED_TARGET_UNREAD",
        "upstream_artifact_lineage": {
            label: artifact["content_hash"] for label, artifact in artifacts.items()
        }
        | {
            "symbolic_reduction_manifest": inputs["symbolic_manifest"][
                "content_hash"
            ],
            "reused_prediction": inputs["reused_prediction"]["content_hash"],
            "reused_reconstruction": inputs["reused_reconstruction"][
                "content_hash"
            ],
            "reused_sealed_holdout": inputs["reused_holdout"]["content_hash"],
            "declared_post_audit_target_anchor_unread": spec["upstream"][
                "all_plus_target_anchor"
            ]["content_sha256"],
        },
        "required_anchor_bindings": {
            "single_prime_C5_certificate_sha256": artifacts[
                "single_prime_C5_certificate"
            ]["content_hash"],
            "single_prime_C5_spec_sha256": artifacts[
                "single_prime_C5_certificate"
            ]["spec_hash"],
            "path_B_10pt_certificate_sha256": artifacts[
                "path_B_10pt_certificate"
            ]["content_hash"],
            "path_B_10pt_spec_sha256": artifacts["path_B_10pt_certificate"][
                "spec_hash"
            ],
        },
        "live_source_modules": inputs["live_source_hashes"],
        "conventions_canonical_sha256": convention_spec_hash(
            inputs["convention"]
        ),
        "graph_registry_sha256": inputs["registry_verification"].registry_hash,
        "graph_registry_graph_count": inputs["registry_verification"].graph_count,
        "fixed_prime_diagnostics": prime_diagnostics,
        "fixed_prime_diagnostics_sha256": canonical_json_hash(prime_diagnostics),
        "parallel_execution_contract": spec["parallel_execution"],
        "answer_blind_boundary": {
            "basis_and_bounds_predeclared": True,
            "five_prime_list_predeclared": True,
            "validation_prime_roles_predeclared": True,
            "post_audit_target_anchor_file_read": False,
            "post_audit_target_function_imported": False,
            "known_answer_consumed": False,
        },
    }


def _pretarget_payload(
    spec: Mapping[str, Any],
    input_evidence: Mapping[str, Any],
    point_audit: Mapping[str, Any],
    affine_commitment: Mapping[str, Any],
    prediction: Mapping[str, Any],
    training: Mapping[str, Any],
    holdout: Mapping[str, Any],
    crt: Mapping[str, Any],
    validation: Mapping[str, Any],
) -> dict[str, Any]:
    if not (
        point_audit["payload"]["point_count"] == 40
        and affine_commitment["payload"]["all_holdouts_passed"] is True
        and prediction["payload"]["all_poles_zero"] is True
        and holdout["payload"]["all_residuals_zero"] is True
        and crt["payload"]["all_three_prime_congruences_passed"] is True
        and validation["payload"]["all_Q_function_residuals_zero"] is True
    ):
        raise AllPlusC5MultiPrimeError("pre-target acceptance conditions failed")
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "status": PRETARGET_STATUS,
        "lineage": {
            "input_evidence_sha256": input_evidence["content_hash"],
            "generated_point_audit_sha256": point_audit["content_hash"],
            "affine_family_commitment_sha256": affine_commitment["content_hash"],
            "five_prime_prediction_sha256": prediction["content_hash"],
            "training_solutions_sha256": training["content_hash"],
            "sealed_holdouts_sha256": holdout["content_hash"],
            "CRT_Q_lift_sha256": crt["content_hash"],
            "validation_prime_audit_sha256": validation["content_hash"],
        },
        "fixed_prime_plan": {
            "reconstruction_primes": list(RECONSTRUCTION_PRIMES),
            "validation_primes": list(VALIDATION_PRIMES),
            "silent_substitution_or_skip": False,
        },
        "Q_lift": {
            "basis_order": list(BASIS_ORDER),
            "Q_coefficients": crt["payload"]["Q_coefficients"],
            "CRT_modulus": crt["payload"]["CRT_modulus"],
            "numerator_bound_A": BOUND_A,
            "denominator_bound_B": BOUND_B,
            "strict_uniqueness_inequality_2AB_less_than_M": True,
        },
        "acceptance_counts": {
            "new_point_count": 40,
            "affine_direct_holdout_count": 80,
            "reconstruction_training_row_count": 18,
            "reconstruction_sealed_holdout_residual_count": 12,
            "validation_residual_count": 20,
        },
        "answer_blind_freeze": {
            "post_audit_target_anchor_file_read": False,
            "post_audit_target_function_imported": False,
            "all_five_prime_predictions_frozen": True,
            "all_validation_commitments_frozen_before_CRT": True,
            "three_prime_solutions_and_holdouts_frozen": True,
            "CRT_Q_coefficients_frozen": True,
            "two_validation_primes_completed": True,
            "production_workers_consumed_known_answer": False,
        },
        "bounded_function_class": spec["bounded_function_class"],
        "claim_boundary": {
            "gate1a_criteria_satisfied_within_declared_bounded_class": True,
            "no_extra_denominator_assumption_proved_generally": False,
            "general_locality_theorem": False,
            "unbounded_Q_function_class_complete": False,
            "global_unconditional_gate1a_complete": False,
            "gate1_complete": False,
        },
    }


def build_pre_target_artifacts(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """Build through blind validation without reading or importing the target."""

    spec = load_stage_spec(spec_path)
    spec_hash = stage_spec_hash(spec)
    inputs = _load_inputs(spec)
    stage = make_artifact(
        artifact_type=STAGE_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload={
            "stage_spec": spec,
            "stage_spec_hash": spec_hash,
            "bounded_function_class_sha256": canonical_json_hash(
                spec["bounded_function_class"]
            ),
        },
    )
    input_evidence = make_artifact(
        artifact_type=INPUT_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload=_input_evidence_payload(spec, inputs),
        upstream_hashes=[stage["content_hash"]],
    )
    point_audit = make_artifact(
        artifact_type=POINT_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload=_generate_point_audit_payload(spec),
        upstream_hashes=[input_evidence["content_hash"]],
    )
    families, affine_payload = _build_affine_families(
        point_audit["payload"],
        inputs["artifacts"]["graph_color_assembly"],
        inputs["registry"],
    )
    affine_commitment = make_artifact(
        artifact_type=AFFINE_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload=affine_payload,
        upstream_hashes=[point_audit["content_hash"]],
    )
    prediction = make_artifact(
        artifact_type=PREDICTION_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload=_prediction_payload(spec, inputs, point_audit["payload"], families),
        upstream_hashes=[affine_commitment["content_hash"]],
    )
    training = make_artifact(
        artifact_type=TRAINING_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload=_training_payload(spec, inputs, prediction),
        upstream_hashes=[prediction["content_hash"]],
    )
    holdout = make_artifact(
        artifact_type=HOLDOUT_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload=_holdout_payload(spec, prediction, training),
        upstream_hashes=[training["content_hash"]],
    )
    crt = make_artifact(
        artifact_type=CRT_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload=_crt_payload(spec, prediction, training, holdout),
        upstream_hashes=[holdout["content_hash"]],
    )
    validation = make_artifact(
        artifact_type=VALIDATION_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload=_validation_payload(spec, prediction, crt),
        upstream_hashes=[crt["content_hash"]],
    )
    pretarget = make_artifact(
        artifact_type=PRETARGET_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload=_pretarget_payload(
            spec,
            input_evidence,
            point_audit,
            affine_commitment,
            prediction,
            training,
            holdout,
            crt,
            validation,
        ),
        upstream_hashes=[validation["content_hash"]],
    )
    artifacts = {
        STAGE_PATH: stage,
        INPUT_EVIDENCE_PATH: input_evidence,
        POINT_AUDIT_PATH: point_audit,
        AFFINE_COMMITMENT_PATH: affine_commitment,
        PREDICTION_PATH: prediction,
        TRAINING_PATH: training,
        HOLDOUT_PATH: holdout,
        CRT_PATH: crt,
        VALIDATION_PATH: validation,
        PRETARGET_CERTIFICATE_PATH: pretarget,
    }
    return artifacts, inputs


def _post_audit_payload(
    spec: Mapping[str, Any],
    pretarget: Mapping[str, Any],
    point_audit: Mapping[str, Any],
    prediction: Mapping[str, Any],
) -> dict[str, Any]:
    verify_artifact(pretarget)
    if (
        pretarget["artifact_type"] != PRETARGET_ARTIFACT_TYPE
        or pretarget["payload"]["status"] != PRETARGET_STATUS
        or pretarget["payload"]["answer_blind_freeze"][
            "post_audit_target_function_imported"
        ]
        is not False
    ):
        raise AllPlusC5MultiPrimeError("target import requires verified pre-target freeze")
    target_anchor = _read_pinned_artifact(spec["upstream"]["all_plus_target_anchor"])
    if target_anchor["payload"]["status"] != (
        "POST_AUDIT_ALL_PLUS_TARGET_FROZEN_NOT_COMPARED"
    ):
        raise AllPlusC5MultiPrimeError("post-audit target anchor status changed")

    # Deliberately the only import of the known-answer implementation in this module.
    from .all_plus_benchmark import all_plus_target

    point_by_key = {
        (point["prime"], point["seed"], point["parity_sheet"]): point
        for profile in point_audit["payload"]["profiles"]
        for point in profile["points"]
    }
    group_by_prime = {
        group["prime"]: group for group in prediction["payload"]["prime_groups"]
    }
    comparisons = []
    for prime in GENERATED_PRIMES:
        for prediction_record in group_by_prime[prime]["point_predictions"]:
            seed = int(prediction_record["point_id"].split("-")[1])
            key = (prime, seed, prediction_record["parity_sheet"])
            target_value = all_plus_target(_point_from_payload(point_by_key[key]))
            predicted_value = prediction_record["normalized_finite_value_mod_prime"]
            residual = (predicted_value - target_value) % prime
            if residual:
                raise AllPlusC5MultiPrimeError(
                    f"final post-audit target failed at prime={prime}, "
                    f"point={prediction_record['point_id']}"
                )
            comparisons.append(
                {
                    "prime": prime,
                    "point_id": prediction_record["point_id"],
                    "seed": seed,
                    "parity_sheet": prediction_record["parity_sheet"],
                    "normalized_NLO_prediction_mod_prime": predicted_value,
                    "local_import_target_mod_prime": target_value,
                    "residual_mod_prime": residual,
                    "passed": True,
                }
            )
    if len(comparisons) != 40:
        raise AllPlusC5MultiPrimeError("post-audit did not compare all 40 new points")
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "status": "FORTY_NEW_POINT_LOCAL_IMPORT_TARGET_POST_AUDIT_VERIFIED",
        "read_order_proof": {
            "pretarget_certificate_sha256": pretarget["content_hash"],
            "pretarget_certificate_verified_before_target_anchor_read": True,
            "pretarget_certificate_verified_before_target_function_import": True,
            "five_prime_predictions_CRT_and_validation_complete_before_import": True,
        },
        "target_lineage": {
            "artifact_type": target_anchor["artifact_type"],
            "spec_sha256": target_anchor["spec_hash"],
            "content_sha256": target_anchor["content_hash"],
            "live_target_module_sha256": spec["upstream"]["live_source_modules"][
                "post_audit_target_module_sha256"
            ],
            "function": "all_plus_benchmark.all_plus_target",
        },
        "generated_prime_order": list(GENERATED_PRIMES),
        "comparison_count": len(comparisons),
        "comparisons": comparisons,
        "comparisons_sha256": canonical_json_hash(comparisons),
        "all_residuals_zero": True,
        "target_used_for_prediction_reconstruction_CRT_or_validation": False,
    }


def _final_payload(
    spec: Mapping[str, Any],
    artifacts: Mapping[str, Mapping[str, Any]],
    post_audit: Mapping[str, Any],
) -> dict[str, Any]:
    crt = artifacts[CRT_PATH]["payload"]
    validation = artifacts[VALIDATION_PATH]["payload"]
    holdout = artifacts[HOLDOUT_PATH]["payload"]
    if (
        post_audit["payload"]["all_residuals_zero"] is not True
        or validation["all_Q_function_residuals_zero"] is not True
        or holdout["all_residuals_zero"] is not True
    ):
        raise AllPlusC5MultiPrimeError("final certificate conditions failed")
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "status": AUTHORIZED_STATUS,
        "lineage": {
            "single_prime_C5_certificate_sha256": spec["upstream"][
                "single_prime_C5_certificate"
            ]["content_sha256"],
            "path_B_10pt_certificate_sha256": spec["upstream"][
                "path_B_10pt_certificate"
            ]["content_sha256"],
            "stage_spec_artifact_sha256": artifacts[STAGE_PATH]["content_hash"],
            "input_evidence_sha256": artifacts[INPUT_EVIDENCE_PATH]["content_hash"],
            "generated_point_audit_sha256": artifacts[POINT_AUDIT_PATH][
                "content_hash"
            ],
            "affine_family_commitment_sha256": artifacts[
                AFFINE_COMMITMENT_PATH
            ]["content_hash"],
            "five_prime_prediction_sha256": artifacts[PREDICTION_PATH][
                "content_hash"
            ],
            "training_solutions_sha256": artifacts[TRAINING_PATH]["content_hash"],
            "sealed_holdouts_sha256": artifacts[HOLDOUT_PATH]["content_hash"],
            "CRT_Q_lift_sha256": artifacts[CRT_PATH]["content_hash"],
            "validation_prime_audit_sha256": artifacts[VALIDATION_PATH][
                "content_hash"
            ],
            "pretarget_certificate_sha256": artifacts[
                PRETARGET_CERTIFICATE_PATH
            ]["content_hash"],
            "post_audit_sha256": post_audit["content_hash"],
        },
        "prime_plan": {
            "reconstruction_primes": list(RECONSTRUCTION_PRIMES),
            "validation_primes": list(VALIDATION_PRIMES),
            "base_seeds": list(SEEDS),
            "parity_sheets": ["positive", "negative"],
            "fixed_list_no_replacement": True,
        },
        "Q_lift_result": {
            "basis_order": list(BASIS_ORDER),
            "Q_coefficients": crt["Q_coefficients"],
            "CRT_modulus": crt["CRT_modulus"],
            "numerator_bound_A": BOUND_A,
            "denominator_bound_B": BOUND_B,
            "strict_uniqueness_inequality_2AB_less_than_M": True,
            "three_prime_congruences_passed": True,
            "two_disjoint_validation_primes_passed": True,
        },
        "verification_counts": {
            "new_generated_points": 40,
            "new_affine_point_families": 40,
            "new_direct_affine_u_holdouts": 80,
            "reconstruction_training_rows": 18,
            "reconstruction_sealed_holdout_residuals": holdout[
                "residual_count"
            ],
            "validation_prime_residuals": validation["point_count"],
            "final_post_audit_target_residuals": post_audit["payload"][
                "comparison_count"
            ],
        },
        "authorization": {
            "five_prime_prediction_commitments_complete": True,
            "three_prime_CRT_Q_lift_complete": True,
            "two_independent_validation_primes_complete": True,
            "new_point_post_audit_target_residuals_zero": True,
            "path_B_10pt_anchor_bound": True,
            "single_prime_C5_anchor_bound": True,
            "gate1a_criteria_satisfied_within_declared_bounded_class": True,
            "global_unconditional_gate1a_complete": False,
            "gate1_complete": False,
        },
        "bounded_function_class": spec["bounded_function_class"],
        "claim_boundary": {
            "bounded_class_is_predeclared_Gate_test_class": True,
            "no_extra_denominator_assumption_proved_generally": False,
            "general_locality_theorem": False,
            "unbounded_Q_function_class_complete": False,
            "global_unconditional_gate1a_complete": False,
            "gate1_complete": False,
        },
    }


def build_bundle_artifacts(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> dict[str, dict[str, Any]]:
    artifacts, _inputs = build_pre_target_artifacts(spec_path)
    spec = artifacts[STAGE_PATH]["payload"]["stage_spec"]
    pretarget = artifacts[PRETARGET_CERTIFICATE_PATH]
    post_audit = make_artifact(
        artifact_type=POST_AUDIT_ARTIFACT_TYPE,
        spec_hash=pretarget["spec_hash"],
        payload=_post_audit_payload(
            spec,
            pretarget,
            artifacts[POINT_AUDIT_PATH],
            artifacts[PREDICTION_PATH],
        ),
        upstream_hashes=[pretarget["content_hash"]],
    )
    final = make_artifact(
        artifact_type=FINAL_ARTIFACT_TYPE,
        spec_hash=pretarget["spec_hash"],
        payload=_final_payload(spec, artifacts, post_audit),
        upstream_hashes=[post_audit["content_hash"]],
    )
    artifacts[POST_AUDIT_PATH] = post_audit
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
        metadata={"stage_id": "5pt-all-plus-c5-multi-prime-Q-lift-v1"},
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
) -> AllPlusC5MultiPrimeVerification:
    root = Path(artifact_root)
    manifest = read_artifact(manifest_path)
    member_paths = [record["path"] for record in manifest["payload"]["members"]]
    actual = {path: read_artifact(root / path) for path in member_paths}
    verify_bundle_manifest(manifest, actual)
    expected_artifacts, expected_manifest = build_bundle(spec_path)
    if set(actual) != set(expected_artifacts):
        raise AllPlusC5MultiPrimeError("multi-prime manifest member paths changed")
    if canonical_json_bytes(manifest) != canonical_json_bytes(expected_manifest):
        raise AllPlusC5MultiPrimeError("manifest differs from strict live regeneration")
    for logical_path, expected in expected_artifacts.items():
        if canonical_json_bytes(actual[logical_path]) != canonical_json_bytes(expected):
            raise AllPlusC5MultiPrimeError(
                f"{logical_path} differs from strict live regeneration"
            )
    final = actual[FINAL_CERTIFICATE_PATH]
    crt = actual[CRT_PATH]["payload"]
    return AllPlusC5MultiPrimeVerification(
        manifest_hash=manifest["content_hash"],
        final_certificate_hash=final["content_hash"],
        pretarget_certificate_hash=actual[PRETARGET_CERTIFICATE_PATH][
            "content_hash"
        ],
        prediction_hash=actual[PREDICTION_PATH]["content_hash"],
        CRT_hash=actual[CRT_PATH]["content_hash"],
        validation_hash=actual[VALIDATION_PATH]["content_hash"],
        post_audit_hash=actual[POST_AUDIT_PATH]["content_hash"],
        spec_hash=final["spec_hash"],
        CRT_modulus=crt["CRT_modulus"],
        Q_coefficients=tuple(crt["Q_coefficients"]),
        reconstruction_holdout_residual_count=actual[HOLDOUT_PATH]["payload"][
            "residual_count"
        ],
        validation_residual_count=actual[VALIDATION_PATH]["payload"][
            "point_count"
        ],
        post_audit_residual_count=actual[POST_AUDIT_PATH]["payload"][
            "comparison_count"
        ],
        status=final["payload"]["status"],
        gate1a_within_class=final["payload"]["authorization"][
            "gate1a_criteria_satisfied_within_declared_bounded_class"
        ],
        global_gate1a_complete=final["payload"]["authorization"][
            "global_unconditional_gate1a_complete"
        ],
        gate1_complete=final["payload"]["authorization"]["gate1_complete"],
    )


__all__ = [
    "AFFINE_COMMITMENT_PATH",
    "AUTHORIZED_STATUS",
    "AllPlusC5MultiPrimeError",
    "AllPlusC5MultiPrimeVerification",
    "CRT_PATH",
    "DEFAULT_MANIFEST_PATH",
    "DEFAULT_SPEC_PATH",
    "FINAL_CERTIFICATE_PATH",
    "HOLDOUT_PATH",
    "POST_AUDIT_PATH",
    "PREDICTION_PATH",
    "PRETARGET_CERTIFICATE_PATH",
    "TRAINING_PATH",
    "VALIDATION_PATH",
    "build_bundle",
    "build_bundle_artifacts",
    "build_pre_target_artifacts",
    "load_stage_spec",
    "stage_spec_hash",
    "verify_bundle",
    "write_bundle",
]
