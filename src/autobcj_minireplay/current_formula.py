"""Blind coefficient basis for the currently transcribed five-point formula.

This is intentionally narrower than the future power-counting ansatz.  It
assumes the tensor *shapes* displayed in arXiv:2509.25129v1, Eqs. (B1)--(B6),
but treats every common-sector prefactor, every physical routed-Q monomial,
and both pieces of the one-leg deformation as unknown coefficients.  Cut
targets are direct physical-state sums supplied by ``FullCutSample``.

The module has no dependency on ``five_point``, ``legacy_q_data``, or any
recorded coefficient table.  Known formula coefficients belong only in a
separate post-solve audit.
"""
from __future__ import annotations

from dataclasses import dataclass
import itertools
from typing import TYPE_CHECKING, Mapping, Sequence

from .linear_algebra import rank_mod_prime, solve_affine_mod
from .stage04i.cuts import bracket_expand, corner_graph_terms
from .stage04i.finite_field import FFOps, Matrix, Vector
from .stage04i.full_cut import FullCutEquation, FullCutSample, hash_full_cut_row

if TYPE_CHECKING:
    from .stage04i.dimension_cut import DimensionCutSample


A_ROUTES = (1, 3, 4, 5)
B_ROUTES = (1, 2, 4, 5)
C_ROUTES = (1, 2, 3, 5)
PHYSICAL_Q_MONOMIALS = tuple(
    (a, b, c) for a in A_ROUTES for b in B_ROUTES for c in C_ROUTES
)

COMMON_COLUMN_NAMES = (
    "B1_C12345",
    "B4_C123_contact",
    "B6_F12_q45e3_contact",
    "B6_F23_q45e1_contact",
    "B6_F13_q45e2_contact",
)
Q_COLUMN_NAMES = tuple(
    f"B6_Q_A{a}B{b}C{c}_contact" for a, b, c in PHYSICAL_Q_MONOMIALS
)
DOUBLE_CONTACT_COLUMN_NAMES = (
    "B4_C1_double_contact",
    "B5_K3e1_double_contact",
    "B5_K5e1_double_contact",
)
CURRENT_FORMULA_COLUMN_NAMES = (
    COMMON_COLUMN_NAMES + Q_COLUMN_NAMES + DOUBLE_CONTACT_COLUMN_NAMES
)

CURRENT_FORMULA_BASIS_ASSUMPTIONS = (
    "B1--B6 tensor shapes are treated as a declared formula-shaped ansatz",
    "the Q bracket is expanded in the 64-dimensional transversality quotient",
    "all five cyclic placements use the fixed adjacent loop routing",
    "no claim of completeness in the general local power-counting ansatz",
)

# JSON-safe formal normalization manifest.  This is hashed into every blind
# reconstruction artifact, so reusing a column name with a different tensor,
# routing, cyclic prescription, or state-count placement changes the basis ID.
CURRENT_FORMULA_BASIS_DEFINITIONS = {
    "schema": "autobcj.current-formula-basis.v1",
    "loop_routing": {
        "ell_i": "ell_i = ell_1 + sum_{j=1}^{i-1} k_j",
        "Y_i": "Y_i = ell_i^2",
        "q45": "q45 = (k5-k4)/2",
    },
    "cyclic_sum": {
        "range": [0, 1, 2, 3, 4],
        "action": "simultaneously rotate (k_i,epsilon_i,ell_i) by the shift",
        "placement": "all contact columns are summed after evaluating one rooted master",
    },
    "column_families": {
        "B1_C12345": "C_(12345)",
        "B4_C123_contact": "cyc[C_(123)*(epsilon4.epsilon5)*Y5]",
        "B6_F12_q45e3_contact": "cyc[tr(f1*f2)*(q45.epsilon3)*(epsilon4.epsilon5)*Y5]",
        "B6_F23_q45e1_contact": "cyc[tr(f2*f3)*(q45.epsilon1)*(epsilon4.epsilon5)*Y5]",
        "B6_F13_q45e2_contact": "cyc[tr(f1*f3)*(q45.epsilon2)*(epsilon4.epsilon5)*Y5]",
        "B6_Q_ABC_contact": "cyc[(D_spin-2)*(ell_a.epsilon1)*(ell_b.epsilon2)*(ell_c.epsilon3)*(epsilon4.epsilon5)*Y5]",
        "B4_C1_double_contact": "cyc[C_(1)*(epsilon2.epsilon3)*(epsilon4.epsilon5)*Y3*Y5]",
        "B5_K3e1_double_contact": "cyc[(D_spin-2)*(k3.epsilon1)*(epsilon2.epsilon3)*(epsilon4.epsilon5)*Y3*Y5]",
        "B5_K5e1_double_contact": "cyc[(D_spin-2)*(k5.epsilon1)*(epsilon2.epsilon3)*(epsilon4.epsilon5)*Y3*Y5]",
    },
    "trace_normalization": {
        "f_i": "k_i tensor epsilon_i - epsilon_i tensor k_i",
        "g_i": "f_i-(ell_i.epsilon_i)*identity",
        "C_A": "Tr(product_{i in A} g_i)",
        "empty_trace": "Tr(1)=D_spin-2",
        "single_f_trace": "tr(f_i)=0",
    },
    "q_routes": {
        "A": [1, 3, 4, 5],
        "B": [1, 2, 4, 5],
        "C": [1, 2, 3, 5],
        "order": "lexicographic A then B then C",
        "quotient_relations": ["A2=A1", "B3=B2", "C4=C3"],
    },
    "descendant_lift": {
        "graph_set": "complete rooted cubic corner graph expansion",
        "jacobi_words": "expand every corner bracket into signed leaf words",
        "weight": "signed master column divided by every uncut cubic propagator",
        "loop_origin": "first cut momentum of the rooted topology",
    },
    "unknown_coefficient_normalization": (
        "the displayed column tensors contain no fixed B1/B4/B5/B6 prefactor; "
        "each of the 72 scalar multipliers is solved"
    ),
}


@dataclass(frozen=True)
class FormulaPrimitiveEvaluator:
    """Known-answer-free implementation of the B1 trace primitives."""

    ops: FFOps
    state_count: int | None = None

    def __post_init__(self) -> None:
        count = self.ops.dimension - 2 if self.state_count is None else self.state_count
        object.__setattr__(self, "state_count", int(count) % self.ops.prime)

    @property
    def p(self) -> int:
        return self.ops.prime

    def loop_momenta(
        self, momenta: Sequence[Vector], loop: Vector
    ) -> tuple[Vector, ...]:
        running = tuple(loop)
        result: list[Vector] = []
        for momentum in momenta:
            result.append(running)
            running = self.ops.add(running, momentum)
        return tuple(result)

    def f_matrix(self, momentum: Vector, polarization: Vector) -> Matrix:
        return self.ops.mat_sub(
            self.ops.outer(momentum, self.ops.metric_lower(polarization)),
            self.ops.outer(polarization, self.ops.metric_lower(momentum)),
        )

    def trace_f_word(
        self,
        positions: Sequence[int],
        momenta: Sequence[Vector],
        polarizations: Sequence[Vector],
    ) -> int:
        if not positions:
            assert self.state_count is not None
            return self.state_count
        if len(positions) == 1:
            return 0
        matrix = self.ops.eye()
        for position in positions:
            matrix = self.ops.mat_mul(
                matrix,
                self.f_matrix(momenta[position], polarizations[position]),
            )
        return self.ops.mat_trace(matrix)

    def C(
        self,
        positions: Sequence[int],
        momenta: Sequence[Vector],
        polarizations: Sequence[Vector],
        loop_momenta: Sequence[Vector],
    ) -> int:
        """Evaluate ``Tr(prod g_i)`` with ``Tr(empty)=D_spin-2``."""
        matrix = self.ops.eye()
        empty_coefficient = 1
        for position in positions:
            scalar = self.ops.dot(loop_momenta[position], polarizations[position])
            field_strength = self.f_matrix(
                momenta[position], polarizations[position]
            )
            shifted = tuple(
                tuple(
                    (
                        field_strength[row][column]
                        - (scalar if row == column else 0)
                    )
                    % self.p
                    for column in range(self.ops.dimension)
                )
                for row in range(self.ops.dimension)
            )
            matrix = self.ops.mat_mul(matrix, shifted)
            empty_coefficient = (-empty_coefficient * scalar) % self.p
        assert self.state_count is not None
        return (
            self.ops.mat_trace(matrix)
            + (self.state_count - self.ops.dimension) * empty_coefficient
        ) % self.p


def _rotate(sequence: Sequence[Vector], shift: int) -> tuple[Vector, ...]:
    shift %= 5
    return tuple(sequence[shift:]) + tuple(sequence[:shift])


def current_formula_master_columns(
    evaluator: FormulaPrimitiveEvaluator,
    momenta: Sequence[Vector],
    polarizations: Sequence[Vector],
    loop: Vector,
) -> dict[str, int]:
    """Evaluate all 72 formula-shaped master columns in frozen order."""
    if len(momenta) != 5 or len(polarizations) != 5:
        raise ValueError("the current formula basis requires five external legs")
    values = {name: 0 for name in CURRENT_FORMULA_COLUMN_NAMES}
    loops = evaluator.loop_momenta(momenta, loop)
    values["B1_C12345"] = evaluator.C(
        (0, 1, 2, 3, 4), momenta, polarizations, loops
    )
    o = evaluator.ops
    half = o.scalar(1, 2)
    assert evaluator.state_count is not None

    for shift in range(5):
        k = _rotate(momenta, shift)
        e = _rotate(polarizations, shift)
        routed = _rotate(loops, shift)
        e23 = o.dot(e[1], e[2])
        e45 = o.dot(e[3], e[4])
        y3 = o.dot(routed[2], routed[2])
        y5 = o.dot(routed[4], routed[4])
        single_contact = e45 * y5 % evaluator.p
        double_contact = e23 * e45 % evaluator.p * y3 % evaluator.p * y5 % evaluator.p

        values["B4_C123_contact"] = (
            values["B4_C123_contact"]
            + evaluator.C((0, 1, 2), k, e, routed) * single_contact
        ) % evaluator.p
        q45 = o.scale(half, o.sub(k[4], k[3]))
        f12 = evaluator.trace_f_word((0, 1), k, e)
        f23 = evaluator.trace_f_word((1, 2), k, e)
        f13 = evaluator.trace_f_word((0, 2), k, e)
        primitive_f = (
            ("B6_F12_q45e3_contact", f12 * o.dot(q45, e[2])),
            ("B6_F23_q45e1_contact", f23 * o.dot(q45, e[0])),
            ("B6_F13_q45e2_contact", f13 * o.dot(q45, e[1])),
        )
        for name, primitive in primitive_f:
            values[name] = (
                values[name] + primitive * single_contact
            ) % evaluator.p

        a_dots = [o.dot(route, e[0]) for route in routed]
        b_dots = [o.dot(route, e[1]) for route in routed]
        c_dots = [o.dot(route, e[2]) for route in routed]
        for monomial, name in zip(PHYSICAL_Q_MONOMIALS, Q_COLUMN_NAMES):
            a, b, c = monomial
            values[name] = (
                values[name]
                + evaluator.state_count
                * a_dots[a - 1]
                * b_dots[b - 1]
                * c_dots[c - 1]
                * single_contact
            ) % evaluator.p

        values["B4_C1_double_contact"] = (
            values["B4_C1_double_contact"]
            + evaluator.C((0,), k, e, routed) * double_contact
        ) % evaluator.p
        values["B5_K3e1_double_contact"] = (
            values["B5_K3e1_double_contact"]
            + evaluator.state_count * o.dot(k[2], e[0]) * double_contact
        ) % evaluator.p
        values["B5_K5e1_double_contact"] = (
            values["B5_K5e1_double_contact"]
            + evaluator.state_count * o.dot(k[4], e[0]) * double_contact
        ) % evaluator.p
    return values


def _graph_column_values(
    evaluator: FormulaPrimitiveEvaluator,
    momenta: Sequence[Vector],
    polarizations: Sequence[Vector],
    loop: Vector,
    corner_trees: Sequence[object],
) -> dict[str, int]:
    expansions = [bracket_expand(tree) for tree in corner_trees]
    totals = {name: 0 for name in CURRENT_FORMULA_COLUMN_NAMES}
    for choices in itertools.product(
        *(list(expansion.items()) for expansion in expansions)
    ):
        word: tuple[int, ...] = ()
        coefficient = 1
        for subword, subcoefficient in choices:
            word += subword
            coefficient *= subcoefficient
        columns = current_formula_master_columns(
            evaluator,
            tuple(momenta[index] for index in word),
            tuple(polarizations[index] for index in word),
            loop,
        )
        for name, value in columns.items():
            totals[name] = (totals[name] + coefficient * value) % evaluator.p
    return totals


def _current_formula_cut_row_from_data(
    *,
    ops: FFOps,
    state_count: int,
    momenta: Sequence[Vector],
    polarizations: Sequence[Vector],
    blocks: Sequence[Sequence[int]],
    cuts: Sequence[Vector],
) -> tuple[int, ...]:
    """Graph-sum the complete descendant graph using already embedded data."""

    evaluator = FormulaPrimitiveEvaluator(ops, state_count=state_count)
    corner_terms = [
        corner_graph_terms(ops, momenta, block, cuts[index])
        for index, block in enumerate(blocks)
    ]
    totals = {name: 0 for name in CURRENT_FORMULA_COLUMN_NAMES}
    for combination in itertools.product(*corner_terms):
        trees = tuple(tree for corner, _ in combination for tree in corner)
        denominator = 1
        for _, factor in combination:
            denominator = denominator * factor % ops.prime
        if denominator == 0:
            raise ZeroDivisionError("an uncut cubic propagator vanished")
        columns = _graph_column_values(
            evaluator,
            momenta,
            polarizations,
            cuts[0],
            trees,
        )
        inverse = ops.inv(denominator)
        for name, value in columns.items():
            totals[name] = (totals[name] + value * inverse) % ops.prime
    return tuple(totals[name] for name in CURRENT_FORMULA_COLUMN_NAMES)


def current_formula_cut_row(sample: FullCutSample) -> tuple[int, ...]:
    """Graph-sum all descendant columns on one frozen raw-cut sample."""

    ops = FFOps(sample.profile.prime, sample.profile.dimension)
    return _current_formula_cut_row_from_data(
        ops=ops,
        state_count=sample.profile.dimension - 2,
        momenta=sample.momenta,
        polarizations=sample.polarizations,
        blocks=sample.blocks,
        cuts=sample.cuts,
    )


def current_formula_dimension_cut_row(
    sample: "DimensionCutSample",
) -> tuple[int, ...]:
    """Evaluate the same 72 columns on a split-dimension raw cut.

    Every native vector is checked by :class:`DimensionProfile` before being
    zero-padded into ``D_spin``.  Thus ``D_loop`` controls routed loop scalar
    products while the trace and state count live in ``D_spin``.
    """

    profile = sample.profile
    kinematics = sample.kinematics
    ops = FFOps(kinematics.prime, profile.D_spin)
    momenta = tuple(
        profile.embed_momentum_to_spin(vector) for vector in kinematics.momenta
    )
    polarizations = tuple(
        profile.embed_polarization_to_spin(vector)
        for vector in kinematics.polarizations
    )
    cuts = tuple(profile.embed_loop_to_spin(vector) for vector in kinematics.cuts)
    return _current_formula_cut_row_from_data(
        ops=ops,
        state_count=profile.D_spin - 2,
        momenta=momenta,
        polarizations=polarizations,
        blocks=kinematics.blocks,
        cuts=cuts,
    )


def build_current_formula_equation(sample: FullCutSample) -> FullCutEquation:
    row = current_formula_cut_row(sample)
    return FullCutEquation(
        topology=sample.topology,
        profile=sample.profile,
        seeds=sample.seeds,
        kinematics_hash=sample.kinematics_hash,
        backend_id=sample.backend_id,
        row=row,
        row_hash=hash_full_cut_row(row, sample.profile.prime),
        target=sample.target,
    )


def solve_current_formula_equations(
    equations: Sequence[FullCutEquation],
    *,
    backend: str = "auto",
) -> dict[str, object]:
    """Solve a same-profile raw system without importing a recorded answer."""
    if not equations:
        raise ValueError("at least one current-formula equation is required")
    first = equations[0]
    prime = first.profile.prime
    dimension = first.profile.dimension
    if any(
        equation.profile.prime != prime
        or equation.profile.dimension != dimension
        for equation in equations
    ):
        raise ValueError("all equations must share one finite-field profile")
    rows = [list(equation.row) for equation in equations]
    targets = [equation.target for equation in equations]
    particular, kernel, pivots = solve_affine_mod(
        rows,
        targets,
        prime,
        len(CURRENT_FORMULA_COLUMN_NAMES),
        backend=backend,  # type: ignore[arg-type]
    )
    rank = rank_mod_prime(rows, prime, backend=backend)  # type: ignore[arg-type]
    augmented_rank = rank_mod_prime(
        [row + [target] for row, target in zip(rows, targets)],
        prime,
        backend=backend,  # type: ignore[arg-type]
    )
    centered = [value if value <= prime // 2 else value - prime for value in particular]
    return {
        "prime": prime,
        "dimension": dimension,
        "row_count": len(rows),
        "column_count": len(CURRENT_FORMULA_COLUMN_NAMES),
        "rank": rank,
        "augmented_rank": augmented_rank,
        "nullity": len(kernel),
        "pivot_columns": pivots,
        "particular_mod_prime": particular,
        "particular_centered": centered,
        "kernel_basis_mod_prime": kernel,
        "coefficient_records": [
            {"name": name, "value": value}
            for name, value in zip(CURRENT_FORMULA_COLUMN_NAMES, centered)
        ],
    }


def evaluate_formula_coefficients_on_equation(
    coefficients: Mapping[str, int], equation: FullCutEquation
) -> int:
    """Evaluate a named coefficient map on one raw equation."""
    unknown = sorted(set(coefficients) - set(CURRENT_FORMULA_COLUMN_NAMES))
    if unknown:
        raise ValueError(f"unknown formula coefficient names: {unknown}")
    return sum(
        equation.row[index] * int(coefficients.get(name, 0))
        for index, name in enumerate(CURRENT_FORMULA_COLUMN_NAMES)
    ) % equation.profile.prime


__all__ = [
    "COMMON_COLUMN_NAMES",
    "CURRENT_FORMULA_BASIS_ASSUMPTIONS",
    "CURRENT_FORMULA_BASIS_DEFINITIONS",
    "CURRENT_FORMULA_COLUMN_NAMES",
    "DOUBLE_CONTACT_COLUMN_NAMES",
    "FormulaPrimitiveEvaluator",
    "PHYSICAL_Q_MONOMIALS",
    "Q_COLUMN_NAMES",
    "build_current_formula_equation",
    "current_formula_cut_row",
    "current_formula_dimension_cut_row",
    "current_formula_master_columns",
    "evaluate_formula_coefficients_on_equation",
    "solve_current_formula_equations",
]
