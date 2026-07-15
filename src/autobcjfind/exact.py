"""Reference exact RREF and affine diagnostics over the rational numbers."""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import Sequence

from .canonical import as_fraction
from .models import DiagnosticState, StageSpec


@dataclass(frozen=True)
class RREFResult:
    matrix: tuple[tuple[Fraction, ...], ...]
    pivots: tuple[int, ...]

    @property
    def rank(self) -> int:
        return len(self.pivots)


def rref(
    matrix: Sequence[Sequence[object]], *, column_count: int | None = None
) -> RREFResult:
    """Compute canonical reduced row-echelon form using :class:`Fraction`."""

    rows = [list(map(as_fraction, row)) for row in matrix]
    if column_count is None:
        column_count = len(rows[0]) if rows else 0
    if isinstance(column_count, bool) or not isinstance(column_count, int) or column_count < 0:
        raise ValueError("column_count must be a non-negative integer")
    if any(len(row) != column_count for row in rows):
        raise ValueError("matrix must be rectangular")
    pivot_row = 0
    pivots: list[int] = []
    for column in range(column_count):
        pivot = next(
            (index for index in range(pivot_row, len(rows)) if rows[index][column]),
            None,
        )
        if pivot is None:
            continue
        rows[pivot_row], rows[pivot] = rows[pivot], rows[pivot_row]
        scale = rows[pivot_row][column]
        rows[pivot_row] = [value / scale for value in rows[pivot_row]]
        for index in range(len(rows)):
            if index == pivot_row:
                continue
            factor = rows[index][column]
            if factor:
                rows[index] = [
                    value - factor * pivot_value
                    for value, pivot_value in zip(rows[index], rows[pivot_row])
                ]
        pivots.append(column)
        pivot_row += 1
        if pivot_row == len(rows):
            break
    return RREFResult(tuple(tuple(row) for row in rows), tuple(pivots))


def _nullspace(
    matrix: Sequence[Sequence[Fraction]], column_count: int
) -> tuple[tuple[Fraction, ...], ...]:
    reduced = rref(matrix, column_count=column_count)
    pivot_set = set(reduced.pivots)
    free_columns = [index for index in range(column_count) if index not in pivot_set]
    pivot_rows = {pivot: row for row, pivot in enumerate(reduced.pivots)}
    basis: list[tuple[Fraction, ...]] = []
    for free in free_columns:
        vector = [Fraction(0)] * column_count
        vector[free] = Fraction(1)
        for pivot, row in pivot_rows.items():
            vector[pivot] = -reduced.matrix[row][free]
        basis.append(tuple(vector))
    return tuple(basis)


def _dot(left: Sequence[Fraction], right: Sequence[Fraction]) -> Fraction:
    return sum((a * b for a, b in zip(left, right)), Fraction(0))


def analyze_affine(
    matrix: Sequence[Sequence[object]],
    target: Sequence[object],
    *,
    variable_count: int | None = None,
    iteration: int = 0,
) -> DiagnosticState:
    """Return ranks, a particular point, and canonical dual diagnostics.

    Every reported left obstruction ``y`` is normalized so that ``y·b = 1``;
    therefore its two witness identities are immediately checkable as
    ``y^T A = 0`` and ``y^T b = 1``.
    """

    rows = [tuple(as_fraction(value) for value in row) for row in matrix]
    rhs = tuple(as_fraction(value) for value in target)
    if len(rows) != len(rhs):
        raise ValueError("target length must equal the matrix row count")
    if variable_count is None:
        variable_count = len(rows[0]) if rows else 0
    if any(len(row) != variable_count for row in rows):
        raise ValueError("matrix must be rectangular with variable_count columns")

    coefficient = rref(rows, column_count=variable_count)
    augmented_rows = [row + (value,) for row, value in zip(rows, rhs)]
    augmented = rref(augmented_rows, column_count=variable_count + 1)

    right_kernel = _nullspace(rows, variable_count)
    particular: tuple[Fraction, ...] | None = None
    if coefficient.rank == augmented.rank:
        point = [Fraction(0)] * variable_count
        for row_index, pivot in enumerate(augmented.pivots):
            if pivot < variable_count:
                point[pivot] = augmented.matrix[row_index][variable_count]
        particular = tuple(point)

    transpose = [
        tuple(rows[row][column] for row in range(len(rows)))
        for column in range(variable_count)
    ]
    left_kernel = _nullspace(transpose, len(rows))
    obstructions: list[tuple[Fraction, ...]] = []
    if coefficient.rank != augmented.rank:
        for vector in left_kernel:
            pairing = _dot(vector, rhs)
            if pairing:
                obstructions.append(tuple(value / pairing for value in vector))
        if not obstructions:  # A rank mismatch mathematically guarantees one.
            raise ArithmeticError("failed to construct a left-obstruction witness")

    return DiagnosticState(
        iteration=iteration,
        equation_count=len(rows),
        variable_count=variable_count,
        rank=coefficient.rank,
        augmented_rank=augmented.rank,
        rref=augmented.matrix,
        pivots=tuple(pivot for pivot in augmented.pivots if pivot < variable_count),
        particular=particular,
        right_kernel=right_kernel,
        left_obstructions=tuple(obstructions),
    )


def evaluate(spec: StageSpec, *, iteration: int = 0) -> DiagnosticState:
    """Evaluate a normalized :class:`StageSpec`."""

    return analyze_affine(
        spec.matrix,
        spec.target,
        variable_count=len(spec.variables),
        iteration=iteration,
    )


__all__ = ["RREFResult", "analyze_affine", "evaluate", "rref"]
