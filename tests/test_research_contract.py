from __future__ import annotations

import copy
import json
from dataclasses import replace
from fractions import Fraction
from pathlib import Path

import pytest

from autobcjfind import (
    CompiledProblem,
    ResearchArtifactEnvelope,
    ResearchHarness,
    ResearchStageSpec,
    ScientificCharter,
    StageSpecError,
    evaluate_research_stage,
    quotient_aware_accept,
)
from autobcjfind.cli import main


ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"


def load_contract() -> tuple[ScientificCharter, ResearchStageSpec, CompiledProblem]:
    charter = ScientificCharter.load(EXAMPLES / "scientific_charter_quotient_demo.yaml")
    stage = ResearchStageSpec.load(EXAMPLES / "research_stagespec_quotient_demo.yaml")
    problem = CompiledProblem.load(EXAMPLES / "compiled_problem_quotient_demo.yaml")
    return charter, stage, problem


def test_charter_stage_and_compiled_problem_are_hash_bound() -> None:
    charter, stage, problem = load_contract()

    stage.validate_charter(charter)
    assert stage.charter_hash == charter.charter_hash
    assert problem.stage_spec_hash == stage.spec_hash
    assert ScientificCharter.from_mapping(charter.to_mapping()).charter_hash == charter.charter_hash
    assert ResearchStageSpec.from_mapping(stage.to_mapping()).spec_hash == stage.spec_hash
    assert CompiledProblem.from_mapping(problem.to_mapping()).problem_hash == problem.problem_hash
    assert replace(charter).charter_hash == charter.charter_hash
    assert replace(stage).spec_hash == stage.spec_hash
    assert replace(problem).problem_hash == problem.problem_hash
    with pytest.raises(TypeError):
        charter.allowed_conventions["coordinate_order"][0] = "changed"

    with pytest.raises(StageSpecError, match="stage_spec_hash does not match"):
        evaluate_research_stage(replace(stage, stage_id="changed-stage"), problem)

    misspelled = stage.to_mapping()
    misspelled["compiler"] = misspelled.pop("compiler_id")
    with pytest.raises(StageSpecError, match="unknown fields: compiler"):
        ResearchStageSpec.from_mapping(misspelled)

    invalid_version = charter.to_mapping()
    invalid_version["schema_version"] = True
    with pytest.raises(StageSpecError, match="schema version"):
        ScientificCharter.from_mapping(invalid_version)

    mismatched_problem = replace(problem, variables=("wrong", "coordinates"))
    with pytest.raises(StageSpecError, match="variables/active_basis"):
        evaluate_research_stage(stage, mismatched_problem)

    with pytest.raises(StageSpecError, match="must be 'Q'"):
        replace(stage, coefficient_field="GF(2)")
    with pytest.raises(StageSpecError, match="prime unsigned"):
        replace(stage, primes=(4,))

    reversed_basis = replace(stage, active_basis=tuple(reversed(stage.active_basis)))
    with pytest.raises(StageSpecError, match="active_basis"):
        reversed_basis.validate_charter(charter)

    unlisted_cut = replace(stage, cut_schedule=("unlisted-cut",))
    with pytest.raises(StageSpecError, match="cut_schedule"):
        unlisted_cut.validate_charter(charter)

    stricter_charter = replace(
        charter,
        required_completion_checks=charter.required_completion_checks + ("replay-twice",),
    )
    underchecked_stage = replace(stage, charter_hash=stricter_charter.charter_hash)
    with pytest.raises(StageSpecError, match="completion_checks"):
        underchecked_stage.validate_charter(stricter_charter)


def test_nonzero_right_kernel_is_accepted_when_s_and_t_annihilate_it() -> None:
    charter, stage, problem = load_contract()
    state = evaluate_research_stage(stage, problem)

    assert state.affine.rank == 1
    assert state.left_kernel == ()
    assert state.left_kernel_target_pairings == ()
    assert state.affine.right_kernel == ((Fraction(0), Fraction(1)),)
    assert state.used_particular_residual == (Fraction(0),)
    assert state.used_kernel_residuals == ((Fraction(0),),)
    assert state.quotient_kernel_images == ((Fraction(0),),)
    assert state.test_particular_residual == (Fraction(0),)
    assert state.test_kernel_residuals == ((Fraction(0),),)
    assert state.status == "quotient-accepted"
    assert quotient_aware_accept(
        state, charter=charter, spec=stage, problem=problem
    )
    assert type(state).from_mapping(state.to_mapping()) == state
    assert state.to_mapping()["completion_results"] == {
        "consistent": True,
        "kernel-classified": True,
        "independent-tests": True,
    }

    redundant_stage = replace(stage, cut_schedule=("defining-cut", "redundant-cut"))
    redundant_problem = replace(
        problem,
        stage_spec_hash=redundant_stage.spec_hash,
        equations=redundant_stage.cut_schedule,
        matrix=((Fraction(1), Fraction(0)), (Fraction(2), Fraction(0))),
        target=(Fraction(1), Fraction(2)),
    )
    redundant_state = evaluate_research_stage(redundant_stage, redundant_problem)
    assert redundant_state.left_kernel == ((Fraction(-2), Fraction(1)),)
    assert redundant_state.left_kernel_target_pairings == (Fraction(0),)
    assert redundant_state.accepted

    inconsistent_problem = replace(
        problem,
        matrix=((Fraction(0), Fraction(0)),),
        target=(Fraction(1),),
    )
    inconsistent_state = evaluate_research_stage(stage, inconsistent_problem)
    assert inconsistent_state.left_kernel == ((Fraction(1),),)
    assert inconsistent_state.left_kernel_target_pairings == (Fraction(1),)
    assert inconsistent_state.status == "left-obstructed"
    assert not inconsistent_state.accepted


def test_quotient_and_independent_tests_fail_closed() -> None:
    charter, stage, problem = load_contract()

    quotient_open = replace(
        problem,
        quotient_rows=("gauge-coordinate",),
        quotient_matrix=((Fraction(0), Fraction(1)),),
    )
    quotient_state = evaluate_research_stage(stage, quotient_open)
    assert quotient_state.status == "quotient-open"
    assert not quotient_aware_accept(
        quotient_state, charter=charter, spec=stage, problem=quotient_open
    )

    forged_quotient_state = replace(
        quotient_state, quotient_kernel_images=((Fraction(0),),)
    )
    assert forged_quotient_state.accepted
    assert not quotient_aware_accept(
        forged_quotient_state,
        charter=charter,
        spec=stage,
        problem=quotient_open,
    )

    heldout_sees_kernel = replace(
        problem,
        test_matrix=((Fraction(0), Fraction(1)),),
        test_target=(Fraction(0),),
    )
    validation_state = evaluate_research_stage(stage, heldout_sees_kernel)
    assert validation_state.quotient_closed
    assert validation_state.status == "validation-failed"
    assert not quotient_aware_accept(
        validation_state,
        charter=charter,
        spec=stage,
        problem=heldout_sees_kernel,
    )

    unchartered_stage = replace(stage, cut_schedule=("not-chartered-cut",))
    unchartered_problem = replace(
        problem,
        stage_spec_hash=unchartered_stage.spec_hash,
        equations=unchartered_stage.cut_schedule,
    )
    unchartered_state = evaluate_research_stage(
        unchartered_stage, unchartered_problem
    )
    with pytest.raises(StageSpecError, match="cut_schedule"):
        quotient_aware_accept(
            unchartered_state,
            charter=charter,
            spec=unchartered_stage,
            problem=unchartered_problem,
        )


def test_research_stage_requires_all_three_completion_checks() -> None:
    _, stage, problem = load_contract()
    with pytest.raises(StageSpecError, match="missing required checks"):
        replace(stage, completion_checks=("consistent", "kernel-classified"))

    state = evaluate_research_stage(stage, problem)
    with pytest.raises(StageSpecError, match="omit core checks"):
        replace(state, requested_completion_checks=("consistent",))

    bad_used_residual = replace(
        state, used_particular_residual=(Fraction(1),)
    )
    assert bad_used_residual.status == "affine-evidence-failed"
    assert not bad_used_residual.accepted

    boolean_as_integer = state.to_mapping()
    boolean_as_integer["accepted"] = 1
    with pytest.raises(StageSpecError, match="noncanonical"):
        type(state).from_mapping(boolean_as_integer)

    incomplete_affine = replace(state.affine, right_kernel=())
    with pytest.raises(StageSpecError, match="complete canonical kernel"):
        replace(
            state,
            affine=incomplete_affine,
            used_kernel_residuals=(),
            quotient_kernel_images=(),
            test_kernel_residuals=(),
        )

    inconsistent_rref = replace(
        state.affine,
        rref=((Fraction(1), Fraction(0), Fraction(999)),),
    )
    with pytest.raises(StageSpecError, match="particular solution"):
        replace(state, affine=inconsistent_rref)


def test_paper_level_artifact_envelope_binds_provenance(tmp_path: Path) -> None:
    _, stage, problem = load_contract()
    state = evaluate_research_stage(stage, problem)
    envelope = ResearchArtifactEnvelope(
        artifact_type="research-diagnostic",
        stage_spec_hash=stage.spec_hash,
        skill_id="exact-evaluator.v1",
        upstream_hashes=(problem.problem_hash,),
        diagnostic_payload=state.to_mapping(),
    )

    destination = envelope.write(tmp_path)
    restored = ResearchArtifactEnvelope.from_mapping(
        json.loads(destination.read_text(encoding="utf-8"))
    )
    assert restored.content_hash == envelope.content_hash
    assert replace(envelope).content_hash == envelope.content_hash
    assert type(state).from_mapping(restored.diagnostic_payload) == state

    tampered = copy.deepcopy(envelope.to_mapping())
    tampered["diagnostic_payload"]["accepted"] = False
    with pytest.raises(StageSpecError, match="content_hash mismatch"):
        ResearchArtifactEnvelope.from_mapping(tampered)

    noncanonical = copy.deepcopy(envelope.to_mapping())
    noncanonical["upstream_hashes"] *= 2
    with pytest.raises(StageSpecError, match="sorted unique"):
        ResearchArtifactEnvelope.from_mapping(noncanonical)

    with pytest.raises(StageSpecError, match="stage_spec_hash does not match"):
        ResearchArtifactEnvelope(
            artifact_type="research-diagnostic",
            stage_spec_hash="0" * 64,
            skill_id="exact-evaluator.v1",
            upstream_hashes=(problem.problem_hash,),
            diagnostic_payload=state.to_mapping(),
        )

    with pytest.raises(StageSpecError, match="must be an upstream hash"):
        ResearchArtifactEnvelope(
            artifact_type="research-diagnostic",
            stage_spec_hash=stage.spec_hash,
            skill_id="exact-evaluator.v1",
            upstream_hashes=("0" * 64,),
            diagnostic_payload=state.to_mapping(),
        )


def test_research_harness_and_cli_accept_a_classified_kernel(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    charter, stage, problem = load_contract()
    result = ResearchHarness(tmp_path / "api").run(charter, stage, problem)
    repeated = ResearchHarness(tmp_path / "api-repeat").run(charter, stage, problem)
    assert result.status == "quotient-accepted"
    assert result.accepted
    assert repeated.artifact.content_hash == result.artifact.content_hash
    assert result.artifact_path is not None and result.artifact_path.is_file()

    assert main(
        [
            "evaluate-research",
            str(EXAMPLES / "scientific_charter_quotient_demo.yaml"),
            str(EXAMPLES / "research_stagespec_quotient_demo.yaml"),
            str(EXAMPLES / "compiled_problem_quotient_demo.yaml"),
            "--artifacts",
            str(tmp_path / "cli"),
        ]
    ) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "quotient-accepted"
    assert payload["accepted"] is True


def test_research_json_schemas_validate_models_and_examples() -> None:
    jsonschema = pytest.importorskip("jsonschema")
    expected = {
        "scientific-charter.schema.json",
        "research-stagespec.schema.json",
        "compiled-problem.schema.json",
        "research-diagnostic-state.schema.json",
        "research-artifact-envelope.schema.json",
    }
    schemas = {}
    for name in expected | {"diagnostic-state.schema.json"}:
        payload = json.loads((ROOT / "schemas" / name).read_text(encoding="utf-8"))
        assert payload["$id"] == name
        assert payload["$schema"].endswith("2020-12/schema")
        jsonschema.Draft202012Validator.check_schema(payload)
        schemas[name] = payload

    charter, stage, problem = load_contract()
    state = evaluate_research_stage(stage, problem)
    envelope = ResearchArtifactEnvelope(
        artifact_type="research-diagnostic",
        stage_spec_hash=stage.spec_hash,
        skill_id="exact-evaluator.v1",
        upstream_hashes=(charter.charter_hash, problem.problem_hash),
        diagnostic_payload=state.to_mapping(),
    )
    instances = {
        "scientific-charter.schema.json": charter.to_mapping(),
        "research-stagespec.schema.json": stage.to_mapping(),
        "compiled-problem.schema.json": problem.to_mapping(),
    }
    for name, instance in instances.items():
        jsonschema.Draft202012Validator(schemas[name]).validate(instance)

    diagnostic_schema = copy.deepcopy(schemas["research-diagnostic-state.schema.json"])
    diagnostic_schema["properties"]["affine"] = schemas["diagnostic-state.schema.json"]
    jsonschema.Draft202012Validator(diagnostic_schema).validate(state.to_mapping())

    artifact_schema = copy.deepcopy(schemas["research-artifact-envelope.schema.json"])
    artifact_schema["allOf"][0]["then"]["properties"]["diagnostic_payload"] = (
        diagnostic_schema
    )
    jsonschema.Draft202012Validator(artifact_schema).validate(envelope.to_mapping())
