"""Candidate-side functional Laurent layer for the draft H1/H2 theorem.

The module consumes a characteristic-zero 11-master map, substitutes
``d=4-2*epsilon`` coefficientwise, applies the frozen one-mass-box and bubble
Laurent functionals, and proves pole/log/P5 conditions over the five-variable
chart.  It contains no BDK target import or target expression.
"""
from __future__ import annotations

from dataclasses import dataclass
import importlib
import math
import sys
from typing import Any, Callable, Mapping, Sequence

from flint import fmpq_mpoly, fmpq_mpoly_ctx

from .all_plus_nlo_smoke import (
    BOX_KINEMATICS,
    BUBBLE_KINEMATICS,
    LOG_LETTERS,
    MASTER_IDS,
    epsilon_series,
)
from . import amplitude_profile_integrand_family as numeric_family
from .artifact_dag import canonical_json_hash, read_artifact
from .dynamic_kira_reduction import GFRational
from .graph_color_registry import build_graph_color_registry
from .helicity_kinematics import mandelstam
from .phase3_h1_h2_current_formula_rational_function_theorem import (
    MPolyFraction,
    PROFILE_IDS,
    ROOT,
    TARGET_ADAPTER_MODULE,
    TARGET_MODULES,
    Phase3H1H2TheoremError,
    _poly_text,
    build_spinor_chart,
    freeze_candidate_maps,
    registered_chart_alphabet,
)
from .phase3_h1_h2_current_formula_streaming import (
    CharacteristicZeroKiraRows,
    DEFAULT_ASSEMBLY_PATH,
    DEFAULT_SYMBOLIC_MANIFEST,
    MasterLaurentBucket,
    MasterLaurentMapResult,
    RawSourceWeight,
    _chart_point,
    build_source_denominator_registry,
)
from .symbolic_dynamic_kira_reduction import (
    TABLE_ARTIFACT_PATH,
    specialize_and_reweight_symbolic_inventory,
)


FUNCTIONAL_INPUT_DEGREE_CAPS = {
    "numerator_total_degree": 128,
    "denominator_total_degree": 128,
    "numerator_multidegree_d_x_y_z_a_b": (3, 40, 40, 40, 40, 40),
    "denominator_multidegree_d_x_y_z_a_b": (3, 40, 40, 40, 40, 40),
}
FUNCTIONAL_SERIES_MIN_POWER = -1
FUNCTIONAL_SERIES_MAX_POWER = 2
FUNCTIONAL_MAX_REDUCED_DENOMINATOR_POWER = 4


class FunctionalLaurentError(Phase3H1H2TheoremError):
    """Raised when a functional Laurent identity or cap fails."""


def _chart_context() -> fmpq_mpoly_ctx:
    return fmpq_mpoly_ctx.get(("x", "y", "z", "a", "b"))


def _epsilon_coefficients(polynomial: fmpq_mpoly) -> tuple[fmpq_mpoly, ...]:
    """Expand a ``Q[d,x,y,z,a,b]`` polynomial at ``d=4-2 epsilon``."""

    if polynomial.context().nvars() != 6:
        raise FunctionalLaurentError("epsilon substitution requires six variables")
    chart = _chart_context()
    maximum = max((int(monomial[0]) for monomial in polynomial.monoms()), default=0)
    terms: list[dict[tuple[int, ...], Any]] = [dict() for _ in range(maximum + 1)]
    for monomial, coefficient in polynomial.terms():
        d_power = int(monomial[0])
        chart_monomial = tuple(int(value) for value in monomial[1:])
        for epsilon_power in range(d_power + 1):
            value = (
                coefficient
                * math.comb(d_power, epsilon_power)
                * 4 ** (d_power - epsilon_power)
                * (-2) ** epsilon_power
            )
            bucket = terms[epsilon_power]
            bucket[chart_monomial] = bucket.get(chart_monomial, 0) + value
    return tuple(
        chart.from_dict({monomial: value for monomial, value in bucket.items() if value})
        for bucket in terms
    )


def _first_nonzero(values: Sequence[fmpq_mpoly]) -> int | None:
    return next((index for index, value in enumerate(values) if value), None)


@dataclass(frozen=True)
class ChartRationalTerm:
    numerator: fmpq_mpoly
    denominator: fmpq_mpoly


class ChartRationalAccumulator:
    """Exact addition grouped by canonical polynomial denominator, without gcds."""

    def __init__(self, context: fmpq_mpoly_ctx | None = None) -> None:
        self.context = context or _chart_context()
        self._terms: dict[str, list[fmpq_mpoly]] = {}

    def add(self, numerator: fmpq_mpoly, denominator: fmpq_mpoly) -> None:
        if numerator.context() != self.context or denominator.context() != self.context:
            raise FunctionalLaurentError("chart rational contexts differ")
        if not denominator:
            raise ZeroDivisionError("zero chart rational denominator")
        if not numerator:
            return
        scale = denominator.leading_coefficient()
        numerator = numerator / scale
        denominator = denominator / scale
        key = _poly_text(denominator)
        if key not in self._terms:
            self._terms[key] = [numerator, denominator]
            return
        if self._terms[key][1] != denominator:
            raise FunctionalLaurentError("chart denominator text collision")
        self._terms[key][0] += numerator

    def extend(self, value: "FactoredChartRationalSum") -> None:
        for term in value.terms:
            self.add(term.numerator, term.denominator)

    def freeze(self) -> "FactoredChartRationalSum":
        return FactoredChartRationalSum(
            context=self.context,
            terms=tuple(
                ChartRationalTerm(numerator, denominator)
                for _key, (numerator, denominator) in sorted(self._terms.items())
                if numerator
            ),
        )


@dataclass(frozen=True)
class ClearedChartRational:
    numerator: fmpq_mpoly
    denominator: fmpq_mpoly
    factor_powers: tuple[tuple[str, int], ...]

    @property
    def is_zero(self) -> bool:
        return not bool(self.numerator)

    def canonical_fraction(self) -> MPolyFraction:
        return MPolyFraction.make(self.numerator, self.denominator)


@dataclass(frozen=True)
class FactoredChartRationalSum:
    context: fmpq_mpoly_ctx
    terms: tuple[ChartRationalTerm, ...]

    @classmethod
    def zero(cls, context: fmpq_mpoly_ctx | None = None) -> "FactoredChartRationalSum":
        return cls(context or _chart_context(), ())

    @classmethod
    def from_term(
        cls, numerator: fmpq_mpoly, denominator: fmpq_mpoly
    ) -> "FactoredChartRationalSum":
        accumulator = ChartRationalAccumulator(numerator.context())
        accumulator.add(numerator, denominator)
        return accumulator.freeze()

    def plus(self, other: "FactoredChartRationalSum") -> "FactoredChartRationalSum":
        if self.context != other.context:
            raise FunctionalLaurentError("cannot add different chart contexts")
        accumulator = ChartRationalAccumulator(self.context)
        accumulator.extend(self)
        accumulator.extend(other)
        return accumulator.freeze()

    def multiply(
        self, numerator: fmpq_mpoly | int, denominator: fmpq_mpoly | int = 1
    ) -> "FactoredChartRationalSum":
        num = (
            numerator
            if isinstance(numerator, fmpq_mpoly)
            else self.context.constant(numerator)
        )
        den = (
            denominator
            if isinstance(denominator, fmpq_mpoly)
            else self.context.constant(denominator)
        )
        accumulator = ChartRationalAccumulator(self.context)
        for term in self.terms:
            accumulator.add(term.numerator * num, term.denominator * den)
        return accumulator.freeze()

    def cleared(
        self,
        *,
        factor_caps: Mapping[str, int],
        interrupt_check: Callable[[], bool] | None = None,
    ) -> ClearedChartRational:
        registered = set(registered_chart_alphabet())
        if set(factor_caps) != registered:
            raise FunctionalLaurentError("functional factor cap alphabet changed")
        factor_by_text: dict[str, fmpq_mpoly] = {}
        observed_powers: dict[str, int] = {}
        term_factorizations = []
        for term in self.terms:
            _constant, raw_factors = term.denominator.factor()
            factors = []
            for factor, power in raw_factors:
                monic = factor / factor.leading_coefficient()
                text = _poly_text(monic)
                if text not in registered:
                    raise FunctionalLaurentError(
                        f"functional denominator left the 21-factor alphabet: {text}"
                    )
                exponent = int(power)
                if exponent > factor_caps[text]:
                    raise FunctionalLaurentError(
                        f"functional denominator exceeded cap for {text}"
                    )
                if text in factor_by_text and factor_by_text[text] != monic:
                    raise FunctionalLaurentError("functional factor text collision")
                factor_by_text[text] = monic
                observed_powers[text] = max(observed_powers.get(text, 0), exponent)
                factors.append((text, exponent))
            term_factorizations.append(tuple(sorted(factors)))
        lcm = self.context.constant(1)
        for text in sorted(observed_powers):
            lcm *= factor_by_text[text] ** observed_powers[text]
        numerator = self.context.constant(0)
        for term, _factors in zip(self.terms, term_factorizations):
            if interrupt_check is not None and interrupt_check():
                raise FunctionalLaurentError("functional clearing interrupted")
            multiplier = lcm / term.denominator
            if multiplier * term.denominator != lcm:
                raise FunctionalLaurentError(
                    "functional term denominator does not divide its live LCM"
                )
            numerator += term.numerator * multiplier
        return ClearedChartRational(
            numerator=numerator,
            denominator=lcm,
            factor_powers=tuple(
                (text, observed_powers.get(text, 0)) for text in sorted(factor_caps)
            ),
        )


@dataclass(frozen=True)
class BucketEpsilonSeries:
    valuation: int | None
    coefficients: Mapping[int, ChartRationalTerm]


def _validate_bucket_degrees(bucket: MasterLaurentBucket) -> None:
    numerator_degrees = tuple(int(value) for value in bucket.numerator.degrees())
    denominator_total = int(bucket.source_denominator.total_degree()) + int(
        bucket.kira_denominator.total_degree()
    )
    denominator_degrees = tuple(
        int(left) + int(right)
        for left, right in zip(
            bucket.source_denominator.degrees(), bucket.kira_denominator.degrees()
        )
    )
    if int(bucket.numerator.total_degree()) > FUNCTIONAL_INPUT_DEGREE_CAPS[
        "numerator_total_degree"
    ]:
        raise FunctionalLaurentError("functional numerator total-degree cap exceeded")
    if denominator_total > FUNCTIONAL_INPUT_DEGREE_CAPS["denominator_total_degree"]:
        raise FunctionalLaurentError("functional denominator total-degree cap exceeded")
    if any(
        observed > cap
        for observed, cap in zip(
            numerator_degrees,
            FUNCTIONAL_INPUT_DEGREE_CAPS["numerator_multidegree_d_x_y_z_a_b"],
        )
    ):
        raise FunctionalLaurentError("functional numerator multidegree cap exceeded")
    if any(
        observed > cap
        for observed, cap in zip(
            denominator_degrees,
            FUNCTIONAL_INPUT_DEGREE_CAPS["denominator_multidegree_d_x_y_z_a_b"],
        )
    ):
        raise FunctionalLaurentError("functional denominator multidegree cap exceeded")


def expand_bucket_epsilon_series(
    bucket: MasterLaurentBucket,
    *,
    minimum_power: int = FUNCTIONAL_SERIES_MIN_POWER,
    maximum_power: int = FUNCTIONAL_SERIES_MAX_POWER,
) -> BucketEpsilonSeries:
    """Expand one factored master bucket without a multivariate rational gcd."""

    _validate_bucket_degrees(bucket)
    numerator_coefficients = _epsilon_coefficients(bucket.numerator)
    source_coefficients = _epsilon_coefficients(bucket.source_denominator)
    if any(source_coefficients[1:]):
        raise FunctionalLaurentError("source denominator unexpectedly depends on d")
    kira_coefficients = _epsilon_coefficients(bucket.kira_denominator)
    denominator_coefficients = tuple(
        source_coefficients[0] * coefficient for coefficient in kira_coefficients
    )
    numerator_order = _first_nonzero(numerator_coefficients)
    if numerator_order is None:
        return BucketEpsilonSeries(None, {})
    denominator_order = _first_nonzero(denominator_coefficients)
    if denominator_order is None:
        raise FunctionalLaurentError("zero denominator after d=4-2*epsilon")
    valuation = numerator_order - denominator_order
    if valuation < minimum_power:
        raise FunctionalLaurentError(
            f"master coefficient valuation {valuation} is below registered {minimum_power}"
        )
    if valuation > maximum_power:
        return BucketEpsilonSeries(valuation, {})
    reduced_numerator = numerator_coefficients[numerator_order:]
    reduced_denominator = denominator_coefficients[denominator_order:]
    leading_denominator = reduced_denominator[0]
    needed = maximum_power - valuation
    polynomial_numerators: list[fmpq_mpoly] = []
    coefficients: dict[int, ChartRationalTerm] = {}
    for order in range(needed + 1):
        raw_numerator = (
            reduced_numerator[order]
            if order < len(reduced_numerator)
            else leading_denominator.context().constant(0)
        )
        value = raw_numerator * leading_denominator**order
        for offset in range(1, min(order, len(reduced_denominator) - 1) + 1):
            value -= (
                reduced_denominator[offset]
                * polynomial_numerators[order - offset]
                * leading_denominator ** (offset - 1)
            )
        polynomial_numerators.append(value)
        if value:
            coefficients[valuation + order] = ChartRationalTerm(
                value, leading_denominator ** (order + 1)
            )
    return BucketEpsilonSeries(valuation, coefficients)


def derive_functional_factor_caps(profile_id: str) -> dict[str, int]:
    """Derive conservative chart-factor caps before any target read."""

    if profile_id not in PROFILE_IDS:
        raise FunctionalLaurentError(f"unknown functional profile: {profile_id}")
    registered = set(registered_chart_alphabet())
    caps = {factor: 0 for factor in registered}

    def add_factor_caps(polynomial: fmpq_mpoly, multiplier: int) -> None:
        _constant, raw_factors = polynomial.factor()
        for factor, power in raw_factors:
            monic = factor / factor.leading_coefficient()
            text = _poly_text(monic)
            if text not in registered:
                raise FunctionalLaurentError(
                    f"derived functional cap left chart alphabet: {text}"
                )
            caps[text] += multiplier * int(power)

    source = build_source_denominator_registry(profile_id)
    add_factor_caps(
        source.global_denominator, FUNCTIONAL_MAX_REDUCED_DENOMINATOR_POWER
    )
    kira = CharacteristicZeroKiraRows()
    for factor_id, polynomial in kira.pulled_factors.items():
        coefficients = _epsilon_coefficients(polynomial)
        leading_order = _first_nonzero(coefficients)
        if leading_order is None:
            raise FunctionalLaurentError("registered Kira factor became zero")
        add_factor_caps(
            coefficients[leading_order],
            kira.factor_caps[factor_id]
            * FUNCTIONAL_MAX_REDUCED_DENOMINATOR_POWER,
        )
    chart = build_spinor_chart()
    for invariant in chart.adjacent_invariants():
        add_factor_caps(invariant, 1)
    return dict(sorted(caps.items()))


@dataclass(frozen=True)
class FunctionalMasterSeries:
    profile_id: str
    coefficients: Mapping[str, Mapping[int, FactoredChartRationalSum]]
    factor_caps: Mapping[str, int]


def expand_master_laurent_map(
    result: MasterLaurentMapResult,
) -> FunctionalMasterSeries:
    chart = _chart_context()
    accumulators = {
        master: {
            power: ChartRationalAccumulator(chart)
            for power in range(
                FUNCTIONAL_SERIES_MIN_POWER, FUNCTIONAL_SERIES_MAX_POWER + 1
            )
        }
        for master in MASTER_IDS
    }
    for master in MASTER_IDS:
        for bucket in result.buckets_by_master[master]:
            series = expand_bucket_epsilon_series(bucket)
            for power, term in series.coefficients.items():
                accumulators[master][power].add(term.numerator, term.denominator)
    return FunctionalMasterSeries(
        profile_id=result.profile_id,
        coefficients={
            master: {
                power: accumulators[master][power].freeze()
                for power in accumulators[master]
            }
            for master in MASTER_IDS
        },
        factor_caps=derive_functional_factor_caps(result.profile_id),
    )


def _sum_values(
    values: Sequence[FactoredChartRationalSum], context: fmpq_mpoly_ctx
) -> FactoredChartRationalSum:
    accumulator = ChartRationalAccumulator(context)
    for value in values:
        accumulator.extend(value)
    return accumulator.freeze()


@dataclass(frozen=True)
class FunctionalLaurentCandidate:
    profile_id: str
    master_series: FunctionalMasterSeries
    epsilon_pole_residuals: Mapping[str, ClearedChartRational]
    formal_log_residuals: Mapping[str, ClearedChartRational]
    finite_sum: FactoredChartRationalSum
    finite_cleared: ClearedChartRational
    candidate_fraction: MPolyFraction
    box_valuation_at_least_one: bool
    bubble_valuation_at_least_zero: bool
    p5_valuation_at_least_one: bool
    all_poles_and_logs_zero: bool
    eligible_for_candidate_freeze: bool


def build_functional_laurent_candidate(
    result: MasterLaurentMapResult,
    *,
    require_complete: bool = True,
    require_cancellation: bool = True,
) -> FunctionalLaurentCandidate:
    """Apply exact master Laurent functionals and build a target-unread map."""

    if require_complete and not result.complete_31_graph_stream:
        raise FunctionalLaurentError("functional candidate requires all 31 graphs")
    series = expand_master_laurent_map(result)
    chart = _chart_context()
    invariants = dict(
        zip(("s12", "s23", "s34", "s45", "s51"), build_spinor_chart().adjacent_invariants())
    )

    def coefficient(master: str, power: int) -> FactoredChartRationalSum:
        return series.coefficients[master][power]

    box_checks = []
    for master in BOX_KINEMATICS:
        for power in (FUNCTIONAL_SERIES_MIN_POWER, 0):
            box_checks.append(
                coefficient(master, power).cleared(factor_caps=series.factor_caps).is_zero
            )
    bubble_checks = [
        coefficient(master, FUNCTIONAL_SERIES_MIN_POWER)
        .cleared(factor_caps=series.factor_caps)
        .is_zero
        for master in BUBBLE_KINEMATICS
    ]
    p5_checks = [
        coefficient("P5_Dplus2", power)
        .cleared(factor_caps=series.factor_caps)
        .is_zero
        for power in (FUNCTIONAL_SERIES_MIN_POWER, 0)
    ]
    box_ok, bubble_ok, p5_ok = all(box_checks), all(bubble_checks), all(p5_checks)
    if require_cancellation and not box_ok:
        raise FunctionalLaurentError("a box coefficient has valuation below epsilon^1")
    if require_cancellation and not bubble_ok:
        raise FunctionalLaurentError("a bubble coefficient has negative epsilon valuation")
    if require_cancellation and not p5_ok:
        raise FunctionalLaurentError("P5 coefficient valuation is below epsilon^1")

    double_pole_terms = []
    single_pole_terms = []
    log_terms = {letter: [] for letter in LOG_LETTERS}
    finite_terms = []
    for master, (s_name, t_name, mass_name) in BOX_KINEMATICS.items():
        scale_denominator = invariants[s_name] * invariants[t_name]
        c0 = coefficient(master, 0).multiply(2, scale_denominator)
        c1 = coefficient(master, 1).multiply(2, scale_denominator)
        c2 = coefficient(master, 2).multiply(2, scale_denominator)
        double_pole_terms.append(c0)
        single_pole_terms.append(c1)
        log_terms[f"L_{mass_name}"].append(c1)
        log_terms[f"L_{s_name}"].append(c1.multiply(-1))
        log_terms[f"L_{t_name}"].append(c1.multiply(-1))
        finite_terms.append(c2)
    for master, invariant_name in BUBBLE_KINEMATICS.items():
        u0 = coefficient(master, 0)
        u1 = coefficient(master, 1)
        single_pole_terms.append(u0)
        log_terms[f"L_{invariant_name}"].append(u0.multiply(-1))
        finite_terms.extend((u0.multiply(2), u1))

    pole_sums = {
        "epsilon^-2": _sum_values(double_pole_terms, chart),
        "epsilon^-1": _sum_values(single_pole_terms, chart),
    }
    log_sums = {
        letter: _sum_values(values, chart) for letter, values in log_terms.items()
    }
    cleared_poles = {
        power: value.cleared(factor_caps=series.factor_caps)
        for power, value in pole_sums.items()
    }
    cleared_logs = {
        letter: value.cleared(factor_caps=series.factor_caps)
        for letter, value in log_sums.items()
    }
    poles_logs_zero = all(value.is_zero for value in cleared_poles.values()) and all(
        value.is_zero for value in cleared_logs.values()
    )
    if require_cancellation and not poles_logs_zero:
        first = next(
            (
                label
                for label, value in (*cleared_poles.items(), *cleared_logs.items())
                if not value.is_zero
            ),
            "unknown",
        )
        raise FunctionalLaurentError(f"first functional pole/log residual: {first}")
    finite = _sum_values(finite_terms, chart)
    finite_cleared = finite.cleared(factor_caps=series.factor_caps)
    candidate = finite_cleared.canonical_fraction()
    eligible = (
        result.complete_31_graph_stream
        and box_ok
        and bubble_ok
        and p5_ok
        and poles_logs_zero
    )
    return FunctionalLaurentCandidate(
        profile_id=result.profile_id,
        master_series=series,
        epsilon_pole_residuals=cleared_poles,
        formal_log_residuals=cleared_logs,
        finite_sum=finite,
        finite_cleared=finite_cleared,
        candidate_fraction=candidate,
        box_valuation_at_least_one=box_ok,
        bubble_valuation_at_least_zero=bubble_ok,
        p5_valuation_at_least_one=p5_ok,
        all_poles_and_logs_zero=poles_logs_zero,
        eligible_for_candidate_freeze=eligible,
    )


def _numeric_series_coefficient(series: Mapping[str, Any], power: int) -> int:
    value = series["coefficients_mod_prime"].get(f"epsilon^{power}", 0)
    if type(value) is not int:
        raise FunctionalLaurentError("numeric epsilon coefficient is not a residue")
    return value


def evaluate_numeric_functional_vector(
    vector_payload: Mapping[str, Any],
    invariants: Mapping[str, int],
    prime: int,
) -> dict[str, Any]:
    """Finite-field mirror of the target-unread functional Laurent layer."""

    components = vector_payload.get("components")
    if not isinstance(components, Mapping) or set(components) != set(MASTER_IDS):
        raise FunctionalLaurentError("numeric functional vector lacks 11 masters")
    if set(invariants) != {"s12", "s23", "s34", "s45", "s51"}:
        raise FunctionalLaurentError("numeric functional invariants changed")
    vector = {
        master: GFRational.from_payload(components[master]) for master in MASTER_IDS
    }
    if any(value.prime != prime for value in vector.values()):
        raise FunctionalLaurentError("numeric functional vector mixes fields")
    pole_minus_two = 0
    pole_minus_one = 0
    finite = 0
    logs = {letter: 0 for letter in LOG_LETTERS}
    valuations = {}
    for master, (s_name, t_name, mass_name) in BOX_KINEMATICS.items():
        expansion = epsilon_series(vector[master], through_power=2)
        valuations[master] = expansion["epsilon_valuation"]
        if (
            expansion["status"] != "ZERO_RATIONAL_FUNCTION"
            and expansion["epsilon_valuation"] < 1
        ):
            raise FunctionalLaurentError(
                f"numeric box valuation below one: {master}"
            )
        c0 = _numeric_series_coefficient(expansion, 0)
        c1 = _numeric_series_coefficient(expansion, 1)
        c2 = _numeric_series_coefficient(expansion, 2)
        scale = 2 * pow(invariants[s_name] * invariants[t_name] % prime, -1, prime) % prime
        pole_minus_two = (pole_minus_two + c0 * scale) % prime
        pole_term = c1 * scale % prime
        pole_minus_one = (pole_minus_one + pole_term) % prime
        finite = (finite + c2 * scale) % prime
        logs[f"L_{mass_name}"] = (logs[f"L_{mass_name}"] + pole_term) % prime
        logs[f"L_{s_name}"] = (logs[f"L_{s_name}"] - pole_term) % prime
        logs[f"L_{t_name}"] = (logs[f"L_{t_name}"] - pole_term) % prime
    for master, invariant_name in BUBBLE_KINEMATICS.items():
        expansion = epsilon_series(vector[master], through_power=1)
        valuations[master] = expansion["epsilon_valuation"]
        if (
            expansion["status"] != "ZERO_RATIONAL_FUNCTION"
            and expansion["epsilon_valuation"] < 0
        ):
            raise FunctionalLaurentError(
                f"numeric bubble valuation below zero: {master}"
            )
        u0 = _numeric_series_coefficient(expansion, 0)
        u1 = _numeric_series_coefficient(expansion, 1)
        pole_minus_one = (pole_minus_one + u0) % prime
        finite = (finite + 2 * u0 + u1) % prime
        logs[f"L_{invariant_name}"] = (logs[f"L_{invariant_name}"] - u0) % prime
    p5_expansion = epsilon_series(vector["P5_Dplus2"], through_power=2)
    valuations["P5_Dplus2"] = p5_expansion["epsilon_valuation"]
    if p5_expansion["status"] != "ZERO_RATIONAL_FUNCTION" and p5_expansion[
        "epsilon_valuation"
    ] < 1:
        raise FunctionalLaurentError("numeric P5 valuation below one")
    if pole_minus_two or pole_minus_one or any(logs.values()):
        raise FunctionalLaurentError(
            "numeric functional pole/log cancellation failed: "
            f"eps-2={pole_minus_two}, eps-1={pole_minus_one}, logs={logs}"
        )
    return {
        "epsilon_pole_residuals_mod_prime": {
            "epsilon^-2": pole_minus_two,
            "epsilon^-1": pole_minus_one,
        },
        "formal_log_residuals_mod_prime": logs,
        "finite_value_mod_prime": finite,
        "master_epsilon_valuations": valuations,
        "P5_valuation_at_least_one": True,
        "all_poles_and_logs_zero": True,
    }


@dataclass(frozen=True)
class NumericFunctionalCandidateFreeze:
    predictions: tuple[Mapping[str, Any], ...]
    content_hash: str


def _numeric_profile_prediction(
    profile_id: str,
    *,
    prime: int,
    coordinates: Sequence[int],
) -> dict[str, Any]:
    if profile_id not in ("H1_positive", "H2_positive"):
        raise FunctionalLaurentError(
            "numeric functional guard is frozen to H1/H2 positive sheets"
        )
    point = _chart_point(prime, coordinates, parity_swap=False)
    payload = point.as_payload()
    payload["point_id"] = f"phase3-h1-h2-functional-guard-{profile_id}"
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
    regular, _external, contributors, _external_contributors = (
        numeric_family._snapshot_source_maps(snapshot)
    )
    table = read_artifact(ROOT / "artifacts" / TABLE_ARTIFACT_PATH)
    inventory = {tuple(row["indices"]) for row in table["payload"]["rows"]}
    if len(inventory) != 472 or set(regular) - inventory:
        raise FunctionalLaurentError("numeric guard source inventory changed")
    normalization = pow(point.square_root_two, 5, prime)
    normalized = {
        indices: regular.get(indices, 0) * normalization % prime
        for indices in inventory
    }
    invariants = {
        name: mandelstam(point, index, (index + 1) % 5)
        for index, name in enumerate(("s12", "s23", "s34", "s45", "s51"))
    }
    vector = specialize_and_reweight_symbolic_inventory(
        normalized,
        invariants,
        prime,
        manifest_path=DEFAULT_SYMBOLIC_MANIFEST,
        verify_raw_bundle=False,
    )
    functional = evaluate_numeric_functional_vector(vector, invariants, prime)
    return {
        "profile_id": profile_id,
        "prime": prime,
        "coordinates_x_y_z_a_b": list(coordinates),
        "regular_graph_count": sum(
            metadata["external_leg"] is None
            for metadata in snapshot["graph_metadata"].values()
        ),
        "source_inventory_count": len(inventory),
        "source_nonzero_count": sum(value != 0 for value in normalized.values()),
        "source_contributor_union_count": len(contributors),
        "normalized_source_values_sha256": canonical_json_hash(
            [
                {"indices": list(indices), "value": normalized[indices]}
                for indices in sorted(inventory)
            ]
        ),
        "canonical_11MI_components_sha256": canonical_json_hash(vector["components"]),
        "functional": functional,
        "target_module_imported": False,
    }


def run_numeric_functional_point_guard(
    *,
    prime: int = 2129999953,
    coordinates: Sequence[int] = (2, 5, 7, 11, 13),
) -> dict[str, Any]:
    """Run two complete numeric 31-graph guards, then open BDK post-freeze."""

    loaded = [
        name for name in (*TARGET_MODULES, TARGET_ADAPTER_MODULE) if name in sys.modules
    ]
    if loaded:
        raise FunctionalLaurentError(
            f"numeric functional guard requires a fresh target-unread process: {loaded}"
        )
    predictions = tuple(
        _numeric_profile_prediction(
            profile_id, prime=prime, coordinates=coordinates
        )
        for profile_id in ("H1_positive", "H2_positive")
    )
    freeze_payload = {
        "scope": "H1_H2_positive_one_point_complete_31_graph_numeric_functional_guard",
        "predictions": list(predictions),
        "target_modules_imported": False,
        "formal_CAS_written": False,
    }
    freeze = NumericFunctionalCandidateFreeze(
        predictions=predictions,
        content_hash=canonical_json_hash(freeze_payload),
    )
    if TARGET_ADAPTER_MODULE in sys.modules:
        raise FunctionalLaurentError("target adapter loaded before numeric freeze")
    adapter = importlib.import_module(TARGET_ADAPTER_MODULE)
    provenance = adapter.verify_target_provenance(freeze.content_hash)
    comparisons = []
    for prediction in predictions:
        profile_id = prediction["profile_id"]
        target = adapter.target_fraction(profile_id)
        target_value = RawSourceWeight(
            target.numerator, target.denominator
        ).evaluate_mod(coordinates, prime)
        candidate_value = prediction["functional"]["finite_value_mod_prime"]
        residual = (candidate_value - target_value) % prime
        if residual:
            raise FunctionalLaurentError(
                "numeric functional target mismatch after freeze: "
                f"profile={profile_id}, candidate={candidate_value}, "
                f"target={target_value}, residual={residual}"
            )
        comparisons.append(
            {
                "profile_id": profile_id,
                "candidate_mod_prime": candidate_value,
                "target_mod_prime": target_value,
                "residual_mod_prime": residual,
            }
        )
    return {
        "schema_version": 1,
        "scope": freeze_payload["scope"],
        "numeric_candidate_freeze_sha256": freeze.content_hash,
        "predictions": list(predictions),
        "post_freeze_target_provenance": provenance,
        "comparisons": comparisons,
        "all_comparisons_zero": True,
        "formal_CAS_written": False,
    }


def freeze_four_functional_candidates(
    master_maps: Mapping[str, MasterLaurentMapResult],
):
    """Freeze four target-unread candidate maps after all functional proofs."""

    if tuple(master_maps) != PROFILE_IDS:
        raise FunctionalLaurentError("functional freeze requires four ordered profiles")
    loaded = [
        name for name in (*TARGET_MODULES, TARGET_ADAPTER_MODULE) if name in sys.modules
    ]
    if loaded:
        raise FunctionalLaurentError(
            f"target module loaded before functional candidate freeze: {loaded}"
        )
    for profile in PROFILE_IDS:
        result = master_maps[profile]
        if (
            result.profile_id != profile
            or not result.complete_31_graph_stream
            or len(result.graph_ids) != 31
            or result.source_union_count != 472
        ):
            raise FunctionalLaurentError(
                f"functional freeze input is not a complete profile map: {profile}"
            )
    candidates = {
        profile: build_functional_laurent_candidate(master_maps[profile])
        for profile in PROFILE_IDS
    }
    return freeze_functional_candidate_objects(candidates)


def freeze_functional_candidate_objects(
    candidates: Mapping[str, FunctionalLaurentCandidate],
):
    """Freeze four already-built candidates without retaining master maps."""

    if tuple(candidates) != PROFILE_IDS:
        raise FunctionalLaurentError("functional freeze requires four ordered candidates")
    loaded = [
        name for name in (*TARGET_MODULES, TARGET_ADAPTER_MODULE) if name in sys.modules
    ]
    if loaded:
        raise FunctionalLaurentError(
            f"target module loaded before functional candidate freeze: {loaded}"
        )
    if any(candidates[profile].profile_id != profile for profile in PROFILE_IDS):
        raise FunctionalLaurentError("functional candidate profile order changed")
    if not all(candidate.eligible_for_candidate_freeze for candidate in candidates.values()):
        raise FunctionalLaurentError("functional candidate evidence is incomplete")
    freeze = freeze_candidate_maps(
        {profile: candidates[profile].candidate_fraction for profile in PROFILE_IDS},
        {
            "full_31_graph_stream_complete": True,
            "all_472_sources_reduced": True,
            "symbolic_poles_and_logs_zero": True,
            "P5_coefficient_valuation_at_least_one_functionally": True,
            "target_modules_imported": False,
            "formal_CAS_written": False,
        },
    )
    loaded_after = [
        name for name in (*TARGET_MODULES, TARGET_ADAPTER_MODULE) if name in sys.modules
    ]
    if loaded_after:
        raise FunctionalLaurentError(
            f"target module loaded during candidate freeze: {loaded_after}"
        )
    return freeze, candidates


__all__ = [
    "BucketEpsilonSeries",
    "ChartRationalAccumulator",
    "ChartRationalTerm",
    "ClearedChartRational",
    "FUNCTIONAL_INPUT_DEGREE_CAPS",
    "FUNCTIONAL_MAX_REDUCED_DENOMINATOR_POWER",
    "FUNCTIONAL_SERIES_MAX_POWER",
    "FUNCTIONAL_SERIES_MIN_POWER",
    "FactoredChartRationalSum",
    "FunctionalLaurentCandidate",
    "FunctionalLaurentError",
    "FunctionalMasterSeries",
    "NumericFunctionalCandidateFreeze",
    "build_functional_laurent_candidate",
    "derive_functional_factor_caps",
    "expand_bucket_epsilon_series",
    "expand_master_laurent_map",
    "evaluate_numeric_functional_vector",
    "freeze_four_functional_candidates",
    "freeze_functional_candidate_objects",
    "run_numeric_functional_point_guard",
]
