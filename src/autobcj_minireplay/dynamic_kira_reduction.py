"""Dynamic Kira reduction of the coefficient-linked five-point target.

The input inventory is read from the graph-summed bridge certificate.  Every
one of its 472 distinct five-index sources is written to Kira's mandatory
target file, including integrals which Kira later reports as zero.  The five
external-leg graph families carrying an unresolved ``1/k_i^2`` factor remain
outside this ordinary target and are preserved as an upstream blocker.

Only the five adjacent invariants are specialized to their certified finite-
field point.  Kira's dimension symbol ``d`` is never assigned, so the result is
a table over ``GF(p)(d)`` rather than a reduction at ``d=6``.  The actual raw
Kira table is normalized into the certified same-D 11-master order and then
composed with the v2 sourced dimension recurrence.  This module does not
integrate the masters, build path B, or claim Gate 1.
"""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import time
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
    verify_canonical_integral_basis_v2_bundle,
)
from .integral_basis import (
    build_kira_integralfamilies_config,
    build_kira_kinematics_config,
    load_integral_basis_spec,
)
from .integrand_reduction_bridge import (
    DEFAULT_HELICITY_POINT_PATH,
    verify_integrand_reduction_bridge_certificate,
)
from .kira_rank_probe import parse_kira_masters


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/dynamic_kira_reduction_5pt.yaml"
DEFAULT_BRIDGE_PATH = (
    ROOT / "artifacts/integrand-reduction-bridge/integrand_reduction_bridge_certificate.json"
)
DEFAULT_V2_SPEC_PATH = ROOT / "specs/canonical_integral_basis_5pt_v2.yaml"
DEFAULT_V1_SPEC_PATH = ROOT / "specs/integral_basis_5pt.yaml"
DEFAULT_ARTIFACT_ROOT = ROOT / "artifacts"
DEFAULT_PROJECT_PATH = ROOT / "ibp/kira_5pt_dynamic_target"
DEFAULT_KIRA_WRAPPER = Path(
    os.environ.get("AUTOBCJFIND_KIRA_WRAPPER", shutil.which("kira") or "kira")
)
DEFAULT_KIRA_BINARY = Path(
    os.environ.get("AUTOBCJFIND_KIRA_BINARY", str(DEFAULT_KIRA_WRAPPER))
)

FAMILY = "pentagon_adjacent_5pt"
RUN_RELATIVE = "dynamic-kira/run"
SPEC_SNAPSHOT_PATH = "dynamic-kira/dag/dynamic_kira_spec.json"
BRIDGE_SNAPSHOT_PATH = "dynamic-kira/dag/integrand_bridge_snapshot.json"
V2_SNAPSHOT_PATH = "dynamic-kira/dag/canonical_basis_v2_snapshot.json"
INPUT_ARTIFACT_PATH = "dynamic-kira/dag/kira_inputs.json"
OUTPUT_ARTIFACT_PATH = "dynamic-kira/dag/kira_raw_outputs.json"
REDUCTION_TABLE_PATH = "dynamic-kira/certificates/DynamicKiraSourceReductionTable.json"
TARGET_VECTOR_PATH = "dynamic-kira/certificates/DynamicKiraCanonicalTargetVector.json"
MANIFEST_NAME = "dynamic_kira_5pt_reduction_bundle.json"

PROJECT_FILES = (
    "config/integralfamilies.yaml",
    "config/kinematics.yaml",
    "jobs.yaml",
    "targets",
)
RAW_OUTPUT_KEYS = ("masters", "reduction_rules", "kira_log", "stdout_log")
INVARIANTS = ("s12", "s23", "s34", "s45", "s51")
SCALELESS_CLASSES = frozenset(
    ("polynomial_no_loop_denominator", "tadpole", "external_bubble")
)

_SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
_INTEGRAL_RE = re.compile(
    rf"{FAMILY}\[(?P<indices>[+-]?\d+(?:\s*,\s*[+-]?\d+){{4}})\]"
)
_RULE_HEAD_RE = re.compile(
    rf"{FAMILY}\[(?P<indices>[+-]?\d+(?:\s*,\s*[+-]?\d+){{4}})\]\s*->"
)


class DynamicKiraReductionError(ValueError):
    """Raised when dynamic inputs, raw outputs, or certificates are invalid."""


def _sha256_file(path: Path) -> str:
    digest = sha256()
    try:
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(block)
    except OSError as exc:
        raise DynamicKiraReductionError(f"cannot hash {path}: {exc}") from exc
    return digest.hexdigest()


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise DynamicKiraReductionError(f"{label} must be a string-keyed mapping")
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise DynamicKiraReductionError(f"{label} must be a sequence")
    return value


def _exact_keys(value: Mapping[str, Any], keys: set[str], label: str) -> None:
    missing = sorted(keys - set(value))
    extra = sorted(set(value) - keys)
    if missing or extra:
        raise DynamicKiraReductionError(
            f"{label} schema mismatch: missing={missing}, extra={extra}"
        )


def _require_hash(value: Any, label: str) -> str:
    if not isinstance(value, str) or _SHA256_RE.fullmatch(value) is None:
        raise DynamicKiraReductionError(f"{label} must be a lowercase SHA-256")
    return value


def _indices(value: Any, label: str) -> tuple[int, int, int, int, int]:
    raw = _sequence(value, label)
    if len(raw) != 5 or any(type(item) is not int for item in raw):
        raise DynamicKiraReductionError(f"{label} must contain five integer indices")
    return tuple(raw)  # type: ignore[return-value]


def load_dynamic_kira_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    try:
        parsed = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise DynamicKiraReductionError(f"cannot load dynamic Kira spec: {exc}") from exc
    data = _mapping(parsed, "DynamicKiraSpec")
    _exact_keys(
        data,
        {
            "schema_version",
            "stage_id",
            "upstream",
            "source_inventory",
            "kira_profile",
            "scaleless_audit",
            "canonicalization",
            "exact_audit",
            "claim_boundary",
        },
        "DynamicKiraSpec",
    )
    if data["schema_version"] != 1 or data["stage_id"] != (
        "5pt-graph-summed-dynamic-kira-reduction-v1"
    ):
        raise DynamicKiraReductionError("unsupported dynamic Kira spec identifier")
    upstream = _mapping(data["upstream"], "upstream")
    _exact_keys(
        upstream,
        {
            "integrand_reduction_bridge_certificate_sha256",
            "integrand_reduction_bridge_spec_sha256",
            "canonical_integral_basis_v2_spec_sha256",
            "canonical_integral_basis_v2_certificate_sha256",
            "canonical_integral_basis_v2_manifest_sha256",
        },
        "upstream",
    )
    for key, value in upstream.items():
        _require_hash(value, f"upstream.{key}")
    inventory = _mapping(data["source_inventory"], "source_inventory")
    if inventory.get("expected_unique_source_count") != 472:
        raise DynamicKiraReductionError("dynamic source inventory must retain all 472 terms")
    if inventory.get("include_every_scaleless_source_in_kira_targets") is not True:
        raise DynamicKiraReductionError("scaleless sources must not be removed before Kira")
    if inventory.get("expected_external_leg_graph_count_kept_outside_regular_target") != 25:
        raise DynamicKiraReductionError("external-leg graph blocker count changed")
    profile = _mapping(data["kira_profile"], "kira_profile")
    if (
        profile.get("backend") != "Kira"
        or profile.get("version") != "3.1"
        or profile.get("family_id") != FAMILY
        or profile.get("top_level_sector") != 31
        or profile.get("preserved_symbol") != "d"
        or tuple(profile.get("invariant_symbols", ())) != INVARIANTS
    ):
        raise DynamicKiraReductionError("Kira profile changed")
    if set(profile.get("forbidden_set_value_symbols", ())) != {"d", "D_loop", "epsilon"}:
        raise DynamicKiraReductionError("dimension symbols must remain forbidden set-values")
    scaleless = _mapping(data["scaleless_audit"], "scaleless_audit")
    if set(scaleless.get("classes", ())) != SCALELESS_CLASSES:
        raise DynamicKiraReductionError("scaleless audit classes changed")
    if scaleless.get("require_kira_zero_for_every_source") is not True:
        raise DynamicKiraReductionError("every scaleless source needs a Kira zero")
    canonical = _mapping(data["canonicalization"], "canonicalization")
    if canonical.get("retain_shifted_pentagon") is not True:
        raise DynamicKiraReductionError("the shifted pentagon must be retained")
    if canonical.get("dynamic_fire_scope") != "NOT_RUN_FOR_NON_UNIT_POWER_SOURCES":
        raise DynamicKiraReductionError("dynamic multi-backend boundary changed")
    boundary = _mapping(data["claim_boundary"], "claim_boundary")
    if boundary.get("coefficient_linked_dynamic_ibp_complete_at_selected_GF_point") is not True:
        raise DynamicKiraReductionError("selected-point dynamic IBP scope is missing")
    forbidden_claims = set(boundary) - {
        "coefficient_linked_dynamic_ibp_complete_at_selected_GF_point"
    }
    if any(boundary[key] for key in forbidden_claims):
        raise DynamicKiraReductionError("dynamic Kira spec crossed its claim boundary")
    return json.loads(canonical_json_bytes(dict(data)))


@dataclass(frozen=True)
class GFRational:
    """A normalized element of GF(p)(d), coefficient arrays low-degree first."""

    prime: int
    numerator: tuple[int, ...]
    denominator: tuple[int, ...]

    @staticmethod
    def _trim(values: Iterable[int], prime: int) -> tuple[int, ...]:
        result = [int(value) % prime for value in values]
        while len(result) > 1 and result[-1] == 0:
            result.pop()
        return tuple(result or [0])

    @classmethod
    def make(
        cls, prime: int, numerator: Iterable[int], denominator: Iterable[int] = (1,)
    ) -> "GFRational":
        if type(prime) is not int or prime < 3 or not sp.isprime(prime):
            raise DynamicKiraReductionError("GF rational requires an odd prime")
        num = cls._trim(numerator, prime)
        den = cls._trim(denominator, prime)
        if den == (0,):
            raise DynamicKiraReductionError("zero GF rational denominator")
        if num == (0,):
            return cls(prime, (0,), (1,))
        d = sp.Symbol("d")
        num_poly = sp.Poly(sum(value * d**i for i, value in enumerate(num)), d, modulus=prime)
        den_poly = sp.Poly(sum(value * d**i for i, value in enumerate(den)), d, modulus=prime)
        gcd = sp.gcd(num_poly, den_poly)
        num_poly = num_poly.exquo(gcd)
        den_poly = den_poly.exquo(gcd)
        scale = pow(int(den_poly.LC()) % prime, -1, prime)
        num_poly = sp.Poly(num_poly.as_expr() * scale, d, modulus=prime)
        den_poly = sp.Poly(den_poly.as_expr() * scale, d, modulus=prime)

        def low(poly: sp.Poly) -> tuple[int, ...]:
            degree = poly.degree()
            return cls._trim(
                (int(poly.nth(index)) % prime for index in range(degree + 1)), prime
            )

        return cls(prime, low(num_poly), low(den_poly))

    @classmethod
    def zero(cls, prime: int) -> "GFRational":
        return cls.make(prime, (0,))

    @classmethod
    def one(cls, prime: int) -> "GFRational":
        return cls.make(prime, (1,))

    @classmethod
    def from_payload(cls, payload: Mapping[str, Any]) -> "GFRational":
        data = _mapping(payload, "GF rational payload")
        field = data.get("field")
        match = re.fullmatch(r"GF\((\d+)\)\(d\)", field or "")
        if match is None:
            raise DynamicKiraReductionError("GF rational payload has an invalid field")
        prime = int(match.group(1))
        numerator = _sequence(
            data.get("numerator_coefficients_low_to_high"), "GF numerator"
        )
        denominator = _sequence(
            data.get("denominator_coefficients_low_to_high"), "GF denominator"
        )
        if any(type(value) is not int for value in (*numerator, *denominator)):
            raise DynamicKiraReductionError("GF rational coefficients must be integers")
        result = cls.make(prime, numerator, denominator)
        if data.get("canonical_expression") != result.expression():
            raise DynamicKiraReductionError("GF rational canonical expression is stale")
        return result

    @classmethod
    def from_expression(
        cls,
        expression: str,
        *,
        prime: int,
        substitutions: Mapping[str, int] | None = None,
    ) -> "GFRational":
        if not isinstance(expression, str) or not expression.strip():
            raise DynamicKiraReductionError("empty rational-function expression")
        d = sp.Symbol("d")
        symbol_names = {"d": d, "D_loop": d}
        symbol_names.update({name: sp.Symbol(name) for name in INVARIANTS})
        try:
            value = sp.sympify(
                expression.replace("^", "**"), locals=symbol_names, evaluate=True
            )
            if substitutions:
                value = value.subs(
                    {symbol_names[name]: number for name, number in substitutions.items()}
                )
            value = sp.cancel(value)
        except Exception as exc:
            raise DynamicKiraReductionError(
                f"cannot parse rational function {expression!r}: {exc}"
            ) from exc
        if value.free_symbols - {d}:
            raise DynamicKiraReductionError(
                f"coefficient retains undeclared symbols: {sorted(map(str, value.free_symbols - {d}))}"
            )
        numerator, denominator = sp.fraction(value)

        def coefficients(polynomial: Any) -> tuple[int, ...]:
            try:
                poly = sp.Poly(polynomial, d, domain="QQ")
            except Exception as exc:
                raise DynamicKiraReductionError("coefficient is not rational in d") from exc
            result = []
            for degree in range(max(poly.degree(), 0) + 1):
                coefficient = sp.Rational(poly.nth(degree))
                result.append(
                    int(coefficient.p) % prime * pow(int(coefficient.q) % prime, -1, prime)
                    % prime
                )
            return tuple(result)

        return cls.make(prime, coefficients(numerator), coefficients(denominator))

    def __add__(self, other: "GFRational") -> "GFRational":
        if self.prime != other.prime:
            raise DynamicKiraReductionError("cannot add different finite fields")

        def multiply(left: tuple[int, ...], right: tuple[int, ...]) -> list[int]:
            output = [0] * (len(left) + len(right) - 1)
            for i, a in enumerate(left):
                for j, b in enumerate(right):
                    output[i + j] = (output[i + j] + a * b) % self.prime
            return output

        left = multiply(self.numerator, other.denominator)
        right = multiply(other.numerator, self.denominator)
        size = max(len(left), len(right))
        numerator = [
            (left[index] if index < len(left) else 0)
            + (right[index] if index < len(right) else 0)
            for index in range(size)
        ]
        return self.make(
            self.prime, numerator, multiply(self.denominator, other.denominator)
        )

    def __mul__(self, other: "GFRational") -> "GFRational":
        if self.prime != other.prime:
            raise DynamicKiraReductionError("cannot multiply different finite fields")
        numerator = [0] * (len(self.numerator) + len(other.numerator) - 1)
        denominator = [0] * (len(self.denominator) + len(other.denominator) - 1)
        for i, a in enumerate(self.numerator):
            for j, b in enumerate(other.numerator):
                numerator[i + j] += a * b
        for i, a in enumerate(self.denominator):
            for j, b in enumerate(other.denominator):
                denominator[i + j] += a * b
        return self.make(self.prime, numerator, denominator)

    def scale(self, coefficient: int) -> "GFRational":
        return self.make(
            self.prime, (coefficient * value for value in self.numerator), self.denominator
        )

    def evaluate(self, d_value: int) -> int:
        def polynomial(values: tuple[int, ...]) -> int:
            total = 0
            for coefficient in reversed(values):
                total = (total * d_value + coefficient) % self.prime
            return total

        denominator = polynomial(self.denominator)
        if denominator == 0:
            raise ZeroDivisionError("GF rational is singular at this d value")
        return polynomial(self.numerator) * pow(denominator, -1, self.prime) % self.prime

    @property
    def is_zero(self) -> bool:
        return self.numerator == (0,)

    def laurent_at_d4_minus_2epsilon(self) -> dict[str, int | str]:
        """Return the exact epsilon valuation and leading coefficient in GF(p).

        The substitution is ``d=4-2*epsilon``.  A negative valuation denotes a
        pole.  The zero rational function has no finite leading coefficient and
        is reported with the explicit ``ZERO_RATIONAL_FUNCTION`` status.
        """

        if self.is_zero:
            return {
                "status": "ZERO_RATIONAL_FUNCTION",
                "epsilon_valuation": 0,
                "leading_coefficient_mod_prime": 0,
            }

        def divide_root(values: tuple[int, ...]) -> tuple[tuple[int, ...], int]:
            current = list(values)
            order = 0
            while len(current) > 1:
                evaluation = 0
                for coefficient in reversed(current):
                    evaluation = (evaluation * 4 + coefficient) % self.prime
                if evaluation:
                    break
                # Synthetic division by d-4, with low-degree coefficients.
                quotient = [0] * (len(current) - 1)
                quotient[-1] = current[-1] % self.prime
                for degree in range(len(current) - 2, 0, -1):
                    quotient[degree - 1] = (
                        current[degree] + 4 * quotient[degree]
                    ) % self.prime
                current = list(self._trim(quotient, self.prime))
                order += 1
            return tuple(current), order

        reduced_num, numerator_order = divide_root(self.numerator)
        reduced_den, denominator_order = divide_root(self.denominator)
        valuation = numerator_order - denominator_order

        def at_four(values: tuple[int, ...]) -> int:
            total = 0
            for coefficient in reversed(values):
                total = (4 * total + coefficient) % self.prime
            return total

        numerator_lead = at_four(reduced_num)
        denominator_lead = at_four(reduced_den)
        if not numerator_lead or not denominator_lead:
            raise DynamicKiraReductionError("failed to remove every d=4 factor")
        epsilon_factor = pow(-2 % self.prime, valuation, self.prime)
        leading = (
            epsilon_factor
            * numerator_lead
            * pow(denominator_lead, -1, self.prime)
            % self.prime
        )
        return {
            "status": "NONZERO_LAURENT_SERIES",
            "epsilon_valuation": valuation,
            "leading_coefficient_mod_prime": leading,
        }

    def expression(self) -> str:
        def polynomial(values: tuple[int, ...]) -> str:
            terms = []
            for degree, coefficient in enumerate(values):
                if not coefficient:
                    continue
                factor = "" if coefficient == 1 and degree else str(coefficient)
                if degree == 1:
                    factor += "d" if not factor else "*d"
                elif degree > 1:
                    factor += f"d^{degree}" if not factor else f"*d^{degree}"
                terms.append(factor)
            return "+".join(terms) or "0"

        numerator = polynomial(self.numerator)
        denominator = polynomial(self.denominator)
        return numerator if self.denominator == (1,) else f"({numerator})/({denominator})"

    def payload(self) -> dict[str, Any]:
        return {
            "field": f"GF({self.prime})(d)",
            "numerator_coefficients_low_to_high": list(self.numerator),
            "denominator_coefficients_low_to_high": list(self.denominator),
            "canonical_expression": self.expression(),
        }


def _parse_indices_text(value: str) -> tuple[int, int, int, int, int]:
    return _indices([int(item.strip()) for item in value.split(",")], "Kira indices")


def _balanced_parenthetical(text: str, start: int) -> tuple[str, int]:
    if start >= len(text) or text[start] != "(":
        raise DynamicKiraReductionError("expected Kira coefficient parenthesis")
    depth = 0
    for index in range(start, len(text)):
        if text[index] == "(":
            depth += 1
        elif text[index] == ")":
            depth -= 1
            if depth == 0:
                return text[start + 1 : index], index + 1
    raise DynamicKiraReductionError("unbalanced Kira coefficient parentheses")


def _parse_rule_body(body: str) -> list[dict[str, Any]]:
    compact_zero = re.sub(r"\s+", "", body)
    if compact_zero in {"0", "+0", "-0"}:
        return []
    terms: list[dict[str, Any]] = []
    position = 0
    while True:
        while position < len(body) and body[position].isspace():
            position += 1
        if position == len(body):
            break
        if body[position] not in "+-":
            raise DynamicKiraReductionError("Kira RHS term is missing its sign")
        sign = body[position]
        position += 1
        while position < len(body) and body[position].isspace():
            position += 1
        match = _INTEGRAL_RE.match(body, position)
        if match is None:
            raise DynamicKiraReductionError("malformed Kira RHS integral")
        indices = _parse_indices_text(match.group("indices"))
        position = match.end()
        while position < len(body) and body[position].isspace():
            position += 1
        if position >= len(body) or body[position] != "*":
            raise DynamicKiraReductionError("Kira RHS is missing an explicit coefficient")
        position += 1
        while position < len(body) and body[position].isspace():
            position += 1
        coefficient, position = _balanced_parenthetical(body, position)
        coefficient = re.sub(r"\s+", "", coefficient)
        if sign == "-":
            coefficient = f"-({coefficient})"
        terms.append({"master_indices": list(indices), "coefficient": coefficient})
    if len({tuple(term["master_indices"]) for term in terms}) != len(terms):
        raise DynamicKiraReductionError("Kira RHS repeats a master")
    return terms


def parse_dynamic_kira_rules(text: str) -> list[dict[str, Any]]:
    if not isinstance(text, str) or not text.strip().startswith("{") or not text.strip().endswith("}"):
        raise DynamicKiraReductionError("Kira Mathematica export must be a rule list")
    content = text.strip()[1:-1]
    heads = list(_RULE_HEAD_RE.finditer(content))
    if not heads or content[: heads[0].start()].strip():
        raise DynamicKiraReductionError("Kira export has no clean first rule")
    rules = []
    seen: set[tuple[int, ...]] = set()
    for index, head in enumerate(heads):
        lhs = _parse_indices_text(head.group("indices"))
        if lhs in seen:
            raise DynamicKiraReductionError(f"duplicate Kira rule for {lhs}")
        seen.add(lhs)
        end = heads[index + 1].start() if index + 1 < len(heads) else len(content)
        body = content[head.end() : end].strip()
        if body.endswith(","):
            body = body[:-1].rstrip()
        rules.append({"lhs_indices": list(lhs), "terms": _parse_rule_body(body)})
    return rules


def extract_bridge_sources(bridge: Mapping[str, Any]) -> list[dict[str, Any]]:
    verify_artifact(bridge)
    payload = _mapping(bridge.get("payload"), "bridge.payload")
    target = _mapping(payload.get("regular_unreduced_scalar_target"), "regular target")
    raw_terms = _sequence(target.get("terms"), "regular target terms")
    sources: list[dict[str, Any]] = []
    seen: set[tuple[int, ...]] = set()
    for position, raw in enumerate(raw_terms):
        term = _mapping(raw, f"regular target term {position}")
        indices = _indices(term.get("powers_a1_to_a5"), f"term {position} indices")
        if indices in seen:
            raise DynamicKiraReductionError(f"duplicate bridge source indices {indices}")
        seen.add(indices)
        coefficient = term.get("coefficient_mod_prime")
        if type(coefficient) is not int:
            raise DynamicKiraReductionError("bridge coefficient must be an integer residue")
        topology = term.get("topology")
        if topology not in {
            "pentagon",
            "box",
            "triangle",
            "massive_bubble",
            "external_bubble",
            "tadpole",
            "polynomial_no_loop_denominator",
        }:
            raise DynamicKiraReductionError(f"unsupported bridge topology {topology!r}")
        scaleless = term.get("scaleless_by_power_counting")
        if type(scaleless) is not bool or scaleless != (topology in SCALELESS_CLASSES):
            raise DynamicKiraReductionError("bridge scaleless classification is inconsistent")
        sources.append(
            {
                "source_ordinal": position,
                "indices": list(indices),
                "bridge_coefficient_mod_prime": coefficient,
                "topology": topology,
                "scaleless": scaleless,
            }
        )
    if target.get("term_count") != len(sources) or len(sources) != 472:
        raise DynamicKiraReductionError("bridge target no longer contains exactly 472 sources")
    if target.get("target_hash") != canonical_json_hash(list(raw_terms)):
        raise DynamicKiraReductionError("bridge target hash is stale")
    return sources


def derive_seed_bounds(sources: Sequence[Mapping[str, Any]]) -> dict[str, int]:
    if not sources:
        raise DynamicKiraReductionError("cannot derive Kira bounds from an empty inventory")
    indices = [_indices(source.get("indices"), "source.indices") for source in sources]
    return {
        "r": max(sum(max(value, 0) for value in row) for row in indices),
        "s": max(sum(max(-value, 0) for value in row) for row in indices),
        "d": max(sum(max(value - 1, 0) for value in row) for row in indices),
    }


def build_dynamic_targets_text(sources: Sequence[Mapping[str, Any]]) -> str:
    lines = [
        "# Derived from the bridge regular target; includes every scaleless five-index source."
    ]
    for source in sources:
        indices = _indices(source.get("indices"), "source.indices")
        lines.append(f"{FAMILY}[{','.join(map(str, indices))}]")
    return "\n".join(lines) + "\n"


def build_dynamic_integralfamilies() -> dict[str, Any]:
    v1 = load_integral_basis_spec(DEFAULT_V1_SPEC_PATH)
    return build_kira_integralfamilies_config(v1)


def build_dynamic_kinematics() -> dict[str, Any]:
    v1 = load_integral_basis_spec(DEFAULT_V1_SPEC_PATH)
    config = build_kira_kinematics_config(v1)
    kinematics = dict(config["kinematics"])
    kinematics.pop("symbol_to_replace_by_one", None)
    if "symbol_to_replace_by_one" in kinematics:
        raise DynamicKiraReductionError("dynamic kinematics cannot normalize an invariant to one")
    return {"kinematics": kinematics}


def build_dynamic_jobs(
    sources: Sequence[Mapping[str, Any]], *, reconstruct_mass: bool = False
) -> dict[str, Any]:
    bounds = derive_seed_bounds(sources)
    return {
        "jobs": [
            {
                "reduce_sectors": {
                    "reduce": [
                        {
                            "topologies": [FAMILY],
                            "sectors": [31],
                            **bounds,
                        }
                    ],
                    "select_integrals": {
                        "select_mandatory_list": [[FAMILY, "targets"]]
                    },
                    "run_initiate": True,
                    "run_triangular": True,
                    "run_back_substitution": True,
                }
            },
            {
                "kira2math": {
                    "target": [[FAMILY, "targets"]],
                    # No symbol is normalized to one in this project.  Mass
                    # reconstruction is therefore deliberately disabled.
                    "reconstruct_mass": reconstruct_mass,
                }
            },
        ]
    }


def expected_project_files(sources: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    return {
        "config/integralfamilies.yaml": build_dynamic_integralfamilies(),
        "config/kinematics.yaml": build_dynamic_kinematics(),
        "jobs.yaml": build_dynamic_jobs(sources),
        "targets": build_dynamic_targets_text(sources),
    }


def write_dynamic_project(
    project: str | Path, sources: Sequence[Mapping[str, Any]]
) -> Path:
    root = Path(project)
    files = expected_project_files(sources)
    for relative, value in files.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(value, str):
            path.write_text(value, encoding="utf-8")
        else:
            path.write_text(yaml.safe_dump(value, sort_keys=False), encoding="utf-8")
    return root


def _read_yaml(path: Path) -> Mapping[str, Any]:
    try:
        value = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise DynamicKiraReductionError(f"cannot read YAML {path}: {exc}") from exc
    return _mapping(value, str(path))


def validate_dynamic_project(
    project: str | Path, sources: Sequence[Mapping[str, Any]]
) -> None:
    root = Path(project)
    expected = expected_project_files(sources)
    for relative, value in expected.items():
        path = root / relative
        if isinstance(value, str):
            try:
                actual = path.read_text(encoding="utf-8")
            except (OSError, UnicodeError) as exc:
                raise DynamicKiraReductionError(f"cannot read {path}: {exc}") from exc
        else:
            actual = _read_yaml(path)
        if actual != value:
            raise DynamicKiraReductionError(f"checked-in dynamic project differs: {relative}")


def _kinematic_substitution(bridge: Mapping[str, Any]) -> tuple[int, dict[str, int]]:
    target = _mapping(bridge["payload"]["target"], "bridge target")
    prime = target.get("prime")
    if type(prime) is not int or not sp.isprime(prime):
        raise DynamicKiraReductionError("bridge prime is invalid")
    substitution = _mapping(target.get("kinematic_substitution"), "kinematic substitution")
    if substitution.get("field") != f"GF({prime})":
        raise DynamicKiraReductionError("bridge finite-field label is inconsistent")
    invariants = _mapping(substitution.get("adjacent_invariants"), "adjacent invariants")
    if set(invariants) != set(INVARIANTS):
        raise DynamicKiraReductionError("bridge must provide five adjacent invariants")
    values = {}
    for name in INVARIANTS:
        value = invariants[name]
        if type(value) is not int or not 0 <= value < prime:
            raise DynamicKiraReductionError(f"{name} is not a canonical GF residue")
        values[name] = value
    if any(value == 0 for value in values.values()):
        raise DynamicKiraReductionError("selected point lies on an adjacent invariant pole")
    return prime, values


def build_kira_command(
    *, wrapper: Path, workers: int, ordering: int, prime: int, invariants: Mapping[str, int]
) -> list[str]:
    if type(workers) is not int or not 1 <= workers <= 96:
        raise DynamicKiraReductionError("workers must be between 1 and the verified 96-worker limit")
    if ordering not in range(1, 9):
        raise DynamicKiraReductionError("Kira ordering must be between 1 and 8")
    if set(invariants) != set(INVARIANTS):
        raise DynamicKiraReductionError("Kira command lacks an invariant set-value")
    command = [
        str(wrapper),
        f"--parallel={workers}",
        f"--integral_ordering={ordering}",
        f"--prime={prime}",
    ]
    command.extend(f"--set_value={name}={invariants[name]}" for name in INVARIANTS)
    command.append("jobs.yaml")
    if any(
        argument.startswith(("--set_value=d=", "--set_value=D_loop=", "--set_value=epsilon="))
        for argument in command
    ):
        raise DynamicKiraReductionError("Kira command attempted to fix the dimension")
    return command


def _binary_provenance(wrapper: Path, binary: Path) -> dict[str, Any]:
    if not wrapper.is_file() or not binary.is_file():
        raise DynamicKiraReductionError("pinned Kira wrapper or binary is missing")
    completed = subprocess.run(
        [str(wrapper), "--version"],
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if completed.returncode != 0 or "Kira version: 3.1" not in completed.stdout:
        raise DynamicKiraReductionError("live Kira backend is not version 3.1")
    config = json.loads((ROOT / "config/ibp_toolchain.json").read_text(encoding="utf-8"))
    expected = config["primary_backend"]
    binary_hash = _sha256_file(binary)
    if binary_hash != expected["binary_sha256"]:
        raise DynamicKiraReductionError("live Kira binary differs from the pinned backend")
    return {
        "wrapper_path": str(wrapper),
        "wrapper_sha256": _sha256_file(wrapper),
        "binary_path": str(binary),
        "binary_sha256": binary_hash,
        "version_output": completed.stdout.strip(),
    }


def _parse_log_evidence(log_text: str, *, invariants: Mapping[str, int]) -> dict[str, Any]:
    masters = [int(value) for value in re.findall(r"Total number of master integrals:\s*(\d+)", log_text)]
    unreduced = [int(value) for value in re.findall(r"unreduced integrals:\s*(\d+)", log_text)]
    bound_match = re.search(r"Sector:\s*31\s+rmax:\s*(\d+)\s+smax:\s*(\d+)\s+dmax:\s*(\d+)", log_text)
    if not masters or not unreduced or bound_match is None:
        raise DynamicKiraReductionError("Kira log lacks completion evidence")
    set_values = {
        name: len(re.findall(rf"set:\s*{name}\s*=\s*{value}\b", log_text))
        for name, value in invariants.items()
    }
    if any(count < 1 for count in set_values.values()):
        raise DynamicKiraReductionError("Kira log does not show every invariant specialization")
    if re.search(r"set:\s*(?:d|D_loop|epsilon)\s*=", log_text):
        raise DynamicKiraReductionError("Kira log shows a forbidden dimension specialization")
    return {
        "reported_master_count": masters[-1],
        "unreduced_integrals": unreduced[-1],
        "bounds": {
            "r": int(bound_match.group(1)),
            "s": int(bound_match.group(2)),
            "d": int(bound_match.group(3)),
        },
        "invariant_set_value_occurrences": set_values,
        "dimension_symbol_preserved": True,
        "run_initiate_observed": "Generate IBP identities" in log_text,
        "run_triangular_observed": "Triangular form completed" in log_text,
        "run_back_substitution_observed": "equations were reduced" in log_text,
        "kira2math_observed": "kira2math: Reconstruct results" in log_text,
    }


def _resolve_raw_file(root: Path, relative: str) -> Path:
    try:
        pure = PurePosixPath(relative)
    except TypeError as exc:
        raise DynamicKiraReductionError("raw output path must be text") from exc
    if pure.is_absolute() or ".." in pure.parts:
        raise DynamicKiraReductionError("raw output path escapes artifact root")
    resolved_root = root.resolve()
    try:
        path = (root / pure).resolve(strict=True)
    except OSError as exc:
        raise DynamicKiraReductionError(f"missing raw file {relative}: {exc}") from exc
    if not path.is_relative_to(resolved_root):
        raise DynamicKiraReductionError("raw output path escapes artifact root")
    return path


def _run_monitored(command: Sequence[str], *, cwd: Path, stdout_path: Path) -> dict[str, Any]:
    try:
        import psutil
    except ImportError:  # pragma: no cover - performance environment pins psutil
        psutil = None
    started = time.monotonic()
    peak_rss = 0
    with stdout_path.open("w", encoding="utf-8") as output:
        process = subprocess.Popen(
            list(command),
            cwd=cwd,
            stdout=output,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        while process.poll() is None:
            if psutil is not None:
                try:
                    root_process = psutil.Process(process.pid)
                    processes = [root_process, *root_process.children(recursive=True)]
                    rss = sum(item.memory_info().rss for item in processes if item.is_running())
                    peak_rss = max(peak_rss, rss)
                except (psutil.Error, OSError):
                    pass
            time.sleep(0.05)
        returncode = process.wait()
    return {
        "exit_code": returncode,
        "wall_seconds": format(time.monotonic() - started, ".6f"),
        "observed_peak_process_tree_rss_bytes": peak_rss,
        "memory_sampler": "psutil_process_tree_sum_50ms" if psutil is not None else "unavailable",
    }


def run_actual_kira(
    *,
    project: Path,
    artifact_root: Path,
    sources: Sequence[Mapping[str, Any]],
    bridge: Mapping[str, Any],
    wrapper: Path,
    workers: int,
    ordering: int,
) -> tuple[dict[str, Any], dict[str, Any]]:
    validate_dynamic_project(project, sources)
    prime, invariants = _kinematic_substitution(bridge)
    run_root = artifact_root / RUN_RELATIVE
    if run_root.exists():
        shutil.rmtree(run_root)
    (run_root / "config").mkdir(parents=True)
    for relative in PROJECT_FILES:
        destination = run_root / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(project / relative, destination)
    command = build_kira_command(
        wrapper=wrapper,
        workers=workers,
        ordering=ordering,
        prime=prime,
        invariants=invariants,
    )
    run_metrics = _run_monitored(command, cwd=run_root, stdout_path=run_root / "stdout.log")
    if run_metrics["exit_code"] != 0:
        raise DynamicKiraReductionError(
            f"dynamic Kira run failed with exit code {run_metrics['exit_code']}; "
            f"see {run_root / 'stdout.log'}"
        )
    raw_paths = {
        "masters": run_root / "results" / FAMILY / "masters",
        "reduction_rules": run_root / "results" / FAMILY / "kira_targets.m",
        "kira_log": run_root / "kira.log",
        "stdout_log": run_root / "stdout.log",
    }
    try:
        masters = parse_kira_masters(
            raw_paths["masters"].read_text(encoding="utf-8"), family=FAMILY
        )
        rules = parse_dynamic_kira_rules(
            raw_paths["reduction_rules"].read_text(encoding="utf-8")
        )
        log_evidence = _parse_log_evidence(
            raw_paths["kira_log"].read_text(encoding="utf-8"), invariants=invariants
        )
    except (OSError, UnicodeError) as exc:
        raise DynamicKiraReductionError(f"Kira did not produce readable raw output: {exc}") from exc
    if log_evidence["reported_master_count"] != len(masters) or len(masters) != 11:
        raise DynamicKiraReductionError("Kira raw outputs do not have the expected rank 11")
    if log_evidence["unreduced_integrals"] != 0:
        raise DynamicKiraReductionError("Kira reported unreduced target integrals")
    if log_evidence["bounds"] != derive_seed_bounds(sources):
        raise DynamicKiraReductionError("Kira log bounds differ from automatic source bounds")
    source_indices = {tuple(source["indices"]) for source in sources}
    rule_indices = {tuple(rule["lhs_indices"]) for rule in rules}
    master_indices = {tuple(master["indices"]) for master in masters}
    if rule_indices & master_indices or rule_indices | master_indices != source_indices:
        raise DynamicKiraReductionError("raw Kira rules and identities do not cover all 472 sources")
    if len(rules) != 461 or sum(not rule["terms"] for rule in rules) != 296:
        raise DynamicKiraReductionError("dynamic Kira rule/zero coverage changed")
    for disposable in (run_root / "tmp", run_root / "sectormappings"):
        if disposable.exists():
            shutil.rmtree(disposable)
    for disposable in (
        run_root / "results" / "kira.db",
        run_root / "results" / "preferredMasters",
        run_root / "results" / FAMILY / "masters.final",
    ):
        if disposable.exists():
            disposable.unlink()
    input_hashes = {relative: _sha256_file(run_root / relative) for relative in PROJECT_FILES}
    output_hashes = {key: _sha256_file(path) for key, path in raw_paths.items()}
    return (
        {
            "run_root": RUN_RELATIVE,
            "workers": workers,
            "integral_ordering": ordering,
            "command": command,
            "prime": prime,
            "invariant_set_values": invariants,
            "dimension_set_value": None,
            "derived_bounds": derive_seed_bounds(sources),
            "source_count": len(sources),
            "input_files_sha256": input_hashes,
            "input_bundle_sha256": canonical_json_hash(input_hashes),
        },
        {
            "run_root": RUN_RELATIVE,
            **run_metrics,
            "raw_paths": {
                key: path.relative_to(artifact_root).as_posix() for key, path in raw_paths.items()
            },
            "output_files_sha256": output_hashes,
            "output_bundle_sha256": canonical_json_hash(output_hashes),
            "masters": masters,
            "rules": rules,
            "log_evidence": log_evidence,
        },
    )


def _v2_entry_map(raw_entries: Any, label: str) -> dict[str, dict[str, str]]:
    output: dict[str, dict[str, str]] = {}
    for position, raw in enumerate(_sequence(raw_entries, label)):
        entry = _mapping(raw, f"{label}[{position}]")
        source_id = entry.get("source_id")
        if not isinstance(source_id, str) or source_id in output:
            raise DynamicKiraReductionError(f"{label} has duplicate source ids")
        terms: dict[str, str] = {}
        for term_raw in _sequence(entry.get("terms"), f"{label}[{position}].terms"):
            term = _mapping(term_raw, f"{label}[{position}].terms[]")
            target = term.get("target_master")
            coefficient = term.get("coefficient")
            if not isinstance(target, str) or not isinstance(coefficient, str) or target in terms:
                raise DynamicKiraReductionError(f"{label} has malformed terms")
            terms[target] = coefficient
        output[source_id] = terms
    return output


def _same_d_index_map(v2: Mapping[str, Any]) -> dict[tuple[int, ...], str]:
    candidates = {
        entry["source_id"]: tuple(entry["indices"])
        for entry in _sequence(v2.get("candidate_source_order"), "candidate_source_order")
    }
    result = {candidates[master_id]: master_id for master_id in SAME_D_MASTER_IDS}
    if len(result) != 11:
        raise DynamicKiraReductionError("v2 same-D master indices are not unique")
    return result


def _sparse_payload(row: Mapping[str, GFRational], order: Sequence[str]) -> list[dict[str, Any]]:
    return [
        {"target_master": master, "coefficient": row[master].payload()}
        for master in order
        if master in row and not row[master].is_zero
    ]


def _specialize_v2_map(
    raw_map: Mapping[str, Mapping[str, str]],
    *,
    prime: int,
    invariants: Mapping[str, int],
) -> dict[str, dict[str, GFRational]]:
    output = {}
    for source, terms in raw_map.items():
        output[source] = {
            target: GFRational.from_expression(
                coefficient, prime=prime, substitutions=invariants
            )
            for target, coefficient in terms.items()
        }
    return output


def _add_to_row(
    row: dict[str, GFRational], target: str, value: GFRational
) -> None:
    result = row.get(target, GFRational.zero(value.prime)) + value
    if result.is_zero:
        row.pop(target, None)
    else:
        row[target] = result


def _compose_row(
    same_row: Mapping[str, GFRational],
    shift_map: Mapping[str, Mapping[str, GFRational]],
) -> dict[str, GFRational]:
    output: dict[str, GFRational] = {}
    for intermediate, coefficient in same_row.items():
        if intermediate not in shift_map:
            raise DynamicKiraReductionError(f"shift map lacks {intermediate}")
        for target, shift_coefficient in shift_map[intermediate].items():
            _add_to_row(output, target, coefficient * shift_coefficient)
    return output


def _first_nonsingular_d_values(
    rationals: Iterable[GFRational], count: int = 3
) -> list[int]:
    values = list(rationals)
    if not values:
        raise DynamicKiraReductionError("cannot choose probes for an empty rational table")
    probes = []
    for candidate in range(5, values[0].prime):
        try:
            for value in values:
                value.evaluate(candidate)
        except ZeroDivisionError:
            continue
        probes.append(candidate)
        if len(probes) == count:
            return probes
    raise DynamicKiraReductionError("could not find nonsingular d audit probes")


def _raw_expression_value(expression: str, prime: int, d_value: int) -> int:
    d = sp.Symbol("d")
    try:
        value = sp.cancel(sp.sympify(expression.replace("^", "**"), locals={"d": d})).subs(
            d, d_value
        )
        rational = sp.Rational(value)
    except Exception as exc:
        raise DynamicKiraReductionError("cannot evaluate raw Kira coefficient") from exc
    denominator = int(rational.q) % prime
    if denominator == 0:
        raise ZeroDivisionError("raw Kira coefficient singular modulo prime")
    return int(rational.p) % prime * pow(denominator, -1, prime) % prime


def _scaleless_witness(source: Mapping[str, Any], row_is_zero: bool) -> dict[str, Any]:
    indices = _indices(source.get("indices"), "source.indices")
    positive = [position for position, power in enumerate(indices) if power > 0]
    topology = source.get("topology")
    if topology == "polynomial_no_loop_denominator":
        valid = len(positive) == 0
        scale = "no_loop_denominator"
    elif topology == "tadpole":
        valid = len(positive) == 1
        scale = "single_massless_propagator_after_loop_shift"
    elif topology == "external_bubble":
        separation = abs(positive[1] - positive[0]) if len(positive) == 2 else -1
        valid = len(positive) == 2 and separation in (1, 4)
        scale = "two_massless_propagators_with_lightlike_cyclic_separation"
    else:
        raise DynamicKiraReductionError("requested a scaleless witness for a non-scaleless source")
    if not valid or not row_is_zero:
        raise DynamicKiraReductionError(f"scaleless source {indices} lacks a valid zero witness")
    return {
        "positive_denominator_positions_zero_based": positive,
        "negative_numerator_power": sum(max(-value, 0) for value in indices),
        "loop_shift_argument": scale,
        "nonzero_denominator_scale_count": 0,
        "dimensional_regularization_conclusion": "SCALAR_OR_TENSOR_SCALELESS_INTEGRAL_IS_ZERO",
        "kira_raw_zero_confirmed": True,
        "independent_witness_passed": True,
    }


def derive_dynamic_reduction_table(
    *,
    sources: Sequence[Mapping[str, Any]],
    bridge: Mapping[str, Any],
    v2: Mapping[str, Any],
    masters: Sequence[Mapping[str, Any]],
    rules: Sequence[Mapping[str, Any]],
    log_evidence: Mapping[str, Any],
) -> tuple[dict[str, Any], dict[tuple[int, ...], dict[str, GFRational]]]:
    prime, invariants = _kinematic_substitution(bridge)
    index_to_master = _same_d_index_map(v2)
    observed_masters = {tuple(master["indices"]): master for master in masters}
    if set(observed_masters) != set(index_to_master):
        raise DynamicKiraReductionError("dynamic Kira master set differs from canonical v2")
    rule_by_indices = {tuple(rule["lhs_indices"]): rule for rule in rules}
    if len(rule_by_indices) != len(rules):
        raise DynamicKiraReductionError("duplicate raw Kira rule indices")

    v2_same_raw = _v2_entry_map(
        v2["candidate_to_same_D_map"]["entries"], "candidate_to_same_D_map.entries"
    )
    v2_shift_raw = _v2_entry_map(
        v2["same_D_to_shifted_map"]["entries"], "same_D_to_shifted_map.entries"
    )
    v2_same = _specialize_v2_map(v2_same_raw, prime=prime, invariants=invariants)
    v2_shift = _specialize_v2_map(v2_shift_raw, prime=prime, invariants=invariants)
    v2_source_indices = {
        item["source_id"]: tuple(item["indices"])
        for item in _sequence(v2["candidate_source_order"], "candidate_source_order")
    }

    same_rows: dict[tuple[int, ...], dict[str, GFRational]] = {}
    raw_expression_rows: dict[
        tuple[int, ...], dict[str, tuple[str, GFRational]]
    ] = {}
    raw_status: dict[tuple[int, ...], str] = {}
    for source in sources:
        indices = tuple(source["indices"])
        if indices in observed_masters:
            master_id = index_to_master[indices]
            same_rows[indices] = {master_id: GFRational.one(prime)}
            raw_expression_rows[indices] = {master_id: ("1", GFRational.one(prime))}
            raw_status[indices] = "KIRA_MASTER_IDENTITY"
            continue
        rule = rule_by_indices.get(indices)
        if rule is None:
            raise DynamicKiraReductionError(f"raw Kira table lacks source {indices}")
        row: dict[str, GFRational] = {}
        raw_row: dict[str, tuple[str, GFRational]] = {}
        for term in rule["terms"]:
            target_indices = tuple(term["master_indices"])
            if target_indices not in index_to_master:
                raise DynamicKiraReductionError("Kira rule targets a noncanonical master")
            master_id = index_to_master[target_indices]
            coefficient = GFRational.from_expression(term["coefficient"], prime=prime)
            if coefficient.is_zero or master_id in row:
                raise DynamicKiraReductionError("Kira rule has a zero or repeated master coefficient")
            row[master_id] = coefficient
            raw_row[master_id] = (term["coefficient"], coefficient)
        same_rows[indices] = row
        raw_expression_rows[indices] = raw_row
        raw_status[indices] = "KIRA_EXPLICIT_ZERO" if not row else "KIRA_BACKSUBSTITUTED_RULE"

    if len(same_rows) != 472:
        raise DynamicKiraReductionError("same-D table does not cover 472 sources")
    zero_indices = {indices for indices, row in same_rows.items() if not row}
    expected_scaleless = {
        tuple(source["indices"]) for source in sources if source["scaleless"]
    }
    if zero_indices != expected_scaleless or len(zero_indices) != 296:
        raise DynamicKiraReductionError("Kira zero rows differ from the bridge scaleless inventory")

    anchor_residuals: dict[tuple[int, ...], dict[str, Any]] = {}
    for source_id in V2_SOURCE_IDS:
        indices = v2_source_indices[source_id]
        dynamic = same_rows.get(indices)
        expected = v2_same[source_id]
        if dynamic != expected:
            raise DynamicKiraReductionError(
                f"dynamic Kira row {source_id} differs from the dual-backend v2 anchor"
            )
        anchor_residuals[indices] = {
            "source_id": source_id,
            "same_D_exact_map_residual": "0",
            "v2_dual_backend_anchor_passed": True,
        }
    if len(anchor_residuals) != 21:
        raise DynamicKiraReductionError("unit-power dual-backend anchor coverage changed")

    shifted_rows = {
        indices: _compose_row(row, v2_shift) for indices, row in same_rows.items()
    }
    all_rationals = [
        coefficient
        for table in (same_rows, shifted_rows)
        for row in table.values()
        for coefficient in row.values()
    ]
    probes = _first_nonsingular_d_values(all_rationals)
    rows_payload = []
    topology_counts: Counter[str] = Counter()
    status_counts: Counter[str] = Counter()
    coefficient_normalization_checks = 0
    composition_checks = 0
    for source in sources:
        indices = tuple(source["indices"])
        topology_counts[str(source["topology"])] += 1
        status_counts[raw_status[indices]] += 1
        same_row = same_rows[indices]
        shifted_row = shifted_rows[indices]
        raw_residuals = []
        for d_value in probes:
            residuals = []
            for master, (expression, coefficient) in raw_expression_rows[indices].items():
                raw_value = _raw_expression_value(expression, prime, d_value)
                normalized = coefficient.evaluate(d_value)
                residuals.append((raw_value - normalized) % prime)
                coefficient_normalization_checks += 1
            raw_residuals.append(
                {"d_mod_prime": d_value, "component_residuals_mod_prime": residuals}
            )
            if any(raw_residuals[-1]["component_residuals_mod_prime"]):
                raise DynamicKiraReductionError("raw-to-GF coefficient normalization residual")
        recomposed = _compose_row(same_row, v2_shift)
        composition_residuals = []
        for d_value in probes:
            component_residuals = {}
            for master in EXACT_MASTER_IDS:
                left = shifted_row.get(master, GFRational.zero(prime)).evaluate(d_value)
                right = recomposed.get(master, GFRational.zero(prime)).evaluate(d_value)
                component_residuals[master] = (left - right) % prime
                composition_checks += 1
            if any(component_residuals.values()):
                raise DynamicKiraReductionError("same-D-to-shifted composition residual")
            composition_residuals.append(
                {"d_mod_prime": d_value, "component_residuals_mod_prime": component_residuals}
            )
        scaleless_witness = (
            _scaleless_witness(source, not same_row) if source["scaleless"] else None
        )
        rows_payload.append(
            {
                "source_ordinal": source["source_ordinal"],
                "indices": list(indices),
                "topology": source["topology"],
                "bridge_coefficient_mod_prime": source["bridge_coefficient_mod_prime"],
                "raw_kira_status": raw_status[indices],
                "same_D_terms": _sparse_payload(same_row, SAME_D_MASTER_IDS),
                "shifted_terms": _sparse_payload(shifted_row, EXACT_MASTER_IDS),
                "scaleless_witness": scaleless_witness,
                "source_residuals": {
                    "raw_to_GF_p_of_d_normalization": raw_residuals,
                    "same_D_to_shifted_composition": composition_residuals,
                    "unit_power_dual_backend_anchor": anchor_residuals.get(indices),
                },
            }
        )

    if log_evidence.get("unreduced_integrals") != 0:
        raise DynamicKiraReductionError("cannot certify a Kira table with unreduced integrals")
    payload = {
        "schema_version": 1,
        "status": "ALL_472_SOURCES_REDUCED_TO_SHIFTED_11_AT_SELECTED_GF_POINT",
        "coefficient_field": {
            "field": f"GF({prime})(d)",
            "prime": prime,
            "preserved_symbol": "d",
            "symbol_bridge": "d=D_loop",
            "D_loop_was_not_fixed_to_bridge_probe_value_6": True,
            "controlled_laurent_substitution_available": "d=4-2*epsilon",
        },
        "kinematic_specialization": {
            "adjacent_invariants": dict(invariants),
            "integer_lift_policy": "CANONICAL_0_TO_P_MINUS_1_THEN_REDUCE_COEFFICIENTS_MOD_P",
            "localization_check": "all dynamic denominators retained as polynomials in d",
        },
        "source_coverage": {
            "source_count": 472,
            "unique_index_count": 472,
            "raw_rule_count": len(rules),
            "master_identity_count": len(masters),
            "explicit_kira_zero_count": len(zero_indices),
            "nonzero_reduction_count": 472 - len(zero_indices),
            "topology_counts": dict(sorted(topology_counts.items())),
            "raw_status_counts": dict(sorted(status_counts.items())),
            "all_source_indices_entered_targets_file": True,
        },
        "bases": {
            "same_D_basis_id": v2["same_D_basis"]["basis_id"],
            "same_D_master_ids": list(SAME_D_MASTER_IDS),
            "shifted_basis_id": v2["exact_shifted_basis"]["basis_id"],
            "shifted_master_ids": list(EXACT_MASTER_IDS),
            "shifted_pentagon_retained": True,
        },
        "rows": rows_payload,
        "row_table_sha256": canonical_json_hash(rows_payload),
        "exact_audits": {
            "nonsingular_d_probe_values": probes,
            "raw_coefficient_normalization_check_count": coefficient_normalization_checks,
            "composition_component_check_count": composition_checks,
            "all_residuals_zero": True,
            "unit_power_dual_backend_anchor_source_count": len(anchor_residuals),
            "unit_power_dual_backend_anchor_status": "ALL_21_MATCH_V2_KIRA_FIRE_MAP",
            "non_unit_power_dynamic_backend_scope": "SINGLE_KIRA_3.1_BACKEND",
            "scaleless_independent_witness_count": len(zero_indices),
            "scaleless_kira_zero_count": len(zero_indices),
        },
        "inventory_reuse_boundary": {
            "bridge_inventory_state_count": bridge["payload"]["target"][
                "state_count_Dspin_minus_2"
            ],
            "same_472_exponent_inventory_can_be_reweighted": True,
            "Dspin_4_or_other_helicity_inventory_subset_proved": False,
            "u0_u1_union_manifest_checked": False,
            "other_GF_kinematic_point_reusable_without_new_specialization": False,
        },
        "claim_boundary": {
            "regular_target_dynamic_ibp_complete_at_selected_GF_point": True,
            "all_472_dynamic_rows_dual_backend": False,
            "external_leg_prescription_complete": False,
            "integration_complete": False,
            "path_B_complete": False,
            "gate1_complete": False,
            "scheme_interpolation_complete": False,
        },
    }
    return payload, shifted_rows


def derive_canonical_target_vector(
    *,
    sources: Sequence[Mapping[str, Any]],
    shifted_rows: Mapping[tuple[int, ...], Mapping[str, GFRational]],
    bridge: Mapping[str, Any],
    reduction_table_hash: str,
) -> dict[str, Any]:
    prime, invariants = _kinematic_substitution(bridge)
    vector = {master: GFRational.zero(prime) for master in EXACT_MASTER_IDS}
    nonzero_contributing_sources = 0
    for source in sources:
        coefficient = int(source["bridge_coefficient_mod_prime"]) % prime
        if coefficient == 0:
            raise DynamicKiraReductionError("bridge regular target contains a zero coefficient")
        row = shifted_rows[tuple(source["indices"])]
        if row:
            nonzero_contributing_sources += 1
        for master, value in row.items():
            vector[master] = vector[master] + value.scale(coefficient)
    external = bridge["payload"]["external_leg_bubble_residues"]
    graph_accounting = bridge["payload"]["graph_accounting"]
    if graph_accounting.get("external_leg_bubble_graphs") != 25:
        raise DynamicKiraReductionError("external graph blocker count changed")
    if external.get("prescription_status") != (
        "REQUIRES_SAFETY_IDEAL_AND_TENSOR_REDUCTION_OR_OFFSHELL_LSZ_CERTIFICATE"
    ):
        raise DynamicKiraReductionError("external graph prescription blocker was weakened")
    components = {master: vector[master].payload() for master in EXACT_MASTER_IDS}
    laurent_audit = {
        master: vector[master].laurent_at_d4_minus_2epsilon()
        for master in EXACT_MASTER_IDS
    }
    return {
        "schema_version": 1,
        "status": (
            "REGULAR_CANONICAL_MI_VECTOR_REDUCED_EXTERNAL_GRAPH_BUBBLE_BLOCKER_RETAINED"
        ),
        "representation": "canonical_mi_vector",
        "basis_id": "exact_shifted_scalar_5pt_v2",
        "coefficient_field": f"GF({prime})(d)",
        "point": {
            "point_id": bridge["payload"]["target"]["point_id"],
            "prime": prime,
            "adjacent_invariants": dict(invariants),
            "bridge_D_loop_probe_value_not_substituted_into_IBP_coefficients": 6,
        },
        "source_linear_combination": {
            "source_count": 472,
            "nonzero_reduction_source_count": nonzero_contributing_sources,
            "scaleless_zero_source_count": 472 - nonzero_contributing_sources,
            "weights_source": "bridge coefficient_mod_prime fields",
            "reduction_table_content_sha256": reduction_table_hash,
        },
        "components": components,
        "component_vector_sha256": canonical_json_hash(components),
        "d4_minus_2epsilon_component_audit": {
            "substitution": "d=4-2*epsilon",
            "components": laurent_audit,
            "audit_sha256": canonical_json_hash(laurent_audit),
        },
        "external_leg_graph_families": {
            "ordinary_target_inclusion": False,
            "graph_count": 25,
            "family_count": len(external["families"]),
            "nonzero_family_count": external["nonzero_family_count"],
            "upstream_payload_sha256": canonical_json_hash(external),
            "prescription_status": external["prescription_status"],
            "safety_ideal_status": (
                "ALL_FIVE_SUMMED_RESIDUE_NUMERATORS_OUTSIDE_LINEAR_SAFETY_IDEAL"
            ),
            "blocker_preserved": True,
        },
        "inventory_scope": {
            "fixed_bridge_state_count": 6,
            "different_Dspin_inventory_union_certified": False,
            "different_helicity_inventory_union_certified": False,
        },
        "claim_boundary": {
            "IBP_reduction_only": True,
            "external_leg_prescription_complete": False,
            "master_integration_complete": False,
            "path_B_complete": False,
            "amplitude_benchmark_complete": False,
            "gate1_complete": False,
            "scheme_interpolation_complete": False,
        },
    }


def _load_upstreams(
    spec: Mapping[str, Any], *, check_live_upstreams: bool
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    upstream = spec["upstream"]
    bridge = read_artifact(
        DEFAULT_BRIDGE_PATH,
        expected_content_hash=upstream["integrand_reduction_bridge_certificate_sha256"],
    )
    if bridge["spec_hash"] != upstream["integrand_reduction_bridge_spec_sha256"]:
        raise DynamicKiraReductionError("bridge spec hash differs from the dynamic spec")
    v2 = load_canonical_integral_basis_v2_spec(DEFAULT_V2_SPEC_PATH)
    if v2.stable_hash != upstream["canonical_integral_basis_v2_spec_sha256"]:
        raise DynamicKiraReductionError("live canonical basis v2 spec hash changed")
    v2_manifest = read_artifact(
        DEFAULT_ARTIFACT_ROOT / V2_MANIFEST_NAME,
        expected_content_hash=upstream["canonical_integral_basis_v2_manifest_sha256"],
    )
    v2_certificate = read_artifact(
        DEFAULT_ARTIFACT_ROOT / V2_CERTIFICATE_PATH,
        expected_content_hash=upstream["canonical_integral_basis_v2_certificate_sha256"],
    )
    if check_live_upstreams:
        bridge_result = verify_integrand_reduction_bridge_certificate(bridge)
        if bridge_result.integral_term_count != 472:
            raise DynamicKiraReductionError("strict bridge verifier lost the 472-source target")
        v2_result = verify_canonical_integral_basis_v2_bundle(
            DEFAULT_ARTIFACT_ROOT / V2_MANIFEST_NAME,
            check_runtime=False,
        )
        if v2_result["canonical_master_count"] != 11:
            raise DynamicKiraReductionError("strict v2 verifier lost the 11-master basis")
    return bridge, v2.to_dict(), {
        "manifest": v2_manifest,
        "certificate": v2_certificate,
    }


def _build_artifacts(
    *,
    spec: Mapping[str, Any],
    bridge: Mapping[str, Any],
    v2: Mapping[str, Any],
    v2_evidence: Mapping[str, Any],
    backend: Mapping[str, Any],
    sources: Sequence[Mapping[str, Any]],
    input_record: Mapping[str, Any],
    output_record: Mapping[str, Any],
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    spec_hash = canonical_json_hash(dict(spec))
    spec_artifact = make_artifact(
        artifact_type="DynamicKiraReductionSpec",
        spec_hash=spec_hash,
        payload={"dynamic_kira_spec": dict(spec)},
    )
    bridge_target = bridge["payload"]["regular_unreduced_scalar_target"]
    bridge_external = bridge["payload"]["external_leg_bubble_residues"]
    bridge_snapshot = make_artifact(
        artifact_type="IntegrandReductionBridgeDynamicTargetSnapshot",
        spec_hash=spec_hash,
        payload={
            "bridge_content_sha256": bridge["content_hash"],
            "bridge_spec_sha256": bridge["spec_hash"],
            "regular_target_sha256": bridge_target["target_hash"],
            "regular_target_count": bridge_target["term_count"],
            "source_inventory_sha256": canonical_json_hash(list(sources)),
            "external_leg_payload_sha256": canonical_json_hash(bridge_external),
            "external_leg_graph_count": bridge["payload"]["graph_accounting"][
                "external_leg_bubble_graphs"
            ],
            "external_leg_prescription_status": bridge_external["prescription_status"],
            "target_point": bridge["payload"]["target"],
        },
        upstream_hashes=[spec_artifact["content_hash"]],
    )
    v2_snapshot = make_artifact(
        artifact_type="CanonicalIntegralBasisV2DynamicReductionSnapshot",
        spec_hash=spec_hash,
        payload={
            "v2_spec": dict(v2),
            "v2_spec_sha256": canonical_json_hash(dict(v2)),
            "v2_manifest_sha256": v2_evidence["manifest"]["content_hash"],
            "v2_certificate_sha256": v2_evidence["certificate"]["content_hash"],
            "same_D_master_ids": list(SAME_D_MASTER_IDS),
            "shifted_master_ids": list(EXACT_MASTER_IDS),
        },
        upstream_hashes=[spec_artifact["content_hash"]],
    )
    input_artifact = make_artifact(
        artifact_type="DynamicKiraReductionInputs",
        spec_hash=spec_hash,
        payload={
            "backend": dict(backend),
            "sources": list(sources),
            "source_inventory_sha256": canonical_json_hash(list(sources)),
            "run": dict(input_record),
        },
        upstream_hashes=[bridge_snapshot["content_hash"], v2_snapshot["content_hash"]],
    )
    output_artifact = make_artifact(
        artifact_type="DynamicKiraRawOutputs",
        spec_hash=spec_hash,
        payload={"run": dict(output_record)},
        upstream_hashes=[input_artifact["content_hash"]],
    )
    reduction_payload, shifted_rows = derive_dynamic_reduction_table(
        sources=sources,
        bridge=bridge,
        v2=v2,
        masters=output_record["masters"],
        rules=output_record["rules"],
        log_evidence=output_record["log_evidence"],
    )
    reduction_artifact = make_artifact(
        artifact_type="DynamicKiraSourceReductionTable",
        spec_hash=spec_hash,
        payload=reduction_payload,
        upstream_hashes=[
            output_artifact["content_hash"],
            bridge_snapshot["content_hash"],
            v2_snapshot["content_hash"],
        ],
    )
    vector_payload = derive_canonical_target_vector(
        sources=sources,
        shifted_rows=shifted_rows,
        bridge=bridge,
        reduction_table_hash=reduction_artifact["content_hash"],
    )
    vector_artifact = make_artifact(
        artifact_type="DynamicKiraCanonicalTargetVector",
        spec_hash=spec_hash,
        payload=vector_payload,
        upstream_hashes=[reduction_artifact["content_hash"], bridge_snapshot["content_hash"]],
    )
    artifacts = {
        SPEC_SNAPSHOT_PATH: spec_artifact,
        BRIDGE_SNAPSHOT_PATH: bridge_snapshot,
        V2_SNAPSHOT_PATH: v2_snapshot,
        INPUT_ARTIFACT_PATH: input_artifact,
        OUTPUT_ARTIFACT_PATH: output_artifact,
        REDUCTION_TABLE_PATH: reduction_artifact,
        TARGET_VECTOR_PATH: vector_artifact,
    }
    manifest = make_bundle_manifest(
        artifacts,
        spec_hash=spec_hash,
        root_hashes=[vector_artifact["content_hash"]],
        metadata={"runner": "autobcj_minireplay.dynamic_kira_reduction"},
    )
    return artifacts, manifest


def build_dynamic_kira_bundle(
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    project_path: str | Path = DEFAULT_PROJECT_PATH,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    kira_wrapper: str | Path = DEFAULT_KIRA_WRAPPER,
    kira_binary: str | Path = DEFAULT_KIRA_BINARY,
    workers: int = 32,
    check_live_upstreams: bool = True,
) -> dict[str, Any]:
    spec = load_dynamic_kira_spec(spec_path)
    bridge, v2, v2_evidence = _load_upstreams(
        spec, check_live_upstreams=check_live_upstreams
    )
    sources = extract_bridge_sources(bridge)
    project = Path(project_path).resolve()
    if not project.exists():
        write_dynamic_project(project, sources)
    validate_dynamic_project(project, sources)
    backend = _binary_provenance(Path(kira_wrapper).resolve(), Path(kira_binary).resolve())
    root = Path(artifact_root).resolve()
    input_record, output_record = run_actual_kira(
        project=project,
        artifact_root=root,
        sources=sources,
        bridge=bridge,
        wrapper=Path(kira_wrapper).resolve(),
        workers=workers,
        ordering=int(spec["kira_profile"]["integral_ordering"]),
    )
    artifacts, manifest = _build_artifacts(
        spec=spec,
        bridge=bridge,
        v2=v2,
        v2_evidence=v2_evidence,
        backend=backend,
        sources=sources,
        input_record=input_record,
        output_record=output_record,
    )
    for relative, artifact in artifacts.items():
        write_artifact(root / relative, artifact)
    manifest_path = write_artifact(root / MANIFEST_NAME, manifest)
    verified = verify_dynamic_kira_bundle(
        manifest_path,
        check_runtime=True,
        check_live_upstreams=check_live_upstreams,
        check_live_spec=True,
    )
    return {
        "manifest_path": str(manifest_path),
        **verified,
        "wall_seconds": output_record["wall_seconds"],
        "observed_peak_process_tree_rss_bytes": output_record[
            "observed_peak_process_tree_rss_bytes"
        ],
    }


def _verify_raw_records(
    *,
    root: Path,
    backend: Mapping[str, Any],
    sources: Sequence[Mapping[str, Any]],
    bridge: Mapping[str, Any],
    input_record: Mapping[str, Any],
    output_record: Mapping[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    prime, invariants = _kinematic_substitution(bridge)
    workers = input_record.get("workers")
    ordering = input_record.get("integral_ordering")
    expected_command = build_kira_command(
        wrapper=Path(backend["wrapper_path"]),
        workers=workers,
        ordering=ordering,
        prime=prime,
        invariants=invariants,
    )
    if input_record.get("run_root") != RUN_RELATIVE or output_record.get("run_root") != RUN_RELATIVE:
        raise DynamicKiraReductionError("recorded run root changed")
    if input_record.get("command") != expected_command:
        raise DynamicKiraReductionError("recorded dynamic Kira command changed")
    if input_record.get("prime") != prime or input_record.get("invariant_set_values") != invariants:
        raise DynamicKiraReductionError("recorded GF specialization changed")
    if input_record.get("dimension_set_value") is not None:
        raise DynamicKiraReductionError("recorded Kira input fixed the loop dimension")
    if input_record.get("derived_bounds") != derive_seed_bounds(sources):
        raise DynamicKiraReductionError("recorded source-derived bounds changed")
    if input_record.get("source_count") != 472:
        raise DynamicKiraReductionError("recorded source count changed")
    input_hashes = _mapping(input_record.get("input_files_sha256"), "input hashes")
    if set(input_hashes) != set(PROJECT_FILES):
        raise DynamicKiraReductionError("raw Kira input hash shape changed")
    expected_semantics = expected_project_files(sources)
    live_input_hashes = {}
    for relative in PROJECT_FILES:
        path = _resolve_raw_file(root, f"{RUN_RELATIVE}/{relative}")
        live_input_hashes[relative] = _sha256_file(path)
        expected = expected_semantics[relative]
        actual = path.read_text(encoding="utf-8") if isinstance(expected, str) else _read_yaml(path)
        if actual != expected:
            raise DynamicKiraReductionError(f"raw Kira input semantics changed: {relative}")
    if dict(input_hashes) != live_input_hashes:
        raise DynamicKiraReductionError("raw Kira input hashes changed")
    if input_record.get("input_bundle_sha256") != canonical_json_hash(live_input_hashes):
        raise DynamicKiraReductionError("raw Kira input bundle hash changed")

    raw_paths = _mapping(output_record.get("raw_paths"), "raw output paths")
    output_hashes = _mapping(output_record.get("output_files_sha256"), "raw output hashes")
    if set(raw_paths) != set(RAW_OUTPUT_KEYS) or set(output_hashes) != set(RAW_OUTPUT_KEYS):
        raise DynamicKiraReductionError("raw Kira output record shape changed")
    resolved = {key: _resolve_raw_file(root, raw_paths[key]) for key in RAW_OUTPUT_KEYS}
    live_output_hashes = {key: _sha256_file(path) for key, path in resolved.items()}
    if dict(output_hashes) != live_output_hashes:
        raise DynamicKiraReductionError("raw Kira output hash mismatch")
    if output_record.get("output_bundle_sha256") != canonical_json_hash(live_output_hashes):
        raise DynamicKiraReductionError("raw Kira output bundle hash mismatch")
    masters = parse_kira_masters(resolved["masters"].read_text(encoding="utf-8"), family=FAMILY)
    rules = parse_dynamic_kira_rules(resolved["reduction_rules"].read_text(encoding="utf-8"))
    log_evidence = _parse_log_evidence(
        resolved["kira_log"].read_text(encoding="utf-8"), invariants=invariants
    )
    if output_record.get("masters") != masters or output_record.get("rules") != rules:
        raise DynamicKiraReductionError("stored parsed Kira output differs from raw files")
    if output_record.get("log_evidence") != log_evidence or output_record.get("exit_code") != 0:
        raise DynamicKiraReductionError("stored Kira completion evidence differs from raw log")
    source_indices = {tuple(source["indices"]) for source in sources}
    coverage = {tuple(master["indices"]) for master in masters} | {
        tuple(rule["lhs_indices"]) for rule in rules
    }
    if coverage != source_indices:
        raise DynamicKiraReductionError("strict raw parser does not cover all source indices")
    return masters, rules, log_evidence


def verify_dynamic_kira_bundle(
    manifest_path: str | Path = DEFAULT_ARTIFACT_ROOT / MANIFEST_NAME,
    *,
    check_runtime: bool = True,
    check_live_upstreams: bool = True,
    check_live_spec: bool = True,
) -> dict[str, Any]:
    manifest_path = Path(manifest_path).resolve()
    root = manifest_path.parent
    graph = verify_bundle_manifest(manifest_path, bundle_root=root)
    paths = (
        SPEC_SNAPSHOT_PATH,
        BRIDGE_SNAPSHOT_PATH,
        V2_SNAPSHOT_PATH,
        INPUT_ARTIFACT_PATH,
        OUTPUT_ARTIFACT_PATH,
        REDUCTION_TABLE_PATH,
        TARGET_VECTOR_PATH,
    )
    actual = {relative: read_artifact(root / relative) for relative in paths}
    embedded_spec = actual[SPEC_SNAPSHOT_PATH]["payload"].get("dynamic_kira_spec")
    spec = load_dynamic_kira_spec(DEFAULT_SPEC_PATH) if check_live_spec else embedded_spec
    if embedded_spec != spec:
        raise DynamicKiraReductionError("embedded dynamic spec differs from live source")
    spec_hash = canonical_json_hash(spec)
    if any(artifact["spec_hash"] != spec_hash for artifact in actual.values()):
        raise DynamicKiraReductionError("dynamic bundle artifacts disagree on spec hash")
    bridge, v2, v2_evidence = _load_upstreams(
        spec, check_live_upstreams=check_live_upstreams
    )
    sources = extract_bridge_sources(bridge)
    input_payload = actual[INPUT_ARTIFACT_PATH]["payload"]
    if input_payload.get("sources") != sources:
        raise DynamicKiraReductionError("embedded source inventory differs from live bridge")
    if input_payload.get("source_inventory_sha256") != canonical_json_hash(sources):
        raise DynamicKiraReductionError("embedded source inventory hash is stale")
    backend = input_payload["backend"]
    if check_runtime:
        live_backend = _binary_provenance(
            Path(backend["wrapper_path"]), Path(backend["binary_path"])
        )
        if live_backend != backend:
            raise DynamicKiraReductionError("live Kira backend differs from recorded provenance")
    output_record = actual[OUTPUT_ARTIFACT_PATH]["payload"]["run"]
    masters, rules, log_evidence = _verify_raw_records(
        root=root,
        backend=backend,
        sources=sources,
        bridge=bridge,
        input_record=input_payload["run"],
        output_record=output_record,
    )
    regenerated_output = dict(output_record)
    regenerated_output["masters"] = masters
    regenerated_output["rules"] = rules
    regenerated_output["log_evidence"] = log_evidence
    expected, expected_manifest = _build_artifacts(
        spec=spec,
        bridge=bridge,
        v2=v2,
        v2_evidence=v2_evidence,
        backend=backend,
        sources=sources,
        input_record=input_payload["run"],
        output_record=regenerated_output,
    )
    for relative in paths:
        if actual[relative] != expected[relative]:
            raise DynamicKiraReductionError(
                f"{relative} differs from strict raw-derived regeneration"
            )
    if read_artifact(manifest_path) != expected_manifest:
        raise DynamicKiraReductionError("dynamic Kira manifest differs from strict regeneration")
    reduction = actual[REDUCTION_TABLE_PATH]["payload"]
    vector = actual[TARGET_VECTOR_PATH]["payload"]
    return {
        "artifact_count": graph.artifact_count,
        "manifest_hash": graph.manifest_hash,
        "spec_hash": spec_hash,
        "reduction_table_hash": actual[REDUCTION_TABLE_PATH]["content_hash"],
        "canonical_vector_hash": actual[TARGET_VECTOR_PATH]["content_hash"],
        "source_count": reduction["source_coverage"]["source_count"],
        "kira_zero_count": reduction["source_coverage"]["explicit_kira_zero_count"],
        "same_D_master_count": len(SAME_D_MASTER_IDS),
        "shifted_master_count": len(EXACT_MASTER_IDS),
        "unit_power_dual_anchor_count": reduction["exact_audits"][
            "unit_power_dual_backend_anchor_source_count"
        ],
        "D_loop_symbol_preserved": reduction["coefficient_field"][
            "D_loop_was_not_fixed_to_bridge_probe_value_6"
        ],
        "external_graph_blocker_preserved": vector["external_leg_graph_families"][
            "blocker_preserved"
        ],
        "status": vector["status"],
    }


def load_dynamic_source_reduction_rows(
    manifest_path: str | Path = DEFAULT_ARTIFACT_ROOT / MANIFEST_NAME,
    *,
    verify_raw_bundle: bool = True,
) -> tuple[int, dict[tuple[int, ...], dict[str, GFRational]]]:
    """Load the reusable 472-source shifted table from a verified bundle.

    Reuse is deliberately limited to new weights on exactly the stored source
    exponent inventory and the same finite-field kinematic point.
    """

    manifest_path = Path(manifest_path).resolve()
    if verify_raw_bundle:
        verify_dynamic_kira_bundle(
            manifest_path,
            check_runtime=False,
            check_live_upstreams=False,
            check_live_spec=True,
        )
    else:
        verify_bundle_manifest(manifest_path, bundle_root=manifest_path.parent)
    artifact = read_artifact(manifest_path.parent / REDUCTION_TABLE_PATH)
    payload = artifact["payload"]
    prime = payload["coefficient_field"]["prime"]
    rows: dict[tuple[int, ...], dict[str, GFRational]] = {}
    for raw in payload["rows"]:
        indices = _indices(raw["indices"], "stored source indices")
        if indices in rows:
            raise DynamicKiraReductionError("stored reduction table repeats source indices")
        row = {}
        for term in raw["shifted_terms"]:
            master = term["target_master"]
            if master not in EXACT_MASTER_IDS or master in row:
                raise DynamicKiraReductionError("stored shifted row has an invalid master")
            value = GFRational.from_payload(term["coefficient"])
            if value.prime != prime:
                raise DynamicKiraReductionError("stored shifted row mixes finite fields")
            row[master] = value
        rows[indices] = row
    if len(rows) != 472:
        raise DynamicKiraReductionError("stored reusable table lacks 472 source rows")
    return prime, rows


def reweight_dynamic_source_inventory(
    source_weights: Mapping[tuple[int, int, int, int, int], int],
    *,
    manifest_path: str | Path = DEFAULT_ARTIFACT_ROOT / MANIFEST_NAME,
    verify_raw_bundle: bool = True,
) -> dict[str, Any]:
    """Recombine the canonical vector with new weights on the same 472 indices.

    This operation makes no statement that a different helicity or Dspin
    profile has no additional exponent sources.  Callers must first establish
    that their inventory is exactly this one (or separately certify a union).
    """

    if not isinstance(source_weights, Mapping):
        raise DynamicKiraReductionError("source_weights must be a mapping")
    normalized: dict[tuple[int, ...], int] = {}
    for raw_indices, weight in source_weights.items():
        indices = _indices(raw_indices, "source weight indices")
        if type(weight) is not int or indices in normalized:
            raise DynamicKiraReductionError("source weights must be unique integers")
        normalized[indices] = weight
    prime, rows = load_dynamic_source_reduction_rows(
        manifest_path, verify_raw_bundle=verify_raw_bundle
    )
    missing = sorted(set(rows) - set(normalized))
    extra = sorted(set(normalized) - set(rows))
    if missing or extra:
        raise DynamicKiraReductionError(
            f"reweighting requires the exact stored inventory: missing={len(missing)}, extra={len(extra)}"
        )
    vector = {master: GFRational.zero(prime) for master in EXACT_MASTER_IDS}
    for indices, row in rows.items():
        weight = normalized[indices] % prime
        for master, coefficient in row.items():
            vector[master] = vector[master] + coefficient.scale(weight)
    components = {master: vector[master].payload() for master in EXACT_MASTER_IDS}
    laurent = {
        master: vector[master].laurent_at_d4_minus_2epsilon()
        for master in EXACT_MASTER_IDS
    }
    return {
        "representation": "canonical_mi_vector",
        "basis_id": "exact_shifted_scalar_5pt_v2",
        "coefficient_field": f"GF({prime})(d)",
        "source_inventory_count": len(rows),
        "source_inventory_sha256": canonical_json_hash(
            [list(indices) for indices in sorted(rows)]
        ),
        "weight_vector_sha256": canonical_json_hash(
            [
                {"indices": list(indices), "weight_mod_prime": normalized[indices] % prime}
                for indices in sorted(normalized)
            ]
        ),
        "components": components,
        "d4_minus_2epsilon_component_audit": laurent,
        "reuse_boundary": {
            "same_exponent_inventory_only": True,
            "new_Dspin_or_helicity_inventory_completeness_claimed": False,
            "new_kinematic_point_claimed": False,
        },
    }


__all__ = [
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_BRIDGE_PATH",
    "DEFAULT_PROJECT_PATH",
    "DEFAULT_SPEC_PATH",
    "GFRational",
    "MANIFEST_NAME",
    "REDUCTION_TABLE_PATH",
    "TARGET_VECTOR_PATH",
    "DynamicKiraReductionError",
    "build_dynamic_kira_bundle",
    "derive_seed_bounds",
    "extract_bridge_sources",
    "load_dynamic_source_reduction_rows",
    "load_dynamic_kira_spec",
    "parse_dynamic_kira_rules",
    "reweight_dynamic_source_inventory",
    "verify_dynamic_kira_bundle",
]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    build = subparsers.add_parser("build", help="run Kira and build the dynamic reduction DAG")
    build.add_argument("--workers", type=int, default=32)
    build.add_argument("--no-live-upstream-check", action="store_true")
    verify = subparsers.add_parser("verify", help="strictly regenerate from raw Kira output")
    verify.add_argument(
        "--manifest", type=Path, default=DEFAULT_ARTIFACT_ROOT / MANIFEST_NAME
    )
    verify.add_argument("--no-runtime-check", action="store_true")
    verify.add_argument("--no-live-upstream-check", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "build":
        result = build_dynamic_kira_bundle(
            workers=args.workers,
            check_live_upstreams=not args.no_live_upstream_check,
        )
    else:
        result = verify_dynamic_kira_bundle(
            args.manifest,
            check_runtime=not args.no_runtime_check,
            check_live_upstreams=not args.no_live_upstream_check,
        )
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
