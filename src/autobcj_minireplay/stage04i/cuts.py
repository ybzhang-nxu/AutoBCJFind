"""Exact color-ordered tree, physical-state, and cubic-residue cut compiler."""
from __future__ import annotations

import collections
import functools
import itertools
from typing import Callable, Sequence

from .finite_field import FFOps, KinematicsFactory, Matrix, Vector, solve_cut_loop

Tree = int | tuple["Tree", "Tree"]
NumeratorFunction = Callable[[Sequence[Vector], Sequence[Vector], Vector], int]


def tree_amplitude(
    ops: FFOps,
    momenta: Sequence[Vector],
    polarizations: Sequence[Vector],
) -> int:
    """Color-ordered YM tree amplitude with A3=V3/2 and A4=V4/4."""
    if len(momenta) != len(polarizations) or len(momenta) < 3:
        raise ValueError("tree inputs must have equal length and at least three legs")
    half = ops.scalar(1, 2)
    quarter = ops.scalar(1, 4)
    zero = ops.zero()

    @functools.lru_cache(None)
    def momentum(indices: tuple[int, ...]) -> Vector:
        return ops.add(*(momenta[i] for i in indices))

    @functools.lru_cache(None)
    def current(indices: tuple[int, ...]) -> Vector:
        if len(indices) == 1:
            return polarizations[indices[0]]
        total = zero
        total_momentum = momentum(indices)
        for split in range(1, len(indices)):
            left_indices, right_indices = indices[:split], indices[split:]
            left_current, right_current = current(left_indices), current(right_indices)
            left_momentum, right_momentum = momentum(left_indices), momentum(right_indices)
            root_momentum = ops.neg(total_momentum)
            vertex = ops.scale(
                half,
                ops.add(
                    ops.scale(ops.dot(ops.sub(root_momentum, left_momentum), right_current), left_current),
                    ops.scale(ops.dot(left_current, right_current), ops.sub(left_momentum, right_momentum)),
                    ops.scale(ops.dot(ops.sub(right_momentum, root_momentum), left_current), right_current),
                ),
            )
            total = ops.add(total, vertex)
        for first in range(1, len(indices) - 1):
            for second in range(first + 1, len(indices)):
                a = current(indices[:first])
                b = current(indices[first:second])
                c = current(indices[second:])
                vertex = ops.scale(
                    quarter,
                    ops.add(
                        ops.scale(2 * ops.dot(a, c), b),
                        ops.scale(-ops.dot(b, c), a),
                        ops.scale(-ops.dot(a, b), c),
                    ),
                )
                total = ops.add(total, vertex)
        denominator = ops.dot(total_momentum, total_momentum)
        if denominator == 0:
            raise ZeroDivisionError(f"on-shell internal Berends-Giele current {indices}")
        return ops.scale(ops.inv(denominator), total)

    root_indices = tuple(range(len(momenta) - 1))
    root_momentum = momenta[-1]
    total = zero
    for split in range(1, len(root_indices)):
        left_indices, right_indices = root_indices[:split], root_indices[split:]
        left_current, right_current = current(left_indices), current(right_indices)
        left_momentum, right_momentum = momentum(left_indices), momentum(right_indices)
        vertex = ops.scale(
            half,
            ops.add(
                ops.scale(ops.dot(ops.sub(root_momentum, left_momentum), right_current), left_current),
                ops.scale(ops.dot(left_current, right_current), ops.sub(left_momentum, right_momentum)),
                ops.scale(ops.dot(ops.sub(right_momentum, root_momentum), left_current), right_current),
            ),
        )
        total = ops.add(total, vertex)
    for first in range(1, len(root_indices) - 1):
        for second in range(first + 1, len(root_indices)):
            a = current(root_indices[:first])
            b = current(root_indices[first:second])
            c = current(root_indices[second:])
            vertex = ops.scale(
                quarter,
                ops.add(
                    ops.scale(2 * ops.dot(a, c), b),
                    ops.scale(-ops.dot(b, c), a),
                    ops.scale(-ops.dot(a, b), c),
                ),
            )
            total = ops.add(total, vertex)
    return ops.dot(polarizations[-1], total) % ops.prime


def physical_projector(ops: FFOps, momentum: Vector, reference: Vector) -> Matrix:
    denominator = ops.dot(momentum, reference)
    if denominator == 0:
        raise ZeroDivisionError("projector reference is orthogonal to cut momentum")
    inverse = ops.inv(denominator)
    metric = ops.metric_upper_matrix()
    qr = ops.outer(momentum, reference)
    rq = ops.outer(reference, momentum)
    return tuple(
        tuple((metric[i][j] - (qr[i][j] + rq[i][j]) * inverse) % ops.prime for j in range(ops.dimension))
        for i in range(ops.dimension)
    )


def tree_corner_tensor(
    ops: FFOps,
    momenta: Sequence[Vector],
    polarizations: Sequence[Vector],
    block: Sequence[int],
    loop_start: Vector,
    loop_end: Vector,
) -> Matrix:
    corner_momenta = (loop_start,) + tuple(momenta[i] for i in block) + (ops.neg(loop_end),)
    if ops.add(*corner_momenta) != ops.zero():
        raise ValueError("corner momentum is not conserved")
    tensor = [[0] * ops.dimension for _ in range(ops.dimension)]
    for left_index in range(ops.dimension):
        for right_index in range(ops.dimension):
            corner_polarizations = (
                (ops.basis(left_index),)
                + tuple(polarizations[i] for i in block)
                + (ops.basis(right_index),)
            )
            tensor[left_index][right_index] = tree_amplitude(
                ops, corner_momenta, corner_polarizations
            )
    return tuple(tuple(row) for row in tensor)


def state_sum_cut(
    ops: FFOps,
    momenta: Sequence[Vector],
    polarizations: Sequence[Vector],
    blocks: Sequence[Sequence[int]],
    cuts: Sequence[Vector],
    factory: KinematicsFactory,
    references: Sequence[Vector] | None = None,
) -> int:
    corner_tensors = [
        tree_corner_tensor(
            ops,
            momenta,
            polarizations,
            block,
            cuts[index],
            cuts[(index + 1) % len(blocks)],
        )
        for index, block in enumerate(blocks)
    ]
    if references is None:
        references = tuple(factory.reference_for(cut) for cut in cuts)
    projectors = [
        physical_projector(ops, cut, reference)
        for cut, reference in zip(cuts, references)
    ]
    matrix = corner_tensors[0]
    for index in range(1, len(blocks)):
        matrix = ops.mat_mul(matrix, projectors[index])
        matrix = ops.mat_mul(matrix, corner_tensors[index])
    matrix = ops.mat_mul(matrix, projectors[0])
    return ops.mat_trace(matrix)


@functools.lru_cache(None)
def rooted_trees(labels: tuple[int, ...]) -> tuple[Tree, ...]:
    if len(labels) == 1:
        return (labels[0],)
    result: list[Tree] = []
    for split in range(1, len(labels)):
        for left in rooted_trees(labels[:split]):
            for right in rooted_trees(labels[split:]):
                result.append((left, right))
    return tuple(result)


def tree_leaves(tree: Tree) -> tuple[int, ...]:
    if isinstance(tree, int):
        return (tree,)
    return tree_leaves(tree[0]) + tree_leaves(tree[1])


def tree_denominator(ops: FFOps, momenta: Sequence[Vector], tree: Tree) -> int:
    if isinstance(tree, int):
        return 1
    total_momentum = ops.add(*(momenta[i] for i in tree_leaves(tree)))
    return (
        ops.dot(total_momentum, total_momentum)
        * tree_denominator(ops, momenta, tree[0])
        * tree_denominator(ops, momenta, tree[1])
    ) % ops.prime


@functools.lru_cache(None)
def bracket_expand(tree: Tree) -> dict[tuple[int, ...], int]:
    if isinstance(tree, int):
        return {(tree,): 1}
    left, right = tree
    left_expansion = bracket_expand(left)
    right_expansion = bracket_expand(right)
    result: collections.defaultdict[tuple[int, ...], int] = collections.defaultdict(int)
    for left_word, left_coefficient in left_expansion.items():
        for right_word, right_coefficient in right_expansion.items():
            result[left_word + right_word] += left_coefficient * right_coefficient
            result[right_word + left_word] -= right_coefficient * left_coefficient
    return dict(result)


def contiguous_compositions(sequence: Sequence[int]):
    sequence = tuple(sequence)
    for mask in range(1 << (len(sequence) - 1)):
        groups = []
        start = 0
        for index in range(len(sequence) - 1):
            if (mask >> index) & 1:
                groups.append(sequence[start : index + 1])
                start = index + 1
        groups.append(sequence[start:])
        yield tuple(groups)


def corner_graph_terms(
    ops: FFOps,
    momenta: Sequence[Vector],
    block: Sequence[int],
    loop_start: Vector,
) -> list[tuple[tuple[Tree, ...], int]]:
    """All planar cubic tree resolutions of one cut corner."""
    result = []
    for groups in contiguous_compositions(block):
        path_denominator = 1
        prefix: list[int] = []
        for group in groups[:-1]:
            prefix.extend(group)
            momentum = ops.add(loop_start, *(momenta[i] for i in prefix))
            path_denominator = path_denominator * ops.dot(momentum, momentum) % ops.prime
        choices = [rooted_trees(tuple(group)) for group in groups]
        for trees in itertools.product(*choices):
            denominator = path_denominator
            for tree in trees:
                denominator = denominator * tree_denominator(ops, momenta, tree) % ops.prime
            result.append((tuple(trees), denominator))
    return result


def graph_numerator(
    numerator: NumeratorFunction,
    momenta: Sequence[Vector],
    polarizations: Sequence[Vector],
    loop: Vector,
    corner_trees: Sequence[Tree],
    prime: int,
) -> int:
    expansions = [bracket_expand(tree) for tree in corner_trees]
    total = 0
    for choices in itertools.product(*(list(expansion.items()) for expansion in expansions)):
        word: tuple[int, ...] = ()
        coefficient = 1
        for subword, subcoefficient in choices:
            word += subword
            coefficient *= subcoefficient
        reordered_momenta = tuple(momenta[i] for i in word)
        reordered_polarizations = tuple(polarizations[i] for i in word)
        total = (
            total + coefficient * numerator(reordered_momenta, reordered_polarizations, loop)
        ) % prime
    return total


def cut_lhs(
    ops: FFOps,
    numerator: NumeratorFunction,
    momenta: Sequence[Vector],
    polarizations: Sequence[Vector],
    blocks: Sequence[Sequence[int]],
    cuts: Sequence[Vector],
) -> tuple[int, int]:
    corner_terms = [
        corner_graph_terms(ops, momenta, block, cuts[index])
        for index, block in enumerate(blocks)
    ]
    total = 0
    graph_count = 0
    for combination in itertools.product(*corner_terms):
        trees = tuple(tree for corner, _ in combination for tree in corner)
        denominator = 1
        for _, factor in combination:
            denominator = denominator * factor % ops.prime
        if denominator == 0:
            raise ZeroDivisionError("an uncut cubic propagator vanished")
        total = (
            total
            + graph_numerator(
                numerator,
                momenta,
                polarizations,
                cuts[0],
                trees,
                ops.prime,
            )
            * ops.inv(denominator)
        ) % ops.prime
        graph_count += 1
    return total, graph_count


def partition_by_sizes(multiplicity: int, sizes: Sequence[int]) -> tuple[tuple[int, ...], ...]:
    if sum(sizes) != multiplicity or any(size <= 0 for size in sizes):
        raise ValueError("invalid ordered composition")
    result = []
    start = 0
    for size in sizes:
        result.append(tuple(range(start, start + size)))
        start += size
    return tuple(result)


def positive_compositions(total: int, parts: int) -> list[tuple[int, ...]]:
    return [
        sizes
        for sizes in itertools.product(range(1, total + 1), repeat=parts)
        if sum(sizes) == total
    ]


def five_point_cut_sizes() -> list[tuple[int, ...]]:
    """Non-scaleless rooted cut types used in integrated mode."""
    return (
        [(1, 1, 1, 1, 1)]
        + positive_compositions(5, 4)
        + positive_compositions(5, 3)
        + [(2, 3), (3, 2)]
    )


def validate_five_point_suite(
    prime: int,
    dimension: int,
    sample_count: int,
    seed: int,
    variant: str = "strict",
) -> dict:
    from .five_point import FivePointNumerator

    ops = FFOps(prime, dimension)
    evaluator = FivePointNumerator(ops)
    failures = []
    checked = 0
    for sample in range(sample_count):
        factory = KinematicsFactory(ops, seed + sample)
        momenta = factory.massless(5)
        polarizations = tuple(factory.transverse(k) for k in momenta)
        for sizes in five_point_cut_sizes():
            blocks = partition_by_sizes(5, sizes)
            _, cuts = solve_cut_loop(factory, momenta, blocks)
            try:
                lhs, graph_count = cut_lhs(
                    ops,
                    lambda k, e, l: evaluator.evaluate(k, e, l, variant),
                    momenta,
                    polarizations,
                    blocks,
                    cuts,
                )
                rhs = state_sum_cut(ops, momenta, polarizations, blocks, cuts, factory)
            except ZeroDivisionError as error:
                failures.append(
                    {
                        "sample": sample,
                        "sizes": list(sizes),
                        "error": str(error),
                    }
                )
                continue
            checked += 1
            if lhs != rhs:
                failures.append(
                    {
                        "sample": sample,
                        "sizes": list(sizes),
                        "graph_count": graph_count,
                        "lhs": lhs,
                        "rhs": rhs,
                        "residual": (lhs - rhs) % prime,
                    }
                )
    return {
        "prime": prime,
        "dimension": dimension,
        "sample_count": sample_count,
        "seed": seed,
        "variant": variant,
        "checked": checked,
        "passed": checked - len([x for x in failures if "residual" in x]),
        "failures": failures,
    }
