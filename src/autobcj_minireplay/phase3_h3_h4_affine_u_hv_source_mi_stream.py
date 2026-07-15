"""Registrable blind affine-u and HV successor for the H3/H4 source/MI layer.

This module deliberately does not alter the frozen H1/H2 source core or the
FDH-only complete-source stage.  It copies the small state-count-sensitive
transcription boundary and parameterizes exactly three places:

* ``Tr(1)=u`` in every C word;
* the 64 Q columns are proportional to ``u``;
* the two B5 double-contact columns are proportional to ``u``.

All other graph construction, routing, determinant clearing, polarization,
tree, color, symmetry, and source normalization is reused.  Endpoint streams
at u=0 and u=1 define the exact affine source.  The u=2 interpolation must
reproduce the frozen FDH source commitments, while u=3 is held out and checked
against the independent finite-field worker.  Substitution u=d-2 gives the HV
candidate source and symbolic MI coefficients over Q(i)(d).  No MI is
evaluated and no target or formal writer is available here.
"""
from __future__ import annotations

from collections import OrderedDict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
import json
from multiprocessing import get_context
from pathlib import Path
import resource
from time import perf_counter, process_time
from typing import Any, Mapping, Sequence

import sympy as sp
import yaml

from .artifact_dag import canonical_json_bytes, canonical_json_hash, read_artifact
from . import phase3_h1_h2_current_formula_streaming as source_core
from . import phase3_h3_h4_complete_source_mi_stream as fdh
from . import phase3_h3_h4_frozen_profile_adapter_522_reader as reader
from .symbolic_dynamic_kira_reduction import CanonicalRational


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/phase3_h3_h4_affine_u_hv_source_mi_stream_5pt.yaml"
STAGE_ID = "5pt-phase3-h3-h4-affine-u-hv-source-mi-stream-v1"
DRAFT_STATUS = "DRAFT_NO_STORE_PROOF_UNREGISTERED"
REGISTERED_STATUS = (
    "PHASE3_H3_H4_AFFINE_U_HV_SOURCE_MI_STREAM_NO_STORE_REGISTERED"
)
PROOF_STATUS = "PHASE3_H3_H4_AFFINE_U_HV_SOURCE_MI_NO_STORE_VERIFIED"
PREDECESSOR_BLOCKER_STATUS = "PHASE3_H3_H4_FDH_SOURCE_MI_PREDECESSOR_NOT_REGISTERED_BLOCKER"
SUPPORT_BLOCKER_STATUS = "PHASE3_H3_H4_AFFINE_U_SUPPORT_OUTSIDE_522_BLOCKER"
DENOMINATOR_BLOCKER_STATUS = "PHASE3_H3_H4_AFFINE_U_HV_DENOMINATOR_BLOCKER"
ENDPOINTS = (0, 1)
FDH_STATE_COUNT = 2
HOLDOUT_STATE_COUNT = 3
PROFILE_COUNT = 24


class Phase3H3H4AffineUHVError(RuntimeError):
    """Raised when an affine-u identity or pinned boundary changes."""


def _trace_f_word_u(
    state_count: int,
    positions: Sequence[int],
    momenta: Sequence[Sequence[fdh.SparseYPolynomial]],
    polarizations: Sequence[Sequence[fdh.SparseYPolynomial]],
    *,
    zero: fdh.SparseYPolynomial,
    one: fdh.SparseYPolynomial,
) -> fdh.SparseYPolynomial:
    if not positions:
        return state_count * one
    return source_core._trace_f_word(
        positions, momenta, polarizations, zero=zero, one=one
    )


def _C_polynomial_u(
    state_count: int,
    profile: source_core.SymbolicProfileContext,
    positions: Sequence[int],
    momenta: Sequence[Sequence[fdh.SparseYPolynomial]],
    polarizations: Sequence[Sequence[fdh.SparseYPolynomial]],
    loop_shifts: Sequence[Sequence[fdh.SparseYPolynomial]],
    *,
    orientation: int,
) -> source_core.DetPowerPolynomial:
    scalars = {
        position: profile.route_dot(
            polarizations[position], loop_shifts[position], orientation=orientation
        )
        for position in positions
    }
    total = source_core.DetPowerPolynomial.zero(profile.determinant)
    for mask in range(1 << len(positions)):
        field_positions = tuple(
            position
            for bit, position in enumerate(positions)
            if (mask >> bit) & 1
        )
        trace = _trace_f_word_u(
            state_count,
            field_positions,
            momenta,
            polarizations,
            zero=profile.zero,
            one=profile.one,
        )
        term = source_core.DetPowerPolynomial.from_poly(trace, profile.determinant)
        for bit, position in enumerate(positions):
            if not ((mask >> bit) & 1):
                term = term * (-scalars[position])
        total = total + term
    return total


def _master_columns_u(
    state_count: int,
    profile: source_core.SymbolicProfileContext,
    word: Sequence[int],
    loop_map: tuple[int, tuple[int, int, int, int, int]],
    required_columns: set[str],
) -> dict[str, source_core.DetPowerPolynomial]:
    """State-count parameterization of the frozen source-core transcription."""

    orientation, shifts = loop_map
    momenta = tuple(profile.momenta[label - 1] for label in word)
    polarizations = tuple(profile.polarizations[label - 1] for label in word)
    running = profile.shift_vector(shifts)
    loop_shifts = []
    for momentum in momenta:
        loop_shifts.append(running)
        running = tuple(source_core._vadd(running, momentum))
    zero = source_core.DetPowerPolynomial.zero(profile.determinant)
    values = {name: zero for name in required_columns}
    if "B1_C12345" in values:
        values["B1_C12345"] = _C_polynomial_u(
            state_count,
            profile,
            (0, 1, 2, 3, 4),
            momenta,
            polarizations,
            loop_shifts,
            orientation=orientation,
        )
    for cyclic_shift in range(5):
        k = source_core._rotate(momenta, cyclic_shift)
        e = source_core._rotate(polarizations, cyclic_shift)
        routed = source_core._rotate(loop_shifts, cyclic_shift)
        e23 = source_core._dot(e[1], e[2], profile.zero)
        e45 = source_core._dot(e[3], e[4], profile.zero)
        y3 = profile.route_square(routed[2], orientation=orientation)
        y5 = profile.route_square(routed[4], orientation=orientation)
        single_contact = e45 * y5
        double_contact = e23 * e45 * y3 * y5

        name = "B4_C123_contact"
        if name in values:
            values[name] = values[name] + _C_polynomial_u(
                state_count,
                profile,
                (0, 1, 2),
                k,
                e,
                routed,
                orientation=orientation,
            ).scale(single_contact)
        q45 = tuple((k[4][component] - k[3][component]) / 2 for component in range(4))
        f12 = _trace_f_word_u(
            state_count, (0, 1), k, e, zero=profile.zero, one=profile.one
        )
        f23 = _trace_f_word_u(
            state_count, (1, 2), k, e, zero=profile.zero, one=profile.one
        )
        f13 = _trace_f_word_u(
            state_count, (0, 2), k, e, zero=profile.zero, one=profile.one
        )
        primitive_f = (
            ("B6_F12_q45e3_contact", f12 * source_core._dot(q45, e[2], profile.zero)),
            ("B6_F23_q45e1_contact", f23 * source_core._dot(q45, e[0], profile.zero)),
            ("B6_F13_q45e2_contact", f13 * source_core._dot(q45, e[1], profile.zero)),
        )
        for name, primitive in primitive_f:
            if name in values:
                values[name] = values[name] + source_core.DetPowerPolynomial.from_poly(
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
        for monomial, name in zip(
            source_core.PHYSICAL_Q_MONOMIALS, source_core.Q_COLUMN_NAMES
        ):
            if name not in values:
                continue
            first, second, third = monomial
            values[name] = values[name] + (
                a_dots[first - 1] * b_dots[second - 1] * c_dots[third - 1]
            ).scale(state_count * single_contact)

        name = "B4_C1_double_contact"
        if name in values:
            values[name] = values[name] + _C_polynomial_u(
                state_count,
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
                values[name] = values[name] + source_core.DetPowerPolynomial.from_poly(
                    state_count
                    * source_core._dot(k[momentum_index], e[0], profile.zero)
                    * double_contact,
                    profile.determinant,
                )
    return values


class StateCountMasterPolynomialCache:
    """Endpoint cache using the copied state-count-sensitive transcription."""

    def __init__(
        self,
        profile: source_core.SymbolicProfileContext,
        coefficients: Mapping[str, Fraction],
        *,
        state_count: int,
        max_entries: int,
    ) -> None:
        self.profile = profile
        self.coefficients = dict(coefficients)
        self.state_count = state_count
        self.max_entries = max_entries
        self._cache: OrderedDict[
            tuple[tuple[int, ...], tuple[int, tuple[int, int, int, int, int]]],
            fdh.SparseYPolynomial,
        ] = OrderedDict()
        self.hit_count = 0
        self.miss_count = 0

    def get(
        self,
        word: tuple[int, ...],
        loop_map: tuple[int, tuple[int, int, int, int, int]],
    ) -> fdh.SparseYPolynomial:
        key = (word, loop_map)
        if key in self._cache:
            self.hit_count += 1
            self._cache.move_to_end(key)
            return self._cache[key]
        self.miss_count += 1
        columns = _master_columns_u(
            self.state_count,
            self.profile,
            word,
            loop_map,
            set(self.coefficients),
        )
        combined = self.profile.zero
        for name, coefficient in self.coefficients.items():
            combined += (
                columns[name].clear_to(5)
                * coefficient.numerator
                / coefficient.denominator
            )
        self._cache[key] = combined
        self._cache.move_to_end(key)
        while len(self._cache) > self.max_entries:
            self._cache.popitem(last=False)
        return combined


class StateCountFixedPointGraphExtractor(fdh.FixedPointGraphExtractor):
    """The fixed-point graph extractor with explicit integer state count u."""

    def __init__(
        self,
        profile_record: Mapping[str, Any],
        spinors: Mapping[str, Any],
        *,
        state_count: int,
        cache_entries: int = 128,
    ) -> None:
        if type(state_count) is not int:
            raise Phase3H3H4AffineUHVError("state count must be an integer")
        super().__init__(profile_record, spinors, cache_entries=cache_entries)
        coefficients = {
            record["name"]: Fraction(record["numerator"], record["denominator"])
            for record in self.static["coefficient_records"]
            if record["numerator"]
        }
        self.state_count = state_count
        self.cache = StateCountMasterPolynomialCache(
            self.profile,
            coefficients,
            state_count=state_count,
            max_entries=cache_entries,
        )


def compute_profile_endpoint_source(
    profile_record: Mapping[str, Any],
    spinors: Mapping[str, Any],
    *,
    state_count: int,
    cache_entries: int = 128,
) -> dict[str, Any]:
    """Compute one complete 31-graph source at a chosen integer endpoint."""

    started = perf_counter()
    extractor = StateCountFixedPointGraphExtractor(
        profile_record,
        spinors,
        state_count=state_count,
        cache_entries=cache_entries,
    )
    graph_ids = extractor.regular_graph_ids()
    if len(graph_ids) != fdh.GRAPH_COUNT:
        raise Phase3H3H4AffineUHVError("regular graph count changed")
    source: dict[tuple[int, ...], fdh.GaussianRational] = {}
    graph_results = []
    for graph_id in graph_ids:
        result = extractor.extract(graph_id)
        graph_results.append(result)
        for indices, coefficient in result.source_weights.items():
            value = source.get(indices, fdh.GaussianRational()) + coefficient
            if value:
                source[indices] = value
            else:
                source.pop(indices, None)
    return {
        "profile_record": dict(profile_record),
        "state_count": state_count,
        "source": source,
        "graph_results": graph_results,
        "endpoint_source_sha256": canonical_json_hash(
            [
                {"indices": list(indices), "coefficient": coefficient.payload()}
                for indices, coefficient in sorted(source.items())
            ]
        ),
        "wall_seconds": round(perf_counter() - started, 6),
        "process_maxrss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    }


@dataclass(frozen=True)
class AffineGaussian:
    intercept: fdh.GaussianRational
    slope: fdh.GaussianRational

    def at(self, state_count: int) -> fdh.GaussianRational:
        return self.intercept + state_count * self.slope

    def payload(self) -> dict[str, Any]:
        return {
            "intercept": self.intercept.payload(),
            "slope": self.slope.payload(),
        }


def _interpolate_map(
    endpoint0: Mapping[tuple[int, ...], fdh.GaussianRational],
    endpoint1: Mapping[tuple[int, ...], fdh.GaussianRational],
) -> dict[tuple[int, ...], AffineGaussian]:
    output = {}
    for indices in sorted(set(endpoint0) | set(endpoint1)):
        intercept = endpoint0.get(indices, fdh.GaussianRational())
        slope = endpoint1.get(indices, fdh.GaussianRational()) - intercept
        if intercept or slope:
            output[indices] = AffineGaussian(intercept, slope)
    return output


def interpolate_profile_affine_source(
    endpoint0: Mapping[str, Any], endpoint1: Mapping[str, Any]
) -> dict[str, Any]:
    """Interpolate graph by graph and derive the exact u=2 FDH commitments."""

    if (
        endpoint0["state_count"] != 0
        or endpoint1["state_count"] != 1
        or endpoint0["profile_record"] != endpoint1["profile_record"]
    ):
        raise Phase3H3H4AffineUHVError("affine endpoint identity/order changed")
    graph0 = endpoint0["graph_results"]
    graph1 = endpoint1["graph_results"]
    if len(graph0) != fdh.GRAPH_COUNT or len(graph1) != fdh.GRAPH_COUNT:
        raise Phase3H3H4AffineUHVError("affine endpoint graph count changed")
    u2_graph_roots = []
    for left, right in zip(graph0, graph1, strict=True):
        if (
            left.graph_id != right.graph_id
            or left.color_coefficient != right.color_coefficient
            or left.symmetry_factor != right.symmetry_factor
            or left.denominator_indices != right.denominator_indices
            or left.tree_count != right.tree_count
            or left.descendant_count != right.descendant_count
        ):
            raise Phase3H3H4AffineUHVError("endpoint graph metadata changed with u")
        affine = _interpolate_map(left.source_weights, right.source_weights)
        u2_weights = {
            indices: coefficient.at(FDH_STATE_COUNT)
            for indices, coefficient in affine.items()
            if coefficient.at(FDH_STATE_COUNT)
        }
        u2_result = fdh.FixedGraphSourceResult(
            graph_id=left.graph_id,
            color_coefficient=left.color_coefficient,
            symmetry_factor=left.symmetry_factor,
            denominator_indices=left.denominator_indices,
            tree_count=left.tree_count,
            descendant_count=left.descendant_count,
            master_cache_hits=0,
            master_cache_misses=0,
            numerator_term_count=len(u2_weights),
            source_weights=u2_weights,
        )
        u2_graph_roots.append(fdh._graph_commitment(u2_result))
    affine_source = _interpolate_map(endpoint0["source"], endpoint1["source"])
    u2_source = {
        indices: coefficient.at(FDH_STATE_COUNT)
        for indices, coefficient in affine_source.items()
        if coefficient.at(FDH_STATE_COUNT)
    }
    record = endpoint0["profile_record"]
    u2_weights = [
        {"indices": list(indices), "coefficient": coefficient.payload()}
        for indices, coefficient in sorted(u2_source.items())
    ]
    # This is byte-for-byte the FDH predecessor's actual-source commitment.
    u2_core = {
        "profile_ordinal": record["profile_ordinal"],
        "point_ordinal": record["point_ordinal"],
        "point_id": record["point_id"],
        "helicity_id": record["helicity_id"],
        "coefficient_domain": "Q(i)",
        "regular_graph_count": fdh.GRAPH_COUNT,
        "all_regular_graphs_enumerated": True,
        "actual_support_formed_before_formal_inventory_lookup": True,
        "actual_support_count": len(u2_source),
        "ordered_graph_source_roots_sha256": canonical_json_hash(u2_graph_roots),
        "actual_source_weights": u2_weights,
    }
    affine_payload = [
        {"indices": list(indices), "coefficient": coefficient.payload()}
        for indices, coefficient in sorted(affine_source.items())
    ]
    affine_core = {
        "profile_ordinal": record["profile_ordinal"],
        "point_ordinal": record["point_ordinal"],
        "point_id": record["point_id"],
        "helicity_id": record["helicity_id"],
        "endpoint_state_counts": [0, 1],
        "affine_support_count": len(affine_source),
        "affine_source_coefficients": affine_payload,
        "derived_u2_actual_source_root_sha256": canonical_json_hash(u2_core),
    }
    return {
        "profile_record": record,
        "affine_source": affine_source,
        "u2_source": u2_source,
        "derived_u2_actual_source_root_sha256": canonical_json_hash(u2_core),
        "affine_source_root_sha256": canonical_json_hash(affine_core),
        "endpoint_source_roots": [
            endpoint0["endpoint_source_sha256"],
            endpoint1["endpoint_source_sha256"],
        ],
    }


def _profile_affine_worker(task: Mapping[str, Any]) -> dict[str, Any]:
    endpoint0 = compute_profile_endpoint_source(
        task["profile_record"],
        task["spinors"],
        state_count=0,
        cache_entries=task["cache_entries"],
    )
    endpoint1 = compute_profile_endpoint_source(
        task["profile_record"],
        task["spinors"],
        state_count=1,
        cache_entries=task["cache_entries"],
    )
    result = interpolate_profile_affine_source(endpoint0, endpoint1)
    result["endpoint_wall_seconds"] = [
        endpoint0["wall_seconds"],
        endpoint1["wall_seconds"],
    ]
    result["process_maxrss_kib"] = max(
        endpoint0["process_maxrss_kib"], endpoint1["process_maxrss_kib"]
    )
    return result


def compute_all_profile_affine_sources(
    adapter: Mapping[str, Any],
    spinor_payloads: Sequence[Mapping[str, Any]],
    *,
    workers: int,
    cache_entries: int,
) -> list[dict[str, Any]]:
    """Build both fit endpoints per profile and interpolate in worker order."""

    profiles = adapter.get("profile_records")
    if (
        not isinstance(profiles, list)
        or len(profiles) != PROFILE_COUNT
        or type(workers) is not int
        or not 1 <= workers <= PROFILE_COUNT
    ):
        raise Phase3H3H4AffineUHVError("affine profile/worker contract changed")
    tasks = [
        {
            "profile_record": dict(profile),
            "spinors": dict(spinor_payloads[profile["point_ordinal"]]["spinors"]),
            "cache_entries": cache_entries,
        }
        for profile in profiles
    ]
    if workers == 1:
        results = map(_profile_affine_worker, tasks)
        executor = None
    else:
        executor = ProcessPoolExecutor(
            max_workers=workers, mp_context=get_context("fork")
        )
        results = executor.map(_profile_affine_worker, tasks, chunksize=1)
    output = []
    try:
        for ordinal, result in enumerate(results):
            if result["profile_record"]["profile_ordinal"] != ordinal:
                raise Phase3H3H4AffineUHVError(
                    "parallel affine profile order changed"
                )
            output.append(result)
    finally:
        if executor is not None:
            executor.shutdown(wait=True, cancel_futures=True)
    return output


def crosscheck_affine_holdout_mod_prime(
    affine_profile: Mapping[str, Any],
    spinors: Mapping[str, Any],
    *,
    state_count: int = HOLDOUT_STATE_COUNT,
    prime: int = 2129999953,
) -> dict[str, Any]:
    """Check an unfit third-u value against the independent finite-field path."""

    if state_count in ENDPOINTS or state_count == FDH_STATE_COUNT:
        raise Phase3H3H4AffineUHVError("holdout u must be distinct from 0, 1, and 2")
    record = affine_profile["profile_record"]
    if record.get("point_ordinal") != 0:
        raise Phase3H3H4AffineUHVError("holdout must use the first frozen Q point")
    payload = fdh._frozen_q_spinor_point_payload(spinors, prime=prime)
    assembly = read_artifact(source_core.DEFAULT_ASSEMBLY_PATH)
    registry = source_core.build_graph_color_registry()
    snapshot = source_core.numeric_family._compute_point_u_snapshot(
        (
            payload,
            state_count,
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
    numeric: dict[tuple[int, ...], int] = {}
    regular_graph_count = 0
    normalization = pow(payload["square_root_two"], 5, prime)
    for graph_id in sorted(snapshot["graph_polynomials"]):
        metadata = snapshot["graph_metadata"][graph_id]
        if metadata["external_leg"] is not None:
            continue
        regular_graph_count += 1
        polynomial = source_core.FFPolynomial(
            prime=prime,
            terms=tuple(snapshot["graph_polynomials"][graph_id]),
        )
        raw = source_core.divide_by_squarefree_denominators(
            polynomial,
            metadata["denominator_indices_Y1_to_Y5_zero_based"],
            prefactor=metadata["tree_and_color_prefactor_mod_prime"],
        )
        for indices, coefficient in raw.items():
            value = (numeric.get(indices, 0) + coefficient * normalization) % prime
            if value:
                numeric[indices] = value
            else:
                numeric.pop(indices, None)
    if regular_graph_count != fdh.GRAPH_COUNT:
        raise Phase3H3H4AffineUHVError("holdout finite-field graph count changed")
    expected_qi = {
        indices: coefficient.at(state_count)
        for indices, coefficient in affine_profile["affine_source"].items()
        if coefficient.at(state_count)
    }
    exact = {
        indices: fdh._gaussian_mod(
            coefficient, prime, payload["imaginary_unit"]
        )
        for indices, coefficient in expected_qi.items()
    }
    exact = {key: value for key, value in exact.items() if value}
    support = sorted(set(exact) | set(numeric))
    residuals = {
        indices: (exact.get(indices, 0) - numeric.get(indices, 0)) % prime
        for indices in support
    }
    nonzero = {key: value for key, value in residuals.items() if value}
    if nonzero:
        indices, residual = next(iter(nonzero.items()))
        raise Phase3H3H4AffineUHVError(
            "third-u affine holdout failed: "
            f"u={state_count}, indices={indices}, residual={residual}"
        )
    core = {
        "profile_ordinal": record["profile_ordinal"],
        "point_id": record["point_id"],
        "helicity_id": record["helicity_id"],
        "fit_state_counts": [0, 1],
        "FDH_reproduction_state_count": 2,
        "holdout_state_count": state_count,
        "prime": prime,
        "regular_graph_count": regular_graph_count,
        "compared_source_component_count": len(support),
        "residual_nonzero_count": 0,
        "ordered_holdout_values_sha256": canonical_json_hash(
            [
                {"indices": list(indices), "value_mod_prime": exact.get(indices, 0)}
                for indices in support
            ]
        ),
        "affine_source_root_sha256": affine_profile["affine_source_root_sha256"],
    }
    return {**core, "third_u_holdout_root_sha256": canonical_json_hash(core)}


def complete_affine_sources_in_formal_order(
    affine_profiles: Sequence[Mapping[str, Any]],
    rows: Sequence[Mapping[str, Any]],
    predecessor_source_summaries: Sequence[Mapping[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    """Verify u=2 roots, then test affine support and zero-fill 522 rows."""

    if (
        len(rows) != fdh.SOURCE_COUNT
        or len(affine_profiles) != fdh.PROFILE_COUNT
        or len(predecessor_source_summaries) != fdh.PROFILE_COUNT
    ):
        raise Phase3H3H4AffineUHVError("affine formal/predecessor counts changed")
    formal = [tuple(row["indices"]) for row in rows]
    if len(set(formal)) != fdh.SOURCE_COUNT:
        raise Phase3H3H4AffineUHVError("formal 522 order is not unique")
    formal_set = set(formal)
    completed = []
    for ordinal, (profile, predecessor_summary) in enumerate(
        zip(affine_profiles, predecessor_source_summaries, strict=True)
    ):
        if (
            profile["profile_record"]["profile_ordinal"] != ordinal
            or predecessor_summary["profile_ordinal"] != ordinal
            or profile["derived_u2_actual_source_root_sha256"]
            != predecessor_summary["actual_source_root_sha256"]
        ):
            raise Phase3H3H4AffineUHVError(
                "u=2 affine interpolation did not reproduce the FDH actual-source root"
            )
        affine = profile["affine_source"]
        # The union of nonzero intercept/slope support is finalized before the
        # certified formal set is queried.
        actual_affine_support = set(affine)
        outside = sorted(actual_affine_support - formal_set)
        if outside:
            evidence = {
                "status": SUPPORT_BLOCKER_STATUS,
                "profile_ordinal": ordinal,
                "point_id": profile["profile_record"]["point_id"],
                "affine_support_count": len(actual_affine_support),
                "outside_522_support_count": len(outside),
                "outside_522_indices": [list(indices) for indices in outside],
                "actual_affine_support_formed_before_formal_lookup": True,
            }
            return [], {
                **evidence,
                "support_blocker_root_sha256": canonical_json_hash(evidence),
            }
        component_hashes = []
        HV_component_hashes = []
        nonzero_ordinals = []
        promoted_nonzero_ordinals = []
        for source_ordinal, (indices, row) in enumerate(zip(formal, rows, strict=True)):
            coefficient = affine.get(
                indices,
                AffineGaussian(fdh.GaussianRational(), fdh.GaussianRational()),
            )
            if coefficient.intercept or coefficient.slope:
                nonzero_ordinals.append(source_ordinal)
                if row["inventory_origin"] == fdh.PROMOTED_OUTSIDE_ORIGIN:
                    promoted_nonzero_ordinals.append(source_ordinal)
            component_hashes.append(
                canonical_json_hash(
                    {
                        "source_ordinal": source_ordinal,
                        "indices": list(indices),
                        "coefficient_affine_u": coefficient.payload(),
                    }
                )
            )
            HV_component_hashes.append(
                canonical_json_hash(
                    {
                        "source_ordinal": source_ordinal,
                        "indices": list(indices),
                        "HV_coefficient_polynomial_d": {
                            "constant": (
                                coefficient.intercept - 2 * coefficient.slope
                            ).payload(),
                            "linear_d": coefficient.slope.payload(),
                        },
                    }
                )
            )
        core = {
            "profile_ordinal": ordinal,
            "point_id": profile["profile_record"]["point_id"],
            "helicity_id": profile["profile_record"]["helicity_id"],
            "affine_support_count": len(actual_affine_support),
            "outside_522_support_count": 0,
            "explicit_affine_zero_fill_count": fdh.SOURCE_COUNT - len(nonzero_ordinals),
            "promoted_outside_50_affine_nonzero_count": len(promoted_nonzero_ordinals),
            "actual_affine_support_formed_before_formal_lookup": True,
            "derived_u2_actual_source_root_sha256": profile[
                "derived_u2_actual_source_root_sha256"
            ],
            "predecessor_u2_actual_source_root_sha256": predecessor_summary[
                "actual_source_root_sha256"
            ],
            "predecessor_profile_source_root_sha256": predecessor_summary[
                "profile_source_root_sha256"
            ],
            "ordered_dense_affine_component_sha256s_sha256": canonical_json_hash(
                component_hashes
            ),
            "affine_source_root_sha256": profile["affine_source_root_sha256"],
        }
        affine_522_root = canonical_json_hash(core)
        HV_core = {
            "profile_ordinal": ordinal,
            "point_id": profile["profile_record"]["point_id"],
            "helicity_id": profile["profile_record"]["helicity_id"],
            "state_count_substitution": "u=d-2",
            "coefficient_ring": "Q(i)[d]_degree_le_1",
            "formal_source_count": fdh.SOURCE_COUNT,
            "ordered_dense_HV_source_component_sha256s_sha256": canonical_json_hash(
                HV_component_hashes
            ),
            "affine_522_root_sha256": affine_522_root,
        }
        completed.append(
            {
                "profile_record": profile["profile_record"],
                "affine_source": affine,
                "nonzero_source_ordinals": nonzero_ordinals,
                "affine_522_root_sha256": affine_522_root,
                "profile_HV_source_root_sha256": canonical_json_hash(HV_core),
                "predecessor_source_summary": dict(predecessor_summary),
                "summary": core,
            }
        )
    return completed, None


def _rational_valuation_at_d4(expression: sp.Expr) -> int:
    """Return ord_(d-4) of a nonzero exact element of Q(i)(d)."""

    d = sp.Symbol("d")
    cancelled = sp.cancel(expression, d, extension=sp.I)
    numerator, denominator = sp.fraction(cancelled)
    numerator_poly = sp.Poly(numerator, d, extension=sp.I)
    denominator_poly = sp.Poly(denominator, d, extension=sp.I)
    if numerator_poly.is_zero:
        raise Phase3H3H4AffineUHVError(
            "P5_Dplus2 coefficient is identically zero, not a finite valuation witness"
        )

    def multiplicity(poly: sp.Poly) -> int:
        count = 0
        current = poly
        while not current.is_zero and current.eval(4) == 0:
            count += 1
            current = current.diff()
        return count

    return multiplicity(numerator_poly) - multiplicity(denominator_poly)


def reduce_affine_profiles_to_affine_and_hv_mi(
    completed_profiles: Sequence[Mapping[str, Any]],
    rows: Sequence[Mapping[str, Any]],
    masters: Sequence[str],
    specializations: Mapping[str, Sequence[Mapping[str, Any]]],
    predecessor_MI_summaries: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Commit A(d)+uB(d), reproduce u=2 FDH MI roots, then form HV."""

    if len(predecessor_MI_summaries) != len(completed_profiles):
        raise Phase3H3H4AffineUHVError("FDH MI predecessor count changed")
    d = sp.Symbol("d")
    parsed: dict[tuple[int, str], sp.Expr] = {}
    output = []
    for profile, predecessor_MI in zip(
        completed_profiles, predecessor_MI_summaries, strict=True
    ):
        record = profile["profile_record"]
        point_ordinal = record["point_ordinal"]
        if predecessor_MI.get("profile_ordinal") != record["profile_ordinal"]:
            raise Phase3H3H4AffineUHVError("FDH MI predecessor order changed")
        intercept_sums: dict[str, list[sp.Expr]] = {master: [] for master in masters}
        slope_sums: dict[str, list[sp.Expr]] = {master: [] for master in masters}
        for source_ordinal in profile["nonzero_source_ordinals"]:
            row = rows[source_ordinal]
            source = profile["affine_source"][tuple(row["indices"])]
            intercept = fdh._sympy_gaussian(source.intercept)
            slope = fdh._sympy_gaussian(source.slope)
            for term in row["shifted_terms"]:
                text = term["coefficient"]["canonical_expression"]
                specialized = specializations[text][point_ordinal]["canonical_expression"]
                key = (point_ordinal, specialized)
                qd = parsed.get(key)
                if qd is None:
                    qd = CanonicalRational.from_text(specialized).as_expr()
                    parsed[key] = qd
                master = term["target_master"]
                if intercept:
                    intercept_sums[master].append(intercept * qd)
                if slope:
                    slope_sums[master].append(slope * qd)
        affine_component_hashes = []
        u2_component_hashes = []
        hv_component_hashes = []
        u2_nonzero = []
        u2_max_num = -1
        u2_max_den = 0
        hv_nonzero = []
        hv_max_num = -1
        hv_max_den = 0
        p5_valuation_audit = None
        for master in masters:
            A = (
                sp.Add(*intercept_sums[master])
                if intercept_sums[master]
                else sp.Integer(0)
            )
            B = (
                sp.Add(*slope_sums[master])
                if slope_sums[master]
                else sp.Integer(0)
            )
            A_payload = fdh._qi_d_rational_payload(A)
            B_payload = fdh._qi_d_rational_payload(B)
            affine_component_hashes.append(
                canonical_json_hash(
                    {
                        "master": master,
                        "coefficient_affine_u": {
                            "intercept_A_of_d": A_payload,
                            "slope_B_of_d": B_payload,
                        },
                    }
                )
            )
            u2_expression = A + 2 * B
            u2_payload = fdh._qi_d_rational_payload(u2_expression)
            if u2_payload["numerator"]:
                u2_nonzero.append(master)
            u2_max_num = max(u2_max_num, u2_payload["numerator_degree_d"])
            u2_max_den = max(u2_max_den, u2_payload["denominator_degree_d"])
            u2_component_hashes.append(
                canonical_json_hash({"master": master, "coefficient": u2_payload})
            )
            hv_expression = A + (d - 2) * B
            hv_payload = fdh._qi_d_rational_payload(hv_expression)
            if hv_payload["numerator"]:
                hv_nonzero.append(master)
            hv_max_num = max(hv_max_num, hv_payload["numerator_degree_d"])
            hv_max_den = max(hv_max_den, hv_payload["denominator_degree_d"])
            hv_component_hashes.append(
                canonical_json_hash({"master": master, "HV_coefficient": hv_payload})
            )
            if master == "P5_Dplus2":
                FDH_valuation = _rational_valuation_at_d4(u2_expression)
                HV_valuation = _rational_valuation_at_d4(hv_expression)
                if FDH_valuation < 1 or HV_valuation < 1:
                    raise Phase3H3H4AffineUHVError(
                        "actual P5_Dplus2 coefficient failed the d=4 zero audit"
                    )
                p5_valuation_audit = {
                    "master": "P5_Dplus2",
                    "FDH_u2_coefficient_zero_at_d4": True,
                    "FDH_u2_d_minus_4_valuation": FDH_valuation,
                    "HV_u_equals_d_minus_2_coefficient_zero_at_d4": True,
                    "HV_d_minus_4_valuation": HV_valuation,
                    "actual_coefficient_only": True,
                    "P5_omission_authorized": False,
                    "master_integral_holomorphy_theorem_consumed": False,
                }

        predecessor_source = profile["predecessor_source_summary"]
        u2_core = {
            "profile_ordinal": record["profile_ordinal"],
            "point_ordinal": point_ordinal,
            "point_id": record["point_id"],
            "helicity_id": record["helicity_id"],
            "basis_id": "exact_shifted_scalar_5pt_v2",
            "coefficient_field": "Frac(Q(i)[d])",
            "dimension_symbol_preserved": "d",
            "source_count": fdh.SOURCE_COUNT,
            "source_nonzero_count": predecessor_source["actual_support_count"],
            "master_count": fdh.MASTER_COUNT,
            "nonzero_master_count": len(u2_nonzero),
            "nonzero_master_ids": u2_nonzero,
            "maximum_numerator_degree_d": u2_max_num,
            "maximum_denominator_degree_d": u2_max_den,
            "ordered_master_component_sha256s_sha256": canonical_json_hash(
                u2_component_hashes
            ),
            "profile_source_root_sha256": predecessor_source[
                "profile_source_root_sha256"
            ],
            "MI_evaluated": False,
            "external_target_read": False,
        }
        derived_u2_MI_root = canonical_json_hash(u2_core)
        if derived_u2_MI_root != predecessor_MI["profile_MI_root_sha256"]:
            raise Phase3H3H4AffineUHVError(
                "u=2 affine MI interpolation did not reproduce registered FDH profile MI root"
            )
        affine_core = {
            "profile_ordinal": record["profile_ordinal"],
            "point_id": record["point_id"],
            "helicity_id": record["helicity_id"],
            "coefficient_form": "A_m(d)+u*B_m(d)",
            "coefficient_field": "Frac(Q(i)[d])[u]_degree_le_1",
            "master_count": len(masters),
            "ordered_affine_MI_component_sha256s_sha256": canonical_json_hash(
                affine_component_hashes
            ),
            "derived_u2_profile_MI_root_sha256": derived_u2_MI_root,
            "registered_FDH_profile_MI_root_sha256": predecessor_MI[
                "profile_MI_root_sha256"
            ],
            "u2_FDH_MI_root_reproduced": True,
            "affine_522_root_sha256": profile["affine_522_root_sha256"],
            "MI_evaluated": False,
            "external_target_read": False,
        }
        if p5_valuation_audit is None:
            raise Phase3H3H4AffineUHVError("P5_Dplus2 master disappeared")
        affine_MI_root = canonical_json_hash(affine_core)
        hv_core = {
            "profile_ordinal": record["profile_ordinal"],
            "point_id": record["point_id"],
            "helicity_id": record["helicity_id"],
            "state_count_substitution": "u=d-2",
            "source_scheme": "HV",
            "coefficient_field": "Frac(Q(i)[d])",
            "master_count": len(masters),
            "nonzero_master_count": len(hv_nonzero),
            "nonzero_master_ids": hv_nonzero,
            "maximum_numerator_degree_d": hv_max_num,
            "maximum_denominator_degree_d": hv_max_den,
            "ordered_HV_MI_component_sha256s_sha256": canonical_json_hash(
                hv_component_hashes
            ),
            "profile_affine_MI_root_sha256": affine_MI_root,
            "profile_HV_source_root_sha256": profile[
                "profile_HV_source_root_sha256"
            ],
            "MI_evaluated": False,
            "external_target_read": False,
        }
        output.append(
            {
                **affine_core,
                "profile_affine_MI_root_sha256": affine_MI_root,
                "profile_HV_MI_root_sha256": canonical_json_hash(hv_core),
                "HV_summary": hv_core,
                "P5_Dplus2_d4_valuation_audit": p5_valuation_audit,
            }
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
        raise Phase3H3H4AffineUHVError(f"{label} keys changed")
    return value


def _scientific_spec_view(spec: Mapping[str, Any]) -> dict[str, Any]:
    view = json.loads(canonical_json_bytes(dict(spec)).decode("utf-8"))
    view["source_pins"] = {
        key: value
        for key, value in view["source_pins"].items()
        if not key.endswith("_sha256")
    }
    view["status"] = "NO_STORE_REGISTRATION_STATE_EXCLUDED"
    view.pop("registration", None)
    view["claim_boundary"]["status"] = "NO_STORE_REGISTRATION_STATE_EXCLUDED"
    view["claim_boundary"].pop("registered_no_store_proof", None)
    view["execution"].pop("default_source_workers", None)
    view["execution"].pop("default_reader_workers", None)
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
            "registered_FDH_predecessor",
            "execution",
            "state_count_bridge",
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
        != "answer_blind_exact_affine_u_source_MI_FDH_reproduction_and_HV_substitution"
    ):
        raise Phase3H3H4AffineUHVError("affine StageSpec identity changed")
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
            "registered_FDH_spec_path",
            "registered_FDH_spec_sha256",
            "registered_FDH_module_path",
            "registered_FDH_module_sha256",
            "reader_spec_path",
            "reader_spec_sha256",
            "reader_module_path",
            "reader_module_sha256",
            "immutable_source_core_path",
            "immutable_source_core_sha256",
            "artifact_dag_path",
            "artifact_dag_sha256",
            "canonical_parser_path",
            "canonical_parser_sha256",
            "numeric_family_module_path",
            "numeric_family_module_sha256",
            "integrand_polynomial_module_path",
            "integrand_polynomial_module_sha256",
            "integrand_bridge_module_path",
            "integrand_bridge_module_sha256",
            "graph_registry_module_path",
            "graph_registry_module_sha256",
            "graph_registry_spec_path",
            "graph_registry_spec_sha256",
            "conventions_spec_path",
            "conventions_spec_sha256",
            "graph_assembly_path",
            "graph_assembly_file_sha256",
            "forbidden_direct_imports",
        ),
        "source pins",
    )
    paths = {
        "module_path": "src/autobcj_minireplay/phase3_h3_h4_affine_u_hv_source_mi_stream.py",
        "script_path": "scripts/build_phase3_h3_h4_affine_u_hv_source_mi_stream.py",
        "test_path": "tests/test_phase3_h3_h4_affine_u_hv_source_mi_stream.py",
        "documentation_path": "docs/PHASE3_H3_H4_AFFINE_U_HV_SOURCE_MI_STREAM.md",
        "registered_FDH_spec_path": "specs/phase3_h3_h4_complete_source_mi_stream_5pt.yaml",
        "registered_FDH_module_path": "src/autobcj_minireplay/phase3_h3_h4_complete_source_mi_stream.py",
        "reader_spec_path": "specs/phase3_h3_h4_frozen_profile_adapter_522_reader_5pt.yaml",
        "reader_module_path": "src/autobcj_minireplay/phase3_h3_h4_frozen_profile_adapter_522_reader.py",
        "immutable_source_core_path": "src/autobcj_minireplay/phase3_h1_h2_current_formula_streaming.py",
        "artifact_dag_path": "src/autobcj_minireplay/artifact_dag.py",
        "canonical_parser_path": "src/autobcj_minireplay/symbolic_dynamic_kira_reduction.py",
        "numeric_family_module_path": "src/autobcj_minireplay/amplitude_profile_integrand_family.py",
        "integrand_polynomial_module_path": "src/autobcj_minireplay/integrand_polynomial.py",
        "integrand_bridge_module_path": "src/autobcj_minireplay/integrand_reduction_bridge.py",
        "graph_registry_module_path": "src/autobcj_minireplay/graph_color_registry.py",
        "graph_registry_spec_path": "specs/graph_color_registry_5pt.yaml",
        "conventions_spec_path": "specs/conventions_5pt.yaml",
        "graph_assembly_path": "artifacts/graph-color-assembly/graph_color_assembly_certificate.json",
    }
    if any(pins.get(key) != value for key, value in paths.items()):
        raise Phase3H3H4AffineUHVError("affine source path registry changed")
    if pins.get("forbidden_direct_imports") != [
        "autobcj_minireplay.bdk_adjacent_mhv_target",
        "autobcj_minireplay.bdk_nonadjacent_mhv_target",
        "autobcj_minireplay.phase3_h1_h2_bdk_chart_target",
        "autobcj_minireplay.scalar_integrals",
    ]:
        raise Phase3H3H4AffineUHVError("affine forbidden imports changed")
    for path_key, expected_path in paths.items():
        hash_key = path_key.removesuffix("_path") + "_sha256"
        if path_key == "graph_assembly_path":
            hash_key = "graph_assembly_file_sha256"
        path = ROOT / expected_path
        if not path.is_file() or _sha256_file(path) != pins.get(hash_key):
            raise Phase3H3H4AffineUHVError(f"pinned affine input changed: {expected_path}")
    predecessor = _exact_keys(
        spec["registered_FDH_predecessor"],
        (
            "stage_id",
            "status",
            "scientific_spec_sha256",
            "ordered_profile_source_roots_sha256",
            "ordered_profile_MI_roots_sha256",
            "finite_field_crosscheck_root_sha256",
            "input_snapshots_sha256",
            "total_root_sha256",
            "live_no_store_replay_required",
            "formal_artifact_read_or_write",
        ),
        "registered FDH predecessor",
    )
    if predecessor != {
        "stage_id": fdh.STAGE_ID,
        "status": fdh.REGISTERED_STATUS,
        "scientific_spec_sha256": "c99e03c60d9b2ae34983b05377aa763cced4fd412a7155e199c4a7fc61621a04",
        "ordered_profile_source_roots_sha256": "1bee3330fe8f778e1bd92da58398de6b6010a77d7cee266689945db4062b6467",
        "ordered_profile_MI_roots_sha256": "33c223eb3cc6e58da381e802e4c3e7bb0d2397b7ee60adda322640d6883baef9",
        "finite_field_crosscheck_root_sha256": "58f5f0789d5cc7f37554f58e6daa0fec5b345eda7f2d4fcdfcb95bcd69efb557",
        "input_snapshots_sha256": "8b7771ef25dae5aad32fd5b768b3312019b970af8b8b7ab2683f72bb65d554a1",
        "total_root_sha256": "fbd4c526dcc58ae42f54e068dbd86eb85328d0708099cf014e50bedac4e4f378",
        "live_no_store_replay_required": True,
        "formal_artifact_read_or_write": False,
    }:
        raise Phase3H3H4AffineUHVError("registered FDH predecessor roots changed")
    execution = _exact_keys(
        spec["execution"],
        (
            "profile_count",
            "graph_count_per_profile_per_endpoint",
            "fit_state_counts",
            "FDH_reproduction_state_count",
            "finite_field_holdout_state_count",
            "formal_source_count",
            "master_count",
            "default_source_workers",
            "default_reader_workers",
            "master_polynomial_cache_entries",
            "actual_affine_support_before_522_lookup",
        ),
        "execution",
    )
    if (
        execution.get("profile_count") != PROFILE_COUNT
        or execution.get("graph_count_per_profile_per_endpoint") != fdh.GRAPH_COUNT
        or execution.get("fit_state_counts") != [0, 1]
        or execution.get("FDH_reproduction_state_count") != 2
        or execution.get("finite_field_holdout_state_count") != 3
        or execution.get("formal_source_count") != fdh.SOURCE_COUNT
        or execution.get("master_count") != fdh.MASTER_COUNT
        or not 1 <= execution.get("default_source_workers", 0) <= PROFILE_COUNT
        or not 1 <= execution.get("default_reader_workers", 0) <= 32
        or not 1 <= execution.get("master_polynomial_cache_entries", 0) <= 256
        or execution.get("actual_affine_support_before_522_lookup") is not True
    ):
        raise Phase3H3H4AffineUHVError("affine execution contract changed")
    bridge = _exact_keys(
        spec["state_count_bridge"],
        (
            "empty_trace",
            "Q_column_factor",
            "B5_column_factor",
            "affine_source_form",
            "affine_MI_form",
            "FDH_substitution",
            "HV_substitution",
            "third_u_holdout_independent",
        ),
        "state-count bridge",
    )
    if bridge != {
        "empty_trace": "Tr(1)=u",
        "Q_column_factor": "u",
        "B5_column_factor": "u",
        "affine_source_form": "A_s+u*B_s",
        "affine_MI_form": "A_m(d)+u*B_m(d)",
        "FDH_substitution": "u=2",
        "HV_substitution": "u=d-2",
        "third_u_holdout_independent": "u=3_finite_field_full_source",
    }:
        raise Phase3H3H4AffineUHVError("state-count bridge changed")
    no_store = _exact_keys(
        spec["no_store_contract"],
        (
            "proof_status",
            "predecessor_blocker_status",
            "support_blocker_status",
            "denominator_blocker_status",
            "persistent_artifact_count",
            "target_or_target_value_read",
            "MI_evaluated",
            "residue_or_spurious_gate_executed",
            "formal_CAS_written",
            "H1_H2_or_FDH_engine_modified",
            "P5_Dplus2_d4_valuation_audit_required",
            "P5_omission_authorized",
            "shifted_pentagon_holomorphy_theorem_consumed",
            "input_snapshot_commitment_kind",
            "active_spec_bound_by_scientific_sha256",
        ),
        "no-store contract",
    )
    if (
        no_store.get("proof_status") != PROOF_STATUS
        or no_store.get("predecessor_blocker_status") != PREDECESSOR_BLOCKER_STATUS
        or no_store.get("support_blocker_status") != SUPPORT_BLOCKER_STATUS
        or no_store.get("denominator_blocker_status") != DENOMINATOR_BLOCKER_STATUS
        or no_store.get("persistent_artifact_count") != 0
        or no_store.get("P5_Dplus2_d4_valuation_audit_required") is not True
        or no_store.get("input_snapshot_commitment_kind")
        != "content_only_registration_normalized_active_spec_scientific_v1"
        or no_store.get("active_spec_bound_by_scientific_sha256") is not True
        or any(
            no_store.get(key) is not False
            for key in (
                "target_or_target_value_read",
                "MI_evaluated",
                "residue_or_spurious_gate_executed",
                "formal_CAS_written",
                "H1_H2_or_FDH_engine_modified",
                "P5_omission_authorized",
                "shifted_pentagon_holomorphy_theorem_consumed",
            )
        )
    ):
        raise Phase3H3H4AffineUHVError("affine no-store boundary changed")
    registration = _exact_keys(
        spec["registration"],
        (
            "registration_state",
            "no_store_registration_authorized",
            "ordered_profile_affine_source_roots_sha256",
            "ordered_profile_HV_source_roots_sha256",
            "ordered_profile_affine_MI_roots_sha256",
            "ordered_profile_HV_MI_roots_sha256",
            "third_u_holdout_root_sha256",
            "ordered_profile_P5_Dplus2_d4_valuation_audits_sha256",
            "input_snapshots_sha256",
            "registered_total_root_sha256",
            "superseded_draft_input_snapshots_sha256",
            "superseded_draft_total_root_sha256",
            "formal_promotion_authorized",
            "formal_artifact_root",
        ),
        "registration",
    )
    draft_registration = {
        "registration_state": "UNREGISTERED",
        "no_store_registration_authorized": False,
        "ordered_profile_affine_source_roots_sha256": "UNAUTHORIZED",
        "ordered_profile_HV_source_roots_sha256": "UNAUTHORIZED",
        "ordered_profile_affine_MI_roots_sha256": "UNAUTHORIZED",
        "ordered_profile_HV_MI_roots_sha256": "UNAUTHORIZED",
        "third_u_holdout_root_sha256": "UNAUTHORIZED",
        "ordered_profile_P5_Dplus2_d4_valuation_audits_sha256": "UNAUTHORIZED",
        "input_snapshots_sha256": "UNAUTHORIZED",
        "registered_total_root_sha256": "UNAUTHORIZED",
        "superseded_draft_input_snapshots_sha256": (
            "541512135491f622000ef5187a3bec1513060efb3ab64842a108e04ff53de0b2"
        ),
        "superseded_draft_total_root_sha256": (
            "265f485317c3df184082a1b7655a5f6f0562c2d92f5635c6d65705221bf48a31"
        ),
        "formal_promotion_authorized": False,
        "formal_artifact_root": "FORBIDDEN_UNREGISTERED",
    }
    registered_registration = {
        "registration_state": "REGISTERED_NO_STORE",
        "no_store_registration_authorized": True,
        "ordered_profile_affine_source_roots_sha256": (
            "9b79fffe81f3459d52421d00e4fa5833ab097e1b7bb686d004e19bd8a1a20a15"
        ),
        "ordered_profile_HV_source_roots_sha256": (
            "c191454e8d49f225803635f7c590606286ac244d2dcb1d73ab668c1b7b5c507a"
        ),
        "ordered_profile_affine_MI_roots_sha256": (
            "894a572f62b1365aef3aab2937e20ca214f0663ddb0668de5af71fbc63a69724"
        ),
        "ordered_profile_HV_MI_roots_sha256": (
            "b99c0f0001eded5ef4fa44eb67a3f9eba5e016a3556c9c1a3a7eebdf0c01e80f"
        ),
        "third_u_holdout_root_sha256": (
            "d8492d80bb301b4ce5177f13accdfc1ced8d4e9c17844efacb91d163aebbe8ca"
        ),
        "ordered_profile_P5_Dplus2_d4_valuation_audits_sha256": (
            "3d7315dbcc8b63c55e6c51646c6cebdd55bf5b8e410e26b08a8e7a1115740088"
        ),
        # Filled after the registration-normalized draft replay is independently
        # reproduced.  Keeping placeholders here makes source pins final before
        # that replay; only StageSpec registration fields need to change later.
        "input_snapshots_sha256": "PENDING_INDEPENDENT_REGISTRATION_REPLAY",
        "registered_total_root_sha256": "PENDING_INDEPENDENT_REGISTRATION_REPLAY",
        "superseded_draft_input_snapshots_sha256": (
            "541512135491f622000ef5187a3bec1513060efb3ab64842a108e04ff53de0b2"
        ),
        "superseded_draft_total_root_sha256": (
            "265f485317c3df184082a1b7655a5f6f0562c2d92f5635c6d65705221bf48a31"
        ),
        "formal_promotion_authorized": False,
        "formal_artifact_root": "FORBIDDEN_REGISTERED_NO_STORE",
    }
    if dict(registration) != draft_registration and not (
        spec["status"] == REGISTERED_STATUS
        and registration["registration_state"] == "REGISTERED_NO_STORE"
        and registration["no_store_registration_authorized"] is True
        and all(
            registration[key] == value
            for key, value in registered_registration.items()
            if key not in {"input_snapshots_sha256", "registered_total_root_sha256"}
        )
        and all(
            isinstance(registration[key], str)
            and len(registration[key]) == 64
            and registration[key] != "PENDING_INDEPENDENT_REGISTRATION_REPLAY"
            for key in ("input_snapshots_sha256", "registered_total_root_sha256")
        )
    ):
        raise Phase3H3H4AffineUHVError("affine registration boundary changed")
    if (spec["status"] == REGISTERED_STATUS) != (
        registration["registration_state"] == "REGISTERED_NO_STORE"
    ):
        raise Phase3H3H4AffineUHVError("affine status/registration mismatch")
    boundary = _exact_keys(
        spec["claim_boundary"],
        (
            "status",
            "registered_no_store_proof",
            "affine_u_source_computed",
            "affine_u_MI_computed",
            "FDH_u2_roots_reproduced",
            "HV_source_MI_symbolic_roots_computed",
            "MI_evaluated",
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
        or boundary.get("affine_u_source_computed") is not True
        or boundary.get("affine_u_MI_computed") is not True
        or boundary.get("FDH_u2_roots_reproduced") is not True
        or boundary.get("HV_source_MI_symbolic_roots_computed") is not True
        or any(
            boundary.get(key) is not False
            for key in (
                "MI_evaluated",
                "amplitude_assembled",
                "residue_or_spurious_gate_executed",
                "external_target_read",
                "formal_CAS_written",
            )
        )
    ):
        raise Phase3H3H4AffineUHVError("affine claim boundary changed")


def load_spec(spec_path: Path = DEFAULT_SPEC_PATH) -> tuple[dict[str, Any], str, str]:
    raw = spec_path.resolve(strict=True).read_bytes()
    try:
        spec = yaml.safe_load(raw)
    except yaml.YAMLError as exc:
        raise Phase3H3H4AffineUHVError("invalid affine-u/HV YAML") from exc
    _validate_spec(spec)
    return (
        dict(spec),
        sha256(raw).hexdigest(),
        canonical_json_hash(_scientific_spec_view(spec)),
    )


def _input_snapshot_paths(
    spec: Mapping[str, Any], reader_spec: Mapping[str, Any]
) -> list[str]:
    paths = {
        value
        for key, value in spec["source_pins"].items()
        if key.endswith("_path") and isinstance(value, str)
    }
    for record in reader._input_snapshot_entries(reader_spec):
        if record["role"] == "protected_unread_old_472_table":
            continue
        paths.add(record["path"])
    return sorted(paths)


def _snapshots(paths: Sequence[str]) -> list[dict[str, Any]]:
    output = []
    for path_text in paths:
        path = ROOT / path_text
        stat = path.stat()
        output.append(
            {
                "path": path_text,
                "size_bytes": stat.st_size,
                "mtime_ns": stat.st_mtime_ns,
                "file_sha256": _sha256_file(path),
            }
        )
    return output


def _registration_normalized_snapshot_commitment(
    snapshots: Sequence[Mapping[str, Any]],
    *,
    active_spec_relative: str,
    scientific_spec_sha256: str,
) -> str:
    """Bind live content without making registration fields self-referential.

    Every path is still checked with its complete size/mtime/content snapshot
    before and after the run.  The scientific commitment itself is
    content-only: ordinary inputs contribute their live file SHA-256, while
    the active StageSpec contributes its registration-normalized scientific
    hash.  Consequently a later mutation limited to status, registration,
    source-pin hashes, or default worker counts cannot change the proof root.
    """

    normalized = []
    active_count = 0
    for record in snapshots:
        path = record["path"]
        if path == active_spec_relative:
            active_count += 1
            normalized.append(
                {
                    "path": path,
                    "scientific_spec_sha256": scientific_spec_sha256,
                }
            )
        else:
            normalized.append(
                {"path": path, "file_sha256": record["file_sha256"]}
            )
    if active_count != 1:
        raise Phase3H3H4AffineUHVError(
            "active affine StageSpec is absent or duplicated in snapshots"
        )
    return canonical_json_hash(normalized)


def run_phase3_h3_h4_affine_u_hv_source_mi_no_store(
    spec_path: Path = DEFAULT_SPEC_PATH,
    *,
    source_workers: int | None = None,
    reader_workers: int | None = None,
    cache_entries: int | None = None,
) -> dict[str, Any]:
    """Run the affine-u source/MI bridge and HV substitution no-store."""

    spec, raw_hash, scientific_hash = load_spec(spec_path)
    execution = spec["execution"]
    source_worker_count = (
        execution["default_source_workers"] if source_workers is None else source_workers
    )
    reader_worker_count = (
        execution["default_reader_workers"] if reader_workers is None else reader_workers
    )
    cache_count = (
        execution["master_polynomial_cache_entries"]
        if cache_entries is None
        else cache_entries
    )
    started_wall = perf_counter()
    started_cpu = process_time()
    reader_spec, _reader_raw, _reader_scientific = reader.load_spec(
        ROOT / spec["source_pins"]["reader_spec_path"]
    )
    paths = _input_snapshot_paths(spec, reader_spec)
    try:
        active_spec_relative = spec_path.resolve(strict=True).relative_to(ROOT).as_posix()
    except ValueError as exc:
        raise Phase3H3H4AffineUHVError(
            "affine stage spec must remain inside the workspace root"
        ) from exc
    if active_spec_relative not in paths:
        paths = sorted([*paths, active_spec_relative])
    before = _snapshots(paths)

    FDH_run = fdh.run_phase3_h3_h4_complete_source_mi_stream_no_store(
        ROOT / spec["source_pins"]["registered_FDH_spec_path"],
        source_workers=source_worker_count,
        reader_workers=reader_worker_count,
        cache_entries=cache_count,
    )
    predecessor = spec["registered_FDH_predecessor"]
    if (
        FDH_run.get("ok") is not True
        or FDH_run.get("registration_state") != "REGISTERED_NO_STORE"
        or FDH_run.get("stage_spec_scientific_sha256")
        != predecessor["scientific_spec_sha256"]
        or FDH_run.get("ordered_profile_source_roots_sha256")
        != predecessor["ordered_profile_source_roots_sha256"]
        or FDH_run.get("ordered_profile_MI_roots_sha256")
        != predecessor["ordered_profile_MI_roots_sha256"]
        or FDH_run.get("independent_finite_field_crosscheck_root_sha256")
        != predecessor["finite_field_crosscheck_root_sha256"]
        or FDH_run.get("input_snapshots_sha256")
        != predecessor["input_snapshots_sha256"]
        or FDH_run.get("no_store_total_root_sha256")
        != predecessor["total_root_sha256"]
    ):
        evidence = {
            "status": PREDECESSOR_BLOCKER_STATUS,
            "registered_total_root_sha256": predecessor["total_root_sha256"],
            "live_total_root_sha256": FDH_run.get("no_store_total_root_sha256"),
            "formal_CAS_written": False,
        }
        after = _snapshots(paths)
        if before != after:
            raise Phase3H3H4AffineUHVError(
                "inputs changed before registered-FDH predecessor blocker"
            )
        return {
            "ok": False,
            **evidence,
            "blocker_root_sha256": canonical_json_hash(evidence),
        }
    adapter = reader.materialize_frozen_profile_adapter(reader_spec)
    spinors = fdh.materialize_frozen_spinor_payloads(reader_spec, adapter)
    table, table_view = reader._read_promoted_table(reader_spec)
    rows = table_view["rows"]
    masters = table_view["masters"]
    affine_profiles = compute_all_profile_affine_sources(
        adapter,
        spinors,
        workers=source_worker_count,
        cache_entries=cache_count,
    )
    holdout = crosscheck_affine_holdout_mod_prime(
        affine_profiles[0], spinors[0]["spinors"], state_count=HOLDOUT_STATE_COUNT
    )
    completed, support_blocker = complete_affine_sources_in_formal_order(
        affine_profiles, rows, FDH_run["profile_source_summaries"]
    )
    if support_blocker is not None:
        after = _snapshots(paths)
        if before != after:
            raise Phase3H3H4AffineUHVError("inputs changed before affine blocker")
        return {
            "ok": False,
            **support_blocker,
            "persistent_artifact_count": 0,
            "formal_CAS_written": False,
        }
    specializations, denominator_blocker, selected_expression_count = (
        fdh.specialize_needed_qd_components(
            rows, completed, adapter, workers=reader_worker_count
        )
    )
    if denominator_blocker is not None:
        evidence = {
            "status": DENOMINATOR_BLOCKER_STATUS,
            "reader_evidence": denominator_blocker,
            "formal_CAS_written": False,
        }
        after = _snapshots(paths)
        if before != after:
            raise Phase3H3H4AffineUHVError(
                "inputs changed before affine denominator blocker"
            )
        return {
            "ok": False,
            **evidence,
            "blocker_root_sha256": canonical_json_hash(evidence),
        }
    MI_profiles = reduce_affine_profiles_to_affine_and_hv_mi(
        completed,
        rows,
        masters,
        specializations,
        FDH_run["profile_MI_summaries"],
    )
    after = _snapshots(paths)
    if before != after:
        raise Phase3H3H4AffineUHVError(
            "affine no-store input content hash or metadata changed"
        )
    normalized_input_snapshots_sha256 = (
        _registration_normalized_snapshot_commitment(
            before,
            active_spec_relative=active_spec_relative,
            scientific_spec_sha256=scientific_hash,
        )
    )
    proof_core = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": PROOF_STATUS,
        "stage_spec_scientific_sha256": scientific_hash,
        "registered_FDH_total_root_sha256": FDH_run["no_store_total_root_sha256"],
        "registered_FDH_live_replayed": True,
        "profile_count": PROFILE_COUNT,
        "fit_state_counts": [0, 1],
        "total_endpoint_graph_count": PROFILE_COUNT * len(ENDPOINTS) * fdh.GRAPH_COUNT,
        "all_u2_actual_source_roots_reproduced": True,
        "all_u2_profile_MI_roots_reproduced": True,
        "third_u_holdout_root_sha256": holdout["third_u_holdout_root_sha256"],
        "third_u_holdout_residual_nonzero_count": 0,
        "total_affine_support_count": sum(
            profile["summary"]["affine_support_count"] for profile in completed
        ),
        "total_outside_522_affine_support_count": 0,
        "total_promoted_outside_50_affine_nonzero_count": sum(
            profile["summary"]["promoted_outside_50_affine_nonzero_count"]
            for profile in completed
        ),
        "selected_Qd_expression_specialization_count": selected_expression_count,
        "ordered_profile_affine_source_roots_sha256": canonical_json_hash(
            [profile["affine_522_root_sha256"] for profile in completed]
        ),
        "ordered_profile_affine_MI_roots_sha256": canonical_json_hash(
            [profile["profile_affine_MI_root_sha256"] for profile in MI_profiles]
        ),
        "ordered_profile_HV_MI_roots_sha256": canonical_json_hash(
            [profile["profile_HV_MI_root_sha256"] for profile in MI_profiles]
        ),
        "ordered_profile_HV_source_roots_sha256": canonical_json_hash(
            [profile["profile_HV_source_root_sha256"] for profile in completed]
        ),
        "ordered_profile_P5_Dplus2_d4_valuation_audits_sha256": canonical_json_hash(
            [profile["P5_Dplus2_d4_valuation_audit"] for profile in MI_profiles]
        ),
        "all_FDH_and_HV_P5_Dplus2_actual_coefficients_zero_at_d4": True,
        "minimum_FDH_P5_Dplus2_d_minus_4_valuation": min(
            profile["P5_Dplus2_d4_valuation_audit"][
                "FDH_u2_d_minus_4_valuation"
            ]
            for profile in MI_profiles
        ),
        "minimum_HV_P5_Dplus2_d_minus_4_valuation": min(
            profile["P5_Dplus2_d4_valuation_audit"]["HV_d_minus_4_valuation"]
            for profile in MI_profiles
        ),
        "P5_omission_authorized": False,
        "shifted_pentagon_holomorphy_theorem_consumed": False,
        "state_count_source_form": "A_s+u*B_s",
        "state_count_MI_form": "A_m(d)+u*B_m(d)",
        "FDH_substitution": "u=2",
        "HV_substitution": "u=d-2",
        "input_snapshot_record_count": len(before),
        "input_snapshot_commitment_kind": (
            "content_only_registration_normalized_active_spec_scientific_v1"
        ),
        "active_spec_bound_by_scientific_sha256": True,
        "input_snapshots_sha256": normalized_input_snapshots_sha256,
        "input_content_hashes_recomputed_at_end": True,
        "persistent_artifact_count": 0,
        "target_or_target_value_read": False,
        "MI_evaluated": False,
        "amplitude_assembled": False,
        "residue_or_spurious_gate_executed": False,
        "formal_CAS_written": False,
        "H1_H2_or_FDH_engine_modified": False,
        "registration_state_excluded_from_root": True,
    }
    total_root = canonical_json_hash(proof_core)
    if spec["status"] == REGISTERED_STATUS:
        registered_roots = spec["registration"]
        live_roots = {
            "ordered_profile_affine_source_roots_sha256": proof_core[
                "ordered_profile_affine_source_roots_sha256"
            ],
            "ordered_profile_HV_source_roots_sha256": proof_core[
                "ordered_profile_HV_source_roots_sha256"
            ],
            "ordered_profile_affine_MI_roots_sha256": proof_core[
                "ordered_profile_affine_MI_roots_sha256"
            ],
            "ordered_profile_HV_MI_roots_sha256": proof_core[
                "ordered_profile_HV_MI_roots_sha256"
            ],
            "third_u_holdout_root_sha256": proof_core[
                "third_u_holdout_root_sha256"
            ],
            "ordered_profile_P5_Dplus2_d4_valuation_audits_sha256": proof_core[
                "ordered_profile_P5_Dplus2_d4_valuation_audits_sha256"
            ],
            "input_snapshots_sha256": proof_core["input_snapshots_sha256"],
            "registered_total_root_sha256": total_root,
        }
        if any(registered_roots.get(key) != value for key, value in live_roots.items()):
            raise Phase3H3H4AffineUHVError(
                "registered affine no-store root differs from live proof"
            )
    return {
        "ok": True,
        **proof_core,
        "stage_spec_raw_sha256": raw_hash,
        "registration_state": spec["registration"]["registration_state"],
        "registered_no_store_proof": spec["claim_boundary"][
            "registered_no_store_proof"
        ],
        "no_store_total_root_sha256": total_root,
        "live_full_snapshot_sha256": canonical_json_hash(before),
        "profile_affine_source_summaries": [
            {
                **profile["summary"],
                "affine_522_root_sha256": profile["affine_522_root_sha256"],
                "profile_HV_source_root_sha256": profile[
                    "profile_HV_source_root_sha256"
                ],
            }
            for profile in completed
        ],
        "profile_affine_HV_MI_summaries": MI_profiles,
        "third_u_holdout": holdout,
        "performance": {
            "source_worker_count": source_worker_count,
            "reader_worker_count": reader_worker_count,
            "master_polynomial_cache_entries": cache_count,
            "wall_seconds": round(perf_counter() - started_wall, 6),
            "parent_process_cpu_seconds": round(process_time() - started_cpu, 6),
            "parent_process_maxrss_kib": resource.getrusage(
                resource.RUSAGE_SELF
            ).ru_maxrss,
            "registered_FDH_replay_wall_seconds": FDH_run["performance"][
                "wall_seconds"
            ],
        },
    }


__all__ = [
    "AffineGaussian",
    "DEFAULT_SPEC_PATH",
    "DRAFT_STATUS",
    "HOLDOUT_STATE_COUNT",
    "PROOF_STATUS",
    "REGISTERED_STATUS",
    "Phase3H3H4AffineUHVError",
    "StateCountFixedPointGraphExtractor",
    "complete_affine_sources_in_formal_order",
    "compute_all_profile_affine_sources",
    "compute_profile_endpoint_source",
    "crosscheck_affine_holdout_mod_prime",
    "interpolate_profile_affine_source",
    "load_spec",
    "reduce_affine_profiles_to_affine_and_hv_mi",
    "run_phase3_h3_h4_affine_u_hv_source_mi_no_store",
]
