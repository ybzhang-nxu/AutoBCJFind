"""Exact leading tensor reduction for the five external-leg bubbles.

This stage consumes only the frozen graph-summed integrand-bridge artifact.
For an external bubble with ``p = ell + K_a`` it performs the Feynman shift
``p = -x k_a + L`` and keeps the ``q^0`` all-``k_a`` tensor component, where
``q = k_a^2``.  Gaussian metric pairs are excluded from that component by an
explicit power-counting certificate: each pair carries at least one power of
``x(1-x)q``.

All calculations use small, dependency-free polynomial arithmetic over
``GF(p)``.  The result for every leg is a reduced rational function of the
symbolic tensor dimension ``d``.  The public residue-term adapter accepts both
the current fixed-``u`` coefficient schema and a reserved affine-``u`` schema;
the committed StageSpec intentionally consumes the fixed ``u=6`` bridge only.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

try:
    import yaml
except Exception:  # pragma: no cover - PyYAML is a project dependency
    yaml = None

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


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/external_bubble_tensor_leading_5pt.yaml"
DEFAULT_BRIDGE_PATH = (
    ROOT
    / "artifacts/integrand-reduction-bridge/integrand_reduction_bridge_certificate.json"
)
DEFAULT_ARTIFACT_ROOT = ROOT / "artifacts"
DEFAULT_MANIFEST_PATH = DEFAULT_ARTIFACT_ROOT / "external_bubble_tensor_leading_bundle.json"

STAGE_PATH = "external-bubble-tensor-leading/dag/stage_spec.json"
BRIDGE_EVIDENCE_PATH = (
    "external-bubble-tensor-leading/dag/integrand_bridge_evidence_snapshot.json"
)
CERTIFICATE_PATH = (
    "external-bubble-tensor-leading/certificates/"
    "ExternalBubbleTensorLeadingCertificate.json"
)

STAGE_ARTIFACT_TYPE = "external_bubble_tensor_leading_stage_spec"
EVIDENCE_ARTIFACT_TYPE = "integrand_reduction_bridge_external_bubble_evidence"
CERTIFICATE_ARTIFACT_TYPE = "external_bubble_tensor_leading_certificate"

BLOCKED_STATUS = "INTEGRATED_LEADING_EXTERNAL_BUBBLE_PRESCRIPTION_BLOCKER"
ZERO_LEADING_STATUS = "NO_Q_MINUS_1_LEADING_SINGULARITY_CERTIFIED"

Poly = tuple[int, ...]
RationalFunction = tuple[Poly, Poly]


class ExternalBubbleTensorLeadingError(ValueError):
    """Raised for stale lineage, malformed inputs, or failed exact identities."""


@dataclass(frozen=True)
class ExternalBubbleTensorLeadingVerification:
    manifest_hash: str
    certificate_hash: str
    spec_hash: str
    bridge_hash: str
    family_count: int
    nonzero_leading_family_count: int
    status: str
    gate1_complete: bool


def _plain(value: Any) -> Any:
    return json.loads(canonical_json_bytes(value).decode("utf-8"))


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise ExternalBubbleTensorLeadingError(
            f"{label} schema mismatch: missing={missing}, extra={extra}"
        )


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    _exact_keys(
        spec,
        {
            "schema_version",
            "stage_id",
            "upstream",
            "scope",
            "leading_reduction",
            "exact_audit",
            "artifact_chain",
            "claim_boundary",
        },
        "ExternalBubbleTensorLeadingStageSpec",
    )
    if spec["schema_version"] != 1 or spec["stage_id"] != (
        "5pt-external-bubble-tensor-leading-v1"
    ):
        raise ExternalBubbleTensorLeadingError("unexpected tensor-leading StageSpec version")

    upstream = spec["upstream"]
    if not isinstance(upstream, Mapping):
        raise ExternalBubbleTensorLeadingError("upstream must be a mapping")
    _exact_keys(
        upstream,
        {
            "bridge_path",
            "bridge_artifact_type",
            "bridge_spec_sha256",
            "bridge_content_sha256",
        },
        "upstream",
    )
    if upstream["bridge_artifact_type"] != (
        "five_point_graph_summed_unreduced_integral_target"
    ):
        raise ExternalBubbleTensorLeadingError("unexpected bridge artifact type")
    for key in ("bridge_spec_sha256", "bridge_content_sha256"):
        value = upstream[key]
        if not isinstance(value, str) or len(value) != 64:
            raise ExternalBubbleTensorLeadingError(f"upstream.{key} must be a SHA-256 hash")

    scope = spec["scope"]
    if not isinstance(scope, Mapping):
        raise ExternalBubbleTensorLeadingError("scope must be a mapping")
    _exact_keys(
        scope,
        {
            "ring_id",
            "point_id",
            "field_prime",
            "canonical_denominators",
            "residue_coefficient_parameter",
            "tensor_dimension",
        },
        "scope",
    )
    if scope["ring_id"] != "R_12345" or scope["field_prime"] != 1000033:
        raise ExternalBubbleTensorLeadingError("scope must remain the frozen R_12345 point")
    coefficient = scope["residue_coefficient_parameter"]
    if not isinstance(coefficient, Mapping) or dict(coefficient) != {
        "symbol": "u",
        "input_mode": "fixed_integer",
        "fixed_value": 6,
        "future_api_mode": "affine_u_coefficients_supported",
    }:
        raise ExternalBubbleTensorLeadingError("the persistent input must remain fixed u=6")
    dimension = scope["tensor_dimension"]
    if not isinstance(dimension, Mapping) or dimension.get("symbol") != "d":
        raise ExternalBubbleTensorLeadingError("the tensor dimension symbol must be d")

    reduction = spec["leading_reduction"]
    if not isinstance(reduction, Mapping):
        raise ExternalBubbleTensorLeadingError("leading_reduction must be a mapping")
    _exact_keys(
        reduction,
        {
            "bubble_route",
            "feynman_shift",
            "q_definition",
            "q0_denominator_coordinate_substitution",
            "beta_parameter",
            "normalized_moment",
            "gaussian_pair_power_counting",
            "logical_scope",
        },
        "leading_reduction",
    )
    if reduction["feynman_shift"] != "p=-x*k_a+Gaussian":
        raise ExternalBubbleTensorLeadingError("Feynman shift convention changed")
    if reduction["normalized_moment"] != "L[x^n]=(A)_n/(2*A)_n":
        raise ExternalBubbleTensorLeadingError("normalized beta moment changed")

    audit = spec["exact_audit"]
    if not isinstance(audit, Mapping):
        raise ExternalBubbleTensorLeadingError("exact_audit must be a mapping")
    _exact_keys(
        audit,
        {
            "external_legs",
            "nonzero_witness_dimensions",
            "require_rank_0_1_2_tensor_identities",
            "require_propagator_exchange_invariance",
            "require_loop_orientation_invariance",
            "require_reduced_GFp_d_fractions",
        },
        "exact_audit",
    )
    if audit["external_legs"] != [1, 2, 3, 4, 5]:
        raise ExternalBubbleTensorLeadingError("all five external legs are required")
    witnesses = audit["nonzero_witness_dimensions"]
    if not isinstance(witnesses, list) or not witnesses or any(
        isinstance(value, bool) or not isinstance(value, int) for value in witnesses
    ):
        raise ExternalBubbleTensorLeadingError("witness dimensions must be integers")
    for key, value in audit.items():
        if key not in {"external_legs", "nonzero_witness_dimensions"} and value is not True:
            raise ExternalBubbleTensorLeadingError("every exact tensor audit is mandatory")

    if spec["artifact_chain"] != [
        "ExternalBubbleTensorLeadingStageSpec",
        "IntegrandReductionBridgeEvidenceSnapshot",
        "ExternalBubbleTensorLeadingCertificate",
    ]:
        raise ExternalBubbleTensorLeadingError("artifact chain changed")

    boundary = spec["claim_boundary"]
    if not isinstance(boundary, Mapping):
        raise ExternalBubbleTensorLeadingError("claim_boundary must be a mapping")
    _exact_keys(
        boundary,
        {
            "status_if_any_leading_coefficient_nonzero",
            "status_if_all_leading_coefficients_zero",
            "formula_shaped_ansatz_only",
            "external_bubble_prescription_complete",
            "full_offshell_LSZ_complete",
            "subleading_q_complete",
            "general_ansatz_complete",
            "ibp_complete",
            "integration_complete",
            "gate1_complete",
            "scheme_interpolation_complete",
        },
        "claim_boundary",
    )
    if boundary["status_if_any_leading_coefficient_nonzero"] != BLOCKED_STATUS:
        raise ExternalBubbleTensorLeadingError("nonzero-leading status changed")
    if boundary["status_if_all_leading_coefficients_zero"] != ZERO_LEADING_STATUS:
        raise ExternalBubbleTensorLeadingError("zero-leading status changed")
    if boundary["formula_shaped_ansatz_only"] is not True:
        raise ExternalBubbleTensorLeadingError("audit must remain formula-shaped only")
    boolean_claims = set(boundary) - {
        "status_if_any_leading_coefficient_nonzero",
        "status_if_all_leading_coefficients_zero",
        "formula_shaped_ansatz_only",
    }
    if any(boundary[key] is not False for key in boolean_claims):
        raise ExternalBubbleTensorLeadingError("StageSpec crossed its claim boundary")


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    if yaml is None:  # pragma: no cover
        raise ExternalBubbleTensorLeadingError("PyYAML is required")
    try:
        value = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise ExternalBubbleTensorLeadingError(f"cannot load StageSpec: {exc}") from exc
    if not isinstance(value, dict):
        raise ExternalBubbleTensorLeadingError("StageSpec must contain a mapping")
    value = _plain(value)
    validate_stage_spec(value)
    return value


def stage_spec_hash(spec: Mapping[str, Any]) -> str:
    validate_stage_spec(spec)
    return canonical_json_hash(dict(spec))


def _poly(values: Iterable[int], prime: int) -> Poly:
    result = [value % prime for value in values]
    while result and result[-1] == 0:
        result.pop()
    return tuple(result)


def _poly_add(left: Poly, right: Poly, prime: int) -> Poly:
    size = max(len(left), len(right))
    return _poly(
        (
            (left[index] if index < len(left) else 0)
            + (right[index] if index < len(right) else 0)
            for index in range(size)
        ),
        prime,
    )


def _poly_scale(value: Poly, scalar: int, prime: int) -> Poly:
    return _poly((coefficient * scalar for coefficient in value), prime)


def _poly_mul(left: Poly, right: Poly, prime: int) -> Poly:
    if not left or not right:
        return ()
    result = [0] * (len(left) + len(right) - 1)
    for left_power, left_value in enumerate(left):
        for right_power, right_value in enumerate(right):
            result[left_power + right_power] += left_value * right_value
    return _poly(result, prime)


def _poly_power(value: Poly, exponent: int, prime: int) -> Poly:
    if exponent < 0:
        raise ExternalBubbleTensorLeadingError("polynomial powers must be nonnegative")
    result: Poly = (1,)
    base = value
    power = exponent
    while power:
        if power & 1:
            result = _poly_mul(result, base, prime)
        base = _poly_mul(base, base, prime)
        power >>= 1
    return result


def _poly_divmod(numerator: Poly, denominator: Poly, prime: int) -> tuple[Poly, Poly]:
    if not denominator:
        raise ExternalBubbleTensorLeadingError("polynomial division by zero")
    remainder = list(numerator)
    quotient = [0] * max(0, len(numerator) - len(denominator) + 1)
    inverse_lead = pow(denominator[-1], -1, prime)
    while remainder and len(remainder) >= len(denominator):
        shift = len(remainder) - len(denominator)
        coefficient = remainder[-1] * inverse_lead % prime
        quotient[shift] = coefficient
        for index, value in enumerate(denominator):
            remainder[index + shift] = (
                remainder[index + shift] - coefficient * value
            ) % prime
        while remainder and remainder[-1] == 0:
            remainder.pop()
    return _poly(quotient, prime), _poly(remainder, prime)


def _poly_gcd(left: Poly, right: Poly, prime: int) -> Poly:
    while right:
        _, remainder = _poly_divmod(left, right, prime)
        left, right = right, remainder
    if not left:
        return ()
    return _poly_scale(left, pow(left[-1], -1, prime), prime)


def _rational(numerator: Poly, denominator: Poly, prime: int) -> RationalFunction:
    if not denominator:
        raise ExternalBubbleTensorLeadingError("zero rational-function denominator")
    if not numerator:
        return (), (1,)
    common = _poly_gcd(numerator, denominator, prime)
    numerator, numerator_remainder = _poly_divmod(numerator, common, prime)
    denominator, denominator_remainder = _poly_divmod(denominator, common, prime)
    if numerator_remainder or denominator_remainder:  # pragma: no cover - gcd invariant
        raise ExternalBubbleTensorLeadingError("internal rational cancellation failure")
    inverse_lead = pow(denominator[-1], -1, prime)
    return (
        _poly_scale(numerator, inverse_lead, prime),
        _poly_scale(denominator, inverse_lead, prime),
    )


def _rational_add(
    left: RationalFunction, right: RationalFunction, prime: int
) -> RationalFunction:
    numerator = _poly_add(
        _poly_mul(left[0], right[1], prime),
        _poly_mul(right[0], left[1], prime),
        prime,
    )
    return _rational(numerator, _poly_mul(left[1], right[1], prime), prime)


def _rational_scale(
    value: RationalFunction, scalar: int, prime: int
) -> RationalFunction:
    return _rational(_poly_scale(value[0], scalar, prime), value[1], prime)


def _poly_evaluate(value: Poly, argument: int, prime: int) -> int:
    result = 0
    for coefficient in reversed(value):
        result = (result * argument + coefficient) % prime
    return result


def _rational_payload(value: RationalFunction, prime: int) -> dict[str, Any]:
    numerator, denominator = value
    common = _poly_gcd(numerator, denominator, prime) if numerator else (1,)
    return {
        "domain": f"GF({prime})(d)",
        "variable": "d",
        "numerator_coefficients_low_to_high": list(numerator) if numerator else [0],
        "denominator_coefficients_low_to_high": list(denominator),
        "numerator_degree": len(numerator) - 1,
        "denominator_degree": len(denominator) - 1,
        "reduced": common == (1,),
        "denominator_monic": denominator[-1] == 1,
        "is_zero": not numerator,
    }


def _beta_moment(power: int, prime: int) -> RationalFunction:
    """Return ``(A)_power/(2A)_power`` for ``A=d/2-1``."""

    numerator: Poly = (1,)
    denominator: Poly = (1,)
    inverse_two = pow(2, -1, prime)
    for offset in range(power):
        numerator = _poly_mul(
            numerator,
            ((2 * offset - 2) * inverse_two % prime, inverse_two),
            prime,
        )
        denominator = _poly_mul(denominator, ((offset - 2) % prime, 1), prime)
    return _rational(numerator, denominator, prime)


def _leading_function(x_polynomial: Poly, prime: int) -> RationalFunction:
    result: RationalFunction = ((), (1,))
    for power, coefficient in enumerate(x_polynomial):
        result = _rational_add(
            result, _rational_scale(_beta_moment(power, prime), coefficient, prime), prime
        )
    return result


def _x_polynomial_payload(value: Poly) -> list[dict[str, int]]:
    return [
        {"x_power": power, "coefficient_mod_prime": coefficient}
        for power, coefficient in enumerate(value)
        if coefficient
    ]


def _compose_one_minus_x(value: Poly, prime: int) -> Poly:
    result: Poly = ()
    for power, coefficient in enumerate(value):
        result = _poly_add(
            result,
            _poly_scale(_poly_power((1, -1 % prime), power, prime), coefficient, prime),
            prime,
        )
    return result


def _term_coefficient(term: Mapping[str, Any], state_count_u: int, prime: int) -> int:
    """Read current fixed coefficients or reserved affine-``u`` coefficients."""

    fixed = term.get("coefficient_mod_prime")
    affine = term.get("coefficient_affine_u")
    if (fixed is None) == (affine is None):
        raise ExternalBubbleTensorLeadingError(
            "each residue term needs exactly one fixed or affine-u coefficient"
        )
    if fixed is not None:
        if isinstance(fixed, bool) or not isinstance(fixed, int):
            raise ExternalBubbleTensorLeadingError("fixed coefficient must be an integer")
        return fixed % prime
    if not isinstance(affine, Mapping) or set(affine) != {
        "constant_mod_prime",
        "linear_mod_prime",
    }:
        raise ExternalBubbleTensorLeadingError("affine-u coefficient schema is malformed")
    constant = affine["constant_mod_prime"]
    linear = affine["linear_mod_prime"]
    if any(isinstance(value, bool) or not isinstance(value, int) for value in (constant, linear)):
        raise ExternalBubbleTensorLeadingError("affine-u coefficients must be integers")
    return (constant + state_count_u * linear) % prime


def feynman_x_polynomial(
    terms: Sequence[Mapping[str, Any]],
    affine_y_forms: Sequence[tuple[int, int]],
    *,
    prime: int,
    state_count_u: int = 6,
) -> Poly:
    """Substitute five affine ``Y_j(x)`` forms into a residue polynomial.

    ``coefficient_affine_u`` is a reserved input schema with constant and
    linear residues.  It is evaluated only at the explicitly supplied ``u``;
    the committed bridge uses ordinary ``coefficient_mod_prime`` at ``u=6``.
    """

    if len(affine_y_forms) != 5:
        raise ExternalBubbleTensorLeadingError("five affine Y forms are required")
    if isinstance(state_count_u, bool) or not isinstance(state_count_u, int):
        raise ExternalBubbleTensorLeadingError("state_count_u must be an integer")
    result: Poly = ()
    for term in terms:
        powers = term.get("powers_Y1_to_Y5")
        if not isinstance(powers, list) or len(powers) != 5 or any(
            isinstance(power, bool) or not isinstance(power, int) or power < 0
            for power in powers
        ):
            raise ExternalBubbleTensorLeadingError("residue monomial powers are malformed")
        monomial: Poly = (_term_coefficient(term, state_count_u, prime),)
        for form, power in zip(affine_y_forms, powers):
            monomial = _poly_mul(monomial, _poly_power(_poly(form, prime), power, prime), prime)
        result = _poly_add(result, monomial, prime)
    return result


def _five_point_dot_matrix(
    adjacent: Mapping[str, Any], prime: int
) -> tuple[tuple[int, ...], ...]:
    required = {"s12", "s23", "s34", "s45", "s51"}
    if set(adjacent) != required or any(
        isinstance(value, bool) or not isinstance(value, int) for value in adjacent.values()
    ):
        raise ExternalBubbleTensorLeadingError("adjacent invariant payload is malformed")
    s12, s23, s34, s45, s51 = (adjacent[key] % prime for key in (
        "s12", "s23", "s34", "s45", "s51"
    ))
    invariants = {
        (0, 1): s12,
        (1, 2): s23,
        (2, 3): s34,
        (3, 4): s45,
        (0, 4): s51,
        (0, 2): (s45 - s12 - s23) % prime,
        (1, 3): (s51 - s23 - s34) % prime,
        (2, 4): (s12 - s34 - s45) % prime,
        (0, 3): (s23 - s45 - s51) % prime,
        (1, 4): (s34 - s51 - s12) % prime,
    }
    inverse_two = pow(2, -1, prime)
    matrix = [[0] * 5 for _ in range(5)]
    for (left, right), invariant in invariants.items():
        matrix[left][right] = matrix[right][left] = invariant * inverse_two % prime
    if any(sum(row) % prime for row in matrix):
        raise ExternalBubbleTensorLeadingError("five-point Gram data violate momentum conservation")
    return tuple(tuple(row) for row in matrix)


def _bilinear(left: Sequence[int], right: Sequence[int], matrix: Sequence[Sequence[int]], prime: int) -> int:
    return sum(
        left[row] * matrix[row][column] * right[column]
        for row in range(5)
        for column in range(5)
    ) % prime


def _prefix(index: int) -> tuple[int, ...]:
    return tuple(1 if label < index else 0 for label in range(5))


def _family_affine_forms(
    family: Mapping[str, Any], matrix: Sequence[Sequence[int]], prime: int
) -> tuple[tuple[tuple[int, int], ...], list[dict[str, Any]]]:
    leg = family.get("external_leg")
    if isinstance(leg, bool) or not isinstance(leg, int) or leg not in range(1, 6):
        raise ExternalBubbleTensorLeadingError("external leg must lie in 1,...,5")
    before = leg - 1
    after = leg % 5
    if family.get("common_loop_denominator_indices") != sorted((before, after)):
        raise ExternalBubbleTensorLeadingError("external-bubble denominator pair changed")
    route = family.get("common_loop_routing")
    expected_shift = list(_prefix(before))
    if not isinstance(route, Mapping) or route.get("loop_orientation") != 1 or route.get(
        "external_shift_coefficients"
    ) != expected_shift:
        raise ExternalBubbleTensorLeadingError("external-bubble common routing changed")

    k = tuple(1 if index == before else 0 for index in range(5))
    origin = _prefix(before)
    forms = []
    records = []
    for index in range(5):
        target = _prefix(index)
        r = tuple(value - base for value, base in zip(target, origin))
        r_square = _bilinear(r, r, matrix, prime)
        k_dot_r = _bilinear(k, r, matrix, prime)
        x_coefficient = (-2 * k_dot_r) % prime
        forms.append((r_square, x_coefficient))
        records.append(
            {
                "Y_index": index + 1,
                "r_coefficients_k1_to_k5": list(r),
                "r_square_mod_prime": r_square,
                "k_dot_r_mod_prime": k_dot_r,
                "affine_constant_mod_prime": r_square,
                "affine_x_coefficient_mod_prime": x_coefficient,
            }
        )
    if forms[before] != (0, 0) or forms[after] != (0, 0):
        raise ExternalBubbleTensorLeadingError("bubble denominators did not vanish at q^0")
    return tuple(forms), records


def _known_tensor_identity_audit(prime: int) -> dict[str, Any]:
    one = _leading_function((1,), prime)
    rank_one = _leading_function((0, -1 % prime), prime)
    rank_two = _leading_function((0, 0, 1), prime)
    expected_one = _rational((1,), (1,), prime)
    expected_rank_one = _rational((-pow(2, -1, prime) % prime,), (1,), prime)
    expected_rank_two = _rational((0, pow(4, -1, prime)), (-1 % prime, 1), prime)
    checks = [
        {
            "rank": 0,
            "identity": "<1>/B(q)=1",
            "observed": _rational_payload(one, prime),
            "expected": _rational_payload(expected_one, prime),
            "passed": one == expected_one,
        },
        {
            "rank": 1,
            "identity": "<p^mu>/B(q)=-k^mu/2 at leading q^0",
            "observed": _rational_payload(rank_one, prime),
            "expected": _rational_payload(expected_rank_one, prime),
            "passed": rank_one == expected_rank_one,
        },
        {
            "rank": 2,
            "identity": "<p^mu p^nu>/B(q)=d*k^mu*k^nu/[4*(d-1)]+O(q*g^munu)",
            "observed": _rational_payload(rank_two, prime),
            "expected": _rational_payload(expected_rank_two, prime),
            "passed": rank_two == expected_rank_two,
        },
    ]
    if not all(record["passed"] for record in checks):  # pragma: no cover
        raise ExternalBubbleTensorLeadingError("rank-0/1/2 tensor identity failed")
    return {
        "checks": checks,
        "all_passed": True,
        "identity_count": len(checks),
        "audit_hash": canonical_json_hash(checks),
    }


def _route_reversal_forms(
    form_records: Sequence[Mapping[str, Any]],
    *,
    external_leg: int,
    matrix: Sequence[Sequence[int]],
    prime: int,
) -> tuple[tuple[tuple[int, int], ...], tuple[tuple[int, int], ...]]:
    """Derive exchange and orientation-reversal forms from their route maps."""

    k = tuple(1 if index == external_leg - 1 else 0 for index in range(5))
    minus_k = tuple(-value for value in k)
    exchange_forms = []
    orientation_forms = []
    for record in form_records:
        r = tuple(record["r_coefficients_k1_to_k5"])
        # p_exchange=p+k and k_exchange=-k, so r_exchange=r-k.
        r_exchange = tuple(value - k_value for value, k_value in zip(r, k))
        exchange_forms.append(
            (
                _bilinear(r_exchange, r_exchange, matrix, prime),
                -2 * _bilinear(minus_k, r_exchange, matrix, prime) % prime,
            )
        )
        # p_reverse=-p-k with k unchanged, so r_reverse=k-r.
        r_reverse = tuple(k_value - value for value, k_value in zip(r, k))
        orientation_forms.append(
            (
                _bilinear(r_reverse, r_reverse, matrix, prime),
                -2 * _bilinear(k, r_reverse, matrix, prime) % prime,
            )
        )
    return tuple(exchange_forms), tuple(orientation_forms)


def _first_witness(
    value: RationalFunction, dimensions: Sequence[int], prime: int
) -> dict[str, int] | None:
    numerator, denominator = value
    if not numerator:
        return None
    for dimension in dimensions:
        numerator_value = _poly_evaluate(numerator, dimension, prime)
        denominator_value = _poly_evaluate(denominator, dimension, prime)
        if numerator_value and denominator_value:
            return {
                "dimension_d": dimension,
                "numerator_value_mod_prime": numerator_value,
                "denominator_value_mod_prime": denominator_value,
                "coefficient_value_mod_prime": numerator_value
                * pow(denominator_value, -1, prime)
                % prime,
            }
    raise ExternalBubbleTensorLeadingError("nonzero rational function lacks a configured witness")


def _bridge_evidence_payload(bridge: Mapping[str, Any]) -> dict[str, Any]:
    payload = bridge.get("payload")
    if not isinstance(payload, Mapping):
        raise ExternalBubbleTensorLeadingError("bridge payload is malformed")
    target = payload.get("target")
    residues = payload.get("external_leg_bubble_residues")
    if not isinstance(target, Mapping) or not isinstance(residues, Mapping):
        raise ExternalBubbleTensorLeadingError("bridge target or residue section is missing")
    families = residues.get("families")
    if not isinstance(families, list) or len(families) != 5:
        raise ExternalBubbleTensorLeadingError("bridge must contain five residue families")
    selected_families = []
    for family in families:
        if not isinstance(family, Mapping):
            raise ExternalBubbleTensorLeadingError("bridge residue family is malformed")
        selected = {
            key: family[key]
            for key in (
                "ring_id",
                "external_leg",
                "unresolved_factor",
                "common_loop_denominator_indices",
                "common_loop_routing",
                "weighted_numerator_polynomial",
            )
        }
        selected_families.append(_plain(selected))
    selected_target = {
        key: target[key]
        for key in (
            "ring_id",
            "point_id",
            "prime",
            "dimension_profile",
            "state_count_Dspin_minus_2",
            "kinematic_substitution",
        )
    }
    return {
        "source_artifact_type": bridge["artifact_type"],
        "source_spec_hash": bridge["spec_hash"],
        "source_content_hash": bridge["content_hash"],
        "selected_target": _plain(selected_target),
        "selected_external_bubble_families": selected_families,
        "source_external_bubble_section_hash": canonical_json_hash(residues),
        "selection_hash": canonical_json_hash(
            {"target": selected_target, "families": selected_families}
        ),
    }


def _certificate_payload(spec: Mapping[str, Any], evidence: Mapping[str, Any]) -> dict[str, Any]:
    selected = evidence["payload"]
    target = selected["selected_target"]
    prime = target["prime"]
    if prime != spec["scope"]["field_prime"]:
        raise ExternalBubbleTensorLeadingError("bridge field differs from StageSpec")
    if target["ring_id"] != spec["scope"]["ring_id"] or target["point_id"] != spec["scope"][
        "point_id"
    ]:
        raise ExternalBubbleTensorLeadingError("bridge target differs from StageSpec")
    if target["state_count_Dspin_minus_2"] != 6:
        raise ExternalBubbleTensorLeadingError("persistent bridge residue is not fixed u=6")
    adjacent = target["kinematic_substitution"]["adjacent_invariants"]
    matrix = _five_point_dot_matrix(adjacent, prime)
    witnesses = spec["exact_audit"]["nonzero_witness_dimensions"]

    family_payloads = []
    for family in selected["selected_external_bubble_families"]:
        forms, form_records = _family_affine_forms(family, matrix, prime)
        polynomial_data = family["weighted_numerator_polynomial"]
        if polynomial_data["polynomial_hash"] != canonical_json_hash(polynomial_data["terms"]):
            raise ExternalBubbleTensorLeadingError("weighted numerator polynomial hash changed")
        x_polynomial = feynman_x_polynomial(
            polynomial_data["terms"], forms, prime=prime, state_count_u=6
        )
        leading = _leading_function(x_polynomial, prime)

        expected_reversal_forms = tuple(
            ((constant + slope) % prime, -slope % prime)
            for constant, slope in forms
        )
        exchange_forms, orientation_forms = _route_reversal_forms(
            form_records,
            external_leg=family["external_leg"],
            matrix=matrix,
            prime=prime,
        )
        if exchange_forms != expected_reversal_forms:
            raise ExternalBubbleTensorLeadingError(
                "propagator exchange did not reproduce the reversed affine forms"
            )
        if orientation_forms != expected_reversal_forms:
            raise ExternalBubbleTensorLeadingError(
                "loop orientation reversal did not reproduce the reversed affine forms"
            )
        exchange_polynomial = feynman_x_polynomial(
            polynomial_data["terms"], exchange_forms, prime=prime, state_count_u=6
        )
        orientation_polynomial = feynman_x_polynomial(
            polynomial_data["terms"], orientation_forms, prime=prime, state_count_u=6
        )
        reversed_polynomial = _compose_one_minus_x(x_polynomial, prime)
        if exchange_polynomial != reversed_polynomial:
            raise ExternalBubbleTensorLeadingError("routing exchange did not induce x -> 1-x")
        exchange_leading = _leading_function(exchange_polynomial, prime)
        if exchange_leading != leading:
            raise ExternalBubbleTensorLeadingError("propagator exchange changed leading coefficient")
        orientation_leading = _leading_function(orientation_polynomial, prime)
        if orientation_leading != leading:
            raise ExternalBubbleTensorLeadingError(
                "loop orientation reversal changed leading coefficient"
            )

        witness = _first_witness(leading, witnesses, prime)
        is_zero = not leading[0]
        family_payloads.append(
            {
                "external_leg": family["external_leg"],
                "unresolved_factor": family["unresolved_factor"],
                "input_weighted_numerator_hash": polynomial_data["polynomial_hash"],
                "input_term_count": polynomial_data["term_count"],
                "input_degree": polynomial_data["degree"],
                "input_state_count_u": 6,
                "common_loop_denominator_indices": family[
                    "common_loop_denominator_indices"
                ],
                "q0_affine_Y_forms": form_records,
                "feynman_x_polynomial": _x_polynomial_payload(x_polynomial),
                "feynman_x_polynomial_hash": canonical_json_hash(
                    _x_polynomial_payload(x_polynomial)
                ),
                "leading_coefficient_GFp_d": _rational_payload(leading, prime),
                "leading_coefficient_is_identically_zero": is_zero,
                "first_nonzero_dimension_witness": witness,
                "identical_zero_certificate": (
                    {
                        "reduced_numerator_coefficients_low_to_high": [0],
                        "proof": "canonical reduced GF(p)[d] numerator is the zero polynomial",
                    }
                    if is_zero
                    else None
                ),
                "routing_invariance": {
                    "propagator_exchange": {
                        "map": "p_exchange=p+k, k_exchange=-k, r_exchange=r-k",
                        "induced_parameter_map": "x -> 1-x",
                        "transformed_x_polynomial_hash": canonical_json_hash(
                            _x_polynomial_payload(exchange_polynomial)
                        ),
                        "coefficient_unchanged": True,
                    },
                    "loop_orientation_reversal": {
                        "map": "p_reverse=-p-k, r_reverse=k-r",
                        "induced_parameter_map": "x -> 1-x",
                        "transformed_affine_forms_equal_exchange_forms": True,
                        "transformed_x_polynomial_hash": canonical_json_hash(
                            _x_polynomial_payload(orientation_polynomial)
                        ),
                        "coefficient_unchanged": True,
                    },
                    "x_reversal_polynomial_identity": exchange_polynomial
                    == reversed_polynomial,
                    "all_passed": True,
                },
            }
        )

    nonzero_count = sum(
        not family["leading_coefficient_is_identically_zero"] for family in family_payloads
    )
    status = BLOCKED_STATUS if nonzero_count else ZERO_LEADING_STATUS
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "status": status,
        "lineage": {
            "bridge_content_sha256": selected["source_content_hash"],
            "bridge_spec_sha256": selected["source_spec_hash"],
            "bridge_selection_sha256": selected["selection_hash"],
            "evidence_artifact_sha256": evidence["content_hash"],
        },
        "domain": {
            "field": f"GF({prime})",
            "tensor_dimension_function_field": f"GF({prime})(d)",
            "residue_state_count_parameter": "u",
            "residue_state_count_input": 6,
            "residue_input_mode": "fixed_integer_u6",
            "future_input_api": "fixed_or_affine_u_coefficients",
            "adjacent_invariants": adjacent,
            "five_point_dot_matrix": [list(row) for row in matrix],
        },
        "tensor_reduction_theorem": {
            "bubble_denominators": "p^2*(p+k)^2",
            "feynman_shift": "p=-x*k+L",
            "q": "k^2",
            "all_k_substitution": "Y_j=r_j^2-2*x*k.r_j at q=0",
            "normalized_beta_weight": "x^(A-1)*(1-x)^(A-1)/Beta(A,A)",
            "A": "d/2-1",
            "monomial_moment": "(A)_n/(2*A)_n",
            "gaussian_metric_pair_proof": {
                "feynman_mass": "Delta=x*(1-x)*q",
                "one_metric_pair_relative_scaling": "Delta^1=O(q)",
                "h_metric_pairs_relative_scaling": "Delta^h=O(q^h)",
                "minimum_q_power_if_any_metric_pair": 1,
                "q0_survivor": "all external k tensors only",
                "applies_by_dimensional_regularization_analytic_continuation": True,
            },
            "leading_test_is_necessary_and_sufficient_for": (
                "absence of the q^-1 times leading scalar-bubble coefficient after the "
                "unresolved external 1/q factor"
            ),
        },
        "known_tensor_identity_cross_checks": _known_tensor_identity_audit(prime),
        "families": family_payloads,
        "family_count": len(family_payloads),
        "nonzero_leading_family_count": nonzero_count,
        "all_leading_coefficients_zero": nonzero_count == 0,
        "claim_boundary": {
            "formula_shaped_ansatz_only": True,
            "external_bubble_prescription_complete": False,
            "full_offshell_LSZ_complete": False,
            "subleading_q_complete": False,
            "general_ansatz_complete": False,
            "ibp_complete": False,
            "integration_complete": False,
            "gate1_complete": False,
            "scheme_interpolation_complete": False,
            "authorized_claim": (
                "integrated-leading prescription blocker only"
                if nonzero_count
                else "no q^-1 leading singularity only"
            ),
        },
    }


def _load_bridge(spec: Mapping[str, Any], path: str | Path) -> dict[str, Any]:
    expected = spec["upstream"]["bridge_content_sha256"]
    bridge = read_artifact(path, expected_content_hash=expected)
    if bridge["artifact_type"] != spec["upstream"]["bridge_artifact_type"]:
        raise ExternalBubbleTensorLeadingError("bridge artifact type differs from StageSpec")
    if bridge["spec_hash"] != spec["upstream"]["bridge_spec_sha256"]:
        raise ExternalBubbleTensorLeadingError("bridge StageSpec hash differs from StageSpec")
    return bridge


def build_bundle_artifacts(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    bridge_path: str | Path = DEFAULT_BRIDGE_PATH,
) -> dict[str, dict[str, Any]]:
    spec = load_stage_spec(spec_path)
    spec_hash = stage_spec_hash(spec)
    bridge = _load_bridge(spec, bridge_path)
    stage = make_artifact(
        artifact_type=STAGE_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload={"stage_spec": spec, "stage_spec_hash": spec_hash},
    )
    evidence = make_artifact(
        artifact_type=EVIDENCE_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload=_bridge_evidence_payload(bridge),
        upstream_hashes=[stage["content_hash"]],
    )
    certificate = make_artifact(
        artifact_type=CERTIFICATE_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload=_certificate_payload(spec, evidence),
        upstream_hashes=[evidence["content_hash"]],
    )
    return {
        STAGE_PATH: stage,
        BRIDGE_EVIDENCE_PATH: evidence,
        CERTIFICATE_PATH: certificate,
    }


def build_bundle(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    bridge_path: str | Path = DEFAULT_BRIDGE_PATH,
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    artifacts = build_bundle_artifacts(spec_path, bridge_path)
    certificate = artifacts[CERTIFICATE_PATH]
    manifest = make_bundle_manifest(
        artifacts,
        spec_hash=certificate["spec_hash"],
        root_hashes=[certificate["content_hash"]],
        metadata={"stage_id": "5pt-external-bubble-tensor-leading-v1"},
    )
    return artifacts, manifest


def write_bundle(
    manifest_path: str | Path = DEFAULT_MANIFEST_PATH,
    *,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    bridge_path: str | Path = DEFAULT_BRIDGE_PATH,
) -> Path:
    artifacts, manifest = build_bundle(spec_path, bridge_path)
    root = Path(artifact_root)
    for logical_path, artifact in artifacts.items():
        write_artifact(root / logical_path, artifact)
    return write_artifact(manifest_path, manifest)


def verify_certificate(
    certificate: Mapping[str, Any],
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    bridge_path: str | Path = DEFAULT_BRIDGE_PATH,
) -> str:
    verify_artifact(certificate)
    if certificate["artifact_type"] != CERTIFICATE_ARTIFACT_TYPE:
        raise ExternalBubbleTensorLeadingError("wrong tensor-leading certificate type")
    expected = build_bundle_artifacts(spec_path, bridge_path)[CERTIFICATE_PATH]
    if canonical_json_bytes(dict(certificate)) != canonical_json_bytes(expected):
        raise ExternalBubbleTensorLeadingError(
            "tensor-leading certificate differs from strict live regeneration"
        )
    return certificate["content_hash"]


def verify_bundle(
    manifest_path: str | Path = DEFAULT_MANIFEST_PATH,
    *,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    bridge_path: str | Path = DEFAULT_BRIDGE_PATH,
) -> ExternalBubbleTensorLeadingVerification:
    expected_artifacts, expected_manifest = build_bundle(spec_path, bridge_path)
    manifest = read_artifact(manifest_path)
    root = Path(artifact_root)
    actual_artifacts = {
        logical_path: read_artifact(root / logical_path) for logical_path in expected_artifacts
    }
    verify_bundle_manifest(manifest, actual_artifacts)
    if canonical_json_bytes(manifest) != canonical_json_bytes(expected_manifest):
        raise ExternalBubbleTensorLeadingError(
            "tensor-leading manifest differs from strict live regeneration"
        )
    for logical_path, expected in expected_artifacts.items():
        if canonical_json_bytes(actual_artifacts[logical_path]) != canonical_json_bytes(expected):
            raise ExternalBubbleTensorLeadingError(
                f"{logical_path} differs from strict live regeneration"
            )
    certificate = actual_artifacts[CERTIFICATE_PATH]
    payload = certificate["payload"]
    return ExternalBubbleTensorLeadingVerification(
        manifest_hash=manifest["content_hash"],
        certificate_hash=certificate["content_hash"],
        spec_hash=certificate["spec_hash"],
        bridge_hash=payload["lineage"]["bridge_content_sha256"],
        family_count=payload["family_count"],
        nonzero_leading_family_count=payload["nonzero_leading_family_count"],
        status=payload["status"],
        gate1_complete=payload["claim_boundary"]["gate1_complete"],
    )


__all__ = [
    "BLOCKED_STATUS",
    "BRIDGE_EVIDENCE_PATH",
    "CERTIFICATE_ARTIFACT_TYPE",
    "CERTIFICATE_PATH",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_BRIDGE_PATH",
    "DEFAULT_MANIFEST_PATH",
    "DEFAULT_SPEC_PATH",
    "ExternalBubbleTensorLeadingError",
    "ExternalBubbleTensorLeadingVerification",
    "STAGE_PATH",
    "ZERO_LEADING_STATUS",
    "build_bundle",
    "build_bundle_artifacts",
    "feynman_x_polynomial",
    "load_stage_spec",
    "stage_spec_hash",
    "validate_stage_spec",
    "verify_bundle",
    "verify_certificate",
    "write_bundle",
]
