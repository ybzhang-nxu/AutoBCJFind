"""Independent Euclidean finite smoke for the adjacent-MHV five-point amplitude.

The stage constructs a new rational spinor point through the low-level graph
snapshot worker, specializes the symbolic Kira table at several finite fields,
reconstructs the required Laurent coefficients over Q, and evaluates the five
one-mass boxes and five bubbles with QCDLoop 2.1.  Only after that numerical
prediction has become a content-addressed DAG node is the isolated BDK target
module imported and evaluated.

The claim is deliberately narrow: this is an independent Euclidean finite
smoke.  It does not itself combine the pole certificate and therefore cannot
promote Gate 1b or Gate 1.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from decimal import Decimal, localcontext
from fractions import Fraction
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
from .all_plus_nlo_smoke import epsilon_series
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
from .dynamic_kira_reduction import GFRational
from .graph_color_assembly import verify_graph_color_assembly_certificate
from .graph_color_registry import build_graph_color_registry, verify_graph_color_registry
from .helicity_kinematics import (
    SpinorPoint,
    canonical_modular_square_root,
    mandelstam,
)
from .rational_reconstruction import (
    chinese_remainder,
    rational_mod,
    rational_reconstruct,
)
from .scalar_integrals import evaluate_scalar_integral, normalization_contract
from .source_compatibility import frozen_source_sha256
from .symbolic_dynamic_kira_reduction import (
    DEFAULT_ARTIFACT_ROOT as SYMBOLIC_ARTIFACT_ROOT,
    MANIFEST_NAME as SYMBOLIC_MANIFEST_NAME,
    TABLE_ARTIFACT_PATH as SYMBOLIC_TABLE_PATH,
    specialize_and_reweight_symbolic_inventory,
)


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/gate1b_euclidean_finite_smoke_5pt.yaml"
DEFAULT_ARTIFACT_ROOT = ROOT / "artifacts"
DEFAULT_MANIFEST_PATH = DEFAULT_ARTIFACT_ROOT / "gate1b_euclidean_finite_smoke_bundle.json"

STAGE_PATH = "gate1b-euclidean-finite-smoke/dag/stage_spec.json"
INPUT_PATH = "gate1b-euclidean-finite-smoke/dag/input_evidence.json"
PREDICTION_PATH = "gate1b-euclidean-finite-smoke/dag/pre_target_prediction.json"
TARGET_PATH = "gate1b-euclidean-finite-smoke/dag/post_freeze_bdk_target.json"
CERTIFICATE_PATH = (
    "gate1b-euclidean-finite-smoke/certificates/"
    "Gate1bEuclideanFiniteSmokeCertificate.json"
)

STAGE_ARTIFACT_TYPE = "Gate1bEuclideanFiniteSmokeStageSpec"
INPUT_ARTIFACT_TYPE = "Gate1bEuclideanFiniteSmokeInputEvidence"
PREDICTION_ARTIFACT_TYPE = "Gate1bEuclideanFiniteSmokePreTargetPrediction"
TARGET_ARTIFACT_TYPE = "Gate1bEuclideanFiniteSmokePostFreezeBDKTarget"
CERTIFICATE_ARTIFACT_TYPE = "Gate1bEuclideanFiniteSmokeCertificate"
AUTHORIZED_STATUS = "GATE1B_EUCLIDEAN_FINITE_SMOKE_VERIFIED"

INVARIANTS = ("s12", "s23", "s34", "s45", "s51")
BOXES = {
    "B4_hat1": ("s23", "s34", "s51"),
    "B4_hat2": ("s34", "s45", "s12"),
    "B4_hat3": ("s45", "s51", "s23"),
    "B4_hat4": ("s51", "s12", "s34"),
    "B4_hat5": ("s12", "s23", "s45"),
}
BUBBLES = {
    "U2_13": "s12",
    "U2_24": "s23",
    "U2_35": "s34",
    "U2_14": "s45",
    "U2_25": "s51",
}
MASTER_IDS = ("P5_Dplus2", *BOXES, *BUBBLES)


class Gate1bEuclideanFiniteSmokeError(ValueError):
    """Raised on a stale input, failed holdout, or scope promotion."""


@dataclass(frozen=True)
class Gate1bEuclideanFiniteSmokeVerification:
    manifest_hash: str
    certificate_hash: str
    spec_hash: str
    prediction_hash: str
    target_hash: str
    coefficient_count: int
    crt_prime_count: int
    fresh_holdout_count: int
    quad_absolute_error: str
    quad_relative_error: str
    double_relative_error: str
    status: str
    gate1b_complete: bool
    gate1_complete: bool


def _resolve(path: str | Path) -> Path:
    candidate = Path(path)
    return candidate if candidate.is_absolute() else ROOT / candidate


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _fraction(value: Any, label: str = "rational") -> Fraction:
    if isinstance(value, bool):
        raise Gate1bEuclideanFiniteSmokeError(f"{label} cannot be boolean")
    if isinstance(value, int):
        return Fraction(value)
    if isinstance(value, str):
        try:
            return Fraction(value)
        except (ValueError, ZeroDivisionError) as exc:
            raise Gate1bEuclideanFiniteSmokeError(f"invalid {label}: {value!r}") from exc
    raise Gate1bEuclideanFiniteSmokeError(f"{label} must be an integer or rational string")


def _require_hash(value: Any, label: str) -> str:
    if not isinstance(value, str) or len(value) != 64:
        raise Gate1bEuclideanFiniteSmokeError(f"{label} must be a SHA-256 digest")
    try:
        int(value, 16)
    except ValueError as exc:
        raise Gate1bEuclideanFiniteSmokeError(f"{label} must be hexadecimal") from exc
    return value


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    if not isinstance(spec, Mapping) or set(spec) != {
        "schema_version",
        "stage_id",
        "upstream",
        "fixed_point",
        "finite_fields",
        "reduction",
        "scalar_evaluation",
        "post_freeze_target",
        "claim_boundary",
    }:
        raise Gate1bEuclideanFiniteSmokeError("Gate1b Euclidean StageSpec schema changed")
    if spec["schema_version"] != 1 or spec["stage_id"] != "5pt-gate1b-euclidean-finite-smoke-v1":
        raise Gate1bEuclideanFiniteSmokeError("unexpected StageSpec identity")

    upstream = spec["upstream"]
    if not isinstance(upstream, Mapping) or set(upstream) != {
        "graph_color_assembly_certificate",
        "symbolic_reduction_manifest",
        "scalar_toolchain_manifest",
        "shifted_pentagon_manifest",
        "convention_spec",
        "low_level_graph_worker",
    }:
        raise Gate1bEuclideanFiniteSmokeError("upstream pin set changed")
    for section, fields in {
        "graph_color_assembly_certificate": ("content_sha256",),
        "symbolic_reduction_manifest": ("content_sha256", "table_content_sha256"),
        "scalar_toolchain_manifest": ("content_sha256", "certificate_content_sha256"),
        "shifted_pentagon_manifest": ("content_sha256", "theorem_content_sha256"),
        "convention_spec": ("canonical_sha256",),
        "low_level_graph_worker": ("source_sha256",),
    }.items():
        if not isinstance(upstream[section], Mapping):
            raise Gate1bEuclideanFiniteSmokeError(f"{section} must be a mapping")
        for field in fields:
            _require_hash(upstream[section].get(field), f"{section}.{field}")
    worker = upstream["low_level_graph_worker"]
    if worker.get("module") != "autobcj_minireplay.amplitude_profile_integrand_family" or worker.get("function") != "_compute_point_u_snapshot":
        raise Gate1bEuclideanFiniteSmokeError("low-level graph worker boundary changed")

    point = spec["fixed_point"]
    required_point = {
        "point_id": "bdk-adjacent-mhv-euclidean-q1",
        "helicity_id": "adjacent_mhv",
        "helicities": [-1, -1, 1, 1, 1],
        "canonical_word": [1, 2, 3, 4, 5],
        "emitted_ring_id": "R_12345",
        "reference_offset": 1,
        "adjacent_invariant_names": list(INVARIANTS),
        "adjacent_invariants": ["-87", "-9", "-9/10", "-168", "-759/10"],
        "exact_requirements": {
            "momentum_conservation": True,
            "all_external_momenta_massless": True,
            "all_adjacent_invariants_negative": True,
        },
    }
    if not isinstance(point, Mapping):
        raise Gate1bEuclideanFiniteSmokeError("fixed_point must be a mapping")
    for key, expected in required_point.items():
        if point.get(key) != expected:
            raise Gate1bEuclideanFiniteSmokeError(f"fixed_point.{key} changed")
    for label in ("lambdas", "tilde_lambdas"):
        rows = point.get(label)
        if not isinstance(rows, list) or len(rows) != 5 or any(not isinstance(row, list) or len(row) != 2 for row in rows):
            raise Gate1bEuclideanFiniteSmokeError(f"fixed_point.{label} must contain five two-spinors")
        for row in rows:
            for value in row:
                _fraction(value, f"fixed_point.{label}")

    fields = spec["finite_fields"]
    if not isinstance(fields, Mapping):
        raise Gate1bEuclideanFiniteSmokeError("finite_fields must be a mapping")
    primes = fields.get("crt_primes")
    fresh = fields.get("sealed_fresh_holdout_prime")
    if not isinstance(primes, list) or len(primes) < 3 or any(type(p) is not int for p in primes):
        raise Gate1bEuclideanFiniteSmokeError("at least three predeclared CRT primes are required")
    if type(fresh) is not int or fresh in primes or len(set(primes)) != len(primes):
        raise Gate1bEuclideanFiniteSmokeError("fresh prime must be distinct from unique CRT primes")
    if any(p % 8 != 1 for p in (*primes, fresh)):
        raise Gate1bEuclideanFiniteSmokeError("every finite-field prime must be 1 mod 8")
    if fields.get("construction_u") != [0, 1] or fields.get("evaluation_u") != 2:
        raise Gate1bEuclideanFiniteSmokeError("affine state-count schedule changed")
    if fields.get("required_source_inventory_count") != 472:
        raise Gate1bEuclideanFiniteSmokeError("complete symbolic inventory must contain 472 sources")
    workers = fields.get("graph_snapshot_worker_count")
    if type(workers) is not int or not 1 <= workers <= 32:
        raise Gate1bEuclideanFiniteSmokeError("invalid graph snapshot worker count")
    reconstruction = fields.get("reconstruction")
    if not isinstance(reconstruction, Mapping) or reconstruction.get("method") != "bounded_extended_Euclidean_after_CRT" or reconstruction.get("fresh_prime_componentwise_holdout") is not True:
        raise Gate1bEuclideanFiniteSmokeError("rational reconstruction contract changed")
    A = int(reconstruction.get("numerator_bound", "0"))
    B = int(reconstruction.get("denominator_bound", "0"))
    M = math.prod(primes)
    if A <= 0 or B <= 0 or 2 * A * B >= M:
        raise Gate1bEuclideanFiniteSmokeError("reconstruction bounds do not certify uniqueness")

    reduction = spec["reduction"]
    if (
        not isinstance(reduction, Mapping)
        or reduction.get("dimension_substitution") != "d=4-2*epsilon"
        or reduction.get("spin_state") != "FDH_u_equals_2"
        or reduction.get("exact_shifted_basis") != "exact_shifted_scalar_5pt_v2"
        or reduction.get("boxes") != {key: list(value) for key, value in BOXES.items()}
        or reduction.get("bubbles") != BUBBLES
        or reduction.get("extracted_box_coefficient_powers") != [0, 1, 2]
        or reduction.get("extracted_bubble_coefficient_powers") != [0, 1]
        or reduction.get("p5_minimum_epsilon_valuation") != 1
    ):
        raise Gate1bEuclideanFiniteSmokeError("symbolic reduction contract changed")
    bridge = reduction.get("normalization_bridge")
    if not isinstance(bridge, Mapping) or bridge.get("operation") != "multiply_by_sqrt(2)^5_before_CRT" or bridge.get("exponent_selected_before_target_access") is not True:
        raise Gate1bEuclideanFiniteSmokeError("sqrt(2)^5 normalization bridge changed")

    scalar = spec["scalar_evaluation"]
    if (
        not isinstance(scalar, Mapping)
        or scalar.get("backend") != "QCDLoop"
        or scalar.get("version") != "2.1.0"
        or scalar.get("normalization_id") != "qcdloop_native_rGamma_divided"
        or scalar.get("mu_squared") != "1"
        or scalar.get("primary_precision") != "quadruple"
        or scalar.get("independent_holdout_precision") != "double"
        or scalar.get("analytic_continuation") != "Feynman_+i0"
        or scalar.get("expected_sheet") != "Euclidean_all_real"
    ):
        raise Gate1bEuclideanFiniteSmokeError("QCDLoop boundary changed")
    if scalar.get("finite_contraction") != {
        "box": "b0*I_epsilon^0+b1*I_epsilon^-1+b2*I_epsilon^-2",
        "bubble": "u0*I_epsilon^0+u1*I_epsilon^-1",
    }:
        raise Gate1bEuclideanFiniteSmokeError("finite Laurent contraction changed")

    target = spec["post_freeze_target"]
    if not isinstance(target, Mapping):
        raise Gate1bEuclideanFiniteSmokeError("post_freeze_target must be a mapping")
    if (
        target.get("local_import_module") != "autobcj_minireplay.bdk_adjacent_mhv_target"
        or target.get("source_id") != "hep-ph/9302280v1"
        or target.get("equations") != [7, 8, 10]
        or target.get("global_i_stripped") is not True
        or target.get("c_Gamma_stripped") is not True
        or target.get("scheme") != "FDH"
        or target.get("delta_R") != 0
        or target.get("pure_gluon") is not True
        or target.get("read_order") != "only_after_content_addressed_prediction_and_coefficients_are_frozen"
    ):
        raise Gate1bEuclideanFiniteSmokeError("BDK target boundary changed")
    _require_hash(target.get("target_module_source_sha256"), "target module source hash")
    for key in (
        "required_quad_absolute_error_at_most",
        "required_quad_relative_error_at_most",
        "required_double_relative_error_at_most",
    ):
        threshold = Decimal(target.get(key, "NaN"))
        if not threshold.is_finite() or threshold <= 0:
            raise Gate1bEuclideanFiniteSmokeError(f"invalid target threshold {key}")

    boundary = spec["claim_boundary"]
    if boundary != {
        "authorized_status": AUTHORIZED_STATUS,
        "euclidean_finite_smoke_complete": True,
        "pole_certificate_combined": False,
        "gate1b_complete": False,
        "gate1_complete": False,
        "function_level_reconstruction_complete": False,
        "non_euclidean_branch_verified": False,
        "exact_in_epsilon_amplitude_complete": False,
    }:
        raise Gate1bEuclideanFiniteSmokeError("claim boundary was promoted or changed")


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    try:
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise Gate1bEuclideanFiniteSmokeError(f"cannot read StageSpec: {exc}") from exc
    if not isinstance(raw, dict):
        raise Gate1bEuclideanFiniteSmokeError("StageSpec root must be a mapping")
    validate_stage_spec(raw)
    return json.loads(canonical_json_bytes(raw))


def stage_spec_hash(spec: Mapping[str, Any]) -> str:
    validate_stage_spec(spec)
    return canonical_json_hash(dict(spec))


def _strict_upstreams(spec: Mapping[str, Any]) -> dict[str, Any]:
    upstream = spec["upstream"]
    assembly_pin = upstream["graph_color_assembly_certificate"]
    assembly = read_artifact(_resolve(assembly_pin["path"]))
    if assembly["content_hash"] != assembly_pin["content_sha256"]:
        raise Gate1bEuclideanFiniteSmokeError("graph/color assembly pin is stale")
    assembly_verification = verify_graph_color_assembly_certificate(assembly)

    symbolic_pin = upstream["symbolic_reduction_manifest"]
    symbolic_path = _resolve(symbolic_pin["path"])
    symbolic_graph = verify_bundle_manifest(symbolic_path, bundle_root=symbolic_path.parent)
    symbolic_manifest = read_artifact(symbolic_path)
    if symbolic_manifest["content_hash"] != symbolic_pin["content_sha256"]:
        raise Gate1bEuclideanFiniteSmokeError("symbolic Kira manifest pin is stale")
    table_path = symbolic_path.parent / SYMBOLIC_TABLE_PATH
    table = read_artifact(table_path)
    verify_artifact(table)
    if table["content_hash"] != symbolic_pin["table_content_sha256"]:
        raise Gate1bEuclideanFiniteSmokeError("symbolic Kira table pin is stale")

    scalar_pin = upstream["scalar_toolchain_manifest"]
    scalar_path = _resolve(scalar_pin["path"])
    scalar_graph = verify_bundle_manifest(scalar_path, bundle_root=scalar_path.parent)
    scalar_manifest = read_artifact(scalar_path)
    if scalar_manifest["content_hash"] != scalar_pin["content_sha256"]:
        raise Gate1bEuclideanFiniteSmokeError("scalar toolchain manifest pin is stale")
    scalar_certificate_path = scalar_path.parent / "certificates/ScalarIntegralToolchainCertificate.json"
    scalar_certificate = read_artifact(scalar_certificate_path)
    verify_artifact(scalar_certificate)
    if scalar_certificate["content_hash"] != scalar_pin["certificate_content_sha256"]:
        raise Gate1bEuclideanFiniteSmokeError("scalar toolchain certificate pin is stale")

    p5_pin = upstream["shifted_pentagon_manifest"]
    p5_path = _resolve(p5_pin["path"])
    p5_graph = verify_bundle_manifest(p5_path, bundle_root=p5_path.parent)
    p5_manifest = read_artifact(p5_path)
    if p5_manifest["content_hash"] != p5_pin["content_sha256"]:
        raise Gate1bEuclideanFiniteSmokeError("shifted-pentagon manifest pin is stale")
    p5_certificate_path = p5_path.parent / (
        "shifted-pentagon-nlo/certificates/"
        "ShiftedPentagonNLOOmissionConditionalTheoremCertificate.json"
    )
    p5_certificate = read_artifact(p5_certificate_path)
    verify_artifact(p5_certificate)
    if p5_certificate["content_hash"] != p5_pin["theorem_content_sha256"]:
        raise Gate1bEuclideanFiniteSmokeError("shifted-pentagon theorem pin is stale")

    convention_pin = upstream["convention_spec"]
    convention_path = _resolve(convention_pin["path"])
    convention_hash = convention_spec_hash(load_convention_spec(convention_path))
    if convention_hash != convention_pin["canonical_sha256"]:
        raise Gate1bEuclideanFiniteSmokeError("convention pin is stale")

    worker_path = Path(inspect.getsourcefile(_family) or "")
    expected_worker_hash = upstream["low_level_graph_worker"]["source_sha256"]
    if not worker_path.is_file() or frozen_source_sha256(
        worker_path, expected_worker_hash
    ) != expected_worker_hash:
        raise Gate1bEuclideanFiniteSmokeError("low-level graph worker source pin is stale")
    if not callable(getattr(_family, "_compute_point_u_snapshot", None)):
        raise Gate1bEuclideanFiniteSmokeError("low-level graph snapshot worker is unavailable")

    registry = build_graph_color_registry(
        _family.DEFAULT_GRAPH_SPEC_PATH,
        convention_path=_family.DEFAULT_CONVENTION_PATH,
    )
    verify_graph_color_registry(
        registry,
        _family.DEFAULT_GRAPH_SPEC_PATH,
        convention_path=_family.DEFAULT_CONVENTION_PATH,
    )
    return {
        "assembly": assembly,
        "registry": registry,
        "symbolic_manifest_path": symbolic_path,
        "input_evidence": {
            "graph_color_assembly_certificate_sha256": assembly["content_hash"],
            "formula_coefficient_sha256": assembly_verification.coefficient_hash,
            "symbolic_reduction_manifest_sha256": symbolic_manifest["content_hash"],
            "symbolic_reduction_artifact_count": symbolic_graph.artifact_count,
            "symbolic_reduction_table_sha256": table["content_hash"],
            "scalar_toolchain_manifest_sha256": scalar_manifest["content_hash"],
            "scalar_toolchain_artifact_count": scalar_graph.artifact_count,
            "scalar_toolchain_certificate_sha256": scalar_certificate["content_hash"],
            "shifted_pentagon_manifest_sha256": p5_manifest["content_hash"],
            "shifted_pentagon_artifact_count": p5_graph.artifact_count,
            "shifted_pentagon_theorem_sha256": p5_certificate["content_hash"],
            "convention_canonical_sha256": convention_hash,
            "low_level_graph_worker_source_sha256": frozen_source_sha256(
                worker_path, expected_worker_hash
            ),
        },
    }


def _point_rows(spec: Mapping[str, Any], label: str) -> tuple[tuple[Fraction, Fraction], ...]:
    return tuple(
        (_fraction(row[0], label), _fraction(row[1], label))
        for row in spec["fixed_point"][label]
    )


def _fraction_mod(value: Fraction, prime: int) -> int:
    return value.numerator * pow(value.denominator % prime, -1, prime) % prime


def _make_point(spec: Mapping[str, Any], prime: int) -> SpinorPoint:
    lambdas = _point_rows(spec, "lambdas")
    tildes = _point_rows(spec, "tilde_lambdas")
    return SpinorPoint(
        prime=prime,
        square_root_two=canonical_modular_square_root(2, prime),
        imaginary_unit=canonical_modular_square_root(-1, prime),
        seed=9_302_280,
        attempt=0,
        parity_sheet="positive",
        lambdas=tuple(tuple(_fraction_mod(value, prime) for value in row) for row in lambdas),
        tilde_lambdas=tuple(tuple(_fraction_mod(value, prime) for value in row) for row in tildes),
    )


def _exact_kinematics_audit(spec: Mapping[str, Any]) -> dict[str, Any]:
    lambdas = _point_rows(spec, "lambdas")
    tildes = _point_rows(spec, "tilde_lambdas")

    def det(left: tuple[Fraction, Fraction], right: tuple[Fraction, Fraction]) -> Fraction:
        return left[0] * right[1] - left[1] * right[0]

    total_bispinor = [Fraction(0) for _ in range(4)]
    for left, right in zip(lambdas, tildes):
        total_bispinor[0] += left[0] * right[0]
        total_bispinor[1] += left[0] * right[1]
        total_bispinor[2] += left[1] * right[0]
        total_bispinor[3] += left[1] * right[1]
    expected = tuple(_fraction(value) for value in spec["fixed_point"]["adjacent_invariants"])
    rebuilt = tuple(
        det(lambdas[index], lambdas[(index + 1) % 5])
        * det(tildes[index], tildes[(index + 1) % 5])
        for index in range(5)
    )
    if any(total_bispinor) or rebuilt != expected or any(value >= 0 for value in rebuilt):
        raise Gate1bEuclideanFiniteSmokeError("fixed rational point failed exact kinematics")
    return {
        "point_id": spec["fixed_point"]["point_id"],
        "total_bispinor_matrix": ["0", "0", "0", "0"],
        "strict_momentum_conservation": True,
        "masslessness_from_rank_one_spinor_outer_products": True,
        "adjacent_invariants_exact": [
            {"name": name, "value": str(value)}
            for name, value in zip(INVARIANTS, rebuilt)
        ],
        "all_adjacent_invariants_negative": True,
    }


def _target_spec(spec: Mapping[str, Any]) -> dict[str, Any]:
    point = spec["fixed_point"]
    return {
        "helicities": point["helicities"],
        "reference_offset": point["reference_offset"],
        "canonical_word": point["canonical_word"],
        "emitted_ring_id": point["emitted_ring_id"],
    }


def _snapshot_jobs(
    spec: Mapping[str, Any], assembly: Mapping[str, Any], registry: Mapping[str, Any]
) -> dict[tuple[int, int], dict[str, Any]]:
    fields = spec["finite_fields"]
    primes = [*fields["crt_primes"], fields["sealed_fresh_holdout_prime"]]
    jobs = []
    keys = []
    target = _target_spec(spec)
    for prime in primes:
        point = _make_point(spec, prime)
        expected = tuple(
            _fraction_mod(_fraction(value), prime)
            for value in spec["fixed_point"]["adjacent_invariants"]
        )
        actual = tuple(mandelstam(point, index, (index + 1) % 5) for index in range(5))
        momentum_sum = tuple(sum(momentum[index] for momentum in point.momenta) % prime for index in range(4))
        if actual != expected or any(momentum_sum):
            raise Gate1bEuclideanFiniteSmokeError(f"GF({prime}) point failed exact reduction")
        for u in fields["construction_u"]:
            keys.append((prime, u))
            jobs.append((point.as_payload(), u, target, dict(assembly), dict(registry)))
    affinity = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else (os.cpu_count() or 1)
    workers = min(fields["graph_snapshot_worker_count"], affinity, len(jobs))
    with ProcessPoolExecutor(max_workers=workers) as executor:
        snapshots = list(executor.map(_family._compute_point_u_snapshot, jobs))
    return dict(zip(keys, snapshots))


def _prime_source_record(
    spec: Mapping[str, Any], prime: int, snapshots: Mapping[tuple[int, int], Mapping[str, Any]]
) -> tuple[dict[str, Any], dict[tuple[int, int, int, int, int], int]]:
    zero = snapshots[(prime, 0)]
    one = snapshots[(prime, 1)]
    regular_zero, _external_zero, contributors_zero, _ = _family._snapshot_source_maps(zero)
    regular_one, _external_one, contributors_one, _ = _family._snapshot_source_maps(one)
    support = set(contributors_zero) | set(contributors_one)
    required = spec["finite_fields"]["required_source_inventory_count"]
    if len(support) != required:
        raise Gate1bEuclideanFiniteSmokeError(
            f"GF({prime}) source support has {len(support)} entries, expected {required}"
        )
    affine = _family._affine_map(
        regular_zero,
        regular_one,
        prime,
        support=support,
        retain_zero=True,
    )
    records = []
    weights = {}
    for indices in sorted(affine):
        c0, c1 = affine[indices]
        u2 = (c0 + 2 * c1) % prime
        weights[indices] = u2
        records.append(
            {
                "indices": list(indices),
                "c0_mod_prime": c0,
                "c1_mod_prime": c1,
                "u2_mod_prime": u2,
                "source_graph_count": len(
                    contributors_zero.get(indices, set()) | contributors_one.get(indices, set())
                ),
            }
        )
    if len(records) != 472 or len(weights) != 472:
        raise Gate1bEuclideanFiniteSmokeError("complete c0/c1 inventory was not retained")
    graph_metadata = zero["graph_metadata"]
    if graph_metadata != one["graph_metadata"]:
        raise Gate1bEuclideanFiniteSmokeError("graph metadata depends on state count")
    graph_counts = {
        "nonzero_color_graphs": len(graph_metadata),
        "regular_graphs": sum(value["external_leg"] is None for value in graph_metadata.values()),
        "external_bubble_residue_graphs": sum(value["external_leg"] is not None for value in graph_metadata.values()),
    }
    if graph_counts != {
        "nonzero_color_graphs": 56,
        "regular_graphs": 31,
        "external_bubble_residue_graphs": 25,
    }:
        raise Gate1bEuclideanFiniteSmokeError("graph accounting changed")
    return (
        {
            "prime": prime,
            "square_root_two": _make_point(spec, prime).square_root_two,
            "imaginary_unit": _make_point(spec, prime).imaginary_unit,
            "graph_counts": graph_counts,
            "u0_graph_snapshot_sha256": _family._snapshot_signature(zero),
            "u1_graph_snapshot_sha256": _family._snapshot_signature(one),
            "source_inventory_count": len(records),
            "source_inventory_sha256": canonical_json_hash(
                [record["indices"] for record in records]
            ),
            "affine_c0_c1_records": records,
            "affine_c0_c1_sha256": canonical_json_hash(records),
        },
        weights,
    )


def _coefficient(series: Mapping[str, Any], power: int) -> int:
    value = series["coefficients_mod_prime"].get(f"epsilon^{power}", 0)
    if type(value) is not int:
        raise Gate1bEuclideanFiniteSmokeError("Laurent coefficient is not a residue")
    return value


def _reduce_prime_job(arguments: tuple[int, dict[tuple[int, int, int, int, int], int], dict[str, int], str, int]) -> dict[str, Any]:
    prime, weights, invariants, manifest_path, sqrt2 = arguments
    vector = specialize_and_reweight_symbolic_inventory(
        weights,
        invariants,
        prime,
        manifest_path=manifest_path,
        verify_raw_bundle=False,
    )
    if vector["source_inventory_count"] != 472 or set(vector["components"]) != set(MASTER_IDS):
        raise Gate1bEuclideanFiniteSmokeError("symbolic API returned an incomplete canonical vector")
    normalization = pow(sqrt2, 5, prime)
    p5_series = epsilon_series(GFRational.from_payload(vector["components"]["P5_Dplus2"]), through_power=2)
    if p5_series["epsilon_valuation"] < 1:
        raise Gate1bEuclideanFiniteSmokeError(f"GF({prime}) shifted pentagon valuation is below one")
    extracted: dict[str, dict[str, int]] = {}
    expansions: dict[str, Any] = {"P5_Dplus2": p5_series}
    for master in BOXES:
        expansion = epsilon_series(GFRational.from_payload(vector["components"][master]), through_power=2)
        expansions[master] = expansion
        extracted[master] = {
            f"b{power}": _coefficient(expansion, power) * normalization % prime
            for power in (0, 1, 2)
        }
    for master in BUBBLES:
        expansion = epsilon_series(GFRational.from_payload(vector["components"][master]), through_power=1)
        expansions[master] = expansion
        extracted[master] = {
            f"u{power}": _coefficient(expansion, power) * normalization % prime
            for power in (0, 1)
        }
    return {
        "prime": prime,
        "basis_id": vector["basis_id"],
        "coefficient_field": vector["coefficient_field"],
        "component_vector_sha256": vector["component_vector_sha256"],
        "weight_vector_sha256": vector["weight_vector_sha256"],
        "sqrt2_power_5_mod_prime": normalization,
        "p5_epsilon_valuation": p5_series["epsilon_valuation"],
        "laurent_expansions": expansions,
        "normalized_extracted_coefficients": extracted,
        "normalized_extracted_coefficients_sha256": canonical_json_hash(extracted),
    }


def _reduce_all_primes(
    spec: Mapping[str, Any], source_records: Mapping[int, Mapping[str, Any]], weights: Mapping[int, dict[tuple[int, int, int, int, int], int]], manifest_path: Path
) -> dict[int, dict[str, Any]]:
    invariant_q = dict(zip(INVARIANTS, (_fraction(value) for value in spec["fixed_point"]["adjacent_invariants"])))
    primes = [*spec["finite_fields"]["crt_primes"], spec["finite_fields"]["sealed_fresh_holdout_prime"]]
    jobs = [
        (
            prime,
            weights[prime],
            {name: _fraction_mod(value, prime) for name, value in invariant_q.items()},
            str(manifest_path),
            source_records[prime]["square_root_two"],
        )
        for prime in primes
    ]
    affinity = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else (os.cpu_count() or 1)
    workers = min(spec["finite_fields"]["graph_snapshot_worker_count"], affinity, len(jobs))
    with ProcessPoolExecutor(max_workers=workers) as executor:
        reduced = list(executor.map(_reduce_prime_job, jobs))
    return {record["prime"]: record for record in reduced}


def _component_order() -> tuple[tuple[str, str], ...]:
    return tuple(
        [(master, f"b{power}") for master in BOXES for power in (0, 1, 2)]
        + [(master, f"u{power}") for master in BUBBLES for power in (0, 1)]
    )


def _reconstruct_coefficients(
    spec: Mapping[str, Any], reduced: Mapping[int, Mapping[str, Any]]
) -> tuple[dict[str, dict[str, tuple[int, int]]], dict[str, Any]]:
    fields = spec["finite_fields"]
    primes = fields["crt_primes"]
    fresh = fields["sealed_fresh_holdout_prime"]
    A = int(fields["reconstruction"]["numerator_bound"])
    B = int(fields["reconstruction"]["denominator_bound"])
    reconstructed: dict[str, dict[str, tuple[int, int]]] = {master: {} for master in (*BOXES, *BUBBLES)}
    records = []
    for master, label in _component_order():
        residues = [reduced[prime]["normalized_extracted_coefficients"][master][label] for prime in primes]
        residue, modulus = chinese_remainder(residues, primes)
        numerator, denominator = rational_reconstruct(
            residue,
            modulus,
            numerator_bound=A,
            denominator_bound=B,
        )
        expected_fresh = rational_mod(numerator, denominator, fresh)
        actual_fresh = reduced[fresh]["normalized_extracted_coefficients"][master][label]
        if expected_fresh != actual_fresh:
            raise Gate1bEuclideanFiniteSmokeError(
                f"fresh-prime holdout failed at {master}.{label}"
            )
        reconstructed[master][label] = (numerator, denominator)
        records.append(
            {
                "component": f"{master}.{label}",
                "crt_residue": residue,
                "crt_modulus": modulus,
                "numerator": numerator,
                "denominator": denominator,
                "within_declared_bounds": abs(numerator) <= A and denominator <= B,
                "fresh_prime": fresh,
                "fresh_predicted_residue": expected_fresh,
                "fresh_direct_residue": actual_fresh,
                "fresh_holdout_passed": True,
            }
        )
    return reconstructed, {
        "method": "componentwise_bounded_extended_Euclidean_after_CRT",
        "crt_primes": list(primes),
        "crt_modulus": math.prod(primes),
        "numerator_bound": A,
        "denominator_bound": B,
        "uniqueness_inequality_2AB_lt_M": 2 * A * B < math.prod(primes),
        "component_count": len(records),
        "components": records,
        "fresh_prime": fresh,
        "fresh_component_holdout_count": len(records),
        "all_fresh_component_holdouts_passed": True,
    }


def _fraction_text(pair: tuple[int, int]) -> str:
    numerator, denominator = pair
    return str(numerator) if denominator == 1 else f"{numerator}/{denominator}"


def _decimal_argument(value: Fraction) -> str:
    with localcontext() as context:
        context.prec = 70
        return str(Decimal(value.numerator) / Decimal(value.denominator))


def _assemble_qcdloop(
    spec: Mapping[str, Any], reconstructed: Mapping[str, Mapping[str, tuple[int, int]]], precision: str
) -> dict[str, Any]:
    invariants = dict(zip(INVARIANTS, (_fraction(value) for value in spec["fixed_point"]["adjacent_invariants"])))
    contributions = []
    with localcontext() as context:
        context.prec = 90 if precision == "quadruple" else 50
        total_real = Decimal(0)
        total_imag = Decimal(0)

        def scaled(pair: tuple[int, int], value: Decimal) -> Decimal:
            return Decimal(pair[0]) * value / Decimal(pair[1])

        for master, (s_name, t_name, mass_name) in BOXES.items():
            s, t, mass = invariants[s_name], invariants[t_name], invariants[mass_name]
            result = evaluate_scalar_integral(
                "box",
                mu_R_squared="1",
                masses_squared=("0", "0", "0", "0"),
                invariants=("0", "0", "0", _decimal_argument(mass), _decimal_argument(s), _decimal_argument(t)),
                precision=precision,
            )
            b0, b1, b2 = (reconstructed[master][f"b{power}"] for power in (0, 1, 2))
            real = scaled(b0, result.coefficient(0).real) + scaled(b1, result.coefficient(-1).real) + scaled(b2, result.coefficient(-2).real)
            imag = scaled(b0, result.coefficient(0).imag) + scaled(b1, result.coefficient(-1).imag) + scaled(b2, result.coefficient(-2).imag)
            total_real += real
            total_imag += imag
            contributions.append(
                {
                    "master": master,
                    "topology": "one_mass_box",
                    "kinematics": {"s": str(s), "t": str(t), "M": str(mass)},
                    "qcdloop_arguments": {
                        "masses_squared": ["0", "0", "0", "0"],
                        "invariants": ["0", "0", "0", str(mass), str(s), str(t)],
                    },
                    "coefficient_expansion": {f"b{power}": _fraction_text(reconstructed[master][f"b{power}"]) for power in (0, 1, 2)},
                    "qcdloop_laurent": result.as_payload(),
                    "finite_contraction": "b0*I_0+b1*I_-1+b2*I_-2",
                    "finite_contribution": {"real": str(real), "imag": str(imag)},
                }
            )
        for master, invariant_name in BUBBLES.items():
            invariant = invariants[invariant_name]
            result = evaluate_scalar_integral(
                "bubble",
                mu_R_squared="1",
                masses_squared=("0", "0"),
                invariants=(_decimal_argument(invariant),),
                precision=precision,
            )
            u0, u1 = (reconstructed[master][f"u{power}"] for power in (0, 1))
            real = scaled(u0, result.coefficient(0).real) + scaled(u1, result.coefficient(-1).real)
            imag = scaled(u0, result.coefficient(0).imag) + scaled(u1, result.coefficient(-1).imag)
            total_real += real
            total_imag += imag
            contributions.append(
                {
                    "master": master,
                    "topology": "massless_bubble",
                    "kinematics": {"s": str(invariant)},
                    "qcdloop_arguments": {"masses_squared": ["0", "0"], "invariants": [str(invariant)]},
                    "coefficient_expansion": {f"u{power}": _fraction_text(reconstructed[master][f"u{power}"]) for power in (0, 1)},
                    "qcdloop_laurent": result.as_payload(),
                    "finite_contraction": "u0*I_0+u1*I_-1",
                    "finite_contribution": {"real": str(real), "imag": str(imag)},
                }
            )
    if total_imag != 0:
        raise Gate1bEuclideanFiniteSmokeError(f"{precision} Euclidean prediction acquired an imaginary part")
    return {
        "precision": precision,
        "backend": "QCDLoop",
        "backend_version": "2.1.0",
        "normalization_id": "qcdloop_native_rGamma_divided",
        "mu_squared": "1",
        "analytic_continuation": "+i0",
        "sheet": "Euclidean_all_adjacent_invariants_negative",
        "master_contributions": contributions,
        "finite_prediction": {"real": str(total_real), "imag": str(total_imag)},
    }


def _input_payload(spec: Mapping[str, Any], upstreams: Mapping[str, Any]) -> dict[str, Any]:
    fields = spec["finite_fields"]
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "upstream_artifacts": upstreams["input_evidence"],
        "fixed_rational_point_audit": _exact_kinematics_audit(spec),
        "predeclared_finite_field_schedule": {
            "crt_primes": fields["crt_primes"],
            "sealed_fresh_holdout_prime": fields["sealed_fresh_holdout_prime"],
            "all_primes_1_mod_8": True,
            "construction_u": fields["construction_u"],
            "evaluation_u": fields["evaluation_u"],
            "full_source_inventory_count": fields["required_source_inventory_count"],
            "parallel_worker_ceiling": fields["graph_snapshot_worker_count"],
            "schedule_frozen_before_graph_evaluation": True,
        },
        "normalization_bridge_frozen_before_target": spec["reduction"]["normalization_bridge"],
        "qcdloop_normalization": normalization_contract(),
        "target_boundary": {
            "target_module_imported": False,
            "target_value_read": False,
            "known_answer_used_by_solver": False,
            "post_freeze_local_import_required": True,
        },
    }


def _prediction_payload(spec: Mapping[str, Any], upstreams: Mapping[str, Any]) -> dict[str, Any]:
    snapshots = _snapshot_jobs(spec, upstreams["assembly"], upstreams["registry"])
    fields = spec["finite_fields"]
    primes = [*fields["crt_primes"], fields["sealed_fresh_holdout_prime"]]
    source_records: dict[int, dict[str, Any]] = {}
    weights: dict[int, dict[tuple[int, int, int, int, int], int]] = {}
    for prime in primes:
        source_records[prime], weights[prime] = _prime_source_record(spec, prime, snapshots)
    inventory_hashes = {record["source_inventory_sha256"] for record in source_records.values()}
    if len(inventory_hashes) != 1:
        raise Gate1bEuclideanFiniteSmokeError("source inventory changed across primes")

    reduced = _reduce_all_primes(spec, source_records, weights, upstreams["symbolic_manifest_path"])
    reconstructed, reconstruction = _reconstruct_coefficients(spec, reduced)
    exact_coefficients = {
        master: {label: _fraction_text(pair) for label, pair in values.items()}
        for master, values in reconstructed.items()
    }
    quad = _assemble_qcdloop(spec, reconstructed, "quadruple")
    double = _assemble_qcdloop(spec, reconstructed, "double")
    prime_evidence = []
    for prime in primes:
        role = "crt_training" if prime in fields["crt_primes"] else "sealed_fresh_holdout"
        prime_evidence.append(
            {
                "role": role,
                "source_family": source_records[prime],
                "symbolic_reduction": reduced[prime],
            }
        )
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "point_id": spec["fixed_point"]["point_id"],
        "helicity_id": "adjacent_mhv",
        "full_prime_evidence": prime_evidence,
        "common_472_source_inventory_sha256": next(iter(inventory_hashes)),
        "rational_reconstruction": reconstruction,
        "exact_normalized_laurent_coefficients": exact_coefficients,
        "exact_normalized_laurent_coefficients_sha256": canonical_json_hash(exact_coefficients),
        "shifted_pentagon_scope": {
            "minimum_observed_epsilon_valuation": min(record["p5_epsilon_valuation"] for record in reduced.values()),
            "required_minimum_epsilon_valuation": 1,
            "every_prime_passed": True,
            "six_dimensional_integral_holomorphic_at_epsilon_zero_from_frozen_theorem": True,
            "finite_contribution_zero_in_this_smoke": True,
            "unconditional_function_level_omission_authorized": False,
        },
        "normalization_bridge": {
            **spec["reduction"]["normalization_bridge"],
            "sqrt2_exponent": 5,
            "applied_before_CRT": True,
        },
        "qcdloop_quadruple": quad,
        "qcdloop_double_holdout": double,
        "pre_target_freeze": {
            "target_module_imported": False,
            "target_value_read": False,
            "all_25_coefficients_frozen_here": True,
            "quadruple_prediction_frozen_here": True,
            "double_prediction_frozen_here": True,
        },
        "claim_boundary": spec["claim_boundary"],
    }


def build_pre_target_artifacts(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> dict[str, dict[str, Any]]:
    spec = load_stage_spec(spec_path)
    spec_hash = stage_spec_hash(spec)
    upstreams = _strict_upstreams(spec)
    stage = make_artifact(
        artifact_type=STAGE_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload={"stage_spec": spec},
        upstream_hashes=[],
    )
    input_artifact = make_artifact(
        artifact_type=INPUT_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload=_input_payload(spec, upstreams),
        upstream_hashes=[stage["content_hash"]],
    )
    prediction = make_artifact(
        artifact_type=PREDICTION_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload=_prediction_payload(spec, upstreams),
        upstream_hashes=[input_artifact["content_hash"]],
    )
    return {STAGE_PATH: stage, INPUT_PATH: input_artifact, PREDICTION_PATH: prediction}


def _target_point_payload(spec: Mapping[str, Any]) -> dict[str, Any]:
    point = spec["fixed_point"]
    return {
        "point_id": point["point_id"],
        "helicities": point["helicities"],
        "lambdas": point["lambdas"],
        "tilde_lambdas": point["tilde_lambdas"],
        "adjacent_invariants": point["adjacent_invariants"],
    }


def _comparison_payload(
    spec: Mapping[str, Any], prediction: Mapping[str, Any], target_payload: Mapping[str, Any]
) -> dict[str, Any]:
    target = Decimal(target_payload["finite_target"]["real"])
    quad_record = prediction["payload"]["qcdloop_quadruple"]["finite_prediction"]
    double_record = prediction["payload"]["qcdloop_double_holdout"]["finite_prediction"]
    quad = Decimal(quad_record["real"])
    double = Decimal(double_record["real"])
    quad_imag = abs(Decimal(quad_record["imag"]))
    double_imag = abs(Decimal(double_record["imag"]))
    with localcontext() as context:
        context.prec = 90
        quad_abs = abs(quad - target)
        quad_rel = quad_abs / abs(target)
        double_abs = abs(double - target)
        double_rel = double_abs / abs(target)
    target_spec = spec["post_freeze_target"]
    quad_abs_limit = Decimal(target_spec["required_quad_absolute_error_at_most"])
    quad_rel_limit = Decimal(target_spec["required_quad_relative_error_at_most"])
    double_rel_limit = Decimal(target_spec["required_double_relative_error_at_most"])
    passed = (
        quad_abs <= quad_abs_limit
        and quad_rel <= quad_rel_limit
        and double_rel <= double_rel_limit
        and quad_imag == 0
        and double_imag == 0
    )
    comparison = {
        "target_real": str(target),
        "quadruple_prediction_real": str(quad),
        "quadruple_absolute_error": str(quad_abs),
        "quadruple_relative_error": str(quad_rel),
        "quadruple_imaginary_absolute_error": str(quad_imag),
        "quadruple_absolute_error_limit": str(quad_abs_limit),
        "quadruple_relative_error_limit": str(quad_rel_limit),
        "double_prediction_real": str(double),
        "double_absolute_error": str(double_abs),
        "double_relative_error": str(double_rel),
        "double_imaginary_absolute_error": str(double_imag),
        "double_relative_error_limit": str(double_rel_limit),
        "quadruple_passed": quad_abs <= quad_abs_limit and quad_rel <= quad_rel_limit and quad_imag == 0,
        "double_independent_holdout_passed": double_rel <= double_rel_limit and double_imag == 0,
        "passed": passed,
    }
    if not passed:
        raise Gate1bEuclideanFiniteSmokeError(
            "BDK finite comparison failed: "
            f"prediction={quad}, target={target}, difference={quad - target}"
        )
    return comparison


def build_bundle_artifacts(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> dict[str, dict[str, Any]]:
    artifacts = build_pre_target_artifacts(spec_path)
    stage = artifacts[STAGE_PATH]
    spec = stage["payload"]["stage_spec"]
    prediction = artifacts[PREDICTION_PATH]

    # Deliberately local: no BDK target module is imported while constructing
    # the graph/reduction/QCDLoop prediction above.
    module_name = spec["post_freeze_target"]["local_import_module"]
    target_source = ROOT / "src" / Path(*module_name.split("."))
    target_source = target_source.with_suffix(".py")
    target_source_hash = _sha256_file(target_source)
    if target_source_hash != spec["post_freeze_target"]["target_module_source_sha256"]:
        raise Gate1bEuclideanFiniteSmokeError("isolated BDK target source pin is stale")
    target_module = importlib.import_module(module_name)
    target_value = target_module.evaluate_bdk_adjacent_mhv_target(
        _target_point_payload(spec),
        mu_squared=1,
        delta_R=0,
        dps=80,
    )
    target_snapshot = make_artifact(
        artifact_type=TARGET_ARTIFACT_TYPE,
        spec_hash=stage["spec_hash"],
        payload={
            "schema_version": 1,
            "prediction_content_sha256_frozen_before_import": prediction["content_hash"],
            "target_module": module_name,
            "target_module_source_sha256": target_source_hash,
            "read_order_contract_satisfied": True,
            "bdk_target": target_value,
            "comparison": _comparison_payload(spec, prediction, target_value),
        },
        upstream_hashes=[prediction["content_hash"]],
    )
    comparison = target_snapshot["payload"]["comparison"]
    certificate = make_artifact(
        artifact_type=CERTIFICATE_ARTIFACT_TYPE,
        spec_hash=stage["spec_hash"],
        payload={
            "schema_version": 1,
            "stage_id": spec["stage_id"],
            "status": AUTHORIZED_STATUS,
            "prediction_content_sha256": prediction["content_hash"],
            "target_snapshot_content_sha256": target_snapshot["content_hash"],
            "coefficient_count": prediction["payload"]["rational_reconstruction"]["component_count"],
            "crt_prime_count": len(spec["finite_fields"]["crt_primes"]),
            "fresh_prime_component_holdout_count": prediction["payload"]["rational_reconstruction"]["fresh_component_holdout_count"],
            "full_472_c0_c1_inventory_at_every_prime": True,
            "p5_valuation_at_least_one_at_every_prime": True,
            "qcdloop_quadruple_and_double_evaluated": True,
            "post_freeze_target_comparison": comparison,
            "branch_and_normalization": {
                "analytic_continuation": "+i0",
                "sheet": "Euclidean_all_adjacent_invariants_negative",
                "qcdloop_normalization_id": "qcdloop_native_rGamma_divided",
                "global_i_stripped": True,
                "c_Gamma_stripped": True,
                "sqrt2_power_5_bridge_applied": True,
            },
            "authorization": {
                "euclidean_finite_smoke_complete": True,
                "pole_certificate_combined": False,
                "gate1b_complete": False,
                "gate1_complete": False,
            },
            "claim_boundary": spec["claim_boundary"],
        },
        upstream_hashes=[target_snapshot["content_hash"]],
    )
    artifacts[TARGET_PATH] = target_snapshot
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
        metadata={"stage_id": "5pt-gate1b-euclidean-finite-smoke-v1"},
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


def _cheap_semantic_verification(
    artifacts: Mapping[str, Mapping[str, Any]], spec: Mapping[str, Any]
) -> None:
    expected_types = {
        STAGE_PATH: STAGE_ARTIFACT_TYPE,
        INPUT_PATH: INPUT_ARTIFACT_TYPE,
        PREDICTION_PATH: PREDICTION_ARTIFACT_TYPE,
        TARGET_PATH: TARGET_ARTIFACT_TYPE,
        CERTIFICATE_PATH: CERTIFICATE_ARTIFACT_TYPE,
    }
    for path, artifact_type in expected_types.items():
        artifact = artifacts[path]
        verify_artifact(artifact)
        if artifact["artifact_type"] != artifact_type:
            raise Gate1bEuclideanFiniteSmokeError(f"wrong artifact type at {path}")
    if artifacts[STAGE_PATH]["payload"]["stage_spec"] != spec:
        raise Gate1bEuclideanFiniteSmokeError("bundled StageSpec differs from live source truth")
    prediction = artifacts[PREDICTION_PATH]["payload"]
    reconstruction = prediction["rational_reconstruction"]
    if (
        reconstruction.get("component_count") != 25
        or reconstruction.get("fresh_component_holdout_count") != 25
        or reconstruction.get("all_fresh_component_holdouts_passed") is not True
        or any(record.get("fresh_holdout_passed") is not True for record in reconstruction.get("components", []))
    ):
        raise Gate1bEuclideanFiniteSmokeError("rational reconstruction/fresh holdout claim is invalid")
    prime_evidence = prediction.get("full_prime_evidence", [])
    expected_prime_count = len(spec["finite_fields"]["crt_primes"]) + 1
    if len(prime_evidence) != expected_prime_count:
        raise Gate1bEuclideanFiniteSmokeError("prime evidence count changed")
    for record in prime_evidence:
        source = record.get("source_family", {})
        reduction = record.get("symbolic_reduction", {})
        if source.get("source_inventory_count") != 472 or len(source.get("affine_c0_c1_records", [])) != 472:
            raise Gate1bEuclideanFiniteSmokeError("full 472-source c0/c1 evidence is missing")
        if reduction.get("p5_epsilon_valuation", 0) < 1:
            raise Gate1bEuclideanFiniteSmokeError("shifted pentagon valuation claim was weakened")
    target = artifacts[TARGET_PATH]["payload"]
    if target.get("prediction_content_sha256_frozen_before_import") != artifacts[PREDICTION_PATH]["content_hash"] or target.get("read_order_contract_satisfied") is not True:
        raise Gate1bEuclideanFiniteSmokeError("post-freeze target boundary is invalid")
    comparison = target.get("comparison", {})
    if comparison.get("passed") is not True or comparison.get("quadruple_passed") is not True or comparison.get("double_independent_holdout_passed") is not True:
        raise Gate1bEuclideanFiniteSmokeError("finite numerical comparison is not certified")
    certificate = artifacts[CERTIFICATE_PATH]["payload"]
    if certificate.get("status") != AUTHORIZED_STATUS or certificate.get("claim_boundary") != spec["claim_boundary"]:
        raise Gate1bEuclideanFiniteSmokeError("certificate status/scope changed")
    if certificate.get("authorization") != {
        "euclidean_finite_smoke_complete": True,
        "pole_certificate_combined": False,
        "gate1b_complete": False,
        "gate1_complete": False,
    }:
        raise Gate1bEuclideanFiniteSmokeError("certificate promoted Gate 1b or Gate 1")


def verify_bundle(
    manifest_path: str | Path = DEFAULT_MANIFEST_PATH,
    *,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    strict_regeneration: bool = True,
) -> Gate1bEuclideanFiniteSmokeVerification:
    paths = (STAGE_PATH, INPUT_PATH, PREDICTION_PATH, TARGET_PATH, CERTIFICATE_PATH)
    root = Path(artifact_root)
    actual = {path: read_artifact(root / path) for path in paths}
    manifest = read_artifact(manifest_path)
    verify_bundle_manifest(manifest, actual)
    spec = load_stage_spec(spec_path)
    _cheap_semantic_verification(actual, spec)
    if strict_regeneration:
        expected_artifacts, expected_manifest = build_bundle(spec_path)
        if canonical_json_bytes(manifest) != canonical_json_bytes(expected_manifest):
            raise Gate1bEuclideanFiniteSmokeError("manifest differs from strict live regeneration")
        for path, expected in expected_artifacts.items():
            if canonical_json_bytes(actual[path]) != canonical_json_bytes(expected):
                raise Gate1bEuclideanFiniteSmokeError(f"{path} differs from strict live regeneration")
    certificate = actual[CERTIFICATE_PATH]
    comparison = certificate["payload"]["post_freeze_target_comparison"]
    return Gate1bEuclideanFiniteSmokeVerification(
        manifest_hash=manifest["content_hash"],
        certificate_hash=certificate["content_hash"],
        spec_hash=certificate["spec_hash"],
        prediction_hash=actual[PREDICTION_PATH]["content_hash"],
        target_hash=actual[TARGET_PATH]["content_hash"],
        coefficient_count=certificate["payload"]["coefficient_count"],
        crt_prime_count=certificate["payload"]["crt_prime_count"],
        fresh_holdout_count=certificate["payload"]["fresh_prime_component_holdout_count"],
        quad_absolute_error=comparison["quadruple_absolute_error"],
        quad_relative_error=comparison["quadruple_relative_error"],
        double_relative_error=comparison["double_relative_error"],
        status=certificate["payload"]["status"],
        gate1b_complete=certificate["payload"]["authorization"]["gate1b_complete"],
        gate1_complete=certificate["payload"]["authorization"]["gate1_complete"],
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
        path = write_bundle(args.manifest, artifact_root=args.artifact_root, spec_path=args.spec)
        print(path)
    else:
        result = verify_bundle(
            args.manifest,
            artifact_root=args.artifact_root,
            spec_path=args.spec,
            strict_regeneration=not args.no_regenerate,
        )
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
    "INPUT_PATH",
    "PREDICTION_PATH",
    "STAGE_PATH",
    "TARGET_PATH",
    "Gate1bEuclideanFiniteSmokeError",
    "Gate1bEuclideanFiniteSmokeVerification",
    "build_bundle",
    "build_bundle_artifacts",
    "build_pre_target_artifacts",
    "load_stage_spec",
    "stage_spec_hash",
    "validate_stage_spec",
    "verify_bundle",
    "write_bundle",
]
