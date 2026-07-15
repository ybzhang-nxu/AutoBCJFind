"""Independent FIRE 6.5.2 reduction of the massless five-point family.

The FIRE branch is deliberately upstream-independent of the Kira branch:
Wolfram/FIRE generates IBP identities directly from propagators, FIRE/FLINT
reduces the 21 same-dimensional scalar candidates, and only the final
post-audit certificate reads Kira's already sealed certificate.

FIRE is fed propagators ``-Y_i`` while the project and Kira use ``Y_i``.
Every exported coefficient is therefore bridged by

``c_Y = (-1) ** (sum(a_source) + sum(a_target)) * c_FIRE``.

For a triangle-to-bubble relation this is a minus sign.  The verifier derives
that sign for every term and independently checks the one-mass triangle ratio
with closed Feynman-parameter beta integrals.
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

from .artifact_dag import (
    canonical_json_hash,
    make_artifact,
    make_bundle_manifest,
    read_artifact,
    verify_artifact,
    verify_bundle_manifest,
    write_artifact,
)
from .integral_basis import IntegralBasisSpec, load_integral_basis_spec


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = REPOSITORY_ROOT / "specs" / "integral_basis_5pt.yaml"
DEFAULT_PROJECT_PATH = REPOSITORY_ROOT / "ibp" / "fire_5pt_independent"
DEFAULT_TOOLCHAIN_CONFIG = REPOSITORY_ROOT / "config" / "fire_ibp_toolchain.json"
DEFAULT_ARTIFACT_ROOT = REPOSITORY_ROOT / "artifacts"
DEFAULT_FIRE_BINARY = Path(
    os.environ.get("AUTOBCJFIND_FIRE_BINARY", shutil.which("FIRE6") or "FIRE6")
)
DEFAULT_WOLFRAMSCRIPT = Path(
    os.environ.get(
        "AUTOBCJFIND_WOLFRAMSCRIPT",
        shutil.which("wolframscript") or "wolframscript",
    )
)
DEFAULT_KIRA_CERTIFICATE = (
    DEFAULT_ARTIFACT_ROOT
    / "certificates"
    / "KiraFivePointExplicitSameDReductionCertificate.json"
)

FAMILY = "pentagon_adjacent_5pt"
RUN_RELATIVE = "ibp/fire_5pt_independent/run"
SPEC_ARTIFACT_PATH = "ibp/fire_5pt_independent/dag/integral_basis_spec.json"
INPUT_ARTIFACT_PATH = "ibp/fire_5pt_independent/dag/reduction_inputs.json"
OUTPUT_ARTIFACT_PATH = "ibp/fire_5pt_independent/dag/reduction_outputs.json"
KIRA_SNAPSHOT_PATH = "ibp/fire_5pt_independent/dag/kira_post_audit_snapshot.json"
FIRE_CERTIFICATE_PATH = "certificates/FIREFivePointExplicitSameDReductionCertificate.json"
DUAL_CERTIFICATE_PATH = "certificates/DualIBPFivePointSameDReductionCertificate.json"
MANIFEST_NAME = "fire_5pt_independent_reduction_bundle.json"

PROJECT_INPUTS = ("prepare.m", "targets.m", "fire.config")
GENERATED_INPUTS = ("pentagon5.start", "family_definition.m")
RAW_OUTPUTS = ("prepare_stdout.log", "fire_stdout.log", "fire5pt.tables")
ALLOWED_COEFFICIENT_SYMBOLS = frozenset(("d", "s12", "s23", "s34", "s45", "s51"))
_SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
_IDENTIFIER_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_COEFFICIENT_CHARS_RE = re.compile(r"[0-9A-Za-z_()+\-*/^\s]+\Z")


class FIREIndependentReductionError(ValueError):
    """Raised when FIRE provenance, raw output, or a certificate is invalid."""


def _sha256_file(path: Path) -> str:
    digest = sha256()
    try:
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(block)
    except OSError as exc:
        raise FIREIndependentReductionError(f"cannot hash {path}: {exc}") from exc
    return digest.hexdigest()


def _json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise FIREIndependentReductionError(f"cannot read JSON {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise FIREIndependentReductionError(f"{path} must contain a JSON object")
    return value


def _expand_path(value: str) -> Path:
    if not isinstance(value, str) or not value:
        raise FIREIndependentReductionError("toolchain path must be a nonempty string")
    return Path(value.replace("$HOME", str(Path.home()))).expanduser()


def build_fire_same_d_targets(spec: IntegralBasisSpec) -> list[dict[str, Any]]:
    """Derive same-D FIRE targets from the frozen integral-basis proposal."""

    spec.verify_integrity()
    targets: list[dict[str, Any]] = []
    for raw in spec["candidate_masters"]["masters"]:
        indices = list(raw["powers"])
        if len(indices) != 5 or any(type(value) is not int for value in indices):
            raise FIREIndependentReductionError("candidate powers must be five integers")
        targets.append(
            {
                "source_id": "P5_sameD" if raw["shifted"] else raw["id"],
                "candidate_id": raw["id"],
                "indices": indices,
                "topology": raw["topology"],
                "source_dimension": "D_loop",
                "candidate_was_shifted": bool(raw["shifted"]),
            }
        )
    if len(targets) != 21 or len({tuple(item["indices"]) for item in targets}) != 21:
        raise FIREIndependentReductionError("FIRE target adapter expected 21 unique candidates")
    return targets


def build_fire_targets_text(spec: IntegralBasisSpec) -> str:
    lines = ["{"]
    targets = build_fire_same_d_targets(spec)
    for position, target in enumerate(targets):
        suffix = "," if position + 1 < len(targets) else ""
        indices = ", ".join(str(value) for value in target["indices"])
        lines.append(f"  {{1, {{{indices}}}}}{suffix}")
    lines.append("}")
    return "\n".join(lines) + "\n"


def build_fire_prepare_script(spec: IntegralBasisSpec) -> str:
    """Return the exact answer-blind Wolfram source used to generate IBPs."""

    spec.verify_integrity()
    if spec["routing"]["family_id"] != FAMILY:
        raise FIREIndependentReductionError("unexpected five-point family")
    return '''(* Independent FIRE 6.5.2 definition of the adjacent massless five-point family.
   This file generates its IBP system directly from propagators and momenta.
   It does not load Kira masters, equations, or reduction coefficients. *)

projectDirectory = DirectoryName[ExpandFileName[$InputFileName]];
firePrefix = Environment["FIRE6_PREFIX"];
If[firePrefix === $Failed || firePrefix === "",
  firePrefix = FileNameJoin[{$HomeDirectory, ".local", "opt", "fire-6.5.2"}]
];

Get[FileNameJoin[{firePrefix, "FIRE6.m"}]];

Internal = {ell};
External = {p1, p2, p3, p4};
Propagators = {
  -ell^2,
  -(ell + p1)^2,
  -(ell + p1 + p2)^2,
  -(ell + p1 + p2 + p3)^2,
  -(ell + p1 + p2 + p3 + p4)^2
};

(* p5 = -(p1+p2+p3+p4), all pi^2=0.  The five adjacent Mandelstam
   variables remain algebraically independent and are never assigned a
   numerical value during the symbolic production run. *)
Replacements = {
  p1^2 -> 0,
  p2^2 -> 0,
  p3^2 -> 0,
  p4^2 -> 0,
  p1 p2 -> s12/2,
  p2 p3 -> s23/2,
  p3 p4 -> s34/2,
  p1 p3 -> (s45 - s12 - s23)/2,
  p2 p4 -> (s51 - s23 - s34)/2,
  p1 p4 -> (s23 - s45 - s51)/2
};

PrepareIBP[];
SYMMETRIES = {};
Prepare[
  AutoDetectRestrictions -> True,
  LI -> True,
  PositiveIndices -> 5,
  Parallel -> True
];
SaveStart[FileNameJoin[{projectDirectory, "pentagon5"}]];

Put[
  <|
    "family" -> "pentagon_adjacent_5pt",
    "internal" -> Internal,
    "external" -> External,
    "propagators" -> Propagators,
    "replacements" -> Replacements,
    "positive_indices" -> 5,
    "source" -> "direct_FIRE_PrepareIBP"
  |>,
  FileNameJoin[{projectDirectory, "family_definition.m"}]
];

Print["FIRE5PT_PREPARE_OK"];
Quit[0];
'''


def build_fire_config_text(*, folder: str, output: str) -> str:
    if not folder or not folder.endswith("/") or "\\" in folder:
        raise FIREIndependentReductionError("FIRE folder must be a POSIX directory ending in /")
    if not output or "\\" in output:
        raise FIREIndependentReductionError("FIRE output must be a POSIX path")
    return f'''#compressor        zstd
#memory
#threads           32
#fthreads          s64
#lthreads          4
#variables         d,s12,s23,s34,s45,s51
#clean_databases
#start
#folder            {folder}
#problem           1 pentagon5.start
#integrals         targets.m
#output            {output}
'''


def _validate_checked_in_project(spec: IntegralBasisSpec, project: Path) -> None:
    expected = {
        "prepare.m": build_fire_prepare_script(spec),
        "targets.m": build_fire_targets_text(spec),
        "fire.config": build_fire_config_text(
            folder="ibp/fire_5pt_independent/",
            output="../../artifacts/ibp/fire_5pt_independent/raw/fire5pt.tables",
        ),
    }
    for relative, content in expected.items():
        try:
            observed = (project / relative).read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            raise FIREIndependentReductionError(f"cannot read {relative}: {exc}") from exc
        if observed != content:
            raise FIREIndependentReductionError(
                f"checked-in FIRE input {relative} differs from its pure adapter"
            )


class _MathematicaListParser:
    """Parser for FIRE's inert list/integer/string table subset."""

    def __init__(self, text: str):
        self.text = text
        self.position = 0

    def _skip(self) -> None:
        while self.position < len(self.text) and self.text[self.position].isspace():
            self.position += 1

    def parse(self) -> Any:
        value = self._value()
        self._skip()
        if self.position != len(self.text):
            raise FIREIndependentReductionError("trailing data in FIRE table")
        return value

    def _value(self) -> Any:
        self._skip()
        if self.position >= len(self.text):
            raise FIREIndependentReductionError("unexpected end of FIRE table")
        char = self.text[self.position]
        if char == "{":
            return self._list()
        if char == '"':
            return self._string()
        if char == "-" or char.isdigit():
            return self._integer()
        raise FIREIndependentReductionError(
            f"unsupported FIRE table token near {self.text[self.position:self.position+30]!r}"
        )

    def _list(self) -> list[Any]:
        self.position += 1
        result: list[Any] = []
        self._skip()
        if self.position < len(self.text) and self.text[self.position] == "}":
            self.position += 1
            return result
        while True:
            result.append(self._value())
            self._skip()
            if self.position >= len(self.text):
                raise FIREIndependentReductionError("unterminated list in FIRE table")
            char = self.text[self.position]
            self.position += 1
            if char == "}":
                return result
            if char != ",":
                raise FIREIndependentReductionError("expected comma in FIRE table list")

    def _string(self) -> str:
        self.position += 1
        result: list[str] = []
        while self.position < len(self.text):
            char = self.text[self.position]
            self.position += 1
            if char == '"':
                return "".join(result)
            if char == "\\":
                if self.position >= len(self.text):
                    break
                escaped = self.text[self.position]
                self.position += 1
                if escaped not in ('"', "\\", "n", "r", "t"):
                    raise FIREIndependentReductionError("unsupported escape in FIRE table string")
                result.append({"n": "\n", "r": "\r", "t": "\t"}.get(escaped, escaped))
            else:
                result.append(char)
        raise FIREIndependentReductionError("unterminated FIRE table string")

    def _integer(self) -> int:
        start = self.position
        if self.text[self.position] == "-":
            self.position += 1
        first_digit = self.position
        while self.position < len(self.text) and self.text[self.position].isdigit():
            self.position += 1
        if self.position == first_digit:
            raise FIREIndependentReductionError("malformed integer in FIRE table")
        return int(self.text[start:self.position])


def parse_fire_tables(text: str) -> dict[str, Any]:
    """Parse and structurally validate FIRE's table without evaluating it."""

    if not isinstance(text, str):
        raise FIREIndependentReductionError("FIRE table must be text")
    value = _MathematicaListParser(text).parse()
    if not isinstance(value, list) or len(value) != 2:
        raise FIREIndependentReductionError("FIRE table must contain relations and a key map")
    raw_relations, raw_keys = value
    if not isinstance(raw_relations, list) or not isinstance(raw_keys, list):
        raise FIREIndependentReductionError("FIRE table top-level components must be lists")

    key_map: dict[int, list[int]] = {}
    for position, raw in enumerate(raw_keys):
        if (
            not isinstance(raw, list)
            or len(raw) != 2
            or type(raw[0]) is not int
            or not isinstance(raw[1], list)
            or len(raw[1]) != 2
            or raw[1][0] != 1
            or not isinstance(raw[1][1], list)
            or len(raw[1][1]) != 5
            or any(type(item) is not int for item in raw[1][1])
        ):
            raise FIREIndependentReductionError(f"malformed FIRE key-map entry {position}")
        key = raw[0]
        if key in key_map:
            raise FIREIndependentReductionError(f"duplicate FIRE key {key}")
        key_map[key] = list(raw[1][1])

    relations: dict[int, list[dict[str, Any]]] = {}
    for position, raw in enumerate(raw_relations):
        if not isinstance(raw, list) or len(raw) != 2 or type(raw[0]) is not int:
            raise FIREIndependentReductionError(f"malformed FIRE relation {position}")
        key, raw_terms = raw
        if key in relations or key not in key_map or not isinstance(raw_terms, list):
            raise FIREIndependentReductionError(f"invalid FIRE relation key {key}")
        terms: list[dict[str, Any]] = []
        seen_rhs: set[int] = set()
        for raw_term in raw_terms:
            if (
                not isinstance(raw_term, list)
                or len(raw_term) != 2
                or type(raw_term[0]) is not int
                or not isinstance(raw_term[1], str)
                or raw_term[0] not in key_map
            ):
                raise FIREIndependentReductionError(f"malformed FIRE RHS for key {key}")
            if raw_term[0] in seen_rhs:
                raise FIREIndependentReductionError(f"FIRE relation {key} repeats an RHS key")
            seen_rhs.add(raw_term[0])
            _safe_sympy_rational(raw_term[1])
            terms.append(
                {
                    "rhs_key": raw_term[0],
                    "rhs_indices": key_map[raw_term[0]],
                    "coefficient": re.sub(r"\s+", "", raw_term[1]),
                }
            )
        if not terms:
            raise FIREIndependentReductionError(f"FIRE relation {key} has an empty RHS")
        relations[key] = terms
    if set(relations) != set(key_map):
        raise FIREIndependentReductionError("FIRE relations and key map do not cover the same keys")

    master_keys = sorted(
        key
        for key, terms in relations.items()
        if terms == [{"rhs_key": key, "rhs_indices": key_map[key], "coefficient": "1"}]
    )
    if not master_keys:
        raise FIREIndependentReductionError("FIRE table contains no self-identity masters")
    master_set = set(master_keys)
    target_keys = sorted(set(relations) - master_set)
    if any(term["rhs_key"] not in master_set for key in target_keys for term in relations[key]):
        raise FIREIndependentReductionError("a FIRE target was not fully back-substituted to masters")
    return {
        "relation_count": len(relations),
        "key_count": len(key_map),
        "master_keys": master_keys,
        "master_indices": [key_map[key] for key in master_keys],
        "target_keys": target_keys,
        "targets": [
            {"key": key, "indices": key_map[key], "terms": relations[key]}
            for key in target_keys
        ],
    }


def _safe_sympy_rational(expression: str) -> tuple[Any, Any]:
    compact = re.sub(r"\s+", "", expression)
    if not compact or _COEFFICIENT_CHARS_RE.fullmatch(compact) is None:
        raise FIREIndependentReductionError("unsupported coefficient characters")
    identifiers = set(_IDENTIFIER_RE.findall(compact))
    if not identifiers <= ALLOWED_COEFFICIENT_SYMBOLS:
        raise FIREIndependentReductionError(
            f"unsupported coefficient symbols: {sorted(identifiers - ALLOWED_COEFFICIENT_SYMBOLS)}"
        )
    try:
        import sympy as sp
    except ImportError as exc:  # pragma: no cover - performance profile pins sympy
        raise FIREIndependentReductionError("sympy is required for exact FIRE audits") from exc
    symbols = {name: sp.Symbol(name) for name in ALLOWED_COEFFICIENT_SYMBOLS}
    try:
        parsed = sp.sympify(compact.replace("^", "**"), locals=symbols, evaluate=True)
        rational = sp.cancel(parsed)
    except Exception as exc:
        raise FIREIndependentReductionError(f"cannot parse FIRE coefficient: {exc}") from exc
    if rational.free_symbols - set(symbols.values()):
        raise FIREIndependentReductionError("coefficient contains an undeclared symbol")
    numerator, denominator = sp.fraction(rational)
    if denominator == 0:
        raise FIREIndependentReductionError("coefficient denominator is zero")
    if not numerator.is_polynomial(*symbols.values()) or not denominator.is_polynomial(*symbols.values()):
        raise FIREIndependentReductionError("coefficient is not a rational function")
    return sp, rational


def canonical_rational(expression: str) -> str:
    sp, rational = _safe_sympy_rational(expression)
    return sp.sstr(rational).replace("**", "^").replace(" ", "")


def _bridge_fire_coefficient(
    expression: str, source_indices: Sequence[int], target_indices: Sequence[int]
) -> dict[str, Any]:
    source_power = sum(value for value in source_indices if value > 0)
    target_power = sum(value for value in target_indices if value > 0)
    exponent = source_power + target_power
    sign = -1 if exponent % 2 else 1
    bridged = expression if sign == 1 else f"-({expression})"
    return {
        "fire_denominators": "D_i=-Y_i",
        "project_denominators": "Y_i",
        "identity": "I_FIRE(a)=(-1)^sum(a_i) I_Y(a)",
        "source_positive_power": source_power,
        "target_positive_power": target_power,
        "sign_exponent": exponent,
        "multiplicative_sign": sign,
        "bridged_coefficient": canonical_rational(bridged),
    }


def parse_fire_log(text: str) -> dict[str, Any]:
    if not isinstance(text, str) or "FIRE 6.5.2" not in text:
        raise FIREIndependentReductionError("FIRE log lacks the 6.5.2 version marker")
    patterns = {
        "reported_master_count": r"Master integrals:\s*(\d+)",
        "total_equations": r"Eqs \(total/used\):\s*(\d+)\s*\|",
        "used_equations": r"Eqs \(total/used\):\s*\d+\s*\|\s*(\d+)",
        "substituted_points": r"Totally substituted\s*(\d+)\s*points",
        "reported_total_seconds": r"Total time:\s*([0-9]+(?:\.[0-9]+)?)",
        "threads": r"Threads:\s*(\d+)",
        "fthreads": r"Fthreads:\s*(\d+)\s*separate",
        "level_threads": r"Level threads:\s*(\d+)",
    }
    result: dict[str, Any] = {}
    for key, pattern in patterns.items():
        matches = re.findall(pattern, text)
        if len(set(matches)) != 1:
            raise FIREIndependentReductionError(f"FIRE log has missing/inconsistent {key}")
        result[key] = matches[0] if key == "reported_total_seconds" else int(matches[0])
    required = (
        "Initialized flint as a library",
        "FINISHED LEVEL 5",
        "Saving tables",
    )
    if any(marker not in text for marker in required):
        raise FIREIndependentReductionError("FIRE log lacks completion/FLINT markers")
    result["flint_initialized"] = True
    result["back_substitution_completed"] = True
    result["tables_saved"] = True
    return result


def _target_index(spec: IntegralBasisSpec) -> dict[tuple[int, ...], dict[str, Any]]:
    return {tuple(item["indices"]): item for item in build_fire_same_d_targets(spec)}


def _fraction_payload(value: Fraction) -> dict[str, int]:
    return {"numerator": value.numerator, "denominator": value.denominator}


def _evaluate_rational(expression: str, point: Mapping[str, Fraction]) -> Fraction:
    sp, rational = _safe_sympy_rational(expression)
    symbols = {name: sp.Symbol(name) for name in ALLOWED_COEFFICIENT_SYMBOLS}
    value = sp.cancel(rational.subs({symbols[key]: sp.Rational(v.numerator, v.denominator) for key, v in point.items()}))
    if not value.is_Rational:
        raise FIREIndependentReductionError("generic coefficient audit did not produce a rational")
    return Fraction(int(value.p), int(value.q))


def derive_fire_same_d_certificate(
    spec: IntegralBasisSpec,
    parsed_table: Mapping[str, Any],
    log_evidence: Mapping[str, Any],
) -> dict[str, Any]:
    targets = _target_index(spec)
    raw_targets = parsed_table.get("targets")
    if not isinstance(raw_targets, list) or len(raw_targets) != len(targets):
        raise FIREIndependentReductionError("FIRE table does not contain all 21 target rules")
    observed_indices = {tuple(item["indices"]) for item in raw_targets}
    if observed_indices != set(targets):
        raise FIREIndependentReductionError("FIRE target set differs from the integral spec")

    master_indices = [tuple(item) for item in parsed_table["master_indices"]]
    if len(master_indices) != len(set(master_indices)):
        raise FIREIndependentReductionError("FIRE master integrals are not unique")
    if log_evidence.get("reported_master_count") != len(master_indices):
        raise FIREIndependentReductionError("FIRE log master count differs from the raw table")
    if any(indices not in targets for indices in master_indices):
        raise FIREIndependentReductionError("FIRE selected a master outside the 21 candidates")
    master_ids = {indices: targets[indices]["source_id"] for indices in master_indices}

    entries: list[dict[str, Any]] = []
    for raw in raw_targets:
        source_indices = tuple(raw["indices"])
        target = targets[source_indices]
        terms: list[dict[str, Any]] = []
        for term in raw["terms"]:
            rhs_indices = tuple(term["rhs_indices"])
            if rhs_indices not in master_ids:
                raise FIREIndependentReductionError("FIRE RHS does not refer to an observed master")
            bridge = _bridge_fire_coefficient(term["coefficient"], source_indices, rhs_indices)
            terms.append(
                {
                    "target_master": master_ids[rhs_indices],
                    "master_indices": list(rhs_indices),
                    "raw_fire_coefficient": term["coefficient"],
                    "denominator_sign_bridge": bridge,
                    "coefficient": bridge["bridged_coefficient"],
                }
            )
        entries.append(
            {
                "source_id": target["source_id"],
                "candidate_id": target["candidate_id"],
                "source_indices": list(source_indices),
                "source_topology": target["topology"],
                "source_dimension": "D_loop",
                "derivation": "FIRE_6_5_2_DIRECT_IBP_FLINT_BACK_SUBSTITUTION",
                "terms": sorted(terms, key=lambda item: item["target_master"]),
            }
        )
    entries.sort(key=lambda item: build_fire_same_d_targets(spec).index(targets[tuple(item["source_indices"])]))

    triangles = [entry for entry in entries if entry["source_topology"] == "triangle"]
    if len(triangles) != 10 or any(not entry["terms"] for entry in triangles):
        raise FIREIndependentReductionError("all ten FIRE triangles require nonempty reductions")
    if any(term["target_master"].startswith("T3_") for entry in triangles for term in entry["terms"]):
        raise FIREIndependentReductionError("a FIRE triangle remained a master")

    point = {
        "d": Fraction(13, 3),
        "s12": Fraction(-2),
        "s23": Fraction(-3),
        "s34": Fraction(-5),
        "s45": Fraction(-7),
        "s51": Fraction(-11),
    }
    coefficient_count = 0
    for entry in entries:
        for term in entry["terms"]:
            _evaluate_rational(term["coefficient"], point)
            coefficient_count += 1

    residual = derive_fire_triangle_residual(entries)
    identities = sum(
        len(entry["terms"]) == 1
        and entry["terms"][0]["master_indices"] == entry["source_indices"]
        and canonical_rational(entry["terms"][0]["coefficient"]) == "1"
        for entry in entries
    )
    return {
        "schema_version": 1,
        "certificate_id": "FIRE_FIVE_POINT_EXPLICIT_SAME_D_REDUCTION_V1",
        "status": "FIRE_SAME_D_EXPLICIT_REDUCTION_COMPLETE",
        "scope": {
            "family": FAMILY,
            "dimension": "same D_loop only",
            "source_count": len(entries),
            "shifted_D_pentagon_certified": False,
        },
        "source_count": len(entries),
        "observed_master_count": len(master_indices),
        "observed_masters": [
            {"master_id": master_ids[indices], "indices": list(indices)}
            for indices in sorted(master_indices, key=lambda item: master_ids[item])
        ],
        "identity_entry_count": identities,
        "nontrivial_entry_count": len(entries) - identities,
        "triangle_entry_count": len(triangles),
        "triangle_zero_claim_count": 0,
        "reduction_entries": entries,
        "run_evidence": dict(log_evidence),
        "generic_coefficient_syntax_audit": {
            "point": {key: _fraction_payload(value) for key, value in point.items()},
            "coefficient_count": coefficient_count,
            "all_coefficients_exact_and_finite": True,
        },
        "independent_residual_audit": residual,
        "denominator_convention": {
            "fire": "D_i=-Y_i",
            "project_and_kira": "Y_i",
            "coefficient_map": "c_Y=(-1)^(N_source+N_target)*c_FIRE",
            "derived_per_term": True,
        },
        "backend_independence": {
            "ibp_generation": "Wolfram FIRE PrepareIBP from propagators and scalar products",
            "reducer": "FIRE 6.5.2 with in-process FLINT",
            "kira_equations_read_before_fire_certificate": False,
            "kira_coefficients_read_before_fire_certificate": False,
            "kira_used_only_by_downstream_post_audit": True,
        },
        "interpretation": (
            "This is an independent same-D scalar-family reduction. It neither certifies "
            "the shifted-D pentagon nor silently identifies it with P5_sameD."
        ),
    }


def derive_fire_triangle_residual(entries: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    matches = [entry for entry in entries if entry["source_id"] == "T3_123"]
    if len(matches) != 1 or len(matches[0]["terms"]) != 1:
        raise FIREIndependentReductionError("Feynman-parameter audit requires one T3_123 term")
    term = matches[0]["terms"][0]
    if term["target_master"] != "U2_13":
        raise FIREIndependentReductionError("T3_123 did not reduce to U2_13")
    bridge = term["denominator_sign_bridge"]
    if bridge["multiplicative_sign"] != -1 or bridge["sign_exponent"] != 5:
        raise FIREIndependentReductionError("triangle-to-bubble denominator sign was not derived")

    point = {
        "d": Fraction(9, 2),
        "s12": Fraction(-7, 5),
        "s23": Fraction(-3),
        "s34": Fraction(-5),
        "s45": Fraction(-7),
        "s51": Fraction(-11),
    }
    observed = _evaluate_rational(term["coefficient"], point)
    dimension = point["d"]
    invariant = point["s12"]
    expected = -2 * (dimension - 3) / ((dimension - 4) * invariant)
    if observed != expected:
        raise FIREIndependentReductionError(
            f"FIRE one-mass triangle exact residual is nonzero: {observed - expected}"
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
    relative = abs(numeric_residual) / max(1.0, abs(triangle), abs(float(observed) * bubble))
    if relative > 1e-12:
        raise FIREIndependentReductionError("FIRE Feynman-parameter residual exceeds tolerance")
    return {
        "audit_id": "fire_sign_bridged_T3_123_vs_beta_integral_U2_13",
        "independent_input": (
            "closed Feynman-parameter beta integrals including the (-1)^n propagator "
            "prefactor; neither FIRE nor Kira coefficients construct the scalar integrals"
        ),
        "denominator_sign_bridge": dict(bridge),
        "point": {key: _fraction_payload(value) for key, value in point.items()},
        "observed_bridged_fire_coefficient": _fraction_payload(observed),
        "independent_expected_ratio": _fraction_payload(expected),
        "exact_ratio_residual": _fraction_payload(observed - expected),
        "numeric_residual_bucket": "less_than_1e-14" if relative < 1e-14 else "between_1e-14_and_1e-12",
        "status": "DENOMINATOR_SIGN_AND_FEYNMAN_PARAMETER_RESIDUAL_VERIFIED",
    }


def derive_dual_backend_certificate(
    fire_payload: Mapping[str, Any], kira_artifact: Mapping[str, Any]
) -> dict[str, Any]:
    verify_artifact(kira_artifact)
    if kira_artifact.get("artifact_type") != "KiraFivePointExplicitSameDReductionCertificate":
        raise FIREIndependentReductionError("post-audit snapshot is not the Kira same-D certificate")
    kira_payload = kira_artifact["payload"]
    if not isinstance(kira_payload, Mapping):
        raise FIREIndependentReductionError("Kira certificate payload is malformed")
    if fire_payload.get("observed_master_count") != kira_payload.get("observed_master_count"):
        raise FIREIndependentReductionError("FIRE and Kira master ranks disagree")

    fire_masters = {
        tuple(item["indices"]): item["master_id"] for item in fire_payload["observed_masters"]
    }
    kira_source_ids = {
        tuple(entry["source_indices"]): entry["source_id"]
        for entry in kira_payload["reduction_entries"]
    }
    try:
        kira_masters = {
            tuple(item["indices"]): kira_source_ids[tuple(item["indices"])]
            for item in kira_payload["observed_masters"]
        }
    except KeyError as exc:
        raise FIREIndependentReductionError(
            "Kira observed master is absent from its explicit source map"
        ) from exc
    if fire_masters != kira_masters:
        raise FIREIndependentReductionError("FIRE and Kira master lists disagree")
    fire_entries = {entry["source_id"]: entry for entry in fire_payload["reduction_entries"]}
    kira_entries = {entry["source_id"]: entry for entry in kira_payload["reduction_entries"]}
    if set(fire_entries) != set(kira_entries):
        raise FIREIndependentReductionError("FIRE and Kira source maps disagree")

    comparisons: list[dict[str, Any]] = []
    term_count = 0
    triangle_sources = 0
    for source_id in sorted(fire_entries):
        fire_entry = fire_entries[source_id]
        kira_entry = kira_entries[source_id]
        if fire_entry["source_indices"] != kira_entry["source_indices"]:
            raise FIREIndependentReductionError(f"source indices disagree for {source_id}")
        fire_terms = {term["target_master"]: term["coefficient"] for term in fire_entry["terms"]}
        kira_terms = {term["target_master"]: term["coefficient"] for term in kira_entry["terms"]}
        if set(fire_terms) != set(kira_terms):
            raise FIREIndependentReductionError(f"target masters disagree for {source_id}")
        term_results: list[dict[str, Any]] = []
        for target_master in sorted(fire_terms):
            sp, fire_expr = _safe_sympy_rational(fire_terms[target_master])
            _, kira_expr = _safe_sympy_rational(kira_terms[target_master])
            residual = sp.cancel(fire_expr - kira_expr)
            if residual != 0:
                raise FIREIndependentReductionError(
                    f"FIRE/Kira coefficient residual is nonzero for {source_id}->{target_master}: {residual}"
                )
            term_results.append(
                {
                    "target_master": target_master,
                    "fire_coefficient": canonical_rational(fire_terms[target_master]),
                    "kira_coefficient": canonical_rational(kira_terms[target_master]),
                    "exact_residual": "0",
                }
            )
            term_count += 1
        if fire_entry["source_topology"] == "triangle":
            triangle_sources += 1
        comparisons.append(
            {
                "source_id": source_id,
                "source_indices": fire_entry["source_indices"],
                "source_topology": fire_entry["source_topology"],
                "terms": term_results,
            }
        )
    if triangle_sources != 10:
        raise FIREIndependentReductionError("dual audit did not cover ten triangles")
    return {
        "schema_version": 1,
        "certificate_id": "DUAL_IBP_FIVE_POINT_SAME_D_REDUCTION_V1",
        "status": "DUAL_INDEPENDENT_IBP_BACKENDS_AGREE_SAME_D_RANK_AND_ALL_10_TRIANGLE_RULES",
        "scope": "same-D scalar adjacent five-point family",
        "fire_certificate_status": fire_payload["status"],
        "kira_certificate_status": kira_payload["status"],
        "same_D_master_rank": fire_payload["observed_master_count"],
        "same_D_master_list": [
            {"indices": list(indices), "master_id": master_id}
            for indices, master_id in sorted(fire_masters.items(), key=lambda item: item[1])
        ],
        "source_comparison_count": len(comparisons),
        "triangle_source_comparison_count": triangle_sources,
        "coefficient_term_comparison_count": term_count,
        "comparisons": comparisons,
        "denominator_sign_bridge": fire_payload["denominator_convention"],
        "independent_feynman_parameter_residual": fire_payload["independent_residual_audit"],
        "independence_boundary": {
            "fire_generation_read_kira": False,
            "fire_reduction_read_kira": False,
            "kira_read_only_after_fire_certificate_derivation": True,
            "post_audit_exact_comparison": True,
            "shifted_D_pentagon_compared": False,
        },
        "scientific_boundary": (
            "Dual agreement certifies the same-D scalar rank and all explicit unit-power "
            "triangle rules. The shifted-dimensional pentagon recurrence remains a separate claim."
        ),
    }


def inspect_fire_toolchain(
    config_path: str | Path = DEFAULT_TOOLCHAIN_CONFIG,
    *,
    run_versions: bool = True,
) -> dict[str, Any]:
    """Verify the separately pinned FIRE/Wolfram deployment."""

    config = _json(Path(config_path))
    if config.get("schema_version") != 1:
        raise FIREIndependentReductionError("unsupported FIRE toolchain config schema")
    backend = config.get("backend")
    fuel = config.get("fuel")
    wolfram = config.get("wolfram_frontend")
    fermat = config.get("fermat")
    if not all(isinstance(item, Mapping) for item in (backend, fuel, wolfram, fermat)):
        raise FIREIndependentReductionError("FIRE toolchain config sections are malformed")
    paths = {
        "wrapper": _expand_path(backend["wrapper"]),
        "binary": _expand_path(backend["binary"]),
        "prime_binary": _expand_path(backend["prime_binary"]),
        "flint_library": _expand_path(fuel["flint_library"]),
        "kernel_launcher": _expand_path(wolfram["kernel_launcher"]),
        "fire_package": _expand_path(wolfram["fire_package"]),
        "fermat": _expand_path(fermat["available_binary"]),
    }
    expected = {
        "wrapper": backend["wrapper_sha256"],
        "binary": backend["binary_sha256"],
        "prime_binary": backend["prime_binary_sha256"],
        "flint_library": fuel["flint_library_sha256"],
        "kernel_launcher": wolfram["kernel_launcher_sha256"],
        "fire_package": wolfram["fire_package_sha256"],
        "fermat": fermat["available_binary_sha256"],
    }
    observed_hashes: dict[str, str] = {}
    for name, path in paths.items():
        if not path.is_file():
            raise FIREIndependentReductionError(f"FIRE toolchain file is missing: {path}")
        observed_hashes[name] = _sha256_file(path)
        if observed_hashes[name] != expected[name]:
            raise FIREIndependentReductionError(f"FIRE toolchain hash mismatch for {name}")

    version_output = ""
    wolfram_output = ""
    if run_versions:
        completed = subprocess.run(
            [str(paths["binary"]), "--help"],
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
        )
        version_output = completed.stdout.strip()
        if "FIRE 6.5.2" not in version_output:
            raise FIREIndependentReductionError("live FIRE binary is not version 6.5.2")
        completed = subprocess.run(
            [str(DEFAULT_WOLFRAMSCRIPT), "-code", "$Version"],
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=45,
        )
        wolfram_output = completed.stdout.strip()
        if completed.returncode != 0 or "14.2.1" not in wolfram_output:
            raise FIREIndependentReductionError("live Wolfram Engine is not licensed/version 14.2.1")
    return {
        "status": "PASS",
        "config_sha256": _sha256_file(Path(config_path)),
        "config": config,
        "resolved_paths": {name: str(path) for name, path in paths.items()},
        "observed_hashes": observed_hashes,
        "fire_version_output": version_output,
        "wolfram_version_output": wolfram_output,
    }


def _resolve_raw_file(root: Path, logical_path: Any) -> Path:
    if not isinstance(logical_path, str) or not logical_path or "\\" in logical_path:
        raise FIREIndependentReductionError("raw path must be a POSIX relative path")
    pure = PurePosixPath(logical_path)
    if pure.is_absolute() or ".." in pure.parts or pure.as_posix() != logical_path:
        raise FIREIndependentReductionError(f"unsafe raw path: {logical_path!r}")
    candidate = (root / pure).resolve()
    resolved_root = root.resolve()
    if not candidate.is_relative_to(resolved_root) or not candidate.is_file():
        raise FIREIndependentReductionError(f"raw file is missing or escapes the bundle: {logical_path}")
    return candidate


def _write_run_input(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def run_fire_independent_reduction(
    *,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    project_path: str | Path = DEFAULT_PROJECT_PATH,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    toolchain_config: str | Path = DEFAULT_TOOLCHAIN_CONFIG,
    kira_certificate: str | Path = DEFAULT_KIRA_CERTIFICATE,
) -> dict[str, Any]:
    """Regenerate FIRE IBPs, run FIRE/FLINT, and seal the dual audit bundle."""

    root = Path(artifact_root).resolve()
    if root.name != "artifacts":
        raise FIREIndependentReductionError("artifact_root must be named 'artifacts'")
    spec = load_integral_basis_spec(spec_path)
    _validate_checked_in_project(spec, Path(project_path))
    toolchain = inspect_fire_toolchain(toolchain_config)
    fire_binary = Path(toolchain["resolved_paths"]["binary"])
    install_prefix = _expand_path(toolchain["config"]["backend"]["install_prefix"])

    run_root = root / RUN_RELATIVE
    if run_root.exists():
        shutil.rmtree(run_root)
    run_root.mkdir(parents=True)
    relative_run_from_cwd = f"artifacts/{RUN_RELATIVE}"
    source_contents = {
        "prepare.m": build_fire_prepare_script(spec),
        "targets.m": build_fire_targets_text(spec),
        "fire.config": build_fire_config_text(
            folder=f"{relative_run_from_cwd}/", output="fire5pt.tables"
        ),
    }
    for relative, content in source_contents.items():
        _write_run_input(run_root / relative, content)

    prepare_command = [
        str(DEFAULT_WOLFRAMSCRIPT),
        "-file",
        f"{relative_run_from_cwd}/prepare.m",
    ]
    environment = dict(__import__("os").environ)
    environment["FIRE6_PREFIX"] = str(install_prefix)
    prepare_started = time.perf_counter()
    prepared = subprocess.run(
        prepare_command,
        cwd=root.parent,
        env=environment,
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=900,
    )
    prepare_wall = time.perf_counter() - prepare_started
    _write_run_input(run_root / "prepare_stdout.log", prepared.stdout)
    if prepared.returncode != 0 or "FIRE5PT_PREPARE_OK" not in prepared.stdout:
        raise FIREIndependentReductionError(
            f"FIRE PrepareIBP failed with exit code {prepared.returncode}; see {run_root / 'prepare_stdout.log'}"
        )
    for name in GENERATED_INPUTS:
        if not (run_root / name).is_file():
            raise FIREIndependentReductionError(f"FIRE preparation did not produce {name}")

    config_base = f"{relative_run_from_cwd}/fire"
    fire_command = [str(fire_binary), "--calc", "flint", "--config", config_base]
    fire_started = time.perf_counter()
    completed = subprocess.run(
        fire_command,
        cwd=root.parent,
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=900,
    )
    fire_wall = time.perf_counter() - fire_started
    _write_run_input(run_root / "fire_stdout.log", completed.stdout)
    if completed.returncode != 0:
        raise FIREIndependentReductionError(
            f"FIRE reduction failed with exit code {completed.returncode}; see {run_root / 'fire_stdout.log'}"
        )

    table_path = run_root / "fire5pt.tables"
    parsed_table = parse_fire_tables(table_path.read_text(encoding="utf-8"))
    log_evidence = parse_fire_log(completed.stdout)
    fire_payload = derive_fire_same_d_certificate(spec, parsed_table, log_evidence)

    # This read is intentionally after the complete FIRE certificate payload is
    # derived.  No Kira data can influence FIRE's family, targets, or solve.
    kira_artifact = read_artifact(kira_certificate)
    if kira_artifact["spec_hash"] != spec.stable_hash:
        raise FIREIndependentReductionError("Kira post-audit certificate uses another spec")
    dual_payload = derive_dual_backend_certificate(fire_payload, kira_artifact)

    input_hashes = {
        name: _sha256_file(run_root / name) for name in (*PROJECT_INPUTS, *GENERATED_INPUTS)
    }
    output_hashes = {name: _sha256_file(run_root / name) for name in RAW_OUTPUTS}
    spec_artifact = make_artifact(
        artifact_type="IntegralBasisSpec",
        spec_hash=spec.stable_hash,
        payload={"integral_basis_spec": spec.to_dict()},
    )
    input_artifact = make_artifact(
        artifact_type="FIREFivePointIndependentReductionInputs",
        spec_hash=spec.stable_hash,
        payload={
            "backend": toolchain,
            "run": {
                "run_root": RUN_RELATIVE,
                "prepare_command": prepare_command,
                "fire_command": fire_command,
                "working_directory_role": "parent of artifacts root",
                "calculator": "flint",
                "targets": build_fire_same_d_targets(spec),
                "input_files_sha256": input_hashes,
                "input_bundle_sha256": canonical_json_hash(input_hashes),
                "prepare_exit_code": prepared.returncode,
                "prepare_wall_seconds": f"{prepare_wall:.9f}",
            },
        },
        upstream_hashes=[spec_artifact["content_hash"]],
    )
    output_artifact = make_artifact(
        artifact_type="FIREFivePointIndependentReductionOutputs",
        spec_hash=spec.stable_hash,
        payload={
            "run": {
                "run_root": RUN_RELATIVE,
                "raw_paths": {name: f"{RUN_RELATIVE}/{name}" for name in RAW_OUTPUTS},
                "output_files_sha256": output_hashes,
                "output_bundle_sha256": canonical_json_hash(output_hashes),
                "exit_code": completed.returncode,
                "wall_seconds": f"{fire_wall:.9f}",
                "parsed_table": parsed_table,
                "log_evidence": log_evidence,
            }
        },
        upstream_hashes=[input_artifact["content_hash"]],
    )
    fire_certificate_artifact = make_artifact(
        artifact_type="FIREFivePointExplicitSameDReductionCertificate",
        spec_hash=spec.stable_hash,
        payload=fire_payload,
        upstream_hashes=[output_artifact["content_hash"]],
    )
    kira_snapshot = make_artifact(
        artifact_type="KiraFivePointExplicitReductionPostAuditSnapshot",
        spec_hash=spec.stable_hash,
        payload={
            "source_role": "downstream_post_audit_only",
            "source_artifact": kira_artifact,
        },
        upstream_hashes=[spec_artifact["content_hash"]],
    )
    dual_certificate = make_artifact(
        artifact_type="DualIBPFivePointSameDReductionCertificate",
        spec_hash=spec.stable_hash,
        payload=dual_payload,
        upstream_hashes=[
            fire_certificate_artifact["content_hash"],
            kira_snapshot["content_hash"],
        ],
    )
    artifacts = {
        SPEC_ARTIFACT_PATH: spec_artifact,
        INPUT_ARTIFACT_PATH: input_artifact,
        OUTPUT_ARTIFACT_PATH: output_artifact,
        FIRE_CERTIFICATE_PATH: fire_certificate_artifact,
        KIRA_SNAPSHOT_PATH: kira_snapshot,
        DUAL_CERTIFICATE_PATH: dual_certificate,
    }
    manifest = make_bundle_manifest(
        artifacts,
        spec_hash=spec.stable_hash,
        root_hashes=[dual_certificate["content_hash"]],
        metadata={"runner": "autobcj_minireplay.fire_independent_reduction"},
    )
    for relative, artifact in artifacts.items():
        write_artifact(root / relative, artifact)
    manifest_path = write_artifact(root / MANIFEST_NAME, manifest)
    verified = verify_fire_independent_reduction_bundle(manifest_path)
    return {
        "manifest_path": str(manifest_path),
        "manifest_hash": manifest["content_hash"],
        "prepare_wall_seconds": f"{prepare_wall:.9f}",
        "fire_wall_seconds": f"{fire_wall:.9f}",
        **verified,
    }


def verify_fire_independent_reduction_bundle(
    manifest_path: str | Path = DEFAULT_ARTIFACT_ROOT / MANIFEST_NAME,
    *,
    check_runtime: bool = True,
    check_live_spec: bool = True,
    check_live_kira: bool = True,
) -> dict[str, Any]:
    manifest = Path(manifest_path).resolve()
    root = manifest.parent
    graph = verify_bundle_manifest(manifest, bundle_root=root)
    spec_artifact = read_artifact(root / SPEC_ARTIFACT_PATH)
    input_artifact = read_artifact(root / INPUT_ARTIFACT_PATH)
    output_artifact = read_artifact(root / OUTPUT_ARTIFACT_PATH)
    fire_certificate = read_artifact(root / FIRE_CERTIFICATE_PATH)
    kira_snapshot = read_artifact(root / KIRA_SNAPSHOT_PATH)
    dual_certificate = read_artifact(root / DUAL_CERTIFICATE_PATH)
    expected_types = (
        (spec_artifact, "IntegralBasisSpec"),
        (input_artifact, "FIREFivePointIndependentReductionInputs"),
        (output_artifact, "FIREFivePointIndependentReductionOutputs"),
        (fire_certificate, "FIREFivePointExplicitSameDReductionCertificate"),
        (kira_snapshot, "KiraFivePointExplicitReductionPostAuditSnapshot"),
        (dual_certificate, "DualIBPFivePointSameDReductionCertificate"),
    )
    for artifact, expected in expected_types:
        if artifact["artifact_type"] != expected:
            raise FIREIndependentReductionError(f"expected {expected}, found {artifact['artifact_type']}")
    if set(spec_artifact["payload"]) != {"integral_basis_spec"}:
        raise FIREIndependentReductionError("embedded integral spec has an invalid shape")
    spec = IntegralBasisSpec.from_mapping(spec_artifact["payload"]["integral_basis_spec"])
    if check_live_spec and spec.to_dict() != load_integral_basis_spec(DEFAULT_SPEC_PATH).to_dict():
        raise FIREIndependentReductionError("embedded integral spec differs from the live source")
    if any(artifact["spec_hash"] != spec.stable_hash for artifact, _ in expected_types):
        raise FIREIndependentReductionError("FIRE bundle spec hashes disagree")
    if input_artifact["upstream_hashes"] != [spec_artifact["content_hash"]]:
        raise FIREIndependentReductionError("FIRE input dependency is invalid")
    if output_artifact["upstream_hashes"] != [input_artifact["content_hash"]]:
        raise FIREIndependentReductionError("FIRE output dependency is invalid")
    if fire_certificate["upstream_hashes"] != [output_artifact["content_hash"]]:
        raise FIREIndependentReductionError("FIRE certificate dependency is invalid")
    if kira_snapshot["upstream_hashes"] != [spec_artifact["content_hash"]]:
        raise FIREIndependentReductionError("Kira snapshot entered the FIRE production chain")
    expected_dual = sorted([fire_certificate["content_hash"], kira_snapshot["content_hash"]])
    if dual_certificate["upstream_hashes"] != expected_dual:
        raise FIREIndependentReductionError("dual certificate dependencies are invalid")

    input_payload = input_artifact["payload"]
    if set(input_payload) != {"backend", "run"}:
        raise FIREIndependentReductionError("FIRE input payload has an invalid shape")
    embedded_backend = input_payload["backend"]
    if not isinstance(embedded_backend, Mapping) or embedded_backend.get("status") != "PASS":
        raise FIREIndependentReductionError("embedded FIRE backend provenance is invalid")
    live_config = _json(DEFAULT_TOOLCHAIN_CONFIG)
    if embedded_backend.get("config") != live_config:
        raise FIREIndependentReductionError("embedded FIRE toolchain config differs from the pinned config")
    if check_runtime:
        live_backend = inspect_fire_toolchain(DEFAULT_TOOLCHAIN_CONFIG)
        if live_backend != embedded_backend:
            raise FIREIndependentReductionError("live FIRE/Wolfram deployment differs from provenance")

    run_input = input_payload["run"]
    run_output = output_artifact["payload"].get("run")
    if not isinstance(run_input, Mapping) or not isinstance(run_output, Mapping):
        raise FIREIndependentReductionError("FIRE run records must be mappings")
    if run_input.get("run_root") != RUN_RELATIVE or run_output.get("run_root") != RUN_RELATIVE:
        raise FIREIndependentReductionError("FIRE run root differs from the frozen location")
    expected_prepare_command = [
        str(DEFAULT_WOLFRAMSCRIPT),
        "-file",
        f"artifacts/{RUN_RELATIVE}/prepare.m",
    ]
    expected_fire_command = [
        embedded_backend["resolved_paths"]["binary"],
        "--calc",
        "flint",
        "--config",
        f"artifacts/{RUN_RELATIVE}/fire",
    ]
    if run_input.get("prepare_command") != expected_prepare_command:
        raise FIREIndependentReductionError("recorded PrepareIBP command is invalid")
    if run_input.get("fire_command") != expected_fire_command:
        raise FIREIndependentReductionError("recorded FIRE command is invalid")
    if run_input.get("targets") != build_fire_same_d_targets(spec):
        raise FIREIndependentReductionError("embedded FIRE targets differ from the spec")
    if run_input.get("prepare_exit_code") != 0:
        raise FIREIndependentReductionError("recorded PrepareIBP run did not pass")

    input_hashes = run_input.get("input_files_sha256")
    if not isinstance(input_hashes, Mapping) or set(input_hashes) != set((*PROJECT_INPUTS, *GENERATED_INPUTS)):
        raise FIREIndependentReductionError("FIRE input hashes have an invalid shape")
    input_paths = {name: _resolve_raw_file(root, f"{RUN_RELATIVE}/{name}") for name in input_hashes}
    observed_input_hashes = {name: _sha256_file(path) for name, path in input_paths.items()}
    if dict(input_hashes) != observed_input_hashes:
        raise FIREIndependentReductionError("raw FIRE input hash mismatch")
    if run_input.get("input_bundle_sha256") != canonical_json_hash(observed_input_hashes):
        raise FIREIndependentReductionError("raw FIRE input bundle hash mismatch")
    if input_paths["prepare.m"].read_text(encoding="utf-8") != build_fire_prepare_script(spec):
        raise FIREIndependentReductionError("raw PrepareIBP source semantics mismatch")
    if input_paths["targets.m"].read_text(encoding="utf-8") != build_fire_targets_text(spec):
        raise FIREIndependentReductionError("raw FIRE target semantics mismatch")
    expected_run_config = build_fire_config_text(
        folder=f"artifacts/{RUN_RELATIVE}/", output="fire5pt.tables"
    )
    if input_paths["fire.config"].read_text(encoding="utf-8") != expected_run_config:
        raise FIREIndependentReductionError("raw FIRE config semantics mismatch")

    raw_paths = run_output.get("raw_paths")
    output_hashes = run_output.get("output_files_sha256")
    if not isinstance(raw_paths, Mapping) or set(raw_paths) != set(RAW_OUTPUTS):
        raise FIREIndependentReductionError("FIRE raw output paths have an invalid shape")
    if not isinstance(output_hashes, Mapping) or set(output_hashes) != set(RAW_OUTPUTS):
        raise FIREIndependentReductionError("FIRE raw output hashes have an invalid shape")
    resolved_outputs = {name: _resolve_raw_file(root, raw_paths[name]) for name in RAW_OUTPUTS}
    observed_output_hashes = {name: _sha256_file(path) for name, path in resolved_outputs.items()}
    if dict(output_hashes) != observed_output_hashes:
        raise FIREIndependentReductionError("raw FIRE output hash mismatch")
    if run_output.get("output_bundle_sha256") != canonical_json_hash(observed_output_hashes):
        raise FIREIndependentReductionError("raw FIRE output bundle hash mismatch")
    if "FIRE5PT_PREPARE_OK" not in resolved_outputs["prepare_stdout.log"].read_text(encoding="utf-8"):
        raise FIREIndependentReductionError("raw PrepareIBP log lacks its completion marker")
    table = parse_fire_tables(resolved_outputs["fire5pt.tables"].read_text(encoding="utf-8"))
    log = parse_fire_log(resolved_outputs["fire_stdout.log"].read_text(encoding="utf-8"))
    if run_output.get("parsed_table") != table or run_output.get("log_evidence") != log:
        raise FIREIndependentReductionError("parsed FIRE raw outputs differ from the output artifact")
    if run_output.get("exit_code") != 0:
        raise FIREIndependentReductionError("recorded FIRE reduction did not pass")

    derived_fire = derive_fire_same_d_certificate(spec, table, log)
    if fire_certificate["payload"] != derived_fire:
        raise FIREIndependentReductionError("FIRE certificate differs from raw-derived semantics")
    if fire_certificate["upstream_hashes"] != [output_artifact["content_hash"]]:
        raise FIREIndependentReductionError("Kira data contaminated the FIRE certificate upstream")

    snapshot_payload = kira_snapshot["payload"]
    if set(snapshot_payload) != {"source_role", "source_artifact"}:
        raise FIREIndependentReductionError("Kira post-audit snapshot has an invalid shape")
    if snapshot_payload["source_role"] != "downstream_post_audit_only":
        raise FIREIndependentReductionError("Kira snapshot role violates backend independence")
    embedded_kira = snapshot_payload["source_artifact"]
    if not isinstance(embedded_kira, Mapping):
        raise FIREIndependentReductionError("embedded Kira artifact is malformed")
    verify_artifact(embedded_kira)
    if check_live_kira:
        live_kira = read_artifact(DEFAULT_KIRA_CERTIFICATE)
        if embedded_kira != live_kira:
            raise FIREIndependentReductionError("Kira post-audit snapshot differs from its sealed source")
    derived_dual = derive_dual_backend_certificate(derived_fire, embedded_kira)
    if dual_certificate["payload"] != derived_dual:
        raise FIREIndependentReductionError("dual-IBP certificate differs from exact post-audit semantics")
    return {
        "artifact_count": graph.artifact_count,
        "manifest_hash": graph.manifest_hash,
        "same_D_master_rank": derived_dual["same_D_master_rank"],
        "source_comparison_count": derived_dual["source_comparison_count"],
        "triangle_source_comparison_count": derived_dual["triangle_source_comparison_count"],
        "coefficient_term_comparison_count": derived_dual["coefficient_term_comparison_count"],
        "feynman_parameter_status": derived_fire["independent_residual_audit"]["status"],
        "status": derived_dual["status"],
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("run", help="run Wolfram/FIRE and seal the independent bundle")
    verify_parser = subparsers.add_parser("verify", help="strictly verify an existing bundle")
    verify_parser.add_argument(
        "--manifest", type=Path, default=DEFAULT_ARTIFACT_ROOT / MANIFEST_NAME
    )
    verify_parser.add_argument("--no-runtime-check", action="store_true")
    verify_parser.add_argument("--no-live-kira-check", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "run":
        result = run_fire_independent_reduction()
    else:
        result = verify_fire_independent_reduction_bundle(
            args.manifest,
            check_runtime=not args.no_runtime_check,
            check_live_kira=not args.no_live_kira_check,
        )
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
