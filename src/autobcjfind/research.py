"""Paper-level scientific contracts and quotient-aware exact diagnostics.

The small :mod:`autobcjfind.models` API starts after a problem has already been
compiled to ``A x = b``.  This module keeps that stable teaching interface and
adds the richer contract used by the paper:

``ScientificCharter -> ResearchStageSpec -> CompiledProblem(A,b;S;T)``.

All arithmetic in the reference evaluator is exact over :class:`Fraction`.
The observable map ``S`` acts on right-kernel directions, while the independent
test system ``T x = t`` checks both a particular point and every direction.
Consequently an affine family can be accepted without forcing its right kernel
to be empty.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from types import MappingProxyType
from typing import Any, Mapping, Sequence

import yaml

from .canonical import as_fraction, canonical_hash, canonical_json_bytes, fraction_text
from .exact import analyze_affine, rref
from .models import DiagnosticState, StageSpecError


RESEARCH_SCHEMA_VERSION = 1
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_ARTIFACT_TYPE = re.compile(r"^[a-z][a-z0-9-]*$")
_REQUIRED_COMPLETION_CHECKS = frozenset(
    {"consistent", "kernel-classified", "independent-tests"}
)


def _name(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise StageSpecError(f"{field} must be a non-empty string")
    return value.strip()


def _coefficient_field(value: object, field: str = "coefficient_field") -> str:
    """Validate the equality field implemented by the v1 reference evaluator."""

    result = _name(value, field)
    if result != "Q":
        raise StageSpecError(f"{field} must be 'Q' for the v1 exact-rational evaluator")
    return result


def _require_schema_version(value: object, kind: str) -> None:
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or value != RESEARCH_SCHEMA_VERSION
    ):
        raise StageSpecError(f"unsupported {kind} schema version")


def _string_tuple(value: object, field: str, *, nonempty: bool = False) -> tuple[str, ...]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise StageSpecError(f"{field} must be a sequence of strings")
    result = tuple(_name(item, field) for item in value)
    if nonempty and not result:
        raise StageSpecError(f"{field} must not be empty")
    if len(set(result)) != len(result):
        raise StageSpecError(f"{field} entries must be unique")
    return result


def _sha256(value: object, field: str) -> str:
    text = _name(value, field)
    if _SHA256.fullmatch(text) is None:
        raise StageSpecError(f"{field} must be a lowercase SHA-256 digest")
    return text


def _mapping(value: object, field: str) -> MappingProxyType:
    if not isinstance(value, Mapping):
        raise StageSpecError(f"{field} must be a mapping")
    normalized = _thaw_json(value)
    try:
        canonical_json_bytes(normalized)
    except (TypeError, ValueError) as exc:
        raise StageSpecError(f"{field} is not canonical JSON: {exc}") from exc
    return _freeze_json(normalized)


def _is_prime_64(value: int) -> bool:
    """Deterministic Miller--Rabin primality test for unsigned 64-bit integers."""

    if value < 2 or value >= 1 << 64:
        return False
    small_primes = (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37)
    if value in small_primes:
        return True
    if any(value % prime == 0 for prime in small_primes):
        return False
    exponent = value - 1
    shifts = 0
    while exponent % 2 == 0:
        shifts += 1
        exponent //= 2
    for witness in (2, 325, 9375, 28178, 450775, 9780504, 1795265022):
        if witness % value == 0:
            continue
        residue = pow(witness, exponent, value)
        if residue in (1, value - 1):
            continue
        for _ in range(shifts - 1):
            residue = pow(residue, 2, value)
            if residue == value - 1:
                break
        else:
            return False
    return True


def _freeze_json(value: Any) -> Any:
    """Return an immutable copy of an already validated JSON value."""

    if isinstance(value, dict):
        return MappingProxyType({key: _freeze_json(item) for key, item in value.items()})
    if isinstance(value, list):
        return tuple(_freeze_json(item) for item in value)
    return value


def _thaw_json(value: Any) -> Any:
    """Return a plain JSON tree from an immutable model field."""

    if isinstance(value, Mapping):
        return {key: _thaw_json(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_thaw_json(item) for item in value]
    return value


def _positive_int_tuple(value: object, field: str, *, allow_zero: bool = False) -> tuple[int, ...]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise StageSpecError(f"{field} must be a sequence of integers")
    result: list[int] = []
    for item in value:
        lower = 0 if allow_zero else 1
        if isinstance(item, bool) or not isinstance(item, int) or item < lower:
            qualifier = "non-negative" if allow_zero else "positive"
            raise StageSpecError(f"{field} entries must be {qualifier} integers")
        result.append(item)
    if len(set(result)) != len(result):
        raise StageSpecError(f"{field} entries must be unique")
    return tuple(result)


def _fraction_vector(value: object, field: str) -> tuple[Fraction, ...]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise StageSpecError(f"{field} must be an exact-rational sequence")
    try:
        return tuple(as_fraction(item) for item in value)
    except (TypeError, ValueError) as exc:
        raise StageSpecError(f"{field}: {exc}") from exc


def _fraction_matrix(value: object, field: str, width: int) -> tuple[tuple[Fraction, ...], ...]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise StageSpecError(f"{field} must be a sequence of exact-rational rows")
    matrix = tuple(
        _fraction_vector(row, f"{field}[{index}]") for index, row in enumerate(value)
    )
    if any(len(row) != width for row in matrix):
        raise StageSpecError(f"{field} row width must equal the variable count")
    return matrix


def _load_yaml(path: str | Path, kind: str) -> Mapping[str, Any]:
    source = Path(path)
    try:
        value = yaml.safe_load(source.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise StageSpecError(f"cannot load {kind} {source}: {exc}") from exc
    if not isinstance(value, Mapping):
        raise StageSpecError(f"{kind} must be a mapping")
    return value


def _require_exact_fields(
    value: Mapping[str, Any], required: set[str], kind: str
) -> None:
    actual = set(value)
    missing = sorted(required - actual)
    extra = sorted(actual - required)
    if missing or extra:
        details = []
        if missing:
            details.append(f"missing fields: {', '.join(missing)}")
        if extra:
            details.append(f"unknown fields: {', '.join(extra)}")
        raise StageSpecError(f"{kind} has invalid fields ({'; '.join(details)})")


def _is_ordered_subsequence(values: Sequence[str], allowed: Sequence[str]) -> bool:
    """Return whether ``values`` preserves the canonical order in ``allowed``."""

    positions = {value: index for index, value in enumerate(allowed)}
    try:
        indices = [positions[value] for value in values]
    except KeyError:
        return False
    return indices == sorted(indices)


@dataclass(frozen=True)
class ScientificCharter:
    """Immutable scientific meaning shared by a sequence of stage revisions."""

    charter_id: str
    physical_objective: str
    coefficient_field: str
    representation_envelope: tuple[str, ...]
    allowed_basis: tuple[str, ...]
    allowed_contact_sectors: tuple[str, ...]
    allowed_compiler_ids: tuple[str, ...]
    allowed_routing_table_ids: tuple[str, ...]
    allowed_quotient_implementations: tuple[str, ...]
    allowed_cut_rows: tuple[str, ...]
    allowed_test_rows: tuple[str, ...]
    equivalence_relation: str
    validation_requirements: tuple[str, ...]
    required_completion_checks: tuple[str, ...]
    allowed_conventions: Mapping[str, Any]
    admissible_operations: tuple[str, ...]
    schema_version: int = RESEARCH_SCHEMA_VERSION

    def __post_init__(self) -> None:
        _require_schema_version(self.schema_version, "ScientificCharter")
        object.__setattr__(self, "charter_id", _name(self.charter_id, "charter_id"))
        object.__setattr__(
            self, "physical_objective", _name(self.physical_objective, "physical_objective")
        )
        object.__setattr__(
            self,
            "coefficient_field",
            _coefficient_field(self.coefficient_field),
        )
        object.__setattr__(
            self,
            "representation_envelope",
            _string_tuple(self.representation_envelope, "representation_envelope", nonempty=True),
        )
        for field in (
            "allowed_basis",
            "allowed_contact_sectors",
            "allowed_compiler_ids",
            "allowed_routing_table_ids",
            "allowed_quotient_implementations",
            "allowed_cut_rows",
            "allowed_test_rows",
        ):
            object.__setattr__(
                self,
                field,
                _string_tuple(getattr(self, field), field, nonempty=True),
            )
        object.__setattr__(
            self,
            "equivalence_relation",
            _name(self.equivalence_relation, "equivalence_relation"),
        )
        object.__setattr__(
            self,
            "validation_requirements",
            _string_tuple(self.validation_requirements, "validation_requirements", nonempty=True),
        )
        required_completion_checks = _string_tuple(
            self.required_completion_checks,
            "required_completion_checks",
            nonempty=True,
        )
        missing_core = _REQUIRED_COMPLETION_CHECKS.difference(required_completion_checks)
        if missing_core:
            raise StageSpecError(
                "required_completion_checks omit core checks: "
                + ", ".join(sorted(missing_core))
            )
        object.__setattr__(
            self, "required_completion_checks", required_completion_checks
        )
        object.__setattr__(
            self,
            "allowed_conventions",
            _mapping(self.allowed_conventions, "allowed_conventions"),
        )
        if not self.allowed_conventions:
            raise StageSpecError("allowed_conventions must not be empty")
        convention_field = self.allowed_conventions.get("coefficient_field")
        if convention_field is not None and convention_field != self.coefficient_field:
            raise StageSpecError(
                "allowed_conventions.coefficient_field conflicts with coefficient_field"
            )
        coordinate_order = self.allowed_conventions.get("coordinate_order")
        if coordinate_order is not None and _string_tuple(
            coordinate_order, "allowed_conventions.coordinate_order", nonempty=True
        ) != self.allowed_basis:
            raise StageSpecError(
                "allowed_conventions.coordinate_order must equal allowed_basis"
            )
        object.__setattr__(
            self,
            "admissible_operations",
            _string_tuple(self.admissible_operations, "admissible_operations", nonempty=True),
        )

    @classmethod
    def from_mapping(cls, value: Mapping[str, Any]) -> "ScientificCharter":
        if not isinstance(value, Mapping):
            raise StageSpecError("ScientificCharter must be a mapping")
        _require_exact_fields(
            value,
            {
                "schema_version",
                "charter_id",
                "physical_objective",
                "coefficient_field",
                "representation_envelope",
                "allowed_basis",
                "allowed_contact_sectors",
                "allowed_compiler_ids",
                "allowed_routing_table_ids",
                "allowed_quotient_implementations",
                "allowed_cut_rows",
                "allowed_test_rows",
                "equivalence_relation",
                "validation_requirements",
                "required_completion_checks",
                "allowed_conventions",
                "admissible_operations",
            },
            "ScientificCharter",
        )
        return cls(
            charter_id=value.get("charter_id"),
            physical_objective=value.get("physical_objective"),
            coefficient_field=value.get("coefficient_field"),
            representation_envelope=value.get("representation_envelope", ()),
            allowed_basis=value.get("allowed_basis", ()),
            allowed_contact_sectors=value.get("allowed_contact_sectors", ()),
            allowed_compiler_ids=value.get("allowed_compiler_ids", ()),
            allowed_routing_table_ids=value.get("allowed_routing_table_ids", ()),
            allowed_quotient_implementations=value.get(
                "allowed_quotient_implementations", ()
            ),
            allowed_cut_rows=value.get("allowed_cut_rows", ()),
            allowed_test_rows=value.get("allowed_test_rows", ()),
            equivalence_relation=value.get("equivalence_relation"),
            validation_requirements=value.get("validation_requirements", ()),
            required_completion_checks=value.get("required_completion_checks", ()),
            allowed_conventions=value.get("allowed_conventions", {}),
            admissible_operations=value.get("admissible_operations", ()),
            schema_version=value.get("schema_version", RESEARCH_SCHEMA_VERSION),
        )

    @classmethod
    def load(cls, path: str | Path) -> "ScientificCharter":
        return cls.from_mapping(_load_yaml(path, "ScientificCharter"))

    @property
    def charter_hash(self) -> str:
        return canonical_hash(self.to_mapping())

    def to_mapping(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "charter_id": self.charter_id,
            "physical_objective": self.physical_objective,
            "coefficient_field": self.coefficient_field,
            "representation_envelope": list(self.representation_envelope),
            "allowed_basis": list(self.allowed_basis),
            "allowed_contact_sectors": list(self.allowed_contact_sectors),
            "allowed_compiler_ids": list(self.allowed_compiler_ids),
            "allowed_routing_table_ids": list(self.allowed_routing_table_ids),
            "allowed_quotient_implementations": list(
                self.allowed_quotient_implementations
            ),
            "allowed_cut_rows": list(self.allowed_cut_rows),
            "allowed_test_rows": list(self.allowed_test_rows),
            "equivalence_relation": self.equivalence_relation,
            "validation_requirements": list(self.validation_requirements),
            "required_completion_checks": list(self.required_completion_checks),
            "allowed_conventions": _thaw_json(self.allowed_conventions),
            "admissible_operations": list(self.admissible_operations),
        }


@dataclass(frozen=True)
class ResearchStageSpec:
    """Normalized paper-level stage specification, before exact evaluation."""

    stage_id: str
    charter_hash: str
    coefficient_field: str
    active_basis: tuple[str, ...]
    active_contact_sectors: tuple[str, ...]
    compiler_id: str
    routing_table_id: str
    cut_schedule: tuple[str, ...]
    test_schedule: tuple[str, ...]
    quotient_implementation: str
    ordered_input_hashes: tuple[str, ...]
    primes: tuple[int, ...]
    seeds: tuple[int, ...]
    ds_samples: tuple[Fraction, ...]
    resource_limits: Mapping[str, Any]
    program_versions: Mapping[str, Any]
    completion_checks: tuple[str, ...]
    schema_version: int = RESEARCH_SCHEMA_VERSION

    def __post_init__(self) -> None:
        _require_schema_version(self.schema_version, "ResearchStageSpec")
        object.__setattr__(self, "stage_id", _name(self.stage_id, "stage_id"))
        object.__setattr__(self, "charter_hash", _sha256(self.charter_hash, "charter_hash"))
        object.__setattr__(
            self,
            "coefficient_field",
            _coefficient_field(self.coefficient_field),
        )
        object.__setattr__(
            self, "active_basis", _string_tuple(self.active_basis, "active_basis", nonempty=True)
        )
        object.__setattr__(
            self,
            "active_contact_sectors",
            _string_tuple(self.active_contact_sectors, "active_contact_sectors", nonempty=True),
        )
        object.__setattr__(self, "compiler_id", _name(self.compiler_id, "compiler_id"))
        object.__setattr__(
            self, "routing_table_id", _name(self.routing_table_id, "routing_table_id")
        )
        object.__setattr__(
            self, "cut_schedule", _string_tuple(self.cut_schedule, "cut_schedule", nonempty=True)
        )
        object.__setattr__(
            self,
            "test_schedule",
            _string_tuple(self.test_schedule, "test_schedule", nonempty=True),
        )
        object.__setattr__(
            self,
            "quotient_implementation",
            _name(self.quotient_implementation, "quotient_implementation"),
        )
        hashes = tuple(_sha256(item, "ordered_input_hashes") for item in self.ordered_input_hashes)
        if not hashes:
            raise StageSpecError("ordered_input_hashes must not be empty")
        object.__setattr__(self, "ordered_input_hashes", hashes)
        primes = _positive_int_tuple(self.primes, "primes")
        if any(not _is_prime_64(value) for value in primes):
            raise StageSpecError("primes entries must be prime unsigned 64-bit integers")
        object.__setattr__(self, "primes", primes)
        object.__setattr__(
            self, "seeds", _positive_int_tuple(self.seeds, "seeds", allow_zero=True)
        )
        samples = _fraction_vector(self.ds_samples, "ds_samples")
        if not samples:
            raise StageSpecError("ds_samples must not be empty")
        if len(set(samples)) != len(samples):
            raise StageSpecError("ds_samples entries must be unique")
        object.__setattr__(self, "ds_samples", samples)
        object.__setattr__(
            self, "resource_limits", _mapping(self.resource_limits, "resource_limits")
        )
        if not self.resource_limits:
            raise StageSpecError("resource_limits must not be empty")
        object.__setattr__(
            self, "program_versions", _mapping(self.program_versions, "program_versions")
        )
        if not self.program_versions or any(
            not isinstance(value, str) or not value.strip()
            for value in self.program_versions.values()
        ):
            raise StageSpecError("program_versions must map names to non-empty strings")
        completion_checks = _string_tuple(
            self.completion_checks, "completion_checks", nonempty=True
        )
        missing_checks = _REQUIRED_COMPLETION_CHECKS.difference(completion_checks)
        if missing_checks:
            missing = ", ".join(sorted(missing_checks))
            raise StageSpecError(f"completion_checks are missing required checks: {missing}")
        object.__setattr__(self, "completion_checks", completion_checks)

    @classmethod
    def from_mapping(cls, value: Mapping[str, Any]) -> "ResearchStageSpec":
        if not isinstance(value, Mapping):
            raise StageSpecError("ResearchStageSpec must be a mapping")
        _require_exact_fields(
            value,
            {
                "schema_version",
                "stage_id",
                "charter_hash",
                "coefficient_field",
                "active_basis",
                "active_contact_sectors",
                "compiler_id",
                "routing_table_id",
                "cut_schedule",
                "test_schedule",
                "quotient_implementation",
                "ordered_input_hashes",
                "primes",
                "seeds",
                "ds_samples",
                "resource_limits",
                "program_versions",
                "completion_checks",
            },
            "ResearchStageSpec",
        )
        return cls(
            stage_id=value.get("stage_id"),
            charter_hash=value.get("charter_hash"),
            coefficient_field=value.get("coefficient_field"),
            active_basis=value.get("active_basis", ()),
            active_contact_sectors=value.get("active_contact_sectors", ()),
            compiler_id=value.get("compiler_id"),
            routing_table_id=value.get("routing_table_id"),
            cut_schedule=value.get("cut_schedule", ()),
            test_schedule=value.get("test_schedule", ()),
            quotient_implementation=value.get("quotient_implementation"),
            ordered_input_hashes=value.get("ordered_input_hashes", ()),
            primes=value.get("primes", ()),
            seeds=value.get("seeds", ()),
            ds_samples=value.get("ds_samples", ()),
            resource_limits=value.get("resource_limits", {}),
            program_versions=value.get("program_versions", {}),
            completion_checks=value.get("completion_checks", ()),
            schema_version=value.get("schema_version", RESEARCH_SCHEMA_VERSION),
        )

    @classmethod
    def load(cls, path: str | Path) -> "ResearchStageSpec":
        return cls.from_mapping(_load_yaml(path, "ResearchStageSpec"))

    @property
    def spec_hash(self) -> str:
        return canonical_hash(self.to_mapping())

    def validate_charter(self, charter: ScientificCharter) -> None:
        if self.charter_hash != charter.charter_hash:
            raise StageSpecError("ResearchStageSpec charter_hash does not match the charter")
        violations = []
        if self.coefficient_field != charter.coefficient_field:
            violations.append("coefficient_field")
        if not _is_ordered_subsequence(self.active_basis, charter.allowed_basis):
            violations.append("active_basis")
        if not set(self.active_contact_sectors).issubset(
            charter.allowed_contact_sectors
        ):
            violations.append("active_contact_sectors")
        if self.compiler_id not in charter.allowed_compiler_ids:
            violations.append("compiler_id")
        if self.routing_table_id not in charter.allowed_routing_table_ids:
            violations.append("routing_table_id")
        if (
            self.quotient_implementation
            not in charter.allowed_quotient_implementations
        ):
            violations.append("quotient_implementation")
        if not set(self.cut_schedule).issubset(charter.allowed_cut_rows):
            violations.append("cut_schedule")
        if not set(self.test_schedule).issubset(charter.allowed_test_rows):
            violations.append("test_schedule")
        if not set(charter.required_completion_checks).issubset(
            self.completion_checks
        ):
            violations.append("completion_checks")
        if violations:
            raise StageSpecError(
                "ResearchStageSpec violates ScientificCharter fields: "
                + ", ".join(violations)
            )

    def to_mapping(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "stage_id": self.stage_id,
            "charter_hash": self.charter_hash,
            "coefficient_field": self.coefficient_field,
            "active_basis": list(self.active_basis),
            "active_contact_sectors": list(self.active_contact_sectors),
            "compiler_id": self.compiler_id,
            "routing_table_id": self.routing_table_id,
            "cut_schedule": list(self.cut_schedule),
            "test_schedule": list(self.test_schedule),
            "quotient_implementation": self.quotient_implementation,
            "ordered_input_hashes": list(self.ordered_input_hashes),
            "primes": list(self.primes),
            "seeds": list(self.seeds),
            "ds_samples": [fraction_text(value) for value in self.ds_samples],
            "resource_limits": _thaw_json(self.resource_limits),
            "program_versions": _thaw_json(self.program_versions),
            "completion_checks": list(self.completion_checks),
        }


@dataclass(frozen=True)
class CompiledProblem:
    """Exact reference representation of ``(A,b;S;T)`` for one stage."""

    stage_spec_hash: str
    coefficient_field: str
    compiler_id: str
    routing_table_id: str
    active_contact_sectors: tuple[str, ...]
    quotient_implementation: str
    variables: tuple[str, ...]
    equations: tuple[str, ...]
    matrix: tuple[tuple[Fraction, ...], ...]
    target: tuple[Fraction, ...]
    quotient_rows: tuple[str, ...]
    quotient_matrix: tuple[tuple[Fraction, ...], ...]
    test_rows: tuple[str, ...]
    test_matrix: tuple[tuple[Fraction, ...], ...]
    test_target: tuple[Fraction, ...]
    schema_version: int = RESEARCH_SCHEMA_VERSION

    def __post_init__(self) -> None:
        _require_schema_version(self.schema_version, "CompiledProblem")
        object.__setattr__(
            self, "stage_spec_hash", _sha256(self.stage_spec_hash, "stage_spec_hash")
        )
        object.__setattr__(
            self,
            "coefficient_field",
            _coefficient_field(self.coefficient_field),
        )
        object.__setattr__(self, "compiler_id", _name(self.compiler_id, "compiler_id"))
        object.__setattr__(
            self, "routing_table_id", _name(self.routing_table_id, "routing_table_id")
        )
        object.__setattr__(
            self,
            "active_contact_sectors",
            _string_tuple(
                self.active_contact_sectors, "active_contact_sectors", nonempty=True
            ),
        )
        object.__setattr__(
            self,
            "quotient_implementation",
            _name(self.quotient_implementation, "quotient_implementation"),
        )
        variables = _string_tuple(self.variables, "variables", nonempty=True)
        equations = _string_tuple(self.equations, "equations", nonempty=True)
        object.__setattr__(self, "variables", variables)
        object.__setattr__(self, "equations", equations)
        matrix = _fraction_matrix(self.matrix, "matrix", len(variables))
        target = _fraction_vector(self.target, "target")
        if len(matrix) != len(equations) or len(target) != len(equations):
            raise StageSpecError("matrix, target, and equation counts must agree")
        object.__setattr__(self, "matrix", matrix)
        object.__setattr__(self, "target", target)
        quotient_rows = _string_tuple(self.quotient_rows, "quotient_rows", nonempty=True)
        quotient_matrix = _fraction_matrix(
            self.quotient_matrix, "quotient_matrix", len(variables)
        )
        if len(quotient_rows) != len(quotient_matrix):
            raise StageSpecError("quotient row names and matrix height must agree")
        object.__setattr__(self, "quotient_rows", quotient_rows)
        object.__setattr__(self, "quotient_matrix", quotient_matrix)
        test_rows = _string_tuple(self.test_rows, "test_rows", nonempty=True)
        test_matrix = _fraction_matrix(self.test_matrix, "test_matrix", len(variables))
        test_target = _fraction_vector(self.test_target, "test_target")
        if len(test_rows) != len(test_matrix) or len(test_rows) != len(test_target):
            raise StageSpecError("test rows, matrix, and target counts must agree")
        object.__setattr__(self, "test_rows", test_rows)
        object.__setattr__(self, "test_matrix", test_matrix)
        object.__setattr__(self, "test_target", test_target)

    @classmethod
    def from_mapping(cls, value: Mapping[str, Any]) -> "CompiledProblem":
        if not isinstance(value, Mapping):
            raise StageSpecError("CompiledProblem must be a mapping")
        _require_exact_fields(
            value,
            {
                "schema_version",
                "stage_spec_hash",
                "coefficient_field",
                "compiler_id",
                "routing_table_id",
                "active_contact_sectors",
                "quotient_implementation",
                "variables",
                "equations",
                "matrix",
                "target",
                "quotient_rows",
                "quotient_matrix",
                "test_rows",
                "test_matrix",
                "test_target",
            },
            "CompiledProblem",
        )
        return cls(
            stage_spec_hash=value.get("stage_spec_hash"),
            coefficient_field=value.get("coefficient_field"),
            compiler_id=value.get("compiler_id"),
            routing_table_id=value.get("routing_table_id"),
            active_contact_sectors=value.get("active_contact_sectors", ()),
            quotient_implementation=value.get("quotient_implementation"),
            variables=value.get("variables", ()),
            equations=value.get("equations", ()),
            matrix=value.get("matrix", ()),
            target=value.get("target", ()),
            quotient_rows=value.get("quotient_rows", ()),
            quotient_matrix=value.get("quotient_matrix", ()),
            test_rows=value.get("test_rows", ()),
            test_matrix=value.get("test_matrix", ()),
            test_target=value.get("test_target", ()),
            schema_version=value.get("schema_version", RESEARCH_SCHEMA_VERSION),
        )

    @classmethod
    def load(cls, path: str | Path) -> "CompiledProblem":
        return cls.from_mapping(_load_yaml(path, "CompiledProblem"))

    @property
    def problem_hash(self) -> str:
        return canonical_hash(self.to_mapping())

    def to_mapping(self) -> dict[str, Any]:
        vector = lambda values: [fraction_text(value) for value in values]
        return {
            "schema_version": self.schema_version,
            "stage_spec_hash": self.stage_spec_hash,
            "coefficient_field": self.coefficient_field,
            "compiler_id": self.compiler_id,
            "routing_table_id": self.routing_table_id,
            "active_contact_sectors": list(self.active_contact_sectors),
            "quotient_implementation": self.quotient_implementation,
            "variables": list(self.variables),
            "equations": list(self.equations),
            "matrix": [vector(row) for row in self.matrix],
            "target": vector(self.target),
            "quotient_rows": list(self.quotient_rows),
            "quotient_matrix": [vector(row) for row in self.quotient_matrix],
            "test_rows": list(self.test_rows),
            "test_matrix": [vector(row) for row in self.test_matrix],
            "test_target": vector(self.test_target),
        }


def _matvec(
    matrix: Sequence[Sequence[Fraction]], vector: Sequence[Fraction]
) -> tuple[Fraction, ...]:
    return tuple(
        sum((coefficient * value for coefficient, value in zip(row, vector)), Fraction(0))
        for row in matrix
    )


def _nullspace(
    matrix: Sequence[Sequence[Fraction]], column_count: int
) -> tuple[tuple[Fraction, ...], ...]:
    """Return the canonical free-column nullspace basis over the rationals."""

    reduced = rref(matrix, column_count=column_count)
    pivot_set = set(reduced.pivots)
    free_columns = [index for index in range(column_count) if index not in pivot_set]
    pivot_rows = {pivot: row for row, pivot in enumerate(reduced.pivots)}
    basis = []
    for free in free_columns:
        vector = [Fraction(0)] * column_count
        vector[free] = Fraction(1)
        for pivot, row in pivot_rows.items():
            vector[pivot] = -reduced.matrix[row][free]
        basis.append(tuple(vector))
    return tuple(basis)


def _subtract(left: Sequence[Fraction], right: Sequence[Fraction]) -> tuple[Fraction, ...]:
    return tuple(a - b for a, b in zip(left, right))


def _dot(left: Sequence[Fraction], right: Sequence[Fraction]) -> Fraction:
    return sum((a * b for a, b in zip(left, right)), Fraction(0))


@dataclass(frozen=True)
class ResearchDiagnosticState:
    """Exact diagnostics for ``(A,b;S;T)`` and the declared acceptance rule."""

    stage_spec_hash: str
    problem_hash: str
    affine: DiagnosticState
    left_kernel: tuple[tuple[Fraction, ...], ...]
    left_kernel_target_pairings: tuple[Fraction, ...]
    used_particular_residual: tuple[Fraction, ...] | None
    used_kernel_residuals: tuple[tuple[Fraction, ...], ...]
    quotient_kernel_images: tuple[tuple[Fraction, ...], ...]
    test_particular_residual: tuple[Fraction, ...] | None
    test_kernel_residuals: tuple[tuple[Fraction, ...], ...]
    requested_completion_checks: tuple[str, ...]

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "stage_spec_hash", _sha256(self.stage_spec_hash, "stage_spec_hash")
        )
        object.__setattr__(self, "problem_hash", _sha256(self.problem_hash, "problem_hash"))
        if not isinstance(self.affine, DiagnosticState):
            raise StageSpecError("affine must be a DiagnosticState")
        augmented_reduced = rref(
            self.affine.rref, column_count=self.affine.variable_count + 1
        )
        if augmented_reduced.matrix != self.affine.rref:
            raise StageSpecError("recorded affine matrix is not canonical RREF")
        if augmented_reduced.rank != self.affine.augmented_rank:
            raise StageSpecError(
                "augmented rank is inconsistent with the recorded RREF"
            )
        coefficient_rref = tuple(
            row[: self.affine.variable_count] for row in self.affine.rref
        )
        recorded_rhs = tuple(
            row[self.affine.variable_count] for row in self.affine.rref
        )
        coefficient_reduced = rref(
            coefficient_rref, column_count=self.affine.variable_count
        )
        if self.affine.rank != coefficient_reduced.rank:
            raise StageSpecError("affine rank is inconsistent with its recorded RREF")
        if self.affine.pivots != coefficient_reduced.pivots:
            raise StageSpecError("affine pivots are inconsistent with its recorded RREF")
        expected_right_kernel = _nullspace(
            coefficient_rref, self.affine.variable_count
        )
        if self.affine.right_kernel != expected_right_kernel:
            raise StageSpecError(
                "right kernel is not the complete canonical kernel of the recorded RREF"
            )
        if self.affine.particular is not None and any(
            _subtract(
                _matvec(coefficient_rref, self.affine.particular), recorded_rhs
            )
        ):
            raise StageSpecError(
                "particular solution is inconsistent with the recorded augmented RREF"
            )
        left_kernel = tuple(
            tuple(as_fraction(value) for value in vector) for vector in self.left_kernel
        )
        if any(len(vector) != self.affine.equation_count for vector in left_kernel):
            raise StageSpecError("left-kernel vector height is inconsistent")
        expected_left_nullity = self.affine.equation_count - self.affine.rank
        if len(left_kernel) != expected_left_nullity:
            raise StageSpecError("left kernel does not have the required rank-nullity size")
        if rref(left_kernel, column_count=self.affine.equation_count).rank != len(
            left_kernel
        ):
            raise StageSpecError("left-kernel vectors must be linearly independent")
        object.__setattr__(self, "left_kernel", left_kernel)
        pairings = tuple(
            as_fraction(value) for value in self.left_kernel_target_pairings
        )
        if len(pairings) != len(left_kernel):
            raise StageSpecError("one target pairing is required per left-kernel vector")
        object.__setattr__(self, "left_kernel_target_pairings", pairings)
        used_kernel_residuals = tuple(
            tuple(as_fraction(value) for value in vector)
            for vector in self.used_kernel_residuals
        )
        if len(used_kernel_residuals) != len(self.affine.right_kernel):
            raise StageSpecError(
                "one used-equation residual is required per right-kernel vector"
            )
        if any(
            len(vector) != self.affine.equation_count
            for vector in used_kernel_residuals
        ):
            raise StageSpecError("used-equation kernel residual height is inconsistent")
        object.__setattr__(self, "used_kernel_residuals", used_kernel_residuals)
        if self.used_particular_residual is not None:
            used_particular_residual = tuple(
                as_fraction(value) for value in self.used_particular_residual
            )
            if len(used_particular_residual) != self.affine.equation_count:
                raise StageSpecError(
                    "used-equation particular residual height is inconsistent"
                )
            object.__setattr__(
                self, "used_particular_residual", used_particular_residual
            )
        if (self.used_particular_residual is None) != (self.affine.particular is None):
            raise StageSpecError(
                "used-equation particular residual must exist exactly with a particular solution"
            )
        quotient = tuple(
            tuple(as_fraction(value) for value in vector)
            for vector in self.quotient_kernel_images
        )
        kernel_tests = tuple(
            tuple(as_fraction(value) for value in vector)
            for vector in self.test_kernel_residuals
        )
        if len(quotient) != len(self.affine.right_kernel):
            raise StageSpecError("one quotient image is required per right-kernel vector")
        if len(kernel_tests) != len(self.affine.right_kernel):
            raise StageSpecError("one test residual is required per right-kernel vector")
        object.__setattr__(self, "quotient_kernel_images", quotient)
        object.__setattr__(self, "test_kernel_residuals", kernel_tests)
        if self.test_particular_residual is not None:
            object.__setattr__(
                self,
                "test_particular_residual",
                tuple(as_fraction(value) for value in self.test_particular_residual),
            )
        if (self.test_particular_residual is None) != (self.affine.particular is None):
            raise StageSpecError(
                "test particular residual must exist exactly with a particular solution"
            )
        requested_checks = _string_tuple(
            self.requested_completion_checks,
            "requested_completion_checks",
            nonempty=True,
        )
        missing_checks = _REQUIRED_COMPLETION_CHECKS.difference(requested_checks)
        if missing_checks:
            raise StageSpecError(
                "requested_completion_checks omit core checks: "
                + ", ".join(sorted(missing_checks))
            )
        object.__setattr__(self, "requested_completion_checks", requested_checks)

    @classmethod
    def from_mapping(cls, value: Mapping[str, Any]) -> "ResearchDiagnosticState":
        if not isinstance(value, Mapping):
            raise StageSpecError("ResearchDiagnosticState must be a mapping")
        plain = _thaw_json(value)
        _require_exact_fields(
            plain,
            {
                "schema_version",
                "stage_spec_hash",
                "problem_hash",
                "status",
                "accepted",
                "affine_system_verified",
                "quotient_closed",
                "independent_tests_passed",
                "requested_completion_checks",
                "completion_results",
                "affine",
                "left_kernel",
                "left_kernel_target_pairings",
                "used_particular_residual",
                "used_kernel_residuals",
                "quotient_kernel_images",
                "test_particular_residual",
                "test_kernel_residuals",
            },
            "ResearchDiagnosticState",
        )
        _require_schema_version(
            plain["schema_version"], "ResearchDiagnosticState"
        )
        used_particular_residual = plain["used_particular_residual"]
        test_particular_residual = plain["test_particular_residual"]
        state = cls(
            stage_spec_hash=plain["stage_spec_hash"],
            problem_hash=plain["problem_hash"],
            affine=DiagnosticState.from_mapping(plain["affine"]),
            left_kernel=tuple(tuple(row) for row in plain["left_kernel"]),
            left_kernel_target_pairings=tuple(
                plain["left_kernel_target_pairings"]
            ),
            used_particular_residual=(
                None
                if used_particular_residual is None
                else tuple(used_particular_residual)
            ),
            used_kernel_residuals=tuple(
                tuple(row) for row in plain["used_kernel_residuals"]
            ),
            quotient_kernel_images=tuple(
                tuple(row) for row in plain["quotient_kernel_images"]
            ),
            test_particular_residual=(
                None
                if test_particular_residual is None
                else tuple(test_particular_residual)
            ),
            test_kernel_residuals=tuple(
                tuple(row) for row in plain["test_kernel_residuals"]
            ),
            requested_completion_checks=tuple(plain["requested_completion_checks"]),
        )
        if canonical_json_bytes(state.to_mapping()) != canonical_json_bytes(plain):
            raise StageSpecError(
                "ResearchDiagnosticState contains noncanonical or inconsistent derived fields"
            )
        return state

    @property
    def quotient_closed(self) -> bool:
        return all(not any(vector) for vector in self.quotient_kernel_images)

    @property
    def affine_system_verified(self) -> bool:
        """Check the exact used-system witnesses recorded alongside the RREF."""

        return (
            self.affine.consistent
            and self.used_particular_residual is not None
            and not any(self.used_particular_residual)
            and all(not value for value in self.left_kernel_target_pairings)
            and all(not any(vector) for vector in self.used_kernel_residuals)
        )

    @property
    def independent_tests_passed(self) -> bool:
        return (
            self.test_particular_residual is not None
            and not any(self.test_particular_residual)
            and all(not any(vector) for vector in self.test_kernel_residuals)
        )

    @property
    def completion_results(self) -> Mapping[str, bool]:
        known = {
            "consistent": self.affine_system_verified,
            "kernel-classified": self.quotient_closed,
            "independent-tests": self.independent_tests_passed,
        }
        return MappingProxyType(
            {name: known.get(name, False) for name in self.requested_completion_checks}
        )

    @property
    def accepted(self) -> bool:
        return (
            self.affine_system_verified
            and self.quotient_closed
            and self.independent_tests_passed
            and all(self.completion_results.values())
        )

    @property
    def status(self) -> str:
        if not self.affine.consistent:
            return "left-obstructed"
        if not self.affine_system_verified:
            return "affine-evidence-failed"
        if not self.quotient_closed:
            return "quotient-open"
        if not self.independent_tests_passed:
            return "validation-failed"
        if self.accepted:
            return "quotient-accepted" if self.affine.right_kernel else "exact-accepted"
        return "completion-incomplete"

    def to_mapping(self) -> dict[str, Any]:
        vector = lambda values: [fraction_text(value) for value in values]
        return {
            "schema_version": RESEARCH_SCHEMA_VERSION,
            "stage_spec_hash": self.stage_spec_hash,
            "problem_hash": self.problem_hash,
            "status": self.status,
            "accepted": self.accepted,
            "affine_system_verified": self.affine_system_verified,
            "quotient_closed": self.quotient_closed,
            "independent_tests_passed": self.independent_tests_passed,
            "requested_completion_checks": list(self.requested_completion_checks),
            "completion_results": dict(self.completion_results),
            "affine": self.affine.to_mapping(),
            "left_kernel": [vector(row) for row in self.left_kernel],
            "left_kernel_target_pairings": vector(
                self.left_kernel_target_pairings
            ),
            "used_particular_residual": (
                None
                if self.used_particular_residual is None
                else vector(self.used_particular_residual)
            ),
            "used_kernel_residuals": [
                vector(row) for row in self.used_kernel_residuals
            ],
            "quotient_kernel_images": [vector(row) for row in self.quotient_kernel_images],
            "test_particular_residual": (
                None
                if self.test_particular_residual is None
                else vector(self.test_particular_residual)
            ),
            "test_kernel_residuals": [vector(row) for row in self.test_kernel_residuals],
        }

    def verify_against(
        self, spec: "ResearchStageSpec", problem: "CompiledProblem"
    ) -> bool:
        """Replay this record against its declared stage and compiled problem."""

        if not isinstance(spec, ResearchStageSpec):
            raise TypeError("spec must be a ResearchStageSpec")
        if not isinstance(problem, CompiledProblem):
            raise TypeError("problem must be a CompiledProblem")
        expected = evaluate_research_stage(
            spec, problem, iteration=self.affine.iteration
        )
        return canonical_json_bytes(self.to_mapping()) == canonical_json_bytes(
            expected.to_mapping()
        )


def evaluate_research_stage(
    spec: ResearchStageSpec,
    problem: CompiledProblem,
    *,
    iteration: int = 0,
) -> ResearchDiagnosticState:
    """Evaluate a hash-bound stage and classify its complete right kernel."""

    if problem.stage_spec_hash != spec.spec_hash:
        raise StageSpecError("CompiledProblem stage_spec_hash does not match ResearchStageSpec")
    bindings = {
        "coefficient_field": (problem.coefficient_field, spec.coefficient_field),
        "compiler_id": (problem.compiler_id, spec.compiler_id),
        "routing_table_id": (problem.routing_table_id, spec.routing_table_id),
        "active_contact_sectors": (
            problem.active_contact_sectors,
            spec.active_contact_sectors,
        ),
        "variables/active_basis": (problem.variables, spec.active_basis),
        "equations/cut_schedule": (problem.equations, spec.cut_schedule),
        "test_rows/test_schedule": (problem.test_rows, spec.test_schedule),
        "quotient_implementation": (
            problem.quotient_implementation,
            spec.quotient_implementation,
        ),
    }
    mismatches = [name for name, (compiled, declared) in bindings.items() if compiled != declared]
    if mismatches:
        raise StageSpecError(
            "CompiledProblem does not match ResearchStageSpec fields: "
            + ", ".join(mismatches)
        )
    affine = analyze_affine(
        problem.matrix,
        problem.target,
        variable_count=len(problem.variables),
        iteration=iteration,
    )
    transpose = tuple(
        tuple(problem.matrix[row][column] for row in range(len(problem.matrix)))
        for column in range(len(problem.variables))
    )
    left_kernel = _nullspace(transpose, len(problem.equations))
    left_kernel_target_pairings = tuple(
        _dot(vector, problem.target) for vector in left_kernel
    )
    used_particular_residual = (
        None
        if affine.particular is None
        else _subtract(_matvec(problem.matrix, affine.particular), problem.target)
    )
    used_kernel_residuals = tuple(
        _matvec(problem.matrix, vector) for vector in affine.right_kernel
    )
    quotient_images = tuple(
        _matvec(problem.quotient_matrix, vector) for vector in affine.right_kernel
    )
    particular_residual = (
        None
        if affine.particular is None
        else _subtract(_matvec(problem.test_matrix, affine.particular), problem.test_target)
    )
    kernel_residuals = tuple(
        _matvec(problem.test_matrix, vector) for vector in affine.right_kernel
    )
    return ResearchDiagnosticState(
        stage_spec_hash=spec.spec_hash,
        problem_hash=problem.problem_hash,
        affine=affine,
        left_kernel=left_kernel,
        left_kernel_target_pairings=left_kernel_target_pairings,
        used_particular_residual=used_particular_residual,
        used_kernel_residuals=used_kernel_residuals,
        quotient_kernel_images=quotient_images,
        test_particular_residual=particular_residual,
        test_kernel_residuals=kernel_residuals,
        requested_completion_checks=spec.completion_checks,
    )


def quotient_aware_accept(
    state: ResearchDiagnosticState,
    *,
    charter: ScientificCharter,
    spec: ResearchStageSpec,
    problem: CompiledProblem,
) -> bool:
    """Validate the charter, replay, and accept without requiring ``ker(A)=0``."""

    if not isinstance(state, ResearchDiagnosticState):
        raise TypeError("state must be a ResearchDiagnosticState")
    if not isinstance(charter, ScientificCharter):
        raise TypeError("charter must be a ScientificCharter")
    spec.validate_charter(charter)
    return state.verify_against(spec, problem) and state.accepted


@dataclass(frozen=True)
class ResearchArtifactEnvelope:
    """Top-level provenance envelope matching the paper's artifact contract."""

    artifact_type: str
    stage_spec_hash: str
    skill_id: str
    upstream_hashes: tuple[str, ...]
    diagnostic_payload: Any
    content_hash: str = ""
    schema_version: int = RESEARCH_SCHEMA_VERSION

    def __post_init__(self) -> None:
        _require_schema_version(self.schema_version, "ResearchArtifactEnvelope")
        artifact_type = _name(self.artifact_type, "artifact_type")
        if _ARTIFACT_TYPE.fullmatch(artifact_type) is None:
            raise StageSpecError("artifact_type must match [a-z][a-z0-9-]*")
        object.__setattr__(self, "artifact_type", artifact_type)
        object.__setattr__(
            self, "stage_spec_hash", _sha256(self.stage_spec_hash, "stage_spec_hash")
        )
        object.__setattr__(self, "skill_id", _name(self.skill_id, "skill_id"))
        upstream = tuple(
            sorted({_sha256(item, "upstream_hashes") for item in self.upstream_hashes})
        )
        object.__setattr__(self, "upstream_hashes", upstream)
        diagnostic_payload = _thaw_json(self.diagnostic_payload)
        canonical_json_bytes(diagnostic_payload)
        object.__setattr__(
            self, "diagnostic_payload", _freeze_json(diagnostic_payload)
        )
        expected = canonical_hash(self.scientific_mapping())
        if self.content_hash:
            if _sha256(self.content_hash, "content_hash") != expected:
                raise StageSpecError("ResearchArtifactEnvelope content_hash mismatch")
        else:
            object.__setattr__(self, "content_hash", expected)
        if self.artifact_type == "research-diagnostic":
            diagnostic = ResearchDiagnosticState.from_mapping(self.diagnostic_payload)
            if diagnostic.stage_spec_hash != self.stage_spec_hash:
                raise StageSpecError(
                    "research-diagnostic payload stage_spec_hash does not match envelope"
                )
            if diagnostic.problem_hash not in self.upstream_hashes:
                raise StageSpecError(
                    "research-diagnostic problem_hash must be an upstream hash"
                )

    @classmethod
    def from_mapping(cls, value: Mapping[str, Any]) -> "ResearchArtifactEnvelope":
        if not isinstance(value, Mapping):
            raise StageSpecError("ResearchArtifactEnvelope must be a mapping")
        required = {
            "artifact_type",
            "schema_version",
            "stage_spec_hash",
            "skill_id",
            "upstream_hashes",
            "diagnostic_payload",
            "content_hash",
        }
        if set(value) != required:
            raise StageSpecError("ResearchArtifactEnvelope has missing or extra fields")
        upstream = value["upstream_hashes"]
        if not isinstance(upstream, list) or upstream != sorted(set(upstream)):
            raise StageSpecError("upstream_hashes must be a sorted unique JSON array")
        return cls(
            artifact_type=value["artifact_type"],
            schema_version=value["schema_version"],
            stage_spec_hash=value["stage_spec_hash"],
            skill_id=value["skill_id"],
            upstream_hashes=tuple(upstream),
            diagnostic_payload=value["diagnostic_payload"],
            content_hash=value["content_hash"],
        )

    def scientific_mapping(self) -> dict[str, Any]:
        return {
            "artifact_type": self.artifact_type,
            "schema_version": self.schema_version,
            "stage_spec_hash": self.stage_spec_hash,
            "skill_id": self.skill_id,
            "upstream_hashes": list(self.upstream_hashes),
            "diagnostic_payload": _thaw_json(self.diagnostic_payload),
        }

    def to_mapping(self) -> dict[str, Any]:
        return dict(self.scientific_mapping(), content_hash=self.content_hash)

    def write(self, root: str | Path) -> Path:
        destination = Path(root) / self.artifact_type / f"{self.content_hash}.json"
        destination.parent.mkdir(parents=True, exist_ok=True)
        data = (
            json.dumps(
                self.to_mapping(),
                ensure_ascii=False,
                allow_nan=False,
                indent=2,
                sort_keys=True,
            )
            + "\n"
        ).encode("utf-8")
        if destination.exists():
            if destination.read_bytes() != data:
                raise StageSpecError(f"immutable artifact collision at {destination}")
            return destination
        descriptor, temporary_name = tempfile.mkstemp(
            prefix=f".{self.content_hash}.", suffix=".tmp", dir=destination.parent
        )
        try:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary_name, destination)
        finally:
            try:
                os.unlink(temporary_name)
            except FileNotFoundError:
                pass
        return destination


@dataclass(frozen=True)
class ResearchHarnessResult:
    """One normalized, evaluated, and provenance-bound research stage."""

    charter_hash: str
    stage_spec_hash: str
    problem_hash: str
    diagnostic: ResearchDiagnosticState
    artifact: ResearchArtifactEnvelope
    artifact_path: Path | None = None

    @property
    def accepted(self) -> bool:
        return self.diagnostic.accepted

    @property
    def status(self) -> str:
        return self.diagnostic.status

    def to_mapping(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "accepted": self.accepted,
            "charter_hash": self.charter_hash,
            "stage_spec_hash": self.stage_spec_hash,
            "problem_hash": self.problem_hash,
            "artifact_hash": self.artifact.content_hash,
            "diagnostic": self.diagnostic.to_mapping(),
        }


class ResearchHarness:
    """Reference harness for a normalized, already compiled ``(A,b;S;T)`` stage."""

    def __init__(
        self,
        artifact_root: str | Path | None = None,
        *,
        skill_id: str = "quotient-aware-exact-evaluator.v1",
    ) -> None:
        self.artifact_root = None if artifact_root is None else Path(artifact_root)
        self.skill_id = _name(skill_id, "skill_id")

    def run(
        self,
        charter: ScientificCharter,
        spec: ResearchStageSpec,
        problem: CompiledProblem,
        *,
        iteration: int = 0,
    ) -> ResearchHarnessResult:
        spec.validate_charter(charter)
        diagnostic = evaluate_research_stage(spec, problem, iteration=iteration)
        artifact = ResearchArtifactEnvelope(
            artifact_type="research-diagnostic",
            stage_spec_hash=spec.spec_hash,
            skill_id=self.skill_id,
            upstream_hashes=(charter.charter_hash, problem.problem_hash),
            diagnostic_payload=diagnostic.to_mapping(),
        )
        artifact_path = (
            None if self.artifact_root is None else artifact.write(self.artifact_root)
        )
        return ResearchHarnessResult(
            charter_hash=charter.charter_hash,
            stage_spec_hash=spec.spec_hash,
            problem_hash=problem.problem_hash,
            diagnostic=diagnostic,
            artifact=artifact,
            artifact_path=artifact_path,
        )


__all__ = [
    "CompiledProblem",
    "RESEARCH_SCHEMA_VERSION",
    "ResearchArtifactEnvelope",
    "ResearchDiagnosticState",
    "ResearchHarness",
    "ResearchHarnessResult",
    "ResearchStageSpec",
    "ScientificCharter",
    "evaluate_research_stage",
    "quotient_aware_accept",
]
