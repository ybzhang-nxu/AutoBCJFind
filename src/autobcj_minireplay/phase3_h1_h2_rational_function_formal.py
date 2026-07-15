"""Formal-CAS primitives for the Phase-3 H1/H2 rational-function theorem.

This module is deliberately independent of the expensive theorem engine and of
all BDK target modules.  The theorem engine may later pass a *live* four-profile
candidate freeze and post-freeze comparison into :func:`make_formal_artifacts`,
but importing this module alone cannot open a target or start a computation.

The helpers implement four narrow trust-boundary responsibilities:

* a registration-normalized scientific StageSpec commitment;
* a content-only input commitment that avoids an active-StageSpec hash cycle;
* a four-object, root-last content-addressed artifact chain; and
* create-once storage plus a strict zero-write replay snapshot protocol.

No public function in this file runs the H1/H2 extraction.  That integration is
kept out until the currently running no-store proof has terminated.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from hashlib import sha256
import json
import os
from pathlib import Path, PurePosixPath
import tempfile
from typing import Any, Mapping, Sequence

from .artifact_dag import (
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    read_artifact,
    verify_artifact,
)


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT_ROOT = (
    ROOT / "artifacts/phase3-h1-h2-current-formula-rational-function-theorem"
)

SOURCE_THEOREM_STAGE_ID = (
    "5pt-phase3-h1-h2-current-formula-rational-function-theorem-v1"
)
STAGE_ID = "5pt-phase3-h1-h2-rational-function-formal-successor-v1"
PROFILE_IDS = (
    "H1_positive",
    "H1_parity_swap",
    "H2_positive",
    "H2_parity_swap",
)

CONTRACT_TYPE = "Phase3H1H2RationalChartDegreeContract"
CANDIDATE_MAPS_TYPE = "Phase3H1H2CurrentFormulaRationalCandidateMaps"
COMPARISON_TYPE = "Phase3H1H2BDKRationalFunctionComparison"
CLEAN_REPLAY_TYPE = "Phase3H1H2RationalFunctionTheoremCleanReplay"
ARTIFACT_TYPES = (
    CONTRACT_TYPE,
    CANDIDATE_MAPS_TYPE,
    COMPARISON_TYPE,
    CLEAN_REPLAY_TYPE,
)

# The two lanes are balanced by the pre-registered functional factor-cap sums:
# 401+409 versus 413+405.  Each lane remains sequential and single-threaded.
TWO_LANE_PROFILE_PLAN = (
    ("H1_positive", "H2_parity_swap"),
    ("H1_parity_swap", "H2_positive"),
)
TWO_LANE_ESTIMATED_LANE_PEAK_GIB = 32.0
TWO_LANE_ESTIMATED_TOTAL_PEAK_GIB = 64.0
TWO_LANE_REQUIRED_MEM_AVAILABLE_GIB = 96.0

SCIENTIFIC_STATUS_SENTINEL = "REGISTRATION_AND_PUBLICATION_STATE_EXCLUDED"
READY_STATUS = "PHASE3_H1_H2_CURRENT_FORMULA_RATIONAL_FUNCTION_IDENTITY_VERIFIED"

SCIENCE_ROOT_KEYS = (
    "contract_sha256",
    "candidate_maps_sha256",
    "comparison_sha256",
)
ROOT_KEYS = (
    *SCIENCE_ROOT_KEYS,
    "clean_replay_sha256",
)

_HASH_LENGTH = 64
_CANDIDATE_FIELDS = {
    "numerator",
    "denominator",
    "numerator_term_count",
    "denominator_term_count",
    "numerator_total_degree",
    "denominator_total_degree",
    "numerator_multidegree",
    "denominator_multidegree",
}
_CONTRACT_EVIDENCE_FIELDS = {
    "pretarget_import_audit",
    "pretarget_source_pin_audit",
    "chart_audit",
    "fresh_holdout_audit",
    "symbolic_Kira_exact_bounds",
    "symbolic_Kira_denominator_factor_caps",
    "chart_denominator_contract",
}
_FREEZE_EVIDENCE = {
    "full_31_graph_stream_complete": True,
    "all_472_sources_reduced": True,
    "symbolic_poles_and_logs_zero": True,
    "P5_coefficient_valuation_at_least_one_functionally": True,
    "target_modules_imported": False,
    "formal_CAS_written": False,
}
_OPERATIONAL_CANDIDATE_KEYS = {
    "full_pilot_estimated_peak_GiB",
    "full_pilot_peak_is_measured",
    "full_pilot_MemAvailable_gate_GiB",
    "transient_MemAvailable_pulse_does_not_authorize_full_pilot",
}
_PUBLICATION_CLAIM_KEYS = {
    "formal_artifact_write_authorized",
    "full_candidate_extraction_complete",
    "H1_function_identity_verified",
    "H2_function_identity_verified",
    "public_zero_write_replay_complete",
}
_LIVE_SCIENCE_CAPABILITY = object()
_STORED_SCIENCE_CAPABILITY = object()


class Phase3H1H2FormalError(ValueError):
    """A formal root, registration commitment, or replay boundary changed."""


class FormalRegistrationPending(Phase3H1H2FormalError):
    """Formal storage was requested before both authorization gates closed."""


@dataclass(frozen=True, slots=True)
class TwoLaneOperationalPlan:
    """Operational-only spawn plan; it is excluded from scientific roots."""

    start_method: str
    lanes: tuple[tuple[str, ...], ...]
    child_thread_count: int
    estimated_lane_peak_gib: float
    estimated_total_peak_gib: float
    required_mem_available_gib: float
    observed_mem_available_gib: float
    target_modules_forbidden_in_children: bool
    execution_implemented: bool
    selected_execution_mode: str
    two_lane_executed: bool


def make_two_lane_operational_plan(
    mem_available_gib: float,
) -> TwoLaneOperationalPlan:
    """Evaluate a two-lane candidate plan without claiming it is implemented."""

    if not isinstance(mem_available_gib, (int, float)) or isinstance(
        mem_available_gib, bool
    ):
        raise Phase3H1H2FormalError("MemAvailable must be numeric")
    available = float(mem_available_gib)
    if available < TWO_LANE_REQUIRED_MEM_AVAILABLE_GIB:
        raise FormalRegistrationPending(
            "two-lane H1/H2 gate requires "
            f"{TWO_LANE_REQUIRED_MEM_AVAILABLE_GIB:.0f}GiB MemAvailable"
        )
    return TwoLaneOperationalPlan(
        start_method="spawn",
        lanes=TWO_LANE_PROFILE_PLAN,
        child_thread_count=1,
        estimated_lane_peak_gib=TWO_LANE_ESTIMATED_LANE_PEAK_GIB,
        estimated_total_peak_gib=TWO_LANE_ESTIMATED_TOTAL_PEAK_GIB,
        required_mem_available_gib=TWO_LANE_REQUIRED_MEM_AVAILABLE_GIB,
        observed_mem_available_gib=available,
        target_modules_forbidden_in_children=True,
        execution_implemented=False,
        selected_execution_mode="single_lane",
        two_lane_executed=False,
    )


def merge_two_lane_profile_results(
    lane_results: Mapping[int, Sequence[Mapping[str, Any]]],
) -> tuple[Mapping[str, Any], ...]:
    """Validate child isolation and return results in canonical profile order.

    This helper intentionally does not freeze candidates or import a target.
    The parent may do so only after this function has received both complete
    lanes and returned all four target-unread records.
    """

    if not isinstance(lane_results, Mapping):
        raise Phase3H1H2FormalError("two-lane results must be a mapping")
    results = lane_results
    if set(results) != {0, 1}:
        raise Phase3H1H2FormalError("both deterministic H1/H2 lanes are required")
    by_profile: dict[str, Mapping[str, Any]] = {}
    for lane_id, expected_profiles in enumerate(TWO_LANE_PROFILE_PLAN):
        rows = _sequence(results[lane_id], f"lane {lane_id}")
        if len(rows) != len(expected_profiles):
            raise Phase3H1H2FormalError(f"lane {lane_id} profile count changed")
        for position, (expected_profile, raw_record) in enumerate(
            zip(expected_profiles, rows)
        ):
            record = _mapping(raw_record, f"lane {lane_id} record {position}")
            required = {
                "lane_id",
                "lane_position",
                "profile_id",
                "candidate",
                "summary",
                "child_thread_count",
                "target_modules_loaded",
                "formal_CAS_written",
            }
            if set(record) != required:
                raise Phase3H1H2FormalError("spawn child result schema changed")
            if (
                record["lane_id"] != lane_id
                or record["lane_position"] != position
                or record["profile_id"] != expected_profile
                or record["child_thread_count"] != 1
                or record["target_modules_loaded"] is not False
                or record["formal_CAS_written"] is not False
            ):
                raise Phase3H1H2FormalError(
                    f"spawn child isolation/order changed for {expected_profile}"
                )
            _candidate_payload(record["candidate"], f"spawn {expected_profile}")
            _mapping(record["summary"], f"spawn summary {expected_profile}")
            if expected_profile in by_profile:
                raise Phase3H1H2FormalError("duplicate spawned profile result")
            by_profile[expected_profile] = _plain(dict(record))
    if set(by_profile) != set(PROFILE_IDS):
        raise Phase3H1H2FormalError("spawned profile closure changed")
    return tuple(by_profile[profile] for profile in PROFILE_IDS)


def _plain(value: Any) -> Any:
    return json.loads(canonical_json_bytes(value).decode("utf-8"))


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise Phase3H1H2FormalError(f"{label} must be a string-keyed mapping")
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise Phase3H1H2FormalError(f"{label} must be a sequence")
    return value


def _require_hash(value: Any, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != _HASH_LENGTH
        or value != value.lower()
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise Phase3H1H2FormalError(f"{label} must be a lowercase SHA-256")
    return value


def _sha256_file(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _strip_implementation_digests(section: Any, label: str) -> None:
    records = _mapping(section, label)
    for name, raw_record in records.items():
        record = _mapping(raw_record, f"{label}.{name}")
        for key in tuple(record):
            if key == "sha256" or key.endswith("_raw_sha256") or key.endswith(
                "_file_sha256"
            ):
                del record[key]


def registration_normalized_scientific_view(spec: Mapping[str, Any]) -> dict[str, Any]:
    """Return the scientific StageSpec view with registration cycles removed.

    External scientific roots and target provenance remain committed.  Only
    publication/registration state, this stage's implementation digests, and
    operational memory/worker policy are normalized away.  Live implementation
    bytes are bound separately by :func:`registration_normalized_snapshot_commitment`.
    """

    view = _plain(dict(_mapping(spec, "StageSpec")))
    if view.get("stage_id") != STAGE_ID:
        raise Phase3H1H2FormalError("formal helper received the wrong StageSpec")
    view["status"] = SCIENTIFIC_STATUS_SENTINEL
    view.pop("registration", None)
    view.pop("execution_gate", None)

    source_pins = _mapping(view.get("source_pins"), "source_pins")
    for section_name in (
        "candidate_implementations",
        "draft_stage_sources",
        "formal_stage_sources",
    ):
        if section_name in source_pins:
            _strip_implementation_digests(
                source_pins[section_name], f"source_pins.{section_name}"
            )

    extraction = view.get("candidate_extraction")
    if isinstance(extraction, dict):
        for key in _OPERATIONAL_CANDIDATE_KEYS:
            extraction.pop(key, None)

    execution = view.get("execution")
    if isinstance(execution, dict):
        for key in tuple(execution):
            if (
                key.startswith("default_")
                or key.endswith("_workers")
                or "memory" in key.lower()
                or "thread" in key.lower()
            ):
                execution.pop(key)

    claim = view.get("claim_boundary")
    if isinstance(claim, dict):
        if "status" in claim:
            claim["status"] = SCIENTIFIC_STATUS_SENTINEL
        for key in _PUBLICATION_CLAIM_KEYS:
            if key in claim:
                claim[key] = SCIENTIFIC_STATUS_SENTINEL

    artifact_plan = view.get("artifact_plan")
    if isinstance(artifact_plan, dict):
        for key in tuple(artifact_plan):
            if key in {"formal_root", "formal_artifact_root"} or key.startswith(
                "registered_"
            ):
                artifact_plan.pop(key)
    return view


def stage_spec_scientific_hash(spec: Mapping[str, Any]) -> str:
    return canonical_json_hash(registration_normalized_scientific_view(spec))


def _logical_path(value: str) -> str:
    if not isinstance(value, str) or not value or "\\" in value:
        raise Phase3H1H2FormalError("snapshot paths must be non-empty POSIX paths")
    parsed = PurePosixPath(value)
    if parsed.is_absolute() or ".." in parsed.parts or parsed.as_posix() != value:
        raise Phase3H1H2FormalError(f"unsafe snapshot logical path: {value!r}")
    return value


def capture_file_snapshots(files: Mapping[str, str | Path]) -> tuple[dict[str, Any], ...]:
    """Capture sorted content and metadata records for regular, non-symlink files."""

    records = []
    for logical, source in sorted(_mapping(files, "snapshot files").items()):
        logical_path = _logical_path(logical)
        path = Path(source)
        if path.is_symlink():
            raise Phase3H1H2FormalError(f"snapshot input is a symlink: {logical_path}")
        try:
            resolved = path.resolve(strict=True)
            stat = resolved.stat()
        except OSError as exc:
            raise Phase3H1H2FormalError(
                f"cannot snapshot input {logical_path}: {exc}"
            ) from exc
        if not resolved.is_file():
            raise Phase3H1H2FormalError(f"snapshot input is not a file: {logical_path}")
        records.append(
            {
                "path": logical_path,
                "size_bytes": stat.st_size,
                "mtime_ns": stat.st_mtime_ns,
                "file_sha256": _sha256_file(resolved),
            }
        )
    if not records:
        raise Phase3H1H2FormalError("at least one input snapshot is required")
    return tuple(records)


def registration_normalized_snapshot_commitment(
    snapshots: Sequence[Mapping[str, Any]],
    *,
    active_spec_path: str,
    stage_spec_scientific_sha256: str,
) -> str:
    """Bind live input content without hashing mutable registration fields."""

    active = _logical_path(active_spec_path)
    scientific_hash = _require_hash(
        stage_spec_scientific_sha256, "StageSpec scientific hash"
    )
    normalized = []
    active_count = 0
    previous = None
    for raw_record in _sequence(snapshots, "input snapshots"):
        record = _mapping(raw_record, "input snapshot")
        if set(record) != {"path", "size_bytes", "mtime_ns", "file_sha256"}:
            raise Phase3H1H2FormalError("input snapshot schema changed")
        path = _logical_path(record["path"])
        if previous is not None and path <= previous:
            raise Phase3H1H2FormalError("input snapshots must be sorted and unique")
        previous = path
        _require_hash(record["file_sha256"], f"snapshot {path}")
        if path == active:
            active_count += 1
            normalized.append(
                {"path": path, "stage_spec_scientific_sha256": scientific_hash}
            )
        else:
            normalized.append({"path": path, "file_sha256": record["file_sha256"]})
    if active_count != 1:
        raise Phase3H1H2FormalError(
            "active StageSpec is absent or duplicated in input snapshots"
        )
    return canonical_json_hash(normalized)


def _candidate_payload(value: Any, label: str) -> dict[str, Any]:
    payload = _plain(dict(_mapping(value, label)))
    if set(payload) != _CANDIDATE_FIELDS:
        raise Phase3H1H2FormalError(f"{label} rational-function payload changed")
    for key in ("numerator", "denominator"):
        if not isinstance(payload[key], str) or not payload[key]:
            raise Phase3H1H2FormalError(f"{label}.{key} must be non-empty text")
    for key in (
        "numerator_term_count",
        "denominator_term_count",
        "numerator_total_degree",
        "denominator_total_degree",
    ):
        if type(payload[key]) is not int or payload[key] < 0:
            raise Phase3H1H2FormalError(f"{label}.{key} must be nonnegative")
    if payload["numerator_term_count"] < 1 or payload["denominator_term_count"] < 1:
        raise Phase3H1H2FormalError(f"{label} must be a nonzero rational function")
    for key in ("numerator_multidegree", "denominator_multidegree"):
        degrees = payload[key]
        if (
            not isinstance(degrees, list)
            or len(degrees) != 5
            or any(type(item) is not int or item < 0 for item in degrees)
        ):
            raise Phase3H1H2FormalError(f"{label}.{key} must have five degrees")
    return payload


def _normalized_summary(
    raw_summary: Mapping[str, Any],
    *,
    profile_id: str,
    candidate_sha256: str,
) -> dict[str, Any]:
    summary = _mapping(raw_summary, f"summary {profile_id}")
    expected = {
        "profile_id": profile_id,
        "candidate_sha256": candidate_sha256,
        "numerator_term_count": summary.get("numerator_term_count"),
        "denominator_term_count": summary.get("denominator_term_count"),
        "all_poles_and_logs_zero": True,
        "P5_valuation_at_least_one": True,
        "full_31_graph_stream_complete": True,
        "source_union_count": 472,
    }
    for key, value in expected.items():
        if summary.get(key) != value:
            raise Phase3H1H2FormalError(
                f"profile summary changed for {profile_id}: {key}"
            )
    for key in ("numerator_term_count", "denominator_term_count"):
        if type(expected[key]) is not int or expected[key] < 1:
            raise Phase3H1H2FormalError(f"invalid {key} for {profile_id}")
    return expected


def _validate_comparison(
    comparison: Mapping[str, Any],
    *,
    candidate_freeze_sha256: str,
    candidate_hashes: Mapping[str, str],
) -> dict[str, Any]:
    payload = _plain(dict(_mapping(comparison, "post-freeze comparison")))
    required = {
        "schema_version",
        "status",
        "candidate_freeze_sha256",
        "target_provenance",
        "target_modules_imported_only_after_candidate_freeze",
        "comparisons",
        "comparisons_sha256",
        "current_formula_H1_H2_function_identity",
        "generic_reconstructed_representative_claimed",
        "scientific_full_numerator_certificate",
    }
    if set(payload) != required:
        raise Phase3H1H2FormalError("post-freeze comparison schema changed")
    if (
        payload["schema_version"] != 1
        or payload["status"] != READY_STATUS
        or payload["candidate_freeze_sha256"] != candidate_freeze_sha256
        or payload["target_modules_imported_only_after_candidate_freeze"] is not True
        or payload["current_formula_H1_H2_function_identity"] is not True
        or payload["generic_reconstructed_representative_claimed"] is not False
        or payload["scientific_full_numerator_certificate"] is not False
    ):
        raise Phase3H1H2FormalError("post-freeze comparison boundary changed")
    provenance = _mapping(payload["target_provenance"], "target provenance")
    if provenance.get("candidate_freeze_sha256") != candidate_freeze_sha256:
        raise Phase3H1H2FormalError("target provenance freeze changed")
    if provenance.get("opened_only_after_candidate_freeze") is not True:
        raise Phase3H1H2FormalError("target provenance was opened before freeze")
    records = _sequence(payload["comparisons"], "comparison records")
    if len(records) != len(PROFILE_IDS):
        raise Phase3H1H2FormalError("comparison record count changed")
    normalized_records = []
    for expected_profile, raw_record in zip(PROFILE_IDS, records):
        record = _plain(dict(_mapping(raw_record, f"comparison {expected_profile}")))
        if set(record) != {
            "profile_id",
            "candidate_sha256",
            "target_sha256",
            "cleared_residual_term_count",
            "exact_zero",
        }:
            raise Phase3H1H2FormalError("comparison record schema changed")
        _require_hash(record["target_sha256"], f"target {expected_profile}")
        if (
            record["profile_id"] != expected_profile
            or record["candidate_sha256"] != candidate_hashes[expected_profile]
            or record["cleared_residual_term_count"] != 0
            or record["exact_zero"] is not True
        ):
            raise Phase3H1H2FormalError(
                f"comparison identity changed for {expected_profile}"
            )
        normalized_records.append(record)
    if payload["comparisons_sha256"] != canonical_json_hash(normalized_records):
        raise Phase3H1H2FormalError("comparison records hash changed")
    payload["comparisons"] = normalized_records
    return payload


@dataclass(frozen=True, slots=True)
class FormalScienceArtifacts:
    """The three scientific objects that exist before independent replay."""

    contract: Mapping[str, Any]
    candidate_maps: Mapping[str, Any]
    comparison: Mapping[str, Any]
    no_store_total_root_sha256: str
    _capability: object = field(repr=False, compare=False)

    def ordered(self) -> tuple[Mapping[str, Any], ...]:
        return self.contract, self.candidate_maps, self.comparison

    def roots(self) -> dict[str, str]:
        return {
            key: artifact["content_hash"]
            for key, artifact in zip(SCIENCE_ROOT_KEYS, self.ordered())
        }


def _require_live_science(artifacts: FormalScienceArtifacts) -> None:
    if (
        not isinstance(artifacts, FormalScienceArtifacts)
        or artifacts._capability is not _LIVE_SCIENCE_CAPABILITY
    ):
        raise Phase3H1H2FormalError(
            "a live theorem recomputation capability is required"
        )


def make_formal_artifacts(
    *,
    stage_spec_scientific_sha256: str,
    input_snapshots_sha256: str,
    contract_evidence: Mapping[str, Any],
    pretarget_upstream_hashes: Sequence[str],
    predecessor_no_store_observation_sha256: str,
    candidate_maps: Mapping[str, Mapping[str, Any]],
    candidate_evidence: Mapping[str, Any],
    candidate_freeze_sha256: str,
    profile_summaries: Sequence[Mapping[str, Any]],
    post_freeze_comparison: Mapping[str, Any],
    registered_no_store_total_root_sha256: str | None = None,
) -> FormalScienceArtifacts:
    """Construct only the three pre-replay scientific objects without writing."""

    spec_hash = _require_hash(
        stage_spec_scientific_sha256, "StageSpec scientific hash"
    )
    snapshots_hash = _require_hash(input_snapshots_sha256, "input snapshot hash")
    evidence = _plain(dict(_mapping(contract_evidence, "contract evidence")))
    if set(evidence) != _CONTRACT_EVIDENCE_FIELDS:
        raise Phase3H1H2FormalError("contract evidence schema changed")
    upstreams = [
        _require_hash(value, "pretarget upstream hash")
        for value in _sequence(pretarget_upstream_hashes, "pretarget upstream hashes")
    ]
    if len(set(upstreams)) != 6:
        raise Phase3H1H2FormalError("contract requires six distinct pretarget roots")
    predecessor_root = _require_hash(
        predecessor_no_store_observation_sha256,
        "predecessor no-store observation",
    )
    if predecessor_root in upstreams:
        raise Phase3H1H2FormalError(
            "predecessor no-store observation must be a distinct upstream"
        )

    contract_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "source_theorem_stage_id": SOURCE_THEOREM_STAGE_ID,
        "predecessor_no_store_observation_sha256": predecessor_root,
        "status": "PHASE3_H1_H2_RATIONAL_CHART_DEGREE_CONTRACT_FROZEN",
        "stage_spec_scientific_sha256": spec_hash,
        "input_snapshot_commitment_kind": (
            "content_only_registration_normalized_active_spec_scientific_v1"
        ),
        "input_snapshots_sha256": snapshots_hash,
        **evidence,
        "target_modules_imported": False,
        "formal_CAS_written": False,
    }
    contract = make_artifact(
        artifact_type=CONTRACT_TYPE,
        spec_hash=spec_hash,
        payload=contract_payload,
        upstream_hashes=[*upstreams, predecessor_root],
    )

    maps = _mapping(candidate_maps, "candidate maps")
    if tuple(maps) != PROFILE_IDS:
        raise Phase3H1H2FormalError("candidate profile order changed")
    summaries = _sequence(profile_summaries, "profile summaries")
    if len(summaries) != len(PROFILE_IDS):
        raise Phase3H1H2FormalError("profile summary count changed")
    freeze_evidence = _plain(dict(_mapping(candidate_evidence, "candidate evidence")))
    if freeze_evidence != _FREEZE_EVIDENCE:
        raise Phase3H1H2FormalError("candidate freeze evidence changed")

    profiles = []
    candidate_hashes: dict[str, str] = {}
    normalized_summaries = []
    for profile_id, raw_summary in zip(PROFILE_IDS, summaries):
        candidate = _candidate_payload(maps[profile_id], f"candidate {profile_id}")
        candidate_hash = canonical_json_hash(candidate)
        candidate_hashes[profile_id] = candidate_hash
        summary = _normalized_summary(
            raw_summary,
            profile_id=profile_id,
            candidate_sha256=candidate_hash,
        )
        if (
            summary["numerator_term_count"] != candidate["numerator_term_count"]
            or summary["denominator_term_count"]
            != candidate["denominator_term_count"]
        ):
            raise Phase3H1H2FormalError(
                f"candidate/summary term counts differ for {profile_id}"
            )
        profiles.append(
            {
                "profile_id": profile_id,
                "candidate": candidate,
                "candidate_sha256": candidate_hash,
                "summary": summary,
            }
        )
        normalized_summaries.append(summary)
    freeze_payload = {
        "stage_id": SOURCE_THEOREM_STAGE_ID,
        "profiles": [
            {"profile_id": row["profile_id"], "candidate": row["candidate"]}
            for row in profiles
        ],
        "evidence": freeze_evidence,
    }
    live_freeze_hash = canonical_json_hash(freeze_payload)
    if _require_hash(candidate_freeze_sha256, "candidate freeze") != live_freeze_hash:
        raise Phase3H1H2FormalError("candidate freeze differs from live maps")

    ordered_candidate_hashes = [candidate_hashes[profile] for profile in PROFILE_IDS]
    candidate_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "source_theorem_stage_id": SOURCE_THEOREM_STAGE_ID,
        "predecessor_no_store_observation_sha256": predecessor_root,
        "status": "PHASE3_H1_H2_CURRENT_FORMULA_RATIONAL_CANDIDATES_FROZEN",
        "rational_chart_contract_sha256": contract["content_hash"],
        "candidate_freeze_sha256": live_freeze_hash,
        "candidate_evidence": freeze_evidence,
        "ordered_profiles": profiles,
        "ordered_profile_candidate_sha256": canonical_json_hash(
            ordered_candidate_hashes
        ),
        "profile_summaries_sha256": canonical_json_hash(normalized_summaries),
        "target_modules_imported_before_candidate_freeze": False,
        "formal_CAS_written_during_candidate_construction": False,
    }
    candidate_artifact = make_artifact(
        artifact_type=CANDIDATE_MAPS_TYPE,
        spec_hash=spec_hash,
        payload=candidate_payload,
        upstream_hashes=[contract["content_hash"]],
    )

    comparison_core = _validate_comparison(
        post_freeze_comparison,
        candidate_freeze_sha256=live_freeze_hash,
        candidate_hashes=candidate_hashes,
    )
    no_store_core = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "source_theorem_stage_id": SOURCE_THEOREM_STAGE_ID,
        "predecessor_no_store_observation_sha256": predecessor_root,
        "stage_spec_scientific_sha256": spec_hash,
        "input_snapshots_sha256": snapshots_hash,
        "contract_evidence_sha256": canonical_json_hash(evidence),
        "candidate_freeze_sha256": live_freeze_hash,
        "ordered_profile_candidate_sha256": candidate_payload[
            "ordered_profile_candidate_sha256"
        ],
        "profile_summaries_sha256": candidate_payload["profile_summaries_sha256"],
        "target_provenance_sha256": canonical_json_hash(
            comparison_core["target_provenance"]
        ),
        "comparisons_sha256": comparison_core["comparisons_sha256"],
        "post_freeze_comparison_sha256": canonical_json_hash(comparison_core),
        "persistent_artifact_count": 0,
        "formal_CAS_written": False,
    }
    no_store_root = canonical_json_hash(no_store_core)
    if (
        registered_no_store_total_root_sha256 is not None
        and _require_hash(
            registered_no_store_total_root_sha256,
            "registered no-store total root",
        )
        != no_store_root
    ):
        raise FormalRegistrationPending(
            "registered no-store total root differs from the live proof"
        )

    comparison_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "source_theorem_stage_id": SOURCE_THEOREM_STAGE_ID,
        "predecessor_no_store_observation_sha256": predecessor_root,
        "status": READY_STATUS,
        "candidate_maps_artifact_sha256": candidate_artifact["content_hash"],
        "no_store_total_root_sha256": no_store_root,
        "comparison": comparison_core,
        "generic_reconstructed_representative_claimed": False,
        "scientific_full_numerator_certificate": False,
    }
    comparison_artifact = make_artifact(
        artifact_type=COMPARISON_TYPE,
        spec_hash=spec_hash,
        payload=comparison_payload,
        upstream_hashes=[candidate_artifact["content_hash"]],
    )
    result = FormalScienceArtifacts(
        contract=contract,
        candidate_maps=candidate_artifact,
        comparison=comparison_artifact,
        no_store_total_root_sha256=no_store_root,
        _capability=_LIVE_SCIENCE_CAPABILITY,
    )
    validate_science_artifact_chain(result.ordered())
    return result


def validate_science_artifact_chain(
    artifacts: Sequence[Mapping[str, Any]],
) -> tuple[Mapping[str, Any], ...]:
    """Validate the three objects that may exist before independent replay."""

    rows = tuple(_sequence(artifacts, "formal science artifacts"))
    if len(rows) != 3:
        raise Phase3H1H2FormalError("formal build requires exactly three objects")
    for artifact, expected_type in zip(rows, ARTIFACT_TYPES[:3]):
        verify_artifact(artifact)
        if artifact["artifact_type"] != expected_type:
            raise Phase3H1H2FormalError("formal science artifact order/type changed")
    spec_hashes = {artifact["spec_hash"] for artifact in rows}
    if len(spec_hashes) != 1:
        raise Phase3H1H2FormalError("formal artifact scientific spec hashes differ")
    contract, candidate, comparison = rows
    contract_payload = _mapping(contract["payload"], "formal contract payload")
    candidate_payload = _mapping(candidate["payload"], "formal candidate payload")
    comparison_payload = _mapping(
        comparison["payload"], "formal comparison payload"
    )
    predecessor_root = _require_hash(
        contract_payload.get("predecessor_no_store_observation_sha256"),
        "contract predecessor no-store observation",
    )
    if (
        contract_payload.get("stage_id") != STAGE_ID
        or candidate_payload.get("stage_id") != STAGE_ID
        or comparison_payload.get("stage_id") != STAGE_ID
        or contract_payload.get("source_theorem_stage_id")
        != SOURCE_THEOREM_STAGE_ID
        or candidate_payload.get("source_theorem_stage_id")
        != SOURCE_THEOREM_STAGE_ID
        or comparison_payload.get("source_theorem_stage_id")
        != SOURCE_THEOREM_STAGE_ID
        or candidate_payload.get("predecessor_no_store_observation_sha256")
        != predecessor_root
        or comparison_payload.get("predecessor_no_store_observation_sha256")
        != predecessor_root
        or len(contract["upstream_hashes"]) != 7
        or predecessor_root not in contract["upstream_hashes"]
    ):
        raise Phase3H1H2FormalError("formal successor predecessor lineage changed")
    if candidate["upstream_hashes"] != [contract["content_hash"]]:
        raise Phase3H1H2FormalError("contract-to-candidate dependency changed")
    if comparison["upstream_hashes"] != [candidate["content_hash"]]:
        raise Phase3H1H2FormalError("candidate-to-comparison dependency changed")
    if candidate_payload.get("rational_chart_contract_sha256") != contract[
        "content_hash"
    ]:
        raise Phase3H1H2FormalError("candidate payload contract root changed")
    if comparison_payload.get("candidate_maps_artifact_sha256") != candidate[
        "content_hash"
    ]:
        raise Phase3H1H2FormalError("comparison payload candidate root changed")
    if comparison_payload.get("generic_reconstructed_representative_claimed") is not False:
        raise Phase3H1H2FormalError("generic representative overclaim")
    if comparison_payload.get("scientific_full_numerator_certificate") is not False:
        raise Phase3H1H2FormalError("full numerator overclaim")
    _require_hash(
        comparison_payload.get("no_store_total_root_sha256"),
        "comparison no-store root",
    )
    return rows


def _three_object_storage_records(
    artifacts: FormalScienceArtifacts,
) -> list[dict[str, Any]]:
    validate_science_artifact_chain(artifacts.ordered())
    records = []
    for artifact in artifacts.ordered():
        encoded = artifact_bytes(artifact)
        records.append(
            {
                "relative_path": (
                    f"{artifact['artifact_type']}/{artifact['content_hash']}.json"
                ),
                "size_bytes": len(encoded),
                "canonical_bytes_sha256": sha256(encoded).hexdigest(),
            }
        )
    return records


def three_object_storage_commitment(artifacts: FormalScienceArtifacts) -> str:
    """Commit deterministic bytes and sizes, deliberately excluding mtimes."""

    return canonical_json_hash(_three_object_storage_records(artifacts))


def _clean_payload(artifacts: FormalScienceArtifacts) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": "PHASE3_H1_H2_RATIONAL_FUNCTION_THEOREM_CLEAN_REPLAY",
        "stage_spec_scientific_sha256": artifacts.contract["spec_hash"],
        "no_store_total_root_sha256": artifacts.no_store_total_root_sha256,
        **artifacts.roots(),
        "three_object_canonical_bytes_size_commitment_sha256": (
            three_object_storage_commitment(artifacts)
        ),
        "independent_fresh_three_object_recomputation_completed": True,
        "stored_three_objects_match_live_canonical_bytes": True,
        "stored_three_bytes_sizes_mtimes_unchanged_during_replay": True,
        "artifact_write_count_before_terminal_clean_append": 0,
        "terminal_clean_appended_only_after_verified_replay": True,
        "subsequent_public_zero_write_replay_required_for_promotion": True,
        "actual_mtime_values_excluded_from_registered_clean_hash": True,
        "generic_reconstructed_representative_claimed": False,
        "scientific_full_numerator_certificate": False,
    }


def _make_clean_after_verified_replay(
    artifacts: FormalScienceArtifacts,
) -> dict[str, Any]:
    """Private constructor; callers must first complete the replay transaction."""

    return make_artifact(
        artifact_type=CLEAN_REPLAY_TYPE,
        spec_hash=artifacts.contract["spec_hash"],
        payload=_clean_payload(artifacts),
        upstream_hashes=list(artifacts.roots().values()),
    )


def expected_clean_replay_sha256(artifacts: FormalScienceArtifacts) -> str:
    """Return only the pre-registrable terminal hash, never a Clean artifact."""

    payload = _clean_payload(artifacts)
    scientific = {
        "schema_version": 1,
        "artifact_type": CLEAN_REPLAY_TYPE,
        "spec_hash": artifacts.contract["spec_hash"],
        "payload": payload,
        "upstream_hashes": sorted(set(artifacts.roots().values())),
    }
    return canonical_json_hash(scientific)


def formal_registration_roots(
    artifacts: FormalScienceArtifacts,
) -> dict[str, str]:
    return {
        **artifacts.roots(),
        "clean_replay_sha256": expected_clean_replay_sha256(artifacts),
    }


def registered_science_roots_match(
    registered_roots: Mapping[str, Any], artifacts: FormalScienceArtifacts
) -> bool:
    try:
        registered = _mapping(registered_roots, "registered roots")
        if set(registered) != set(ROOT_KEYS):
            return False
        return all(
            _require_hash(registered[key], f"registered {key}")
            == artifacts.roots()[key]
            for key in SCIENCE_ROOT_KEYS
        )
    except Phase3H1H2FormalError:
        return False


def registered_all_roots_match(
    registered_roots: Mapping[str, Any], artifacts: FormalScienceArtifacts
) -> bool:
    if not registered_science_roots_match(registered_roots, artifacts):
        return False
    try:
        return _require_hash(
            registered_roots["clean_replay_sha256"], "registered clean root"
        ) == expected_clean_replay_sha256(artifacts)
    except (KeyError, Phase3H1H2FormalError):
        return False


def artifact_bytes(artifact: Mapping[str, Any]) -> bytes:
    verify_artifact(artifact)
    return (
        json.dumps(
            dict(artifact),
            ensure_ascii=False,
            allow_nan=False,
            indent=2,
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def create_once(path: Path, data: bytes) -> None:
    """Atomically create ``path`` or accept only byte-identical existing data."""

    if path.is_symlink() or path.parent.is_symlink():
        raise Phase3H1H2FormalError(f"formal CAS path is a symlink: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(
        prefix=f".{path.stem}.", suffix=".tmp", dir=path.parent
    )
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(temporary, path)
        except FileExistsError:
            if path.read_bytes() != data:
                raise Phase3H1H2FormalError(
                    f"create-once conflict at {path}"
                )
    finally:
        temporary.unlink(missing_ok=True)


def _append_clean_once(path: Path, data: bytes, *, previous_mtime_ns: int) -> None:
    """Atomically append a new terminal object after checking its temp mtime."""

    if path.exists() or path.is_symlink() or path.parent.is_symlink():
        raise Phase3H1H2FormalError("terminal CleanReplay already exists or is unsafe")
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(
        prefix=f".{path.stem}.", suffix=".tmp", dir=path.parent
    )
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        if temporary.read_bytes() != data:
            raise Phase3H1H2FormalError("terminal CleanReplay temporary bytes changed")
        if temporary.stat().st_mtime_ns <= previous_mtime_ns:
            raise Phase3H1H2FormalError(
                "terminal CleanReplay temporary mtime is not root-last"
            )
        try:
            os.link(temporary, path)
        except FileExistsError as exc:
            raise Phase3H1H2FormalError(
                "terminal CleanReplay appeared before atomic append"
            ) from exc
    finally:
        temporary.unlink(missing_ok=True)


def formal_paths(
    root: Path,
    registered_roots: Mapping[str, Any],
    *,
    include_clean: bool = True,
) -> tuple[Path, ...]:
    roots = _mapping(registered_roots, "registered roots")
    if set(roots) != set(ROOT_KEYS):
        raise Phase3H1H2FormalError("registered formal root keys changed")
    keys = ROOT_KEYS if include_clean else SCIENCE_ROOT_KEYS
    types = ARTIFACT_TYPES if include_clean else ARTIFACT_TYPES[:3]
    digests = [_require_hash(roots[key], f"registered {key}") for key in keys]
    return tuple(
        root / artifact_type / f"{digest}.json"
        for artifact_type, digest in zip(types, digests)
    )


def _root_entries(root: Path) -> tuple[list[Path], list[Path]]:
    if not root.exists():
        return [], []
    if root.is_symlink():
        raise Phase3H1H2FormalError("formal artifact root is a symlink")
    files: list[Path] = []
    directories: list[Path] = []
    for path in root.rglob("*"):
        if path.is_symlink():
            raise Phase3H1H2FormalError(f"formal CAS contains a symlink: {path}")
        if path.is_file():
            files.append(path)
        elif path.is_dir():
            directories.append(path)
        else:
            raise Phase3H1H2FormalError(f"formal CAS contains a special file: {path}")
    return sorted(files), sorted(directories)


def _validate_root_last_prefix(root: Path, paths: Sequence[Path]) -> int:
    files, directories = _root_entries(root)
    allowed_directories = {path.parent for path in paths}
    if any(directory not in allowed_directories for directory in directories):
        raise Phase3H1H2FormalError("formal CAS contains an unexpected directory")
    valid_prefixes = [sorted(paths[:count]) for count in range(len(paths) + 1)]
    if files not in valid_prefixes:
        raise Phase3H1H2FormalError("formal root is not a root-last prefix")
    return next(count for count, prefix in enumerate(valid_prefixes) if files == prefix)


@dataclass(frozen=True, slots=True)
class FormalFileRecord:
    relative_path: str
    size_bytes: int
    mtime_ns: int
    file_sha256: str


def _selected_file_snapshot(
    root: Path, paths: Sequence[Path]
) -> tuple[FormalFileRecord, ...]:
    records = []
    for path in paths:
        stat = path.stat()
        records.append(
            FormalFileRecord(
                relative_path=str(path.relative_to(root)),
                size_bytes=stat.st_size,
                mtime_ns=stat.st_mtime_ns,
                file_sha256=_sha256_file(path),
            )
        )
    return tuple(records)


def formal_snapshot(root: Path, paths: Sequence[Path]) -> tuple[FormalFileRecord, ...]:
    files, directories = _root_entries(root)
    if files != sorted(paths):
        raise Phase3H1H2FormalError("formal artifact inventory changed")
    allowed_directories = {path.parent for path in paths}
    if any(directory not in allowed_directories for directory in directories):
        raise Phase3H1H2FormalError("formal CAS directory inventory changed")
    return _selected_file_snapshot(root, paths)


def write_registered_root_last(
    artifacts: FormalScienceArtifacts,
    *,
    registered_roots: Mapping[str, Any],
    output_root: str | Path,
    expected_output_root: str | Path,
    cli_authorized: bool = False,
    stage_spec_authorized: bool = False,
) -> dict[str, Any]:
    """Write exactly the three registered science objects; never write Clean."""

    if cli_authorized is not True:
        raise FormalRegistrationPending("formal CAS requires explicit CLI authorization")
    if stage_spec_authorized is not True:
        raise FormalRegistrationPending("formal CAS is not StageSpec-authorized")
    _require_live_science(artifacts)
    validate_science_artifact_chain(artifacts.ordered())
    if not registered_all_roots_match(registered_roots, artifacts):
        raise FormalRegistrationPending("live formal roots differ from registration")
    root = Path(output_root)
    expected = Path(expected_output_root)
    if root.is_symlink() or expected.is_symlink():
        raise Phase3H1H2FormalError("formal artifact root may not be a symlink")
    if root.resolve(strict=False) != expected.resolve(strict=False):
        raise Phase3H1H2FormalError("formal artifact root changed")
    full_paths = formal_paths(root, registered_roots)
    science_paths = formal_paths(root, registered_roots, include_clean=False)
    prefix_count = _validate_root_last_prefix(root, full_paths)
    if prefix_count > 3:
        raise Phase3H1H2FormalError(
            "formal build refuses a pre-existing CleanReplay object"
        )
    for index, (path, artifact) in enumerate(
        zip(science_paths, artifacts.ordered())
    ):
        create_once(path, artifact_bytes(artifact))
        if path.read_bytes() != artifact_bytes(artifact):
            raise Phase3H1H2FormalError("formal artifact readback changed")
        if _validate_root_last_prefix(root, full_paths) != max(
            prefix_count, index + 1
        ):
            raise Phase3H1H2FormalError("formal three-object prefix changed")
        if index:
            previous_mtime = science_paths[index - 1].stat().st_mtime_ns
            if previous_mtime >= path.stat().st_mtime_ns:
                raise Phase3H1H2FormalError("formal root-last mtime order changed")
    snapshot = formal_snapshot(root, science_paths)
    if full_paths[3].exists():
        raise Phase3H1H2FormalError("formal build created CleanReplay prematurely")
    return {
        "ok": True,
        "status": "FORMAL_THREE_OBJECT_BUILD_PENDING_INDEPENDENT_REPLAY",
        "artifact_root": str(root.resolve()),
        "artifact_count": 3,
        **formal_registration_roots(artifacts),
        "no_store_total_root_sha256": artifacts.no_store_total_root_sha256,
        "three_object_root_last_order_verified": True,
        "clean_replay_written": False,
        "clean_replay_pending_independent_replay": True,
        "promotion_ready": False,
        "formal_snapshot_sha256": canonical_json_hash(
            [
                {
                    "relative_path": row.relative_path,
                    "size_bytes": row.size_bytes,
                    "mtime_ns": row.mtime_ns,
                    "file_sha256": row.file_sha256,
                }
                for row in snapshot
            ]
        ),
    }


@dataclass(frozen=True, slots=True)
class CleanAppendReplayState:
    root: Path
    science_paths: tuple[Path, ...]
    full_paths: tuple[Path, ...]
    registered_roots: Mapping[str, str]
    registered_no_store_total_root_sha256: str
    ready_sha256: str
    before: tuple[FormalFileRecord, ...]
    stored_bytes: tuple[bytes, ...]


def _validated_registered_roots(
    registered_roots: Mapping[str, Any],
) -> dict[str, str]:
    roots = {
        key: _require_hash(value, f"registered {key}")
        for key, value in _mapping(registered_roots, "registered roots").items()
    }
    if set(roots) != set(ROOT_KEYS):
        raise Phase3H1H2FormalError("registered formal root keys changed")
    return roots


def _resolve_replay_root(output_root: str | Path, expected_output_root: str | Path) -> Path:
    root = Path(output_root)
    expected = Path(expected_output_root)
    if root.is_symlink() or expected.is_symlink():
        raise Phase3H1H2FormalError("formal replay root may not be a symlink")
    try:
        resolved = root.resolve(strict=True)
        expected_resolved = expected.resolve(strict=True)
    except OSError as exc:
        raise Phase3H1H2FormalError(f"formal replay root is absent: {exc}") from exc
    if resolved != expected_resolved:
        raise Phase3H1H2FormalError("formal replay root changed")
    return root


def _science_from_stored(
    stored: Sequence[Mapping[str, Any]],
) -> FormalScienceArtifacts:
    contract, candidate, comparison = validate_science_artifact_chain(stored)
    no_store_root = _require_hash(
        comparison["payload"].get("no_store_total_root_sha256"),
        "stored no-store total root",
    )
    return FormalScienceArtifacts(
        contract=contract,
        candidate_maps=candidate,
        comparison=comparison,
        no_store_total_root_sha256=no_store_root,
        _capability=_STORED_SCIENCE_CAPABILITY,
    )


def begin_clean_append_replay(
    ready_sha256: str,
    *,
    registered_roots: Mapping[str, Any],
    registered_no_store_total_root_sha256: str,
    output_root: str | Path,
    expected_output_root: str | Path,
) -> CleanAppendReplayState:
    """Snapshot exactly three stored objects before an independent recomputation."""

    roots = _validated_registered_roots(registered_roots)
    if _require_hash(ready_sha256, "READY selector") != roots["comparison_sha256"]:
        raise FormalRegistrationPending("READY comparison root is not registered")
    registered_no_store = _require_hash(
        registered_no_store_total_root_sha256,
        "registered no-store total root",
    )
    root = _resolve_replay_root(output_root, expected_output_root)
    full_paths = formal_paths(root, roots)
    science_paths = formal_paths(root, roots, include_clean=False)
    if _validate_root_last_prefix(root, full_paths) != 3:
        raise Phase3H1H2FormalError(
            "clean-append replay requires exactly the three-object prefix"
        )
    before = formal_snapshot(root, science_paths)
    stored = tuple(
        read_artifact(path, expected_content_hash=roots[key])
        for path, key in zip(science_paths, SCIENCE_ROOT_KEYS)
    )
    stored_science = _science_from_stored(stored)
    if not registered_all_roots_match(roots, stored_science):
        raise Phase3H1H2FormalError("stored three-object roots changed")
    if stored_science.no_store_total_root_sha256 != registered_no_store:
        raise Phase3H1H2FormalError("stored no-store total root changed")
    return CleanAppendReplayState(
        root=root,
        science_paths=science_paths,
        full_paths=full_paths,
        registered_roots=roots,
        registered_no_store_total_root_sha256=registered_no_store,
        ready_sha256=ready_sha256,
        before=before,
        stored_bytes=tuple(path.read_bytes() for path in science_paths),
    )


def replay_and_append_clean(
    state: CleanAppendReplayState,
    live_artifacts: FormalScienceArtifacts,
    *,
    cli_authorized: bool = False,
    stage_spec_authorized: bool = False,
) -> dict[str, Any]:
    """Verify the three objects again, then append exactly one registered Clean."""

    if cli_authorized is not True:
        raise FormalRegistrationPending("clean append requires explicit CLI authorization")
    if stage_spec_authorized is not True:
        raise FormalRegistrationPending("clean append is not StageSpec-authorized")
    if not isinstance(state, CleanAppendReplayState):
        raise Phase3H1H2FormalError("a live clean-append replay state is required")
    _require_live_science(live_artifacts)
    validate_science_artifact_chain(live_artifacts.ordered())
    if not registered_all_roots_match(state.registered_roots, live_artifacts):
        raise Phase3H1H2FormalError("clean-append replay roots changed")
    if (
        live_artifacts.no_store_total_root_sha256
        != state.registered_no_store_total_root_sha256
    ):
        raise Phase3H1H2FormalError("clean-append no-store root changed")

    # Re-read every trust input at the write boundary.  A caller-created state
    # object is insufficient: inventory, metadata, bytes, envelopes, and the
    # live recomputation are all checked again immediately before append.
    if _validate_root_last_prefix(state.root, state.full_paths) != 3:
        raise Phase3H1H2FormalError("formal root changed before clean append")
    current_before = formal_snapshot(state.root, state.science_paths)
    if current_before != state.before:
        raise Phase3H1H2FormalError(
            "three stored bytes, sizes, or mtimes changed during replay"
        )
    stored_now = tuple(
        read_artifact(path, expected_content_hash=state.registered_roots[key])
        for path, key in zip(state.science_paths, SCIENCE_ROOT_KEYS)
    )
    stored_science = _science_from_stored(stored_now)
    if not registered_all_roots_match(state.registered_roots, stored_science):
        raise Phase3H1H2FormalError("stored roots changed before clean append")
    current_bytes = tuple(path.read_bytes() for path in state.science_paths)
    if current_bytes != state.stored_bytes:
        raise Phase3H1H2FormalError("stored canonical bytes changed during replay")
    live_bytes = tuple(artifact_bytes(row) for row in live_artifacts.ordered())
    if live_bytes != current_bytes:
        raise Phase3H1H2FormalError("live three-object replay bytes changed")
    if three_object_storage_commitment(stored_science) != three_object_storage_commitment(
        live_artifacts
    ):
        raise Phase3H1H2FormalError("three-object storage commitment changed")
    if formal_snapshot(state.root, state.science_paths) != state.before:
        raise Phase3H1H2FormalError(
            "formal root changed at the clean append boundary"
        )

    clean = _make_clean_after_verified_replay(live_artifacts)
    if clean["content_hash"] != state.registered_roots["clean_replay_sha256"]:
        raise Phase3H1H2FormalError("verified replay clean root changed")
    clean_path = state.full_paths[3]
    if clean_path.exists():
        raise Phase3H1H2FormalError("CleanReplay exists before verified append")
    if (
        _validate_root_last_prefix(state.root, state.full_paths) != 3
        or formal_snapshot(state.root, state.science_paths) != state.before
        or tuple(path.read_bytes() for path in state.science_paths)
        != state.stored_bytes
    ):
        raise Phase3H1H2FormalError(
            "three-object root changed at the atomic clean write instant"
        )
    _append_clean_once(
        clean_path,
        artifact_bytes(clean),
        previous_mtime_ns=state.science_paths[-1].stat().st_mtime_ns,
    )
    if clean_path.read_bytes() != artifact_bytes(clean):
        raise Phase3H1H2FormalError("terminal CleanReplay readback changed")
    if _selected_file_snapshot(state.root, state.science_paths) != state.before:
        raise Phase3H1H2FormalError("clean append modified the first three objects")
    full_snapshot = formal_snapshot(state.root, state.full_paths)
    if state.science_paths[-1].stat().st_mtime_ns >= clean_path.stat().st_mtime_ns:
        raise Phase3H1H2FormalError("terminal CleanReplay is not root-last")
    return {
        "ok": True,
        "status": "CLEAN_REPLAY_APPENDED_PUBLIC_ZERO_WRITE_REPLAY_REQUIRED",
        "mode": "FRESH_THREE_OBJECT_REPLAY_THEN_APPEND_ONE_CLEAN",
        "READY_comparison_sha256": state.ready_sha256,
        "clean_replay_sha256": state.registered_roots["clean_replay_sha256"],
        "candidate_freeze_sha256": live_artifacts.candidate_maps["payload"][
            "candidate_freeze_sha256"
        ],
        "three_stored_objects_match_live_recomputation": True,
        "three_stored_bytes_sizes_mtimes_unchanged": True,
        "artifact_write_count": 1,
        "only_terminal_clean_written": True,
        "formal_artifact_count": len(full_snapshot),
        "public_zero_write_replay_required_for_promotion": True,
        "promotion_ready": False,
        "generic_reconstructed_representative_claimed": False,
        "scientific_full_numerator_certificate": False,
    }


@dataclass(frozen=True, slots=True)
class FormalReplayState:
    root: Path
    paths: tuple[Path, ...]
    registered_roots: Mapping[str, str]
    registered_no_store_total_root_sha256: str
    ready_sha256: str
    before: tuple[FormalFileRecord, ...]
    stored_bytes: tuple[bytes, ...]


def _validate_complete_chain(
    stored: Sequence[Mapping[str, Any]],
) -> FormalScienceArtifacts:
    if len(stored) != 4:
        raise Phase3H1H2FormalError("complete formal root requires four objects")
    science = _science_from_stored(stored[:3])
    clean = stored[3]
    verify_artifact(clean)
    if clean["artifact_type"] != CLEAN_REPLAY_TYPE:
        raise Phase3H1H2FormalError("terminal CleanReplay type changed")
    expected = _make_clean_after_verified_replay(science)
    if artifact_bytes(clean) != artifact_bytes(expected):
        raise Phase3H1H2FormalError("terminal CleanReplay evidence changed")
    return science


def begin_zero_write_replay(
    ready_sha256: str,
    *,
    registered_roots: Mapping[str, Any],
    registered_no_store_total_root_sha256: str,
    output_root: str | Path,
    expected_output_root: str | Path,
) -> FormalReplayState:
    """Open and snapshot the complete four-object root for public replay."""

    roots = _validated_registered_roots(registered_roots)
    if _require_hash(ready_sha256, "READY selector") != roots["comparison_sha256"]:
        raise FormalRegistrationPending("READY comparison root is not registered")
    registered_no_store = _require_hash(
        registered_no_store_total_root_sha256,
        "registered no-store total root",
    )
    root = _resolve_replay_root(output_root, expected_output_root)
    paths = formal_paths(root, roots)
    before = formal_snapshot(root, paths)
    stored = tuple(
        read_artifact(path, expected_content_hash=roots[key])
        for path, key in zip(paths, ROOT_KEYS)
    )
    science = _validate_complete_chain(stored)
    if not registered_all_roots_match(roots, science):
        raise Phase3H1H2FormalError("complete registered roots changed")
    if science.no_store_total_root_sha256 != registered_no_store:
        raise Phase3H1H2FormalError("complete no-store root changed")
    return FormalReplayState(
        root=root,
        paths=paths,
        registered_roots=roots,
        registered_no_store_total_root_sha256=registered_no_store,
        ready_sha256=ready_sha256,
        before=before,
        stored_bytes=tuple(path.read_bytes() for path in paths),
    )


def finish_zero_write_replay(
    state: FormalReplayState,
    live_artifacts: FormalScienceArtifacts,
) -> dict[str, Any]:
    """Finish a subsequent public replay without any persistent write."""

    if not isinstance(state, FormalReplayState):
        raise Phase3H1H2FormalError("a live formal replay state is required")
    _require_live_science(live_artifacts)
    validate_science_artifact_chain(live_artifacts.ordered())
    if not registered_all_roots_match(state.registered_roots, live_artifacts):
        raise Phase3H1H2FormalError("public zero-write replay roots changed")
    if (
        live_artifacts.no_store_total_root_sha256
        != state.registered_no_store_total_root_sha256
    ):
        raise Phase3H1H2FormalError("public replay no-store root changed")
    if formal_snapshot(state.root, state.paths) != state.before:
        raise Phase3H1H2FormalError(
            "public replay modified formal bytes, sizes, or mtimes"
        )
    expected_clean = _make_clean_after_verified_replay(live_artifacts)
    live_bytes = tuple(
        [artifact_bytes(row) for row in live_artifacts.ordered()]
        + [artifact_bytes(expected_clean)]
    )
    if live_bytes != state.stored_bytes:
        raise Phase3H1H2FormalError("public replay formal bytes changed")
    if formal_snapshot(state.root, state.paths) != state.before:
        raise Phase3H1H2FormalError(
            "public replay modified formal bytes, sizes, or mtimes"
        )
    return {
        "ok": True,
        "status": READY_STATUS,
        "mode": "STRICT_PUBLIC_H1_H2_RATIONAL_FUNCTION_REPLAY_NO_WRITE",
        "READY_comparison_sha256": state.ready_sha256,
        "clean_replay_sha256": state.registered_roots["clean_replay_sha256"],
        "candidate_freeze_sha256": live_artifacts.candidate_maps["payload"][
            "candidate_freeze_sha256"
        ],
        "all_four_stored_objects_byte_identical": True,
        "formal_bytes_sizes_mtimes_unchanged": True,
        "artifact_write_count": 0,
        "formal_CAS_written": False,
        "promotion_ready": True,
        "generic_reconstructed_representative_claimed": False,
        "scientific_full_numerator_certificate": False,
    }


__all__ = [
    "ARTIFACT_TYPES",
    "CANDIDATE_MAPS_TYPE",
    "CLEAN_REPLAY_TYPE",
    "COMPARISON_TYPE",
    "CONTRACT_TYPE",
    "DEFAULT_OUTPUT_ROOT",
    "CleanAppendReplayState",
    "FormalScienceArtifacts",
    "FormalRegistrationPending",
    "FormalReplayState",
    "PROFILE_IDS",
    "Phase3H1H2FormalError",
    "READY_STATUS",
    "ROOT_KEYS",
    "SCIENCE_ROOT_KEYS",
    "SOURCE_THEOREM_STAGE_ID",
    "STAGE_ID",
    "TWO_LANE_ESTIMATED_LANE_PEAK_GIB",
    "TWO_LANE_ESTIMATED_TOTAL_PEAK_GIB",
    "TWO_LANE_PROFILE_PLAN",
    "TWO_LANE_REQUIRED_MEM_AVAILABLE_GIB",
    "TwoLaneOperationalPlan",
    "artifact_bytes",
    "begin_clean_append_replay",
    "begin_zero_write_replay",
    "capture_file_snapshots",
    "create_once",
    "expected_clean_replay_sha256",
    "finish_zero_write_replay",
    "formal_registration_roots",
    "formal_paths",
    "formal_snapshot",
    "make_formal_artifacts",
    "make_two_lane_operational_plan",
    "merge_two_lane_profile_results",
    "registered_all_roots_match",
    "registered_science_roots_match",
    "replay_and_append_clean",
    "registration_normalized_scientific_view",
    "registration_normalized_snapshot_commitment",
    "stage_spec_scientific_hash",
    "three_object_storage_commitment",
    "validate_science_artifact_chain",
    "write_registered_root_last",
]
