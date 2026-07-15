"""Iterative exact evaluator-agent-skill harness with replayable artifacts."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .agent import RuleBasedAgent
from .artifacts import ArtifactRef, ArtifactStore
from .exact import evaluate
from .models import DiagnosticState, Proposal, StageSpec


@dataclass(frozen=True)
class HarnessStep:
    iteration: int
    diagnostic: DiagnosticState
    proposal: Proposal
    spec_artifact: ArtifactRef
    diagnostic_artifact: ArtifactRef
    proposal_artifact: ArtifactRef

    def to_mapping(self) -> dict[str, Any]:
        return {
            "iteration": self.iteration,
            "diagnostic": self.diagnostic.to_mapping(),
            "proposal": self.proposal.to_mapping(),
            "artifacts": {
                "spec": self.spec_artifact.to_mapping(),
                "diagnostic": self.diagnostic_artifact.to_mapping(),
                "proposal": self.proposal_artifact.to_mapping(),
            },
        }


@dataclass(frozen=True)
class HarnessResult:
    status: str
    initial_spec_hash: str
    final_spec_hash: str
    final_spec: StageSpec
    final_state: DiagnosticState
    steps: tuple[HarnessStep, ...]
    artifact: ArtifactRef

    @property
    def solution(self):
        return self.final_state.particular

    @property
    def artifact_hash(self) -> str:
        return self.artifact.content_hash

    def to_mapping(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "initial_spec_hash": self.initial_spec_hash,
            "final_spec_hash": self.final_spec_hash,
            "final_state": self.final_state.to_mapping(),
            "steps": [step.to_mapping() for step in self.steps],
        }


class IterativeHarness:
    """Run exact diagnostics and typed proposals until affine acceptance."""

    def __init__(
        self,
        store: ArtifactStore,
        *,
        agent: RuleBasedAgent | None = None,
    ) -> None:
        self.store = store
        self.agent = agent or RuleBasedAgent()

    def run(self, spec: StageSpec, *, max_steps: int | None = None) -> HarnessResult:
        limit = spec.max_steps if max_steps is None else max_steps
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("max_steps must be a positive integer")
        initial_hash = spec.spec_hash
        current = spec
        spec_ref = self.store.put("stage-spec", current.to_mapping())
        steps: list[HarnessStep] = []

        for iteration in range(limit):
            state = evaluate(current, iteration=iteration)
            diagnostic_ref = self.store.put(
                "diagnostic-state",
                state.to_mapping(),
                parents=(spec_ref.content_hash,),
            )
            proposal = self.agent.decide(current, state)
            proposal_ref = self.store.put(
                "proposal",
                proposal.to_mapping(),
                parents=(diagnostic_ref.content_hash,),
            )
            steps.append(
                HarnessStep(
                    iteration,
                    state,
                    proposal,
                    spec_ref,
                    diagnostic_ref,
                    proposal_ref,
                )
            )
            if proposal.action == "accept":
                payload = {
                    "status": "accepted",
                    "initial_spec_hash": initial_hash,
                    "final_spec_hash": current.spec_hash,
                    "final_state": state.to_mapping(),
                    "step_count": len(steps),
                    "step_proposals": [
                        step.proposal_artifact.content_hash for step in steps
                    ],
                }
                run_ref = self.store.put(
                    "harness-run",
                    payload,
                    parents=(proposal_ref.content_hash, spec_ref.content_hash),
                )
                return HarnessResult(
                    "accepted",
                    initial_hash,
                    current.spec_hash,
                    current,
                    state,
                    tuple(steps),
                    run_ref,
                )
            current = current.apply(proposal)
            spec_ref = self.store.put(
                "stage-spec",
                current.to_mapping(),
                parents=(proposal_ref.content_hash,),
            )
        raise RuntimeError(f"harness did not reach acceptance in {limit} steps")


__all__ = ["HarnessResult", "HarnessStep", "IterativeHarness"]
