"""Formal reusable symbolic Kira table for the 472-source five-point target.

This stage promotes the successful full-symbolic feasibility run without
replacing the selected-finite-field numeric bundle.  It stores every same-D
and shifted-basis row over ``Q(d,s12,s23,s34,s45,s51)``, verifies two complete
specializations, and exposes an exact-inventory specialization/reweight API.

The status is intentionally only
``SYMBOLIC_SINGLE_KIRA_REDUCTION_TABLE_VERIFIED``.  Non-unit-power rows have
one IBP backend, external-leg bubbles remain blocked, and no amplitude or
Gate-1 claim is made.
"""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass, field
import functools
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
from typing import Any, Iterable, Mapping, Sequence

import sympy as sp
import yaml

from .artifact_dag import (
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    make_bundle_manifest,
    read_artifact,
    verify_artifact,
    verify_bundle_manifest,
    write_artifact,
)
from .canonical_integral_basis import (
    CERTIFICATE_PATH as V2_CERTIFICATE_PATH,
    EXACT_MASTER_IDS,
    MANIFEST_NAME as V2_MANIFEST_NAME,
    SAME_D_MASTER_IDS,
    SOURCE_IDS as V2_SOURCE_IDS,
    load_canonical_integral_basis_v2_spec,
)
from . import dynamic_kira_reduction as numeric
from .kira_rank_probe import parse_kira_masters


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/symbolic_dynamic_kira_reduction_5pt.yaml"
DEFAULT_ARTIFACT_ROOT = ROOT / "artifacts"
DEFAULT_PROJECT_PATH = ROOT / "ibp/kira_5pt_dynamic_target"
DEFAULT_POINT_MANIFEST_PATH = (
    ROOT / "artifacts/helicity-kinematics/artifacts/kinematics_point_manifest.json"
)
DEFAULT_KIRA_WRAPPER = numeric.DEFAULT_KIRA_WRAPPER
DEFAULT_KIRA_BINARY = numeric.DEFAULT_KIRA_BINARY

SYMBOLIC_RUN_RELATIVE = "symbolic-dynamic-kira/raw/symbolic"
FRESH_RUN_RELATIVE = "symbolic-dynamic-kira/raw/fresh-gf"
SPEC_ARTIFACT_PATH = "symbolic-dynamic-kira/dag/symbolic_stage_spec.json"
UPSTREAM_ARTIFACT_PATH = "symbolic-dynamic-kira/dag/upstream_snapshot.json"
INPUT_ARTIFACT_PATH = "symbolic-dynamic-kira/dag/kira_input_profiles.json"
SYMBOLIC_OUTPUT_ARTIFACT_PATH = "symbolic-dynamic-kira/dag/symbolic_raw_output.json"
FRESH_OUTPUT_ARTIFACT_PATH = "symbolic-dynamic-kira/dag/fresh_gf_raw_output.json"
TABLE_ARTIFACT_PATH = (
    "symbolic-dynamic-kira/certificates/SymbolicDynamicKiraReductionTable.json"
)
AUDIT_ARTIFACT_PATH = (
    "symbolic-dynamic-kira/certificates/SymbolicDynamicKiraSpecializationAudit.json"
)
CERTIFICATE_PATH = (
    "symbolic-dynamic-kira/certificates/SymbolicDynamicKiraReductionCertificate.json"
)
MANIFEST_NAME = "symbolic_dynamic_kira_5pt_reduction_bundle.json"

SYMBOL_NAMES = ("d", "s12", "s23", "s34", "s45", "s51")
SYMBOLS = sp.symbols(" ".join(SYMBOL_NAMES))
SYMBOL_BY_NAME = dict(zip(SYMBOL_NAMES, SYMBOLS))
SYMBOL_BY_NAME["D_loop"] = SYMBOL_BY_NAME["d"]
ALLOWED_SYMBOLS = frozenset(SYMBOLS)

RAW_OUTPUT_KEYS = ("masters", "reduction_rules", "kira_log", "stdout_log")
_SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
_IDENTIFIER_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


class SymbolicDynamicKiraError(ValueError):
    """Raised when a symbolic input, raw run, table, or audit is invalid."""


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise SymbolicDynamicKiraError(f"{label} must be a string-keyed mapping")
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise SymbolicDynamicKiraError(f"{label} must be a sequence")
    return value


def _indices(value: Any, label: str) -> tuple[int, int, int, int, int]:
    raw = _sequence(value, label)
    if len(raw) != 5 or any(type(item) is not int for item in raw):
        raise SymbolicDynamicKiraError(f"{label} must contain five integer indices")
    return tuple(raw)  # type: ignore[return-value]


def _require_hash(value: Any, label: str) -> str:
    if not isinstance(value, str) or _SHA256_RE.fullmatch(value) is None:
        raise SymbolicDynamicKiraError(f"{label} must be a lowercase SHA-256")
    return value


def _sha256_file(path: Path) -> str:
    digest = sha256()
    try:
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(block)
    except OSError as exc:
        raise SymbolicDynamicKiraError(f"cannot hash {path}: {exc}") from exc
    return digest.hexdigest()


def load_symbolic_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    try:
        parsed = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise SymbolicDynamicKiraError(f"cannot load symbolic stage spec: {exc}") from exc
    data = _mapping(parsed, "SymbolicDynamicKiraSpec")
    required = {
        "schema_version",
        "stage_id",
        "upstream",
        "source_inventory",
        "symbolic_kira_profile",
        "canonical_rational_representation",
        "specialization_audits",
        "exact_audits",
        "API",
        "claim_boundary",
    }
    if set(data) != required:
        raise SymbolicDynamicKiraError("symbolic stage root schema changed")
    if data["schema_version"] != 1 or data["stage_id"] != (
        "5pt-symbolic-dynamic-kira-reduction-v1"
    ):
        raise SymbolicDynamicKiraError("unsupported symbolic stage identifier")
    upstream = _mapping(data["upstream"], "upstream")
    for key, value in upstream.items():
        _require_hash(value, f"upstream.{key}")
    inventory = _mapping(data["source_inventory"], "source_inventory")
    if (
        inventory.get("expected_unique_exponent_count") != 472
        or inventory.get("scaleless_source_count") != 296
        or inventory.get("ordinary_nonzero_source_count") != 176
        or inventory.get("require_exact_same_inventory_for_API_reweighting") is not True
    ):
        raise SymbolicDynamicKiraError("symbolic inventory scope changed")
    profile = _mapping(data["symbolic_kira_profile"], "symbolic_kira_profile")
    if (
        profile.get("family_id") != numeric.FAMILY
        or profile.get("workers") != 32
        or profile.get("integral_ordering") != 1
        or profile.get("set_value_arguments") != []
        or tuple(profile.get("preserved_symbols", ())) != SYMBOL_NAMES
        or profile.get("derived_bounds") != {"r": 5, "s": 4, "d": 0}
    ):
        raise SymbolicDynamicKiraError("symbolic Kira profile changed")
    representation = _mapping(
        data["canonical_rational_representation"], "canonical representation"
    )
    if tuple(representation.get("symbol_order", ())) != SYMBOL_NAMES:
        raise SymbolicDynamicKiraError("symbol order changed")
    if representation.get("normalization") != "CANCEL_THEN_MONIC_DENOMINATOR_OVER_Q":
        raise SymbolicDynamicKiraError("canonical rational normalization changed")
    boundary = _mapping(data["claim_boundary"], "claim boundary")
    if boundary.get("status") != "SYMBOLIC_SINGLE_KIRA_REDUCTION_TABLE_VERIFIED":
        raise SymbolicDynamicKiraError("symbolic status changed")
    if boundary.get("symbolic_same_D_and_shifted_tables_complete_for_472_sources") is not True:
        raise SymbolicDynamicKiraError("symbolic table scope is missing")
    forbidden = set(boundary) - {
        "status",
        "symbolic_same_D_and_shifted_tables_complete_for_472_sources",
    }
    if any(boundary[key] for key in forbidden):
        raise SymbolicDynamicKiraError("symbolic stage crossed its claim boundary")
    return json.loads(canonical_json_bytes(dict(data)))


def _poly_string(expression: sp.Expr) -> str:
    return sp.sstr(sp.expand(expression), order="lex")


@dataclass(frozen=True)
class CanonicalRational:
    """Canonical element of Frac(Q[d,s12,s23,s34,s45,s51])."""

    canonical_expression: str
    numerator: str
    denominator: str
    _expression: sp.Expr = field(repr=False, compare=False, hash=False)

    @classmethod
    def from_text(cls, text: str) -> "CanonicalRational":
        return _canonical_rational_from_text(text)

    @classmethod
    def from_expr(cls, expression: sp.Expr) -> "CanonicalRational":
        return _canonical_rational_from_expr(expression)

    def as_expr(self) -> sp.Expr:
        return self._expression

    def specialize(
        self, *, prime: int, invariants: Mapping[str, int]
    ) -> numeric.GFRational:
        return _specialize_canonical_object(
            self,
            prime,
            tuple((name, invariants[name]) for name in numeric.INVARIANTS),
        )


@functools.lru_cache(maxsize=8192)
def _specialize_canonical_object(
    coefficient: CanonicalRational,
    prime: int,
    invariants: tuple[tuple[str, int], ...],
) -> numeric.GFRational:
    substitutions = {
        SYMBOL_BY_NAME[name]: value for name, value in invariants
    }
    numerator, denominator = sp.fraction(coefficient.as_expr())
    try:
        numerator_poly = sp.Poly(
            sp.expand(numerator.subs(substitutions)), SYMBOL_BY_NAME["d"], domain="QQ"
        )
        denominator_poly = sp.Poly(
            sp.expand(denominator.subs(substitutions)), SYMBOL_BY_NAME["d"], domain="QQ"
        )
    except Exception as exc:
        raise SymbolicDynamicKiraError(
            "specialized symbolic coefficient is not univariate rational in d"
        ) from exc

    def modular_coefficients(polynomial: sp.Poly) -> tuple[int, ...]:
        degree = max(polynomial.degree(), 0)
        output = []
        for power in range(degree + 1):
            value = sp.Rational(polynomial.nth(power))
            denominator_mod = int(value.q) % prime
            if denominator_mod == 0:
                raise SymbolicDynamicKiraError(
                    "specialized rational coefficient has a bad characteristic"
                )
            output.append(
                int(value.p) % prime * pow(denominator_mod, -1, prime) % prime
            )
        return tuple(output)

    return numeric.GFRational.make(
        prime,
        modular_coefficients(numerator_poly),
        modular_coefficients(denominator_poly),
    )


@functools.lru_cache(maxsize=4096)
def _canonical_rational_from_text(text: str) -> CanonicalRational:
    if not isinstance(text, str) or not text.strip():
        raise SymbolicDynamicKiraError("empty symbolic coefficient")
    identifiers = set(_IDENTIFIER_RE.findall(text))
    if not identifiers <= {"d", "D_loop", *numeric.INVARIANTS}:
        raise SymbolicDynamicKiraError(
            f"symbolic coefficient has unsupported identifiers: {sorted(identifiers)}"
        )
    try:
        expression = sp.sympify(
            text.replace("^", "**"), locals=SYMBOL_BY_NAME, evaluate=True
        )
    except Exception as exc:
        raise SymbolicDynamicKiraError(f"cannot parse symbolic coefficient: {exc}") from exc
    return _canonical_rational_from_expr(expression)


def _canonical_rational_from_expr(expression: sp.Expr) -> CanonicalRational:
    try:
        value = sp.cancel(expression)
        if value.free_symbols - ALLOWED_SYMBOLS:
            raise SymbolicDynamicKiraError("coefficient retains undeclared symbols")
        numerator, denominator = sp.fraction(value)
        numerator_poly = sp.Poly(sp.expand(numerator), *SYMBOLS, domain="QQ")
        denominator_poly = sp.Poly(sp.expand(denominator), *SYMBOLS, domain="QQ")
    except SymbolicDynamicKiraError:
        raise
    except Exception as exc:
        raise SymbolicDynamicKiraError("coefficient is not rational over the declared field") from exc
    if denominator_poly.is_zero:
        raise SymbolicDynamicKiraError("zero symbolic denominator")
    scale = denominator_poly.LC()
    numerator_expr = sp.expand(numerator_poly.as_expr() / scale)
    denominator_expr = sp.expand(denominator_poly.as_expr() / scale)
    numerator_text = _poly_string(numerator_expr)
    denominator_text = _poly_string(denominator_expr)
    expression_text = (
        numerator_text
        if denominator_text == "1"
        else f"({numerator_text})/({denominator_text})"
    )
    normalized_expression = numerator_expr / denominator_expr
    return CanonicalRational(
        expression_text,
        numerator_text,
        denominator_text,
        normalized_expression,
    )


@functools.lru_cache(maxsize=2048)
def _factor_denominator(denominator: str) -> tuple[tuple[str, int], ...]:
    expression = sp.sympify(denominator, locals=SYMBOL_BY_NAME, evaluate=True)
    try:
        _constant, factors = sp.factor_list(expression, *SYMBOLS)
    except Exception as exc:
        raise SymbolicDynamicKiraError("cannot factor a symbolic denominator") from exc
    normalized = []
    for factor, power in factors:
        monic = sp.Poly(factor, *SYMBOLS, domain="QQ").monic()
        normalized.append((_poly_string(monic.as_expr()), int(power)))
    return tuple(sorted(normalized))


def _v2_map(entries: Any, label: str) -> dict[str, dict[str, CanonicalRational]]:
    raw = numeric._v2_entry_map(entries, label)
    return {
        source: {
            target: CanonicalRational.from_text(coefficient)
            for target, coefficient in terms.items()
        }
        for source, terms in raw.items()
    }


def _compose_symbolic_row(
    same_row: Mapping[str, CanonicalRational],
    shift_map: Mapping[str, Mapping[str, CanonicalRational]],
) -> dict[str, CanonicalRational]:
    expressions: dict[str, sp.Expr] = {}
    for intermediate, coefficient in same_row.items():
        if intermediate not in shift_map:
            raise SymbolicDynamicKiraError(f"shift map lacks {intermediate}")
        for target, shift_coefficient in shift_map[intermediate].items():
            expressions[target] = expressions.get(target, sp.Integer(0)) + (
                coefficient.as_expr() * shift_coefficient.as_expr()
            )
    result = {}
    for target, expression in expressions.items():
        coefficient = CanonicalRational.from_expr(expression)
        if coefficient.numerator != "0":
            result[target] = coefficient
    return result


def _derive_symbolic_table_objects(
    *,
    sources: Sequence[Mapping[str, Any]],
    v2: Mapping[str, Any],
    masters: Sequence[Mapping[str, Any]],
    rules: Sequence[Mapping[str, Any]],
) -> tuple[
    dict[tuple[int, ...], dict[str, CanonicalRational]],
    dict[tuple[int, ...], dict[str, CanonicalRational]],
    dict[str, Any],
]:
    index_to_master = numeric._same_d_index_map(v2)
    master_indices = {tuple(master["indices"]) for master in masters}
    if master_indices != set(index_to_master):
        raise SymbolicDynamicKiraError("symbolic raw master set differs from v2")
    rule_by_indices = {tuple(rule["lhs_indices"]): rule for rule in rules}
    if len(rule_by_indices) != 461:
        raise SymbolicDynamicKiraError("symbolic raw rule count changed")
    source_indices = {tuple(source["indices"]) for source in sources}
    if master_indices | set(rule_by_indices) != source_indices:
        raise SymbolicDynamicKiraError("symbolic raw table does not cover all 472 sources")

    same_rows: dict[tuple[int, ...], dict[str, CanonicalRational]] = {}
    raw_status: dict[tuple[int, ...], str] = {}
    for source in sources:
        indices = tuple(source["indices"])
        if indices in master_indices:
            same_rows[indices] = {
                index_to_master[indices]: CanonicalRational.from_text("1")
            }
            raw_status[indices] = "KIRA_MASTER_IDENTITY"
            continue
        rule = rule_by_indices[indices]
        row = {}
        for term in rule["terms"]:
            target_indices = tuple(term["master_indices"])
            if target_indices not in index_to_master:
                raise SymbolicDynamicKiraError("symbolic Kira row targets a non-v2 master")
            target = index_to_master[target_indices]
            if target in row:
                raise SymbolicDynamicKiraError("symbolic Kira row repeats a master")
            coefficient = CanonicalRational.from_text(term["coefficient"])
            if coefficient.numerator == "0":
                raise SymbolicDynamicKiraError("nonempty symbolic Kira term canonicalized to zero")
            row[target] = coefficient
        same_rows[indices] = row
        raw_status[indices] = "KIRA_EXPLICIT_ZERO" if not row else "KIRA_BACKSUBSTITUTED_RULE"

    zero_indices = {indices for indices, row in same_rows.items() if not row}
    expected_zeros = {
        tuple(source["indices"]) for source in sources if source["scaleless"]
    }
    if zero_indices != expected_zeros or len(zero_indices) != 296:
        raise SymbolicDynamicKiraError("symbolic Kira zeros differ from the scaleless inventory")

    v2_same = _v2_map(
        v2["candidate_to_same_D_map"]["entries"], "candidate_to_same_D_map.entries"
    )
    v2_shift = _v2_map(
        v2["same_D_to_shifted_map"]["entries"], "same_D_to_shifted_map.entries"
    )
    v2_source_indices = {
        entry["source_id"]: tuple(entry["indices"])
        for entry in v2["candidate_source_order"]
    }
    anchor_ids = []
    for source_id in V2_SOURCE_IDS:
        indices = v2_source_indices[source_id]
        if same_rows[indices] != v2_same[source_id]:
            raise SymbolicDynamicKiraError(
                f"symbolic unit-power row {source_id} differs from dual v2 map"
            )
        anchor_ids.append(source_id)
    if len(anchor_ids) != 21:
        raise SymbolicDynamicKiraError("symbolic dual-anchor coverage changed")

    shifted_rows = {
        indices: _compose_symbolic_row(row, v2_shift)
        for indices, row in same_rows.items()
    }
    # Every shifted coefficient above is constructed only by exact rational
    # multiplication/addition followed by cancel+monic normalization.  The
    # strict verifier independently repeats this construction from raw Kira
    # rows and v2, so all 472 x 11 stored components are composition checks.
    composition_component_checks = len(source_indices) * len(EXACT_MASTER_IDS)

    all_coefficients = [
        coefficient
        for table in (same_rows, shifted_rows)
        for row in table.values()
        for coefficient in row.values()
    ]
    factor_strings = sorted(
        {
            factor
            for coefficient in all_coefficients
            for factor, _power in _factor_denominator(coefficient.denominator)
        }
    )
    factor_ids = {
        factor: f"f{position:02d}" for position, factor in enumerate(factor_strings, start=1)
    }
    alphabet = [
        {"factor_id": factor_ids[factor], "canonical_polynomial": factor}
        for factor in factor_strings
    ]

    def coefficient_payload(coefficient: CanonicalRational) -> dict[str, Any]:
        factors = [
            {"factor_id": factor_ids[factor], "power": power}
            for factor, power in _factor_denominator(coefficient.denominator)
        ]
        return {
            "canonical_expression": coefficient.canonical_expression,
            "denominator_factorization": factors,
        }

    def row_payload(
        row: Mapping[str, CanonicalRational], order: Sequence[str]
    ) -> list[dict[str, Any]]:
        return [
            {
                "target_master": master,
                "coefficient": coefficient_payload(row[master]),
            }
            for master in order
            if master in row
        ]

    rows_payload = []
    status_counts: Counter[str] = Counter()
    topology_counts: Counter[str] = Counter()
    for source in sources:
        indices = tuple(source["indices"])
        topology = str(source["topology"])
        status_counts[raw_status[indices]] += 1
        topology_counts[topology] += 1
        scaleless_witness = (
            numeric._scaleless_witness(source, not same_rows[indices])
            if source["scaleless"]
            else None
        )
        rows_payload.append(
            {
                "source_ordinal": source["source_ordinal"],
                "indices": list(indices),
                "topology": topology,
                "symbolic_zero": not same_rows[indices],
                "raw_kira_status": raw_status[indices],
                "same_D_terms": row_payload(same_rows[indices], SAME_D_MASTER_IDS),
                "shifted_terms": row_payload(shifted_rows[indices], EXACT_MASTER_IDS),
                "scaleless_witness": scaleless_witness,
            }
        )

    table_payload = {
        "schema_version": 1,
        "status": "SYMBOLIC_SINGLE_KIRA_REDUCTION_TABLE_VERIFIED",
        "coefficient_field": {
            "field": "Frac(Q[d,s12,s23,s34,s45,s51])",
            "symbol_order": list(SYMBOL_NAMES),
            "dimension_symbol": "d",
            "dimension_symbol_was_not_specialized": True,
            "normalization": "CANCEL_THEN_MONIC_DENOMINATOR_OVER_Q",
        },
        "bases": {
            "same_D_basis_id": v2["same_D_basis"]["basis_id"],
            "same_D_master_ids": list(SAME_D_MASTER_IDS),
            "shifted_basis_id": v2["exact_shifted_basis"]["basis_id"],
            "shifted_master_ids": list(EXACT_MASTER_IDS),
            "shifted_pentagon_retained": True,
        },
        "source_coverage": {
            "source_count": 472,
            "unique_exponent_count": 472,
            "symbolic_zero_count": len(zero_indices),
            "ordinary_nonzero_count": 472 - len(zero_indices),
            "topology_counts": dict(sorted(topology_counts.items())),
            "raw_status_counts": dict(sorted(status_counts.items())),
        },
        "denominator_alphabet": {
            "derivation": "ALL_SAME_D_AND_SHIFTED_COEFFICIENT_DENOMINATORS_FACTORED_OVER_Q",
            "factor_count": len(alphabet),
            "factors": alphabet,
            "alphabet_sha256": canonical_json_hash(alphabet),
        },
        "rows": rows_payload,
        "row_table_sha256": canonical_json_hash(rows_payload),
        "exact_symbolic_audits": {
            "scaleless_zero_and_independent_witness_count": len(zero_indices),
            "unit_power_dual_backend_anchor_count": len(anchor_ids),
            "unit_power_dual_backend_anchor_ids": anchor_ids,
            "same_D_to_shifted_composition_component_check_count": composition_component_checks,
            "all_exact_residuals_zero": True,
        },
        "reuse_boundary": {
            "exact_same_472_exponent_inventory_required": True,
            "arbitrary_generic_adjacent_invariant_specialization_supported": True,
            "arbitrary_source_reweighting_supported": True,
            "inventory_union_complete_for_other_profiles": False,
            "amplitude_interpretation_claimed": False,
        },
        "claim_boundary": {
            "all_non_unit_power_rows_multi_backend": False,
            "external_leg_prescription_complete": False,
            "integration_complete": False,
            "partial_amplitude_complete": False,
            "path_B_complete": False,
            "gate1_complete": False,
        },
    }
    internal = {
        "same_rows": same_rows,
        "shifted_rows": shifted_rows,
        "v2_shift": v2_shift,
    }
    return same_rows, shifted_rows, {"payload": table_payload, "internal": internal}


@functools.lru_cache(maxsize=2)
def _cached_table_objects(
    sources_json: str, v2_json: str, masters_json: str, rules_json: str
) -> tuple[
    dict[tuple[int, ...], dict[str, CanonicalRational]],
    dict[tuple[int, ...], dict[str, CanonicalRational]],
    dict[str, Any],
]:
    sources = json.loads(sources_json)
    v2 = json.loads(v2_json)
    masters = json.loads(masters_json)
    rules = json.loads(rules_json)
    return _derive_symbolic_table_objects(
        sources=sources, v2=v2, masters=masters, rules=rules
    )


def _table_objects_from_inputs(
    *,
    sources: Sequence[Mapping[str, Any]],
    v2: Mapping[str, Any],
    masters: Sequence[Mapping[str, Any]],
    rules: Sequence[Mapping[str, Any]],
) -> tuple[
    dict[tuple[int, ...], dict[str, CanonicalRational]],
    dict[tuple[int, ...], dict[str, CanonicalRational]],
    dict[str, Any],
]:
    return _cached_table_objects(
        canonical_json_bytes(list(sources)).decode("utf-8"),
        canonical_json_bytes(dict(v2)).decode("utf-8"),
        canonical_json_bytes(list(masters)).decode("utf-8"),
        canonical_json_bytes(list(rules)).decode("utf-8"),
    )


def derive_symbolic_table_payload(
    *,
    sources: Sequence[Mapping[str, Any]],
    v2: Mapping[str, Any],
    masters: Sequence[Mapping[str, Any]],
    rules: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    _same, _shifted, result = _table_objects_from_inputs(
        sources=sources, v2=v2, masters=masters, rules=rules
    )
    return json.loads(canonical_json_bytes(result["payload"]).decode("utf-8"))


def _point_invariants(
    point_manifest: Mapping[str, Any], point_id: str
) -> tuple[int, dict[str, int]]:
    points = point_manifest["payload"]["points"]
    point = next((item for item in points if item["point_id"] == point_id), None)
    if point is None:
        raise SymbolicDynamicKiraError(f"certified point {point_id!r} is missing")
    prime = point["prime"]
    pairs = {
        tuple(record["legs"]): record["s_ij"]
        for record in point["kinematic_audit"]["pair_relations"]
    }
    invariants = {
        "s12": pairs[(1, 2)],
        "s23": pairs[(2, 3)],
        "s34": pairs[(3, 4)],
        "s45": pairs[(4, 5)],
        "s51": pairs[(1, 5)],
    }
    if type(prime) is not int or not sp.isprime(prime):
        raise SymbolicDynamicKiraError("certified point prime is invalid")
    if any(type(value) is not int or not 0 < value < prime for value in invariants.values()):
        raise SymbolicDynamicKiraError("certified point invariant is not a nonzero residue")
    return prime, invariants


def _load_upstreams(
    spec: Mapping[str, Any], *, strict_numeric_raw: bool
) -> dict[str, Any]:
    upstream = spec["upstream"]
    bridge = read_artifact(
        numeric.DEFAULT_BRIDGE_PATH,
        expected_content_hash=upstream["integrand_reduction_bridge_certificate_sha256"],
    )
    v2 = load_canonical_integral_basis_v2_spec()
    if v2.stable_hash != upstream["canonical_integral_basis_v2_spec_sha256"]:
        raise SymbolicDynamicKiraError("canonical v2 spec hash changed")
    v2_manifest = read_artifact(
        DEFAULT_ARTIFACT_ROOT / V2_MANIFEST_NAME,
        expected_content_hash=upstream["canonical_integral_basis_v2_manifest_sha256"],
    )
    v2_certificate = read_artifact(
        DEFAULT_ARTIFACT_ROOT / V2_CERTIFICATE_PATH,
        expected_content_hash=upstream["canonical_integral_basis_v2_certificate_sha256"],
    )
    numeric_manifest = read_artifact(
        DEFAULT_ARTIFACT_ROOT / numeric.MANIFEST_NAME,
        expected_content_hash=upstream["numeric_dynamic_manifest_sha256"],
    )
    numeric_table = read_artifact(
        DEFAULT_ARTIFACT_ROOT / numeric.REDUCTION_TABLE_PATH,
        expected_content_hash=upstream["numeric_dynamic_reduction_table_sha256"],
    )
    point_manifest = read_artifact(
        DEFAULT_POINT_MANIFEST_PATH,
        expected_content_hash=upstream["helicity_point_manifest_sha256"],
    )
    if strict_numeric_raw:
        result = numeric.verify_dynamic_kira_bundle(
            DEFAULT_ARTIFACT_ROOT / numeric.MANIFEST_NAME,
            check_runtime=False,
            check_live_upstreams=False,
        )
        if result["reduction_table_hash"] != numeric_table["content_hash"]:
            raise SymbolicDynamicKiraError("strict numeric raw verifier returned another table")
    sources = numeric.extract_bridge_sources(bridge)
    if len(sources) != 472:
        raise SymbolicDynamicKiraError("bridge source inventory changed")
    return {
        "bridge": bridge,
        "v2": v2.to_dict(),
        "v2_manifest": v2_manifest,
        "v2_certificate": v2_certificate,
        "numeric_manifest": numeric_manifest,
        "numeric_table": numeric_table,
        "point_manifest": point_manifest,
        "sources": sources,
    }


def _profile_command(
    *,
    wrapper: Path,
    workers: int,
    ordering: int,
    prime: int | None = None,
    invariants: Mapping[str, int] | None = None,
) -> list[str]:
    if type(workers) is not int or not 1 <= workers <= 96:
        raise SymbolicDynamicKiraError("workers exceed the verified local range")
    if ordering not in range(1, 9):
        raise SymbolicDynamicKiraError("invalid Kira integral ordering")
    command = [
        str(wrapper),
        f"--parallel={workers}",
        f"--integral_ordering={ordering}",
    ]
    if invariants is None:
        if prime is not None:
            raise SymbolicDynamicKiraError("symbolic profile cannot set a prime alone")
    else:
        if type(prime) is not int or set(invariants) != set(numeric.INVARIANTS):
            raise SymbolicDynamicKiraError("fresh profile specialization is incomplete")
        command.append(f"--prime={prime}")
        command.extend(
            f"--set_value={name}={invariants[name]}" for name in numeric.INVARIANTS
        )
    command.append("jobs.yaml")
    forbidden = ("d", "D_loop", "epsilon")
    if any(
        argument.startswith(f"--set_value={name}=")
        for argument in command
        for name in forbidden
    ):
        raise SymbolicDynamicKiraError("profile command fixed the dimension symbol")
    return command


def _parse_profile_log(
    text: str, *, expected_invariants: Mapping[str, int] | None
) -> dict[str, Any]:
    masters = re.findall(r"Total number of master integrals:\s*(\d+)", text)
    unreduced = re.findall(r"unreduced integrals:\s*(\d+)", text)
    bounds = re.search(
        r"Sector:\s*31\s+rmax:\s*(\d+)\s+smax:\s*(\d+)\s+dmax:\s*(\d+)",
        text,
    )
    if not masters or not unreduced or bounds is None:
        raise SymbolicDynamicKiraError("Kira profile log lacks completion evidence")
    set_records = re.findall(r"set:\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*([^\s]+)", text)
    set_names = {name for name, _value in set_records}
    if set_names & {"d", "D_loop", "epsilon"}:
        raise SymbolicDynamicKiraError("Kira log fixed a dimension symbol")
    if expected_invariants is None:
        if set_names:
            raise SymbolicDynamicKiraError("full-symbolic Kira log contains set-values")
        specialization = {}
    else:
        if set_names != set(numeric.INVARIANTS):
            raise SymbolicDynamicKiraError("fresh Kira log lacks invariant set-values")
        for name, value in expected_invariants.items():
            if not re.search(rf"set:\s*{name}\s*=\s*{value}\b", text):
                raise SymbolicDynamicKiraError(f"fresh Kira log lacks {name}={value}")
        specialization = dict(expected_invariants)
    required_markers = {
        "run_initiate": "Generate IBP identities",
        "run_triangular": "Triangular form completed",
        "run_back_substitution": "equations were reduced",
        "kira2math": "kira2math: Reconstruct results",
    }
    observed = {key: marker in text for key, marker in required_markers.items()}
    if not all(observed.values()):
        raise SymbolicDynamicKiraError("Kira profile did not run every required job")
    return {
        "reported_master_count": int(masters[-1]),
        "unreduced_integrals": int(unreduced[-1]),
        "bounds": {
            "r": int(bounds.group(1)),
            "s": int(bounds.group(2)),
            "d": int(bounds.group(3)),
        },
        "set_values": specialization,
        "dimension_symbol_preserved": True,
        "required_jobs_observed": observed,
    }


def _resolve_raw_file(root: Path, relative: str) -> Path:
    pure = PurePosixPath(relative)
    if pure.is_absolute() or ".." in pure.parts:
        raise SymbolicDynamicKiraError("raw path escapes artifact root")
    resolved_root = root.resolve()
    try:
        candidate = (root / pure).resolve(strict=True)
    except OSError as exc:
        raise SymbolicDynamicKiraError(f"missing raw file {relative}: {exc}") from exc
    if not candidate.is_relative_to(resolved_root):
        raise SymbolicDynamicKiraError("raw path escapes artifact root")
    return candidate


def _clean_kira_scratch(run_root: Path) -> None:
    for disposable in (run_root / "tmp", run_root / "sectormappings"):
        if disposable.exists():
            shutil.rmtree(disposable)
    for disposable in (
        run_root / "results/kira.db",
        run_root / "results/preferredMasters",
        run_root / "results" / numeric.FAMILY / "masters.final",
    ):
        if disposable.exists():
            disposable.unlink()


def _run_profile(
    *,
    artifact_root: Path,
    run_relative: str,
    project: Path,
    sources: Sequence[Mapping[str, Any]],
    command: Sequence[str],
    expected_invariants: Mapping[str, int] | None,
) -> dict[str, Any]:
    numeric.validate_dynamic_project(project, sources)
    run_root = artifact_root / run_relative
    if run_root.exists():
        shutil.rmtree(run_root)
    (run_root / "config").mkdir(parents=True)
    for relative in numeric.PROJECT_FILES:
        destination = run_root / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(project / relative, destination)
    metrics = numeric._run_monitored(
        command, cwd=run_root, stdout_path=run_root / "stdout.log"
    )
    if metrics["exit_code"] != 0:
        raise SymbolicDynamicKiraError(
            f"Kira profile failed with exit code {metrics['exit_code']}"
        )
    raw_paths = {
        "masters": run_root / "results" / numeric.FAMILY / "masters",
        "reduction_rules": run_root / "results" / numeric.FAMILY / "kira_targets.m",
        "kira_log": run_root / "kira.log",
        "stdout_log": run_root / "stdout.log",
    }
    masters = parse_kira_masters(
        raw_paths["masters"].read_text(encoding="utf-8"), family=numeric.FAMILY
    )
    rules = numeric.parse_dynamic_kira_rules(
        raw_paths["reduction_rules"].read_text(encoding="utf-8")
    )
    log_evidence = _parse_profile_log(
        raw_paths["kira_log"].read_text(encoding="utf-8"),
        expected_invariants=expected_invariants,
    )
    source_indices = {tuple(source["indices"]) for source in sources}
    coverage = {tuple(master["indices"]) for master in masters} | {
        tuple(rule["lhs_indices"]) for rule in rules
    }
    if (
        len(masters) != 11
        or len(rules) != 461
        or sum(not rule["terms"] for rule in rules) != 296
        or coverage != source_indices
        or log_evidence["unreduced_integrals"] != 0
        or log_evidence["bounds"] != {"r": 5, "s": 4, "d": 0}
    ):
        raise SymbolicDynamicKiraError("Kira profile raw coverage changed")
    expressions = [term["coefficient"] for rule in rules for term in rule["terms"]]
    identifiers = sorted(
        set().union(*(set(_IDENTIFIER_RE.findall(value)) for value in expressions))
    )
    expected_identifiers = (
        set(SYMBOL_NAMES)
        if expected_invariants is None
        else {"d"}
    )
    if set(identifiers) != expected_identifiers:
        raise SymbolicDynamicKiraError(
            f"Kira profile coefficient symbols changed: {identifiers}"
        )
    _clean_kira_scratch(run_root)
    input_hashes = {
        relative: _sha256_file(run_root / relative) for relative in numeric.PROJECT_FILES
    }
    output_hashes = {key: _sha256_file(path) for key, path in raw_paths.items()}
    raw_file_sizes = {
        **{
            f"input:{relative}": (run_root / relative).stat().st_size
            for relative in numeric.PROJECT_FILES
        },
        **{f"output:{key}": path.stat().st_size for key, path in raw_paths.items()},
    }
    return {
        "run_root": run_relative,
        "command": list(command),
        **metrics,
        "input_files_sha256": input_hashes,
        "input_bundle_sha256": canonical_json_hash(input_hashes),
        "raw_paths": {
            key: path.relative_to(artifact_root).as_posix() for key, path in raw_paths.items()
        },
        "output_files_sha256": output_hashes,
        "output_bundle_sha256": canonical_json_hash(output_hashes),
        "retained_raw_file_sizes_bytes": raw_file_sizes,
        "retained_raw_total_bytes": sum(raw_file_sizes.values()),
        "masters": masters,
        "rules": rules,
        "log_evidence": log_evidence,
        "coefficient_statistics": {
            "expression_count": len(expressions),
            "total_characters": sum(map(len, expressions)),
            "maximum_characters": max(map(len, expressions)),
            "raw_rule_file_bytes": raw_paths["reduction_rules"].stat().st_size,
            "identifiers": identifiers,
        },
        "regenerable_scratch_deleted": True,
    }


def _resume_profile(
    *,
    artifact_root: Path,
    run_relative: str,
    sources: Sequence[Mapping[str, Any]],
    command: Sequence[str],
    expected_invariants: Mapping[str, int] | None,
) -> dict[str, Any]:
    """Recover a completed raw profile after downstream postprocessing stopped."""

    run_root = artifact_root / run_relative
    expected_semantics = numeric.expected_project_files(sources)
    for relative, expected in expected_semantics.items():
        path = run_root / relative
        actual = (
            path.read_text(encoding="utf-8")
            if isinstance(expected, str)
            else numeric._read_yaml(path)
        )
        if actual != expected:
            raise SymbolicDynamicKiraError(f"resumed profile input changed: {relative}")
    raw_paths = {
        "masters": run_root / "results" / numeric.FAMILY / "masters",
        "reduction_rules": run_root / "results" / numeric.FAMILY / "kira_targets.m",
        "kira_log": run_root / "kira.log",
        "stdout_log": run_root / "stdout.log",
    }
    if not all(path.is_file() for path in raw_paths.values()):
        raise SymbolicDynamicKiraError("resumed profile lacks a completed raw output")
    masters = parse_kira_masters(
        raw_paths["masters"].read_text(encoding="utf-8"), family=numeric.FAMILY
    )
    rules = numeric.parse_dynamic_kira_rules(
        raw_paths["reduction_rules"].read_text(encoding="utf-8")
    )
    log_text = raw_paths["kira_log"].read_text(encoding="utf-8")
    log_evidence = _parse_profile_log(
        log_text, expected_invariants=expected_invariants
    )
    coverage = {tuple(master["indices"]) for master in masters} | {
        tuple(rule["lhs_indices"]) for rule in rules
    }
    if coverage != {tuple(source["indices"]) for source in sources}:
        raise SymbolicDynamicKiraError("resumed profile source coverage changed")
    expressions = [term["coefficient"] for rule in rules for term in rule["terms"]]
    identifiers = sorted(
        set().union(*(set(_IDENTIFIER_RE.findall(value)) for value in expressions))
    )
    input_hashes = {
        relative: _sha256_file(run_root / relative) for relative in numeric.PROJECT_FILES
    }
    output_hashes = {key: _sha256_file(path) for key, path in raw_paths.items()}
    raw_file_sizes = {
        **{
            f"input:{relative}": (run_root / relative).stat().st_size
            for relative in numeric.PROJECT_FILES
        },
        **{f"output:{key}": path.stat().st_size for key, path in raw_paths.items()},
    }
    internal_times = re.findall(r"Total time:\s*\n?\(\s*([0-9.]+)\s*s\s*\)", log_text)
    if not internal_times:
        raise SymbolicDynamicKiraError("resumed profile log lacks total runtime")
    _clean_kira_scratch(run_root)
    return {
        "run_root": run_relative,
        "command": list(command),
        "exit_code": 0,
        "wall_seconds": internal_times[-1],
        "observed_peak_process_tree_rss_bytes": 0,
        "memory_sampler": "NOT_RECORDED_AFTER_DOWNSTREAM_POSTPROCESS_INTERRUPT",
        "input_files_sha256": input_hashes,
        "input_bundle_sha256": canonical_json_hash(input_hashes),
        "raw_paths": {
            key: path.relative_to(artifact_root).as_posix() for key, path in raw_paths.items()
        },
        "output_files_sha256": output_hashes,
        "output_bundle_sha256": canonical_json_hash(output_hashes),
        "retained_raw_file_sizes_bytes": raw_file_sizes,
        "retained_raw_total_bytes": sum(raw_file_sizes.values()),
        "masters": masters,
        "rules": rules,
        "log_evidence": log_evidence,
        "coefficient_statistics": {
            "expression_count": len(expressions),
            "total_characters": sum(map(len, expressions)),
            "maximum_characters": max(map(len, expressions)),
            "raw_rule_file_bytes": raw_paths["reduction_rules"].stat().st_size,
            "identifiers": identifiers,
        },
        "regenerable_scratch_deleted": True,
    }


def _table_rows(
    table_payload: Mapping[str, Any],
) -> tuple[
    dict[tuple[int, ...], dict[str, CanonicalRational]],
    dict[tuple[int, ...], dict[str, CanonicalRational]],
]:
    alphabet = {
        entry["factor_id"]: entry["canonical_polynomial"]
        for entry in table_payload["denominator_alphabet"]["factors"]
    }
    same_rows = {}
    shifted_rows = {}
    for raw_row in table_payload["rows"]:
        indices = _indices(raw_row["indices"], "symbolic table indices")
        if indices in same_rows:
            raise SymbolicDynamicKiraError("symbolic table repeats source indices")

        def parse_terms(
            raw_terms: Sequence[Mapping[str, Any]], allowed: Sequence[str]
        ) -> dict[str, CanonicalRational]:
            row = {}
            for raw_term in raw_terms:
                target = raw_term["target_master"]
                if target not in allowed or target in row:
                    raise SymbolicDynamicKiraError("symbolic table has an invalid target")
                coefficient_payload = raw_term["coefficient"]
                coefficient = _serialized_canonical_rational(
                    coefficient_payload["canonical_expression"]
                )
                stored_factors = coefficient_payload["denominator_factorization"]
                expected_factors = [
                    {
                        "factor_id": next(
                            factor_id
                            for factor_id, polynomial in alphabet.items()
                            if polynomial == factor
                        ),
                        "power": power,
                    }
                    for factor, power in _factor_denominator(coefficient.denominator)
                ]
                if stored_factors != expected_factors:
                    raise SymbolicDynamicKiraError("stored denominator factorization is stale")
                row[target] = coefficient
            return row

        same_rows[indices] = parse_terms(raw_row["same_D_terms"], SAME_D_MASTER_IDS)
        shifted_rows[indices] = parse_terms(raw_row["shifted_terms"], EXACT_MASTER_IDS)
        if raw_row["symbolic_zero"] != (not same_rows[indices] and not shifted_rows[indices]):
            raise SymbolicDynamicKiraError("stored symbolic zero flag is inconsistent")
    if len(same_rows) != 472:
        raise SymbolicDynamicKiraError("symbolic table lacks 472 rows")
    return same_rows, shifted_rows


@functools.lru_cache(maxsize=8192)
def _serialized_canonical_rational(text: str) -> CanonicalRational:
    """Parse an already certified canonical expression without recancelling it.

    Strict bundle verification regenerates every string from raw Kira output.
    This adapter is used only after artifact/manifest validation and avoids a
    second multivariate GCD pass during specialization and public API use.
    """

    identifiers = set(_IDENTIFIER_RE.findall(text))
    if not identifiers <= set(SYMBOL_NAMES):
        raise SymbolicDynamicKiraError("serialized coefficient has unknown symbols")
    try:
        expression = sp.sympify(text, locals=SYMBOL_BY_NAME, evaluate=True)
        numerator, denominator = sp.fraction(expression)
    except Exception as exc:
        raise SymbolicDynamicKiraError("cannot parse serialized canonical expression") from exc
    denominator_text = _poly_string(denominator)
    return CanonicalRational(
        text,
        _poly_string(numerator),
        denominator_text,
        expression,
    )


def _specialize_rows(
    rows: Mapping[tuple[int, ...], Mapping[str, CanonicalRational]],
    *,
    prime: int,
    invariants: Mapping[str, int],
) -> dict[tuple[int, ...], dict[str, numeric.GFRational]]:
    return {
        indices: {
            master: coefficient.specialize(prime=prime, invariants=invariants)
            for master, coefficient in row.items()
        }
        for indices, row in rows.items()
    }


def _numeric_artifact_rows(
    artifact: Mapping[str, Any], field: str
) -> dict[tuple[int, ...], dict[str, numeric.GFRational]]:
    rows = {}
    for raw_row in artifact["payload"]["rows"]:
        indices = tuple(raw_row["indices"])
        terms = raw_row[field]
        rows[indices] = {
            term["target_master"]: numeric.GFRational.from_payload(term["coefficient"])
            for term in terms
        }
    return rows


def _direct_gf_same_rows(
    *,
    sources: Sequence[Mapping[str, Any]],
    v2: Mapping[str, Any],
    masters: Sequence[Mapping[str, Any]],
    rules: Sequence[Mapping[str, Any]],
    prime: int,
) -> dict[tuple[int, ...], dict[str, numeric.GFRational]]:
    index_to_master = numeric._same_d_index_map(v2)
    master_indices = {tuple(master["indices"]) for master in masters}
    rule_by_indices = {tuple(rule["lhs_indices"]): rule for rule in rules}
    rows = {}
    for source in sources:
        indices = tuple(source["indices"])
        if indices in master_indices:
            rows[indices] = {index_to_master[indices]: numeric.GFRational.one(prime)}
            continue
        row = {}
        for term in rule_by_indices[indices]["terms"]:
            target = index_to_master[tuple(term["master_indices"])]
            row[target] = numeric.GFRational.from_expression(
                term["coefficient"], prime=prime
            )
        rows[indices] = row
    return rows


def _compare_gf_tables(
    left: Mapping[tuple[int, ...], Mapping[str, numeric.GFRational]],
    right: Mapping[tuple[int, ...], Mapping[str, numeric.GFRational]],
    master_order: Sequence[str],
) -> int:
    if set(left) != set(right) or len(left) != 472:
        raise SymbolicDynamicKiraError("GF comparison source inventories differ")
    checks = 0
    prime = next(
        coefficient.prime
        for table in (left, right)
        for row in table.values()
        for coefficient in row.values()
    )
    zero = numeric.GFRational.zero(prime)
    for indices in left:
        for master in master_order:
            if left[indices].get(master, zero) != right[indices].get(master, zero):
                raise SymbolicDynamicKiraError(
                    f"GF specialization mismatch for {indices}->{master}"
                )
            checks += 1
    return checks


def derive_specialization_audit(
    *,
    spec: Mapping[str, Any],
    sources: Sequence[Mapping[str, Any]],
    v2: Mapping[str, Any],
    point_manifest: Mapping[str, Any],
    numeric_table: Mapping[str, Any],
    table_payload: Mapping[str, Any],
    symbolic_run: Mapping[str, Any],
    fresh_run: Mapping[str, Any],
    symbolic_rows: tuple[
        Mapping[tuple[int, ...], Mapping[str, CanonicalRational]],
        Mapping[tuple[int, ...], Mapping[str, CanonicalRational]],
    ]
    | None = None,
) -> dict[str, Any]:
    if symbolic_rows is None:
        same_symbolic, shifted_symbolic = _table_rows(table_payload)
    else:
        same_symbolic, shifted_symbolic = symbolic_rows
    anchor_id = spec["specialization_audits"]["numeric_anchor"]["point_id"]
    anchor_prime, anchor_invariants = _point_invariants(point_manifest, anchor_id)
    symbolic_same_anchor = _specialize_rows(
        same_symbolic, prime=anchor_prime, invariants=anchor_invariants
    )
    symbolic_shifted_anchor = _specialize_rows(
        shifted_symbolic, prime=anchor_prime, invariants=anchor_invariants
    )
    numeric_same = _numeric_artifact_rows(numeric_table, "same_D_terms")
    numeric_shifted = _numeric_artifact_rows(numeric_table, "shifted_terms")
    anchor_same_checks = _compare_gf_tables(
        symbolic_same_anchor, numeric_same, SAME_D_MASTER_IDS
    )
    anchor_shifted_checks = _compare_gf_tables(
        symbolic_shifted_anchor, numeric_shifted, EXACT_MASTER_IDS
    )

    fresh_id = spec["specialization_audits"]["fresh_direct_kira"]["point_id"]
    fresh_prime, fresh_invariants = _point_invariants(point_manifest, fresh_id)
    if fresh_run["log_evidence"]["set_values"] != fresh_invariants:
        raise SymbolicDynamicKiraError("fresh raw run used another invariant point")
    symbolic_same_fresh = _specialize_rows(
        same_symbolic, prime=fresh_prime, invariants=fresh_invariants
    )
    symbolic_shifted_fresh = _specialize_rows(
        shifted_symbolic, prime=fresh_prime, invariants=fresh_invariants
    )
    direct_same_fresh = _direct_gf_same_rows(
        sources=sources,
        v2=v2,
        masters=fresh_run["masters"],
        rules=fresh_run["rules"],
        prime=fresh_prime,
    )
    v2_shift_raw = numeric._v2_entry_map(
        v2["same_D_to_shifted_map"]["entries"], "same_D_to_shifted_map.entries"
    )
    v2_shift_fresh = numeric._specialize_v2_map(
        v2_shift_raw, prime=fresh_prime, invariants=fresh_invariants
    )
    direct_shifted_fresh = {
        indices: numeric._compose_row(row, v2_shift_fresh)
        for indices, row in direct_same_fresh.items()
    }
    fresh_same_checks = _compare_gf_tables(
        symbolic_same_fresh, direct_same_fresh, SAME_D_MASTER_IDS
    )
    fresh_shifted_checks = _compare_gf_tables(
        symbolic_shifted_fresh, direct_shifted_fresh, EXACT_MASTER_IDS
    )
    if symbolic_run["log_evidence"]["set_values"]:
        raise SymbolicDynamicKiraError("full-symbolic raw run unexpectedly set invariants")
    if not (
        symbolic_run["log_evidence"]["dimension_symbol_preserved"]
        and fresh_run["log_evidence"]["dimension_symbol_preserved"]
    ):
        raise SymbolicDynamicKiraError("one raw profile fixed d")
    return {
        "schema_version": 1,
        "status": "TWO_COMPLETE_SPECIALIZATIONS_AND_EXACT_COMPOSITION_VERIFIED",
        "numeric_anchor": {
            "point_id": anchor_id,
            "prime": anchor_prime,
            "adjacent_invariants": anchor_invariants,
            "numeric_table_sha256": numeric_table["content_hash"],
            "same_D_component_comparison_count": anchor_same_checks,
            "shifted_component_comparison_count": anchor_shifted_checks,
            "all_residuals_zero": True,
        },
        "fresh_direct_kira": {
            "point_id": fresh_id,
            "prime": fresh_prime,
            "adjacent_invariants": fresh_invariants,
            "same_D_component_comparison_count": fresh_same_checks,
            "shifted_component_comparison_count": fresh_shifted_checks,
            "direct_Kira_unreduced_integrals": fresh_run["log_evidence"][
                "unreduced_integrals"
            ],
            "all_residuals_zero": True,
        },
        "dimension_symbol_audit": {
            "symbolic_command_set_values": symbolic_run["log_evidence"]["set_values"],
            "fresh_command_set_values": fresh_run["log_evidence"]["set_values"],
            "d_set_value_occurrences": 0,
            "D_loop_set_value_occurrences": 0,
            "epsilon_set_value_occurrences": 0,
            "passed": True,
        },
        "total_GF_component_comparison_count": (
            anchor_same_checks
            + anchor_shifted_checks
            + fresh_same_checks
            + fresh_shifted_checks
        ),
        "all_specialization_residuals_zero": True,
        "claim_boundary": {
            "fresh_profile_is_second_IBP_backend": False,
            "external_leg_prescription_complete": False,
            "integration_complete": False,
            "amplitude_complete": False,
            "gate1_complete": False,
        },
    }


def _verify_profile_record(
    *,
    artifact_root: Path,
    record: Mapping[str, Any],
    expected_run_relative: str,
    expected_command: Sequence[str],
    expected_invariants: Mapping[str, int] | None,
    sources: Sequence[Mapping[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    if record.get("run_root") != expected_run_relative:
        raise SymbolicDynamicKiraError("recorded profile run root changed")
    if record.get("command") != list(expected_command):
        raise SymbolicDynamicKiraError("recorded Kira profile command changed")
    input_hashes = _mapping(record.get("input_files_sha256"), "profile input hashes")
    if set(input_hashes) != set(numeric.PROJECT_FILES):
        raise SymbolicDynamicKiraError("profile input hash shape changed")
    expected_semantics = numeric.expected_project_files(sources)
    live_input_hashes = {}
    sizes = {}
    for relative in numeric.PROJECT_FILES:
        path = _resolve_raw_file(
            artifact_root, f"{expected_run_relative}/{relative}"
        )
        live_input_hashes[relative] = _sha256_file(path)
        sizes[f"input:{relative}"] = path.stat().st_size
        expected = expected_semantics[relative]
        actual = (
            path.read_text(encoding="utf-8")
            if isinstance(expected, str)
            else numeric._read_yaml(path)
        )
        if actual != expected:
            raise SymbolicDynamicKiraError(f"raw profile input changed: {relative}")
    if dict(input_hashes) != live_input_hashes:
        raise SymbolicDynamicKiraError("raw profile input hash mismatch")
    if record.get("input_bundle_sha256") != canonical_json_hash(live_input_hashes):
        raise SymbolicDynamicKiraError("raw profile input bundle hash mismatch")
    raw_paths = _mapping(record.get("raw_paths"), "profile raw paths")
    output_hashes = _mapping(record.get("output_files_sha256"), "profile output hashes")
    if set(raw_paths) != set(RAW_OUTPUT_KEYS) or set(output_hashes) != set(RAW_OUTPUT_KEYS):
        raise SymbolicDynamicKiraError("profile raw output shape changed")
    resolved = {key: _resolve_raw_file(artifact_root, raw_paths[key]) for key in RAW_OUTPUT_KEYS}
    live_output_hashes = {key: _sha256_file(path) for key, path in resolved.items()}
    for key, path in resolved.items():
        sizes[f"output:{key}"] = path.stat().st_size
    if dict(output_hashes) != live_output_hashes:
        raise SymbolicDynamicKiraError("raw profile output hash mismatch")
    if record.get("output_bundle_sha256") != canonical_json_hash(live_output_hashes):
        raise SymbolicDynamicKiraError("raw profile output bundle hash mismatch")
    if record.get("retained_raw_file_sizes_bytes") != sizes:
        raise SymbolicDynamicKiraError("recorded profile raw sizes changed")
    if record.get("retained_raw_total_bytes") != sum(sizes.values()):
        raise SymbolicDynamicKiraError("recorded profile raw total size changed")
    masters = parse_kira_masters(
        resolved["masters"].read_text(encoding="utf-8"), family=numeric.FAMILY
    )
    rules = numeric.parse_dynamic_kira_rules(
        resolved["reduction_rules"].read_text(encoding="utf-8")
    )
    log_evidence = _parse_profile_log(
        resolved["kira_log"].read_text(encoding="utf-8"),
        expected_invariants=expected_invariants,
    )
    expressions = [term["coefficient"] for rule in rules for term in rule["terms"]]
    identifiers = sorted(
        set().union(*(set(_IDENTIFIER_RE.findall(value)) for value in expressions))
    )
    statistics = {
        "expression_count": len(expressions),
        "total_characters": sum(map(len, expressions)),
        "maximum_characters": max(map(len, expressions)),
        "raw_rule_file_bytes": resolved["reduction_rules"].stat().st_size,
        "identifiers": identifiers,
    }
    if (
        record.get("masters") != masters
        or record.get("rules") != rules
        or record.get("log_evidence") != log_evidence
        or record.get("coefficient_statistics") != statistics
        or record.get("exit_code") != 0
    ):
        raise SymbolicDynamicKiraError("profile record differs from strict raw parsing")
    source_indices = {tuple(source["indices"]) for source in sources}
    coverage = {tuple(master["indices"]) for master in masters} | {
        tuple(rule["lhs_indices"]) for rule in rules
    }
    if coverage != source_indices or len(rules) != 461 or len(masters) != 11:
        raise SymbolicDynamicKiraError("strict profile parser lost source coverage")
    run_root = artifact_root / expected_run_relative
    forbidden_paths = (
        run_root / "tmp",
        run_root / "sectormappings",
        run_root / "results/kira.db",
        run_root / "results/preferredMasters",
        run_root / "results" / numeric.FAMILY / "masters.final",
    )
    if any(path.exists() for path in forbidden_paths):
        raise SymbolicDynamicKiraError("regenerable Kira scratch/database was retained")
    if record.get("regenerable_scratch_deleted") is not True:
        raise SymbolicDynamicKiraError("profile cleanup status changed")
    return masters, rules, log_evidence


def _build_artifacts(
    *,
    spec: Mapping[str, Any],
    upstreams: Mapping[str, Any],
    backend: Mapping[str, Any],
    symbolic_run: Mapping[str, Any],
    fresh_run: Mapping[str, Any],
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    sources = upstreams["sources"]
    v2 = upstreams["v2"]
    spec_hash = canonical_json_hash(dict(spec))
    anchor_id = spec["specialization_audits"]["numeric_anchor"]["point_id"]
    fresh_id = spec["specialization_audits"]["fresh_direct_kira"]["point_id"]
    anchor_prime, anchor_invariants = _point_invariants(
        upstreams["point_manifest"], anchor_id
    )
    fresh_prime, fresh_invariants = _point_invariants(
        upstreams["point_manifest"], fresh_id
    )
    spec_artifact = make_artifact(
        artifact_type="SymbolicDynamicKiraStageSpec",
        spec_hash=spec_hash,
        payload={"symbolic_dynamic_kira_spec": dict(spec)},
    )
    upstream_artifact = make_artifact(
        artifact_type="SymbolicDynamicKiraUpstreamSnapshot",
        spec_hash=spec_hash,
        payload={
            "bridge_certificate_sha256": upstreams["bridge"]["content_hash"],
            "bridge_regular_target_sha256": upstreams["bridge"]["payload"][
                "regular_unreduced_scalar_target"
            ]["target_hash"],
            "source_inventory_sha256": canonical_json_hash(list(sources)),
            "source_count": len(sources),
            "v2_spec_sha256": canonical_json_hash(v2),
            "v2_manifest_sha256": upstreams["v2_manifest"]["content_hash"],
            "v2_certificate_sha256": upstreams["v2_certificate"]["content_hash"],
            "numeric_dynamic_manifest_sha256": upstreams["numeric_manifest"][
                "content_hash"
            ],
            "numeric_dynamic_table_sha256": upstreams["numeric_table"]["content_hash"],
            "point_manifest_sha256": upstreams["point_manifest"]["content_hash"],
            "numeric_anchor": {
                "point_id": anchor_id,
                "prime": anchor_prime,
                "adjacent_invariants": anchor_invariants,
            },
            "fresh_direct_point": {
                "point_id": fresh_id,
                "prime": fresh_prime,
                "adjacent_invariants": fresh_invariants,
            },
            "external_leg_prescription_status": upstreams["bridge"]["payload"][
                "external_leg_bubble_residues"
            ]["prescription_status"],
        },
        upstream_hashes=[spec_artifact["content_hash"]],
    )
    input_artifact = make_artifact(
        artifact_type="SymbolicDynamicKiraInputProfiles",
        spec_hash=spec_hash,
        payload={
            "backend": dict(backend),
            "sources": list(sources),
            "source_inventory_sha256": canonical_json_hash(list(sources)),
            "project_path": str(DEFAULT_PROJECT_PATH),
            "derived_bounds": numeric.derive_seed_bounds(sources),
            "symbolic_command": symbolic_run["command"],
            "fresh_command": fresh_run["command"],
            "symbolic_set_values": symbolic_run["log_evidence"]["set_values"],
            "fresh_set_values": fresh_run["log_evidence"]["set_values"],
            "dimension_set_value": None,
        },
        upstream_hashes=[upstream_artifact["content_hash"]],
    )
    symbolic_output_artifact = make_artifact(
        artifact_type="SymbolicDynamicKiraRawOutput",
        spec_hash=spec_hash,
        payload={"run": dict(symbolic_run)},
        upstream_hashes=[input_artifact["content_hash"]],
    )
    fresh_output_artifact = make_artifact(
        artifact_type="SymbolicDynamicKiraFreshGFRawOutput",
        spec_hash=spec_hash,
        payload={"run": dict(fresh_run)},
        upstream_hashes=[input_artifact["content_hash"]],
    )
    same_symbolic_rows, shifted_symbolic_rows, table_result = _table_objects_from_inputs(
        sources=sources,
        v2=v2,
        masters=symbolic_run["masters"],
        rules=symbolic_run["rules"],
    )
    table_payload = json.loads(
        canonical_json_bytes(table_result["payload"]).decode("utf-8")
    )
    table_artifact = make_artifact(
        artifact_type="SymbolicDynamicKiraReductionTable",
        spec_hash=spec_hash,
        payload=table_payload,
        upstream_hashes=[
            symbolic_output_artifact["content_hash"],
            upstream_artifact["content_hash"],
        ],
    )
    audit_payload = derive_specialization_audit(
        spec=spec,
        sources=sources,
        v2=v2,
        point_manifest=upstreams["point_manifest"],
        numeric_table=upstreams["numeric_table"],
        table_payload=table_payload,
        symbolic_run=symbolic_run,
        fresh_run=fresh_run,
        symbolic_rows=(same_symbolic_rows, shifted_symbolic_rows),
    )
    audit_artifact = make_artifact(
        artifact_type="SymbolicDynamicKiraSpecializationAudit",
        spec_hash=spec_hash,
        payload=audit_payload,
        upstream_hashes=[
            table_artifact["content_hash"],
            fresh_output_artifact["content_hash"],
            upstream_artifact["content_hash"],
        ],
    )
    retained_raw_bytes = (
        symbolic_run["retained_raw_total_bytes"]
        + fresh_run["retained_raw_total_bytes"]
    )
    certificate_payload = {
        "schema_version": 1,
        "status": "SYMBOLIC_SINGLE_KIRA_REDUCTION_TABLE_VERIFIED",
        "table": {
            "content_sha256": table_artifact["content_hash"],
            "source_count": table_payload["source_coverage"]["source_count"],
            "symbolic_zero_count": table_payload["source_coverage"][
                "symbolic_zero_count"
            ],
            "same_D_master_count": len(SAME_D_MASTER_IDS),
            "shifted_master_count": len(EXACT_MASTER_IDS),
            "denominator_factor_count": table_payload["denominator_alphabet"][
                "factor_count"
            ],
            "denominator_alphabet_sha256": table_payload["denominator_alphabet"][
                "alphabet_sha256"
            ],
            "serialized_artifact_bytes": len(canonical_json_bytes(table_artifact)),
        },
        "raw_profiles": {
            "symbolic": {
                "wall_seconds": symbolic_run["wall_seconds"],
                "observed_peak_process_tree_rss_bytes": symbolic_run[
                    "observed_peak_process_tree_rss_bytes"
                ],
                "raw_rule_file_bytes": symbolic_run["coefficient_statistics"][
                    "raw_rule_file_bytes"
                ],
                "maximum_coefficient_characters": symbolic_run[
                    "coefficient_statistics"
                ]["maximum_characters"],
                "preserved_identifiers": symbolic_run["coefficient_statistics"][
                    "identifiers"
                ],
            },
            "fresh_GF": {
                "point_id": fresh_id,
                "wall_seconds": fresh_run["wall_seconds"],
                "observed_peak_process_tree_rss_bytes": fresh_run[
                    "observed_peak_process_tree_rss_bytes"
                ],
                "unreduced_integrals": fresh_run["log_evidence"][
                    "unreduced_integrals"
                ],
            },
            "retained_raw_total_bytes": retained_raw_bytes,
            "regenerable_database_and_scratch_deleted": True,
        },
        "audits": {
            "content_sha256": audit_artifact["content_hash"],
            "numeric_anchor_all_rows_equal": audit_payload["numeric_anchor"][
                "all_residuals_zero"
            ],
            "fresh_direct_all_rows_equal": audit_payload["fresh_direct_kira"][
                "all_residuals_zero"
            ],
            "total_GF_component_comparison_count": audit_payload[
                "total_GF_component_comparison_count"
            ],
            "dimension_symbol_preserved": audit_payload["dimension_symbol_audit"][
                "passed"
            ],
            "unit_power_dual_anchor_count": table_payload["exact_symbolic_audits"][
                "unit_power_dual_backend_anchor_count"
            ],
            "exact_composition_component_check_count": table_payload[
                "exact_symbolic_audits"
            ]["same_D_to_shifted_composition_component_check_count"],
        },
        "API": {
            "function": "specialize_and_reweight_symbolic_inventory",
            "required_inventory_count": 472,
            "inputs": ["source_weights", "adjacent_invariants", "prime"],
            "output": "exact_shifted_scalar_5pt_v2 canonical_mi_vector over GF(p)(d)",
            "same_inventory_only": True,
        },
        "claim_boundary": {
            "all_non_unit_power_rows_multi_backend": False,
            "external_leg_prescription_complete": False,
            "integration_complete": False,
            "partial_amplitude_complete": False,
            "path_B_complete": False,
            "gate1_complete": False,
            "scheme_interpolation_complete": False,
        },
    }
    certificate_artifact = make_artifact(
        artifact_type="SymbolicDynamicKiraReductionCertificate",
        spec_hash=spec_hash,
        payload=certificate_payload,
        upstream_hashes=[table_artifact["content_hash"], audit_artifact["content_hash"]],
    )
    artifacts = {
        SPEC_ARTIFACT_PATH: spec_artifact,
        UPSTREAM_ARTIFACT_PATH: upstream_artifact,
        INPUT_ARTIFACT_PATH: input_artifact,
        SYMBOLIC_OUTPUT_ARTIFACT_PATH: symbolic_output_artifact,
        FRESH_OUTPUT_ARTIFACT_PATH: fresh_output_artifact,
        TABLE_ARTIFACT_PATH: table_artifact,
        AUDIT_ARTIFACT_PATH: audit_artifact,
        CERTIFICATE_PATH: certificate_artifact,
    }
    manifest = make_bundle_manifest(
        artifacts,
        spec_hash=spec_hash,
        root_hashes=[certificate_artifact["content_hash"]],
        metadata={"runner": "autobcj_minireplay.symbolic_dynamic_kira_reduction"},
    )
    return artifacts, manifest


def build_symbolic_dynamic_kira_bundle(
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    project_path: str | Path = DEFAULT_PROJECT_PATH,
    kira_wrapper: str | Path = DEFAULT_KIRA_WRAPPER,
    kira_binary: str | Path = DEFAULT_KIRA_BINARY,
    strict_numeric_raw: bool = True,
) -> dict[str, Any]:
    spec = load_symbolic_stage_spec(spec_path)
    upstreams = _load_upstreams(spec, strict_numeric_raw=strict_numeric_raw)
    sources = upstreams["sources"]
    project = Path(project_path).resolve()
    numeric.validate_dynamic_project(project, sources)
    wrapper = Path(kira_wrapper).resolve()
    backend = numeric._binary_provenance(wrapper, Path(kira_binary).resolve())
    profile = spec["symbolic_kira_profile"]
    symbolic_command = _profile_command(
        wrapper=wrapper,
        workers=profile["workers"],
        ordering=profile["integral_ordering"],
    )
    fresh_id = spec["specialization_audits"]["fresh_direct_kira"]["point_id"]
    fresh_prime, fresh_invariants = _point_invariants(
        upstreams["point_manifest"], fresh_id
    )
    fresh_command = _profile_command(
        wrapper=wrapper,
        workers=profile["workers"],
        ordering=profile["integral_ordering"],
        prime=fresh_prime,
        invariants=fresh_invariants,
    )
    root = Path(artifact_root).resolve()
    symbolic_complete = (
        root / SYMBOLIC_RUN_RELATIVE / "results" / numeric.FAMILY / "kira_targets.m"
    ).is_file()
    fresh_complete = (
        root / FRESH_RUN_RELATIVE / "results" / numeric.FAMILY / "kira_targets.m"
    ).is_file()
    symbolic_run = (
        _resume_profile(
            artifact_root=root,
            run_relative=SYMBOLIC_RUN_RELATIVE,
            sources=sources,
            command=symbolic_command,
            expected_invariants=None,
        )
        if symbolic_complete
        else _run_profile(
            artifact_root=root,
            run_relative=SYMBOLIC_RUN_RELATIVE,
            project=project,
            sources=sources,
            command=symbolic_command,
            expected_invariants=None,
        )
    )
    fresh_run = (
        _resume_profile(
            artifact_root=root,
            run_relative=FRESH_RUN_RELATIVE,
            sources=sources,
            command=fresh_command,
            expected_invariants=fresh_invariants,
        )
        if fresh_complete
        else _run_profile(
            artifact_root=root,
            run_relative=FRESH_RUN_RELATIVE,
            project=project,
            sources=sources,
            command=fresh_command,
            expected_invariants=fresh_invariants,
        )
    )
    artifacts, manifest = _build_artifacts(
        spec=spec,
        upstreams=upstreams,
        backend=backend,
        symbolic_run=symbolic_run,
        fresh_run=fresh_run,
    )
    for relative, artifact in artifacts.items():
        write_artifact(root / relative, artifact)
    manifest_path = write_artifact(root / MANIFEST_NAME, manifest)
    verified = verify_symbolic_dynamic_kira_bundle(
        manifest_path,
        check_runtime=True,
        strict_numeric_raw=strict_numeric_raw,
        check_live_spec=True,
    )
    return {
        "manifest_path": str(manifest_path),
        **verified,
        "symbolic_wall_seconds": symbolic_run["wall_seconds"],
        "fresh_wall_seconds": fresh_run["wall_seconds"],
        "symbolic_peak_rss_bytes": symbolic_run[
            "observed_peak_process_tree_rss_bytes"
        ],
        "fresh_peak_rss_bytes": fresh_run["observed_peak_process_tree_rss_bytes"],
    }


def verify_symbolic_dynamic_kira_bundle(
    manifest_path: str | Path = DEFAULT_ARTIFACT_ROOT / MANIFEST_NAME,
    *,
    check_runtime: bool = True,
    strict_numeric_raw: bool = True,
    check_live_spec: bool = True,
) -> dict[str, Any]:
    manifest_path = Path(manifest_path).resolve()
    root = manifest_path.parent
    graph = verify_bundle_manifest(manifest_path, bundle_root=root)
    paths = (
        SPEC_ARTIFACT_PATH,
        UPSTREAM_ARTIFACT_PATH,
        INPUT_ARTIFACT_PATH,
        SYMBOLIC_OUTPUT_ARTIFACT_PATH,
        FRESH_OUTPUT_ARTIFACT_PATH,
        TABLE_ARTIFACT_PATH,
        AUDIT_ARTIFACT_PATH,
        CERTIFICATE_PATH,
    )
    actual = {path: read_artifact(root / path) for path in paths}
    embedded_spec = actual[SPEC_ARTIFACT_PATH]["payload"].get(
        "symbolic_dynamic_kira_spec"
    )
    spec = load_symbolic_stage_spec(DEFAULT_SPEC_PATH) if check_live_spec else embedded_spec
    if embedded_spec != spec:
        raise SymbolicDynamicKiraError("embedded symbolic spec differs from live source")
    spec_hash = canonical_json_hash(spec)
    if any(artifact["spec_hash"] != spec_hash for artifact in actual.values()):
        raise SymbolicDynamicKiraError("symbolic bundle artifacts disagree on spec hash")
    upstreams = _load_upstreams(spec, strict_numeric_raw=strict_numeric_raw)
    sources = upstreams["sources"]
    input_payload = actual[INPUT_ARTIFACT_PATH]["payload"]
    if input_payload.get("sources") != sources:
        raise SymbolicDynamicKiraError("embedded sources differ from live bridge")
    if input_payload.get("source_inventory_sha256") != canonical_json_hash(sources):
        raise SymbolicDynamicKiraError("embedded source hash is stale")
    if input_payload.get("derived_bounds") != {"r": 5, "s": 4, "d": 0}:
        raise SymbolicDynamicKiraError("embedded automatic bounds changed")
    if input_payload.get("dimension_set_value") is not None:
        raise SymbolicDynamicKiraError("embedded profile fixed the dimension")
    backend = input_payload["backend"]
    if check_runtime:
        live_backend = numeric._binary_provenance(
            Path(backend["wrapper_path"]), Path(backend["binary_path"])
        )
        if live_backend != backend:
            raise SymbolicDynamicKiraError("live Kira backend differs from recorded provenance")
    profile = spec["symbolic_kira_profile"]
    symbolic_command = _profile_command(
        wrapper=Path(backend["wrapper_path"]),
        workers=profile["workers"],
        ordering=profile["integral_ordering"],
    )
    fresh_id = spec["specialization_audits"]["fresh_direct_kira"]["point_id"]
    fresh_prime, fresh_invariants = _point_invariants(
        upstreams["point_manifest"], fresh_id
    )
    fresh_command = _profile_command(
        wrapper=Path(backend["wrapper_path"]),
        workers=profile["workers"],
        ordering=profile["integral_ordering"],
        prime=fresh_prime,
        invariants=fresh_invariants,
    )
    if input_payload.get("symbolic_command") != symbolic_command:
        raise SymbolicDynamicKiraError("embedded symbolic command changed")
    if input_payload.get("fresh_command") != fresh_command:
        raise SymbolicDynamicKiraError("embedded fresh command changed")
    symbolic_record = actual[SYMBOLIC_OUTPUT_ARTIFACT_PATH]["payload"]["run"]
    fresh_record = actual[FRESH_OUTPUT_ARTIFACT_PATH]["payload"]["run"]
    symbolic_masters, symbolic_rules, symbolic_log = _verify_profile_record(
        artifact_root=root,
        record=symbolic_record,
        expected_run_relative=SYMBOLIC_RUN_RELATIVE,
        expected_command=symbolic_command,
        expected_invariants=None,
        sources=sources,
    )
    fresh_masters, fresh_rules, fresh_log = _verify_profile_record(
        artifact_root=root,
        record=fresh_record,
        expected_run_relative=FRESH_RUN_RELATIVE,
        expected_command=fresh_command,
        expected_invariants=fresh_invariants,
        sources=sources,
    )
    regenerated_symbolic = dict(symbolic_record)
    regenerated_symbolic.update(
        {"masters": symbolic_masters, "rules": symbolic_rules, "log_evidence": symbolic_log}
    )
    regenerated_fresh = dict(fresh_record)
    regenerated_fresh.update(
        {"masters": fresh_masters, "rules": fresh_rules, "log_evidence": fresh_log}
    )
    expected, expected_manifest = _build_artifacts(
        spec=spec,
        upstreams=upstreams,
        backend=backend,
        symbolic_run=regenerated_symbolic,
        fresh_run=regenerated_fresh,
    )
    for path in paths:
        if actual[path] != expected[path]:
            raise SymbolicDynamicKiraError(
                f"{path} differs from strict raw-derived regeneration"
            )
    if read_artifact(manifest_path) != expected_manifest:
        raise SymbolicDynamicKiraError("symbolic manifest differs from strict regeneration")
    table = actual[TABLE_ARTIFACT_PATH]
    audit = actual[AUDIT_ARTIFACT_PATH]
    certificate = actual[CERTIFICATE_PATH]
    return {
        "artifact_count": graph.artifact_count,
        "manifest_hash": graph.manifest_hash,
        "spec_hash": spec_hash,
        "table_hash": table["content_hash"],
        "audit_hash": audit["content_hash"],
        "certificate_hash": certificate["content_hash"],
        "source_count": table["payload"]["source_coverage"]["source_count"],
        "symbolic_zero_count": table["payload"]["source_coverage"][
            "symbolic_zero_count"
        ],
        "denominator_factor_count": table["payload"]["denominator_alphabet"][
            "factor_count"
        ],
        "GF_component_comparison_count": audit["payload"][
            "total_GF_component_comparison_count"
        ],
        "dimension_symbol_preserved": audit["payload"]["dimension_symbol_audit"][
            "passed"
        ],
        "status": certificate["payload"]["status"],
    }


def load_symbolic_reduction_rows(
    manifest_path: str | Path = DEFAULT_ARTIFACT_ROOT / MANIFEST_NAME,
    *,
    verify_raw_bundle: bool = True,
) -> dict[tuple[int, ...], dict[str, CanonicalRational]]:
    manifest_path = Path(manifest_path).resolve()
    if verify_raw_bundle:
        verify_symbolic_dynamic_kira_bundle(
            manifest_path,
            check_runtime=False,
            strict_numeric_raw=True,
            check_live_spec=True,
        )
    else:
        verify_bundle_manifest(manifest_path, bundle_root=manifest_path.parent)
    table = read_artifact(manifest_path.parent / TABLE_ARTIFACT_PATH)
    _same, shifted = _cached_serialized_table_rows(
        table["content_hash"],
        canonical_json_bytes(table["payload"]).decode("utf-8"),
    )
    return shifted


@functools.lru_cache(maxsize=2)
def _cached_serialized_table_rows(
    table_content_hash: str, payload_json: str
) -> tuple[
    dict[tuple[int, ...], dict[str, CanonicalRational]],
    dict[tuple[int, ...], dict[str, CanonicalRational]],
]:
    _require_hash(table_content_hash, "symbolic table content hash")
    return _table_rows(json.loads(payload_json))


def specialize_and_reweight_symbolic_inventory(
    source_weights: Mapping[tuple[int, int, int, int, int], int],
    invariants: Mapping[str, int],
    prime: int,
    *,
    manifest_path: str | Path = DEFAULT_ARTIFACT_ROOT / MANIFEST_NAME,
    verify_raw_bundle: bool = True,
) -> dict[str, Any]:
    """Specialize and reweight the symbolic table for exactly the same inventory."""

    if type(prime) is not int or prime < 3 or not sp.isprime(prime):
        raise SymbolicDynamicKiraError("API prime must be an odd prime")
    if not isinstance(invariants, Mapping) or set(invariants) != set(numeric.INVARIANTS):
        raise SymbolicDynamicKiraError("API requires exactly five adjacent invariants")
    invariant_values = {}
    for name in numeric.INVARIANTS:
        value = invariants[name]
        if type(value) is not int or not 0 <= value < prime:
            raise SymbolicDynamicKiraError(f"{name} is not a canonical GF residue")
        invariant_values[name] = value
    normalized_weights = {}
    if not isinstance(source_weights, Mapping):
        raise SymbolicDynamicKiraError("source_weights must be a mapping")
    for raw_indices, weight in source_weights.items():
        indices = _indices(raw_indices, "API source indices")
        if type(weight) is not int or indices in normalized_weights:
            raise SymbolicDynamicKiraError("API source weights must be unique integers")
        normalized_weights[indices] = weight % prime
    manifest_path = Path(manifest_path).resolve()
    if verify_raw_bundle:
        verify_symbolic_dynamic_kira_bundle(
            manifest_path,
            check_runtime=False,
            strict_numeric_raw=True,
            check_live_spec=True,
        )
    else:
        verify_bundle_manifest(manifest_path, bundle_root=manifest_path.parent)
    table_artifact = read_artifact(manifest_path.parent / TABLE_ARTIFACT_PATH)
    raw_rows = table_artifact["payload"]["rows"]
    inventory = {_indices(row["indices"], "API table indices") for row in raw_rows}
    if len(inventory) != 472:
        raise SymbolicDynamicKiraError("API table does not contain 472 unique indices")
    missing = inventory - set(normalized_weights)
    extra = set(normalized_weights) - inventory
    if missing or extra:
        raise SymbolicDynamicKiraError(
            f"API requires exact 472 inventory: missing={len(missing)}, extra={len(extra)}"
        )
    same_vector = {
        master: numeric.GFRational.zero(prime) for master in SAME_D_MASTER_IDS
    }
    specialized_component_count = 0
    invariant_tuple = tuple(
        (name, invariant_values[name]) for name in numeric.INVARIANTS
    )
    for raw_row in raw_rows:
        indices = tuple(raw_row["indices"])
        weight = normalized_weights[indices]
        for term in raw_row["same_D_terms"]:
            master = term["target_master"]
            value = _specialize_text_before_parse(
                term["coefficient"]["canonical_expression"],
                prime,
                invariant_tuple,
            )
            same_vector[master] = same_vector[master] + value.scale(weight)
            specialized_component_count += 1
    v2 = load_canonical_integral_basis_v2_spec().to_dict()
    if canonical_json_hash(v2) != load_symbolic_stage_spec()["upstream"][
        "canonical_integral_basis_v2_spec_sha256"
    ]:
        raise SymbolicDynamicKiraError("API live v2 spec differs from the symbolic stage")
    shift_raw = numeric._v2_entry_map(
        v2["same_D_to_shifted_map"]["entries"], "same_D_to_shifted_map.entries"
    )
    shift_map = {
        source: {
            target: _specialize_text_before_parse(
                expression, prime, invariant_tuple
            )
            for target, expression in terms.items()
        }
        for source, terms in shift_raw.items()
    }
    vector = numeric._compose_row(
        {master: value for master, value in same_vector.items() if not value.is_zero},
        shift_map,
    )
    full_vector = {
        master: vector.get(master, numeric.GFRational.zero(prime))
        for master in EXACT_MASTER_IDS
    }
    components = {master: full_vector[master].payload() for master in EXACT_MASTER_IDS}
    laurent = {
        master: full_vector[master].laurent_at_d4_minus_2epsilon()
        for master in EXACT_MASTER_IDS
    }
    return {
        "representation": "canonical_mi_vector",
        "basis_id": "exact_shifted_scalar_5pt_v2",
        "coefficient_field": f"GF({prime})(d)",
        "prime": prime,
        "adjacent_invariants": invariant_values,
        "source_inventory_count": len(inventory),
        "source_inventory_sha256": canonical_json_hash(
            [list(indices) for indices in sorted(inventory)]
        ),
        "weight_vector_sha256": canonical_json_hash(
            [
                {
                    "indices": list(indices),
                    "weight_mod_prime": normalized_weights[indices],
                }
                for indices in sorted(normalized_weights)
            ]
        ),
        "specialized_nonzero_symbolic_component_count": specialized_component_count,
        "components": components,
        "component_vector_sha256": canonical_json_hash(components),
        "d4_minus_2epsilon_component_audit": laurent,
        "reuse_boundary": {
            "same_472_exponent_inventory_only": True,
            "new_profile_inventory_completeness_claimed": False,
            "partial_amplitude_interpretation_claimed": False,
            "external_leg_prescription_complete": False,
            "integration_complete": False,
            "gate1_complete": False,
        },
    }


@functools.lru_cache(maxsize=16384)
def _specialize_text_before_parse(
    expression: str,
    prime: int,
    invariants: tuple[tuple[str, int], ...],
) -> numeric.GFRational:
    values = dict(invariants)
    specialized = re.sub(r"\bD_loop\b", "d", expression)
    for name in sorted(values, key=len, reverse=True):
        specialized = re.sub(rf"\b{name}\b", str(values[name]), specialized)
    if set(_IDENTIFIER_RE.findall(specialized)) - {"d"}:
        raise SymbolicDynamicKiraError("textual GF specialization retained kinematic symbols")
    return numeric.GFRational.from_expression(specialized, prime=prime)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    build = subparsers.add_parser("build", help="run both Kira profiles and build the DAG")
    build.add_argument("--no-strict-numeric-raw", action="store_true")
    verify = subparsers.add_parser("verify", help="strictly regenerate from retained raw files")
    verify.add_argument(
        "--manifest", type=Path, default=DEFAULT_ARTIFACT_ROOT / MANIFEST_NAME
    )
    verify.add_argument("--no-runtime-check", action="store_true")
    verify.add_argument("--no-strict-numeric-raw", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "build":
        result = build_symbolic_dynamic_kira_bundle(
            strict_numeric_raw=not args.no_strict_numeric_raw
        )
    else:
        result = verify_symbolic_dynamic_kira_bundle(
            args.manifest,
            check_runtime=not args.no_runtime_check,
            strict_numeric_raw=not args.no_strict_numeric_raw,
        )
    print(json.dumps(result, sort_keys=True))
    return 0


__all__ = [
    "AUDIT_ARTIFACT_PATH",
    "CERTIFICATE_PATH",
    "CanonicalRational",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_SPEC_PATH",
    "MANIFEST_NAME",
    "SymbolicDynamicKiraError",
    "TABLE_ARTIFACT_PATH",
    "build_symbolic_dynamic_kira_bundle",
    "derive_symbolic_table_payload",
    "load_symbolic_reduction_rows",
    "load_symbolic_stage_spec",
    "specialize_and_reweight_symbolic_inventory",
    "verify_symbolic_dynamic_kira_bundle",
]


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
