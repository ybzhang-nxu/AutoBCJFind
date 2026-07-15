"""A deliberately small rule-based agent over typed exact diagnostics."""

from __future__ import annotations

from collections.abc import Sequence

from .models import DiagnosticState, Proposal, StageSpec
from .skills import DEFAULT_SKILLS, TypedSkill


class AgentBlockedError(RuntimeError):
    """Raised when diagnostics are actionable but no allowed proposal matches."""


class RuleBasedAgent:
    """Choose the first applicable typed skill in a fixed public order."""

    def __init__(self, skills: Sequence[TypedSkill] = DEFAULT_SKILLS) -> None:
        self.skills = tuple(skills)
        names = [skill.description.name for skill in self.skills]
        if len(set(names)) != len(names):
            raise ValueError("agent skill names must be unique")

    def decide(self, spec: StageSpec, state: DiagnosticState) -> Proposal:
        for skill in self.skills:
            proposal = skill.propose(spec, state)
            if proposal is not None:
                return proposal
        raise AgentBlockedError(
            f"no typed proposal can handle diagnostic state {state.status!r}"
        )


__all__ = ["AgentBlockedError", "RuleBasedAgent"]
