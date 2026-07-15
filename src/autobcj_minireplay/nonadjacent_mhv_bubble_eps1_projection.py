"""Answer-blind bubble-``epsilon^1`` completion for nonadjacent MHV.

The upstream nonadjacent-MHV prediction deliberately stopped before an
individual FDH/HV finite projection because four bubble coefficients at every
point have a simple pole at ``d=4``.  This downstream stage supplies exactly
the missing massless-bubble term in QCDLoop's *rGamma-divided* normalization,
re-expands the frozen exact ``GF(p)(d)`` master vectors, and writes a formal
``epsilon^0`` projection.  Box finite functions and the shifted pentagon are
kept as named basis elements.  No finite five-gluon target is imported.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
from typing import Any, Iterable, Mapping, Sequence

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
from .dynamic_kira_reduction import GFRational


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/nonadjacent_mhv_bubble_eps1_projection_5pt.yaml"
DEFAULT_ARTIFACT_ROOT = ROOT / "artifacts"
DEFAULT_MANIFEST_PATH = (
    DEFAULT_ARTIFACT_ROOT / "nonadjacent_mhv_bubble_eps1_projection_bundle.json"
)

STAGE_PATH = "nonadjacent-mhv-bubble-eps1-projection/dag/stage_spec.json"
EVIDENCE_PATH = (
    "nonadjacent-mhv-bubble-eps1-projection/dag/source_and_lineage_evidence.json"
)
PROJECTION_PATH = (
    "nonadjacent-mhv-bubble-eps1-projection/dag/"
    "individual_fdh_hv_epsilon0_projection.json"
)
CERTIFICATE_PATH = (
    "nonadjacent-mhv-bubble-eps1-projection/certificates/"
    "NonadjacentMHVBubbleEpsilonOneProjectionCertificate.json"
)

STAGE_ARTIFACT_TYPE = "NonadjacentMHVBubbleEpsilonOneProjectionStageSpec"
EVIDENCE_ARTIFACT_TYPE = "NonadjacentMHVBubbleEpsilonOneSourceAndLineageEvidence"
PROJECTION_ARTIFACT_TYPE = "NonadjacentMHVIndividualFDHHVEpsilonZeroProjection"
CERTIFICATE_ARTIFACT_TYPE = "NonadjacentMHVBubbleEpsilonOneProjectionCertificate"
STATUS = "NONADJACENT_MHV_INDIVIDUAL_FDH_HV_EPSILON0_FORMAL_PROJECTION_VERIFIED"

PRIME = 1_000_033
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
SCHEMES = ("FDH", "HV")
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
MASTER_IDS = (
    *BOX_KINEMATICS,
    *BUBBLE_KINEMATICS,
    "P5_Dplus2",
)
FORBIDDEN_TARGET_MODULES = (
    "autobcj_minireplay.bdk_adjacent_mhv_target",
    "autobcj_minireplay.mhv_universal_pole_target",
    "autobcj_minireplay.all_plus_benchmark",
    "autobcj_minireplay.single_minus_bdk_target",
)


class NonadjacentMHVBubbleProjectionError(ValueError):
    """Raised when source pins, formal expansion, or claim boundaries fail."""


@dataclass(frozen=True)
class NonadjacentMHVBubbleProjectionVerification:
    spec_hash: str
    manifest_hash: str
    evidence_hash: str
    projection_hash: str
    certificate_hash: str
    point_count: int
    scheme_projection_count: int
    spurious_bubble_locus_count: int
    individual_scheme_spurious_term_count: int
    status: str
    finite_target_verified: bool
    external_field_equivalence_complete: bool


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise NonadjacentMHVBubbleProjectionError(
            f"{label} schema mismatch: missing={missing}, extra={extra}"
        )


def _require_hash(value: Any, label: str) -> str:
    if not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{64}", value) is None:
        raise NonadjacentMHVBubbleProjectionError(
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
        raise NonadjacentMHVBubbleProjectionError(
            f"cannot hash pinned file {path}: {exc}"
        ) from exc
    return digest.hexdigest()


def _resolve_source_path(raw: str) -> Path:
    expanded = raw.replace("$HOME", str(Path.home()))
    path = Path(os.path.expandvars(expanded)).expanduser()
    return path if path.is_absolute() else ROOT / path


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    _exact_keys(
        spec,
        {
            "schema_version",
            "stage_id",
            "upstream_prediction",
            "scalar_convention_sources",
            "implementation_sources",
            "massless_bubble_contract",
            "projection_scope",
            "target_boundary",
            "claim_boundary",
        },
        "NonadjacentMHVBubbleProjectionSpec",
    )
    if spec.get("schema_version") != 1 or spec.get("stage_id") != (
        "5pt-nonadjacent-mhv-massless-bubble-epsilon1-projection-v1"
    ):
        raise NonadjacentMHVBubbleProjectionError("unsupported StageSpec")

    upstream = spec["upstream_prediction"]
    _exact_keys(
        upstream,
        {
            "spec_path",
            "spec_sha256",
            "spec_file_sha256",
            "bundle_path",
            "bundle_content_sha256",
            "bundle_file_sha256",
            "prediction_path",
            "prediction_content_sha256",
            "prediction_file_sha256",
            "certificate_path",
            "certificate_content_sha256",
            "certificate_file_sha256",
            "source_path",
            "source_sha256",
        },
        "upstream_prediction",
    )
    for key in upstream:
        if key.endswith("sha256"):
            _require_hash(upstream[key], f"upstream_prediction.{key}")
    if upstream["spec_path"] != "specs/nonadjacent_mhv_ten_point_prediction_5pt.yaml":
        raise NonadjacentMHVBubbleProjectionError("upstream prediction spec changed")

    scalar = spec["scalar_convention_sources"]
    _exact_keys(
        scalar,
        {
            "normalization_id",
            "scalar_toolchain_config_path",
            "scalar_toolchain_config_sha256",
            "scalar_toolchain_certificate_path",
            "scalar_toolchain_certificate_content_sha256",
            "scalar_toolchain_certificate_file_sha256",
            "convention_spec_path",
            "convention_spec_file_sha256",
            "qcdloop_version",
            "qcdloop_git_tag",
            "qcdloop_git_commit",
            "qcdloop_source_archive_sha256",
            "qcdloop_bubble_source_path",
            "qcdloop_bubble_source_sha256",
            "qcdloop_normalization_source_path",
            "qcdloop_normalization_source_sha256",
            "primary_paper",
        },
        "scalar_convention_sources",
    )
    for key in scalar:
        if key.endswith("sha256"):
            _require_hash(scalar[key], f"scalar_convention_sources.{key}")
    if (
        scalar["normalization_id"] != "qcdloop_native_rGamma_divided"
        or scalar["qcdloop_version"] != "2.1.0"
        or scalar["qcdloop_git_tag"] != "2.1.0"
        or scalar["qcdloop_git_commit"]
        != "52d94ce9e628c1b1f9784f66a6ef9de285359ae3"
        or scalar["primary_paper"] != "https://arxiv.org/abs/1605.03181"
    ):
        raise NonadjacentMHVBubbleProjectionError("scalar source identity changed")

    implementation = spec["implementation_sources"]
    _exact_keys(
        implementation,
        {
            "artifact_dag_path",
            "artifact_dag_sha256",
            "gf_rational_path",
            "gf_rational_sha256",
        },
        "implementation_sources",
    )
    for key in ("artifact_dag_sha256", "gf_rational_sha256"):
        _require_hash(implementation[key], f"implementation_sources.{key}")

    bubble = spec["massless_bubble_contract"]
    if bubble != {
        "D_loop": "d=4-2*epsilon",
        "log_definition": "L_s=log((-s-i0)/mu_R^2)",
        "exact_rGamma_divided_form": "exp(-epsilon*L_s)/(epsilon*(1-2*epsilon))",
        "epsilon_minus_1": 1,
        "epsilon_0": "2-L_s",
        "epsilon_1": "4-2*L_s+(1/2)*L_s^2",
        "epsilon_1_constant": 4,
        "epsilon_1_linear_log_coefficient": -2,
        "epsilon_1_squared_log_coefficient": "1/2",
        "pi_squared_coefficient": 0,
        "derivation_identity": (
            "Gamma(epsilon)*Gamma(1-epsilon)^2/Gamma(2-2*epsilon)/"
            "rGamma=1/(epsilon*(1-2*epsilon))"
        ),
    }:
        raise NonadjacentMHVBubbleProjectionError(
            "massless bubble epsilon^1 contract changed"
        )

    scope = spec["projection_scope"]
    if scope != {
        "prime": PRIME,
        "point_count": 10,
        "helicity_id": "mhv_nonadjacent",
        "helicities": [-1, 1, -1, 1, 1],
        "schemes": list(SCHEMES),
        "coefficient_substitution": "d=4-2*epsilon",
        "simple_bubble_coefficient_poles_per_point_per_scheme": 4,
        "retain_formal_single_logs": list(LOG_LETTERS),
        "retain_formal_squared_logs": list(SQUARED_LOG_LETTERS),
        "retain_one_mass_box_finite_functions": list(BOX_FUNCTIONS),
        "retain_shifted_six_dimensional_pentagon": "P5_Dplus2",
        "output_normalizations": ["raw_integrand_coupling", "sqrt2_power5_amplitude"],
    }:
        raise NonadjacentMHVBubbleProjectionError("projection scope changed")

    boundary = spec["target_boundary"]
    if boundary != {
        "finite_BDK_target_present": False,
        "finite_BDK_target_imported": False,
        "target_coefficients_consumed": False,
        "forbidden_target_modules": list(FORBIDDEN_TARGET_MODULES),
    }:
        raise NonadjacentMHVBubbleProjectionError("target boundary changed")
    claims = spec["claim_boundary"]
    expected_true = {
        "individual_FDH_HV_epsilon0_formal_scalar_projection_complete",
        "massless_bubble_epsilon1_normalization_complete",
        "one_mass_box_finite_functions_retained_formally",
        "shifted_pentagon_boundary_retained",
        "formula_shaped_ansatz_only",
    }
    if set(claims) != expected_true | {
        "finite_BDK_target_verified",
        "numerical_finite_remainder_benchmark_complete",
        "external_field_equivalence_complete",
        "unregulated_56_graph_integration_equivalence_claimed",
        "general_ansatz_complete",
        "gate1_complete",
    }:
        raise NonadjacentMHVBubbleProjectionError("claim boundary keys changed")
    if any(claims[key] is not True for key in expected_true) or any(
        claims[key] is not False for key in set(claims) - expected_true
    ):
        raise NonadjacentMHVBubbleProjectionError("claim boundary crossed")


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    try:
        parsed = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise NonadjacentMHVBubbleProjectionError(f"cannot load StageSpec: {exc}") from exc
    if not isinstance(parsed, Mapping):
        raise NonadjacentMHVBubbleProjectionError("StageSpec must be a mapping")
    validate_stage_spec(parsed)
    return json.loads(canonical_json_bytes(parsed))


def stage_spec_hash(spec: Mapping[str, Any]) -> str:
    validate_stage_spec(spec)
    return canonical_json_hash(spec)


def _check_file_pin(path_text: str, expected: str, label: str) -> Path:
    path = _resolve_source_path(path_text)
    actual = _sha256_file(path)
    if actual != expected:
        raise NonadjacentMHVBubbleProjectionError(
            f"{label} file hash mismatch: expected {expected}, got {actual}"
        )
    return path


def _read_pinned_artifact(
    path_text: str,
    *,
    content_hash: str,
    file_hash: str | None,
    label: str,
) -> dict[str, Any]:
    path = _resolve_source_path(path_text)
    if file_hash is not None and _sha256_file(path) != file_hash:
        raise NonadjacentMHVBubbleProjectionError(f"{label} byte hash mismatch")
    artifact = read_artifact(path)
    verify_artifact(artifact)
    if artifact.get("content_hash") != content_hash:
        raise NonadjacentMHVBubbleProjectionError(f"{label} content hash mismatch")
    return artifact


def _production_import_audit() -> dict[str, Any]:
    source_path = Path(__file__).resolve()
    tree = ast.parse(source_path.read_text(encoding="utf-8"))
    imports: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imports.append(node.module or "")
    forbidden = sorted(
        module
        for module in FORBIDDEN_TARGET_MODULES
        if any(name == module or name.startswith(module + ".") for name in imports)
    )
    if forbidden:
        raise NonadjacentMHVBubbleProjectionError(
            f"forbidden finite-target import(s): {forbidden}"
        )
    return {
        "production_source_path": str(source_path.relative_to(ROOT)),
        "production_source_sha256": _sha256_file(source_path),
        "imported_modules_sha256": canonical_json_hash(sorted(imports)),
        "forbidden_target_modules": list(FORBIDDEN_TARGET_MODULES),
        "forbidden_static_imports": forbidden,
        "passed": True,
    }


def _load_inputs(spec: Mapping[str, Any]) -> dict[str, Any]:
    upstream = spec["upstream_prediction"]
    upstream_spec_path = _check_file_pin(
        upstream["spec_path"],
        upstream["spec_file_sha256"],
        "upstream prediction spec",
    )
    # The upstream spec pin is the canonical StageSpec hash, which equals its
    # raw YAML SHA-256 in the frozen instance only by design?  Check canonical
    # content explicitly if the byte hash differs.
    upstream_spec = yaml.safe_load(upstream_spec_path.read_text(encoding="utf-8"))
    if canonical_json_hash(upstream_spec) != upstream["spec_sha256"]:
        raise NonadjacentMHVBubbleProjectionError(
            "upstream prediction canonical spec hash mismatch"
        )

    manifest = _read_pinned_artifact(
        upstream["bundle_path"],
        content_hash=upstream["bundle_content_sha256"],
        file_hash=upstream["bundle_file_sha256"],
        label="upstream prediction bundle",
    )
    prediction = _read_pinned_artifact(
        upstream["prediction_path"],
        content_hash=upstream["prediction_content_sha256"],
        file_hash=upstream["prediction_file_sha256"],
        label="upstream pre-target prediction",
    )
    certificate = _read_pinned_artifact(
        upstream["certificate_path"],
        content_hash=upstream["certificate_content_sha256"],
        file_hash=upstream["certificate_file_sha256"],
        label="upstream prediction certificate",
    )
    _check_file_pin(upstream["source_path"], upstream["source_sha256"], "upstream source")
    if (
        manifest.get("spec_hash") != upstream["spec_sha256"]
        or prediction.get("spec_hash") != upstream["spec_sha256"]
        or certificate.get("spec_hash") != upstream["spec_sha256"]
    ):
        raise NonadjacentMHVBubbleProjectionError("upstream spec lineage is inconsistent")
    if certificate["payload"].get("status") != (
        "NONADJACENT_MHV_TEN_POINT_POLE_SCHEME_PREDICTION_FROZEN_TARGET_UNREAD"
    ):
        raise NonadjacentMHVBubbleProjectionError("upstream prediction is not frozen")
    if certificate["payload"]["target_and_observable_blockers"].get(
        "individual_FDH_HV_epsilon0_scalar_projection_complete"
    ) is not False:
        raise NonadjacentMHVBubbleProjectionError(
            "upstream finite-projection boundary unexpectedly changed"
        )

    scalar = spec["scalar_convention_sources"]
    config_path = _check_file_pin(
        scalar["scalar_toolchain_config_path"],
        scalar["scalar_toolchain_config_sha256"],
        "scalar toolchain config",
    )
    config = json.loads(config_path.read_text(encoding="utf-8"))
    scalar_certificate = _read_pinned_artifact(
        scalar["scalar_toolchain_certificate_path"],
        content_hash=scalar["scalar_toolchain_certificate_content_sha256"],
        file_hash=scalar["scalar_toolchain_certificate_file_sha256"],
        label="scalar toolchain certificate",
    )
    convention_path = _check_file_pin(
        scalar["convention_spec_path"],
        scalar["convention_spec_file_sha256"],
        "convention spec",
    )
    bubble_path = _check_file_pin(
        scalar["qcdloop_bubble_source_path"],
        scalar["qcdloop_bubble_source_sha256"],
        "QCDLoop bubble source",
    )
    normalization_path = _check_file_pin(
        scalar["qcdloop_normalization_source_path"],
        scalar["qcdloop_normalization_source_sha256"],
        "QCDLoop normalization source",
    )
    for key, expected in (
        ("artifact_dag_path", "artifact_dag_sha256"),
        ("gf_rational_path", "gf_rational_sha256"),
    ):
        _check_file_pin(
            spec["implementation_sources"][key],
            spec["implementation_sources"][expected],
            f"implementation source {key}",
        )

    normalization = config.get("normalization", {})
    library = config.get("library", {})
    if (
        normalization.get("normalization_id") != "qcdloop_native_rGamma_divided"
        or "rGamma" not in normalization.get("native_integral", "")
        or normalization.get("integral_basis_bridge")
        != "I_n^normalized_i_pi_D_over_2=rGamma*I_n^QCDLoop"
        or library.get("version") != "2.1.0"
        or library.get("git_commit") != scalar["qcdloop_git_commit"]
        or library.get("source_archive_sha256")
        != scalar["qcdloop_source_archive_sha256"]
    ):
        raise NonadjacentMHVBubbleProjectionError("QCDLoop normalization pin changed")
    bubble_text = bubble_path.read_text(encoding="utf-8")
    normalization_text = normalization_path.read_text(encoding="utf-8")
    if (
        "I_{2}^{D=4-2 \\epsilon}(s; 0, 0)" not in bubble_text
        or "BB3" not in bubble_text
        or "\\frac{1}{\\epsilon} + 2 \\right]" not in bubble_text
        or "i \\pi^{D/2} r_{\\Gamma}" not in normalization_text
    ):
        raise NonadjacentMHVBubbleProjectionError(
            "pinned QCDLoop source no longer exposes the expected formula"
        )
    convention = yaml.safe_load(convention_path.read_text(encoding="utf-8"))
    if "qcdloop_native_rGamma_divided" not in convention["scalar_integral_library"][
        "normalization"
    ]:
        raise NonadjacentMHVBubbleProjectionError("convention normalization changed")
    return {
        "manifest": manifest,
        "prediction": prediction,
        "certificate": certificate,
        "scalar_config": config,
        "scalar_certificate": scalar_certificate,
        "import_audit": _production_import_audit(),
    }


def _epsilon_polynomial(coefficients: Sequence[int], prime: int) -> list[int]:
    output = [0] * len(coefficients)
    for degree, coefficient in enumerate(coefficients):
        for power in range(degree + 1):
            output[power] = (
                output[power]
                + coefficient
                * math.comb(degree, power)
                * pow(4, degree - power, prime)
                * pow(-2, power, prime)
            ) % prime
    return output


def epsilon_series(rational: GFRational, *, through_power: int) -> dict[str, Any]:
    """Independently expand ``GF(p)(d)`` at ``d=4-2*epsilon``."""

    prime = rational.prime
    numerator = _epsilon_polynomial(rational.numerator, prime)
    denominator = _epsilon_polynomial(rational.denominator, prime)
    numerator_order = next((i for i, value in enumerate(numerator) if value), None)
    if numerator_order is None:
        return {
            "status": "ZERO_RATIONAL_FUNCTION",
            "epsilon_valuation": 0,
            "coefficients_mod_prime": {
                f"epsilon^{power}": 0 for power in range(through_power + 1)
            },
        }
    denominator_order = next((i for i, value in enumerate(denominator) if value), None)
    if denominator_order is None:
        raise NonadjacentMHVBubbleProjectionError(
            "zero denominator after d=4-2*epsilon substitution"
        )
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
    return {
        "status": "NONZERO_RATIONAL_FUNCTION",
        "epsilon_valuation": valuation,
        "coefficients_mod_prime": {
            f"epsilon^{valuation + index}": value
            for index, value in enumerate(quotient)
        },
    }


def _coefficient(series: Mapping[str, Any], power: int) -> int:
    value = series["coefficients_mod_prime"].get(f"epsilon^{power}", 0)
    if type(value) is not int:
        raise NonadjacentMHVBubbleProjectionError(
            "epsilon-series coefficient must be an integer"
        )
    return value % PRIME


def _vector_from_payload(payload: Mapping[str, Any]) -> dict[str, GFRational]:
    if set(payload) != set(MASTER_IDS):
        raise NonadjacentMHVBubbleProjectionError("upstream master vector changed")
    vector = {master: GFRational.from_payload(payload[master]) for master in MASTER_IDS}
    if any(value.prime != PRIME for value in vector.values()):
        raise NonadjacentMHVBubbleProjectionError("upstream finite field changed")
    return vector


def _formal_zero() -> dict[str, Any]:
    return {
        "epsilon^-2": {"rational_constant_mod_prime": 0},
        "epsilon^-1": {
            "rational_constant_mod_prime": 0,
            "single_logs_mod_prime": {letter: 0 for letter in LOG_LETTERS},
        },
        "epsilon^0": {
            "rational_constant_mod_prime": 0,
            "single_logs_mod_prime": {letter: 0 for letter in LOG_LETTERS},
            "squared_logs_mod_prime": {
                letter: 0 for letter in SQUARED_LOG_LETTERS
            },
            "one_mass_box_finite_functions_mod_prime": {
                function: 0 for function in BOX_FUNCTIONS
            },
            "shifted_six_dimensional_pentagon_mod_prime": 0,
        },
    }


def _add_mod(mapping: dict[str, int], key: str, value: int) -> None:
    mapping[key] = (mapping[key] + value) % PRIME


def _extract_formal_projection(
    vector: Mapping[str, GFRational], invariants: Mapping[str, int]
) -> dict[str, Any]:
    formal = _formal_zero()
    records: list[dict[str, Any]] = []
    for master, (s_name, t_name, mass_name) in BOX_KINEMATICS.items():
        series = epsilon_series(vector[master], through_power=2)
        if series["epsilon_valuation"] < 0:
            raise NonadjacentMHVBubbleProjectionError(
                f"{master} has an unsupported coefficient pole"
            )
        c0, c1, c2 = (_coefficient(series, power) for power in range(3))
        denominator = invariants[s_name] * invariants[t_name] % PRIME
        if denominator == 0:
            raise NonadjacentMHVBubbleProjectionError("singular box kinematics")
        scale = 2 * pow(denominator, -1, PRIME) % PRIME
        double = c0 * scale % PRIME
        single_constant = c1 * scale % PRIME
        finite_constant = c2 * scale % PRIME
        _add_mod(
            formal["epsilon^-2"], "rational_constant_mod_prime", double
        )
        _add_mod(
            formal["epsilon^-1"],
            "rational_constant_mod_prime",
            single_constant,
        )
        _add_mod(
            formal["epsilon^0"], "rational_constant_mod_prime", finite_constant
        )
        signs = {f"L_{mass_name}": 1, f"L_{s_name}": -1, f"L_{t_name}": -1}
        for letter, sign in signs.items():
            _add_mod(
                formal["epsilon^-1"]["single_logs_mod_prime"],
                letter,
                sign * double,
            )
            _add_mod(
                formal["epsilon^0"]["single_logs_mod_prime"],
                letter,
                sign * single_constant,
            )
        formal["epsilon^0"]["one_mass_box_finite_functions_mod_prime"][
            f"F_{master}"
        ] = double
        records.append(
            {
                "master": master,
                "topology": "one_mass_box",
                "kinematics": {"s": s_name, "t": t_name, "M": mass_name},
                "coefficient_series": series,
                "scale_2_over_s_t_mod_prime": scale,
                "epsilon0_contribution": {
                    "rational_constant_mod_prime": finite_constant,
                    "single_logs_mod_prime": {
                        letter: sign * single_constant % PRIME
                        for letter, sign in signs.items()
                    },
                    "finite_function": f"F_{master}",
                    "finite_function_coefficient_mod_prime": double,
                },
            }
        )

    spurious = 0
    inverse_two = pow(2, -1, PRIME)
    for master, invariant_name in BUBBLE_KINEMATICS.items():
        series = epsilon_series(vector[master], through_power=1)
        if series["epsilon_valuation"] < -1:
            raise NonadjacentMHVBubbleProjectionError(
                f"{master} has a pole beyond the certified simple case"
            )
        c_minus_one = _coefficient(series, -1)
        c0 = _coefficient(series, 0)
        c1 = _coefficient(series, 1)
        if c_minus_one:
            spurious += 1
        _add_mod(
            formal["epsilon^-2"],
            "rational_constant_mod_prime",
            c_minus_one,
        )
        _add_mod(
            formal["epsilon^-1"],
            "rational_constant_mod_prime",
            c0 + 2 * c_minus_one,
        )
        log_letter = f"L_{invariant_name}"
        squared_letter = f"L_{invariant_name}^2"
        _add_mod(
            formal["epsilon^-1"]["single_logs_mod_prime"],
            log_letter,
            -c_minus_one,
        )
        finite_constant = (c1 + 2 * c0 + 4 * c_minus_one) % PRIME
        finite_log = (-c0 - 2 * c_minus_one) % PRIME
        finite_log_squared = c_minus_one * inverse_two % PRIME
        _add_mod(
            formal["epsilon^0"], "rational_constant_mod_prime", finite_constant
        )
        _add_mod(
            formal["epsilon^0"]["single_logs_mod_prime"],
            log_letter,
            finite_log,
        )
        _add_mod(
            formal["epsilon^0"]["squared_logs_mod_prime"],
            squared_letter,
            finite_log_squared,
        )
        records.append(
            {
                "master": master,
                "topology": "massless_bubble",
                "kinematics": {"s": invariant_name},
                "coefficient_series": series,
                "simple_1_over_d_minus_4_coefficient_pole_present": bool(c_minus_one),
                "simple_coefficient_pole_mod_prime": c_minus_one,
                "qcdloop_native_bubble_series": {
                    "epsilon^-1": {"rational_constant": 1},
                    "epsilon^0": {
                        "rational_constant": 2,
                        "single_log_coefficient": -1,
                    },
                    "epsilon^1": {
                        "rational_constant": 4,
                        "single_log_coefficient": -2,
                        "squared_log_coefficient": "1/2",
                        "pi_squared_coefficient": 0,
                    },
                },
                "epsilon0_contribution": {
                    "rational_constant_mod_prime": finite_constant,
                    "single_log": log_letter,
                    "single_log_coefficient_mod_prime": finite_log,
                    "squared_log": squared_letter,
                    "squared_log_coefficient_mod_prime": finite_log_squared,
                },
            }
        )
    if spurious != 4:
        raise NonadjacentMHVBubbleProjectionError(
            f"expected four simple bubble coefficient poles, found {spurious}"
        )

    p5_series = epsilon_series(vector["P5_Dplus2"], through_power=0)
    if p5_series["epsilon_valuation"] < 0:
        raise NonadjacentMHVBubbleProjectionError("P5_Dplus2 would generate a pole")
    p5_finite = _coefficient(p5_series, 0)
    formal["epsilon^0"]["shifted_six_dimensional_pentagon_mod_prime"] = p5_finite
    records.append(
        {
            "master": "P5_Dplus2",
            "topology": "shifted_six_dimensional_pentagon",
            "coefficient_series": p5_series,
            "integral_holomorphic_at_epsilon_zero": True,
            "finite_basis_coefficient_mod_prime": p5_finite,
            "function_numerically_evaluated": False,
            "boundary": (
                "retained_exact_basis_element; no higher-epsilon omission or numerical "
                "pentagon target is claimed"
            ),
        }
    )
    return {
        "formal_laurent_coefficients": formal,
        "master_records": records,
        "master_records_sha256": canonical_json_hash(records),
        "simple_spurious_bubble_coefficient_pole_count": spurious,
        "epsilon0_formal_scalar_projection_complete": True,
        "box_finite_functions_retained": True,
        "p5_boundary_retained": True,
    }


def _scale_formal(formal: Mapping[str, Any], factor: int) -> dict[str, Any]:
    result = json.loads(canonical_json_bytes(formal))
    result["epsilon^-2"]["rational_constant_mod_prime"] = (
        result["epsilon^-2"]["rational_constant_mod_prime"] * factor % PRIME
    )
    for power in ("epsilon^-1", "epsilon^0"):
        result[power]["rational_constant_mod_prime"] = (
            result[power]["rational_constant_mod_prime"] * factor % PRIME
        )
        result[power]["single_logs_mod_prime"] = {
            key: value * factor % PRIME
            for key, value in result[power]["single_logs_mod_prime"].items()
        }
    result["epsilon^0"]["squared_logs_mod_prime"] = {
        key: value * factor % PRIME
        for key, value in result["epsilon^0"]["squared_logs_mod_prime"].items()
    }
    result["epsilon^0"]["one_mass_box_finite_functions_mod_prime"] = {
        key: value * factor % PRIME
        for key, value in result["epsilon^0"][
            "one_mass_box_finite_functions_mod_prime"
        ].items()
    }
    result["epsilon^0"]["shifted_six_dimensional_pentagon_mod_prime"] = (
        result["epsilon^0"]["shifted_six_dimensional_pentagon_mod_prime"]
        * factor
        % PRIME
    )
    return result


def _subtract_formal(left: Mapping[str, Any], right: Mapping[str, Any]) -> dict[str, Any]:
    result = _formal_zero()
    result["epsilon^-2"]["rational_constant_mod_prime"] = (
        left["epsilon^-2"]["rational_constant_mod_prime"]
        - right["epsilon^-2"]["rational_constant_mod_prime"]
    ) % PRIME
    for power in ("epsilon^-1", "epsilon^0"):
        result[power]["rational_constant_mod_prime"] = (
            left[power]["rational_constant_mod_prime"]
            - right[power]["rational_constant_mod_prime"]
        ) % PRIME
        result[power]["single_logs_mod_prime"] = {
            key: (left[power]["single_logs_mod_prime"][key]
                  - right[power]["single_logs_mod_prime"][key])
            % PRIME
            for key in LOG_LETTERS
        }
    for slot, keys in (
        ("squared_logs_mod_prime", SQUARED_LOG_LETTERS),
        ("one_mass_box_finite_functions_mod_prime", BOX_FUNCTIONS),
    ):
        result["epsilon^0"][slot] = {
            key: (left["epsilon^0"][slot][key] - right["epsilon^0"][slot][key])
            % PRIME
            for key in keys
        }
    result["epsilon^0"]["shifted_six_dimensional_pentagon_mod_prime"] = (
        left["epsilon^0"]["shifted_six_dimensional_pentagon_mod_prime"]
        - right["epsilon^0"]["shifted_six_dimensional_pentagon_mod_prime"]
    ) % PRIME
    return result


def _assert_upstream_cross_checks(
    point: Mapping[str, Any], schemes: Mapping[str, Any]
) -> dict[str, Any]:
    for scheme in SCHEMES:
        actual_poles = schemes[scheme]["raw"]["formal_laurent_coefficients"]
        upstream_poles = point["pole_extraction"][f"{scheme}_raw"]["formal_poles"]
        if actual_poles["epsilon^-2"] != upstream_poles["epsilon^-2"] or (
            actual_poles["epsilon^-1"] != upstream_poles["epsilon^-1"]
        ):
            raise NonadjacentMHVBubbleProjectionError(
                f"{point['point_id']} {scheme} poles changed during finite projection"
            )
    difference = _subtract_formal(
        schemes["HV"]["raw"]["formal_laurent_coefficients"],
        schemes["FDH"]["raw"]["formal_laurent_coefficients"],
    )
    upstream_difference = point["scheme_difference_extraction"][
        "HV_minus_FDH_raw"
    ]["formal_coefficients"]
    if (
        difference["epsilon^-2"] != upstream_difference["epsilon^-2"]
        or difference["epsilon^-1"] != upstream_difference["epsilon^-1"]
    ):
        raise NonadjacentMHVBubbleProjectionError("upstream scheme pole difference changed")
    finite = difference["epsilon^0"]
    if any(finite["squared_logs_mod_prime"].values()):
        raise NonadjacentMHVBubbleProjectionError(
            "HV-FDH squared-log terms failed to cancel"
        )
    comparable = {
        key: finite[key]
        for key in (
            "rational_constant_mod_prime",
            "single_logs_mod_prime",
            "one_mass_box_finite_functions_mod_prime",
            "shifted_six_dimensional_pentagon_mod_prime",
        )
    }
    if comparable != upstream_difference["epsilon^0"]:
        raise NonadjacentMHVBubbleProjectionError(
            f"{point['point_id']} finite HV-FDH cross-check failed"
        )
    return {
        "FDH_poles_equal_frozen_prediction": True,
        "HV_poles_equal_frozen_prediction": True,
        "HV_minus_FDH_complete_formal_difference_equal_frozen_prediction": True,
        "HV_minus_FDH_squared_logs_zero": True,
        "difference_sha256": canonical_json_hash(difference),
    }


def _projection_payload(spec: Mapping[str, Any], inputs: Mapping[str, Any]) -> dict[str, Any]:
    upstream = inputs["prediction"]["payload"]
    points = upstream.get("point_predictions", [])
    if [point.get("point_id") for point in points] != list(POINT_IDS):
        raise NonadjacentMHVBubbleProjectionError("upstream point inventory changed")
    output = []
    for point in points:
        if (
            point.get("helicity_id") != "mhv_nonadjacent"
            or point.get("helicities") != [-1, 1, -1, 1, 1]
            or point.get("prime") != PRIME
            or point.get("exact_MI_vectors_complete") is not True
        ):
            raise NonadjacentMHVBubbleProjectionError("upstream point scope changed")
        invariants = point["adjacent_invariants_mod_prime"]
        if set(invariants) != set(INVARIANTS) or any(
            type(value) is not int or value % PRIME == 0
            for value in invariants.values()
        ):
            raise NonadjacentMHVBubbleProjectionError("invalid point invariants")
        affine = point["affine_vectors"]
        schemes: dict[str, Any] = {}
        for scheme, component_key, hash_key in (
            (
                "FDH",
                "FDH_V0_plus_2V1_components",
                "FDH_component_vector_sha256",
            ),
            (
                "HV",
                "HV_V0_plus_d_minus_2_V1_components",
                "HV_component_vector_sha256",
            ),
        ):
            components = affine[component_key]
            if canonical_json_hash(components) != affine[hash_key]:
                raise NonadjacentMHVBubbleProjectionError(
                    f"{point['point_id']} {scheme} component hash mismatch"
                )
            raw = _extract_formal_projection(
                _vector_from_payload(components), invariants
            )
            factor = point["normalization"]["sqrt2_power5_mod_prime"]
            normalized = _scale_formal(raw["formal_laurent_coefficients"], factor)
            schemes[scheme] = {
                "exact_MI_vector_sha256": affine[hash_key],
                "raw": raw,
                "sqrt2_power5_amplitude_formal_laurent_coefficients": normalized,
                "sqrt2_power5_mod_prime": factor,
            }
        checks = _assert_upstream_cross_checks(point, schemes)
        output.append(
            {
                "point_id": point["point_id"],
                "seed": point["seed"],
                "parity_sheet": point["parity_sheet"],
                "helicity_id": point["helicity_id"],
                "helicities": point["helicities"],
                "prime": PRIME,
                "adjacent_invariants_mod_prime": invariants,
                "schemes": schemes,
                "upstream_cross_checks": checks,
            }
        )
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "status": STATUS,
        "normalization_id": "qcdloop_native_rGamma_divided",
        "bubble_formula": dict(spec["massless_bubble_contract"]),
        "formal_basis": {
            "single_logs": list(LOG_LETTERS),
            "squared_logs": list(SQUARED_LOG_LETTERS),
            "one_mass_box_finite_functions": list(BOX_FUNCTIONS),
            "shifted_six_dimensional_pentagon": "P5_Dplus2",
        },
        "point_projections": output,
        "point_projections_sha256": canonical_json_hash(output),
        "aggregate": {
            "point_count": len(output),
            "scheme_projection_count": len(output) * len(SCHEMES),
            "spurious_bubble_locus_count": sum(
                row["schemes"]["FDH"]["raw"][
                    "simple_spurious_bubble_coefficient_pole_count"
                ]
                for row in output
            ),
            "individual_scheme_spurious_term_count": sum(
                row["schemes"][scheme]["raw"][
                    "simple_spurious_bubble_coefficient_pole_count"
                ]
                for row in output
                for scheme in SCHEMES
            ),
            "all_individual_FDH_HV_epsilon0_projections_complete": True,
            "all_frozen_poles_unchanged": True,
            "all_frozen_HV_minus_FDH_differences_reproduced": True,
            "all_box_finite_functions_retained": True,
            "all_p5_boundaries_retained": True,
            "finite_target_read": False,
        },
        "claim_boundary": dict(spec["claim_boundary"]),
    }


def _evidence_payload(spec: Mapping[str, Any], inputs: Mapping[str, Any]) -> dict[str, Any]:
    scalar = spec["scalar_convention_sources"]
    upstream = spec["upstream_prediction"]
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "upstream_lineage": {
            "prediction_spec_sha256": upstream["spec_sha256"],
            "prediction_bundle_content_sha256": inputs["manifest"]["content_hash"],
            "pre_target_prediction_content_sha256": inputs["prediction"][
                "content_hash"
            ],
            "prediction_certificate_content_sha256": inputs["certificate"][
                "content_hash"
            ],
            "upstream_status": inputs["certificate"]["payload"]["status"],
            "upstream_exact_MI_vectors_retained": True,
            "upstream_projection_blocker_consumed_not_overwritten": True,
        },
        "qcdloop_primary_source_evidence": {
            "library": "QCDLoop",
            "version": scalar["qcdloop_version"],
            "git_tag": scalar["qcdloop_git_tag"],
            "git_commit": scalar["qcdloop_git_commit"],
            "source_archive_sha256": scalar["qcdloop_source_archive_sha256"],
            "bubble_source_sha256": scalar["qcdloop_bubble_source_sha256"],
            "normalization_source_sha256": scalar[
                "qcdloop_normalization_source_sha256"
            ],
            "primary_paper": scalar["primary_paper"],
            "native_integral": inputs["scalar_config"]["normalization"][
                "native_integral"
            ],
            "normalization_id": scalar["normalization_id"],
            "official_BB3_finite_term_matches_2_minus_L_s": True,
            "official_source_divides_by_rGamma": True,
        },
        "exact_derivation": {
            "unnormalized_gamma_ratio": (
                "Gamma(epsilon)*Gamma(1-epsilon)^2/Gamma(2-2*epsilon)"
            ),
            "rGamma": (
                "Gamma(1+epsilon)*Gamma(1-epsilon)^2/Gamma(1-2*epsilon)"
            ),
            "gamma_recurrence_1": "Gamma(epsilon)/Gamma(1+epsilon)=1/epsilon",
            "gamma_recurrence_2": (
                "Gamma(1-2*epsilon)/Gamma(2-2*epsilon)=1/(1-2*epsilon)"
            ),
            "exact_native_result": (
                "exp(-epsilon*L_s)/(epsilon*(1-2*epsilon))"
            ),
            "geometric_coefficients_through_epsilon2": [1, 2, 4],
            "exponential_coefficients_through_epsilon2": [
                "1",
                "-L_s",
                "L_s^2/2",
            ],
            "laurent_coefficients": {
                "epsilon^-1": "1",
                "epsilon^0": "2-L_s",
                "epsilon^1": "4-2*L_s+L_s^2/2",
            },
            "epsilon1_constant": 4,
            "pi_squared_coefficient": 0,
            "rGamma_or_prefactor_constants_not_mixed_into_native_result": True,
        },
        "production_import_boundary": inputs["import_audit"],
        "target_boundary": dict(spec["target_boundary"]),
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
    evidence = make_artifact(
        artifact_type=EVIDENCE_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload=_evidence_payload(spec, inputs),
        upstream_hashes=[stage["content_hash"]],
    )
    projection = make_artifact(
        artifact_type=PROJECTION_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload=_projection_payload(spec, inputs),
        upstream_hashes=[evidence["content_hash"]],
    )
    aggregate = projection["payload"]["aggregate"]
    if (
        aggregate["point_count"] != 10
        or aggregate["scheme_projection_count"] != 20
        or aggregate["spurious_bubble_locus_count"] != 40
        or aggregate["individual_scheme_spurious_term_count"] != 80
    ):
        raise NonadjacentMHVBubbleProjectionError("projection aggregate changed")
    certificate_payload = {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "status": STATUS,
        "lineage": {
            "source_and_lineage_evidence_sha256": evidence["content_hash"],
            "individual_projection_sha256": projection["content_hash"],
            "upstream_prediction_sha256": inputs["prediction"]["content_hash"],
            "upstream_prediction_certificate_sha256": inputs["certificate"][
                "content_hash"
            ],
            "scalar_toolchain_certificate_sha256": inputs["scalar_certificate"][
                "content_hash"
            ],
        },
        "acceptance": {
            "qcdloop_rGamma_divided_bubble_through_epsilon1_derived": True,
            "epsilon1_constant_is_4": True,
            "epsilon1_pi_squared_coefficient_is_zero": True,
            "all_ten_points_projected": True,
            "all_twenty_individual_FDH_HV_projections_complete": True,
            "all_forty_spurious_bubble_loci_closed": True,
            "all_eighty_scheme_specific_spurious_terms_closed": True,
            "all_frozen_poles_reproduced": True,
            "all_frozen_HV_minus_FDH_finite_differences_reproduced": True,
            "box_finite_functions_retained_formally": True,
            "P5_boundary_retained": True,
            "finite_BDK_target_read": False,
        },
        "counts": {
            "point_count": aggregate["point_count"],
            "scheme_projection_count": aggregate["scheme_projection_count"],
            "spurious_bubble_locus_count": aggregate["spurious_bubble_locus_count"],
            "individual_scheme_spurious_term_count": aggregate[
                "individual_scheme_spurious_term_count"
            ],
            "master_records_per_scheme_projection": len(MASTER_IDS),
        },
        "formal_projection_manifest_sha256": projection["payload"][
            "point_projections_sha256"
        ],
        "target_and_observable_boundary": {
            "finite_BDK_target_present": False,
            "finite_BDK_target_imported": False,
            "numerical_finite_remainder_benchmark_complete": False,
            "external_field_factor_imported": False,
            "external_field_equivalence_complete": False,
            "unregulated_56_graph_integration_equivalence_claimed": False,
            "formula_shaped_ansatz_only": True,
        },
        "claim_boundary": dict(spec["claim_boundary"]),
    }
    certificate = make_artifact(
        artifact_type=CERTIFICATE_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload=certificate_payload,
        upstream_hashes=[projection["content_hash"]],
    )
    return {
        STAGE_PATH: stage,
        EVIDENCE_PATH: evidence,
        PROJECTION_PATH: projection,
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
        metadata={
            "stage_id": "5pt-nonadjacent-mhv-massless-bubble-epsilon1-projection-v1"
        },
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
) -> NonadjacentMHVBubbleProjectionVerification:
    expected_artifacts, expected_manifest = build_bundle(spec_path)
    root = Path(artifact_root)
    actual = {
        logical_path: read_artifact(root / logical_path)
        for logical_path in expected_artifacts
    }
    manifest = read_artifact(manifest_path)
    verify_bundle_manifest(manifest, actual)
    if canonical_json_bytes(manifest) != canonical_json_bytes(expected_manifest):
        raise NonadjacentMHVBubbleProjectionError(
            "bundle manifest differs from strict live regeneration"
        )
    for logical_path, expected in expected_artifacts.items():
        if canonical_json_bytes(actual[logical_path]) != canonical_json_bytes(expected):
            raise NonadjacentMHVBubbleProjectionError(
                f"{logical_path} differs from strict live regeneration"
            )
    certificate = actual[CERTIFICATE_PATH]
    verify_artifact(certificate)
    counts = certificate["payload"]["counts"]
    claims = certificate["payload"]["claim_boundary"]
    return NonadjacentMHVBubbleProjectionVerification(
        spec_hash=certificate["spec_hash"],
        manifest_hash=manifest["content_hash"],
        evidence_hash=actual[EVIDENCE_PATH]["content_hash"],
        projection_hash=actual[PROJECTION_PATH]["content_hash"],
        certificate_hash=certificate["content_hash"],
        point_count=counts["point_count"],
        scheme_projection_count=counts["scheme_projection_count"],
        spurious_bubble_locus_count=counts["spurious_bubble_locus_count"],
        individual_scheme_spurious_term_count=counts[
            "individual_scheme_spurious_term_count"
        ],
        status=certificate["payload"]["status"],
        finite_target_verified=claims["finite_BDK_target_verified"],
        external_field_equivalence_complete=claims[
            "external_field_equivalence_complete"
        ],
    )


__all__ = [
    "CERTIFICATE_PATH",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_MANIFEST_PATH",
    "DEFAULT_SPEC_PATH",
    "EVIDENCE_PATH",
    "PROJECTION_PATH",
    "STAGE_PATH",
    "STATUS",
    "NonadjacentMHVBubbleProjectionError",
    "NonadjacentMHVBubbleProjectionVerification",
    "build_bundle",
    "build_bundle_artifacts",
    "epsilon_series",
    "load_stage_spec",
    "stage_spec_hash",
    "validate_stage_spec",
    "verify_bundle",
    "write_bundle",
]
