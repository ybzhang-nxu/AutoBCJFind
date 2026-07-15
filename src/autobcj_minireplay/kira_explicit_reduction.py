"""Explicit Kira reduction for the massless adjacent five-point family.

This module upgrades the output-independent rank probe in
``kira_rank_probe`` in two deliberately separate steps:

* Kira 3.1 actually runs triangular reduction and back substitution for
  every unit-power same-dimensional scalar candidate, and its Mathematica
  export is parsed into a sparse machine-readable map;
* the unshifted pentagon is related to the shifted-dimensional pentagon by
  a separately sourced and regenerated dimension recurrence.

Neither step assumes that a triangle not selected as a master is zero.  A
triangle is accepted only when a nonempty exported Kira rule reduces it to
observed masters.  The combined map remains labelled as a single-IBP-backend
result until an independent reducer confirms it.
"""

from __future__ import annotations

import argparse
from fractions import Fraction
from hashlib import sha256
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import time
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
from .integral_basis import (
    IntegralBasisSpec,
    build_kira_integralfamilies_config,
    build_kira_kinematics_config,
    load_integral_basis_spec,
)
from .kira_rank_probe import parse_kira_masters


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = REPOSITORY_ROOT / "specs" / "integral_basis_5pt.yaml"
DEFAULT_PROJECT_PATH = REPOSITORY_ROOT / "ibp" / "kira_5pt_explicit_reduction"
DEFAULT_ARTIFACT_ROOT = REPOSITORY_ROOT / "artifacts"
DEFAULT_KIRA_WRAPPER = Path(
    os.environ.get("AUTOBCJFIND_KIRA_WRAPPER", shutil.which("kira") or "kira")
)
DEFAULT_KIRA_BINARY = Path(
    os.environ.get("AUTOBCJFIND_KIRA_BINARY", str(DEFAULT_KIRA_WRAPPER))
)

FAMILY = "pentagon_adjacent_5pt"
RUN_RELATIVE = "ibp/kira_5pt_explicit_reduction/run"
SPEC_ARTIFACT_PATH = "ibp/kira_5pt_explicit_reduction/dag/integral_basis_spec.json"
INPUT_ARTIFACT_PATH = "ibp/kira_5pt_explicit_reduction/dag/reduction_inputs.json"
OUTPUT_ARTIFACT_PATH = "ibp/kira_5pt_explicit_reduction/dag/reduction_outputs.json"
REDUCTION_CERTIFICATE_PATH = "certificates/KiraFivePointExplicitSameDReductionCertificate.json"
SHIFT_CERTIFICATE_PATH = "certificates/FivePointPentagonDimensionShiftCertificate.json"
CANONICAL_MAP_CERTIFICATE_PATH = "certificates/FivePointCanonicalReductionMapCertificate.json"
MANIFEST_NAME = "kira_5pt_explicit_reduction_bundle.json"

PROJECT_INPUTS = (
    "config/integralfamilies.yaml",
    "config/kinematics.yaml",
    "jobs.yaml",
    "targets",
)
RAW_OUTPUT_KEYS = ("masters", "reduction_rules", "kira_log", "stdout_log")
ALLOWED_COEFFICIENT_SYMBOLS = frozenset(
    ("d", "D_loop", "s12", "s23", "s34", "s45", "s51")
)

BDK_DIMENSION_RECURRENCE_SOURCE = {
    "authors": ["Z. Bern", "L. Dixon", "D. A. Kosower"],
    "title": "Dimensionally Regulated One-Loop Integrals",
    "arxiv_id": "hep-ph/9212308v1",
    "url": "https://arxiv.org/abs/hep-ph/9212308",
    "pdf_url": "https://arxiv.org/pdf/hep-ph/9212308v1",
    "pdf_sha256": "065d5ddb0bca8c3b1bf18bb925dc6e753e022b0a6e7e334c166761c52283fa05",
    "equations": ["(4)", "(6)-(9)", "(14)-(19)"],
    "role": "normalization, Feynman-parameter representation, S matrix, and exact D-to-D+2 recurrence",
}

_INTEGRAL_RE = re.compile(
    rf"{FAMILY}\[(?P<indices>[+-]?\d+(?:\s*,\s*[+-]?\d+){{4}})\]"
)
_RULE_HEAD_RE = re.compile(
    rf"{FAMILY}\[(?P<indices>[+-]?\d+(?:\s*,\s*[+-]?\d+){{4}})\]\s*->"
)
_SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
_TOKEN_RE = re.compile(r"\s*(?:(\d+)|([A-Za-z_][A-Za-z0-9_]*)|(\*\*|\^|[()+\-*/]))")


class KiraExplicitReductionError(ValueError):
    """Raised when an input, run, parsed rule, or certificate is invalid."""


def _sha256_file(path: Path) -> str:
    digest = sha256()
    try:
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(block)
    except OSError as exc:
        raise KiraExplicitReductionError(f"cannot hash {path}: {exc}") from exc
    return digest.hexdigest()


def _read_yaml(path: Path) -> Mapping[str, Any]:
    try:
        value = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise KiraExplicitReductionError(f"cannot read YAML {path}: {exc}") from exc
    if not isinstance(value, Mapping):
        raise KiraExplicitReductionError(f"{path} must contain a YAML mapping")
    return value


def _write_yaml(path: Path, value: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(dict(value), sort_keys=False), encoding="utf-8")


def _indices(value: Sequence[Any], where: str) -> tuple[int, ...]:
    if isinstance(value, (str, bytes)) or len(value) != 5:
        raise KiraExplicitReductionError(f"{where} must contain five integral indices")
    result: list[int] = []
    for item in value:
        if isinstance(item, bool) or not isinstance(item, int):
            raise KiraExplicitReductionError(f"{where} contains a non-integer index")
        result.append(item)
    return tuple(result)


def build_same_d_targets(spec: IntegralBasisSpec) -> list[dict[str, Any]]:
    """Derive the 21 same-D unit-power targets from the frozen proposal.

    The shifted candidate's powers define a same-D pentagon *source* named
    ``P5_sameD``.  This avoids silently identifying it with ``P5_Dplus2``.
    """

    spec.verify_integrity()
    targets: list[dict[str, Any]] = []
    for raw in spec["candidate_masters"]["masters"]:
        powers = _indices(raw["powers"], f"candidate {raw['id']}.powers")
        shifted = bool(raw["shifted"])
        targets.append(
            {
                "source_id": "P5_sameD" if shifted else raw["id"],
                "candidate_id": raw["id"],
                "indices": list(powers),
                "topology": raw["topology"],
                "source_dimension": "D_loop",
                "candidate_was_shifted": shifted,
            }
        )
    if len(targets) != 21 or sum(item["candidate_was_shifted"] for item in targets) != 1:
        raise KiraExplicitReductionError("same-D target adapter expected 21 candidates and one shifted source")
    if len({tuple(item["indices"]) for item in targets}) != len(targets):
        raise KiraExplicitReductionError("same-D target indices are not unique")
    return targets


def build_targets_text(spec: IntegralBasisSpec) -> str:
    lines = ["# same-D unit-power scalar candidates; P5_sameD is not P5_Dplus2"]
    for target in build_same_d_targets(spec):
        joined = ",".join(str(value) for value in target["indices"])
        lines.append(f"{FAMILY}[{joined}]")
    return "\n".join(lines) + "\n"


def build_explicit_reduction_jobs(spec: IntegralBasisSpec) -> dict[str, Any]:
    spec.verify_integrity()
    family = str(spec["routing"]["family_id"])
    if family != FAMILY:
        raise KiraExplicitReductionError(f"unexpected family {family!r}")
    return {
        "jobs": [
            {
                "reduce_sectors": {
                    "reduce": [
                        {
                            "topologies": [family],
                            "sectors": [31],
                            "r": 5,
                            "s": 0,
                            "d": 0,
                        }
                    ],
                    "select_integrals": {
                        "select_mandatory_list": [[family, "targets"]]
                    },
                    "run_initiate": True,
                    "run_triangular": True,
                    "run_back_substitution": True,
                }
            },
            {
                "kira2math": {
                    "target": [[family, "targets"]],
                    "reconstruct_mass": True,
                }
            },
        ]
    }


def _validate_source_project(spec: IntegralBasisSpec, project: Path) -> None:
    expected_yaml = {
        "config/integralfamilies.yaml": build_kira_integralfamilies_config(spec),
        "config/kinematics.yaml": build_kira_kinematics_config(spec),
        "jobs.yaml": build_explicit_reduction_jobs(spec),
    }
    for relative, expected in expected_yaml.items():
        if _read_yaml(project / relative) != expected:
            raise KiraExplicitReductionError(f"checked-in {relative} differs from the pure adapter")
    try:
        target_text = (project / "targets").read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise KiraExplicitReductionError(f"cannot read checked-in targets: {exc}") from exc
    if target_text != build_targets_text(spec):
        raise KiraExplicitReductionError("checked-in targets differs from the pure adapter")


def _binary_provenance(wrapper: Path, binary: Path) -> dict[str, Any]:
    if not wrapper.is_file() or not binary.is_file():
        raise KiraExplicitReductionError("pinned Kira wrapper or backend binary is missing")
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
        raise KiraExplicitReductionError(f"unexpected Kira version output: {completed.stdout!r}")
    return {
        "wrapper_path": str(wrapper),
        "wrapper_sha256": _sha256_file(wrapper),
        "binary_path": str(binary),
        "binary_sha256": _sha256_file(binary),
        "version_output": completed.stdout.strip(),
    }


def _parse_indices_text(value: str) -> tuple[int, ...]:
    return tuple(int(item.strip()) for item in value.split(","))


def _balanced_parenthetical(text: str, start: int) -> tuple[str, int]:
    if start >= len(text) or text[start] != "(":
        raise KiraExplicitReductionError("expected coefficient parenthesis")
    depth = 0
    for index in range(start, len(text)):
        char = text[index]
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0:
                return text[start + 1 : index], index + 1
            if depth < 0:
                break
    raise KiraExplicitReductionError("unbalanced coefficient parentheses in Kira export")


def _normalise_coefficient(value: str) -> str:
    compact = re.sub(r"\s+", "", value)
    if not compact:
        raise KiraExplicitReductionError("empty Kira coefficient")
    return compact


def _parse_rule_body(body: str) -> list[dict[str, Any]]:
    terms: list[dict[str, Any]] = []
    position = 0
    while True:
        while position < len(body) and body[position].isspace():
            position += 1
        if position == len(body):
            break
        if body[position] not in "+-":
            raise KiraExplicitReductionError(f"expected RHS term sign near {body[position:position+40]!r}")
        sign = body[position]
        position += 1
        while position < len(body) and body[position].isspace():
            position += 1
        match = _INTEGRAL_RE.match(body, position)
        if match is None:
            raise KiraExplicitReductionError(f"malformed RHS integral near {body[position:position+60]!r}")
        indices = _parse_indices_text(match.group("indices"))
        position = match.end()
        while position < len(body) and body[position].isspace():
            position += 1
        if position >= len(body) or body[position] != "*":
            raise KiraExplicitReductionError("Kira RHS integral is missing an explicit coefficient")
        position += 1
        while position < len(body) and body[position].isspace():
            position += 1
        coefficient, position = _balanced_parenthetical(body, position)
        coefficient = _normalise_coefficient(coefficient)
        if sign == "-":
            coefficient = f"-({coefficient})"
        terms.append({"master_indices": list(indices), "coefficient": coefficient})
    if not terms:
        raise KiraExplicitReductionError("Kira exported an empty reduction RHS")
    if len({tuple(term["master_indices"]) for term in terms}) != len(terms):
        raise KiraExplicitReductionError("Kira RHS repeats a master integral")
    return terms


def parse_kira_mathematica_rules(text: str) -> list[dict[str, Any]]:
    """Strictly parse the small Mathematica rule subset emitted by Kira 3.1."""

    if not isinstance(text, str):
        raise KiraExplicitReductionError("Kira reduction export must be text")
    stripped = text.strip()
    if not stripped.startswith("{") or not stripped.endswith("}"):
        raise KiraExplicitReductionError("Kira Mathematica export must be enclosed in braces")
    content = stripped[1:-1]
    heads = list(_RULE_HEAD_RE.finditer(content))
    if not heads:
        raise KiraExplicitReductionError("Kira Mathematica export contains no rules")
    prefix = content[: heads[0].start()].strip()
    if prefix:
        raise KiraExplicitReductionError("unexpected text before the first Kira rule")
    rules: list[dict[str, Any]] = []
    seen: set[tuple[int, ...]] = set()
    for index, head in enumerate(heads):
        lhs = _parse_indices_text(head.group("indices"))
        if lhs in seen:
            raise KiraExplicitReductionError(f"duplicate Kira rule for {lhs}")
        seen.add(lhs)
        end = heads[index + 1].start() if index + 1 < len(heads) else len(content)
        body = content[head.end() : end].strip()
        if body.endswith(","):
            body = body[:-1].rstrip()
        if index + 1 < len(heads) and not content[head.end() : end].rstrip().endswith(","):
            raise KiraExplicitReductionError("Kira rules are not comma separated")
        rules.append({"lhs_indices": list(lhs), "terms": _parse_rule_body(body)})
    return rules


class _RationalParser:
    def __init__(self, expression: str, values: Mapping[str, Fraction]):
        self.values = values
        self.tokens: list[tuple[str, str]] = []
        position = 0
        while position < len(expression):
            match = _TOKEN_RE.match(expression, position)
            if match is None:
                raise KiraExplicitReductionError(
                    f"unsupported coefficient syntax near {expression[position:position+30]!r}"
                )
            if match.group(1) is not None:
                token = ("integer", match.group(1))
            elif match.group(2) is not None:
                token = ("symbol", match.group(2))
            else:
                token = ("operator", match.group(3))
            self.tokens.append(token)
            position = match.end()
        self.position = 0

    def _peek(self, operator: str | None = None) -> bool:
        if self.position >= len(self.tokens):
            return False
        token = self.tokens[self.position]
        return token[1] == operator if operator is not None else True

    def _take(self, operator: str | None = None) -> tuple[str, str]:
        if not self._peek(operator):
            raise KiraExplicitReductionError(f"expected coefficient token {operator!r}")
        token = self.tokens[self.position]
        self.position += 1
        return token

    def parse(self) -> Fraction:
        result = self._sum()
        if self.position != len(self.tokens):
            raise KiraExplicitReductionError("trailing tokens in Kira coefficient")
        return result

    def _sum(self) -> Fraction:
        result = self._product()
        while self._peek("+") or self._peek("-"):
            operator = self._take()[1]
            child = self._product()
            result = result + child if operator == "+" else result - child
        return result

    def _product(self) -> Fraction:
        result = self._power()
        while self._peek("*") or self._peek("/"):
            operator = self._take()[1]
            child = self._power()
            if operator == "*":
                result *= child
            else:
                if child == 0:
                    raise KiraExplicitReductionError("coefficient evaluation encountered division by zero")
                result /= child
        return result

    def _power(self) -> Fraction:
        result = self._unary()
        if self._peek("^") or self._peek("**"):
            self._take()
            exponent = self._unary()
            if exponent.denominator != 1:
                raise KiraExplicitReductionError("coefficient exponent is not an integer")
            result = result ** exponent.numerator
        return result

    def _unary(self) -> Fraction:
        if self._peek("+"):
            self._take("+")
            return self._unary()
        if self._peek("-"):
            self._take("-")
            return -self._unary()
        if self._peek("("):
            self._take("(")
            result = self._sum()
            self._take(")")
            return result
        kind, value = self._take()
        if kind == "integer":
            return Fraction(int(value))
        if kind != "symbol" or value not in ALLOWED_COEFFICIENT_SYMBOLS:
            raise KiraExplicitReductionError(f"unsupported coefficient symbol {value!r}")
        if value not in self.values:
            raise KiraExplicitReductionError(f"no audit value supplied for coefficient symbol {value!r}")
        return self.values[value]


def evaluate_rational_expression(expression: str, values: Mapping[str, Fraction]) -> Fraction:
    return _RationalParser(expression, values).parse()


def _fraction_payload(value: Fraction) -> dict[str, int]:
    return {"numerator": value.numerator, "denominator": value.denominator}


def _parse_log_evidence(text: str) -> dict[str, Any]:
    required = {
        "reported_master_count": r"Number of master integrals:\s*(\d+)",
        "mandatory_integral_count": r"length of mandatory list:\s*(\d+)",
        "triangular_in_bound_equations": r"Equations in the bounds rmax and smax:\s*(\d+)",
        "back_substituted_equations": r"(\d+) equations were reduced",
        "unreduced_integrals": r"unreduced integrals:\s*(\d+)",
    }
    result: dict[str, Any] = {}
    for key, pattern in required.items():
        matches = re.findall(pattern, text)
        if not matches:
            raise KiraExplicitReductionError(f"Kira log is missing {key}")
        if len(set(matches)) != 1:
            raise KiraExplicitReductionError(f"Kira log has inconsistent {key} values")
        result[key] = int(matches[-1])
    if "Triangular form completed" not in text or "Run the back substitution" not in text:
        raise KiraExplicitReductionError("Kira log lacks triangular/back-substitution completion markers")
    if "Mass reconstruction is enabled." not in text:
        raise KiraExplicitReductionError("Kira export did not reconstruct the s12 scale")
    total = re.findall(r"Total time:\s*\n\(\s*([0-9]+(?:\.[0-9]+)?) s \)", text)
    if not total:
        raise KiraExplicitReductionError("Kira log lacks a total runtime")
    result["reported_total_seconds"] = total[-1]
    result["triangular_completed"] = True
    result["back_substitution_completed"] = True
    result["mass_reconstruction_enabled"] = True
    return result


def _target_index(spec: IntegralBasisSpec) -> dict[tuple[int, ...], dict[str, Any]]:
    return {tuple(item["indices"]): item for item in build_same_d_targets(spec)}


def _generic_syntax_audit(entries: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    point = {
        "d": Fraction(13, 3),
        "s12": Fraction(-2),
        "s23": Fraction(-3),
        "s34": Fraction(-5),
        "s45": Fraction(-7),
        "s51": Fraction(-11),
    }
    evaluated = 0
    for entry in entries:
        for term in entry["terms"]:
            evaluate_rational_expression(term["coefficient"], point)
            evaluated += 1
    return {
        "point": {key: _fraction_payload(value) for key, value in point.items()},
        "coefficient_count": evaluated,
        "all_coefficients_parsed_and_finite": True,
    }


def derive_independent_triangle_residual(entries: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Audit one exported rule against independent Feynman-parameter integrals."""

    matches = [entry for entry in entries if entry["source_id"] == "T3_123"]
    if len(matches) != 1:
        raise KiraExplicitReductionError("independent audit requires exactly one T3_123 entry")
    entry = matches[0]
    if len(entry["terms"]) != 1 or entry["terms"][0]["target_master"] != "U2_13":
        raise KiraExplicitReductionError("T3_123 did not reduce to its one-scale U2_13 bubble")
    point = {
        "d": Fraction(9, 2),
        "s12": Fraction(-7, 5),
        "s23": Fraction(-3),
        "s34": Fraction(-5),
        "s45": Fraction(-7),
        "s51": Fraction(-11),
    }
    observed = evaluate_rational_expression(entry["terms"][0]["coefficient"], point)
    dimension = point["d"]
    invariant = point["s12"]
    expected = -2 * (dimension - 3) / ((dimension - 4) * invariant)
    if observed != expected:
        raise KiraExplicitReductionError(
            f"independent one-mass triangle residual is nonzero: {observed - expected}"
        )

    d_float = float(dimension)
    s_float = float(invariant)
    minus_s = -s_float
    bubble = (
        math.gamma(2 - d_float / 2)
        * math.gamma(d_float / 2 - 1) ** 2
        / math.gamma(d_float - 2)
        * minus_s ** (d_float / 2 - 2)
    )
    triangle = (
        -math.gamma(3 - d_float / 2)
        * math.gamma(d_float / 2 - 2) ** 2
        / math.gamma(d_float - 3)
        * minus_s ** (d_float / 2 - 3)
    )
    numeric_residual = triangle - float(observed) * bubble
    scale = max(1.0, abs(triangle), abs(float(observed) * bubble))
    relative_residual = abs(numeric_residual) / scale
    if relative_residual > 1e-12:
        raise KiraExplicitReductionError("floating Feynman-parameter residual exceeds tolerance")
    return {
        "audit_id": "one_mass_triangle_T3_123_vs_bubble_U2_13",
        "independent_input": (
            "closed Feynman-parameter beta integrals for the massless one-mass triangle and bubble; "
            "no Kira coefficient is used to construct either scalar integral"
        ),
        "point": {key: _fraction_payload(value) for key, value in point.items()},
        "observed_kira_coefficient": _fraction_payload(observed),
        "independent_expected_ratio": _fraction_payload(expected),
        "exact_ratio_residual": _fraction_payload(observed - expected),
        "numeric_residual_audit": {
            "evaluation": "independent gamma/beta-function scalar integrals in binary64",
            "acceptance": "abs(lhs-rhs)/max(1,abs(lhs),abs(rhs)) <= 1e-12",
            "observed_bucket": "less_than_1e-14" if relative_residual < 1e-14 else "between_1e-14_and_1e-12",
        },
        "status": "EXACT_AND_NUMERIC_RESIDUAL_ZERO",
    }


def derive_same_d_reduction_certificate(
    spec: IntegralBasisSpec,
    masters: Sequence[Mapping[str, Any]],
    rules: Sequence[Mapping[str, Any]],
    log_evidence: Mapping[str, Any],
) -> dict[str, Any]:
    targets = build_same_d_targets(spec)
    index = _target_index(spec)
    master_indices = {_indices(master["indices"], "Kira master indices") for master in masters}
    if not master_indices <= set(index):
        raise KiraExplicitReductionError("Kira observed a master outside the declared same-D targets")
    rule_index: dict[tuple[int, ...], Mapping[str, Any]] = {}
    for rule in rules:
        lhs = _indices(rule["lhs_indices"], "Kira rule lhs")
        if lhs in rule_index:
            raise KiraExplicitReductionError("duplicate parsed Kira rule")
        rule_index[lhs] = rule
    expected_nonmasters = set(index) - master_indices
    if set(rule_index) != expected_nonmasters:
        raise KiraExplicitReductionError(
            "exported Kira rule LHS set differs from the target-minus-master set"
        )

    entries: list[dict[str, Any]] = []
    for target in targets:
        source_indices = tuple(target["indices"])
        if source_indices in master_indices:
            terms = [{"target_master": target["source_id"], "coefficient": "1"}]
            derivation = "KIRA_OBSERVED_MASTER_IDENTITY"
        else:
            raw_terms = rule_index[source_indices]["terms"]
            terms = []
            for raw_term in raw_terms:
                rhs_indices = _indices(raw_term["master_indices"], "Kira rule RHS")
                if rhs_indices not in master_indices:
                    raise KiraExplicitReductionError("Kira back-substitution RHS contains a non-master")
                terms.append(
                    {
                        "target_master": index[rhs_indices]["source_id"],
                        "coefficient": raw_term["coefficient"],
                    }
                )
            if not terms:
                raise KiraExplicitReductionError("non-master Kira rule was interpreted as zero")
            derivation = "KIRA_TRIANGULAR_AND_BACK_SUBSTITUTION_EXPORT"
        entries.append(
            {
                "source_id": target["source_id"],
                "source_indices": target["indices"],
                "source_topology": target["topology"],
                "derivation": derivation,
                "terms": terms,
            }
        )

    triangle_entries = [entry for entry in entries if entry["source_topology"] == "triangle"]
    if len(triangle_entries) != 10:
        raise KiraExplicitReductionError("expected ten unit-power triangle source entries")
    if any(entry["derivation"] != "KIRA_TRIANGULAR_AND_BACK_SUBSTITUTION_EXPORT" for entry in triangle_entries):
        raise KiraExplicitReductionError("a triangle was selected as a master instead of explicitly reduced")
    if any(not entry["terms"] for entry in triangle_entries):
        raise KiraExplicitReductionError("a triangle was incorrectly represented as zero")
    syntax_audit = _generic_syntax_audit(entries)
    residual_audit = derive_independent_triangle_residual(entries)
    return {
        "schema_version": 1,
        "certificate_id": "KiraFivePointExplicitSameDReductionCertificate-v1",
        "status": "EXPLICIT_SAME_D_REDUCTION_TO_OBSERVED_MASTERS_VERIFIED",
        "scope": {
            "family": FAMILY,
            "dimension": "D_loop",
            "source_integrals": "all 21 unit-power scalar pentagon/box/triangle/bubble candidates",
            "backend": "Kira 3.1 triangular reduction plus back substitution",
        },
        "run_evidence": dict(log_evidence),
        "observed_master_count": len(masters),
        "observed_masters": list(masters),
        "source_count": len(entries),
        "identity_entry_count": sum(entry["derivation"].endswith("IDENTITY") for entry in entries),
        "nontrivial_entry_count": sum(not entry["derivation"].endswith("IDENTITY") for entry in entries),
        "triangle_entry_count": len(triangle_entries),
        "triangle_zero_claim_count": 0,
        "reduction_entries": entries,
        "generic_coefficient_syntax_audit": syntax_audit,
        "independent_residual_audit": residual_audit,
        "interpretation": (
            "every non-master triangle has a nonempty exported reduction; absence from the master list "
            "is never interpreted as vanishing"
        ),
        "backend_independence": {
            "independent_IBP_reducer_run": False,
            "status": "BLOCKED_PENDING_SECOND_IBP_BACKEND",
        },
    }


def _sympy_symbols_and_matrix() -> tuple[Any, list[Any], Any]:
    try:
        import sympy as sp
    except ImportError as exc:  # pragma: no cover - performance environment pins sympy
        raise KiraExplicitReductionError("dimension recurrence generation requires sympy") from exc
    invariants = list(sp.symbols("s12 s23 s34 s45 s51"))
    matrix = sp.zeros(5)
    for left, right, invariant in (
        (0, 2, invariants[0]),
        (1, 3, invariants[1]),
        (2, 4, invariants[2]),
        (3, 0, invariants[3]),
        (4, 1, invariants[4]),
    ):
        matrix[left, right] = matrix[right, left] = -invariant / 2
    return sp, invariants, matrix


def _canonical_sympy_rational(sp: Any, expression: Any) -> str:
    numerator, denominator = sp.fraction(sp.cancel(expression))
    numerator = sp.Poly(sp.expand(numerator), *sp.symbols("D_loop s12 s23 s34 s45 s51"))
    denominator = sp.Poly(sp.expand(denominator), *sp.symbols("D_loop s12 s23 s34 s45 s51"))
    return f"({sp.sstr(numerator.as_expr(), order='lex')})/({sp.sstr(denominator.as_expr(), order='lex')})"


def derive_dimension_shift_certificate(spec: IntegralBasisSpec) -> dict[str, Any]:
    """Regenerate the exact unshifted-to-shifted pentagon recurrence."""

    spec.verify_integrity()
    sp, invariants, matrix = _sympy_symbols_and_matrix()
    D_loop = sp.symbols("D_loop")
    ones = sp.ones(5, 1)
    inverse = matrix.inv()
    c_vector = sp.simplify(inverse * ones)
    if sp.simplify(matrix * c_vector - ones) != sp.zeros(5, 1):
        raise KiraExplicitReductionError("symbolic S inverse audit failed")
    c0 = sp.factor(sum(c_vector))
    bdk_box_coefficients = [sp.factor(value / 2) for value in c_vector]
    project_box_coefficients = [sp.factor(-value / 2) for value in c_vector]
    shifted_coefficient = sp.factor((4 - D_loop) * c0 / 2)
    target_ids = [f"B4_hat{index}" for index in range(1, 6)]
    project_terms = [
        {
            "target_master": target,
            "coefficient": _canonical_sympy_rational(sp, coefficient),
        }
        for target, coefficient in zip(target_ids, project_box_coefficients)
    ]
    project_terms.append(
        {
            "target_master": "P5_Dplus2",
            "coefficient": _canonical_sympy_rational(sp, shifted_coefficient),
        }
    )
    return {
        "schema_version": 1,
        "certificate_id": "FivePointPentagonDimensionShiftCertificate-v1",
        "status": "EXACT_DIMENSION_RECURRENCE_GENERATED_AND_NORMALIZATION_MAPPED",
        "source": dict(BDK_DIMENSION_RECURRENCE_SOURCE),
        "source_formula": {
            "BDK_parameter_integrals": (
                "I_n^D = 1/2*(sum_i c_i I_(n-1,i)^D + (n-1-D)*c0*I_n^(D+2))"
            ),
            "c_i": "sum_j (S^-1)_ij",
            "c0": "sum_i c_i",
            "S_ij": "-(q_i-q_j)^2/2 for massless internal lines",
        },
        "normalization_map": {
            "project_measure": "d^D ell/(i*pi^(D/2))",
            "BDK_to_project_n_point_factor": "(-1)^n",
            "derivation": (
                "BDK eq.(6) and (2*pi)^D normalization give I_BDK,n^D=(-1)^n I_project,n^D; "
                "therefore the pinched (n-1)-point terms change sign while the n-point D+2 term does not"
            ),
            "mu_R_policy": "pure integral recurrence; common dimensional-regularization scale factors are external",
        },
        "kinematic_matrix": {
            "basis": ["q1=0", "q2=k1", "q3=k1+k2", "q4=k1+k2+k3", "q5=-k5"],
            "invariant_order": [str(value) for value in invariants],
            "S": [[str(matrix[row, column]) for column in range(5)] for row in range(5)],
            "determinant": _canonical_sympy_rational(sp, matrix.det()),
            "invertibility_domain": "s12*s23*s34*s45*s51 != 0",
        },
        "generated_coefficients": {
            "c_i": [_canonical_sympy_rational(sp, value) for value in c_vector],
            "c0": _canonical_sympy_rational(sp, c0),
            "BDK_box_coefficients": [
                _canonical_sympy_rational(sp, value) for value in bdk_box_coefficients
            ],
            "project_recurrence_terms": project_terms,
        },
        "project_recurrence": (
            "P5_sameD = sum_i[-c_i/2 * B4_hati] + (4-D_loop)*c0/2 * P5_Dplus2"
        ),
        "symbolic_audits": {
            "S_times_c_equals_one": True,
            "matrix_rank": int(matrix.rank()),
            "coefficient_generation_used_expected_values": False,
            "dimension_at_D_loop_4_minus_2epsilon": "shifted coefficient = epsilon*c0",
        },
        "boundary": {
            "generic_nonzero_adjacent_invariants_required": True,
            "singular_kinematics_require_limits": True,
            "independent_second_dimension_recurrence_implementation": False,
        },
    }


def derive_canonical_map_certificate(
    same_d_certificate: Mapping[str, Any], shift_certificate: Mapping[str, Any]
) -> dict[str, Any]:
    entries = json.loads(json.dumps(same_d_certificate["reduction_entries"]))
    pentagons = [entry for entry in entries if entry["source_id"] == "P5_sameD"]
    if len(pentagons) != 1 or pentagons[0]["derivation"] != "KIRA_OBSERVED_MASTER_IDENTITY":
        raise KiraExplicitReductionError("same-D pentagon is not the expected observed master")
    pentagons[0]["derivation"] = "SOURCED_EXACT_DIMENSION_RECURRENCE"
    pentagons[0]["terms"] = json.loads(
        json.dumps(shift_certificate["generated_coefficients"]["project_recurrence_terms"])
    )
    target_masters = ["P5_Dplus2"] + [
        entry["source_id"]
        for entry in entries
        if entry["derivation"] == "KIRA_OBSERVED_MASTER_IDENTITY"
        and entry["source_id"] != "P5_sameD"
    ]
    if len(target_masters) != len(set(target_masters)):
        raise KiraExplicitReductionError("combined target master identifiers are not unique")
    referenced = {
        term["target_master"] for entry in entries for term in entry["terms"]
    }
    if referenced != set(target_masters):
        raise KiraExplicitReductionError("combined map terms do not cover exactly the target basis")
    return {
        "schema_version": 1,
        "certificate_id": "FivePointCanonicalReductionMapCertificate-v1",
        "status": "EXPLICIT_MAP_TO_11_ELEMENT_SHIFTED_BASIS_SINGLE_IBP_BACKEND",
        "source_space": {
            "dimension": "D_loop",
            "integrals": "21 unit-power same-D pentagon/box/triangle/bubble candidates",
            "source_count": len(entries),
        },
        "target_space": {
            "basis_id": "shifted_pentagon_plus_observed_same_D_masters_v1",
            "master_ids": target_masters,
            "master_count": len(target_masters),
            "includes_shifted_pentagon": True,
            "includes_unshifted_pentagon": False,
        },
        "reduction_entries": entries,
        "coverage": {
            "source_entry_count": len(entries),
            "all_sources_have_nonempty_terms": all(entry["terms"] for entry in entries),
            "triangle_zero_claim_count": 0,
            "same_D_kira_map_applied": True,
            "pentagon_dimension_recurrence_applied": True,
        },
        "promotion_boundary": {
            "single_IBP_backend": True,
            "independent_IBP_reducer_run": False,
            "spec_candidate_status_mutated": False,
            "remaining_blocker": "independent second-IBP-backend confirmation before canonical-basis promotion",
        },
    }


def _resolve_raw_file(root: Path, relative: Any) -> Path:
    if not isinstance(relative, str) or not relative or "\\" in relative:
        raise KiraExplicitReductionError("raw path must be a POSIX relative path")
    pure = PurePosixPath(relative)
    if pure.is_absolute() or ".." in pure.parts or pure.as_posix() != relative:
        raise KiraExplicitReductionError(f"unsafe raw path {relative!r}")
    resolved_root = root.resolve()
    try:
        candidate = (root / pure).resolve(strict=True)
    except OSError as exc:
        raise KiraExplicitReductionError(f"missing raw file {relative}: {exc}") from exc
    if not candidate.is_relative_to(resolved_root):
        raise KiraExplicitReductionError(f"raw path escapes artifact root: {relative!r}")
    return candidate


def _run_kira(
    *,
    spec: IntegralBasisSpec,
    project: Path,
    artifact_root: Path,
    wrapper: Path,
    workers: int,
    integral_ordering: int,
) -> tuple[dict[str, Any], dict[str, Any]]:
    if isinstance(workers, bool) or not isinstance(workers, int) or workers < 1:
        raise KiraExplicitReductionError("workers must be a positive integer")
    if integral_ordering not in range(1, 9):
        raise KiraExplicitReductionError("Kira integral_ordering must be between 1 and 8")
    run_root = artifact_root / RUN_RELATIVE
    if run_root.exists():
        shutil.rmtree(run_root)
    (run_root / "config").mkdir(parents=True)
    for relative in PROJECT_INPUTS:
        source = project / relative
        destination = run_root / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
    command = [
        str(wrapper),
        f"--parallel={workers}",
        f"--integral_ordering={integral_ordering}",
        "jobs.yaml",
    ]
    started = time.monotonic()
    completed = subprocess.run(
        command,
        cwd=run_root,
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    wall_seconds = time.monotonic() - started
    (run_root / "stdout.log").write_text(completed.stdout, encoding="utf-8")
    if completed.returncode != 0:
        raise KiraExplicitReductionError(
            f"Kira explicit reduction failed with exit code {completed.returncode}; see {run_root / 'stdout.log'}"
        )
    raw_paths = {
        "masters": run_root / "results" / FAMILY / "masters",
        "reduction_rules": run_root / "results" / FAMILY / "kira_targets.m",
        "kira_log": run_root / "kira.log",
        "stdout_log": run_root / "stdout.log",
    }
    try:
        masters_text = raw_paths["masters"].read_text(encoding="utf-8")
        rules_text = raw_paths["reduction_rules"].read_text(encoding="utf-8")
        log_text = raw_paths["kira_log"].read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise KiraExplicitReductionError(f"Kira did not produce readable outputs: {exc}") from exc
    masters = parse_kira_masters(masters_text, family=FAMILY)
    rules = parse_kira_mathematica_rules(rules_text)
    log_evidence = _parse_log_evidence(log_text)
    if log_evidence["reported_master_count"] != len(masters):
        raise KiraExplicitReductionError("Kira log and masters file disagree")
    if log_evidence["unreduced_integrals"] != 0:
        raise KiraExplicitReductionError("Kira export contains unreduced target integrals")
    if log_evidence["mandatory_integral_count"] != len(build_same_d_targets(spec)):
        raise KiraExplicitReductionError("Kira mandatory target count differs from the adapter")

    # Keep the scientific raw inputs/outputs, not Kira's disposable database.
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

    input_hashes = {relative: _sha256_file(run_root / relative) for relative in PROJECT_INPUTS}
    output_hashes = {key: _sha256_file(path) for key, path in raw_paths.items()}
    input_record = {
        "run_root": RUN_RELATIVE,
        "workers": workers,
        "integral_ordering": integral_ordering,
        "command": command,
        "input_files_sha256": input_hashes,
        "input_bundle_sha256": canonical_json_hash(input_hashes),
        "targets": build_same_d_targets(spec),
    }
    output_record = {
        "run_root": RUN_RELATIVE,
        "exit_code": completed.returncode,
        "wall_seconds": format(wall_seconds, ".6f"),
        "raw_paths": {
            key: path.relative_to(artifact_root).as_posix() for key, path in raw_paths.items()
        },
        "output_files_sha256": output_hashes,
        "output_bundle_sha256": canonical_json_hash(output_hashes),
        "masters": masters,
        "rules": rules,
        "log_evidence": log_evidence,
    }
    return input_record, output_record


def run_kira_explicit_reduction(
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    project_path: str | Path = DEFAULT_PROJECT_PATH,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    kira_wrapper: str | Path = DEFAULT_KIRA_WRAPPER,
    kira_binary: str | Path = DEFAULT_KIRA_BINARY,
    workers: int = 32,
    integral_ordering: int = 1,
) -> dict[str, Any]:
    spec = load_integral_basis_spec(spec_path)
    project = Path(project_path).resolve()
    root = Path(artifact_root).resolve()
    _validate_source_project(spec, project)
    backend = _binary_provenance(Path(kira_wrapper).resolve(), Path(kira_binary).resolve())
    if backend["binary_sha256"] != spec["ibp_backend"]["primary"]["binary_sha256"]:
        raise KiraExplicitReductionError("live Kira binary differs from the pinned integral-basis spec")
    input_record, output_record = _run_kira(
        spec=spec,
        project=project,
        artifact_root=root,
        wrapper=Path(kira_wrapper).resolve(),
        workers=workers,
        integral_ordering=integral_ordering,
    )
    same_d_payload = derive_same_d_reduction_certificate(
        spec,
        output_record["masters"],
        output_record["rules"],
        output_record["log_evidence"],
    )
    shift_payload = derive_dimension_shift_certificate(spec)
    canonical_payload = derive_canonical_map_certificate(same_d_payload, shift_payload)

    spec_artifact = make_artifact(
        artifact_type="IntegralBasisSpec",
        spec_hash=spec.stable_hash,
        payload={"integral_basis_spec": spec.to_dict()},
    )
    input_artifact = make_artifact(
        artifact_type="KiraFivePointExplicitReductionInputs",
        spec_hash=spec.stable_hash,
        payload={"backend": backend, "run": input_record},
        upstream_hashes=[spec_artifact["content_hash"]],
    )
    output_artifact = make_artifact(
        artifact_type="KiraFivePointExplicitReductionOutputs",
        spec_hash=spec.stable_hash,
        payload={"run": output_record},
        upstream_hashes=[input_artifact["content_hash"]],
    )
    reduction_certificate = make_artifact(
        artifact_type="KiraFivePointExplicitSameDReductionCertificate",
        spec_hash=spec.stable_hash,
        payload=same_d_payload,
        upstream_hashes=[output_artifact["content_hash"]],
    )
    shift_certificate = make_artifact(
        artifact_type="FivePointPentagonDimensionShiftCertificate",
        spec_hash=spec.stable_hash,
        payload=shift_payload,
        upstream_hashes=[spec_artifact["content_hash"]],
    )
    canonical_certificate = make_artifact(
        artifact_type="FivePointCanonicalReductionMapCertificate",
        spec_hash=spec.stable_hash,
        payload=canonical_payload,
        upstream_hashes=[
            reduction_certificate["content_hash"],
            shift_certificate["content_hash"],
        ],
    )
    artifacts = {
        SPEC_ARTIFACT_PATH: spec_artifact,
        INPUT_ARTIFACT_PATH: input_artifact,
        OUTPUT_ARTIFACT_PATH: output_artifact,
        REDUCTION_CERTIFICATE_PATH: reduction_certificate,
        SHIFT_CERTIFICATE_PATH: shift_certificate,
        CANONICAL_MAP_CERTIFICATE_PATH: canonical_certificate,
    }
    manifest = make_bundle_manifest(
        artifacts,
        spec_hash=spec.stable_hash,
        root_hashes=[canonical_certificate["content_hash"]],
        metadata={"runner": "autobcj_minireplay.kira_explicit_reduction"},
    )
    for relative, artifact in artifacts.items():
        write_artifact(root / relative, artifact)
    manifest_path = write_artifact(root / MANIFEST_NAME, manifest)
    verified = verify_kira_explicit_reduction_bundle(manifest_path)
    return {
        "manifest_path": str(manifest_path),
        "manifest_hash": manifest["content_hash"],
        "wall_seconds": output_record["wall_seconds"],
        **verified,
    }


def verify_kira_explicit_reduction_bundle(
    manifest_path: str | Path = DEFAULT_ARTIFACT_ROOT / MANIFEST_NAME,
    *,
    check_runtime: bool = True,
    check_live_spec: bool = True,
) -> dict[str, Any]:
    manifest = Path(manifest_path).resolve()
    root = manifest.parent
    graph = verify_bundle_manifest(manifest, bundle_root=root)
    spec_artifact = read_artifact(root / SPEC_ARTIFACT_PATH)
    input_artifact = read_artifact(root / INPUT_ARTIFACT_PATH)
    output_artifact = read_artifact(root / OUTPUT_ARTIFACT_PATH)
    reduction_certificate = read_artifact(root / REDUCTION_CERTIFICATE_PATH)
    shift_certificate = read_artifact(root / SHIFT_CERTIFICATE_PATH)
    canonical_certificate = read_artifact(root / CANONICAL_MAP_CERTIFICATE_PATH)
    expected_types = (
        (spec_artifact, "IntegralBasisSpec"),
        (input_artifact, "KiraFivePointExplicitReductionInputs"),
        (output_artifact, "KiraFivePointExplicitReductionOutputs"),
        (reduction_certificate, "KiraFivePointExplicitSameDReductionCertificate"),
        (shift_certificate, "FivePointPentagonDimensionShiftCertificate"),
        (canonical_certificate, "FivePointCanonicalReductionMapCertificate"),
    )
    for artifact, expected in expected_types:
        if artifact["artifact_type"] != expected:
            raise KiraExplicitReductionError(f"expected {expected}, found {artifact['artifact_type']}")
    if set(spec_artifact["payload"]) != {"integral_basis_spec"}:
        raise KiraExplicitReductionError("embedded integral-basis spec has an invalid shape")
    spec = IntegralBasisSpec.from_mapping(spec_artifact["payload"]["integral_basis_spec"])
    if check_live_spec and spec.to_dict() != load_integral_basis_spec(DEFAULT_SPEC_PATH).to_dict():
        raise KiraExplicitReductionError("embedded integral-basis spec differs from the live source of truth")
    if any(artifact["spec_hash"] != spec.stable_hash for artifact, _ in expected_types):
        raise KiraExplicitReductionError("spec hashes differ across the explicit-reduction bundle")
    if input_artifact["upstream_hashes"] != [spec_artifact["content_hash"]]:
        raise KiraExplicitReductionError("input artifact has an invalid dependency")
    if output_artifact["upstream_hashes"] != [input_artifact["content_hash"]]:
        raise KiraExplicitReductionError("output artifact has an invalid dependency")
    if reduction_certificate["upstream_hashes"] != [output_artifact["content_hash"]]:
        raise KiraExplicitReductionError("same-D reduction certificate has an invalid dependency")
    if shift_certificate["upstream_hashes"] != [spec_artifact["content_hash"]]:
        raise KiraExplicitReductionError("dimension-shift certificate has an invalid dependency")
    expected_canonical_upstreams = sorted(
        [reduction_certificate["content_hash"], shift_certificate["content_hash"]]
    )
    if canonical_certificate["upstream_hashes"] != expected_canonical_upstreams:
        raise KiraExplicitReductionError("canonical map certificate has invalid dependencies")

    input_payload = input_artifact["payload"]
    if set(input_payload) != {"backend", "run"}:
        raise KiraExplicitReductionError("input artifact payload has an invalid shape")
    backend = input_payload["backend"]
    if not isinstance(backend, Mapping):
        raise KiraExplicitReductionError("backend provenance must be a mapping")
    if backend.get("binary_sha256") != spec["ibp_backend"]["primary"]["binary_sha256"]:
        raise KiraExplicitReductionError("certified Kira binary differs from the spec")
    if "Kira version: 3.1" not in str(backend.get("version_output")):
        raise KiraExplicitReductionError("certified Kira version is not 3.1")
    for key in ("wrapper_sha256", "binary_sha256"):
        if not isinstance(backend.get(key), str) or _SHA256_RE.fullmatch(backend[key]) is None:
            raise KiraExplicitReductionError(f"invalid backend {key}")
    if check_runtime:
        if _binary_provenance(Path(backend["wrapper_path"]), Path(backend["binary_path"])) != backend:
            raise KiraExplicitReductionError("live Kira runtime differs from the certified provenance")

    input_record = input_payload["run"]
    output_record = output_artifact["payload"].get("run")
    if not isinstance(input_record, Mapping) or not isinstance(output_record, Mapping):
        raise KiraExplicitReductionError("input/output run records must be mappings")
    if input_record.get("run_root") != RUN_RELATIVE or output_record.get("run_root") != RUN_RELATIVE:
        raise KiraExplicitReductionError("run root differs from the frozen location")
    workers = input_record.get("workers")
    ordering = input_record.get("integral_ordering")
    expected_command = [
        backend["wrapper_path"],
        f"--parallel={workers}",
        f"--integral_ordering={ordering}",
        "jobs.yaml",
    ]
    if input_record.get("command") != expected_command:
        raise KiraExplicitReductionError("recorded Kira command differs from run parameters")
    if input_record.get("targets") != build_same_d_targets(spec):
        raise KiraExplicitReductionError("embedded Kira targets differ from the spec adapter")
    expected_input_semantics: dict[str, Any] = {
        "config/integralfamilies.yaml": build_kira_integralfamilies_config(spec),
        "config/kinematics.yaml": build_kira_kinematics_config(spec),
        "jobs.yaml": build_explicit_reduction_jobs(spec),
    }
    input_hashes = input_record.get("input_files_sha256")
    if not isinstance(input_hashes, Mapping) or set(input_hashes) != set(PROJECT_INPUTS):
        raise KiraExplicitReductionError("input file hashes have an invalid shape")
    for relative in PROJECT_INPUTS:
        raw = _resolve_raw_file(root, f"{RUN_RELATIVE}/{relative}")
        if _sha256_file(raw) != input_hashes[relative]:
            raise KiraExplicitReductionError(f"raw Kira input hash mismatch: {relative}")
        if relative == "targets":
            if raw.read_text(encoding="utf-8") != build_targets_text(spec):
                raise KiraExplicitReductionError("raw Kira targets semantics mismatch")
        elif _read_yaml(raw) != expected_input_semantics[relative]:
            raise KiraExplicitReductionError(f"raw Kira input semantics mismatch: {relative}")
    if input_record.get("input_bundle_sha256") != canonical_json_hash(dict(input_hashes)):
        raise KiraExplicitReductionError("input bundle hash mismatch")

    raw_paths = output_record.get("raw_paths")
    output_hashes = output_record.get("output_files_sha256")
    if not isinstance(raw_paths, Mapping) or set(raw_paths) != set(RAW_OUTPUT_KEYS):
        raise KiraExplicitReductionError("raw output paths have an invalid shape")
    if not isinstance(output_hashes, Mapping) or set(output_hashes) != set(RAW_OUTPUT_KEYS):
        raise KiraExplicitReductionError("raw output hashes have an invalid shape")
    resolved = {key: _resolve_raw_file(root, raw_paths[key]) for key in RAW_OUTPUT_KEYS}
    live_output_hashes = {key: _sha256_file(path) for key, path in resolved.items()}
    if dict(output_hashes) != live_output_hashes:
        raise KiraExplicitReductionError("raw Kira output hash mismatch")
    if output_record.get("output_bundle_sha256") != canonical_json_hash(live_output_hashes):
        raise KiraExplicitReductionError("raw Kira output bundle hash mismatch")
    masters = parse_kira_masters(resolved["masters"].read_text(encoding="utf-8"), family=FAMILY)
    rules = parse_kira_mathematica_rules(resolved["reduction_rules"].read_text(encoding="utf-8"))
    log_evidence = _parse_log_evidence(resolved["kira_log"].read_text(encoding="utf-8"))
    if output_record.get("masters") != masters or output_record.get("rules") != rules:
        raise KiraExplicitReductionError("parsed Kira outputs differ from the output artifact")
    if output_record.get("log_evidence") != log_evidence or output_record.get("exit_code") != 0:
        raise KiraExplicitReductionError("Kira run evidence differs from the output artifact")

    derived_reduction = derive_same_d_reduction_certificate(spec, masters, rules, log_evidence)
    derived_shift = derive_dimension_shift_certificate(spec)
    derived_canonical = derive_canonical_map_certificate(derived_reduction, derived_shift)
    if reduction_certificate["payload"] != derived_reduction:
        raise KiraExplicitReductionError("same-D certificate differs from raw-derived semantics")
    if shift_certificate["payload"] != derived_shift:
        raise KiraExplicitReductionError("dimension-shift certificate differs from regenerated formula")
    if canonical_certificate["payload"] != derived_canonical:
        raise KiraExplicitReductionError("canonical map differs from its two upstream certificates")
    return {
        "artifact_count": graph.artifact_count,
        "manifest_hash": graph.manifest_hash,
        "same_D_source_count": derived_reduction["source_count"],
        "same_D_master_count": derived_reduction["observed_master_count"],
        "nontrivial_reduction_count": derived_reduction["nontrivial_entry_count"],
        "triangle_reduction_count": derived_reduction["triangle_entry_count"],
        "canonical_target_count": derived_canonical["target_space"]["master_count"],
        "dimension_shift_status": derived_shift["status"],
        "status": derived_canonical["status"],
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    run_parser = subparsers.add_parser("run", help="run Kira and write the certificate bundle")
    run_parser.add_argument("--workers", type=int, default=32)
    run_parser.add_argument("--integral-ordering", type=int, default=1)
    verify_parser = subparsers.add_parser("verify", help="strictly verify the existing bundle")
    verify_parser.add_argument(
        "--manifest", type=Path, default=DEFAULT_ARTIFACT_ROOT / MANIFEST_NAME
    )
    verify_parser.add_argument("--no-runtime-check", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "run":
        result = run_kira_explicit_reduction(
            workers=args.workers, integral_ordering=args.integral_ordering
        )
    else:
        result = verify_kira_explicit_reduction_bundle(
            args.manifest, check_runtime=not args.no_runtime_check
        )
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
