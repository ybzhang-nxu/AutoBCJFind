"""Exact-Q selected-contribution successor for the Phase-4 P2 decision.

The stage consumes the registered six-object GF first-decision root, freezes
its selected key, and independently rebuilds the strict, B6, and direct-delta
source weights at the preregistered rational chart point.  The implementation
is deliberately separate from the Phase-3 H1/H2 streaming extractor: the
empty trace, Q-contact scale, and B5-contact scale are explicit functions of
``u=D_spin-2``.  A reduction of every exact source weight at the good prime is
cross-checked against the existing Phase-4 E1 finite-field route.

This file starts as a no-store draft.  It cannot write a formal CAS root.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
import itertools
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from typing import Any, Iterable, Mapping, Sequence

import sympy as sp
import yaml

from .artifact_dag import (
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    read_artifact,
    verify_artifact,
)
from .current_formula import (
    CURRENT_FORMULA_COLUMN_NAMES,
    PHYSICAL_Q_MONOMIALS,
    Q_COLUMN_NAMES,
)
from . import integrand_reduction_bridge as routing
from . import phase4_delta_graph_source_matrix as pilot
from . import symbolic_dynamic_kira_reduction as symbolic


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/phase4_p2_exact_q_selected_contribution_5pt.yaml"
DEFAULT_OUTPUT_ROOT = ROOT / "artifacts/phase4-p2-exact-q-selected-contribution"
STAGE_ID = "5pt-phase4-p2-exact-q-selected-contribution-v1"

INPUT_TYPE = "Phase4P2ExactQSelectedContributionInputFreeze"
TABLE_TYPE = "Phase4P2ExactQThreeRoute522SelectedContributionTable"
WITNESS_TYPE = "Phase4P2ExactQDirectDeltaNonzeroWitness"
BLOCKER_TYPE = "Phase4P2ExactQPointZeroBlocker"
READY_TYPE = "Phase4P2ExactQSelectedContributionReady"
CLEAN_TYPE = "Phase4P2ExactQSelectedContributionCleanReplay"

READY_STATUS = "PHASE4_P2_EXACT_Q_SELECTED_CONTRIBUTION_READY"
WITNESS_STATUS = "PHASE4_P2_EXACT_Q_DIRECT_DELTA_NONZERO_P2_VERIFIED"
BLOCKER_STATUS = "PHASE4_P2_EXACT_Q_POINT_ZERO_SUPERSEDING_POINT_REQUIRED"

GF_PRIME = 1_000_033
CHART_COORDINATES = (2, 5, 7, 11, 13)
EXACT_INVARIANTS = {
    "s12": -172,
    "s23": -79,
    "s34": 7,
    "s45": -231,
    "s51": 320,
}
SELECTED_KEY = {
    "ring_index": 0,
    "ring_id": "R_12345",
    "helicity_profile_id": "all_plus",
    "D_spin_ordinal": 1,
    "endpoint_id": "E1",
    "u": 1,
    "D_spin": 3,
    "master_scan_ordinal": 0,
    "master_id": "B4_hat1",
}
CHART_LAMBDAS = ((1, 0), (0, 1), (1, 1), (1, 2), (1, 5))
CHART_TILDE_LAMBDAS = ((-12, -20), (-56, -79), (1, 0), (0, 7), (11, 13))
HISTORICAL_CHART_POINT_DESIGN_SHA256 = "d3e6173ee8f23e3b422975d148ba342b35541fcbb9246ed6da89d2577a806efe"
LIVE_EXACT_POINT_PAYLOAD_SHA256 = "90a10630c80b704646521bc2c5b3749c48ebd521a1034298ee1943ca7f8d667f"
HISTORICAL_CHART_DENOMINATOR_DESIGN_SHA256 = "ddca009e9f58dd8af7e1c8ee3e1f912947d9b28504c18ee25059a3aacd9ba3f0"
LIVE_CHART_FACTOR_RECORDS_SHA256 = "61fa5f3cad8024e7d3507bafe6bb84bc2de16168b3cc64aff4bad67155b8065d"
EXPECTED_CHART_FACTOR_RECORDS = (
    {"factor": "a", "value": 11},
    {"factor": "a + 1", "value": 12},
    {"factor": "b", "value": 13},
    {"factor": "x", "value": 2},
    {"factor": "x + y*a", "value": 57},
    {"factor": "x - 1", "value": 1},
    {"factor": "x - y", "value": -3},
    {"factor": "x*y*z*a + x*y*a*b - x*z*a + x*b - y*a*b - y*b", "value": 1292},
    {"factor": "x*z + y*b", "value": 79},
    {"factor": "x*z + y*b - z - b", "value": 59},
    {"factor": "x*z - y*z*a + y*b - z", "value": -313},
    {"factor": "x*z*a + x*z - y*z*a + y*b", "value": -152},
    {"factor": "x*z*a + x*z - y*z*a + y*b - z - b", "value": -172},
    {"factor": "x*z*a - b", "value": 141},
    {"factor": "x*z*a - y*z*a + y*b - b", "value": -179},
    {"factor": "y", "value": 5},
    {"factor": "y - 1", "value": 4},
    {"factor": "y*a + 1", "value": 56},
    {"factor": "z", "value": 7},
    {"factor": "z + b", "value": 20},
    {"factor": "z*a - b", "value": 64},
)
INVENTORY_SHA256 = "de8bb8abb19fde775973be5e1ff1885443d71f40569705a4362055506f4e379a"

GF_FORMAL_ROOT = ROOT / "artifacts/phase4-p2-gf-first-decision"
PAIR_FORMAL_ROOT = ROOT / "artifacts/phase4-b6-reference-pair-promotion"
GLOBAL_FORMAL_ROOT = ROOT / "artifacts/phase4-global-difference-lsz-promotion"
KIRA_FORMAL_ROOT = ROOT / "artifacts/phase4-symbolic-dynamic-kira-522-inventory-extension-promotion"

GF_OBJECTS = (
    ("Phase4P2GFFirstDecisionInputFreeze", "a8a90aa366084b41333edbacdc867c79bfa0143f0cf086d291d6552ab2c67d56"),
    ("Phase4P2GFThreeRoute522SourceMatrix", "799e44ff3fc23d8d16264062060af04468b8665e23a43ee77bd014a74d2c5735"),
    ("Phase4P2GFThreeRoute11MIReducedMatrix", "6651a679b76cc9015b3672c635c5c982c1ff9f3acb7146c81ab94e5a7dbc1905"),
    ("Phase4P2GFDirectDeltaNonzeroWitness", "e4672be7548cb5d5da61219857c3f6b81c598a3a9ce3b90fca3d960629651fd4"),
    ("Phase4P2GFFirstDecisionReady", "10130b1b0588eb8867493cba0513c136ca5ef7b003f4b89093a3325adc05bce9"),
    ("Phase4P2GFFirstDecisionCleanReplay", "3aa43268cfaa2251faef51e6150ba32520abac9e47e5e7426c71a7760213acdf"),
)
PAIR_TARGET = (
    "Phase4B6ReferenceTarget",
    "4d9680ad4ee718fb3196e1a7af36384eabd6c94490824af6cfa8bec31cbe4cdc",
)
GLOBAL_PROJECTOR = (
    "Phase4GlobalDifferenceLSZGraphOriginProjector",
    "711d77efbe12a5f573e1c5b5c3c6fc25ca42bed119a784ea58b8519ff439f4c3",
)
KIRA_TABLE = (
    "Phase4SymbolicDynamicKira522ReductionTable",
    "ef730c49c5371cd1f20d44e4f7a0ae2349a3b3d999a3c65d437c2c644798ab40",
)

ZERO_EXPONENT = (0, 0, 0, 0, 0)
Exponent = tuple[int, int, int, int, int]
QVector = tuple[Fraction, Fraction, Fraction, Fraction]


class Phase4P2ExactQError(RuntimeError):
    """A frozen input, exact identity, or good-prime cross-check changed."""


class FormalWriteForbidden(Phase4P2ExactQError):
    """The draft successor has no authority to write a formal root."""


def _sha(path: Path) -> str:
    digest = sha256()
    try:
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1 << 20), b""):
                digest.update(block)
    except OSError as exc:
        raise Phase4P2ExactQError(f"cannot hash {path}: {exc}") from exc
    return digest.hexdigest()


def _exact(value: Mapping[str, Any], keys: set[str], label: str) -> None:
    if set(value) != keys:
        raise Phase4P2ExactQError(
            f"{label} schema changed: missing={sorted(keys-set(value))}, "
            f"extra={sorted(set(value)-keys)}"
        )


def _fraction_text(value: Fraction) -> str:
    return str(value.numerator) if value.denominator == 1 else f"{value.numerator}/{value.denominator}"


def _fraction_payload(value: Fraction) -> dict[str, int]:
    return {"numerator": value.numerator, "denominator": value.denominator}


@dataclass(frozen=True, slots=True)
class QPolynomial:
    """Sparse polynomial in the five adjacent denominators over Q."""

    terms: tuple[tuple[Exponent, Fraction], ...]

    @classmethod
    def from_terms(
        cls,
        terms: Mapping[Exponent, Fraction | int] | Iterable[tuple[Exponent, Fraction | int]],
    ) -> "QPolynomial":
        source = terms.items() if isinstance(terms, Mapping) else terms
        combined: dict[Exponent, Fraction] = {}
        for exponent, raw in source:
            if len(exponent) != 5 or any(type(power) is not int or power < 0 for power in exponent):
                raise Phase4P2ExactQError("Q-polynomial exponent changed")
            value = combined.get(exponent, Fraction(0)) + Fraction(raw)
            if value:
                combined[exponent] = value
            else:
                combined.pop(exponent, None)
        return cls(tuple(sorted(combined.items())))

    @classmethod
    def zero(cls) -> "QPolynomial":
        return cls(())

    @classmethod
    def constant(cls, value: Fraction | int) -> "QPolynomial":
        value = Fraction(value)
        return cls(()) if not value else cls(((ZERO_EXPONENT, value),))

    @classmethod
    def variable(cls, index: int) -> "QPolynomial":
        if not 0 <= index < 5:
            raise Phase4P2ExactQError("Q-polynomial variable changed")
        exponent = tuple(1 if position == index else 0 for position in range(5))
        return cls(((exponent, Fraction(1)),))  # type: ignore[arg-type]

    def __add__(self, other: "QPolynomial") -> "QPolynomial":
        return QPolynomial.from_terms(itertools.chain(self.terms, other.terms))

    def __sub__(self, other: "QPolynomial") -> "QPolynomial":
        return self + other.scale(-1)

    def __neg__(self) -> "QPolynomial":
        return self.scale(-1)

    def __mul__(self, other: "QPolynomial") -> "QPolynomial":
        if not self.terms or not other.terms:
            return QPolynomial.zero()
        return QPolynomial.from_terms(
            (
                tuple(left + right for left, right in zip(left_power, right_power)),
                left_value * right_value,
            )
            for left_power, left_value in self.terms
            for right_power, right_value in other.terms
        )

    def scale(self, value: Fraction | int) -> "QPolynomial":
        value = Fraction(value)
        return QPolynomial.from_terms((power, coefficient * value) for power, coefficient in self.terms)

    @property
    def degree(self) -> int:
        return max((sum(power) for power, _ in self.terms), default=-1)

    def payload(self) -> list[dict[str, Any]]:
        return [
            {"powers_Y1_to_Y5": list(power), "coefficient": _fraction_payload(value)}
            for power, value in self.terms
        ]


def _poly_sum(values: Iterable[QPolynomial]) -> QPolynomial:
    total = QPolynomial.zero()
    for value in values:
        total = total + value
    return total


def _poly_product(values: Iterable[QPolynomial]) -> QPolynomial:
    total = QPolynomial.constant(1)
    for value in values:
        total = total * value
    return total


def _vadd(*vectors: QVector) -> QVector:
    if not vectors:
        return (Fraction(0),) * 4  # type: ignore[return-value]
    return tuple(sum((vector[index] for vector in vectors), Fraction(0)) for index in range(4))  # type: ignore[return-value]


def _vscale(value: Fraction | int, vector: QVector) -> QVector:
    value = Fraction(value)
    return tuple(value * entry for entry in vector)  # type: ignore[return-value]


def _vsub(left: QVector, right: QVector) -> QVector:
    return _vadd(left, _vscale(-1, right))


def _dot(left: Sequence[Fraction], right: Sequence[Fraction]) -> Fraction:
    if len(left) != 4 or len(right) != 4:
        raise Phase4P2ExactQError("exact vector dimension changed")
    return left[0] * right[3] + left[3] * right[0] - left[1] * right[2] - left[2] * right[1]


def _lower(vector: Sequence[Fraction]) -> tuple[Fraction, ...]:
    return (vector[3], -vector[2], -vector[1], vector[0])


def _outer(left: Sequence[Fraction], right: Sequence[Fraction]) -> tuple[tuple[Fraction, ...], ...]:
    return tuple(tuple(a * b for b in right) for a in left)


def _mat_mul(
    left: Sequence[Sequence[Fraction]], right: Sequence[Sequence[Fraction]]
) -> tuple[tuple[Fraction, ...], ...]:
    return tuple(
        tuple(sum((left[i][k] * right[k][j] for k in range(4)), Fraction(0)) for j in range(4))
        for i in range(4)
    )


def _solve_square(matrix: Sequence[Sequence[Fraction]], target: Sequence[Fraction]) -> tuple[Fraction, ...]:
    size = len(matrix)
    work = [list(row) + [rhs] for row, rhs in zip(matrix, target)]
    if size == 0 or len(target) != size or any(len(row) != size + 1 for row in work):
        raise Phase4P2ExactQError("exact square solve shape changed")
    for column in range(size):
        pivot = next((row for row in range(column, size) if work[row][column]), None)
        if pivot is None:
            raise Phase4P2ExactQError("exact external Gram matrix is singular")
        work[column], work[pivot] = work[pivot], work[column]
        scale = work[column][column]
        work[column] = [value / scale for value in work[column]]
        for row in range(size):
            if row == column or not work[row][column]:
                continue
            scale = work[row][column]
            work[row] = [value - scale * pivot_value for value, pivot_value in zip(work[row], work[column])]
    return tuple(work[row][-1] for row in range(size))


@dataclass(frozen=True, slots=True)
class ExactDenominatorCoordinates:
    """Exact affine map to Y1,...,Y5 at the selected rational chart point."""

    momenta: tuple[QVector, ...]
    canonical_word: tuple[int, ...] = (0, 1, 2, 3, 4)

    def __post_init__(self) -> None:
        if len(self.momenta) != 5 or sorted(self.canonical_word) != list(range(5)):
            raise Phase4P2ExactQError("exact denominator-coordinate input changed")
        if _vadd(*self.momenta) != (Fraction(0),) * 4:
            raise Phase4P2ExactQError("exact momenta violate momentum conservation")
        if any(_dot(momentum, momentum) for momentum in self.momenta):
            raise Phase4P2ExactQError("exact momenta are not null")
        self.external_coordinates((Fraction(1), Fraction(0), Fraction(0), Fraction(0)))

    @property
    def variables(self) -> tuple[QPolynomial, ...]:
        return tuple(QPolynomial.variable(index) for index in range(5))

    @property
    def ordered_momenta(self) -> tuple[QVector, ...]:
        return tuple(self.momenta[index] for index in self.canonical_word)

    @property
    def prefixes(self) -> tuple[QVector, ...]:
        running = (Fraction(0),) * 4
        values = []
        for momentum in self.ordered_momenta:
            values.append(running)
            running = _vadd(running, momentum)
        return tuple(values)  # type: ignore[return-value]

    def external_coordinates(self, vector: QVector) -> tuple[Fraction, ...]:
        basis = self.ordered_momenta[:4]
        gram = [[_dot(left, right) for right in basis] for left in basis]
        values = _solve_square(gram, [_dot(left, vector) for left in basis])
        rebuilt = _vadd(*(_vscale(value, basis[index]) for index, value in enumerate(values)))
        if rebuilt != vector:
            raise Phase4P2ExactQError("exact vector left external momentum span")
        return values

    def ell_dot(self, vector: QVector) -> QPolynomial:
        values = []
        for index, coefficient in enumerate(self.external_coordinates(vector)):
            before = self.prefixes[index]
            after = _vadd(before, self.ordered_momenta[index])
            constant = _dot(after, after) - _dot(before, before)
            values.append(
                (
                    self.variables[index + 1]
                    - self.variables[index]
                    - QPolynomial.constant(constant)
                ).scale(coefficient / 2)
            )
        return _poly_sum(values)

    def route_dot(self, vector: QVector, shift: QVector, *, orientation: int) -> QPolynomial:
        if orientation not in (-1, 1):
            raise Phase4P2ExactQError("exact route orientation changed")
        return self.ell_dot(vector).scale(orientation) + QPolynomial.constant(_dot(shift, vector))

    def route_square(self, shift: QVector, *, orientation: int) -> QPolynomial:
        return (
            self.variables[0]
            + self.ell_dot(shift).scale(2 * orientation)
            + QPolynomial.constant(_dot(shift, shift))
        )


def _rotate(values: Sequence[Any], shift: int) -> tuple[Any, ...]:
    shift %= 5
    return tuple(values[shift:]) + tuple(values[:shift])


def _field_strength(momentum: QVector, polarization: QVector) -> tuple[tuple[Fraction, ...], ...]:
    left = _outer(momentum, _lower(polarization))
    right = _outer(polarization, _lower(momentum))
    return tuple(tuple(left[i][j] - right[i][j] for j in range(4)) for i in range(4))


def _trace_f_word(
    positions: Sequence[int],
    momenta: Sequence[QVector],
    polarizations: Sequence[QVector],
    *,
    u: int,
) -> Fraction:
    """Parameterised trace with the registered scalar-state convention."""

    if type(u) is not int or u < 0:
        raise Phase4P2ExactQError("u must be a nonnegative exact integer")
    if not positions:
        return Fraction(u)
    if len(positions) == 1:
        return Fraction(0)
    matrix = tuple(tuple(Fraction(1 if i == j else 0) for j in range(4)) for i in range(4))
    for position in positions:
        matrix = _mat_mul(matrix, _field_strength(momenta[position], polarizations[position]))
    return sum((matrix[index][index] for index in range(4)), Fraction(0))


def _trace_c_polynomial(
    coordinates: ExactDenominatorCoordinates,
    positions: Sequence[int],
    momenta: Sequence[QVector],
    polarizations: Sequence[QVector],
    loop_shifts: Sequence[QVector],
    *,
    orientation: int,
    u: int,
) -> QPolynomial:
    scalars = {
        position: coordinates.route_dot(
            polarizations[position], loop_shifts[position], orientation=orientation
        )
        for position in positions
    }
    total = QPolynomial.zero()
    for mask in range(1 << len(positions)):
        fields = tuple(
            position for bit, position in enumerate(positions) if (mask >> bit) & 1
        )
        scalar_factors = (
            scalars[position].scale(-1)
            for bit, position in enumerate(positions)
            if not ((mask >> bit) & 1)
        )
        total = total + _poly_product(scalar_factors).scale(
            _trace_f_word(fields, momenta, polarizations, u=u)
        )
    return total


def _master_polynomials(
    coordinates: ExactDenominatorCoordinates,
    momenta: Sequence[QVector],
    polarizations: Sequence[QVector],
    *,
    loop_shift: QVector,
    loop_orientation: int,
    u: int,
) -> tuple[dict[str, QPolynomial], QPolynomial]:
    """Return 72 exact columns and an independently assembled 14-Q delta."""

    if len(momenta) != 5 or len(polarizations) != 5 or u < 0:
        raise Phase4P2ExactQError("exact master input changed")
    values = {name: QPolynomial.zero() for name in CURRENT_FORMULA_COLUMN_NAMES}
    direct_delta = QPolynomial.zero()
    running = loop_shift
    loop_shifts = []
    for momentum in momenta:
        loop_shifts.append(running)
        running = _vadd(running, momentum)
    values["B1_C12345"] = _trace_c_polynomial(
        coordinates,
        (0, 1, 2, 3, 4),
        momenta,
        polarizations,
        loop_shifts,
        orientation=loop_orientation,
        u=u,
    )
    for cyclic_shift in range(5):
        k = _rotate(momenta, cyclic_shift)
        e = _rotate(polarizations, cyclic_shift)
        routed = _rotate(loop_shifts, cyclic_shift)
        e23 = _dot(e[1], e[2])
        e45 = _dot(e[3], e[4])
        y3 = coordinates.route_square(routed[2], orientation=loop_orientation)
        y5 = coordinates.route_square(routed[4], orientation=loop_orientation)
        single = y5.scale(e45)
        double = (y3 * y5).scale(e23 * e45)
        values["B4_C123_contact"] = values["B4_C123_contact"] + (
            _trace_c_polynomial(
                coordinates,
                (0, 1, 2),
                k,
                e,
                routed,
                orientation=loop_orientation,
                u=u,
            )
            * single
        )
        q45 = _vscale(Fraction(1, 2), _vsub(k[4], k[3]))
        for name, primitive in (
            ("B6_F12_q45e3_contact", _trace_f_word((0, 1), k, e, u=u) * _dot(q45, e[2])),
            ("B6_F23_q45e1_contact", _trace_f_word((1, 2), k, e, u=u) * _dot(q45, e[0])),
            ("B6_F13_q45e2_contact", _trace_f_word((0, 2), k, e, u=u) * _dot(q45, e[1])),
        ):
            values[name] = values[name] + single.scale(primitive)
        a_dots = [coordinates.route_dot(e[0], route, orientation=loop_orientation) for route in routed]
        b_dots = [coordinates.route_dot(e[1], route, orientation=loop_orientation) for route in routed]
        c_dots = [coordinates.route_dot(e[2], route, orientation=loop_orientation) for route in routed]
        delta_by_name = {
            name: Fraction(numerator, denominator)
            for name, _a, _b, _c, numerator, denominator in pilot.DELTA_Q_ORACLE_TERMS
        }
        for monomial, name in zip(PHYSICAL_Q_MONOMIALS, Q_COLUMN_NAMES):
            a_route, b_route, c_route = monomial
            q_term = (
                a_dots[a_route - 1]
                * b_dots[b_route - 1]
                * c_dots[c_route - 1]
                * single
            ).scale(u)
            values[name] = values[name] + q_term
            if name in delta_by_name:
                direct_delta = direct_delta + q_term.scale(delta_by_name[name])
        values["B4_C1_double_contact"] = values["B4_C1_double_contact"] + (
            _trace_c_polynomial(
                coordinates,
                (0,),
                k,
                e,
                routed,
                orientation=loop_orientation,
                u=u,
            )
            * double
        )
        values["B5_K3e1_double_contact"] = values["B5_K3e1_double_contact"] + double.scale(
            u * _dot(k[2], e[0])
        )
        values["B5_K5e1_double_contact"] = values["B5_K5e1_double_contact"] + double.scale(
            u * _dot(k[4], e[0])
        )
    if tuple(values) != CURRENT_FORMULA_COLUMN_NAMES or max(value.degree for value in values.values()) > 5:
        raise Phase4P2ExactQError("exact formula column surface changed")
    return values, direct_delta


def _angle(left: Sequence[int], right: Sequence[int]) -> int:
    return left[0] * right[1] - left[1] * right[0]


def _square(left: Sequence[int], right: Sequence[int]) -> int:
    return -_angle(left, right)


def _outer2(left: Sequence[int], right: Sequence[int]) -> QVector:
    return tuple(Fraction(a * b) for a in left for b in right)  # type: ignore[return-value]


def _exact_chart_point() -> tuple[tuple[QVector, ...], tuple[QVector, ...], dict[str, Any]]:
    forbidden_target_modules = (
        "autobcj_minireplay.all_plus_benchmark",
        "autobcj_minireplay.single_minus_bdk_target",
        "autobcj_minireplay.phase3_h1_h2_bdk_chart_target",
    )
    if any(name in sys.modules for name in forbidden_target_modules):
        raise Phase4P2ExactQError("a Phase-3 target module was imported before chart audit")
    from .phase3_h1_h2_current_formula_rational_function_theorem import (
        _registered_chart_factors,
        _tau,
        build_spinor_chart,
    )
    if any(name in sys.modules for name in forbidden_target_modules):
        raise Phase4P2ExactQError("chart alphabet import opened a Phase-3 target module")

    momenta = tuple(_outer2(left, right) for left, right in zip(CHART_LAMBDAS, CHART_TILDE_LAMBDAS))
    polarizations = []
    angle_denominators = []
    for leg in range(5):
        reference = (leg + 1) % 5
        denominator = _angle(CHART_LAMBDAS[reference], CHART_LAMBDAS[leg])
        if not denominator:
            raise Phase4P2ExactQError("selected all-plus reference denominator vanished")
        angle_denominators.append(denominator)
        polarizations.append(
            _vscale(Fraction(1, denominator), _outer2(CHART_LAMBDAS[reference], CHART_TILDE_LAMBDAS[leg]))
        )
    if _vadd(*momenta) != (Fraction(0),) * 4:
        raise Phase4P2ExactQError("selected chart momenta do not conserve")
    invariants = {
        "s12": int(_dot(momenta[0], momenta[1])),
        "s23": int(_dot(momenta[1], momenta[2])),
        "s34": int(_dot(momenta[2], momenta[3])),
        "s45": int(_dot(momenta[3], momenta[4])),
        "s51": int(_dot(momenta[4], momenta[0])),
    }
    if invariants != EXACT_INVARIANTS:
        raise Phase4P2ExactQError(f"selected exact invariants changed: {invariants}")
    chart = build_spinor_chart()
    live_tau = int(_tau(chart)(*CHART_COORDINATES))
    live_tr5 = int(chart.tr5()(*CHART_COORDINATES))
    live_jacobian = CHART_COORDINATES[2] ** 2 * live_tau
    spinor_tr5 = (
        _angle(CHART_LAMBDAS[0], CHART_LAMBDAS[1])
        * _square(CHART_TILDE_LAMBDAS[1], CHART_TILDE_LAMBDAS[2])
        * _angle(CHART_LAMBDAS[2], CHART_LAMBDAS[3])
        * _square(CHART_TILDE_LAMBDAS[3], CHART_TILDE_LAMBDAS[0])
        - _square(CHART_TILDE_LAMBDAS[0], CHART_TILDE_LAMBDAS[1])
        * _angle(CHART_LAMBDAS[1], CHART_LAMBDAS[2])
        * _square(CHART_TILDE_LAMBDAS[2], CHART_TILDE_LAMBDAS[3])
        * _angle(CHART_LAMBDAS[3], CHART_LAMBDAS[0])
    )
    if (live_tau, live_tr5, live_jacobian, spinor_tr5) != (1292, 9044, 63308, 9044):
        raise Phase4P2ExactQError("selected chart tau/tr5/Jacobian audit changed")
    point_payload = {
        "chart_coordinates": list(CHART_COORDINATES),
        "lambdas": [list(row) for row in CHART_LAMBDAS],
        "tilde_lambdas": [list(row) for row in CHART_TILDE_LAMBDAS],
        "invariants": invariants,
        "tau": live_tau,
        "tr5": live_tr5,
        "Jacobian": live_jacobian,
    }
    live_point_hash = canonical_json_hash(point_payload)
    if live_point_hash != LIVE_EXACT_POINT_PAYLOAD_SHA256:
        raise Phase4P2ExactQError("selected live exact-point payload hash changed")
    factors = _registered_chart_factors()
    factor_records = [
        {"factor": name, "value": int(polynomial(*CHART_COORDINATES))}
        for name, polynomial in factors.items()
    ]
    zero_factors = [record["factor"] for record in factor_records if not record["value"]]
    if (
        len(factor_records) != 21
        or zero_factors
        or factor_records != list(EXPECTED_CHART_FACTOR_RECORDS)
        or canonical_json_hash(factor_records) != LIVE_CHART_FACTOR_RECORDS_SHA256
    ):
        raise Phase4P2ExactQError(
            f"selected chart denominator-factor audit changed: zeros={zero_factors}"
        )
    # The historical digest used a separately preregistered record envelope.
    # The explicit live records below prevent that digest from being treated as
    # a substitute for evaluation.
    audit = {
        "historical_point_design_commitment_only": HISTORICAL_CHART_POINT_DESIGN_SHA256,
        "live_exact_point_payload": point_payload,
        "live_exact_point_payload_sha256": live_point_hash,
        "historical_registered_denominator_record_envelope_sha256": HISTORICAL_CHART_DENOMINATOR_DESIGN_SHA256,
        "chart_scalar_audit": {
            "tau_from_pinned_chart_formula": live_tau,
            "tr5_from_pinned_chart_formula": live_tr5,
            "tr5_from_exact_spinors": spinor_tr5,
            "Jacobian_from_registered_z_squared_times_tau_identity": live_jacobian,
            "all_values_recomputed_live": True,
        },
        "angle_reference_denominators": angle_denominators,
        "all_angle_reference_denominators_nonzero": True,
        "chart_factor_source": "live_registered_phase3_chart_alphabet",
        "chart_factor_source_module_sha256": "c326b7c01b28c663726d7dfddf1e92cb1a0dedf5cdba7193e6f21f5448f397ca",
        "forbidden_target_modules_imported": [],
        "ordered_chart_factor_records": factor_records,
        "ordered_chart_factor_records_sha256": LIVE_CHART_FACTOR_RECORDS_SHA256,
        "chart_factor_evaluation_count": len(factor_records),
        "zero_chart_factors": [],
        "all_21_registered_chart_denominator_factors_nonzero": True,
    }
    return momenta, tuple(polarizations), audit


def _contract_columns(
    columns: Mapping[str, QPolynomial], coefficients: Mapping[str, Fraction]
) -> QPolynomial:
    unknown = set(coefficients) - set(CURRENT_FORMULA_COLUMN_NAMES)
    if unknown or set(columns) != set(CURRENT_FORMULA_COLUMN_NAMES):
        raise Phase4P2ExactQError("exact formula contraction surface changed")
    return _poly_sum(columns[name].scale(coefficients.get(name, Fraction(0))) for name in CURRENT_FORMULA_COLUMN_NAMES)


def _coefficient_map(records: Sequence[Mapping[str, Any]]) -> dict[str, Fraction]:
    values = {
        str(record["name"]): Fraction(int(record["numerator"]), int(record["denominator"]))
        for record in records
    }
    if set(values) != set(CURRENT_FORMULA_COLUMN_NAMES) or len(values) != 72:
        raise Phase4P2ExactQError("exact coefficient record surface changed")
    return values


def _effective_shift(coefficients: Sequence[int], orientation: int) -> tuple[int, ...]:
    return tuple(orientation * int(value) for value in coefficients)


def _equivalent_momentum_coefficients(left: Sequence[int], right: Sequence[int]) -> bool:
    return len({a - b for a, b in zip(left, right)}) == 1


def _loop_denominator_indices(
    cycle: Sequence[Any], loop_map: tuple[int, tuple[int, int, int, int, int]]
) -> tuple[int, ...]:
    orientation, initial = loop_map
    running = list(initial)
    route_shifts = [tuple(running)]
    for tree in cycle[:-1]:
        for label in routing._tree_leaves(tree):
            running[label - 1] += 1
        route_shifts.append(tuple(running))
    prefixes = (
        (0, 0, 0, 0, 0),
        (1, 0, 0, 0, 0),
        (1, 1, 0, 0, 0),
        (1, 1, 1, 0, 0),
        (1, 1, 1, 1, 0),
    )
    indices = []
    for shift in route_shifts:
        effective = _effective_shift(shift, orientation)
        matches = [
            index for index, prefix in enumerate(prefixes)
            if _equivalent_momentum_coefficients(effective, prefix)
        ]
        if len(matches) != 1:
            raise Phase4P2ExactQError("exact loop route left canonical Y family")
        indices.append(matches[0])
    if len(set(indices)) != len(indices):
        raise Phase4P2ExactQError("exact loop denominator map is not injective")
    return tuple(sorted(indices))


_MOMENTUM_LABEL = re.compile(r"k([1-5])")


def _tree_product(graph: Mapping[str, Any], momenta: Sequence[QVector]) -> tuple[Fraction, int, bool]:
    product = Fraction(1)
    count = 0
    has_zero = False
    for propagator in graph["propagators"]:
        if propagator["kind"] != "tree":
            continue
        count += 1
        labels = tuple(int(value) for value in _MOMENTUM_LABEL.findall(propagator["momentum"]))
        if not labels or len(set(labels)) != len(labels):
            raise Phase4P2ExactQError("exact tree momentum parse failed")
        momentum = _vadd(*(momenta[label - 1] for label in labels))
        value = _dot(momentum, momentum)
        if not value:
            has_zero = True
        else:
            product *= value
    return product, count, has_zero


def _add_fraction_map(
    target: dict[Exponent, Fraction], source: Mapping[Exponent, Fraction]
) -> None:
    for exponent, coefficient in source.items():
        value = target.get(exponent, Fraction(0)) + coefficient
        if value:
            target[exponent] = value
        else:
            target.pop(exponent, None)


def _divide_polynomial(
    numerator: QPolynomial,
    denominator_indices: Sequence[int],
    *,
    prefactor: Fraction,
) -> dict[Exponent, Fraction]:
    mask = tuple(1 if index in denominator_indices else 0 for index in range(5))
    output: dict[Exponent, Fraction] = {}
    for powers, coefficient in numerator.terms:
        exponent = tuple(mask[index] - powers[index] for index in range(5))
        # This is the exact normalization relating the unscaled spinor chart
        # coordinates to the stored Phase-4 split-null convention.
        two_power = 5 - sum(exponent)
        normalization = Fraction(2**two_power) if two_power >= 0 else Fraction(1, 2 ** (-two_power))
        value = output.get(exponent, Fraction(0)) + prefactor * normalization * coefficient
        if value:
            output[exponent] = value
        else:
            output.pop(exponent, None)
    return dict(sorted(output.items()))


@dataclass(frozen=True)
class ExactSourceResult:
    weights: Mapping[str, Mapping[Exponent, Fraction]]
    audit: Mapping[str, Any]


def _extract_exact_sources(
    assembly: Mapping[str, Any],
    registry: Mapping[str, Any],
    pair_target: Mapping[str, Any],
    global_projector: Mapping[str, Any],
    *,
    u: int = 1,
) -> ExactSourceResult:
    if u != SELECTED_KEY["u"]:
        raise Phase4P2ExactQError("selected exact-Q endpoint changed")
    momenta, polarizations, chart_audit = _exact_chart_point()
    coordinates = ExactDenominatorCoordinates(momenta)
    static = assembly["payload"]["static_assembly"]
    graph_by_id = {row["graph_id"]: row for row in static["graphs"]}
    registry_by_id = {row["graph_id"]: row for row in registry["graphs"]}
    projector = global_projector["payload"]["graph_origin_projector"]
    actions = {row["graph_id"]: int(row["diagonal_entry"]) for row in projector["diagonal_records"]}
    ring = next(row for row in projector["ring_restrictions"] if row["ring_id"] == SELECTED_KEY["ring_id"])
    channel = next(row for row in static["ring_channels"] if row["ring_id"] == SELECTED_KEY["ring_id"])
    colors = {row["graph_id"]: int(row["color_coefficient"]) for row in channel["contributions"]}
    if len(colors) != 56 or ring["word"] != [1, 2, 3, 4, 5]:
        raise Phase4P2ExactQError("selected exact ring surface changed")
    strict_records = static["coefficient_records"]
    reference_records = pair_target["payload"]["reference_coefficients"]
    strict_coefficients = _coefficient_map(strict_records)
    reference_coefficients = _coefficient_map(reference_records)
    oracle = {
        name: Fraction(numerator, denominator)
        for name, _a, _b, _c, numerator, denominator in pilot.DELTA_Q_ORACLE_TERMS
    }
    observed_difference = {
        name: strict_coefficients[name] - reference_coefficients[name]
        for name in CURRENT_FORMULA_COLUMN_NAMES
        if strict_coefficients[name] != reference_coefficients[name]
    }
    if observed_difference != oracle:
        raise Phase4P2ExactQError("formal strict/B6 coefficient relation changed")

    aggregate: dict[str, dict[Exponent, Fraction]] = {
        "strict": {}, "B6": {}, "direct_delta": {}
    }
    graph_checks = 0
    source_checks = 0
    retained = 0
    killed = 0
    tree_denominator_checks = 0
    cache: dict[
        tuple[tuple[int, ...], tuple[int, tuple[int, int, int, int, int]]],
        dict[str, QPolynomial],
    ] = {}
    graph_records = []
    for graph_id in sorted(colors):
        graph = graph_by_id[graph_id]
        registry_graph = registry_by_id[graph_id]
        action = actions[graph_id]
        rebuilt_color, representations = routing._rebuild_ring_coefficient(
            graph["descendant_master_terms"], tuple(ring["word"])
        )
        if rebuilt_color != colors[graph_id]:
            raise Phase4P2ExactQError("exact color rebuild failed")
        symmetry = Fraction(graph["symmetry_factor"])
        if symmetry != Fraction(1, int(graph["automorphism_order"])):
            raise Phase4P2ExactQError("exact graph symmetry changed")
        routes = routing._route_candidates(registry_graph["canonical_cycle"], tuple(ring["word"]))
        if not routes:
            raise Phase4P2ExactQError("exact natural ring route is absent")
        primary = routes[0]
        tree_product, tree_count, has_zero_tree = _tree_product(graph, momenta)
        if action == 0:
            if registry_graph["topology_family"] != "external_bubble" or not has_zero_tree:
                raise Phase4P2ExactQError("exact projector killed wrong origin")
            killed += 1
            graph_checks += 1
            continue
        if action != 1 or has_zero_tree or not tree_product:
            raise Phase4P2ExactQError("exact retained graph has invalid tree state")
        retained += 1
        tree_denominator_checks += tree_count
        denominator_indices = _loop_denominator_indices(registry_graph["canonical_cycle"], primary)
        graph_polynomials = {
            "strict": QPolynomial.zero(),
            "B6": QPolynomial.zero(),
            "direct_delta": QPolynomial.zero(),
        }
        shift = _vadd(*(
            _vscale(coefficient, momentum)
            for coefficient, momentum in zip(primary[1], momenta)
            if coefficient
        ))
        for descendant in graph["descendant_master_terms"]:
            descendant_word = tuple(int(value) for value in descendant["word"])
            cache_key = (descendant_word, primary)
            if cache_key not in cache:
                word_momenta = tuple(momenta[label - 1] for label in descendant_word)
                word_polarizations = tuple(polarizations[label - 1] for label in descendant_word)
                columns, direct_delta = _master_polynomials(
                    coordinates,
                    word_momenta,
                    word_polarizations,
                    loop_shift=shift,
                    loop_orientation=primary[0],
                    u=u,
                )
                cache[cache_key] = {
                    "strict": _contract_columns(columns, strict_coefficients),
                    "B6": _contract_columns(columns, reference_coefficients),
                    "direct_delta": direct_delta,
                }
            cached_routes = cache[cache_key]
            coefficient = int(descendant["coefficient"])
            for route in graph_polynomials:
                graph_polynomials[route] = graph_polynomials[route] + cached_routes[route].scale(coefficient)
        if graph_polynomials["strict"] - graph_polynomials["B6"] != graph_polynomials["direct_delta"]:
            raise Phase4P2ExactQError("exact per-graph polynomial identity failed")
        prefactor = Fraction(colors[graph_id]) * symmetry / tree_product
        sources = {
            route: _divide_polynomial(polynomial, denominator_indices, prefactor=prefactor)
            for route, polynomial in graph_polynomials.items()
        }
        for exponent in set().union(*(set(values) for values in sources.values())):
            if sources["strict"].get(exponent, Fraction(0)) - sources["B6"].get(exponent, Fraction(0)) != sources["direct_delta"].get(exponent, Fraction(0)):
                raise Phase4P2ExactQError("exact per-graph source identity failed")
            source_checks += 1
        for route, source in sources.items():
            _add_fraction_map(aggregate[route], source)
        graph_records.append(
            {
                "graph_id": graph_id,
                "descendant_representation_count": representations,
                "tree_count": tree_count,
                "denominator_indices": list(denominator_indices),
                "source_counts": {route: len(source) for route, source in sources.items()},
                "strict_minus_B6_equals_direct_delta": True,
            }
        )
        graph_checks += 1
    if (retained, killed, graph_checks) != (31, 25, 56):
        raise Phase4P2ExactQError("exact graph accounting changed")
    union = set().union(*(set(source) for source in aggregate.values()))
    for exponent in union:
        if aggregate["strict"].get(exponent, Fraction(0)) - aggregate["B6"].get(exponent, Fraction(0)) != aggregate["direct_delta"].get(exponent, Fraction(0)):
            raise Phase4P2ExactQError("exact aggregate source identity failed")
    return ExactSourceResult(
        {route: dict(sorted(values.items())) for route, values in aggregate.items()},
        {
            **chart_audit,
            "u": u,
            "D_spin": u + 2,
            "trace_empty_value": u,
            "Q_contact_scale_u": u,
            "B5_contact_scale_u": u,
            "H1_H2_StreamingGraphExtractor_used": False,
            "H1_H2_MasterPolynomialCache_used": False,
            "retained_graph_count": retained,
            "projected_external_graph_count": killed,
            "projected_graph_check_count": graph_checks,
            "per_graph_source_identity_check_count": source_checks,
            "tree_denominator_check_count": tree_denominator_checks,
            "master_polynomial_cache_entry_count": len(cache),
            "graph_records_sha256": canonical_json_hash(graph_records),
            "exact_support_count": len(union),
            "exact_support_sha256": canonical_json_hash([list(row) for row in sorted(union)]),
            "all_exact_source_identities_strict_minus_B6_equals_direct_delta": True,
        },
    )


def _fraction_mod(value: Fraction, prime: int) -> int:
    denominator = value.denominator % prime
    if not denominator:
        raise Phase4P2ExactQError("exact rational denominator hit the good prime")
    return value.numerator % prime * pow(denominator, -1, prime) % prime


def _good_prime_point(prime: int = GF_PRIME) -> Any:
    from .helicity_kinematics import (
        SpinorPoint,
        canonical_modular_square_root,
        mandelstam,
    )

    point = SpinorPoint(
        prime=prime,
        square_root_two=canonical_modular_square_root(2, prime),
        imaginary_unit=canonical_modular_square_root(-1, prime),
        seed=0,
        attempt=1,
        parity_sheet="positive",
        lambdas=tuple(tuple(value % prime for value in row) for row in CHART_LAMBDAS),
        tilde_lambdas=tuple(
            tuple(value % prime for value in row) for row in CHART_TILDE_LAMBDAS
        ),
    )
    observed = {
        "s12": mandelstam(point, 0, 1),
        "s23": mandelstam(point, 1, 2),
        "s34": mandelstam(point, 2, 3),
        "s45": mandelstam(point, 3, 4),
        "s51": mandelstam(point, 4, 0),
    }
    if observed != {name: value % prime for name, value in EXACT_INVARIANTS.items()}:
        raise Phase4P2ExactQError("good-prime chart invariants changed")
    return point


def _good_prime_cross_check(
    exact: ExactSourceResult,
    inventory: Sequence[Exponent],
    assembly: Mapping[str, Any],
    registry: Mapping[str, Any],
    pair_target: Mapping[str, Any],
    global_projector: Mapping[str, Any],
) -> dict[str, Any]:
    if len(inventory) != 522 or canonical_json_hash([list(row) for row in inventory]) != INVENTORY_SHA256:
        raise Phase4P2ExactQError("good-prime cross-check inventory changed")
    static = assembly["payload"]["static_assembly"]
    graph_by_id = {row["graph_id"]: row for row in static["graphs"]}
    registry_by_id = {row["graph_id"]: row for row in registry["graphs"]}
    projector = global_projector["payload"]["graph_origin_projector"]
    actions = {row["graph_id"]: int(row["diagonal_entry"]) for row in projector["diagonal_records"]}
    ring = next(row for row in projector["ring_restrictions"] if row["ring_id"] == SELECTED_KEY["ring_id"])
    strict_records = static["coefficient_records"]
    reference_records = pair_target["payload"]["reference_coefficients"]
    old_context = pilot._PROFILE_CONTEXT
    if old_context is not None:
        raise Phase4P2ExactQError("Phase-4 GF route context was already active")
    pilot._PROFILE_CONTEXT = {
        "graph_by_id": graph_by_id,
        "registry_by_id": registry_by_id,
        "projector_actions": actions,
        "ring_channels": {row["ring_id"]: row for row in static["ring_channels"]},
        "strict_records": strict_records,
        "reference_records": reference_records,
    }
    try:
        endpoint = pilot._ring_endpoint(
            _good_prime_point(),
            int(SELECTED_KEY["u"]),
            ring,
            run_negative_controls=False,
        )
    finally:
        pilot._PROFILE_CONTEXT = None
    if (
        endpoint["ring_id"] != SELECTED_KEY["ring_id"]
        or endpoint["u"] != SELECTED_KEY["u"]
        or endpoint["formal_D_spin"] != SELECTED_KEY["D_spin"]
    ):
        raise Phase4P2ExactQError("Phase-4 GF E1 route key changed")
    inventory_set = set(inventory)
    checks = 0
    records = []
    good_point = _good_prime_point()
    exact_Q_to_raw_GF_scale = pow(good_point.square_root_two, -5, GF_PRIME)
    raw_GF_to_exact_Q_scale = pow(good_point.square_root_two, 5, GF_PRIME)
    for route in ("strict", "B6", "direct_delta"):
        if not set(exact.weights[route]) <= inventory_set:
            escaped = sorted(set(exact.weights[route]) - inventory_set)
            raise Phase4P2ExactQError(f"exact {route} support escaped 522: {escaped[:1]}")
        if not set(endpoint["aggregate_maps"][route]) <= inventory_set:
            raise Phase4P2ExactQError(f"GF {route} support escaped 522")
        route_values = []
        for source_ordinal, indices in enumerate(inventory):
            exact_mod = _fraction_mod(exact.weights[route].get(indices, Fraction(0)), GF_PRIME)
            raw_gf_value = int(endpoint["aggregate_maps"][route].get(indices, 0)) % GF_PRIME
            gf_value = raw_gf_value * raw_GF_to_exact_Q_scale % GF_PRIME
            if exact_mod != gf_value:
                raise Phase4P2ExactQError(
                    f"exact/GF E1 source mismatch: {route}/{source_ordinal}/{indices}: "
                    f"exact={exact_mod}, normalized_GF={gf_value}, raw_GF={raw_gf_value}"
                )
            checks += 1
            route_values.append(exact_mod)
        records.append(
            {
                "route": route,
                "vector_sha256": canonical_json_hash(route_values),
                "nonzero_count": sum(bool(value) for value in route_values),
            }
        )
    if checks != 1_566:
        raise Phase4P2ExactQError("exact/GF E1 cross-check count changed")
    return {
        "good_prime": GF_PRIME,
        "good_prime_chart_coordinates": list(CHART_COORDINATES),
        "good_prime_invariants": {
            name: value % GF_PRIME for name, value in EXACT_INVARIANTS.items()
        },
        "source_coupling_normalization": {
            "unscaled_spinor_exact_Q_source_factor": "2^(5-sum(a1_to_a5))",
            "exact_Q_to_raw_GF_global_scale": "sqrt(2)^(-5)",
            "exact_Q_to_raw_GF_scale_mod_prime": exact_Q_to_raw_GF_scale,
            "raw_GF_to_exact_Q_scale_mod_prime": raw_GF_to_exact_Q_scale,
            "normalization_applied_before_every_source_comparison": True,
        },
        "existing_phase4_GF_E1_path_used_as_cross_check_only": True,
        "cross_check_route_order": ["strict", "B6", "direct_delta"],
        "per_source_cross_check_count": checks,
        "all_1566_exact_source_weights_match_existing_phase4_GF_E1_after_frozen_global_normalization": True,
        "route_records": records,
        "route_records_sha256": canonical_json_hash(records),
        "GF_endpoint_aggregate_map_sha256s": endpoint["aggregate_map_sha256s"],
        "H1_H2_extractor_used": False,
    }


_D = sp.Symbol("d")


def _qd_expr_payload(expression: sp.Expr) -> dict[str, Any]:
    value = sp.cancel(expression)
    numerator, denominator = sp.fraction(value)
    try:
        numerator_poly = sp.Poly(sp.expand(numerator), _D, domain="QQ")
        denominator_poly = sp.Poly(sp.expand(denominator), _D, domain="QQ")
    except Exception as exc:
        raise Phase4P2ExactQError("selected coefficient is not in Q(d)") from exc
    if denominator_poly.is_zero:
        raise Phase4P2ExactQError("selected Q(d) coefficient has zero denominator")
    if numerator_poly.is_zero:
        return {
            "field": "Q(d)",
            "numerator_coefficients_low_to_high": ["0"],
            "denominator_coefficients_low_to_high": ["1"],
            "canonical_expression": "0",
            "is_zero": True,
        }
    scale = denominator_poly.LC()
    numerator_poly = sp.Poly(numerator_poly.as_expr() / scale, _D, domain="QQ")
    denominator_poly = sp.Poly(denominator_poly.as_expr() / scale, _D, domain="QQ")

    def low(poly: sp.Poly) -> list[str]:
        return [
            _fraction_text(Fraction(int(sp.Rational(poly.nth(power)).p), int(sp.Rational(poly.nth(power)).q)))
            for power in range(poly.degree() + 1)
        ]

    numerator_text = sp.sstr(sp.expand(numerator_poly.as_expr()), order="lex")
    denominator_text = sp.sstr(sp.expand(denominator_poly.as_expr()), order="lex")
    canonical = numerator_text if denominator_text == "1" else f"({numerator_text})/({denominator_text})"
    return {
        "field": "Q(d)",
        "numerator_coefficients_low_to_high": low(numerator_poly),
        "denominator_coefficients_low_to_high": low(denominator_poly),
        "canonical_expression": canonical,
        "is_zero": False,
    }


def _specialize_selected_master(
    table_rows: Sequence[Mapping[str, Any]], inventory: Sequence[Exponent]
) -> tuple[list[sp.Expr], dict[str, Any]]:
    if len(table_rows) != 522 or len(inventory) != 522:
        raise Phase4P2ExactQError("selected exact Kira table shape changed")
    substitutions = {
        symbolic.SYMBOL_BY_NAME[name]: value for name, value in EXACT_INVARIANTS.items()
    }
    values = []
    support_records = []
    denominator_checks = 0
    for source_ordinal, (row, indices) in enumerate(zip(table_rows, inventory)):
        if int(row["source_ordinal"]) != source_ordinal or tuple(row["indices"]) != indices:
            raise Phase4P2ExactQError("selected exact Kira/inventory order changed")
        terms = [
            term for term in row["shifted_terms"]
            if term["target_master"] == SELECTED_KEY["master_id"]
        ]
        if len(terms) > 1:
            raise Phase4P2ExactQError("selected exact Kira row repeats master")
        if not terms:
            values.append(sp.Integer(0))
            continue
        canonical = symbolic._serialized_canonical_rational(
            terms[0]["coefficient"]["canonical_expression"]
        )
        specialized = sp.cancel(canonical.as_expr().subs(substitutions))
        numerator, denominator = sp.fraction(specialized)
        if sp.Poly(sp.expand(denominator), _D, domain="QQ").is_zero:
            raise Phase4P2ExactQError("selected exact Kira denominator vanished")
        denominator_checks += 1
        values.append(specialized)
        support_records.append(
            {
                "source_ordinal": source_ordinal,
                "indices": list(indices),
                "coefficient": _qd_expr_payload(specialized),
            }
        )
    if denominator_checks != 6:
        raise Phase4P2ExactQError("B4_hat1 exact Kira support changed")
    return values, {
        "selected_master_id": SELECTED_KEY["master_id"],
        "selected_master_nonzero_table_row_count": denominator_checks,
        "selected_master_table_support_ordinals": [row["source_ordinal"] for row in support_records],
        "selected_master_table_support_records_sha256": canonical_json_hash(support_records),
        "exact_Kira_denominator_polynomial_check_count": denominator_checks,
        "all_exact_Kira_denominator_polynomials_nonzero": True,
        "invariant_substitution": dict(EXACT_INVARIANTS),
        "dimension_symbol_d_retained": True,
    }


def _selected_contributions(
    exact: ExactSourceResult,
    table_rows: Sequence[Mapping[str, Any]],
    inventory: Sequence[Exponent],
    good_prime_audit: Mapping[str, Any],
) -> tuple[dict[str, Any], str, dict[str, Any]]:
    table, table_audit = _specialize_selected_master(table_rows, inventory)
    route_sums: dict[str, sp.Expr] = {}
    route_contributions: dict[str, list[sp.Expr]] = {}
    nonzero_records = []
    identity_checks = 0
    for route in ("strict", "B6", "direct_delta"):
        contributions = [
            sp.cancel(
                sp.Rational(
                    exact.weights[route].get(indices, Fraction(0)).numerator,
                    exact.weights[route].get(indices, Fraction(0)).denominator,
                )
                * table[source_ordinal]
            )
            for source_ordinal, indices in enumerate(inventory)
        ]
        route_contributions[route] = contributions
        route_sums[route] = sp.cancel(sum(contributions, sp.Integer(0)))
    for source_ordinal, indices in enumerate(inventory):
        strict = route_contributions["strict"][source_ordinal]
        b6 = route_contributions["B6"][source_ordinal]
        delta = route_contributions["direct_delta"][source_ordinal]
        if sp.cancel(strict - b6 - delta) != 0:
            raise Phase4P2ExactQError("selected exact per-source contribution identity failed")
        identity_checks += 1
        if strict != 0 or b6 != 0 or delta != 0:
            nonzero_records.append(
                {
                    "source_ordinal": source_ordinal,
                    "indices": list(indices),
                    "strict_source_weight": _fraction_payload(exact.weights["strict"].get(indices, Fraction(0))),
                    "B6_source_weight": _fraction_payload(exact.weights["B6"].get(indices, Fraction(0))),
                    "direct_delta_source_weight": _fraction_payload(exact.weights["direct_delta"].get(indices, Fraction(0))),
                    "Kira_B4_hat1_coefficient": _qd_expr_payload(table[source_ordinal]),
                    "strict_contribution": _qd_expr_payload(strict),
                    "B6_contribution": _qd_expr_payload(b6),
                    "direct_delta_contribution": _qd_expr_payload(delta),
                    "strict_minus_B6_equals_direct_delta": True,
                }
            )
    if identity_checks != 522 or sp.cancel(
        route_sums["strict"] - route_sums["B6"] - route_sums["direct_delta"]
    ) != 0:
        raise Phase4P2ExactQError("selected exact summed contribution identity failed")
    coefficients = {route: _qd_expr_payload(value) for route, value in route_sums.items()}
    table_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": "PHASE4_P2_EXACT_Q_THREE_ROUTE_SELECTED_CONTRIBUTIONS_VERIFIED",
        "selected_key": dict(SELECTED_KEY),
        "field": "Q(d)",
        "chart_coordinates": list(CHART_COORDINATES),
        "exact_invariants": dict(EXACT_INVARIANTS),
        "ordered_inventory_count": 522,
        "ordered_inventory_sha256": INVENTORY_SHA256,
        "route_order": ["strict", "B6", "direct_delta"],
        "per_source_identity_check_count": identity_checks,
        "all_522_selected_contribution_identities_strict_minus_B6_equals_direct_delta": True,
        "nonzero_contribution_records": nonzero_records,
        "nonzero_contribution_records_sha256": canonical_json_hash(nonzero_records),
        "nonzero_contribution_source_count": len(nonzero_records),
        "selected_coefficients": coefficients,
        "selected_coefficients_sha256": canonical_json_hash(coefficients),
        "summed_identity_strict_minus_B6_equals_direct_delta": True,
        "source_extraction_audit": dict(exact.audit),
        "good_prime_cross_check": dict(good_prime_audit),
        "Kira_specialization_audit": table_audit,
        "MI_evaluated": False,
        "P0": False,
        "P1": False,
        "P2": False,
    }
    direct_nonzero = not bool(coefficients["direct_delta"]["is_zero"])
    if direct_nonzero:
        decision_type = WITNESS_TYPE
        decision = {
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": WITNESS_STATUS,
            "selected_key": dict(SELECTED_KEY),
            "chart_coordinates": list(CHART_COORDINATES),
            "exact_invariants": dict(EXACT_INVARIANTS),
            "strict_coefficient": coefficients["strict"],
            "B6_coefficient": coefficients["B6"],
            "direct_delta_coefficient": coefficients["direct_delta"],
            "strict_minus_B6_equals_direct_delta": True,
            "canonical_direct_delta_numerator_nonzero": True,
            "same_version_next_witness_or_point_forbidden": True,
            "MI_evaluated": False,
            "P0": False,
            "P1": False,
            "P2": True,
        }
    else:
        decision_type = BLOCKER_TYPE
        decision = {
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": BLOCKER_STATUS,
            "selected_key": dict(SELECTED_KEY),
            "chart_coordinates": list(CHART_COORDINATES),
            "direct_delta_coefficient": coefficients["direct_delta"],
            "required_next_action": "superseding_preregistered_point_selection_stage",
            "same_version_next_witness_or_point_forbidden": True,
            "MI_evaluated": False,
            "P0": False,
            "P1": False,
            "P2": False,
        }
    return table_payload, decision_type, decision


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    try:
        parsed = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise Phase4P2ExactQError(f"cannot load exact-Q StageSpec: {exc}") from exc
    if not isinstance(parsed, Mapping):
        raise Phase4P2ExactQError("exact-Q StageSpec must be an object")
    return json.loads(json.dumps(dict(parsed)))


def stage_spec_hash(spec: Mapping[str, Any]) -> str:
    scientific = json.loads(canonical_json_bytes(dict(spec)).decode("utf-8"))
    scientific.pop("source_pins", None)
    scientific.pop("execution_gate", None)
    return canonical_json_hash(scientific)


def validate_stage_spec(spec: Mapping[str, Any], *, allow_draft: bool = False) -> None:
    _exact(
        spec,
        {
            "schema_version", "stage_id", "scope", "GF_upstream",
            "direct_formal_inputs", "selected_key", "exact_point",
            "graph_core", "exact_reconstruction", "good_prime_cross_check",
            "artifact_plan", "claim_boundary", "source_pins", "execution_gate",
        },
        "exact-Q StageSpec",
    )
    if (
        spec.get("schema_version") != 1
        or spec.get("stage_id") != STAGE_ID
        or spec.get("scope") != "selected_GF_witness_exact_Qd_three_route_source_contribution_only"
    ):
        raise Phase4P2ExactQError("exact-Q StageSpec identity changed")
    gf = spec["GF_upstream"]
    if (
        gf.get("spec_path") != "specs/phase4_p2_gf_first_decision_5pt.yaml"
        or gf.get("spec_raw_sha256") != "98a3276263980029adc28e9286b4d63d84c54e1e182f12ffed9ff7672392c450"
        or gf.get("spec_scientific_sha256") != "5e10d14fb5d2ae99205d4d1bea905ffc758388729d5fe36c3cc52ac3e89f0f7d"
        or gf.get("formal_root") != "artifacts/phase4-p2-gf-first-decision"
        or [(row["type"], row["sha256"]) for row in gf.get("objects_in_order", [])] != list(GF_OBJECTS)
        or gf.get("public_live_replay_required") is not True
    ):
        raise Phase4P2ExactQError("registered GF upstream binding changed")
    if _sha(ROOT / gf["spec_path"]) != gf["spec_raw_sha256"]:
        raise Phase4P2ExactQError("registered GF StageSpec raw pin changed")
    for prefix in ("module", "cli", "test"):
        if _sha(ROOT / gf[f"{prefix}_path"]) != gf[f"{prefix}_sha256"]:
            raise Phase4P2ExactQError(f"registered GF {prefix} pin changed")
    if spec["selected_key"] != SELECTED_KEY:
        raise Phase4P2ExactQError("selected GF witness key changed")
    point = spec["exact_point"]
    if (
        point.get("chart_coordinates") != list(CHART_COORDINATES)
        or point.get("lambdas") != [list(row) for row in CHART_LAMBDAS]
        or point.get("tilde_lambdas") != [list(row) for row in CHART_TILDE_LAMBDAS]
        or point.get("invariants") != EXACT_INVARIANTS
        or point.get("historical_point_design_commitment_only") != HISTORICAL_CHART_POINT_DESIGN_SHA256
        or point.get("live_exact_point_payload_sha256") != LIVE_EXACT_POINT_PAYLOAD_SHA256
        or point.get("tau") != 1292
        or point.get("tr5") != 9044
        or point.get("Jacobian") != 63308
        or point.get("historical_design_commitment_only") != HISTORICAL_CHART_DENOMINATOR_DESIGN_SHA256
        or point.get("ordered_denominator_factor_records") != list(EXPECTED_CHART_FACTOR_RECORDS)
        or point.get("ordered_denominator_factor_records_sha256") != LIVE_CHART_FACTOR_RECORDS_SHA256
    ):
        raise Phase4P2ExactQError("registered exact chart point changed")
    if (
        point.get("chart_factor_source_module_path")
        != "src/autobcj_minireplay/phase3_h1_h2_current_formula_rational_function_theorem.py"
        or point.get("chart_factor_source_module_sha256")
        != "c326b7c01b28c663726d7dfddf1e92cb1a0dedf5cdba7193e6f21f5448f397ca"
        or _sha(ROOT / point["chart_factor_source_module_path"])
        != point["chart_factor_source_module_sha256"]
    ):
        raise Phase4P2ExactQError("registered chart alphabet source pin changed")
    reconstruction = spec["exact_reconstruction"]
    required_true = {
        "three_routes_recomputed_independently",
        "all_522_sources_retained",
        "per_source_strict_minus_B6_equals_direct_delta_required",
        "summed_strict_minus_B6_equals_direct_delta_required",
        "direct_delta_nonzero_required_for_P2",
        "trace_empty_parameterized_by_u",
        "Q_contact_scale_parameterized_by_u",
        "B5_contact_scale_parameterized_by_u",
        "H1_H2_extractor_and_cache_forbidden",
    }
    if any(reconstruction.get(key) is not True for key in required_true):
        raise Phase4P2ExactQError("exact reconstruction contract weakened")
    cross = spec["good_prime_cross_check"]
    if (
        cross.get("prime") != GF_PRIME
        or cross.get("chart_coordinates") != list(CHART_COORDINATES)
        or cross.get("endpoint_id") != "E1"
        or cross.get("per_source_route_check_count") != 1_566
        or cross.get("existing_phase4_GF_path_is_cross_check_only") is not True
        or cross.get("unscaled_spinor_source_factor") != "2^(5-sum(a1_to_a5))"
        or cross.get("exact_Q_to_raw_GF_global_scale") != "sqrt(2)^(-5)"
        or cross.get("comparison_applies_inverse_global_scale_before_each_source_check") is not True
    ):
        raise Phase4P2ExactQError("good-prime cross-check contract changed")
    direct = spec["direct_formal_inputs"]
    expected_direct = {
        "pair_target": (PAIR_FORMAL_ROOT, PAIR_TARGET),
        "global_projector": (GLOBAL_FORMAL_ROOT, GLOBAL_PROJECTOR),
        "Kira_522_table": (KIRA_FORMAL_ROOT, KIRA_TABLE),
    }
    for name, (root, (artifact_type, digest)) in expected_direct.items():
        record = direct[name]
        if (
            (ROOT / record["formal_root"]).resolve() != root.resolve()
            or record["type"] != artifact_type
            or record["sha256"] != digest
        ):
            raise Phase4P2ExactQError(f"direct formal input changed: {name}")
    plan = spec["artifact_plan"]
    if (
        plan.get("formal_root") != "artifacts/phase4-p2-exact-q-selected-contribution"
        or plan.get("object_order")
        != ["input_freeze", "selected_contribution_table", "decision", "READY", "clean"]
        or plan.get("formal_object_count") != 5
        or plan.get("content_addressed_create_once") is not True
        or plan.get("formal_writes_forbidden_while_DRAFT") is not True
        or plan.get("input_freeze_commits_module_CLI_test_source_pins") is not True
        or plan.get("canonical_source_pin_root_required") is not True
        or plan.get("formal_replay_requires_byte_size_mtime_no_write_identity") is not True
    ):
        raise Phase4P2ExactQError("exact-Q artifact/lineage plan changed")
    pins = spec["source_pins"]
    for prefix in ("module", "cli", "test"):
        expected = pins[f"{prefix}_sha256"]
        if expected == "DRAFT":
            if not allow_draft:
                raise Phase4P2ExactQError(f"exact-Q {prefix} pin remains DRAFT")
        elif _sha(ROOT / pins[f"{prefix}_path"]) != expected:
            raise Phase4P2ExactQError(f"exact-Q {prefix} pin changed")
    gate = spec["execution_gate"]
    if type(gate.get("formal_artifact_write_authorized")) is not bool:
        raise Phase4P2ExactQError("exact-Q formal write gate must be boolean")
    if (
        gate["formal_artifact_write_authorized"]
        and gate.get("no_store_live_proof_registered") is not True
    ):
        raise Phase4P2ExactQError("formal write cannot precede no-store registration")
    registered_keys = (
        "registered_input_sha256",
        "registered_table_sha256",
        "registered_decision_type",
        "registered_decision_sha256",
        "registered_READY_sha256",
        "registered_clean_sha256",
    )
    if gate.get("no_store_live_proof_registered") is not True:
        if not allow_draft:
            raise Phase4P2ExactQError("exact-Q no-store proof remains unregistered")
        if any(gate.get(key) != "DRAFT" for key in registered_keys):
            raise Phase4P2ExactQError("draft exact-Q gate is partially registered")


def _read_formal(root: Path, artifact_type: str, digest: str) -> dict[str, Any]:
    path = root / artifact_type / f"{digest}.json"
    artifact = read_artifact(path, expected_content_hash=digest)
    if verify_artifact(artifact) != digest or artifact["artifact_type"] != artifact_type:
        raise Phase4P2ExactQError("formal artifact type changed")
    return artifact


@dataclass(frozen=True)
class FormalInputs:
    gf: tuple[Mapping[str, Any], ...]
    pair_target: Mapping[str, Any]
    global_projector: Mapping[str, Any]
    Kira_table: Mapping[str, Any]


def _load_formal_inputs() -> FormalInputs:
    gf = tuple(_read_formal(GF_FORMAL_ROOT, artifact_type, digest) for artifact_type, digest in GF_OBJECTS)
    pair_target = _read_formal(PAIR_FORMAL_ROOT, *PAIR_TARGET)
    global_projector = _read_formal(GLOBAL_FORMAL_ROOT, *GLOBAL_PROJECTOR)
    kira_table = _read_formal(KIRA_FORMAL_ROOT, *KIRA_TABLE)
    decision = gf[3]["payload"]
    if (
        decision.get("witness_key") != SELECTED_KEY
        or decision.get("canonical_numerator_polynomial_nonzero") is not True
        or decision.get("P2") is not False
        or decision.get("exact_Q_started") is not False
    ):
        raise Phase4P2ExactQError("registered GF witness selection changed")
    ready = gf[4]["payload"]
    clean = gf[5]["payload"]
    if ready.get("P2") is not False or clean.get("P2") is not False:
        raise Phase4P2ExactQError("GF predecessor crossed P2 boundary")
    return FormalInputs(gf, pair_target, global_projector, kira_table)


def _formal_paths() -> tuple[Path, ...]:
    paths = [GF_FORMAL_ROOT / artifact_type / f"{digest}.json" for artifact_type, digest in GF_OBJECTS]
    gf_spec = yaml.safe_load((ROOT / "specs/phase4_p2_gf_first_decision_5pt.yaml").read_text(encoding="utf-8"))
    for record in gf_spec["formal_upstreams"].values():
        upstream_root = ROOT / record["formal_root"]
        paths.extend(
            upstream_root / row["type"] / f"{row['sha256']}.json"
            for row in record["objects_in_order"]
        )
    unique = tuple(dict.fromkeys(path.resolve() for path in paths))
    if len(unique) != 24:
        raise Phase4P2ExactQError("GF six-root plus transitive 18-object closure changed")
    direct = {
        (PAIR_FORMAL_ROOT / PAIR_TARGET[0] / f"{PAIR_TARGET[1]}.json").resolve(),
        (GLOBAL_FORMAL_ROOT / GLOBAL_PROJECTOR[0] / f"{GLOBAL_PROJECTOR[1]}.json").resolve(),
        (KIRA_FORMAL_ROOT / KIRA_TABLE[0] / f"{KIRA_TABLE[1]}.json").resolve(),
    }
    if not direct <= set(unique):
        raise Phase4P2ExactQError("direct exact-Q inputs escaped GF transitive closure")
    return unique


def _snapshot(paths: Sequence[Path]) -> tuple[tuple[str, int, int, str], ...]:
    output = []
    for path in paths:
        stat = path.stat()
        output.append((str(path), stat.st_size, stat.st_mtime_ns, _sha(path)))
    return tuple(output)


def _start_GF_replay(
    *,
    pair_source_scratch_root: str | Path,
    global_source_scratch_root: str | Path,
    inventory_source_scratch_root: str | Path,
    kira_source_scratch_root: str | Path,
) -> subprocess.Popen[str]:
    command = [
        sys.executable,
        str(ROOT / "scripts/build_phase4_p2_gf_first_decision.py"),
        "--replay-ready",
        GF_OBJECTS[4][1],
        "--pair-source-scratch-root",
        str(pair_source_scratch_root),
        "--global-source-scratch-root",
        str(global_source_scratch_root),
        "--inventory-source-scratch-root",
        str(inventory_source_scratch_root),
        "--kira-source-scratch-root",
        str(kira_source_scratch_root),
    ]
    environment = dict(os.environ)
    environment["PYTHONPATH"] = str(ROOT / "src")
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    return subprocess.Popen(
        command,
        cwd=ROOT,
        env=environment,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )


def _collect_GF_replay(process: subprocess.Popen[str]) -> dict[str, Any]:
    stdout, stderr = process.communicate()
    if process.returncode:
        raise Phase4P2ExactQError(f"registered GF public replay failed: {stderr.strip()}")
    try:
        result = json.loads(stdout)
    except json.JSONDecodeError as exc:
        raise Phase4P2ExactQError("registered GF replay emitted invalid JSON") from exc
    required_true = (
        "ok",
        "all_six_stored_objects_byte_identical",
        "formal_bytes_and_mtimes_unchanged",
    )
    if (
        any(result.get(key) is not True for key in required_true)
        or result.get("READY_sha256") != GF_OBJECTS[4][1]
        or result.get("clean_sha256") != GF_OBJECTS[5][1]
        or result.get("artifact_write_count") != 0
        or result.get("P2") is not False
        or result.get("exact_Q_started") is not False
    ):
        raise Phase4P2ExactQError("registered GF public replay evidence changed")
    return result


def _inventory_and_rows(inputs: FormalInputs) -> tuple[list[Exponent], list[Mapping[str, Any]]]:
    inventory_records = inputs.gf[0]["payload"]["ordered_inventory"]
    inventory = [tuple(int(value) for value in row["indices"]) for row in inventory_records]
    if (
        len(inventory) != 522
        or canonical_json_hash([list(row) for row in inventory]) != INVENTORY_SHA256
        or [int(row["source_ordinal"]) for row in inventory_records] != list(range(522))
    ):
        raise Phase4P2ExactQError("registered GF inventory changed")
    rows = list(inputs.Kira_table["payload"]["rows"])
    if len(rows) != 522:
        raise Phase4P2ExactQError("formal Kira 522 row count changed")
    return inventory, rows


@dataclass(frozen=True)
class ScientificResult:
    input_payload: Mapping[str, Any]
    table_payload: Mapping[str, Any]
    decision_type: str
    decision_payload: Mapping[str, Any]


def _source_pin_records(spec: Mapping[str, Any]) -> list[dict[str, str]]:
    pins = spec["source_pins"]
    records = [
        {
            "source_kind": kind,
            "path": pins[f"{kind}_path"],
            "sha256": pins[f"{kind}_sha256"],
        }
        for kind in ("module", "cli", "test")
    ]
    if any(record["sha256"] == "DRAFT" for record in records):
        raise Phase4P2ExactQError("scientific input cannot commit DRAFT source pins")
    if any(_sha(ROOT / record["path"]) != record["sha256"] for record in records):
        raise Phase4P2ExactQError("scientific source-pin record changed")
    return records


def _compute_science(
    spec: Mapping[str, Any], inputs: FormalInputs, metrics: dict[str, float]
) -> ScientificResult:
    started = time.perf_counter()
    inventory, rows = _inventory_and_rows(inputs)
    assembly_started = time.perf_counter()
    assembly, registry = pilot._live_graph_assembly(
        {"live_lift_and_routing": dict(spec["graph_core"]["live_lift_and_routing"])}
    )
    metrics["live_graph_assembly_seconds"] = time.perf_counter() - assembly_started
    extraction_started = time.perf_counter()
    exact = _extract_exact_sources(
        assembly,
        registry,
        inputs.pair_target,
        inputs.global_projector,
        u=int(SELECTED_KEY["u"]),
    )
    metrics["exact_three_route_source_reconstruction_seconds"] = time.perf_counter() - extraction_started
    cross_started = time.perf_counter()
    cross = _good_prime_cross_check(
        exact,
        inventory,
        assembly,
        registry,
        inputs.pair_target,
        inputs.global_projector,
    )
    metrics["good_prime_per_source_cross_check_seconds"] = time.perf_counter() - cross_started
    reduction_started = time.perf_counter()
    table_payload, decision_type, decision_payload = _selected_contributions(
        exact, rows, inventory, cross
    )
    metrics["exact_Kira_selected_contribution_seconds"] = time.perf_counter() - reduction_started
    source_pin_records = _source_pin_records(spec)
    input_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": "PHASE4_P2_EXACT_Q_SELECTED_INPUTS_FROZEN",
        "GF_formal_root": "artifacts/phase4-p2-gf-first-decision",
        "GF_six_objects_in_order": [
            {"type": artifact_type, "sha256": digest} for artifact_type, digest in GF_OBJECTS
        ],
        "formal_closure_contract": {
            "GF_root_object_count": 6,
            "GF_objects_commit_transitive_upstream_object_count": 18,
            "selected_objects_reopened_by_exact_Q_science": 9,
            "selected_direct_objects_overlapping_transitive_closure": 3,
            "total_unique_formal_closure_object_count": 24,
            "selected_pair_global_Kira_inputs_are_inside_GF_transitive_closure": True,
            "production_no_store_requires_GF_strict_public_replay": True,
        },
        "implementation_source_pin_records": source_pin_records,
        "canonical_implementation_source_pin_root": canonical_json_hash(
            source_pin_records
        ),
        "implementation_source_pin_count": len(source_pin_records),
        "selected_key": dict(SELECTED_KEY),
        "chart_coordinates": list(CHART_COORDINATES),
        "historical_point_design_commitment_only": HISTORICAL_CHART_POINT_DESIGN_SHA256,
        "live_exact_point_payload_sha256": LIVE_EXACT_POINT_PAYLOAD_SHA256,
        "historical_denominator_design_commitment_only": HISTORICAL_CHART_DENOMINATOR_DESIGN_SHA256,
        "exact_invariants": dict(EXACT_INVARIANTS),
        "u_definition": "u=D_spin-2",
        "trace_empty_value": SELECTED_KEY["u"],
        "Q_contact_scale": SELECTED_KEY["u"],
        "B5_contact_scale": SELECTED_KEY["u"],
        "H1_H2_extractor_and_cache_used": False,
        "ordered_inventory_count": 522,
        "ordered_inventory_sha256": INVENTORY_SHA256,
        "MI_evaluated": False,
        "P0": False,
        "P1": False,
        "P2": False,
    }
    metrics["science_total_seconds"] = time.perf_counter() - started
    return ScientificResult(input_payload, table_payload, decision_type, decision_payload)


def _make_artifacts(spec: Mapping[str, Any], science: ScientificResult) -> tuple[dict[str, Any], ...]:
    spec_hash = stage_spec_hash(spec)
    input_artifact = make_artifact(
        artifact_type=INPUT_TYPE,
        spec_hash=spec_hash,
        payload=science.input_payload,
        upstream_hashes=[digest for _kind, digest in GF_OBJECTS],
    )
    table_artifact = make_artifact(
        artifact_type=TABLE_TYPE,
        spec_hash=spec_hash,
        payload=science.table_payload,
        upstream_hashes=[input_artifact["content_hash"]],
    )
    decision_artifact = make_artifact(
        artifact_type=science.decision_type,
        spec_hash=spec_hash,
        payload=science.decision_payload,
        upstream_hashes=[table_artifact["content_hash"], GF_OBJECTS[3][1]],
    )
    ready_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": READY_STATUS,
        "selected_key": dict(SELECTED_KEY),
        "decision_type": science.decision_type,
        "decision_sha256": decision_artifact["content_hash"],
        "exact_Q_selected_contribution_complete": True,
        "strict_minus_B6_equals_direct_delta": True,
        "direct_delta_nonzero": science.decision_type == WITNESS_TYPE,
        "MI_evaluated": False,
        "P0": False,
        "P1": False,
        "P2": science.decision_type == WITNESS_TYPE,
    }
    ready_artifact = make_artifact(
        artifact_type=READY_TYPE,
        spec_hash=spec_hash,
        payload=ready_payload,
        upstream_hashes=[input_artifact["content_hash"], table_artifact["content_hash"], decision_artifact["content_hash"]],
    )
    clean_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": READY_STATUS,
        "READY_sha256": ready_artifact["content_hash"],
        "selected_exact_Q_recomputation_required_on_replay": True,
        "artifact_write_count": 0,
        "formal_CAS_written": False,
        "P2": science.decision_type == WITNESS_TYPE,
    }
    clean_artifact = make_artifact(
        artifact_type=CLEAN_TYPE,
        spec_hash=spec_hash,
        payload=clean_payload,
        upstream_hashes=[ready_artifact["content_hash"]],
    )
    return input_artifact, table_artifact, decision_artifact, ready_artifact, clean_artifact


def _gate_matches(gate: Mapping[str, Any], artifacts: Sequence[Mapping[str, Any]]) -> bool:
    return (
        gate.get("registered_input_sha256") == artifacts[0]["content_hash"]
        and gate.get("registered_table_sha256") == artifacts[1]["content_hash"]
        and gate.get("registered_decision_type") == artifacts[2]["artifact_type"]
        and gate.get("registered_decision_sha256") == artifacts[2]["content_hash"]
        and gate.get("registered_READY_sha256") == artifacts[3]["content_hash"]
        and gate.get("registered_clean_sha256") == artifacts[4]["content_hash"]
    )


def _closure_proof(paths: Sequence[Path]) -> dict[str, Any]:
    return {
        "GF_formal_root_object_count": 6,
        "GF_transitive_formal_upstream_object_count": 18,
        "selected_objects_reopened_directly_by_exact_Q_science": 9,
        "selected_direct_objects_overlapping_transitive_closure": 3,
        "total_unique_formal_closure_object_count": 24,
        "full_closure_snapshot_object_count": len(paths),
        "selected_direct_pair_global_Kira_object_count": 3,
        "selected_direct_objects_are_members_of_GF_transitive_closure": True,
        "GF_public_replay_reverified_all_four_transitive_upstreams": True,
        "all_24_formal_closure_bytes_sizes_and_mtimes_unchanged": True,
    }


def _compute_with_live_replay(
    spec: Mapping[str, Any],
    *,
    pair_source_scratch_root: str | Path,
    global_source_scratch_root: str | Path,
    inventory_source_scratch_root: str | Path,
    kira_source_scratch_root: str | Path,
) -> tuple[
    tuple[dict[str, Any], ...],
    dict[str, Any],
    dict[str, float],
    dict[str, Any],
]:
    paths = _formal_paths()
    before = _snapshot(paths)
    inputs = _load_formal_inputs()
    replay = _start_GF_replay(
        pair_source_scratch_root=pair_source_scratch_root,
        global_source_scratch_root=global_source_scratch_root,
        inventory_source_scratch_root=inventory_source_scratch_root,
        kira_source_scratch_root=kira_source_scratch_root,
    )
    metrics: dict[str, float] = {}
    wall_started = time.perf_counter()
    try:
        science = _compute_science(spec, inputs, metrics)
        artifacts = _make_artifacts(spec, science)
        replay_result = _collect_GF_replay(replay)
    except Exception:
        if replay.poll() is None:
            replay.terminate()
            replay.wait(timeout=10)
        raise
    metrics["GF_public_replay_and_exact_science_wall_seconds"] = time.perf_counter() - wall_started
    if _snapshot(paths) != before:
        raise Phase4P2ExactQError("exact-Q computation modified formal input bytes, sizes, or mtimes")
    return artifacts, replay_result, metrics, _closure_proof(paths)


def build_no_store(
    *,
    pair_source_scratch_root: str | Path,
    global_source_scratch_root: str | Path,
    inventory_source_scratch_root: str | Path,
    kira_source_scratch_root: str | Path,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    allow_draft: bool = False,
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    validate_stage_spec(spec, allow_draft=allow_draft)
    artifacts, replay_result, metrics, closure_proof = _compute_with_live_replay(
        spec,
        pair_source_scratch_root=pair_source_scratch_root,
        global_source_scratch_root=global_source_scratch_root,
        inventory_source_scratch_root=inventory_source_scratch_root,
        kira_source_scratch_root=kira_source_scratch_root,
    )
    if any((DEFAULT_OUTPUT_ROOT / artifact["artifact_type"] / f"{artifact['content_hash']}.json").exists() for artifact in artifacts):
        raise Phase4P2ExactQError("draft exact-Q formal output unexpectedly exists")
    gate = spec["execution_gate"]
    if gate["no_store_live_proof_registered"] and not _gate_matches(gate, artifacts):
        raise Phase4P2ExactQError("registered exact-Q five-root gate changed")
    return {
        "ok": True,
        "status": READY_STATUS,
        "mode": "PHASE4_P2_EXACT_Q_SELECTED_CONTRIBUTION_NO_STORE",
        "stage_spec_sha256": stage_spec_hash(spec),
        "input_sha256": artifacts[0]["content_hash"],
        "table_sha256": artifacts[1]["content_hash"],
        "decision_type": artifacts[2]["artifact_type"],
        "decision_sha256": artifacts[2]["content_hash"],
        "decision_status": artifacts[2]["payload"]["status"],
        "READY_sha256": artifacts[3]["content_hash"],
        "clean_sha256": artifacts[4]["content_hash"],
        "selected_key": dict(SELECTED_KEY),
        "direct_delta_coefficient": artifacts[2]["payload"]["direct_delta_coefficient"],
        "GF_public_replay": replay_result,
        "formal_closure_proof": closure_proof,
        "selected_formal_object_count_reopened_by_science": 9,
        "full_formal_closure_object_count_verified": 24,
        "formal_input_bytes_and_mtimes_unchanged": True,
        "artifact_write_count": 0,
        "formal_CAS_written": False,
        "operational_metrics_seconds": {
            key: round(value, 6) for key, value in sorted(metrics.items())
        },
        "MI_evaluated": False,
        "P0": False,
        "P1": False,
        "P2": artifacts[2]["artifact_type"] == WITNESS_TYPE,
    }


def _artifact_bytes(artifact: Mapping[str, Any]) -> bytes:
    verify_artifact(artifact)
    return (
        json.dumps(
            dict(artifact),
            ensure_ascii=False,
            allow_nan=False,
            indent=2,
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def _create_once(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(
        prefix=f".{path.stem}.", suffix=".tmp", dir=path.parent
    )
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(temporary, path)
        except FileExistsError:
            if path.read_bytes() != data:
                raise Phase4P2ExactQError(f"create-once conflict at {path}")
    finally:
        temporary.unlink(missing_ok=True)


def _formal_output_paths(
    root: Path, gate: Mapping[str, Any]
) -> tuple[Path, ...]:
    rows = (
        (INPUT_TYPE, gate["registered_input_sha256"]),
        (TABLE_TYPE, gate["registered_table_sha256"]),
        (gate["registered_decision_type"], gate["registered_decision_sha256"]),
        (READY_TYPE, gate["registered_READY_sha256"]),
        (CLEAN_TYPE, gate["registered_clean_sha256"]),
    )
    return tuple(root / artifact_type / f"{digest}.json" for artifact_type, digest in rows)


def _formal_output_snapshot(
    root: Path, paths: Sequence[Path]
) -> tuple[tuple[str, int, int, str], ...]:
    actual = sorted(path for path in root.rglob("*") if path.is_file())
    if actual != sorted(paths):
        raise Phase4P2ExactQError("formal exact-Q successor inventory changed")
    records = []
    for path in paths:
        stat = path.stat()
        records.append(
            (str(path.relative_to(root)), stat.st_size, stat.st_mtime_ns, _sha(path))
        )
    return tuple(records)


def build_formal(
    *,
    pair_source_scratch_root: str | Path,
    global_source_scratch_root: str | Path,
    inventory_source_scratch_root: str | Path,
    kira_source_scratch_root: str | Path,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    authorize_formal_cas: bool = False,
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    validate_stage_spec(spec, allow_draft=True)
    gate = spec["execution_gate"]
    root = Path(output_root).resolve(strict=False)
    if root != DEFAULT_OUTPUT_ROOT.resolve(strict=False):
        raise Phase4P2ExactQError("formal exact-Q root changed")
    if gate["no_store_live_proof_registered"] is not True:
        raise FormalWriteForbidden("exact-Q no-store roots are not registered")
    if gate["formal_artifact_write_authorized"] is not True:
        raise FormalWriteForbidden("exact-Q formal write is not StageSpec-authorized")
    if not authorize_formal_cas:
        raise FormalWriteForbidden("exact-Q formal CAS requires explicit authorization")
    artifacts, _replay, metrics, _closure = _compute_with_live_replay(
        spec,
        pair_source_scratch_root=pair_source_scratch_root,
        global_source_scratch_root=global_source_scratch_root,
        inventory_source_scratch_root=inventory_source_scratch_root,
        kira_source_scratch_root=kira_source_scratch_root,
    )
    if not _gate_matches(gate, artifacts):
        raise Phase4P2ExactQError("live exact-Q roots changed before formal build")
    paths = _formal_output_paths(root, gate)
    actual = sorted(path for path in root.rglob("*") if path.is_file()) if root.exists() else []
    if actual not in [sorted(paths[:count]) for count in range(6)]:
        raise Phase4P2ExactQError("formal exact-Q root is not a root-last prefix")
    for path, artifact in zip(paths, artifacts):
        _create_once(path, _artifact_bytes(artifact))
        if path.read_bytes() != _artifact_bytes(artifact):
            raise Phase4P2ExactQError("formal exact-Q readback changed")
    _formal_output_snapshot(root, paths)
    mtimes = [path.stat().st_mtime_ns for path in paths]
    if not all(left < right for left, right in zip(mtimes, mtimes[1:])):
        raise Phase4P2ExactQError("formal exact-Q root-last mtime order changed")
    return {
        "ok": True,
        "status": READY_STATUS,
        "mode": "BUILD_ROOT_LAST_5_OBJECT_EXACT_Q_SELECTED_CONTRIBUTION",
        "artifact_root": str(root),
        "artifact_count": 5,
        "input_sha256": artifacts[0]["content_hash"],
        "table_sha256": artifacts[1]["content_hash"],
        "decision_type": artifacts[2]["artifact_type"],
        "decision_sha256": artifacts[2]["content_hash"],
        "READY_sha256": artifacts[3]["content_hash"],
        "clean_sha256": artifacts[4]["content_hash"],
        "root_last_order_verified": True,
        "operational_metrics_seconds": {
            key: round(value, 6) for key, value in sorted(metrics.items())
        },
    }


def replay_formal(
    ready_sha256: str,
    *,
    pair_source_scratch_root: str | Path,
    global_source_scratch_root: str | Path,
    inventory_source_scratch_root: str | Path,
    kira_source_scratch_root: str | Path,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    validate_stage_spec(spec, allow_draft=True)
    gate = spec["execution_gate"]
    if gate["no_store_live_proof_registered"] is not True:
        raise FormalWriteForbidden("exact-Q no-store roots are not registered")
    if ready_sha256 != gate["registered_READY_sha256"]:
        raise FormalWriteForbidden("exact-Q READY is not registered")
    root = Path(output_root).resolve(strict=True)
    if root != DEFAULT_OUTPUT_ROOT.resolve(strict=True):
        raise Phase4P2ExactQError("formal exact-Q replay root changed")
    paths = _formal_output_paths(root, gate)
    before = _formal_output_snapshot(root, paths)
    artifacts, _replay, metrics, _closure = _compute_with_live_replay(
        spec,
        pair_source_scratch_root=pair_source_scratch_root,
        global_source_scratch_root=global_source_scratch_root,
        inventory_source_scratch_root=inventory_source_scratch_root,
        kira_source_scratch_root=kira_source_scratch_root,
    )
    if not _gate_matches(gate, artifacts):
        raise Phase4P2ExactQError("formal exact-Q replay roots changed")
    if _formal_output_snapshot(root, paths) != before:
        raise Phase4P2ExactQError("formal exact-Q replay modified bytes, sizes, or mtimes")
    for path, artifact in zip(paths, artifacts):
        if path.read_bytes() != _artifact_bytes(artifact):
            raise Phase4P2ExactQError("formal exact-Q object bytes changed")
    if _formal_output_snapshot(root, paths) != before:
        raise Phase4P2ExactQError("formal exact-Q replay modified stored objects")
    return {
        "ok": True,
        "status": READY_STATUS,
        "mode": "STRICT_EXACT_Q_SELECTED_CONTRIBUTION_REPLAY_NO_WRITE",
        "READY_sha256": ready_sha256,
        "clean_sha256": gate["registered_clean_sha256"],
        "decision_type": gate["registered_decision_type"],
        "decision_sha256": gate["registered_decision_sha256"],
        "all_five_stored_objects_byte_identical": True,
        "formal_bytes_sizes_and_mtimes_unchanged": True,
        "GF_public_replay_count": 1,
        "transitive_upstream_public_live_replay_count": 4,
        "artifact_write_count": 0,
        "operational_metrics_seconds": {
            key: round(value, 6) for key, value in sorted(metrics.items())
        },
        "MI_evaluated": False,
        "P0": False,
        "P1": False,
        "P2": gate["registered_decision_type"] == WITNESS_TYPE,
    }


def readiness(spec_path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    validate_stage_spec(spec, allow_draft=True)
    gate = spec["execution_gate"]
    return {
        "ok": True,
        "status": "DRAFT" if not gate["no_store_live_proof_registered"] else READY_STATUS,
        "stage_spec_sha256": stage_spec_hash(spec),
        "GF_formal_root_present": GF_FORMAL_ROOT.is_dir(),
        "formal_artifact_write_authorized": gate["formal_artifact_write_authorized"],
        "no_store_live_proof_registered": gate["no_store_live_proof_registered"],
        "P2": False,
    }


__all__ = [
    "BLOCKER_TYPE", "CHART_COORDINATES", "DEFAULT_OUTPUT_ROOT",
    "DEFAULT_SPEC_PATH", "FormalWriteForbidden", "INPUT_TYPE",
    "Phase4P2ExactQError", "QPolynomial", "READY_STATUS", "READY_TYPE",
    "SELECTED_KEY", "STAGE_ID", "TABLE_TYPE", "WITNESS_TYPE",
    "build_formal", "build_no_store", "load_stage_spec", "readiness", "replay_formal",
    "stage_spec_hash", "validate_stage_spec",
]
