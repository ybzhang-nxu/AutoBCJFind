"""Blind no-store H3/H4 complete 31-graph source and MI stream.

The stage specializes the immutable H1/H2 graph-source core directly at the
twelve frozen spinor points.  Its coefficient ring is an exact sparse
``Q(i)[Y1,...,Y5]`` implementation, so physical points do not pass through a
floating-point or symbolic-complex approximation.  Actual graph support is
formed before it is compared with the promoted 522-row inventory.  Only then
is the complete vector zero-filled in formal row order and reduced to the
eleven shifted master integrals over ``Q(i)(d)``.

This module is candidate-side only.  It contains no target import, target
number, master-integral evaluator, external-field expansion, or artifact
writer.  Public runners return commitments and compact audit summaries, not
the source or master-integral coefficients themselves.
"""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
import json
from multiprocessing import get_context
from pathlib import Path
import resource
from time import perf_counter, process_time
from typing import Any, Iterable, Mapping, Sequence

import sympy as sp
import yaml

from .artifact_dag import canonical_json_bytes, canonical_json_hash, read_artifact
from . import phase3_h1_h2_current_formula_streaming as source_core
from . import phase3_h3_h4_frozen_profile_adapter_522_reader as predecessor
from .symbolic_dynamic_kira_reduction import CanonicalRational


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/phase3_h3_h4_complete_source_mi_stream_5pt.yaml"
STAGE_ID = "5pt-phase3-h3-h4-complete-source-mi-stream-v1"
DRAFT_STATUS = "DRAFT_NO_STORE_PROOF_UNREGISTERED"
REGISTERED_STATUS = "PHASE3_H3_H4_COMPLETE_SOURCE_MI_STREAM_NO_STORE_REGISTERED"
PROOF_STATUS = "PHASE3_H3_H4_COMPLETE_SOURCE_MI_STREAM_NO_STORE_VERIFIED"
SUPPORT_BLOCKER_STATUS = "PHASE3_H3_H4_SOURCE_SUPPORT_OUTSIDE_522_BLOCKER"
DENOMINATOR_BLOCKER_STATUS = "PHASE3_H3_H4_SOURCE_OR_MI_DENOMINATOR_BLOCKER"
PROFILE_COUNT = 24
POINT_COUNT = 12
GRAPH_COUNT = 31
SOURCE_COUNT = 522
MASTER_COUNT = 11
PROMOTED_OUTSIDE_ORIGIN = "PROMOTED_OUTSIDE_50"


class Phase3H3H4SourceMIStreamError(RuntimeError):
    """Raised when a pinned input or exact stream invariant changes."""


class SourceOrMIDenominatorBlocker(Phase3H3H4SourceMIStreamError):
    """Raised when an exact fixed-point denominator vanishes."""

    def __init__(self, evidence: Mapping[str, Any]) -> None:
        self.evidence = json.loads(
            canonical_json_bytes(dict(evidence)).decode("utf-8")
        )
        super().__init__(
            f"{DENOMINATOR_BLOCKER_STATUS}: "
            + canonical_json_bytes(self.evidence).decode("utf-8")
        )


def _fraction_text(value: Fraction) -> str:
    return str(value.numerator) if value.denominator == 1 else str(value)


@dataclass(frozen=True, slots=True)
class GaussianRational:
    """One exact element of ``Q(i)`` represented by two reduced fractions."""

    re: Fraction = Fraction(0)
    im: Fraction = Fraction(0)

    @classmethod
    def coerce(cls, value: Any) -> "GaussianRational":
        if isinstance(value, cls):
            return value
        if isinstance(value, Fraction):
            return cls(value, Fraction(0))
        if type(value) is int:
            return cls(Fraction(value), Fraction(0))
        raise TypeError(f"cannot coerce {type(value).__name__} to GaussianRational")

    @classmethod
    def from_json(cls, value: Any) -> "GaussianRational":
        if isinstance(value, str):
            return cls(Fraction(value), Fraction(0))
        if isinstance(value, Mapping) and set(value) == {"re", "im"}:
            try:
                return cls(Fraction(value["re"]), Fraction(value["im"]))
            except (TypeError, ValueError, ZeroDivisionError) as exc:
                raise Phase3H3H4SourceMIStreamError(
                    "invalid frozen Gaussian-rational spinor component"
                ) from exc
        raise Phase3H3H4SourceMIStreamError(
            "frozen spinor component is neither Q nor Q(i)"
        )

    def __bool__(self) -> bool:
        return bool(self.re or self.im)

    def __neg__(self) -> "GaussianRational":
        return GaussianRational(-self.re, -self.im)

    def __add__(self, other: Any) -> "GaussianRational":
        right = self.coerce(other)
        return GaussianRational(self.re + right.re, self.im + right.im)

    __radd__ = __add__

    def __sub__(self, other: Any) -> "GaussianRational":
        return self + (-self.coerce(other))

    def __rsub__(self, other: Any) -> "GaussianRational":
        return self.coerce(other) - self

    def __mul__(self, other: Any) -> "GaussianRational":
        right = self.coerce(other)
        return GaussianRational(
            self.re * right.re - self.im * right.im,
            self.re * right.im + self.im * right.re,
        )

    __rmul__ = __mul__

    def __truediv__(self, other: Any) -> "GaussianRational":
        right = self.coerce(other)
        norm = right.re * right.re + right.im * right.im
        if not norm:
            raise ZeroDivisionError("division by zero in Q(i)")
        return GaussianRational(
            (self.re * right.re + self.im * right.im) / norm,
            (self.im * right.re - self.re * right.im) / norm,
        )

    def __rtruediv__(self, other: Any) -> "GaussianRational":
        return self.coerce(other) / self

    def __pow__(self, exponent: int) -> "GaussianRational":
        if type(exponent) is not int or exponent < 0:
            raise ValueError("GaussianRational exponent must be nonnegative")
        result = GaussianRational(Fraction(1), Fraction(0))
        base = self
        power = exponent
        while power:
            if power & 1:
                result *= base
            power >>= 1
            if power:
                base *= base
        return result

    def payload(self) -> dict[str, str]:
        return {"re": _fraction_text(self.re), "im": _fraction_text(self.im)}


_ZERO_POWERS = (0, 0, 0, 0, 0)


class _SparseYContext:
    def constant(self, value: Any) -> "SparseYPolynomial":
        return SparseYPolynomial.constant(value)


_SPARSE_CONTEXT = _SparseYContext()


class SparseYPolynomial:
    """Small deterministic sparse polynomial in five ``Y`` variables."""

    __slots__ = ("_terms",)

    def __init__(self, terms: Mapping[tuple[int, ...], GaussianRational]) -> None:
        clean: dict[tuple[int, ...], GaussianRational] = {}
        for powers, coefficient in terms.items():
            if len(powers) != 5 or any(type(value) is not int or value < 0 for value in powers):
                raise ValueError("a Y monomial must contain five nonnegative powers")
            exact = GaussianRational.coerce(coefficient)
            if exact:
                clean[tuple(powers)] = exact
        self._terms = clean

    @classmethod
    def constant(cls, value: Any) -> "SparseYPolynomial":
        coefficient = GaussianRational.coerce(value)
        return cls({_ZERO_POWERS: coefficient}) if coefficient else cls({})

    @classmethod
    def variable(cls, index: int) -> "SparseYPolynomial":
        if type(index) is not int or not 0 <= index < 5:
            raise ValueError("Y variable index must be 0 through 4")
        powers = [0] * 5
        powers[index] = 1
        return cls({tuple(powers): GaussianRational(Fraction(1))})

    @classmethod
    def coerce(cls, value: Any) -> "SparseYPolynomial":
        return value if isinstance(value, cls) else cls.constant(value)

    def context(self) -> _SparseYContext:
        return _SPARSE_CONTEXT

    def items(self) -> Iterable[tuple[tuple[int, ...], GaussianRational]]:
        return self._terms.items()

    def constant_value(self) -> GaussianRational:
        if any(powers != _ZERO_POWERS for powers in self._terms):
            raise Phase3H3H4SourceMIStreamError(
                "a fixed-point source denominator retained a loop variable"
            )
        return self._terms.get(_ZERO_POWERS, GaussianRational())

    def __bool__(self) -> bool:
        return bool(self._terms)

    def __len__(self) -> int:
        return len(self._terms)

    def __eq__(self, other: Any) -> bool:
        try:
            right = self.coerce(other)
        except TypeError:
            return False
        return self._terms == right._terms

    def __neg__(self) -> "SparseYPolynomial":
        return SparseYPolynomial({powers: -value for powers, value in self._terms.items()})

    def __add__(self, other: Any) -> "SparseYPolynomial":
        right = self.coerce(other)
        terms = dict(self._terms)
        for powers, coefficient in right._terms.items():
            value = terms.get(powers, GaussianRational()) + coefficient
            if value:
                terms[powers] = value
            else:
                terms.pop(powers, None)
        return SparseYPolynomial(terms)

    __radd__ = __add__

    def __sub__(self, other: Any) -> "SparseYPolynomial":
        return self + (-self.coerce(other))

    def __rsub__(self, other: Any) -> "SparseYPolynomial":
        return self.coerce(other) - self

    def __mul__(self, other: Any) -> "SparseYPolynomial":
        right = self.coerce(other)
        if not self or not right:
            return SparseYPolynomial({})
        if len(self._terms) == 1 and _ZERO_POWERS in self._terms:
            scalar = self._terms[_ZERO_POWERS]
            return SparseYPolynomial(
                {powers: scalar * value for powers, value in right._terms.items()}
            )
        if len(right._terms) == 1 and _ZERO_POWERS in right._terms:
            scalar = right._terms[_ZERO_POWERS]
            return SparseYPolynomial(
                {powers: scalar * value for powers, value in self._terms.items()}
            )
        terms: dict[tuple[int, ...], GaussianRational] = {}
        for left_powers, left_value in self._terms.items():
            for right_powers, right_value in right._terms.items():
                powers = tuple(
                    left_powers[index] + right_powers[index] for index in range(5)
                )
                value = terms.get(powers, GaussianRational()) + left_value * right_value
                if value:
                    terms[powers] = value
                else:
                    terms.pop(powers, None)
        return SparseYPolynomial(terms)

    __rmul__ = __mul__

    def __truediv__(self, other: Any) -> "SparseYPolynomial":
        right = self.coerce(other).constant_value()
        if not right:
            raise ZeroDivisionError("division by zero constant polynomial")
        return SparseYPolynomial(
            {powers: value / right for powers, value in self._terms.items()}
        )

    def __pow__(self, exponent: int) -> "SparseYPolynomial":
        if type(exponent) is not int or exponent < 0:
            raise ValueError("SparseYPolynomial exponent must be nonnegative")
        result = SparseYPolynomial.constant(1)
        base = self
        power = exponent
        while power:
            if power & 1:
                result *= base
            power >>= 1
            if power:
                base *= base
        return result


def _spinor_matrix(payload: Mapping[str, Any], key: str) -> tuple[tuple[GaussianRational, ...], ...]:
    raw = payload.get(key)
    if (
        not isinstance(raw, list)
        or len(raw) != 5
        or any(not isinstance(row, list) or len(row) != 2 for row in raw)
    ):
        raise Phase3H3H4SourceMIStreamError(f"frozen {key} shape changed")
    return tuple(tuple(GaussianRational.from_json(value) for value in row) for row in raw)


def _constant_poly(value: GaussianRational) -> SparseYPolynomial:
    return SparseYPolynomial.constant(value)


def build_fixed_profile_context(
    profile_record: Mapping[str, Any], spinors: Mapping[str, Any]
) -> source_core.SymbolicProfileContext:
    """Build the core profile over exact sparse ``Q(i)[Y]`` arithmetic."""

    helicities = profile_record.get("helicities")
    if (
        not isinstance(helicities, list)
        or len(helicities) != 5
        or any(value not in {-1, 1} for value in helicities)
    ):
        raise Phase3H3H4SourceMIStreamError("H3/H4 helicity record changed")
    lambdas_qi = _spinor_matrix(spinors, "lambda")
    tildes_qi = _spinor_matrix(spinors, "tilde_lambda")
    lambdas = tuple(tuple(_constant_poly(value) for value in row) for row in lambdas_qi)
    tildes = tuple(tuple(_constant_poly(value) for value in row) for row in tildes_qi)
    zero = SparseYPolynomial.constant(0)
    one = SparseYPolynomial.constant(1)
    Y = tuple(SparseYPolynomial.variable(index) for index in range(5))
    momenta = tuple(tuple(source_core._outer2(lambdas[index], tildes[index])) for index in range(5))
    polarizations = []
    polarization_denominator = one
    for leg, helicity in enumerate(helicities):
        reference = (leg + 1) % 5
        if helicity == 1:
            polarizations.append(tuple(source_core._outer2(lambdas[reference], tildes[leg])))
            polarization_denominator *= (
                lambdas[reference][0] * lambdas[leg][1]
                - lambdas[reference][1] * lambdas[leg][0]
            )
        else:
            polarizations.append(tuple(source_core._outer2(lambdas[leg], tildes[reference])))
            polarization_denominator *= -(
                tildes[leg][0] * tildes[reference][1]
                - tildes[leg][1] * tildes[reference][0]
            )
    if not polarization_denominator:
        raise SourceOrMIDenominatorBlocker(
            {
                "status": DENOMINATOR_BLOCKER_STATUS,
                "profile_ordinal": profile_record.get("profile_ordinal"),
                "point_id": profile_record.get("point_id"),
                "denominator_role": "cyclic_reference_polarization_product",
            }
        )

    system = [source_core._lower(momenta[index]) for index in range(4)]
    determinant = source_core._determinant(system, zero, one)
    if not determinant:
        raise SourceOrMIDenominatorBlocker(
            {
                "status": DENOMINATOR_BLOCKER_STATUS,
                "profile_ordinal": profile_record.get("profile_ordinal"),
                "point_id": profile_record.get("point_id"),
                "denominator_role": "external_Gram_coordinate_determinant",
            }
        )
    adjugate = [
        [
            (-1 if (row + column) % 2 else 1)
            * source_core._determinant(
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
        before = source_core._dot(prefix, prefix, zero)
        prefix = source_core._vadd(prefix, momenta[index])
        after = source_core._dot(prefix, prefix, zero)
        rhs.append((Y[index + 1] - Y[index] - (after - before)) / 2)
    loop_numerators = tuple(
        sum((adjugate[row][column] * rhs[column] for column in range(4)), zero)
        for row in range(4)
    )
    profile_id = f"{profile_record['helicity_id']}::{profile_record['point_id']}"
    return source_core.SymbolicProfileContext(
        profile_id=profile_id,
        context=_SPARSE_CONTEXT,
        variables=(),
        Y=Y,
        zero=zero,
        one=one,
        lambdas=lambdas,
        tilde_lambdas=tildes,
        momenta=momenta,
        polarizations=tuple(polarizations),
        polarization_denominator=polarization_denominator,
        determinant=determinant,
        loop_component_numerators=loop_numerators,
    )


@dataclass(frozen=True)
class FixedGraphSourceResult:
    graph_id: str
    color_coefficient: int
    symmetry_factor: str
    denominator_indices: tuple[int, ...]
    tree_count: int
    descendant_count: int
    master_cache_hits: int
    master_cache_misses: int
    numerator_term_count: int
    source_weights: Mapping[tuple[int, ...], GaussianRational]


class FixedPointGraphExtractor:
    """Reuse the H1/H2 graph core with an exact fixed-point coefficient ring."""

    regular_graph_ids = source_core.StreamingGraphExtractor.regular_graph_ids

    def __init__(
        self,
        profile_record: Mapping[str, Any],
        spinors: Mapping[str, Any],
        *,
        cache_entries: int = 2,
    ) -> None:
        self.profile_record = dict(profile_record)
        self.profile = build_fixed_profile_context(profile_record, spinors)
        self.assembly = read_artifact(source_core.DEFAULT_ASSEMBLY_PATH)
        self.static = self.assembly["payload"]["static_assembly"]
        self.graph_by_id = {graph["graph_id"]: graph for graph in self.static["graphs"]}
        registry = source_core.build_graph_color_registry()
        self.registry_by_id = {graph["graph_id"]: graph for graph in registry["graphs"]}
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
            raise Phase3H3H4SourceMIStreamError(
                "current-formula nonzero coefficient count changed"
            )
        self.cache = source_core.MasterPolynomialCache(
            self.profile, coefficients, max_entries=cache_entries
        )

    @property
    def profile_id(self) -> str:
        return self.profile.profile_id

    def extract(self, graph_id: str) -> FixedGraphSourceResult:
        if graph_id not in self.graph_by_id:
            raise Phase3H3H4SourceMIStreamError(f"unknown graph id: {graph_id}")
        graph = self.graph_by_id[graph_id]
        registry_graph = self.registry_by_id[graph_id]
        color = self.color_by_id.get(graph_id, 0)
        if color == 0:
            raise Phase3H3H4SourceMIStreamError("regular graph has zero ring color")
        tree_product, tree_count, has_zero_tree = source_core._tree_polynomial(
            self.profile, graph
        )
        if has_zero_tree:
            raise Phase3H3H4SourceMIStreamError("regular graph acquired a zero tree")
        routes = source_core.fixed_bridge._route_candidates(
            registry_graph["canonical_cycle"], (1, 2, 3, 4, 5)
        )
        if not routes:
            raise Phase3H3H4SourceMIStreamError("regular graph has no canonical route")
        primary = routes[0]
        denominator_indices = source_core._loop_denominator_indices(
            registry_graph["canonical_cycle"], primary
        )
        hits_before = self.cache.hit_count
        misses_before = self.cache.miss_count
        numerator = self.profile.zero
        for descendant in graph["descendant_master_terms"]:
            numerator += descendant["coefficient"] * self.cache.get(
                tuple(descendant["word"]), primary
            )
        common_denominator_poly = (
            self.profile.determinant**5
            * self.profile.polarization_denominator
            * tree_product
        )
        common_denominator = common_denominator_poly.constant_value()
        if not common_denominator:
            raise SourceOrMIDenominatorBlocker(
                {
                    "status": DENOMINATOR_BLOCKER_STATUS,
                    "profile_ordinal": self.profile_record["profile_ordinal"],
                    "point_id": self.profile_record["point_id"],
                    "graph_id": graph_id,
                    "denominator_role": "graph_source_common_denominator",
                }
            )
        symmetry = source_core._parse_fraction(graph["symmetry_factor"])
        mask = tuple(1 if index in denominator_indices else 0 for index in range(5))
        source_weights: dict[tuple[int, ...], GaussianRational] = {}
        for y_powers, coefficient in numerator.items():
            exponent = tuple(mask[index] - y_powers[index] for index in range(5))
            two_power = 5 - sum(exponent)
            normalization = (
                Fraction(2**two_power, 1)
                if two_power >= 0
                else Fraction(1, 2 ** (-two_power))
            )
            scale = Fraction(color, 1) * symmetry * normalization
            value = coefficient * scale / common_denominator
            value += source_weights.get(exponent, GaussianRational())
            if value:
                source_weights[exponent] = value
            else:
                source_weights.pop(exponent, None)
        return FixedGraphSourceResult(
            graph_id=graph_id,
            color_coefficient=color,
            symmetry_factor=graph["symmetry_factor"],
            denominator_indices=denominator_indices,
            tree_count=tree_count,
            descendant_count=len(graph["descendant_master_terms"]),
            master_cache_hits=self.cache.hit_count - hits_before,
            master_cache_misses=self.cache.miss_count - misses_before,
            numerator_term_count=len(numerator),
            source_weights=dict(sorted(source_weights.items())),
        )


def _graph_commitment(result: FixedGraphSourceResult) -> str:
    weights = [
        {"indices": list(indices), "coefficient": coefficient.payload()}
        for indices, coefficient in sorted(result.source_weights.items())
    ]
    return canonical_json_hash(
        {
            "graph_id": result.graph_id,
            "color_coefficient": result.color_coefficient,
            "symmetry_factor": result.symmetry_factor,
            "denominator_indices": list(result.denominator_indices),
            "tree_count": result.tree_count,
            "descendant_count": result.descendant_count,
            "numerator_term_count": result.numerator_term_count,
            "source_weights": weights,
        }
    )


def compute_profile_actual_source(
    profile_record: Mapping[str, Any],
    spinors: Mapping[str, Any],
    *,
    cache_entries: int = 2,
) -> dict[str, Any]:
    """Enumerate all 31 graphs and form actual support before any 522 lookup."""

    started = perf_counter()
    extractor = FixedPointGraphExtractor(
        profile_record, spinors, cache_entries=cache_entries
    )
    graph_ids = extractor.regular_graph_ids()
    if len(graph_ids) != GRAPH_COUNT:
        raise Phase3H3H4SourceMIStreamError("regular graph count changed")
    source: dict[tuple[int, ...], GaussianRational] = {}
    graph_summaries = []
    for ordinal, graph_id in enumerate(graph_ids):
        result = extractor.extract(graph_id)
        for indices, coefficient in result.source_weights.items():
            value = source.get(indices, GaussianRational()) + coefficient
            if value:
                source[indices] = value
            else:
                source.pop(indices, None)
        graph_summaries.append(
            {
                "graph_ordinal": ordinal,
                "graph_id": graph_id,
                "source_term_count": len(result.source_weights),
                "numerator_term_count": result.numerator_term_count,
                "master_cache_hits": result.master_cache_hits,
                "master_cache_misses": result.master_cache_misses,
                "graph_source_root_sha256": _graph_commitment(result),
            }
        )
    actual_weights = [
        {"indices": list(indices), "coefficient": coefficient.payload()}
        for indices, coefficient in sorted(source.items())
    ]
    actual_core = {
        "profile_ordinal": profile_record["profile_ordinal"],
        "point_ordinal": profile_record["point_ordinal"],
        "point_id": profile_record["point_id"],
        "helicity_id": profile_record["helicity_id"],
        "coefficient_domain": "Q(i)",
        "regular_graph_count": len(graph_summaries),
        "all_regular_graphs_enumerated": True,
        "actual_support_formed_before_formal_inventory_lookup": True,
        "actual_support_count": len(source),
        "ordered_graph_source_roots_sha256": canonical_json_hash(
            [record["graph_source_root_sha256"] for record in graph_summaries]
        ),
        "actual_source_weights": actual_weights,
    }
    return {
        "profile_record": dict(profile_record),
        "actual_source": source,
        "actual_source_root_sha256": canonical_json_hash(actual_core),
        "graph_summaries": graph_summaries,
        "wall_seconds": round(perf_counter() - started, 6),
        "process_maxrss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    }


def materialize_frozen_spinor_payloads(
    predecessor_spec: Mapping[str, Any], adapter: Mapping[str, Any]
) -> tuple[dict[str, Any], ...]:
    """Reopen only the adapter-validated frozen spinor payloads in point order."""

    frozen = predecessor_spec["frozen_protocol"]
    selection_root = (ROOT / frozen["selection_root"]).resolve(strict=True)
    selection = predecessor._read_typed_root(
        selection_root,
        artifact_type=frozen["selection_type"],
        digest=frozen["selection_sha256"],
        spec_hash=frozen["selection_spec_sha256"],
    )
    payload = selection["payload"]
    base = payload.get("complex_generic_quota", {}).get("base_points")
    parity = payload.get("parity_quota", {}).get("records")
    if not isinstance(base, list) or not isinstance(parity, list):
        raise Phase3H3H4SourceMIStreamError("frozen complex spinor inventory changed")
    records: list[dict[str, Any]] = []
    for raw in [*base, *parity]:
        spinors = raw.get("spinors")
        if (
            not isinstance(spinors, Mapping)
            or canonical_json_hash(spinors) != raw.get("spinors_sha256")
        ):
            raise Phase3H3H4SourceMIStreamError(
                "frozen complex spinor commitment changed"
            )
        records.append(
            {
                "point_id": raw.get("point_id"),
                "spinors_sha256": raw["spinors_sha256"],
                "spinors": dict(spinors),
            }
        )
    physical_root = (ROOT / frozen["physical_root"]).resolve(strict=True)
    for digest, request_id in zip(
        frozen["physical_point_sha256s"],
        frozen["physical_request_order"],
        strict=True,
    ):
        artifact = predecessor._read_typed_root(
            physical_root,
            artifact_type=frozen["physical_point_type"],
            digest=digest,
            spec_hash=frozen["physical_spec_sha256"],
        )
        point = artifact["payload"].get("point")
        if not isinstance(point, Mapping) or point.get("request_id") != request_id:
            raise Phase3H3H4SourceMIStreamError("frozen physical point order changed")
        spinors = point.get("spinors")
        if (
            not isinstance(spinors, Mapping)
            or canonical_json_hash(spinors) != point.get("spinors_sha256")
        ):
            raise Phase3H3H4SourceMIStreamError(
                "frozen physical spinor commitment changed"
            )
        records.append(
            {
                "point_id": request_id,
                "spinors_sha256": point["spinors_sha256"],
                "spinors": dict(spinors),
            }
        )
    points = adapter.get("point_records")
    if not isinstance(points, list) or len(points) != POINT_COUNT or len(records) != POINT_COUNT:
        raise Phase3H3H4SourceMIStreamError("frozen spinor point count changed")
    for ordinal, (record, point) in enumerate(zip(records, points, strict=True)):
        if (
            point.get("point_ordinal") != ordinal
            or record["point_id"] != point.get("point_id")
            or record["spinors_sha256"] != point.get("spinors_sha256")
        ):
            raise Phase3H3H4SourceMIStreamError(
                "reopened spinor payload disagrees with registered adapter"
            )
    return tuple(records)


def _profile_source_worker(task: Mapping[str, Any]) -> dict[str, Any]:
    return compute_profile_actual_source(
        task["profile_record"],
        task["spinors"],
        cache_entries=task["cache_entries"],
    )


def compute_all_profile_sources(
    adapter: Mapping[str, Any],
    spinor_payloads: Sequence[Mapping[str, Any]],
    *,
    workers: int,
    cache_entries: int,
) -> list[dict[str, Any]]:
    """Run the 24 independent exact profile streams in deterministic order."""

    if type(workers) is not int or not 1 <= workers <= PROFILE_COUNT:
        raise Phase3H3H4SourceMIStreamError("source workers must be 1 through 24")
    if type(cache_entries) is not int or not 1 <= cache_entries <= 256:
        raise Phase3H3H4SourceMIStreamError("cache entries must be 1 through 256")
    profiles = adapter.get("profile_records")
    if not isinstance(profiles, list) or len(profiles) != PROFILE_COUNT:
        raise Phase3H3H4SourceMIStreamError("registered profile inventory changed")
    tasks = [
        {
            "profile_record": dict(profile),
            "spinors": dict(spinor_payloads[profile["point_ordinal"]]["spinors"]),
            "cache_entries": cache_entries,
        }
        for profile in profiles
    ]
    if workers == 1:
        results = map(_profile_source_worker, tasks)
        executor = None
    else:
        executor = ProcessPoolExecutor(
            max_workers=workers,
            mp_context=get_context("fork"),
        )
        results = executor.map(_profile_source_worker, tasks, chunksize=1)
    output = []
    try:
        for expected_ordinal, result in enumerate(results):
            if result["profile_record"].get("profile_ordinal") != expected_ordinal:
                raise Phase3H3H4SourceMIStreamError(
                    "parallel profile result order changed"
                )
            output.append(result)
    finally:
        if executor is not None:
            executor.shutdown(wait=True, cancel_futures=True)
    return output


def _fraction_mod(value: Fraction, prime: int) -> int:
    denominator = value.denominator % prime
    if denominator == 0:
        raise SourceOrMIDenominatorBlocker(
            {
                "status": DENOMINATOR_BLOCKER_STATUS,
                "denominator_role": "finite_field_crosscheck_rational_denominator",
                "prime": prime,
            }
        )
    return value.numerator % prime * pow(denominator, -1, prime) % prime


def _gaussian_mod(value: GaussianRational, prime: int, imaginary_unit: int) -> int:
    return (
        _fraction_mod(value.re, prime)
        + imaginary_unit * _fraction_mod(value.im, prime)
    ) % prime


def _frozen_q_spinor_point_payload(
    spinors: Mapping[str, Any], *, prime: int
) -> dict[str, Any]:
    lambdas_qi = _spinor_matrix(spinors, "lambda")
    tildes_qi = _spinor_matrix(spinors, "tilde_lambda")
    if any(value.im for row in (*lambdas_qi, *tildes_qi) for value in row):
        raise Phase3H3H4SourceMIStreamError(
            "independent finite-field gate must use the frozen Q point"
        )
    sqrt_two = source_core.canonical_modular_square_root(2, prime)
    imaginary_unit = source_core.canonical_modular_square_root(-1, prime)
    point = source_core.SpinorPoint(
        prime=prime,
        square_root_two=sqrt_two,
        imaginary_unit=imaginary_unit,
        seed=0,
        attempt=1,
        parity_sheet="positive",
        lambdas=tuple(
            tuple(_fraction_mod(value.re, prime) for value in row)
            for row in lambdas_qi
        ),
        tilde_lambdas=tuple(
            tuple(_fraction_mod(value.re, prime) for value in row)
            for row in tildes_qi
        ),
    )
    payload = point.as_payload()
    payload["point_id"] = "phase3-h3-h4-frozen-Q-independent-crosscheck"
    return payload


def crosscheck_frozen_q_full_source_mod_prime(
    profile_result: Mapping[str, Any],
    spinors: Mapping[str, Any],
    *,
    prime: int = 2129999953,
) -> dict[str, Any]:
    """Independently rebuild all 31 graphs through the finite-field worker.

    The comparison covers the graph-summed source vector, not a selected graph
    or support-only projection.  The independent worker constructs native
    finite-field polarizations, graph numerators, tree prefactors, denominator
    divisions, and the ``sqrt(2)^5`` normalization.
    """

    record = profile_result["profile_record"]
    if record.get("point_ordinal") != 0 or record.get("point_class") != "complex_base":
        raise Phase3H3H4SourceMIStreamError(
            "finite-field crosscheck profile must be the first frozen Q point"
        )
    payload = _frozen_q_spinor_point_payload(spinors, prime=prime)
    assembly = read_artifact(source_core.DEFAULT_ASSEMBLY_PATH)
    registry = source_core.build_graph_color_registry()
    snapshot = source_core.numeric_family._compute_point_u_snapshot(
        (
            payload,
            2,
            {
                "helicities": list(record["helicities"]),
                "reference_offset": 1,
                "canonical_word": [1, 2, 3, 4, 5],
                "emitted_ring_id": "R_12345",
            },
            assembly,
            registry,
        )
    )
    numeric_sum: dict[tuple[int, ...], int] = {}
    regular_graph_ids = []
    for graph_id in sorted(snapshot["graph_polynomials"]):
        metadata = snapshot["graph_metadata"][graph_id]
        if metadata["external_leg"] is not None:
            continue
        regular_graph_ids.append(graph_id)
        polynomial = source_core.FFPolynomial(
            prime=prime,
            terms=tuple(snapshot["graph_polynomials"][graph_id]),
        )
        raw = source_core.divide_by_squarefree_denominators(
            polynomial,
            metadata["denominator_indices_Y1_to_Y5_zero_based"],
            prefactor=metadata["tree_and_color_prefactor_mod_prime"],
        )
        normalization = pow(payload["square_root_two"], 5, prime)
        for exponent, coefficient in raw.items():
            value = (
                numeric_sum.get(exponent, 0) + coefficient * normalization
            ) % prime
            if value:
                numeric_sum[exponent] = value
            else:
                numeric_sum.pop(exponent, None)
    if len(regular_graph_ids) != GRAPH_COUNT:
        raise Phase3H3H4SourceMIStreamError(
            "independent finite-field regular graph count changed"
        )
    imaginary_unit = payload["imaginary_unit"]
    exact_mod = {
        exponent: _gaussian_mod(coefficient, prime, imaginary_unit)
        for exponent, coefficient in profile_result["actual_source"].items()
    }
    exact_mod = {key: value for key, value in exact_mod.items() if value}
    all_exponents = sorted(set(exact_mod) | set(numeric_sum))
    residuals = {
        exponent: (exact_mod.get(exponent, 0) - numeric_sum.get(exponent, 0)) % prime
        for exponent in all_exponents
    }
    nonzero = {key: value for key, value in residuals.items() if value}
    if nonzero:
        exponent, residual = next(iter(nonzero.items()))
        raise Phase3H3H4SourceMIStreamError(
            "frozen-Q complete source disagrees with independent finite-field core: "
            f"indices={exponent}, sparse={exact_mod.get(exponent, 0)}, "
            f"finite_field={numeric_sum.get(exponent, 0)}, residual={residual}"
        )
    ordered_values = [
        {"indices": list(exponent), "value_mod_prime": exact_mod.get(exponent, 0)}
        for exponent in all_exponents
    ]
    proof_core = {
        "profile_ordinal": record["profile_ordinal"],
        "point_id": record["point_id"],
        "helicity_id": record["helicity_id"],
        "prime": prime,
        "finite_field_worker": (
            "amplitude_profile_integrand_family._compute_point_u_snapshot"
        ),
        "formal_state_count_u": 2,
        "regular_graph_count_sparse_exact": GRAPH_COUNT,
        "regular_graph_count_independent_finite_field": len(regular_graph_ids),
        "compared_source_component_count": len(all_exponents),
        "residual_nonzero_count": 0,
        "normalization_crosschecked": "sqrt(2)^5 versus exact det^5/polarization/2-power stream",
        "ordered_source_values_sha256": canonical_json_hash(ordered_values),
        "actual_source_root_sha256": profile_result["actual_source_root_sha256"],
        "external_target_read": False,
    }
    return {
        **proof_core,
        "finite_field_crosscheck_root_sha256": canonical_json_hash(proof_core),
    }


def complete_sources_in_formal_522_order(
    profile_results: Sequence[Mapping[str, Any]],
    rows: Sequence[Mapping[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    """Compare actual support first, then explicitly materialize 522 entries."""

    if len(rows) != SOURCE_COUNT:
        raise Phase3H3H4SourceMIStreamError("formal source row count changed")
    formal_order = []
    origins = []
    for ordinal, row in enumerate(rows):
        indices = row.get("indices")
        if (
            row.get("source_ordinal") != ordinal
            or not isinstance(indices, list)
            or len(indices) != 5
            or any(type(value) is not int for value in indices)
        ):
            raise Phase3H3H4SourceMIStreamError("formal 522 row schema changed")
        formal_order.append(tuple(indices))
        origins.append(row.get("inventory_origin"))
    if len(set(formal_order)) != SOURCE_COUNT or origins.count(PROMOTED_OUTSIDE_ORIGIN) != 50:
        raise Phase3H3H4SourceMIStreamError("formal 522 support/order changed")
    formal_set = set(formal_order)
    completed = []
    for result in profile_results:
        actual = result["actual_source"]
        # This set is deliberately computed from the finished 31-graph sum
        # before formal membership is queried.
        actual_support = set(actual)
        outside = sorted(actual_support - formal_set)
        if outside:
            evidence = {
                "status": SUPPORT_BLOCKER_STATUS,
                "profile_ordinal": result["profile_record"]["profile_ordinal"],
                "point_id": result["profile_record"]["point_id"],
                "helicity_id": result["profile_record"]["helicity_id"],
                "regular_graph_count": GRAPH_COUNT,
                "actual_support_count": len(actual_support),
                "outside_522_support_count": len(outside),
                "outside_522_indices": [list(indices) for indices in outside],
                "actual_source_root_sha256": result["actual_source_root_sha256"],
                "formal_inventory_consulted_only_after_actual_support": True,
            }
            return [], {
                **evidence,
                "support_blocker_root_sha256": canonical_json_hash(evidence),
            }
        dense_component_hashes = []
        nonzero_ordinals = []
        promoted_nonzero_ordinals = []
        for ordinal, (indices, origin) in enumerate(zip(formal_order, origins, strict=True)):
            coefficient = actual.get(indices, GaussianRational())
            if coefficient:
                nonzero_ordinals.append(ordinal)
                if origin == PROMOTED_OUTSIDE_ORIGIN:
                    promoted_nonzero_ordinals.append(ordinal)
            dense_component_hashes.append(
                canonical_json_hash(
                    {
                        "source_ordinal": ordinal,
                        "indices": list(indices),
                        "coefficient": coefficient.payload(),
                    }
                )
            )
        source_core_payload = {
            "profile_ordinal": result["profile_record"]["profile_ordinal"],
            "point_ordinal": result["profile_record"]["point_ordinal"],
            "point_id": result["profile_record"]["point_id"],
            "helicity_id": result["profile_record"]["helicity_id"],
            "regular_graph_count": GRAPH_COUNT,
            "actual_support_formed_before_formal_inventory_lookup": True,
            "actual_support_count": len(actual_support),
            "outside_522_support_count": 0,
            "formal_source_count": SOURCE_COUNT,
            "explicit_zero_fill_count": SOURCE_COUNT - len(nonzero_ordinals),
            "promoted_outside_50_nonzero_count": len(promoted_nonzero_ordinals),
            "promoted_outside_50_zero_count": 50 - len(promoted_nonzero_ordinals),
            "nonzero_source_ordinals_sha256": canonical_json_hash(nonzero_ordinals),
            "promoted_outside_50_nonzero_ordinals_sha256": canonical_json_hash(
                promoted_nonzero_ordinals
            ),
            "ordered_dense_source_component_sha256s_sha256": canonical_json_hash(
                dense_component_hashes
            ),
            "actual_source_root_sha256": result["actual_source_root_sha256"],
        }
        completed.append(
            {
                "profile_record": result["profile_record"],
                "actual_source": actual,
                "nonzero_source_ordinals": nonzero_ordinals,
                "promoted_outside_50_nonzero_ordinals": promoted_nonzero_ordinals,
                "profile_source_root_sha256": canonical_json_hash(source_core_payload),
                "source_summary": source_core_payload,
                "graph_summaries": result["graph_summaries"],
                "wall_seconds": result["wall_seconds"],
                "process_maxrss_kib": result["process_maxrss_kib"],
            }
        )
    return completed, None


def _selected_specialization_tasks(
    rows: Sequence[Mapping[str, Any]], needed_ordinals: set[int]
) -> list[dict[str, Any]]:
    full = predecessor._expression_tasks(rows)
    needed_text = {
        term["coefficient"]["canonical_expression"]
        for ordinal in needed_ordinals
        for term in rows[ordinal]["shifted_terms"]
    }
    selected = []
    for task in full:
        if task["canonical_expression"] in needed_text:
            selected.append({**task, "expression_ordinal": len(selected)})
    if {task["canonical_expression"] for task in selected} != needed_text:
        raise Phase3H3H4SourceMIStreamError(
            "needed promoted coefficient is absent from canonical inventory"
        )
    return selected


def specialize_needed_qd_components(
    rows: Sequence[Mapping[str, Any]],
    completed_profiles: Sequence[Mapping[str, Any]],
    adapter: Mapping[str, Any],
    *,
    workers: int,
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, Any] | None, int]:
    needed_ordinals = {
        ordinal
        for profile in completed_profiles
        for ordinal in profile["nonzero_source_ordinals"]
        if rows[ordinal]["shifted_terms"]
    }
    tasks = _selected_specialization_tasks(rows, needed_ordinals)
    specializations, blocker = predecessor._run_expression_specializations(
        tasks, adapter["point_records"], workers=workers
    )
    return specializations, blocker, len(tasks)


def _sympy_gaussian(value: GaussianRational) -> sp.Expr:
    return sp.Rational(value.re.numerator, value.re.denominator) + sp.I * sp.Rational(
        value.im.numerator, value.im.denominator
    )


def _sympy_fraction_text(value: Any) -> str:
    exact = sp.Rational(value)
    return _fraction_text(Fraction(int(exact.p), int(exact.q)))


def _sympy_gaussian_payload(value: Any) -> dict[str, str]:
    real, imaginary = sp.expand(value).as_real_imag(deep=True)
    if real.free_symbols or imaginary.free_symbols or not real.is_Rational or not imaginary.is_Rational:
        raise Phase3H3H4SourceMIStreamError("MI polynomial coefficient left Q(i)")
    return {"re": _sympy_fraction_text(real), "im": _sympy_fraction_text(imaginary)}


def _qi_d_rational_payload(expression: sp.Expr) -> dict[str, Any]:
    """Canonical coefficient-list serialization for one element of Q(i)(d)."""

    d = sp.Symbol("d")
    try:
        cancelled = sp.cancel(expression, d, extension=sp.I)
        numerator, denominator = sp.fraction(cancelled)
        numerator_poly = sp.Poly(numerator, d, extension=sp.I)
        denominator_poly = sp.Poly(denominator, d, extension=sp.I)
    except Exception as exc:
        raise Phase3H3H4SourceMIStreamError(
            "candidate MI coefficient did not canonicalize over Q(i)(d)"
        ) from exc
    if denominator_poly.is_zero:
        raise SourceOrMIDenominatorBlocker(
            {
                "status": DENOMINATOR_BLOCKER_STATUS,
                "denominator_role": "candidate_MI_Qi_d_canonical_denominator",
            }
        )
    if numerator_poly.is_zero:
        return {
            "numerator": [],
            "denominator": [{"power_d": 0, "coefficient": {"re": "1", "im": "0"}}],
            "numerator_degree_d": -1,
            "denominator_degree_d": 0,
        }
    numerator_terms = [
        {
            "power_d": int(monomial[0]),
            "coefficient": _sympy_gaussian_payload(coefficient),
        }
        for monomial, coefficient in numerator_poly.terms()
    ]
    denominator_terms = [
        {
            "power_d": int(monomial[0]),
            "coefficient": _sympy_gaussian_payload(coefficient),
        }
        for monomial, coefficient in denominator_poly.terms()
    ]
    return {
        "numerator": numerator_terms,
        "denominator": denominator_terms,
        "numerator_degree_d": int(numerator_poly.degree()),
        "denominator_degree_d": int(denominator_poly.degree()),
    }


def reduce_profiles_to_shifted_mi(
    completed_profiles: Sequence[Mapping[str, Any]],
    rows: Sequence[Mapping[str, Any]],
    masters: Sequence[str],
    specializations: Mapping[str, Sequence[Mapping[str, Any]]],
) -> list[dict[str, Any]]:
    """Contract nonzero source rows with the exact point-specific Q(d) reader."""

    if len(masters) != MASTER_COUNT:
        raise Phase3H3H4SourceMIStreamError("shifted master count changed")
    d = sp.Symbol("d")
    parsed_by_point: dict[tuple[int, str], sp.Expr] = {}
    output = []
    for profile in completed_profiles:
        record = profile["profile_record"]
        point_ordinal = record["point_ordinal"]
        sums: dict[str, list[sp.Expr]] = {master: [] for master in masters}
        source = profile["actual_source"]
        for source_ordinal in profile["nonzero_source_ordinals"]:
            row = rows[source_ordinal]
            source_weight = source[tuple(row["indices"])]
            gaussian = _sympy_gaussian(source_weight)
            for term in row["shifted_terms"]:
                master = term["target_master"]
                if master not in sums:
                    raise Phase3H3H4SourceMIStreamError(
                        "promoted row retained a foreign shifted master"
                    )
                input_text = term["coefficient"]["canonical_expression"]
                specialized = specializations[input_text][point_ordinal]
                key = (point_ordinal, specialized["canonical_expression"])
                qd = parsed_by_point.get(key)
                if qd is None:
                    qd = CanonicalRational.from_text(key[1]).as_expr()
                    if qd.free_symbols - {d}:
                        raise Phase3H3H4SourceMIStreamError(
                            "point reader result retained a kinematic symbol"
                        )
                    parsed_by_point[key] = qd
                sums[master].append(gaussian * qd)
        component_hashes = []
        nonzero_masters = []
        max_num_degree = -1
        max_den_degree = 0
        for master in masters:
            expression = sp.Add(*sums[master]) if sums[master] else sp.Integer(0)
            payload = _qi_d_rational_payload(expression)
            if payload["numerator"]:
                nonzero_masters.append(master)
            max_num_degree = max(max_num_degree, payload["numerator_degree_d"])
            max_den_degree = max(max_den_degree, payload["denominator_degree_d"])
            component_hashes.append(
                canonical_json_hash({"master": master, "coefficient": payload})
            )
        mi_core = {
            "profile_ordinal": record["profile_ordinal"],
            "point_ordinal": point_ordinal,
            "point_id": record["point_id"],
            "helicity_id": record["helicity_id"],
            "basis_id": "exact_shifted_scalar_5pt_v2",
            "coefficient_field": "Frac(Q(i)[d])",
            "dimension_symbol_preserved": "d",
            "source_count": SOURCE_COUNT,
            "source_nonzero_count": len(profile["nonzero_source_ordinals"]),
            "master_count": MASTER_COUNT,
            "nonzero_master_count": len(nonzero_masters),
            "nonzero_master_ids": nonzero_masters,
            "maximum_numerator_degree_d": max_num_degree,
            "maximum_denominator_degree_d": max_den_degree,
            "ordered_master_component_sha256s_sha256": canonical_json_hash(
                component_hashes
            ),
            "profile_source_root_sha256": profile["profile_source_root_sha256"],
            "MI_evaluated": False,
            "external_target_read": False,
        }
        output.append(
            {**mi_core, "profile_MI_root_sha256": canonical_json_hash(mi_core)}
        )
    return output


def _sha256_file(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _exact_keys(value: Any, expected: Sequence[str], label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or set(value) != set(expected):
        raise Phase3H3H4SourceMIStreamError(f"{label} keys changed")
    return value


def _scientific_spec_view(spec: Mapping[str, Any]) -> dict[str, Any]:
    view = json.loads(canonical_json_bytes(dict(spec)).decode("utf-8"))
    pins = dict(view["source_pins"])
    view["source_pins"] = {
        key: value for key, value in pins.items() if not key.endswith("_sha256")
    }
    view["status"] = "NO_STORE_REGISTRATION_STATE_EXCLUDED"
    view.pop("registration", None)
    boundary = dict(view["claim_boundary"])
    boundary["status"] = "NO_STORE_REGISTRATION_STATE_EXCLUDED"
    boundary.pop("registered_no_store_proof", None)
    view["claim_boundary"] = boundary
    execution = dict(view["execution"])
    execution.pop("default_source_workers", None)
    execution.pop("default_reader_workers", None)
    view["execution"] = execution
    return view


def _validate_spec(spec: Mapping[str, Any]) -> None:
    _exact_keys(
        spec,
        (
            "schema_version",
            "stage_id",
            "status",
            "scope",
            "source_pins",
            "registered_predecessor",
            "execution",
            "exact_arithmetic",
            "source_spin_profile",
            "no_store_contract",
            "registration",
            "claim_boundary",
        ),
        "StageSpec",
    )
    if (
        spec.get("schema_version") != 1
        or spec.get("stage_id") != STAGE_ID
        or spec.get("status") not in {DRAFT_STATUS, REGISTERED_STATUS}
        or spec.get("scope")
        != "answer_blind_complete_31_graph_H3_H4_source_522_zero_fill_and_symbolic_MI_reduction"
    ):
        raise Phase3H3H4SourceMIStreamError("StageSpec identity/status/scope changed")
    pins = _exact_keys(
        spec["source_pins"],
        (
            "module_path",
            "module_sha256",
            "script_path",
            "script_sha256",
            "test_path",
            "test_sha256",
            "documentation_path",
            "documentation_sha256",
            "predecessor_spec_path",
            "predecessor_spec_sha256",
            "predecessor_module_path",
            "predecessor_module_sha256",
            "immutable_source_core_path",
            "immutable_source_core_sha256",
            "artifact_dag_path",
            "artifact_dag_sha256",
            "canonical_parser_path",
            "canonical_parser_sha256",
            "graph_registry_module_path",
            "graph_registry_module_sha256",
            "graph_registry_spec_path",
            "graph_registry_spec_sha256",
            "conventions_spec_path",
            "conventions_spec_sha256",
            "numeric_family_module_path",
            "numeric_family_module_sha256",
            "integrand_bridge_module_path",
            "integrand_bridge_module_sha256",
            "integrand_polynomial_module_path",
            "integrand_polynomial_module_sha256",
            "graph_assembly_path",
            "graph_assembly_file_sha256",
            "graph_assembly_content_hash",
            "forbidden_direct_imports",
        ),
        "source pins",
    )
    expected_paths = {
        "module_path": "src/autobcj_minireplay/phase3_h3_h4_complete_source_mi_stream.py",
        "script_path": "scripts/build_phase3_h3_h4_complete_source_mi_stream.py",
        "test_path": "tests/test_phase3_h3_h4_complete_source_mi_stream.py",
        "documentation_path": "docs/PHASE3_H3_H4_COMPLETE_SOURCE_MI_STREAM.md",
        "predecessor_spec_path": "specs/phase3_h3_h4_frozen_profile_adapter_522_reader_5pt.yaml",
        "predecessor_module_path": "src/autobcj_minireplay/phase3_h3_h4_frozen_profile_adapter_522_reader.py",
        "immutable_source_core_path": "src/autobcj_minireplay/phase3_h1_h2_current_formula_streaming.py",
        "artifact_dag_path": "src/autobcj_minireplay/artifact_dag.py",
        "canonical_parser_path": "src/autobcj_minireplay/symbolic_dynamic_kira_reduction.py",
        "graph_registry_module_path": "src/autobcj_minireplay/graph_color_registry.py",
        "graph_registry_spec_path": "specs/graph_color_registry_5pt.yaml",
        "conventions_spec_path": "specs/conventions_5pt.yaml",
        "numeric_family_module_path": "src/autobcj_minireplay/amplitude_profile_integrand_family.py",
        "integrand_bridge_module_path": "src/autobcj_minireplay/integrand_reduction_bridge.py",
        "integrand_polynomial_module_path": "src/autobcj_minireplay/integrand_polynomial.py",
        "graph_assembly_path": "artifacts/graph-color-assembly/graph_color_assembly_certificate.json",
    }
    if any(pins.get(key) != value for key, value in expected_paths.items()):
        raise Phase3H3H4SourceMIStreamError("source path registry changed")
    forbidden = pins.get("forbidden_direct_imports")
    if forbidden != [
        "autobcj_minireplay.bdk_adjacent_mhv_target",
        "autobcj_minireplay.bdk_nonadjacent_mhv_target",
        "autobcj_minireplay.phase3_h1_h2_bdk_chart_target",
        "autobcj_minireplay.scalar_integrals",
    ]:
        raise Phase3H3H4SourceMIStreamError("forbidden direct import registry changed")
    for path_key, hash_key in (
        ("module_path", "module_sha256"),
        ("script_path", "script_sha256"),
        ("test_path", "test_sha256"),
        ("documentation_path", "documentation_sha256"),
        ("predecessor_spec_path", "predecessor_spec_sha256"),
        ("predecessor_module_path", "predecessor_module_sha256"),
        ("immutable_source_core_path", "immutable_source_core_sha256"),
        ("artifact_dag_path", "artifact_dag_sha256"),
        ("canonical_parser_path", "canonical_parser_sha256"),
        ("graph_registry_module_path", "graph_registry_module_sha256"),
        ("graph_registry_spec_path", "graph_registry_spec_sha256"),
        ("conventions_spec_path", "conventions_spec_sha256"),
        ("numeric_family_module_path", "numeric_family_module_sha256"),
        ("integrand_bridge_module_path", "integrand_bridge_module_sha256"),
        ("integrand_polynomial_module_path", "integrand_polynomial_module_sha256"),
        ("graph_assembly_path", "graph_assembly_file_sha256"),
    ):
        path = ROOT / pins[path_key]
        if not path.is_file() or _sha256_file(path) != pins[hash_key]:
            raise Phase3H3H4SourceMIStreamError(f"pinned file changed: {pins[path_key]}")
    assembly = read_artifact(ROOT / pins["graph_assembly_path"])
    if assembly.get("content_hash") != pins["graph_assembly_content_hash"]:
        raise Phase3H3H4SourceMIStreamError("graph assembly content hash changed")

    registered = _exact_keys(
        spec["registered_predecessor"],
        (
            "stage_id",
            "registered_status",
            "adapter_proof_root_sha256",
            "reader_proof_root_sha256",
            "no_store_proof_root_sha256",
            "live_no_store_invocation_required",
            "old_472_reader_forbidden",
        ),
        "registered predecessor",
    )
    if registered != {
        "stage_id": predecessor.STAGE_ID,
        "registered_status": predecessor.REGISTERED_STATUS,
        "adapter_proof_root_sha256": "cec43076326c686b3a84afd7f83ea741ed95fd79364c0f219ab52a8252e411f7",
        "reader_proof_root_sha256": "84a389d2c7dd6f1b0fc79cd29047bf4705e5ed518f4929f21e5494ec87fbc436",
        "no_store_proof_root_sha256": "68291d797fba79112ce1b660139a15cb02a324ccc12ef89b66748f47caa02d30",
        "live_no_store_invocation_required": True,
        "old_472_reader_forbidden": True,
    }:
        raise Phase3H3H4SourceMIStreamError("registered predecessor roots changed")
    execution = _exact_keys(
        spec["execution"],
        (
            "point_count",
            "profile_count",
            "regular_graph_count_per_profile",
            "formal_source_count",
            "shifted_master_count",
            "default_source_workers",
            "default_reader_workers",
            "master_polynomial_cache_entries",
            "actual_support_before_formal_lookup",
            "explicit_zero_fill_in_formal_order",
            "promoted_outside_50_zero_assumption_forbidden",
        ),
        "execution",
    )
    if (
        execution.get("point_count") != POINT_COUNT
        or execution.get("profile_count") != PROFILE_COUNT
        or execution.get("regular_graph_count_per_profile") != GRAPH_COUNT
        or execution.get("formal_source_count") != SOURCE_COUNT
        or execution.get("shifted_master_count") != MASTER_COUNT
        or type(execution.get("default_source_workers")) is not int
        or not 1 <= execution["default_source_workers"] <= PROFILE_COUNT
        or type(execution.get("default_reader_workers")) is not int
        or not 1 <= execution["default_reader_workers"] <= 32
        or type(execution.get("master_polynomial_cache_entries")) is not int
        or not 1 <= execution["master_polynomial_cache_entries"] <= 256
        or execution.get("actual_support_before_formal_lookup") is not True
        or execution.get("explicit_zero_fill_in_formal_order") is not True
        or execution.get("promoted_outside_50_zero_assumption_forbidden") is not True
    ):
        raise Phase3H3H4SourceMIStreamError("execution contract changed")
    arithmetic = _exact_keys(
        spec["exact_arithmetic"],
        (
            "complex_point_field",
            "physical_point_field",
            "loop_polynomial_ring",
            "reader_field",
            "candidate_MI_field",
            "dimension_symbol",
            "floating_point_used",
        ),
        "exact arithmetic",
    )
    if arithmetic != {
        "complex_point_field": "Q",
        "physical_point_field": "Q(i)",
        "loop_polynomial_ring": "Q(i)[Y1,Y2,Y3,Y4,Y5]",
        "reader_field": "Frac(Q[d])",
        "candidate_MI_field": "Frac(Q(i)[d])",
        "dimension_symbol": "d",
        "floating_point_used": False,
    }:
        raise Phase3H3H4SourceMIStreamError("exact arithmetic contract changed")
    spin_profile = _exact_keys(
        spec["source_spin_profile"],
        (
            "state_count_symbol",
            "state_count_value",
            "D_spin",
            "source_scheme",
            "FDH_only",
            "HV_source_not_computed",
            "affine_u_source_not_computed",
            "loop_dimension_symbol",
            "loop_dimension_preserved",
            "complete_scheme_pipeline_claim",
        ),
        "source spin profile",
    )
    if spin_profile != {
        "state_count_symbol": "u=D_spin-2",
        "state_count_value": 2,
        "D_spin": 4,
        "source_scheme": "FDH",
        "FDH_only": True,
        "HV_source_not_computed": True,
        "affine_u_source_not_computed": True,
        "loop_dimension_symbol": "d",
        "loop_dimension_preserved": True,
        "complete_scheme_pipeline_claim": False,
    }:
        raise Phase3H3H4SourceMIStreamError("source spin profile changed")
    no_store = _exact_keys(
        spec["no_store_contract"],
        (
            "proof_status",
            "support_blocker_status",
            "denominator_blocker_status",
            "persistent_artifact_count",
            "external_target_read",
            "master_integrals_evaluated",
            "external_field_expansion",
            "formal_CAS_written",
            "old_472_table_read",
            "H1_H2_engine_modified",
        ),
        "no-store contract",
    )
    expected_false = {
        "external_target_read",
        "master_integrals_evaluated",
        "external_field_expansion",
        "formal_CAS_written",
        "old_472_table_read",
        "H1_H2_engine_modified",
    }
    if (
        no_store.get("proof_status") != PROOF_STATUS
        or no_store.get("support_blocker_status") != SUPPORT_BLOCKER_STATUS
        or no_store.get("denominator_blocker_status") != DENOMINATOR_BLOCKER_STATUS
        or no_store.get("persistent_artifact_count") != 0
        or any(no_store.get(key) is not False for key in expected_false)
    ):
        raise Phase3H3H4SourceMIStreamError("no-store boundary changed")
    registration = _exact_keys(
        spec["registration"],
        (
            "registration_state",
            "no_store_registration_authorized",
            "ordered_profile_source_roots_sha256",
            "ordered_profile_MI_roots_sha256",
            "independent_finite_field_crosscheck_root_sha256",
            "input_snapshots_sha256",
            "registered_total_root_sha256",
            "formal_promotion_authorized",
            "formal_artifact_root",
        ),
        "registration",
    )
    draft_registration = {
        "registration_state": "UNREGISTERED",
        "no_store_registration_authorized": False,
        "ordered_profile_source_roots_sha256": "UNAUTHORIZED",
        "ordered_profile_MI_roots_sha256": "UNAUTHORIZED",
        "independent_finite_field_crosscheck_root_sha256": "UNAUTHORIZED",
        "input_snapshots_sha256": "UNAUTHORIZED",
        "registered_total_root_sha256": "UNAUTHORIZED",
        "formal_promotion_authorized": False,
        "formal_artifact_root": "FORBIDDEN_UNREGISTERED",
    }
    registered_registration = {
        "registration_state": "REGISTERED_NO_STORE",
        "no_store_registration_authorized": True,
        "ordered_profile_source_roots_sha256": "1bee3330fe8f778e1bd92da58398de6b6010a77d7cee266689945db4062b6467",
        "ordered_profile_MI_roots_sha256": "33c223eb3cc6e58da381e802e4c3e7bb0d2397b7ee60adda322640d6883baef9",
        "independent_finite_field_crosscheck_root_sha256": "58f5f0789d5cc7f37554f58e6daa0fec5b345eda7f2d4fcdfcb95bcd69efb557",
        "input_snapshots_sha256": "8b7771ef25dae5aad32fd5b768b3312019b970af8b8b7ab2683f72bb65d554a1",
        "registered_total_root_sha256": "fbd4c526dcc58ae42f54e068dbd86eb85328d0708099cf014e50bedac4e4f378",
        "formal_promotion_authorized": False,
        "formal_artifact_root": "FORBIDDEN_REGISTERED_NO_STORE",
    }
    if dict(registration) not in (draft_registration, registered_registration):
        raise Phase3H3H4SourceMIStreamError("registration boundary changed")
    if (spec["status"] == REGISTERED_STATUS) != (
        dict(registration) == registered_registration
    ):
        raise Phase3H3H4SourceMIStreamError("status/registration state mismatch")
    boundary = _exact_keys(
        spec["claim_boundary"],
        (
            "status",
            "registered_no_store_proof",
            "complete_31_graph_522_source_stream_implemented",
            "candidate_MI_vector_computed_symbolically",
            "candidate_MI_vector_formally_frozen",
            "master_integrals_evaluated",
            "amplitude_assembled",
            "residue_or_spurious_gate_executed",
            "external_target_read",
            "formal_CAS_written",
        ),
        "claim boundary",
    )
    if (
        boundary.get("status") != spec["status"]
        or boundary.get("registered_no_store_proof")
        != (spec["status"] == REGISTERED_STATUS)
        or boundary.get("complete_31_graph_522_source_stream_implemented") is not True
        or boundary.get("candidate_MI_vector_computed_symbolically") is not True
        or any(
            boundary.get(key) is not False
            for key in (
                "candidate_MI_vector_formally_frozen",
                "master_integrals_evaluated",
                "amplitude_assembled",
                "residue_or_spurious_gate_executed",
                "external_target_read",
                "formal_CAS_written",
            )
        )
    ):
        raise Phase3H3H4SourceMIStreamError("claim boundary changed")


def load_spec(spec_path: Path = DEFAULT_SPEC_PATH) -> tuple[dict[str, Any], str, str]:
    path = spec_path.resolve(strict=True)
    raw = path.read_bytes()
    try:
        spec = yaml.safe_load(raw)
    except yaml.YAMLError as exc:
        raise Phase3H3H4SourceMIStreamError("invalid source/MI stream YAML") from exc
    _validate_spec(spec)
    return (
        dict(spec),
        sha256(raw).hexdigest(),
        canonical_json_hash(_scientific_spec_view(spec)),
    )


def _snapshot_entries(spec: Mapping[str, Any], predecessor_run: Mapping[str, Any]) -> list[dict[str, Any]]:
    entries = [dict(record) for record in predecessor_run["input_snapshots"]]
    pins = spec["source_pins"]
    additions = [
        ("graph_assembly", pins["graph_assembly_path"], pins["graph_assembly_file_sha256"]),
        ("graph_registry_module", pins["graph_registry_module_path"], pins["graph_registry_module_sha256"]),
        ("graph_registry_spec", pins["graph_registry_spec_path"], pins["graph_registry_spec_sha256"]),
        ("conventions_spec", pins["conventions_spec_path"], pins["conventions_spec_sha256"]),
        ("numeric_family_module", pins["numeric_family_module_path"], pins["numeric_family_module_sha256"]),
        ("integrand_bridge_module", pins["integrand_bridge_module_path"], pins["integrand_bridge_module_sha256"]),
        ("integrand_polynomial_module", pins["integrand_polynomial_module_path"], pins["integrand_polynomial_module_sha256"]),
    ]
    known = {record["path"] for record in entries}
    for role, path_text, expected in additions:
        if path_text in known:
            continue
        path = ROOT / path_text
        stat = path.stat()
        entries.append(
            {
                "role": role,
                "path": path_text,
                "expected_content_hash": expected,
                "size_bytes": stat.st_size,
                "mtime_ns": stat.st_mtime_ns,
            }
        )
    return [
        {**record, "file_sha256": _sha256_file(ROOT / record["path"])}
        for record in entries
    ]


def _resnapshot(entries: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    output = []
    for record in entries:
        path = ROOT / record["path"]
        stat = path.stat()
        output.append(
            {
                **dict(record),
                "size_bytes": stat.st_size,
                "mtime_ns": stat.st_mtime_ns,
                "file_sha256": _sha256_file(path),
            }
        )
    return output


def _blocker_result(
    *,
    scientific_hash: str,
    raw_hash: str,
    predecessor_run: Mapping[str, Any],
    blocker: Mapping[str, Any],
    snapshots: Sequence[Mapping[str, Any]],
    performance: Mapping[str, Any],
) -> dict[str, Any]:
    after = _resnapshot(snapshots)
    if list(snapshots) != after:
        raise Phase3H3H4SourceMIStreamError(
            "no-store input content hash or metadata changed before blocker"
        )
    core = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": blocker["status"],
        "stage_spec_scientific_sha256": scientific_hash,
        "predecessor_no_store_proof_root_sha256": predecessor_run[
            "no_store_proof_root_sha256"
        ],
        "blocker_root_sha256": blocker.get("support_blocker_root_sha256")
        or canonical_json_hash(blocker),
        "input_snapshots_sha256": canonical_json_hash(snapshots),
        "input_content_hashes_recomputed_at_end": True,
        "persistent_artifact_count": 0,
        "external_target_read": False,
        "MI_evaluated": False,
        "formal_CAS_written": False,
    }
    return {
        "ok": False,
        **core,
        "stage_spec_raw_sha256": raw_hash,
        "no_store_blocker_root_sha256": canonical_json_hash(core),
        "blocker": dict(blocker),
        "performance": dict(performance),
    }


def run_phase3_h3_h4_complete_source_mi_stream_no_store(
    spec_path: Path = DEFAULT_SPEC_PATH,
    *,
    source_workers: int | None = None,
    reader_workers: int | None = None,
    cache_entries: int | None = None,
) -> dict[str, Any]:
    """Execute the complete blind stream and return only proof commitments."""

    spec, raw_hash, scientific_hash = load_spec(spec_path)
    execution = spec["execution"]
    active_source_workers = (
        execution["default_source_workers"] if source_workers is None else source_workers
    )
    active_reader_workers = (
        execution["default_reader_workers"] if reader_workers is None else reader_workers
    )
    active_cache_entries = (
        execution["master_polynomial_cache_entries"]
        if cache_entries is None
        else cache_entries
    )
    started_wall = perf_counter()
    started_cpu = process_time()

    # Required live replay of the already registered adapter/reader capability.
    predecessor_run = predecessor.run_phase3_h3_h4_frozen_profile_522_reader_no_store(
        ROOT / spec["source_pins"]["predecessor_spec_path"],
        workers=active_reader_workers,
    )
    registered = spec["registered_predecessor"]
    if (
        predecessor_run.get("ok") is not True
        or predecessor_run.get("status") != predecessor.PROOF_STATUS
        or predecessor_run.get("adapter_proof_root_sha256")
        != registered["adapter_proof_root_sha256"]
        or predecessor_run.get("reader_proof_root_sha256")
        != registered["reader_proof_root_sha256"]
        or predecessor_run.get("no_store_proof_root_sha256")
        != registered["no_store_proof_root_sha256"]
    ):
        raise Phase3H3H4SourceMIStreamError(
            "registered adapter/reader live no-store roots changed"
        )
    snapshots = _snapshot_entries(spec, predecessor_run)
    predecessor_spec, _pre_raw, _pre_scientific = predecessor.load_spec(
        ROOT / spec["source_pins"]["predecessor_spec_path"]
    )
    adapter = predecessor_run["adapter_proof"]
    spinors = materialize_frozen_spinor_payloads(predecessor_spec, adapter)
    table, table_view = predecessor._read_promoted_table(predecessor_spec)
    rows = table_view["rows"]
    masters = table_view["masters"]

    try:
        profile_actual = compute_all_profile_sources(
            adapter,
            spinors,
            workers=active_source_workers,
            cache_entries=active_cache_entries,
        )
    except SourceOrMIDenominatorBlocker as exc:
        performance = {
            "source_worker_count": active_source_workers,
            "reader_worker_count": active_reader_workers,
            "wall_seconds": round(perf_counter() - started_wall, 6),
        }
        return _blocker_result(
            scientific_hash=scientific_hash,
            raw_hash=raw_hash,
            predecessor_run=predecessor_run,
            blocker=exc.evidence,
            snapshots=snapshots,
            performance=performance,
        )
    finite_field_crosscheck = crosscheck_frozen_q_full_source_mod_prime(
        profile_actual[0], spinors[0]["spinors"]
    )
    completed, support_blocker = complete_sources_in_formal_522_order(
        profile_actual, rows
    )
    if support_blocker is not None:
        performance = {
            "source_worker_count": active_source_workers,
            "reader_worker_count": active_reader_workers,
            "wall_seconds": round(perf_counter() - started_wall, 6),
        }
        return _blocker_result(
            scientific_hash=scientific_hash,
            raw_hash=raw_hash,
            predecessor_run=predecessor_run,
            blocker=support_blocker,
            snapshots=snapshots,
            performance=performance,
        )
    specializations, denominator_blocker, selected_expression_count = (
        specialize_needed_qd_components(
            rows,
            completed,
            adapter,
            workers=active_reader_workers,
        )
    )
    if denominator_blocker is not None:
        blocker = {
            "status": DENOMINATOR_BLOCKER_STATUS,
            "denominator_role": "selected_promoted_522_Qd_reader",
            "predecessor_denominator_evidence": denominator_blocker,
        }
        performance = {
            "source_worker_count": active_source_workers,
            "reader_worker_count": active_reader_workers,
            "wall_seconds": round(perf_counter() - started_wall, 6),
        }
        return _blocker_result(
            scientific_hash=scientific_hash,
            raw_hash=raw_hash,
            predecessor_run=predecessor_run,
            blocker=blocker,
            snapshots=snapshots,
            performance=performance,
        )
    try:
        mi_profiles = reduce_profiles_to_shifted_mi(
            completed, rows, masters, specializations
        )
    except SourceOrMIDenominatorBlocker as exc:
        performance = {
            "source_worker_count": active_source_workers,
            "reader_worker_count": active_reader_workers,
            "wall_seconds": round(perf_counter() - started_wall, 6),
        }
        return _blocker_result(
            scientific_hash=scientific_hash,
            raw_hash=raw_hash,
            predecessor_run=predecessor_run,
            blocker=exc.evidence,
            snapshots=snapshots,
            performance=performance,
        )
    after = _resnapshot(snapshots)
    if list(snapshots) != after:
        raise Phase3H3H4SourceMIStreamError("no-store input metadata changed")

    source_summaries = [
        {
            **profile["source_summary"],
            "profile_source_root_sha256": profile["profile_source_root_sha256"],
            "profile_graph_wall_seconds": profile["wall_seconds"],
            "profile_process_maxrss_kib": profile["process_maxrss_kib"],
        }
        for profile in completed
    ]
    total_graph_count = sum(
        summary["regular_graph_count"] for summary in source_summaries
    )
    total_actual_support_count = sum(
        summary["actual_support_count"] for summary in source_summaries
    )
    total_explicit_zero_fill_count = sum(
        summary["explicit_zero_fill_count"] for summary in source_summaries
    )
    total_promoted_nonzero_count = sum(
        summary["promoted_outside_50_nonzero_count"] for summary in source_summaries
    )
    proof_core = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": PROOF_STATUS,
        "stage_spec_scientific_sha256": scientific_hash,
        "predecessor_adapter_proof_root_sha256": predecessor_run[
            "adapter_proof_root_sha256"
        ],
        "predecessor_reader_proof_root_sha256": predecessor_run[
            "reader_proof_root_sha256"
        ],
        "predecessor_no_store_proof_root_sha256": predecessor_run[
            "no_store_proof_root_sha256"
        ],
        "predecessor_live_no_store_invoked": True,
        "source_spin_profile": dict(spec["source_spin_profile"]),
        "independent_finite_field_crosscheck_root_sha256": finite_field_crosscheck[
            "finite_field_crosscheck_root_sha256"
        ],
        "independent_finite_field_crosscheck_profile_ordinal": finite_field_crosscheck[
            "profile_ordinal"
        ],
        "independent_finite_field_crosscheck_regular_graph_count": finite_field_crosscheck[
            "regular_graph_count_independent_finite_field"
        ],
        "independent_finite_field_crosscheck_residual_nonzero_count": 0,
        "point_count": POINT_COUNT,
        "profile_count": PROFILE_COUNT,
        "regular_graph_count_per_profile": GRAPH_COUNT,
        "total_regular_graph_count": total_graph_count,
        "formal_source_count_per_profile": SOURCE_COUNT,
        "total_dense_source_component_count": PROFILE_COUNT * SOURCE_COUNT,
        "total_actual_support_count": total_actual_support_count,
        "total_explicit_zero_fill_count": total_explicit_zero_fill_count,
        "total_outside_522_support_count": 0,
        "total_promoted_outside_50_nonzero_count": total_promoted_nonzero_count,
        "promoted_outside_50_zero_assumption_used": False,
        "all_actual_support_formed_before_formal_lookup": True,
        "all_522_vectors_explicitly_zero_filled_in_formal_order": True,
        "selected_Qd_expression_specialization_count": selected_expression_count,
        "shifted_master_count_per_profile": MASTER_COUNT,
        "ordered_profile_source_roots_sha256": canonical_json_hash(
            [profile["profile_source_root_sha256"] for profile in completed]
        ),
        "ordered_profile_MI_roots_sha256": canonical_json_hash(
            [profile["profile_MI_root_sha256"] for profile in mi_profiles]
        ),
        "input_snapshot_record_count": len(snapshots),
        "input_snapshots_sha256": canonical_json_hash(snapshots),
        "input_snapshots_unchanged": True,
        "input_content_hashes_recomputed_at_end": True,
        "coefficient_domain_source": "Q(i)",
        "coefficient_domain_MI": "Frac(Q(i)[d])",
        "dimension_symbol_preserved": "d",
        "old_472_table_read": False,
        "H1_H2_engine_modified": False,
        "external_target_read": False,
        "target_or_MI_numerical_value_read": False,
        "MI_evaluated": False,
        "external_field_expansion": False,
        "complete_scheme_pipeline_claim": False,
        "HV_source_not_computed": True,
        "affine_u_source_not_computed": True,
        "residual_or_spurious_gate_executed": False,
        "formal_CAS_written": False,
        "persistent_artifact_count": 0,
        "registration_state_excluded_from_root": True,
    }
    total_root = canonical_json_hash(proof_core)
    if spec["status"] == REGISTERED_STATUS:
        registered_roots = spec["registration"]
        live_roots = {
            "ordered_profile_source_roots_sha256": proof_core[
                "ordered_profile_source_roots_sha256"
            ],
            "ordered_profile_MI_roots_sha256": proof_core[
                "ordered_profile_MI_roots_sha256"
            ],
            "independent_finite_field_crosscheck_root_sha256": proof_core[
                "independent_finite_field_crosscheck_root_sha256"
            ],
            "input_snapshots_sha256": proof_core["input_snapshots_sha256"],
            "registered_total_root_sha256": total_root,
        }
        if any(registered_roots.get(key) != value for key, value in live_roots.items()):
            raise Phase3H3H4SourceMIStreamError(
                "registered no-store root differs from live proof"
            )
    performance = {
        "source_worker_count": active_source_workers,
        "reader_worker_count": active_reader_workers,
        "master_polynomial_cache_entries": active_cache_entries,
        "wall_seconds": round(perf_counter() - started_wall, 6),
        "parent_process_cpu_seconds": round(process_time() - started_cpu, 6),
        "parent_process_maxrss_kib": resource.getrusage(
            resource.RUSAGE_SELF
        ).ru_maxrss,
        "predecessor_wall_seconds": predecessor_run["performance"]["wall_seconds"],
    }
    return {
        "ok": True,
        **proof_core,
        "stage_spec_raw_sha256": raw_hash,
        "registration_state": spec["registration"]["registration_state"],
        "registered_no_store_proof": spec["claim_boundary"][
            "registered_no_store_proof"
        ],
        "no_store_total_root_sha256": total_root,
        "profile_source_summaries": source_summaries,
        "profile_MI_summaries": mi_profiles,
        "independent_finite_field_crosscheck": finite_field_crosscheck,
        "performance": performance,
    }


__all__ = [
    "DEFAULT_SPEC_PATH",
    "DENOMINATOR_BLOCKER_STATUS",
    "DRAFT_STATUS",
    "GaussianRational",
    "PROOF_STATUS",
    "REGISTERED_STATUS",
    "Phase3H3H4SourceMIStreamError",
    "SUPPORT_BLOCKER_STATUS",
    "SparseYPolynomial",
    "build_fixed_profile_context",
    "complete_sources_in_formal_522_order",
    "compute_profile_actual_source",
    "crosscheck_frozen_q_full_source_mod_prime",
    "load_spec",
    "materialize_frozen_spinor_payloads",
    "reduce_profiles_to_shifted_mi",
    "run_phase3_h3_h4_complete_source_mi_stream_no_store",
]
