"""Low-memory streaming engine for the draft Phase-3 H1/H2 theorem.

This module contains only candidate-side science.  It has no BDK target import
or target formula.  The full 31-graph path is implemented as an interruptible
no-write stream, while the public subset runner is restricted to one regular
graph and a finite-field cross-check against the frozen numeric worker.
"""
from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
from fractions import Fraction
import json
from pathlib import Path
import re
import resource
from time import perf_counter
from typing import Any, Callable, Iterable, Iterator, Mapping, Sequence

from flint import fmpq, fmpq_mpoly, fmpq_mpoly_ctx

from . import amplitude_profile_integrand_family as numeric_family
from . import integrand_reduction_bridge as fixed_bridge
from .all_plus_nlo_smoke import MASTER_IDS
from .artifact_dag import canonical_json_hash, read_artifact
from .current_formula import (
    CURRENT_FORMULA_COLUMN_NAMES,
    PHYSICAL_Q_MONOMIALS,
    Q_COLUMN_NAMES,
)
from .graph_color_registry import build_graph_color_registry
from .helicity_kinematics import (
    SpinorPoint,
    canonical_modular_square_root,
    mandelstam,
    parity_conjugate,
)
from .integrand_polynomial import FFPolynomial, divide_by_squarefree_denominators
from .phase3_h1_h2_current_formula_rational_function_theorem import (
    KIRA_EXACT_BOUNDS,
    KIRA_INVARIANT_FACTOR_CAPS,
    PROFILE_IDS,
    Phase3H1H2TheoremError,
    ROOT,
    _determinant,
    _poly_text,
    build_spinor_chart,
)
from .symbolic_dynamic_kira_reduction import (
    TABLE_ARTIFACT_PATH,
    specialize_and_reweight_symbolic_inventory,
)


PENTAGON_SUBSET_GRAPH_ID = (
    "G5L5-f920484cc482ee4fda1af2d0634c1c92581e495da59969958fd25d401e84c5c6"
)
TREE_SYMMETRY_SUBSET_GRAPH_ID = (
    "G5L2-0c3506eaa681d859d8560e8f446ba2b4f3763129ebf51eb3817ab2da68c0e571"
)
DEFAULT_ASSEMBLY_PATH = (
    ROOT / "artifacts/graph-color-assembly/graph_color_assembly_certificate.json"
)
DEFAULT_SYMBOLIC_MANIFEST = ROOT / "artifacts/symbolic_dynamic_kira_5pt_reduction_bundle.json"
_MOMENTUM_LABEL = re.compile(r"k([1-5])")


class StreamingExtractionPending(Phase3H1H2TheoremError):
    """Raised when an interrupt or an unimplemented full-stage boundary is hit."""


def _outer2(
    left: Sequence[fmpq_mpoly], right: Sequence[fmpq_mpoly]
) -> list[fmpq_mpoly]:
    return [
        left[0] * right[0],
        left[0] * right[1],
        left[1] * right[0],
        left[1] * right[1],
    ]


def _lower(vector: Sequence[fmpq_mpoly]) -> list[fmpq_mpoly]:
    return [vector[3], -vector[2], -vector[1], vector[0]]


def _dot(
    left: Sequence[fmpq_mpoly], right: Sequence[fmpq_mpoly], zero: fmpq_mpoly
) -> fmpq_mpoly:
    lowered = _lower(right)
    return sum((left[index] * lowered[index] for index in range(4)), zero)


def _vadd(
    left: Sequence[fmpq_mpoly], right: Sequence[fmpq_mpoly]
) -> list[fmpq_mpoly]:
    return [left[index] + right[index] for index in range(4)]


def _vscale(value: int, vector: Sequence[fmpq_mpoly]) -> list[fmpq_mpoly]:
    return [value * component for component in vector]


def _matrix_outer(
    left: Sequence[fmpq_mpoly], right: Sequence[fmpq_mpoly]
) -> list[list[fmpq_mpoly]]:
    return [[left[row] * right[column] for column in range(4)] for row in range(4)]


def _matrix_multiply(
    left: Sequence[Sequence[fmpq_mpoly]],
    right: Sequence[Sequence[fmpq_mpoly]],
    zero: fmpq_mpoly,
) -> list[list[fmpq_mpoly]]:
    return [
        [
            sum(
                (left[row][inner] * right[inner][column] for inner in range(4)),
                zero,
            )
            for column in range(4)
        ]
        for row in range(4)
    ]


def _rotate(values: Sequence[Any], shift: int) -> tuple[Any, ...]:
    offset = shift % 5
    return tuple(values[offset:]) + tuple(values[:offset])


@dataclass(frozen=True)
class DetPowerPolynomial:
    """Polynomial divided by one cached determinant power, without gcd churn."""

    numerator: fmpq_mpoly
    determinant: fmpq_mpoly
    power: int

    @classmethod
    def from_poly(
        cls, polynomial: fmpq_mpoly, determinant: fmpq_mpoly
    ) -> "DetPowerPolynomial":
        return cls(polynomial, determinant, 0)

    @classmethod
    def zero(cls, determinant: fmpq_mpoly) -> "DetPowerPolynomial":
        return cls(determinant.context().constant(0), determinant, 0)

    def _same(self, other: "DetPowerPolynomial") -> None:
        if self.determinant != other.determinant:
            raise Phase3H1H2TheoremError("mixed loop-coordinate determinants")

    def __neg__(self) -> "DetPowerPolynomial":
        return DetPowerPolynomial(-self.numerator, self.determinant, self.power)

    def __add__(self, other: "DetPowerPolynomial") -> "DetPowerPolynomial":
        self._same(other)
        target = max(self.power, other.power)
        left = self.numerator * self.determinant ** (target - self.power)
        right = other.numerator * self.determinant ** (target - other.power)
        return DetPowerPolynomial(left + right, self.determinant, target)

    def __sub__(self, other: "DetPowerPolynomial") -> "DetPowerPolynomial":
        return self + (-other)

    def __mul__(self, other: "DetPowerPolynomial") -> "DetPowerPolynomial":
        self._same(other)
        return DetPowerPolynomial(
            self.numerator * other.numerator,
            self.determinant,
            self.power + other.power,
        )

    def scale(self, coefficient: fmpq_mpoly | int | Fraction) -> "DetPowerPolynomial":
        if isinstance(coefficient, Fraction):
            scaled = self.numerator * coefficient.numerator / coefficient.denominator
        else:
            scaled = self.numerator * coefficient
        return DetPowerPolynomial(scaled, self.determinant, self.power)

    def clear_to(self, power: int) -> fmpq_mpoly:
        if self.power > power:
            raise Phase3H1H2TheoremError(
                f"determinant power {self.power} exceeds registered cap {power}"
            )
        return self.numerator * self.determinant ** (power - self.power)


@dataclass(frozen=True)
class RawSourceWeight:
    """One source weight with a single graph-level polynomial denominator."""

    numerator: fmpq_mpoly
    denominator: fmpq_mpoly

    def evaluate_mod(self, coordinates: Sequence[int], prime: int) -> int:
        numerator = self.numerator(*coordinates)
        denominator = self.denominator(*coordinates)

        def residue(value: fmpq) -> int:
            q = int(value.q) % prime
            if q == 0:
                raise ZeroDivisionError("rational coefficient denominator hit the prime")
            return int(value.p) % prime * pow(q, -1, prime) % prime

        den = residue(denominator)
        if den == 0:
            raise ZeroDivisionError("source denominator vanished at a holdout")
        return residue(numerator) * pow(den, -1, prime) % prime


@dataclass
class SymbolicProfileContext:
    profile_id: str
    context: fmpq_mpoly_ctx
    variables: tuple[fmpq_mpoly, ...]
    Y: tuple[fmpq_mpoly, ...]
    zero: fmpq_mpoly
    one: fmpq_mpoly
    lambdas: tuple[tuple[fmpq_mpoly, fmpq_mpoly], ...]
    tilde_lambdas: tuple[tuple[fmpq_mpoly, fmpq_mpoly], ...]
    momenta: tuple[tuple[fmpq_mpoly, ...], ...]
    polarizations: tuple[tuple[fmpq_mpoly, ...], ...]
    polarization_denominator: fmpq_mpoly
    determinant: fmpq_mpoly
    loop_component_numerators: tuple[fmpq_mpoly, ...]

    @property
    def helicities(self) -> tuple[int, ...]:
        return (1, 1, 1, 1, 1) if self.profile_id.startswith("H1") else (-1, 1, 1, 1, 1)

    def route_dot(
        self,
        vector: Sequence[fmpq_mpoly],
        shift: Sequence[fmpq_mpoly],
        *,
        orientation: int,
    ) -> DetPowerPolynomial:
        numerator = orientation * _dot(
            self.loop_component_numerators, vector, self.zero
        ) + self.determinant * _dot(shift, vector, self.zero)
        return DetPowerPolynomial(numerator, self.determinant, 1)

    def route_square(
        self, shift: Sequence[fmpq_mpoly], *, orientation: int
    ) -> fmpq_mpoly:
        rational = DetPowerPolynomial.from_poly(
            self.Y[0] + _dot(shift, shift, self.zero), self.determinant
        ) + DetPowerPolynomial(
            2
            * orientation
            * _dot(self.loop_component_numerators, shift, self.zero),
            self.determinant,
            1,
        )
        if rational.power == 0:
            return rational.numerator
        quotient = rational.numerator / self.determinant
        if quotient * self.determinant != rational.numerator:
            raise Phase3H1H2TheoremError("external route square retained a Gram denominator")
        return quotient

    def shift_vector(self, coefficients: Sequence[int]) -> tuple[fmpq_mpoly, ...]:
        if len(coefficients) != 5:
            raise Phase3H1H2TheoremError("loop shift needs five momentum coefficients")
        result = [self.zero, self.zero, self.zero, self.zero]
        for coefficient, momentum in zip(coefficients, self.momenta):
            if coefficient:
                result = _vadd(result, _vscale(coefficient, momentum))
        return tuple(result)


def _build_profile_context(profile_id: str) -> SymbolicProfileContext:
    if profile_id not in PROFILE_IDS:
        raise Phase3H1H2TheoremError(f"unknown streaming profile: {profile_id}")
    context = fmpq_mpoly_ctx.get(
        ("x", "y", "z", "a", "b", "Y1", "Y2", "Y3", "Y4", "Y5")
    )
    x, y, z, a, b, *Y = context.gens()
    zero, one = context.constant(0), context.constant(1)
    lambdas = (
        (one, zero),
        (zero, one),
        (one, one),
        (one, x),
        (one, y),
    )
    tilde = (
        (-one - a, -z - b),
        (-one - y * a, -x * z - y * b),
        (one, zero),
        (zero, z),
        (a, b),
    )
    if profile_id.endswith("parity_swap"):
        lambdas, tilde = tilde, lambdas
    helicities = (1, 1, 1, 1, 1) if profile_id.startswith("H1") else (-1, 1, 1, 1, 1)
    momenta = tuple(tuple(_outer2(lambdas[index], tilde[index])) for index in range(5))
    polarizations = []
    polarization_denominator = one
    for leg, helicity in enumerate(helicities):
        reference = (leg + 1) % 5
        if helicity == 1:
            polarizations.append(tuple(_outer2(lambdas[reference], tilde[leg])))
            polarization_denominator *= (
                lambdas[reference][0] * lambdas[leg][1]
                - lambdas[reference][1] * lambdas[leg][0]
            )
        else:
            polarizations.append(tuple(_outer2(lambdas[leg], tilde[reference])))
            polarization_denominator *= -(
                tilde[leg][0] * tilde[reference][1]
                - tilde[leg][1] * tilde[reference][0]
            )

    system = [_lower(momenta[index]) for index in range(4)]
    determinant = _determinant(system, zero, one)
    adjugate = [
        [
            (-1 if (row + column) % 2 else 1)
            * _determinant(
                [
                    [
                        system[source_row][source_column]
                        for source_column in range(4)
                        if source_column != row
                    ]
                    for source_row in range(4)
                    if source_row != column
                ],
                zero,
                one,
            )
            for column in range(4)
        ]
        for row in range(4)
    ]
    prefix = [zero, zero, zero, zero]
    rhs = []
    for index in range(4):
        before = _dot(prefix, prefix, zero)
        prefix = _vadd(prefix, momenta[index])
        after = _dot(prefix, prefix, zero)
        rhs.append((Y[index + 1] - Y[index] - (after - before)) / 2)
    loop_numerators = tuple(
        sum((adjugate[row][column] * rhs[column] for column in range(4)), zero)
        for row in range(4)
    )
    return SymbolicProfileContext(
        profile_id=profile_id,
        context=context,
        variables=(x, y, z, a, b),
        Y=tuple(Y),
        zero=zero,
        one=one,
        lambdas=tuple(lambdas),
        tilde_lambdas=tuple(tilde),
        momenta=momenta,
        polarizations=tuple(polarizations),
        polarization_denominator=polarization_denominator,
        determinant=determinant,
        loop_component_numerators=loop_numerators,
    )


def _field_strength(
    momentum: Sequence[fmpq_mpoly], polarization: Sequence[fmpq_mpoly]
) -> list[list[fmpq_mpoly]]:
    left = _matrix_outer(momentum, _lower(polarization))
    right = _matrix_outer(polarization, _lower(momentum))
    return [
        [left[row][column] - right[row][column] for column in range(4)]
        for row in range(4)
    ]


def _trace_f_word(
    positions: Sequence[int],
    momenta: Sequence[Sequence[fmpq_mpoly]],
    polarizations: Sequence[Sequence[fmpq_mpoly]],
    *,
    zero: fmpq_mpoly,
    one: fmpq_mpoly,
) -> fmpq_mpoly:
    if not positions:
        return 2 * one
    if len(positions) == 1:
        return zero
    matrix = [[one if row == column else zero for column in range(4)] for row in range(4)]
    for position in positions:
        matrix = _matrix_multiply(
            matrix,
            _field_strength(momenta[position], polarizations[position]),
            zero,
        )
    return sum((matrix[index][index] for index in range(4)), zero)


def _C_polynomial(
    profile: SymbolicProfileContext,
    positions: Sequence[int],
    momenta: Sequence[Sequence[fmpq_mpoly]],
    polarizations: Sequence[Sequence[fmpq_mpoly]],
    loop_shifts: Sequence[Sequence[fmpq_mpoly]],
    *,
    orientation: int,
) -> DetPowerPolynomial:
    scalars = {
        position: profile.route_dot(
            polarizations[position], loop_shifts[position], orientation=orientation
        )
        for position in positions
    }
    total = DetPowerPolynomial.zero(profile.determinant)
    for mask in range(1 << len(positions)):
        field_positions = tuple(
            position
            for bit, position in enumerate(positions)
            if (mask >> bit) & 1
        )
        trace = _trace_f_word(
            field_positions,
            momenta,
            polarizations,
            zero=profile.zero,
            one=profile.one,
        )
        term = DetPowerPolynomial.from_poly(trace, profile.determinant)
        for bit, position in enumerate(positions):
            if not ((mask >> bit) & 1):
                term = term * (-scalars[position])
        total = total + term
    return total


def _master_columns(
    profile: SymbolicProfileContext,
    word: Sequence[int],
    loop_map: tuple[int, tuple[int, int, int, int, int]],
    required_columns: set[str],
) -> dict[str, DetPowerPolynomial]:
    orientation, shifts = loop_map
    momenta = tuple(profile.momenta[label - 1] for label in word)
    polarizations = tuple(profile.polarizations[label - 1] for label in word)
    running = profile.shift_vector(shifts)
    loop_shifts = []
    for momentum in momenta:
        loop_shifts.append(running)
        running = tuple(_vadd(running, momentum))
    zero = DetPowerPolynomial.zero(profile.determinant)
    values = {name: zero for name in required_columns}
    if "B1_C12345" in values:
        values["B1_C12345"] = _C_polynomial(
            profile,
            (0, 1, 2, 3, 4),
            momenta,
            polarizations,
            loop_shifts,
            orientation=orientation,
        )

    for cyclic_shift in range(5):
        k = _rotate(momenta, cyclic_shift)
        e = _rotate(polarizations, cyclic_shift)
        routed = _rotate(loop_shifts, cyclic_shift)
        e23 = _dot(e[1], e[2], profile.zero)
        e45 = _dot(e[3], e[4], profile.zero)
        y3 = profile.route_square(routed[2], orientation=orientation)
        y5 = profile.route_square(routed[4], orientation=orientation)
        single_contact = e45 * y5
        double_contact = e23 * e45 * y3 * y5

        name = "B4_C123_contact"
        if name in values:
            values[name] = values[name] + _C_polynomial(
                profile,
                (0, 1, 2),
                k,
                e,
                routed,
                orientation=orientation,
            ).scale(single_contact)
        q45 = tuple((k[4][component] - k[3][component]) / 2 for component in range(4))
        f12 = _trace_f_word((0, 1), k, e, zero=profile.zero, one=profile.one)
        f23 = _trace_f_word((1, 2), k, e, zero=profile.zero, one=profile.one)
        f13 = _trace_f_word((0, 2), k, e, zero=profile.zero, one=profile.one)
        primitive_f = (
            ("B6_F12_q45e3_contact", f12 * _dot(q45, e[2], profile.zero)),
            ("B6_F23_q45e1_contact", f23 * _dot(q45, e[0], profile.zero)),
            ("B6_F13_q45e2_contact", f13 * _dot(q45, e[1], profile.zero)),
        )
        for name, primitive in primitive_f:
            if name in values:
                values[name] = values[name] + DetPowerPolynomial.from_poly(
                    primitive * single_contact, profile.determinant
                )

        a_dots = [
            profile.route_dot(e[0], route, orientation=orientation) for route in routed
        ]
        b_dots = [
            profile.route_dot(e[1], route, orientation=orientation) for route in routed
        ]
        c_dots = [
            profile.route_dot(e[2], route, orientation=orientation) for route in routed
        ]
        for monomial, name in zip(PHYSICAL_Q_MONOMIALS, Q_COLUMN_NAMES):
            if name not in values:
                continue
            first, second, third = monomial
            values[name] = values[name] + (
                a_dots[first - 1]
                * b_dots[second - 1]
                * c_dots[third - 1]
            ).scale(2 * single_contact)

        name = "B4_C1_double_contact"
        if name in values:
            values[name] = values[name] + _C_polynomial(
                profile,
                (0,),
                k,
                e,
                routed,
                orientation=orientation,
            ).scale(double_contact)
        for name, momentum_index in (
            ("B5_K3e1_double_contact", 2),
            ("B5_K5e1_double_contact", 4),
        ):
            if name in values:
                values[name] = values[name] + DetPowerPolynomial.from_poly(
                    2 * _dot(k[momentum_index], e[0], profile.zero) * double_contact,
                    profile.determinant,
                )
    return values


class MasterPolynomialCache:
    """Small LRU cache; graph boundaries may clear it to cap resident memory."""

    def __init__(
        self,
        profile: SymbolicProfileContext,
        coefficients: Mapping[str, Fraction],
        *,
        max_entries: int = 2,
    ) -> None:
        self.profile = profile
        self.coefficients = dict(coefficients)
        self.max_entries = max_entries
        self._cache: OrderedDict[
            tuple[tuple[int, ...], tuple[int, tuple[int, int, int, int, int]]],
            fmpq_mpoly,
        ] = OrderedDict()
        self.hit_count = 0
        self.miss_count = 0

    def get(
        self,
        word: tuple[int, ...],
        loop_map: tuple[int, tuple[int, int, int, int, int]],
    ) -> fmpq_mpoly:
        key = (word, loop_map)
        if key in self._cache:
            self.hit_count += 1
            self._cache.move_to_end(key)
            return self._cache[key]
        self.miss_count += 1
        columns = _master_columns(
            self.profile, word, loop_map, set(self.coefficients)
        )
        combined = self.profile.zero
        for name, coefficient in self.coefficients.items():
            combined += columns[name].clear_to(5) * coefficient.numerator / coefficient.denominator
        self._cache[key] = combined
        self._cache.move_to_end(key)
        while len(self._cache) > self.max_entries:
            self._cache.popitem(last=False)
        return combined

    def clear(self) -> None:
        self._cache.clear()


def _parse_fraction(text: str) -> Fraction:
    return Fraction(text)


def _effective_shift(coefficients: Sequence[int], orientation: int) -> tuple[int, ...]:
    return tuple(orientation * value for value in coefficients)


def _equivalent_momentum_coefficients(
    left: Sequence[int], right: Sequence[int]
) -> bool:
    differences = {a - b for a, b in zip(left, right)}
    return len(differences) == 1


def _loop_denominator_indices(
    cycle: Sequence[Any],
    loop_map: tuple[int, tuple[int, int, int, int, int]],
) -> tuple[int, ...]:
    orientation, initial = loop_map
    running = list(initial)
    route_shifts = [tuple(running)]
    for tree in cycle[:-1]:
        for label in fixed_bridge._tree_leaves(tree):
            running[label - 1] += 1
        route_shifts.append(tuple(running))
    prefixes = (
        (0, 0, 0, 0, 0),
        (1, 0, 0, 0, 0),
        (1, 1, 0, 0, 0),
        (1, 1, 1, 0, 0),
        (1, 1, 1, 1, 0),
    )
    indices = []
    for shift in route_shifts:
        effective = _effective_shift(shift, orientation)
        matches = [
            index
            for index, prefix in enumerate(prefixes)
            if _equivalent_momentum_coefficients(effective, prefix)
        ]
        if len(matches) != 1:
            raise Phase3H1H2TheoremError(
                f"symbolic loop route left canonical Y family: {effective}"
            )
        indices.append(matches[0])
    if len(set(indices)) != len(indices):
        raise Phase3H1H2TheoremError("symbolic loop denominator map is not injective")
    return tuple(sorted(indices))


def _tree_polynomial(
    profile: SymbolicProfileContext, graph: Mapping[str, Any]
) -> tuple[fmpq_mpoly, int, bool]:
    product = profile.one
    count = 0
    has_zero = False
    for propagator in graph["propagators"]:
        if propagator["kind"] != "tree":
            continue
        count += 1
        labels = sorted(
            {int(value) - 1 for value in _MOMENTUM_LABEL.findall(propagator["momentum"])}
        )
        momentum = [profile.zero, profile.zero, profile.zero, profile.zero]
        for label in labels:
            momentum = _vadd(momentum, profile.momenta[label])
        value = _dot(momentum, momentum, profile.zero)
        if not value:
            has_zero = True
        else:
            product *= value
    return product, count, has_zero


def _convert_chart_polynomial(
    profile: SymbolicProfileContext, polynomial: fmpq_mpoly
) -> fmpq_mpoly:
    chart = fmpq_mpoly_ctx.get(("x", "y", "z", "a", "b"))
    x, y, z, a, b = chart.gens()
    zeros = [chart.constant(0)] * 5
    return polynomial.compose(x, y, z, a, b, *zeros)


def _group_Y_coefficients(
    profile: SymbolicProfileContext, polynomial: fmpq_mpoly
) -> dict[tuple[int, ...], fmpq_mpoly]:
    chart = fmpq_mpoly_ctx.get(("x", "y", "z", "a", "b"))
    grouped: dict[tuple[int, ...], dict[tuple[int, ...], fmpq]] = {}
    for monomial, coefficient in polynomial.terms():
        chart_monomial = tuple(int(value) for value in monomial[:5])
        y_monomial = tuple(int(value) for value in monomial[5:])
        bucket = grouped.setdefault(y_monomial, {})
        bucket[chart_monomial] = bucket.get(chart_monomial, fmpq(0)) + coefficient
    return {
        powers: chart.from_dict({monomial: value for monomial, value in terms.items() if value})
        for powers, terms in grouped.items()
        if any(terms.values())
    }


@dataclass(frozen=True)
class GraphSourceResult:
    graph_id: str
    profile_id: str
    color_coefficient: int
    symmetry_factor: str
    loop_map: tuple[int, tuple[int, int, int, int, int]]
    denominator_indices: tuple[int, ...]
    tree_count: int
    tree_denominator_term_count: int
    descendant_count: int
    master_cache_hits: int
    master_cache_misses: int
    numerator_term_count: int
    source_weights: Mapping[tuple[int, ...], RawSourceWeight]
    wall_seconds: float
    process_maxrss_kib: int


class StreamingGraphExtractor:
    """Reusable exact-Q graph extractor with a bounded cross-graph LRU."""

    def __init__(self, profile_id: str, *, cache_entries: int = 2) -> None:
        self.profile = _build_profile_context(profile_id)
        self.assembly = read_artifact(DEFAULT_ASSEMBLY_PATH)
        self.static = self.assembly["payload"]["static_assembly"]
        self.graph_by_id = {
            graph["graph_id"]: graph for graph in self.static["graphs"]
        }
        registry = build_graph_color_registry()
        self.registry_by_id = {
            graph["graph_id"]: graph for graph in registry["graphs"]
        }
        ring = next(
            channel
            for channel in self.static["ring_channels"]
            if channel["ring_id"] == "R_12345"
        )
        self.color_by_id = {
            contribution["graph_id"]: contribution["color_coefficient"]
            for contribution in ring["contributions"]
        }
        coefficients = {
            record["name"]: Fraction(record["numerator"], record["denominator"])
            for record in self.static["coefficient_records"]
            if record["numerator"]
        }
        if len(coefficients) != 30:
            raise Phase3H1H2TheoremError(
                "current-formula nonzero coefficient count changed"
            )
        self.cache = MasterPolynomialCache(
            self.profile, coefficients, max_entries=cache_entries
        )

    @property
    def profile_id(self) -> str:
        return self.profile.profile_id

    def regular_graph_ids(self) -> tuple[str, ...]:
        graph_ids = []
        for graph_id in sorted(self.graph_by_id):
            if not self.color_by_id.get(graph_id, 0):
                continue
            _tree, _count, has_zero = _tree_polynomial(
                self.profile, self.graph_by_id[graph_id]
            )
            if not has_zero:
                graph_ids.append(graph_id)
        if len(graph_ids) != 31:
            raise Phase3H1H2TheoremError(
                f"regular R_12345 graph count changed: {len(graph_ids)}"
            )
        return tuple(graph_ids)

    def extract(
        self,
        graph_id: str,
        *,
        interrupt_check: Callable[[], bool] | None = None,
    ) -> GraphSourceResult:
        started = perf_counter()
        if interrupt_check is not None and interrupt_check():
            raise StreamingExtractionPending("graph extraction interrupted before start")
        if graph_id not in self.graph_by_id:
            raise Phase3H1H2TheoremError(f"unknown graph id: {graph_id}")
        graph = self.graph_by_id[graph_id]
        registry_graph = self.registry_by_id[graph_id]
        color = self.color_by_id.get(graph_id, 0)
        if color == 0:
            raise Phase3H1H2TheoremError(
                "subset graph has zero R_12345 color coefficient"
            )
        tree_product, tree_count, has_zero_tree = _tree_polynomial(
            self.profile, graph
        )
        if has_zero_tree:
            raise Phase3H1H2TheoremError(
                "subset graph is external-line/zero-tree, not regular"
            )
        routes = fixed_bridge._route_candidates(
            registry_graph["canonical_cycle"], (1, 2, 3, 4, 5)
        )
        if not routes:
            raise Phase3H1H2TheoremError(
                "subset graph has no canonical ring route"
            )
        primary = routes[0]
        denominator_indices = _loop_denominator_indices(
            registry_graph["canonical_cycle"], primary
        )
        hits_before = self.cache.hit_count
        misses_before = self.cache.miss_count
        numerator = self.profile.zero
        for descendant in graph["descendant_master_terms"]:
            if interrupt_check is not None and interrupt_check():
                raise StreamingExtractionPending(
                    "graph extraction interrupted between descendants"
                )
            numerator += descendant["coefficient"] * self.cache.get(
                tuple(descendant["word"]), primary
            )
        grouped = _group_Y_coefficients(self.profile, numerator)
        chart_det = _convert_chart_polynomial(
            self.profile, self.profile.determinant
        )
        chart_pol = _convert_chart_polynomial(
            self.profile, self.profile.polarization_denominator
        )
        chart_tree = _convert_chart_polynomial(self.profile, tree_product)
        common_denominator = chart_det**5 * chart_pol * chart_tree
        symmetry = _parse_fraction(graph["symmetry_factor"])
        mask = tuple(
            1 if index in denominator_indices else 0 for index in range(5)
        )
        source_weights: dict[tuple[int, ...], RawSourceWeight] = {}
        for y_powers, coefficient in grouped.items():
            exponent = tuple(
                mask[index] - y_powers[index] for index in range(5)
            )
            # Unscaled spinors plus the source coupling normalization give the
            # exact rational factor 2^(5-sum(a)).
            two_power = 5 - sum(exponent)
            normalization = (
                Fraction(2**two_power, 1)
                if two_power >= 0
                else Fraction(1, 2 ** (-two_power))
            )
            scale = Fraction(color, 1) * symmetry * normalization
            coefficient = coefficient * scale.numerator / scale.denominator
            if exponent in source_weights:
                prior = source_weights[exponent]
                if prior.denominator != common_denominator:
                    raise Phase3H1H2TheoremError(
                        "one graph produced mixed source denominators"
                    )
                coefficient += prior.numerator
            if coefficient:
                source_weights[exponent] = RawSourceWeight(
                    coefficient, common_denominator
                )
            else:
                source_weights.pop(exponent, None)
        return GraphSourceResult(
            graph_id=graph_id,
            profile_id=self.profile_id,
            color_coefficient=color,
            symmetry_factor=graph["symmetry_factor"],
            loop_map=primary,
            denominator_indices=denominator_indices,
            tree_count=tree_count,
            tree_denominator_term_count=len(chart_tree),
            descendant_count=len(graph["descendant_master_terms"]),
            master_cache_hits=self.cache.hit_count - hits_before,
            master_cache_misses=self.cache.miss_count - misses_before,
            numerator_term_count=len(numerator),
            source_weights=dict(sorted(source_weights.items())),
            wall_seconds=perf_counter() - started,
            process_maxrss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        )


def extract_graph_sources(
    profile_id: str,
    graph_id: str,
    *,
    cache_entries: int = 2,
    interrupt_check: Callable[[], bool] | None = None,
) -> GraphSourceResult:
    """Extract one regular graph to normalized exact-Q source weights."""

    return StreamingGraphExtractor(
        profile_id, cache_entries=cache_entries
    ).extract(graph_id, interrupt_check=interrupt_check)


def _chart_point(
    prime: int, coordinates: Sequence[int], *, parity_swap: bool
) -> SpinorPoint:
    if len(coordinates) != 5:
        raise Phase3H1H2TheoremError("chart point needs five coordinates")
    x, y, z, a, b = (value % prime for value in coordinates)
    lambdas = ((1, 0), (0, 1), (1, 1), (1, x), (1, y))
    tilde = (
        ((-1 - a) % prime, (-z - b) % prime),
        ((-1 - y * a) % prime, (-x * z - y * b) % prime),
        (1, 0),
        (0, z),
        (a, b),
    )
    point = SpinorPoint(
        prime=prime,
        square_root_two=canonical_modular_square_root(2, prime),
        imaginary_unit=canonical_modular_square_root(-1, prime),
        seed=0,
        attempt=1,
        parity_sheet="positive",
        lambdas=tuple(lambdas),
        tilde_lambdas=tuple(tilde),
    )
    return parity_conjugate(point) if parity_swap else point


def _numeric_graph_sources(
    profile_id: str,
    graph_id: str,
    prime: int,
    coordinates: Sequence[int],
) -> tuple[dict[tuple[int, ...], int], dict[str, Any]]:
    point = _chart_point(
        prime, coordinates, parity_swap=profile_id.endswith("parity_swap")
    )
    payload = point.as_payload()
    payload["point_id"] = "phase3-h1-h2-streaming-subset"
    assembly = read_artifact(DEFAULT_ASSEMBLY_PATH)
    registry = build_graph_color_registry()
    helicities = [1, 1, 1, 1, 1] if profile_id.startswith("H1") else [-1, 1, 1, 1, 1]
    snapshot = numeric_family._compute_point_u_snapshot(
        (
            payload,
            2,
            {
                "helicities": helicities,
                "reference_offset": 1,
                "canonical_word": [1, 2, 3, 4, 5],
                "emitted_ring_id": "R_12345",
            },
            assembly,
            registry,
        )
    )
    metadata = snapshot["graph_metadata"][graph_id]
    polynomial = FFPolynomial(prime=prime, terms=tuple(snapshot["graph_polynomials"][graph_id]))
    raw = divide_by_squarefree_denominators(
        polynomial,
        metadata["denominator_indices_Y1_to_Y5_zero_based"],
        prefactor=metadata["tree_and_color_prefactor_mod_prime"],
    )
    normalization = pow(point.square_root_two, 5, prime)
    normalized = {
        exponent: coefficient * normalization % prime for exponent, coefficient in raw.items()
    }
    return normalized, {
        "point": point,
        "snapshot_graph_polynomial_term_count": len(polynomial.terms),
        "snapshot_master_cache_entries": snapshot["master_polynomial_cache_entries"],
        "metadata": metadata,
    }


def _crosscheck_one_graph_sources(
    *,
    profile_id: str,
    graph_id: str,
    prime: int,
    coordinates: Sequence[int],
) -> tuple[
    GraphSourceResult,
    dict[tuple[int, ...], int],
    dict[tuple[int, ...], int],
    dict[str, Any],
    list[tuple[int, ...]],
]:
    symbolic = extract_graph_sources(profile_id, graph_id, cache_entries=2)
    symbolic_values = {
        exponent: weight.evaluate_mod(coordinates, prime)
        for exponent, weight in symbolic.source_weights.items()
    }
    numeric_values, numeric_evidence = _numeric_graph_sources(
        profile_id, graph_id, prime, coordinates
    )
    all_exponents = sorted(set(symbolic_values) | set(numeric_values))
    residuals = {
        exponent: (symbolic_values.get(exponent, 0) - numeric_values.get(exponent, 0))
        % prime
        for exponent in all_exponents
    }
    nonzero_residuals = {key: value for key, value in residuals.items() if value}
    if nonzero_residuals:
        exponent, residual = next(iter(nonzero_residuals.items()))
        raise Phase3H1H2TheoremError(
            "one-graph symbolic/numeric source mismatch: "
            f"exponent={exponent}, symbolic_mod={symbolic_values.get(exponent, 0)}, "
            f"numeric_mod={numeric_values.get(exponent, 0)}, residual={residual}"
        )
    return symbolic, symbolic_values, numeric_values, numeric_evidence, all_exponents


def _graph_source_diagnostics(symbolic: GraphSourceResult) -> dict[str, Any]:
    return {
        "color_coefficient": symbolic.color_coefficient,
        "symmetry_factor": symbolic.symmetry_factor,
        "loop_map": [symbolic.loop_map[0], list(symbolic.loop_map[1])],
        "denominator_indices": list(symbolic.denominator_indices),
        "tree_count": symbolic.tree_count,
        "tree_denominator_term_count": symbolic.tree_denominator_term_count,
        "descendant_count": symbolic.descendant_count,
        "master_cache_hits": symbolic.master_cache_hits,
        "master_cache_misses": symbolic.master_cache_misses,
        "numerator_term_count": symbolic.numerator_term_count,
        "wall_seconds": round(symbolic.wall_seconds, 6),
        "process_maxrss_kib": symbolic.process_maxrss_kib,
    }


def run_one_graph_source_crosscheck(
    *,
    profile_id: str = "H1_positive",
    graph_id: str = TREE_SYMMETRY_SUBSET_GRAPH_ID,
    prime: int = 2129999953,
    coordinates: Sequence[int] = (2, 5, 7, 11, 13),
) -> dict[str, Any]:
    """No-write exact-Q versus frozen finite-field source comparison."""

    started = perf_counter()
    symbolic, symbolic_values, _numeric_values, numeric_evidence, all_exponents = (
        _crosscheck_one_graph_sources(
            profile_id=profile_id,
            graph_id=graph_id,
            prime=prime,
            coordinates=coordinates,
        )
    )
    return {
        "schema_version": 1,
        "scope": "one_regular_graph_candidate_source_only",
        "profile_id": profile_id,
        "graph_id": graph_id,
        "prime": prime,
        "coordinates_x_y_z_a_b": list(coordinates),
        "source_term_count": len(all_exponents),
        "source_residual_nonzero_count": 0,
        "source_values_sha256": canonical_json_hash(
            [
                {
                    "exponent": list(exponent),
                    "value": symbolic_values.get(exponent, 0),
                }
                for exponent in all_exponents
            ]
        ),
        "symbolic_graph": _graph_source_diagnostics(symbolic),
        "numeric_graph_polynomial_term_count": numeric_evidence[
            "snapshot_graph_polynomial_term_count"
        ],
        "numeric_snapshot_master_cache_entries": numeric_evidence[
            "snapshot_master_cache_entries"
        ],
        "total_wall_seconds": round(perf_counter() - started, 6),
        "process_maxrss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "formal_CAS_written": False,
        "external_target_module_imported": False,
        "passed": True,
    }


def run_one_graph_kira_crosscheck(
    *,
    profile_id: str = "H1_positive",
    graph_id: str = PENTAGON_SUBSET_GRAPH_ID,
    prime: int = 2129999953,
    coordinates: Sequence[int] = (2, 5, 7, 11, 13),
) -> dict[str, Any]:
    """No-write one-graph source and 11MI comparison at one frozen holdout."""

    started = perf_counter()
    symbolic, symbolic_values, numeric_values, numeric_evidence, all_exponents = (
        _crosscheck_one_graph_sources(
            profile_id=profile_id,
            graph_id=graph_id,
            prime=prime,
            coordinates=coordinates,
        )
    )

    table = read_artifact(ROOT / "artifacts" / TABLE_ARTIFACT_PATH)
    inventory = {tuple(row["indices"]) for row in table["payload"]["rows"]}
    if len(inventory) != 472 or set(symbolic_values) - inventory:
        raise Phase3H1H2TheoremError("one-graph source left the frozen 472 inventory")
    point: SpinorPoint = numeric_evidence["point"]
    invariants = {
        name: mandelstam(point, index, (index + 1) % 5)
        for index, name in enumerate(("s12", "s23", "s34", "s45", "s51"))
    }
    symbolic_vector = specialize_and_reweight_symbolic_inventory(
        {exponent: symbolic_values.get(exponent, 0) for exponent in inventory},
        invariants,
        prime,
        manifest_path=DEFAULT_SYMBOLIC_MANIFEST,
        verify_raw_bundle=False,
    )
    numeric_vector = specialize_and_reweight_symbolic_inventory(
        {exponent: numeric_values.get(exponent, 0) for exponent in inventory},
        invariants,
        prime,
        manifest_path=DEFAULT_SYMBOLIC_MANIFEST,
        verify_raw_bundle=False,
    )
    if symbolic_vector["components"] != numeric_vector["components"]:
        raise Phase3H1H2TheoremError("one-graph 11MI vectors differ")
    return {
        "schema_version": 1,
        "scope": "one_regular_pentagon_graph_candidate_side_only",
        "profile_id": profile_id,
        "graph_id": graph_id,
        "prime": prime,
        "coordinates_x_y_z_a_b": list(coordinates),
        "source_term_count": len(all_exponents),
        "source_residual_nonzero_count": 0,
        "source_values_sha256": canonical_json_hash(
            [
                {"exponent": list(exponent), "value": symbolic_values.get(exponent, 0)}
                for exponent in all_exponents
            ]
        ),
        "canonical_master_count": len(MASTER_IDS),
        "canonical_11MI_components_sha256": canonical_json_hash(
            symbolic_vector["components"]
        ),
        "symbolic_graph": _graph_source_diagnostics(symbolic),
        "numeric_graph_polynomial_term_count": numeric_evidence[
            "snapshot_graph_polynomial_term_count"
        ],
        "numeric_snapshot_master_cache_entries": numeric_evidence[
            "snapshot_master_cache_entries"
        ],
        "total_wall_seconds": round(perf_counter() - started, 6),
        "process_maxrss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "formal_CAS_written": False,
        "external_target_module_imported": False,
        "passed": True,
    }


def _lift_chart_polynomial(
    polynomial: fmpq_mpoly, output: fmpq_mpoly_ctx
) -> fmpq_mpoly:
    if polynomial.context().nvars() != 5 or output.nvars() != 6:
        raise Phase3H1H2TheoremError(
            "chart-to-dimension lift requires five and six variables"
        )
    return output.from_dict(
        {(0, *tuple(int(value) for value in monomial)): coefficient
         for monomial, coefficient in polynomial.terms()}
    )


def _monic_factor_records(
    polynomial: fmpq_mpoly,
) -> tuple[tuple[str, fmpq_mpoly, int], ...]:
    _constant, factors = polynomial.factor()
    records = []
    for factor, power in factors:
        monic = factor / factor.leading_coefficient()
        records.append((_poly_text(monic), monic, int(power)))
    return tuple(sorted(records, key=lambda record: record[0]))


@dataclass(frozen=True)
class SourceDenominatorRegistry:
    """Profile-specific source LCM, computed from all 31 regular graphs."""

    profile_id: str
    common_base: fmpq_mpoly
    tree_lcm: fmpq_mpoly
    global_denominator: fmpq_mpoly
    tree_factor_powers: tuple[tuple[str, int], ...]
    regular_graph_count: int


def build_source_denominator_registry(
    profile_id: str,
    *,
    extractor: StreamingGraphExtractor | None = None,
) -> SourceDenominatorRegistry:
    active = extractor or StreamingGraphExtractor(profile_id, cache_entries=2)
    if active.profile_id != profile_id:
        raise Phase3H1H2TheoremError("source denominator profile mismatch")
    chart_det = _convert_chart_polynomial(
        active.profile, active.profile.determinant
    )
    chart_pol = _convert_chart_polynomial(
        active.profile, active.profile.polarization_denominator
    )
    factor_by_text: dict[str, fmpq_mpoly] = {}
    power_by_text: dict[str, int] = {}
    graph_ids = active.regular_graph_ids()
    for graph_id in graph_ids:
        tree, _count, has_zero = _tree_polynomial(
            active.profile, active.graph_by_id[graph_id]
        )
        if has_zero:
            raise Phase3H1H2TheoremError(
                "zero-tree graph entered the regular source denominator LCM"
            )
        chart_tree = _convert_chart_polynomial(active.profile, tree)
        for text, factor, power in _monic_factor_records(chart_tree):
            if text in factor_by_text and factor_by_text[text] != factor:
                raise Phase3H1H2TheoremError("tree factor text collision")
            factor_by_text[text] = factor
            power_by_text[text] = max(power_by_text.get(text, 0), power)
    if len(power_by_text) != 8 or max(power_by_text.values(), default=0) != 2:
        raise Phase3H1H2TheoremError(
            "regular graph tree LCM no longer has eight factors of cap two"
        )
    tree_lcm = chart_det.context().constant(1)
    for text in sorted(power_by_text):
        tree_lcm *= factor_by_text[text] ** power_by_text[text]
    common_base = chart_det**5 * chart_pol
    return SourceDenominatorRegistry(
        profile_id=profile_id,
        common_base=common_base,
        tree_lcm=tree_lcm,
        global_denominator=common_base * tree_lcm,
        tree_factor_powers=tuple(
            (text, power_by_text[text]) for text in sorted(power_by_text)
        ),
        regular_graph_count=len(graph_ids),
    )


def _strip_balanced_outer_parentheses(text: str) -> str:
    value = text.strip()
    while value.startswith("(") and value.endswith(")"):
        depth = 0
        closes_at_end = False
        for index, character in enumerate(value):
            if character == "(":
                depth += 1
            elif character == ")":
                depth -= 1
                if depth < 0:
                    raise Phase3H1H2TheoremError(
                        "unbalanced serialized Kira coefficient"
                    )
                if depth == 0:
                    closes_at_end = index == len(value) - 1
                    break
        if not closes_at_end:
            break
        value = value[1:-1].strip()
    return value


def _split_factored_rational_text(text: str) -> tuple[str, str]:
    depth = 0
    for index, character in enumerate(text):
        if character == "(":
            depth += 1
        elif character == ")":
            depth -= 1
            if depth < 0:
                raise Phase3H1H2TheoremError(
                    "unbalanced serialized Kira coefficient"
                )
        elif character == "/" and depth == 0:
            return (
                _strip_balanced_outer_parentheses(text[:index]),
                _strip_balanced_outer_parentheses(text[index + 1 :]),
            )
    raise Phase3H1H2TheoremError(
        "factored Kira coefficient lacks a top-level rational separator"
    )


def _parse_flint_polynomial(text: str, context: fmpq_mpoly_ctx) -> fmpq_mpoly:
    try:
        return fmpq_mpoly(text.replace("**", "^"), context)
    except (TypeError, ValueError) as exc:
        raise Phase3H1H2TheoremError(
            "FLINT could not parse a certified Kira polynomial"
        ) from exc


@dataclass(frozen=True)
class PulledKiraTerm:
    target_master: str
    numerator: fmpq_mpoly
    denominator: fmpq_mpoly
    denominator_factor_powers: tuple[tuple[str, int], ...]


class CharacteristicZeroKiraRows:
    """Lazy FLINT pullback of the frozen 472x11 shifted-basis table."""

    def __init__(
        self, *, factor_caps: Mapping[str, int] | None = None
    ) -> None:
        requested_caps = dict(
            KIRA_INVARIANT_FACTOR_CAPS if factor_caps is None else factor_caps
        )
        if requested_caps != KIRA_INVARIANT_FACTOR_CAPS:
            raise Phase3H1H2TheoremError(
                "Kira denominator caps must equal the frozen exact registry"
            )
        self.factor_caps = requested_caps
        table = read_artifact(ROOT / "artifacts" / TABLE_ARTIFACT_PATH)["payload"]
        rows = table["rows"]
        self._raw_by_indices = {tuple(row["indices"]): row for row in rows}
        if len(self._raw_by_indices) != 472:
            raise Phase3H1H2TheoremError("symbolic Kira inventory changed")
        self.invariant_context = fmpq_mpoly_ctx.get(
            ("d", "s12", "s23", "s34", "s45", "s51")
        )
        self.output_context = fmpq_mpoly_ctx.get(("d", "x", "y", "z", "a", "b"))
        d, *_chart_variables = self.output_context.gens()
        chart = build_spinor_chart()
        pulled_invariants = tuple(
            _lift_chart_polynomial(value, self.output_context)
            for value in chart.adjacent_invariants()
        )
        self._invariant_substitution = (d, *pulled_invariants)
        raw_factors = {
            record["factor_id"]: _parse_flint_polynomial(
                record["canonical_polynomial"], self.invariant_context
            )
            for record in table["denominator_alphabet"]["factors"]
        }
        if set(raw_factors) != set(self.factor_caps):
            raise Phase3H1H2TheoremError("Kira denominator factor IDs changed")
        self._raw_factors = raw_factors
        self.pulled_factors = {
            factor_id: polynomial.compose(*self._invariant_substitution)
            for factor_id, polynomial in raw_factors.items()
        }
        self._coefficient_cache: dict[
            tuple[str, tuple[tuple[str, int], ...]],
            tuple[fmpq_mpoly, fmpq_mpoly],
        ] = {}
        self._raw_coefficient_cache: dict[
            tuple[str, tuple[tuple[str, int], ...]],
            tuple[fmpq_mpoly, fmpq_mpoly],
        ] = {}
        self._row_cache: dict[tuple[int, ...], tuple[PulledKiraTerm, ...]] = {}

    @property
    def inventory(self) -> frozenset[tuple[int, ...]]:
        return frozenset(self._raw_by_indices)

    def _parse_raw_coefficient(
        self, payload: Mapping[str, Any]
    ) -> tuple[
        fmpq_mpoly,
        fmpq_mpoly,
        tuple[tuple[str, int], ...],
    ]:
        raw_factor_powers = [
            (record["factor_id"], int(record["power"]))
            for record in payload["denominator_factorization"]
        ]
        factor_powers = tuple(sorted(raw_factor_powers))
        if len(factor_powers) != len({factor_id for factor_id, _ in factor_powers}):
            raise Phase3H1H2TheoremError(
                "Kira coefficient repeats a denominator factor ID"
            )
        expression = str(payload["canonical_expression"])
        key = (expression, factor_powers)
        cached = self._raw_coefficient_cache.get(key)
        if cached is not None:
            return (*cached, factor_powers)
        if factor_powers:
            numerator_text, denominator_text = _split_factored_rational_text(
                expression
            )
            raw_numerator = _parse_flint_polynomial(
                numerator_text, self.invariant_context
            )
            raw_denominator = _parse_flint_polynomial(
                denominator_text, self.invariant_context
            )
            expected_denominator = self.invariant_context.constant(1)
            for factor_id, power in factor_powers:
                registered_cap = self.factor_caps.get(factor_id)
                if registered_cap is None or power < 1 or power > registered_cap:
                    raise Phase3H1H2TheoremError(
                        "Kira row exceeded a registered denominator cap"
                    )
                expected_denominator *= self._raw_factors[factor_id] ** power
            if raw_denominator != expected_denominator:
                raise Phase3H1H2TheoremError(
                    "Kira serialized denominator differs from its factorization"
                )
        else:
            raw_numerator = _parse_flint_polynomial(
                expression, self.invariant_context
            )
            raw_denominator = self.invariant_context.constant(1)
        self._raw_coefficient_cache[key] = (raw_numerator, raw_denominator)
        return raw_numerator, raw_denominator, factor_powers

    def _pull_coefficient(
        self, payload: Mapping[str, Any]
    ) -> tuple[
        fmpq_mpoly,
        fmpq_mpoly,
        tuple[tuple[str, int], ...],
    ]:
        raw_numerator, raw_denominator, factor_powers = (
            self._parse_raw_coefficient(payload)
        )
        expression = str(payload["canonical_expression"])
        key = (expression, factor_powers)
        cached = self._coefficient_cache.get(key)
        if cached is not None:
            return (*cached, factor_powers)
        numerator = raw_numerator.compose(*self._invariant_substitution)
        denominator = raw_denominator.compose(*self._invariant_substitution)
        self._coefficient_cache[key] = (numerator, denominator)
        return numerator, denominator, factor_powers

    def serialization_audit(self) -> dict[str, Any]:
        """Parse all 277 unique coefficients without chart expansion."""

        occurrences = []
        signatures = set()
        for row in self._raw_by_indices.values():
            for term in row["shifted_terms"]:
                payload = term["coefficient"]
                numerator, denominator, factors = self._parse_raw_coefficient(
                    payload
                )
                occurrences.append((payload["canonical_expression"], numerator, denominator))
                signatures.add(factors)
        unique = {
            expression: (numerator, denominator)
            for expression, numerator, denominator in occurrences
        }
        observed = {
            "unique_canonical_coefficient_count": len(unique),
            "numerator_total_degree_max": max(
                int(numerator.total_degree()) for numerator, _denominator in unique.values()
            ),
            "denominator_total_degree_max": max(
                int(denominator.total_degree()) for _numerator, denominator in unique.values()
            ),
            "numerator_term_count_max": max(
                len(numerator) for numerator, _denominator in unique.values()
            ),
            "denominator_term_count_max": max(
                len(denominator) for _numerator, denominator in unique.values()
            ),
        }
        for key, value in observed.items():
            if KIRA_EXACT_BOUNDS[key] != value:
                raise Phase3H1H2TheoremError(
                    f"serialized Kira exact bound changed: {key}"
                )
        if len(occurrences) != 291 or len(signatures) != 123:
            raise Phase3H1H2TheoremError(
                "shifted Kira occurrence/signature inventory changed"
            )
        return {
            **observed,
            "shifted_term_occurrence_count": len(occurrences),
            "denominator_factor_signature_count": len(signatures),
            "all_serialized_denominators_match_factorization": True,
            "chart_pullback_performed": False,
        }

    def row(self, indices: Sequence[int]) -> tuple[PulledKiraTerm, ...]:
        key = tuple(int(value) for value in indices)
        if len(key) != 5 or key not in self._raw_by_indices:
            raise Phase3H1H2TheoremError(
                f"source indices left the frozen Kira inventory: {key}"
            )
        if key not in self._row_cache:
            terms = []
            for raw_term in self._raw_by_indices[key]["shifted_terms"]:
                target = raw_term["target_master"]
                if target not in MASTER_IDS:
                    raise Phase3H1H2TheoremError(
                        "Kira row left the canonical 11-master basis"
                    )
                numerator, denominator, factors = (
                    self._pull_coefficient(raw_term["coefficient"])
                )
                terms.append(
                    PulledKiraTerm(
                        target_master=target,
                        numerator=numerator,
                        denominator=denominator,
                        denominator_factor_powers=factors,
                    )
                )
            self._row_cache[key] = tuple(terms)
        return self._row_cache[key]


@dataclass(frozen=True)
class MasterLaurentProductTerm:
    """One unexpanded exact-Q source-weight times Kira-row product."""

    graph_id: str
    source_indices: tuple[int, ...]
    target_master: str
    source_weight: RawSourceWeight
    kira_term: PulledKiraTerm


@dataclass(frozen=True)
class CharacteristicZeroMasterChunk:
    graph: GraphSourceResult
    terms_by_master: Mapping[str, tuple[MasterLaurentProductTerm, ...]]
    product_term_count: int


def iter_characteristic_zero_master_chunks(
    profile_id: str,
    *,
    max_graphs: int | None = None,
    interrupt_check: Callable[[], bool] | None = None,
) -> Iterator[CharacteristicZeroMasterChunk]:
    """Yield one exact, unexpanded source-to-11MI product chunk per graph."""

    kira = CharacteristicZeroKiraRows()
    for graph in iter_regular_graph_sources(
        profile_id, max_graphs=max_graphs, interrupt_check=interrupt_check
    ):
        grouped: dict[str, list[MasterLaurentProductTerm]] = {
            master: [] for master in MASTER_IDS
        }
        count = 0
        for indices, source_weight in graph.source_weights.items():
            if interrupt_check is not None and interrupt_check():
                raise StreamingExtractionPending(
                    "characteristic-zero Kira chunk interrupted between sources"
                )
            for kira_term in kira.row(indices):
                grouped[kira_term.target_master].append(
                    MasterLaurentProductTerm(
                        graph_id=graph.graph_id,
                        source_indices=indices,
                        target_master=kira_term.target_master,
                        source_weight=source_weight,
                        kira_term=kira_term,
                    )
                )
                count += 1
        yield CharacteristicZeroMasterChunk(
            graph=graph,
            terms_by_master={
                master: tuple(grouped[master]) for master in MASTER_IDS
            },
            product_term_count=count,
        )


@dataclass(frozen=True)
class MasterLaurentBucket:
    """One exact rational bucket in a factored master Laurent sum."""

    graph_ids: tuple[str, ...]
    source_denominator_key: str
    denominator_factor_powers: tuple[tuple[str, int], ...]
    source_denominator: fmpq_mpoly
    kira_denominator: fmpq_mpoly
    numerator: fmpq_mpoly
    contribution_count: int


class FactoredLaurentAccumulator:
    """Order-independent exact accumulator keyed by both denominator layers."""

    def __init__(self) -> None:
        self._buckets: dict[
            tuple[str, str, tuple[tuple[str, int], ...]], list[Any]
        ] = {}

    def add(
        self,
        *,
        target_master: str,
        graph_id: str,
        source_denominator_key: str,
        source_denominator: fmpq_mpoly,
        kira_denominator: fmpq_mpoly,
        denominator_factor_powers: tuple[tuple[str, int], ...],
        numerator: fmpq_mpoly,
    ) -> None:
        if target_master not in MASTER_IDS:
            raise Phase3H1H2TheoremError("unknown Laurent target master")
        canonical_factors = tuple(sorted(denominator_factor_powers))
        key = (target_master, source_denominator_key, canonical_factors)
        if key not in self._buckets:
            self._buckets[key] = [
                numerator,
                source_denominator,
                kira_denominator,
                1,
                {graph_id},
            ]
            return
        bucket = self._buckets[key]
        if bucket[1] != source_denominator or bucket[2] != kira_denominator:
            raise Phase3H1H2TheoremError(
                "factored Laurent bucket denominator collision"
            )
        bucket[0] += numerator
        bucket[3] += 1
        bucket[4].add(graph_id)

    def freeze(self) -> dict[str, tuple[MasterLaurentBucket, ...]]:
        grouped: dict[str, list[MasterLaurentBucket]] = {
            master: [] for master in MASTER_IDS
        }
        for (master, source_key, factors), bucket in sorted(self._buckets.items()):
            numerator, source_denominator, kira_denominator, count, graph_ids = bucket
            if not numerator:
                continue
            grouped[master].append(
                MasterLaurentBucket(
                    graph_ids=tuple(sorted(graph_ids)),
                    source_denominator_key=source_key,
                    denominator_factor_powers=factors,
                    source_denominator=source_denominator,
                    kira_denominator=kira_denominator,
                    numerator=numerator,
                    contribution_count=count,
                )
            )
        return {master: tuple(grouped[master]) for master in MASTER_IDS}


@dataclass(frozen=True)
class MasterLaurentMapResult:
    """Factored characteristic-zero map to the canonical 11 MI."""

    profile_id: str
    graph_ids: tuple[str, ...]
    complete_31_graph_stream: bool
    source_contribution_count: int
    source_union_count: int
    kira_product_term_count: int
    buckets_by_master: Mapping[str, tuple[MasterLaurentBucket, ...]]
    source_denominator_registry: SourceDenominatorRegistry
    graph_diagnostics: tuple[Mapping[str, Any], ...]
    wall_seconds: float
    process_maxrss_kib: int

    def diagnostic_payload(self) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "profile_id": self.profile_id,
            "graph_count": len(self.graph_ids),
            "complete_31_graph_stream": self.complete_31_graph_stream,
            "source_contribution_count": self.source_contribution_count,
            "source_union_count": self.source_union_count,
            "kira_product_term_count": self.kira_product_term_count,
            "master_bucket_counts": {
                master: len(self.buckets_by_master[master]) for master in MASTER_IDS
            },
            "master_bucket_numerator_term_counts": {
                master: [
                    len(bucket.numerator)
                    for bucket in self.buckets_by_master[master]
                ]
                for master in MASTER_IDS
            },
            "tree_factor_powers": [
                [factor, power]
                for factor, power in self.source_denominator_registry.tree_factor_powers
            ],
            "graph_diagnostics": list(self.graph_diagnostics),
            "wall_seconds": round(self.wall_seconds, 6),
            "process_maxrss_kib": self.process_maxrss_kib,
            "checkpoint_or_artifact_written": False,
            "external_target_module_imported": False,
        }


@dataclass(frozen=True)
class ClearedMasterLaurentMap:
    """Optional final common-denominator form of a factored Laurent map."""

    profile_id: str
    source_common_denominator: fmpq_mpoly
    kira_common_denominator: fmpq_mpoly
    master_numerators: Mapping[str, fmpq_mpoly]
    source: MasterLaurentMapResult
    wall_seconds: float
    process_maxrss_kib: int


def clear_factored_laurent_buckets_to_lcms(
    buckets_by_master: Mapping[str, Sequence[MasterLaurentBucket]],
    *,
    source_lcm: fmpq_mpoly,
    kira_lcm: fmpq_mpoly,
    interrupt_check: Callable[[], bool] | None = None,
) -> dict[str, fmpq_mpoly]:
    """Clear exact buckets to two retained common-denominator factors."""

    output = source_lcm.context()
    if kira_lcm.context() != output:
        raise Phase3H1H2TheoremError("Laurent LCM contexts differ")
    if set(buckets_by_master) != set(MASTER_IDS):
        raise Phase3H1H2TheoremError("Laurent bucket master inventory changed")
    numerators = {master: output.constant(0) for master in MASTER_IDS}
    source_multiplier_cache: dict[str, tuple[fmpq_mpoly, fmpq_mpoly]] = {}
    kira_multiplier_cache: dict[
        tuple[tuple[str, int], ...], tuple[fmpq_mpoly, fmpq_mpoly]
    ] = {}
    for master in MASTER_IDS:
        for bucket in buckets_by_master[master]:
            if interrupt_check is not None and interrupt_check():
                raise StreamingExtractionPending(
                    "registered Laurent clearing interrupted between buckets"
                )
            source_cached = source_multiplier_cache.get(
                bucket.source_denominator_key
            )
            if source_cached is None:
                source_multiplier = source_lcm / bucket.source_denominator
                if source_multiplier * bucket.source_denominator != source_lcm:
                    raise Phase3H1H2TheoremError(
                        "source bucket denominator does not divide its registered LCM"
                    )
                source_multiplier_cache[bucket.source_denominator_key] = (
                    bucket.source_denominator,
                    source_multiplier,
                )
            else:
                registered_denominator, source_multiplier = source_cached
                if registered_denominator != bucket.source_denominator:
                    raise Phase3H1H2TheoremError(
                        "source denominator key collision during final clear"
                    )
            kira_cached = kira_multiplier_cache.get(
                bucket.denominator_factor_powers
            )
            if kira_cached is None:
                kira_multiplier = kira_lcm / bucket.kira_denominator
                if kira_multiplier * bucket.kira_denominator != kira_lcm:
                    raise Phase3H1H2TheoremError(
                        "Kira bucket denominator does not divide its registered LCM"
                    )
                kira_multiplier_cache[bucket.denominator_factor_powers] = (
                    bucket.kira_denominator,
                    kira_multiplier,
                )
            else:
                registered_denominator, kira_multiplier = kira_cached
                if registered_denominator != bucket.kira_denominator:
                    raise Phase3H1H2TheoremError(
                        "Kira factor signature collision during final clear"
                    )
            numerators[master] += (
                bucket.numerator * source_multiplier * kira_multiplier
            )
    return numerators


def aggregate_characteristic_zero_masters_no_store(
    profile_id: str,
    *,
    max_graphs: int | None = None,
    interrupt_check: Callable[[], bool] | None = None,
    progress_callback: Callable[[Mapping[str, Any]], None] | None = None,
) -> MasterLaurentMapResult:
    """Stream graph sources into a factored characteristic-zero 11MI map.

    This interface is deliberately checkpoint-free and performs no writes.  A
    partial ``max_graphs`` run is diagnostic only; only 31 graphs set the
    completion bit.  Contributions with the same graph source denominator and
    Kira factor signature are combined, avoiding premature expansion of the
    19-factor global Kira LCM.  The caller owns interruption and progress
    presentation.
    """

    if max_graphs is not None and (type(max_graphs) is not int or max_graphs < 1):
        raise Phase3H1H2TheoremError("max_graphs must be a positive integer")
    started = perf_counter()
    if interrupt_check is not None and interrupt_check():
        raise StreamingExtractionPending("master aggregation interrupted before start")
    extractor = StreamingGraphExtractor(profile_id, cache_entries=2)
    source_registry = build_source_denominator_registry(
        profile_id, extractor=extractor
    )
    kira = CharacteristicZeroKiraRows()
    output = kira.output_context
    accumulator = FactoredLaurentAccumulator()
    graph_ids = extractor.regular_graph_ids()
    selected = graph_ids if max_graphs is None else graph_ids[:max_graphs]
    source_union: set[tuple[int, ...]] = set()
    source_contributions = 0
    product_terms = 0
    graph_diagnostics = []
    for ordinal, graph_id in enumerate(selected, start=1):
        if interrupt_check is not None and interrupt_check():
            raise StreamingExtractionPending(
                "master aggregation interrupted between graph chunks"
            )
        graph = extractor.extract(graph_id, interrupt_check=interrupt_check)
        source_contributions += len(graph.source_weights)
        source_union.update(graph.source_weights)
        if graph.source_weights:
            first_weight = next(iter(graph.source_weights.values()))
            lifted_graph_denominator = _lift_chart_polynomial(
                first_weight.denominator, output
            )
            source_denominator_key = _poly_text(lifted_graph_denominator)
        for indices, source_weight in graph.source_weights.items():
            if source_weight.denominator != first_weight.denominator:
                raise Phase3H1H2TheoremError(
                    "one graph source chunk has mixed denominators"
                )
            if interrupt_check is not None and interrupt_check():
                raise StreamingExtractionPending(
                    "master aggregation interrupted between source rows"
                )
            source_numerator = _lift_chart_polynomial(
                source_weight.numerator, output
            )
            for term in kira.row(indices):
                bucket_key = (
                    term.target_master,
                    source_denominator_key,
                    term.denominator_factor_powers,
                )
                contribution = source_numerator * term.numerator
                accumulator.add(
                    target_master=bucket_key[0],
                    graph_id=graph_id,
                    source_denominator_key=bucket_key[1],
                    source_denominator=lifted_graph_denominator,
                    kira_denominator=term.denominator,
                    denominator_factor_powers=bucket_key[2],
                    numerator=contribution,
                )
                product_terms += 1
        diagnostic = {
            "graph_ordinal": ordinal,
            "graph_id": graph_id,
            "source_term_count": len(graph.source_weights),
            "numerator_term_count": graph.numerator_term_count,
            "tree_count": graph.tree_count,
            "descendant_count": graph.descendant_count,
            "wall_seconds": round(graph.wall_seconds, 6),
            "process_maxrss_kib": resource.getrusage(
                resource.RUSAGE_SELF
            ).ru_maxrss,
        }
        graph_diagnostics.append(diagnostic)
        if progress_callback is not None:
            progress_callback(diagnostic)
    complete = len(selected) == source_registry.regular_graph_count == 31
    frozen_buckets = accumulator.freeze()
    return MasterLaurentMapResult(
        profile_id=profile_id,
        graph_ids=tuple(selected),
        complete_31_graph_stream=complete,
        source_contribution_count=source_contributions,
        source_union_count=len(source_union),
        kira_product_term_count=product_terms,
        buckets_by_master=frozen_buckets,
        source_denominator_registry=source_registry,
        graph_diagnostics=tuple(graph_diagnostics),
        wall_seconds=perf_counter() - started,
        process_maxrss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )


def clear_master_laurent_map_registered_no_store(
    result: MasterLaurentMapResult,
    *,
    interrupt_check: Callable[[], bool] | None = None,
) -> ClearedMasterLaurentMap:
    """Clear a factored map once against the registered source/Kira LCMs."""

    if not isinstance(result, MasterLaurentMapResult):
        raise Phase3H1H2TheoremError("a factored master Laurent map is required")
    started = perf_counter()
    kira = CharacteristicZeroKiraRows()
    output = kira.output_context
    source_lcm = _lift_chart_polynomial(
        result.source_denominator_registry.global_denominator, output
    )
    kira_lcm = output.constant(1)
    for factor_id in sorted(KIRA_INVARIANT_FACTOR_CAPS):
        kira_lcm *= kira.pulled_factors[factor_id] ** KIRA_INVARIANT_FACTOR_CAPS[
            factor_id
        ]
    numerators = clear_factored_laurent_buckets_to_lcms(
        result.buckets_by_master,
        source_lcm=source_lcm,
        kira_lcm=kira_lcm,
        interrupt_check=interrupt_check,
    )
    return ClearedMasterLaurentMap(
        profile_id=result.profile_id,
        source_common_denominator=source_lcm,
        kira_common_denominator=kira_lcm,
        master_numerators=numerators,
        source=result,
        wall_seconds=perf_counter() - started,
        process_maxrss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )


def iter_regular_graph_sources(
    profile_id: str,
    *,
    max_graphs: int | None = None,
    interrupt_check: Callable[[], bool] | None = None,
) -> Iterable[GraphSourceResult]:
    """Interruptible no-write regular-graph stream; no full aggregation occurs here."""

    extractor = StreamingGraphExtractor(profile_id, cache_entries=2)
    emitted = 0
    for graph_id in extractor.regular_graph_ids():
        if interrupt_check is not None and interrupt_check():
            raise StreamingExtractionPending("regular graph stream interrupted")
        yield extractor.extract(graph_id, interrupt_check=interrupt_check)
        emitted += 1
        if max_graphs is not None and emitted >= max_graphs:
            return


__all__ = [
    "CharacteristicZeroKiraRows",
    "CharacteristicZeroMasterChunk",
    "ClearedMasterLaurentMap",
    "DEFAULT_ASSEMBLY_PATH",
    "DEFAULT_SYMBOLIC_MANIFEST",
    "DetPowerPolynomial",
    "FactoredLaurentAccumulator",
    "GraphSourceResult",
    "MasterLaurentBucket",
    "MasterLaurentMapResult",
    "MasterLaurentProductTerm",
    "MasterPolynomialCache",
    "PENTAGON_SUBSET_GRAPH_ID",
    "PulledKiraTerm",
    "RawSourceWeight",
    "SourceDenominatorRegistry",
    "StreamingExtractionPending",
    "StreamingGraphExtractor",
    "SymbolicProfileContext",
    "TREE_SYMMETRY_SUBSET_GRAPH_ID",
    "aggregate_characteristic_zero_masters_no_store",
    "build_source_denominator_registry",
    "clear_factored_laurent_buckets_to_lcms",
    "clear_master_laurent_map_registered_no_store",
    "extract_graph_sources",
    "iter_characteristic_zero_master_chunks",
    "iter_regular_graph_sources",
    "run_one_graph_kira_crosscheck",
    "run_one_graph_source_crosscheck",
]
