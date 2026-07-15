"""Stage-04H route-odd normal form and minimal triple-cut certificate.

The canonical adjacent-box involution leaves a ten-dimensional odd kernel on
 the shared 22-monomial Q support.  This module gives a natural integral basis
for that kernel in terms of routed differences

    dA = 2 A5 - A1 - A4,
    dB = 2 B5 - B1 - B4,
    dC = 2 C5 - C1 - C3.

Momentum conservation and external transversality identify all three with
``(k4-k5).epsilon_i``.  The strict tensor is therefore a quadratic-in-loop,
manifestly T-odd polynomial.  Its ten coefficients are reconstructed from ten
independent evaluations of the first obstructed ``(123)|4|5`` cut.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Sequence

from .analytic_box import (
    Monomial,
    Polynomial,
    Q_SUPPORT,
    add_polynomials,
    box_involution,
    box_symmetrizer,
    centered_residue,
    q_cut_equation,
    q_cut_feature_row,
    scale_polynomial,
    subtract_polynomials,
    validate_q_coefficients_on_cut_suite,
)
from .legacy_q_data import REFERENCE_Q_COEFFICIENTS, rank_over_rationals
from .finite_field import FFOps, KinematicsFactory, Vector, solve_affine_mod
from .five_point import FivePointNumerator, STRICT_Q_COEFFICIENTS
from .reconstruction import rank_mod_prime


ODD_BASIS_NAMES: tuple[str, ...] = (
    "dA*B1*C3",
    "dA*B2*C1",
    "dA*B4*C3",
    "dA*B2*C3",
    "dB*A1*C3",
    "dB*A4*C1",
    "dC*A1*B1",
    "dC*A1*B4",
    "dC*A1*B2",
    "dC*A4*B2",
)


def _polynomial(terms: Sequence[tuple[Monomial, int]]) -> Polynomial:
    result: dict[Monomial, int] = {}
    for monomial, coefficient in terms:
        result[monomial] = result.get(monomial, 0) + coefficient
    return {monomial: coefficient for monomial, coefficient in result.items() if coefficient}


# Integral expansions of the ten parity-adapted structures.  For example,
# dA*B1*C3 = (2 A5-A1-A4) B1 C3.
ODD_BASIS_EXPANSIONS: tuple[Polynomial, ...] = (
    _polynomial((((5, 1, 3), 2), ((1, 1, 3), -1), ((4, 1, 3), -1))),
    _polynomial((((5, 2, 1), 2), ((1, 2, 1), -1), ((4, 2, 1), -1))),
    _polynomial((((5, 4, 3), 2), ((1, 4, 3), -1), ((4, 4, 3), -1))),
    _polynomial((((5, 2, 3), 2), ((1, 2, 3), -1), ((4, 2, 3), -1))),
    _polynomial((((1, 5, 3), 2), ((1, 1, 3), -1), ((1, 4, 3), -1))),
    _polynomial((((4, 5, 1), 2), ((4, 1, 1), -1), ((4, 4, 1), -1))),
    _polynomial((((1, 1, 5), 2), ((1, 1, 1), -1), ((1, 1, 3), -1))),
    _polynomial((((1, 4, 5), 2), ((1, 4, 1), -1), ((1, 4, 3), -1))),
    _polynomial((((1, 2, 5), 2), ((1, 2, 1), -1), ((1, 2, 3), -1))),
    _polynomial((((4, 2, 5), 2), ((4, 2, 1), -1), ((4, 2, 3), -1))),
)

# These vectors are used only for post-reconstruction auditing.  The solver
# below never imports them into its rows or targets.
STRICT_ODD_COORDINATES: tuple[int, ...] = (1, 1, -1, 1, -1, -1, -1, 1, 1, 1)
BOX_PROJECTED_REFERENCE_ODD_COORDINATES: tuple[int, ...] = (
    -1,
    1,
    -1,
    1,
    1,
    1,
    1,
    1,
    1,
    -1,
)
ODD_COMPLETION_COORDINATES: tuple[int, ...] = tuple(
    strict - box
    for strict, box in zip(STRICT_ODD_COORDINATES, BOX_PROJECTED_REFERENCE_ODD_COORDINATES)
)


def expand_odd_coordinates(coordinates: Sequence[int]) -> Polynomial:
    """Expand ten route-odd coordinates into the original Q monomials."""
    if len(coordinates) != len(ODD_BASIS_EXPANSIONS):
        raise ValueError("ten route-odd coordinates are required")
    return add_polynomials(
        *(
            scale_polynomial(int(coefficient), basis)
            for coefficient, basis in zip(coordinates, ODD_BASIS_EXPANSIONS)
        )
    )


def odd_coordinate_records(coordinates: Sequence[int]) -> list[dict[str, int | str]]:
    return [
        {"index": index, "name": name, "coefficient": int(coefficient)}
        for index, (name, coefficient) in enumerate(
            zip(ODD_BASIS_NAMES, coordinates), start=1
        )
    ]


def _records(polynomial: Mapping[Monomial, int]) -> list[list[int]]:
    return [
        [a, b, c, int(polynomial[(a, b, c)])]
        for a, b, c in sorted(polynomial)
        if polynomial[(a, b, c)]
    ]


def _box_projected_reference() -> Polynomial:
    even_twice = box_symmetrizer(REFERENCE_Q_COEFFICIENTS)
    if any(coefficient % 2 for coefficient in even_twice.values()):
        raise AssertionError("reference even projection is not integral")
    even = {monomial: coefficient // 2 for monomial, coefficient in even_twice.items()}
    return subtract_polynomials(REFERENCE_Q_COEFFICIENTS, even)


def route_odd_symbolic_audit() -> dict:
    """Exact coefficient-space normal form for the ten-dimensional kernel."""
    support_index = {monomial: index for index, monomial in enumerate(Q_SUPPORT)}
    basis_matrix = [
        [basis.get(monomial, 0) for basis in ODD_BASIS_EXPANSIONS]
        for monomial in Q_SUPPORT
    ]
    basis_rank = rank_over_rationals(basis_matrix)
    all_odd = all(not box_symmetrizer(basis) for basis in ODD_BASIS_EXPANSIONS)

    # The 22-column symmetrizer has rank 12 (Stage 04G); its kernel is ten
    # dimensional.  Ten independent odd columns therefore form the full kernel.
    sym_columns: list[Polynomial] = [
        box_symmetrizer({monomial: 1}) for monomial in Q_SUPPORT
    ]
    sym_codomain = sorted({monomial for column in sym_columns for monomial in column})
    sym_matrix = [
        [column.get(monomial, 0) for column in sym_columns]
        for monomial in sym_codomain
    ]
    sym_rank = rank_over_rationals(sym_matrix)
    kernel_dimension = len(Q_SUPPORT) - sym_rank

    strict_from_odd = expand_odd_coordinates(STRICT_ODD_COORDINATES)
    box_from_odd = expand_odd_coordinates(BOX_PROJECTED_REFERENCE_ODD_COORDINATES)
    completion_from_odd = expand_odd_coordinates(ODD_COMPLETION_COORDINATES)
    box_projected = _box_projected_reference()
    total_correction = subtract_polynomials(strict_from_odd, REFERENCE_Q_COEFFICIENTS)
    even_part = subtract_polynomials(REFERENCE_Q_COEFFICIENTS, box_projected)

    if basis_rank != 10 or kernel_dimension != 10 or not all_odd:
        raise AssertionError("route-odd basis does not equal the symmetrizer kernel")
    if strict_from_odd != dict(STRICT_Q_COEFFICIENTS):
        raise AssertionError("compact route-odd formula does not expand to Q_strict")
    if box_from_odd != box_projected:
        raise AssertionError("box-projected reference coordinates are inconsistent")
    if completion_from_odd != subtract_polynomials(strict_from_odd, box_projected):
        raise AssertionError("odd completion decomposition failed")
    if box_involution(strict_from_odd) != scale_polynomial(-1, strict_from_odd):
        raise AssertionError("Q_strict is not manifestly T-odd")

    return {
        "shared_support_columns": len(Q_SUPPORT),
        "symmetrizer_rank_over_Q": sym_rank,
        "symmetrizer_kernel_dimension": kernel_dimension,
        "odd_basis": {
            "dimension": len(ODD_BASIS_EXPANSIONS),
            "rank_over_Q": basis_rank,
            "all_columns_T_odd": all_odd,
            "spans_full_kernel": basis_rank == kernel_dimension and all_odd,
            "definitions": [
                {
                    "index": index,
                    "name": name,
                    "expansion": _records(expansion),
                }
                for index, (name, expansion) in enumerate(
                    zip(ODD_BASIS_NAMES, ODD_BASIS_EXPANSIONS), start=1
                )
            ],
        },
        "route_differences": {
            "dA": "2*A5-A1-A4 = (k4-k5).epsilon1",
            "dB": "2*B5-B1-B4 = (k4-k5).epsilon2",
            "dC": (
                "2*C5-C1-C3 = (k3+k4-k5).epsilon3 "
                "= (k4-k5).epsilon3 using k3.epsilon3=0"
            ),
            "momentum_coefficient_certificate": {
                "dA_dB_raw": [1, 1, 1, 2, 0],
                "k4_minus_k5": [0, 0, 0, 1, -1],
                "difference_is_total_momentum": [1, 1, 1, 1, 1],
                "dC_raw": [1, 1, 2, 2, 0],
                "dC_minus_target": [1, 1, 2, 1, 1],
                "dC_remainder": "total momentum + k3; k3.epsilon3=0",
            },
        },
        "strict_odd_coordinates": odd_coordinate_records(STRICT_ODD_COORDINATES),
        "box_projected_reference_odd_coordinates": odd_coordinate_records(
            BOX_PROJECTED_REFERENCE_ODD_COORDINATES
        ),
        "odd_completion_coordinates": odd_coordinate_records(
            ODD_COMPLETION_COORDINATES
        ),
        "nonzero_odd_completion_structures": sum(
            coefficient != 0 for coefficient in ODD_COMPLETION_COORDINATES
        ),
        "Q_strict_expanded": _records(strict_from_odd),
        "Q_box_projected_reference_expanded": _records(box_projected),
        "reference_T_even_part": _records(even_part),
        "Q_strict_minus_Q_reference": _records(total_correction),
        "compact_formulas": {
            "Q_strict": (
                "dA*(B1*C3+B2*C1-B4*C3+B2*C3) "
                "- dB*(A1*C3+A4*C1) "
                "+ dC*(-A1*B1+A1*B4+A1*B2+A4*B2)"
            ),
            "odd_completion_H": (
                "2*(dA*B1*C3 - dB*(A1*C3+A4*C1) "
                "+ dC*(A4*B2-A1*B1))"
            ),
            "full_correction": (
                "Q_strict-Q_reference = -2*B2*(2*A1*C1+A4*C1+A4*C3) "
                "+ 2*(dA*B1*C3-dB*(A1*C3+A4*C1) "
                "+dC*(A4*B2-A1*B1))"
            ),
        },
        "loop_rank": {
            "Q_reference_highest_homogeneous_degree": 3,
            "Q_box_projected_reference_highest_homogeneous_degree": 2,
            "Q_strict_highest_homogeneous_degree": 2,
            "reason": "dA,dB,dC are external-momentum contractions, not loop variables",
        },
        "support_index": {
            f"{a},{b},{c}": support_index[(a, b, c)]
            for a, b, c in Q_SUPPORT
        },
    }


def compact_q_strict_covariant(
    ops: FFOps,
    momenta: Sequence[Vector],
    polarizations: Sequence[Vector],
    loop: Vector,
) -> int:
    """Evaluate the manifestly route-odd compact strict tensor bracket."""
    if len(momenta) != 5 or len(polarizations) != 5:
        raise ValueError("five momenta and polarizations are required")
    evaluator = FivePointNumerator(ops)
    loops = evaluator.loop_momenta(momenta, loop)
    A = [ops.dot(routed, polarizations[0]) for routed in loops]
    B = [ops.dot(routed, polarizations[1]) for routed in loops]
    C = [ops.dot(routed, polarizations[2]) for routed in loops]
    route_difference = ops.sub(momenta[3], momenta[4])
    dA = ops.dot(route_difference, polarizations[0])
    dB = ops.dot(route_difference, polarizations[1])
    dC = ops.dot(route_difference, polarizations[2])
    return (
        dA * (B[0] * C[2] + B[1] * C[0] - B[3] * C[2] + B[1] * C[2])
        - dB * (A[0] * C[2] + A[3] * C[0])
        + dC * (-A[0] * B[0] + A[0] * B[3] + A[0] * B[1] + A[3] * B[1])
    ) % ops.prime


def compact_formula_audit(
    profiles: Sequence[tuple[int, int]] = (
        (1_000_003, 6),
        (998_244_353, 8),
        (2_147_483_647, 10),
    ),
    samples_per_profile: int = 12,
    seed: int = 1_010_000,
) -> dict:
    """Independent numerical audit of the covariant route-difference formula."""
    records = []
    total_checks = 0
    total_passed = 0
    for profile_index, (prime, dimension) in enumerate(profiles):
        ops = FFOps(prime, dimension)
        passed = 0
        route_identity_passed = 0
        for sample in range(samples_per_profile):
            factory = KinematicsFactory(ops, seed + 10_000 * profile_index + sample)
            momenta = factory.massless(5)
            polarizations = tuple(factory.transverse(momentum) for momentum in momenta)
            loop = factory.random_vector()
            evaluator = FivePointNumerator(ops)
            loops = evaluator.loop_momenta(momenta, loop)
            compact = compact_q_strict_covariant(
                ops, momenta, polarizations, loop
            )
            expanded = evaluator.q_strict_expanded(polarizations, loops)
            direct = evaluator.q_strict(polarizations, loops)
            ok = compact == expanded == direct
            passed += int(ok)

            A = [ops.dot(routed, polarizations[0]) for routed in loops]
            B = [ops.dot(routed, polarizations[1]) for routed in loops]
            C = [ops.dot(routed, polarizations[2]) for routed in loops]
            route_difference = ops.sub(momenta[3], momenta[4])
            identities = (
                (2 * A[4] - A[0] - A[3]) % prime
                == ops.dot(route_difference, polarizations[0]),
                (2 * B[4] - B[0] - B[3]) % prime
                == ops.dot(route_difference, polarizations[1]),
                (2 * C[4] - C[0] - C[2]) % prime
                == ops.dot(route_difference, polarizations[2]),
            )
            route_identity_passed += int(all(identities))
        total_checks += samples_per_profile
        total_passed += passed
        records.append(
            {
                "prime": prime,
                "dimension": dimension,
                "samples": samples_per_profile,
                "compact_formula_passed": passed,
                "route_identity_passed": route_identity_passed,
            }
        )
    return {
        "profiles": records,
        "checks": total_checks,
        "passed": total_passed,
        "all_passed": total_checks == total_passed,
    }


def odd_feature_row(q_row: Sequence[int], prime: int) -> tuple[int, ...]:
    """Project a 22-column Q response row onto the ten odd basis columns."""
    if len(q_row) != len(Q_SUPPORT):
        raise ValueError("Q row length mismatch")
    support_index = {monomial: index for index, monomial in enumerate(Q_SUPPORT)}
    return tuple(
        sum(
            q_row[support_index[monomial]] * coefficient
            for monomial, coefficient in basis.items()
        )
        % prime
        for basis in ODD_BASIS_EXPANSIONS
    )


def determinant_mod(matrix: Sequence[Sequence[int]], prime: int) -> int:
    """Exact determinant of a square matrix over GF(prime)."""
    size = len(matrix)
    if any(len(row) != size for row in matrix):
        raise ValueError("a square matrix is required")
    work = [[value % prime for value in row] for row in matrix]
    determinant = 1
    for column in range(size):
        pivot = next((row for row in range(column, size) if work[row][column]), None)
        if pivot is None:
            return 0
        if pivot != column:
            work[column], work[pivot] = work[pivot], work[column]
            determinant = -determinant
        pivot_value = work[column][column] % prime
        determinant = determinant * pivot_value % prime
        inverse = pow(pivot_value, prime - 2, prime)
        for row in range(column + 1, size):
            if not work[row][column]:
                continue
            factor = work[row][column] * inverse % prime
            for index in range(column, size):
                work[row][index] = (
                    work[row][index] - factor * work[column][index]
                ) % prime
    return determinant % prime


@dataclass(frozen=True)
class OddCutEquation:
    row: tuple[int, ...]
    target: int
    external_seed: int
    cut_seed: int


def reconstruct_q_in_odd_basis(
    prime: int = 1_000_003,
    dimension: int = 6,
    sizes: Sequence[int] = (3, 1, 1),
    sample_count: int = 10,
    external_seed: int = 910_000,
    cut_seed: int = 920_000,
) -> dict:
    """Solve the full box-invisible Q sector from a minimal triple-cut system."""
    if sample_count < len(ODD_BASIS_EXPANSIONS):
        raise ValueError("at least ten scalar cut equations are required")
    rows: list[tuple[int, ...]] = []
    targets: list[int] = []
    equations: list[OddCutEquation] = []
    rank_growth: list[int] = []
    attempt = 0
    max_attempts = sample_count * 30
    while len(rows) < sample_count and attempt < max_attempts:
        try:
            full = q_cut_equation(
                prime,
                dimension,
                sizes,
                external_seed + attempt,
                cut_seed + attempt,
            )
        except (ZeroDivisionError, RuntimeError, ValueError):
            attempt += 1
            continue
        row = odd_feature_row(full.row, prime)
        rows.append(row)
        targets.append(full.target)
        equations.append(
            OddCutEquation(
                row=row,
                target=full.target,
                external_seed=external_seed + attempt,
                cut_seed=cut_seed + attempt,
            )
        )
        rank_growth.append(rank_mod_prime(rows, prime))
        attempt += 1
    if len(rows) != sample_count:
        raise RuntimeError("failed to collect the requested odd-sector equations")

    rank = rank_mod_prime(rows, prime)
    augmented_rank = rank_mod_prime(
        [list(row) + [target] for row, target in zip(rows, targets)], prime
    )
    particular, null_basis, pivots = solve_affine_mod(
        rows, targets, prime, len(ODD_BASIS_EXPANSIONS)
    )
    centered = [centered_residue(value, prime) for value in particular]
    reconstructed = expand_odd_coordinates(centered)
    checks = [
        sum(value * coefficient for value, coefficient in zip(row, particular))
        % prime
        == target
        for row, target in zip(rows, targets)
    ]

    pivot_rows: list[int] = []
    independent_rows: list[tuple[int, ...]] = []
    for index, row in enumerate(rows):
        if rank_mod_prime(independent_rows + [row], prime) > len(independent_rows):
            independent_rows.append(row)
            pivot_rows.append(index)
            if len(independent_rows) == len(ODD_BASIS_EXPANSIONS):
                break
    determinant = determinant_mod(independent_rows, prime)

    return {
        "prime": prime,
        "dimension": dimension,
        "cut_sizes": list(sizes),
        "sample_count": sample_count,
        "unknown_coordinates": len(ODD_BASIS_EXPANSIONS),
        "rank": rank,
        "augmented_rank": augmented_rank,
        "nullity": len(null_basis),
        "pivot_columns": pivots,
        "rank_growth": rank_growth,
        "minimal_pivot_row_indices": pivot_rows,
        "minimal_minor_determinant_mod_p": determinant,
        "solution_mod_prime": particular,
        "solution_centered": centered,
        "solution_records": odd_coordinate_records(centered),
        "expanded_solution": _records(reconstructed),
        "all_equations_satisfied": all(checks),
        "equations_passed": sum(checks),
        "matches_recorded_strict_post_audit": reconstructed
        == dict(STRICT_Q_COEFFICIENTS),
        "strict_coefficients_used_in_solve": False,
        "rows_and_targets": [
            {
                "external_seed": equation.external_seed,
                "cut_seed": equation.cut_seed,
                "row": list(equation.row),
                "target": equation.target,
            }
            for equation in equations
        ],
    }


def odd_cut_rank_profile(
    prime: int = 1_000_003,
    dimension: int = 6,
    sample_count: int = 10,
    external_seed: int = 970_000,
    cut_seed: int = 980_000,
) -> dict:
    """Rank filtration of the ten T-odd columns over all rooted cut types."""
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
        while len(rows) < sample_count and attempt < sample_count * 30:
            try:
                q_row = q_cut_feature_row(
                    prime,
                    dimension,
                    sizes,
                    external_seed + 1000 * topology_index + attempt,
                    cut_seed + 1000 * topology_index + attempt,
                )
            except (ZeroDivisionError, RuntimeError, ValueError):
                attempt += 1
                continue
            rows.append(odd_feature_row(q_row, prime))
            attempt += 1
        if len(rows) != sample_count:
            raise RuntimeError(f"failed to collect rows for topology {sizes}")
        rank = rank_mod_prime(rows, prime)
        records.append({"cut_sizes": list(sizes), "rank": rank})
    return {
        "prime": prime,
        "dimension": dimension,
        "sample_count_per_topology": sample_count,
        "columns": len(ODD_BASIS_EXPANSIONS),
        "records": records,
        "filtration": {
            "maximal_boxes_balanced_triples": "rank 0",
            "three_leg_corner_triples_and_doubles": "rank 10",
        },
    }


def validate_odd_coordinates_on_cut_suite(
    coordinates: Sequence[int],
    prime: int,
    dimension: int,
    samples_per_topology: int,
    external_seed: int,
    cut_seed: int,
) -> dict:
    """Expand odd coordinates and run the independent full cut suite."""
    coefficients = expand_odd_coordinates(coordinates)
    return validate_q_coefficients_on_cut_suite(
        coefficients,
        prime=prime,
        dimension=dimension,
        samples_per_topology=samples_per_topology,
        external_seed=external_seed,
        cut_seed=cut_seed,
    )
