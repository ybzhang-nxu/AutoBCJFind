"""Finite physical-helicity profile matrix for the Stage-A 350-row negative control.

The profile selection is an independently frozen input.  This module never
chooses a replacement prime, seed, parity sheet, or helicity after seeing a
profile or scalar map.  It scans the complete descriptor dictionary once and
each direction support once per build, evaluates two primes simultaneously,
and packs the eight helicity/sheet lanes at each prime into carry-free integer
lanes during polynomial expansion.

The result is finite-profile evidence only.  Even a clean 16-profile matrix is
not promoted to an unconditional generic tensor theorem.
"""

from __future__ import annotations

import ast
from concurrent.futures import FIRST_EXCEPTION, ProcessPoolExecutor, wait
from dataclasses import dataclass
from hashlib import sha256
import json
from math import gcd
import multiprocessing
import os
from pathlib import Path
import sys
import tempfile
from typing import Any, Iterable, Mapping, Sequence

import yaml

from .artifact_dag import (
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    read_artifact,
    verify_artifact,
)
from . import helicity_kinematics as helicity
from . import stage_s_4d_scalarization_inventory as stage_s
from . import stage_s_all207_direct_scalar_map_batch as stage_a
from .stage04i.finite_field import FFOps


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = (
    ROOT / "specs/stage_s_all207_physical_helicity_profile_matrix_5pt.yaml"
)
DEFAULT_SELECTION_PATH = (
    ROOT / "specs/stage_s_all207_physical_helicity_profile_selection_5pt.yaml"
)
DEFAULT_ARTIFACT_ROOT = Path(
    "artifacts/stage-s-all207-physical-helicity-profile-matrix"
)
DEFAULT_STAGE_A_ARTIFACT_ROOT = stage_a.DEFAULT_ARTIFACT_ROOT

STAGE_ID = "5pt-stage-s-all207-physical-helicity-profile-matrix-v1"
STATUS = "S_ALL207_PHYSICAL_HELICITY_PROFILE_MATRIX_FINITE_EVIDENCE"
PROFILE_TYPE = "StageSPhysicalHelicityProfile"
STRUCTURE_TYPE = "StageSAll207PhysicalHelicityDescriptorStructure"
PROFILE_MAPS_TYPE = "StageSAll207PhysicalHelicityProfileMaps"
MATRIX_TYPE = "StageSAll207PhysicalHelicityProfileMatrix"
CLEAN_REPLAY_TYPE = "StageSAll207PhysicalHelicityProfileMatrixCleanReplay"
BLOCKER_TYPE = "StageSAll207PhysicalHelicityProfileMatrixBlocker"

SELECTION_RAW_SHA256 = (
    "fe58315bcf0c27e2c83336f16e8dbb2a16db73951a62f2d2ca8534f374e34e61"
)
SELECTION_CANONICAL_SHA256 = (
    "77492f1baa8c6893e4a861a41fa1f0834c88ff113780c5aee280b18a61592f01"
)
STAGE_A_SPEC_SHA256 = (
    "e822cb1df4a77d2f1b92fc6c3f32234724b069cc6de1d292d7e6511f90dfa7b8"
)
STAGE_A_DESCRIPTOR_SHA256 = (
    "838ac60580dae20ca7d6b07acd64f5ba6d5782eccdec00a8b0955a46e698bd68"
)
STAGE_A_BATCH_SHA256 = (
    "426c494327a7598c559aa880cf06d538fea0e760e3fb9d74572bd6e1c645c49f"
)
STAGE_A_CLEAN_SHA256 = (
    "a54d860e68041e8e4998edf3659d45c51a8a7fd5e52dea88bc7a7854ff05dd95"
)

STRICT_ENVELOPE_KEYS = {
    "schema_version",
    "artifact_type",
    "spec_hash",
    "payload",
    "upstream_hashes",
    "content_hash",
}
Exponent = tuple[int, int, int, int, int]
Polynomial = tuple[tuple[Exponent, int], ...]
PackedPolynomial = tuple[tuple[Exponent, int], ...]


class StageSAll207PhysicalHelicityProfileMatrixError(ValueError):
    """A frozen selection, lineage, packed map, or claim boundary changed."""


class _ScientificBlocker(Exception):
    def __init__(self, reason_code: str, evidence: Mapping[str, Any]):
        super().__init__(reason_code)
        self.reason_code = reason_code
        self.evidence = dict(evidence)

    def __reduce__(self) -> Any:
        return (type(self), (self.reason_code, self.evidence))


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise StageSAll207PhysicalHelicityProfileMatrixError(
            f"{label} must be an object"
        )
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise StageSAll207PhysicalHelicityProfileMatrixError(
            f"{label} must be an array"
        )
    return value


def _require_hash(value: Any, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or value != value.lower()
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise StageSAll207PhysicalHelicityProfileMatrixError(
            f"{label} is not a SHA-256"
        )
    return value


def _source_sha256(relative_path: str) -> str:
    try:
        return sha256((ROOT / relative_path).read_bytes()).hexdigest()
    except OSError as exc:
        raise StageSAll207PhysicalHelicityProfileMatrixError(
            f"cannot read source pin {relative_path}: {exc}"
        ) from exc


def _imported_modules(source: str) -> set[str]:
    tree = ast.parse(source)
    output: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            output.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            output.add(node.module)
    return output


def stage_spec_hash(spec: Mapping[str, Any]) -> str:
    scientific = json.loads(canonical_json_bytes(dict(spec)).decode("utf-8"))
    scientific.pop("execution", None)
    return canonical_json_hash(scientific)


def load_selection_contract(
    path: str | Path = DEFAULT_SELECTION_PATH,
) -> dict[str, Any]:
    source = Path(path)
    try:
        raw = source.read_bytes()
        parsed = yaml.safe_load(raw.decode("utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise StageSAll207PhysicalHelicityProfileMatrixError(
            f"cannot read selection contract {source}: {exc}"
        ) from exc
    if (
        sha256(raw).hexdigest() != SELECTION_RAW_SHA256
        or not isinstance(parsed, dict)
        or canonical_json_hash(parsed) != SELECTION_CANONICAL_SHA256
    ):
        raise StageSAll207PhysicalHelicityProfileMatrixError(
            "independently frozen profile selection changed"
        )
    return parsed


def _expected_claim_boundary() -> dict[str, Any]:
    return {
        "status": STATUS,
        "finite_16_profile_matrix_complete": True,
        "all_207_directions_mapped_per_profile": True,
        "StageA_350_negative_controls_tested": True,
        "generic_tensor_theorem_complete": False,
        "finite_profiles_promoted_to_unconditional_generic_claim": False,
        "integration_reduction_backend_opened": False,
        "IBP_or_reduction_table_consumed": False,
        "zero_tree_blocked_support_resolved": False,
        "current_207_dimensional_kernel_eliminated": False,
        "scientific_full_numerator_certificate": False,
    }


def _execution_environment(spec: Mapping[str, Any]) -> dict[str, Any]:
    """Require and record the repository interpreter used by every run."""

    execution = _mapping(spec["execution"], "execution")
    relative = execution.get("repository_python_relative_path")
    if not isinstance(relative, str):
        raise StageSAll207PhysicalHelicityProfileMatrixError(
            "repository Python path is not frozen"
        )
    expected = (ROOT / relative).absolute()
    actual = Path(sys.executable).absolute()
    if actual != expected:
        raise StageSAll207PhysicalHelicityProfileMatrixError(
            f"repository Python required: expected {expected}, got {actual}"
        )
    return {
        "python_executable": str(actual),
        "repository_python_relative_path": relative,
        "repository_python_required": True,
    }


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    required = {
        "schema_version",
        "stage_id",
        "scope",
        "source_pins",
        "selection_contract",
        "upstream_stage_A",
        "profile_commitments",
        "map_contract",
        "lane_pack_contract",
        "PIT_contract",
        "artifact_plan",
        "execution",
        "claim_boundary",
    }
    if (
        spec.get("schema_version") != 1
        or spec.get("stage_id") != STAGE_ID
        or set(spec) != required
    ):
        raise StageSAll207PhysicalHelicityProfileMatrixError(
            "profile-matrix StageSpec identity/schema changed"
        )
    pins = _mapping(spec["source_pins"], "source pins")
    for key in (
        "module",
        "script",
        "artifact_dag",
        "stage_A",
        "stage_S",
        "helicity_kinematics",
    ):
        path = pins.get(f"{key}_path")
        digest = pins.get(f"{key}_sha256")
        if (
            not isinstance(path, str)
            or _source_sha256(path) != _require_hash(digest, f"{key} source")
        ):
            raise StageSAll207PhysicalHelicityProfileMatrixError(
                f"source pin changed: {key}"
            )
    forbidden = set(
        _sequence(pins.get("forbidden_production_imports"), "forbidden imports")
    )
    source = (ROOT / pins["module_path"]).read_text(encoding="utf-8")
    if _imported_modules(source) & forbidden:
        raise StageSAll207PhysicalHelicityProfileMatrixError(
            "forbidden production import opened"
        )

    selection = _mapping(spec["selection_contract"], "selection contract")
    if (
        selection.get("path")
        != "specs/stage_s_all207_physical_helicity_profile_selection_5pt.yaml"
        or selection.get("raw_sha256") != SELECTION_RAW_SHA256
        or selection.get("canonical_sha256") != SELECTION_CANONICAL_SHA256
        or selection.get("profile_count") != 16
        or selection.get("new_map_evaluated_before_selection_freeze") is not False
    ):
        raise StageSAll207PhysicalHelicityProfileMatrixError(
            "selection StageSpec pin changed"
        )
    load_selection_contract(ROOT / selection["path"])

    upstream = _mapping(spec["upstream_stage_A"], "Stage-A upstream")
    if (
        upstream.get("stage_spec_raw_sha256")
        != "e6518b0a251821a5b2b408862c2884672dc6a07cbfbb899d342b9c0ead44cc7b"
        or upstream.get("stage_spec_sha256") != STAGE_A_SPEC_SHA256
        or upstream.get("descriptor_inventory_sha256")
        != STAGE_A_DESCRIPTOR_SHA256
        or upstream.get("batch_sha256") != STAGE_A_BATCH_SHA256
        or upstream.get("clean_replay_sha256") != STAGE_A_CLEAN_SHA256
        or upstream.get("direction_count") != 207
        or upstream.get("direct_descriptor_count") != 685_295
        or upstream.get("blocked_descriptor_count") != 906_315
        or upstream.get("direct_kernel_count") != 347_690
        or upstream.get("direct_combination_count") != 70_085
        or upstream.get("external_prefactor_class_count") != 211
        or upstream.get("StageA_generic_negative_control_count") != 350
        or upstream.get("route_scaleless_exponent_count") != 296
    ):
        raise StageSAll207PhysicalHelicityProfileMatrixError(
            "Stage-A upstream boundary changed"
        )

    commitments = list(
        _sequence(spec["profile_commitments"], "profile commitments")
    )
    selection_live = load_selection_contract()
    if len(commitments) != selection_live["profile_matrix"]["profile_count"]:
        raise StageSAll207PhysicalHelicityProfileMatrixError(
            "profile commitment count changed"
        )
    if [record.get("profile_index") for record in commitments] != list(range(16)):
        raise StageSAll207PhysicalHelicityProfileMatrixError(
            "profile commitment order changed"
        )

    maps = _mapping(spec["map_contract"], "map contract")
    if (
        maps.get("profile_count") != 16
        or maps.get("direction_count_per_profile") != 207
        or maps.get("support_pass_count_per_build") != 1
        or maps.get("descriptor_pass_count_per_build") != 1
        or maps.get("blocked_support_emitted_as_scalar_rows") is not False
        or maps.get("first_non_scaleless_row_witness_required") is not True
        or maps.get("all_296_route_scaleless_rows_compared_per_profile") is not True
        or maps.get("per_prime_arithmetic_isolated") is not True
        or maps.get("cross_prime_residue_mixing") is not False
        or maps.get(
            "worker_failure_aborts_whole_batch_before_any_artifact_store"
        )
        is not True
    ):
        raise StageSAll207PhysicalHelicityProfileMatrixError(
            "profile map contract changed"
        )
    lane = _mapping(spec["lane_pack_contract"], "lane pack")
    if (
        lane.get("profiles_per_prime") != 8
        or lane.get("lane_width_bits") != 96
        or lane.get("contribution_count_per_output_row_upper_bound") != 43_808_940
        or lane.get("packed_accumulator_bit_length_upper_bound") != 88
        or lane.get("scalar_reference_equivalence_checks_required") is not True
    ):
        raise StageSAll207PhysicalHelicityProfileMatrixError(
            "lane-pack contract changed"
        )
    pit = _mapping(spec["PIT_contract"], "PIT contract")
    if (
        pit.get("cleared_numerator_total_degree_upper_bound") != 2048
        or pit.get("simultaneous_hypothesis_count") != 579_600
        or pit.get("simultaneous_union_bound_exact")
        != "3165388800/6004798630745461"
        or pit.get("coefficient_bad_prime_divisibility_risk_covered") is not False
        or pit.get("deterministic_suite_is_generic_tensor_theorem") is not False
    ):
        raise StageSAll207PhysicalHelicityProfileMatrixError(
            "PIT boundary changed"
        )
    artifacts = _mapping(spec["artifact_plan"], "artifact plan")
    if (
        artifacts.get("profile_type") != PROFILE_TYPE
        or artifacts.get("structure_type") != STRUCTURE_TYPE
        or artifacts.get("profile_maps_type") != PROFILE_MAPS_TYPE
        or artifacts.get("matrix_type") != MATRIX_TYPE
        or artifacts.get("clean_replay_type") != CLEAN_REPLAY_TYPE
        or artifacts.get("blocker_type") != BLOCKER_TYPE
        or artifacts.get("content_addressed_create_once") is not True
        or artifacts.get("formal_CAS_promotion_authorized") is not False
    ):
        raise StageSAll207PhysicalHelicityProfileMatrixError(
            "artifact plan changed"
        )
    execution = _mapping(spec["execution"], "execution")
    if (
        execution.get("process_start_method") != "fork"
        or not 1 <= execution.get("direction_worker_count", 0) <= 64
        or execution.get("child_thread_count") != 1
        or execution.get("repository_python_relative_path") != ".venv/bin/python"
        or execution.get("python_executable_recorded_in_run_results") is not True
        or execution.get("pending_futures_cancelled_on_first_worker_failure")
        is not True
        or execution.get("execution_tuning_excluded_from_scientific_hash") is not True
    ):
        raise StageSAll207PhysicalHelicityProfileMatrixError(
            "execution contract changed"
        )
    if dict(spec["claim_boundary"]) != _expected_claim_boundary():
        raise StageSAll207PhysicalHelicityProfileMatrixError(
            "claim boundary changed"
        )


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    try:
        parsed = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise StageSAll207PhysicalHelicityProfileMatrixError(
            f"cannot read StageSpec: {exc}"
        ) from exc
    spec = dict(_mapping(parsed, "StageSpec"))
    validate_stage_spec(spec)
    return spec


def _read_typed(
    root: Path,
    artifact_type: str,
    content_hash: str,
    expected_spec_hash: str,
) -> dict[str, Any]:
    artifact = read_artifact(
        root / artifact_type / f"{_require_hash(content_hash, artifact_type)}.json",
        expected_content_hash=content_hash,
    )
    if (
        set(artifact) != STRICT_ENVELOPE_KEYS
        or artifact["artifact_type"] != artifact_type
        or artifact["spec_hash"] != expected_spec_hash
    ):
        raise StageSAll207PhysicalHelicityProfileMatrixError(
            f"foreign or malformed {artifact_type}"
        )
    return artifact


@dataclass(frozen=True, slots=True)
class _PhysicalProfile:
    profile_index: int
    prime_index: int
    lane_index: int
    helicity_id: str
    helicities: tuple[int, ...]
    parity_sheet: str
    profile: Any
    artifact: Mapping[str, Any]


@dataclass(frozen=True, slots=True)
class _FrozenRoots:
    stage_a_spec: Mapping[str, Any]
    stage_a_roots: Any
    stage_a_descriptor: Mapping[str, Any]
    stage_a_batch: Mapping[str, Any]
    stage_a_clean: Mapping[str, Any]
    stage_a_direction_hashes: tuple[str, ...]
    profiles: tuple[_PhysicalProfile, ...]
    profile_groups: tuple[tuple[_PhysicalProfile, ...], ...]


def _profile_upstreams(spec: Mapping[str, Any]) -> list[str]:
    upstream = spec["upstream_stage_A"]
    return [
        upstream["descriptor_inventory_sha256"],
        upstream["batch_sha256"],
        upstream["clean_replay_sha256"],
    ]


def _profile_commitment(
    *,
    profile_index: int,
    prime_index: int,
    lane_index: int,
    helicity_id: str,
    helicities: Sequence[int],
    sheet: str,
    point: Any,
    polarizations: Sequence[Sequence[int]],
    coordinates: Any,
) -> dict[str, Any]:
    prime = point.prime
    ops = FFOps(prime, 4)
    gram = [list(row) for row in coordinates.gram]
    pair_dots = [
        ops.dot(point.momenta[left], point.momenta[right])
        for left in range(5)
        for right in range(left + 1, 5)
    ]
    return {
        "profile_index": profile_index,
        "prime_index": prime_index,
        "lane_index": lane_index,
        "profile_id": (
            f"GF{prime}_seed{point.seed}_{sheet}_{helicity_id}_cyclic_next"
        ),
        "prime": prime,
        "seed": point.seed,
        "accepted_attempt": point.attempt,
        "parity_sheet": sheet,
        "helicity_id": helicity_id,
        "helicities": list(helicities),
        "spinor_point_payload_sha256": canonical_json_hash(point.as_payload()),
        "momenta_sha256": canonical_json_hash(
            [list(value) for value in point.momenta]
        ),
        "polarizations_sha256": canonical_json_hash(
            [list(value) for value in polarizations]
        ),
        "first_four_gram_matrix_sha256": canonical_json_hash(gram),
        "first_four_gram_determinant_mod_prime": stage_s._determinant_mod(
            gram, prime
        ),
        "ten_pair_dot_products_sha256": canonical_json_hash(pair_dots),
        "tr5_mod_prime": helicity.tr5(point),
    }


def _build_profiles(
    spec: Mapping[str, Any], spec_hash: str
) -> tuple[_PhysicalProfile, ...]:
    selection = load_selection_contract(ROOT / spec["selection_contract"]["path"])
    prime_records = selection["prime_selection"]["selected"]
    seed_records = selection["seed_selection"]["records"]
    sheets = selection["profile_matrix"]["parity_sheets"]
    helicity_classes = selection["profile_matrix"]["helicity_classes"]
    expected = spec["profile_commitments"]
    output: list[_PhysicalProfile] = []
    profile_index = 0
    for prime_index, (prime_record, seed_record) in enumerate(
        zip(prime_records, seed_records)
    ):
        try:
            positive = helicity.generate_spinor_point(
                prime=prime_record["prime"],
                square_root_two=prime_record["canonical_square_root_two"],
                imaginary_unit=prime_record["canonical_imaginary_unit"],
                seed=seed_record["seed"],
                max_attempts=selection["profile_matrix"][
                    "maximum_generation_attempts"
                ],
            )
        except Exception as exc:
            raise _ScientificBlocker(
                "FROZEN_FIRST_SPINOR_GENERATION_ATTEMPT_FAILED",
                {
                    "prime_index": prime_index,
                    "prime": prime_record["prime"],
                    "seed": seed_record["seed"],
                    "exception_type": type(exc).__name__,
                    "exception": str(exc),
                },
            ) from exc
        if positive.attempt != 1 or positive.parity_sheet != "positive":
            raise _ScientificBlocker(
                "FROZEN_SPINOR_ATTEMPT_OR_SHEET_CHANGED",
                {"prime_index": prime_index, "attempt": positive.attempt},
            )
        points = {
            "positive": positive,
            "negative": helicity.parity_conjugate(positive),
        }
        if (
            helicity.tr5(points["negative"])
            != (-helicity.tr5(points["positive"])) % positive.prime
        ):
            raise _ScientificBlocker(
                "FROZEN_PARITY_TR5_RELATION_FAILED",
                {"prime_index": prime_index},
            )
        for sheet_index, sheet in enumerate(sheets):
            point = points[sheet]
            ops = FFOps(point.prime, 4)
            try:
                coordinates = stage_s._CanonicalYCoordinates(ops, point.momenta)
            except Exception as exc:
                raise _ScientificBlocker(
                    "FROZEN_PROFILE_GRAM_OR_Y_COORDINATES_FAILED",
                    {
                        "prime_index": prime_index,
                        "parity_sheet": sheet,
                        "exception_type": type(exc).__name__,
                    },
                ) from exc
            for helicity_index, helicity_record in enumerate(helicity_classes):
                helicities = tuple(helicity_record["helicities"])
                try:
                    polarizations = tuple(
                        helicity.helicity_polarization(
                            point, leg, state, (leg + 1) % 5
                        )
                        for leg, state in enumerate(helicities)
                    )
                except Exception as exc:
                    raise _ScientificBlocker(
                        "FROZEN_CYCLIC_REFERENCE_POLARIZATION_FAILED",
                        {
                            "prime_index": prime_index,
                            "parity_sheet": sheet,
                            "helicity_id": helicity_record["helicity_id"],
                            "exception_type": type(exc).__name__,
                        },
                    ) from exc
                if any(
                    ops.dot(momentum, polarization)
                    or ops.dot(polarization, polarization)
                    for momentum, polarization in zip(
                        point.momenta, polarizations
                    )
                ):
                    raise _ScientificBlocker(
                        "FROZEN_PROFILE_POLARIZATION_AUDIT_FAILED",
                        {
                            "prime_index": prime_index,
                            "parity_sheet": sheet,
                            "helicity_id": helicity_record["helicity_id"],
                        },
                    )
                lane_index = sheet_index * len(helicity_classes) + helicity_index
                commitment = _profile_commitment(
                    profile_index=profile_index,
                    prime_index=prime_index,
                    lane_index=lane_index,
                    helicity_id=helicity_record["helicity_id"],
                    helicities=helicities,
                    sheet=sheet,
                    point=point,
                    polarizations=polarizations,
                    coordinates=coordinates,
                )
                if commitment != expected[profile_index]:
                    raise _ScientificBlocker(
                        "FROZEN_PROFILE_COMMITMENT_CHANGED",
                        {
                            "profile_index": profile_index,
                            "computed": commitment,
                            "expected": expected[profile_index],
                        },
                    )
                payload = {
                    "schema_version": 1,
                    "stage_id": STAGE_ID,
                    "status": STATUS,
                    **commitment,
                    "spinor_point_payload": point.as_payload(),
                    "momenta": [list(value) for value in point.momenta],
                    "polarizations": [list(value) for value in polarizations],
                    "first_four_gram_matrix": [
                        list(row) for row in coordinates.gram
                    ],
                    "no_retry_or_adaptive_selection": True,
                    "selection_frozen_before_map_evaluation": True,
                    "finite_profile_only": True,
                    "generic_tensor_theorem": False,
                }
                artifact = make_artifact(
                    artifact_type=PROFILE_TYPE,
                    spec_hash=spec_hash,
                    payload=payload,
                    upstream_hashes=_profile_upstreams(spec),
                )
                stage_profile = stage_s._Profile(
                    point.as_payload(),
                    ops,
                    point.momenta,
                    polarizations,
                    coordinates,
                    artifact,
                )
                output.append(
                    _PhysicalProfile(
                        profile_index,
                        prime_index,
                        lane_index,
                        helicity_record["helicity_id"],
                        helicities,
                        sheet,
                        stage_profile,
                        artifact,
                    )
                )
                profile_index += 1
    if len(output) != 16:
        raise StageSAll207PhysicalHelicityProfileMatrixError(
            "physical profile matrix is incomplete"
        )
    return tuple(output)


def _load_frozen_roots(
    spec: Mapping[str, Any],
    *,
    stage_a_artifact_root: Path,
) -> _FrozenRoots:
    upstream = spec["upstream_stage_A"]
    stage_a_spec_path = (ROOT / upstream["stage_spec_path"]).resolve(strict=True)
    if (
        sha256(stage_a_spec_path.read_bytes()).hexdigest()
        != upstream["stage_spec_raw_sha256"]
    ):
        raise StageSAll207PhysicalHelicityProfileMatrixError(
            "Stage-A raw StageSpec changed"
        )
    stage_a_spec = stage_a.load_stage_spec(stage_a_spec_path)
    if stage_a.stage_spec_hash(stage_a_spec) != STAGE_A_SPEC_SHA256:
        raise StageSAll207PhysicalHelicityProfileMatrixError(
            "Stage-A scientific StageSpec changed"
        )
    stage_a_roots = stage_a._load_frozen_roots(
        stage_a_spec, stage_s.DEFAULT_ARTIFACT_ROOT
    )
    stage_a_descriptor = _read_typed(
        stage_a_artifact_root,
        stage_a.DESCRIPTOR_KERNEL_TYPE,
        upstream["descriptor_inventory_sha256"],
        STAGE_A_SPEC_SHA256,
    )
    stage_a_batch = _read_typed(
        stage_a_artifact_root,
        stage_a.BATCH_TYPE,
        upstream["batch_sha256"],
        STAGE_A_SPEC_SHA256,
    )
    stage_a_clean = _read_typed(
        stage_a_artifact_root,
        stage_a.CLEAN_REPLAY_TYPE,
        upstream["clean_replay_sha256"],
        STAGE_A_SPEC_SHA256,
    )
    batch_payload = stage_a_batch["payload"]
    direction_hashes = tuple(batch_payload["direction_scalar_map_sha256s"])
    if (
        len(direction_hashes) != 207
        or batch_payload["actual_scalar_exponent_union_count"] != 296
        or batch_payload["conservative_non_scaleless_possible_record_count"]
        != 350
        or stage_a_clean["payload"][
            "all_207_scalar_maps_rebuilt_byte_identical"
        ]
        is not True
    ):
        raise StageSAll207PhysicalHelicityProfileMatrixError(
            "Stage-A batch/clean boundary changed"
        )
    profiles = _build_profiles(spec, stage_spec_hash(spec))
    groups = tuple(
        tuple(profile for profile in profiles if profile.prime_index == index)
        for index in range(2)
    )
    if any(
        len(group) != 8
        or [profile.lane_index for profile in group] != list(range(8))
        for group in groups
    ):
        raise StageSAll207PhysicalHelicityProfileMatrixError(
            "per-prime profile lane order changed"
        )
    return _FrozenRoots(
        stage_a_spec,
        stage_a_roots,
        stage_a_descriptor,
        stage_a_batch,
        stage_a_clean,
        direction_hashes,
        profiles,
        groups,
    )


def _freeze(value: Any) -> Any:
    if isinstance(value, list):
        return tuple(_freeze(item) for item in value)
    if isinstance(value, dict):
        return tuple(sorted((key, _freeze(item)) for key, item in value.items()))
    return value


def _thaw(value: Any) -> Any:
    if isinstance(value, tuple):
        return [_thaw(item) for item in value]
    return value


@dataclass(slots=True)
class _DescriptorStructure:
    descriptor_lookup: dict[str, tuple[int, int, int] | None]
    kernel_keys: tuple[tuple[Exponent, str], ...]
    conservative_classes: tuple[tuple[Exponent, int], ...]
    prefactor_keys: tuple[tuple[Any, Any], ...]
    tensor_signatures: dict[str, Any]
    route_signatures: dict[str, Any]
    combinations: dict[str, tuple[str, str]]
    direct_tensor_hashes: tuple[str, ...]
    direct_route_hashes: tuple[str, ...]
    direct_combo_hashes: tuple[str, ...]
    descriptor_chunk_hashes: tuple[str, ...]
    derived_commitments: tuple[dict[str, Any], ...]
    direct_count: int
    blocked_count: int


def _scan_descriptor_structure_once(
    spec: Mapping[str, Any], roots: _FrozenRoots
) -> _DescriptorStructure:
    stage_spec = roots.stage_a_roots.stage_spec
    residual = stage_spec["upstream_residual_support"]
    regular = stage_spec["upstream_regular_map"]
    residual_root = (ROOT / residual["artifact_root"]).resolve(strict=True)
    dictionary_payload = roots.stage_a_roots.frozen_stage_inputs.descriptor_dictionary[
        "payload"
    ]
    commitments = list(dictionary_payload["ordered_chunk_commitments"])
    if (
        len(commitments) != residual["descriptor_ordered_chunk_count"]
        or canonical_json_hash(commitments)
        != residual["descriptor_ordered_chunk_commitments_sha256"]
    ):
        raise StageSAll207PhysicalHelicityProfileMatrixError(
            "descriptor dictionary commitment changed"
        )

    descriptor_lookup: dict[str, tuple[int, int, int] | None] = {}
    kernel_key_to_id: dict[tuple[Exponent, str], int] = {}
    kernel_keys: list[tuple[Exponent, str]] = []
    conservative_key_to_id: dict[tuple[Exponent, int], int] = {}
    conservative_classes: list[tuple[Exponent, int]] = []
    prefactor_key_to_id: dict[tuple[Any, Any], int] = {}
    prefactor_keys: list[tuple[Any, Any]] = []
    tensor_signatures: dict[str, Any] = {}
    route_signatures: dict[str, Any] = {}
    combinations: dict[str, tuple[str, str]] = {}
    direct_tensor_hashes: set[str] = set()
    direct_route_hashes: set[str] = set()
    direct_combo_hashes: set[str] = set()
    descriptor_chunk_hashes: list[str] = []
    derived_commitments: list[dict[str, Any]] = []
    direct_count = blocked_count = record_offset = 0
    previous_hash: str | None = None

    for chunk_index, commitment in enumerate(commitments):
        chunk_hash = _require_hash(commitment["chunk_sha256"], "descriptor chunk")
        chunk = _read_typed(
            residual_root,
            stage_s.DESCRIPTOR_CHUNK_TYPE,
            chunk_hash,
            residual["stage_spec_sha256"],
        )
        payload = chunk["payload"]
        records = payload["records"]
        if (
            chunk["upstream_hashes"] != [regular["certificate_sha256"]]
            or commitment["chunk_index"] != chunk_index
            or commitment["record_offset"] != record_offset
            or commitment["record_count"] != len(records)
            or commitment["records_sha256"] != canonical_json_hash(records)
            or payload["records_sha256"] != commitment["records_sha256"]
        ):
            raise StageSAll207PhysicalHelicityProfileMatrixError(
                "descriptor chunk partition changed"
            )
        chunk_direct = chunk_blocked = 0
        derived_records = []
        for raw_record in records:
            descriptor_hash = _require_hash(raw_record[0], "physical descriptor")
            components = stage_s._validate_descriptor_components(raw_record[1])
            if (
                (previous_hash is not None and descriptor_hash <= previous_hash)
                or descriptor_hash
                != sha256(
                    canonical_json_bytes([stage_s.DESCRIPTOR_SCHEMA_ID, components])
                ).hexdigest()
                or descriptor_hash in descriptor_lookup
            ):
                raise StageSAll207PhysicalHelicityProfileMatrixError(
                    "descriptor hash/preimage/order changed"
                )
            tensor_hash = stage_s._signature_hash(
                stage_s.TENSOR_SIGNATURE_SCHEMA, components[4]
            )
            route_hash = stage_s._signature_hash(
                stage_s.ROUTE_SIGNATURE_SCHEMA, components[3]
            )
            combo_hash = stage_s._combination_hash(tensor_hash, route_hash)
            tensor_value = _freeze(components[4])
            route_value = _freeze(components[3])
            if (
                tensor_hash in tensor_signatures
                and tensor_signatures[tensor_hash] != tensor_value
            ):
                raise StageSAll207PhysicalHelicityProfileMatrixError(
                    "tensor signature collision"
                )
            if (
                route_hash in route_signatures
                and route_signatures[route_hash] != route_value
            ):
                raise StageSAll207PhysicalHelicityProfileMatrixError(
                    "route signature collision"
                )
            tensor_signatures.setdefault(tensor_hash, tensor_value)
            route_signatures.setdefault(route_hash, route_value)
            pair = (tensor_hash, route_hash)
            if combo_hash in combinations and combinations[combo_hash] != pair:
                raise StageSAll207PhysicalHelicityProfileMatrixError(
                    "combination signature collision"
                )
            combinations.setdefault(combo_hash, pair)

            zero_trees = components[2]
            if zero_trees:
                descriptor_lookup[descriptor_hash] = None
                status = stage_s.ZERO_TREE_BLOCKED_STATUS
                blocked_count += 1
                chunk_blocked += 1
            else:
                powers: Exponent = tuple(components[0])  # type: ignore[assignment]
                kernel_key = (powers, combo_hash)
                kernel_id = kernel_key_to_id.get(kernel_key)
                if kernel_id is None:
                    kernel_id = len(kernel_keys)
                    kernel_key_to_id[kernel_key] = kernel_id
                    kernel_keys.append(kernel_key)
                affine_count = len(components[3]) + sum(
                    factor[0] == "L" for factor in components[4]
                )
                conservative_key = (powers, affine_count)
                class_id = conservative_key_to_id.get(conservative_key)
                if class_id is None:
                    class_id = len(conservative_classes)
                    conservative_key_to_id[conservative_key] = class_id
                    conservative_classes.append(conservative_key)
                prefactor_key = (_freeze(components[1]), _freeze(components[5]))
                prefactor_id = prefactor_key_to_id.get(prefactor_key)
                if prefactor_id is None:
                    prefactor_id = len(prefactor_keys)
                    prefactor_key_to_id[prefactor_key] = prefactor_id
                    prefactor_keys.append(prefactor_key)
                descriptor_lookup[descriptor_hash] = (
                    kernel_id,
                    prefactor_id,
                    class_id,
                )
                status = stage_s.DIRECT_STATUS
                direct_count += 1
                chunk_direct += 1
                direct_tensor_hashes.add(tensor_hash)
                direct_route_hashes.add(route_hash)
                direct_combo_hashes.add(combo_hash)
            derived_records.append(
                [
                    descriptor_hash,
                    status,
                    zero_trees,
                    tensor_hash,
                    route_hash,
                    combo_hash,
                ]
            )
            previous_hash = descriptor_hash
        derived_commitments.append(
            {
                "chunk_index": chunk_index,
                "record_offset": record_offset,
                "record_count": len(records),
                "first_physical_source_descriptor_sha256": records[0][0],
                "last_physical_source_descriptor_sha256": records[-1][0],
                "upstream_descriptor_chunk_sha256": chunk_hash,
                "direct_descriptor_count": chunk_direct,
                "zero_tree_blocked_descriptor_count": chunk_blocked,
                "derived_scalarization_records_sha256": canonical_json_hash(
                    derived_records
                ),
            }
        )
        descriptor_chunk_hashes.append(chunk_hash)
        record_offset += len(records)

    stage_a_payload = roots.stage_a_descriptor["payload"]
    stage_s_payload = roots.stage_a_roots.descriptor_inventory["payload"]
    kernel_records = [[list(powers), combo] for powers, combo in kernel_keys]
    conservative_records = [
        [list(powers), degree] for powers, degree in conservative_classes
    ]
    if (
        record_offset != 1_591_610
        or direct_count != 685_295
        or blocked_count != 906_315
        or len(kernel_keys) != 347_690
        or len(prefactor_keys) != 211
        or len(direct_combo_hashes) != 70_085
        or tuple(derived_commitments)
        != tuple(stage_s_payload["ordered_derived_chunk_commitments"])
        or canonical_json_hash(derived_commitments)
        != stage_a_payload["derived_descriptor_chunk_commitments_sha256"]
        or canonical_json_hash(kernel_records)
        != stage_a_payload["direct_scalar_kernel_keys_sha256"]
        or canonical_json_hash(conservative_records)
        != stage_a_payload["coefficient_independent_conservative_classes_sha256"]
    ):
        raise StageSAll207PhysicalHelicityProfileMatrixError(
            "descriptor structure differs from frozen Stage-A"
        )
    return _DescriptorStructure(
        descriptor_lookup,
        tuple(kernel_keys),
        tuple(conservative_classes),
        tuple(prefactor_keys),
        tensor_signatures,
        route_signatures,
        combinations,
        tuple(sorted(direct_tensor_hashes)),
        tuple(sorted(direct_route_hashes)),
        tuple(sorted(direct_combo_hashes)),
        tuple(descriptor_chunk_hashes),
        tuple(derived_commitments),
        direct_count,
        blocked_count,
    )


def _external_prefactors_by_prime(
    structure: _DescriptorStructure,
    roots: _FrozenRoots,
) -> tuple[tuple[int, ...], ...]:
    output = []
    for group in roots.profile_groups:
        positive = group[0].profile
        negative = group[4].profile
        values = []
        for prefactor_id, (tree_factors, physical_s_factors) in enumerate(
            structure.prefactor_keys
        ):
            components = [
                [],
                _thaw(tree_factors),
                [],
                [],
                [],
                _thaw(physical_s_factors),
            ]
            witness = canonical_json_hash(
                [prefactor_id, components[1], components[5]]
            )
            try:
                value = stage_s._external_scalar_prefactor(
                    positive, components, witness
                )
                parity_value = stage_s._external_scalar_prefactor(
                    negative, components, witness
                )
            except Exception as exc:
                raise _ScientificBlocker(
                    "FROZEN_EXTERNAL_PREFACTOR_BAD_POINT",
                    {
                        "prime_index": group[0].prime_index,
                        "prefactor_id": prefactor_id,
                        "exception_type": type(exc).__name__,
                        "exception": str(exc),
                    },
                ) from exc
            if value == 0 or value != parity_value:
                raise _ScientificBlocker(
                    "FROZEN_EXTERNAL_PREFACTOR_ZERO_OR_PARITY_MISMATCH",
                    {
                        "prime_index": group[0].prime_index,
                        "prefactor_id": prefactor_id,
                        "positive": value,
                        "negative": parity_value,
                    },
                )
            values.append(value)
        output.append(tuple(values))
    return tuple(output)


def _pack_coefficients(coefficients: Sequence[int], lane_width: int) -> int:
    if len(coefficients) != 8:
        raise StageSAll207PhysicalHelicityProfileMatrixError(
            "exactly eight lane coefficients are required"
        )
    packed = 0
    for lane, coefficient in enumerate(coefficients):
        if type(coefficient) is not int or coefficient < 0:
            raise StageSAll207PhysicalHelicityProfileMatrixError(
                "invalid lane coefficient"
            )
        packed += coefficient << (lane_width * lane)
    return packed


def _unpack_coefficient(
    packed: int, lane: int, lane_width: int, prime: int
) -> int:
    mask = (1 << lane_width) - 1
    return ((packed >> (lane_width * lane)) & mask) % prime


@dataclass(frozen=True, slots=True)
class _PackedCompilation:
    prefactors_by_prime: tuple[tuple[int, ...], ...]
    packed_polynomials_by_prime: tuple[dict[str, PackedPolynomial], ...]
    packed_commitment_count_by_prime: tuple[int, ...]
    packed_commitments_sha256_by_prime: tuple[str, ...]
    packed_term_count_by_prime: tuple[int, ...]
    tensor_zero_counts_by_profile: tuple[int, ...]
    combination_zero_counts_by_profile: tuple[int, ...]


def _compile_packed_polynomials(
    spec: Mapping[str, Any],
    structure: _DescriptorStructure,
    roots: _FrozenRoots,
    *,
    combo_hashes: Iterable[str] | None = None,
) -> _PackedCompilation:
    lane_width = spec["lane_pack_contract"]["lane_width_bits"]
    selected_combos = tuple(
        sorted(
            structure.direct_combo_hashes
            if combo_hashes is None
            else set(combo_hashes)
        )
    )
    if any(combo not in structure.combinations for combo in selected_combos):
        raise StageSAll207PhysicalHelicityProfileMatrixError(
            "packed compilation requested a foreign combination"
        )
    needed_tensor_hashes = tuple(
        sorted({structure.combinations[combo][0] for combo in selected_combos})
    )
    needed_route_hashes = tuple(
        sorted({structure.combinations[combo][1] for combo in selected_combos})
    )
    prefactors = _external_prefactors_by_prime(structure, roots)
    packed_groups: list[dict[str, PackedPolynomial]] = []
    commitment_counts = []
    commitment_hashes = []
    term_counts = []
    tensor_zero_counts = [0] * 16
    combination_zero_counts = [0] * 16
    for prime_index, profiles in enumerate(roots.profile_groups):
        prime = profiles[0].profile.ops.prime
        tensor_by_lane: list[dict[str, Polynomial]] = []
        route_by_lane: list[dict[str, Polynomial]] = []
        for profile in profiles:
            tensor_polynomials = {}
            for tensor_hash in needed_tensor_hashes:
                polynomial = stage_s._tensor_polynomial(
                    profile.profile, structure.tensor_signatures[tensor_hash]
                )
                if not polynomial:
                    tensor_zero_counts[profile.profile_index] += 1
                tensor_polynomials[tensor_hash] = polynomial
            route_polynomials = {
                route_hash: stage_s._route_polynomial(
                    profile.profile, structure.route_signatures[route_hash]
                )
                for route_hash in needed_route_hashes
            }
            tensor_by_lane.append(tensor_polynomials)
            route_by_lane.append(route_polynomials)

        packed: dict[str, PackedPolynomial] = {}
        commitments = []
        group_term_count = 0
        for combo_hash in selected_combos:
            tensor_hash, route_hash = structure.combinations[combo_hash]
            lane_polynomials = []
            exponent_coefficients: dict[Exponent, list[int]] = {}
            for lane, profile in enumerate(profiles):
                polynomial = stage_s._poly_multiply(
                    prime,
                    tensor_by_lane[lane][tensor_hash],
                    route_by_lane[lane][route_hash],
                )
                lane_polynomials.append(polynomial)
                if not polynomial:
                    combination_zero_counts[profile.profile_index] += 1
                for exponent, coefficient in polynomial:
                    coefficients = exponent_coefficients.setdefault(
                        exponent, [0] * 8
                    )
                    coefficients[lane] = coefficient
            packed_polynomial = tuple(
                (
                    exponent,
                    _pack_coefficients(coefficients, lane_width),
                )
                for exponent, coefficients in sorted(exponent_coefficients.items())
                if any(coefficients)
            )
            packed[combo_hash] = packed_polynomial
            serialized = [
                [list(exponent), coefficient]
                for exponent, coefficient in packed_polynomial
            ]
            commitments.append(
                [combo_hash, len(serialized), canonical_json_hash(serialized)]
            )
            group_term_count += len(serialized)
        packed_groups.append(packed)
        commitment_counts.append(len(commitments))
        commitment_hashes.append(canonical_json_hash(commitments))
        term_counts.append(group_term_count)
    return _PackedCompilation(
        prefactors,
        tuple(packed_groups),
        tuple(commitment_counts),
        tuple(commitment_hashes),
        tuple(term_counts),
        tuple(tensor_zero_counts),
        tuple(combination_zero_counts),
    )


@dataclass(frozen=True, slots=True)
class _DirectionWeights:
    direction_index: int
    stage_a_map_sha256: str
    upstream_direction_sha256: str
    support_chunk_hashes: tuple[str, ...]
    support_record_count: int
    direct_support_record_count: int
    blocked_support_record_count: int
    grouped_weights_by_prime: tuple[dict[int, int], ...]


_WORKER_SPEC: Mapping[str, Any] | None = None
_WORKER_STRUCTURE: _DescriptorStructure | None = None
_WORKER_COMPILATION: _PackedCompilation | None = None
_WORKER_ROOTS: _FrozenRoots | None = None
_WORKER_STAGE_A_ROOT: Path | None = None
_WORKER_RESIDUAL_ROOT: Path | None = None
_WORKER_RESIDUAL_SPEC_HASH: str | None = None
_WORKER_SUPPORT_CHUNK_TYPE: str | None = None


def _set_worker_state(
    *,
    spec: Mapping[str, Any],
    structure: _DescriptorStructure,
    compilation: _PackedCompilation,
    roots: _FrozenRoots,
    stage_a_root: Path,
) -> None:
    global _WORKER_SPEC
    global _WORKER_STRUCTURE
    global _WORKER_COMPILATION
    global _WORKER_ROOTS
    global _WORKER_STAGE_A_ROOT
    global _WORKER_RESIDUAL_ROOT
    global _WORKER_RESIDUAL_SPEC_HASH
    global _WORKER_SUPPORT_CHUNK_TYPE
    residual = roots.stage_a_spec["upstream_residual_support"]
    _WORKER_SPEC = spec
    _WORKER_STRUCTURE = structure
    _WORKER_COMPILATION = compilation
    _WORKER_ROOTS = roots
    _WORKER_STAGE_A_ROOT = stage_a_root
    _WORKER_RESIDUAL_ROOT = (ROOT / residual["artifact_root"]).resolve(strict=True)
    _WORKER_RESIDUAL_SPEC_HASH = residual["stage_spec_sha256"]
    _WORKER_SUPPORT_CHUNK_TYPE = residual["direction_support_chunk_type"]


def _worker_state() -> tuple[Any, ...]:
    values = (
        _WORKER_SPEC,
        _WORKER_STRUCTURE,
        _WORKER_COMPILATION,
        _WORKER_ROOTS,
        _WORKER_STAGE_A_ROOT,
        _WORKER_RESIDUAL_ROOT,
        _WORKER_RESIDUAL_SPEC_HASH,
        _WORKER_SUPPORT_CHUNK_TYPE,
    )
    if any(value is None for value in values):
        raise StageSAll207PhysicalHelicityProfileMatrixError(
            "direction worker state was not frozen before fork"
        )
    return values


def _scan_direction_weights(direction_index: int) -> _DirectionWeights:
    (
        _spec,
        structure,
        compilation,
        roots,
        stage_a_root,
        residual_root,
        residual_spec_hash,
        support_chunk_type,
    ) = _worker_state()
    stage_a_map_hash = roots.stage_a_direction_hashes[direction_index]
    stage_a_map = _read_typed(
        stage_a_root,
        stage_a.DIRECTION_MAP_TYPE,
        stage_a_map_hash,
        STAGE_A_SPEC_SHA256,
    )
    payload = stage_a_map["payload"]
    if payload["direction_index"] != direction_index:
        raise StageSAll207PhysicalHelicityProfileMatrixError(
            "Stage-A direction map order changed"
        )
    grouped: list[dict[int, int]] = [{}, {}]
    inverse_caches: list[dict[int, int]] = [{}, {}]
    primes = [group[0].profile.ops.prime for group in roots.profile_groups]
    if (
        len(primes) != 2
        or primes[0] == primes[1]
        or any(
            profile.profile.ops.prime != primes[prime_index]
            for prime_index, profiles in enumerate(roots.profile_groups)
            for profile in profiles
        )
    ):
        raise StageSAll207PhysicalHelicityProfileMatrixError(
            "prime groups are not disjoint arithmetic fields"
        )
    direct_count = blocked_count = total = 0
    support_hashes = tuple(payload["upstream_support_chunk_sha256s"])
    for chunk_index, chunk_hash in enumerate(support_hashes):
        chunk = _read_typed(
            residual_root,
            support_chunk_type,
            chunk_hash,
            residual_spec_hash,
        )
        chunk_payload = chunk["payload"]
        records = chunk_payload["records"]
        if (
            chunk_payload["direction_index"] != direction_index
            or chunk_payload["chunk_index"] != chunk_index
            or chunk_payload["records_sha256"] != canonical_json_hash(records)
        ):
            raise StageSAll207PhysicalHelicityProfileMatrixError(
                f"direction {direction_index} support chunk changed"
            )
        for record in records:
            if len(record) != 4:
                raise StageSAll207PhysicalHelicityProfileMatrixError(
                    "support record width changed"
                )
            _category, descriptor_hash, numerator, denominator = record
            metadata = structure.descriptor_lookup.get(descriptor_hash, "missing")
            if metadata == "missing":
                raise StageSAll207PhysicalHelicityProfileMatrixError(
                    "support references a foreign descriptor"
                )
            if metadata is None:
                blocked_count += 1
            else:
                kernel_id, prefactor_id, _class_id = metadata
                for prime_index, prime in enumerate(primes):
                    denominator_mod = denominator % prime
                    if denominator_mod == 0:
                        raise _ScientificBlocker(
                            "FROZEN_SUPPORT_DENOMINATOR_ZERO_MOD_PROFILE_PRIME",
                            {
                                "direction_index": direction_index,
                                "prime_index": prime_index,
                                "physical_source_descriptor_sha256": descriptor_hash,
                                "denominator": denominator,
                            },
                        )
                    inverse = inverse_caches[prime_index].get(denominator_mod)
                    if inverse is None:
                        inverse = pow(denominator_mod, -1, prime)
                        inverse_caches[prime_index][denominator_mod] = inverse
                    scalar = (
                        numerator
                        % prime
                        * inverse
                        % prime
                        * compilation.prefactors_by_prime[prime_index][prefactor_id]
                        % prime
                    )
                    updated = (grouped[prime_index].get(kernel_id, 0) + scalar) % prime
                    if updated:
                        grouped[prime_index][kernel_id] = updated
                    else:
                        grouped[prime_index].pop(kernel_id, None)
                direct_count += 1
            total += 1
    if (
        total != payload["category_expanded_support_record_count"]
        or direct_count != payload["direct_support_record_count"]
        or blocked_count != payload["zero_tree_blocked_support_record_count"]
        or direct_count + blocked_count != total
        or canonical_json_hash(list(support_hashes))
        != payload["upstream_support_chunk_sha256s_sha256"]
    ):
        raise StageSAll207PhysicalHelicityProfileMatrixError(
            f"direction {direction_index} support partition changed"
        )
    return _DirectionWeights(
        direction_index,
        stage_a_map_hash,
        payload["upstream_direction_sha256"],
        support_hashes,
        total,
        direct_count,
        blocked_count,
        tuple(grouped),
    )


def _scalar_reference_expand(
    *,
    grouped: Mapping[int, int],
    kernel_keys: Sequence[tuple[Exponent, str]],
    packed_polynomials: Mapping[str, PackedPolynomial],
    lane: int,
    lane_width: int,
    prime: int,
) -> list[list[Any]]:
    scalar_map: dict[Exponent, int] = {}
    for kernel_id, scalar in sorted(grouped.items()):
        powers, combo_hash = kernel_keys[kernel_id]
        for polynomial_exponent, packed in packed_polynomials[combo_hash]:
            coefficient = _unpack_coefficient(
                packed, lane, lane_width, prime
            )
            if not coefficient:
                continue
            exponent: Exponent = tuple(
                power - numerator_power
                for power, numerator_power in zip(powers, polynomial_exponent)
            )  # type: ignore[assignment]
            updated = (scalar_map.get(exponent, 0) + scalar * coefficient) % prime
            if updated:
                scalar_map[exponent] = updated
            else:
                scalar_map.pop(exponent, None)
    return [
        [list(exponent), coefficient]
        for exponent, coefficient in sorted(scalar_map.items())
    ]


def _expand_packed_direction(
    weights: _DirectionWeights,
) -> dict[str, Any]:
    spec, structure, compilation, roots, *_rest = _worker_state()
    lane_width = spec["lane_pack_contract"]["lane_width_bits"]
    mask = (1 << lane_width) - 1
    profile_maps: list[dict[str, Any]] = []
    prime_summaries = []
    sample_directions = set(spec["execution"]["scalar_reference_direction_indices"])
    sample_lanes = set(spec["execution"]["scalar_reference_lane_indices"])
    for prime_index, profiles in enumerate(roots.profile_groups):
        prime = profiles[0].profile.ops.prime
        grouped = weights.grouped_weights_by_prime[prime_index]
        packed_polynomials = compilation.packed_polynomials_by_prime[prime_index]
        accumulators: dict[Exponent, int] = {}
        contribution_counts: dict[Exponent, int] = {}
        update_count = 0
        for kernel_id, scalar in sorted(grouped.items()):
            powers, combo_hash = structure.kernel_keys[kernel_id]
            polynomial = packed_polynomials.get(combo_hash)
            if polynomial is None:
                raise StageSAll207PhysicalHelicityProfileMatrixError(
                    "reachable kernel lacks packed polynomial"
                )
            for polynomial_exponent, packed_coefficient in polynomial:
                exponent: Exponent = tuple(
                    power - numerator_power
                    for power, numerator_power in zip(
                        powers, polynomial_exponent
                    )
                )  # type: ignore[assignment]
                accumulators[exponent] = (
                    accumulators.get(exponent, 0)
                    + scalar * packed_coefficient
                )
                contribution_counts[exponent] = (
                    contribution_counts.get(exponent, 0) + 1
                )
                update_count += 1
        max_contributions = max(contribution_counts.values(), default=0)
        if (
            max_contributions
            * (prime - 1)
            * (prime - 1)
            >= 1 << lane_width
        ):
            raise StageSAll207PhysicalHelicityProfileMatrixError(
                "packed accumulator could carry across lanes"
            )
        lane_records: list[list[list[Any]]] = [[] for _ in range(8)]
        for exponent, packed_total in sorted(accumulators.items()):
            for lane in range(8):
                coefficient = (
                    (packed_total >> (lane_width * lane)) & mask
                ) % prime
                if coefficient:
                    lane_records[lane].append([list(exponent), coefficient])
        reference_checks = []
        for lane, profile in enumerate(profiles):
            records = lane_records[lane]
            non_scaleless = [
                record
                for record in records
                if stage_a.route_scaleless_class(record[0]) is None
            ]
            check_performed = (
                weights.direction_index in sample_directions
                and lane in sample_lanes
            )
            if check_performed:
                scalar_reference = _scalar_reference_expand(
                    grouped=grouped,
                    kernel_keys=structure.kernel_keys,
                    packed_polynomials=packed_polynomials,
                    lane=lane,
                    lane_width=lane_width,
                    prime=prime,
                )
                if scalar_reference != records:
                    raise StageSAll207PhysicalHelicityProfileMatrixError(
                        "packed lane differs from scalar reference"
                    )
            reference_checks.append(
                {
                    "profile_index": profile.profile_index,
                    "performed": check_performed,
                    "passed": True if check_performed else None,
                }
            )
            profile_maps.append(
                {
                    "profile_index": profile.profile_index,
                    "direction_index": weights.direction_index,
                    "upstream_direction_sha256": weights.upstream_direction_sha256,
                    "scalar_exponent_nonzero_record_count": len(records),
                    "scalar_exponent_records": records,
                    "scalar_exponent_records_sha256": canonical_json_hash(records),
                    "route_scaleless_record_count": len(records)
                    - len(non_scaleless),
                    "non_scaleless_actual_record_count": len(non_scaleless),
                    "non_scaleless_actual_records_sha256": canonical_json_hash(
                        non_scaleless
                    ),
                    "first_non_scaleless_actual_row_witness": (
                        {
                            "exponent": non_scaleless[0][0],
                            "coefficient_mod_prime": non_scaleless[0][1],
                        }
                        if non_scaleless
                        else None
                    ),
                    "lane_pack_scalar_reference_checked": check_performed,
                }
            )
        prime_summaries.append(
            {
                "prime_index": prime_index,
                "prime": prime,
                "grouped_kernel_nonzero_count": len(grouped),
                "packed_polynomial_update_count": update_count,
                "maximum_contributions_to_one_output_row": max_contributions,
                "lane_width_bits": lane_width,
                "no_cross_lane_carry": True,
                "arithmetic_field_isolated": True,
                "cross_prime_residues_consumed": False,
                "scalar_reference_checks": reference_checks,
            }
        )
    profile_maps.sort(key=lambda record: record["profile_index"])
    return {
        "direction_index": weights.direction_index,
        "stage_A_map_sha256": weights.stage_a_map_sha256,
        "upstream_direction_sha256": weights.upstream_direction_sha256,
        "support_chunk_count": len(weights.support_chunk_hashes),
        "support_chunk_sha256s_sha256": canonical_json_hash(
            list(weights.support_chunk_hashes)
        ),
        "support_record_count": weights.support_record_count,
        "direct_support_record_count": weights.direct_support_record_count,
        "blocked_support_record_count": weights.blocked_support_record_count,
        "prime_summaries": prime_summaries,
        "profile_maps": profile_maps,
    }


def _build_direction_task(direction_index: int) -> dict[str, Any]:
    return _expand_packed_direction(_scan_direction_weights(direction_index))


def _execute_direction_tasks(
    tasks: Sequence[int], workers: int
) -> list[dict[str, Any]]:
    """Return ordered results or propagate the first failure without a partial result."""

    if workers == 1:
        return [_build_direction_task(index) for index in tasks]
    context = multiprocessing.get_context("fork")
    executor = ProcessPoolExecutor(max_workers=workers, mp_context=context)
    futures = [executor.submit(_build_direction_task, index) for index in tasks]
    try:
        done, pending = wait(futures, return_when=FIRST_EXCEPTION)
        failure = next(
            (future.exception() for future in done if future.exception() is not None),
            None,
        )
        if failure is not None:
            for future in pending:
                future.cancel()
            raise failure
        results = [future.result() for future in futures]
    except BaseException:
        for future in futures:
            future.cancel()
        executor.shutdown(wait=True, cancel_futures=True)
        raise
    executor.shutdown(wait=True)
    return results


@dataclass(frozen=True, slots=True)
class _ComputedMatrix:
    profiles: tuple[Mapping[str, Any], ...]
    structure: Mapping[str, Any]
    profile_maps: tuple[Mapping[str, Any], ...]
    matrix: Mapping[str, Any]


def _structure_artifact(
    spec: Mapping[str, Any],
    spec_hash: str,
    roots: _FrozenRoots,
    structure: _DescriptorStructure,
    compilation: _PackedCompilation,
) -> dict[str, Any]:
    payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "selection_contract_raw_sha256": SELECTION_RAW_SHA256,
        "selection_contract_canonical_sha256": SELECTION_CANONICAL_SHA256,
        "Stage_A_descriptor_inventory_sha256": STAGE_A_DESCRIPTOR_SHA256,
        "descriptor_count": len(structure.descriptor_lookup),
        "direct_descriptor_count": structure.direct_count,
        "blocked_descriptor_count": structure.blocked_count,
        "direct_kernel_count": len(structure.kernel_keys),
        "direct_kernel_keys_sha256": canonical_json_hash(
            [
                [list(powers), combo_hash]
                for powers, combo_hash in structure.kernel_keys
            ]
        ),
        "external_prefactor_class_count": len(structure.prefactor_keys),
        "external_prefactor_classes_sha256": canonical_json_hash(
            [
                [_thaw(tree), _thaw(physical_s)]
                for tree, physical_s in structure.prefactor_keys
            ]
        ),
        "external_prefactor_values_by_prime_sha256": canonical_json_hash(
            [list(values) for values in compilation.prefactors_by_prime]
        ),
        "direct_tensor_signature_count": len(structure.direct_tensor_hashes),
        "direct_route_signature_count": len(structure.direct_route_hashes),
        "direct_combination_count": len(structure.direct_combo_hashes),
        "packed_combination_commitment_count_by_prime": list(
            compilation.packed_commitment_count_by_prime
        ),
        "packed_combination_commitments_sha256_by_prime": list(
            compilation.packed_commitments_sha256_by_prime
        ),
        "packed_polynomial_term_count_by_prime": list(
            compilation.packed_term_count_by_prime
        ),
        "tensor_zero_signature_count_by_profile": list(
            compilation.tensor_zero_counts_by_profile
        ),
        "combination_zero_count_by_profile": list(
            compilation.combination_zero_counts_by_profile
        ),
        "zero_tensor_or_combination_at_valid_profile_is_evidence_not_bad_point": True,
        "descriptor_pass_count": 1,
        "profile_count": 16,
        "prime_count": 2,
        "profiles_per_prime": 8,
        "lane_width_bits": spec["lane_pack_contract"]["lane_width_bits"],
        "descriptor_structure_shared_by_every_profile": True,
        "per_prime_arithmetic_isolated": True,
        "cross_prime_residue_mixing": False,
        "generic_tensor_theorem": False,
        "integration_reduction_backend_opened": False,
        "IBP_or_reduction_table_consumed": False,
    }
    return make_artifact(
        artifact_type=STRUCTURE_TYPE,
        spec_hash=spec_hash,
        payload=payload,
        upstream_hashes=[
            *_profile_upstreams(spec),
            *structure.descriptor_chunk_hashes,
            *(profile.artifact["content_hash"] for profile in roots.profiles),
        ],
    )


def _profile_map_artifact(
    *,
    spec: Mapping[str, Any],
    spec_hash: str,
    roots: _FrozenRoots,
    profile: _PhysicalProfile,
    direction_results: Sequence[Mapping[str, Any]],
    structure_hash: str,
    route_scaleless_inventory: frozenset[Exponent],
) -> dict[str, Any]:
    maps = [
        result["profile_maps"][profile.profile_index]
        for result in direction_results
    ]
    if [record["direction_index"] for record in maps] != list(range(207)):
        raise StageSAll207PhysicalHelicityProfileMatrixError(
            "per-profile direction map order changed"
        )
    union = sorted(
        {
            tuple(row[0])
            for direction_map in maps
            for row in direction_map["scalar_exponent_records"]
        }
    )
    non_scaleless = sorted(
        exponent
        for exponent in union
        if stage_a.route_scaleless_class(exponent) is None
    )
    observed_scaleless = frozenset(union) & route_scaleless_inventory
    missing_scaleless = sorted(route_scaleless_inventory - set(union))
    first_witness = None
    for direction_map in maps:
        witness = direction_map["first_non_scaleless_actual_row_witness"]
        if witness is not None:
            first_witness = {
                "profile_index": profile.profile_index,
                "direction_index": direction_map["direction_index"],
                "upstream_direction_sha256": direction_map[
                    "upstream_direction_sha256"
                ],
                **witness,
            }
            break
    payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "profile_index": profile.profile_index,
        "profile_sha256": profile.artifact["content_hash"],
        "prime_index": profile.prime_index,
        "lane_index": profile.lane_index,
        "profile_id": profile.artifact["payload"]["profile_id"],
        "prime": profile.profile.ops.prime,
        "seed": profile.artifact["payload"]["seed"],
        "parity_sheet": profile.parity_sheet,
        "helicity_id": profile.helicity_id,
        "helicities": list(profile.helicities),
        "direction_count": len(maps),
        "direction_maps": maps,
        "direction_maps_sha256": canonical_json_hash(maps),
        "actual_exponent_union_count": len(union),
        "actual_exponent_union_records": [list(value) for value in union],
        "actual_exponent_union_sha256": canonical_json_hash(
            [list(value) for value in union]
        ),
        "expected_route_scaleless_inventory_count": len(
            route_scaleless_inventory
        ),
        "observed_route_scaleless_inventory_count": len(observed_scaleless),
        "observed_route_scaleless_inventory_sha256": canonical_json_hash(
            [list(value) for value in sorted(observed_scaleless)]
        ),
        "missing_route_scaleless_inventory_count": len(missing_scaleless),
        "missing_route_scaleless_inventory_sha256": canonical_json_hash(
            [list(value) for value in missing_scaleless]
        ),
        "all_296_route_scaleless_rows_observed": not missing_scaleless,
        "non_scaleless_actual_union_count": len(non_scaleless),
        "non_scaleless_actual_union_sha256": canonical_json_hash(
            [list(value) for value in non_scaleless]
        ),
        "first_non_scaleless_actual_row_witness": first_witness,
        "all_207_actual_maps_complete": True,
        "finite_profile_only": True,
        "generic_tensor_theorem": False,
        "PIT_degree_bound": spec["PIT_contract"][
            "cleared_numerator_total_degree_upper_bound"
        ],
        "PIT_probability_boundary_is_conditional": True,
    }
    return make_artifact(
        artifact_type=PROFILE_MAPS_TYPE,
        spec_hash=spec_hash,
        payload=payload,
        upstream_hashes=[
            profile.artifact["content_hash"],
            structure_hash,
            roots.stage_a_batch["content_hash"],
        ],
    )


def _compute_full_matrix(
    spec: Mapping[str, Any],
    *,
    stage_a_artifact_root: Path,
    worker_count: int,
) -> _ComputedMatrix:
    spec_hash = stage_spec_hash(spec)
    execution_environment = _execution_environment(spec)
    roots = _load_frozen_roots(
        spec, stage_a_artifact_root=stage_a_artifact_root
    )
    structure = _scan_descriptor_structure_once(spec, roots)
    compilation = _compile_packed_polynomials(spec, structure, roots)
    structure_artifact = _structure_artifact(
        spec, spec_hash, roots, structure, compilation
    )
    _set_worker_state(
        spec=spec,
        structure=structure,
        compilation=compilation,
        roots=roots,
        stage_a_root=stage_a_artifact_root,
    )
    tasks = list(range(207))
    workers = min(max(1, worker_count), len(tasks), os.cpu_count() or 1)
    direction_results = _execute_direction_tasks(tasks, workers)
    direction_results.sort(key=lambda record: record["direction_index"])
    if [record["direction_index"] for record in direction_results] != tasks:
        raise StageSAll207PhysicalHelicityProfileMatrixError(
            "direction result matrix is incomplete"
        )
    inventory = stage_a.generate_pre_registered_472_inventory(
        roots.stage_a_spec["pre_registered_472_structural_inventory"]
    )
    route_scaleless = frozenset(
        exponent
        for exponent in inventory
        if stage_a.route_scaleless_class(exponent) is not None
    )
    if len(route_scaleless) != 296:
        raise StageSAll207PhysicalHelicityProfileMatrixError(
            "Stage-A 296-row route-scaleless inventory changed"
        )
    profile_artifacts = tuple(profile.artifact for profile in roots.profiles)
    profile_maps = tuple(
        _profile_map_artifact(
            spec=spec,
            spec_hash=spec_hash,
            roots=roots,
            profile=profile,
            direction_results=direction_results,
            structure_hash=structure_artifact["content_hash"],
            route_scaleless_inventory=route_scaleless,
        )
        for profile in roots.profiles
    )
    first_witness = next(
        (
            artifact["payload"]["first_non_scaleless_actual_row_witness"]
            for artifact in profile_maps
            if artifact["payload"]["first_non_scaleless_actual_row_witness"]
            is not None
        ),
        None,
    )
    support_total = sum(
        record["support_record_count"] for record in direction_results
    )
    reference_checks = [
        check
        for result in direction_results
        for prime_summary in result["prime_summaries"]
        for check in prime_summary["scalar_reference_checks"]
        if check["performed"]
    ]
    if (
        support_total != 48_717_945
        or len(reference_checks)
        != len(spec["execution"]["scalar_reference_direction_indices"])
        * len(spec["execution"]["scalar_reference_lane_indices"])
        * 2
        or any(check["passed"] is not True for check in reference_checks)
    ):
        raise StageSAll207PhysicalHelicityProfileMatrixError(
            "global support closure or scalar-reference audit changed"
        )
    per_profile_summary = [
        {
            "profile_index": artifact["payload"]["profile_index"],
            "profile_maps_sha256": artifact["content_hash"],
            "actual_exponent_union_count": artifact["payload"][
                "actual_exponent_union_count"
            ],
            "all_296_route_scaleless_rows_observed": artifact["payload"][
                "all_296_route_scaleless_rows_observed"
            ],
            "non_scaleless_actual_union_count": artifact["payload"][
                "non_scaleless_actual_union_count"
            ],
            "first_non_scaleless_actual_row_witness": artifact["payload"][
                "first_non_scaleless_actual_row_witness"
            ],
        }
        for artifact in profile_maps
    ]
    outcome = (
        "FINITE_PROFILE_NON_SCALELESS_ACTUAL_ROW_WITNESS_FOUND"
        if first_witness is not None
        else "FINITE_16_PROFILE_SCALELESS_ONLY_EVIDENCE_GENERIC_THEOREM_BLOCKED"
    )
    matrix_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "outcome": outcome,
        "selection_contract_sha256": SELECTION_CANONICAL_SHA256,
        "Stage_A_batch_sha256": roots.stage_a_batch["content_hash"],
        "descriptor_structure_sha256": structure_artifact["content_hash"],
        "profile_count": len(profile_artifacts),
        "profile_sha256s": [
            artifact["content_hash"] for artifact in profile_artifacts
        ],
        "profile_sha256s_sha256": canonical_json_hash(
            [artifact["content_hash"] for artifact in profile_artifacts]
        ),
        "profile_maps_sha256s": [
            artifact["content_hash"] for artifact in profile_maps
        ],
        "profile_maps_sha256s_sha256": canonical_json_hash(
            [artifact["content_hash"] for artifact in profile_maps]
        ),
        "per_profile_summary": per_profile_summary,
        "per_profile_summary_sha256": canonical_json_hash(per_profile_summary),
        "direction_count": len(direction_results),
        "support_pass_count": 1,
        "execution_environment": execution_environment,
        "per_prime_arithmetic_isolated": True,
        "cross_prime_residue_mixing": False,
        "worker_failure_aborts_whole_batch_before_any_artifact_store": True,
        "pending_futures_cancelled_on_first_worker_failure": True,
        "support_record_total": support_total,
        "direction_support_summaries_sha256": canonical_json_hash(
            [
                {
                    key: result[key]
                    for key in (
                        "direction_index",
                        "stage_A_map_sha256",
                        "upstream_direction_sha256",
                        "support_chunk_count",
                        "support_chunk_sha256s_sha256",
                        "support_record_count",
                        "direct_support_record_count",
                        "blocked_support_record_count",
                        "prime_summaries",
                    )
                }
                for result in direction_results
            ]
        ),
        "scalar_reference_equivalence_check_count": len(reference_checks),
        "all_lane_pack_scalar_reference_checks_passed": True,
        "first_non_scaleless_actual_row_witness": first_witness,
        "profile_count_with_non_scaleless_actual_union": sum(
            summary["non_scaleless_actual_union_count"] > 0
            for summary in per_profile_summary
        ),
        "profile_count_with_complete_296_route_scaleless_coverage": sum(
            summary["all_296_route_scaleless_rows_observed"]
            for summary in per_profile_summary
        ),
        "PIT_contract": dict(spec["PIT_contract"]),
        "finite_profiles_promoted_to_unconditional_generic_claim": False,
        "generic_tensor_theorem_complete": False,
        "integration_reduction_backend_opened": False,
        "IBP_or_reduction_table_consumed": False,
        "claim_boundary": dict(spec["claim_boundary"]),
    }
    matrix = make_artifact(
        artifact_type=MATRIX_TYPE,
        spec_hash=spec_hash,
        payload=matrix_payload,
        upstream_hashes=[
            structure_artifact["content_hash"],
            *[artifact["content_hash"] for artifact in profile_maps],
            *_profile_upstreams(spec),
        ],
    )
    return _ComputedMatrix(
        profile_artifacts,
        structure_artifact,
        profile_maps,
        matrix,
    )


def pilot_stage_s_all207_physical_helicity_profile_matrix(
    *,
    direction_indices: Sequence[int] = (0,),
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    stage_a_artifact_root: str | Path = DEFAULT_STAGE_A_ARTIFACT_ROOT,
) -> dict[str, Any]:
    """Run an in-memory, no-store frozen-profile pilot on selected directions."""

    indices = tuple(direction_indices)
    if (
        not indices
        or tuple(sorted(set(indices))) != indices
        or any(type(index) is not int or not 0 <= index < 207 for index in indices)
    ):
        raise StageSAll207PhysicalHelicityProfileMatrixError(
            "pilot directions must be sorted unique indices in [0,206]"
        )
    spec = load_stage_spec(spec_path)
    execution_environment = _execution_environment(spec)
    pilot_spec = json.loads(canonical_json_bytes(spec).decode("utf-8"))
    pilot_spec["execution"]["scalar_reference_direction_indices"] = list(indices)
    pilot_spec["execution"]["scalar_reference_lane_indices"] = list(range(8))
    stage_a_root = Path(stage_a_artifact_root).resolve(strict=True)
    roots = _load_frozen_roots(spec, stage_a_artifact_root=stage_a_root)
    structure = _scan_descriptor_structure_once(spec, roots)
    prefactors = _external_prefactors_by_prime(structure, roots)
    empty = _PackedCompilation(
        prefactors,
        ({}, {}),
        (0, 0),
        (canonical_json_hash([]), canonical_json_hash([])),
        (0, 0),
        (0,) * 16,
        (0,) * 16,
    )
    _set_worker_state(
        spec=pilot_spec,
        structure=structure,
        compilation=empty,
        roots=roots,
        stage_a_root=stage_a_root,
    )
    weights = [_scan_direction_weights(index) for index in indices]
    reachable_combos = {
        structure.kernel_keys[kernel_id][1]
        for record in weights
        for grouped in record.grouped_weights_by_prime
        for kernel_id in grouped
    }
    compilation = _compile_packed_polynomials(
        pilot_spec,
        structure,
        roots,
        combo_hashes=reachable_combos,
    )
    _set_worker_state(
        spec=pilot_spec,
        structure=structure,
        compilation=compilation,
        roots=roots,
        stage_a_root=stage_a_root,
    )
    results = [_expand_packed_direction(record) for record in weights]
    non_scaleless_witnesses = [
        {
            "profile_index": profile_map["profile_index"],
            "direction_index": result["direction_index"],
            **profile_map["first_non_scaleless_actual_row_witness"],
        }
        for result in results
        for profile_map in result["profile_maps"]
        if profile_map["first_non_scaleless_actual_row_witness"] is not None
    ]
    return {
        "ok": True,
        "status": STATUS,
        "execution_environment": execution_environment,
        "selection_contract_sha256": SELECTION_CANONICAL_SHA256,
        "direction_indices": list(indices),
        "profile_count": 16,
        "reachable_combination_count": len(reachable_combos),
        "packed_term_count_by_prime": list(
            compilation.packed_term_count_by_prime
        ),
        "support_record_count": sum(
            result["support_record_count"] for result in results
        ),
        "lane_pack_scalar_reference_check_count": len(indices) * 16,
        "all_lane_pack_scalar_reference_checks_passed": True,
        "per_prime_arithmetic_isolated": True,
        "cross_prime_residue_mixing": False,
        "non_scaleless_actual_row_witness_count": len(
            non_scaleless_witnesses
        ),
        "first_non_scaleless_actual_row_witness": (
            non_scaleless_witnesses[0] if non_scaleless_witnesses else None
        ),
        "per_direction_profile_row_counts": [
            {
                "direction_index": result["direction_index"],
                "row_counts": [
                    profile_map["scalar_exponent_nonzero_record_count"]
                    for profile_map in result["profile_maps"]
                ],
                "non_scaleless_counts": [
                    profile_map["non_scaleless_actual_record_count"]
                    for profile_map in result["profile_maps"]
                ],
            }
            for result in results
        ],
        "artifacts_written": 0,
        "finite_profiles_promoted_to_generic_theorem": False,
    }


def _atomic_store(root: Path, artifact: Mapping[str, Any]) -> Path:
    content_hash = verify_artifact(artifact)
    path = root / artifact["artifact_type"] / f"{content_hash}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = canonical_json_bytes(dict(artifact)) + b"\n"
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(temporary, path)
        except FileExistsError:
            existing = read_artifact(path, expected_content_hash=content_hash)
            if canonical_json_bytes(existing) != canonical_json_bytes(
                dict(artifact)
            ):
                raise StageSAll207PhysicalHelicityProfileMatrixError(
                    f"immutable CAS conflict at {path}"
                )
    finally:
        temporary.unlink(missing_ok=True)
    return path


def _all_components(computed: _ComputedMatrix) -> list[Mapping[str, Any]]:
    return [
        *computed.profiles,
        computed.structure,
        *computed.profile_maps,
        computed.matrix,
    ]


def _store_computed(root: Path, computed: _ComputedMatrix) -> None:
    for artifact in _all_components(computed):
        _atomic_store(root, artifact)


def _verify_stored(
    root: Path, computed: _ComputedMatrix, spec_hash: str
) -> None:
    for expected in _all_components(computed):
        stored = _read_typed(
            root,
            expected["artifact_type"],
            expected["content_hash"],
            spec_hash,
        )
        if canonical_json_bytes(stored) != canonical_json_bytes(dict(expected)):
            raise StageSAll207PhysicalHelicityProfileMatrixError(
                "stored matrix component differs from live regeneration"
            )


def build_stage_s_all207_physical_helicity_profile_matrix(
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    stage_a_artifact_root: str | Path = DEFAULT_STAGE_A_ARTIFACT_ROOT,
    worker_count: int | None = None,
) -> dict[str, Any]:
    resolved_spec = Path(spec_path).resolve(strict=True)
    frozen_spec = resolved_spec.read_bytes()
    cwd = Path.cwd().resolve(strict=False)
    spec = load_stage_spec(resolved_spec)
    workers = (
        spec["execution"]["direction_worker_count"]
        if worker_count is None
        else worker_count
    )
    computed = _compute_full_matrix(
        spec,
        stage_a_artifact_root=Path(stage_a_artifact_root).resolve(strict=True),
        worker_count=workers,
    )
    if (
        Path.cwd().resolve(strict=False) != cwd
        or resolved_spec.read_bytes() != frozen_spec
    ):
        raise StageSAll207PhysicalHelicityProfileMatrixError(
            "CWD or StageSpec changed during matrix build"
        )
    output = Path(artifact_root).resolve(strict=False)
    _store_computed(output, computed)
    payload = computed.matrix["payload"]
    return {
        "ok": True,
        "status": STATUS,
        "execution_environment": payload["execution_environment"],
        "matrix_sha256": computed.matrix["content_hash"],
        "profile_count": payload["profile_count"],
        "direction_count": payload["direction_count"],
        "outcome": payload["outcome"],
        "profile_count_with_non_scaleless_actual_union": payload[
            "profile_count_with_non_scaleless_actual_union"
        ],
        "profile_count_with_complete_296_route_scaleless_coverage": payload[
            "profile_count_with_complete_296_route_scaleless_coverage"
        ],
        "first_non_scaleless_actual_row_witness": payload[
            "first_non_scaleless_actual_row_witness"
        ],
        "formal_CAS_promotion_authorized": False,
        "worker_failure_aborts_whole_batch_before_any_artifact_store": True,
        "generic_tensor_theorem_complete": False,
    }


def replay_stage_s_all207_physical_helicity_profile_matrix(
    matrix_sha256: str,
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    stage_a_artifact_root: str | Path = DEFAULT_STAGE_A_ARTIFACT_ROOT,
    worker_count: int | None = None,
) -> dict[str, Any]:
    matrix_sha256 = _require_hash(matrix_sha256, "matrix")
    resolved_spec = Path(spec_path).resolve(strict=True)
    frozen_spec = resolved_spec.read_bytes()
    cwd = Path.cwd().resolve(strict=False)
    spec = load_stage_spec(resolved_spec)
    spec_hash = stage_spec_hash(spec)
    workers = (
        spec["execution"]["direction_worker_count"]
        if worker_count is None
        else worker_count
    )
    expected = _compute_full_matrix(
        spec,
        stage_a_artifact_root=Path(stage_a_artifact_root).resolve(strict=True),
        worker_count=workers,
    )
    if expected.matrix["content_hash"] != matrix_sha256:
        raise StageSAll207PhysicalHelicityProfileMatrixError(
            "requested matrix differs from live regeneration"
        )
    output = Path(artifact_root).resolve(strict=True)
    _verify_stored(output, expected, spec_hash)
    if (
        Path.cwd().resolve(strict=False) != cwd
        or resolved_spec.read_bytes() != frozen_spec
    ):
        raise StageSAll207PhysicalHelicityProfileMatrixError(
            "CWD or StageSpec changed during matrix replay"
        )
    payload = expected.matrix["payload"]
    clean = make_artifact(
        artifact_type=CLEAN_REPLAY_TYPE,
        spec_hash=spec_hash,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": STATUS,
            "matrix_sha256": matrix_sha256,
            "execution_environment": payload["execution_environment"],
            "all_16_profiles_live_regenerated": True,
            "descriptor_dictionary_scanned_once": True,
            "all_207_direction_supports_live_rescanned_once": True,
            "all_3312_profile_direction_maps_rebuilt_byte_identical": True,
            "all_lane_pack_scalar_reference_checks_replayed": True,
            "outcome": payload["outcome"],
            "first_non_scaleless_actual_row_witness": payload[
                "first_non_scaleless_actual_row_witness"
            ],
            "finite_profiles_promoted_to_unconditional_generic_claim": False,
            "generic_tensor_theorem_complete": False,
            "formal_CAS_promotion_authorized": False,
        },
        upstream_hashes=[matrix_sha256, *_profile_upstreams(spec)],
    )
    _atomic_store(output, clean)
    return {
        "ok": True,
        "status": STATUS,
        "execution_environment": payload["execution_environment"],
        "matrix_sha256": matrix_sha256,
        "clean_replay_sha256": clean["content_hash"],
        "outcome": payload["outcome"],
        "formal_CAS_promotion_authorized": False,
        "generic_tensor_theorem_complete": False,
    }


__all__ = [
    "BLOCKER_TYPE",
    "CLEAN_REPLAY_TYPE",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_SELECTION_PATH",
    "DEFAULT_SPEC_PATH",
    "DEFAULT_STAGE_A_ARTIFACT_ROOT",
    "MATRIX_TYPE",
    "PROFILE_MAPS_TYPE",
    "PROFILE_TYPE",
    "STATUS",
    "STRUCTURE_TYPE",
    "StageSAll207PhysicalHelicityProfileMatrixError",
    "build_stage_s_all207_physical_helicity_profile_matrix",
    "load_selection_contract",
    "load_stage_spec",
    "pilot_stage_s_all207_physical_helicity_profile_matrix",
    "replay_stage_s_all207_physical_helicity_profile_matrix",
    "stage_spec_hash",
]
