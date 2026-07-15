"""Isolated BDK nonadjacent-MHV five-gluon one-loop target.

This module is a direct transcription of the nonadjacent-MHV block and the
``Totalamp`` equation in the arXiv v1 source of hep-ph/9302280.  It is kept
independent of the graph construction, reduction, reconstruction, and scalar
integral code.  A downstream benchmark is required to import it only after its
prediction has been frozen as a content-addressed artifact.

The returned amplitude has the common global ``i`` and ``c_Gamma`` stripped.
The target is MSbar-renormalized, uses ``mu^2=1``, and supports the two scheme
values stated by BDK: ``delta_R=0`` (FDH) and ``delta_R=1`` (HV).  The public
entry point is deliberately restricted to the all-adjacent-negative Euclidean
sheet, where all logarithms and dilogarithms in this transcription are real.
"""

from __future__ import annotations

from fractions import Fraction
from typing import Any, Mapping, Sequence

import mpmath as mp


SOURCE = {
    "authors": "Z. Bern, L. Dixon, D. A. Kosower",
    "identifier": "hep-ph/9302280v1",
    "abstract_url": "https://arxiv.org/abs/hep-ph/9302280v1",
    "pdf_url": "https://arxiv.org/pdf/hep-ph/9302280v1",
    "eprint_url": "https://export.arxiv.org/e-print/hep-ph/9302280v1",
    "pdf_sha256": "476f1e2fc9e27053b8753279e689618daf57d85f95a033ea9d169b228ccfe182",
    "eprint_gzip_sha256": "394ded55f156be44872e4ae2871b94532b0ad0b1ea3d047b8d0d9227d9aaabd4",
    "decompressed_tex_sha256": "03724a4596cbb57bf08e22c778ee790a62f32f5f3bde0628ac83c6302798276b",
    "formula_locations": [
        "definitions_of_L0_L1_L2_Ls1",
        "universal_Vg",
        "corresponding_ones_for_(1-,2+,3-,4+,5+)",
        "Totalamp",
    ],
    "amplitude": "A^[1]_{5;1}(1-,2+,3-,4+,5+)",
}


class BDKNonadjacentMHVTargetError(ValueError):
    """Raised when the isolated target is called outside its frozen scope."""


def _fraction(value: Any) -> Fraction:
    if isinstance(value, bool):
        raise BDKNonadjacentMHVTargetError("boolean is not a rational spinor component")
    if isinstance(value, int):
        return Fraction(value)
    if isinstance(value, str):
        try:
            return Fraction(value)
        except (ValueError, ZeroDivisionError) as exc:
            raise BDKNonadjacentMHVTargetError(
                f"invalid rational spinor component {value!r}"
            ) from exc
    raise BDKNonadjacentMHVTargetError(
        "spinor components and invariants must be integer/rational strings"
    )


def _pair_rows(raw: Any, label: str) -> tuple[tuple[Fraction, Fraction], ...]:
    if isinstance(raw, (str, bytes)) or not isinstance(raw, Sequence) or len(raw) != 5:
        raise BDKNonadjacentMHVTargetError(f"{label} must contain five two-spinors")
    rows = []
    for row in raw:
        if isinstance(row, (str, bytes)) or not isinstance(row, Sequence) or len(row) != 2:
            raise BDKNonadjacentMHVTargetError(
                f"{label} contains a malformed two-spinor"
            )
        rows.append((_fraction(row[0]), _fraction(row[1])))
    return tuple(rows)


def _det(left: tuple[Fraction, Fraction], right: tuple[Fraction, Fraction]) -> Fraction:
    return left[0] * right[1] - left[1] * right[0]


def _mpq(value: Fraction) -> mp.mpf:
    return mp.mpf(value.numerator) / value.denominator


def _decimal(value: mp.mpf, digits: int) -> str:
    return mp.nstr(value, n=digits, strip_zeros=False)


def evaluate_bdk_nonadjacent_mhv_target(
    point: Mapping[str, Any],
    *,
    mu_squared: int = 1,
    delta_R: int = 0,
    dps: int = 90,
) -> dict[str, Any]:
    """Evaluate the global-``i``/``c_Gamma`` stripped BDK finite target.

    Square brackets follow the repository convention
    ``[ij] = -det(tilde_lambda_i, tilde_lambda_j)``, for which
    ``<ij>[ji] = s_ij`` at the declared point.
    """

    if mu_squared != 1:
        raise BDKNonadjacentMHVTargetError("this target is frozen to mu^2=1")
    if delta_R not in (0, 1):
        raise BDKNonadjacentMHVTargetError("delta_R must be 0 (FDH) or 1 (HV)")
    if not isinstance(point, Mapping):
        raise BDKNonadjacentMHVTargetError("point must be a mapping")
    if point.get("helicities") != [-1, 1, -1, 1, 1]:
        raise BDKNonadjacentMHVTargetError(
            "BDK target requires nonadjacent-MHV helicities (-,+,-,+,+)"
        )
    lambdas = _pair_rows(point.get("lambdas"), "lambdas")
    tildes = _pair_rows(point.get("tilde_lambdas"), "tilde_lambdas")
    raw_invariants = point.get("adjacent_invariants")
    if (
        isinstance(raw_invariants, (str, bytes))
        or not isinstance(raw_invariants, Sequence)
        or len(raw_invariants) != 5
    ):
        raise BDKNonadjacentMHVTargetError("five adjacent invariants are required")
    invariants = tuple(_fraction(value) for value in raw_invariants)
    if any(value >= 0 for value in invariants):
        raise BDKNonadjacentMHVTargetError(
            "isolated finite target only covers the all-negative Euclidean sheet"
        )

    def angle(left: int, right: int) -> Fraction:
        return _det(lambdas[left], lambdas[right])

    def square(left: int, right: int) -> Fraction:
        return -_det(tildes[left], tildes[right])

    rebuilt = tuple(
        angle(index, (index + 1) % 5)
        * square((index + 1) % 5, index)
        for index in range(5)
    )
    if rebuilt != invariants:
        raise BDKNonadjacentMHVTargetError(
            "spinor brackets do not reproduce the frozen adjacent invariants"
        )
    total_bispinor = tuple(
        sum(lambdas[leg][row] * tildes[leg][column] for leg in range(5))
        for row in range(2)
        for column in range(2)
    )
    if any(total_bispinor):
        raise BDKNonadjacentMHVTargetError("spinors do not conserve momentum")

    tree = angle(0, 2) ** 4
    for index in range(5):
        tree /= angle(index, (index + 1) % 5)

    with mp.workdps(dps):
        scales = tuple(-_mpq(value) for value in invariants)
        logs_mu_over_minus_s = tuple(mp.log(mp.mpf(1) / value) for value in scales)

        def l0(ratio: mp.mpf) -> mp.mpf:
            return mp.log(ratio) / (1 - ratio)

        def l1(ratio: mp.mpf) -> mp.mpf:
            return (mp.log(ratio) + 1 - ratio) / (1 - ratio) ** 2

        def l2(ratio: mp.mpf) -> mp.mpf:
            return (mp.log(ratio) - (ratio - 1 / ratio) / 2) / (1 - ratio) ** 3

        def ls1(r1: mp.mpf, r2: mp.mpf) -> mp.mpf:
            denominator = 1 - r1 - r2
            return (
                mp.polylog(2, 1 - r1)
                + mp.polylog(2, 1 - r2)
                + mp.log(r1) * mp.log(r2)
                - mp.pi**2 / 6
                + denominator * (l0(r1) + l0(r2))
            ) / denominator**2

        # Universal V^g, expanded through epsilon^0 at mu^2=1.
        vg_finite = -mp.fsum(value * value for value in logs_mu_over_minus_s) / 2
        vg_finite += mp.fsum(
            mp.log(scales[index] / scales[(index + 1) % 5])
            * mp.log(scales[(index + 2) % 5] / scales[(index + 3) % 5])
            for index in range(5)
        )
        vg_finite += mp.mpf(5) * mp.pi**2 / 6 - mp.mpf(delta_R) / 3

        # Nonadjacent-MHV V^f and V^s finite pieces.
        vf_finite = -(logs_mu_over_minus_s[2] + logs_mu_over_minus_s[4]) / 2 - 2
        vs_finite = -vf_finite / 3 + mp.mpf(2) / 9

        r23_51 = scales[1] / scales[4]
        r34_51 = scales[2] / scales[4]
        r12_34 = scales[0] / scales[2]
        r51_34 = scales[4] / scales[2]
        ls_23_34_over_51 = ls1(r23_51, r34_51)
        ls_12_51_over_34 = ls1(r12_34, r51_34)
        l0_34_51 = l0(r34_51)

        ff_1_prefactor = -angle(0, 2) ** 2 * angle(3, 0) * square(1, 3) ** 2
        ff_1_prefactor /= angle(3, 4) * angle(4, 0) * invariants[4] ** 2
        ff_1 = _mpq(ff_1_prefactor) * ls_23_34_over_51

        ff_2_prefactor = angle(0, 2) ** 2 * angle(4, 2) * square(1, 4) ** 2
        ff_2_prefactor /= angle(2, 3) * angle(3, 4) * invariants[2] ** 2
        ff_2 = _mpq(ff_2_prefactor) * ls_12_51_over_34

        spinor_chain = (
            angle(0, 4) * square(4, 1) * angle(1, 2)
            - angle(2, 3) * square(3, 1) * angle(1, 0)
        )
        ff_3_prefactor = -Fraction(1, 2) * angle(0, 2) ** 3 * spinor_chain
        for index in range(5):
            ff_3_prefactor /= angle(index, (index + 1) % 5)
        ff_3_prefactor /= invariants[4]
        ff_3 = _mpq(ff_3_prefactor) * l0_34_51
        ff = ff_1 + ff_2 + ff_3

        fs_1_prefactor = -(
            angle(0, 1)
            * angle(1, 2)
            * angle(2, 3)
            * angle(3, 0) ** 2
            * square(1, 3) ** 2
        )
        fs_1_prefactor /= (
            angle(3, 4) * angle(4, 0) * angle(1, 3) ** 2 * invariants[4] ** 2
        )
        fs_1_function = (
            2 * ls_23_34_over_51 + l1(r23_51) + l1(r34_51)
        )
        fs_1 = _mpq(fs_1_prefactor) * fs_1_function

        fs_2_prefactor = (
            angle(2, 1)
            * angle(1, 0)
            * angle(0, 4)
            * angle(4, 2) ** 2
            * square(1, 4) ** 2
        )
        fs_2_prefactor /= (
            angle(4, 3) * angle(3, 2) * angle(1, 4) ** 2 * invariants[2] ** 2
        )
        fs_2_function = (
            2 * ls_12_51_over_34 + l1(r12_34) + l1(r51_34)
        )
        fs_2 = _mpq(fs_2_prefactor) * fs_2_function

        fs_3_prefactor = Fraction(2, 3)
        fs_3_prefactor *= (
            angle(1, 2) ** 2 * angle(3, 0) ** 3 * square(1, 3) ** 3
        )
        fs_3_prefactor /= angle(3, 4) * angle(4, 0) * angle(1, 3) * invariants[4] ** 3
        fs_3 = _mpq(fs_3_prefactor) * l2(r23_51)

        fs_4_prefactor = -Fraction(2, 3)
        fs_4_prefactor *= (
            angle(1, 0) ** 2 * angle(4, 2) ** 3 * square(1, 4) ** 3
        )
        fs_4_prefactor /= angle(4, 3) * angle(3, 2) * angle(1, 4) * invariants[2] ** 3
        fs_4 = _mpq(fs_4_prefactor) * l2(r12_34)

        fs_5_bracket = Fraction(1, 3)
        fs_5_bracket *= (
            angle(0, 2)
            * square(1, 3)
            * square(1, 4)
            * spinor_chain
        )
        fs_5_bracket /= angle(3, 4)
        fs_5_bracket += Fraction(2, 3) * (
            angle(0, 1) ** 2
            * angle(2, 3) ** 2
            * angle(3, 0)
            * square(1, 3) ** 3
        ) / (angle(3, 4) * angle(4, 0) * angle(1, 3))
        fs_5_bracket -= Fraction(2, 3) * (
            angle(2, 1) ** 2
            * angle(0, 4) ** 2
            * angle(4, 2)
            * square(1, 4) ** 3
        ) / (angle(4, 3) * angle(3, 2) * angle(1, 4))
        fs_5 = _mpq(fs_5_bracket) * l2(r34_51) / _mpq(invariants[4] ** 3)

        fs_6_prefactor = Fraction(1, 6) * angle(0, 2) ** 3 * spinor_chain
        for index in range(5):
            fs_6_prefactor /= angle(index, (index + 1) % 5)
        fs_6_prefactor /= invariants[4]
        fs_6 = _mpq(fs_6_prefactor) * l0_34_51

        fs_7 = _mpq(
            Fraction(1, 3)
            * square(1, 3) ** 2
            * square(1, 4) ** 2
            / (
                square(0, 1)
                * square(1, 2)
                * square(2, 3)
                * angle(3, 4)
                * square(4, 0)
            )
        )
        fs_8 = -_mpq(
            Fraction(1, 3)
            * angle(0, 1)
            * angle(3, 0) ** 2
            * square(1, 3) ** 3
            / (
                angle(3, 4)
                * angle(4, 0)
                * angle(1, 3)
                * square(1, 2)
                * square(2, 3)
                * invariants[4]
            )
        )
        fs_9 = _mpq(
            Fraction(1, 3)
            * angle(2, 1)
            * angle(4, 2) ** 2
            * square(1, 4) ** 3
            / (
                angle(4, 3)
                * angle(3, 2)
                * angle(1, 4)
                * square(1, 0)
                * square(0, 4)
                * invariants[2]
            )
        )
        fs_10 = _mpq(
            Fraction(1, 6)
            * angle(0, 2) ** 2
            * square(1, 3)
            * square(1, 4)
            / (invariants[2] * angle(3, 4) * invariants[4])
        )
        fs = (
            fs_1
            + fs_2
            + fs_3
            + fs_4
            + fs_5
            + fs_6
            + fs_7
            + fs_8
            + fs_9
            + fs_10
        )

        v_total = vg_finite + 4 * vf_finite + vs_finite
        finite = _mpq(tree) * v_total + 4 * ff + fs
        digits = max(55, dps - 8)
        scheme = "FDH" if delta_R == 0 else "HV"
        return {
            "schema_version": 1,
            "source": dict(SOURCE),
            "transcription": {
                "tree_stripped_exact": f"{tree.numerator}/{tree.denominator}",
                "Vg_finite": _decimal(vg_finite, digits),
                "Vf_finite": _decimal(vf_finite, digits),
                "Vs_finite": _decimal(vs_finite, digits),
                "V_total": _decimal(v_total, digits),
                "Ls1_s23_s34_over_s51": _decimal(ls_23_34_over_51, digits),
                "Ls1_s12_s51_over_s34": _decimal(ls_12_51_over_34, digits),
                "L0_s34_over_s51": _decimal(l0_34_51, digits),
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
                "scheme": scheme,
                "delta_R": delta_R,
                "mu_squared": 1,
            },
            "analytic_continuation": {
                "prescription": "+i0",
                "sheet": "all_adjacent_invariants_negative_Euclidean",
                "all_logs_and_dilogs_real": True,
            },
        }


__all__ = [
    "BDKNonadjacentMHVTargetError",
    "SOURCE",
    "evaluate_bdk_nonadjacent_mhv_target",
]
