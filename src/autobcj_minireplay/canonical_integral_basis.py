"""Certified canonical five-point scalar-integral basis, version 2.

The historical ``integral_basis_5pt.yaml`` remains the immutable candidate-v1
input used by the Kira and FIRE runs.  This module builds a new derived spec and
certificate instead of rewriting that history.  Promotion is deliberately
factorised into two claims:

* Kira 3.1 and FIRE 6.5.2 independently agree on the same-D rank-11 basis and
  every one of the ten explicit triangle reductions after the derived
  ``D_i=-Y_i`` bridge;
* the replacement of ``P5_sameD`` by ``P5_Dplus2`` and five boxes is the exact
  BDK dimension recurrence regenerated from the inverse kinematic matrix.

The strict verifier first reruns both upstream bundle verifiers from their raw
outputs, regenerates the BDK recurrence, and only then rebuilds every v2
artifact in memory.  Consequently, rehashing a tampered downstream claim does
not make it valid.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from hashlib import sha256
import json
from pathlib import Path
import re
from types import MappingProxyType
from typing import Any, Mapping, Sequence

import yaml

from .artifact_dag import (
    canonical_json_hash,
    make_artifact,
    make_bundle_manifest,
    read_artifact,
    verify_bundle_manifest,
    write_artifact,
)
from .fire_independent_reduction import (
    DUAL_CERTIFICATE_PATH as FIRE_DUAL_CERTIFICATE_PATH,
    FIRE_CERTIFICATE_PATH,
    MANIFEST_NAME as FIRE_MANIFEST_NAME,
    verify_fire_independent_reduction_bundle,
)
from .integral_basis import load_integral_basis_spec
from .kira_explicit_reduction import (
    CANONICAL_MAP_CERTIFICATE_PATH as KIRA_CANONICAL_MAP_CERTIFICATE_PATH,
    MANIFEST_NAME as KIRA_MANIFEST_NAME,
    REDUCTION_CERTIFICATE_PATH as KIRA_REDUCTION_CERTIFICATE_PATH,
    SHIFT_CERTIFICATE_PATH,
    build_same_d_targets,
    derive_dimension_shift_certificate,
    verify_kira_explicit_reduction_bundle,
)


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_V1_SPEC_PATH = REPOSITORY_ROOT / "specs" / "integral_basis_5pt.yaml"
DEFAULT_V2_SPEC_PATH = REPOSITORY_ROOT / "specs" / "canonical_integral_basis_5pt_v2.yaml"
DEFAULT_ARTIFACT_ROOT = REPOSITORY_ROOT / "artifacts"

EXPECTED_V1_STABLE_HASH = "e1f959aba11575d5a15bbdd06a8919c4e71ed3a1908909995eba458f2a6793dd"
EXPECTED_V1_FILE_HASH = "b11aab431591ffb136e0fef20215fae1e0f9c0c012aa3ec60d77c45d034fe777"

V1_SNAPSHOT_PATH = "integral-basis-v2/dag/historical_candidate_v1_snapshot.json"
V2_SPEC_ARTIFACT_PATH = "integral-basis-v2/dag/canonical_integral_basis_v2_spec.json"
KIRA_EVIDENCE_PATH = "integral-basis-v2/dag/kira_same_D_evidence_snapshot.json"
FIRE_EVIDENCE_PATH = "integral-basis-v2/dag/fire_dual_same_D_evidence_snapshot.json"
SHIFT_EVIDENCE_PATH = "integral-basis-v2/dag/bdk_dimension_shift_evidence_snapshot.json"
CERTIFICATE_PATH = "integral-basis-v2/certificates/CanonicalIntegralBasisV2Certificate.json"
MANIFEST_NAME = "canonical_integral_basis_v2_bundle.json"

EXACT_PRECISION = "EXACT_IN_EPSILON"
NLO_PRECISION = "NLO_THROUGH_EPS0"
EXACT_BASIS_ID = "exact_shifted_scalar_5pt_v2"
SAME_D_BASIS_ID = "same_D_scalar_5pt_dual_ibp_v2"
SOURCE_IDS = (
    "P5_sameD",
    "B4_hat1",
    "B4_hat2",
    "B4_hat3",
    "B4_hat4",
    "B4_hat5",
    "T3_123",
    "T3_124",
    "T3_125",
    "T3_134",
    "T3_135",
    "T3_145",
    "T3_234",
    "T3_235",
    "T3_245",
    "T3_345",
    "U2_13",
    "U2_24",
    "U2_35",
    "U2_14",
    "U2_25",
)
TRIANGLE_IDS = SOURCE_IDS[6:16]
SAME_D_MASTER_IDS = (
    "P5_sameD",
    "B4_hat1",
    "B4_hat2",
    "B4_hat3",
    "B4_hat4",
    "B4_hat5",
    "U2_13",
    "U2_24",
    "U2_35",
    "U2_14",
    "U2_25",
)
EXACT_MASTER_IDS = ("P5_Dplus2", *SAME_D_MASTER_IDS[1:])

_SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
_COEFFICIENT_CHARS_RE = re.compile(r"[0-9A-Za-z_()+\-*/^\s]+\Z")
_IDENTIFIER_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_COEFFICIENT_SYMBOLS = frozenset(
    ("d", "D_loop", "s12", "s23", "s34", "s45", "s51")
)
GENERIC_LOCALIZATION_DOMAIN = (
    "(D_loop-4)*s12*s23*s34*s45*s51*(s12-s34)*(s12-s45)*"
    "(s23-s45)*(s23-s51)*(s34-s51) != 0"
)


class CanonicalIntegralBasisError(ValueError):
    """Raised when the v2 spec, evidence, DAG, or comparison is invalid."""


class _UniqueKeyLoader(yaml.SafeLoader):
    pass


def _construct_unique_mapping(
    loader: _UniqueKeyLoader, node: yaml.MappingNode, deep: bool = False
) -> dict[Any, Any]:
    result: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in result:
            raise CanonicalIntegralBasisError(f"duplicate YAML key: {key!r}")
        result[key] = loader.construct_object(value_node, deep=deep)
    return result


_UniqueKeyLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_unique_mapping
)


def _file_hash(path: Path) -> str:
    digest = sha256()
    try:
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(block)
    except OSError as exc:
        raise CanonicalIntegralBasisError(f"cannot hash {path}: {exc}") from exc
    return digest.hexdigest()


def _plain(value: Any, where: str = "root") -> Any:
    if isinstance(value, Mapping):
        result: dict[str, Any] = {}
        for key, child in value.items():
            if not isinstance(key, str):
                raise CanonicalIntegralBasisError(f"{where} contains a non-string key")
            result[key] = _plain(child, f"{where}.{key}")
        return result
    if isinstance(value, (list, tuple)):
        return [_plain(child, f"{where}[{index}]") for index, child in enumerate(value)]
    if value is None or isinstance(value, (str, int, bool)):
        return value
    if isinstance(value, float):
        if value != value or value in (float("inf"), float("-inf")):
            raise CanonicalIntegralBasisError(f"{where} contains a non-finite float")
        return value
    raise CanonicalIntegralBasisError(f"{where} contains unsupported {type(value).__name__}")


def _freeze(value: Any) -> Any:
    if isinstance(value, Mapping):
        return MappingProxyType({key: _freeze(child) for key, child in value.items()})
    if isinstance(value, list):
        return tuple(_freeze(child) for child in value)
    return value


def _thaw(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): _thaw(child) for key, child in value.items()}
    if isinstance(value, tuple):
        return [_thaw(child) for child in value]
    return value


def _mapping(value: Any, where: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise CanonicalIntegralBasisError(f"{where} must be a mapping")
    return value


def _sequence(value: Any, where: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, (list, tuple)):
        raise CanonicalIntegralBasisError(f"{where} must be a sequence")
    return value


def _require_hash(value: Any, where: str) -> str:
    if not isinstance(value, str) or _SHA256_RE.fullmatch(value) is None:
        raise CanonicalIntegralBasisError(f"{where} must be a lowercase SHA-256")
    return value


def _ids(value: Any, where: str) -> tuple[str, ...]:
    result: list[str] = []
    for index, item in enumerate(_sequence(value, where)):
        if not isinstance(item, str) or not item:
            raise CanonicalIntegralBasisError(f"{where}[{index}] must be a nonempty string")
        result.append(item)
    if len(result) != len(set(result)):
        raise CanonicalIntegralBasisError(f"{where} contains duplicate identifiers")
    return tuple(result)


def _entry_map(value: Any, where: str) -> dict[str, dict[str, str]]:
    entries: dict[str, dict[str, str]] = {}
    for index, raw_entry in enumerate(_sequence(value, where)):
        entry = _mapping(raw_entry, f"{where}[{index}]")
        if set(entry) != {"source_id", "terms"}:
            raise CanonicalIntegralBasisError(f"{where}[{index}] has invalid fields")
        source_id = entry["source_id"]
        if not isinstance(source_id, str) or source_id in entries:
            raise CanonicalIntegralBasisError(f"{where} source ids must be unique strings")
        terms: dict[str, str] = {}
        for term_index, raw_term in enumerate(_sequence(entry["terms"], f"{where}[{index}].terms")):
            term = _mapping(raw_term, f"{where}[{index}].terms[{term_index}]")
            if set(term) != {"target_master", "coefficient"}:
                raise CanonicalIntegralBasisError(f"{where}[{index}] term has invalid fields")
            target = term["target_master"]
            coefficient = term["coefficient"]
            if not isinstance(target, str) or target in terms:
                raise CanonicalIntegralBasisError(f"{source_id} repeats an invalid target")
            if not isinstance(coefficient, str) or not coefficient:
                raise CanonicalIntegralBasisError(f"{source_id}->{target} has an empty coefficient")
            terms[target] = coefficient
        if not terms:
            raise CanonicalIntegralBasisError(f"{source_id} has an empty reduction")
        entries[source_id] = terms
    return entries


def _validate_identity(entries: Mapping[str, Mapping[str, str]], source_ids: Sequence[str]) -> None:
    for source_id in source_ids:
        if entries.get(source_id) != {source_id: "1"}:
            raise CanonicalIntegralBasisError(f"{source_id} must be an explicit identity entry")


def _compose_maps(
    same_d: Mapping[str, Mapping[str, str]],
    shift: Mapping[str, Mapping[str, str]],
) -> dict[str, dict[str, str]]:
    """Compose the frozen maps without symbolic guesswork.

    Every second-stage row except ``P5_sameD`` is an identity.  The first-stage
    pentagon row is also an identity.  Enforcing these facts before composition
    means no expression parser or hidden expected coefficient is needed here.
    """

    _validate_identity(shift, SAME_D_MASTER_IDS[1:])
    if same_d.get("P5_sameD") != {"P5_sameD": "1"}:
        raise CanonicalIntegralBasisError("P5_sameD must enter the dimension recurrence with coefficient 1")
    result: dict[str, dict[str, str]] = {}
    for source_id in SOURCE_IDS:
        row = same_d[source_id]
        output: dict[str, str] = {}
        for intermediate, coefficient in row.items():
            if intermediate == "P5_sameD":
                if coefficient != "1":
                    raise CanonicalIntegralBasisError("nonunit P5_sameD composition is unsupported")
                output.update(shift[intermediate])
            else:
                if shift.get(intermediate) != {intermediate: "1"}:
                    raise CanonicalIntegralBasisError(f"{intermediate} shift row is not an identity")
                output[intermediate] = coefficient
        result[source_id] = output
    return result


def derive_map_denominator_alphabet(value: Mapping[str, Any]) -> tuple[str, ...]:
    """Factor every coefficient denominator into monic irreducibles over Q.

    FIRE/Kira's ``d`` is first identified with ``D_loop``.  Constants are
    units and are omitted.  This is the live source of the spec's localization
    alphabet; no hand-selected denominator list enters the derivation.
    """

    try:
        import sympy as sp
    except ImportError as exc:  # pragma: no cover - exact toolchain pins sympy
        raise CanonicalIntegralBasisError(
            "sympy is required to derive the canonical-map denominator alphabet"
        ) from exc
    symbol_names = ("D_loop", "s12", "s23", "s34", "s45", "s51")
    ordered_symbols = sp.symbols(" ".join(symbol_names))
    symbols = dict(zip(symbol_names, ordered_symbols))
    symbols["d"] = symbols["D_loop"]
    factors: set[str] = set()
    for map_name in (
        "candidate_to_same_D_map",
        "same_D_to_shifted_map",
        "candidate_to_shifted_map",
    ):
        reduction = _mapping(value.get(map_name), map_name)
        for raw_entry in _sequence(reduction.get("entries"), f"{map_name}.entries"):
            entry = _mapping(raw_entry, f"{map_name}.entries[]")
            for raw_term in _sequence(entry.get("terms"), f"{map_name}.entries[].terms"):
                term = _mapping(raw_term, f"{map_name}.entries[].terms[]")
                expression = term.get("coefficient")
                if not isinstance(expression, str):
                    raise CanonicalIntegralBasisError("map coefficient must be a string")
                compact = re.sub(r"\s+", "", expression)
                identifiers = set(_IDENTIFIER_RE.findall(compact))
                if (
                    not compact
                    or _COEFFICIENT_CHARS_RE.fullmatch(compact) is None
                    or not identifiers <= _COEFFICIENT_SYMBOLS
                ):
                    raise CanonicalIntegralBasisError(
                        f"unsupported map coefficient syntax: {expression!r}"
                    )
                try:
                    rational = sp.cancel(
                        sp.sympify(compact.replace("^", "**"), locals=symbols, evaluate=True)
                    )
                except Exception as exc:
                    raise CanonicalIntegralBasisError(
                        f"cannot parse map coefficient {expression!r}: {exc}"
                    ) from exc
                if rational.free_symbols - set(ordered_symbols):
                    raise CanonicalIntegralBasisError("map coefficient contains an undeclared symbol")
                numerator, denominator = sp.fraction(rational)
                if denominator == 0 or not numerator.is_polynomial(*ordered_symbols):
                    raise CanonicalIntegralBasisError("map coefficient is not a rational function")
                if not denominator.is_polynomial(*ordered_symbols):
                    raise CanonicalIntegralBasisError("map coefficient denominator is not polynomial")
                _, factor_powers = sp.factor_list(denominator)
                for factor, _power in factor_powers:
                    polynomial = sp.Poly(factor, *ordered_symbols, domain="QQ").monic()
                    factors.add(sp.sstr(polynomial.as_expr(), order="lex"))
    return tuple(sorted(factors))


def validate_canonical_integral_basis_v2_mapping(value: Mapping[str, Any]) -> None:
    data = _mapping(value, "root")
    required = {
        "schema_version",
        "spec_id",
        "historical_source",
        "scope",
        "coefficient_field",
        "candidate_source_order",
        "same_D_basis",
        "fire_denominator_bridge",
        "candidate_to_same_D_map",
        "same_D_to_shifted_map",
        "candidate_to_shifted_map",
        "exact_shifted_basis",
        "epsilon_precision",
        "comparison_policy",
        "evidence",
    }
    missing = sorted(required - set(data))
    if missing:
        raise CanonicalIntegralBasisError(f"root is missing required keys: {missing}")
    if data["schema_version"] != 2 or data["spec_id"] != "5pt-canonical-integral-basis-v2":
        raise CanonicalIntegralBasisError("unsupported canonical integral-basis v2 identifier")

    historical = _mapping(data["historical_source"], "historical_source")
    if historical.get("spec_id") != "5pt-canonical-integral-basis-v1":
        raise CanonicalIntegralBasisError("v2 must identify its candidate-v1 history")
    if historical.get("stable_content_sha256") != EXPECTED_V1_STABLE_HASH:
        raise CanonicalIntegralBasisError("historical v1 stable hash changed")
    if historical.get("file_sha256") != EXPECTED_V1_FILE_HASH:
        raise CanonicalIntegralBasisError("historical v1 file hash changed")
    if historical.get("preservation_policy") != "IMMUTABLE_HISTORICAL_CANDIDATE_NOT_EDITED_BY_V2":
        raise CanonicalIntegralBasisError("historical preservation policy is not frozen")

    scope = _mapping(data["scope"], "scope")
    if scope.get("source_count") != 21 or scope.get("exact_target_count") != 11:
        raise CanonicalIntegralBasisError("v2 scope must be the 21-to-11 scalar reduction")
    if scope.get("graph_or_numerator_integration_claimed") is not False or scope.get("gate1_claimed") is not False:
        raise CanonicalIntegralBasisError("the integral-basis certificate cannot claim graph integration or Gate 1")
    if scope.get("generic_kinematic_domain") != GENERIC_LOCALIZATION_DOMAIN:
        raise CanonicalIntegralBasisError("all map denominator hypersurfaces must be excluded generically")
    denominator_scope = _mapping(scope.get("denominator_alphabet"), "scope.denominator_alphabet")
    if denominator_scope.get("derivation") != "GENERATED_FROM_ALL_MAP_COEFFICIENT_DENOMINATORS_AFTER_d_TO_D_loop":
        raise CanonicalIntegralBasisError("denominator alphabet must be generated from every map coefficient")
    if denominator_scope.get("canonicalization") != "MONIC_IRREDUCIBLE_Q_POLYNOMIALS":
        raise CanonicalIntegralBasisError("denominator-factor canonicalization changed")
    if denominator_scope.get("specialization_policy") != "REQUIRE_LIMIT_OR_ALTERNATE_BASIS_CERTIFICATE_ON_ANY_ZERO_FACTOR":
        raise CanonicalIntegralBasisError("singular specializations need a limit or alternate-basis certificate")
    if denominator_scope.get("direct_D_loop_4_substitution") != "FORBIDDEN_SINGULAR_SPECIALIZATION":
        raise CanonicalIntegralBasisError("direct D_loop=4 substitution must remain forbidden")
    if denominator_scope.get("D_loop_4_minus_2epsilon_policy") != "REDUCE_AS_RATIONAL_FUNCTION_THEN_TAKE_CONTROLLED_LAURENT_LIMIT":
        raise CanonicalIntegralBasisError("D_loop=4-2epsilon requires a controlled Laurent limit")

    raw_sources = _sequence(data["candidate_source_order"], "candidate_source_order")
    if len(raw_sources) != 21:
        raise CanonicalIntegralBasisError("candidate_source_order must contain 21 entries")
    source_ids: list[str] = []
    topology_counts = {"pentagon": 0, "box": 0, "triangle": 0, "bubble": 0}
    for index, raw in enumerate(raw_sources):
        source = _mapping(raw, f"candidate_source_order[{index}]")
        if set(source) != {"source_id", "candidate_id", "topology", "indices"}:
            raise CanonicalIntegralBasisError("candidate source entry has invalid fields")
        source_ids.append(str(source["source_id"]))
        topology = source["topology"]
        if topology not in topology_counts:
            raise CanonicalIntegralBasisError(f"unsupported source topology {topology!r}")
        topology_counts[topology] += 1
        indices = tuple(_sequence(source["indices"], f"candidate_source_order[{index}].indices"))
        if len(indices) != 5 or any(type(item) is not int or item not in (0, 1) for item in indices):
            raise CanonicalIntegralBasisError("candidate indices must be five binary integers")
    if tuple(source_ids) != SOURCE_IDS or topology_counts != {
        "pentagon": 1,
        "box": 5,
        "triangle": 10,
        "bubble": 5,
    }:
        raise CanonicalIntegralBasisError("candidate source order/topology coverage changed")

    same_basis = _mapping(data["same_D_basis"], "same_D_basis")
    if same_basis.get("basis_id") != SAME_D_BASIS_ID or same_basis.get("rank") != 11:
        raise CanonicalIntegralBasisError("same-D basis id/rank is invalid")
    if _ids(same_basis.get("master_ids"), "same_D_basis.master_ids") != SAME_D_MASTER_IDS:
        raise CanonicalIntegralBasisError("same-D master order changed")
    if same_basis.get("status") != "DUAL_INDEPENDENT_IBP_BACKENDS_AGREE":
        raise CanonicalIntegralBasisError("same-D status must retain its dual-backend scope")

    bridge = _mapping(data["fire_denominator_bridge"], "fire_denominator_bridge")
    if bridge.get("fire_denominators") != "D_i=-Y_i":
        raise CanonicalIntegralBasisError("FIRE denominator convention changed")
    if bridge.get("coefficient_map") != "c_Y=(-1)^(N_source+N_target)*c_FIRE":
        raise CanonicalIntegralBasisError("FIRE coefficient sign bridge changed")
    if bridge.get("sign_derived_per_term") is not True or bridge.get("independent_beta_integral_residual_required") is not True:
        raise CanonicalIntegralBasisError("FIRE bridge requires per-term signs and an independent residual")

    same_map_raw = _mapping(data["candidate_to_same_D_map"], "candidate_to_same_D_map")
    if same_map_raw.get("status") != "DUAL_IBP_EXACT":
        raise CanonicalIntegralBasisError("candidate-to-same-D map is not dual-IBP exact")
    if _ids(same_map_raw.get("source_ids"), "candidate_to_same_D_map.source_ids") != SOURCE_IDS:
        raise CanonicalIntegralBasisError("candidate-to-same-D source order changed")
    same_map = _entry_map(same_map_raw.get("entries"), "candidate_to_same_D_map.entries")
    if tuple(same_map) != SOURCE_IDS:
        raise CanonicalIntegralBasisError("candidate-to-same-D entries do not cover source order")
    if any(not set(row) <= set(SAME_D_MASTER_IDS) for row in same_map.values()):
        raise CanonicalIntegralBasisError("same-D reduction targets an unknown master")
    _validate_identity(same_map, (*SOURCE_IDS[1:6], *SOURCE_IDS[16:]))
    if any(not same_map[source_id] for source_id in TRIANGLE_IDS):
        raise CanonicalIntegralBasisError("all ten triangle reductions must be nonempty")

    shift_raw = _mapping(data["same_D_to_shifted_map"], "same_D_to_shifted_map")
    if shift_raw.get("status") != "EXACT_SOURCED_DIMENSION_RECURRENCE":
        raise CanonicalIntegralBasisError("same-D-to-shifted map lacks an exact sourced status")
    shift_map = _entry_map(shift_raw.get("entries"), "same_D_to_shifted_map.entries")
    if tuple(shift_map) != SAME_D_MASTER_IDS:
        raise CanonicalIntegralBasisError("same-D-to-shifted map must cover all 11 masters")
    if set(shift_map["P5_sameD"]) != {"P5_Dplus2", *SAME_D_MASTER_IDS[1:6]}:
        raise CanonicalIntegralBasisError("P5 dimension recurrence must contain shifted P5 and five boxes")
    _validate_identity(shift_map, SAME_D_MASTER_IDS[1:])

    composed_raw = _mapping(data["candidate_to_shifted_map"], "candidate_to_shifted_map")
    if composed_raw.get("status") != "COMPOSED_EXACT_FROM_DUAL_SAME_D_AND_SOURCED_DIMENSION_RECURRENCE":
        raise CanonicalIntegralBasisError("composed map status changed")
    if _ids(composed_raw.get("source_ids"), "candidate_to_shifted_map.source_ids") != SOURCE_IDS:
        raise CanonicalIntegralBasisError("candidate-to-shifted source order changed")
    composed = _entry_map(composed_raw.get("entries"), "candidate_to_shifted_map.entries")
    if composed != _compose_maps(same_map, shift_map):
        raise CanonicalIntegralBasisError("candidate-to-shifted entries are not the exact map composition")
    if any(not set(row) <= set(EXACT_MASTER_IDS) for row in composed.values()):
        raise CanonicalIntegralBasisError("composed map targets an unknown shifted master")
    generated_alphabet = derive_map_denominator_alphabet(data)
    declared_alphabet = tuple(
        _sequence(denominator_scope.get("factors"), "scope.denominator_alphabet.factors")
    )
    if declared_alphabet != generated_alphabet:
        raise CanonicalIntegralBasisError(
            "declared denominator alphabet differs from automatic map-denominator factorization"
        )

    exact_basis = _mapping(data["exact_shifted_basis"], "exact_shifted_basis")
    if exact_basis.get("basis_id") != EXACT_BASIS_ID or exact_basis.get("master_count") != 11:
        raise CanonicalIntegralBasisError("exact shifted basis id/count is invalid")
    if _ids(exact_basis.get("master_ids"), "exact_shifted_basis.master_ids") != EXACT_MASTER_IDS:
        raise CanonicalIntegralBasisError("exact shifted master order changed")
    if exact_basis.get("status") != "CERTIFIED_FROM_DUAL_SAME_D_IBP_PLUS_SOURCED_EXACT_DIMENSION_RECURRENCE":
        raise CanonicalIntegralBasisError("exact shifted basis overstates or loses its evidence boundary")

    precision = _mapping(data["epsilon_precision"], "epsilon_precision")
    exact = _mapping(precision.get("exact_in_epsilon"), "epsilon_precision.exact_in_epsilon")
    nlo = _mapping(precision.get("through_epsilon0"), "epsilon_precision.through_epsilon0")
    for regime, precision_id in ((exact, EXACT_PRECISION), (nlo, NLO_PRECISION)):
        if regime.get("precision_id") != precision_id or regime.get("basis_id") != EXACT_BASIS_ID:
            raise CanonicalIntegralBasisError("precision regime uses an invalid id or basis")
        if _ids(regime.get("master_ids"), f"epsilon_precision.{precision_id}.master_ids") != EXACT_MASTER_IDS:
            raise CanonicalIntegralBasisError("every precision regime must retain the full 11-element basis")
    if exact.get("shifted_pentagon_policy") != "REQUIRED_RETAIN" or exact.get("truncation") != "none":
        raise CanonicalIntegralBasisError("exact precision must retain P5_Dplus2 without truncation")
    if nlo.get("omission_authorized") is not False:
        raise CanonicalIntegralBasisError("shifted-pentagon omission is not certified")
    if nlo.get("shifted_pentagon_policy") != "RETAIN_UNTIL_SEPARATE_NO_POLE_MIXING_CERTIFICATE":
        raise CanonicalIntegralBasisError("NLO shifted-pentagon safety policy changed")
    forbidden = tuple(_sequence(nlo.get("forbidden_claims"), "epsilon_precision.through_epsilon0.forbidden_claims"))
    if not forbidden or not any("O(epsilon)" in str(item) for item in forbidden):
        raise CanonicalIntegralBasisError("v2 must explicitly forbid an unsupported O(epsilon) pentagon claim")

    comparison = _mapping(data["comparison_policy"], "comparison_policy")
    if comparison.get("direct_candidate_comparison") != "FORBIDDEN":
        raise CanonicalIntegralBasisError("candidate vectors must be reduced before comparison")
    if comparison.get("explicit_zero_components_required") is not True:
        raise CanonicalIntegralBasisError("canonical vectors must include explicit zero components")

    evidence = _mapping(data["evidence"], "evidence")
    required_evidence = {
        "kira_manifest",
        "kira_same_D_certificate",
        "bdk_dimension_shift_certificate",
        "kira_composed_map_certificate",
        "fire_manifest",
        "fire_same_D_certificate",
        "dual_same_D_certificate",
        "independence_boundary",
    }
    if set(evidence) != required_evidence:
        raise CanonicalIntegralBasisError("evidence registry has missing or unknown entries")
    for key in required_evidence - {"independence_boundary"}:
        record = _mapping(evidence[key], f"evidence.{key}")
        _require_hash(record.get("content_sha256"), f"evidence.{key}.content_sha256")
    boundary = _mapping(evidence["independence_boundary"], "evidence.independence_boundary")
    if boundary.get("same_D_rank_and_triangle_rules") != "DUAL_KIRA_AND_FIRE":
        raise CanonicalIntegralBasisError("same-D dual-backend boundary changed")
    if boundary.get("shifted_pentagon_recurrence") != "BDK_SOURCE_PLUS_EXACT_SYMBOLIC_REGENERATION_NOT_DUAL_IBP":
        raise CanonicalIntegralBasisError("shifted-pentagon recurrence must not be called dual-IBP verified")


@dataclass(frozen=True, slots=True)
class CanonicalIntegralBasisV2Spec:
    _canonical_content: str = field(repr=False)
    _content_sha256: str
    _data: Mapping[str, Any] = field(repr=False)

    @classmethod
    def from_mapping(cls, value: Mapping[str, Any]) -> "CanonicalIntegralBasisV2Spec":
        owned = _plain(value)
        validate_canonical_integral_basis_v2_mapping(owned)
        canonical = json.dumps(
            owned,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
            allow_nan=False,
        )
        return cls(canonical, sha256(canonical.encode("utf-8")).hexdigest(), _freeze(owned))

    @property
    def stable_hash(self) -> str:
        return self._content_sha256

    @property
    def spec_id(self) -> str:
        return str(self._data["spec_id"])

    @property
    def source_ids(self) -> tuple[str, ...]:
        return SOURCE_IDS

    @property
    def same_d_master_ids(self) -> tuple[str, ...]:
        return SAME_D_MASTER_IDS

    @property
    def exact_master_ids(self) -> tuple[str, ...]:
        return EXACT_MASTER_IDS

    @property
    def data(self) -> Mapping[str, Any]:
        return self._data

    def __getitem__(self, key: str) -> Any:
        return self._data[key]

    def to_dict(self) -> dict[str, Any]:
        return _thaw(self._data)

    def verify_integrity(self) -> None:
        live = _thaw(self._data)
        validate_canonical_integral_basis_v2_mapping(live)
        canonical = json.dumps(
            live,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
            allow_nan=False,
        )
        if canonical != self._canonical_content or sha256(canonical.encode()).hexdigest() != self._content_sha256:
            raise CanonicalIntegralBasisError("canonical integral-basis spec integrity failure")


def load_canonical_integral_basis_v2_spec(
    path: str | Path = DEFAULT_V2_SPEC_PATH,
) -> CanonicalIntegralBasisV2Spec:
    source = Path(path)
    try:
        value = yaml.load(source.read_text(encoding="utf-8"), Loader=_UniqueKeyLoader)
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise CanonicalIntegralBasisError(f"cannot load {source}: {exc}") from exc
    if not isinstance(value, Mapping):
        raise CanonicalIntegralBasisError("canonical integral-basis YAML must contain a mapping")
    return CanonicalIntegralBasisV2Spec.from_mapping(value)


def _artifact_at(root: Path, relative: str, expected_hash: str) -> dict[str, Any]:
    artifact = read_artifact(root / relative, expected_content_hash=expected_hash)
    return artifact


def _map_from_dual(payload: Mapping[str, Any]) -> dict[str, dict[str, str]]:
    result: dict[str, dict[str, str]] = {}
    comparisons = _sequence(payload.get("comparisons"), "dual.comparisons")
    for raw in comparisons:
        comparison = _mapping(raw, "dual.comparisons[]")
        source_id = str(comparison["source_id"])
        row: dict[str, str] = {}
        for raw_term in _sequence(comparison.get("terms"), f"dual comparison {source_id}.terms"):
            term = _mapping(raw_term, f"dual comparison {source_id}.terms[]")
            if term.get("exact_residual") != "0" or term.get("fire_coefficient") != term.get("kira_coefficient"):
                raise CanonicalIntegralBasisError(f"dual exact comparison failed for {source_id}")
            row[str(term["target_master"])] = str(term["kira_coefficient"])
        result[source_id] = row
    return result


def _audit_live_evidence(
    spec: CanonicalIntegralBasisV2Spec,
    *,
    source_artifact_root: Path,
    check_runtime: bool,
) -> dict[str, Any]:
    spec.verify_integrity()
    v1 = load_integral_basis_spec(DEFAULT_V1_SPEC_PATH)
    if v1.stable_hash != EXPECTED_V1_STABLE_HASH or _file_hash(DEFAULT_V1_SPEC_PATH) != EXPECTED_V1_FILE_HASH:
        raise CanonicalIntegralBasisError("historical candidate-v1 source was modified")
    if spec["historical_source"]["stable_content_sha256"] != v1.stable_hash:
        raise CanonicalIntegralBasisError("v2 does not descend from the live historical candidate")

    evidence = spec["evidence"]
    kira_manifest = source_artifact_root / KIRA_MANIFEST_NAME
    fire_manifest = source_artifact_root / FIRE_MANIFEST_NAME
    kira_result = verify_kira_explicit_reduction_bundle(
        kira_manifest, check_runtime=check_runtime, check_live_spec=True
    )
    fire_result = verify_fire_independent_reduction_bundle(
        fire_manifest,
        check_runtime=check_runtime,
        check_live_spec=True,
        check_live_kira=True,
    )
    kira_manifest_artifact = read_artifact(
        kira_manifest,
        expected_content_hash=evidence["kira_manifest"]["content_sha256"],
    )
    fire_manifest_artifact = read_artifact(
        fire_manifest,
        expected_content_hash=evidence["fire_manifest"]["content_sha256"],
    )
    kira_same_d = _artifact_at(
        source_artifact_root,
        KIRA_REDUCTION_CERTIFICATE_PATH,
        evidence["kira_same_D_certificate"]["content_sha256"],
    )
    shift = _artifact_at(
        source_artifact_root,
        SHIFT_CERTIFICATE_PATH,
        evidence["bdk_dimension_shift_certificate"]["content_sha256"],
    )
    kira_map = _artifact_at(
        source_artifact_root,
        KIRA_CANONICAL_MAP_CERTIFICATE_PATH,
        evidence["kira_composed_map_certificate"]["content_sha256"],
    )
    fire_same_d = _artifact_at(
        source_artifact_root,
        FIRE_CERTIFICATE_PATH,
        evidence["fire_same_D_certificate"]["content_sha256"],
    )
    dual = _artifact_at(
        source_artifact_root,
        FIRE_DUAL_CERTIFICATE_PATH,
        evidence["dual_same_D_certificate"]["content_sha256"],
    )

    live_targets = build_same_d_targets(v1)
    expected_sources = [
        {
            "source_id": target["source_id"],
            "candidate_id": target["candidate_id"],
            "topology": target["topology"],
            "indices": target["indices"],
        }
        for target in live_targets
    ]
    if spec.to_dict()["candidate_source_order"] != expected_sources:
        raise CanonicalIntegralBasisError("v2 candidate order differs from the v1-derived Kira targets")

    dual_payload = dual["payload"]
    if dual_payload.get("status") != "DUAL_INDEPENDENT_IBP_BACKENDS_AGREE_SAME_D_RANK_AND_ALL_10_TRIANGLE_RULES":
        raise CanonicalIntegralBasisError("dual certificate does not support the promoted same-D status")
    if dual_payload.get("same_D_master_rank") != 11 or dual_payload.get("source_comparison_count") != 21:
        raise CanonicalIntegralBasisError("dual certificate rank/source coverage is incomplete")
    if dual_payload.get("triangle_source_comparison_count") != 10 or dual_payload.get("coefficient_term_comparison_count") != 26:
        raise CanonicalIntegralBasisError("dual certificate triangle/term coverage is incomplete")
    if set(item["master_id"] for item in dual_payload["same_D_master_list"]) != set(SAME_D_MASTER_IDS):
        raise CanonicalIntegralBasisError("dual certificate same-D master set differs from v2")
    bridge = dual_payload["denominator_sign_bridge"]
    if bridge["fire"] != spec["fire_denominator_bridge"]["fire_denominators"]:
        raise CanonicalIntegralBasisError("v2 FIRE denominator bridge differs from the dual certificate")
    if bridge["coefficient_map"] != spec["fire_denominator_bridge"]["coefficient_map"]:
        raise CanonicalIntegralBasisError("v2 FIRE coefficient bridge differs from the dual certificate")
    if fire_same_d["payload"]["independent_residual_audit"]["status"] != "DENOMINATOR_SIGN_AND_FEYNMAN_PARAMETER_RESIDUAL_VERIFIED":
        raise CanonicalIntegralBasisError("independent FIRE sign/residual audit is not verified")

    same_map = _entry_map(spec["candidate_to_same_D_map"]["entries"], "candidate_to_same_D_map.entries")
    dual_map = _map_from_dual(dual_payload)
    if set(dual_map) != set(SOURCE_IDS) or any(same_map[source] != dual_map[source] for source in SOURCE_IDS):
        raise CanonicalIntegralBasisError("v2 same-D map differs from the exact Kira/FIRE post-audit")

    regenerated_shift = derive_dimension_shift_certificate(v1)
    if shift["payload"] != regenerated_shift:
        raise CanonicalIntegralBasisError("stored BDK recurrence differs from live S-inverse regeneration")
    if regenerated_shift["source"]["pdf_sha256"] != evidence["bdk_dimension_shift_certificate"]["source_pdf_sha256"]:
        raise CanonicalIntegralBasisError("BDK source PDF hash differs from v2 evidence")
    shift_map = _entry_map(spec["same_D_to_shifted_map"]["entries"], "same_D_to_shifted_map.entries")
    recurrence_terms = {
        term["target_master"]: term["coefficient"]
        for term in regenerated_shift["generated_coefficients"]["project_recurrence_terms"]
    }
    if shift_map["P5_sameD"] != recurrence_terms:
        raise CanonicalIntegralBasisError("v2 P5 dimension recurrence differs from regenerated BDK coefficients")

    composed = _entry_map(spec["candidate_to_shifted_map"]["entries"], "candidate_to_shifted_map.entries")
    if composed != _compose_maps(same_map, shift_map):
        raise CanonicalIntegralBasisError("v2 candidate-to-shifted map is not the regenerated composition")
    kira_map_payload = kira_map["payload"]
    if kira_map_payload["coverage"]["source_entry_count"] != 21 or kira_map_payload["target_space"]["master_ids"] != list(EXACT_MASTER_IDS):
        raise CanonicalIntegralBasisError("Kira composed-map coverage/target basis differs from v2")
    if kira_map_payload["promotion_boundary"]["single_IBP_backend"] is not True:
        raise CanonicalIntegralBasisError("historical Kira composed map lost its single-backend boundary")

    return {
        "v1_spec": v1,
        "kira_result": kira_result,
        "fire_result": fire_result,
        "kira_manifest": kira_manifest_artifact,
        "fire_manifest": fire_manifest_artifact,
        "kira_same_d": kira_same_d,
        "shift": shift,
        "kira_map": kira_map,
        "fire_same_d": fire_same_d,
        "dual": dual,
        "same_map": same_map,
        "shift_map": shift_map,
        "composed_map": composed,
    }


def _scientific_summary(result: Mapping[str, Any], keys: Sequence[str]) -> dict[str, Any]:
    return {key: result[key] for key in keys}


def _build_expected_artifacts(
    spec: CanonicalIntegralBasisV2Spec,
    live: Mapping[str, Any],
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    v1 = live["v1_spec"]
    v1_snapshot = make_artifact(
        artifact_type="HistoricalIntegralBasisCandidateV1Snapshot",
        spec_hash=spec.stable_hash,
        payload={
            "role": "immutable_historical_candidate_input",
            "path": "specs/integral_basis_5pt.yaml",
            "stable_content_sha256": v1.stable_hash,
            "file_sha256": _file_hash(DEFAULT_V1_SPEC_PATH),
            "integral_basis_spec": v1.to_dict(),
        },
    )
    spec_artifact = make_artifact(
        artifact_type="CanonicalIntegralBasisV2Spec",
        spec_hash=spec.stable_hash,
        payload={"canonical_integral_basis_v2_spec": spec.to_dict()},
        upstream_hashes=[v1_snapshot["content_hash"]],
    )
    kira_summary = _scientific_summary(
        live["kira_result"],
        (
            "manifest_hash",
            "same_D_source_count",
            "same_D_master_count",
            "nontrivial_reduction_count",
            "triangle_reduction_count",
            "canonical_target_count",
            "dimension_shift_status",
            "status",
        ),
    )
    kira_evidence = make_artifact(
        artifact_type="KiraSameDReductionEvidenceSnapshot",
        spec_hash=spec.stable_hash,
        payload={
            "source_manifest": live["kira_manifest"],
            "same_D_certificate": live["kira_same_d"],
            "strict_verifier_summary": kira_summary,
            "role": "same_D_raw_derived_reduction_evidence",
        },
        upstream_hashes=[spec_artifact["content_hash"]],
    )
    fire_summary = _scientific_summary(
        live["fire_result"],
        (
            "manifest_hash",
            "same_D_master_rank",
            "source_comparison_count",
            "triangle_source_comparison_count",
            "coefficient_term_comparison_count",
            "feynman_parameter_status",
            "status",
        ),
    )
    fire_evidence = make_artifact(
        artifact_type="FIREDualSameDReductionEvidenceSnapshot",
        spec_hash=spec.stable_hash,
        payload={
            "source_manifest": live["fire_manifest"],
            "fire_certificate": live["fire_same_d"],
            "dual_certificate": live["dual"],
            "strict_verifier_summary": fire_summary,
            "role": "independent_same_D_reduction_and_exact_post_audit",
        },
        upstream_hashes=[spec_artifact["content_hash"]],
    )
    shift_evidence = make_artifact(
        artifact_type="BDKFivePointDimensionShiftEvidenceSnapshot",
        spec_hash=spec.stable_hash,
        payload={
            "dimension_shift_certificate": live["shift"],
            "historical_kira_composed_map_certificate": live["kira_map"],
            "role": "sourced_exact_dimension_recurrence_separate_from_dual_same_D_IBP",
        },
        upstream_hashes=[spec_artifact["content_hash"]],
    )
    same_map_payload = spec.to_dict()["candidate_to_same_D_map"]
    shift_map_payload = spec.to_dict()["same_D_to_shifted_map"]
    composed_map_payload = spec.to_dict()["candidate_to_shifted_map"]
    certificate = make_artifact(
        artifact_type="CanonicalIntegralBasisV2Certificate",
        spec_hash=spec.stable_hash,
        payload={
            "schema_version": 1,
            "certificate_id": "CANONICAL_INTEGRAL_BASIS_5PT_V2",
            "status": "EXACT_11_ELEMENT_SHIFTED_BASIS_CERTIFIED",
            "basis": {
                "basis_id": EXACT_BASIS_ID,
                "master_count": 11,
                "master_ids": list(EXACT_MASTER_IDS),
                "exact_in_epsilon": True,
            },
            "map_chain": {
                "candidate_source_count": 21,
                "same_D_master_rank": 11,
                "shifted_master_count": 11,
                "triangle_reduction_count": 10,
                "coefficient_term_comparison_count": 26,
                "candidate_to_same_D_map_sha256": canonical_json_hash(same_map_payload),
                "same_D_to_shifted_map_sha256": canonical_json_hash(shift_map_payload),
                "candidate_to_shifted_map_sha256": canonical_json_hash(composed_map_payload),
                "all_triangle_rows_nonempty": True,
                "all_kira_fire_exact_residuals_zero": True,
            },
            "denominator_sign_bridge": {
                "fire": "D_i=-Y_i",
                "coefficient_map": "c_Y=(-1)^(N_source+N_target)*c_FIRE",
                "per_term_signs_regenerated": True,
                "independent_feynman_parameter_residual": "VERIFIED",
            },
            "coefficient_domain": {
                "generic_localization_domain": spec["scope"]["generic_kinematic_domain"],
                "denominator_alphabet": list(
                    spec["scope"]["denominator_alphabet"]["factors"]
                ),
                "denominator_alphabet_generated_live": True,
                "direct_D_loop_4_substitution": "FORBIDDEN_SINGULAR_SPECIALIZATION",
                "epsilon_limit_policy": "REDUCE_AS_RATIONAL_FUNCTION_THEN_TAKE_CONTROLLED_LAURENT_LIMIT",
            },
            "epsilon_precision_policy": {
                "exact_basis": list(EXACT_MASTER_IDS),
                "through_epsilon0_basis": list(EXACT_MASTER_IDS),
                "shifted_pentagon_omission_authorized": False,
                "shifted_pentagon_O_epsilon_claim_made": False,
            },
            "evidence_boundary": {
                "same_D_rank_and_all_10_triangle_rules": "DUAL_KIRA_3.1_AND_FIRE_6.5.2",
                "shifted_pentagon": "BDK_EXACT_RECURRENCE_REGENERATED_FROM_S_INVERSE",
                "shifted_pentagon_dual_IBP_claimed": False,
                "graph_or_integrated_amplitude_claimed": False,
                "gate1_claimed": False,
            },
        },
        upstream_hashes=[
            spec_artifact["content_hash"],
            kira_evidence["content_hash"],
            fire_evidence["content_hash"],
            shift_evidence["content_hash"],
        ],
    )
    artifacts = {
        V1_SNAPSHOT_PATH: v1_snapshot,
        V2_SPEC_ARTIFACT_PATH: spec_artifact,
        KIRA_EVIDENCE_PATH: kira_evidence,
        FIRE_EVIDENCE_PATH: fire_evidence,
        SHIFT_EVIDENCE_PATH: shift_evidence,
        CERTIFICATE_PATH: certificate,
    }
    manifest = make_bundle_manifest(
        artifacts,
        spec_hash=spec.stable_hash,
        root_hashes=[certificate["content_hash"]],
        metadata={"runner": "autobcj_minireplay.canonical_integral_basis"},
    )
    return artifacts, manifest


def build_canonical_integral_basis_v2_bundle(
    *,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    source_artifact_root: str | Path | None = None,
    spec_path: str | Path = DEFAULT_V2_SPEC_PATH,
    check_runtime: bool = True,
) -> dict[str, Any]:
    root = Path(artifact_root).resolve()
    source_root = Path(source_artifact_root or DEFAULT_ARTIFACT_ROOT).resolve()
    spec = load_canonical_integral_basis_v2_spec(spec_path)
    live = _audit_live_evidence(
        spec, source_artifact_root=source_root, check_runtime=check_runtime
    )
    artifacts, manifest = _build_expected_artifacts(spec, live)
    for relative, artifact in artifacts.items():
        write_artifact(root / relative, artifact)
    manifest_path = write_artifact(root / MANIFEST_NAME, manifest)
    verified = verify_canonical_integral_basis_v2_bundle(
        manifest_path,
        source_artifact_root=source_root,
        check_runtime=check_runtime,
    )
    return {
        "manifest_path": str(manifest_path),
        "manifest_hash": manifest["content_hash"],
        **verified,
    }


def verify_canonical_integral_basis_v2_bundle(
    manifest_path: str | Path = DEFAULT_ARTIFACT_ROOT / MANIFEST_NAME,
    *,
    source_artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    check_runtime: bool = True,
    check_live_spec: bool = True,
) -> dict[str, Any]:
    manifest_path = Path(manifest_path).resolve()
    root = manifest_path.parent
    graph = verify_bundle_manifest(manifest_path, bundle_root=root)
    actual = {
        relative: read_artifact(root / relative)
        for relative in (
            V1_SNAPSHOT_PATH,
            V2_SPEC_ARTIFACT_PATH,
            KIRA_EVIDENCE_PATH,
            FIRE_EVIDENCE_PATH,
            SHIFT_EVIDENCE_PATH,
            CERTIFICATE_PATH,
        )
    }
    expected_types = {
        V1_SNAPSHOT_PATH: "HistoricalIntegralBasisCandidateV1Snapshot",
        V2_SPEC_ARTIFACT_PATH: "CanonicalIntegralBasisV2Spec",
        KIRA_EVIDENCE_PATH: "KiraSameDReductionEvidenceSnapshot",
        FIRE_EVIDENCE_PATH: "FIREDualSameDReductionEvidenceSnapshot",
        SHIFT_EVIDENCE_PATH: "BDKFivePointDimensionShiftEvidenceSnapshot",
        CERTIFICATE_PATH: "CanonicalIntegralBasisV2Certificate",
    }
    for relative, artifact_type in expected_types.items():
        if actual[relative]["artifact_type"] != artifact_type:
            raise CanonicalIntegralBasisError(f"{relative} has the wrong artifact type")

    embedded = actual[V2_SPEC_ARTIFACT_PATH]["payload"]
    if set(embedded) != {"canonical_integral_basis_v2_spec"}:
        raise CanonicalIntegralBasisError("embedded v2 spec artifact has an invalid shape")
    spec = CanonicalIntegralBasisV2Spec.from_mapping(embedded["canonical_integral_basis_v2_spec"])
    if check_live_spec and spec.to_dict() != load_canonical_integral_basis_v2_spec(DEFAULT_V2_SPEC_PATH).to_dict():
        raise CanonicalIntegralBasisError("embedded v2 spec differs from the live source")
    if any(artifact["spec_hash"] != spec.stable_hash for artifact in actual.values()):
        raise CanonicalIntegralBasisError("v2 bundle artifacts disagree on spec hash")

    live = _audit_live_evidence(
        spec,
        source_artifact_root=Path(source_artifact_root).resolve(),
        check_runtime=check_runtime,
    )
    expected, expected_manifest = _build_expected_artifacts(spec, live)
    for relative in expected:
        if actual[relative] != expected[relative]:
            raise CanonicalIntegralBasisError(f"{relative} differs from strict live regeneration")
    actual_manifest = read_artifact(manifest_path)
    if actual_manifest != expected_manifest:
        raise CanonicalIntegralBasisError("v2 manifest differs from strict live regeneration")

    certificate = actual[CERTIFICATE_PATH]
    return {
        "artifact_count": graph.artifact_count,
        "manifest_hash": graph.manifest_hash,
        "spec_hash": spec.stable_hash,
        "certificate_hash": certificate["content_hash"],
        "source_count": 21,
        "same_D_master_rank": 11,
        "canonical_master_count": 11,
        "triangle_reduction_count": 10,
        "shifted_pentagon_retained_exact": True,
        "shifted_pentagon_omission_authorized": False,
        "status": certificate["payload"]["status"],
    }


def require_v2_canonical_comparison(
    spec: CanonicalIntegralBasisV2Spec,
    left: Mapping[str, Any],
    right: Mapping[str, Any],
    *,
    precision_id: str,
) -> tuple[str, ...]:
    """Reject overcomplete, sparse, or shifted-pentagon-dropping comparisons."""

    spec.verify_integrity()
    if precision_id not in {EXACT_PRECISION, NLO_PRECISION}:
        raise CanonicalIntegralBasisError(f"unsupported precision {precision_id!r}")
    for label, vector in (("left", left), ("right", right)):
        if vector.get("representation") != "canonical_mi_vector":
            raise CanonicalIntegralBasisError(f"{label} must be reduced to canonical_mi_vector")
        if vector.get("basis_id") != EXACT_BASIS_ID or vector.get("precision_id") != precision_id:
            raise CanonicalIntegralBasisError(f"{label} basis/precision does not match v2")
        components = vector.get("components")
        if not isinstance(components, Mapping) or set(components) != set(EXACT_MASTER_IDS):
            raise CanonicalIntegralBasisError(
                f"{label} must explicitly contain all 11 components, including P5_Dplus2"
            )
    return EXACT_MASTER_IDS


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    build_parser = subparsers.add_parser("build", help="build the v2 derived certificate bundle")
    build_parser.add_argument("--artifact-root", type=Path, default=DEFAULT_ARTIFACT_ROOT)
    build_parser.add_argument("--no-runtime-check", action="store_true")
    verify_parser = subparsers.add_parser("verify", help="strictly regenerate and verify the v2 bundle")
    verify_parser.add_argument(
        "--manifest", type=Path, default=DEFAULT_ARTIFACT_ROOT / MANIFEST_NAME
    )
    verify_parser.add_argument("--no-runtime-check", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "build":
        result = build_canonical_integral_basis_v2_bundle(
            artifact_root=args.artifact_root,
            check_runtime=not args.no_runtime_check,
        )
    else:
        result = verify_canonical_integral_basis_v2_bundle(
            args.manifest,
            check_runtime=not args.no_runtime_check,
        )
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
