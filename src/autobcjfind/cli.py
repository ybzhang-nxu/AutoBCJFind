"""Command-line interface for the public exact-refinement harness."""

from __future__ import annotations

import argparse
import json
import platform
import sys
from pathlib import Path
from typing import Any, Sequence

import yaml

from .artifacts import ArtifactStore
from .demos import DEMO_SPECS
from .exact import analyze_affine
from .harness import HarnessResult, IterativeHarness
from .models import StageSpec
from .research import (
    CompiledProblem,
    ResearchHarness,
    ResearchStageSpec,
    ScientificCharter,
)
from .skills import skill_catalog


def _print(value: Any) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True))


def _result_summary(result: HarnessResult) -> dict[str, Any]:
    return {
        "status": result.status,
        "stage_id": result.final_spec.stage_id,
        "iterations": len(result.steps),
        "actions": [step.proposal.action for step in result.steps],
        "solution": result.final_state.to_mapping()["particular"],
        "final_spec_hash": result.final_spec_hash,
        "artifact_hash": result.artifact_hash,
    }


def _doctor(_: argparse.Namespace) -> int:
    probe = analyze_affine([[1]], [1])
    status = "ok" if probe.particular is not None else "error"
    _print(
        {
            "status": status,
            "python": platform.python_version(),
            "pyyaml": getattr(yaml, "__version__", "unknown"),
            "exact_backend": "fractions.Fraction",
        }
    )
    return 0 if status == "ok" else 1


def _list_skills(_: argparse.Namespace) -> int:
    _print({"skills": [item.to_mapping() for item in skill_catalog()]})
    return 0


def _run(args: argparse.Namespace) -> int:
    spec = StageSpec.load(args.spec)
    result = IterativeHarness(ArtifactStore(args.artifacts)).run(
        spec, max_steps=args.max_steps
    )
    _print(_result_summary(result))
    return 0


def _demo(args: argparse.Namespace) -> int:
    names = sorted(DEMO_SPECS) if args.case == "all" else [args.case]
    results = []
    for name in names:
        spec = StageSpec.from_mapping(DEMO_SPECS[name])
        result = IterativeHarness(ArtifactStore(Path(args.artifacts) / name)).run(spec)
        results.append(_result_summary(result))
    _print({"demos": results})
    return 0


def _evaluate_research(args: argparse.Namespace) -> int:
    charter = ScientificCharter.load(args.charter)
    spec = ResearchStageSpec.load(args.spec)
    problem = CompiledProblem.load(args.problem)
    result = ResearchHarness(args.artifacts).run(charter, spec, problem)
    summary = result.to_mapping()
    if result.artifact_path is not None:
        summary["artifact_path"] = str(result.artifact_path)
    _print(summary)
    return 0 if result.accepted else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="autobcjfind",
        description="Exact constraint diagnostics and typed structural refinement",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    doctor = commands.add_parser("doctor", help="check the public exact runtime")
    doctor.set_defaults(handler=_doctor)

    listing = commands.add_parser("list-skills", help="show deterministic typed skills")
    listing.set_defaults(handler=_list_skills)

    demo = commands.add_parser("demo", help="run one or both built-in refinement demos")
    demo.add_argument(
        "case", nargs="?", choices=("all", *sorted(DEMO_SPECS)), default="all"
    )
    demo.add_argument("--artifacts", default="artifacts/public-demo")
    demo.set_defaults(handler=_demo)

    run = commands.add_parser("run", help="run a YAML StageSpec")
    run.add_argument("spec", type=Path)
    run.add_argument("--artifacts", default="artifacts/public-run")
    run.add_argument("--max-steps", type=int)
    run.set_defaults(handler=_run)

    research = commands.add_parser(
        "evaluate-research",
        help="evaluate a hash-bound ScientificCharter, ResearchStageSpec, and (A,b;S;T)",
    )
    research.add_argument("charter", type=Path)
    research.add_argument("spec", type=Path)
    research.add_argument("problem", type=Path)
    research.add_argument("--artifacts", default="artifacts/research-run")
    research.set_defaults(handler=_evaluate_research)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.handler(args))
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"autobcjfind: {exc}", file=sys.stderr)
        return 2


__all__ = ["build_parser", "main"]
