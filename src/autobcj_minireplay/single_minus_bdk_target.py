"""Isolated exact BDK single-minus five-gluon target.

The sole target is the rational one-loop amplitude in eq. (4) of
hep-ph/9302280v1.  This module has no graph, numerator, IBP, or scalar-integral
dependency and is imported only after all ten current-formula predictions have
been content-addressed.
"""
from __future__ import annotations

from typing import Any, Mapping, Sequence

from .artifact_dag import canonical_json_hash
from .helicity_kinematics import (
    SpinorPoint,
    angle_bracket,
    little_group_rescale,
    mandelstam,
    square_bracket,
)


SOURCE = {
    "authors": "Z. Bern, L. Dixon, D. A. Kosower",
    "identifier": "hep-ph/9302280v1",
    "url": "https://arxiv.org/pdf/hep-ph/9302280v1",
    "pdf_sha256": "476f1e2fc9e27053b8753279e689618daf57d85f95a033ea9d169b228ccfe182",
    "equation": 4,
    "source_prefactor": "i/(48*pi^2)",
}


class SingleMinusBDKTargetError(ValueError):
    """Raised when the point or an exact Eq. (4) audit is invalid."""


def _point(payload: Mapping[str, Any]) -> SpinorPoint:
    if not isinstance(payload, Mapping):
        raise SingleMinusBDKTargetError("point payload must be a mapping")
    return SpinorPoint(
        prime=payload["prime"],
        square_root_two=payload["square_root_two"],
        imaginary_unit=payload["imaginary_unit"],
        seed=payload["seed"],
        attempt=payload["attempt"],
        parity_sheet=payload["parity_sheet"],
        lambdas=tuple(tuple(row) for row in payload["lambdas"]),
        tilde_lambdas=tuple(tuple(row) for row in payload["tilde_lambdas"]),
    )


def _eq4_rational(point: SpinorPoint, ordering: Sequence[int]) -> dict[str, int]:
    """Return the displayed Eq. (4) rational function before its 1/3 bridge."""

    if tuple(sorted(ordering)) != (0, 1, 2, 3, 4) or len(ordering) != 5:
        raise SingleMinusBDKTargetError("Eq. (4) ordering must permute five legs")
    one, two, three, four, five = tuple(ordering)
    prime = point.prime

    def a(left: int, right: int) -> int:
        return angle_bracket(point, left, right)

    def b(left: int, right: int) -> int:
        return square_bracket(point, left, right)

    def s(left: int, right: int) -> int:
        return mandelstam(point, left, right)

    denominator = (
        b(one, two)
        * a(two, three)
        * a(three, four)
        * a(four, five)
        * b(five, one)
    ) % prime
    ratio_denominator = a(one, two) * a(one, five) % prime
    inner_denominators = (a(two, three), a(three, four), a(four, five))
    if denominator == 0 or ratio_denominator == 0 or any(value == 0 for value in inner_denominators):
        raise SingleMinusBDKTargetError("Eq. (4) denominator vanishes")

    first = (
        (s(two, three) + s(three, four) + s(four, five))
        * pow(b(two, five), 2, prime)
    ) % prime
    second = b(two, four) * a(four, three) * b(three, five) * b(two, five) % prime
    parenthesis = (
        pow(a(one, two), 2, prime)
        * pow(a(one, three), 2, prime)
        * b(two, three)
        * pow(a(two, three), -1, prime)
        + pow(a(one, three), 2, prime)
        * pow(a(one, four), 2, prime)
        * b(three, four)
        * pow(a(three, four), -1, prime)
        + pow(a(one, four), 2, prime)
        * pow(a(one, five), 2, prime)
        * b(four, five)
        * pow(a(four, five), -1, prime)
    ) % prime
    ratio = b(one, two) * b(one, five) % prime * pow(ratio_denominator, -1, prime) % prime
    numerator = (first - second - ratio * parenthesis) % prime
    rational = numerator * pow(denominator, -1, prime) % prime
    return {
        "first_term_mod_prime": first,
        "second_term_mod_prime": second,
        "parenthesis_mod_prime": parenthesis,
        "spinor_ratio_mod_prime": ratio,
        "numerator_mod_prime": numerator,
        "denominator_mod_prime": denominator,
        "rational_before_cGamma_bridge_mod_prime": rational,
    }


def _cyclic_point(point: SpinorPoint, shift: int) -> SpinorPoint:
    indices = tuple((index + shift) % 5 for index in range(5))
    return SpinorPoint(
        prime=point.prime,
        square_root_two=point.square_root_two,
        imaginary_unit=point.imaginary_unit,
        seed=point.seed,
        attempt=point.attempt,
        parity_sheet=point.parity_sheet,
        lambdas=tuple(point.lambdas[index] for index in indices),
        tilde_lambdas=tuple(point.tilde_lambdas[index] for index in indices),
    )


def evaluate_single_minus_bdk_target(
    point_payload: Mapping[str, Any],
    *,
    little_group_scale: int = 7,
) -> dict[str, Any]:
    """Evaluate ``A^[1]/(i*cGamma)`` with the common global ``i`` stripped."""

    point = _point(point_payload)
    prime = point.prime
    scale = little_group_scale % prime
    if scale in (0, 1) or scale * scale % prime == 1:
        raise SingleMinusBDKTargetError("little-group audit scale must be nontrivial")
    canonical = _eq4_rational(point, (0, 1, 2, 3, 4))
    # cGamma(epsilon=0)=1/(16*pi^2), while Eq. (4) has 1/(48*pi^2).
    normalized = canonical["rational_before_cGamma_bridge_mod_prime"] * pow(3, -1, prime) % prime

    cyclic_records = []
    for shift in range(5):
        ordering = tuple((index + shift) % 5 for index in range(5))
        direct = _eq4_rational(point, ordering)["rational_before_cGamma_bridge_mod_prime"]
        relabeled = _eq4_rational(_cyclic_point(point, shift), (0, 1, 2, 3, 4))[
            "rational_before_cGamma_bridge_mod_prime"
        ]
        residual = (direct - relabeled) % prime
        if residual:
            raise SingleMinusBDKTargetError("Eq. (4) cyclic relabeling audit failed")
        cyclic_records.append(
            {
                "shift": shift,
                "ordering_one_based": [index + 1 for index in ordering],
                "direct_value_mod_prime": direct,
                "cyclically_relabelled_value_mod_prime": relabeled,
                "residual_mod_prime": residual,
                "passed": True,
            }
        )

    little_group_records = []
    for leg in range(5):
        rescaled = little_group_rescale(point, leg, scale)
        actual = _eq4_rational(rescaled, (0, 1, 2, 3, 4))[
            "rational_before_cGamma_bridge_mod_prime"
        ]
        exponent = 2 if leg == 0 else -2
        expected_factor = pow(scale, exponent, prime)
        expected = canonical["rational_before_cGamma_bridge_mod_prime"] * expected_factor % prime
        residual = (actual - expected) % prime
        if residual:
            raise SingleMinusBDKTargetError("Eq. (4) little-group weight audit failed")
        little_group_records.append(
            {
                "leg": leg + 1,
                "helicity": -1 if leg == 0 else 1,
                "scale_mod_prime": scale,
                "expected_weight_exponent": exponent,
                "expected_factor_mod_prime": expected_factor,
                "actual_value_mod_prime": actual,
                "residual_mod_prime": residual,
                "passed": True,
            }
        )

    return {
        "schema_version": 1,
        "point_id": point_payload["point_id"],
        "seed": point.seed,
        "parity_sheet": point.parity_sheet,
        "prime": prime,
        "source": dict(SOURCE),
        "helicities": [-1, 1, 1, 1, 1],
        "eq4_transcription": canonical,
        "normalization_bridge": {
            "source_prefactor": "i/(48*pi^2)",
            "cGamma_at_epsilon_zero": "1/(16*pi^2)",
            "global_i": "stripped",
            "rational_prefactor": "1/3",
        },
        "normalized_target_mod_prime": normalized,
        "cyclic_audit": {
            "record_count": len(cyclic_records),
            "records": cyclic_records,
            "records_sha256": canonical_json_hash(cyclic_records),
            "passed": True,
        },
        "little_group_audit": {
            "record_count": len(little_group_records),
            "records": little_group_records,
            "records_sha256": canonical_json_hash(little_group_records),
            "passed": True,
        },
    }


__all__ = [
    "SOURCE",
    "SingleMinusBDKTargetError",
    "evaluate_single_minus_bdk_target",
]
