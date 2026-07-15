"""Independent explicit-tree backend for finite-field generalized cuts.

This module intentionally does not depend on :mod:`stage04i.cuts`.  Tree
amplitudes are evaluated as sums of individual planar Feynman diagrams, and
cut states are summed in an explicitly constructed transverse basis.  It is
therefore a useful cross-check of the Berends--Giele/projector implementation
used by the primary cut backend.

The color-ordered vertex normalization is the one used throughout the replay:
``A3 = V3 / 2`` and ``A4 = V4 / 4``.
"""
from __future__ import annotations

from dataclasses import dataclass
import functools
from typing import Sequence

from .finite_field import FFOps, KinematicsFactory, Matrix, Vector


T2_BACKEND_ID = "T2"


@dataclass(frozen=True)
class PhysicalBasis:
    """A transverse basis and its finite-field Gram inverse."""

    momentum: Vector
    reference: Vector
    vectors: tuple[Vector, ...]
    inverse_gram: Matrix


def _validate_tree_inputs(
    ops: FFOps,
    momenta: Sequence[Vector],
    polarizations: Sequence[Vector],
) -> None:
    if len(momenta) != len(polarizations) or len(momenta) < 3:
        raise ValueError("tree inputs must have equal length and at least three legs")
    if any(len(vector) != ops.dimension for vector in (*momenta, *polarizations)):
        raise ValueError("tree vector dimension mismatch")


def _three_vertex_vector(
    ops: FFOps,
    root_momentum: Vector,
    left_momentum: Vector,
    right_momentum: Vector,
    left_polarization: Vector,
    right_polarization: Vector,
) -> Vector:
    """Three-gluon vertex with the root Lorentz index left open."""
    half = ops.scalar(1, 2)
    return ops.scale(
        half,
        ops.add(
            ops.scale(
                ops.dot(ops.sub(root_momentum, left_momentum), right_polarization),
                left_polarization,
            ),
            ops.scale(
                ops.dot(left_polarization, right_polarization),
                ops.sub(left_momentum, right_momentum),
            ),
            ops.scale(
                ops.dot(ops.sub(right_momentum, root_momentum), left_polarization),
                right_polarization,
            ),
        ),
    )


def _four_vertex_vector(
    ops: FFOps,
    first: Vector,
    second: Vector,
    third: Vector,
) -> Vector:
    """Color-ordered four-gluon vertex with the root index left open."""
    quarter = ops.scalar(1, 4)
    return ops.scale(
        quarter,
        ops.add(
            ops.scale(2 * ops.dot(first, third), second),
            ops.scale(-ops.dot(second, third), first),
            ops.scale(-ops.dot(first, second), third),
        ),
    )


def explicit_tree_amplitude(
    ops: FFOps,
    momenta: Sequence[Vector],
    polarizations: Sequence[Vector],
) -> int:
    """Evaluate a color-ordered Yang--Mills tree by planar diagram enumeration.

    Unlike a Berends--Giele evaluator, the recursion below retains every
    diagram contribution as a separate vector.  A binary node is one cubic
    vertex and a ternary node is one quartic vertex; the propagator belonging
    to a non-root node is attached immediately after that node is formed.
    """
    _validate_tree_inputs(ops, momenta, polarizations)
    multiplicity = len(momenta)

    @functools.lru_cache(None)
    def interval_momentum(start: int, stop: int) -> Vector:
        return ops.add(*(momenta[index] for index in range(start, stop)))

    @functools.lru_cache(None)
    def diagram_currents(start: int, stop: int) -> tuple[Vector, ...]:
        if stop - start == 1:
            return (tuple(polarizations[start]),)

        total_momentum = interval_momentum(start, stop)
        root_momentum = ops.neg(total_momentum)
        denominator = ops.dot(total_momentum, total_momentum)
        if denominator == 0:
            raise ZeroDivisionError(
                f"on-shell internal explicit-tree propagator [{start}:{stop}]"
            )
        inverse_propagator = ops.inv(denominator)
        diagrams: list[Vector] = []

        for split in range(start + 1, stop):
            left_momentum = interval_momentum(start, split)
            right_momentum = interval_momentum(split, stop)
            for left in diagram_currents(start, split):
                for right in diagram_currents(split, stop):
                    diagrams.append(
                        ops.scale(
                            inverse_propagator,
                            _three_vertex_vector(
                                ops,
                                root_momentum,
                                left_momentum,
                                right_momentum,
                                left,
                                right,
                            ),
                        )
                    )

        for first_split in range(start + 1, stop - 1):
            for second_split in range(first_split + 1, stop):
                for first in diagram_currents(start, first_split):
                    for second in diagram_currents(first_split, second_split):
                        for third in diagram_currents(second_split, stop):
                            diagrams.append(
                                ops.scale(
                                    inverse_propagator,
                                    _four_vertex_vector(ops, first, second, third),
                                )
                            )
        return tuple(diagrams)

    root_stop = multiplicity - 1
    root_momentum = tuple(momenta[-1])
    root_polarization = tuple(polarizations[-1])
    total = 0

    for split in range(1, root_stop):
        left_momentum = interval_momentum(0, split)
        right_momentum = interval_momentum(split, root_stop)
        for left in diagram_currents(0, split):
            for right in diagram_currents(split, root_stop):
                vertex = _three_vertex_vector(
                    ops,
                    root_momentum,
                    left_momentum,
                    right_momentum,
                    left,
                    right,
                )
                total += ops.dot(root_polarization, vertex)

    for first_split in range(1, root_stop - 1):
        for second_split in range(first_split + 1, root_stop):
            for first in diagram_currents(0, first_split):
                for second in diagram_currents(first_split, second_split):
                    for third in diagram_currents(second_split, root_stop):
                        vertex = _four_vertex_vector(ops, first, second, third)
                        total += ops.dot(root_polarization, vertex)

    return total % ops.prime


def _matrix_inverse(matrix: Sequence[Sequence[int]], prime: int) -> Matrix:
    size = len(matrix)
    if size == 0 or any(len(row) != size for row in matrix):
        raise ValueError("a nonempty square matrix is required")
    augmented = [
        [value % prime for value in row]
        + [1 if row_index == column else 0 for column in range(size)]
        for row_index, row in enumerate(matrix)
    ]
    for column in range(size):
        pivot = next(
            (row for row in range(column, size) if augmented[row][column]),
            None,
        )
        if pivot is None:
            raise ValueError("singular finite-field matrix")
        augmented[column], augmented[pivot] = augmented[pivot], augmented[column]
        inverse = pow(augmented[column][column], prime - 2, prime)
        augmented[column] = [value * inverse % prime for value in augmented[column]]
        for row in range(size):
            if row == column:
                continue
            factor = augmented[row][column]
            if factor:
                augmented[row] = [
                    (augmented[row][entry] - factor * augmented[column][entry]) % prime
                    for entry in range(2 * size)
                ]
    return tuple(tuple(row[size:]) for row in augmented)


def _matrix_multiply(
    left: Sequence[Sequence[int]],
    right: Sequence[Sequence[int]],
    prime: int,
) -> Matrix:
    """Multiply rectangular matrices without assuming the spacetime size."""
    if not left or not right or not left[0] or not right[0]:
        raise ValueError("nonempty matrices are required")
    shared = len(right)
    if any(len(row) != shared for row in left):
        raise ValueError("matrix inner dimensions differ")
    width = len(right[0])
    if any(len(row) != width for row in right):
        raise ValueError("ragged matrix")
    return tuple(
        tuple(
            sum(left[row][inner] * right[inner][column] for inner in range(shared))
            % prime
            for column in range(width)
        )
        for row in range(len(left))
    )


def _independent_vectors(
    candidates: Sequence[Vector],
    count: int,
    prime: int,
) -> tuple[Vector, ...]:
    """Select ``count`` linearly independent coordinate vectors."""
    pivots: dict[int, list[int]] = {}
    chosen: list[Vector] = []
    for candidate in candidates:
        row = [value % prime for value in candidate]
        for pivot in sorted(pivots):
            factor = row[pivot]
            if factor:
                basis_row = pivots[pivot]
                row = [
                    (value - factor * basis_row[index]) % prime
                    for index, value in enumerate(row)
                ]
        pivot = next((index for index, value in enumerate(row) if value), None)
        if pivot is None:
            continue
        inverse = pow(row[pivot], prime - 2, prime)
        pivots[pivot] = [value * inverse % prime for value in row]
        chosen.append(tuple(candidate))
        if len(chosen) == count:
            return tuple(chosen)
    raise ValueError("failed to span the physical polarization space")


def physical_polarization_basis(
    ops: FFOps,
    momentum: Vector,
    reference: Vector,
) -> PhysicalBasis:
    """Construct an explicit ``D-2`` basis transverse to two null vectors."""
    if len(momentum) != ops.dimension or len(reference) != ops.dimension:
        raise ValueError("polarization-basis vector dimension mismatch")
    if ops.dot(momentum, momentum) or ops.dot(reference, reference):
        raise ValueError("momentum and reference must both be null")
    denominator = ops.dot(momentum, reference)
    if denominator == 0:
        raise ZeroDivisionError("reference is orthogonal to cut momentum")
    inverse_denominator = ops.inv(denominator)

    projected = []
    for index in range(ops.dimension):
        coordinate = ops.basis(index)
        projected.append(
            ops.add(
                coordinate,
                ops.scale(
                    -ops.dot(reference, coordinate) * inverse_denominator,
                    momentum,
                ),
                ops.scale(
                    -ops.dot(momentum, coordinate) * inverse_denominator,
                    reference,
                ),
            )
        )
    vectors = _independent_vectors(projected, ops.dimension - 2, ops.prime)
    gram = tuple(
        tuple(ops.dot(left, right) for right in vectors) for left in vectors
    )
    inverse_gram = _matrix_inverse(gram, ops.prime)
    return PhysicalBasis(
        momentum=tuple(momentum),
        reference=tuple(reference),
        vectors=vectors,
        inverse_gram=inverse_gram,
    )


def _basis_corner_matrix(
    ops: FFOps,
    momenta: Sequence[Vector],
    polarizations: Sequence[Vector],
    block: Sequence[int],
    loop_start: Vector,
    loop_end: Vector,
    left_basis: PhysicalBasis,
    right_basis: PhysicalBasis,
) -> Matrix:
    corner_momenta = (
        tuple(loop_start),
        *(tuple(momenta[index]) for index in block),
        ops.neg(loop_end),
    )
    if ops.add(*corner_momenta) != ops.zero():
        raise ValueError("corner momentum is not conserved")
    external_polarizations = tuple(polarizations[index] for index in block)
    return tuple(
        tuple(
            explicit_tree_amplitude(
                ops,
                corner_momenta,
                (left, *external_polarizations, right),
            )
            for right in right_basis.vectors
        )
        for left in left_basis.vectors
    )


def explicit_state_sum_cut(
    ops: FFOps,
    momenta: Sequence[Vector],
    polarizations: Sequence[Vector],
    blocks: Sequence[Sequence[int]],
    cuts: Sequence[Vector],
    factory: KinematicsFactory | None = None,
    references: Sequence[Vector] | None = None,
) -> int:
    """Evaluate a generalized cut using only explicit physical states.

    ``factory`` is needed only when references are not supplied.  Supplying
    references is preferable for deterministic T1/T2 comparisons.
    """
    if not blocks or len(blocks) != len(cuts):
        raise ValueError("cut blocks and momenta must have equal nonzero length")
    if len(momenta) != len(polarizations):
        raise ValueError("external momentum and polarization counts differ")
    if references is None:
        if factory is None:
            raise ValueError("a factory or explicit references are required")
        references = tuple(factory.reference_for(cut) for cut in cuts)
    if len(references) != len(cuts):
        raise ValueError("cut momenta and reference counts differ")

    bases = tuple(
        physical_polarization_basis(ops, cut, reference)
        for cut, reference in zip(cuts, references)
    )
    corners = tuple(
        _basis_corner_matrix(
            ops,
            momenta,
            polarizations,
            block,
            cuts[index],
            cuts[(index + 1) % len(cuts)],
            bases[index],
            bases[(index + 1) % len(cuts)],
        )
        for index, block in enumerate(blocks)
    )

    matrix = corners[0]
    for index in range(1, len(corners)):
        matrix = _matrix_multiply(matrix, bases[index].inverse_gram, ops.prime)
        matrix = _matrix_multiply(matrix, corners[index], ops.prime)
    matrix = _matrix_multiply(matrix, bases[0].inverse_gram, ops.prime)
    return sum(matrix[index][index] for index in range(len(matrix))) % ops.prime


__all__ = [
    "PhysicalBasis",
    "T2_BACKEND_ID",
    "explicit_state_sum_cut",
    "explicit_tree_amplitude",
    "physical_polarization_basis",
]
