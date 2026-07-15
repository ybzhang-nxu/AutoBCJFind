"""Typed structural skills for exact affine-system refinement."""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import ClassVar

from .models import DiagnosticState, Proposal, StageSpec


def _dot(left: tuple[Fraction, ...], right: tuple[Fraction, ...]) -> Fraction:
    return sum((a * b for a, b in zip(left, right)), Fraction(0))


@dataclass(frozen=True)
class SkillDescription:
    name: str
    trigger: str
    effect: str

    def to_mapping(self) -> dict[str, str]:
        return {"name": self.name, "trigger": self.trigger, "effect": self.effect}


class TypedSkill:
    """Base interface implemented by deterministic, auditable skills."""

    description: ClassVar[SkillDescription]

    def propose(self, spec: StageSpec, state: DiagnosticState) -> Proposal | None:
        raise NotImplementedError


class ObstructionColumnSkill(TypedSkill):
    description = SkillDescription(
        name="obstruction-column",
        trigger="rank(A) < rank([A|b])",
        effect="add a column with nonzero pairing against a left obstruction",
    )

    def propose(self, spec: StageSpec, state: DiagnosticState) -> Proposal | None:
        if state.consistent:
            return None
        for proposal in spec.proposals:
            if proposal.action != "add_column":
                continue
            pairings = tuple(
                _dot(obstruction, proposal.coefficients)
                for obstruction in state.left_obstructions
            )
            if any(pairings):
                return proposal.with_rationale(
                    "candidate column couples to a normalized left obstruction"
                )
        return None


class KernelRowSkill(TypedSkill):
    description = SkillDescription(
        name="kernel-row",
        trigger="rank(A) = rank([A|b]) < number of variables",
        effect="add a compatible row that removes at least one right-kernel direction",
    )

    def propose(self, spec: StageSpec, state: DiagnosticState) -> Proposal | None:
        if not state.consistent or not state.right_kernel:
            return None
        for proposal in spec.proposals:
            if proposal.action != "add_row":
                continue
            if any(_dot(proposal.coefficients, vector) for vector in state.right_kernel):
                return proposal.with_rationale(
                    "candidate row has nonzero action on the current right kernel"
                )
        return None


class AcceptAffineSkill(TypedSkill):
    description = SkillDescription(
        name="accept-affine",
        trigger="rank(A) = rank([A|b]) = number of variables",
        effect="accept the unique exact affine representative",
    )

    def propose(self, spec: StageSpec, state: DiagnosticState) -> Proposal | None:
        del spec
        if state.consistent and not state.right_kernel:
            return Proposal.accept(state.iteration)
        return None


DEFAULT_SKILLS: tuple[TypedSkill, ...] = (
    ObstructionColumnSkill(),
    KernelRowSkill(),
    AcceptAffineSkill(),
)


def skill_catalog() -> tuple[SkillDescription, ...]:
    return tuple(skill.description for skill in DEFAULT_SKILLS)


__all__ = [
    "AcceptAffineSkill",
    "DEFAULT_SKILLS",
    "KernelRowSkill",
    "ObstructionColumnSkill",
    "SkillDescription",
    "TypedSkill",
    "skill_catalog",
]
