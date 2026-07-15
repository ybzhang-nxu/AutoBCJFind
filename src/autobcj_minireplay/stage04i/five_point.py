"""Five-point one-loop pure-YM numerator representatives.

``variant='known'`` implements the deformations displayed in Eqs. (B5)--(reference)
of arXiv:2509.25129.  ``variant='strict'`` keeps the trace deformation and
C'_1 term but replaces the reference tensor bracket by the obstruction-solved
fixed-routing bracket recorded in this package.
"""
from __future__ import annotations

from typing import Sequence

from .finite_field import FFOps, Vector

STRICT_Q_COEFFICIENTS: dict[tuple[int, int, int], int] = {
    (1, 1, 1): 1,
    (1, 1, 3): 1,
    (1, 1, 5): -2,
    (1, 2, 1): -2,
    (1, 2, 3): -2,
    (1, 2, 5): 2,
    (1, 4, 1): -1,
    (1, 4, 3): 1,
    (1, 4, 5): 2,
    (1, 5, 3): -2,
    (4, 1, 1): 1,
    (4, 1, 3): -1,
    (4, 2, 1): -2,
    (4, 2, 3): -2,
    (4, 2, 5): 2,
    (4, 4, 1): 1,
    (4, 4, 3): 1,
    (4, 5, 1): -2,
    (5, 1, 3): 2,
    (5, 2, 1): 2,
    (5, 2, 3): 2,
    (5, 4, 3): -2,
}


class FivePointNumerator:
    """Evaluate bare, published-deformed, and strict five-point masters."""

    def __init__(self, ops: FFOps, state_count: int | None = None):
        self.ops = ops
        self.p = ops.prime
        self.state_count = (ops.dimension - 2 if state_count is None else state_count) % self.p
        self.half = ops.scalar(1, 2)
        self.quarter = ops.scalar(1, 4)
        self.sixteenth = ops.scalar(1, 16)

    def _check_inputs(self, momenta: Sequence[Vector], polarizations: Sequence[Vector]) -> None:
        if len(momenta) != 5 or len(polarizations) != 5:
            raise ValueError("exactly five momenta and five polarizations are required")
        if any(len(vector) != self.ops.dimension for vector in (*momenta, *polarizations)):
            raise ValueError("vector dimension mismatch")

    def loop_momenta(self, momenta: Sequence[Vector], loop: Vector) -> tuple[Vector, ...]:
        running = loop
        result: list[Vector] = []
        for momentum in momenta:
            result.append(running)
            running = self.ops.add(running, momentum)
        return tuple(result)

    def f_matrix(self, momentum: Vector, polarization: Vector):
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
        """C_A = Tr(prod g_i), with Tr(empty)=D_s-2."""
        positions = tuple(positions)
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

        # The matrix trace expands all subsets at once.  Its empty-subset
        # contribution is D*prod(-l.e), while the numerator convention uses
        # (D_s-2)*prod(-l.e); correct only that one term.
        return (
            self.ops.mat_trace(matrix)
            + (self.state_count - self.ops.dimension) * empty_coefficient
        ) % self.p

    @staticmethod
    def _rotate(sequence: Sequence[Vector], shift: int) -> tuple[Vector, ...]:
        shift %= 5
        return tuple(sequence[shift:]) + tuple(sequence[:shift])

    def delta_c1(self, momenta: Sequence[Vector], polarizations: Sequence[Vector]) -> int:
        return (
            -self.state_count
            * self.ops.dot(self.ops.add(momenta[2], momenta[4]), polarizations[0])
        ) % self.p

    def delta_f(self, momenta: Sequence[Vector], polarizations: Sequence[Vector]) -> int:
        q45 = self.ops.scale(self.half, self.ops.sub(momenta[4], momenta[3]))
        return (
            -self.trace_f_word((0, 1), momenta, polarizations)
            * self.ops.dot(q45, polarizations[2])
            - self.trace_f_word((1, 2), momenta, polarizations)
            * self.ops.dot(q45, polarizations[0])
            + self.trace_f_word((0, 2), momenta, polarizations)
            * self.ops.dot(q45, polarizations[1])
        ) % self.p

    def q_known(self, polarizations: Sequence[Vector], loops: Sequence[Vector]) -> int:
        """The eight-term tensor-routing bracket in the published reference formula."""
        o = self.ops
        e1, e2, e3 = polarizations[:3]
        l1, l2, l3, l4, l5 = loops
        d = o.dot
        a = o.lincomb(((1, l4), (1, l5), (-1, l1)))
        b = o.lincomb(((-1, l1), (-1, l4), (2, l5)))
        c = o.add(l1, l4)
        dd = o.lincomb(((1, l4), (-2, l5)))
        ee = o.add(l1, l5)
        f = o.add(l4, l5)
        g = o.lincomb(((1, l1), (-2, l5)))
        h = o.lincomb(((1, l1), (1, l4), (-2, l5)))
        return (
            2 * d(l2, e2) * d(a, e1) * d(l3, e3)
            + d(l1, e1) * d(b, e2) * d(l3, e3)
            + d(c, e2) * d(dd, e1) * d(l3, e3)
            - 2 * d(l2, e2) * d(l4, e1) * d(l5, e3)
            + 2 * d(l1, e1) * d(l2, e2) * d(ee, e3)
            + 2 * d(l1, e3) * d(l2, e2) * d(f, e1)
            - d(l1, e1) * d(c, e2) * d(g, e3)
            - d(l1, e3) * d(l4, e1) * d(h, e2)
        ) % self.p

    def q_strict_expanded(self, polarizations: Sequence[Vector], loops: Sequence[Vector]) -> int:
        o = self.ops
        A = [o.dot(loop, polarizations[0]) for loop in loops]
        B = [o.dot(loop, polarizations[1]) for loop in loops]
        C = [o.dot(loop, polarizations[2]) for loop in loops]
        total = 0
        for (a, b, c), coefficient in STRICT_Q_COEFFICIENTS.items():
            total = (total + coefficient * A[a - 1] * B[b - 1] * C[c - 1]) % self.p
        return total

    def q_strict(self, polarizations: Sequence[Vector], loops: Sequence[Vector]) -> int:
        """Compact obstruction-solved strict-routing tensor bracket."""
        o = self.ops
        A = [o.dot(loop, polarizations[0]) for loop in loops]
        B = [o.dot(loop, polarizations[1]) for loop in loops]
        C = [o.dot(loop, polarizations[2]) for loop in loops]
        return (
            C[0]
            * (
                A[0] * (B[0] - 2 * B[1] - B[3])
                + A[3] * (B[0] - 2 * B[1] + B[3] - 2 * B[4])
                + 2 * A[4] * B[1]
            )
            + C[2]
            * (
                A[0] * (B[0] - 2 * B[1] + B[3] - 2 * B[4])
                + A[3] * (-B[0] - 2 * B[1] + B[3])
                + 2 * A[4] * (B[0] + B[1] - B[3])
            )
            + 2 * C[4] * (A[0] * (-B[0] + B[1] + B[3]) + A[3] * B[1])
        ) % self.p

    def q_difference(self, polarizations: Sequence[Vector], loops: Sequence[Vector]) -> int:
        return (self.q_strict(polarizations, loops) - self.q_known(polarizations, loops)) % self.p

    def strict_minus_known(
        self,
        momenta: Sequence[Vector],
        polarizations: Sequence[Vector],
        loop: Vector,
    ) -> int:
        """Evaluate ``N_strict - N_reference`` without recomputing common sectors.

        The two representatives differ only in the tensor bracket inside
        ``C'_{123}``.  This direct evaluator is useful for graph-by-graph
        shift audits, where evaluating both complete numerators would be much
        more expensive.
        """
        self._check_inputs(momenta, polarizations)
        loops = self.loop_momenta(momenta, loop)
        total = 0
        for shift in range(5):
            e = self._rotate(polarizations, shift)
            l = self._rotate(loops, shift)
            e45 = self.ops.dot(e[3], e[4])
            y5 = self.ops.dot(l[4], l[4])
            total = (
                total
                - self.state_count
                * self.sixteenth
                * self.q_difference(e, l)
                * e45
                * y5
            ) % self.p
        return total

    def evaluate(
        self,
        momenta: Sequence[Vector],
        polarizations: Sequence[Vector],
        loop: Vector,
        variant: str = "strict",
    ) -> int:
        """Evaluate a five-point master numerator.

        Variants:
        ``bare``          no C' deformation;
        ``known``         published reference deformation;
        ``strict_no_c1``  strict tensor but no C'_1 correction;
        ``strict``        strict tensor plus the published C'_1 correction.
        """
        self._check_inputs(momenta, polarizations)
        if variant not in {"bare", "known", "strict_no_c1", "strict"}:
            raise ValueError(f"unknown numerator variant: {variant}")
        loops = self.loop_momenta(momenta, loop)
        total = self.C((0, 1, 2, 3, 4), momenta, polarizations, loops)
        for shift in range(5):
            k = self._rotate(momenta, shift)
            e = self._rotate(polarizations, shift)
            l = self._rotate(loops, shift)
            y3 = self.ops.dot(l[2], l[2])
            y5 = self.ops.dot(l[4], l[4])
            e23 = self.ops.dot(e[1], e[2])
            e45 = self.ops.dot(e[3], e[4])
            c123 = self.C((0, 1, 2), k, e, l)
            c1 = self.C((0,), k, e, l)
            if variant != "bare":
                c123 = (c123 + self.delta_f(k, e)) % self.p
                q = self.q_known(e, l) if variant == "known" else self.q_strict(e, l)
                c123 = (c123 + self.state_count * self.quarter * q) % self.p
                if variant in {"known", "strict"}:
                    c1 = (c1 + self.delta_c1(k, e)) % self.p
            total = (
                total
                - self.quarter * c123 * e45 * y5
                + self.sixteenth * c1 * e23 * e45 * y3 * y5
            ) % self.p
        return total

    def components(
        self,
        momenta: Sequence[Vector],
        polarizations: Sequence[Vector],
        loop: Vector,
    ) -> dict[str, int]:
        return {
            variant: self.evaluate(momenta, polarizations, loop, variant)
            for variant in ("bare", "known", "strict_no_c1", "strict")
        }
