"""Minimal five-point Q-sector reference data used by the replay engine.

This module intentionally keeps only the small reference-support coefficient
seed and the exact rational rank helper needed by the five-point Q replay.  It
excludes larger literature-comparison, surface, routing-coboundary, and convention-search
audits from the original research snapshot.
"""
from __future__ import annotations

import collections
from fractions import Fraction
from typing import Iterable, Mapping, Sequence

Monomial = tuple[int, int, int]
Polynomial = dict[Monomial, int]


def _expanded_product(
    coefficient: int,
    a_terms: Mapping[int, int],
    b_terms: Mapping[int, int],
    c_terms: Mapping[int, int],
) -> Polynomial:
    result: collections.defaultdict[Monomial, int] = collections.defaultdict(int)
    for a_index, a_coefficient in a_terms.items():
        for b_index, b_coefficient in b_terms.items():
            for c_index, c_coefficient in c_terms.items():
                result[(a_index, b_index, c_index)] += (
                    coefficient * a_coefficient * b_coefficient * c_coefficient
                )
    return {monomial: value for monomial, value in result.items() if value}


def _sum_polynomials(polynomials: Iterable[Mapping[Monomial, int]]) -> Polynomial:
    result: collections.defaultdict[Monomial, int] = collections.defaultdict(int)
    for polynomial in polynomials:
        for monomial, coefficient in polynomial.items():
            result[monomial] += coefficient
    return {monomial: coefficient for monomial, coefficient in result.items() if coefficient}


# The reference-support seed fixes the same 22 routed monomial support used by
# the legacy 04I target-extraction routine.  It is not a strict-solution input.
REFERENCE_Q_SUPPORT_STRUCTURES: tuple[Polynomial, ...] = (
    _expanded_product(2, {4: 1, 5: 1, 1: -1}, {2: 1}, {3: 1}),
    _expanded_product(1, {1: 1}, {1: -1, 4: -1, 5: 2}, {3: 1}),
    _expanded_product(1, {4: 1, 5: -2}, {1: 1, 4: 1}, {3: 1}),
    _expanded_product(-2, {4: 1}, {2: 1}, {5: 1}),
    _expanded_product(2, {1: 1}, {2: 1}, {1: 1, 5: 1}),
    _expanded_product(2, {4: 1, 5: 1}, {2: 1}, {1: 1}),
    _expanded_product(-1, {1: 1}, {1: 1, 4: 1}, {1: 1, 5: -2}),
    _expanded_product(-1, {4: 1}, {1: 1, 4: 1, 5: -2}, {1: 1}),
)

REFERENCE_Q_COEFFICIENTS: Polynomial = _sum_polynomials(REFERENCE_Q_SUPPORT_STRUCTURES)


def rank_over_rationals(matrix: Sequence[Sequence[int]]) -> int:
    """Small exact Gaussian elimination over Q."""
    if not matrix:
        return 0
    work = [[Fraction(value) for value in row] for row in matrix]
    row_count = len(work)
    column_count = len(work[0])
    rank = 0
    for column in range(column_count):
        pivot = next((row for row in range(rank, row_count) if work[row][column]), None)
        if pivot is None:
            continue
        work[rank], work[pivot] = work[pivot], work[rank]
        pivot_value = work[rank][column]
        work[rank] = [value / pivot_value for value in work[rank]]
        for row in range(row_count):
            if row == rank or not work[row][column]:
                continue
            factor = work[row][column]
            work[row] = [
                work[row][index] - factor * work[rank][index]
                for index in range(column_count)
            ]
        rank += 1
        if rank == row_count:
            break
    return rank
