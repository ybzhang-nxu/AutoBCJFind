"""Isolated BDK adjacent-MHV five-gluon one-loop target.

This module is intentionally independent of the graph construction, IBP
reduction, CRT reconstruction, and QCDLoop prediction code.  The finite target
is a direct transcription of eqs. (7), (8), and (10) of
hep-ph/9302280v1.  The production smoke stage imports it locally only after the
pre-target prediction has already been wrapped in a content-addressed artifact.

Conventions used here are the ones stated at that boundary: the overall
``i*c_Gamma`` is stripped, ``delta_R=0`` (FDH), ``mu^2=1``, and the pure-gluon
primitive ``A^[1]`` is selected.  All five adjacent invariants at the declared
point are negative, so every logarithm is evaluated on the real Euclidean
branch compatible with the Feynman ``+i0`` prescription.
"""
from __future__ import annotations

from fractions import Fraction
from typing import Any, Mapping, Sequence

import mpmath as mp


SOURCE = {
    "authors": "Z. Bern, L. Dixon, D. A. Kosower",
    "identifier": "hep-ph/9302280v1",
    "url": "https://arxiv.org/pdf/hep-ph/9302280v1",
    "equations": [7, 8, 10],
    "amplitude": "A^[1]_{5;1}(1-,2-,3+,4+,5+)",
}


class BDKAdjacentMHVTargetError(ValueError):
    """Raised when the isolated target boundary is called out of scope."""


def _fraction(value: Any) -> Fraction:
    if isinstance(value, bool):
        raise BDKAdjacentMHVTargetError("boolean is not a rational spinor component")
    if isinstance(value, int):
        return Fraction(value)
    if isinstance(value, str):
        return Fraction(value)
    raise BDKAdjacentMHVTargetError("spinor components must be integer/rational strings")


def _pair_rows(raw: Any, label: str) -> tuple[tuple[Fraction, Fraction], ...]:
    if isinstance(raw, (str, bytes)) or not isinstance(raw, Sequence) or len(raw) != 5:
        raise BDKAdjacentMHVTargetError(f"{label} must contain five two-spinors")
    rows = []
    for row in raw:
        if isinstance(row, (str, bytes)) or not isinstance(row, Sequence) or len(row) != 2:
            raise BDKAdjacentMHVTargetError(f"{label} contains a malformed two-spinor")
        rows.append((_fraction(row[0]), _fraction(row[1])))
    return tuple(rows)


def _det(left: tuple[Fraction, Fraction], right: tuple[Fraction, Fraction]) -> Fraction:
    return left[0] * right[1] - left[1] * right[0]


def _mpq(value: Fraction) -> mp.mpf:
    return mp.mpf(value.numerator) / value.denominator


def _decimal(value: mp.mpf, digits: int) -> str:
    return mp.nstr(value, n=digits, strip_zeros=False)


def evaluate_bdk_adjacent_mhv_target(
    point: Mapping[str, Any],
    *,
    mu_squared: int = 1,
    delta_R: int = 0,
    dps: int = 80,
) -> dict[str, Any]:
    """Evaluate the global-``i``/``c_Gamma`` stripped BDK finite target.

    Square brackets follow the repository convention
    ``[ij] = -det(tilde_lambda_i, tilde_lambda_j)``.  This is the convention in
    which ``<ij>[ji] = s_ij`` for the declared spinors.
    """

    if mu_squared != 1 or delta_R != 0:
        raise BDKAdjacentMHVTargetError("this target is frozen to mu^2=1 and FDH delta_R=0")
    if not isinstance(point, Mapping):
        raise BDKAdjacentMHVTargetError("point must be a mapping")
    if point.get("helicities") != [-1, -1, 1, 1, 1]:
        raise BDKAdjacentMHVTargetError("BDK target requires adjacent MHV helicities")
    lambdas = _pair_rows(point.get("lambdas"), "lambdas")
    tildes = _pair_rows(point.get("tilde_lambdas"), "tilde_lambdas")
    raw_invariants = point.get("adjacent_invariants")
    if isinstance(raw_invariants, (str, bytes)) or not isinstance(raw_invariants, Sequence) or len(raw_invariants) != 5:
        raise BDKAdjacentMHVTargetError("five adjacent invariants are required")
    invariants = tuple(_fraction(value) for value in raw_invariants)
    if any(value >= 0 for value in invariants):
        raise BDKAdjacentMHVTargetError("isolated finite target only covers the Euclidean sheet")

    def angle(left: int, right: int) -> Fraction:
        return _det(lambdas[left], lambdas[right])

    def square(left: int, right: int) -> Fraction:
        return -_det(tildes[left], tildes[right])

    rebuilt = tuple(
        angle(index, (index + 1) % 5) * square((index + 1) % 5, index)
        for index in range(5)
    )
    if rebuilt != invariants:
        raise BDKAdjacentMHVTargetError("spinor brackets do not reproduce the frozen invariants")

    tree = angle(0, 1) ** 4
    for index in range(5):
        tree /= angle(index, (index + 1) % 5)

    with mp.workdps(dps):
        positive_scales = tuple(-_mpq(value) for value in invariants)
        logs_mu_over_minus_s = tuple(mp.log(mp.mpf(1) / value) for value in positive_scales)

        # Eq. (7), epsilon^0 coefficient at mu^2=1 and delta_R=0.
        vg_finite = -mp.fsum(value * value for value in logs_mu_over_minus_s) / 2
        vg_finite += mp.fsum(
            mp.log(positive_scales[index] / positive_scales[(index + 1) % 5])
            * mp.log(positive_scales[(index + 2) % 5] / positive_scales[(index + 3) % 5])
            for index in range(5)
        )
        vg_finite += mp.mpf(5) * mp.pi**2 / 6

        # Eq. (8), adjacent-MHV branch.  s23 and s51 are the second and fifth
        # entries in (s12,s23,s34,s45,s51).
        s23 = invariants[1]
        s51 = invariants[4]
        vf_finite = -(
            logs_mu_over_minus_s[1] + logs_mu_over_minus_s[4]
        ) / 2 - 2
        vs_finite = -vf_finite / 3 + mp.mpf(2) / 9

        ratio = _mpq(s23 / s51)
        l0 = mp.log(ratio) / (1 - ratio)
        l2 = (mp.log(ratio) - (ratio - 1 / ratio) / 2) / (1 - ratio) ** 3

        common = (
            angle(1, 2) * square(2, 3) * angle(3, 0)
            + angle(1, 3) * square(3, 4) * angle(4, 0)
        )
        ff_prefactor = -Fraction(1, 2) * angle(0, 1) ** 2 * common
        ff_prefactor /= (
            angle(1, 2)
            * angle(2, 3)
            * angle(3, 4)
            * angle(4, 0)
            * s51
        )
        ff = _mpq(ff_prefactor) * l0

        fs_l2_prefactor = -Fraction(1, 3)
        fs_l2_prefactor *= (
            square(2, 3)
            * angle(3, 0)
            * angle(1, 3)
            * square(3, 4)
            * common
        )
        fs_l2_prefactor /= angle(2, 3) * angle(3, 4) * s51**3
        fs_l2 = _mpq(fs_l2_prefactor) * l2
        fs = fs_l2 - ff / 3
        fs -= _mpq(
            Fraction(1, 3)
            * angle(2, 4)
            * square(2, 4) ** 3
            / (
                square(0, 1)
                * square(1, 2)
                * angle(2, 3)
                * angle(3, 4)
                * square(4, 0)
            )
        )
        fs += _mpq(
            Fraction(1, 3)
            * angle(0, 1)
            * square(2, 4) ** 2
            / (
                square(1, 2)
                * angle(2, 3)
                * angle(3, 4)
                * square(4, 0)
            )
        )
        fs += _mpq(
            Fraction(1, 6)
            * angle(0, 1)
            * square(2, 3)
            * angle(3, 0)
            * angle(1, 3)
            * square(3, 4)
            / (s23 * angle(2, 3) * angle(3, 4) * s51)
        )

        # Eq. (10): A^[1] = c_Gamma[(Vg+4Vf+Vs) A_tree
        #                           + i(4Ff+Fs)].
        # A_tree=i*T, hence stripping global i and c_Gamma gives the sum below.
        v_total = vg_finite + 4 * vf_finite + vs_finite
        finite = _mpq(tree) * v_total + 4 * ff + fs
        digits = max(50, dps - 8)
        return {
            "schema_version": 1,
            "source": dict(SOURCE),
            "transcription": {
                "tree_stripped_exact": f"{tree.numerator}/{tree.denominator}",
                "Vg_finite": _decimal(vg_finite, digits),
                "Vf_finite": _decimal(vf_finite, digits),
                "Vs_finite": _decimal(vs_finite, digits),
                "V_total": _decimal(v_total, digits),
                "L0_s23_over_s51": _decimal(l0, digits),
                "L2_s23_over_s51": _decimal(l2, digits),
                "Ff": _decimal(ff, digits),
                "Fs": _decimal(fs, digits),
            },
            "finite_target": {
                "real": _decimal(finite, digits),
                "imag": "0",
                "global_i_stripped": True,
                "c_Gamma_stripped": True,
                "leading_color": "pure_gluon_A^[1]_{5;1}",
                "renormalization": "MSbar",
                "scheme": "FDH",
                "delta_R": 0,
                "mu_squared": 1,
            },
            "analytic_continuation": {
                "prescription": "+i0",
                "sheet": "all_adjacent_invariants_negative_Euclidean",
                "all_logs_real": True,
            },
        }


__all__ = [
    "BDKAdjacentMHVTargetError",
    "SOURCE",
    "evaluate_bdk_adjacent_mhv_target",
]
