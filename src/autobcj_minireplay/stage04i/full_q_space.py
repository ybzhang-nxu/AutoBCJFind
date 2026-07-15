"""Stage-04I full routed-Q space, cut quotient, and reflection orbits.

The local tensor bracket is first allowed to use all 125 routed monomials
``A_a B_b C_c``.  External transversality gives the exact pointwise route
identities

    A2=A1,  B3=B2,  C4=C3,

so the physical coefficient space is 4^3=64 dimensional.  On this quotient
the canonical-box involution has a 36-dimensional even eigenspace and a
28-dimensional odd eigenspace.  Three-leg-corner triple cuts see the full
64-dimensional quotient, while boxes and balanced triples see only the even
36-dimensional part.

Rooted loop reflection acts as a signed permutation on the 28 odd basis
columns.  Its coefficient-compatible orbit space has dimension 16, and the
strict tensor uses only six primitive reflection orbits.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from itertools import product
from typing import Mapping, Sequence

from .analytic_box import (
    Monomial,
    Polynomial,
    box_involution,
    centered_residue,
    q_cut_equation,
)
from .analytic_triple import determinant_mod
from .candidate_basis import cut_column_values
from .legacy_q_data import rank_over_rationals
from .cuts import partition_by_sizes
from .finite_field import FFOps, KinematicsFactory, Vector, solve_affine_mod, solve_cut_loop
from .five_point import FivePointNumerator, STRICT_Q_COEFFICIENTS
from .reconstruction import rank_mod_prime


FULL_Q_SUPPORT: tuple[Monomial, ...] = tuple(
    (a, b, c) for a in range(1, 6) for b in range(1, 6) for c in range(1, 6)
)

# k_i.epsilon_i=0 gives A2=A1, B3=B2, C4=C3.
A_ROUTES: tuple[int, ...] = (1, 3, 4, 5)
B_ROUTES: tuple[int, ...] = (1, 2, 4, 5)
C_ROUTES: tuple[int, ...] = (1, 2, 3, 5)
PHYSICAL_Q_SUPPORT: tuple[Monomial, ...] = tuple(
    (a, b, c) for a in A_ROUTES for b in B_ROUTES for c in C_ROUTES
)

# T-even linear route bases.  The fourth direction of each species is dA/dB/dC.
A_PLUS: tuple[int, ...] = (1, 3, 4)
B_PLUS: tuple[int, ...] = (1, 2, 4)
C_PLUS: tuple[int, ...] = (1, 2, 3)

DA: Mapping[int, int] = {5: 2, 1: -1, 4: -1}
DB: Mapping[int, int] = {5: 2, 1: -1, 4: -1}
DC: Mapping[int, int] = {5: 2, 1: -1, 3: -1}


def _clean(polynomial: Mapping[Monomial, int]) -> Polynomial:
    return {monomial: int(value) for monomial, value in polynomial.items() if value}


def _add(*polynomials: Mapping[Monomial, int]) -> Polynomial:
    out: defaultdict[Monomial, int] = defaultdict(int)
    for polynomial in polynomials:
        for monomial, coefficient in polynomial.items():
            out[monomial] += coefficient
    return _clean(out)


def _scale(coefficient: int, polynomial: Mapping[Monomial, int]) -> Polynomial:
    return _clean({monomial: coefficient * value for monomial, value in polynomial.items()})


def _tensor(
    a_terms: Mapping[int, int],
    b_terms: Mapping[int, int],
    c_terms: Mapping[int, int],
) -> Polynomial:
    return _clean(
        {
            (a, b, c): coefficient_a * coefficient_b * coefficient_c
            for a, coefficient_a in a_terms.items()
            for b, coefficient_b in b_terms.items()
            for c, coefficient_c in c_terms.items()
        }
    )


def _unit(index: int) -> Mapping[int, int]:
    return {index: 1}


def canonicalize_physical_monomial(monomial: Monomial) -> Monomial:
    """Reduce a routed monomial using external transversality."""
    a, b, c = monomial
    return (1 if a == 2 else a, 2 if b == 3 else b, 3 if c == 4 else c)


def reduce_physical_polynomial(polynomial: Mapping[Monomial, int]) -> Polynomial:
    out: defaultdict[Monomial, int] = defaultdict(int)
    for monomial, coefficient in polynomial.items():
        out[canonicalize_physical_monomial(monomial)] += coefficient
    return _clean(out)


def transversality_kernel_basis() -> tuple[Polynomial, ...]:
    """A triangular 61-element basis of the 125-to-64 presentation kernel."""
    basis: list[Polynomial] = []
    # Eliminate A2 first: 25 independent relations.
    for b in range(1, 6):
        for c in range(1, 6):
            basis.append({(2, b, c): 1, (1, b, c): -1})
    # Then eliminate B3 on the four surviving A routes: 20 relations.
    for a in A_ROUTES:
        for c in range(1, 6):
            basis.append({(a, 3, c): 1, (a, 2, c): -1})
    # Finally eliminate C4 on the 4x4 surviving A,B routes: 16 relations.
    for a in A_ROUTES:
        for b in B_ROUTES:
            basis.append({(a, b, 4): 1, (a, b, 3): -1})
    if len(basis) != 61:
        raise AssertionError("unexpected transversality-kernel dimension")
    return tuple(basis)


TRANSVERSALITY_KERNEL_BASIS = transversality_kernel_basis()


def _build_parity_bases() -> tuple[
    tuple[str, ...], tuple[Polynomial, ...], tuple[str, ...], tuple[Polynomial, ...]
]:
    even_names: list[str] = []
    even: list[Polynomial] = []
    odd_names: list[str] = []
    odd: list[Polynomial] = []

    # even: +++ (27)
    for a, b, c in product(A_PLUS, B_PLUS, C_PLUS):
        even_names.append(f"A{a}*B{b}*C{c}")
        even.append(_tensor(_unit(a), _unit(b), _unit(c)))
    # even: two odd factors (3+3+3)
    for c in C_PLUS:
        even_names.append(f"dA*dB*C{c}")
        even.append(_tensor(DA, DB, _unit(c)))
    for b in B_PLUS:
        even_names.append(f"dA*B{b}*dC")
        even.append(_tensor(DA, _unit(b), DC))
    for a in A_PLUS:
        even_names.append(f"A{a}*dB*dC")
        even.append(_tensor(_unit(a), DB, DC))

    # odd: one odd factor (9+9+9)
    for b, c in product(B_PLUS, C_PLUS):
        odd_names.append(f"dA*B{b}*C{c}")
        odd.append(_tensor(DA, _unit(b), _unit(c)))
    for a, c in product(A_PLUS, C_PLUS):
        odd_names.append(f"dB*A{a}*C{c}")
        odd.append(_tensor(_unit(a), DB, _unit(c)))
    for a, b in product(A_PLUS, B_PLUS):
        odd_names.append(f"dC*A{a}*B{b}")
        odd.append(_tensor(_unit(a), _unit(b), DC))
    # odd: three odd factors (1)
    odd_names.append("dA*dB*dC")
    odd.append(_tensor(DA, DB, DC))

    if len(even) != 36 or len(odd) != 28:
        raise AssertionError("unexpected parity-basis dimensions")
    return tuple(even_names), tuple(even), tuple(odd_names), tuple(odd)


EVEN_BASIS_NAMES, EVEN_BASIS_EXPANSIONS, ODD28_BASIS_NAMES, ODD28_BASIS_EXPANSIONS = (
    _build_parity_bases()
)


def _basis_matrix(
    expansions: Sequence[Mapping[Monomial, int]],
    support: Sequence[Monomial] = PHYSICAL_Q_SUPPORT,
) -> list[list[int]]:
    return [
        [expansion.get(monomial, 0) for expansion in expansions]
        for monomial in support
    ]


def _polynomial_records(polynomial: Mapping[Monomial, int]) -> list[list[int]]:
    return [
        [a, b, c, int(polynomial[(a, b, c)])]
        for a, b, c in sorted(polynomial)
        if polynomial[(a, b, c)]
    ]


def _coordinate_records(names: Sequence[str], coordinates: Sequence[int]) -> list[dict]:
    return [
        {"index": index, "name": name, "coefficient": int(coefficient)}
        for index, (name, coefficient) in enumerate(zip(names, coordinates), start=1)
    ]


def expand_basis_coordinates(
    coordinates: Sequence[int], expansions: Sequence[Mapping[Monomial, int]]
) -> Polynomial:
    if len(coordinates) != len(expansions):
        raise ValueError("coordinate count does not match basis")
    return _add(*(_scale(int(value), expansion) for value, expansion in zip(coordinates, expansions)))


def physical_quotient_symbolic_audit() -> dict:
    """Exact 125=64+61 and 64=36+28 coefficient-space certificate."""
    kernel_pivots = []
    for polynomial in TRANSVERSALITY_KERNEL_BASIS:
        eliminated = next(m for m, coefficient in polynomial.items() if coefficient == 1)
        kernel_pivots.append(eliminated)
    parity_matrix = _basis_matrix(EVEN_BASIS_EXPANSIONS + ODD28_BASIS_EXPANSIONS)
    parity_rank = rank_over_rationals(parity_matrix)

    even_checks = [box_involution(expansion) == expansion for expansion in EVEN_BASIS_EXPANSIONS]
    odd_checks = [box_involution(expansion) == _scale(-1, expansion) for expansion in ODD28_BASIS_EXPANSIONS]

    return {
        "full_routed_monomials": len(FULL_Q_SUPPORT),
        "transversality_relations": {
            "A2_equals_A1": "(ell2-ell1).epsilon1 = k1.epsilon1 = 0",
            "B3_equals_B2": "(ell3-ell2).epsilon2 = k2.epsilon2 = 0",
            "C4_equals_C3": "(ell4-ell3).epsilon3 = k3.epsilon3 = 0",
        },
        "physical_support": {
            "A_routes": list(A_ROUTES),
            "B_routes": list(B_ROUTES),
            "C_routes": list(C_ROUTES),
            "dimension": len(PHYSICAL_Q_SUPPORT),
        },
        "presentation_kernel": {
            "dimension": len(TRANSVERSALITY_KERNEL_BASIS),
            "block_counts": {"A2-A1": 25, "B3-B2_after_A_reduction": 20, "C4-C3_after_AB_reduction": 16},
            "independence_proof": "triangular: every relation has a unique eliminated monomial pivot",
            "unique_pivots": len(set(kernel_pivots)) == len(kernel_pivots),
            "all_reduce_to_zero": all(not reduce_physical_polynomial(p) for p in TRANSVERSALITY_KERNEL_BASIS),
        },
        "canonical_box_involution": {
            "linear_route_bases": {
                "A_even": [f"A{i}" for i in A_PLUS],
                "A_odd": "dA=2A5-A1-A4",
                "B_even": [f"B{i}" for i in B_PLUS],
                "B_odd": "dB=2B5-B1-B4",
                "C_even": [f"C{i}" for i in C_PLUS],
                "C_odd": "dC=2C5-C1-C3",
            },
            "even_dimension": len(EVEN_BASIS_EXPANSIONS),
            "odd_dimension": len(ODD28_BASIS_EXPANSIONS),
            "counting": {
                "even": "3^3 + 3*(3) = 27+9=36",
                "odd": "3*(3^2) + 1 = 27+1=28",
            },
            "all_even_basis_vectors_T_even": all(even_checks),
            "all_odd_basis_vectors_T_odd": all(odd_checks),
            "combined_basis_rank_over_Q": parity_rank,
            "combined_basis_spans_physical_64": parity_rank == 64,
        },
    }


# ---------------------------------------------------------------------------
# Master and cut feature evaluators
# ---------------------------------------------------------------------------


def physical_q_column_name(monomial: Monomial) -> str:
    return f"P_{monomial[0]}_{monomial[1]}_{monomial[2]}"


def _evaluate_polynomial_on_routes(
    polynomial: Mapping[Monomial, int],
    a_values: Sequence[int],
    b_values: Sequence[int],
    c_values: Sequence[int],
    prime: int,
) -> int:
    total = 0
    for (a, b, c), coefficient in polynomial.items():
        total = (
            total
            + coefficient * a_values[a - 1] * b_values[b - 1] * c_values[c - 1]
        ) % prime
    return total


def _master_basis_columns(
    evaluator: FivePointNumerator,
    momenta: Sequence[Vector],
    polarizations: Sequence[Vector],
    loop: Vector,
    names: Sequence[str],
    expansions: Sequence[Mapping[Monomial, int]],
) -> dict[str, int]:
    ops = evaluator.ops
    prime = evaluator.p
    loops = evaluator.loop_momenta(momenta, loop)
    values = {name: 0 for name in names}
    prefactor = (-evaluator.state_count * evaluator.sixteenth) % prime
    for shift in range(5):
        e = evaluator._rotate(polarizations, shift)
        routed = evaluator._rotate(loops, shift)
        a_values = [ops.dot(value, e[0]) for value in routed]
        b_values = [ops.dot(value, e[1]) for value in routed]
        c_values = [ops.dot(value, e[2]) for value in routed]
        weight = (
            prefactor
            * ops.dot(e[3], e[4])
            * ops.dot(routed[4], routed[4])
        ) % prime
        for name, expansion in zip(names, expansions):
            values[name] = (
                values[name]
                + weight
                * _evaluate_polynomial_on_routes(
                    expansion, a_values, b_values, c_values, prime
                )
            ) % prime
    return values


def physical_q_master_columns(
    evaluator: FivePointNumerator,
    momenta: Sequence[Vector],
    polarizations: Sequence[Vector],
    loop: Vector,
) -> dict[str, int]:
    names = tuple(physical_q_column_name(monomial) for monomial in PHYSICAL_Q_SUPPORT)
    expansions = tuple({monomial: 1} for monomial in PHYSICAL_Q_SUPPORT)
    return _master_basis_columns(evaluator, momenta, polarizations, loop, names, expansions)


def odd28_master_columns(
    evaluator: FivePointNumerator,
    momenta: Sequence[Vector],
    polarizations: Sequence[Vector],
    loop: Vector,
) -> dict[str, int]:
    return _master_basis_columns(
        evaluator,
        momenta,
        polarizations,
        loop,
        ODD28_BASIS_NAMES,
        ODD28_BASIS_EXPANSIONS,
    )


def _cut_feature_values(
    prime: int,
    dimension: int,
    sizes: Sequence[int],
    external_seed: int,
    cut_seed: int,
    master_columns,
    names: Sequence[str],
) -> tuple[int, ...]:
    ops = FFOps(prime, dimension)
    external_factory = KinematicsFactory(ops, external_seed)
    momenta = external_factory.massless(5)
    polarizations = tuple(external_factory.transverse(momentum) for momentum in momenta)
    blocks = partition_by_sizes(5, sizes)
    cut_factory = KinematicsFactory(ops, cut_seed)
    _, cuts = solve_cut_loop(cut_factory, momenta, blocks)
    evaluator = FivePointNumerator(ops)
    values = cut_column_values(
        ops,
        master_columns,
        evaluator,
        momenta,
        polarizations,
        blocks,
        cuts,
    )
    return tuple(values[name] for name in names)


def physical_q_cut_feature_row(
    prime: int,
    dimension: int,
    sizes: Sequence[int],
    external_seed: int,
    cut_seed: int,
) -> tuple[int, ...]:
    return _cut_feature_values(
        prime,
        dimension,
        sizes,
        external_seed,
        cut_seed,
        physical_q_master_columns,
        tuple(physical_q_column_name(monomial) for monomial in PHYSICAL_Q_SUPPORT),
    )


def project_feature_row(
    row: Sequence[int],
    expansions: Sequence[Mapping[Monomial, int]],
    prime: int,
) -> tuple[int, ...]:
    if len(row) != len(PHYSICAL_Q_SUPPORT):
        raise ValueError("physical feature-row length mismatch")
    support_index = {monomial: index for index, monomial in enumerate(PHYSICAL_Q_SUPPORT)}
    return tuple(
        sum(
            coefficient * row[support_index[monomial]]
            for monomial, coefficient in expansion.items()
        )
        % prime
        for expansion in expansions
    )


# ---------------------------------------------------------------------------
# Rooted reflection: signed permutation and 16 primitive orbits
# ---------------------------------------------------------------------------

_R_A = {1: 3, 3: 2, 4: 1}
_R_B = {1: 4, 2: 2, 4: 1}
_R_C = {1: 4, 2: 3, 3: 1}


def _odd_name_index() -> dict[str, int]:
    return {name: index for index, name in enumerate(ODD28_BASIS_NAMES)}


def _reflection_name(name: str) -> str:
    if name == "dA*dB*dC":
        return name
    factors = name.split("*")
    if factors[0] == "dA":
        b = int(factors[1][1:])
        c = int(factors[2][1:])
        return f"dC*A{_R_C[c]}*B{_R_B[b]}"
    if factors[0] == "dB":
        a = int(factors[1][1:])
        c = int(factors[2][1:])
        return f"dB*A{_R_C[c]}*C{_R_A[a]}"
    if factors[0] == "dC":
        a = int(factors[1][1:])
        b = int(factors[2][1:])
        return f"dA*B{_R_B[b]}*C{_R_A[a]}"
    raise ValueError(f"unknown odd-basis name: {name}")


_name_to_odd_index = _odd_name_index()
REFLECTION_PERMUTATION: tuple[int, ...] = tuple(
    _name_to_odd_index[_reflection_name(name)] for name in ODD28_BASIS_NAMES
)


def reflection_orbits() -> tuple[tuple[int, ...], ...]:
    seen: set[int] = set()
    orbits: list[tuple[int, ...]] = []
    for start in range(len(REFLECTION_PERMUTATION)):
        if start in seen:
            continue
        orbit: list[int] = []
        current = start
        while current not in seen:
            seen.add(current)
            orbit.append(current)
            current = REFLECTION_PERMUTATION[current]
        orbits.append(tuple(orbit))
    return tuple(orbits)


REFLECTION_ORBITS = reflection_orbits()
REFLECTION_BASIS_NAMES: tuple[str, ...] = tuple(
    " + ".join(ODD28_BASIS_NAMES[index] for index in orbit)
    for orbit in REFLECTION_ORBITS
)
REFLECTION_BASIS_EXPANSIONS: tuple[Polynomial, ...] = tuple(
    _add(*(ODD28_BASIS_EXPANSIONS[index] for index in orbit))
    for orbit in REFLECTION_ORBITS
)


def reflection_master_columns(
    evaluator: FivePointNumerator,
    momenta: Sequence[Vector],
    polarizations: Sequence[Vector],
    loop: Vector,
) -> dict[str, int]:
    return _master_basis_columns(
        evaluator,
        momenta,
        polarizations,
        loop,
        REFLECTION_BASIS_NAMES,
        REFLECTION_BASIS_EXPANSIONS,
    )


def _strict_odd28_coordinates() -> tuple[int, ...]:
    values = {name: 0 for name in ODD28_BASIS_NAMES}
    values.update(
        {
            "dA*B1*C3": 1,
            "dA*B2*C1": 1,
            "dA*B4*C3": -1,
            "dA*B2*C3": 1,
            "dB*A1*C3": -1,
            "dB*A4*C1": -1,
            "dC*A1*B1": -1,
            "dC*A1*B4": 1,
            "dC*A1*B2": 1,
            "dC*A4*B2": 1,
        }
    )
    return tuple(values[name] for name in ODD28_BASIS_NAMES)


STRICT_ODD28_COORDINATES = _strict_odd28_coordinates()


def _strict_reflection_coordinates() -> tuple[int, ...]:
    odd = STRICT_ODD28_COORDINATES
    coordinates: list[int] = []
    for orbit in REFLECTION_ORBITS:
        orbit_values = {odd[index] for index in orbit}
        if len(orbit_values) != 1:
            raise AssertionError("strict odd coordinates violate reflection orbits")
        coordinates.append(next(iter(orbit_values)))
    return tuple(coordinates)


STRICT_REFLECTION_COORDINATES = _strict_reflection_coordinates()


def reflection_symbolic_audit() -> dict:
    permutation_involution = all(
        REFLECTION_PERMUTATION[REFLECTION_PERMUTATION[index]] == index
        for index in range(len(REFLECTION_PERMUTATION))
    )
    orbit_histogram = {
        str(size): sum(len(orbit) == size for orbit in REFLECTION_ORBITS)
        for size in sorted({len(orbit) for orbit in REFLECTION_ORBITS})
    }
    reflection_rank = rank_over_rationals(_basis_matrix(REFLECTION_BASIS_EXPANSIONS))
    strict_from_odd = expand_basis_coordinates(
        STRICT_ODD28_COORDINATES, ODD28_BASIS_EXPANSIONS
    )
    strict_from_reflection = expand_basis_coordinates(
        STRICT_REFLECTION_COORDINATES, REFLECTION_BASIS_EXPANSIONS
    )
    recorded_strict = reduce_physical_polynomial(STRICT_Q_COEFFICIENTS)
    return {
        "odd_quotient_dimension": len(ODD28_BASIS_NAMES),
        "reflection_feature_action": "F_j(reflected kinematics) = -F_{pi(j)}(original kinematics)",
        "signed_permutation": {
            "permutation_is_involution": permutation_involution,
            "mapping": [
                {
                    "source": name,
                    "target": ODD28_BASIS_NAMES[REFLECTION_PERMUTATION[index]],
                    "sign": -1,
                }
                for index, name in enumerate(ODD28_BASIS_NAMES)
            ],
        },
        "coefficient_orbits": {
            "count": len(REFLECTION_ORBITS),
            "size_histogram": orbit_histogram,
            "basis_rank_over_Q": reflection_rank,
            "basis_names": list(REFLECTION_BASIS_NAMES),
        },
        "strict_coordinates": {
            "odd28": _coordinate_records(ODD28_BASIS_NAMES, STRICT_ODD28_COORDINATES),
            "reflection16": _coordinate_records(
                REFLECTION_BASIS_NAMES, STRICT_REFLECTION_COORDINATES
            ),
            "nonzero_odd28": sum(value != 0 for value in STRICT_ODD28_COORDINATES),
            "nonzero_reflection_orbits": sum(
                value != 0 for value in STRICT_REFLECTION_COORDINATES
            ),
        },
        "checks": {
            "strict_odd_expansion_equals_recorded": strict_from_odd == recorded_strict,
            "strict_reflection_expansion_equals_recorded": strict_from_reflection == recorded_strict,
        },
        "six_orbit_formula": "Q_strict = R3+R4+R6-R9-R12-R15 (one-indexed orbit ordering)",
    }


def reflection_feature_audit(
    profiles: Sequence[tuple[int, int]] = (
        (1_000_003, 6),
        (998_244_353, 8),
        (2_147_483_647, 10),
    ),
    samples_per_profile: int = 8,
    seed: int = 1_600_000,
) -> dict:
    records = []
    checked = 0
    passed = 0
    for profile_index, (prime, dimension) in enumerate(profiles):
        ops = FFOps(prime, dimension)
        profile_checked = 0
        profile_passed = 0
        for sample in range(samples_per_profile):
            factory = KinematicsFactory(ops, seed + 10_000 * profile_index + sample)
            momenta = factory.massless(5)
            polarizations = tuple(factory.transverse(momentum) for momentum in momenta)
            loop = factory.random_vector()
            reflected_momenta = (
                momenta[0], momenta[4], momenta[3], momenta[2], momenta[1]
            )
            reflected_polarizations = (
                polarizations[0], polarizations[4], polarizations[3], polarizations[2], polarizations[1]
            )
            reflected_loop = ops.neg(ops.add(loop, momenta[0]))
            evaluator = FivePointNumerator(ops)
            left = odd28_master_columns(evaluator, momenta, polarizations, loop)
            right = odd28_master_columns(
                evaluator, reflected_momenta, reflected_polarizations, reflected_loop
            )
            for source, target_index in zip(ODD28_BASIS_NAMES, REFLECTION_PERMUTATION):
                target = ODD28_BASIS_NAMES[target_index]
                ok = right[source] == (-left[target]) % prime
                checked += 1
                passed += int(ok)
                profile_checked += 1
                profile_passed += int(ok)
        records.append(
            {
                "prime": prime,
                "dimension": dimension,
                "samples": samples_per_profile,
                "column_checks": profile_checked,
                "passed": profile_passed,
            }
        )
    return {
        "profiles": records,
        "checked": checked,
        "passed": passed,
        "all_passed": checked == passed,
    }


# ---------------------------------------------------------------------------
# Rank filtrations and exact cut reconstructions
# ---------------------------------------------------------------------------

CUT_TYPES: tuple[tuple[int, ...], ...] = (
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



def incremental_rank_growth(rows: Sequence[Sequence[int]], prime: int) -> list[int]:
    """Rank of every prefix using one incremental row-echelon pass."""
    pivots: dict[int, list[int]] = {}
    growth: list[int] = []
    if not rows:
        return growth
    column_count = len(rows[0])
    for source in rows:
        row = [value % prime for value in source]
        for pivot in sorted(pivots):
            factor = row[pivot]
            if factor:
                basis_row = pivots[pivot]
                row = [
                    (row[column] - factor * basis_row[column]) % prime
                    for column in range(column_count)
                ]
        pivot = next((column for column, value in enumerate(row) if value), None)
        if pivot is not None:
            inverse = pow(row[pivot], prime - 2, prime)
            row = [value * inverse % prime for value in row]
            pivots[pivot] = row
        growth.append(len(pivots))
    return growth

def master_feature_rank_audit(
    prime: int = 1_000_003,
    dimension: int = 6,
    sample_count: int = 70,
    seed: int = 1_700_000,
) -> dict:
    ops = FFOps(prime, dimension)
    physical_rows: list[list[int]] = []
    odd_rows: list[list[int]] = []
    reflection_rows: list[list[int]] = []
    physical_names = tuple(physical_q_column_name(m) for m in PHYSICAL_Q_SUPPORT)
    rank_growth: list[int] = []
    for sample in range(sample_count):
        factory = KinematicsFactory(ops, seed + sample)
        momenta = factory.massless(5)
        polarizations = tuple(factory.transverse(momentum) for momentum in momenta)
        loop = factory.random_vector()
        evaluator = FivePointNumerator(ops)
        values = physical_q_master_columns(evaluator, momenta, polarizations, loop)
        row = [values[name] for name in physical_names]
        physical_rows.append(row)
        odd_rows.append(list(project_feature_row(row, ODD28_BASIS_EXPANSIONS, prime)))
        reflection_rows.append(
            list(project_feature_row(row, REFLECTION_BASIS_EXPANSIONS, prime))
        )
    rank_growth = incremental_rank_growth(physical_rows, prime)
    physical_rank = rank_mod_prime(physical_rows, prime)
    return {
        "prime": prime,
        "dimension": dimension,
        "sample_count": sample_count,
        "rank_growth": rank_growth,
        "ranks": {
            "physical64": physical_rank,
            "odd28": rank_mod_prime(odd_rows, prime),
            "reflection16": rank_mod_prime(reflection_rows, prime),
        },
        "full125_inferred_rank": physical_rank,
        "full125_nullity": 125 - physical_rank,
        "no_additional_master_kernel_beyond_transversality": physical_rank == 64,
    }


def full_q_cut_rank_profile(
    prime: int = 1_000_003,
    dimension: int = 6,
    sample_count: int = 70,
    external_seed: int = 1_800_000,
    cut_seed: int = 1_900_000,
) -> dict:
    records = []
    for topology_index, sizes in enumerate(CUT_TYPES):
        physical_rows: list[list[int]] = []
        even_rows: list[list[int]] = []
        odd_rows: list[list[int]] = []
        reflection_rows: list[list[int]] = []
        attempt = 0
        while len(physical_rows) < sample_count and attempt < sample_count * 20:
            try:
                row = physical_q_cut_feature_row(
                    prime,
                    dimension,
                    sizes,
                    external_seed + 1000 * topology_index + attempt,
                    cut_seed + 1000 * topology_index + attempt,
                )
            except (ZeroDivisionError, RuntimeError, ValueError):
                attempt += 1
                continue
            physical_rows.append(list(row))
            even_rows.append(list(project_feature_row(row, EVEN_BASIS_EXPANSIONS, prime)))
            odd_rows.append(list(project_feature_row(row, ODD28_BASIS_EXPANSIONS, prime)))
            reflection_rows.append(
                list(project_feature_row(row, REFLECTION_BASIS_EXPANSIONS, prime))
            )
            attempt += 1
        if len(physical_rows) != sample_count:
            raise RuntimeError(f"failed to collect rows for cut topology {sizes}")
        physical_rank = rank_mod_prime(physical_rows, prime)
        records.append(
            {
                "cut_sizes": list(sizes),
                "rank_physical64": physical_rank,
                "rank_even36": rank_mod_prime(even_rows, prime),
                "rank_odd28": rank_mod_prime(odd_rows, prime),
                "rank_reflection16": rank_mod_prime(reflection_rows, prime),
                "rank_full125_inferred": physical_rank,
                "nullity_full125_inferred": 125 - physical_rank,
            }
        )
    return {
        "prime": prime,
        "dimension": dimension,
        "samples_per_topology": sample_count,
        "records": records,
        "signatures": {
            "physical64": [record["rank_physical64"] for record in records],
            "even36": [record["rank_even36"] for record in records],
            "odd28": [record["rank_odd28"] for record in records],
            "reflection16": [record["rank_reflection16"] for record in records],
        },
    }


@dataclass(frozen=True)
class PhysicalQCutEquation:
    row: tuple[int, ...]
    target: int
    external_seed: int
    cut_seed: int


def physical_q_cut_equation(
    prime: int,
    dimension: int,
    sizes: Sequence[int],
    external_seed: int,
    cut_seed: int,
) -> PhysicalQCutEquation:
    # Target extraction uses common C/F/C1 sectors from the published
    # representative but never imports strict coefficients.
    target_equation = q_cut_equation(
        prime, dimension, sizes, external_seed, cut_seed
    )
    row = physical_q_cut_feature_row(
        prime, dimension, sizes, external_seed, cut_seed
    )
    return PhysicalQCutEquation(
        row=row,
        target=target_equation.target,
        external_seed=external_seed,
        cut_seed=cut_seed,
    )


def _solve_rows(
    rows: Sequence[Sequence[int]],
    targets: Sequence[int],
    prime: int,
    names: Sequence[str],
) -> dict:
    variable_count = len(names)
    rank = rank_mod_prime(rows, prime)
    augmented_rank = rank_mod_prime(
        [list(row) + [target] for row, target in zip(rows, targets)], prime
    )
    particular, null_basis, pivots = solve_affine_mod(
        rows, targets, prime, variable_count
    )
    centered = [centered_residue(value, prime) for value in particular]
    square_determinant = None
    if len(rows) >= variable_count:
        square_determinant = determinant_mod(
            [list(row) for row in rows[:variable_count]], prime
        )
    return {
        "columns": variable_count,
        "rank": rank,
        "augmented_rank": augmented_rank,
        "nullity": len(null_basis),
        "pivot_columns": pivots,
        "solution_mod_prime": particular,
        "solution_centered": centered,
        "nonzero_solution_coordinates": sum(value != 0 for value in centered),
        "first_square_minor_determinant_mod_p": square_determinant,
        "solution_records": _coordinate_records(names, centered),
    }


def reconstruct_full_q_from_triple(
    prime: int = 1_000_003,
    dimension: int = 6,
    sample_count: int = 64,
    external_seed: int = 2_000_000,
    cut_seed: int = 2_100_000,
) -> dict:
    if sample_count < 64:
        raise ValueError("at least 64 scalar equations are required")
    rows: list[tuple[int, ...]] = []
    targets: list[int] = []
    rank_growth: list[int] = []
    attempt = 0
    while len(rows) < sample_count and attempt < sample_count * 20:
        try:
            equation = physical_q_cut_equation(
                prime,
                dimension,
                (3, 1, 1),
                external_seed + attempt,
                cut_seed + attempt,
            )
        except (ZeroDivisionError, RuntimeError, ValueError):
            attempt += 1
            continue
        rows.append(equation.row)
        targets.append(equation.target)
        attempt += 1
    if len(rows) != sample_count:
        raise RuntimeError("failed to collect the requested full-Q equations")
    rank_growth = incremental_rank_growth(rows, prime)

    names = tuple(physical_q_column_name(monomial) for monomial in PHYSICAL_Q_SUPPORT)
    solution = _solve_rows(rows, targets, prime, names)
    reconstructed = {
        monomial: coefficient
        for monomial, coefficient in zip(
            PHYSICAL_Q_SUPPORT, solution["solution_centered"]
        )
        if coefficient
    }
    solution.update(
        {
            "prime": prime,
            "dimension": dimension,
            "cut_sizes": [3, 1, 1],
            "sample_count": sample_count,
            "rank_growth": rank_growth,
            "matches_recorded_strict_post_audit": reconstructed
            == reduce_physical_polynomial(STRICT_Q_COEFFICIENTS),
            "strict_coefficients_used_in_solve": False,
            "reconstructed_polynomial": _polynomial_records(reconstructed),
        }
    )
    return solution


def reconstruct_reflection_q_from_triple(
    prime: int = 1_000_003,
    dimension: int = 6,
    sample_count: int = 16,
    external_seed: int = 2_200_000,
    cut_seed: int = 2_300_000,
) -> dict:
    if sample_count < 16:
        raise ValueError("at least 16 scalar equations are required")
    rows: list[tuple[int, ...]] = []
    targets: list[int] = []
    rank_growth: list[int] = []
    attempt = 0
    while len(rows) < sample_count and attempt < sample_count * 20:
        try:
            equation = physical_q_cut_equation(
                prime,
                dimension,
                (3, 1, 1),
                external_seed + attempt,
                cut_seed + attempt,
            )
        except (ZeroDivisionError, RuntimeError, ValueError):
            attempt += 1
            continue
        row = project_feature_row(
            equation.row, REFLECTION_BASIS_EXPANSIONS, prime
        )
        rows.append(row)
        targets.append(equation.target)
        attempt += 1
    if len(rows) != sample_count:
        raise RuntimeError("failed to collect reflection-basis equations")
    rank_growth = incremental_rank_growth(rows, prime)
    solution = _solve_rows(rows, targets, prime, REFLECTION_BASIS_NAMES)
    centered = tuple(solution["solution_centered"])
    solution.update(
        {
            "prime": prime,
            "dimension": dimension,
            "cut_sizes": [3, 1, 1],
            "sample_count": sample_count,
            "rank_growth": rank_growth,
            "matches_recorded_strict_post_audit": centered
            == STRICT_REFLECTION_COORDINATES,
            "strict_coefficients_used_in_solve": False,
        }
    )
    return solution


def validate_physical_q_coefficients_on_cut_suite(
    coefficients: Mapping[Monomial, int],
    prime: int = 1_000_003,
    dimension: int = 6,
    samples_per_topology: int = 1,
    external_seed: int = 2_400_000,
    cut_seed: int = 2_500_000,
) -> dict:
    vector = [coefficients.get(monomial, 0) % prime for monomial in PHYSICAL_Q_SUPPORT]
    checked = 0
    passed = 0
    records = []
    for topology_index, sizes in enumerate(CUT_TYPES):
        topology_checked = 0
        topology_passed = 0
        attempt = 0
        while topology_checked < samples_per_topology and attempt < samples_per_topology * 30:
            try:
                equation = physical_q_cut_equation(
                    prime,
                    dimension,
                    sizes,
                    external_seed + 1000 * topology_index + attempt,
                    cut_seed + 1000 * topology_index + attempt,
                )
            except (ZeroDivisionError, RuntimeError, ValueError):
                attempt += 1
                continue
            value = sum(entry * coefficient for entry, coefficient in zip(equation.row, vector)) % prime
            ok = value == equation.target
            checked += 1
            passed += int(ok)
            topology_checked += 1
            topology_passed += int(ok)
            attempt += 1
        if topology_checked != samples_per_topology:
            raise RuntimeError(f"failed to collect holdouts for {sizes}")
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


def minimality_audit() -> dict:
    strict = reduce_physical_polynomial(STRICT_Q_COEFFICIENTS)
    odd_coordinates = STRICT_ODD28_COORDINATES
    reflection_coordinates = STRICT_REFLECTION_COORDINATES
    dA_total = sum(
        coefficient
        for name, coefficient in zip(ODD28_BASIS_NAMES, odd_coordinates)
        if name.startswith("dA*") and name != "dA*dB*dC"
    )
    dB_total = sum(
        coefficient
        for name, coefficient in zip(ODD28_BASIS_NAMES, odd_coordinates)
        if name.startswith("dB*")
    )
    dC_total = sum(
        coefficient
        for name, coefficient in zip(ODD28_BASIS_NAMES, odd_coordinates)
        if name.startswith("dC*")
    )
    return {
        "support_counts": {
            "physical_routed_monomials": len(strict),
            "odd28_primitive_terms": sum(value != 0 for value in odd_coordinates),
            "reflection16_primitive_orbits": sum(
                value != 0 for value in reflection_coordinates
            ),
        },
        "loop_degree": {
            "all_T_odd_tensors_have_degree_at_most": 2,
            "reason": "every odd parity tensor contains dA, dB, or dC, which is purely external",
            "strict_quadratic_coefficients": {
                "dA_times_BC": dA_total,
                "dB_times_AC": dB_total,
                "dC_times_AB": dC_total,
            },
            "strict_highest_part": "2*(dA*B*C - dB*A*C + dC*A*B)",
            "strict_degree_is_exactly": 2,
            "rank_at_most_one_solution_exists": False,
            "no_lower_rank_reason": "the physical64 triple-cut system has a unique solution and its quadratic projection is nonzero",
        },
        "minimality_scope": (
            "Six is minimal only in the canonical primitive reflection-orbit dictionary; "
            "arbitrary redefinitions can package several orbits into one named structure."
        ),
    }


def reconstruct_hierarchy_from_triple(
    prime: int = 1_000_003,
    dimension: int = 6,
    sample_count: int = 64,
    external_seed: int = 2_600_000,
    cut_seed: int = 2_700_000,
    include_matrix: bool = False,
) -> dict:
    """Collect one 64-row system and solve the 64, 28, and 16 hierarchies.

    This is the efficient release-certificate path: the expensive tree RHS is
    computed once per row, then the same rows are projected to the parity and
    reflection-adapted bases.
    """
    if sample_count < 64:
        raise ValueError("the hierarchy certificate requires at least 64 rows")
    physical_rows: list[tuple[int, ...]] = []
    odd_rows_accum: list[tuple[int, ...]] = []
    reflection_rows_accum: list[tuple[int, ...]] = []
    targets: list[int] = []
    growth64: list[int] = []
    growth28: list[int] = []
    growth16: list[int] = []
    attempt = 0
    while len(physical_rows) < sample_count and attempt < sample_count * 20:
        try:
            equation = physical_q_cut_equation(
                prime,
                dimension,
                (3, 1, 1),
                external_seed + attempt,
                cut_seed + attempt,
            )
        except (ZeroDivisionError, RuntimeError, ValueError):
            attempt += 1
            continue
        physical_rows.append(equation.row)
        targets.append(equation.target)
        odd_row = project_feature_row(equation.row, ODD28_BASIS_EXPANSIONS, prime)
        reflection_row = project_feature_row(
            equation.row, REFLECTION_BASIS_EXPANSIONS, prime
        )
        odd_rows_accum.append(odd_row)
        reflection_rows_accum.append(reflection_row)
        attempt += 1
    if len(physical_rows) != sample_count:
        raise RuntimeError("failed to collect hierarchy reconstruction rows")

    odd_rows = odd_rows_accum
    reflection_rows = reflection_rows_accum
    growth64 = incremental_rank_growth(physical_rows, prime)
    growth28 = incremental_rank_growth(odd_rows, prime)
    growth16 = incremental_rank_growth(reflection_rows, prime)
    physical_names = tuple(physical_q_column_name(m) for m in PHYSICAL_Q_SUPPORT)
    full_solution = _solve_rows(physical_rows, targets, prime, physical_names)
    odd_solution = _solve_rows(odd_rows, targets, prime, ODD28_BASIS_NAMES)
    reflection_solution = _solve_rows(
        reflection_rows, targets, prime, REFLECTION_BASIS_NAMES
    )

    reconstructed_full = {
        monomial: coefficient
        for monomial, coefficient in zip(
            PHYSICAL_Q_SUPPORT, full_solution["solution_centered"]
        )
        if coefficient
    }
    full_solution["matches_recorded_strict_post_audit"] = (
        reconstructed_full == reduce_physical_polynomial(STRICT_Q_COEFFICIENTS)
    )
    full_solution["reconstructed_polynomial"] = _polynomial_records(reconstructed_full)
    odd_solution["matches_recorded_strict_post_audit"] = (
        tuple(odd_solution["solution_centered"]) == STRICT_ODD28_COORDINATES
    )
    reflection_solution["matches_recorded_strict_post_audit"] = (
        tuple(reflection_solution["solution_centered"])
        == STRICT_REFLECTION_COORDINATES
    )
    result = {
        "prime": prime,
        "dimension": dimension,
        "cut_sizes": [3, 1, 1],
        "sample_count": sample_count,
        "external_seed": external_seed,
        "cut_seed": cut_seed,
        "strict_coefficients_used_in_solve": False,
        "rank_growth": {
            "physical64": growth64,
            "odd28": growth28,
            "reflection16": growth16,
        },
        "solutions": {
            "physical64": full_solution,
            "odd28": odd_solution,
            "reflection16": reflection_solution,
        },
    }
    if include_matrix:
        result["matrix"] = [list(row) for row in physical_rows]
        result["targets"] = targets
    return result
