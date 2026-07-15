"""Exact finite-field kinematics for the Auto1LBCJ cut checks.

The metric is split signature.  The first four coordinates obey

    a.b = a0*b3 + a3*b0 - a1*b2 - a2*b1,

and every extra pair (x_{2j},x_{2j+1}) contributes symmetrically.  This
lets us solve arbitrary five-point one-loop cut equations over an odd
prime field without square roots.
"""
from __future__ import annotations

from dataclasses import dataclass
import random
from typing import Iterable, Sequence

Vector = tuple[int, ...]
Matrix = tuple[tuple[int, ...], ...]


@dataclass(frozen=True)
class FFOps:
    """Vector and matrix operations over ``GF(prime)``."""

    prime: int
    dimension: int

    def __post_init__(self) -> None:
        if self.prime <= 2:
            raise ValueError("an odd prime is required")
        if self.dimension < 4 or (self.dimension - 4) % 2:
            raise ValueError("dimension must be 4 plus an even number")

    @property
    def p(self) -> int:
        return self.prime

    @property
    def D(self) -> int:
        return self.dimension

    def inv(self, value: int) -> int:
        value %= self.prime
        if value == 0:
            raise ZeroDivisionError("zero has no inverse in the finite field")
        return pow(value, self.prime - 2, self.prime)

    def scalar(self, numerator: int, denominator: int = 1) -> int:
        return (numerator % self.prime) * self.inv(denominator) % self.prime

    def zero(self) -> Vector:
        return (0,) * self.dimension

    def add(self, *vectors: Vector) -> Vector:
        if not vectors:
            return self.zero()
        if any(len(v) != self.dimension for v in vectors):
            raise ValueError("vector dimension mismatch")
        return tuple(sum(v[i] for v in vectors) % self.prime for i in range(self.dimension))

    def neg(self, vector: Vector) -> Vector:
        return tuple((-x) % self.prime for x in vector)

    def sub(self, left: Vector, right: Vector) -> Vector:
        return self.add(left, self.neg(right))

    def scale(self, coefficient: int, vector: Vector) -> Vector:
        coefficient %= self.prime
        return tuple(coefficient * x % self.prime for x in vector)

    def lincomb(self, terms: Iterable[tuple[int, Vector]]) -> Vector:
        out = self.zero()
        for coefficient, vector in terms:
            out = self.add(out, self.scale(coefficient, vector))
        return out

    def dot(self, left: Vector, right: Vector) -> int:
        if len(left) != self.dimension or len(right) != self.dimension:
            raise ValueError("vector dimension mismatch")
        value = (
            left[0] * right[3]
            + left[3] * right[0]
            - left[1] * right[2]
            - left[2] * right[1]
        )
        for i in range(4, self.dimension, 2):
            value += left[i] * right[i + 1] + left[i + 1] * right[i]
        return value % self.prime

    def metric_lower(self, vector: Vector) -> Vector:
        out = [
            vector[3] % self.prime,
            (-vector[2]) % self.prime,
            (-vector[1]) % self.prime,
            vector[0] % self.prime,
        ]
        for i in range(4, self.dimension, 2):
            out.extend((vector[i + 1] % self.prime, vector[i] % self.prime))
        return tuple(out)

    def metric_upper_matrix(self) -> Matrix:
        matrix = [[0] * self.dimension for _ in range(self.dimension)]
        matrix[0][3] = matrix[3][0] = 1
        matrix[1][2] = matrix[2][1] = -1 % self.prime
        for i in range(4, self.dimension, 2):
            matrix[i][i + 1] = matrix[i + 1][i] = 1
        return tuple(tuple(x % self.prime for x in row) for row in matrix)

    def outer(self, left: Vector, right: Vector) -> Matrix:
        return tuple(
            tuple(left[i] * right[j] % self.prime for j in range(self.dimension))
            for i in range(self.dimension)
        )

    def mat_add(self, left: Matrix, right: Matrix) -> Matrix:
        return tuple(
            tuple((left[i][j] + right[i][j]) % self.prime for j in range(self.dimension))
            for i in range(self.dimension)
        )

    def mat_sub(self, left: Matrix, right: Matrix) -> Matrix:
        return tuple(
            tuple((left[i][j] - right[i][j]) % self.prime for j in range(self.dimension))
            for i in range(self.dimension)
        )

    def mat_mul(self, left: Matrix, right: Matrix) -> Matrix:
        return tuple(
            tuple(
                sum(left[i][k] * right[k][j] for k in range(self.dimension)) % self.prime
                for j in range(self.dimension)
            )
            for i in range(self.dimension)
        )

    def mat_trace(self, matrix: Matrix) -> int:
        return sum(matrix[i][i] for i in range(self.dimension)) % self.prime

    def eye(self) -> Matrix:
        return tuple(
            tuple(1 if i == j else 0 for j in range(self.dimension))
            for i in range(self.dimension)
        )

    def basis(self, index: int) -> Vector:
        return tuple(1 if i == index else 0 for i in range(self.dimension))


class KinematicsFactory:
    """Deterministic finite-field external and cut kinematics."""

    def __init__(self, ops: FFOps, seed: int = 1):
        self.ops = ops
        self.rng = random.Random(seed)

    def nonzero_scalar(self) -> int:
        return self.rng.randrange(1, self.ops.prime)

    def spinor(self) -> tuple[int, int]:
        return self.nonzero_scalar(), self.nonzero_scalar()

    def outer4(self, left: Sequence[int], right: Sequence[int]) -> Vector:
        p = self.ops.prime
        return (
            left[0] * right[0] % p,
            left[0] * right[1] % p,
            left[1] * right[0] % p,
            left[1] * right[1] % p,
        ) + (0,) * (self.ops.dimension - 4)

    def massless(self, multiplicity: int = 5) -> tuple[Vector, ...]:
        """Generate massless momenta with exact momentum conservation."""
        if multiplicity < 4:
            raise ValueError("multiplicity must be at least four")
        o = self.ops
        p = o.prime
        while True:
            left_spinors = [self.spinor() for _ in range(multiplicity)]
            determinant = (
                left_spinors[-2][0] * left_spinors[-1][1]
                - left_spinors[-1][0] * left_spinors[-2][1]
            ) % p
            if determinant == 0:
                continue
            right_spinors = [self.spinor() for _ in range(multiplicity - 2)]
            partial = o.add(
                *(self.outer4(a, b) for a, b in zip(left_spinors[:-2], right_spinors))
            )
            target = [(-x) % p for x in partial[:4]]
            a, b = left_spinors[-2][0], left_spinors[-1][0]
            c, d = left_spinors[-2][1], left_spinors[-1][1]
            inverse_det = o.inv(determinant)
            inverse = (
                (d * inverse_det % p, -b * inverse_det % p),
                (-c * inverse_det % p, a * inverse_det % p),
            )
            right_a = (
                (inverse[0][0] * target[0] + inverse[0][1] * target[2]) % p,
                (inverse[0][0] * target[1] + inverse[0][1] * target[3]) % p,
            )
            right_b = (
                (inverse[1][0] * target[0] + inverse[1][1] * target[2]) % p,
                (inverse[1][0] * target[1] + inverse[1][1] * target[3]) % p,
            )
            right_spinors.extend((right_a, right_b))
            momenta = tuple(
                self.outer4(a_spinor, b_spinor)
                for a_spinor, b_spinor in zip(left_spinors, right_spinors)
            )
            if o.add(*momenta) == o.zero() and all(o.dot(k, k) == 0 for k in momenta):
                return momenta

    def random_vector(self) -> Vector:
        return tuple(self.nonzero_scalar() for _ in range(self.ops.dimension))

    def transverse(self, momentum: Vector) -> Vector:
        o = self.ops
        while True:
            vector = self.random_vector()
            reference = self.random_vector()
            denominator = o.dot(reference, momentum)
            if denominator:
                polarization = o.sub(
                    vector,
                    o.scale(o.dot(vector, momentum) * o.inv(denominator) % o.prime, reference),
                )
                if polarization != o.zero() and o.dot(polarization, momentum) == 0:
                    return polarization

    def random_null(self) -> Vector:
        """Generate a null vector; D>=6 uses the first extra split pair."""
        if self.ops.dimension == 4:
            return self.outer4(self.spinor(), self.spinor())
        o = self.ops
        components = [self.nonzero_scalar() for _ in range(4)] + [0] * (o.dimension - 4)
        four_vector = tuple(components)
        four_norm = o.dot(four_vector, four_vector)
        u = self.nonzero_scalar()
        v = (-four_norm * o.inv(2 * u % o.prime)) % o.prime
        components[4] = u
        components[5] = v
        return tuple(components)

    def reference_for(self, momentum: Vector) -> Vector:
        for _ in range(1000):
            reference = self.random_null()
            if self.ops.dot(momentum, reference):
                return reference
        raise RuntimeError("failed to generate a non-orthogonal null reference")


def solve_affine_mod(
    matrix: Sequence[Sequence[int]],
    target: Sequence[int],
    prime: int,
    variable_count: int,
) -> tuple[list[int], list[list[int]], list[int]]:
    """Return one solution, a null-space basis, and pivot columns."""
    augmented = [
        [value % prime for value in row] + [rhs % prime]
        for row, rhs in zip(matrix, target)
    ]
    row_count = len(augmented)
    pivot_row = 0
    pivots: list[int] = []
    for column in range(variable_count):
        pivot = next(
            (row for row in range(pivot_row, row_count) if augmented[row][column]),
            None,
        )
        if pivot is None:
            continue
        augmented[pivot_row], augmented[pivot] = augmented[pivot], augmented[pivot_row]
        inverse = pow(augmented[pivot_row][column], prime - 2, prime)
        augmented[pivot_row] = [x * inverse % prime for x in augmented[pivot_row]]
        for row in range(row_count):
            if row != pivot_row and augmented[row][column]:
                factor = augmented[row][column]
                augmented[row] = [
                    (augmented[row][j] - factor * augmented[pivot_row][j]) % prime
                    for j in range(variable_count + 1)
                ]
        pivots.append(column)
        pivot_row += 1
    for row in range(pivot_row, row_count):
        if all(augmented[row][column] == 0 for column in range(variable_count)) and augmented[row][-1]:
            raise ValueError("inconsistent affine system")
    free = [column for column in range(variable_count) if column not in pivots]
    particular = [0] * variable_count
    for row, column in enumerate(pivots):
        particular[column] = augmented[row][-1]
    null_basis: list[list[int]] = []
    for free_column in free:
        vector = [0] * variable_count
        vector[free_column] = 1
        for row, column in enumerate(pivots):
            vector[column] = (-augmented[row][free_column]) % prime
        null_basis.append(vector)
    return particular, null_basis, pivots


def solve_cut_loop(
    factory: KinematicsFactory,
    momenta: Sequence[Vector],
    blocks: Sequence[Sequence[int]],
) -> tuple[Vector, tuple[Vector, ...]]:
    """Solve all massless cut equations for a rooted cyclic cut.

    External momenta occupy the first four dimensions.  Linear cut equations
    determine the first four loop components.  A single extra split pair then
    imposes l^2=0 without changing any l.K constraints.
    """
    o = factory.ops
    if o.dimension < 6:
        raise ValueError("the general cut solver requires D>=6")
    prefixes: list[Vector] = []
    accumulated = o.zero()
    for block in blocks[:-1]:
        accumulated = o.add(accumulated, *(momenta[i] for i in block))
        prefixes.append(accumulated)

    basis4 = [o.basis(i) for i in range(4)]
    matrix = [[o.dot(basis, prefix) for basis in basis4] for prefix in prefixes]
    target = [(-o.dot(prefix, prefix) * o.scalar(1, 2)) % o.prime for prefix in prefixes]
    particular, null_basis, _ = solve_affine_mod(matrix, target, o.prime, 4)

    for _ in range(100):
        first_four = particular[:]
        for vector in null_basis:
            coefficient = factory.nonzero_scalar()
            first_four = [
                (first_four[j] + coefficient * vector[j]) % o.prime for j in range(4)
            ]
        loop4 = tuple(first_four) + (0,) * (o.dimension - 4)
        norm4 = o.dot(loop4, loop4)
        u = factory.nonzero_scalar()
        v = (-norm4 * o.inv(2 * u % o.prime)) % o.prime
        full = list(loop4)
        full[4] = u
        full[5] = v
        loop = tuple(full)

        cuts = [loop]
        accumulated = o.zero()
        valid = o.dot(loop, loop) == 0 and loop != o.zero()
        for block in blocks[:-1]:
            accumulated = o.add(accumulated, *(momenta[i] for i in block))
            cut_momentum = o.add(loop, accumulated)
            cuts.append(cut_momentum)
            valid = valid and o.dot(cut_momentum, cut_momentum) == 0 and cut_momentum != o.zero()
        if valid:
            return loop, tuple(cuts)
    raise RuntimeError("failed to construct nonzero cut kinematics")
