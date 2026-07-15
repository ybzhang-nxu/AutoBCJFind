"""Interchangeable exact linear-algebra backends over prime fields.

The public functions in this module deliberately return ordinary Python
integers and lists.  That keeps the result independent of the implementation
selected by ``backend`` and makes certificates stable when ``python-flint`` is
installed or removed.

``backend="auto"`` prefers FLINT and otherwise uses the pure-Python reference
implementation.  An explicitly requested but unavailable FLINT backend also
falls back to Python, with a ``RuntimeWarning`` so that the downgrade is never
silent.
"""
from __future__ import annotations

from collections.abc import Sequence
from typing import Literal
import warnings

Backend = Literal["python", "flint", "auto"]
AffineSolution = tuple[list[int], list[list[int]], list[int]]


try:  # Optional acceleration dependency.
    from flint import nmod_mat as _nmod_mat
except (ImportError, OSError):  # pragma: no cover - exercised without the extra
    _nmod_mat = None


def flint_available() -> bool:
    """Return whether the optional ``python-flint`` backend can be used."""

    return _nmod_mat is not None


def resolve_backend(backend: Backend = "auto") -> Literal["python", "flint"]:
    """Resolve a requested backend, warning on an unavailable FLINT request."""

    if backend not in ("python", "flint", "auto"):
        raise ValueError("backend must be 'python', 'flint', or 'auto'")
    if backend == "python":
        return "python"
    if _nmod_mat is not None:
        return "flint"
    if backend == "flint":
        warnings.warn(
            "python-flint is unavailable; falling back to the pure-Python backend",
            RuntimeWarning,
            stacklevel=2,
        )
    return "python"


def _validate_prime(prime: int) -> int:
    if isinstance(prime, bool) or not isinstance(prime, int) or prime < 2:
        raise ValueError("prime must be an integer greater than one")
    return prime


def _canonical_matrix(
    matrix: Sequence[Sequence[int]],
    prime: int,
    *,
    column_count: int | None = None,
) -> tuple[list[list[int]], int]:
    """Copy a rectangular matrix and reduce every entry modulo ``prime``."""

    rows = [list(row) for row in matrix]
    if column_count is None:
        column_count = len(rows[0]) if rows else 0
    if isinstance(column_count, bool) or not isinstance(column_count, int):
        raise TypeError("column_count must be an integer")
    if column_count < 0:
        raise ValueError("column_count cannot be negative")
    if any(len(row) != column_count for row in rows):
        raise ValueError("matrix must be rectangular with the requested column count")
    try:
        canonical = [[int(value) % prime for value in row] for row in rows]
    except (TypeError, ValueError) as exc:
        raise TypeError("matrix entries must be integers") from exc
    return canonical, column_count


def _python_rref(work: list[list[int]], prime: int, pivot_limit: int) -> tuple[list[list[int]], list[int]]:
    """Canonical reduced row-echelon form, pivoting left to right."""

    row_count = len(work)
    column_count = len(work[0]) if work else pivot_limit
    pivot_row = 0
    pivots: list[int] = []
    for column in range(pivot_limit):
        pivot = next(
            (row for row in range(pivot_row, row_count) if work[row][column]),
            None,
        )
        if pivot is None:
            continue
        work[pivot_row], work[pivot] = work[pivot], work[pivot_row]
        inverse = pow(work[pivot_row][column], prime - 2, prime)
        work[pivot_row] = [
            value * inverse % prime for value in work[pivot_row]
        ]
        for row in range(row_count):
            factor = work[row][column]
            if row == pivot_row or factor == 0:
                continue
            work[row] = [
                (work[row][index] - factor * work[pivot_row][index]) % prime
                for index in range(column_count)
            ]
        pivots.append(column)
        pivot_row += 1
        if pivot_row == row_count:
            break
    return work, pivots


def _flint_rref(work: list[list[int]], prime: int, column_count: int) -> list[list[int]]:
    """Return FLINT's canonical RREF as implementation-neutral Python lists."""

    assert _nmod_mat is not None
    if not work:
        return []
    matrix = _nmod_mat(work, prime)
    reduced, _ = matrix.rref()
    rows = reduced.tolist()
    # ``int`` also detaches the result from FLINT scalar wrapper types used by
    # some python-flint releases.
    return [[int(rows[i][j]) % prime for j in range(column_count)] for i in range(len(rows))]


def _pivots_from_rref(reduced: Sequence[Sequence[int]], pivot_limit: int) -> list[int]:
    pivots: list[int] = []
    for row in reduced:
        pivot = next((column for column in range(pivot_limit) if row[column]), None)
        if pivot is not None:
            pivots.append(pivot)
    return pivots


def rank_mod_prime(
    matrix: Sequence[Sequence[int]],
    prime: int,
    *,
    backend: Backend = "auto",
) -> int:
    """Compute the exact rank of a rectangular matrix over ``GF(prime)``."""

    prime = _validate_prime(prime)
    selected = resolve_backend(backend)
    work, column_count = _canonical_matrix(matrix, prime)
    if not work or column_count == 0:
        return 0
    if selected == "flint":
        assert _nmod_mat is not None
        return int(_nmod_mat(work, prime).rank())
    _, pivots = _python_rref(work, prime, column_count)
    return len(pivots)


def solve_affine_mod(
    matrix: Sequence[Sequence[int]],
    target: Sequence[int],
    prime: int,
    variable_count: int | None = None,
    *,
    backend: Backend = "auto",
) -> AffineSolution:
    """Solve ``matrix * x = target`` exactly over ``GF(prime)``.

    The return value is ``(particular, kernel, pivots)``.  Free variables in
    the particular solution are zero.  Kernel vectors are ordered by their
    increasing free column and normalized to one in that column.  Those rules
    make Python and FLINT results byte-for-byte identical, including for
    underdetermined systems.
    """

    prime = _validate_prime(prime)
    selected = resolve_backend(backend)
    if variable_count is None:
        rows_for_width = [list(row) for row in matrix]
        variable_count = len(rows_for_width[0]) if rows_for_width else 0
        matrix = rows_for_width
    coefficient_rows, variable_count = _canonical_matrix(
        matrix, prime, column_count=variable_count
    )
    rhs = list(target)
    if len(rhs) != len(coefficient_rows):
        raise ValueError("target length must equal the matrix row count")
    try:
        canonical_target = [int(value) % prime for value in rhs]
    except (TypeError, ValueError) as exc:
        raise TypeError("target entries must be integers") from exc

    if not coefficient_rows:
        particular = [0] * variable_count
        kernel = [
            [1 if row == column else 0 for row in range(variable_count)]
            for column in range(variable_count)
        ]
        return particular, kernel, []

    augmented = [
        row + [value] for row, value in zip(coefficient_rows, canonical_target)
    ]
    if selected == "flint":
        reduced = _flint_rref(augmented, prime, variable_count + 1)
        pivots = _pivots_from_rref(reduced, variable_count)
    else:
        # Only coefficient columns may be pivots.  This reproduces the same
        # coefficient RREF while leaving a nonzero final column as the explicit
        # inconsistency witness.
        reduced, pivots = _python_rref(augmented, prime, variable_count)

    for row in reduced:
        if not any(row[:variable_count]) and row[variable_count]:
            raise ValueError("inconsistent affine system")

    pivot_rows = {
        pivot: row
        for row, pivot in enumerate(_pivots_from_rref(reduced, variable_count))
    }
    # FLINT and Python both return canonical RREF, but derive the public pivot
    # list from the final matrix so its normalization does not depend on either
    # library's metadata conventions.
    pivots = list(pivot_rows)
    pivot_set = set(pivots)
    free = [column for column in range(variable_count) if column not in pivot_set]

    particular = [0] * variable_count
    for column, row in pivot_rows.items():
        particular[column] = reduced[row][variable_count] % prime

    kernel: list[list[int]] = []
    for free_column in free:
        vector = [0] * variable_count
        vector[free_column] = 1
        for column, row in pivot_rows.items():
            vector[column] = (-reduced[row][free_column]) % prime
        kernel.append(vector)
    return particular, kernel, pivots


# Concise aliases for callers that do not need to preserve the older Stage-04I
# helper naming convention.
rank = rank_mod_prime
solve_affine = solve_affine_mod


__all__ = [
    "AffineSolution",
    "Backend",
    "flint_available",
    "rank",
    "rank_mod_prime",
    "resolve_backend",
    "solve_affine",
    "solve_affine_mod",
]
