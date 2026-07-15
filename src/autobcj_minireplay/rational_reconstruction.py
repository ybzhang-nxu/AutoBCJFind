"""Answer-blind rational reconstruction from modular images.

The routines in this module know nothing about the five-point numerator or
its expected coefficients.  They implement the standard extended-Euclidean
reconstruction criterion

``a = residue * b (mod modulus)``, ``gcd(a, b) = 1``, ``b > 0``.

Explicit bounds make the uniqueness condition auditable.  The default
balanced bound satisfies ``2*A*B < modulus``.
"""
from __future__ import annotations

from math import gcd, isqrt
from typing import Sequence


class RationalReconstructionError(ValueError):
    """Raised when no unique bounded rational representative is certified."""


def _validate_modulus(modulus: int) -> int:
    if isinstance(modulus, bool) or not isinstance(modulus, int) or modulus <= 1:
        raise ValueError("modulus must be an integer greater than one")
    return modulus


def rational_reconstruct(
    residue: int,
    modulus: int,
    *,
    numerator_bound: int | None = None,
    denominator_bound: int | None = None,
) -> tuple[int, int]:
    """Reconstruct a unique reduced fraction from one modular residue.

    The returned pair is ``(numerator, denominator)`` with positive
    denominator.  A candidate is accepted only after its congruence, bounds,
    coprimality, and the sufficient uniqueness inequality ``2*A*B < m`` have
    all been checked.
    """

    modulus = _validate_modulus(modulus)
    residue = int(residue) % modulus
    default_bound = isqrt((modulus - 1) // 2)
    A = default_bound if numerator_bound is None else int(numerator_bound)
    B = default_bound if denominator_bound is None else int(denominator_bound)
    if A < 0 or B <= 0:
        raise ValueError("reconstruction bounds require A >= 0 and B > 0")
    if 2 * A * B >= modulus:
        raise RationalReconstructionError(
            "bounds do not certify uniqueness: require 2*A*B < modulus"
        )
    if residue == 0:
        if A < 0 or B < 1:  # pragma: no cover - guarded above
            raise RationalReconstructionError("zero is outside the requested bounds")
        return (0, 1)

    # Extended Euclid while tracking the coefficient of ``residue``.  At each
    # step r = s*modulus + t*residue, hence r == t*residue (mod modulus).
    old_r, r = modulus, residue
    old_t, t = 0, 1
    while abs(r) > A:
        if r == 0:
            break
        quotient = old_r // r
        old_r, r = r, old_r - quotient * r
        old_t, t = t, old_t - quotient * t

    numerator, denominator = r, t
    if denominator < 0:
        numerator, denominator = -numerator, -denominator
    if denominator == 0 or abs(numerator) > A or denominator > B:
        raise RationalReconstructionError(
            f"no representative within |a| <= {A}, 0 < b <= {B}"
        )
    common = gcd(abs(numerator), denominator)
    if common != 1:
        raise RationalReconstructionError("candidate fraction is not reduced")
    if (numerator - residue * denominator) % modulus:
        raise RationalReconstructionError("candidate fails the modular congruence")
    return numerator, denominator


def rational_mod(numerator: int, denominator: int, modulus: int) -> int:
    """Map an exact fraction into ``Z/modulus`` after checking invertibility."""

    modulus = _validate_modulus(modulus)
    numerator = int(numerator)
    denominator = int(denominator)
    if denominator == 0:
        raise ZeroDivisionError("a rational denominator cannot be zero")
    if gcd(denominator, modulus) != 1:
        raise RationalReconstructionError(
            "rational denominator is not invertible modulo the requested modulus"
        )
    return numerator * pow(denominator % modulus, -1, modulus) % modulus


def chinese_remainder(residues: Sequence[int], moduli: Sequence[int]) -> tuple[int, int]:
    """Combine pairwise-coprime modular images, returning ``(value, modulus)``."""

    if len(residues) != len(moduli) or not residues:
        raise ValueError("residues and moduli must have the same nonzero length")
    value = 0
    combined_modulus = 1
    for raw_residue, raw_modulus in zip(residues, moduli):
        modulus = _validate_modulus(int(raw_modulus))
        if gcd(combined_modulus, modulus) != 1:
            raise ValueError("CRT moduli must be pairwise coprime")
        residue = int(raw_residue) % modulus
        correction = (
            (residue - value)
            * pow(combined_modulus % modulus, -1, modulus)
        ) % modulus
        value += correction * combined_modulus
        combined_modulus *= modulus
        value %= combined_modulus
    return value, combined_modulus


def reconstruct_rational_vector(
    residues: Sequence[int],
    modulus: int,
    *,
    numerator_bound: int | None = None,
    denominator_bound: int | None = None,
) -> tuple[tuple[int, int], ...]:
    """Apply :func:`rational_reconstruct` componentwise in frozen order."""

    return tuple(
        rational_reconstruct(
            residue,
            modulus,
            numerator_bound=numerator_bound,
            denominator_bound=denominator_bound,
        )
        for residue in residues
    )


__all__ = [
    "RationalReconstructionError",
    "chinese_remainder",
    "rational_mod",
    "rational_reconstruct",
    "reconstruct_rational_vector",
]
