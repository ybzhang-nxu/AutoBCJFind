"""Public exact-constraint harness for AutobcjFind."""

from .agent import AgentBlockedError, RuleBasedAgent
from .artifacts import ArtifactError, ArtifactRef, ArtifactStore
from .exact import RREFResult, analyze_affine, evaluate, rref
from .harness import HarnessResult, HarnessStep, IterativeHarness
from .models import DiagnosticState, Proposal, StageSpec, StageSpecError
from .research import (
    CompiledProblem,
    ResearchArtifactEnvelope,
    ResearchDiagnosticState,
    ResearchHarness,
    ResearchHarnessResult,
    ResearchStageSpec,
    ScientificCharter,
    evaluate_research_stage,
    quotient_aware_accept,
)
from .skills import (
    AcceptAffineSkill,
    KernelRowSkill,
    ObstructionColumnSkill,
    SkillDescription,
    TypedSkill,
    skill_catalog,
)

__version__ = "0.1.0"

__all__ = [
    "AcceptAffineSkill",
    "AgentBlockedError",
    "ArtifactError",
    "ArtifactRef",
    "ArtifactStore",
    "CompiledProblem",
    "DiagnosticState",
    "HarnessResult",
    "HarnessStep",
    "IterativeHarness",
    "KernelRowSkill",
    "ObstructionColumnSkill",
    "Proposal",
    "ResearchArtifactEnvelope",
    "ResearchDiagnosticState",
    "ResearchHarness",
    "ResearchHarnessResult",
    "ResearchStageSpec",
    "RREFResult",
    "RuleBasedAgent",
    "SkillDescription",
    "StageSpec",
    "StageSpecError",
    "ScientificCharter",
    "TypedSkill",
    "analyze_affine",
    "evaluate",
    "evaluate_research_stage",
    "quotient_aware_accept",
    "rref",
    "skill_catalog",
]
