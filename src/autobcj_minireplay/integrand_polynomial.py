"""Exact denominator-coordinate polynomials for the current five-point formula.

This module is the algebraic bridge between a four-dimensional external
helicity point and a ``D_loop``-dimensional loop integrand.  At generic
five-point kinematics the first four external momenta form a basis of the
four-dimensional external subspace.  Consequently every contraction
``ell.epsilon`` can be written as an affine linear polynomial in the five
adjacent inverse propagators

``Y_i = (ell + k_1 + ... + k_{i-1})^2``.

The implementation works over an exact prime field.  It does not reduce an
integral, discard a scaleless graph, or read a known numerator.  Its sole
claim is an exact change of loop coordinates and a polynomial transcription
of the 72 formula-shaped columns from :mod:`autobcj_minireplay.current_formula`.
"""

from __future__ import annotations

from dataclasses import dataclass
import itertools
from typing import Iterable, Mapping, Sequence

from .current_formula import (
    CURRENT_FORMULA_COLUMN_NAMES,
    PHYSICAL_Q_MONOMIALS,
    Q_COLUMN_NAMES,
    FormulaPrimitiveEvaluator,
)
from .stage04i.finite_field import FFOps, Vector


Exponent = tuple[int, int, int, int, int]
IntegralExponent = tuple[int, int, int, int, int]
ZERO_EXPONENT: Exponent = (0, 0, 0, 0, 0)


class IntegrandPolynomialError(ValueError):
    """Raised when the denominator-coordinate map is not well defined."""


@dataclass(frozen=True, slots=True)
class FFPolynomial:
    """Sparse polynomial in ``Y1,...,Y5`` over one prime field."""

    prime: int
    terms: tuple[tuple[Exponent, int], ...]

    def __post_init__(self) -> None:
        if self.prime <= 2:
            raise IntegrandPolynomialError("an odd prime is required")
        previous: Exponent | None = None
        for exponent, coefficient in self.terms:
            if len(exponent) != 5 or any(
                isinstance(power, bool) or not isinstance(power, int) or power < 0
                for power in exponent
            ):
                raise IntegrandPolynomialError(
                    "polynomial exponents must be five nonnegative integers"
                )
            if not 0 < coefficient < self.prime:
                raise IntegrandPolynomialError(
                    "polynomial coefficients must be nonzero canonical residues"
                )
            if previous is not None and exponent <= previous:
                raise IntegrandPolynomialError("polynomial terms must be strictly ordered")
            previous = exponent

    @classmethod
    def from_terms(
        cls,
        prime: int,
        terms: Mapping[Exponent, int] | Iterable[tuple[Exponent, int]],
    ) -> "FFPolynomial":
        source = terms.items() if isinstance(terms, Mapping) else terms
        combined: dict[Exponent, int] = {}
        for exponent, coefficient in source:
            if len(exponent) != 5 or any(
                isinstance(power, bool) or not isinstance(power, int) or power < 0
                for power in exponent
            ):
                raise IntegrandPolynomialError(
                    "polynomial exponents must be five nonnegative integers"
                )
            value = (combined.get(exponent, 0) + int(coefficient)) % prime
            if value:
                combined[exponent] = value
            else:
                combined.pop(exponent, None)
        return cls(prime=prime, terms=tuple(sorted(combined.items())))

    @classmethod
    def zero(cls, prime: int) -> "FFPolynomial":
        return cls(prime=prime, terms=())

    @classmethod
    def constant(cls, prime: int, value: int) -> "FFPolynomial":
        value %= prime
        return cls(prime=prime, terms=() if value == 0 else ((ZERO_EXPONENT, value),))

    @classmethod
    def variable(cls, prime: int, index: int) -> "FFPolynomial":
        if not 0 <= index < 5:
            raise IntegrandPolynomialError("denominator variable index must be in range(5)")
        exponent = tuple(1 if position == index else 0 for position in range(5))
        return cls(prime=prime, terms=((exponent, 1),))  # type: ignore[arg-type]

    def _same_field(self, other: "FFPolynomial") -> None:
        if self.prime != other.prime:
            raise IntegrandPolynomialError("cannot combine polynomials over different fields")

    def __add__(self, other: "FFPolynomial") -> "FFPolynomial":
        self._same_field(other)
        return FFPolynomial.from_terms(self.prime, itertools.chain(self.terms, other.terms))

    def __sub__(self, other: "FFPolynomial") -> "FFPolynomial":
        return self + other.scale(-1)

    def __neg__(self) -> "FFPolynomial":
        return self.scale(-1)

    def __mul__(self, other: "FFPolynomial") -> "FFPolynomial":
        self._same_field(other)
        if not self.terms or not other.terms:
            return FFPolynomial.zero(self.prime)
        products = []
        for left_exponent, left_coefficient in self.terms:
            for right_exponent, right_coefficient in other.terms:
                exponent = tuple(
                    left + right for left, right in zip(left_exponent, right_exponent)
                )
                products.append(
                    (exponent, left_coefficient * right_coefficient)  # type: ignore[arg-type]
                )
        return FFPolynomial.from_terms(self.prime, products)

    def scale(self, coefficient: int) -> "FFPolynomial":
        coefficient %= self.prime
        if coefficient == 0 or not self.terms:
            return FFPolynomial.zero(self.prime)
        return FFPolynomial.from_terms(
            self.prime,
            (
                (exponent, coefficient * value)
                for exponent, value in self.terms
            ),
        )

    def power(self, exponent: int) -> "FFPolynomial":
        if isinstance(exponent, bool) or not isinstance(exponent, int) or exponent < 0:
            raise IntegrandPolynomialError("polynomial power must be a nonnegative integer")
        result = FFPolynomial.constant(self.prime, 1)
        base = self
        power = exponent
        while power:
            if power & 1:
                result = result * base
            base = base * base
            power >>= 1
        return result

    @property
    def degree(self) -> int:
        return max((sum(exponent) for exponent, _ in self.terms), default=-1)

    @property
    def term_count(self) -> int:
        return len(self.terms)

    def evaluate(self, denominator_values: Sequence[int]) -> int:
        if len(denominator_values) != 5:
            raise IntegrandPolynomialError("exactly five denominator values are required")
        values = tuple(value % self.prime for value in denominator_values)
        total = 0
        for exponent, coefficient in self.terms:
            monomial = coefficient
            for value, power in zip(values, exponent):
                monomial = monomial * pow(value, power, self.prime) % self.prime
            total = (total + monomial) % self.prime
        return total

    def to_payload(self) -> list[dict[str, object]]:
        return [
            {"powers_Y1_to_Y5": list(exponent), "coefficient_mod_prime": coefficient}
            for exponent, coefficient in self.terms
        ]


def _poly_sum(prime: int, values: Iterable[FFPolynomial]) -> FFPolynomial:
    result = FFPolynomial.zero(prime)
    for value in values:
        result = result + value
    return result


def _poly_product(prime: int, values: Iterable[FFPolynomial]) -> FFPolynomial:
    result = FFPolynomial.constant(prime, 1)
    for value in values:
        result = result * value
    return result


def _solve_square_mod(
    matrix: Sequence[Sequence[int]], target: Sequence[int], prime: int
) -> tuple[int, ...]:
    size = len(matrix)
    if size == 0 or len(target) != size or any(len(row) != size for row in matrix):
        raise IntegrandPolynomialError("a nonempty square linear system is required")
    work = [
        [entry % prime for entry in row] + [rhs % prime]
        for row, rhs in zip(matrix, target)
    ]
    for column in range(size):
        pivot = next(
            (row for row in range(column, size) if work[row][column]), None
        )
        if pivot is None:
            raise IntegrandPolynomialError("external Gram matrix is singular")
        work[column], work[pivot] = work[pivot], work[column]
        inverse = pow(work[column][column], -1, prime)
        work[column] = [value * inverse % prime for value in work[column]]
        for row in range(size):
            if row == column or not work[row][column]:
                continue
            factor = work[row][column]
            work[row] = [
                (value - factor * pivot_value) % prime
                for value, pivot_value in zip(work[row], work[column])
            ]
    return tuple(work[row][-1] for row in range(size))


@dataclass(frozen=True, slots=True)
class CanonicalDenominatorCoordinates:
    """Exact affine map from external contractions to adjacent ``Y_i``."""

    ops: FFOps
    momenta: tuple[Vector, ...]
    canonical_word: tuple[int, ...] = (0, 1, 2, 3, 4)

    def __post_init__(self) -> None:
        if len(self.momenta) != 5 or any(
            len(momentum) != self.ops.dimension for momentum in self.momenta
        ):
            raise IntegrandPolynomialError(
                "five momenta in the active spin dimension are required"
            )
        if sorted(self.canonical_word) != list(range(5)):
            raise IntegrandPolynomialError("canonical_word must permute indices 0 through 4")
        if self.ops.add(*self.momenta) != self.ops.zero():
            raise IntegrandPolynomialError("external momenta must obey momentum conservation")
        if any(self.ops.dot(momentum, momentum) for momentum in self.momenta):
            raise IntegrandPolynomialError("external momenta must be massless")
        basis = self.basis_momenta
        gram = [[self.ops.dot(left, right) for right in basis] for left in basis]
        _solve_square_mod(gram, (0, 0, 0, 0), self.ops.prime)
        for index, expected in enumerate(self.variables):
            if self.route_square(self.prefixes[index]) != expected:
                raise IntegrandPolynomialError(
                    "canonical route did not reproduce its denominator variable"
                )

    @property
    def variables(self) -> tuple[FFPolynomial, ...]:
        return tuple(FFPolynomial.variable(self.ops.prime, index) for index in range(5))

    @property
    def ordered_momenta(self) -> tuple[Vector, ...]:
        return tuple(self.momenta[index] for index in self.canonical_word)

    @property
    def basis_momenta(self) -> tuple[Vector, ...]:
        return self.ordered_momenta[:4]

    @property
    def prefixes(self) -> tuple[Vector, ...]:
        running = self.ops.zero()
        result = []
        for momentum in self.ordered_momenta:
            result.append(running)
            running = self.ops.add(running, momentum)
        return tuple(result)

    def external_coordinates(self, vector: Vector) -> tuple[int, ...]:
        if len(vector) != self.ops.dimension:
            raise IntegrandPolynomialError("external vector dimension mismatch")
        basis = self.basis_momenta
        gram = [[self.ops.dot(left, right) for right in basis] for left in basis]
        rhs = [self.ops.dot(left, vector) for left in basis]
        coefficients = _solve_square_mod(gram, rhs, self.ops.prime)
        reconstructed = self.ops.lincomb(zip(coefficients, basis))
        if reconstructed != tuple(value % self.ops.prime for value in vector):
            raise IntegrandPolynomialError(
                "vector leaves the four-dimensional external momentum span"
            )
        return coefficients

    def ell_dot(self, vector: Vector) -> FFPolynomial:
        coefficients = self.external_coordinates(vector)
        variables = self.variables
        contributions = []
        for index, coefficient in enumerate(coefficients):
            before = self.prefixes[index]
            after = self.ops.add(before, self.ordered_momenta[index])
            constant = (
                self.ops.dot(after, after) - self.ops.dot(before, before)
            ) % self.ops.prime
            contribution = (
                variables[index + 1]
                - variables[index]
                - FFPolynomial.constant(self.ops.prime, constant)
            ).scale(self.ops.scalar(coefficient, 2))
            contributions.append(contribution)
        return _poly_sum(self.ops.prime, contributions)

    def route_dot(
        self, vector: Vector, shift: Vector, *, orientation: int = 1
    ) -> FFPolynomial:
        if orientation not in (-1, 1):
            raise IntegrandPolynomialError("loop orientation must be +1 or -1")
        return self.ell_dot(vector).scale(orientation) + FFPolynomial.constant(
            self.ops.prime, self.ops.dot(shift, vector)
        )

    def route_square(
        self, shift: Vector, *, orientation: int = 1
    ) -> FFPolynomial:
        if orientation not in (-1, 1):
            raise IntegrandPolynomialError("loop orientation must be +1 or -1")
        return (
            self.variables[0]
            + self.ell_dot(shift).scale(2 * orientation)
            + FFPolynomial.constant(self.ops.prime, self.ops.dot(shift, shift))
        )

    def denominator_values(self, loop: Vector) -> tuple[int, ...]:
        if len(loop) != self.ops.dimension:
            raise IntegrandPolynomialError("loop vector dimension mismatch")
        return tuple(
            self.ops.dot(self.ops.add(loop, shift), self.ops.add(loop, shift))
            for shift in self.prefixes
        )


def _rotate(sequence: Sequence[object], shift: int) -> tuple[object, ...]:
    shift %= 5
    return tuple(sequence[shift:]) + tuple(sequence[:shift])


def _trace_c_polynomial(
    evaluator: FormulaPrimitiveEvaluator,
    coordinates: CanonicalDenominatorCoordinates,
    positions: Sequence[int],
    momenta: Sequence[Vector],
    polarizations: Sequence[Vector],
    loop_shifts: Sequence[Vector],
    *,
    orientation: int,
) -> FFPolynomial:
    """Independent subset expansion of ``Tr(prod_i g_i)``."""

    prime = evaluator.p
    scalar_polynomials = {
        position: coordinates.route_dot(
            polarizations[position], loop_shifts[position], orientation=orientation
        )
        for position in positions
    }
    total = FFPolynomial.zero(prime)
    for mask in range(1 << len(positions)):
        field_strength_positions = tuple(
            position
            for bit, position in enumerate(positions)
            if (mask >> bit) & 1
        )
        trace = evaluator.trace_f_word(
            field_strength_positions, momenta, polarizations
        )
        scalar_factors = [
            scalar_polynomials[position].scale(-1)
            for bit, position in enumerate(positions)
            if not ((mask >> bit) & 1)
        ]
        total = total + _poly_product(prime, scalar_factors).scale(trace)
    return total


def current_formula_master_polynomials(
    evaluator: FormulaPrimitiveEvaluator,
    coordinates: CanonicalDenominatorCoordinates,
    momenta: Sequence[Vector],
    polarizations: Sequence[Vector],
    *,
    loop_shift: Vector | None = None,
    loop_orientation: int = 1,
) -> dict[str, FFPolynomial]:
    """Transcribe all 72 current-formula columns into canonical ``Y_i``.

    ``momenta`` may be any permutation of the labelled external momenta.
    ``loop_shift`` and ``loop_orientation`` express that master's incoming
    loop momentum as ``loop_orientation*ell + loop_shift`` relative to the
    canonical denominator family.
    """

    if len(momenta) != 5 or len(polarizations) != 5:
        raise IntegrandPolynomialError("five momenta and five polarizations are required")
    if any(
        len(vector) != evaluator.ops.dimension
        for vector in (*momenta, *polarizations)
    ):
        raise IntegrandPolynomialError("master vectors must use the evaluator dimension")
    if evaluator.ops != coordinates.ops:
        raise IntegrandPolynomialError("evaluator and denominator coordinates must share FFOps")
    if loop_orientation not in (-1, 1):
        raise IntegrandPolynomialError("loop orientation must be +1 or -1")
    shift = evaluator.ops.zero() if loop_shift is None else loop_shift
    if len(shift) != evaluator.ops.dimension:
        raise IntegrandPolynomialError("loop shift dimension mismatch")

    prime = evaluator.p
    zero = FFPolynomial.zero(prime)
    values = {name: zero for name in CURRENT_FORMULA_COLUMN_NAMES}
    running = shift
    loop_shifts = []
    for momentum in momenta:
        loop_shifts.append(running)
        running = evaluator.ops.add(running, momentum)
    values["B1_C12345"] = _trace_c_polynomial(
        evaluator,
        coordinates,
        (0, 1, 2, 3, 4),
        momenta,
        polarizations,
        loop_shifts,
        orientation=loop_orientation,
    )

    ops = evaluator.ops
    half = ops.scalar(1, 2)
    assert evaluator.state_count is not None
    for cyclic_shift in range(5):
        k = _rotate(momenta, cyclic_shift)
        e = _rotate(polarizations, cyclic_shift)
        routed = _rotate(loop_shifts, cyclic_shift)
        k = tuple(k)  # type: ignore[assignment]
        e = tuple(e)  # type: ignore[assignment]
        routed = tuple(routed)  # type: ignore[assignment]
        e23 = ops.dot(e[1], e[2])
        e45 = ops.dot(e[3], e[4])
        y3 = coordinates.route_square(routed[2], orientation=loop_orientation)
        y5 = coordinates.route_square(routed[4], orientation=loop_orientation)
        single_contact = y5.scale(e45)
        double_contact = (y3 * y5).scale(e23 * e45)

        values["B4_C123_contact"] = values["B4_C123_contact"] + (
            _trace_c_polynomial(
                evaluator,
                coordinates,
                (0, 1, 2),
                k,
                e,
                routed,
                orientation=loop_orientation,
            )
            * single_contact
        )
        q45 = ops.scale(half, ops.sub(k[4], k[3]))
        f12 = evaluator.trace_f_word((0, 1), k, e)
        f23 = evaluator.trace_f_word((1, 2), k, e)
        f13 = evaluator.trace_f_word((0, 2), k, e)
        primitive_f = (
            ("B6_F12_q45e3_contact", f12 * ops.dot(q45, e[2])),
            ("B6_F23_q45e1_contact", f23 * ops.dot(q45, e[0])),
            ("B6_F13_q45e2_contact", f13 * ops.dot(q45, e[1])),
        )
        for name, primitive in primitive_f:
            values[name] = values[name] + single_contact.scale(primitive)

        a_dots = [
            coordinates.route_dot(e[0], route, orientation=loop_orientation)
            for route in routed
        ]
        b_dots = [
            coordinates.route_dot(e[1], route, orientation=loop_orientation)
            for route in routed
        ]
        c_dots = [
            coordinates.route_dot(e[2], route, orientation=loop_orientation)
            for route in routed
        ]
        for monomial, name in zip(PHYSICAL_Q_MONOMIALS, Q_COLUMN_NAMES):
            a, b, c = monomial
            values[name] = values[name] + (
                a_dots[a - 1]
                * b_dots[b - 1]
                * c_dots[c - 1]
                * single_contact
            ).scale(evaluator.state_count)

        values["B4_C1_double_contact"] = values["B4_C1_double_contact"] + (
            _trace_c_polynomial(
                evaluator,
                coordinates,
                (0,),
                k,
                e,
                routed,
                orientation=loop_orientation,
            )
            * double_contact
        )
        values["B5_K3e1_double_contact"] = values[
            "B5_K3e1_double_contact"
        ] + double_contact.scale(
            evaluator.state_count * ops.dot(k[2], e[0])
        )
        values["B5_K5e1_double_contact"] = values[
            "B5_K5e1_double_contact"
        ] + double_contact.scale(
            evaluator.state_count * ops.dot(k[4], e[0])
        )

    if tuple(values) != CURRENT_FORMULA_COLUMN_NAMES:
        raise IntegrandPolynomialError("formula polynomial column order changed")
    if max(value.degree for value in values.values()) > 5:
        raise IntegrandPolynomialError("formula transcription exceeded loop rank five")
    return values


def contract_formula_polynomials(
    columns: Mapping[str, FFPolynomial], coefficients: Mapping[str, int]
) -> FFPolynomial:
    """Contract named column polynomials with one solved coefficient vector."""

    if set(columns) != set(CURRENT_FORMULA_COLUMN_NAMES):
        raise IntegrandPolynomialError("the complete 72-column dictionary is required")
    unknown = sorted(set(coefficients) - set(CURRENT_FORMULA_COLUMN_NAMES))
    if unknown:
        raise IntegrandPolynomialError(f"unknown formula coefficient names: {unknown}")
    prime = next(iter(columns.values())).prime
    return _poly_sum(
        prime,
        (
            columns[name].scale(int(coefficients.get(name, 0)))
            for name in CURRENT_FORMULA_COLUMN_NAMES
        ),
    )


def divide_by_squarefree_denominators(
    numerator: FFPolynomial,
    denominator_indices: Iterable[int],
    *,
    prefactor: int = 1,
) -> dict[IntegralExponent, int]:
    """Return coefficients of ``I(a)=prod_i Y_i**(-a_i)`` exactly.

    A cubic one-loop graph contains each loop propagator at most once.  If its
    numerator contains ``prod_i Y_i**m_i`` and its loop edges correspond to
    the mask ``d_i``, division produces the scalar-integral exponent
    ``a_i=d_i-m_i``.  Negative entries are deliberately retained: they are
    numerator powers, not an excuse to discard the term before an IBP stage.
    """

    indices = tuple(denominator_indices)
    if any(isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < 5 for index in indices):
        raise IntegrandPolynomialError("denominator indices must lie in range(5)")
    if len(set(indices)) != len(indices):
        raise IntegrandPolynomialError("loop denominators must be squarefree")
    mask = tuple(1 if index in indices else 0 for index in range(5))
    result: dict[IntegralExponent, int] = {}
    scale = prefactor % numerator.prime
    for powers, coefficient in numerator.terms:
        integral_exponent: IntegralExponent = tuple(
            denominator_power - numerator_power
            for denominator_power, numerator_power in zip(mask, powers)
        )  # type: ignore[assignment]
        value = (result.get(integral_exponent, 0) + scale * coefficient) % numerator.prime
        if value:
            result[integral_exponent] = value
        else:
            result.pop(integral_exponent, None)
    return dict(sorted(result.items()))


def evaluate_scalar_integral_terms(
    prime: int,
    terms: Mapping[IntegralExponent, int],
    denominator_values: Sequence[int],
) -> int:
    """Evaluate a formal scalar-integral sum at nonzero ``Y`` values.

    This is a rational-function cross-check only.  It performs neither loop
    integration nor IBP reduction.
    """

    if len(denominator_values) != 5:
        raise IntegrandPolynomialError("exactly five denominator values are required")
    values = tuple(value % prime for value in denominator_values)
    total = 0
    for exponent, coefficient in terms.items():
        if len(exponent) != 5 or any(isinstance(power, bool) or not isinstance(power, int) for power in exponent):
            raise IntegrandPolynomialError("integral exponents must be five integers")
        monomial = coefficient % prime
        for value, propagator_power in zip(values, exponent):
            if propagator_power > 0 and value == 0:
                raise ZeroDivisionError("scalar-integral evaluation hit a zero denominator")
            monomial = monomial * pow(value, -propagator_power, prime) % prime
        total = (total + monomial) % prime
    return total


__all__ = [
    "CanonicalDenominatorCoordinates",
    "Exponent",
    "FFPolynomial",
    "IntegralExponent",
    "IntegrandPolynomialError",
    "contract_formula_polynomials",
    "current_formula_master_polynomials",
    "divide_by_squarefree_denominators",
    "evaluate_scalar_integral_terms",
]
