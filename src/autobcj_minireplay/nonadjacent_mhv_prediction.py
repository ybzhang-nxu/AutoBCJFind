"""Target-unread nonadjacent-MHV pole/scheme prediction.

This stage consumes the exact ``(-,+,-,+,+)`` affine source family, the
answer-blind Path-B agreement certificate, and the shared symbolic 472-row
Kira quotient.  It independently certifies the nonadjacent Parke--Taylor tree,
forms FDH and HV vectors from ``c0+c1*u``, and freezes their formal Laurent
prediction.  No finite five-gluon target module is imported.
"""

from __future__ import annotations

import ast
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
import json
import os
from pathlib import Path
from typing import Any, Mapping, Sequence

import yaml

from . import mhv_pole_scheme_gate as _pole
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
from .conventions import (
    convention_spec_hash,
    load_convention_spec,
    massless_gluon_pole_bridge,
)
from .helicity_kinematics import (
    SpinorPoint,
    helicity_polarization,
    parke_taylor_mhv,
)
from .stage04i.explicit_tree import T2_BACKEND_ID, explicit_tree_amplitude


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/nonadjacent_mhv_ten_point_prediction_5pt.yaml"
DEFAULT_ARTIFACT_ROOT = ROOT / "artifacts"
DEFAULT_MANIFEST_PATH = (
    DEFAULT_ARTIFACT_ROOT / "nonadjacent_mhv_ten_point_prediction_bundle.json"
)

STAGE_PATH = "nonadjacent-mhv-ten-point-prediction/dag/stage_spec.json"
EVIDENCE_PATH = "nonadjacent-mhv-ten-point-prediction/dag/input_and_tree_evidence.json"
PREDICTION_PATH = "nonadjacent-mhv-ten-point-prediction/dag/pre_target_prediction.json"
CERTIFICATE_PATH = (
    "nonadjacent-mhv-ten-point-prediction/certificates/"
    "NonadjacentMHVTenPointPredictionCertificate.json"
)

STAGE_ARTIFACT_TYPE = "NonadjacentMHVTenPointPredictionStageSpec"
EVIDENCE_ARTIFACT_TYPE = "NonadjacentMHVTenPointInputAndTreeEvidence"
PREDICTION_ARTIFACT_TYPE = "NonadjacentMHVTenPointPreTargetPrediction"
CERTIFICATE_ARTIFACT_TYPE = "NonadjacentMHVTenPointPredictionCertificate"
STATUS = "NONADJACENT_MHV_TEN_POINT_POLE_SCHEME_PREDICTION_FROZEN_TARGET_UNREAD"

PRIME = _pole.PRIME
POINT_IDS = _pole.POINT_IDS
HELICITIES = (-1, 1, -1, 1, 1)
NEGATIVE_LEGS = (0, 2)
FORBIDDEN_TARGET_MODULES = (
    "autobcj_minireplay.bdk_adjacent_mhv_target",
    "autobcj_minireplay.mhv_universal_pole_target",
    "autobcj_minireplay.all_plus_benchmark",
    "autobcj_minireplay.single_minus_bdk_target",
)

PROFILE_DATA_PATH = (
    ROOT
    / "artifacts/amplitude-profile-integrand-family-mhv-nonadjacent-10pt/"
    "AmplitudeProfileIntegrandFamilyData.json"
)
PROFILE_CERTIFICATE_PATH = (
    ROOT
    / "artifacts/amplitude-profile-integrand-family-mhv-nonadjacent-10pt/"
    "AmplitudeProfileIntegrandFamilyCertificate.json"
)
PATH_B_INPUT_PATH = (
    ROOT
    / "artifacts/path-b-cut-extraction-mhv-nonadjacent-10pt/"
    "PathBCutSolverInput.json"
)
PATH_B_EXTRACTION_PATH = (
    ROOT
    / "artifacts/path-b-cut-extraction-mhv-nonadjacent-10pt/"
    "PathBCoefficientExtraction.json"
)
PATH_B_CERTIFICATE_PATH = (
    ROOT
    / "artifacts/path-b-cut-extraction-mhv-nonadjacent-10pt/"
    "PathAPathBAgreementCertificate.json"
)
SYMBOLIC_MANIFEST_PATH = ROOT / "artifacts/symbolic_dynamic_kira_5pt_reduction_bundle.json"
SYMBOLIC_TABLE_PATH = (
    ROOT
    / "artifacts/symbolic-dynamic-kira/certificates/"
    "SymbolicDynamicKiraReductionTable.json"
)
SYMBOLIC_CERTIFICATE_PATH = (
    ROOT
    / "artifacts/symbolic-dynamic-kira/certificates/"
    "SymbolicDynamicKiraReductionCertificate.json"
)
HELICITY_BUNDLE_PATH = ROOT / "artifacts/helicity-kinematics/bundle.json"
HELICITY_POINT_PATH = (
    ROOT / "artifacts/helicity-kinematics/artifacts/kinematics_point_manifest.json"
)
CONVENTION_SPEC_PATH = ROOT / "specs/conventions_5pt.yaml"
COLOR_CERTIFICATE_PATH = (
    ROOT / "artifacts/graph-color-assembly/graph_color_assembly_certificate.json"
)
LSZ_ROOT = ROOT / "artifacts/external-bubble-lsz-projection"
LSZ_CERTIFICATE_PATH = (
    LSZ_ROOT / "certificates/ScopedExternalBubbleLSZAuthorizationCertificate.json"
)
LSZ_SOURCE_PATH = LSZ_ROOT / "dag/primary_source_evidence.json"
LSZ_INPUT_PATH = LSZ_ROOT / "dag/graph_and_tree_input_evidence.json"
LSZ_PROJECTION_PATH = LSZ_ROOT / "dag/lsz_linear_projection.json"


class NonadjacentMHVPredictionError(ValueError):
    """Raised when lineage, tree, Laurent, or target-isolation checks fail."""


@dataclass(frozen=True)
class NonadjacentMHVPredictionVerification:
    spec_hash: str
    manifest_hash: str
    evidence_hash: str
    prediction_hash: str
    certificate_hash: str
    point_count: int
    residual_manifest_hash: str
    status: str
    finite_target_verified: bool
    external_field_equivalence_complete: bool


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise NonadjacentMHVPredictionError(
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
            "observable",
            "tree_audit",
            "dimension_and_normalization",
            "universal_prediction",
            "target_boundary",
            "claim_boundary",
        },
        "NonadjacentMHVPredictionSpec",
    )
    if spec["schema_version"] != 1 or spec["stage_id"] != (
        "5pt-nonadjacent-mhv-ten-point-pole-scheme-prediction-v1"
    ):
        raise NonadjacentMHVPredictionError("unsupported nonadjacent-MHV StageSpec")
    upstream = spec["upstream"]
    _exact_keys(
        upstream,
        {
            "profile_spec_sha256",
            "profile_data_sha256",
            "profile_certificate_sha256",
            "path_b_spec_sha256",
            "path_b_input_sha256",
            "path_b_extraction_sha256",
            "path_b_certificate_sha256",
            "symbolic_manifest_sha256",
            "symbolic_table_sha256",
            "symbolic_certificate_sha256",
            "helicity_bundle_sha256",
            "helicity_point_manifest_sha256",
            "convention_spec_sha256",
            "color_certificate_sha256",
            "lsz_spec_sha256",
            "lsz_certificate_sha256",
        },
        "upstream",
    )
    for key, value in upstream.items():
        if (
            not isinstance(value, str)
            or len(value) != 64
            or value != value.lower()
            or any(character not in "0123456789abcdef" for character in value)
        ):
            raise NonadjacentMHVPredictionError(f"upstream.{key} is not a SHA-256")
    if spec["observable"] != {
        "ring_id": "R_12345",
        "leading_single_trace_id": "S_12345",
        "helicity_id": "mhv_nonadjacent",
        "helicities": list(HELICITIES),
        "negative_legs_one_based": [1, 3],
        "point_ids": list(POINT_IDS),
        "graph_definition": "LSZ_amputated_on_shell_graph_set",
    }:
        raise NonadjacentMHVPredictionError("nonadjacent-MHV observable changed")
    if spec["tree_audit"] != {
        "backend": "T2_explicit_planar_three_and_four_gluon_diagrams",
        "primary_reference_offset": 1,
        "alternate_reference_offset": 2,
        "normalization": "sqrt(2)^3*A5_T2=ParkeTaylor_-+-++",
        "ward_legs": [1, 2, 3, 4, 5],
        "known_one_loop_answer_access": "forbidden",
    }:
        raise NonadjacentMHVPredictionError("nonadjacent tree-audit contract changed")
    if spec["dimension_and_normalization"] != {
        "D_loop": "d=4-2*epsilon",
        "FDH": "D_spin=4_and_u=2",
        "HV": "D_spin=D_loop_and_u=d-2",
        "affine_source_rule": "weight(d,u)=c0+c1*u",
        "loop_normalization": "multiply_regular_integral_result_by_sqrt(2)^5",
        "scalar_basis": "exact_shifted_scalar_5pt_v2",
        "scalar_integral_factor": "cGamma",
    }:
        raise NonadjacentMHVPredictionError("dimension/normalization contract changed")
    if spec["universal_prediction"] != {
        "multiplicity": 5,
        "b0": "11/3",
        "bare_double_pole_rule": "-multiplicity_times_tree",
        "bare_adjacent_log_rule": "+1_times_tree_for_each_adjacent_invariant",
        "bare_constant_single_pole_rule": "-b0_times_tree",
        "FDH_to_HV_finite_shift_rule": "-1/3_times_tree",
        "formal_finite_remainder_retained_not_target_compared": True,
    }:
        raise NonadjacentMHVPredictionError("universal prediction contract changed")
    boundary = spec["target_boundary"]
    if boundary != {
        "prediction_frozen_before_any_external_target": True,
        "finite_BDK_target_present": False,
        "finite_BDK_target_imported": False,
        "forbidden_target_modules": list(FORBIDDEN_TARGET_MODULES),
    }:
        raise NonadjacentMHVPredictionError("finite-target boundary changed")
    claim = spec["claim_boundary"]
    true_keys = {
        "nonadjacent_tree_audit_complete",
        "affine_graph_source_holdouts_complete",
        "regular_path_A_B_MI_vector_agreement_complete",
        "universal_pole_scheme_prediction_complete",
        "prediction_frozen_target_unread",
        "formula_shaped_ansatz_only",
        "lsz_amputated_observable_definition_complete",
    }
    _exact_keys(
        claim,
        true_keys
        | {
            "finite_BDK_target_verified",
            "finite_remainder_benchmark_complete",
            "external_field_equivalence_complete",
            "unregulated_56_graph_integration_equivalence_claimed",
            "general_ansatz_complete",
            "gate1_complete",
        },
        "claim_boundary",
    )
    if any(claim[key] is not True for key in true_keys) or any(
        claim[key] for key in set(claim) - true_keys
    ):
        raise NonadjacentMHVPredictionError("claim boundary was weakened or promoted")


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    try:
        parsed = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise NonadjacentMHVPredictionError(f"cannot load StageSpec: {exc}") from exc
    if not isinstance(parsed, dict):
        raise NonadjacentMHVPredictionError("StageSpec must contain a mapping")
    validate_stage_spec(parsed)
    return json.loads(canonical_json_bytes(parsed))


def stage_spec_hash(spec: Mapping[str, Any]) -> str:
    validate_stage_spec(spec)
    return canonical_json_hash(dict(spec))


def _read_expected(path: Path, expected_hash: str) -> dict[str, Any]:
    return read_artifact(path, expected_content_hash=expected_hash)


def _production_import_audit() -> dict[str, Any]:
    source_path = Path(__file__)
    tree = ast.parse(source_path.read_text(encoding="utf-8"))
    imports: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imports.append(node.module or "")
    hits = [
        name
        for name in imports
        if any(name == forbidden or name.endswith(forbidden.rsplit(".", 1)[-1]) for forbidden in FORBIDDEN_TARGET_MODULES)
    ]
    if hits:
        raise NonadjacentMHVPredictionError(f"production imports finite targets: {hits}")
    shared_path = Path(_pole.__file__ or "")
    shared_tree = ast.parse(shared_path.read_text(encoding="utf-8"))
    shared_imports = []
    for node in ast.walk(shared_tree):
        if isinstance(node, ast.Import):
            shared_imports.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            shared_imports.append(node.module or "")
    shared_hits = [
        name
        for name in shared_imports
        if any(name == forbidden or name.endswith(forbidden.rsplit(".", 1)[-1]) for forbidden in FORBIDDEN_TARGET_MODULES)
    ]
    if shared_hits:
        raise NonadjacentMHVPredictionError(
            f"shared Laurent engine statically imports finite targets: {shared_hits}"
        )
    return {
        "module": "autobcj_minireplay.nonadjacent_mhv_prediction",
        "module_sha256": _sha256_file(source_path),
        "shared_laurent_engine": "autobcj_minireplay.mhv_pole_scheme_gate",
        "shared_laurent_engine_sha256": _sha256_file(shared_path),
        "forbidden_target_modules": list(FORBIDDEN_TARGET_MODULES),
        "static_imports": sorted(set(imports)),
        "shared_engine_static_imports": sorted(set(shared_imports)),
        "forbidden_static_imports": [],
        "passed": True,
    }


def _point_from_payload(payload: Mapping[str, Any]) -> SpinorPoint:
    return SpinorPoint(
        prime=int(payload["prime"]),
        square_root_two=int(payload["square_root_two"]),
        imaginary_unit=int(payload["imaginary_unit"]),
        seed=int(payload["seed"]),
        attempt=int(payload["attempt"]),
        parity_sheet=str(payload["parity_sheet"]),
        lambdas=tuple(tuple(int(value) for value in row) for row in payload["lambdas"]),
        tilde_lambdas=tuple(
            tuple(int(value) for value in row) for row in payload["tilde_lambdas"]
        ),
    )


def _tree_worker(payload: Mapping[str, Any]) -> dict[str, Any]:
    for name in (
        "OMP_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "MKL_NUM_THREADS",
        "NUMEXPR_NUM_THREADS",
    ):
        os.environ[name] = "1"
    point = _point_from_payload(payload)
    vectors = []
    for offset in (1, 2):
        vectors.append(
            tuple(
                helicity_polarization(point, leg, helicity, (leg + offset) % 5)
                for leg, helicity in enumerate(HELICITIES)
            )
        )
    primary = explicit_tree_amplitude(point.ops, point.momenta, vectors[0])
    alternate = explicit_tree_amplitude(point.ops, point.momenta, vectors[1])
    parke_taylor = parke_taylor_mhv(point, NEGATIVE_LEGS)
    normalization_residual = (
        pow(point.square_root_two, 3, point.prime) * primary - parke_taylor
    ) % point.prime
    wards = []
    for leg in range(5):
        ward_vectors = list(vectors[0])
        ward_vectors[leg] = point.momenta[leg]
        wards.append(explicit_tree_amplitude(point.ops, point.momenta, ward_vectors))
    record = {
        "point_id": point.point_id,
        "seed": point.seed,
        "parity_sheet": point.parity_sheet,
        "prime": point.prime,
        "backend_id": T2_BACKEND_ID,
        "helicities": list(HELICITIES),
        "negative_legs_one_based": [1, 3],
        "primary_reference_legs": [2, 3, 4, 5, 1],
        "alternate_reference_legs": [3, 4, 5, 1, 2],
        "primary_amplitude_mod_prime": primary,
        "alternate_amplitude_mod_prime": alternate,
        "parke_taylor_mod_prime": parke_taylor,
        "reference_independence_residual_mod_prime": (primary - alternate) % point.prime,
        "backend_normalization_residual_mod_prime": normalization_residual,
        "ward_residuals_by_leg_mod_prime": wards,
    }
    record["passed"] = (
        record["reference_independence_residual_mod_prime"] == 0
        and normalization_residual == 0
        and all(value == 0 for value in wards)
        and parke_taylor != 0
    )
    return record


def _tree_records(points: Sequence[Mapping[str, Any]], workers: int) -> list[dict[str, Any]]:
    selected = {point["point_id"]: point for point in points}
    if set(selected) != set(POINT_IDS):
        raise NonadjacentMHVPredictionError("certified point manifest changed")
    jobs = [selected[point_id] for point_id in POINT_IDS]
    if workers == 1:
        records = [_tree_worker(job) for job in jobs]
    else:
        with ProcessPoolExecutor(max_workers=min(workers, len(jobs))) as executor:
            records = list(executor.map(_tree_worker, jobs))
    if [row["point_id"] for row in records] != list(POINT_IDS) or not all(
        row["passed"] for row in records
    ):
        raise NonadjacentMHVPredictionError("nonadjacent exact-tree audit failed")
    return records


def _load_inputs(spec: Mapping[str, Any]) -> dict[str, Any]:
    upstream = spec["upstream"]
    profile = _read_expected(PROFILE_DATA_PATH, upstream["profile_data_sha256"])
    profile_certificate = _read_expected(
        PROFILE_CERTIFICATE_PATH, upstream["profile_certificate_sha256"]
    )
    path_b_input = _read_expected(PATH_B_INPUT_PATH, upstream["path_b_input_sha256"])
    path_b_extraction = _read_expected(
        PATH_B_EXTRACTION_PATH, upstream["path_b_extraction_sha256"]
    )
    path_b_certificate = _read_expected(
        PATH_B_CERTIFICATE_PATH, upstream["path_b_certificate_sha256"]
    )
    symbolic_manifest = _read_expected(
        SYMBOLIC_MANIFEST_PATH, upstream["symbolic_manifest_sha256"]
    )
    verify_bundle_manifest(SYMBOLIC_MANIFEST_PATH, bundle_root=SYMBOLIC_MANIFEST_PATH.parent)
    symbolic_table = _read_expected(SYMBOLIC_TABLE_PATH, upstream["symbolic_table_sha256"])
    symbolic_certificate = _read_expected(
        SYMBOLIC_CERTIFICATE_PATH, upstream["symbolic_certificate_sha256"]
    )
    helicity_bundle = _read_expected(HELICITY_BUNDLE_PATH, upstream["helicity_bundle_sha256"])
    verify_bundle_manifest(HELICITY_BUNDLE_PATH, bundle_root=HELICITY_BUNDLE_PATH.parent)
    point_manifest = _read_expected(
        HELICITY_POINT_PATH, upstream["helicity_point_manifest_sha256"]
    )
    color = _read_expected(COLOR_CERTIFICATE_PATH, upstream["color_certificate_sha256"])
    lsz_certificate = _read_expected(LSZ_CERTIFICATE_PATH, upstream["lsz_certificate_sha256"])
    lsz_lineage = lsz_certificate["payload"]["lineage"]
    lsz_source = _read_expected(
        LSZ_SOURCE_PATH, lsz_lineage["primary_source_evidence_sha256"]
    )
    lsz_input = _read_expected(
        LSZ_INPUT_PATH, lsz_lineage["graph_tree_input_evidence_sha256"]
    )
    lsz_projection = _read_expected(LSZ_PROJECTION_PATH, lsz_lineage["projection_sha256"])
    convention = load_convention_spec(CONVENTION_SPEC_PATH)
    if convention_spec_hash(convention) != upstream["convention_spec_sha256"]:
        raise NonadjacentMHVPredictionError("convention hash changed")
    if (
        profile["spec_hash"] != upstream["profile_spec_sha256"]
        or profile_certificate["payload"]["data_artifact_sha256"] != profile["content_hash"]
        or profile["payload"]["target"]["helicity_id"] != "mhv_nonadjacent"
        or profile["payload"]["target"]["point_ids"] != list(POINT_IDS)
        or profile["payload"]["aggregate_exact_audit"]["all_passed"] is not True
    ):
        raise NonadjacentMHVPredictionError("nonadjacent affine family lineage changed")
    if (
        path_b_certificate["spec_hash"] != upstream["path_b_spec_sha256"]
        or path_b_extraction["upstream_hashes"] != [path_b_input["content_hash"]]
        or path_b_extraction["content_hash"] not in path_b_certificate["upstream_hashes"]
        or path_b_certificate["payload"]["object"].get("helicity_id") != "mhv_nonadjacent"
        or len(path_b_certificate["payload"]["path_A_path_B_comparisons"]) != 10
        or not all(
            row["vectors_equal_componentwise"]
            for row in path_b_certificate["payload"]["path_A_path_B_comparisons"]
        )
    ):
        raise NonadjacentMHVPredictionError("nonadjacent Path-A/B certificate changed")
    if (
        symbolic_table["payload"]["source_coverage"]["source_count"] != 472
        or symbolic_certificate["payload"]["table"]["content_sha256"]
        != symbolic_table["content_hash"]
        or lsz_certificate["spec_hash"] != upstream["lsz_spec_sha256"]
    ):
        raise NonadjacentMHVPredictionError("symbolic or LSZ lineage changed")
    return locals()


def _normalization_bridge(convention: Any) -> dict[str, Any]:
    stripping = convention.section("stripping")
    if "(g/sqrt(2))^(n-2+2L)" not in stripping["coupling"]:
        raise NonadjacentMHVPredictionError("coupling normalization changed")
    return {
        "n": 5,
        "L": 1,
        "tree_sqrt2_exponent": 3,
        "loop_sqrt2_exponent": 5,
        "tree_identity": "sqrt(2)^3*A5_T2=ParkeTaylor_-+-++",
        "loop_bridge": "multiply_regular_integral_result_by_sqrt(2)^5",
        "source_coupling_convention": stripping["coupling"],
        "external_target_used_to_select_exponent": False,
    }


def _fraction_mod(value: str | int | Fraction) -> int:
    exact = Fraction(value)
    return exact.numerator % PRIME * pow(exact.denominator % PRIME, -1, PRIME) % PRIME


def _series_coefficient(series: Mapping[str, Any], power: int) -> int:
    value = series["coefficients_mod_prime"].get(f"epsilon^{power}", 0)
    if type(value) is not int:
        raise NonadjacentMHVPredictionError("nonintegral epsilon-series coefficient")
    return value


def _extract_poles_with_spurious_bubble_coefficients(
    vector: Mapping[str, Any], invariants: Mapping[str, int]
) -> dict[str, Any]:
    """Extract all physical poles while allowing simple bubble-coefficient poles.

    The nonadjacent quotient has four bubble coefficients proportional to
    ``1/(d-4)``.  Since ``I2(s)=1/epsilon+2-L_s+O(epsilon)``, their double and
    single poles are still exact without importing a finite scalar target.  A
    finite expansion would additionally need the ``O(epsilon)`` bubble term;
    that layer is deliberately left blocked and the exact MI vector retained.
    """

    result = {
        "epsilon^-2": {"rational_constant_mod_prime": 0},
        "epsilon^-1": {
            "rational_constant_mod_prime": 0,
            "single_logs_mod_prime": {letter: 0 for letter in _pole.LOG_LETTERS},
        },
    }
    records = []
    for master, (s_name, t_name, mass_name) in _pole.BOX_KINEMATICS.items():
        series = _pole.epsilon_series(vector[master], through_power=1)
        if series["epsilon_valuation"] < 0:
            raise NonadjacentMHVPredictionError(
                f"{master} has a pole not covered by the regular-box pole extractor"
            )
        c0 = _series_coefficient(series, 0)
        c1 = _series_coefficient(series, 1)
        scale = (
            2
            * pow(invariants[s_name] * invariants[t_name] % PRIME, -1, PRIME)
            % PRIME
        )
        double = c0 * scale % PRIME
        single_constant = c1 * scale % PRIME
        result["epsilon^-2"]["rational_constant_mod_prime"] = (
            result["epsilon^-2"]["rational_constant_mod_prime"] + double
        ) % PRIME
        result["epsilon^-1"]["rational_constant_mod_prime"] = (
            result["epsilon^-1"]["rational_constant_mod_prime"] + single_constant
        ) % PRIME
        for letter, sign in {
            f"L_{mass_name}": 1,
            f"L_{s_name}": -1,
            f"L_{t_name}": -1,
        }.items():
            result["epsilon^-1"]["single_logs_mod_prime"][letter] = (
                result["epsilon^-1"]["single_logs_mod_prime"][letter]
                + sign * double
            ) % PRIME
        records.append(
            {
                "master": master,
                "topology": "one_mass_box",
                "coefficient_series": series,
                "scale_2_over_s_t_mod_prime": scale,
                "double_pole_mod_prime": double,
                "single_pole_constant_mod_prime": single_constant,
            }
        )
    spurious_bubble_poles = 0
    for master, invariant_name in _pole.BUBBLE_KINEMATICS.items():
        series = _pole.epsilon_series(vector[master], through_power=0)
        valuation = series["epsilon_valuation"]
        if valuation < -1:
            raise NonadjacentMHVPredictionError(
                f"{master} has a bubble coefficient pole beyond the certified simple case"
            )
        c_minus_one = _series_coefficient(series, -1)
        c0 = _series_coefficient(series, 0)
        if c_minus_one:
            spurious_bubble_poles += 1
        result["epsilon^-2"]["rational_constant_mod_prime"] = (
            result["epsilon^-2"]["rational_constant_mod_prime"] + c_minus_one
        ) % PRIME
        result["epsilon^-1"]["rational_constant_mod_prime"] = (
            result["epsilon^-1"]["rational_constant_mod_prime"]
            + c0
            + 2 * c_minus_one
        ) % PRIME
        letter = f"L_{invariant_name}"
        result["epsilon^-1"]["single_logs_mod_prime"][letter] = (
            result["epsilon^-1"]["single_logs_mod_prime"][letter] - c_minus_one
        ) % PRIME
        records.append(
            {
                "master": master,
                "topology": "massless_bubble",
                "coefficient_series": series,
                "simple_spurious_coefficient_pole_mod_prime": c_minus_one,
                "double_pole_mod_prime": c_minus_one,
                "single_pole_constant_mod_prime": (c0 + 2 * c_minus_one) % PRIME,
                "single_pole_log_mod_prime": (-c_minus_one) % PRIME,
            }
        )
    p5_series = _pole.epsilon_series(vector["P5_Dplus2"], through_power=0)
    if p5_series["epsilon_valuation"] < 0:
        raise NonadjacentMHVPredictionError("P5_Dplus2 would contribute a pole")
    records.append(
        {
            "master": "P5_Dplus2",
            "topology": "shifted_six_dimensional_pentagon",
            "coefficient_series": p5_series,
            "pole_contribution_mod_prime": 0,
        }
    )
    return {
        "formal_poles": result,
        "master_records": records,
        "master_records_sha256": canonical_json_hash(records),
        "simple_spurious_bubble_coefficient_pole_count": spurious_bubble_poles,
        "all_poles_complete": True,
        "finite_projection_complete": False,
        "finite_projection_blocker": (
            "simple_1_over_d_minus_4_bubble_coefficients_require_the_O_epsilon_"
            "bubble_integral_for_epsilon0"
        ),
        "exact_MI_vector_retained": True,
        "p5_no_pole": True,
    }


def _scale_poles(poles: Mapping[str, Any], factor: int) -> dict[str, Any]:
    return {
        "epsilon^-2": {
            "rational_constant_mod_prime": poles["epsilon^-2"][
                "rational_constant_mod_prime"
            ]
            * factor
            % PRIME
        },
        "epsilon^-1": {
            "rational_constant_mod_prime": poles["epsilon^-1"][
                "rational_constant_mod_prime"
            ]
            * factor
            % PRIME,
            "single_logs_mod_prime": {
                key: value * factor % PRIME
                for key, value in poles["epsilon^-1"][
                    "single_logs_mod_prime"
                ].items()
            },
        },
    }


def _point_prediction(
    worker_result: Mapping[str, Any], tree_record: Mapping[str, Any], *, sqrt2: int
) -> dict[str, Any]:
    fdh_vector, hv_vector = _pole._combine_affine_vectors(
        worker_result["V0"], worker_result["V1"]
    )
    difference_vector = {
        master: hv_vector[master] + fdh_vector[master].scale(-1)
        for master in _pole.MASTER_IDS
    }
    fdh_poles = _extract_poles_with_spurious_bubble_coefficients(
        fdh_vector, worker_result["invariants"]
    )
    hv_poles = _extract_poles_with_spurious_bubble_coefficients(
        hv_vector, worker_result["invariants"]
    )
    difference = _pole._extract_formal_laurent(
        difference_vector, worker_result["invariants"]
    )
    factor = pow(sqrt2, 5, PRIME)
    fdh_components = {
        master: fdh_vector[master].payload() for master in _pole.MASTER_IDS
    }
    hv_components = {
        master: hv_vector[master].payload() for master in _pole.MASTER_IDS
    }
    difference_components = {
        master: difference_vector[master].payload() for master in _pole.MASTER_IDS
    }
    return {
        "point_id": worker_result["point_id"],
        "parity_sheet": worker_result["parity_sheet"],
        "seed": worker_result["seed"],
        "prime": PRIME,
        "adjacent_invariants_mod_prime": worker_result["invariants"],
        "tree_parke_taylor_mod_prime": tree_record["parke_taylor"],
        "source_inventory_count": 472,
        "affine_source_records_sha256": worker_result[
            "affine_source_records_sha256"
        ],
        "c0_weight_vector_sha256": worker_result["c0_weight_vector_sha256"],
        "c1_weight_vector_sha256": worker_result["c1_weight_vector_sha256"],
        "recorded_u2_materialization_used_as_solver_input": False,
        "affine_vectors": {
            "V0_components": worker_result["V0"]["components"],
            "V1_components": worker_result["V1"]["components"],
            "FDH_V0_plus_2V1_components": fdh_components,
            "HV_V0_plus_d_minus_2_V1_components": hv_components,
            "HV_minus_FDH_components": difference_components,
            "FDH_component_vector_sha256": canonical_json_hash(fdh_components),
            "HV_component_vector_sha256": canonical_json_hash(hv_components),
            "HV_minus_FDH_component_vector_sha256": canonical_json_hash(
                difference_components
            ),
        },
        "pole_extraction": {
            "FDH_raw": fdh_poles,
            "HV_raw": hv_poles,
            "FDH_sqrt2_power5_normalized": _scale_poles(
                fdh_poles["formal_poles"], factor
            ),
            "HV_sqrt2_power5_normalized": _scale_poles(
                hv_poles["formal_poles"], factor
            ),
        },
        "scheme_difference_extraction": {
            "HV_minus_FDH_raw": difference,
            "HV_minus_FDH_sqrt2_power5_normalized": _pole._scale_formal(
                difference["formal_coefficients"], factor
            ),
        },
        "normalization": {
            "sqrt2_mod_prime": sqrt2,
            "sqrt2_exponent": 5,
            "sqrt2_power5_mod_prime": factor,
            "target_used_to_select_exponent": False,
        },
        "p5_no_pole_in_FDH_and_HV": fdh_poles["p5_no_pole"]
        and hv_poles["p5_no_pole"],
        "finite_projection_complete": False,
        "exact_MI_vectors_complete": True,
    }


def _universal_check(
    point: Mapping[str, Any], universal_spec: Mapping[str, Any]
) -> dict[str, Any]:
    tree = point["tree_parke_taylor_mod_prime"]
    bridge = massless_gluon_pole_bridge(
        int(universal_spec["multiplicity"]), universal_spec["b0"]
    )
    ratios = {
        "double": _fraction_mod(bridge.double_pole),
        "log": _fraction_mod(bridge.adjacent_log_single_pole),
        "bare_constant": _fraction_mod(bridge.bare_constant_single_pole),
        "scheme_finite": _fraction_mod(bridge.fdh_to_hv_finite_shift),
    }
    expected = {key: value * tree % PRIME for key, value in ratios.items()}
    fdh = point["pole_extraction"]["FDH_sqrt2_power5_normalized"]
    hv = point["pole_extraction"]["HV_sqrt2_power5_normalized"]
    difference = point["scheme_difference_extraction"][
        "HV_minus_FDH_sqrt2_power5_normalized"
    ]
    residuals = {
        "FDH_double_pole": (
            fdh["epsilon^-2"]["rational_constant_mod_prime"] - expected["double"]
        )
        % PRIME,
        "HV_double_pole": (
            hv["epsilon^-2"]["rational_constant_mod_prime"] - expected["double"]
        )
        % PRIME,
        "FDH_bare_constant_single_pole": (
            fdh["epsilon^-1"]["rational_constant_mod_prime"]
            - expected["bare_constant"]
        )
        % PRIME,
        "HV_bare_constant_single_pole": (
            hv["epsilon^-1"]["rational_constant_mod_prime"]
            - expected["bare_constant"]
        )
        % PRIME,
        "HV_minus_FDH_double_pole": difference["epsilon^-2"][
            "rational_constant_mod_prime"
        ],
        "HV_minus_FDH_single_pole_constant": difference["epsilon^-1"][
            "rational_constant_mod_prime"
        ],
        "HV_minus_FDH_finite_rational_constant": (
            difference["epsilon^0"]["rational_constant_mod_prime"]
            - expected["scheme_finite"]
        )
        % PRIME,
        "HV_minus_FDH_finite_pentagon": difference["epsilon^0"][
            "shifted_six_dimensional_pentagon_mod_prime"
        ],
    }
    for letter in _pole.LOG_LETTERS:
        residuals[f"FDH_single_pole_{letter}"] = (
            fdh["epsilon^-1"]["single_logs_mod_prime"][letter] - expected["log"]
        ) % PRIME
        residuals[f"HV_single_pole_{letter}"] = (
            hv["epsilon^-1"]["single_logs_mod_prime"][letter] - expected["log"]
        ) % PRIME
        residuals[f"HV_minus_FDH_single_pole_{letter}"] = difference[
            "epsilon^-1"
        ]["single_logs_mod_prime"][letter]
        residuals[f"HV_minus_FDH_finite_{letter}"] = difference["epsilon^0"][
            "single_logs_mod_prime"
        ][letter]
    for function in _pole.BOX_FUNCTIONS:
        residuals[f"HV_minus_FDH_finite_{function}"] = difference["epsilon^0"][
            "one_mass_box_finite_functions_mod_prime"
        ][function]
    passed = not any(residuals.values()) and point["p5_no_pole_in_FDH_and_HV"] is True
    if not passed:
        nonzero = {key: value for key, value in residuals.items() if value}
        raise NonadjacentMHVPredictionError(
            f"universal pole/scheme prediction failed at {point['point_id']}: {nonzero}"
        )
    return {
        "derived_bridge": bridge.as_payload(),
        "expected_from_frozen_universal_rules_mod_prime": expected,
        "residuals_mod_prime": residuals,
        "residual_count": len(residuals),
        "all_residuals_zero": True,
        "finite_remainder_target_compared": False,
    }


def _evidence_payload(
    spec: Mapping[str, Any], inputs: Mapping[str, Any], tree_records: list[dict[str, Any]]
) -> dict[str, Any]:
    points = inputs["profile"]["payload"]["point_families"]
    lsz = _pole._lsz_graph_definition_audit(
        points,
        inputs["lsz_certificate"],
        inputs["lsz_source"],
        inputs["lsz_input"],
        inputs["lsz_projection"],
    )
    color = _pole._color_column_audit(inputs["color"])
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "lineage": dict(spec["upstream"]),
        "nonadjacent_tree_audit": {
            "backend_id": T2_BACKEND_ID,
            "normalization": spec["tree_audit"]["normalization"],
            "point_count": len(tree_records),
            "reference_independence_checks": len(tree_records),
            "normalization_checks": len(tree_records),
            "ward_checks": 5 * len(tree_records),
            "records": tree_records,
            "records_sha256": canonical_json_hash(tree_records),
            "all_passed": True,
            "upstream_helicity_bundle_nonadjacent_status_at_freeze": (
                "KINEMATICS_ONLY_NOT_RUN"
            ),
            "this_stage_independent_tree_audit_complete": True,
        },
        "path_A_B_evidence": {
            "comparison_count": 10,
            "component_comparison_count": 110,
            "all_vectors_equal": True,
            "comparison_manifest_sha256": inputs["path_b_certificate"]["payload"][
                "comparison_manifest_sha256"
            ],
        },
        "normalization_bridge": _normalization_bridge(inputs["convention"]),
        "color_relation": color,
        "lsz_observable_definition": lsz,
        "production_import_boundary": _production_import_audit(),
        "target_boundary": {
            "finite_BDK_target_module_imported": False,
            "finite_BDK_target_coefficients_consumed": False,
            "prediction_will_be_content_addressed_before_any_future_target": True,
        },
    }


def _prediction_payload(
    spec: Mapping[str, Any], inputs: Mapping[str, Any], evidence: Mapping[str, Any]
) -> dict[str, Any]:
    tree_by_id = {
        row["point_id"]: {"parke_taylor": row["parke_taylor_mod_prime"]}
        for row in evidence["payload"]["nonadjacent_tree_audit"]["records"]
    }
    workers = min(10, int(spec["universal_prediction"]["multiplicity"]) * 2)
    worker_results = _pole.reweight_ten_affine_points(
        inputs["profile"]["payload"]["point_families"],
        manifest_path=SYMBOLIC_MANIFEST_PATH,
        workers=workers,
    )
    sqrt2 = inputs["point_manifest"]["payload"]["field"]["square_root_two"]
    predictions = []
    for result in worker_results:
        record = _point_prediction(
            result, tree_by_id[result["point_id"]], sqrt2=sqrt2
        )
        record["helicity_id"] = "mhv_nonadjacent"
        record["helicities"] = list(HELICITIES)
        record["universal_pole_scheme_check"] = _universal_check(
            record, spec["universal_prediction"]
        )
        predictions.append(record)
    if [row["point_id"] for row in predictions] != list(POINT_IDS):
        raise NonadjacentMHVPredictionError("prediction point order changed")
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "status": STATUS,
        "prediction_scope": {
            "helicity_id": "mhv_nonadjacent",
            "helicities": list(HELICITIES),
            "point_count": 10,
            "point_ids": list(POINT_IDS),
            "five_seeds_times_two_parity_sheets": True,
            "affine_source_count_per_point": 472,
            "symbolic_public_API_calls": 20,
            "parallel_point_workers": workers,
            "single_threaded_children": True,
        },
        "dimension_schemes": {
            "FDH": "V0+2*V1",
            "HV": "V0+(d-2)*V1",
            "D_loop_substitution": "d=4-2*epsilon",
            "formed_before_Laurent_extraction": True,
        },
        "normalization_bridge": evidence["payload"]["normalization_bridge"],
        "formal_finite_boundary": {
            "single_logs": list(_pole.LOG_LETTERS),
            "one_mass_box_finite_functions": list(_pole.BOX_FUNCTIONS),
            "shifted_six_dimensional_pentagon": "P5_Dplus2",
            "exact_FDH_and_HV_MI_vectors_retained": True,
            "universal_poles_complete": True,
            "FDH_HV_finite_scheme_difference_complete": True,
            "individual_FDH_HV_epsilon0_scalar_projection_complete": False,
            "blocker": (
                "four_simple_1_over_d_minus_4_bubble_coefficients_require_the_"
                "O_epsilon_bubble_integral_term"
            ),
            "finite_BDK_target_compared": False,
        },
        "point_predictions": predictions,
        "point_predictions_sha256": canonical_json_hash(predictions),
        "universal_check_manifest_sha256": canonical_json_hash(
            [row["universal_pole_scheme_check"] for row in predictions]
        ),
        "pre_target_freeze": {
            "content_addressed_prediction_complete": True,
            "finite_BDK_target_present": False,
            "finite_BDK_target_imported": False,
            "target_coefficients_consumed": False,
            "all_ten_FDH_and_HV_vectors_complete": True,
            "all_ten_universal_pole_predictions_complete": True,
            "all_ten_FDH_HV_finite_scheme_differences_complete": True,
            "individual_FDH_HV_finite_scalar_projections_complete": False,
            "all_ten_universal_pole_scheme_checks_complete": True,
        },
    }


def build_bundle_artifacts(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> dict[str, dict[str, Any]]:
    spec = load_stage_spec(spec_path)
    spec_hash = stage_spec_hash(spec)
    inputs = _load_inputs(spec)
    stage = make_artifact(
        artifact_type=STAGE_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload={"stage_spec": spec, "stage_spec_hash": spec_hash},
    )
    tree_records = _tree_records(
        inputs["point_manifest"]["payload"]["points"], workers=10
    )
    evidence = make_artifact(
        artifact_type=EVIDENCE_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload=_evidence_payload(spec, inputs, tree_records),
        upstream_hashes=[stage["content_hash"]],
    )
    prediction = make_artifact(
        artifact_type=PREDICTION_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload=_prediction_payload(spec, inputs, evidence),
        upstream_hashes=[evidence["content_hash"]],
    )
    universal_checks = [
        row["universal_pole_scheme_check"]
        for row in prediction["payload"]["point_predictions"]
    ]
    certificate_payload = {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "status": STATUS,
        "lineage": {
            "input_and_tree_evidence_sha256": evidence["content_hash"],
            "pre_target_prediction_sha256": prediction["content_hash"],
            **dict(spec["upstream"]),
        },
        "acceptance": {
            "all_ten_nonadjacent_trees_verified": True,
            "all_ten_graph_and_source_u2_u6_holdouts_verified": True,
            "all_ten_Path_A_B_11_component_MI_vectors_equal": True,
            "all_ten_FDH_HV_exact_MI_vectors_frozen": True,
            "all_ten_universal_poles_and_finite_scheme_differences_frozen": True,
            "all_ten_universal_pole_scheme_checks_verified": True,
            "finite_BDK_target_read": False,
        },
        "universal_residual_manifest_sha256": canonical_json_hash(universal_checks),
        "target_and_observable_blockers": {
            "finite_BDK_nonadjacent_target_absent": True,
            "finite_remainder_benchmark_complete": False,
            "individual_FDH_HV_epsilon0_scalar_projection_complete": False,
            "finite_projection_blocker": (
                "simple_1_over_d_minus_4_bubble_coefficients_require_the_"
                "O_epsilon_bubble_integral_term"
            ),
            "external_field_factor_imported": False,
            "upstream_LSZ_certificate_mhv_authorized": False,
            "unregulated_56_graph_integration_equivalence_claimed": False,
            "formula_shaped_ansatz_only": True,
        },
        "claim_boundary": dict(spec["claim_boundary"]),
    }
    certificate = make_artifact(
        artifact_type=CERTIFICATE_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload=certificate_payload,
        upstream_hashes=[prediction["content_hash"]],
    )
    return {
        STAGE_PATH: stage,
        EVIDENCE_PATH: evidence,
        PREDICTION_PATH: prediction,
        CERTIFICATE_PATH: certificate,
    }


def build_bundle(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    artifacts = build_bundle_artifacts(spec_path)
    certificate = artifacts[CERTIFICATE_PATH]
    manifest = make_bundle_manifest(
        artifacts,
        spec_hash=certificate["spec_hash"],
        root_hashes=[certificate["content_hash"]],
        metadata={"stage_id": "5pt-nonadjacent-mhv-ten-point-pole-scheme-prediction-v1"},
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
) -> NonadjacentMHVPredictionVerification:
    expected_artifacts, expected_manifest = build_bundle(spec_path)
    root = Path(artifact_root)
    actual = {
        logical_path: read_artifact(root / logical_path)
        for logical_path in expected_artifacts
    }
    manifest = read_artifact(manifest_path)
    verify_bundle_manifest(manifest, actual)
    if canonical_json_bytes(manifest) != canonical_json_bytes(expected_manifest):
        raise NonadjacentMHVPredictionError("bundle manifest differs from regeneration")
    for logical_path, expected in expected_artifacts.items():
        if canonical_json_bytes(actual[logical_path]) != canonical_json_bytes(expected):
            raise NonadjacentMHVPredictionError(
                f"{logical_path} differs from strict live regeneration"
            )
    certificate = actual[CERTIFICATE_PATH]
    verify_artifact(certificate)
    claim = certificate["payload"]["claim_boundary"]
    return NonadjacentMHVPredictionVerification(
        spec_hash=certificate["spec_hash"],
        manifest_hash=manifest["content_hash"],
        evidence_hash=actual[EVIDENCE_PATH]["content_hash"],
        prediction_hash=actual[PREDICTION_PATH]["content_hash"],
        certificate_hash=certificate["content_hash"],
        point_count=len(actual[PREDICTION_PATH]["payload"]["point_predictions"]),
        residual_manifest_hash=certificate["payload"][
            "universal_residual_manifest_sha256"
        ],
        status=certificate["payload"]["status"],
        finite_target_verified=claim["finite_BDK_target_verified"],
        external_field_equivalence_complete=claim["external_field_equivalence_complete"],
    )


__all__ = [
    "CERTIFICATE_PATH",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_MANIFEST_PATH",
    "DEFAULT_SPEC_PATH",
    "EVIDENCE_PATH",
    "PREDICTION_PATH",
    "STAGE_PATH",
    "STATUS",
    "NonadjacentMHVPredictionError",
    "NonadjacentMHVPredictionVerification",
    "build_bundle",
    "build_bundle_artifacts",
    "load_stage_spec",
    "stage_spec_hash",
    "validate_stage_spec",
    "verify_bundle",
    "write_bundle",
]
