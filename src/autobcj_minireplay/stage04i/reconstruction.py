"""Small exact linear-algebra helpers and the Stage-04B rank certificate."""
from __future__ import annotations

from typing import Sequence


def rank_mod_prime(matrix: Sequence[Sequence[int]], prime: int) -> int:
    if not matrix:
        return 0
    work = [[value % prime for value in row] for row in matrix]
    row_count = len(work)
    column_count = len(work[0])
    rank = 0
    for column in range(column_count):
        pivot = next((row for row in range(rank, row_count) if work[row][column]), None)
        if pivot is None:
            continue
        work[rank], work[pivot] = work[pivot], work[rank]
        inverse = pow(work[rank][column], prime - 2, prime)
        work[rank] = [value * inverse % prime for value in work[rank]]
        for row in range(row_count):
            if row != rank and work[row][column]:
                factor = work[row][column]
                work[row] = [
                    (work[row][j] - factor * work[rank][j]) % prime
                    for j in range(column_count)
                ]
        rank += 1
        if rank == row_count:
            break
    return rank


RECONSTRUCTION_AUDIT = {
    "prime": 1_000_003,
    "samples": 800,
    "cut": [[1, 2, 3], [4], [5]],
    "basis_families": {
        "T_adjacent_triple_loop": {"columns": 625, "rank": 320, "augmented_rank": 321},
        "U_nonadjacent_triple_loop": {"columns": 625, "rank": 283, "augmented_rank": 284},
        "D_double_contact": {"columns": 150, "rank": 60, "augmented_rank": 61},
        "S_known_C_F_Q_placements": {"columns": 15, "rank": 15, "augmented_rank": 16},
        "all_1415_columns": {"columns": 1415, "rank": 497, "augmented_rank": 497},
        "T_plus_S": {"columns": 640, "rank": 330, "augmented_rank": 330},
    },
    "single_column_screen_against_T": [
        {"name": f"C_Y{i}", "rank": 321, "augmented_rank": 322, "sufficient": False}
        for i in range(1, 6)
    ]
    + [
        {"name": f"F_Y{i}", "rank": 321, "augmented_rank": 321 if i == 5 else 322, "sufficient": i == 5}
        for i in range(1, 6)
    ]
    + [
        {"name": f"Q_Y{i}", "rank": 320, "augmented_rank": 321, "sufficient": False}
        for i in range(1, 6)
    ],
    "minimal_quotient_breaker": {"name": "F_Y5", "coefficient": "-1/4"},
    "strict_tensor_nonzero_monomials": 22,
}
