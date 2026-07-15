"""Compose the finite 16-profile Stage-S matrix with Stage-B and P_LSZ.

The formal physical-helicity matrix is the mandatory first input.  All 35
objects and every one of the 16 x 207 maps are validated, and each profile's
296-row union is independently rebuilt, before a Stage-B artifact root may be
resolved.  This module never opens a raw DynamicKira path: it consumes only
the already-formal Stage-B raw/table/route witnesses after that barrier.

The conclusion is bounded to the 16 pre-registered physical profiles.  It is
not a generic-helicity theorem, an unqualified kernel theorem, or a full
numerator certificate.
"""

from __future__ import annotations

import ast
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
import json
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
from . import stage_s_all207_physical_helicity_profile_matrix as matrix_stage


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / (
    "specs/"
    "stage_s_all207_physical_helicity_bounded_lsz_dimreg_quotient_composition_5pt.yaml"
)
DEFAULT_ARTIFACT_ROOT = Path(
    "artifacts/stage-s-all207-physical-helicity-bounded-lsz-dimreg-quotient-composition"
)
DEFAULT_MATRIX_ARTIFACT_ROOT = ROOT / (
    "artifacts/stage-s-all207-physical-helicity-profile-matrix"
)
DEFAULT_STAGE_B_ARTIFACT_ROOT = ROOT / (
    "artifacts/stage-s-all207-fixed-profile-lsz-dimreg-quotient"
)
DEFAULT_LSZ_ARTIFACT_ROOT = ROOT / "artifacts/stage-s-lsz-zero-tree-projection"

STAGE_ID = (
    "5pt-stage-s-all207-physical-helicity-bounded-lsz-dimreg-quotient-"
    "composition-v1"
)
STATUS = (
    "S_ALL207_16_PROFILE_LSZ_DIMREG_QUOTIENT_ZERO_GENERIC_UNQUALIFIED_PENDING"
)

MATRIX_AUDIT_TYPE = "StageSAll207PhysicalHelicityMatrixConsumptionAudit"
DIRECTION_COMPOSITION_TYPE = (
    "StageSAll207PhysicalHelicityDirectionLSZDimregQuotientComposition"
)
PROFILE_COMPOSITION_TYPE = (
    "StageSAll207PhysicalHelicityProfileLSZDimregQuotientComposition"
)
BLOCKER_TYPE = "StageSAll207PhysicalHelicityBoundedExtensionBlocker"
CERTIFICATE_TYPE = (
    "StageSAll207PhysicalHelicityBoundedLSZDimregQuotientCompositionCertificate"
)
CLEAN_REPLAY_TYPE = (
    "StageSAll207PhysicalHelicityBoundedLSZDimregQuotientCompositionCleanReplay"
)

MATRIX_SPEC_RAW_SHA256 = (
    "a3b4cff414fa4b148ecd9d955f215e2cf6971c19377b4f751790c5e05748737e"
)
MATRIX_SPEC_SHA256 = (
    "6322b3db599e2e9a28baf23f8d8af2b8c212eb203885e871e667323b07901d5d"
)
MATRIX_SHA256 = (
    "810530f0445df9da586402237bdd402d3238a9b557cfd4e1b3e03cd5dc98ced6"
)
MATRIX_CLEAN_SHA256 = (
    "f25f44147667af9756202086a4511cb28dab24da9a76f2399145bd6c85bc883a"
)
MATRIX_MANIFEST_SHA256 = (
    "3765901f98372650f71d4af068c82459f2eaff13951633c5392c8c9ef2b35d47"
)

STAGE_B_SPEC_RAW_SHA256 = (
    "f820adafc69f8f50dea68b5b0337f53f2ac3ec91451b151edcf83d60d1e438dc"
)
STAGE_B_SPEC_SHA256 = (
    "cc85365103eb37d2564d8cf41a9da0ce39b27bb4fef19038dc7b3846cda48150"
)
STAGE_B_CERTIFICATE_SHA256 = (
    "b0f46add9b01a8f8ae9d73ccc9697d23e44acb4ed4652d349cb74c1b1940174f"
)
STAGE_B_CLEAN_SHA256 = (
    "0e09b69c5067e2ccf97e1240ec2839b938eb2d76a18567c59d1babc53c194baa"
)
STAGE_B_MAP_AUDIT_SHA256 = (
    "c8277c8a906b85b7e65a0ca6220a6ffecd44a86038c0a9846f36ad3928ed9a47"
)
STAGE_B_KIRA_WITNESS_SHA256 = (
    "530973557b099a6f1ba7a8ddf0c291a3577127164abfa5dd639c3b86059ea054"
)
STAGE_B_ROUTE_WITNESS_SHA256 = (
    "606c508dc5a5b78d474a152af6d51fd32607f451a7561fb4416d05512d78a4cd"
)
STAGE_B_BLOCKER_SHA256 = (
    "d59cad14bf6154fb4ce3888b0b7f18b2cf5ff107aabd0b82c9fb080cf9643e8b"
)
STAGE_B_MANIFEST_SHA256 = (
    "1200dff46bf6dcbad5ca53a7c70a63c3aeab00aff5c46c1c2cf1c43cd0925a6d"
)

LSZ_SPEC_RAW_SHA256 = (
    "688935c3b87591087a4298813086ed4444af6eebf811225ee316294f8a043585"
)
LSZ_SPEC_SHA256 = (
    "22e55f18a6395bb02720f76e283abad7ede82a7db7b1026fefea352057df27ad"
)
LSZ_CERTIFICATE_SHA256 = (
    "344acd52f185bcb16fb1d2c919b01f14a6c90d147ad11b9426a7a0237eb6c51b"
)
LSZ_CLEAN_SHA256 = (
    "c457e361ed6353eb86e6fcba29cad7de308f93dc0afbebc9b36739df24364e89"
)

ACTUAL_UNION_SHA256 = (
    "53e7edb2ca5adda2aff43bb4ac7a77dc30fdafbd7854fdff26af32c23adb9ef3"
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


class StageSAll207PhysicalHelicityBoundedCompositionError(ValueError):
    """A formal input, barrier, row witness, or bounded claim changed."""


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(k, str) for k in value):
        raise StageSAll207PhysicalHelicityBoundedCompositionError(
            f"{label} must be an object"
        )
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise StageSAll207PhysicalHelicityBoundedCompositionError(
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
        raise StageSAll207PhysicalHelicityBoundedCompositionError(
            f"{label} must be a lowercase SHA-256"
        )
    return value


def _source_sha256(relative: str) -> str:
    try:
        return sha256((ROOT / relative).read_bytes()).hexdigest()
    except OSError as exc:
        raise StageSAll207PhysicalHelicityBoundedCompositionError(
            f"cannot read source pin {relative}: {exc}"
        ) from exc


def _imported_modules(source: str) -> set[str]:
    tree = ast.parse(source)
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
    return modules


def stage_spec_hash(spec: Mapping[str, Any]) -> str:
    scientific = json.loads(canonical_json_bytes(dict(spec)).decode("utf-8"))
    scientific.pop("execution", None)
    return canonical_json_hash(scientific)


def _expected_claim_boundary() -> dict[str, Any]:
    return {
        "status": STATUS,
        "S_layer_16_pre_registered_profiles_quotient_complete": True,
        "all_3312_profile_direction_compositions_zero": True,
        "each_profile_current_207_dimensional_kernel_eliminated": True,
        "all_296_rows_raw_and_normalized_kira_zero": True,
        "all_296_rows_independently_dimreg_scaleless": True,
        "all_zero_tree_support_projected_by_helicity_independent_P_LSZ": True,
        "PIT_probability_boundary_is_conditional": True,
        "coefficient_bad_prime_divisibility_risk_covered": False,
        "DynamicKira_raw_path_opened_by_composition": False,
        "GF1000033_nonzero_coefficients_consumed": False,
        "cross_prime_arithmetic_performed": False,
        "formal_external_graphs_called_scaleless_or_IBP_zero": False,
        "finite_profiles_promoted_to_unconditional_generic_claim": False,
        "generic_profile_or_helicity_inventory_complete": False,
        "generic_or_unqualified_207_dimensional_kernel_eliminated": False,
        "MHV_physical_amplitude_authorized": False,
        "full_integration_complete": False,
        "known_numerator_formula_or_benchmark_consumed": False,
        "scientific_full_numerator_certificate": False,
    }


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    required = {
        "schema_version",
        "stage_id",
        "scope",
        "source_pins",
        "upstream_matrix",
        "upstream_stage_B",
        "upstream_lsz_projection",
        "composition_contract",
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
        raise StageSAll207PhysicalHelicityBoundedCompositionError(
            "bounded-composition StageSpec identity/schema changed"
        )
    pins = _mapping(spec["source_pins"], "source pins")
    for key in ("module", "script", "artifact_dag", "matrix_module"):
        path = pins.get(f"{key}_path")
        digest = pins.get(f"{key}_sha256")
        if (
            not isinstance(path, str)
            or _source_sha256(path) != _require_hash(digest, f"{key} source")
        ):
            raise StageSAll207PhysicalHelicityBoundedCompositionError(
                f"source pin changed: {key}"
            )
    source = (ROOT / pins["module_path"]).read_text(encoding="utf-8")
    forbidden = set(_sequence(pins["forbidden_production_imports"], "forbidden"))
    if _imported_modules(source) & forbidden:
        raise StageSAll207PhysicalHelicityBoundedCompositionError(
            "forbidden production import opened"
        )

    matrix = _mapping(spec["upstream_matrix"], "matrix upstream")
    if (
        matrix.get("stage_spec_raw_sha256") != MATRIX_SPEC_RAW_SHA256
        or matrix.get("stage_spec_sha256") != MATRIX_SPEC_SHA256
        or matrix.get("matrix_sha256") != MATRIX_SHA256
        or matrix.get("clean_replay_sha256") != MATRIX_CLEAN_SHA256
        or matrix.get("formal_manifest_sha256") != MATRIX_MANIFEST_SHA256
        or matrix.get("formal_object_count") != 35
        or matrix.get("formal_payload_bytes") != 8_509_559
        or matrix.get("profile_count") != 16
        or matrix.get("direction_count_per_profile") != 207
        or matrix.get("profile_direction_map_count") != 3_312
        or matrix.get("actual_union_count_per_profile") != 296
        or matrix.get("actual_union_sha256") != ACTUAL_UNION_SHA256
    ):
        raise StageSAll207PhysicalHelicityBoundedCompositionError(
            "formal matrix boundary changed"
        )

    stage_b = _mapping(spec["upstream_stage_B"], "Stage-B upstream")
    if (
        stage_b.get("stage_spec_raw_sha256") != STAGE_B_SPEC_RAW_SHA256
        or stage_b.get("stage_spec_sha256") != STAGE_B_SPEC_SHA256
        or stage_b.get("certificate_sha256") != STAGE_B_CERTIFICATE_SHA256
        or stage_b.get("clean_replay_sha256") != STAGE_B_CLEAN_SHA256
        or stage_b.get("map_audit_sha256") != STAGE_B_MAP_AUDIT_SHA256
        or stage_b.get("kira_witness_sha256") != STAGE_B_KIRA_WITNESS_SHA256
        or stage_b.get("route_witness_sha256") != STAGE_B_ROUTE_WITNESS_SHA256
        or stage_b.get("blocker_sha256") != STAGE_B_BLOCKER_SHA256
        or stage_b.get("formal_manifest_sha256") != STAGE_B_MANIFEST_SHA256
        or stage_b.get("formal_object_count") != 213
        or stage_b.get("actual_union_count") != 296
        or stage_b.get("actual_union_sha256") != ACTUAL_UNION_SHA256
        or stage_b.get("raw_table_and_route_witnesses_required_simultaneously")
        is not True
    ):
        raise StageSAll207PhysicalHelicityBoundedCompositionError(
            "formal Stage-B boundary changed"
        )

    lsz = _mapping(spec["upstream_lsz_projection"], "P_LSZ upstream")
    if (
        lsz.get("stage_spec_raw_sha256") != LSZ_SPEC_RAW_SHA256
        or lsz.get("stage_spec_sha256") != LSZ_SPEC_SHA256
        or lsz.get("certificate_sha256") != LSZ_CERTIFICATE_SHA256
        or lsz.get("clean_replay_sha256") != LSZ_CLEAN_SHA256
        or lsz.get("blocked_descriptor_count") != 906_315
        or lsz.get("residual_direction_projection_helicity_independent") is not True
    ):
        raise StageSAll207PhysicalHelicityBoundedCompositionError(
            "formal P_LSZ boundary changed"
        )

    composition = _mapping(spec["composition_contract"], "composition")
    if (
        composition.get("profile_count") != 16
        or composition.get("direction_count_per_profile") != 207
        or composition.get("direction_composition_count") != 3_312
        or composition.get("matrix_all_35_objects_validated_before_stage_B_open")
        is not True
        or composition.get("all_profile_unions_rebuilt_before_stage_B_open") is not True
        or composition.get("direct_branch")
        != "rowwise_StageB_raw_table_route_dimreg_zero"
        or composition.get("blocked_branch")
        != "helicity_independent_P_LSZ_graph_space_projection"
        or composition.get("rowwise_zero_precedes_profile_coefficient_arithmetic")
        is not True
    ):
        raise StageSAll207PhysicalHelicityBoundedCompositionError(
            "bounded composition contract changed"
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
        raise StageSAll207PhysicalHelicityBoundedCompositionError(
            "PIT claim boundary changed"
        )

    artifacts = _mapping(spec["artifact_plan"], "artifact plan")
    expected_types = {
        "matrix_audit_type": MATRIX_AUDIT_TYPE,
        "direction_composition_type": DIRECTION_COMPOSITION_TYPE,
        "profile_composition_type": PROFILE_COMPOSITION_TYPE,
        "blocker_type": BLOCKER_TYPE,
        "certificate_type": CERTIFICATE_TYPE,
        "clean_replay_type": CLEAN_REPLAY_TYPE,
    }
    if any(artifacts.get(key) != value for key, value in expected_types.items()):
        raise StageSAll207PhysicalHelicityBoundedCompositionError(
            "artifact type plan changed"
        )
    if (
        artifacts.get("direction_artifact_count") != 3_312
        or artifacts.get("profile_artifact_count") != 16
        or artifacts.get("content_addressed_create_once") is not True
        or artifacts.get("formal_CAS_promotion_authorized") is not False
    ):
        raise StageSAll207PhysicalHelicityBoundedCompositionError(
            "artifact count/promotion boundary changed"
        )

    execution = _mapping(spec["execution"], "execution")
    if (
        execution.get("repository_python_relative_path") != ".venv/bin/python"
        or execution.get("python_executable_recorded_in_run_results") is not True
        or execution.get("deterministic_profile_then_direction_order") is not True
        or execution.get("execution_tuning_excluded_from_scientific_hash") is not True
    ):
        raise StageSAll207PhysicalHelicityBoundedCompositionError(
            "execution boundary changed"
        )
    if dict(spec["claim_boundary"]) != _expected_claim_boundary():
        raise StageSAll207PhysicalHelicityBoundedCompositionError(
            "bounded claim boundary changed"
        )


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    try:
        parsed = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise StageSAll207PhysicalHelicityBoundedCompositionError(
            f"cannot read StageSpec: {exc}"
        ) from exc
    spec = dict(_mapping(parsed, "StageSpec"))
    validate_stage_spec(spec)
    return spec


def _execution_environment(spec: Mapping[str, Any]) -> dict[str, Any]:
    relative = spec["execution"]["repository_python_relative_path"]
    expected = (ROOT / relative).absolute()
    actual = Path(sys.executable).absolute()
    if actual != expected:
        raise StageSAll207PhysicalHelicityBoundedCompositionError(
            f"repository Python required: expected {expected}, got {actual}"
        )
    return {
        "python_executable": str(actual),
        "repository_python_relative_path": relative,
        "repository_python_required": True,
    }


def _strict_read(
    root: Path,
    artifact_type: str,
    content_hash: str,
    spec_hash: str,
) -> dict[str, Any]:
    artifact = read_artifact(
        root / artifact_type / f"{_require_hash(content_hash, artifact_type)}.json",
        expected_content_hash=content_hash,
    )
    if (
        set(artifact) != STRICT_ENVELOPE_KEYS
        or artifact["artifact_type"] != artifact_type
        or artifact["spec_hash"] != spec_hash
    ):
        raise StageSAll207PhysicalHelicityBoundedCompositionError(
            f"foreign or malformed {artifact_type}"
        )
    return artifact


def _cas_manifest(
    root: Path,
    *,
    expected_count: int,
    expected_bytes: int,
    expected_hash: str,
    expected_spec_hash: str,
) -> tuple[dict[tuple[str, str], dict[str, Any]], dict[str, int]]:
    paths = sorted(root.rglob("*.json"), key=lambda p: p.relative_to(root).as_posix())
    entries = []
    artifacts: dict[tuple[str, str], dict[str, Any]] = {}
    type_counts: Counter[str] = Counter()
    for path in paths:
        raw = path.read_bytes()
        artifact = read_artifact(path)
        content_hash = verify_artifact(artifact)
        relative = path.relative_to(root).as_posix()
        if (
            artifact["spec_hash"] != expected_spec_hash
            or relative
            != f"{artifact['artifact_type']}/{content_hash}.json"
            or (artifact["artifact_type"], content_hash) in artifacts
        ):
            raise StageSAll207PhysicalHelicityBoundedCompositionError(
                f"CAS path/spec collision at {relative}"
            )
        entries.append(
            {
                "path": relative,
                "sha256": sha256(raw).hexdigest(),
                "size_bytes": len(raw),
            }
        )
        artifacts[(artifact["artifact_type"], content_hash)] = artifact
        type_counts[artifact["artifact_type"]] += 1
    if (
        len(entries) != expected_count
        or sum(entry["size_bytes"] for entry in entries) != expected_bytes
        or canonical_json_hash(entries) != expected_hash
    ):
        raise StageSAll207PhysicalHelicityBoundedCompositionError(
            f"formal CAS manifest changed at {root}"
        )
    return artifacts, dict(type_counts)


def _as_exponent(value: Any, label: str) -> Exponent:
    values = _sequence(value, label)
    if len(values) != 5 or any(type(item) is not int for item in values):
        raise StageSAll207PhysicalHelicityBoundedCompositionError(
            f"{label} must contain five integers"
        )
    return tuple(values)  # type: ignore[return-value]


@dataclass(frozen=True, slots=True)
class _ProfileEvidence:
    profile_index: int
    prime: int
    profile_id: str
    parity_sheet: str
    helicity_id: str
    helicities: tuple[int, ...]
    profile_artifact: Mapping[str, Any]
    maps_artifact: Mapping[str, Any]
    union: tuple[Exponent, ...]
    directions: tuple[Mapping[str, Any], ...]


@dataclass(frozen=True, slots=True)
class _MatrixEvidence:
    matrix: Mapping[str, Any]
    clean: Mapping[str, Any]
    profiles: tuple[_ProfileEvidence, ...]
    audit: Mapping[str, Any]


def _consume_matrix_before_stage_b(
    spec: Mapping[str, Any],
    spec_hash: str,
    matrix_root: Path,
) -> _MatrixEvidence:
    """Complete the 35-object/3312-map barrier before Stage-B is resolvable."""

    artifacts, type_counts = _cas_manifest(
        matrix_root,
        expected_count=35,
        expected_bytes=8_509_559,
        expected_hash=MATRIX_MANIFEST_SHA256,
        expected_spec_hash=MATRIX_SPEC_SHA256,
    )
    expected_types = {
        matrix_stage.PROFILE_TYPE: 16,
        matrix_stage.STRUCTURE_TYPE: 1,
        matrix_stage.PROFILE_MAPS_TYPE: 16,
        matrix_stage.MATRIX_TYPE: 1,
        matrix_stage.CLEAN_REPLAY_TYPE: 1,
    }
    if type_counts != expected_types:
        raise StageSAll207PhysicalHelicityBoundedCompositionError(
            "formal matrix artifact-type partition changed"
        )
    matrix = artifacts[(matrix_stage.MATRIX_TYPE, MATRIX_SHA256)]
    clean = artifacts[(matrix_stage.CLEAN_REPLAY_TYPE, MATRIX_CLEAN_SHA256)]
    payload = _mapping(matrix["payload"], "matrix payload")
    clean_payload = _mapping(clean["payload"], "matrix clean payload")
    if (
        payload.get("profile_count") != 16
        or payload.get("direction_count") != 207
        or payload.get("support_record_total") != 48_717_945
        or payload.get("profile_count_with_complete_296_route_scaleless_coverage")
        != 16
        or payload.get("profile_count_with_non_scaleless_actual_union") != 0
        or payload.get("first_non_scaleless_actual_row_witness") is not None
        or payload.get("per_prime_arithmetic_isolated") is not True
        or payload.get("cross_prime_residue_mixing") is not False
        or payload.get("generic_tensor_theorem_complete") is not False
        or clean_payload.get("matrix_sha256") != MATRIX_SHA256
        or clean_payload.get("all_16_profiles_live_regenerated") is not True
        or clean_payload.get("all_207_direction_supports_live_rescanned_once")
        is not True
        or clean_payload.get("all_3312_profile_direction_maps_rebuilt_byte_identical")
        is not True
    ):
        raise StageSAll207PhysicalHelicityBoundedCompositionError(
            "formal matrix/clean claim boundary changed"
        )
    profile_hashes = list(_sequence(payload["profile_sha256s"], "profile hashes"))
    map_hashes = list(
        _sequence(payload["profile_maps_sha256s"], "profile-map hashes")
    )
    if len(profile_hashes) != 16 or len(map_hashes) != 16:
        raise StageSAll207PhysicalHelicityBoundedCompositionError(
            "formal matrix profile hash count changed"
        )

    profiles: list[_ProfileEvidence] = []
    total_maps = 0
    total_rows = 0
    union_commitments = []
    for profile_index, (profile_hash, map_hash) in enumerate(
        zip(profile_hashes, map_hashes)
    ):
        profile_artifact = artifacts[
            (matrix_stage.PROFILE_TYPE, _require_hash(profile_hash, "profile"))
        ]
        maps_artifact = artifacts[
            (matrix_stage.PROFILE_MAPS_TYPE, _require_hash(map_hash, "profile maps"))
        ]
        profile_payload = _mapping(profile_artifact["payload"], "profile payload")
        maps_payload = _mapping(maps_artifact["payload"], "profile maps payload")
        directions = tuple(
            _mapping(record, "profile direction map")
            for record in _sequence(maps_payload["direction_maps"], "direction maps")
        )
        if (
            profile_payload.get("profile_index") != profile_index
            or maps_payload.get("profile_index") != profile_index
            or maps_payload.get("profile_sha256") != profile_hash
            or maps_payload.get("direction_count") != 207
            or len(directions) != 207
            or [record.get("direction_index") for record in directions]
            != list(range(207))
            or maps_payload.get("actual_exponent_union_count") != 296
            or maps_payload.get("actual_exponent_union_sha256")
            != ACTUAL_UNION_SHA256
            or maps_payload.get("all_296_route_scaleless_rows_observed") is not True
            or maps_payload.get("non_scaleless_actual_union_count") != 0
            or maps_payload.get("first_non_scaleless_actual_row_witness") is not None
        ):
            raise StageSAll207PhysicalHelicityBoundedCompositionError(
                f"profile {profile_index} matrix boundary changed"
            )
        live_union: set[Exponent] = set()
        for direction_index, direction in enumerate(directions):
            records = list(
                _sequence(direction["scalar_exponent_records"], "scalar records")
            )
            if (
                direction.get("profile_index") != profile_index
                or direction.get("direction_index") != direction_index
                or direction.get("scalar_exponent_nonzero_record_count") != len(records)
                or direction.get("scalar_exponent_records_sha256")
                != canonical_json_hash(records)
                or direction.get("non_scaleless_actual_record_count") != 0
                or direction.get("first_non_scaleless_actual_row_witness") is not None
            ):
                raise StageSAll207PhysicalHelicityBoundedCompositionError(
                    f"profile/direction map changed: {profile_index}/{direction_index}"
                )
            parsed_records = []
            for row in records:
                pair = _sequence(row, "scalar row")
                if len(pair) != 2 or type(pair[1]) is not int:
                    raise StageSAll207PhysicalHelicityBoundedCompositionError(
                        "scalar row format changed"
                    )
                exponent = _as_exponent(pair[0], "scalar exponent")
                coefficient = pair[1]
                if not 0 < coefficient < profile_payload["prime"]:
                    raise StageSAll207PhysicalHelicityBoundedCompositionError(
                        "profile coefficient escaped its own field"
                    )
                parsed_records.append((exponent, coefficient))
                live_union.add(exponent)
            if parsed_records != sorted(parsed_records):
                raise StageSAll207PhysicalHelicityBoundedCompositionError(
                    "profile direction row order changed"
                )
            total_rows += len(records)
            total_maps += 1
        union = tuple(sorted(live_union))
        serialized_union = [list(exponent) for exponent in union]
        if (
            len(union) != 296
            or canonical_json_hash(serialized_union) != ACTUAL_UNION_SHA256
            or maps_payload.get("actual_exponent_union_records") != serialized_union
        ):
            raise StageSAll207PhysicalHelicityBoundedCompositionError(
                f"profile {profile_index} live union differs from frozen 296 rows"
            )
        union_commitments.append(
            {
                "profile_index": profile_index,
                "profile_sha256": profile_hash,
                "profile_maps_sha256": map_hash,
                "direction_count": 207,
                "actual_union_count": 296,
                "actual_union_sha256": ACTUAL_UNION_SHA256,
            }
        )
        profiles.append(
            _ProfileEvidence(
                profile_index,
                profile_payload["prime"],
                profile_payload["profile_id"],
                profile_payload["parity_sheet"],
                profile_payload["helicity_id"],
                tuple(profile_payload["helicities"]),
                profile_artifact,
                maps_artifact,
                union,
                directions,
            )
        )
    if total_maps != 3_312 or total_rows != 251_224:
        raise StageSAll207PhysicalHelicityBoundedCompositionError(
            "matrix map/row closure changed"
        )
    audit_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "formal_matrix_manifest_sha256": MATRIX_MANIFEST_SHA256,
        "formal_matrix_object_count": 35,
        "formal_matrix_payload_bytes": 8_509_559,
        "matrix_sha256": MATRIX_SHA256,
        "matrix_clean_replay_sha256": MATRIX_CLEAN_SHA256,
        "all_35_formal_matrix_objects_verified": True,
        "profile_count": 16,
        "profile_direction_map_count": total_maps,
        "profile_direction_nonzero_scalar_row_occurrence_count": total_rows,
        "profile_union_commitments": union_commitments,
        "profile_union_commitments_sha256": canonical_json_hash(union_commitments),
        "all_16_profile_unions_live_rebuilt_to_exact_296": True,
        "all_3312_maps_validated_before_stage_B_open": True,
        "stage_B_artifact_root_resolved_during_matrix_consumption": False,
        "DynamicKira_raw_path_opened_during_matrix_consumption": False,
        "execution_barrier": (
            "MATRIX_ALL_35_OBJECTS_AND_16x207_MAPS_VALIDATED_AND_ALL_PROFILE_"
            "UNIONS_REBUILT_BEFORE_STAGE_B_OR_DYNAMIC_KIRA_PATH_OPEN"
        ),
        "finite_profile_only": True,
        "generic_or_unqualified_claim": False,
    }
    audit = make_artifact(
        artifact_type=MATRIX_AUDIT_TYPE,
        spec_hash=spec_hash,
        payload=audit_payload,
        upstream_hashes=[MATRIX_SHA256, MATRIX_CLEAN_SHA256, *profile_hashes, *map_hashes],
    )
    return _MatrixEvidence(matrix, clean, tuple(profiles), audit)


def _load_yaml_pin(path: Path, raw_hash: str, scientific_hash: str) -> dict[str, Any]:
    try:
        raw = path.read_bytes()
        parsed = yaml.safe_load(raw.decode("utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise StageSAll207PhysicalHelicityBoundedCompositionError(
            f"cannot read upstream StageSpec {path}: {exc}"
        ) from exc
    if (
        sha256(raw).hexdigest() != raw_hash
        or not isinstance(parsed, dict)
        or canonical_json_hash(parsed) != scientific_hash
    ):
        raise StageSAll207PhysicalHelicityBoundedCompositionError(
            f"upstream StageSpec changed: {path}"
        )
    return parsed


@dataclass(frozen=True, slots=True)
class _StageBEvidence:
    certificate: Mapping[str, Any]
    clean: Mapping[str, Any]
    map_audit: Mapping[str, Any]
    kira_witness: Mapping[str, Any]
    route_witness: Mapping[str, Any]
    blocker: Mapping[str, Any]
    union: tuple[Exponent, ...]
    direction_commitments: tuple[Mapping[str, Any], ...]


def _consume_stage_b_after_matrix_audit(
    spec: Mapping[str, Any],
    matrix: _MatrixEvidence,
    stage_b_artifact_root: str | Path,
) -> _StageBEvidence:
    """Open only formal Stage-B artifacts after the complete matrix barrier."""

    audit_payload = _mapping(matrix.audit["payload"], "matrix audit payload")
    if (
        verify_artifact(matrix.audit) != matrix.audit["content_hash"]
        or audit_payload.get("all_35_formal_matrix_objects_verified") is not True
        or audit_payload.get("all_16_profile_unions_live_rebuilt_to_exact_296")
        is not True
        or audit_payload.get("all_3312_maps_validated_before_stage_B_open")
        is not True
        or audit_payload.get("stage_B_artifact_root_resolved_during_matrix_consumption")
        is not False
        or audit_payload.get("DynamicKira_raw_path_opened_during_matrix_consumption")
        is not False
        or audit_payload.get("execution_barrier")
        != (
            "MATRIX_ALL_35_OBJECTS_AND_16x207_MAPS_VALIDATED_AND_ALL_PROFILE_"
            "UNIONS_REBUILT_BEFORE_STAGE_B_OR_DYNAMIC_KIRA_PATH_OPEN"
        )
    ):
        raise StageSAll207PhysicalHelicityBoundedCompositionError(
            "Stage-B was not handed the completed immutable matrix audit"
        )

    _load_yaml_pin(
        ROOT / spec["upstream_stage_B"]["stage_spec_path"],
        STAGE_B_SPEC_RAW_SHA256,
        STAGE_B_SPEC_SHA256,
    )
    # The formal root is intentionally resolved only after the audit above.
    stage_b_root = Path(stage_b_artifact_root).resolve(strict=True)
    artifacts, type_counts = _cas_manifest(
        stage_b_root,
        expected_count=213,
        expected_bytes=1_087_733,
        expected_hash=STAGE_B_MANIFEST_SHA256,
        expected_spec_hash=STAGE_B_SPEC_SHA256,
    )
    expected_types = {
        "StageSAll207FormalMapConsumptionAudit": 1,
        "StageSAll207DynamicKira296ZeroWitness": 1,
        "StageSAll207CanonicalRoute296ScalelessWitness": 1,
        "StageSAll207FixedProfileDirectionQuotient": 207,
        "StageSAll207GenericProfileExtensionBlocker": 1,
        "StageSAll207FixedProfileLSZDimregQuotientCertificate": 1,
        "StageSAll207FixedProfileLSZDimregQuotientCleanReplay": 1,
    }
    if type_counts != expected_types:
        raise StageSAll207PhysicalHelicityBoundedCompositionError(
            "formal Stage-B artifact-type partition changed"
        )
    certificate = artifacts[
        (
            "StageSAll207FixedProfileLSZDimregQuotientCertificate",
            STAGE_B_CERTIFICATE_SHA256,
        )
    ]
    clean = artifacts[
        ("StageSAll207FixedProfileLSZDimregQuotientCleanReplay", STAGE_B_CLEAN_SHA256)
    ]
    map_audit = artifacts[
        ("StageSAll207FormalMapConsumptionAudit", STAGE_B_MAP_AUDIT_SHA256)
    ]
    kira = artifacts[
        ("StageSAll207DynamicKira296ZeroWitness", STAGE_B_KIRA_WITNESS_SHA256)
    ]
    route = artifacts[
        ("StageSAll207CanonicalRoute296ScalelessWitness", STAGE_B_ROUTE_WITNESS_SHA256)
    ]
    blocker = artifacts[
        ("StageSAll207GenericProfileExtensionBlocker", STAGE_B_BLOCKER_SHA256)
    ]
    certificate_payload = _mapping(certificate["payload"], "Stage-B certificate")
    clean_payload = _mapping(clean["payload"], "Stage-B clean replay")
    map_payload = _mapping(map_audit["payload"], "Stage-B map audit")
    kira_payload = _mapping(kira["payload"], "Stage-B Kira witness")
    route_payload = _mapping(route["payload"], "Stage-B route witness")
    if (
        certificate_payload.get("actual_scalar_exponent_union_count") != 296
        or certificate_payload.get("actual_scalar_exponent_union_sha256")
        != ACTUAL_UNION_SHA256
        or certificate_payload.get("map_consumption_audit_sha256")
        != STAGE_B_MAP_AUDIT_SHA256
        or certificate_payload.get("dynamic_kira_296_zero_witness_sha256")
        != STAGE_B_KIRA_WITNESS_SHA256
        or certificate_payload.get("canonical_route_296_scaleless_witness_sha256")
        != STAGE_B_ROUTE_WITNESS_SHA256
        or certificate_payload.get("LSZ_zero_tree_projection_certificate_sha256")
        != LSZ_CERTIFICATE_SHA256
        or certificate_payload.get("LSZ_zero_tree_projection_clean_replay_sha256")
        != LSZ_CLEAN_SHA256
        or certificate_payload.get("direction_quotient_count") != 207
        or clean_payload.get("certificate_sha256") != STAGE_B_CERTIFICATE_SHA256
        or clean_payload.get("all_207_direction_quotients_rebuilt_byte_identical")
        is not True
        or clean_payload.get(
            "actual_296_union_and_every_direction_subset_live_revalidated"
        )
        is not True
        or clean_payload.get("all_296_raw_literal_zero_rules_live_reparsed") is not True
        or clean_payload.get(
            "all_296_normalized_same_D_and_shifted_empty_rows_live_revalidated"
        )
        is not True
        or clean_payload.get(
            "all_296_independent_canonical_route_scaleless_proofs_live_rebuilt"
        )
        is not True
    ):
        raise StageSAll207PhysicalHelicityBoundedCompositionError(
            "Stage-B certificate/clean boundary changed"
        )

    serialized_union = list(
        _sequence(map_payload["actual_scalar_exponent_union_records"], "Stage-B union")
    )
    union = tuple(
        _as_exponent(value, "Stage-B union exponent") for value in serialized_union
    )
    if (
        len(union) != 296
        or tuple(sorted(set(union))) != union
        or canonical_json_hash(serialized_union) != ACTUAL_UNION_SHA256
        or map_payload.get("actual_scalar_exponent_union_count") != 296
        or map_payload.get("every_direction_actual_rows_are_subset_of_exact_union")
        is not True
        or map_payload.get("dynamic_kira_artifact_opened_during_map_consumption")
        is not False
    ):
        raise StageSAll207PhysicalHelicityBoundedCompositionError(
            "Stage-B frozen 296 union changed"
        )
    if any(profile.union != union for profile in matrix.profiles):
        raise StageSAll207PhysicalHelicityBoundedCompositionError(
            "matrix profile union differs from Stage-B triple-witness domain"
        )

    raw_records = list(
        _sequence(kira_payload["raw_explicit_zero_records"], "raw zero records")
    )
    normalized_records = list(
        _sequence(
            kira_payload["normalized_empty_zero_records"], "normalized zero records"
        )
    )
    selected_records = list(
        _sequence(kira_payload["selected_source_records"], "selected source records")
    )
    route_records = list(
        _sequence(route_payload["route_proof_records"], "route proof records")
    )
    raw_union = tuple(
        _as_exponent(record["indices"], "raw zero exponent") for record in raw_records
    )
    normalized_union = tuple(
        _as_exponent(record["indices"], "normalized zero exponent")
        for record in normalized_records
    )
    selected_union = tuple(
        _as_exponent(record["indices"], "selected source exponent")
        for record in selected_records
    )
    route_union = tuple(
        _as_exponent(record["indices"], "route proof exponent")
        for record in route_records
    )
    if not (raw_union == normalized_union == selected_union == route_union == union):
        raise StageSAll207PhysicalHelicityBoundedCompositionError(
            "Stage-B raw/table/route witness domains differ"
        )
    if (
        any(record.get("literal_raw_rule") != "+ 0" for record in raw_records)
        or any(
            record.get("raw_kira_status") != "KIRA_EXPLICIT_ZERO"
            or record.get("same_D_terms") != []
            or record.get("shifted_terms") != []
            for record in normalized_records
        )
        or any(
            record.get("independent_dimreg_conclusion") != "SCALELESS_ZERO"
            for record in route_records
        )
        or kira_payload.get("all_296_raw_rules_are_literal_zero") is not True
        or kira_payload.get("all_296_same_D_rows_are_empty") is not True
        or kira_payload.get("all_296_shifted_rows_are_empty") is not True
        or kira_payload.get(
            "GF1000033_nonzero_coefficient_values_accessed_for_scientific_arithmetic"
        )
        is not False
        or kira_payload.get("cross_prime_arithmetic_performed") is not False
        or route_payload.get("all_296_independently_dimreg_scaleless_zero") is not True
        or route_payload.get("formal_external_graphs_called_scaleless_or_IBP_zero")
        is not False
    ):
        raise StageSAll207PhysicalHelicityBoundedCompositionError(
            "Stage-B simultaneous triple-zero witness changed"
        )
    direction_commitments = tuple(
        _mapping(value, "Stage-B direction commitment")
        for value in _sequence(
            map_payload["direction_map_commitments"], "direction commitments"
        )
    )
    direction_hashes = list(
        _sequence(
            certificate_payload["direction_quotient_sha256s"],
            "Stage-B direction quotient hashes",
        )
    )
    if (
        len(direction_commitments) != 207
        or [record.get("direction_index") for record in direction_commitments]
        != list(range(207))
        or len(direction_hashes) != 207
        or canonical_json_hash(direction_hashes)
        != certificate_payload["direction_quotient_sha256s_sha256"]
    ):
        raise StageSAll207PhysicalHelicityBoundedCompositionError(
            "Stage-B direction closure changed"
        )
    for direction_index, content_hash in enumerate(direction_hashes):
        artifact = artifacts[
            (
                "StageSAll207FixedProfileDirectionQuotient",
                _require_hash(content_hash, "Stage-B direction quotient"),
            )
        ]
        direction_payload = artifact["payload"]
        if (
            direction_payload.get("direction_index") != direction_index
            or direction_payload.get(
                "all_actual_exponents_are_subset_of_296_triple_zero_rows"
            )
            is not True
            or direction_payload.get("GF1000033_nonzero_coefficients_consumed")
            is not False
        ):
            raise StageSAll207PhysicalHelicityBoundedCompositionError(
                "Stage-B direction quotient changed"
            )
    return _StageBEvidence(
        certificate,
        clean,
        map_audit,
        kira,
        route,
        blocker,
        union,
        direction_commitments,
    )


@dataclass(frozen=True, slots=True)
class _LSZEvidence:
    certificate: Mapping[str, Any]
    clean: Mapping[str, Any]


def _consume_lsz_after_matrix_audit(
    spec: Mapping[str, Any],
    matrix: _MatrixEvidence,
    lsz_artifact_root: str | Path,
) -> _LSZEvidence:
    audit_payload = matrix.audit["payload"]
    if audit_payload.get("all_16_profile_unions_live_rebuilt_to_exact_296") is not True:
        raise StageSAll207PhysicalHelicityBoundedCompositionError(
            "P_LSZ composition preceded the matrix barrier"
        )
    _load_yaml_pin(
        ROOT / spec["upstream_lsz_projection"]["stage_spec_path"],
        LSZ_SPEC_RAW_SHA256,
        LSZ_SPEC_SHA256,
    )
    root = Path(lsz_artifact_root).resolve(strict=True)
    certificate = _strict_read(
        root,
        "StageSLSZZeroTreeProjectionCertificate",
        LSZ_CERTIFICATE_SHA256,
        LSZ_SPEC_SHA256,
    )
    clean = _strict_read(
        root,
        "StageSLSZZeroTreeProjectionCleanReplay",
        LSZ_CLEAN_SHA256,
        LSZ_SPEC_SHA256,
    )
    payload = _mapping(certificate["payload"], "P_LSZ certificate")
    clean_payload = _mapping(clean["payload"], "P_LSZ clean replay")
    resolution = _mapping(payload["P_LSZ_resolution"], "P_LSZ resolution")
    residual = _mapping(
        payload["residual_direction_difference"], "residual direction difference"
    )
    claims = _mapping(payload["claim_boundary"], "P_LSZ claim boundary")
    if (
        payload.get("blocked_descriptor_count") != 906_315
        or resolution.get(
            "all_906315_zero_tree_descriptors_have_only_kernel_graph_preimages"
        )
        is not True
        or resolution.get("scaleless_IBP_offshell_or_integration_zero_rule_used")
        is not False
        or residual.get("P_LSZ_graph_diagonal_is_helicity_independent") is not True
        or residual.get("P_LSZ_is_applied_before_helicity_scalarization") is not True
        or residual.get("helicity_independent_zero_tree_projection_complete") is not True
        or residual.get("full_MHV_physical_amplitude_authorized") is not False
        or claims.get("residual_direction_zero_tree_projection_helicity_independent")
        is not True
        or clean_payload.get("certificate_sha256") != LSZ_CERTIFICATE_SHA256
        or clean_payload.get("all_906315_blocked_descriptor_records_live_rebuilt")
        is not True
        or clean_payload.get(
            "formal_external_graphs_called_scaleless_IBP_or_integration_zero"
        )
        is not False
    ):
        raise StageSAll207PhysicalHelicityBoundedCompositionError(
            "P_LSZ helicity-independent residual projection changed"
        )
    return _LSZEvidence(certificate, clean)


def _direction_exponents(direction: Mapping[str, Any]) -> list[list[int]]:
    return [
        list(_as_exponent(row[0], "direction exponent"))
        for row in _sequence(direction["scalar_exponent_records"], "scalar records")
    ]


def _direction_composition_artifact(
    *,
    spec_hash: str,
    profile: _ProfileEvidence,
    direction_index: int,
    stage_b: _StageBEvidence,
    lsz: _LSZEvidence,
) -> dict[str, Any]:
    direction = profile.directions[direction_index]
    exponents = _direction_exponents(direction)
    commitment = stage_b.direction_commitments[direction_index]
    if any(tuple(value) not in set(stage_b.union) for value in exponents):
        raise StageSAll207PhysicalHelicityBoundedCompositionError(
            "profile direction escaped the Stage-B triple-zero union"
        )
    payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "profile_index": profile.profile_index,
        "profile_id": profile.profile_id,
        "prime": profile.prime,
        "parity_sheet": profile.parity_sheet,
        "helicity_id": profile.helicity_id,
        "helicities": list(profile.helicities),
        "direction_index": direction_index,
        "matrix_profile_sha256": profile.profile_artifact["content_hash"],
        "matrix_profile_maps_sha256": profile.maps_artifact["content_hash"],
        "matrix_direction_scalar_records_sha256": direction[
            "scalar_exponent_records_sha256"
        ],
        "direct_actual_exponent_count": len(exponents),
        "direct_actual_exponent_records_sha256": canonical_json_hash(exponents),
        "direct_branch": {
            "classification": (
                "DIRECT_ROWS_ZERO_BY_FORMAL_STAGE_B_RAW_LITERAL_ZERO_PLUS_"
                "NORMALIZED_EMPTY_TABLE_PLUS_INDEPENDENT_ROUTE_DIMREG_THEOREM"
            ),
            "all_exponents_subset_of_exact_296_triple_witness_rows": True,
            "raw_literal_zero_witness_sha256": STAGE_B_KIRA_WITNESS_SHA256,
            "normalized_empty_table_witness_sha256": STAGE_B_KIRA_WITNESS_SHA256,
            "independent_route_scaleless_witness_sha256": (
                STAGE_B_ROUTE_WITNESS_SHA256
            ),
            "rowwise_zero_precedes_profile_coefficient_arithmetic": True,
            "profile_field_coefficients_sent_to_Stage_B_or_GF1000033": False,
            "cross_prime_arithmetic_performed": False,
        },
        "graph_space_branch": {
            "classification": (
                "ZERO_TREE_SUPPORT_PROJECTED_BY_HELICITY_INDEPENDENT_FORMAL_"
                "P_LSZ_BEFORE_SCALAR_REDUCTION"
            ),
            "zero_tree_blocked_support_record_count": commitment[
                "zero_tree_blocked_support_record_count"
            ],
            "zero_tree_blocked_support_records_sha256": commitment[
                "zero_tree_blocked_support_records_sha256"
            ],
            "P_LSZ_certificate_sha256": LSZ_CERTIFICATE_SHA256,
            "P_LSZ_clean_replay_sha256": LSZ_CLEAN_SHA256,
            "formal_external_graphs_called_scaleless_or_IBP_zero": False,
        },
        "combined_direction_classification": (
            "PRE_REGISTERED_PHYSICAL_PROFILE_P_LSZ_PLUS_DIMREG_QUOTIENT_ZERO"
        ),
        "bounded_to_pre_registered_profile": True,
        "generic_or_unqualified_direction_claim": False,
        "scientific_full_numerator_certificate": False,
    }
    return make_artifact(
        artifact_type=DIRECTION_COMPOSITION_TYPE,
        spec_hash=spec_hash,
        payload=payload,
        upstream_hashes=[
            profile.profile_artifact["content_hash"],
            profile.maps_artifact["content_hash"],
            STAGE_B_CERTIFICATE_SHA256,
            STAGE_B_CLEAN_SHA256,
            STAGE_B_KIRA_WITNESS_SHA256,
            STAGE_B_ROUTE_WITNESS_SHA256,
            lsz.certificate["content_hash"],
            lsz.clean["content_hash"],
        ],
    )


def _profile_composition_artifact(
    *,
    spec_hash: str,
    profile: _ProfileEvidence,
    direction_artifacts: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    if (
        len(direction_artifacts) != 207
        or [artifact["payload"]["direction_index"] for artifact in direction_artifacts]
        != list(range(207))
        or any(
            artifact["payload"]["profile_index"] != profile.profile_index
            for artifact in direction_artifacts
        )
    ):
        raise StageSAll207PhysicalHelicityBoundedCompositionError(
            "profile composition direction closure changed"
        )
    hashes = [artifact["content_hash"] for artifact in direction_artifacts]
    payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "profile_index": profile.profile_index,
        "profile_id": profile.profile_id,
        "prime": profile.prime,
        "parity_sheet": profile.parity_sheet,
        "helicity_id": profile.helicity_id,
        "helicities": list(profile.helicities),
        "matrix_profile_sha256": profile.profile_artifact["content_hash"],
        "matrix_profile_maps_sha256": profile.maps_artifact["content_hash"],
        "direction_composition_count": len(direction_artifacts),
        "direction_composition_sha256s": hashes,
        "direction_composition_sha256s_sha256": canonical_json_hash(hashes),
        "actual_exponent_union_count": len(profile.union),
        "actual_exponent_union_sha256": ACTUAL_UNION_SHA256,
        "all_207_direct_branches_zero_by_296_StageB_triple_witness": True,
        "all_207_graph_space_branches_projected_by_helicity_independent_P_LSZ": True,
        "current_207_dimensional_kernel_eliminated_within_this_profile": True,
        "bounded_to_pre_registered_profile": True,
        "generic_or_unqualified_kernel_claim": False,
        "scientific_full_numerator_certificate": False,
    }
    return make_artifact(
        artifact_type=PROFILE_COMPOSITION_TYPE,
        spec_hash=spec_hash,
        payload=payload,
        upstream_hashes=[
            profile.profile_artifact["content_hash"],
            profile.maps_artifact["content_hash"],
            *hashes,
        ],
    )


def _blocker_artifact(
    *,
    spec: Mapping[str, Any],
    spec_hash: str,
    matrix: _MatrixEvidence,
    stage_b: _StageBEvidence,
) -> dict[str, Any]:
    payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "blocker_scope": (
            "FINITE_16_PROFILE_COMPOSITION_DOES_NOT_PROVE_GENERIC_OR_"
            "UNQUALIFIED_207_DIMENSIONAL_KERNEL_ELIMINATION"
        ),
        "pre_registered_profile_count": 16,
        "profile_direction_composition_count": 3_312,
        "all_16_exact_profile_unions_are_296_and_quotient_zero": True,
        "StageA_original_generic_negative_control_count": 350,
        "finite_matrix_non_scaleless_actual_union_count_per_profile": 0,
        "PIT_contract": dict(spec["PIT_contract"]),
        "PIT_probability_boundary_is_conditional": True,
        "coefficient_bad_prime_divisibility_risk_covered": False,
        "deterministic_suite_has_unconditional_randomness_claim": False,
        "finite_profiles_promoted_to_unconditional_generic_claim": False,
        "generic_profile_or_helicity_inventory_complete": False,
        "generic_or_unqualified_207_dimensional_kernel_eliminated": False,
        "scientific_full_numerator_certificate": False,
    }
    return make_artifact(
        artifact_type=BLOCKER_TYPE,
        spec_hash=spec_hash,
        payload=payload,
        upstream_hashes=[
            matrix.audit["content_hash"],
            matrix.matrix["content_hash"],
            stage_b.blocker["content_hash"],
            stage_b.certificate["content_hash"],
        ],
    )


@dataclass(frozen=True, slots=True)
class _Computed:
    matrix_audit: Mapping[str, Any]
    directions: tuple[Mapping[str, Any], ...]
    profiles: tuple[Mapping[str, Any], ...]
    blocker: Mapping[str, Any]
    certificate: Mapping[str, Any]


def _compute(
    spec: Mapping[str, Any],
    *,
    matrix_artifact_root: str | Path,
    stage_b_artifact_root: str | Path,
    lsz_artifact_root: str | Path,
) -> _Computed:
    spec_hash = stage_spec_hash(spec)
    environment = _execution_environment(spec)
    matrix_root = Path(matrix_artifact_root).resolve(strict=True)
    matrix = _consume_matrix_before_stage_b(spec, spec_hash, matrix_root)
    stage_b = _consume_stage_b_after_matrix_audit(spec, matrix, stage_b_artifact_root)
    lsz = _consume_lsz_after_matrix_audit(spec, matrix, lsz_artifact_root)

    directions: list[Mapping[str, Any]] = []
    profiles: list[Mapping[str, Any]] = []
    for profile in matrix.profiles:
        profile_directions = [
            _direction_composition_artifact(
                spec_hash=spec_hash,
                profile=profile,
                direction_index=direction_index,
                stage_b=stage_b,
                lsz=lsz,
            )
            for direction_index in range(207)
        ]
        directions.extend(profile_directions)
        profiles.append(
            _profile_composition_artifact(
                spec_hash=spec_hash,
                profile=profile,
                direction_artifacts=profile_directions,
            )
        )
    if (
        len(directions) != 3_312
        or [
            (
                artifact["payload"]["profile_index"],
                artifact["payload"]["direction_index"],
            )
            for artifact in directions
        ]
        != [
            (profile_index, direction_index)
            for profile_index in range(16)
            for direction_index in range(207)
        ]
        or len(profiles) != 16
    ):
        raise StageSAll207PhysicalHelicityBoundedCompositionError(
            "bounded profile/direction composition matrix is incomplete"
        )
    blocker = _blocker_artifact(
        spec=spec,
        spec_hash=spec_hash,
        matrix=matrix,
        stage_b=stage_b,
    )
    direction_hashes = [artifact["content_hash"] for artifact in directions]
    profile_hashes = [artifact["content_hash"] for artifact in profiles]
    certificate_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "combined_statement": (
            "for each of 16 pre-registered physical-helicity profiles, all 207 "
            "residual directions vanish in the P_LSZ plus dimensional-"
            "regularization quotient"
        ),
        "execution_environment": environment,
        "execution_order": [
            "formal_matrix_all_35_objects_validated",
            "all_16x207_matrix_maps_validated",
            "all_16_profile_296_unions_live_rebuilt_and_frozen",
            "formal_StageB_root_resolved_after_matrix_barrier",
            "formal_StageB_296_raw_table_route_witnesses_reconciled",
            "formal_helicity_independent_P_LSZ_certificate_and_clean_consumed",
            "all_3312_bounded_profile_direction_compositions_classified",
        ],
        "matrix_consumption_audit_sha256": matrix.audit["content_hash"],
        "matrix_sha256": MATRIX_SHA256,
        "matrix_clean_replay_sha256": MATRIX_CLEAN_SHA256,
        "StageB_certificate_sha256": STAGE_B_CERTIFICATE_SHA256,
        "StageB_clean_replay_sha256": STAGE_B_CLEAN_SHA256,
        "StageB_map_audit_sha256": STAGE_B_MAP_AUDIT_SHA256,
        "StageB_raw_and_normalized_witness_sha256": STAGE_B_KIRA_WITNESS_SHA256,
        "StageB_independent_route_witness_sha256": STAGE_B_ROUTE_WITNESS_SHA256,
        "P_LSZ_certificate_sha256": LSZ_CERTIFICATE_SHA256,
        "P_LSZ_clean_replay_sha256": LSZ_CLEAN_SHA256,
        "profile_count": 16,
        "direction_count_per_profile": 207,
        "profile_direction_composition_count": len(directions),
        "direction_composition_sha256s": direction_hashes,
        "direction_composition_sha256s_sha256": canonical_json_hash(
            direction_hashes
        ),
        "profile_composition_sha256s": profile_hashes,
        "profile_composition_sha256s_sha256": canonical_json_hash(profile_hashes),
        "actual_exponent_union_count_per_profile": 296,
        "actual_exponent_union_sha256": ACTUAL_UNION_SHA256,
        "all_3312_direct_branches_zero_by_simultaneous_StageB_triple_witness": True,
        "all_3312_graph_space_branches_projected_by_helicity_independent_P_LSZ": True,
        "all_16_pre_registered_profile_current_207_dimensional_kernels_eliminated": True,
        "DynamicKira_raw_path_opened_by_composition": False,
        "GF1000033_nonzero_coefficients_consumed": False,
        "cross_prime_arithmetic_performed": False,
        "blocker_sha256": blocker["content_hash"],
        "PIT_contract": dict(spec["PIT_contract"]),
        "claim_boundary": dict(spec["claim_boundary"]),
    }
    certificate = make_artifact(
        artifact_type=CERTIFICATE_TYPE,
        spec_hash=spec_hash,
        payload=certificate_payload,
        upstream_hashes=[
            matrix.audit["content_hash"],
            *direction_hashes,
            *profile_hashes,
            blocker["content_hash"],
            MATRIX_SHA256,
            MATRIX_CLEAN_SHA256,
            STAGE_B_CERTIFICATE_SHA256,
            STAGE_B_CLEAN_SHA256,
            STAGE_B_MAP_AUDIT_SHA256,
            STAGE_B_KIRA_WITNESS_SHA256,
            STAGE_B_ROUTE_WITNESS_SHA256,
            LSZ_CERTIFICATE_SHA256,
            LSZ_CLEAN_SHA256,
        ],
    )
    return _Computed(
        matrix.audit,
        tuple(directions),
        tuple(profiles),
        blocker,
        certificate,
    )


def audit_stage_s_all207_physical_helicity_matrix_readonly(
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    matrix_artifact_root: str | Path = DEFAULT_MATRIX_ARTIFACT_ROOT,
) -> dict[str, Any]:
    """Run the complete matrix barrier without resolving Stage-B or P_LSZ."""

    spec = load_stage_spec(spec_path)
    environment = _execution_environment(spec)
    evidence = _consume_matrix_before_stage_b(
        spec,
        stage_spec_hash(spec),
        Path(matrix_artifact_root).resolve(strict=True),
    )
    payload = evidence.audit["payload"]
    return {
        "ok": True,
        "status": STATUS,
        "execution_environment": environment,
        "matrix_consumption_audit_sha256": evidence.audit["content_hash"],
        "formal_matrix_object_count": payload["formal_matrix_object_count"],
        "profile_count": payload["profile_count"],
        "profile_direction_map_count": payload["profile_direction_map_count"],
        "profile_direction_nonzero_scalar_row_occurrence_count": payload[
            "profile_direction_nonzero_scalar_row_occurrence_count"
        ],
        "all_16_profile_unions_live_rebuilt_to_exact_296": True,
        "stage_B_artifact_root_resolved": False,
        "DynamicKira_raw_path_opened": False,
        "artifacts_written": 0,
    }


def pilot_stage_s_all207_physical_helicity_bounded_composition(
    *,
    profile_index: int = 0,
    direction_index: int = 0,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    matrix_artifact_root: str | Path = DEFAULT_MATRIX_ARTIFACT_ROOT,
    stage_b_artifact_root: str | Path = DEFAULT_STAGE_B_ARTIFACT_ROOT,
    lsz_artifact_root: str | Path = DEFAULT_LSZ_ARTIFACT_ROOT,
) -> dict[str, Any]:
    if not 0 <= profile_index < 16 or not 0 <= direction_index < 207:
        raise StageSAll207PhysicalHelicityBoundedCompositionError(
            "pilot profile/direction index is out of range"
        )
    spec = load_stage_spec(spec_path)
    environment = _execution_environment(spec)
    spec_hash = stage_spec_hash(spec)
    matrix = _consume_matrix_before_stage_b(
        spec,
        spec_hash,
        Path(matrix_artifact_root).resolve(strict=True),
    )
    stage_b = _consume_stage_b_after_matrix_audit(
        spec, matrix, stage_b_artifact_root
    )
    lsz = _consume_lsz_after_matrix_audit(spec, matrix, lsz_artifact_root)
    artifact = _direction_composition_artifact(
        spec_hash=spec_hash,
        profile=matrix.profiles[profile_index],
        direction_index=direction_index,
        stage_b=stage_b,
        lsz=lsz,
    )
    payload = artifact["payload"]
    return {
        "ok": True,
        "status": STATUS,
        "execution_environment": environment,
        "matrix_consumption_audit_sha256": matrix.audit["content_hash"],
        "profile_index": profile_index,
        "direction_index": direction_index,
        "direction_composition_sha256": artifact["content_hash"],
        "direct_actual_exponent_count": payload["direct_actual_exponent_count"],
        "combined_direction_classification": payload[
            "combined_direction_classification"
        ],
        "DynamicKira_raw_path_opened": False,
        "artifacts_written": 0,
        "generic_or_unqualified_direction_claim": False,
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
            if canonical_json_bytes(existing) != canonical_json_bytes(dict(artifact)):
                raise StageSAll207PhysicalHelicityBoundedCompositionError(
                    f"immutable CAS conflict at {path}"
                )
    finally:
        temporary.unlink(missing_ok=True)
    return path


def _all_components(computed: _Computed) -> list[Mapping[str, Any]]:
    return [
        computed.matrix_audit,
        *computed.directions,
        *computed.profiles,
        computed.blocker,
        computed.certificate,
    ]


def _store_computed(root: Path, computed: _Computed) -> None:
    for artifact in _all_components(computed):
        _atomic_store(root, artifact)


def _verify_stored(root: Path, computed: _Computed, spec_hash: str) -> None:
    for expected in _all_components(computed):
        stored = _strict_read(
            root,
            expected["artifact_type"],
            expected["content_hash"],
            spec_hash,
        )
        if canonical_json_bytes(stored) != canonical_json_bytes(dict(expected)):
            raise StageSAll207PhysicalHelicityBoundedCompositionError(
                "stored composition component differs from live regeneration"
            )


def build_stage_s_all207_physical_helicity_bounded_composition(
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    matrix_artifact_root: str | Path = DEFAULT_MATRIX_ARTIFACT_ROOT,
    stage_b_artifact_root: str | Path = DEFAULT_STAGE_B_ARTIFACT_ROOT,
    lsz_artifact_root: str | Path = DEFAULT_LSZ_ARTIFACT_ROOT,
) -> dict[str, Any]:
    resolved_spec = Path(spec_path).resolve(strict=True)
    frozen_spec = resolved_spec.read_bytes()
    cwd = Path.cwd().resolve(strict=False)
    spec = load_stage_spec(resolved_spec)
    computed = _compute(
        spec,
        matrix_artifact_root=matrix_artifact_root,
        stage_b_artifact_root=stage_b_artifact_root,
        lsz_artifact_root=lsz_artifact_root,
    )
    if (
        Path.cwd().resolve(strict=False) != cwd
        or resolved_spec.read_bytes() != frozen_spec
    ):
        raise StageSAll207PhysicalHelicityBoundedCompositionError(
            "CWD or StageSpec changed during composition build"
        )
    output = Path(artifact_root).resolve(strict=False)
    _store_computed(output, computed)
    payload = computed.certificate["payload"]
    return {
        "ok": True,
        "status": STATUS,
        "execution_environment": payload["execution_environment"],
        "certificate_sha256": computed.certificate["content_hash"],
        "matrix_consumption_audit_sha256": computed.matrix_audit["content_hash"],
        "profile_count": payload["profile_count"],
        "profile_direction_composition_count": payload[
            "profile_direction_composition_count"
        ],
        "all_16_pre_registered_profile_current_207_dimensional_kernels_eliminated": True,
        "DynamicKira_raw_path_opened": False,
        "formal_CAS_promotion_authorized": False,
        "generic_or_unqualified_207_dimensional_kernel_eliminated": False,
        "scientific_full_numerator_certificate": False,
    }


def replay_stage_s_all207_physical_helicity_bounded_composition(
    certificate_sha256: str,
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    matrix_artifact_root: str | Path = DEFAULT_MATRIX_ARTIFACT_ROOT,
    stage_b_artifact_root: str | Path = DEFAULT_STAGE_B_ARTIFACT_ROOT,
    lsz_artifact_root: str | Path = DEFAULT_LSZ_ARTIFACT_ROOT,
) -> dict[str, Any]:
    certificate_sha256 = _require_hash(certificate_sha256, "certificate")
    resolved_spec = Path(spec_path).resolve(strict=True)
    frozen_spec = resolved_spec.read_bytes()
    cwd = Path.cwd().resolve(strict=False)
    spec = load_stage_spec(resolved_spec)
    spec_hash = stage_spec_hash(spec)
    computed = _compute(
        spec,
        matrix_artifact_root=matrix_artifact_root,
        stage_b_artifact_root=stage_b_artifact_root,
        lsz_artifact_root=lsz_artifact_root,
    )
    if computed.certificate["content_hash"] != certificate_sha256:
        raise StageSAll207PhysicalHelicityBoundedCompositionError(
            "requested certificate differs from live regeneration"
        )
    output = Path(artifact_root).resolve(strict=True)
    _verify_stored(output, computed, spec_hash)
    if (
        Path.cwd().resolve(strict=False) != cwd
        or resolved_spec.read_bytes() != frozen_spec
    ):
        raise StageSAll207PhysicalHelicityBoundedCompositionError(
            "CWD or StageSpec changed during composition replay"
        )
    clean = make_artifact(
        artifact_type=CLEAN_REPLAY_TYPE,
        spec_hash=spec_hash,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": STATUS,
            "certificate_sha256": certificate_sha256,
            "execution_environment": computed.certificate["payload"][
                "execution_environment"
            ],
            "all_35_formal_matrix_objects_live_reopened": True,
            "all_16x207_matrix_maps_live_revalidated": True,
            "all_16_profile_296_unions_live_rebuilt_before_StageB_open": True,
            "formal_StageB_213_object_CAS_live_reopened": True,
            "all_296_raw_table_and_route_witnesses_live_reconciled": True,
            "formal_helicity_independent_P_LSZ_certificate_and_clean_live_reopened": True,
            "all_3312_direction_compositions_rebuilt_byte_identical": True,
            "all_16_profile_compositions_rebuilt_byte_identical": True,
            "DynamicKira_raw_path_opened_by_composition": False,
            "finite_profiles_promoted_to_unconditional_generic_claim": False,
            "generic_or_unqualified_207_dimensional_kernel_eliminated": False,
            "scientific_full_numerator_certificate": False,
        },
        upstream_hashes=[
            certificate_sha256,
            MATRIX_SHA256,
            MATRIX_CLEAN_SHA256,
            STAGE_B_CERTIFICATE_SHA256,
            STAGE_B_CLEAN_SHA256,
            LSZ_CERTIFICATE_SHA256,
            LSZ_CLEAN_SHA256,
        ],
    )
    _atomic_store(output, clean)
    return {
        "ok": True,
        "status": STATUS,
        "execution_environment": computed.certificate["payload"][
            "execution_environment"
        ],
        "certificate_sha256": certificate_sha256,
        "clean_replay_sha256": clean["content_hash"],
        "profile_direction_composition_count": 3_312,
        "DynamicKira_raw_path_opened": False,
        "formal_CAS_promotion_authorized": False,
        "generic_or_unqualified_207_dimensional_kernel_eliminated": False,
        "scientific_full_numerator_certificate": False,
    }


__all__ = [
    "BLOCKER_TYPE",
    "CERTIFICATE_TYPE",
    "CLEAN_REPLAY_TYPE",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_LSZ_ARTIFACT_ROOT",
    "DEFAULT_MATRIX_ARTIFACT_ROOT",
    "DEFAULT_SPEC_PATH",
    "DEFAULT_STAGE_B_ARTIFACT_ROOT",
    "DIRECTION_COMPOSITION_TYPE",
    "MATRIX_AUDIT_TYPE",
    "PROFILE_COMPOSITION_TYPE",
    "STAGE_ID",
    "STATUS",
    "StageSAll207PhysicalHelicityBoundedCompositionError",
    "audit_stage_s_all207_physical_helicity_matrix_readonly",
    "build_stage_s_all207_physical_helicity_bounded_composition",
    "load_stage_spec",
    "pilot_stage_s_all207_physical_helicity_bounded_composition",
    "replay_stage_s_all207_physical_helicity_bounded_composition",
    "stage_spec_hash",
    "validate_stage_spec",
]
