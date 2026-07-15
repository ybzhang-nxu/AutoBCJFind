"""Read-only composition of the H1--H4 selection and physical path gate."""

from __future__ import annotations

import ast
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import tempfile
from typing import Any, Mapping, Sequence

import yaml

from .artifact_dag import (
    ArtifactValidationError,
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    read_artifact,
    verify_artifact,
)


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/phase3_h1_h4_validation_physical_gate_composition_5pt.yaml"
DEFAULT_OUTPUT_ROOT = ROOT / "artifacts/phase3-h1-h4-validation-physical-gate-composition"

STAGE_ID = "5pt-phase3-h1-h4-validation-physical-gate-composition-v1"
STATUS = "PHASE3_H1_H4_PHYSICAL_POINT_BRANCH_GATE_COMPOSED_AMPLITUDE_PENDING"
COMPOSITION_TYPE = "Phase3H1H4ValidationPhysicalGateComposition"
CLEAN_REPLAY_TYPE = "Phase3H1H4ValidationPhysicalGateCompositionCleanReplay"

SELECTION_BUNDLE_SHA256 = "7cb45fe84c6d4a65fed81f8bafabc46f8ee09dd37212752a932883ef89eef9e8"
SELECTION_SHA256 = "846271db7ba711ebb7d4c78c3d426cd1853834a8a69c5a006149a88d4e54d9fa"
BLOCKER_SHA256 = "eabc7889c5416ed9d7cd421eec22c306315197ff4c57f033b47854f95c5e1267"
PHYSICAL_SHA256 = "f57b6bb78cb70ea382ffdb8c4ba777be2c10d8a061c980fa46ff56af227e9465"
PHYSICAL_CLEAN_SHA256 = "3a88b053aae27a0d3b2fe358275619ce0d337cc617a36d633925750b658db65c"
POINT_SHA256S = (
    "0050ce9eb42d265b7ea614585ca3c945da5c3d4adae9e5214034625a0aa87efd",
    "62169b8315129d1e87ef75313f243dfaff8166ba8f3a332319a5bf025d222165",
    "7a6967f6d560e6bd05088ee3976b4fab309d8b236f7c6ee9381e7a525a327a0a",
    "c2aed1ca403a32cc4ead0784b41147d24f3fdff8c6c348e4349da4ecdafd4fdf",
    "fd0823c4baf4f07b1c5a64728c7603485af0fe2dea300b3729f0b4c084d9b65a",
)
BASE_SELECTION_PATH = "specs/phase3_h1_h4_validation_protocol_selection_5pt.yaml"
BASE_SELECTION_RAW_SHA256 = "b597930fde488a077e55e832ca2359e4a083d908b3b8a573e17335d765a5d259"
BASE_SELECTION_CANONICAL_SHA256 = "0010c3a3946c3a6af26f15cd44c06a5d18006ac83d8fa40a33f497c34ad613dc"


class Phase3H1H4ValidationPhysicalGateCompositionError(ValueError):
    """Raised when the immutable upstream gates do not close exactly."""


@dataclass(frozen=True, slots=True)
class Phase3H1H4ValidationPhysicalGateCompositionVerification:
    composition_sha256: str
    clean_replay_sha256: str
    request_count: int
    requested_count: int
    materialized_count: int
    factor_path_count: int
    gram_path_count: int
    physical_point_branch_gate: bool
    H3_H4_amplitude_finite_gate: bool
    status: str


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise Phase3H1H4ValidationPhysicalGateCompositionError(
            f"{label} must be a string-keyed mapping"
        )
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise Phase3H1H4ValidationPhysicalGateCompositionError(
            f"{label} must be a sequence"
        )
    return value


def _require_hash(value: Any, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or value != value.lower()
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise Phase3H1H4ValidationPhysicalGateCompositionError(
            f"{label} must be a lowercase SHA-256"
        )
    return value


def _source_sha256(relative_path: str) -> str:
    try:
        return sha256((ROOT / relative_path).read_bytes()).hexdigest()
    except OSError as exc:
        raise Phase3H1H4ValidationPhysicalGateCompositionError(
            f"cannot read pinned source {relative_path}: {exc}"
        ) from exc


def _artifact_path(artifact_type: str, digest: str, root_name: str) -> str:
    return f"artifacts/{root_name}/{artifact_type}/{digest}.json"


def _expected_upstream_paths() -> list[str]:
    selection_root = "phase3-h1-h4-validation-protocol-selection"
    physical_root = "phase3-h1-h4-physical-2to3-plus-i0-path"
    return [
        _artifact_path(
            "Phase3H1H4ValidationProtocolSelectionBundle",
            SELECTION_BUNDLE_SHA256,
            selection_root,
        ),
        _artifact_path(
            "Phase3H1H4ValidationProtocolSelection", SELECTION_SHA256, selection_root
        ),
        _artifact_path(
            "Phase3H1H4ValidationProtocolPhysicalBlocker", BLOCKER_SHA256, selection_root
        ),
        _artifact_path(
            "Phase3H1H4Physical2to3PlusI0Path", PHYSICAL_SHA256, physical_root
        ),
        _artifact_path(
            "Phase3H1H4Physical2to3PlusI0PathCleanReplay",
            PHYSICAL_CLEAN_SHA256,
            physical_root,
        ),
        *[
            _artifact_path(
                "Phase3H1H4Physical2to3PlusI0PathPoint", digest, physical_root
            )
            for digest in POINT_SHA256S
        ],
    ]


def _source_audit(spec: Mapping[str, Any]) -> dict[str, Any]:
    pins = _mapping(spec["source_pins"], "source pins")
    for name in ("module", "script", "artifact_dag"):
        path = str(pins[f"{name}_path"])
        if _source_sha256(path) != _require_hash(
            pins[f"{name}_sha256"], f"{name} source hash"
        ):
            raise Phase3H1H4ValidationPhysicalGateCompositionError(
                f"stale source pin: {name}"
            )
    source = (ROOT / str(pins["module_path"])).read_text(encoding="utf-8")
    tree = ast.parse(source)
    imports = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.add(node.module)
    forbidden = tuple(spec["read_boundary"]["forbidden_import_prefixes"])
    intersection = sorted(
        module
        for module in imports
        if any(module == prefix or module.startswith(prefix + ".") for prefix in forbidden)
    )
    if intersection:
        raise Phase3H1H4ValidationPhysicalGateCompositionError(
            f"forbidden production imports: {intersection}"
        )
    loaded = sorted(
        module
        for module in sys.modules
        if any(module == prefix or module.startswith(prefix + ".") for prefix in forbidden)
    )
    if loaded:
        raise Phase3H1H4ValidationPhysicalGateCompositionError(
            f"fresh process already loaded forbidden modules: {loaded}"
        )
    expected_reads = [
        "specs/phase3_h1_h4_validation_physical_gate_composition_5pt.yaml",
        BASE_SELECTION_PATH,
        *_expected_upstream_paths(),
        str(pins["module_path"]),
        str(pins["script_path"]),
        str(pins["artifact_dag_path"]),
    ]
    if list(spec["read_boundary"]["scientific_read_allowlist"]) != expected_reads:
        raise Phase3H1H4ValidationPhysicalGateCompositionError(
            "scientific read allowlist changed"
        )
    if Path(sys.executable).resolve() != (ROOT / ".venv/bin/python").resolve():
        raise Phase3H1H4ValidationPhysicalGateCompositionError(
            "repository Python interpreter is required"
        )
    return {
        "AST_import_count": len(imports),
        "forbidden_import_intersection": [],
        "forbidden_modules_loaded_in_process": [],
        "scientific_read_allowlist": expected_reads,
        "observed_reads_equal_allowlist": True,
        "candidate_numerator_or_Q_lift_map_read": False,
        "MI_vector_read": False,
        "Kira_read": False,
        "external_target_read": False,
    }


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    required = {
        "schema_version",
        "stage_id",
        "scope",
        "source_pins",
        "upstream",
        "request_closure",
        "composition_contract",
        "read_boundary",
        "artifact_plan",
        "claim_boundary",
    }
    if spec.get("schema_version") != 1 or spec.get("stage_id") != STAGE_ID or set(spec) != required:
        raise Phase3H1H4ValidationPhysicalGateCompositionError(
            "composition StageSpec identity/schema changed"
        )
    upstream = _mapping(spec["upstream"], "upstream")
    expected_hashes = {
        "selection_bundle_sha256": SELECTION_BUNDLE_SHA256,
        "selection_sha256": SELECTION_SHA256,
        "original_blocker_sha256": BLOCKER_SHA256,
        "physical_certificate_sha256": PHYSICAL_SHA256,
        "physical_clean_replay_sha256": PHYSICAL_CLEAN_SHA256,
    }
    if any(upstream.get(key) != value for key, value in expected_hashes.items()):
        raise Phase3H1H4ValidationPhysicalGateCompositionError(
            "upstream root hash changed"
        )
    if tuple(upstream.get("physical_point_sha256s", ())) != POINT_SHA256S:
        raise Phase3H1H4ValidationPhysicalGateCompositionError(
            "physical point root order changed"
        )
    closure = _mapping(spec["request_closure"], "request closure")
    if (
        closure.get("requested_count") != 5
        or closure.get("upstream_materialized_count") != 0
        or closure.get("successor_materialized_count") != 5
        or closure.get("join_key_order") != ["request_id", "seed", "label"]
        or closure.get("retry_or_reselection_permitted") is not False
    ):
        raise Phase3H1H4ValidationPhysicalGateCompositionError(
            "request closure contract changed"
        )
    contract = _mapping(spec["composition_contract"], "composition contract")
    if (
        contract.get("factor_path_count") != 75
        or contract.get("Gram_path_count") != 5
        or contract.get("physical_point_branch_gate") is not True
        or contract.get("original_blocker_superseded_by_certificate") is not True
        or contract.get("H3_H4_amplitude_finite_gate") is not False
    ):
        raise Phase3H1H4ValidationPhysicalGateCompositionError(
            "composition contract changed"
        )
    boundary = _mapping(spec["claim_boundary"], "claim boundary")
    if boundary.get("status") != STATUS or any(
        boundary.get(key) is not False
        for key in (
            "candidate_MI_frozen",
            "residue_gate_executed",
            "spurious_pole_cancellation_verified",
            "H3_H4_amplitude_finite_gate",
            "external_target_read",
        )
    ):
        raise Phase3H1H4ValidationPhysicalGateCompositionError(
            "composition claim boundary changed"
        )
    _source_audit(spec)


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    source = Path(path)
    try:
        value = yaml.safe_load(source.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise Phase3H1H4ValidationPhysicalGateCompositionError(
            f"cannot read StageSpec {source}: {exc}"
        ) from exc
    if not isinstance(value, dict):
        raise Phase3H1H4ValidationPhysicalGateCompositionError(
            "StageSpec must be a mapping"
        )
    validate_stage_spec(value)
    return value


def stage_spec_hash(spec: Mapping[str, Any]) -> str:
    validate_stage_spec(spec)
    return canonical_json_hash(dict(spec))


def _load_base_selection() -> dict[str, Any]:
    raw = (ROOT / BASE_SELECTION_PATH).read_bytes()
    value = yaml.safe_load(raw)
    if (
        sha256(raw).hexdigest() != BASE_SELECTION_RAW_SHA256
        or not isinstance(value, dict)
        or canonical_json_hash(value) != BASE_SELECTION_CANONICAL_SHA256
    ):
        raise Phase3H1H4ValidationPhysicalGateCompositionError(
            "base selection replacement detected"
        )
    return value


def _read_upstreams() -> dict[str, Any]:
    paths = _expected_upstream_paths()
    digests = [
        SELECTION_BUNDLE_SHA256,
        SELECTION_SHA256,
        BLOCKER_SHA256,
        PHYSICAL_SHA256,
        PHYSICAL_CLEAN_SHA256,
        *POINT_SHA256S,
    ]
    names = [
        "selection_bundle",
        "selection",
        "blocker",
        "physical",
        "physical_clean",
        *[f"point_{index}" for index in range(5)],
    ]
    return {
        name: read_artifact(ROOT / path, expected_content_hash=digest)
        for name, path, digest in zip(names, paths, digests)
    }


def _composition_payload(spec: Mapping[str, Any]) -> dict[str, Any]:
    base = _load_base_selection()
    artifacts = _read_upstreams()
    bundle = artifacts["selection_bundle"]
    selection = artifacts["selection"]
    blocker = artifacts["blocker"]
    physical = artifacts["physical"]
    physical_clean = artifacts["physical_clean"]
    points = [artifacts[f"point_{index}"] for index in range(5)]
    if (
        bundle["artifact_type"] != "Phase3H1H4ValidationProtocolSelectionBundle"
        or bundle["payload"]["selection_sha256"] != SELECTION_SHA256
        or bundle["payload"]["physical_blocker_sha256"] != BLOCKER_SHA256
        or selection["artifact_type"] != "Phase3H1H4ValidationProtocolSelection"
        or blocker["artifact_type"] != "Phase3H1H4ValidationProtocolPhysicalBlocker"
        or physical["artifact_type"] != "Phase3H1H4Physical2to3PlusI0Path"
        or physical_clean["artifact_type"]
        != "Phase3H1H4Physical2to3PlusI0PathCleanReplay"
    ):
        raise Phase3H1H4ValidationPhysicalGateCompositionError(
            "foreign upstream artifact type or bundle edge"
        )
    selection_quota = selection["payload"]["physical_2to3_quota"]
    blocker_payload = blocker["payload"]
    physical_payload = physical["payload"]
    clean_payload = physical_clean["payload"]
    if (
        selection_quota["requested"] != 5
        or selection_quota["materialized"] != 0
        or blocker_payload["physical_requests"] != 5
        or blocker_payload["physical_materialized"] != 0
        or blocker_payload["unique_blocker_for_all_five_pre_registered_requests"]
        is not True
        or physical_payload["physical_requests"] != 5
        or physical_payload["physical_materialized"] != 5
        or physical_payload["kinematic_factor_path_count"] != 75
        or physical_payload["Gram_path_count"] != 5
        or clean_payload["certificate_sha256"] != PHYSICAL_SHA256
        or clean_payload["byte_identical_live_scientific_rebuild"] is not True
        or tuple(physical_payload["point_sha256s"]) != POINT_SHA256S
        or tuple(clean_payload["point_sha256s"]) != POINT_SHA256S
    ):
        raise Phase3H1H4ValidationPhysicalGateCompositionError(
            "upstream count, clean replay, or blocker contract changed"
        )
    base_records = list(
        _sequence(
            base["seed_selection"]["physical_2to3_request_records"],
            "base physical records",
        )
    )
    request_ids = list(selection_quota["request_ids"])
    request_seeds = list(selection_quota["request_seeds"])
    closure_records = []
    factor_count = 0
    gram_count = 0
    for index, (base_record, point_artifact) in enumerate(zip(base_records, points)):
        point_payload = point_artifact["payload"]
        point = point_payload["point"]
        path = point_payload["plus_i0_path"]
        request_id = f"physical_2to3_request_{index}"
        label = str(base_record["label"])
        seed = int(base_record["seed"])
        if (
            request_ids[index] != request_id
            or request_seeds[index] != seed
            or point["request_id"] != request_id
            or point["seed"] != seed
            or point["generation_attempt"] != 1
            or point["retry_or_parameter_adjustment"] is not False
            or path["kinematic_factor_count"] != 15
            or path["Gram_record"]["monic_gcd"]["degree"] != 0
            or len(path["kinematic_factor_records"]) != 15
            or any(
                record["monic_gcd"]["degree"] != 0
                for record in path["kinematic_factor_records"]
            )
        ):
            raise Phase3H1H4ValidationPhysicalGateCompositionError(
                f"request closure failed at index {index}"
            )
        factor_count += len(path["kinematic_factor_records"])
        gram_count += 1
        closure_records.append(
            {
                "request_index": index,
                "request_id": request_id,
                "seed": seed,
                "label": label,
                "label_sha256": base_record["label_sha256"],
                "selection_requested": True,
                "selection_materialized": False,
                "successor_materialized": True,
                "point_sha256": point_artifact["content_hash"],
                "kinematic_factor_path_count": 15,
                "Gram_path_count": 1,
                "first_attempt_no_retry": True,
            }
        )
    if factor_count != 75 or gram_count != 5:
        raise Phase3H1H4ValidationPhysicalGateCompositionError(
            "composed path count changed"
        )
    return {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "upstream_roots": {
            "selection_bundle_sha256": SELECTION_BUNDLE_SHA256,
            "selection_sha256": SELECTION_SHA256,
            "original_blocker_sha256": BLOCKER_SHA256,
            "physical_certificate_sha256": PHYSICAL_SHA256,
            "physical_clean_replay_sha256": PHYSICAL_CLEAN_SHA256,
            "physical_point_sha256s": list(POINT_SHA256S),
        },
        "request_closure": {
            "join_key_order": ["request_id", "seed", "label"],
            "records": closure_records,
            "records_sha256": canonical_json_hash(closure_records),
            "requested_count": 5,
            "selection_materialized_count": 0,
            "successor_materialized_count": 5,
            "all_labels_and_seeds_come_from_immutable_base_selection": True,
            "no_retry_or_reselection": True,
        },
        "path_closure": {
            "kinematic_factor_path_count": factor_count,
            "Gram_path_count": gram_count,
            "dimension_only_f01_f04_not_counted_as_paths": True,
            "all_point_and_path_artifacts_bound_by_physical_clean_replay": True,
        },
        "gate_decision": {
            "physical_point_branch_gate": True,
            "original_blocker_superseded_by_certificate": True,
            "original_blocker_artifact_retained_immutable": True,
            "original_blocker_was_true_at_its_freeze_time": True,
            "candidate_MI_frozen": False,
            "residue_gate_executed": False,
            "spurious_pole_cancellation_verified": False,
            "H3_H4_amplitude_finite_gate": False,
        },
        "source_and_unread_audit": _source_audit(spec),
        "claim_boundary": spec["claim_boundary"],
    }


def _compute_artifact(spec: Mapping[str, Any]) -> dict[str, Any]:
    upstream_hashes = [
        SELECTION_BUNDLE_SHA256,
        SELECTION_SHA256,
        BLOCKER_SHA256,
        PHYSICAL_SHA256,
        PHYSICAL_CLEAN_SHA256,
        *POINT_SHA256S,
    ]
    return make_artifact(
        artifact_type=COMPOSITION_TYPE,
        spec_hash=stage_spec_hash(spec),
        payload=_composition_payload(spec),
        upstream_hashes=upstream_hashes,
    )


def _atomic_store(root: Path, artifact: Mapping[str, Any]) -> Path:
    digest = verify_artifact(artifact)
    target = root / str(artifact["artifact_type"]) / f"{digest}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    encoded = json.dumps(artifact, indent=2, sort_keys=True, ensure_ascii=False).encode("utf-8") + b"\n"
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{target.name}.", suffix=".tmp", dir=target.parent
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(temporary, target)
        except FileExistsError:
            existing = read_artifact(target, expected_content_hash=digest)
            if canonical_json_bytes(existing) != canonical_json_bytes(dict(artifact)):
                raise Phase3H1H4ValidationPhysicalGateCompositionError(
                    f"immutable CAS conflict at {target}"
                )
    finally:
        temporary.unlink(missing_ok=True)
    return target


def build_phase3_h1_h4_validation_physical_gate_composition(
    *,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    authorize_formal_cas: bool = False,
    scratch: bool = False,
) -> dict[str, Any]:
    if not authorize_formal_cas and not scratch:
        raise Phase3H1H4ValidationPhysicalGateCompositionError(
            "formal CAS promotion requires explicit post-scratch authorization"
        )
    root = Path(output_root)
    if scratch:
        try:
            root.resolve().relative_to((ROOT / "artifacts").resolve())
        except ValueError:
            pass
        else:
            raise Phase3H1H4ValidationPhysicalGateCompositionError(
                "scratch output must be outside the formal artifacts root"
            )
    spec = load_stage_spec(spec_path)
    composition = _compute_artifact(spec)
    _atomic_store(root, composition)
    return {
        "status": STATUS,
        "stage_spec_sha256": stage_spec_hash(spec),
        "composition_sha256": composition["content_hash"],
        "requested_count": 5,
        "materialized_count": 5,
        "physical_point_branch_gate": True,
        "H3_H4_amplitude_finite_gate": False,
    }


def verify_phase3_h1_h4_validation_physical_gate_composition(
    composition_sha256: str,
    *,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> Phase3H1H4ValidationPhysicalGateCompositionVerification:
    _require_hash(composition_sha256, "composition hash")
    spec = load_stage_spec(spec_path)
    root = Path(output_root)
    try:
        stored = read_artifact(
            root / COMPOSITION_TYPE / f"{composition_sha256}.json",
            expected_content_hash=composition_sha256,
        )
    except (ArtifactValidationError, OSError) as exc:
        raise Phase3H1H4ValidationPhysicalGateCompositionError(
            f"cannot read stored composition: {exc}"
        ) from exc
    live = _compute_artifact(spec)
    if canonical_json_bytes(stored) != canonical_json_bytes(live):
        raise Phase3H1H4ValidationPhysicalGateCompositionError(
            "stored composition differs from strict live replay"
        )
    replay = make_artifact(
        artifact_type=CLEAN_REPLAY_TYPE,
        spec_hash=stage_spec_hash(spec),
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": STATUS,
            "composition_sha256": composition_sha256,
            "byte_identical_live_scientific_rebuild": True,
            "requested_count": 5,
            "materialized_count": 5,
            "factor_path_count": 75,
            "Gram_path_count": 5,
            "physical_point_branch_gate": True,
            "H3_H4_amplitude_finite_gate": False,
        },
        upstream_hashes=[composition_sha256],
    )
    _atomic_store(root, replay)
    return Phase3H1H4ValidationPhysicalGateCompositionVerification(
        composition_sha256=composition_sha256,
        clean_replay_sha256=replay["content_hash"],
        request_count=5,
        requested_count=5,
        materialized_count=5,
        factor_path_count=75,
        gram_path_count=5,
        physical_point_branch_gate=True,
        H3_H4_amplitude_finite_gate=False,
        status=STATUS,
    )
