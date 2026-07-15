"""Conditional NLO omission theorem for the shifted five-point pentagon.

The exact canonical basis keeps ``P5_Dplus2``.  This module proves a narrower
statement: the generic Euclidean massless scalar pentagon in ``6-2*epsilon``
is holomorphic at ``epsilon=0`` and the BDK recurrence supplies an explicit
``epsilon*c0`` coefficient.  An executable assessment may therefore omit the
master through ``epsilon^0`` only after an *actual, complete* coefficient
inventory passes the exact Laurent and kinematic-domain checks below.

The default persistent artifact intentionally has status
``CONDITIONAL_THEOREM_VERIFIED`` because the graph/integrand coefficient is a
downstream input.  Floating-point values appear only in a labelled smoke test;
the proof certificate is the five-chart positive-polynomial enumeration.
"""

from __future__ import annotations

import argparse
from fractions import Fraction
import json
import math
from pathlib import Path
import re
from typing import Any, Mapping, Sequence

import yaml

from .artifact_dag import (
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    make_bundle_manifest,
    read_artifact,
    verify_bundle_manifest,
    write_artifact,
)
from .canonical_integral_basis import (
    DEFAULT_V2_SPEC_PATH,
    MANIFEST_NAME as CANONICAL_MANIFEST_NAME,
    load_canonical_integral_basis_v2_spec,
    verify_canonical_integral_basis_v2_bundle,
)
from .integral_basis import load_integral_basis_spec
from .kira_explicit_reduction import (
    SHIFT_CERTIFICATE_PATH,
    derive_dimension_shift_certificate,
)


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs" / "shifted_pentagon_nlo_omission.yaml"
DEFAULT_ARTIFACT_ROOT = ROOT / "artifacts"
DEFAULT_MANIFEST_PATH = DEFAULT_ARTIFACT_ROOT / "shifted_pentagon_nlo_bundle.json"

STAGE_PATH = "shifted-pentagon-nlo/dag/stage_spec.json"
CANONICAL_EVIDENCE_PATH = (
    "shifted-pentagon-nlo/dag/canonical_integral_basis_v2_evidence_snapshot.json"
)
BDK_EVIDENCE_PATH = "shifted-pentagon-nlo/dag/bdk_dimension_recurrence_evidence_snapshot.json"
FINITENESS_CERTIFICATE_PATH = (
    "shifted-pentagon-nlo/certificates/"
    "ShiftedPentagonSixDimensionalFinitenessCertificate.json"
)
THEOREM_CERTIFICATE_PATH = (
    "shifted-pentagon-nlo/certificates/"
    "ShiftedPentagonNLOOmissionConditionalTheoremCertificate.json"
)
MANIFEST_NAME = "shifted_pentagon_nlo_bundle.json"

CONDITIONAL_STATUS = "CONDITIONAL_THEOREM_VERIFIED"
AUTHORIZED_STATUS = "NLO_THROUGH_EPS0_OMISSION_AUTHORIZED"
DEFAULT_BLOCKER = "ACTUAL_P5_COEFFICIENT_INVENTORY_NOT_YET_SUPPLIED"
ADMISSIBLE_SOURCE_KIND = "DYNAMIC_CANONICAL_COEFFICIENT_CERTIFICATE_D4_MINUS_2EPS"

_HASH_RE = re.compile(r"[0-9a-f]{64}\Z")
_SAFE_EXPR_RE = re.compile(r"[A-Za-z0-9_+\-*/() \t]+\Z")
_IDENTIFIER_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_INVARIANT_NAMES = ("s12", "s23", "s34", "s45", "s51")
_ALLOWED_SYMBOL_NAMES = frozenset((*_INVARIANT_NAMES, "epsilon", "D_loop"))


class ShiftedPentagonNLOError(ValueError):
    """Raised for malformed specs, evidence, or coefficient inventories."""


def _plain(value: Any) -> Any:
    return json.loads(canonical_json_bytes(value).decode("utf-8"))


def _assert_equal(label: str, observed: Any, expected: Any) -> None:
    if canonical_json_bytes(observed) != canonical_json_bytes(expected):
        raise ShiftedPentagonNLOError(f"{label} differs from strict live regeneration")


def _require_hash(value: Any, where: str) -> str:
    if not isinstance(value, str) or _HASH_RE.fullmatch(value) is None:
        raise ShiftedPentagonNLOError(f"{where} must be a lowercase SHA-256 hash")
    return value


def _load_yaml_mapping(path: Path) -> dict[str, Any]:
    try:
        value = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise ShiftedPentagonNLOError(f"cannot load StageSpec {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ShiftedPentagonNLOError("shifted-pentagon StageSpec must be a mapping")
    return _plain(value)


def validate_stage_spec(value: Mapping[str, Any]) -> None:
    required = {
        "schema_version",
        "stage_id",
        "claim",
        "scope",
        "upstream",
        "feynman_parameter_proof",
        "authorization_contract",
        "artifact_chain",
        "promotion_boundary",
    }
    if set(value) != required:
        raise ShiftedPentagonNLOError("shifted-pentagon StageSpec root fields changed")
    if value.get("schema_version") != 1:
        raise ShiftedPentagonNLOError("unsupported shifted-pentagon StageSpec version")
    if value.get("stage_id") != "5pt-shifted-pentagon-nlo-omission-v1":
        raise ShiftedPentagonNLOError("unexpected shifted-pentagon stage_id")
    if value.get("claim") != CONDITIONAL_STATUS:
        raise ShiftedPentagonNLOError("StageSpec may claim only the conditional theorem")

    scope = value.get("scope")
    if not isinstance(scope, Mapping):
        raise ShiftedPentagonNLOError("StageSpec scope must be a mapping")
    if scope.get("integral_id") != "P5_Dplus2":
        raise ShiftedPentagonNLOError("StageSpec must concern P5_Dplus2")
    if scope.get("shifted_dimension") != "6-2*epsilon":
        raise ShiftedPentagonNLOError("shifted dimension must be 6-2*epsilon")
    if scope.get("gate1_claimed") is not False or scope.get("p1_claimed") is not False:
        raise ShiftedPentagonNLOError("conditional theorem cannot claim Gate1 or P1")
    if tuple(scope.get("euclidean_conditions", ())) != tuple(
        f"{name}<0" for name in _INVARIANT_NAMES
    ):
        raise ShiftedPentagonNLOError("generic Euclidean invariant conditions changed")

    upstream = value.get("upstream")
    if not isinstance(upstream, Mapping) or set(upstream) != {
        "canonical_basis_v2",
        "bdk_dimension_recurrence",
    }:
        raise ShiftedPentagonNLOError("StageSpec upstream registry changed")
    canonical = upstream["canonical_basis_v2"]
    bdk = upstream["bdk_dimension_recurrence"]
    if not isinstance(canonical, Mapping) or not isinstance(bdk, Mapping):
        raise ShiftedPentagonNLOError("StageSpec upstream records must be mappings")
    for field in ("spec_sha256", "manifest_sha256", "certificate_sha256"):
        _require_hash(canonical.get(field), f"upstream.canonical_basis_v2.{field}")
    _require_hash(
        bdk.get("certificate_sha256"),
        "upstream.bdk_dimension_recurrence.certificate_sha256",
    )
    if canonical.get("exact_master_count") != 11:
        raise ShiftedPentagonNLOError("canonical upstream must retain eleven exact masters")
    if canonical.get("exact_shifted_pentagon_retained") is not True:
        raise ShiftedPentagonNLOError("canonical upstream must retain P5_Dplus2")

    proof = value.get("feynman_parameter_proof")
    if not isinstance(proof, Mapping):
        raise ShiftedPentagonNLOError("Feynman-parameter proof contract must be a mapping")
    if proof.get("chart_count") != 5:
        raise ShiftedPentagonNLOError("the proof must enumerate five primary charts")
    if proof.get("convergence_strip") != "-2<Re(epsilon)<1":
        raise ShiftedPentagonNLOError("the certified convergence strip changed")
    if proof.get("numerical_smoke_is_proof") is not False:
        raise ShiftedPentagonNLOError("numerical smoke must not be promoted to proof")
    edges = proof.get("edge_terms")
    if not isinstance(edges, list) or len(edges) != 5:
        raise ShiftedPentagonNLOError("the F polynomial must contain five edge terms")

    authorization = value.get("authorization_contract")
    if not isinstance(authorization, Mapping):
        raise ShiftedPentagonNLOError("authorization contract must be a mapping")
    if authorization.get("output_authorized_status") != AUTHORIZED_STATUS:
        raise ShiftedPentagonNLOError("authorized result code changed")
    if authorization.get("default_status_without_actual_coefficient") != CONDITIONAL_STATUS:
        raise ShiftedPentagonNLOError("default result must remain conditional")
    if authorization.get("actual_integrand_coefficient_available_in_this_stage") is not False:
        raise ShiftedPentagonNLOError("StageSpec cannot pretend an actual coefficient exists")
    admissibility = authorization.get("source_admissibility")
    if not isinstance(admissibility, Mapping):
        raise ShiftedPentagonNLOError("authorization source-admissibility contract is missing")
    if admissibility.get("required_kind") != ADMISSIBLE_SOURCE_KIND:
        raise ShiftedPentagonNLOError("actual coefficient source kind changed")
    rejected = tuple(admissibility.get("rejected_inputs", ()))
    if set(rejected) != {
        "fixed_finite_field_sample_only",
        "D_loop_6_only_target",
        "unreduced_five_index_target_vector",
    }:
        raise ShiftedPentagonNLOError("inadmissible coefficient source list changed")

    boundary = value.get("promotion_boundary")
    if not isinstance(boundary, Mapping):
        raise ShiftedPentagonNLOError("promotion boundary must be a mapping")
    if boundary.get("emitted_status") != CONDITIONAL_STATUS:
        raise ShiftedPentagonNLOError("persistent theorem status must remain conditional")
    if boundary.get("blocker") != DEFAULT_BLOCKER:
        raise ShiftedPentagonNLOError("persistent theorem blocker changed")
    if boundary.get("gate1_complete") is not False or boundary.get("p1_complete") is not False:
        raise ShiftedPentagonNLOError("conditional theorem cannot complete Gate1/P1")


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    value = _load_yaml_mapping(Path(path))
    validate_stage_spec(value)
    return value


def stage_spec_hash(spec: Mapping[str, Any]) -> str:
    validate_stage_spec(spec)
    return canonical_json_hash(spec)


def _edge_registry(spec: Mapping[str, Any]) -> tuple[tuple[str, tuple[int, int]], ...]:
    edges: list[tuple[str, tuple[int, int]]] = []
    seen_pairs: set[tuple[int, int]] = set()
    seen_coefficients: set[str] = set()
    for raw in spec["feynman_parameter_proof"]["edge_terms"]:
        if not isinstance(raw, Mapping) or set(raw) != {"coefficient", "vertices"}:
            raise ShiftedPentagonNLOError("each F-polynomial edge term has invalid fields")
        coefficient = raw["coefficient"]
        vertices = raw["vertices"]
        if not isinstance(coefficient, str) or coefficient in seen_coefficients:
            raise ShiftedPentagonNLOError("F-polynomial coefficients must be unique strings")
        if not isinstance(vertices, list) or len(vertices) != 2:
            raise ShiftedPentagonNLOError("each F-polynomial monomial must join two vertices")
        try:
            left, right = (int(vertices[0]), int(vertices[1]))
        except (TypeError, ValueError) as exc:
            raise ShiftedPentagonNLOError("F-polynomial vertices must be integers") from exc
        if left == right or left not in range(5) or right not in range(5):
            raise ShiftedPentagonNLOError("F-polynomial edge has an invalid vertex")
        pair = tuple(sorted((left, right)))
        if pair in seen_pairs:
            raise ShiftedPentagonNLOError("F-polynomial repeats an edge")
        seen_pairs.add(pair)
        seen_coefficients.add(coefficient)
        edges.append((coefficient, pair))
    degrees = {vertex: 0 for vertex in range(5)}
    for _, (left, right) in edges:
        degrees[left] += 1
        degrees[right] += 1
    if set(degrees.values()) != {2}:
        raise ShiftedPentagonNLOError("F-polynomial support must be a five-cycle")
    return tuple(edges)


def derive_primary_chart_enumeration(spec: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Enumerate the exact positive lower bound in every largest-parameter chart."""

    edges = _edge_registry(spec)
    charts: list[dict[str, Any]] = []
    for root in range(5):
        incident = sorted(
            next(vertex for vertex in pair if vertex != root)
            for _, pair in edges
            if root in pair
        )
        if len(incident) != 2:
            raise ShiftedPentagonNLOError("primary chart root does not have degree two")
        remaining = sorted(set(range(5)) - {root, *incident})
        if len(remaining) != 2:
            raise ShiftedPentagonNLOError("primary chart does not leave two middle vertices")
        middle_pair = tuple(remaining)
        if middle_pair not in {pair for _, pair in edges}:
            raise ShiftedPentagonNLOError("primary chart lacks the disjoint pair monomial")

        supports: list[dict[str, Any]] = []
        for coefficient, pair in edges:
            support = [vertex for vertex in pair if vertex != root]
            supports.append({"coefficient": coefficient, "support": support})

        weights = {
            vertex: Fraction(1, 3) if vertex in incident else Fraction(1, 6)
            for vertex in range(5)
            if vertex != root
        }
        support_weights = [
            sum((weights[vertex] for vertex in item["support"]), Fraction(0))
            for item in supports
        ]
        if sum(weights.values(), Fraction(0)) != 1:
            raise ShiftedPentagonNLOError("chart LP primal weights do not sum to one")
        if min(support_weights) != Fraction(1, 3):
            raise ShiftedPentagonNLOError("chart LP primal witness does not attain t=1/3")

        # Exact dual cover: t<=w_u, t<=w_v, t<=w_p+w_q.  Adding the
        # three inequalities gives 3t<=sum_i w_i=1, proving optimality.
        dual_supports = [[incident[0]], [incident[1]], list(middle_pair)]
        if sorted(vertex for support in dual_supports for vertex in support) != sorted(weights):
            raise ShiftedPentagonNLOError("chart LP dual cover is not a partition")
        charts.append(
            {
                "chart_root": root,
                "chart_coordinates": sorted(weights),
                "polynomial_supports": supports,
                "positive_lower_bound_supports": dual_supports,
                "positive_lower_bound": (
                    f"a_min*(y{incident[0] + 1}+y{incident[1] + 1}"
                    f"+y{remaining[0] + 1}*y{remaining[1] + 1})"
                ),
                "exact_lp_primal": {
                    "normalization": "sum(w_i)=1",
                    "weights": {str(key): str(value) for key, value in sorted(weights.items())},
                    "minimum_monomial_weight": "1/3",
                },
                "exact_lp_dual": {
                    "partition_supports": dual_supports,
                    "inequality": "3*t<=sum(w_i)=1",
                    "maximum_minimum_monomial_weight": "1/3",
                },
                "epsilon0_exponent_margin": "1/3",
            }
        )
    return charts


def _radical_inverse(index: int, base: int) -> float:
    result = 0.0
    factor = 1.0 / base
    while index:
        index, digit = divmod(index, base)
        result += digit * factor
        factor /= base
    return result


def _smoke_estimate(sample_count: int, epsilon: float) -> float:
    # Four sorted low-discrepancy coordinates give uniform Dirichlet(1^5)
    # spacings.  The simplex volume is 1/4!, hence the final division by 24.
    coefficients = (1.0, 1.2, 1.4, 1.8, 2.2)
    total = 0.0
    for index in range(1, sample_count + 1):
        ordered = sorted(
            _radical_inverse(index, base) for base in (2, 3, 5, 7)
        )
        x = (
            ordered[0],
            ordered[1] - ordered[0],
            ordered[2] - ordered[1],
            ordered[3] - ordered[2],
            1.0 - ordered[3],
        )
        polynomial = (
            coefficients[0] * x[0] * x[2]
            + coefficients[1] * x[1] * x[3]
            + coefficients[2] * x[2] * x[4]
            + coefficients[3] * x[3] * x[0]
            + coefficients[4] * x[4] * x[1]
        )
        total += polynomial ** (-2.0 - epsilon)
    return math.gamma(2.0 + epsilon) * total / sample_count / 24.0


def derive_numerical_smoke() -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    for epsilon in (-0.25, 0.0, 0.25):
        coarse = _smoke_estimate(4096, epsilon)
        fine = _smoke_estimate(16384, epsilon)
        if not all(math.isfinite(value) and value > 0 for value in (coarse, fine)):
            raise ShiftedPentagonNLOError("shifted-pentagon numerical smoke is non-finite")
        rows.append(
            {
                "epsilon": format(epsilon, ".2f"),
                "samples_coarse": 4096,
                "samples_fine": 16384,
                "estimate_coarse": format(coarse, ".17g"),
                "estimate_fine": format(fine, ".17g"),
                "relative_change": format(abs(fine - coarse) / fine, ".17g"),
                "finite_positive": True,
            }
        )
    return {
        "role": "NUMERICAL_SMOKE_ONLY_NOT_A_PROOF",
        "euclidean_minus_s_values": ["1", "6/5", "7/5", "9/5", "11/5"],
        "deterministic_sequence": "Halton(2,3,5,7)_sorted_simplex_spacings",
        "rows": rows,
    }


def derive_finiteness_certificate_payload(spec: Mapping[str, Any]) -> dict[str, Any]:
    charts = derive_primary_chart_enumeration(spec)
    return {
        "schema_version": 1,
        "certificate_id": "ShiftedPentagonSixDimensionalFinitenessCertificate-v1",
        "status": "P5_6_MINUS_2EPS_HOLOMORPHIC_AT_EPSILON_ZERO_GENERIC_EUCLIDEAN",
        "integral": {
            "id": "P5_Dplus2",
            "dimension": "6-2*epsilon",
            "feynman_parameter_exponent": "-2-epsilon",
            "gamma_prefactor": "Gamma(2+epsilon)",
            "euclidean_coefficient_condition": "a_i=-s_i>0 for all five adjacent invariants",
        },
        "primary_chart_proof": {
            "cover": "choose a largest x_r; y_i=x_i/x_r lies in [0,1]",
            "chart_count": 5,
            "charts": charts,
            "uniform_positive_coefficient_bound": "a_min=min_i(-s_i)>0",
            "elementary_integrability_reduction": {
                "lower_bound": "F_chart>=a_min*(u+v+p*q)",
                "absolute_exponent": "a=2+Re(epsilon)",
                "uv_in_uv_variables": (
                    "integrating u,v gives at worst C*(p*q)^(-Re(epsilon)) "
                    "for Re(epsilon)>0, and a logarithm or bounded function otherwise"
                ),
                "endpoint_condition": "integral_0^1 dp integral_0^1 dq (p*q)^(-delta) is finite for delta<1",
                "ir_condition": "Re(epsilon)<1",
            },
        },
        "uv_proof": {
            "one_loop_no_uv_subdivergences": True,
            "large_loop_measure_times_integrand": "r^(D-1)*r^(-10)=r^(-5-2*epsilon)",
            "condition": "Re(epsilon)>-2",
        },
        "analyticity": {
            "absolute_convergence_strip": "-2<Re(epsilon)<1",
            "gamma_prefactor_holomorphic_in_strip": True,
            "epsilon_zero_is_in_open_strip": True,
            "laurent_valuation_at_epsilon_zero": ">=0",
            "uv_pole_at_epsilon_zero": False,
            "soft_or_collinear_pole_at_epsilon_zero": False,
        },
        "numerical_smoke": derive_numerical_smoke(),
        "proof_boundary": {
            "numerical_smoke_used_as_proof": False,
            "non_euclidean_continuation_claimed": False,
            "exceptional_kinematic_limits_claimed": False,
        },
    }


def _sympy_context() -> tuple[Any, dict[str, Any]]:
    try:
        import sympy as sp
    except ImportError as exc:  # pragma: no cover - project pins sympy
        raise ShiftedPentagonNLOError("exact omission assessment requires sympy") from exc
    symbols = {name: sp.Symbol(name) for name in _ALLOWED_SYMBOL_NAMES}
    return sp, symbols


def _parse_rational_expression(expression: Any, *, where: str) -> tuple[Any, Any, dict[str, Any]]:
    if not isinstance(expression, str) or not expression.strip():
        raise ShiftedPentagonNLOError(f"{where} must be a nonempty expression string")
    if _SAFE_EXPR_RE.fullmatch(expression) is None:
        raise ShiftedPentagonNLOError(f"{where} contains forbidden expression syntax")
    identifiers = set(_IDENTIFIER_RE.findall(expression))
    unknown = sorted(identifiers - _ALLOWED_SYMBOL_NAMES)
    if unknown:
        raise ShiftedPentagonNLOError(f"{where} contains unknown symbols: {unknown}")
    if "//" in expression or "***" in expression:
        raise ShiftedPentagonNLOError(f"{where} contains an unsupported operator")
    sp, symbols = _sympy_context()
    try:
        value = sp.sympify(expression, locals=symbols, evaluate=True)
        value = sp.cancel(value.subs(symbols["D_loop"], 4 - 2 * symbols["epsilon"]))
    except (TypeError, ValueError, SyntaxError) as exc:
        raise ShiftedPentagonNLOError(f"cannot parse {where}: {exc}") from exc
    if value.has(sp.nan, sp.zoo, sp.oo, -sp.oo):
        raise ShiftedPentagonNLOError(f"{where} is not a finite rational expression")
    numerator, denominator = sp.fraction(value)
    if not (numerator.is_polynomial(*symbols.values()) and denominator.is_polynomial(*symbols.values())):
        raise ShiftedPentagonNLOError(f"{where} is not rational in the allowed symbols")
    return sp, value, symbols


def _epsilon_valuation(sp: Any, expression: Any, epsilon: Any) -> dict[str, Any]:
    expression = sp.cancel(expression)
    if expression == 0:
        return {
            "valuation": "infinity",
            "leading_coefficient": "0",
            "normalized_expression": "0",
        }
    numerator, denominator = sp.fraction(expression)
    numerator_poly = sp.Poly(numerator, epsilon)
    denominator_poly = sp.Poly(denominator, epsilon)
    numerator_order = min(term[0][0] for term in numerator_poly.terms())
    denominator_order = min(term[0][0] for term in denominator_poly.terms())
    valuation = int(numerator_order - denominator_order)
    leading = sp.cancel(expression / epsilon**valuation).subs(epsilon, 0)
    return {
        "valuation": valuation,
        "leading_coefficient": sp.sstr(sp.factor(leading), order="lex"),
        "normalized_expression": sp.sstr(sp.factor(expression), order="lex"),
    }


def _dimension_recurrence_audit(bdk_payload: Mapping[str, Any]) -> dict[str, Any]:
    sp, symbols = _sympy_context()
    generated = bdk_payload.get("generated_coefficients")
    if not isinstance(generated, Mapping):
        raise ShiftedPentagonNLOError("BDK evidence lacks generated coefficients")
    c0_text = generated.get("c0")
    if not isinstance(c0_text, str):
        raise ShiftedPentagonNLOError("BDK evidence lacks c0")
    _, c0, _ = _parse_rational_expression(c0_text, where="BDK c0")
    terms = generated.get("project_recurrence_terms")
    if not isinstance(terms, list):
        raise ShiftedPentagonNLOError("BDK evidence lacks recurrence terms")
    shifted = [term for term in terms if term.get("target_master") == "P5_Dplus2"]
    if len(shifted) != 1:
        raise ShiftedPentagonNLOError("BDK evidence must have one shifted-pentagon term")
    _, shifted_coefficient, _ = _parse_rational_expression(
        shifted[0].get("coefficient"), where="BDK shifted coefficient"
    )
    epsilon = symbols["epsilon"]
    residual = sp.cancel(shifted_coefficient - epsilon * c0)
    if residual != 0:
        raise ShiftedPentagonNLOError("BDK coefficient does not regenerate as epsilon*c0")
    numerator, denominator = sp.fraction(sp.cancel(c0))
    determinant_text = bdk_payload.get("kinematic_matrix", {}).get("determinant")
    _, determinant, _ = _parse_rational_expression(
        determinant_text, where="BDK kinematic determinant"
    )
    s12, s23, s34, s45, s51 = (symbols[name] for name in _INVARIANT_NAMES)
    s13 = s45 - s12 - s23
    s24 = s51 - s23 - s34
    s14 = s23 - s45 - s51
    external_gram = sp.Matrix(
        (
            (0, s12, s13, s14),
            (s12, 0, s23, s24),
            (s13, s23, 0, s34),
            (s14, s24, s34, 0),
        )
    )
    external_gram_determinant = sp.factor(external_gram.det())
    gram_c0_residual = sp.cancel(external_gram_determinant + numerator)
    if gram_c0_residual != 0:
        raise ShiftedPentagonNLOError(
            "external Gram determinant is not the negative c0 numerator"
        )
    return {
        "D_loop_substitution": "4-2*epsilon",
        "factor_arithmetic": "(4-(4-2*epsilon))/2=epsilon",
        "c0": sp.sstr(sp.factor(c0), order="lex"),
        "c0_numerator": sp.sstr(sp.factor(numerator), order="lex"),
        "c0_denominator": sp.sstr(sp.factor(denominator), order="lex"),
        "kinematic_matrix_determinant": sp.sstr(sp.factor(determinant), order="lex"),
        "external_four_momentum_gram_determinant": sp.sstr(
            external_gram_determinant, order="lex"
        ),
        "external_gram_plus_c0_numerator_residual": "0",
        "shifted_coefficient": sp.sstr(sp.factor(shifted_coefficient), order="lex"),
        "epsilon_times_c0_residual": "0",
        "verified": True,
    }


def _fraction(value: Any, where: str) -> Fraction:
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise ShiftedPentagonNLOError(f"{where} must be an exact integer or fraction string")
    try:
        result = Fraction(value)
    except (ValueError, ZeroDivisionError) as exc:
        raise ShiftedPentagonNLOError(f"{where} is not an exact rational number") from exc
    return result


def _domain_assessment(
    kinematics: Any,
    *,
    recurrence_audit: Mapping[str, Any],
    expressions: Sequence[Any],
    sp: Any,
    symbols: Mapping[str, Any],
) -> tuple[dict[str, Any], dict[Any, Any] | None]:
    if not isinstance(kinematics, Mapping) or set(kinematics) not in (
        {"mode"},
        {"mode", "invariants"},
    ):
        raise ShiftedPentagonNLOError("kinematics must select generic_euclidean or exact_euclidean_point")
    mode = kinematics.get("mode")
    determinant = sp.sympify(
        recurrence_audit["kinematic_matrix_determinant"], locals=dict(symbols)
    )
    external_gram = sp.sympify(
        recurrence_audit["external_four_momentum_gram_determinant"],
        locals=dict(symbols),
    )
    c0 = sp.sympify(recurrence_audit["c0"], locals=dict(symbols))
    if mode == "generic_euclidean":
        if set(kinematics) != {"mode"}:
            raise ShiftedPentagonNLOError("generic_euclidean kinematics cannot carry point values")
        denominator_factors: list[str] = []
        for expression in expressions:
            denominator = sp.factor(sp.fraction(sp.cancel(expression))[1])
            if denominator != 1:
                denominator_factors.append(sp.sstr(denominator, order="lex"))
        return (
            {
                "mode": mode,
                "euclidean_open_region": [f"{name}<0" for name in _INVARIANT_NAMES],
                "required_nonzero_polynomials": sorted(
                    {
                        recurrence_audit["c0_numerator"],
                        recurrence_audit["c0_denominator"],
                        recurrence_audit["kinematic_matrix_determinant"],
                        recurrence_audit[
                            "external_four_momentum_gram_determinant"
                        ],
                        *denominator_factors,
                    }
                ),
                "detS_finite_nonzero_on_declared_open_domain": True,
                "external_gram_finite_nonzero_on_declared_open_domain": True,
                "c0_finite_nonzero_on_declared_open_domain": True,
            },
            None,
        )
    if mode != "exact_euclidean_point" or set(kinematics) != {"mode", "invariants"}:
        raise ShiftedPentagonNLOError("unsupported kinematics mode")
    raw_invariants = kinematics["invariants"]
    if not isinstance(raw_invariants, Mapping) or set(raw_invariants) != set(_INVARIANT_NAMES):
        raise ShiftedPentagonNLOError("exact point must provide all five adjacent invariants")
    substitutions = {
        symbols[name]: sp.Rational(
            _fraction(raw_invariants[name], f"kinematics.invariants.{name}").numerator,
            _fraction(raw_invariants[name], f"kinematics.invariants.{name}").denominator,
        )
        for name in _INVARIANT_NAMES
    }
    if any(value >= 0 for value in substitutions.values()):
        return (
            {
                "mode": mode,
                "passed": False,
                "first_domain_witness": "EXACT_POINT_NOT_STRICTLY_EUCLIDEAN",
            },
            substitutions,
        )
    det_value = sp.cancel(determinant.subs(substitutions))
    gram_value = sp.cancel(external_gram.subs(substitutions))
    c0_value = sp.cancel(c0.subs(substitutions))
    if det_value == 0 or not det_value.is_finite:
        return (
            {
                "mode": mode,
                "passed": False,
                "first_domain_witness": "KINEMATIC_MATRIX_DETERMINANT_SINGULAR",
                "detS": sp.sstr(det_value),
            },
            substitutions,
        )
    if gram_value == 0 or not gram_value.is_finite:
        return (
            {
                "mode": mode,
                "passed": False,
                "first_domain_witness": "EXTERNAL_FOUR_MOMENTUM_GRAM_SINGULAR",
                "external_gram": sp.sstr(gram_value),
            },
            substitutions,
        )
    if c0_value == 0 or not c0_value.is_finite:
        return (
            {
                "mode": mode,
                "passed": False,
                "first_domain_witness": "C0_SINGULAR_OR_ZERO",
                "c0": sp.sstr(c0_value),
            },
            substitutions,
        )
    for index, expression in enumerate(expressions):
        substituted = sp.cancel(expression.subs(substitutions))
        if substituted.has(sp.nan, sp.zoo, sp.oo, -sp.oo):
            return (
                {
                    "mode": mode,
                    "passed": False,
                    "first_domain_witness": "COEFFICIENT_DENOMINATOR_ZERO_AT_EXACT_POINT",
                    "expression_index": index,
                },
                substitutions,
            )
    return (
        {
            "mode": mode,
            "passed": True,
            "invariants": {name: str(raw_invariants[name]) for name in _INVARIANT_NAMES},
            "detS": sp.sstr(det_value),
            "external_gram": sp.sstr(gram_value),
            "c0": sp.sstr(c0_value),
        },
        substitutions,
    )


def _failure(
    code: str,
    *,
    checks: list[dict[str, Any]],
    witness: Mapping[str, Any],
) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "status": CONDITIONAL_STATUS,
        "omission_authorized": False,
        "first_pole_or_domain_witness": {"code": code, **_plain(witness)},
        "checks": checks,
        "gate1_complete": False,
        "p1_complete": False,
    }


def assess_nlo_omission(
    coefficient_inventory: Mapping[str, Any] | None,
    *,
    bdk_payload: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Check whether a complete actual shifted coefficient is O(epsilon).

    The returned authorization is scoped to the supplied inventory and its
    content hash.  It never mutates the exact 11-master basis and by itself does
    not complete Gate1/P1.
    """

    if bdk_payload is None:
        bdk_artifact = read_artifact(DEFAULT_ARTIFACT_ROOT / SHIFT_CERTIFICATE_PATH)
        bdk_payload = bdk_artifact["payload"]
    recurrence = _dimension_recurrence_audit(bdk_payload)
    checks: list[dict[str, Any]] = [
        {
            "check": "BDK_SHIFTED_FACTOR_EQUALS_EPSILON_TIMES_C0",
            "passed": True,
            "residual": "0",
        }
    ]
    if coefficient_inventory is None:
        return _failure(
            DEFAULT_BLOCKER,
            checks=checks,
            witness={"detail": "no actual P5 coefficient inventory was supplied"},
        )
    required = {
        "schema_version",
        "coefficient_source_hash",
        "coefficient_source_kind",
        "p5_same_D_coefficient",
        "direct_P5_Dplus2_coefficients",
        "external_mixing_factors",
        "inventory_complete",
        "mixing_inventory_complete",
        "kinematics",
    }
    if set(coefficient_inventory) != required or coefficient_inventory.get("schema_version") != 1:
        raise ShiftedPentagonNLOError("coefficient inventory has missing, unknown, or versioned fields")
    source_hash = _require_hash(
        coefficient_inventory.get("coefficient_source_hash"), "coefficient_source_hash"
    )
    if coefficient_inventory.get("coefficient_source_kind") != ADMISSIBLE_SOURCE_KIND:
        return _failure(
            "INADMISSIBLE_COEFFICIENT_SOURCE_KIND",
            checks=checks,
            witness={
                "required": ADMISSIBLE_SOURCE_KIND,
                "observed": coefficient_inventory.get("coefficient_source_kind"),
                "rejected_examples": [
                    "fixed finite-field sample",
                    "D_loop=6-only target",
                    "unreduced five-index target vector",
                ],
            },
        )
    direct_raw = coefficient_inventory.get("direct_P5_Dplus2_coefficients")
    mixing_raw = coefficient_inventory.get("external_mixing_factors")
    if not isinstance(direct_raw, list) or not isinstance(mixing_raw, list):
        raise ShiftedPentagonNLOError("direct coefficients and mixing factors must be arrays")

    sp, p5_coefficient, symbols = _parse_rational_expression(
        coefficient_inventory.get("p5_same_D_coefficient"),
        where="p5_same_D_coefficient",
    )
    epsilon = symbols["epsilon"]
    p5_valuation = _epsilon_valuation(sp, p5_coefficient, epsilon)
    regular = p5_valuation["valuation"] == "infinity" or p5_valuation["valuation"] >= 0
    checks.append(
        {
            "check": "ACTUAL_P5_SAMED_COEFFICIENT_REGULAR_AT_D4",
            "passed": regular,
            **p5_valuation,
        }
    )
    if not regular:
        return _failure(
            "P5_SAMED_COEFFICIENT_HAS_EPSILON_POLE",
            checks=checks,
            witness={"valuation": p5_valuation["valuation"], "leading": p5_valuation["leading_coefficient"]},
        )

    direct: list[Any] = []
    for index, raw in enumerate(direct_raw):
        _, expression, _ = _parse_rational_expression(
            raw, where=f"direct_P5_Dplus2_coefficients[{index}]"
        )
        direct.append(expression)
    mixing: list[Any] = []
    for index, raw in enumerate(mixing_raw):
        _, expression, _ = _parse_rational_expression(raw, where=f"external_mixing_factors[{index}]")
        mixing.append(expression)
    c0 = sp.sympify(recurrence["c0"], locals=symbols)
    expressions = [p5_coefficient, c0, *direct, *mixing]
    domain, substitutions = _domain_assessment(
        coefficient_inventory.get("kinematics"),
        recurrence_audit=recurrence,
        expressions=expressions,
        sp=sp,
        symbols=symbols,
    )
    domain_passed = domain.get("passed", True)
    checks.append({"check": "GRAM_AND_C0_DOMAIN_NONSINGULAR", "passed": domain_passed, **domain})
    if not domain_passed:
        return _failure(
            str(domain["first_domain_witness"]), checks=checks, witness=domain
        )

    if coefficient_inventory.get("inventory_complete") is not True:
        checks.append({"check": "DIRECT_SHIFTED_INVENTORY_COMPLETE", "passed": False})
        return _failure(
            "DIRECT_SHIFTED_COEFFICIENT_INVENTORY_INCOMPLETE",
            checks=checks,
            witness={"detail": "all direct P5_Dplus2 sources must be enumerated"},
        )
    checks.append({"check": "DIRECT_SHIFTED_INVENTORY_COMPLETE", "passed": True})
    if coefficient_inventory.get("mixing_inventory_complete") is not True:
        checks.append({"check": "EXTERNAL_MIXING_INVENTORY_COMPLETE", "passed": False})
        return _failure(
            "EXTERNAL_POLE_MIXING_INVENTORY_INCOMPLETE",
            checks=checks,
            witness={"detail": "all post-reduction multipliers must be enumerated"},
        )
    checks.append({"check": "EXTERNAL_MIXING_INVENTORY_COMPLETE", "passed": True})

    def at_domain(expression: Any) -> Any:
        return sp.cancel(expression.subs(substitutions)) if substitutions else sp.cancel(expression)

    direct_audits: list[dict[str, Any]] = []
    for index, expression in enumerate(direct):
        audit = _epsilon_valuation(sp, at_domain(expression), epsilon)
        direct_audits.append({"index": index, **audit})
        if audit["valuation"] != "infinity" and audit["valuation"] < 1:
            checks.append(
                {
                    "check": "DIRECT_SHIFTED_TERMS_ARE_EPSILON_SUPPRESSED",
                    "passed": False,
                    "terms": direct_audits,
                }
            )
            return _failure(
                "DIRECT_SHIFTED_TERM_NOT_EPSILON_SUPPRESSED",
                checks=checks,
                witness={"term_index": index, **audit},
            )
    checks.append(
        {
            "check": "DIRECT_SHIFTED_TERMS_ARE_EPSILON_SUPPRESSED",
            "passed": True,
            "terms": direct_audits,
        }
    )

    mixing_audits: list[dict[str, Any]] = []
    for index, expression in enumerate(mixing):
        audit = _epsilon_valuation(sp, at_domain(expression), epsilon)
        mixing_audits.append({"index": index, **audit})
        if audit["valuation"] != "infinity" and audit["valuation"] < 0:
            checks.append(
                {
                    "check": "NO_EXTERNAL_INVERSE_EPSILON_MIXING",
                    "passed": False,
                    "factors": mixing_audits,
                }
            )
            return _failure(
                "EXTERNAL_MIXING_FACTOR_HAS_EPSILON_POLE",
                checks=checks,
                witness={"factor_index": index, **audit},
            )
    checks.append(
        {
            "check": "NO_EXTERNAL_INVERSE_EPSILON_MIXING",
            "passed": True,
            "factors": mixing_audits,
        }
    )

    shifted_total = at_domain(epsilon * c0 * p5_coefficient + sum(direct, sp.Integer(0)))
    total_audit = _epsilon_valuation(sp, shifted_total, epsilon)
    mixing_product = sp.prod(mixing) if mixing else sp.Integer(1)
    effective_total = at_domain(shifted_total * mixing_product)
    effective_audit = _epsilon_valuation(sp, effective_total, epsilon)
    total_suppressed = (
        effective_audit["valuation"] == "infinity" or effective_audit["valuation"] >= 1
    )
    checks.append(
        {
            "check": "TOTAL_EFFECTIVE_SHIFTED_COEFFICIENT_HAS_VALUATION_AT_LEAST_ONE",
            "passed": total_suppressed,
            "before_external_mixing": total_audit,
            "after_external_mixing": effective_audit,
        }
    )
    if not total_suppressed:
        return _failure(
            "TOTAL_SHIFTED_COEFFICIENT_NOT_EPSILON_SUPPRESSED",
            checks=checks,
            witness=effective_audit,
        )
    return {
        "schema_version": 1,
        "status": AUTHORIZED_STATUS,
        "omission_authorized": True,
        "authorization_scope": {
            "coefficient_source_hash": source_hash,
            "kinematics": domain,
            "precision": "THROUGH_EPSILON0_ONLY",
            "exact_basis_mutated": False,
        },
        "checks": checks,
        "effective_shifted_coefficient": effective_audit,
        "first_pole_or_domain_witness": None,
        "gate1_complete": False,
        "p1_complete": False,
    }


def _audit_live_upstreams(
    spec: Mapping[str, Any], *, check_runtime: bool
) -> dict[str, Any]:
    canonical_record = spec["upstream"]["canonical_basis_v2"]
    canonical_spec = load_canonical_integral_basis_v2_spec(DEFAULT_V2_SPEC_PATH)
    if canonical_spec.stable_hash != canonical_record["spec_sha256"]:
        raise ShiftedPentagonNLOError("live canonical v2 spec hash differs from StageSpec")
    canonical_result = verify_canonical_integral_basis_v2_bundle(
        DEFAULT_ARTIFACT_ROOT / CANONICAL_MANIFEST_NAME,
        source_artifact_root=DEFAULT_ARTIFACT_ROOT,
        check_runtime=check_runtime,
    )
    if canonical_result["manifest_hash"] != canonical_record["manifest_sha256"]:
        raise ShiftedPentagonNLOError("live canonical v2 manifest hash differs from StageSpec")
    if canonical_result["certificate_hash"] != canonical_record["certificate_sha256"]:
        raise ShiftedPentagonNLOError("live canonical v2 certificate hash differs from StageSpec")
    if canonical_result["shifted_pentagon_omission_authorized"] is not False:
        raise ShiftedPentagonNLOError("canonical upstream unexpectedly omitted P5_Dplus2")

    bdk_record = spec["upstream"]["bdk_dimension_recurrence"]
    bdk_artifact = read_artifact(DEFAULT_ARTIFACT_ROOT / SHIFT_CERTIFICATE_PATH)
    if bdk_artifact["content_hash"] != bdk_record["certificate_sha256"]:
        raise ShiftedPentagonNLOError("live BDK recurrence certificate hash differs from StageSpec")
    regenerated_bdk = derive_dimension_shift_certificate(
        load_integral_basis_spec(ROOT / "specs" / "integral_basis_5pt.yaml")
    )
    _assert_equal("BDK dimension recurrence payload", bdk_artifact["payload"], regenerated_bdk)
    recurrence = _dimension_recurrence_audit(regenerated_bdk)
    return {
        "canonical_result": canonical_result,
        "canonical_spec": canonical_spec.to_dict(),
        "bdk_artifact": bdk_artifact,
        "bdk_payload": regenerated_bdk,
        "recurrence_audit": recurrence,
    }


def _build_expected_artifacts(
    spec: Mapping[str, Any], live: Mapping[str, Any]
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    spec_hash = stage_spec_hash(spec)
    stage = make_artifact(
        artifact_type="ShiftedPentagonNLOStageSpec",
        spec_hash=spec_hash,
        payload={"stage_spec": _plain(spec)},
    )
    canonical_result = live["canonical_result"]
    canonical_evidence = make_artifact(
        artifact_type="CanonicalIntegralBasisV2EvidenceSnapshot",
        spec_hash=spec_hash,
        payload={
            "verified_manifest_hash": canonical_result["manifest_hash"],
            "verified_certificate_hash": canonical_result["certificate_hash"],
            "verified_spec_hash": canonical_result["spec_hash"],
            "status": canonical_result["status"],
            "canonical_master_count": canonical_result["canonical_master_count"],
            "shifted_pentagon_retained_exact": canonical_result[
                "shifted_pentagon_retained_exact"
            ],
            "shifted_pentagon_omission_authorized": canonical_result[
                "shifted_pentagon_omission_authorized"
            ],
        },
        upstream_hashes=[stage["content_hash"]],
    )
    bdk_artifact = live["bdk_artifact"]
    bdk_evidence = make_artifact(
        artifact_type="BDKDimensionRecurrenceEvidenceSnapshot",
        spec_hash=spec_hash,
        payload={
            "source_certificate_content_hash": bdk_artifact["content_hash"],
            "source_certificate_spec_hash": bdk_artifact["spec_hash"],
            "source_status": bdk_artifact["payload"]["status"],
            "source": _plain(bdk_artifact["payload"]["source"]),
            "recurrence_audit": _plain(live["recurrence_audit"]),
        },
        upstream_hashes=[stage["content_hash"]],
    )
    finiteness = make_artifact(
        artifact_type="ShiftedPentagonSixDimensionalFinitenessCertificate",
        spec_hash=spec_hash,
        payload=derive_finiteness_certificate_payload(spec),
        upstream_hashes=[stage["content_hash"]],
    )
    default_assessment = assess_nlo_omission(None, bdk_payload=live["bdk_payload"])
    theorem = make_artifact(
        artifact_type="ShiftedPentagonNLOOmissionConditionalTheoremCertificate",
        spec_hash=spec_hash,
        payload={
            "schema_version": 1,
            "certificate_id": "ShiftedPentagonNLOOmissionConditionalTheoremCertificate-v1",
            "status": CONDITIONAL_STATUS,
            "theorem": {
                "shifted_integral_holomorphic_at_epsilon_zero": True,
                "bdk_shifted_coefficient": "epsilon*c0",
                "conditional_conclusion": (
                    "if the complete actual P5 coefficient is regular at D_loop=4, "
                    "the declared Gram/c0 domain is nonsingular, all direct shifted terms "
                    "are O(epsilon), and no external inverse-epsilon factor mixes in, then "
                    "the P5_Dplus2 contribution is O(epsilon) and may be omitted only through epsilon^0"
                ),
            },
            "recurrence_audit": _plain(live["recurrence_audit"]),
            "default_actual_coefficient_assessment": default_assessment,
            "exact_basis_boundary": {
                "canonical_master_count": 11,
                "P5_Dplus2_retained_exact": True,
                "unconditional_omission_claimed": False,
            },
            "promotion_boundary": {
                "actual_integrand_coefficient_consumed": False,
                "required_actual_source_kind": ADMISSIBLE_SOURCE_KIND,
                "fixed_GF_Dloop6_unreduced_target_accepted": False,
                "blocker": DEFAULT_BLOCKER,
                "gate1_complete": False,
                "p1_complete": False,
            },
        },
        upstream_hashes=[
            canonical_evidence["content_hash"],
            bdk_evidence["content_hash"],
            finiteness["content_hash"],
        ],
    )
    artifacts = {
        STAGE_PATH: stage,
        CANONICAL_EVIDENCE_PATH: canonical_evidence,
        BDK_EVIDENCE_PATH: bdk_evidence,
        FINITENESS_CERTIFICATE_PATH: finiteness,
        THEOREM_CERTIFICATE_PATH: theorem,
    }
    manifest = make_bundle_manifest(
        artifacts,
        spec_hash=spec_hash,
        root_hashes=[theorem["content_hash"]],
        metadata={"runner": "autobcj_minireplay.shifted_pentagon_nlo"},
    )
    return artifacts, manifest


def build_shifted_pentagon_nlo_bundle(
    *,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    check_runtime: bool = True,
) -> dict[str, Any]:
    root = Path(artifact_root).resolve()
    spec = load_stage_spec(spec_path)
    live = _audit_live_upstreams(spec, check_runtime=check_runtime)
    artifacts, manifest = _build_expected_artifacts(spec, live)
    for relative, artifact in artifacts.items():
        write_artifact(root / relative, artifact)
    manifest_path = write_artifact(root / MANIFEST_NAME, manifest)
    result = verify_shifted_pentagon_nlo_bundle(
        manifest_path, check_runtime=check_runtime
    )
    return {"manifest_path": str(manifest_path), **result}


def verify_shifted_pentagon_nlo_bundle(
    manifest_path: str | Path = DEFAULT_MANIFEST_PATH,
    *,
    check_runtime: bool = True,
    check_live_spec: bool = True,
) -> dict[str, Any]:
    manifest_path = Path(manifest_path).resolve()
    root = manifest_path.parent
    graph = verify_bundle_manifest(manifest_path, bundle_root=root)
    paths = (
        STAGE_PATH,
        CANONICAL_EVIDENCE_PATH,
        BDK_EVIDENCE_PATH,
        FINITENESS_CERTIFICATE_PATH,
        THEOREM_CERTIFICATE_PATH,
    )
    actual = {relative: read_artifact(root / relative) for relative in paths}
    expected_types = {
        STAGE_PATH: "ShiftedPentagonNLOStageSpec",
        CANONICAL_EVIDENCE_PATH: "CanonicalIntegralBasisV2EvidenceSnapshot",
        BDK_EVIDENCE_PATH: "BDKDimensionRecurrenceEvidenceSnapshot",
        FINITENESS_CERTIFICATE_PATH: "ShiftedPentagonSixDimensionalFinitenessCertificate",
        THEOREM_CERTIFICATE_PATH: "ShiftedPentagonNLOOmissionConditionalTheoremCertificate",
    }
    for relative, artifact_type in expected_types.items():
        if actual[relative]["artifact_type"] != artifact_type:
            raise ShiftedPentagonNLOError(f"{relative} has the wrong artifact type")
    embedded = actual[STAGE_PATH]["payload"]
    if not isinstance(embedded, Mapping) or set(embedded) != {"stage_spec"}:
        raise ShiftedPentagonNLOError("embedded StageSpec artifact has an invalid shape")
    spec = _plain(embedded["stage_spec"])
    validate_stage_spec(spec)
    if check_live_spec and spec != load_stage_spec(DEFAULT_SPEC_PATH):
        raise ShiftedPentagonNLOError("embedded StageSpec differs from live source")
    spec_hash = stage_spec_hash(spec)
    if any(artifact["spec_hash"] != spec_hash for artifact in actual.values()):
        raise ShiftedPentagonNLOError("shifted-pentagon artifacts disagree on StageSpec hash")
    live = _audit_live_upstreams(spec, check_runtime=check_runtime)
    expected, expected_manifest = _build_expected_artifacts(spec, live)
    for relative in paths:
        _assert_equal(relative, actual[relative], expected[relative])
    _assert_equal("shifted-pentagon bundle manifest", read_artifact(manifest_path), expected_manifest)
    theorem = actual[THEOREM_CERTIFICATE_PATH]
    if theorem["payload"]["status"] != CONDITIONAL_STATUS:
        raise ShiftedPentagonNLOError("persistent theorem emitted an unauthorized status")
    if theorem["payload"]["exact_basis_boundary"]["P5_Dplus2_retained_exact"] is not True:
        raise ShiftedPentagonNLOError("persistent theorem mutated the exact basis")
    return {
        "status": CONDITIONAL_STATUS,
        "blocker": DEFAULT_BLOCKER,
        "manifest_hash": graph.manifest_hash,
        "certificate_hash": theorem["content_hash"],
        "finiteness_certificate_hash": actual[FINITENESS_CERTIFICATE_PATH]["content_hash"],
        "spec_hash": spec_hash,
        "artifact_count": graph.artifact_count,
        "convergence_strip": "-2<Re(epsilon)<1",
        "shifted_pentagon_retained_exact": True,
        "gate1_complete": False,
        "p1_complete": False,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    build_parser = subparsers.add_parser("build", help="build the conditional theorem bundle")
    build_parser.add_argument("--artifact-root", type=Path, default=DEFAULT_ARTIFACT_ROOT)
    build_parser.add_argument("--no-runtime-check", action="store_true")
    verify_parser = subparsers.add_parser("verify", help="strictly regenerate the theorem bundle")
    verify_parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST_PATH)
    verify_parser.add_argument("--no-runtime-check", action="store_true")
    check_parser = subparsers.add_parser("check", help="assess one actual coefficient inventory")
    check_parser.add_argument("inventory", type=Path)
    args = parser.parse_args(argv)
    if args.command == "build":
        result = build_shifted_pentagon_nlo_bundle(
            artifact_root=args.artifact_root,
            check_runtime=not args.no_runtime_check,
        )
    elif args.command == "verify":
        result = verify_shifted_pentagon_nlo_bundle(
            args.manifest, check_runtime=not args.no_runtime_check
        )
    else:
        try:
            inventory = json.loads(args.inventory.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise ShiftedPentagonNLOError(f"cannot load coefficient inventory: {exc}") from exc
        if not isinstance(inventory, Mapping):
            raise ShiftedPentagonNLOError("coefficient inventory JSON must be an object")
        result = assess_nlo_omission(inventory)
    print(json.dumps(result, sort_keys=True))
    return 0


strict_verify_shifted_pentagon_nlo_bundle = verify_shifted_pentagon_nlo_bundle


__all__ = [
    "ADMISSIBLE_SOURCE_KIND",
    "AUTHORIZED_STATUS",
    "CONDITIONAL_STATUS",
    "ShiftedPentagonNLOError",
    "assess_nlo_omission",
    "build_shifted_pentagon_nlo_bundle",
    "derive_finiteness_certificate_payload",
    "derive_primary_chart_enumeration",
    "load_stage_spec",
    "strict_verify_shifted_pentagon_nlo_bundle",
    "verify_shifted_pentagon_nlo_bundle",
]


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
