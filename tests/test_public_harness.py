from __future__ import annotations

import json
from fractions import Fraction
from pathlib import Path

import pytest

from autobcjfind import ArtifactError, ArtifactStore, IterativeHarness, StageSpec
from autobcjfind.cli import main


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def test_left_obstruction_adds_column_and_closes(tmp_path: Path) -> None:
    spec = StageSpec.load(EXAMPLES / "stagespec_left_obstruction.yaml")
    result = IterativeHarness(ArtifactStore(tmp_path / "artifacts")).run(spec)

    assert result.status == "accepted"
    assert [step.diagnostic.status for step in result.steps] == [
        "left-obstructed",
        "affine-accepted",
    ]
    assert [step.proposal.action for step in result.steps] == ["add_column", "accept"]
    obstruction = result.steps[0].diagnostic.left_obstruction
    assert obstruction is not None
    assert tuple(
        sum(obstruction[row] * spec.matrix[row][column] for row in range(2))
        for column in range(1)
    ) == (Fraction(0),)
    assert sum(obstruction[row] * spec.target[row] for row in range(2)) == 1
    assert result.final_spec.variables == ("x", "slack")
    assert result.solution == (Fraction(0), Fraction(1))


def test_right_kernel_adds_row_and_closes(tmp_path: Path) -> None:
    spec = StageSpec.load(EXAMPLES / "stagespec_right_kernel.yaml")
    result = IterativeHarness(ArtifactStore(tmp_path / "artifacts")).run(spec)

    assert [step.diagnostic.status for step in result.steps] == [
        "right-underdetermined",
        "affine-accepted",
    ]
    assert [step.proposal.action for step in result.steps] == ["add_row", "accept"]
    assert result.steps[0].diagnostic.right_kernel == ((Fraction(0), Fraction(1)),)
    assert result.final_spec.equations == ("c0", "normalization")
    assert result.solution == (Fraction(1), Fraction(2))


def test_hashes_are_deterministic_and_artifacts_detect_tampering(tmp_path: Path) -> None:
    spec = StageSpec.load(EXAMPLES / "stagespec_left_obstruction.yaml")
    first_store = ArtifactStore(tmp_path / "first")
    second_store = ArtifactStore(tmp_path / "second")
    first = IterativeHarness(first_store).run(spec)
    second = IterativeHarness(second_store).run(spec)

    assert first.artifact_hash == second.artifact_hash
    assert first.final_spec_hash == second.final_spec_hash
    assert [step.proposal_artifact.content_hash for step in first.steps] == [
        step.proposal_artifact.content_hash for step in second.steps
    ]
    assert first_store.get(first.artifact.kind, first.artifact_hash)["payload"][
        "status"
    ] == "accepted"

    envelope = json.loads(first.artifact.path.read_text(encoding="utf-8"))
    envelope["payload"]["status"] = "tampered"
    first.artifact.path.write_text(json.dumps(envelope), encoding="utf-8")
    with pytest.raises(ArtifactError, match="hash mismatch"):
        first_store.get(first.artifact.kind, first.artifact_hash)


def test_cli_doctor_skills_demo_and_run(tmp_path: Path, capsys) -> None:
    assert main(["doctor"]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "ok"

    assert main(["list-skills"]) == 0
    skills = json.loads(capsys.readouterr().out)["skills"]
    assert [item["name"] for item in skills] == [
        "obstruction-column",
        "kernel-row",
        "accept-affine",
    ]

    assert main(["demo", "all", "--artifacts", str(tmp_path / "demo")]) == 0
    demos = json.loads(capsys.readouterr().out)["demos"]
    assert {item["status"] for item in demos} == {"accepted"}

    assert main(
        [
            "run",
            str(EXAMPLES / "stagespec_right_kernel.yaml"),
            "--artifacts",
            str(tmp_path / "run"),
        ]
    ) == 0
    assert json.loads(capsys.readouterr().out)["actions"] == ["add_row", "accept"]
