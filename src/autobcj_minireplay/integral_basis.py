"""Frozen canonical integral-basis specification for the five-point family.

This module intentionally stops at the specification boundary.  In particular,
loading :mod:`specs/integral_basis_5pt.yaml` does *not* promote the proposed
master list to an IBP-certified list.  A separate content-addressed Kira probe
now certifies a seed- and ordering-stable rank only for the same-D scalar
family.  It does not certify the dimension shift needed by this spec's
``P5_Dplus2`` basis or an explicit overcomplete-to-canonical reduction map.

The small claim/comparison validators below make two scientifically important
mistakes hard to express:

* overcomplete integrand coefficients cannot be compared as canonical master
  vectors; and
* an ``O(epsilon)`` term cannot be called identically zero in an
  exact-in-epsilon comparison.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from hashlib import sha256
import json
from pathlib import Path
import re
from types import MappingProxyType
from typing import Any, Mapping, Sequence

import yaml


class IntegralBasisSpecError(ValueError):
    """Raised when an integral-basis specification violates its schema."""


class IntegralComparisonError(ValueError):
    """Raised when vectors or precision claims are not comparable."""


EXACT_PRECISION = "EXACT_IN_EPSILON"
NLO_PRECISION = "NLO_THROUGH_EPS0"
EXACT_ZERO_STATEMENT = "IDENTICALLY_ZERO_RATIONAL_FUNCTION"
NLO_ZERO_STATEMENT = "ZERO_THROUGH_EPSILON0"
_SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
_DENOMINATORS = ("Y1", "Y2", "Y3", "Y4", "Y5")
_ROUTE_SHIFTS = (
    "0",
    "k1",
    "k1+k2",
    "k1+k2+k3",
    "k1+k2+k3+k4=-k5",
)
_REQUIRED_SECTORS = frozenset(
    {"integrand", "spurious", "surface", "scaleless", "external_bubble", "tadpole"}
)
_QUOTIENT_GENERATORS = frozenset(
    {"IBP_total_derivatives", "scaleless_families", "propagator_identities"}
)


class _UniqueKeyLoader(yaml.SafeLoader):
    """Safe YAML loader that rejects duplicate mapping keys."""


def _construct_unique_mapping(
    loader: _UniqueKeyLoader, node: yaml.MappingNode, deep: bool = False
) -> dict[Any, Any]:
    result: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in result:
            raise IntegralBasisSpecError(f"duplicate YAML key: {key!r}")
        result[key] = loader.construct_object(value_node, deep=deep)
    return result


_UniqueKeyLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_unique_mapping
)


def _plain_owned(value: Any, *, where: str = "root") -> Any:
    """Copy JSON-like input while rejecting ambiguous or unstable values."""

    if isinstance(value, Mapping):
        result: dict[str, Any] = {}
        for key, child in value.items():
            if not isinstance(key, str):
                raise IntegralBasisSpecError(f"{where} contains a non-string key: {key!r}")
            result[key] = _plain_owned(child, where=f"{where}.{key}")
        return result
    if isinstance(value, (list, tuple)):
        return [_plain_owned(child, where=f"{where}[{index}]") for index, child in enumerate(value)]
    if value is None or isinstance(value, (str, int, bool)):
        return value
    if isinstance(value, float):
        if value != value or value in (float("inf"), float("-inf")):
            raise IntegralBasisSpecError(f"{where} contains a non-finite float")
        return value
    raise IntegralBasisSpecError(f"{where} contains unsupported value {type(value).__name__}")


def _freeze(value: Any) -> Any:
    if isinstance(value, Mapping):
        return MappingProxyType({str(key): _freeze(child) for key, child in value.items()})
    if isinstance(value, list):
        return tuple(_freeze(child) for child in value)
    return value


def _thaw(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): _thaw(child) for key, child in value.items()}
    if isinstance(value, tuple):
        return [_thaw(child) for child in value]
    return value


def _canonical_json(value: Mapping[str, Any]) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    )


def _mapping(value: Any, where: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise IntegralBasisSpecError(f"{where} must be a mapping")
    return value


def _sequence(value: Any, where: str) -> Sequence[Any]:
    if not isinstance(value, (list, tuple)):
        raise IntegralBasisSpecError(f"{where} must be a sequence")
    return value


def _require_keys(value: Mapping[str, Any], keys: set[str], where: str) -> None:
    missing = sorted(keys - set(value))
    if missing:
        raise IntegralBasisSpecError(f"{where} is missing required keys: {missing}")


def _require_sha256(value: Any, where: str) -> None:
    if not isinstance(value, str) or _SHA256_RE.fullmatch(value) is None:
        raise IntegralBasisSpecError(f"{where} must be a lowercase SHA-256 digest")


def _as_ids(values: Sequence[Any], where: str) -> tuple[str, ...]:
    result: list[str] = []
    for index, value in enumerate(values):
        if not isinstance(value, str) or not value:
            raise IntegralBasisSpecError(f"{where}[{index}] must be a non-empty string")
        result.append(value)
    if len(result) != len(set(result)):
        raise IntegralBasisSpecError(f"{where} contains duplicate identifiers")
    return tuple(result)


def _master_index(data: Mapping[str, Any]) -> tuple[tuple[str, ...], dict[str, Mapping[str, Any]]]:
    candidate = _mapping(data.get("candidate_masters"), "candidate_masters")
    masters = _sequence(candidate.get("masters"), "candidate_masters.masters")
    index: dict[str, Mapping[str, Any]] = {}
    ordered: list[str] = []
    for position, raw_master in enumerate(masters):
        master = _mapping(raw_master, f"candidate_masters.masters[{position}]")
        _require_keys(
            master,
            {"id", "topology", "propagators", "powers", "dimension", "shifted", "crossing_orbit"},
            f"candidate_masters.masters[{position}]",
        )
        master_id = master["id"]
        if not isinstance(master_id, str) or not master_id:
            raise IntegralBasisSpecError(f"candidate_masters.masters[{position}].id is invalid")
        if master_id in index:
            raise IntegralBasisSpecError(f"duplicate master id: {master_id}")
        index[master_id] = master
        ordered.append(master_id)
    return tuple(ordered), index


def _validate_routing(data: Mapping[str, Any]) -> None:
    routing = _mapping(data.get("routing"), "routing")
    _require_keys(
        routing,
        {
            "family_id",
            "loop_momentum",
            "external_order",
            "momentum_conservation",
            "extra_dimensional_convention",
            "denominator_definition",
            "denominators",
            "crossing_maps",
        },
        "routing",
    )
    if tuple(routing["external_order"]) != ("k1", "k2", "k3", "k4", "k5"):
        raise IntegralBasisSpecError("routing.external_order must be the adjacent five-point order")
    raw_denominators = _sequence(routing["denominators"], "routing.denominators")
    if len(raw_denominators) != 5:
        raise IntegralBasisSpecError("routing must define exactly Y1 through Y5")
    identifiers: list[str] = []
    shifts: list[str] = []
    for index, raw in enumerate(raw_denominators):
        denominator = _mapping(raw, f"routing.denominators[{index}]")
        _require_keys(denominator, {"id", "route", "shift_from_ell_1"}, f"routing.denominators[{index}]")
        identifiers.append(denominator["id"])
        shifts.append(denominator["shift_from_ell_1"])
    if tuple(identifiers) != _DENOMINATORS or tuple(shifts) != _ROUTE_SHIFTS:
        raise IntegralBasisSpecError("routing must use the frozen adjacent Y1..Y5 shifts")

    crossing_maps = _sequence(routing["crossing_maps"], "routing.crossing_maps")
    map_ids: set[str] = set()
    for index, raw in enumerate(crossing_maps):
        crossing = _mapping(raw, f"routing.crossing_maps[{index}]")
        _require_keys(
            crossing,
            {"map_id", "order", "external_leg_map", "denominator_map", "loop_route"},
            f"routing.crossing_maps[{index}]",
        )
        map_id = crossing["map_id"]
        if not isinstance(map_id, str) or map_id in map_ids:
            raise IntegralBasisSpecError("crossing map identifiers must be unique strings")
        map_ids.add(map_id)
        external_map = _mapping(crossing["external_leg_map"], f"crossing {map_id}.external_leg_map")
        denominator_map = _mapping(crossing["denominator_map"], f"crossing {map_id}.denominator_map")
        external = {"k1", "k2", "k3", "k4", "k5"}
        if set(external_map) != external or set(external_map.values()) != external:
            raise IntegralBasisSpecError(f"crossing {map_id} external_leg_map is not a permutation")
        if set(denominator_map) != set(_DENOMINATORS) or set(denominator_map.values()) != set(_DENOMINATORS):
            raise IntegralBasisSpecError(f"crossing {map_id} denominator_map is not a permutation")
    if map_ids != {"cyclic_c1", "reflection_r"}:
        raise IntegralBasisSpecError("routing must freeze cyclic and reflection crossing maps")


def _validate_master_list(data: Mapping[str, Any]) -> tuple[str, ...]:
    candidate = _mapping(data.get("candidate_masters"), "candidate_masters")
    if candidate.get("status") != "CANDIDATE_NOT_IBP_CERTIFIED":
        raise IntegralBasisSpecError("master list must remain CANDIDATE_NOT_IBP_CERTIFIED before an IBP rank run")
    ordered_ids, masters = _master_index(data)
    if len(ordered_ids) != 21:
        raise IntegralBasisSpecError("the candidate exact basis must contain 21 masters")

    topology_counts: dict[str, int] = {}
    denominator_set = set(_DENOMINATORS)
    triangle_sets: set[frozenset[str]] = set()
    bubble_sets: set[frozenset[str]] = set()
    omitted_box_denominators: set[str] = set()
    shifted_pentagons: list[str] = []
    for master_id, master in masters.items():
        topology = master["topology"]
        if topology not in {"pentagon", "box", "triangle", "bubble"}:
            raise IntegralBasisSpecError(f"{master_id} has unsupported topology {topology!r}")
        topology_counts[topology] = topology_counts.get(topology, 0) + 1
        propagators = _as_ids(
            _sequence(master["propagators"], f"master {master_id}.propagators"),
            f"master {master_id}.propagators",
        )
        if not set(propagators) <= denominator_set:
            raise IntegralBasisSpecError(f"{master_id} refers to an unknown propagator")
        powers = tuple(master["powers"])
        if len(powers) != 5 or any(not isinstance(power, int) or power < 0 for power in powers):
            raise IntegralBasisSpecError(f"{master_id}.powers must contain five nonnegative integers")
        powered = tuple(name for name, power in zip(_DENOMINATORS, powers) if power > 0)
        if powered != propagators or any(power not in (0, 1) for power in powers):
            raise IntegralBasisSpecError(f"{master_id} propagators and powers are inconsistent")
        if len(propagators) != {"pentagon": 5, "box": 4, "triangle": 3, "bubble": 2}[topology]:
            raise IntegralBasisSpecError(f"{master_id} has the wrong propagator count")
        if topology == "pentagon":
            if master["dimension"] != "D_loop+2" or master["shifted"] is not True:
                raise IntegralBasisSpecError("the exact pentagon candidate must be dimension shifted")
            shifted_pentagons.append(master_id)
        else:
            if master["dimension"] != "D_loop" or master["shifted"] is not False:
                raise IntegralBasisSpecError(f"{master_id} must be unshifted in D_loop")
        if topology == "box":
            omitted_box_denominators.add(next(iter(denominator_set - set(propagators))))
        elif topology == "triangle":
            triangle_sets.add(frozenset(propagators))
        elif topology == "bubble":
            bubble_sets.add(frozenset(propagators))

    if topology_counts != {"pentagon": 1, "box": 5, "triangle": 10, "bubble": 5}:
        raise IntegralBasisSpecError("candidate basis topology counts must be 1/5/10/5")
    if shifted_pentagons != ["P5_Dplus2"]:
        raise IntegralBasisSpecError("P5_Dplus2 must be the unique shifted pentagon")
    if omitted_box_denominators != denominator_set:
        raise IntegralBasisSpecError("the five boxes must form the omit-one crossing orbit")
    expected_triangles = {
        frozenset((_DENOMINATORS[i], _DENOMINATORS[j], _DENOMINATORS[k]))
        for i in range(5)
        for j in range(i + 1, 5)
        for k in range(j + 1, 5)
    }
    if triangle_sets != expected_triangles:
        raise IntegralBasisSpecError("the triangle candidates must contain every 3-of-5 sector exactly once")
    expected_bubbles = {
        frozenset(("Y1", "Y3")),
        frozenset(("Y2", "Y4")),
        frozenset(("Y3", "Y5")),
        frozenset(("Y1", "Y4")),
        frozenset(("Y2", "Y5")),
    }
    if bubble_sets != expected_bubbles:
        raise IntegralBasisSpecError("the bubble candidates must be the five non-scaleless sectors")
    return ordered_ids


def _validate_sectors_and_quotient(data: Mapping[str, Any]) -> None:
    sectors = _mapping(data.get("sectors"), "sectors")
    if not _REQUIRED_SECTORS <= set(sectors):
        missing = sorted(_REQUIRED_SECTORS - set(sectors))
        raise IntegralBasisSpecError(f"sectors are missing: {missing}")
    for sector in _REQUIRED_SECTORS:
        _mapping(sectors[sector], f"sectors.{sector}")

    scaleless = _sequence(sectors["scaleless"].get("families"), "sectors.scaleless.families")
    scaleless_ids: set[str] = set()
    pairs: set[frozenset[str]] = set()
    for index, raw in enumerate(scaleless):
        family = _mapping(raw, f"sectors.scaleless.families[{index}]")
        _require_keys(family, {"id", "propagators", "reason"}, f"sectors.scaleless.families[{index}]")
        scaleless_ids.add(family["id"])
        pairs.add(frozenset(family["propagators"]))
    adjacent = {
        frozenset(("Y1", "Y2")),
        frozenset(("Y2", "Y3")),
        frozenset(("Y3", "Y4")),
        frozenset(("Y4", "Y5")),
        frozenset(("Y5", "Y1")),
    }
    if pairs != adjacent or len(scaleless_ids) != 5:
        raise IntegralBasisSpecError("scaleless sectors must be the five adjacent external bubbles")
    external_ids = set(
        _as_ids(
            _sequence(sectors["external_bubble"].get("families"), "sectors.external_bubble.families"),
            "sectors.external_bubble.families",
        )
    )
    if external_ids != scaleless_ids:
        raise IntegralBasisSpecError("external-bubble sector must reference the scaleless adjacent bubbles")
    tadpoles = _sequence(sectors["tadpole"].get("families"), "sectors.tadpole.families")
    if len(tadpoles) != 5:
        raise IntegralBasisSpecError("tadpole sector must list five routed descendants")

    quotient = _mapping(data.get("quotient"), "quotient")
    generators = frozenset(
        _as_ids(
            _sequence(quotient.get("relation_generators"), "quotient.relation_generators"),
            "quotient.relation_generators",
        )
    )
    if generators != _QUOTIENT_GENERATORS:
        raise IntegralBasisSpecError("Q_int must quotient by IBP, scaleless families, and propagator identities")
    if quotient.get("direct_overcomplete_comparison") != "FORBIDDEN":
        raise IntegralBasisSpecError("direct overcomplete comparison must be FORBIDDEN")
    if quotient.get("kernel_witness_required") is not True:
        raise IntegralBasisSpecError("quotient kernels require explicit witnesses")


def _validate_dimension_shift(data: Mapping[str, Any]) -> None:
    shift = _mapping(data.get("dimension_shift"), "dimension_shift")
    _require_keys(
        shift,
        {
            "normalization_id",
            "loop_measure",
            "extra_dimensional_sign",
            "mu_power_definition",
            "formula",
            "pochhammer_definition",
            "maps",
            "pentagon_mu2_target",
            "recurrence_status",
        },
        "dimension_shift",
    )
    if shift["extra_dimensional_sign"] != "tilde(ell)^2=-mu^2":
        raise IntegralBasisSpecError("dimension shift must freeze tilde(ell)^2=-mu^2")
    if shift["formula"] != "I_n^D[mu^(2r)]=(-epsilon)_r I_n^(D+2r)":
        raise IntegralBasisSpecError("dimension-shift normalization formula changed")
    maps = _sequence(shift["maps"], "dimension_shift.maps")
    expected = (
        (0, "1", 0),
        (1, "-epsilon", 2),
        (2, "(-epsilon)*(1-epsilon)", 4),
    )
    actual: list[tuple[Any, Any, Any]] = []
    for index, raw in enumerate(maps):
        item = _mapping(raw, f"dimension_shift.maps[{index}]")
        _require_keys(item, {"r", "factor", "dimension_shift"}, f"dimension_shift.maps[{index}]")
        actual.append((item["r"], item["factor"], item["dimension_shift"]))
    if tuple(actual) != expected:
        raise IntegralBasisSpecError("dimension-shift map entries r=0,1,2 are not normalized consistently")
    if shift["pentagon_mu2_target"] != "P5_Dplus2":
        raise IntegralBasisSpecError("mu^2 pentagons must target P5_Dplus2")


def _validate_precision(data: Mapping[str, Any], candidate_ids: tuple[str, ...]) -> None:
    precision = _mapping(data.get("epsilon_precision"), "epsilon_precision")
    exact = _mapping(precision.get("exact_in_epsilon"), "epsilon_precision.exact_in_epsilon")
    nlo = _mapping(precision.get("nlo_through_epsilon0"), "epsilon_precision.nlo_through_epsilon0")
    exact_ids = _as_ids(
        _sequence(exact.get("master_ids"), "epsilon_precision.exact_in_epsilon.master_ids"),
        "epsilon_precision.exact_in_epsilon.master_ids",
    )
    if exact.get("precision_id") != EXACT_PRECISION or exact.get("equality_status") != EXACT_PRECISION:
        raise IntegralBasisSpecError("exact-in-epsilon precision and equality status must be explicit")
    if exact.get("truncation") != "none" or exact.get("coefficient_representation") != "rational_function_in_epsilon":
        raise IntegralBasisSpecError("exact equality cannot use a truncated epsilon representation")
    if exact_ids != candidate_ids:
        raise IntegralBasisSpecError("the exact basis must retain every candidate master in canonical order")
    if "P5_Dplus2" not in exact_ids or exact.get("shifted_pentagon_policy") != "REQUIRED_RETAIN":
        raise IntegralBasisSpecError("the shifted pentagon cannot be silently deleted from exact equality")

    nlo_ids = _as_ids(
        _sequence(nlo.get("master_ids"), "epsilon_precision.nlo_through_epsilon0.master_ids"),
        "epsilon_precision.nlo_through_epsilon0.master_ids",
    )
    if nlo.get("precision_id") != NLO_PRECISION or nlo.get("equality_status") != "NLO_ORDER_ONLY":
        raise IntegralBasisSpecError("NLO precision must not reuse the exact equality status")
    if tuple(master_id for master_id in candidate_ids if master_id != "P5_Dplus2") != nlo_ids:
        raise IntegralBasisSpecError("the provisional NLO basis must differ only by its declared shifted pentagon")
    depth = _mapping(nlo.get("laurent_depth"), "epsilon_precision.nlo_through_epsilon0.laurent_depth")
    if depth.get("minimum_power") != -2 or depth.get("maximum_power") != 0:
        raise IntegralBasisSpecError("NLO Laurent depth must retain epsilon^-2 through epsilon^0")
    omitted = _sequence(nlo.get("omitted_terms"), "epsilon_precision.nlo_through_epsilon0.omitted_terms")
    if len(omitted) != 1:
        raise IntegralBasisSpecError("the NLO basis must explicitly record its one omitted shifted pentagon")
    omission = _mapping(omitted[0], "epsilon_precision.nlo_through_epsilon0.omitted_terms[0]")
    _require_keys(
        omission,
        {"master_id", "proposed_order", "no_pole_mixing_certificate_sha256", "omission_authorized"},
        "epsilon_precision.nlo_through_epsilon0.omitted_terms[0]",
    )
    if omission["master_id"] != "P5_Dplus2" or omission["proposed_order"] != "O(epsilon)":
        raise IntegralBasisSpecError("the NLO omission must identify the shifted pentagon and its proposed order")
    certificate = omission["no_pole_mixing_certificate_sha256"]
    authorized = omission["omission_authorized"]
    if authorized is True:
        _require_sha256(certificate, "shifted-pentagon no-pole-mixing certificate")
    elif authorized is not False or certificate is not None:
        raise IntegralBasisSpecError("an unauthorized NLO omission cannot carry a promotion certificate")
    if not authorized and nlo.get("status") != "BLOCKED_PENDING_SHIFTED_PENTAGON_PROOF":
        raise IntegralBasisSpecError("the provisional NLO basis must remain blocked pending its omission proof")
    result_codes = _mapping(precision.get("result_codes"), "epsilon_precision.result_codes")
    if set(result_codes) != {"P0", "P1", "P2"} or result_codes["P0"] == result_codes["P1"]:
        raise IntegralBasisSpecError("P0 exact and P1 NLO result codes must remain distinct")


def _validate_ordering_and_map(data: Mapping[str, Any], candidate_ids: tuple[str, ...]) -> None:
    ordering = _mapping(data.get("ibp_ordering"), "ibp_ordering")
    if tuple(ordering.get("topology_priority", ())) != ("pentagon", "box", "triangle", "bubble"):
        raise IntegralBasisSpecError("IBP topology ordering is not frozen")
    master_order = _as_ids(
        _sequence(ordering.get("canonical_master_order"), "ibp_ordering.canonical_master_order"),
        "ibp_ordering.canonical_master_order",
    )
    if master_order != candidate_ids:
        raise IntegralBasisSpecError("IBP master order must equal the exact candidate order")

    reduction = _mapping(data.get("overcomplete_to_canonical_map"), "overcomplete_to_canonical_map")
    source = _mapping(reduction.get("source_space"), "overcomplete_to_canonical_map.source_space")
    target = _mapping(reduction.get("target_space"), "overcomplete_to_canonical_map.target_space")
    exact = _mapping(data["epsilon_precision"]["exact_in_epsilon"], "epsilon_precision.exact_in_epsilon")
    if source.get("representation") != "overcomplete_integrand_coefficients":
        raise IntegralBasisSpecError("reduction source must be explicitly overcomplete")
    if target.get("representation") != "canonical_mi_vector" or target.get("basis_id") != exact.get("basis_id"):
        raise IntegralBasisSpecError("reduction target must be the exact canonical MI vector")
    if reduction.get("direct_overcomplete_comparison") != "FORBIDDEN":
        raise IntegralBasisSpecError("the reduction map must forbid direct overcomplete comparison")
    if reduction.get("comparison_policy") != "APPLY_CERTIFIED_MAP_BEFORE_COMPARISON":
        raise IntegralBasisSpecError("overcomplete coefficients must pass through a certified map")
    if reduction.get("status") != "BLOCKED_PENDING_FIVE_POINT_IBP":
        raise IntegralBasisSpecError("the production reduction map cannot be promoted before the family IBP run")
    if reduction.get("ibp_reduction_entries") is not None or reduction.get("reduction_certificate_sha256") is not None:
        raise IntegralBasisSpecError("unrun five-point IBP cannot publish production reduction entries")
    seed = _mapping(reduction.get("structural_identity_seed"), "overcomplete_to_canonical_map.structural_identity_seed")
    if seed.get("status") != "NOT_A_REDUCTION_CERTIFICATE":
        raise IntegralBasisSpecError("the structural identity seed must not masquerade as a reduction certificate")
    entries = _sequence(seed.get("entries"), "overcomplete_to_canonical_map.structural_identity_seed.entries")
    seen: list[str] = []
    for index, raw in enumerate(entries):
        entry = _mapping(raw, f"structural_identity_seed.entries[{index}]")
        _require_keys(entry, {"source_component", "target_master", "coefficient"}, f"structural_identity_seed.entries[{index}]")
        target_id = entry["target_master"]
        if entry["source_component"] != f"canonical:{target_id}" or entry["coefficient"] != "1":
            raise IntegralBasisSpecError("structural identity entries must be canonical one-to-one seeds")
        seen.append(target_id)
    if tuple(seen) != candidate_ids:
        raise IntegralBasisSpecError("structural identity seed must cover the canonical order exactly once")


def _validate_backend(data: Mapping[str, Any]) -> None:
    backend = _mapping(data.get("ibp_backend"), "ibp_backend")
    if backend.get("deployment_status") != "DEPLOYED_UPSTREAM_TESTS_PASSED":
        raise IntegralBasisSpecError("the pinned local IBP backend deployment status changed")
    if backend.get("project_family_status") != "NOT_YET_RUN":
        raise IntegralBasisSpecError("this spec is valid only before the five-point family run")
    if backend.get("master_list_status") != "CANDIDATE_NOT_IBP_CERTIFIED":
        raise IntegralBasisSpecError(
            "the master list must remain CANDIDATE_NOT_IBP_CERTIFIED without a five-point rank certificate"
        )
    if backend.get("rank_certificate_sha256") is not None:
        raise IntegralBasisSpecError("NOT_YET_RUN cannot carry a five-point rank certificate")
    dual = _mapping(backend.get("dual_reduction"), "ibp_backend.dual_reduction")
    if dual.get("status") != "BLOCKED":
        raise IntegralBasisSpecError("dual reduction must remain BLOCKED before the five-point IBP run")

    primary = _mapping(backend.get("primary"), "ibp_backend.primary")
    if primary.get("name") != "Kira" or primary.get("version") != "3.1":
        raise IntegralBasisSpecError("primary backend must record local Kira 3.1")
    if primary.get("git_commit") != "5760f42f8decd7eb5474c780db75b5e5e7b450a0":
        raise IntegralBasisSpecError("Kira commit does not match the deployed backend")
    _require_sha256(primary.get("binary_sha256"), "ibp_backend.primary.binary_sha256")
    if primary["binary_sha256"] != "ff7f5c1150905b813a63d85d47f986bd14a06516b1c32b7ab2c5ad4449c787ba":
        raise IntegralBasisSpecError("Kira binary hash does not match the deployment record")

    dependencies = _mapping(backend.get("dependencies"), "ibp_backend.dependencies")
    for name in ("FireFly", "FLINT", "Fermat"):
        _mapping(dependencies.get(name), f"ibp_backend.dependencies.{name}")
    firefly = dependencies["FireFly"]
    if firefly.get("git_commit") != "72e9e3cd1b05e2ba56edd7dbe0725251df8cb256":
        raise IntegralBasisSpecError("FireFly commit does not match the deployment record")
    if dependencies["FLINT"].get("version") != "2.8.4":
        raise IntegralBasisSpecError("FLINT version does not match the deployment record")
    if dependencies["Fermat"].get("version") != "7.9b":
        raise IntegralBasisSpecError("Fermat version does not match the deployment record")
    _require_sha256(dependencies["Fermat"].get("binary_sha256"), "ibp_backend.dependencies.Fermat.binary_sha256")
    if dependencies["Fermat"]["binary_sha256"] != "cca7f136820e21be0b9f8a23a0efe9289ce62e59d0e88702150809d9815dfc2d":
        raise IntegralBasisSpecError("Fermat binary hash does not match the deployment record")


def validate_integral_basis_mapping(value: Mapping[str, Any]) -> None:
    """Validate schema and cross-field invariants without mutating *value*."""

    data = _mapping(value, "root")
    _require_keys(
        data,
        {
            "schema_version",
            "spec_id",
            "coefficient_field",
            "routing",
            "candidate_masters",
            "sectors",
            "quotient",
            "ibp_ordering",
            "dimension_shift",
            "epsilon_precision",
            "overcomplete_to_canonical_map",
            "ibp_backend",
        },
        "root",
    )
    if data["schema_version"] != 1 or data["spec_id"] != "5pt-canonical-integral-basis-v1":
        raise IntegralBasisSpecError("unsupported integral-basis schema/spec identifier")
    coefficient_field = _mapping(data["coefficient_field"], "coefficient_field")
    if coefficient_field.get("epsilon_symbol") != "epsilon" or coefficient_field.get("loop_dimension") != "D_loop=4-2*epsilon":
        raise IntegralBasisSpecError("coefficient field and epsilon dimension are inconsistent")
    _validate_routing(data)
    candidate_ids = _validate_master_list(data)
    _validate_sectors_and_quotient(data)
    _validate_dimension_shift(data)
    _validate_precision(data, candidate_ids)
    _validate_ordering_and_map(data, candidate_ids)
    _validate_backend(data)


@dataclass(frozen=True, slots=True)
class IntegralBasisSpec:
    """Deeply immutable, content-addressed integral-basis specification."""

    _canonical_content: str = field(repr=False)
    _content_sha256: str
    _data: Mapping[str, Any] = field(repr=False)

    @classmethod
    def from_mapping(cls, value: Mapping[str, Any]) -> "IntegralBasisSpec":
        owned = _plain_owned(value)
        validate_integral_basis_mapping(owned)
        canonical = _canonical_json(owned)
        digest = sha256(canonical.encode("utf-8")).hexdigest()
        return cls(canonical, digest, _freeze(owned))

    @classmethod
    def from_file(cls, path: str | Path) -> "IntegralBasisSpec":
        return load_integral_basis_spec(path)

    @property
    def stable_hash(self) -> str:
        return self._content_sha256

    @property
    def content_sha256(self) -> str:
        return self._content_sha256

    @property
    def data(self) -> Mapping[str, Any]:
        return self._data

    @property
    def spec_id(self) -> str:
        return str(self._data["spec_id"])

    @property
    def candidate_master_ids(self) -> tuple[str, ...]:
        return tuple(master["id"] for master in self._data["candidate_masters"]["masters"])

    @property
    def exact_master_ids(self) -> tuple[str, ...]:
        return tuple(self._data["epsilon_precision"]["exact_in_epsilon"]["master_ids"])

    @property
    def nlo_master_ids(self) -> tuple[str, ...]:
        return tuple(self._data["epsilon_precision"]["nlo_through_epsilon0"]["master_ids"])

    def to_dict(self) -> dict[str, Any]:
        return _thaw(self._data)

    def verify_integrity(self) -> None:
        """Revalidate content and its stored digest (useful at trust boundaries)."""

        live = _thaw(self._data)
        validate_integral_basis_mapping(live)
        canonical = _canonical_json(live)
        digest = sha256(canonical.encode("utf-8")).hexdigest()
        if canonical != self._canonical_content or digest != self._content_sha256:
            raise IntegralBasisSpecError("integral-basis object failed its content-integrity check")

    def __getitem__(self, key: str) -> Any:
        return self._data[key]


def load_integral_basis_spec(path: str | Path) -> IntegralBasisSpec:
    """Load and validate a YAML :class:`IntegralBasisSpec`."""

    source = Path(path)
    try:
        payload = yaml.load(source.read_text(encoding="utf-8"), Loader=_UniqueKeyLoader)
    except (OSError, yaml.YAMLError) as exc:
        raise IntegralBasisSpecError(f"cannot load integral-basis spec {source}: {exc}") from exc
    if not isinstance(payload, Mapping):
        raise IntegralBasisSpecError(f"integral-basis spec {source} must contain a YAML mapping")
    return IntegralBasisSpec.from_mapping(payload)


def integral_basis_spec_hash(value: IntegralBasisSpec | Mapping[str, Any]) -> str:
    """Return the stable scientific content hash for a spec or raw mapping."""

    if isinstance(value, IntegralBasisSpec):
        value.verify_integrity()
        return value.stable_hash
    return IntegralBasisSpec.from_mapping(value).stable_hash


def _vector_fields(vector: Mapping[str, Any], label: str) -> tuple[str, str, str, Mapping[str, Any]]:
    representation = vector.get("representation")
    basis_id = vector.get("basis_id")
    precision_id = vector.get("precision_id")
    components = vector.get("components")
    if representation != "canonical_mi_vector":
        raise IntegralComparisonError(
            f"{label} is {representation!r}, not a canonical_mi_vector; apply the certified "
            "overcomplete-to-canonical map before comparison"
        )
    if not isinstance(basis_id, str) or not isinstance(precision_id, str):
        raise IntegralComparisonError(f"{label} must declare basis_id and precision_id")
    if not isinstance(components, Mapping):
        raise IntegralComparisonError(f"{label}.components must be a mapping")
    return representation, basis_id, precision_id, components


def require_canonical_comparison(
    spec: IntegralBasisSpec,
    left: Mapping[str, Any],
    right: Mapping[str, Any],
    *,
    precision_id: str,
) -> tuple[str, ...]:
    """Validate the structural preconditions for comparing two MI vectors.

    This function does not claim that the candidate basis is IBP certified; it
    only prevents representation or precision mismatches at the comparison
    boundary.  Components must be explicit, including exact zeros, so the
    shifted pentagon cannot disappear through sparse-vector convention.
    """

    spec.verify_integrity()
    if precision_id not in {EXACT_PRECISION, NLO_PRECISION}:
        raise IntegralComparisonError(f"unknown precision_id {precision_id!r}")
    _, left_basis, left_precision, left_components = _vector_fields(left, "left")
    _, right_basis, right_precision, right_components = _vector_fields(right, "right")
    if left_precision != precision_id or right_precision != precision_id:
        raise IntegralComparisonError("vector precision does not match the requested comparison precision")
    precision_key = "exact_in_epsilon" if precision_id == EXACT_PRECISION else "nlo_through_epsilon0"
    regime = spec["epsilon_precision"][precision_key]
    expected_basis = regime["basis_id"]
    expected_ids = tuple(regime["master_ids"])
    if left_basis != expected_basis or right_basis != expected_basis:
        raise IntegralComparisonError("vectors use a different canonical basis")
    if set(left_components) != set(expected_ids) or set(right_components) != set(expected_ids):
        raise IntegralComparisonError(
            "canonical vectors must explicitly contain every master component in the selected precision regime"
        )
    if precision_id == NLO_PRECISION and regime["status"] != "READY":
        raise IntegralComparisonError(
            "NLO basis is blocked until the shifted-pentagon no-pole-mixing certificate is present"
        )
    return expected_ids


def validate_zero_claim(spec: IntegralBasisSpec, claim: Mapping[str, Any]) -> None:
    """Validate, but do not prove, an integral-vector zero/equivalence claim."""

    spec.verify_integrity()
    precision_id = claim.get("precision_id")
    result_code = claim.get("result_code")
    statement = claim.get("vanishing_statement")
    component_ids = claim.get("component_ids")
    if not isinstance(component_ids, (list, tuple)):
        raise IntegralComparisonError("zero claim must list component_ids explicitly")

    if precision_id == EXACT_PRECISION:
        if result_code != "P0":
            raise IntegralComparisonError("exact-in-epsilon zero claims must use result code P0")
        if statement != EXACT_ZERO_STATEMENT:
            raise IntegralComparisonError(
                "O(epsilon) or truncated vanishing is not exact zero; P0 requires an identically-zero rational function"
            )
        if tuple(component_ids) != spec.exact_master_ids:
            raise IntegralComparisonError("P0 must include the complete exact basis, including P5_Dplus2")
        return

    if precision_id == NLO_PRECISION:
        if result_code != "P1" or statement != NLO_ZERO_STATEMENT:
            raise IntegralComparisonError("NLO zero claims must use P1 and ZERO_THROUGH_EPSILON0")
        regime = spec["epsilon_precision"]["nlo_through_epsilon0"]
        if regime["status"] != "READY":
            raise IntegralComparisonError(
                "P1 is blocked: shifted-pentagon omission lacks a no-pole-mixing certificate"
            )
        if tuple(component_ids) != spec.nlo_master_ids:
            raise IntegralComparisonError("P1 component list does not match the NLO basis")
        return

    raise IntegralComparisonError(f"unknown zero-claim precision {precision_id!r}")


def build_kira_integralfamilies_config(spec: IntegralBasisSpec) -> dict[str, Any]:
    """Build a side-effect-free Kira ``integralfamilies.yaml`` payload.

    The returned topology config is only an adapter input.  It deliberately
    contains no master list and therefore cannot be mistaken for an IBP rank
    certificate.
    """

    spec.verify_integrity()
    routing = spec["routing"]
    propagators: list[list[str]] = []
    for denominator in routing["denominators"]:
        shift = denominator["shift_from_ell_1"].split("=")[0]
        momentum = "ell_1" if shift == "0" else f"ell_1+{shift}"
        propagators.append([momentum, 0])
    return {
        "integralfamilies": [
            {
                "name": routing["family_id"],
                "loop_momenta": ["ell_1"],
                "top_level_sectors": [31],
                "propagators": propagators,
            }
        ]
    }


def build_kira_kinematics_config(spec: IntegralBasisSpec) -> dict[str, Any]:
    """Build the generic massless five-point Kira ``kinematics.yaml`` payload.

    The scalar products are expressed in the cyclic coordinates
    ``s12,s23,s34,s45,s51`` after eliminating ``k5`` by momentum conservation.
    They are polynomial identities, so this generator does not choose a
    numerical phase-space point.
    """

    spec.verify_integrity()
    if tuple(spec["routing"]["external_order"]) != ("k1", "k2", "k3", "k4", "k5"):
        raise IntegralBasisSpecError("Kira adapter requires the frozen k1..k5 adjacent routing")
    return {
        "kinematics": {
            "incoming_momenta": ["k1", "k2", "k3", "k4", "k5"],
            "outgoing_momenta": [],
            "momentum_conservation": ["k5", "-k1-k2-k3-k4"],
            "kinematic_invariants": [
                ["s12", 2],
                ["s23", 2],
                ["s34", 2],
                ["s45", 2],
                ["s51", 2],
            ],
            "scalarproduct_rules": [
                [["k1", "k1"], 0],
                [["k2", "k2"], 0],
                [["k3", "k3"], 0],
                [["k4", "k4"], 0],
                [["k5", "k5"], 0],
                [["k1", "k2"], "s12/2"],
                [["k2", "k3"], "s23/2"],
                [["k3", "k4"], "s34/2"],
                [["k1", "k3"], "(s45-s12-s23)/2"],
                [["k2", "k4"], "(s51-s23-s34)/2"],
                [["k1", "k4"], "(s23-s45-s51)/2"],
            ],
            "symbol_to_replace_by_one": "s12",
        }
    }


def build_kira_rank_probe_jobs(
    spec: IntegralBasisSpec,
    *,
    r: int = 7,
    s: int = 2,
    d: int = 2,
) -> dict[str, Any]:
    """Build a Kira 3.1 master-discovery job without running it.

    ``run_initiate: true`` asks Kira to discover and write its ``masters``
    file; this job deliberately omits triangular reduction and back
    substitution.  The seed depths are explicit
    parameters because their sufficiency must itself be audited before a rank
    result can promote this spec.  A Kira list in ``D_loop`` also still needs
    the declared dimension-shift map before comparison with ``P5_Dplus2``.
    """

    spec.verify_integrity()
    if any(isinstance(value, bool) or not isinstance(value, int) for value in (r, s, d)):
        raise ValueError("Kira seed depths r, s, and d must be integers")
    if r < 5 or s < 0 or d < 0:
        raise ValueError("Kira rank probe requires r>=5, s>=0, and d>=0")
    family = spec["routing"]["family_id"]
    seed = {"topologies": [family], "sectors": [31], "r": r, "s": s, "d": d}
    return {
        "jobs": [
            {
                "reduce_sectors": {
                    "reduce": [dict(seed)],
                    "select_integrals": {"select_mandatory_recursively": [dict(seed)]},
                    "run_initiate": True,
                }
            }
        ]
    }


def build_kira_rank_probe_inputs(
    spec: IntegralBasisSpec,
    *,
    r: int = 7,
    s: int = 2,
    d: int = 2,
) -> dict[str, dict[str, Any]]:
    """Return all three file payloads needed for a Kira five-point rank probe."""

    return {
        "config/integralfamilies.yaml": build_kira_integralfamilies_config(spec),
        "config/kinematics.yaml": build_kira_kinematics_config(spec),
        "jobs.yaml": build_kira_rank_probe_jobs(spec, r=r, s=s, d=d),
    }


__all__ = [
    "EXACT_PRECISION",
    "EXACT_ZERO_STATEMENT",
    "IntegralBasisSpec",
    "IntegralBasisSpecError",
    "IntegralComparisonError",
    "NLO_PRECISION",
    "NLO_ZERO_STATEMENT",
    "build_kira_integralfamilies_config",
    "build_kira_kinematics_config",
    "build_kira_rank_probe_inputs",
    "build_kira_rank_probe_jobs",
    "integral_basis_spec_hash",
    "load_integral_basis_spec",
    "require_canonical_comparison",
    "validate_integral_basis_mapping",
    "validate_zero_claim",
]
