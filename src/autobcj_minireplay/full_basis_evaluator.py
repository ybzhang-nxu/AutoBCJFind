"""Answer-blind exact evaluator for the full contact-quotient basis.

The module consumes only covariant basis descriptors and exact finite-field
vectors.  It has no artifact I/O and no dependency on any solved numerator,
known support, amplitude target, or current-formula implementation.
"""

from __future__ import annotations

from itertools import product
from typing import Any, Mapping, Sequence

from .stage04i.finite_field import FFOps, Vector


class FullBasisEvaluatorError(ValueError):
    """Raised for malformed exact kinematics or basis descriptors."""


def _validate_word(word: Sequence[int]) -> tuple[int, ...]:
    result = tuple(int(value) for value in word)
    if sorted(result) != [0, 1, 2, 3, 4]:
        raise FullBasisEvaluatorError("master_word must be a permutation of range(5)")
    return result


def _route_base(
    ops: FFOps,
    loop_momentum: Vector,
    momenta: Sequence[Vector],
    orientation: int,
    shift_coefficients: Sequence[int],
) -> Vector:
    if orientation not in (-1, 1):
        raise FullBasisEvaluatorError("loop_orientation must be +1 or -1")
    if len(shift_coefficients) != 5:
        raise FullBasisEvaluatorError("loop shift needs five external coefficients")
    terms = [(orientation, loop_momentum)]
    terms.extend((int(value), momentum) for value, momentum in zip(shift_coefficients, momenta))
    return ops.lincomb(terms)


def covariant_coordinates_from_vectors(
    *,
    prime: int,
    D_mom_ext: int,
    D_pol_ext: int,
    D_loop: int,
    D_spin: int,
    momenta: Sequence[Vector],
    polarizations: Sequence[Vector],
    loop_momentum: Vector,
    master_word: Sequence[int] = (0, 1, 2, 3, 4),
    loop_orientation: int = 1,
    loop_shift_coefficients: Sequence[int] = (0, 0, 0, 0, 0),
) -> dict[str, Any]:
    """Build the cyclic covariant coordinates for one routed master word.

    The four dimension labels have distinct roles.  Momentum, polarization and
    loop vectors have exact support bounds ``D_mom_ext``, ``D_pol_ext`` and
    ``D_loop``.  ``D_spin`` is propagated as the state-count/coefficient profile
    and never truncates vector support.  All vectors share one ambient space.
    """

    dimension_labels = {
        "D_mom_ext": D_mom_ext,
        "D_pol_ext": D_pol_ext,
        "D_loop": D_loop,
    }
    if any(
        not isinstance(value, int) or value < 4 or (value - 4) % 2
        for value in dimension_labels.values()
    ):
        raise FullBasisEvaluatorError(
            "vector support dimensions must be integers of the form 4+2m"
        )
    if not isinstance(D_spin, int):
        raise FullBasisEvaluatorError("D_spin must be an integer sampling profile")
    if len(momenta) != 5 or len(polarizations) != 5:
        raise FullBasisEvaluatorError("five momenta and five polarizations are required")
    dimension = len(loop_momentum)
    if dimension < max(D_mom_ext, D_pol_ext, D_loop) or (dimension - 4) % 2:
        raise FullBasisEvaluatorError("ambient dimension must be 4 plus an even number")
    if any(len(vector) != dimension for vector in (*momenta, *polarizations)):
        raise FullBasisEvaluatorError("all exact vectors must share the ambient dimension")
    ops = FFOps(prime, dimension)
    support_checks = (
        (momenta, D_mom_ext, "momentum"),
        (polarizations, D_pol_ext, "polarization"),
        ((loop_momentum,), D_loop, "loop"),
    )
    for vectors, support, label in support_checks:
        if any(any(component % prime for component in vector[support:]) for vector in vectors):
            raise FullBasisEvaluatorError(
                f"{label} vector has nonzero components beyond its declared support"
            )
    if ops.add(*tuple(momenta)) != ops.zero():
        raise FullBasisEvaluatorError("external momenta do not conserve exactly")
    if any(ops.dot(momentum, momentum) for momentum in momenta):
        raise FullBasisEvaluatorError("external momenta are not exactly massless")
    if any(ops.dot(momentum, polarization) for momentum, polarization in zip(momenta, polarizations)):
        raise FullBasisEvaluatorError("external polarizations are not exactly transverse")

    word = _validate_word(master_word)
    ordered_k = tuple(momenta[index] for index in word)
    ordered_e = tuple(polarizations[index] for index in word)
    base = _route_base(
        ops,
        loop_momentum,
        momenta,
        loop_orientation,
        loop_shift_coefficients,
    )
    routed: list[Vector] = []
    running = base
    for momentum in ordered_k:
        routed.append(running)
        running = ops.add(running, momentum)
    if running != base:
        raise FullBasisEvaluatorError("routed loop failed momentum-conservation closure")

    s = [2 * ops.dot(ordered_k[index], ordered_k[(index + 1) % 5]) % prime for index in range(5)]
    Y = [ops.dot(vector, vector) for vector in routed]
    L = [ops.dot(routed[index], ordered_e[index]) for index in range(5)]
    A: list[int] = []
    B: list[int] = []
    C: list[int] = []
    for index in range(5):
        epsilon = ordered_e[index]
        x1 = ops.dot(ordered_k[(index + 1) % 5], epsilon)
        x2 = ops.dot(ordered_k[(index + 2) % 5], epsilon)
        x3 = ops.dot(ordered_k[(index + 3) % 5], epsilon)
        x4 = ops.dot(ordered_k[(index + 4) % 5], epsilon)
        if (x1 + x2 + x3 + x4) % prime:
            raise FullBasisEvaluatorError("momentum-conservation polarization relation failed")
        A.append((x1 - x4) % prime)
        B.append((x2 - x3) % prime)
        C.append((x1 + x4) % prime)
    EE = {
        f"E{left + 1}{right + 1}": ops.dot(ordered_e[left], ordered_e[right])
        for left in range(5)
        for right in range(left + 1, 5)
    }
    factors = {
        **{f"L{index + 1}": value for index, value in enumerate(L)},
        **{f"A{index + 1}": value for index, value in enumerate(A)},
        **{f"B{index + 1}": value for index, value in enumerate(B)},
        **{f"C{index + 1}": value for index, value in enumerate(C)},
        **EE,
    }
    return {
        "prime": prime,
        "D_mom_ext": D_mom_ext,
        "D_pol_ext": D_pol_ext,
        "D_loop": D_loop,
        "D_spin": D_spin,
        "ambient_dimension": dimension,
        "master_word": list(word),
        "loop_orientation": loop_orientation,
        "loop_shift_coefficients": [int(value) for value in loop_shift_coefficients],
        "s": s,
        "Y": Y,
        "polarization_factors": factors,
    }


def evaluate_basis_column(column: Mapping[str, Any], coordinates: Mapping[str, Any]) -> int:
    """Evaluate one frozen standard quotient column."""

    prime = int(coordinates["prime"])
    value = 1
    contact_tag = column.get("contact_tag")
    if not isinstance(contact_tag, list) or len(contact_tag) not in (0, 1, 2):
        raise FullBasisEvaluatorError("invalid contact tag")
    Y = coordinates["Y"]
    for index in contact_tag:
        if not isinstance(index, int) or not 0 <= index < 5:
            raise FullBasisEvaluatorError("contact index outside range(5)")
        value = value * int(Y[index]) % prime
    residual = column.get("residual_factors")
    if not isinstance(residual, Mapping):
        raise FullBasisEvaluatorError("missing residual_factors")
    polarization = residual.get("polarization")
    s_exponents = residual.get("s_exponents")
    if not isinstance(polarization, list) or not isinstance(s_exponents, list) or len(s_exponents) != 5:
        raise FullBasisEvaluatorError("malformed residual factor record")
    factor_values = coordinates["polarization_factors"]
    for factor in polarization:
        if factor not in factor_values:
            raise FullBasisEvaluatorError(f"unknown polarization factor {factor!r}")
        value = value * int(factor_values[factor]) % prime
    for scalar, exponent in zip(coordinates["s"], s_exponents):
        if not isinstance(exponent, int) or exponent < 0:
            raise FullBasisEvaluatorError("s exponents must be nonnegative integers")
        value = value * pow(int(scalar), exponent, prime) % prime
    return value


def evaluate_basis_columns(
    columns: Sequence[Mapping[str, Any]],
    **vector_arguments: Any,
) -> tuple[int, ...]:
    """Evaluate an ordered standard basis at one exact routed point."""

    coordinates = covariant_coordinates_from_vectors(**vector_arguments)
    return tuple(evaluate_basis_column(column, coordinates) for column in columns)


def bracket_expand(tree: Any) -> dict[tuple[int, ...], int]:
    """Expand a nested Lie bracket into signed master words."""

    if isinstance(tree, int):
        if not 0 <= tree < 5:
            raise FullBasisEvaluatorError("tree leaves must lie in range(5)")
        return {(tree,): 1}
    if not isinstance(tree, (list, tuple)) or len(tree) != 2:
        raise FullBasisEvaluatorError("a bracket tree is a leaf or a binary pair")
    left = bracket_expand(tree[0])
    right = bracket_expand(tree[1])
    result: dict[tuple[int, ...], int] = {}
    for left_word, left_weight in left.items():
        for right_word, right_weight in right.items():
            direct = left_word + right_word
            reverse = right_word + left_word
            result[direct] = result.get(direct, 0) + left_weight * right_weight
            result[reverse] = result.get(reverse, 0) - right_weight * left_weight
    return {word: weight for word, weight in result.items() if weight}


def descendant_master_terms(corner_trees: Sequence[Any]) -> tuple[dict[str, Any], ...]:
    """Return the complete signed master-word expansion of cut-corner trees."""

    expansions = [tuple(bracket_expand(tree).items()) for tree in corner_trees]
    terms: dict[tuple[int, ...], int] = {}
    for choices in product(*expansions):
        word: tuple[int, ...] = ()
        weight = 1
        for subword, subweight in choices:
            word += subword
            weight *= subweight
        terms[word] = terms.get(word, 0) + weight
    return tuple(
        {"word": list(word), "weight": weight}
        for word, weight in sorted(terms.items())
        if weight
    )


def evaluate_descendant_basis_columns(
    columns: Sequence[Mapping[str, Any]],
    corner_trees: Sequence[Any],
    *,
    prime: int,
    D_mom_ext: int,
    D_pol_ext: int,
    D_loop: int,
    D_spin: int,
    momenta: Sequence[Vector],
    polarizations: Sequence[Vector],
    loop_momentum: Vector,
    loop_orientation: int = 1,
    loop_shift_coefficients: Sequence[int] = (0, 0, 0, 0, 0),
) -> tuple[int, ...]:
    """Evaluate every standard column through a full tree-bracket descendant."""

    totals = [0] * len(columns)
    for term in descendant_master_terms(corner_trees):
        values = evaluate_basis_columns(
            columns,
            prime=prime,
            D_mom_ext=D_mom_ext,
            D_pol_ext=D_pol_ext,
            D_loop=D_loop,
            D_spin=D_spin,
            momenta=momenta,
            polarizations=polarizations,
            loop_momentum=loop_momentum,
            master_word=term["word"],
            loop_orientation=loop_orientation,
            loop_shift_coefficients=loop_shift_coefficients,
        )
        totals = [
            (total + term["weight"] * value) % prime
            for total, value in zip(totals, values)
        ]
    return tuple(totals)


__all__ = [
    "FullBasisEvaluatorError",
    "bracket_expand",
    "covariant_coordinates_from_vectors",
    "descendant_master_terms",
    "evaluate_basis_column",
    "evaluate_basis_columns",
    "evaluate_descendant_basis_columns",
]
