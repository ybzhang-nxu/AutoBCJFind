"""Normalized public data models for exact constraint refinement."""

from __future__ import annotations

from dataclasses import dataclass, replace
from fractions import Fraction
from pathlib import Path
from types import MappingProxyType
from typing import Any, Mapping, Sequence

import yaml

from .canonical import as_fraction, canonical_hash, fraction_text


SCHEMA_VERSION = 1
ACTION_TO_SKILL = {
    "add_column": "obstruction-column",
    "add_row": "kernel-row",
    "accept": "accept-affine",
}


class StageSpecError(ValueError):
    """Raised when a StageSpec or proposal violates its schema."""


def _name(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise StageSpecError(f"{field} must be a non-empty string")
    return value.strip()


def _fraction_tuple(values: object, field: str) -> tuple[Fraction, ...]:
    if isinstance(values, (str, bytes)) or not isinstance(values, Sequence):
        raise StageSpecError(f"{field} must be a sequence")
    try:
        return tuple(as_fraction(value) for value in values)
    except ValueError as exc:
        raise StageSpecError(f"{field}: {exc}") from exc


@dataclass(frozen=True)
class Proposal:
    """A typed, normalized structural action proposed to the harness."""

    proposal_id: str
    action: str
    skill: str
    name: str | None = None
    coefficients: tuple[Fraction, ...] = ()
    rhs: Fraction | None = None
    rationale: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "proposal_id", _name(self.proposal_id, "proposal_id"))
        action = _name(self.action, "proposal action").replace("-", "_")
        object.__setattr__(self, "action", action)
        if action not in ACTION_TO_SKILL:
            raise StageSpecError(f"unsupported proposal action: {action!r}")
        skill = _name(self.skill, "proposal skill")
        object.__setattr__(self, "skill", skill)
        expected_skill = ACTION_TO_SKILL[action]
        if skill != expected_skill:
            raise StageSpecError(
                f"action {action!r} must use skill {expected_skill!r}"
            )
        try:
            object.__setattr__(
                self, "coefficients", tuple(as_fraction(item) for item in self.coefficients)
            )
            if self.rhs is not None:
                object.__setattr__(self, "rhs", as_fraction(self.rhs))
        except (TypeError, ValueError) as exc:
            raise StageSpecError(f"invalid proposal rational data: {exc}") from exc
        object.__setattr__(self, "rationale", str(self.rationale))
        if action in {"add_column", "add_row"}:
            object.__setattr__(self, "name", _name(self.name, "proposal name"))
        elif self.name is not None or self.coefficients or self.rhs is not None:
            raise StageSpecError("accept proposals cannot carry equation data")
        if action == "add_column" and self.rhs is not None:
            raise StageSpecError("add_column proposals cannot carry rhs")
        if action == "add_row" and self.rhs is None:
            raise StageSpecError("add_row proposals require rhs")

    @classmethod
    def from_mapping(
        cls,
        value: Mapping[str, Any],
        *,
        row_count: int | None = None,
        variable_count: int | None = None,
    ) -> "Proposal":
        if not isinstance(value, Mapping):
            raise StageSpecError("each proposal must be a mapping")
        action = _name(value.get("action"), "proposal action").replace("-", "_")
        skill = value.get("skill", ACTION_TO_SKILL.get(action, ""))
        coefficients = _fraction_tuple(value.get("coefficients", ()), "coefficients")
        rhs = value.get("rhs")
        proposal = cls(
            proposal_id=_name(value.get("id", value.get("proposal_id")), "proposal id"),
            action=action,
            skill=_name(skill, "proposal skill"),
            name=value.get("name"),
            coefficients=coefficients,
            rhs=None if rhs is None else as_fraction(rhs),
            rationale=str(value.get("rationale", "")),
        )
        expected = row_count if action == "add_column" else variable_count
        if action in {"add_column", "add_row"} and expected is not None:
            if len(coefficients) != expected:
                raise StageSpecError(
                    f"proposal {proposal.proposal_id!r} has {len(coefficients)} "
                    f"coefficients; expected {expected}"
                )
        return proposal

    @classmethod
    def accept(cls, iteration: int) -> "Proposal":
        return cls(
            proposal_id=f"accept-{iteration:03d}",
            action="accept",
            skill="accept-affine",
            rationale="the affine system is consistent and has no right-kernel freedom",
        )

    def with_rationale(self, rationale: str) -> "Proposal":
        return replace(self, rationale=rationale)

    def to_mapping(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "id": self.proposal_id,
            "action": self.action,
            "skill": self.skill,
        }
        if self.name is not None:
            result["name"] = self.name
        if self.coefficients:
            result["coefficients"] = [fraction_text(value) for value in self.coefficients]
        if self.rhs is not None:
            result["rhs"] = fraction_text(self.rhs)
        if self.rationale:
            result["rationale"] = self.rationale
        return result


@dataclass(frozen=True)
class StageSpec:
    """Canonical affine problem plus a finite catalogue of allowed refinements."""

    stage_id: str
    variables: tuple[str, ...]
    equations: tuple[str, ...]
    matrix: tuple[tuple[Fraction, ...], ...]
    target: tuple[Fraction, ...]
    proposals: tuple[Proposal, ...] = ()
    max_steps: int = 8
    metadata: Mapping[str, Any] = MappingProxyType({})
    schema_version: int = SCHEMA_VERSION

    def __post_init__(self) -> None:
        object.__setattr__(self, "stage_id", _name(self.stage_id, "stage_id"))
        if (
            isinstance(self.schema_version, bool)
            or not isinstance(self.schema_version, int)
            or self.schema_version != SCHEMA_VERSION
        ):
            raise StageSpecError(
                f"unsupported schema_version {self.schema_version!r}; expected {SCHEMA_VERSION}"
            )
        variables = tuple(_name(item, "variable") for item in self.variables)
        equations = tuple(_name(item, "equation") for item in self.equations)
        try:
            matrix = tuple(
                tuple(as_fraction(value) for value in row) for row in self.matrix
            )
            target = tuple(as_fraction(value) for value in self.target)
        except (TypeError, ValueError) as exc:
            raise StageSpecError(f"invalid StageSpec rational data: {exc}") from exc
        if any(not isinstance(item, Proposal) for item in self.proposals):
            raise StageSpecError("proposals must contain Proposal objects")
        proposals = tuple(sorted(self.proposals, key=lambda item: item.proposal_id))
        object.__setattr__(self, "variables", variables)
        object.__setattr__(self, "equations", equations)
        object.__setattr__(self, "matrix", matrix)
        object.__setattr__(self, "target", target)
        object.__setattr__(self, "proposals", proposals)
        if len(set(self.variables)) != len(self.variables):
            raise StageSpecError("variable names must be unique")
        if len(set(self.equations)) != len(self.equations):
            raise StageSpecError("equation names must be unique")
        if len(self.matrix) != len(self.target) or len(self.matrix) != len(self.equations):
            raise StageSpecError("matrix, target, and equation counts must agree")
        if any(len(row) != len(self.variables) for row in self.matrix):
            raise StageSpecError("matrix width must equal the variable count")
        if (
            isinstance(self.max_steps, bool)
            or not isinstance(self.max_steps, int)
            or self.max_steps < 1
        ):
            raise StageSpecError("max_steps must be a positive integer")
        proposal_ids = [proposal.proposal_id for proposal in self.proposals]
        if len(set(proposal_ids)) != len(proposal_ids):
            raise StageSpecError("proposal ids must be unique")
        if not isinstance(self.metadata, Mapping):
            raise StageSpecError("metadata must be a mapping")
        object.__setattr__(self, "metadata", MappingProxyType(dict(self.metadata)))

    @classmethod
    def from_mapping(cls, value: Mapping[str, Any]) -> "StageSpec":
        if not isinstance(value, Mapping):
            raise StageSpecError("StageSpec must be a mapping")
        variables_raw = value.get("variables", ())
        if isinstance(variables_raw, (str, bytes)) or not isinstance(variables_raw, Sequence):
            raise StageSpecError("variables must be a sequence")
        variables = tuple(_name(item, "variable") for item in variables_raw)

        matrix_raw = value.get("matrix", ())
        if isinstance(matrix_raw, (str, bytes)) or not isinstance(matrix_raw, Sequence):
            raise StageSpecError("matrix must be a sequence of rows")
        matrix = tuple(
            _fraction_tuple(row, f"matrix[{index}]")
            for index, row in enumerate(matrix_raw)
        )
        target = _fraction_tuple(value.get("target", ()), "target")

        equations_raw = value.get("equations")
        if equations_raw is None:
            equations = tuple(f"eq{index}" for index in range(len(matrix)))
        else:
            if isinstance(equations_raw, (str, bytes)) or not isinstance(
                equations_raw, Sequence
            ):
                raise StageSpecError("equations must be a sequence")
            equations = tuple(_name(item, "equation") for item in equations_raw)

        proposals_raw = value.get("proposals", ())
        if isinstance(proposals_raw, (str, bytes)) or not isinstance(
            proposals_raw, Sequence
        ):
            raise StageSpecError("proposals must be a sequence")
        proposals = tuple(
            sorted(
                (
                    Proposal.from_mapping(
                        item,
                        row_count=len(matrix),
                        variable_count=len(variables),
                    )
                    for item in proposals_raw
                ),
                key=lambda proposal: proposal.proposal_id,
            )
        )
        max_steps = value.get("max_steps", 8)
        if isinstance(max_steps, bool) or not isinstance(max_steps, int):
            raise StageSpecError("max_steps must be an integer")
        return cls(
            stage_id=_name(value.get("stage_id"), "stage_id"),
            variables=variables,
            equations=equations,
            matrix=matrix,
            target=target,
            proposals=proposals,
            max_steps=max_steps,
            metadata=value.get("metadata", {}),
            schema_version=value.get("schema_version", SCHEMA_VERSION),
        )

    @classmethod
    def load(cls, path: str | Path) -> "StageSpec":
        source = Path(path)
        try:
            value = yaml.safe_load(source.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, yaml.YAMLError) as exc:
            raise StageSpecError(f"cannot load StageSpec {source}: {exc}") from exc
        return cls.from_mapping(value)

    @property
    def spec_hash(self) -> str:
        return canonical_hash(self.to_mapping())

    def to_mapping(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "schema_version": self.schema_version,
            "stage_id": self.stage_id,
            "variables": list(self.variables),
            "equations": list(self.equations),
            "matrix": [
                [fraction_text(value) for value in row]
                for row in self.matrix
            ],
            "target": [fraction_text(value) for value in self.target],
            "proposals": [proposal.to_mapping() for proposal in self.proposals],
            "max_steps": self.max_steps,
        }
        if self.metadata:
            result["metadata"] = dict(self.metadata)
        return result

    def apply(self, proposal: Proposal) -> "StageSpec":
        """Return a new canonical spec after a non-accepting proposal."""

        if proposal.action == "accept":
            return self
        remaining = tuple(
            item for item in self.proposals if item.proposal_id != proposal.proposal_id
        )
        if len(remaining) == len(self.proposals):
            raise StageSpecError(f"proposal {proposal.proposal_id!r} is not in this StageSpec")
        if proposal.action == "add_column":
            assert proposal.name is not None
            if proposal.name in self.variables:
                raise StageSpecError(f"duplicate variable {proposal.name!r}")
            if len(proposal.coefficients) != len(self.matrix):
                raise StageSpecError("new column height must equal equation count")
            adjusted = tuple(
                replace(item, coefficients=item.coefficients + (Fraction(0),))
                if item.action == "add_row"
                else item
                for item in remaining
            )
            return replace(
                self,
                variables=self.variables + (proposal.name,),
                matrix=tuple(
                    row + (coefficient,)
                    for row, coefficient in zip(self.matrix, proposal.coefficients)
                ),
                proposals=adjusted,
            )
        assert proposal.action == "add_row" and proposal.name is not None
        if proposal.name in self.equations:
            raise StageSpecError(f"duplicate equation {proposal.name!r}")
        if len(proposal.coefficients) != len(self.variables):
            raise StageSpecError("new row width must equal variable count")
        assert proposal.rhs is not None
        adjusted = tuple(
            replace(item, coefficients=item.coefficients + (Fraction(0),))
            if item.action == "add_column"
            else item
            for item in remaining
        )
        return replace(
            self,
            equations=self.equations + (proposal.name,),
            matrix=self.matrix + (proposal.coefficients,),
            target=self.target + (proposal.rhs,),
            proposals=adjusted,
        )


@dataclass(frozen=True)
class DiagnosticState:
    """Exact evaluator output consumed by typed skills and stored as evidence."""

    iteration: int
    equation_count: int
    variable_count: int
    rank: int
    augmented_rank: int
    rref: tuple[tuple[Fraction, ...], ...]
    pivots: tuple[int, ...]
    particular: tuple[Fraction, ...] | None
    right_kernel: tuple[tuple[Fraction, ...], ...]
    left_obstructions: tuple[tuple[Fraction, ...], ...]

    def __post_init__(self) -> None:
        integer_fields = {
            "iteration": self.iteration,
            "equation_count": self.equation_count,
            "variable_count": self.variable_count,
            "rank": self.rank,
            "augmented_rank": self.augmented_rank,
        }
        if any(
            isinstance(value, bool) or not isinstance(value, int) or value < 0
            for value in integer_fields.values()
        ):
            raise StageSpecError("diagnostic dimensions and ranks must be non-negative integers")
        if self.rank > min(self.equation_count, self.variable_count):
            raise StageSpecError("rank exceeds the coefficient matrix dimensions")
        if self.augmented_rank < self.rank or self.augmented_rank > self.rank + 1:
            raise StageSpecError("invalid augmented rank")
        object.__setattr__(
            self,
            "rref",
            tuple(tuple(as_fraction(value) for value in row) for row in self.rref),
        )
        object.__setattr__(self, "pivots", tuple(int(value) for value in self.pivots))
        if self.particular is not None:
            object.__setattr__(
                self,
                "particular",
                tuple(as_fraction(value) for value in self.particular),
            )
        object.__setattr__(
            self,
            "right_kernel",
            tuple(
                tuple(as_fraction(value) for value in vector)
                for vector in self.right_kernel
            ),
        )
        object.__setattr__(
            self,
            "left_obstructions",
            tuple(
                tuple(as_fraction(value) for value in vector)
                for vector in self.left_obstructions
            ),
        )
        if any(len(row) != self.variable_count + 1 for row in self.rref):
            raise StageSpecError("diagnostic RREF width is inconsistent")
        if len(self.rref) != self.equation_count:
            raise StageSpecError("diagnostic RREF height is inconsistent")
        if self.particular is not None and len(self.particular) != self.variable_count:
            raise StageSpecError("particular-solution width is inconsistent")
        if any(len(vector) != self.variable_count for vector in self.right_kernel):
            raise StageSpecError("right-kernel vector width is inconsistent")
        if any(len(vector) != self.equation_count for vector in self.left_obstructions):
            raise StageSpecError("left-obstruction vector height is inconsistent")
        if self.consistent != (self.particular is not None):
            raise StageSpecError("particular solution must exist exactly for consistent systems")

    @classmethod
    def from_mapping(cls, value: Mapping[str, Any]) -> "DiagnosticState":
        if not isinstance(value, Mapping):
            raise StageSpecError("DiagnosticState must be a mapping")
        particular = value.get("particular")
        return cls(
            iteration=value.get("iteration"),
            equation_count=value.get("equation_count"),
            variable_count=value.get("variable_count"),
            rank=value.get("rank"),
            augmented_rank=value.get("augmented_rank"),
            rref=tuple(tuple(row) for row in value.get("rref", ())),
            pivots=tuple(value.get("pivots", ())),
            particular=None if particular is None else tuple(particular),
            right_kernel=tuple(tuple(row) for row in value.get("right_kernel", ())),
            left_obstructions=tuple(
                tuple(row) for row in value.get("left_obstructions", ())
            ),
        )

    @property
    def consistent(self) -> bool:
        return self.rank == self.augmented_rank

    @property
    def left_obstruction(self) -> tuple[Fraction, ...] | None:
        return self.left_obstructions[0] if self.left_obstructions else None

    @property
    def status(self) -> str:
        if not self.consistent:
            return "left-obstructed"
        if self.right_kernel:
            return "right-underdetermined"
        return "affine-accepted"

    def to_mapping(self) -> dict[str, Any]:
        vector = lambda values: [fraction_text(value) for value in values]
        return {
            "iteration": self.iteration,
            "equation_count": self.equation_count,
            "variable_count": self.variable_count,
            "rank": self.rank,
            "augmented_rank": self.augmented_rank,
            "consistent": self.consistent,
            "status": self.status,
            "rref": [vector(row) for row in self.rref],
            "pivots": list(self.pivots),
            "particular": None if self.particular is None else vector(self.particular),
            "right_kernel": [vector(row) for row in self.right_kernel],
            "left_obstructions": [vector(row) for row in self.left_obstructions],
        }


__all__ = [
    "ACTION_TO_SKILL",
    "DiagnosticState",
    "Proposal",
    "SCHEMA_VERSION",
    "StageSpec",
    "StageSpecError",
]
