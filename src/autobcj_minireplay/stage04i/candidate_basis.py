"""Candidate column families used in the Stage-04B obstruction screen."""
from __future__ import annotations

import itertools
from typing import Callable, Sequence

from .cuts import bracket_expand, corner_graph_terms
from .finite_field import FFOps, Vector
from .five_point import FivePointNumerator

ColumnValues = dict[str, int]
MasterColumnFunction = Callable[
    [FivePointNumerator, Sequence[Vector], Sequence[Vector], Vector],
    ColumnValues,
]


def _rotate(sequence, shift: int):
    shift %= 5
    return tuple(sequence[shift:]) + tuple(sequence[:shift])


def known_single_placements(
    evaluator: FivePointNumerator,
    momenta: Sequence[Vector],
    polarizations: Sequence[Vector],
    loop: Vector,
) -> ColumnValues:
    """The 15 cyclic C/F/Q times Y_r placement columns."""
    o = evaluator.ops
    loops = evaluator.loop_momenta(momenta, loop)
    values = {f"{kind}_Y{r}": 0 for kind in ("C", "F", "Q") for r in range(1, 6)}
    for shift in range(5):
        k = _rotate(momenta, shift)
        e = _rotate(polarizations, shift)
        l = _rotate(loops, shift)
        e45 = o.dot(e[3], e[4])
        C = evaluator.C((0, 1, 2), k, e, l)
        F = evaluator.delta_f(k, e)
        Q = evaluator.state_count * evaluator.quarter * evaluator.q_known(e, l) % evaluator.p
        seeds = {"C": C, "F": F, "Q": Q}
        y = [o.dot(x, x) for x in l]
        for kind, seed in seeds.items():
            for r in range(5):
                name = f"{kind}_Y{r + 1}"
                values[name] = (values[name] + seed * e45 * y[r]) % evaluator.p
    return values


def adjacent_triple_loop(
    evaluator: FivePointNumerator,
    momenta: Sequence[Vector],
    polarizations: Sequence[Vector],
    loop: Vector,
) -> ColumnValues:
    """625 columns (l_a.e1)(l_b.e2)(l_c.e3)(e4.e5)Y_r."""
    o = evaluator.ops
    loops = evaluator.loop_momenta(momenta, loop)
    values = {
        f"T_L{a}{b}{c}_Y{r}": 0
        for a in range(1, 6)
        for b in range(1, 6)
        for c in range(1, 6)
        for r in range(1, 6)
    }
    for shift in range(5):
        e = _rotate(polarizations, shift)
        l = _rotate(loops, shift)
        pair = o.dot(e[3], e[4])
        a_dots = [o.dot(x, e[0]) for x in l]
        b_dots = [o.dot(x, e[1]) for x in l]
        c_dots = [o.dot(x, e[2]) for x in l]
        y = [o.dot(x, x) for x in l]
        for a in range(5):
            for b in range(5):
                ab = a_dots[a] * b_dots[b] % evaluator.p
                for c in range(5):
                    abc = ab * c_dots[c] % evaluator.p * pair % evaluator.p
                    for r in range(5):
                        name = f"T_L{a + 1}{b + 1}{c + 1}_Y{r + 1}"
                        values[name] = (values[name] + abc * y[r]) % evaluator.p
    return values


def nonadjacent_triple_loop(
    evaluator: FivePointNumerator,
    momenta: Sequence[Vector],
    polarizations: Sequence[Vector],
    loop: Vector,
) -> ColumnValues:
    """625 nonadjacent-pair columns used in the wide-space audit."""
    o = evaluator.ops
    loops = evaluator.loop_momenta(momenta, loop)
    values = {
        f"U_L{a}{b}{c}_Y{r}": 0
        for a in range(1, 6)
        for b in range(1, 6)
        for c in range(1, 6)
        for r in range(1, 6)
    }
    for shift in range(5):
        e = _rotate(polarizations, shift)
        l = _rotate(loops, shift)
        pair = o.dot(e[2], e[4])
        a_dots = [o.dot(x, e[0]) for x in l]
        b_dots = [o.dot(x, e[1]) for x in l]
        c_dots = [o.dot(x, e[3]) for x in l]
        y = [o.dot(x, x) for x in l]
        for a in range(5):
            for b in range(5):
                ab = a_dots[a] * b_dots[b] % evaluator.p
                for c in range(5):
                    abc = ab * c_dots[c] % evaluator.p * pair % evaluator.p
                    for r in range(5):
                        name = f"U_L{a + 1}{b + 1}{c + 1}_Y{r + 1}"
                        values[name] = (values[name] + abc * y[r]) % evaluator.p
    return values


def double_contact(
    evaluator: FivePointNumerator,
    momenta: Sequence[Vector],
    polarizations: Sequence[Vector],
    loop: Vector,
) -> ColumnValues:
    """150 double-contact columns with one loop-polarization factor."""
    o = evaluator.ops
    loops = evaluator.loop_momenta(momenta, loop)
    pair_names = ("23_45", "24_35", "25_34")
    values = {
        f"P{pair}_L{v}_Y{a}{b}": 0
        for pair in pair_names
        for v in range(1, 6)
        for a in range(1, 6)
        for b in range(a + 1, 6)
    }
    for shift in range(5):
        e = _rotate(polarizations, shift)
        l = _rotate(loops, shift)
        pairs = {
            "23_45": o.dot(e[1], e[2]) * o.dot(e[3], e[4]) % evaluator.p,
            "24_35": o.dot(e[1], e[3]) * o.dot(e[2], e[4]) % evaluator.p,
            "25_34": o.dot(e[1], e[4]) * o.dot(e[2], e[3]) % evaluator.p,
        }
        dots = [o.dot(l[v], e[0]) for v in range(5)]
        y = [o.dot(x, x) for x in l]
        for pair_name, pair_value in pairs.items():
            for v, dot_value in enumerate(dots):
                base = pair_value * dot_value % evaluator.p
                for a in range(5):
                    for b in range(a + 1, 5):
                        name = f"P{pair_name}_L{v + 1}_Y{a + 1}{b + 1}"
                        values[name] = (values[name] + base * y[a] * y[b]) % evaluator.p
    return values


def graph_column_values(
    master_columns: MasterColumnFunction,
    evaluator: FivePointNumerator,
    momenta: Sequence[Vector],
    polarizations: Sequence[Vector],
    loop: Vector,
    corner_trees,
) -> ColumnValues:
    expansions = [bracket_expand(tree) for tree in corner_trees]
    totals: ColumnValues | None = None
    for choices in itertools.product(*(list(expansion.items()) for expansion in expansions)):
        word: tuple[int, ...] = ()
        coefficient = 1
        for subword, subcoefficient in choices:
            word += subword
            coefficient *= subcoefficient
        values = master_columns(
            evaluator,
            tuple(momenta[i] for i in word),
            tuple(polarizations[i] for i in word),
            loop,
        )
        if totals is None:
            totals = {name: 0 for name in values}
        for name, value in values.items():
            totals[name] = (totals[name] + coefficient * value) % evaluator.p
    if totals is None:
        raise RuntimeError("empty graph-column expansion")
    return totals


def cut_column_values(
    ops: FFOps,
    master_columns: MasterColumnFunction,
    evaluator: FivePointNumerator,
    momenta: Sequence[Vector],
    polarizations: Sequence[Vector],
    blocks,
    cuts,
) -> ColumnValues:
    corner_terms = [
        corner_graph_terms(ops, momenta, block, cuts[index])
        for index, block in enumerate(blocks)
    ]
    totals: ColumnValues | None = None
    for combination in itertools.product(*corner_terms):
        trees = tuple(tree for corner, _ in combination for tree in corner)
        denominator = 1
        for _, factor in combination:
            denominator = denominator * factor % ops.prime
        values = graph_column_values(
            master_columns,
            evaluator,
            momenta,
            polarizations,
            cuts[0],
            trees,
        )
        if totals is None:
            totals = {name: 0 for name in values}
        inverse = ops.inv(denominator)
        for name, value in values.items():
            totals[name] = (totals[name] + value * inverse) % ops.prime
    if totals is None:
        raise RuntimeError("empty cut-column expansion")
    return totals
