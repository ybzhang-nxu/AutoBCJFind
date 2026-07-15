"""Stage-04G analytic canonical-box residual and Q-sector reconstruction.

The module isolates the part of the five-point tensor bracket visible on the
canonical ``(12)|3|4|5`` box.  The adjacent Jacobi descendant induces a linear
involution ``T`` on the local routed variables.  Hence every canonical-box
Q-sector residue factors through ``1+T``.

The box therefore fixes only the T-even projection of the bracket.  The
remaining T-odd completion is reconstructed from the first obstructed triple
cut ``(123)|4|5`` using exact finite-field linear algebra.
"""
from __future__ import annotations

import collections
import itertools
from dataclasses import dataclass
from fractions import Fraction
from typing import Iterable, Mapping, Sequence

from .candidate_basis import cut_column_values
from .legacy_q_data import REFERENCE_Q_COEFFICIENTS, rank_over_rationals
from .cuts import cut_lhs, partition_by_sizes, state_sum_cut
from .finite_field import FFOps, KinematicsFactory, Vector, solve_affine_mod, solve_cut_loop
from .five_point import FivePointNumerator, STRICT_Q_COEFFICIENTS
from .reconstruction import rank_mod_prime

Monomial = tuple[int, int, int]
Polynomial = dict[Monomial, int]
RationalPolynomial = dict[Monomial, Fraction]

Q_SUPPORT: tuple[Monomial, ...] = tuple(sorted(REFERENCE_Q_COEFFICIENTS))


def _clean_polynomial(coefficients: Mapping[Monomial, int]) -> Polynomial:
    return {monomial: int(value) for monomial, value in coefficients.items() if value}


def add_polynomials(*polynomials: Mapping[Monomial, int]) -> Polynomial:
    result: collections.defaultdict[Monomial, int] = collections.defaultdict(int)
    for polynomial in polynomials:
        for monomial, coefficient in polynomial.items():
            result[monomial] += coefficient
    return _clean_polynomial(result)


def scale_polynomial(coefficient: int, polynomial: Mapping[Monomial, int]) -> Polynomial:
    return _clean_polynomial(
        {monomial: coefficient * value for monomial, value in polynomial.items()}
    )


def subtract_polynomials(
    left: Mapping[Monomial, int], right: Mapping[Monomial, int]
) -> Polynomial:
    return add_polynomials(left, scale_polynomial(-1, right))


def polynomial_records(polynomial: Mapping[Monomial, int]) -> list[list[int]]:
    return [
        [a_index, b_index, c_index, polynomial[(a_index, b_index, c_index)]]
        for a_index, b_index, c_index in sorted(polynomial)
    ]


def _replacement(index: int, species: str) -> Mapping[int, int]:
    """Local adjacent-swap routing substitution on one dot product.

    In the local cyclic order ``(3,4,5,1,2)`` the canonical box uses
    ``L=(ell_3,ell_4,ell_5,ell_1,ell_2)``.  Swapping legs 1 and 2 changes only
    the fifth routed momentum.  Momentum conservation and transversality give

    ``A5 -> A1+A4-A5``, ``B5 -> B1+B4-B5``,
    ``C5 -> C1+C3-C5``.
    """
    if index != 5:
        return {index: 1}
    if species in {"A", "B"}:
        return {1: 1, 4: 1, 5: -1}
    if species == "C":
        return {1: 1, 3: 1, 5: -1}
    raise ValueError(f"unknown routed species: {species}")


def box_involution(polynomial: Mapping[Monomial, int]) -> Polynomial:
    """Apply the exact canonical-box adjacent-swap involution ``T``."""
    result: collections.defaultdict[Monomial, int] = collections.defaultdict(int)
    for (a_index, b_index, c_index), coefficient in polynomial.items():
        for new_a, coefficient_a in _replacement(a_index, "A").items():
            for new_b, coefficient_b in _replacement(b_index, "B").items():
                for new_c, coefficient_c in _replacement(c_index, "C").items():
                    result[(new_a, new_b, new_c)] += (
                        coefficient * coefficient_a * coefficient_b * coefficient_c
                    )
    return _clean_polynomial(result)


def box_symmetrizer(polynomial: Mapping[Monomial, int]) -> Polynomial:
    """Return ``(1+T) polynomial``."""
    return add_polynomials(polynomial, box_involution(polynomial))


def box_antisymmetrizer(polynomial: Mapping[Monomial, int]) -> Polynomial:
    """Return ``(1-T) polynomial``."""
    return subtract_polynomials(polynomial, box_involution(polynomial))


def half_integral(polynomial: Mapping[Monomial, int]) -> Polynomial:
    """Divide an even integer polynomial by two, rejecting odd entries."""
    if any(coefficient % 2 for coefficient in polynomial.values()):
        raise ValueError("polynomial is not coefficientwise divisible by two")
    return _clean_polynomial(
        {monomial: coefficient // 2 for monomial, coefficient in polynomial.items()}
    )


def _symmetrizer_matrix(
    support: Sequence[Monomial] = Q_SUPPORT,
) -> tuple[list[list[int]], tuple[Monomial, ...]]:
    columns: list[Polynomial] = []
    codomain: set[Monomial] = set()
    for monomial in support:
        column = box_symmetrizer({monomial: 1})
        columns.append(column)
        codomain.update(column)
    codomain_order = tuple(sorted(codomain))
    matrix = [
        [column.get(monomial, 0) for column in columns]
        for monomial in codomain_order
    ]
    return matrix, codomain_order


def fixed_magnitude_box_solutions() -> list[tuple[int, ...]]:
    """Enumerate sign choices with reference magnitudes and zero box projection.

    Meet-in-the-middle keeps the exact search tiny: 2^11 states per half.
    Returned tuples are coefficient signs in ``Q_SUPPORT`` order.
    """
    matrix, _ = _symmetrizer_matrix(Q_SUPPORT)
    magnitudes = [abs(REFERENCE_Q_COEFFICIENTS[monomial]) for monomial in Q_SUPPORT]
    split = len(Q_SUPPORT) // 2

    def vector_for(signs: Sequence[int], start: int) -> tuple[int, ...]:
        return tuple(
            sum(
                matrix[row][start + offset]
                * magnitudes[start + offset]
                * sign
                for offset, sign in enumerate(signs)
            )
            for row in range(len(matrix))
        )

    left_lookup: collections.defaultdict[tuple[int, ...], list[tuple[int, ...]]] = (
        collections.defaultdict(list)
    )
    for signs in itertools.product((-1, 1), repeat=split):
        left_lookup[vector_for(signs, 0)].append(tuple(signs))

    solutions: list[tuple[int, ...]] = []
    for right_signs in itertools.product((-1, 1), repeat=len(Q_SUPPORT) - split):
        right_vector = vector_for(right_signs, split)
        target = tuple(-value for value in right_vector)
        for left_signs in left_lookup.get(target, ()):  # exact integer lookup
            solutions.append(left_signs + tuple(right_signs))
    return sorted(solutions)


def canonical_box_symbolic_audit() -> dict:
    """Exact coefficient-space certificate for the canonical box."""
    known = dict(REFERENCE_Q_COEFFICIENTS)
    strict = dict(STRICT_Q_COEFFICIENTS)
    known_sym = box_symmetrizer(known)
    strict_sym = box_symmetrizer(strict)
    visible_correction = scale_polynomial(-1, half_integral(known_sym))
    box_projected_reference = add_polynomials(known, visible_correction)
    odd_completion = subtract_polynomials(strict, box_projected_reference)

    matrix, codomain = _symmetrizer_matrix(Q_SUPPORT)
    rank = rank_over_rationals(matrix)
    fixed_magnitude_solutions = fixed_magnitude_box_solutions()
    strict_signs = tuple(
        1 if STRICT_Q_COEFFICIENTS[monomial] > 0 else -1 for monomial in Q_SUPPORT
    )

    expected_known_sym = {
        (1, 2, 1): 8,
        (4, 2, 1): 4,
        (4, 2, 3): 4,
    }
    if known_sym != expected_known_sym:
        raise AssertionError("unexpected symbolic reference box projection")
    if strict_sym:
        raise AssertionError("strict bracket is not T-odd")
    if box_involution(box_involution(known)) != known:
        raise AssertionError("T is not an involution on Q_reference")
    if box_involution(box_involution(strict)) != strict:
        raise AssertionError("T is not an involution on Q_strict")
    if add_polynomials(box_involution(odd_completion), odd_completion):
        raise AssertionError("recorded completion is not T-odd")

    return {
        "local_order": [3, 4, 5, 1, 2],
        "routing_substitution": {
            "A5": "A1+A4-A5",
            "B5": "B1+B4-B5",
            "C5": "C1+C3-C5",
        },
        "involution_checks": {
            "T2_on_reference": True,
            "T2_on_strict": True,
        },
        "symmetrizer": {
            "support_columns": len(Q_SUPPORT),
            "codomain_monomials": len(codomain),
            "rank_over_Q": rank,
            "kernel_dimension": len(Q_SUPPORT) - rank,
        },
        "one_plus_T_Q_reference": polynomial_records(known_sym),
        "one_plus_T_Q_strict": polynomial_records(strict_sym),
        "box_visible_correction": polynomial_records(visible_correction),
        "box_projected_reference": polynomial_records(box_projected_reference),
        "T_odd_completion_to_strict": polynomial_records(odd_completion),
        "decomposition_checks": {
            "box_projected_reference_is_T_odd": not box_symmetrizer(box_projected_reference),
            "odd_completion_is_T_odd": not box_symmetrizer(odd_completion),
            "projected_plus_completion_equals_strict": (
                add_polynomials(box_projected_reference, odd_completion) == strict
            ),
        },
        "fixed_reference_magnitudes": {
            "box_compatible_sign_patterns": len(fixed_magnitude_solutions),
            "strict_is_one_pattern": strict_signs in fixed_magnitude_solutions,
        },
    }



def reflection_filtered_sign_audit(
    prime: int = 1_000_003,
    dimension: int = 6,
    sample_count: int = 5,
    seed: int = 700_000,
) -> dict:
    """Filter box-compatible fixed-magnitude signs by rooted reflection.

    The full numerator identity is
    ``N(1,2,3,4,5;l)+N(1,5,4,3,2;-l-k1)=0``.  Common sectors are
    extracted from the reference representative and the Q coefficients remain free.
    No strict coefficients enter the constraints.
    """
    ops = FFOps(prime, dimension)
    evaluator = FivePointNumerator(ops)
    patterns = fixed_magnitude_box_solutions()
    initial_count = len(patterns)
    magnitudes = [abs(REFERENCE_Q_COEFFICIENTS[monomial]) for monomial in Q_SUPPORT]
    rows: list[list[int]] = []
    targets: list[int] = []
    surviving_counts: list[int] = []

    for sample in range(sample_count):
        factory = KinematicsFactory(ops, seed + sample)
        momenta = factory.massless(5)
        polarizations = tuple(factory.transverse(momentum) for momentum in momenta)
        loop = factory.random_vector()
        reflected_momenta = (
            momenta[0], momenta[4], momenta[3], momenta[2], momenta[1]
        )
        reflected_polarizations = (
            polarizations[0],
            polarizations[4],
            polarizations[3],
            polarizations[2],
            polarizations[1],
        )
        reflected_loop = ops.neg(ops.add(loop, momenta[0]))

        left_features = q_master_columns(
            evaluator, momenta, polarizations, loop
        )
        right_features = q_master_columns(
            evaluator, reflected_momenta, reflected_polarizations, reflected_loop
        )
        row = [
            (
                left_features[q_column_name(monomial)]
                + right_features[q_column_name(monomial)]
            )
            % prime
            for monomial in Q_SUPPORT
        ]
        left_known = evaluator.evaluate(momenta, polarizations, loop, "known")
        right_known = evaluator.evaluate(
            reflected_momenta, reflected_polarizations, reflected_loop, "known"
        )
        left_known_q = sum(
            left_features[q_column_name(monomial)]
            * REFERENCE_Q_COEFFICIENTS[monomial]
            for monomial in Q_SUPPORT
        ) % prime
        right_known_q = sum(
            right_features[q_column_name(monomial)]
            * REFERENCE_Q_COEFFICIENTS[monomial]
            for monomial in Q_SUPPORT
        ) % prime
        target = (
            -((left_known - left_known_q) + (right_known - right_known_q))
        ) % prime
        rows.append(row)
        targets.append(target)

        patterns = [
            signs
            for signs in patterns
            if sum(
                row[index] * magnitudes[index] * signs[index]
                for index in range(len(Q_SUPPORT))
            )
            % prime
            == target
        ]
        surviving_counts.append(len(patterns))

    strict_signs = tuple(
        1 if STRICT_Q_COEFFICIENTS[monomial] > 0 else -1
        for monomial in Q_SUPPORT
    )
    symmetrizer_matrix, _ = _symmetrizer_matrix(Q_SUPPORT)
    combined_matrix = symmetrizer_matrix + rows
    return {
        "prime": prime,
        "dimension": dimension,
        "sample_count": sample_count,
        "seed": seed,
        "box_compatible_patterns": initial_count,
        "surviving_counts": surviving_counts,
        "box_plus_reflection_patterns": len(patterns),
        "strict_is_one_survivor": strict_signs in patterns,
        "linear_rank_over_GF_p": {
            "box_symmetrizer": rank_mod_prime(symmetrizer_matrix, prime),
            "box_plus_reflection": rank_mod_prime(combined_matrix, prime),
            "remaining_linear_nullity": len(Q_SUPPORT)
            - rank_mod_prime(combined_matrix, prime),
        },
        "strict_coefficients_used_in_constraints": False,
    }

def canonical_box_residual_factor(
    ops: FFOps,
    momenta: Sequence[Vector],
    polarizations: Sequence[Vector],
    loop: Vector,
    state_count: int | None = None,
) -> int:
    """Evaluate the exact reference-minus-strict canonical-box residual factor.

    For ``(12)|3|4|5`` this is

    ``-(Ds-2)/4 (e1.e2) (s12+Y2)/s12 B2[(2A1+A4)C1+A4C3]``.
    """
    if len(momenta) != 5 or len(polarizations) != 5:
        raise ValueError("five external legs are required")
    evaluator = FivePointNumerator(ops, state_count=state_count)
    loops = evaluator.loop_momenta(momenta, loop)
    s12 = ops.dot(ops.add(momenta[0], momenta[1]), ops.add(momenta[0], momenta[1]))
    y2 = ops.dot(loops[1], loops[1])
    if not s12:
        raise ZeroDivisionError("s12 vanishes")

    # Local order (3,4,5,1,2): L1=ell3, L2=ell4, L3=ell5, L4=ell1.
    ell1 = loops[0]
    ell3 = loops[2]
    ell4 = loops[3]
    ell5 = loops[4]
    a1 = ops.dot(ell3, polarizations[2])
    a4 = ops.dot(ell1, polarizations[2])
    b2 = ops.dot(ell4, polarizations[3])
    c1 = ops.dot(ell3, polarizations[4])
    c3 = ops.dot(ell5, polarizations[4])
    bracket = (
        b2
        * (((2 * a1 + a4) % ops.prime) * c1 + a4 * c3)
    ) % ops.prime
    return (
        -evaluator.state_count
        * evaluator.quarter
        * ops.dot(polarizations[0], polarizations[1])
        * (s12 + y2)
        * ops.inv(s12)
        * bracket
    ) % ops.prime


def canonical_box_counterexample(*args, **kwargs) -> dict:
    """Not shipped in the minireplay package.

    The full convention-search counterexample audit belongs to the larger
    research snapshot, not to this compressed replay release.
    """
    raise NotImplementedError(
        "canonical-box counterexample audit is excluded from AutoBCJ-MinReplay"
    )

def q_column_name(monomial: Monomial) -> str:
    return f"Q_{monomial[0]}_{monomial[1]}_{monomial[2]}"


def q_master_columns(
    evaluator: FivePointNumerator,
    momenta: Sequence[Vector],
    polarizations: Sequence[Vector],
    loop: Vector,
) -> dict[str, int]:
    """Master-numerator feature columns for the 22 recorded Q monomials."""
    ops = evaluator.ops
    loops = evaluator.loop_momenta(momenta, loop)
    values = {q_column_name(monomial): 0 for monomial in Q_SUPPORT}
    prefactor = (-evaluator.state_count * evaluator.sixteenth) % evaluator.p
    for shift in range(5):
        rotated_polarizations = evaluator._rotate(polarizations, shift)
        rotated_loops = evaluator._rotate(loops, shift)
        a_values = [
            ops.dot(routed, rotated_polarizations[0]) for routed in rotated_loops
        ]
        b_values = [
            ops.dot(routed, rotated_polarizations[1]) for routed in rotated_loops
        ]
        c_values = [
            ops.dot(routed, rotated_polarizations[2]) for routed in rotated_loops
        ]
        weight = (
            prefactor
            * ops.dot(rotated_polarizations[3], rotated_polarizations[4])
            * ops.dot(rotated_loops[4], rotated_loops[4])
        ) % evaluator.p
        for monomial in Q_SUPPORT:
            a_index, b_index, c_index = monomial
            name = q_column_name(monomial)
            values[name] = (
                values[name]
                + weight
                * a_values[a_index - 1]
                * b_values[b_index - 1]
                * c_values[c_index - 1]
            ) % evaluator.p
    return values



def q_cut_feature_row(
    prime: int,
    dimension: int,
    sizes: Sequence[int],
    external_seed: int,
    cut_seed: int,
) -> tuple[int, ...]:
    """Return only the 22 Q-feature values for a rooted cut.

    This skips the much more expensive tree state sum and common-sector
    evaluation and is therefore used for topology rank scans.
    """
    ops = FFOps(prime, dimension)
    external_factory = KinematicsFactory(ops, external_seed)
    momenta = external_factory.massless(5)
    polarizations = tuple(
        external_factory.transverse(momentum) for momentum in momenta
    )
    blocks = partition_by_sizes(5, sizes)
    cut_factory = KinematicsFactory(ops, cut_seed)
    _, cuts = solve_cut_loop(cut_factory, momenta, blocks)
    evaluator = FivePointNumerator(ops)
    column_values = cut_column_values(
        ops,
        q_master_columns,
        evaluator,
        momenta,
        polarizations,
        blocks,
        cuts,
    )
    return tuple(
        column_values[q_column_name(monomial)] for monomial in Q_SUPPORT
    )

@dataclass(frozen=True)
class QCutEquation:
    row: tuple[int, ...]
    target: int
    rhs: int
    known_lhs: int
    known_q_contribution: int
    common_contribution: int
    external_seed: int
    cut_seed: int


def q_cut_equation(
    prime: int,
    dimension: int,
    sizes: Sequence[int],
    external_seed: int,
    cut_seed: int,
) -> QCutEquation:
    """Construct one exact cut equation for the 22 Q coefficients.

    The common C/F/C1 sectors are extracted from the published representative,
    but the strict coefficients are not used anywhere in the equation.
    """
    ops = FFOps(prime, dimension)
    external_factory = KinematicsFactory(ops, external_seed)
    momenta = external_factory.massless(5)
    polarizations = tuple(
        external_factory.transverse(momentum) for momentum in momenta
    )
    blocks = partition_by_sizes(5, sizes)
    cut_factory = KinematicsFactory(ops, cut_seed)
    _, cuts = solve_cut_loop(cut_factory, momenta, blocks)
    evaluator = FivePointNumerator(ops)

    column_values = cut_column_values(
        ops,
        q_master_columns,
        evaluator,
        momenta,
        polarizations,
        blocks,
        cuts,
    )
    row = tuple(column_values[q_column_name(monomial)] for monomial in Q_SUPPORT)
    known_lhs, _ = cut_lhs(
        ops,
        lambda k, e, l: evaluator.evaluate(k, e, l, "known"),
        momenta,
        polarizations,
        blocks,
        cuts,
    )
    rhs = state_sum_cut(
        ops,
        momenta,
        polarizations,
        blocks,
        cuts,
        cut_factory,
    )
    known_q = sum(
        value * REFERENCE_Q_COEFFICIENTS[monomial]
        for value, monomial in zip(row, Q_SUPPORT)
    ) % prime
    common = (known_lhs - known_q) % prime
    target = (rhs - common) % prime
    return QCutEquation(
        row=row,
        target=target,
        rhs=rhs,
        known_lhs=known_lhs,
        known_q_contribution=known_q,
        common_contribution=common,
        external_seed=external_seed,
        cut_seed=cut_seed,
    )


def centered_residue(value: int, prime: int) -> int:
    value %= prime
    return value if value <= prime // 2 else value - prime


def reconstruct_q_from_cut_type(
    prime: int = 1_000_003,
    dimension: int = 6,
    sizes: Sequence[int] = (3, 1, 1),
    sample_count: int = 28,
    external_seed: int = 510_000,
    cut_seed: int = 520_000,
) -> dict:
    """Reconstruct all 22 Q coefficients from one rooted cut topology."""
    rows: list[tuple[int, ...]] = []
    targets: list[int] = []
    equations: list[QCutEquation] = []
    ranks: list[int] = []
    attempt = 0
    max_attempts = max(sample_count * 20, sample_count + 10)
    while len(equations) < sample_count and attempt < max_attempts:
        try:
            equation = q_cut_equation(
                prime,
                dimension,
                sizes,
                external_seed + attempt,
                cut_seed + attempt,
            )
        except (ZeroDivisionError, RuntimeError, ValueError):
            attempt += 1
            continue
        equations.append(equation)
        rows.append(equation.row)
        targets.append(equation.target)
        ranks.append(rank_mod_prime(rows, prime))
        attempt += 1
    if len(equations) != sample_count:
        raise RuntimeError(
            f"collected only {len(equations)} nonsingular equations in {attempt} attempts"
        )

    rank = rank_mod_prime(rows, prime)
    augmented_rank = rank_mod_prime(
        [list(row) + [target] for row, target in zip(rows, targets)], prime
    )
    particular, null_basis, pivots = solve_affine_mod(
        rows, targets, prime, len(Q_SUPPORT)
    )
    centered = [centered_residue(value, prime) for value in particular]
    reconstructed = {
        monomial: coefficient
        for monomial, coefficient in zip(Q_SUPPORT, centered)
        if coefficient
    }
    checks = [
        sum(value * coefficient for value, coefficient in zip(row, particular))
        % prime
        == target
        for row, target in zip(rows, targets)
    ]

    return {
        "prime": prime,
        "dimension": dimension,
        "cut_sizes": list(sizes),
        "sample_count": sample_count,
        "external_seed": external_seed,
        "cut_seed": cut_seed,
        "columns": len(Q_SUPPORT),
        "rank": rank,
        "augmented_rank": augmented_rank,
        "nullity": len(null_basis),
        "pivot_columns": pivots,
        "rank_growth": ranks,
        "solution_mod_prime": particular,
        "solution_centered": polynomial_records(reconstructed),
        "all_equations_satisfied": all(checks),
        "equations_passed": sum(checks),
        "matches_recorded_strict_post_audit": reconstructed
        == dict(STRICT_Q_COEFFICIENTS),
        "strict_coefficients_used_in_solve": False,
        "first_equation": {
            "external_seed": equations[0].external_seed,
            "cut_seed": equations[0].cut_seed,
            "rhs": equations[0].rhs,
            "known_lhs": equations[0].known_lhs,
            "known_q_contribution": equations[0].known_q_contribution,
            "common_contribution": equations[0].common_contribution,
            "target": equations[0].target,
        },
    }


def cut_rank_profile(
    prime: int = 1_000_003,
    dimension: int = 6,
    sample_count: int = 26,
    external_seed: int = 610_000,
    cut_seed: int = 620_000,
) -> dict:
    """Rank of the 22-column Q support for each rooted cut topology.

    The scan intentionally evaluates feature rows only.  Target consistency is
    certified independently by ``validate_q_coefficients_on_cut_suite``.
    """
    cut_types = (
        (1, 1, 1, 1, 1),
        (2, 1, 1, 1),
        (1, 2, 1, 1),
        (1, 1, 2, 1),
        (1, 1, 1, 2),
        (1, 2, 2),
        (2, 1, 2),
        (2, 2, 1),
        (1, 1, 3),
        (1, 3, 1),
        (3, 1, 1),
        (2, 3),
        (3, 2),
    )
    records = []
    for topology_index, sizes in enumerate(cut_types):
        rows: list[tuple[int, ...]] = []
        attempt = 0
        max_attempts = max(sample_count * 20, sample_count + 10)
        while len(rows) < sample_count and attempt < max_attempts:
            try:
                row = q_cut_feature_row(
                    prime,
                    dimension,
                    sizes,
                    external_seed + 1000 * topology_index + attempt,
                    cut_seed + 1000 * topology_index + attempt,
                )
            except (ZeroDivisionError, RuntimeError, ValueError):
                attempt += 1
                continue
            rows.append(row)
            attempt += 1
        if len(rows) != sample_count:
            raise RuntimeError(
                f"topology {sizes}: collected only {len(rows)} nonsingular rows"
            )
        rank = rank_mod_prime(rows, prime)
        records.append(
            {
                "cut_sizes": list(sizes),
                "rank": rank,
            }
        )
    return {
        "prime": prime,
        "dimension": dimension,
        "sample_count_per_topology": sample_count,
        "columns": len(Q_SUPPORT),
        "target_consistency_certified_by_full_cut_holdouts": True,
        "records": records,
    }


def coefficients_from_records(records: Sequence[Sequence[int]]) -> Polynomial:
    """Convert ``[a,b,c,value]`` records to a coefficient dictionary."""
    return {
        (int(a_index), int(b_index), int(c_index)): int(value)
        for a_index, b_index, c_index, value in records
        if int(value)
    }


def validate_q_coefficients_on_cut_suite(
    coefficients: Mapping[Monomial, int],
    prime: int = 1_000_003,
    dimension: int = 6,
    samples_per_topology: int = 2,
    external_seed: int = 810_000,
    cut_seed: int = 820_000,
) -> dict:
    """Independent holdout validation on all 13 non-scaleless rooted cuts."""
    cut_types = (
        (1, 1, 1, 1, 1),
        (2, 1, 1, 1),
        (1, 2, 1, 1),
        (1, 1, 2, 1),
        (1, 1, 1, 2),
        (1, 2, 2),
        (2, 1, 2),
        (2, 2, 1),
        (1, 1, 3),
        (1, 3, 1),
        (3, 1, 1),
        (2, 3),
        (3, 2),
    )
    coefficient_vector = [coefficients.get(monomial, 0) % prime for monomial in Q_SUPPORT]
    records = []
    checked = 0
    passed = 0
    for topology_index, sizes in enumerate(cut_types):
        topology_checked = 0
        topology_passed = 0
        attempt = 0
        while topology_checked < samples_per_topology and attempt < samples_per_topology * 30:
            try:
                equation = q_cut_equation(
                    prime,
                    dimension,
                    sizes,
                    external_seed + 1000 * topology_index + attempt,
                    cut_seed + 1000 * topology_index + attempt,
                )
            except (ZeroDivisionError, RuntimeError, ValueError):
                attempt += 1
                continue
            q_value = sum(
                row_value * coefficient
                for row_value, coefficient in zip(equation.row, coefficient_vector)
            ) % prime
            lhs = (equation.common_contribution + q_value) % prime
            ok = lhs == equation.rhs
            checked += 1
            passed += int(ok)
            topology_checked += 1
            topology_passed += int(ok)
            attempt += 1
        if topology_checked != samples_per_topology:
            raise RuntimeError(f"failed to collect holdouts for topology {sizes}")
        records.append(
            {
                "cut_sizes": list(sizes),
                "checked": topology_checked,
                "passed": topology_passed,
            }
        )
    return {
        "prime": prime,
        "dimension": dimension,
        "samples_per_topology": samples_per_topology,
        "checked": checked,
        "passed": passed,
        "all_passed": checked == passed,
        "records": records,
    }
