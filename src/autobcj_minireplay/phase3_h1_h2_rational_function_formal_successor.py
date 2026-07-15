"""Independent formal successor for the Phase-3 H1/H2 rational theorem.

The source theorem files are immutable inputs.  This module executes two real
``spawn`` lanes, receives four target-unread exact rational maps, reconstructs
and freezes them in the parent, and only then imports the BDK targets.  It then
drives the discovery/build/clean-append/public-replay state machine implemented
by :mod:`phase3_h1_h2_rational_function_formal`.

No command writes before a complete live recomputation and root comparison.
Discovery is always zero-write.  A failed lane, memory gate, registration
check, target comparison, or input snapshot check therefore leaves the formal
CAS untouched.
"""

from __future__ import annotations

import argparse
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
import json
import math
import multiprocessing
from multiprocessing.connection import Connection, wait
import os
from pathlib import Path
import resource
import sys
import traceback
from typing import Any, Callable, Iterator, Mapping, Sequence

import yaml

from .artifact_dag import canonical_json_bytes, canonical_json_hash
from . import phase3_h1_h2_rational_function_formal as formal


REPO_ROOT = Path(__file__).resolve().parents[2]
WORKSPACE_ROOT = REPO_ROOT.parent
DEFAULT_SPEC_PATH = (
    REPO_ROOT
    / "specs/phase3_h1_h2_rational_function_formal_successor_5pt.yaml"
)
DEFAULT_OUTPUT_ROOT = formal.DEFAULT_OUTPUT_ROOT
SOURCE_SPEC_PATH = (
    REPO_ROOT
    / "specs/phase3_h1_h2_current_formula_rational_function_theorem_5pt.yaml"
)

STAGE_ID = formal.STAGE_ID
SOURCE_THEOREM_STAGE_ID = formal.SOURCE_THEOREM_STAGE_ID
DRAFT_STATUS = "PHASE3_H1_H2_FORMAL_SUCCESSOR_DRAFT"
REGISTERED_STATUS = "PHASE3_H1_H2_FORMAL_SUCCESSOR_R1_REGISTERED"
PUBLIC_READY_STATUS = "PHASE3_H1_H2_FORMAL_SUCCESSOR_PUBLIC_REPLAY_READY"
SPEC_STATUSES = {DRAFT_STATUS, REGISTERED_STATUS, PUBLIC_READY_STATUS}

REGISTRATION_AWAITING_R0 = "AWAITING_IMMUTABLE_PREDECESSOR_R0"
REGISTRATION_R0 = "IMMUTABLE_PREDECESSOR_R0_REGISTERED"
REGISTRATION_R1 = "FORMAL_R1_ROOTS_REGISTERED"
REGISTRATION_PUBLIC_READY = "PUBLIC_ZERO_WRITE_REPLAY_READY"

PREDECESSOR_COMMAND_ARGV = (
    ".venv/bin/python",
    "scripts/build_phase3_h1_h2_current_formula_rational_function_theorem.py",
    "full-verify-no-store",
    "--estimated-peak-gib",
    "32",
    "--authorize-full-stream",
    "--authorize-post-freeze-target",
)
PREDECESSOR_READY_STATUS = (
    "PHASE3_H1_H2_CURRENT_FORMULA_RATIONAL_FUNCTION_IDENTITY_VERIFIED"
)
PREDECESSOR_TARGET_ADAPTER_ID = (
    "5pt-phase3-h1-h2-post-freeze-bdk-chart-target-v1"
)
EMPTY_SHA256 = sha256(b"").hexdigest()

THREAD_ENVIRONMENT_KEYS = (
    "OMP_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "MKL_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
)
TARGET_MODULES = (
    "autobcj_minireplay.phase3_h1_h2_bdk_chart_target",
    "autobcj_minireplay.all_plus_benchmark",
    "autobcj_minireplay.single_minus_bdk_target",
)

_FREEZE_EVIDENCE = {
    "full_31_graph_stream_complete": True,
    "all_472_sources_reduced": True,
    "symbolic_poles_and_logs_zero": True,
    "P5_coefficient_valuation_at_least_one_functionally": True,
    "target_modules_imported": False,
    "formal_CAS_written": False,
}


class Phase3H1H2FormalSuccessorError(RuntimeError):
    """A successor lineage, spawn, registration, or replay boundary changed."""


class _UniqueKeySafeLoader(yaml.SafeLoader):
    """Safe YAML loader rejecting duplicate keys at every mapping depth."""


def _construct_unique_mapping(
    loader: _UniqueKeySafeLoader,
    node: yaml.MappingNode,
    deep: bool = False,
) -> dict[Any, Any]:
    loader.flatten_mapping(node)
    mapping: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        try:
            duplicate = key in mapping
        except TypeError as exc:
            raise Phase3H1H2FormalSuccessorError(
                "unhashable StageSpec YAML mapping key rejected"
            ) from exc
        if duplicate:
            raise Phase3H1H2FormalSuccessorError(
                f"duplicate StageSpec YAML key rejected: {key!r}"
            )
        mapping[key] = loader.construct_object(value_node, deep=deep)
    return mapping


_UniqueKeySafeLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
    _construct_unique_mapping,
)


def _plain(value: Any) -> Any:
    return json.loads(canonical_json_bytes(value).decode("utf-8"))


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise Phase3H1H2FormalSuccessorError(
            f"{label} must be a string-keyed mapping"
        )
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise Phase3H1H2FormalSuccessorError(f"{label} must be a sequence")
    return value


def _exact_keys(value: Any, expected: Sequence[str], label: str) -> Mapping[str, Any]:
    result = _mapping(value, label)
    if set(result) != set(expected):
        raise Phase3H1H2FormalSuccessorError(f"{label} keys changed")
    return result


def _is_sha256(value: Any) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and value == value.lower()
        and all(character in "0123456789abcdef" for character in value)
    )


def _require_sha256(value: Any, label: str) -> str:
    if not _is_sha256(value):
        raise Phase3H1H2FormalSuccessorError(
            f"{label} must be a lowercase SHA-256"
        )
    return value


def _require_positive_int(value: Any, label: str) -> int:
    if type(value) is not int or value <= 0:
        raise Phase3H1H2FormalSuccessorError(
            f"{label} must be a positive integer"
        )
    return value


def _require_positive_finite_number(value: Any, label: str) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(float(value))
        or float(value) <= 0.0
    ):
        raise Phase3H1H2FormalSuccessorError(
            f"{label} must be a positive finite number"
        )
    return float(value)


def _validate_predecessor_theorem_stdout(
    raw_stdout: Any,
    source_spec: Mapping[str, Any],
) -> None:
    stdout = _exact_keys(
        raw_stdout,
        (
            "schema_version",
            "stage_id",
            "candidate_freeze_sha256",
            "profile_summaries",
            "memory_gate",
            "post_freeze_comparison",
            "target_modules_imported_only_after_candidate_freeze",
            "formal_CAS_written",
            "filesystem_writes_performed",
        ),
        "predecessor theorem stdout",
    )
    freeze_sha256 = _require_sha256(
        stdout["candidate_freeze_sha256"],
        "predecessor candidate freeze",
    )
    if (
        type(stdout["schema_version"]) is not int
        or stdout["schema_version"] != 1
        or stdout["stage_id"] != SOURCE_THEOREM_STAGE_ID
        or stdout["target_modules_imported_only_after_candidate_freeze"] is not True
        or stdout["formal_CAS_written"] is not False
        or stdout["filesystem_writes_performed"] is not False
    ):
        raise Phase3H1H2FormalSuccessorError(
            "predecessor stdout is not a successful no-store theorem result"
        )

    raw_summaries = stdout["profile_summaries"]
    if not isinstance(raw_summaries, list) or len(raw_summaries) != len(
        formal.PROFILE_IDS
    ):
        raise Phase3H1H2FormalSuccessorError(
            "predecessor profile summary inventory changed"
        )
    summary_hashes: dict[str, str] = {}
    for expected_profile, raw_summary in zip(formal.PROFILE_IDS, raw_summaries):
        summary = _exact_keys(
            raw_summary,
            (
                "profile_id",
                "candidate_sha256",
                "numerator_term_count",
                "denominator_term_count",
                "all_poles_and_logs_zero",
                "P5_valuation_at_least_one",
                "full_31_graph_stream_complete",
                "source_union_count",
                "process_maxrss_kib",
            ),
            f"predecessor profile summary {expected_profile}",
        )
        candidate_sha256 = _require_sha256(
            summary["candidate_sha256"],
            f"predecessor profile summary {expected_profile} candidate",
        )
        if (
            summary["profile_id"] != expected_profile
            or summary["all_poles_and_logs_zero"] is not True
            or summary["P5_valuation_at_least_one"] is not True
            or summary["full_31_graph_stream_complete"] is not True
            or type(summary["source_union_count"]) is not int
            or summary["source_union_count"] != 472
        ):
            raise Phase3H1H2FormalSuccessorError(
                f"predecessor profile summary changed: {expected_profile}"
            )
        _require_positive_int(
            summary["numerator_term_count"],
            f"predecessor profile summary {expected_profile} numerator terms",
        )
        _require_positive_int(
            summary["denominator_term_count"],
            f"predecessor profile summary {expected_profile} denominator terms",
        )
        _require_positive_int(
            summary["process_maxrss_kib"],
            f"predecessor profile summary {expected_profile} maxrss",
        )
        summary_hashes[expected_profile] = candidate_sha256
    if len(set(summary_hashes.values())) != len(formal.PROFILE_IDS):
        raise Phase3H1H2FormalSuccessorError(
            "predecessor profile candidate hashes must be pairwise distinct"
        )

    memory = _exact_keys(
        stdout["memory_gate"],
        (
            "MemAvailable_GiB",
            "estimated_peak_GiB",
            "required_MemAvailable_GiB",
            "passed",
        ),
        "predecessor memory gate",
    )
    available = _require_positive_finite_number(
        memory["MemAvailable_GiB"], "predecessor MemAvailable"
    )
    estimated = _require_positive_finite_number(
        memory["estimated_peak_GiB"], "predecessor estimated peak"
    )
    required = _require_positive_finite_number(
        memory["required_MemAvailable_GiB"],
        "predecessor required MemAvailable",
    )
    if (
        available < 70.0
        or estimated != 32.0
        or required != 70.0
        or memory["passed"] is not True
    ):
        raise Phase3H1H2FormalSuccessorError(
            "predecessor memory gate changed"
        )

    comparison = _exact_keys(
        stdout["post_freeze_comparison"],
        (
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
        ),
        "predecessor post-freeze comparison",
    )
    if (
        type(comparison["schema_version"]) is not int
        or comparison["schema_version"] != 1
        or comparison["status"] != PREDECESSOR_READY_STATUS
        or comparison["candidate_freeze_sha256"] != freeze_sha256
        or comparison["target_modules_imported_only_after_candidate_freeze"]
        is not True
        or comparison["current_formula_H1_H2_function_identity"] is not True
        or comparison["generic_reconstructed_representative_claimed"] is not False
        or comparison["scientific_full_numerator_certificate"] is not False
    ):
        raise Phase3H1H2FormalSuccessorError(
            "predecessor post-freeze comparison boundary changed"
        )

    raw_comparisons = comparison["comparisons"]
    if not isinstance(raw_comparisons, list) or len(raw_comparisons) != len(
        formal.PROFILE_IDS
    ):
        raise Phase3H1H2FormalSuccessorError(
            "predecessor exact comparison inventory changed"
        )
    for expected_profile, raw_record in zip(
        formal.PROFILE_IDS, raw_comparisons
    ):
        record = _exact_keys(
            raw_record,
            (
                "profile_id",
                "candidate_sha256",
                "target_sha256",
                "cleared_residual_term_count",
                "exact_zero",
            ),
            f"predecessor comparison {expected_profile}",
        )
        candidate_sha256 = _require_sha256(
            record["candidate_sha256"],
            f"predecessor comparison {expected_profile} candidate",
        )
        target_sha256 = _require_sha256(
            record["target_sha256"],
            f"predecessor comparison {expected_profile} target",
        )
        if (
            record["profile_id"] != expected_profile
            or candidate_sha256 != summary_hashes[expected_profile]
            or target_sha256 != candidate_sha256
            or type(record["cleared_residual_term_count"]) is not int
            or record["cleared_residual_term_count"] != 0
            or record["exact_zero"] is not True
        ):
            raise Phase3H1H2FormalSuccessorError(
                f"predecessor exact comparison changed: {expected_profile}"
            )
    if comparison["comparisons_sha256"] != canonical_json_hash(raw_comparisons):
        raise Phase3H1H2FormalSuccessorError(
            "predecessor comparison root changed"
        )

    provenance = _exact_keys(
        comparison["target_provenance"],
        (
            "adapter_id",
            "candidate_freeze_sha256",
            "live_source_hashes",
            "all_plus_source_module",
            "all_plus_equations",
            "single_minus_source_module",
            "single_minus_equation",
            "pdf_sha256",
            "opened_only_after_candidate_freeze",
        ),
        "predecessor target provenance",
    )
    live_hashes = _exact_keys(
        provenance["live_source_hashes"],
        ("adapter", "all_plus_target", "single_minus_target"),
        "predecessor target live source hashes",
    )
    target_pins = _mapping(
        _mapping(source_spec["source_pins"], "source theorem source pins")[
            "post_freeze_target_sources"
        ],
        "source theorem target pins",
    )
    expected_live_hashes = {
        label: _require_sha256(
            _mapping(target_pins[label], f"source theorem target pin {label}")[
                "sha256"
            ],
            f"source theorem target pin {label}",
        )
        for label in ("adapter", "all_plus_target", "single_minus_target")
    }
    pdf_pin = _mapping(target_pins["BDK_pdf"], "source theorem BDK PDF pin")
    if (
        dict(live_hashes) != expected_live_hashes
        or provenance["adapter_id"] != PREDECESSOR_TARGET_ADAPTER_ID
        or provenance["candidate_freeze_sha256"] != freeze_sha256
        or provenance["all_plus_source_module"]
        != "autobcj_minireplay.all_plus_benchmark"
        or provenance["all_plus_equations"] != [1, 2, 6]
        or provenance["single_minus_source_module"]
        != "autobcj_minireplay.single_minus_bdk_target"
        or type(provenance["single_minus_equation"]) is not int
        or provenance["single_minus_equation"] != 4
        or provenance["pdf_sha256"]
        != _require_sha256(pdf_pin["sha256"], "source theorem BDK PDF")
        or provenance["opened_only_after_candidate_freeze"] is not True
    ):
        raise Phase3H1H2FormalSuccessorError(
            "predecessor target provenance changed"
        )


def _validate_predecessor_runtime_source_audit(
    raw_audit: Any,
    source_spec: Mapping[str, Any],
) -> None:
    audit = _mapping(raw_audit, "predecessor runtime source-pin audit")
    theorem = __import__(
        "autobcj_minireplay.phase3_h1_h2_current_formula_rational_function_theorem",
        fromlist=["unused"],
    )
    expected = theorem.pretarget_source_pin_audit(source_spec)
    if canonical_json_bytes(dict(audit)) != canonical_json_bytes(expected):
        raise Phase3H1H2FormalSuccessorError(
            "predecessor runtime source-pin audit differs from the fresh "
            "target-unread live audit"
        )


def _sha256_file(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _workspace_path(logical_path: str) -> Path:
    if (
        not isinstance(logical_path, str)
        or not logical_path
        or "\\" in logical_path
        or logical_path.startswith("/")
    ):
        raise Phase3H1H2FormalSuccessorError("unsafe source-pin path")
    candidate = (WORKSPACE_ROOT / logical_path).resolve(strict=False)
    try:
        candidate.relative_to(WORKSPACE_ROOT.resolve())
    except ValueError as exc:
        raise Phase3H1H2FormalSuccessorError(
            f"source-pin path escapes the workspace: {logical_path}"
        ) from exc
    return candidate


def _source_pin_records(spec: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
    pins = _exact_keys(
        spec["source_pins"],
        (
            "candidate_implementations",
            "draft_stage_sources",
            "formal_stage_sources",
            "post_freeze_target_sources",
        ),
        "source_pins",
    )
    output: dict[str, Mapping[str, Any]] = {}
    for section_name, raw_section in pins.items():
        section = _mapping(raw_section, f"source_pins.{section_name}")
        if not section:
            raise Phase3H1H2FormalSuccessorError(
                f"source_pins.{section_name} may not be empty"
            )
        for name, raw_record in section.items():
            record = _exact_keys(
                raw_record,
                ("path", "sha256"),
                f"source pin {section_name}.{name}",
            )
            _require_sha256(record["sha256"], f"source pin {name}")
            logical = record["path"]
            if logical in output:
                raise Phase3H1H2FormalSuccessorError(
                    f"duplicate source-pin path: {logical}"
                )
            output[logical] = record
    return output


def _verify_source_pins(spec: Mapping[str, Any]) -> None:
    for logical, record in _source_pin_records(spec).items():
        path = _workspace_path(logical)
        if path.is_symlink() or not path.is_file():
            raise Phase3H1H2FormalSuccessorError(
                f"pinned source is absent or unsafe: {logical}"
            )
        if _sha256_file(path) != record["sha256"]:
            raise Phase3H1H2FormalSuccessorError(
                f"pinned source changed: {logical}"
            )


def _validate_predecessor_observation(
    registration: Mapping[str, Any],
    source_records: Mapping[str, Mapping[str, Any]],
    pretarget_upstream_roots: Sequence[str],
) -> str | None:
    observation = registration["predecessor_observation"]
    root = registration["predecessor_no_store_observation_sha256"]
    if observation is None and root == "UNREGISTERED":
        return None
    payload = _exact_keys(
        observation,
        (
            "schema_version",
            "source_stage_id",
            "command_argv",
            "input_content_sha256",
            "stdout_payload",
            "resource_usage",
            "exit_code",
            "filesystem_writes_performed",
            "formal_CAS_written",
        ),
        "predecessor observation",
    )
    if (
        type(payload["schema_version"]) is not int
        or payload["schema_version"] != 1
        or payload["source_stage_id"] != SOURCE_THEOREM_STAGE_ID
        or type(payload["exit_code"]) is not int
        or payload["exit_code"] != 0
        or payload["filesystem_writes_performed"] is not False
        or payload["formal_CAS_written"] is not False
    ):
        raise Phase3H1H2FormalSuccessorError(
            "predecessor no-store observation boundary changed"
        )
    argv = payload["command_argv"]
    if not isinstance(argv, list) or argv != list(PREDECESSOR_COMMAND_ARGV):
        raise Phase3H1H2FormalSuccessorError(
            "predecessor command argv differs from the exact full verified "
            "no-store launch"
        )
    source_spec = _load_source_stage_spec()
    stdout_envelope = _exact_keys(
        payload["stdout_payload"],
        ("theorem_result", "runtime_source_pin_audit"),
        "predecessor stdout envelope",
    )
    _validate_predecessor_theorem_stdout(
        stdout_envelope["theorem_result"], source_spec
    )
    source_audit = _mapping(
        stdout_envelope["runtime_source_pin_audit"],
        "predecessor runtime source-pin audit",
    )
    _validate_predecessor_runtime_source_audit(source_audit, source_spec)
    audited_upstreams = [
        _mapping(record, "audited candidate artifact").get("content_hash")
        for record in source_audit["candidate_artifacts"]
    ]
    if audited_upstreams != list(pretarget_upstream_roots):
        raise Phase3H1H2FormalSuccessorError(
            "predecessor runtime artifact roots differ from successor lineage"
        )
    for raw_record in source_audit["candidate_implementations"]:
        record = _mapping(raw_record, "audited candidate implementation")
        logical = f"autobcj-minireplay/{record.get('path')}"
        pinned = source_records.get(logical)
        if pinned is None or pinned["sha256"] != record.get("sha256"):
            raise Phase3H1H2FormalSuccessorError(
                f"predecessor runtime implementation audit is unpinned: {logical}"
            )
    input_hashes = _mapping(
        payload["input_content_sha256"], "predecessor input hashes"
    )
    required_frozen = {
        "autobcj-minireplay/src/autobcj_minireplay/phase3_h1_h2_current_formula_rational_function_theorem.py",
        "autobcj-minireplay/specs/phase3_h1_h2_current_formula_rational_function_theorem_5pt.yaml",
        "autobcj-minireplay/scripts/build_phase3_h1_h2_current_formula_rational_function_theorem.py",
        "autobcj-minireplay/tests/test_phase3_h1_h2_current_formula_rational_function_theorem.py",
        "autobcj-minireplay/docs/PHASE3_H1_H2_CURRENT_FORMULA_RATIONAL_FUNCTION_THEOREM.md",
    }
    if set(input_hashes) != required_frozen:
        raise Phase3H1H2FormalSuccessorError(
            "predecessor observation must bind exactly the frozen five files"
        )
    for logical, digest in input_hashes.items():
        _require_sha256(digest, f"predecessor input {logical}")
        record = source_records.get(logical)
        if record is None or record["sha256"] != digest:
            raise Phase3H1H2FormalSuccessorError(
                f"predecessor frozen input differs from successor pin: {logical}"
            )
    resource_usage = _exact_keys(
        payload["resource_usage"],
        (
            "elapsed_seconds",
            "maximum_resident_set_size_kib",
            "swap_delta_kib",
            "gnu_time_swaps",
            "systemd_cpu_usage_nsec",
            "systemd_memory_peak_bytes",
            "systemd_memory_swap_peak_bytes",
            "systemd_invocation_id",
            "launch_manifest_sha256",
            "inputs_before_sha256",
            "stdout_sha256",
            "stderr_sha256",
            "time_v_sha256",
            "runtime_source_pin_audit_sha256",
            "terminal_completion_evidence_sha256",
        ),
        "predecessor resource usage",
    )
    _require_positive_finite_number(
        resource_usage["elapsed_seconds"], "predecessor elapsed seconds"
    )
    _require_positive_int(
        resource_usage["maximum_resident_set_size_kib"],
        "predecessor maximum resident set size",
    )
    if (
        type(resource_usage["swap_delta_kib"]) is not int
        or resource_usage["swap_delta_kib"] != 0
        or type(resource_usage["gnu_time_swaps"]) is not int
        or resource_usage["gnu_time_swaps"] != 0
        or type(resource_usage["systemd_memory_swap_peak_bytes"]) is not int
        or resource_usage["systemd_memory_swap_peak_bytes"] != 0
    ):
        raise Phase3H1H2FormalSuccessorError(
            "predecessor swap evidence must be exactly zero"
        )
    _require_positive_int(
        resource_usage["systemd_cpu_usage_nsec"],
        "predecessor systemd CPU usage",
    )
    _require_positive_int(
        resource_usage["systemd_memory_peak_bytes"],
        "predecessor systemd memory peak",
    )
    invocation_id = resource_usage["systemd_invocation_id"]
    if (
        not isinstance(invocation_id, str)
        or len(invocation_id) != 32
        or invocation_id != invocation_id.lower()
        or any(character not in "0123456789abcdef" for character in invocation_id)
    ):
        raise Phase3H1H2FormalSuccessorError(
            "predecessor systemd invocation ID must be 32 lowercase hex characters"
        )
    for key in (
        "launch_manifest_sha256",
        "inputs_before_sha256",
        "stdout_sha256",
        "stderr_sha256",
        "time_v_sha256",
        "runtime_source_pin_audit_sha256",
        "terminal_completion_evidence_sha256",
    ):
        _require_sha256(resource_usage[key], f"predecessor resource {key}")

    expected_stdout_sha256 = sha256(
        (
            json.dumps(stdout_envelope["theorem_result"], sort_keys=True) + "\n"
        ).encode("utf-8")
    ).hexdigest()
    expected_inputs_before_sha256 = sha256(
        canonical_json_bytes(dict(input_hashes)) + b"\n"
    ).hexdigest()
    expected_source_audit_sha256 = canonical_json_hash(dict(source_audit))
    if (
        resource_usage["stdout_sha256"] != expected_stdout_sha256
        or resource_usage["inputs_before_sha256"]
        != expected_inputs_before_sha256
        or resource_usage["runtime_source_pin_audit_sha256"]
        != expected_source_audit_sha256
        or resource_usage["stderr_sha256"] != EMPTY_SHA256
    ):
        raise Phase3H1H2FormalSuccessorError(
            "predecessor raw execution evidence hash changed"
        )
    live_root = canonical_json_hash(payload)
    if _require_sha256(root, "predecessor observation root") != live_root:
        raise Phase3H1H2FormalSuccessorError(
            "predecessor observation root differs from its canonical payload"
        )
    return live_root


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    _exact_keys(
        spec,
        (
            "schema_version",
            "stage_id",
            "status",
            "scope",
            "source_theorem",
            "source_pins",
            "pretarget_upstream_roots",
            "scientific_contract",
            "execution_gate",
            "formal_protocol",
            "artifact_plan",
            "registration",
            "claim_boundary",
        ),
        "StageSpec",
    )
    if (
        spec.get("schema_version") != 1
        or spec.get("stage_id") != STAGE_ID
        or spec.get("status") not in SPEC_STATUSES
        or spec.get("scope")
        != "formal_successor_for_exact_current_formula_H1_H2_rational_identity"
    ):
        raise Phase3H1H2FormalSuccessorError("successor StageSpec identity changed")
    source = _exact_keys(
        spec["source_theorem"],
        ("stage_id", "immutable_files_remain_unmodified", "R0_is_observation_only"),
        "source_theorem",
    )
    if source != {
        "stage_id": SOURCE_THEOREM_STAGE_ID,
        "immutable_files_remain_unmodified": True,
        "R0_is_observation_only": True,
    }:
        raise Phase3H1H2FormalSuccessorError("source theorem lineage changed")
    source_records = _source_pin_records(spec)
    upstreams = list(
        _sequence(spec["pretarget_upstream_roots"], "pretarget upstream roots")
    )
    if len(upstreams) != 6 or len(set(upstreams)) != 6:
        raise Phase3H1H2FormalSuccessorError(
            "successor requires six distinct scientific pretarget upstream roots"
        )
    for value in upstreams:
        _require_sha256(value, "pretarget upstream root")
    scientific = _exact_keys(
        spec["scientific_contract"],
        (
            "coefficient_domain",
            "variable_order",
            "profile_order",
            "source_union_count",
            "regular_graph_count",
            "target_read_after_parent_freeze_only",
            "generic_reconstructed_representative_claimed",
            "scientific_full_numerator_certificate",
        ),
        "scientific_contract",
    )
    if scientific != {
        "coefficient_domain": "Q",
        "variable_order": ["x", "y", "z", "a", "b"],
        "profile_order": list(formal.PROFILE_IDS),
        "source_union_count": 472,
        "regular_graph_count": 31,
        "target_read_after_parent_freeze_only": True,
        "generic_reconstructed_representative_claimed": False,
        "scientific_full_numerator_certificate": False,
    }:
        raise Phase3H1H2FormalSuccessorError("scientific contract changed")
    execution = _exact_keys(
        spec["execution_gate"],
        (
            "start_method",
            "lanes",
            "child_thread_count",
            "estimated_lane_peak_GiB",
            "estimated_total_peak_GiB",
            "required_MemAvailable_GiB",
            "parent_waits_for_all_four_target_unread_results",
            "parent_freezes_before_target_import",
            "failure_persistent_write_count",
        ),
        "execution_gate",
    )
    if execution != {
        "start_method": "spawn",
        "lanes": [list(lane) for lane in formal.TWO_LANE_PROFILE_PLAN],
        "child_thread_count": 1,
        "estimated_lane_peak_GiB": 32,
        "estimated_total_peak_GiB": 64,
        "required_MemAvailable_GiB": 96,
        "parent_waits_for_all_four_target_unread_results": True,
        "parent_freezes_before_target_import": True,
        "failure_persistent_write_count": 0,
    }:
        raise Phase3H1H2FormalSuccessorError("two-lane execution gate changed")
    protocol = _exact_keys(
        spec["formal_protocol"],
        (
            "states",
            "discovery_persistent_write_count",
            "registered_build_object_count",
            "clean_append_write_count",
            "public_replay_write_count",
            "clean_hash_binds_actual_mtime_values",
        ),
        "formal_protocol",
    )
    if protocol != {
        "states": [
            "discover_no_store_R1",
            "registered_build_three_objects",
            "fresh_replay_append_terminal_clean",
            "fresh_public_zero_write_replay",
        ],
        "discovery_persistent_write_count": 0,
        "registered_build_object_count": 3,
        "clean_append_write_count": 1,
        "public_replay_write_count": 0,
        "clean_hash_binds_actual_mtime_values": False,
    }:
        raise Phase3H1H2FormalSuccessorError("formal protocol changed")
    plan = _exact_keys(
        spec["artifact_plan"],
        ("object_order", "formal_root"),
        "artifact_plan",
    )
    if (
        plan["object_order"] != list(formal.ARTIFACT_TYPES)
        or plan["formal_root"]
        != "autobcj-minireplay/artifacts/phase3-h1-h2-current-formula-rational-function-theorem"
    ):
        raise Phase3H1H2FormalSuccessorError("formal artifact plan changed")
    registration = _exact_keys(
        spec["registration"],
        (
            "state",
            "predecessor_observation",
            "predecessor_no_store_observation_sha256",
            "registered_no_store_total_root_sha256",
            "registered_roots",
            "formal_artifact_write_authorized",
            "clean_append_authorized",
        ),
        "registration",
    )
    predecessor_root = _validate_predecessor_observation(
        registration, source_records, upstreams
    )
    roots = _exact_keys(
        registration["registered_roots"], formal.ROOT_KEYS, "registered roots"
    )
    roots_registered = all(_is_sha256(roots[key]) for key in formal.ROOT_KEYS)
    no_store_registered = _is_sha256(
        registration["registered_no_store_total_root_sha256"]
    )
    state = registration["state"]
    if state == REGISTRATION_AWAITING_R0:
        valid_registration = (
            predecessor_root is None
            and registration["registered_no_store_total_root_sha256"]
            == "UNREGISTERED"
            and all(value == "UNREGISTERED" for value in roots.values())
            and registration["formal_artifact_write_authorized"] is False
            and registration["clean_append_authorized"] is False
            and spec["status"] == DRAFT_STATUS
        )
    elif state == REGISTRATION_R0:
        valid_registration = (
            predecessor_root is not None
            and registration["registered_no_store_total_root_sha256"]
            == "UNREGISTERED"
            and all(value == "UNREGISTERED" for value in roots.values())
            and registration["formal_artifact_write_authorized"] is False
            and registration["clean_append_authorized"] is False
            and spec["status"] == DRAFT_STATUS
        )
    elif state in {REGISTRATION_R1, REGISTRATION_PUBLIC_READY}:
        valid_registration = (
            predecessor_root is not None
            and no_store_registered
            and roots_registered
            and registration["formal_artifact_write_authorized"] is True
            and registration["clean_append_authorized"] is True
            and spec["status"]
            == (
                REGISTERED_STATUS
                if state == REGISTRATION_R1
                else PUBLIC_READY_STATUS
            )
        )
    else:
        valid_registration = False
    if not valid_registration:
        raise Phase3H1H2FormalSuccessorError(
            "successor registration/status boundary changed"
        )
    claims = _exact_keys(
        spec["claim_boundary"],
        (
            "formal_artifact_write_authorized",
            "full_candidate_extraction_complete",
            "H1_function_identity_verified",
            "H2_function_identity_verified",
            "generic_reconstructed_representative_verified",
            "scientific_full_numerator_certificate",
            "public_zero_write_replay_complete",
        ),
        "claim_boundary",
    )
    public_ready = state == REGISTRATION_PUBLIC_READY
    if (
        claims["formal_artifact_write_authorized"]
        is not (state in {REGISTRATION_R1, REGISTRATION_PUBLIC_READY})
        or claims["full_candidate_extraction_complete"] is not public_ready
        or claims["H1_function_identity_verified"] is not public_ready
        or claims["H2_function_identity_verified"] is not public_ready
        or claims["public_zero_write_replay_complete"] is not public_ready
        or claims["generic_reconstructed_representative_verified"] is not False
        or claims["scientific_full_numerator_certificate"] is not False
    ):
        raise Phase3H1H2FormalSuccessorError("claim boundary overclaims")


def load_stage_spec(
    path: str | Path = DEFAULT_SPEC_PATH,
    *,
    verify_pins: bool = True,
) -> dict[str, Any]:
    spec_path = Path(path)
    try:
        parsed = yaml.load(
            spec_path.read_text(encoding="utf-8"), Loader=_UniqueKeySafeLoader
        )
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise Phase3H1H2FormalSuccessorError(
            f"cannot load successor StageSpec: {exc}"
        ) from exc
    spec = _plain(dict(_mapping(parsed, "successor StageSpec")))
    validate_stage_spec(spec)
    if verify_pins:
        _verify_source_pins(spec)
    return spec


def stage_spec_scientific_hash(spec: Mapping[str, Any]) -> str:
    validate_stage_spec(spec)
    return formal.stage_spec_scientific_hash(spec)


def read_mem_available_gib(meminfo_path: str | Path = "/proc/meminfo") -> float:
    try:
        lines = Path(meminfo_path).read_text(encoding="ascii").splitlines()
    except (OSError, UnicodeError) as exc:
        raise Phase3H1H2FormalSuccessorError(
            f"cannot read MemAvailable: {exc}"
        ) from exc
    for line in lines:
        fields = line.split()
        if len(fields) == 3 and fields[0] == "MemAvailable:" and fields[2] == "kB":
            try:
                value_kib = int(fields[1])
            except ValueError as exc:
                raise Phase3H1H2FormalSuccessorError(
                    "invalid MemAvailable value"
                ) from exc
            return value_kib / (1024.0 * 1024.0)
    raise Phase3H1H2FormalSuccessorError("MemAvailable is absent from meminfo")


def require_two_lane_memory_gate(observed_mem_available_gib: float) -> dict[str, Any]:
    if (
        not isinstance(observed_mem_available_gib, (int, float))
        or isinstance(observed_mem_available_gib, bool)
    ):
        raise Phase3H1H2FormalSuccessorError("MemAvailable must be numeric")
    observed = float(observed_mem_available_gib)
    required = formal.TWO_LANE_REQUIRED_MEM_AVAILABLE_GIB
    if observed < required:
        raise formal.FormalRegistrationPending(
            f"two-lane successor requires {required:.0f}GiB MemAvailable"
        )
    return {
        "start_method": "spawn",
        "observed_MemAvailable_GiB": observed,
        "required_MemAvailable_GiB": required,
        "estimated_lane_peak_GiB": formal.TWO_LANE_ESTIMATED_LANE_PEAK_GIB,
        "estimated_total_peak_GiB": formal.TWO_LANE_ESTIMATED_TOTAL_PEAK_GIB,
        "child_thread_count": 1,
        "lane_count": 2,
    }


@contextmanager
def _spawn_single_thread_environment() -> Iterator[None]:
    previous = {key: os.environ.get(key) for key in THREAD_ENVIRONMENT_KEYS}
    previous_bytecode = os.environ.get("PYTHONDONTWRITEBYTECODE")
    for key in THREAD_ENVIRONMENT_KEYS:
        os.environ[key] = "1"
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    try:
        yield
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        if previous_bytecode is None:
            os.environ.pop("PYTHONDONTWRITEBYTECODE", None)
        else:
            os.environ["PYTHONDONTWRITEBYTECODE"] = previous_bytecode


def _child_thread_count() -> int:
    if any(os.environ.get(key) != "1" for key in THREAD_ENVIRONMENT_KEYS):
        raise Phase3H1H2FormalSuccessorError(
            "spawn child thread environment is not exactly one"
        )
    if os.environ.get("PYTHONDONTWRITEBYTECODE") != "1":
        raise Phase3H1H2FormalSuccessorError(
            "spawn child bytecode-write gate changed"
        )
    return 1


def _polynomial_transfer(polynomial: Any) -> dict[str, Any]:
    raw_terms = polynomial.to_dict()
    terms = [
        {
            "exponents": [int(exponent) for exponent in exponents],
            "coefficient": str(coefficient),
        }
        for exponents, coefficient in sorted(raw_terms.items(), reverse=True)
    ]
    return {"term_count": len(terms), "terms": terms}


def _candidate_transfer(candidate: Any, candidate_sha256: str) -> dict[str, Any]:
    return {
        "candidate_sha256": candidate_sha256,
        "numerator": _polynomial_transfer(candidate.numerator),
        "denominator": _polynomial_transfer(candidate.denominator),
    }


def _release_allocator_pages() -> None:
    """Best-effort release after a lane finishes an expensive profile."""

    try:
        import ctypes

        libc = ctypes.CDLL(None)
        trim = getattr(libc, "malloc_trim", None)
        if trim is not None:
            trim(0)
    except Exception:
        pass


def _production_lane_worker(connection: Connection, lane_id: int) -> None:
    try:
        sys.dont_write_bytecode = True
        thread_count = _child_thread_count()
        if lane_id not in (0, 1):
            raise Phase3H1H2FormalSuccessorError("invalid spawn lane id")
        theorem = __import__(
            "autobcj_minireplay.phase3_h1_h2_current_formula_rational_function_theorem",
            fromlist=["unused"],
        )
        streaming = __import__(
            "autobcj_minireplay.phase3_h1_h2_current_formula_streaming",
            fromlist=["unused"],
        )
        functional = __import__(
            "autobcj_minireplay.phase3_h1_h2_functional_laurent",
            fromlist=["unused"],
        )
        loaded = [name for name in TARGET_MODULES if name in sys.modules]
        if loaded:
            raise Phase3H1H2FormalSuccessorError(
                f"spawn lane imported target before candidate freeze: {loaded}"
            )
        for lane_position, profile_id in enumerate(
            formal.TWO_LANE_PROFILE_PLAN[lane_id]
        ):
            master_map = streaming.aggregate_characteristic_zero_masters_no_store(
                profile_id
            )
            candidate = functional.build_functional_laurent_candidate(master_map)
            if not candidate.eligible_for_candidate_freeze:
                raise Phase3H1H2FormalSuccessorError(
                    f"functional candidate is incomplete: {profile_id}"
                )
            fraction = candidate.candidate_fraction
            payload = fraction.payload()
            candidate_sha256 = canonical_json_hash(payload)
            summary = {
                "profile_id": profile_id,
                "candidate_sha256": candidate_sha256,
                "numerator_term_count": payload["numerator_term_count"],
                "denominator_term_count": payload["denominator_term_count"],
                "all_poles_and_logs_zero": True,
                "P5_valuation_at_least_one": True,
                "full_31_graph_stream_complete": True,
                "source_union_count": master_map.source_union_count,
                "process_maxrss_kib": resource.getrusage(
                    resource.RUSAGE_SELF
                ).ru_maxrss,
            }
            loaded = [name for name in TARGET_MODULES if name in sys.modules]
            if loaded:
                raise Phase3H1H2FormalSuccessorError(
                    f"spawn lane opened target during {profile_id}: {loaded}"
                )
            connection.send(
                {
                    "kind": "profile_ready",
                    "lane_id": lane_id,
                    "lane_position": lane_position,
                    "record": {
                        "lane_id": lane_id,
                        "lane_position": lane_position,
                        "profile_id": profile_id,
                        "candidate": payload,
                        "summary": summary,
                        "child_thread_count": thread_count,
                        "target_modules_loaded": False,
                        "formal_CAS_written": False,
                    },
                    "transfer": {
                        "profile_id": profile_id,
                        **_candidate_transfer(fraction, candidate_sha256),
                    },
                }
            )
            del fraction, candidate, master_map
            _release_allocator_pages()
        connection.send(
            {
                "kind": "lane_complete",
                "lane_id": lane_id,
                "target_modules_loaded": False,
                "formal_CAS_written": False,
            }
        )
    except BaseException as exc:
        try:
            connection.send(
                {
                    "kind": "lane_error",
                    "lane_id": lane_id,
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                    "traceback": traceback.format_exc(limit=20),
                    "target_modules_loaded": any(
                        name in sys.modules for name in TARGET_MODULES
                    ),
                    "formal_CAS_written": False,
                }
            )
        except Exception:
            pass
        raise
    finally:
        connection.close()


def _probe_candidate(index: int) -> dict[str, Any]:
    return {
        "numerator": f"x + {index + 1}",
        "denominator": f"y + {index + 2}",
        "numerator_term_count": 2,
        "denominator_term_count": 2,
        "numerator_total_degree": 1,
        "denominator_total_degree": 1,
        "numerator_multidegree": [1, 0, 0, 0, 0],
        "denominator_multidegree": [0, 1, 0, 0, 0],
    }


def _protocol_probe_lane_worker(connection: Connection, lane_id: int) -> None:
    try:
        sys.dont_write_bytecode = True
        thread_count = _child_thread_count()
        for lane_position, profile_id in enumerate(
            formal.TWO_LANE_PROFILE_PLAN[lane_id]
        ):
            candidate = _probe_candidate(formal.PROFILE_IDS.index(profile_id))
            connection.send(
                {
                    "kind": "profile_ready",
                    "lane_id": lane_id,
                    "lane_position": lane_position,
                    "record": {
                        "lane_id": lane_id,
                        "lane_position": lane_position,
                        "profile_id": profile_id,
                        "candidate": candidate,
                        "summary": {"profile_id": profile_id},
                        "child_thread_count": thread_count,
                        "target_modules_loaded": False,
                        "formal_CAS_written": False,
                    },
                    "transfer": {"profile_id": profile_id, "probe": True},
                }
            )
        connection.send(
            {
                "kind": "lane_complete",
                "lane_id": lane_id,
                "target_modules_loaded": False,
                "formal_CAS_written": False,
            }
        )
    finally:
        connection.close()


@dataclass(frozen=True, slots=True)
class SpawnLaneCollection:
    lane_records: Mapping[int, tuple[Mapping[str, Any], ...]]
    transfers: Mapping[str, Mapping[str, Any]]
    completed_profile_order: tuple[str, ...]
    start_method: str
    child_exitcodes: tuple[int, int]


def _collect_spawned_lanes(
    worker: Callable[[Connection, int], None],
    *,
    progress: Callable[[str], None] | None = None,
) -> SpawnLaneCollection:
    context = multiprocessing.get_context("spawn")
    if context.get_start_method() != "spawn":
        raise Phase3H1H2FormalSuccessorError("two-lane context is not spawn")
    parent_connections: dict[int, Connection] = {}
    processes: dict[int, multiprocessing.Process] = {}
    lane_records: dict[int, list[Mapping[str, Any]]] = {0: [], 1: []}
    transfers: dict[str, Mapping[str, Any]] = {}
    completed_lanes: set[int] = set()
    completed_profile_order: list[str] = []
    try:
        with _spawn_single_thread_environment():
            for lane_id in (0, 1):
                parent_connection, child_connection = context.Pipe(duplex=False)
                process = context.Process(
                    target=worker,
                    args=(child_connection, lane_id),
                    name=f"phase3-h1-h2-formal-lane-{lane_id}",
                )
                process.start()
                child_connection.close()
                parent_connections[lane_id] = parent_connection
                processes[lane_id] = process
        open_connections = dict(parent_connections)
        while len(completed_lanes) != 2:
            ready = wait(tuple(open_connections.values()), timeout=5.0)
            if not ready:
                for lane_id, process in processes.items():
                    if lane_id not in completed_lanes and process.exitcode is not None:
                        raise Phase3H1H2FormalSuccessorError(
                            f"spawn lane {lane_id} exited before completion: "
                            f"{process.exitcode}"
                        )
                continue
            for connection in ready:
                lane_id = next(
                    key for key, value in open_connections.items() if value is connection
                )
                try:
                    message = connection.recv()
                except EOFError as exc:
                    raise Phase3H1H2FormalSuccessorError(
                        f"spawn lane {lane_id} closed before completion"
                    ) from exc
                payload = _mapping(message, f"spawn lane {lane_id} message")
                if payload.get("lane_id") != lane_id:
                    raise Phase3H1H2FormalSuccessorError(
                        "spawn lane identity changed"
                    )
                kind = payload.get("kind")
                if kind == "lane_error":
                    raise Phase3H1H2FormalSuccessorError(
                        f"spawn lane {lane_id} failed: "
                        f"{payload.get('error_type')}: {payload.get('error')}"
                    )
                if kind == "profile_ready":
                    position = len(lane_records[lane_id])
                    expected_profiles = formal.TWO_LANE_PROFILE_PLAN[lane_id]
                    if position >= len(expected_profiles):
                        raise Phase3H1H2FormalSuccessorError(
                            "spawn lane returned too many profiles"
                        )
                    record = _mapping(payload.get("record"), "spawn profile record")
                    profile_id = expected_profiles[position]
                    if (
                        payload.get("lane_position") != position
                        or record.get("profile_id") != profile_id
                        or profile_id in transfers
                    ):
                        raise Phase3H1H2FormalSuccessorError(
                            "spawn profile order changed"
                        )
                    transfer = _mapping(
                        payload.get("transfer"), "spawn candidate transfer"
                    )
                    if transfer.get("profile_id") != profile_id:
                        raise Phase3H1H2FormalSuccessorError(
                            "spawn transfer profile changed"
                        )
                    lane_records[lane_id].append(_plain(dict(record)))
                    transfers[profile_id] = _plain(dict(transfer))
                    completed_profile_order.append(profile_id)
                    if progress is not None:
                        progress(profile_id)
                    continue
                if kind == "lane_complete":
                    if (
                        len(lane_records[lane_id])
                        != len(formal.TWO_LANE_PROFILE_PLAN[lane_id])
                        or payload.get("target_modules_loaded") is not False
                        or payload.get("formal_CAS_written") is not False
                    ):
                        raise Phase3H1H2FormalSuccessorError(
                            "spawn lane completed with an incomplete or unsafe result"
                        )
                    completed_lanes.add(lane_id)
                    connection.close()
                    open_connections.pop(lane_id)
                    continue
                raise Phase3H1H2FormalSuccessorError(
                    f"unknown spawn lane message: {kind!r}"
                )
        for process in processes.values():
            process.join(timeout=30.0)
        exitcodes = tuple(processes[lane_id].exitcode for lane_id in (0, 1))
        if exitcodes != (0, 0):
            raise Phase3H1H2FormalSuccessorError(
                f"spawn lane exit codes changed: {exitcodes}"
            )
        return SpawnLaneCollection(
            lane_records={
                lane_id: tuple(lane_records[lane_id]) for lane_id in (0, 1)
            },
            transfers=transfers,
            completed_profile_order=tuple(completed_profile_order),
            start_method=context.get_start_method(),
            child_exitcodes=(0, 0),
        )
    except BaseException:
        for process in processes.values():
            if process.is_alive():
                process.terminate()
        for process in processes.values():
            process.join(timeout=30.0)
            if process.is_alive():
                process.kill()
                process.join(timeout=30.0)
        raise
    finally:
        for connection in parent_connections.values():
            connection.close()


def run_spawn_protocol_probe() -> dict[str, Any]:
    collection = _collect_spawned_lanes(_protocol_probe_lane_worker)
    merged = formal.merge_two_lane_profile_results(collection.lane_records)
    return {
        "start_method": collection.start_method,
        "child_exitcodes": list(collection.child_exitcodes),
        "profile_order": [row["profile_id"] for row in merged],
        "actual_spawn_lane_count": 2,
        "child_thread_count": 1,
        "target_modules_loaded": False,
        "formal_CAS_written": False,
    }


def _validate_polynomial_transfer(value: Any, label: str) -> tuple[tuple[tuple[int, ...], str], ...]:
    transfer = _exact_keys(value, ("term_count", "terms"), label)
    terms = _sequence(transfer["terms"], f"{label}.terms")
    if type(transfer["term_count"]) is not int or transfer["term_count"] != len(
        terms
    ):
        raise Phase3H1H2FormalSuccessorError(f"{label} term count changed")
    output: list[tuple[tuple[int, ...], str]] = []
    previous: tuple[int, ...] | None = None
    for raw_term in terms:
        term = _exact_keys(
            raw_term, ("exponents", "coefficient"), f"{label} term"
        )
        exponents_raw = _sequence(term["exponents"], f"{label} exponents")
        if (
            len(exponents_raw) != 5
            or any(type(exponent) is not int or exponent < 0 for exponent in exponents_raw)
        ):
            raise Phase3H1H2FormalSuccessorError(
                f"{label} requires five nonnegative exponents"
            )
        exponents = tuple(exponents_raw)
        coefficient = term["coefficient"]
        if not isinstance(coefficient, str) or not coefficient:
            raise Phase3H1H2FormalSuccessorError(
                f"{label} coefficient must be non-empty text"
            )
        if previous is not None and exponents >= previous:
            raise Phase3H1H2FormalSuccessorError(
                f"{label} terms must be strictly reverse-sorted"
            )
        previous = exponents
        output.append((exponents, coefficient))
    return tuple(output)


def reconstruct_candidate_from_transfer(
    record: Mapping[str, Any], transfer: Mapping[str, Any]
) -> Any:
    """Rebuild an exact FLINT fraction and verify the child payload byte-for-byte."""

    profile_id = record.get("profile_id")
    transfer_record = _exact_keys(
        transfer,
        ("profile_id", "candidate_sha256", "numerator", "denominator"),
        f"candidate transfer {profile_id}",
    )
    if transfer_record["profile_id"] != profile_id:
        raise Phase3H1H2FormalSuccessorError("candidate transfer profile changed")
    payload = _mapping(record.get("candidate"), f"candidate payload {profile_id}")
    candidate_hash = canonical_json_hash(payload)
    if (
        _require_sha256(
            transfer_record["candidate_sha256"],
            f"candidate transfer hash {profile_id}",
        )
        != candidate_hash
        or record.get("summary", {}).get("candidate_sha256") != candidate_hash
    ):
        raise Phase3H1H2FormalSuccessorError(
            f"candidate transfer hash changed for {profile_id}"
        )
    numerator_terms = _validate_polynomial_transfer(
        transfer_record["numerator"], f"candidate {profile_id} numerator"
    )
    denominator_terms = _validate_polynomial_transfer(
        transfer_record["denominator"], f"candidate {profile_id} denominator"
    )
    try:
        from flint import fmpq, fmpq_mpoly_ctx

        context = fmpq_mpoly_ctx.get(("x", "y", "z", "a", "b"))
        numerator = context.from_dict(
            {exponents: fmpq(coefficient) for exponents, coefficient in numerator_terms}
        )
        denominator = context.from_dict(
            {
                exponents: fmpq(coefficient)
                for exponents, coefficient in denominator_terms
            }
        )
        theorem = __import__(
            "autobcj_minireplay.phase3_h1_h2_current_formula_rational_function_theorem",
            fromlist=["unused"],
        )
        candidate = theorem.MPolyFraction.make(numerator, denominator)
    except Exception as exc:
        raise Phase3H1H2FormalSuccessorError(
            f"cannot reconstruct exact candidate {profile_id}: {exc}"
        ) from exc
    if candidate.payload() != payload:
        raise Phase3H1H2FormalSuccessorError(
            f"lossless candidate transfer differs for {profile_id}"
        )
    return candidate


@dataclass(frozen=True, slots=True)
class TwoLaneTheoremResult:
    candidate_maps: Mapping[str, Mapping[str, Any]]
    profile_summaries: tuple[Mapping[str, Any], ...]
    candidate_freeze_sha256: str
    comparison: Mapping[str, Any]
    memory_gate: Mapping[str, Any]
    completed_profile_order: tuple[str, ...]


def run_two_lane_theorem_no_store(
    *,
    authorize_two_lane_spawn: bool = False,
    authorize_full_stream: bool = False,
    authorize_post_freeze_target: bool = False,
    observed_mem_available_gib: float | None = None,
    progress: Callable[[str], None] | None = None,
) -> TwoLaneTheoremResult:
    """Compute four maps in two children; parent freezes, then opens targets."""

    if authorize_two_lane_spawn is not True:
        raise formal.FormalRegistrationPending(
            "two-lane successor requires explicit spawn authorization"
        )
    if authorize_full_stream is not True:
        raise formal.FormalRegistrationPending(
            "two-lane successor requires explicit full-stream authorization"
        )
    if authorize_post_freeze_target is not True:
        raise formal.FormalRegistrationPending(
            "two-lane successor requires explicit post-freeze target authorization"
        )
    loaded_before = [name for name in TARGET_MODULES if name in sys.modules]
    if loaded_before:
        raise Phase3H1H2FormalSuccessorError(
            f"fresh parent required; targets already loaded: {loaded_before}"
        )
    observed = (
        read_mem_available_gib()
        if observed_mem_available_gib is None
        else observed_mem_available_gib
    )
    memory_gate = require_two_lane_memory_gate(observed)
    collection = _collect_spawned_lanes(
        _production_lane_worker,
        progress=progress,
    )
    merged = formal.merge_two_lane_profile_results(collection.lane_records)
    if tuple(row["profile_id"] for row in merged) != formal.PROFILE_IDS:
        raise Phase3H1H2FormalSuccessorError(
            "parent did not receive all four canonical target-unread profiles"
        )
    if set(collection.transfers) != set(formal.PROFILE_IDS):
        raise Phase3H1H2FormalSuccessorError(
            "lossless candidate transfer closure changed"
        )
    loaded_after_children = [name for name in TARGET_MODULES if name in sys.modules]
    if loaded_after_children:
        raise Phase3H1H2FormalSuccessorError(
            f"target loaded before parent freeze: {loaded_after_children}"
        )
    exact_candidates: dict[str, Any] = {}
    candidate_payloads: dict[str, Mapping[str, Any]] = {}
    summaries: list[Mapping[str, Any]] = []
    for record in merged:
        profile_id = record["profile_id"]
        candidate = reconstruct_candidate_from_transfer(
            record, collection.transfers[profile_id]
        )
        exact_candidates[profile_id] = candidate
        candidate_payloads[profile_id] = _plain(dict(record["candidate"]))
        summaries.append(_plain(dict(record["summary"])))
    theorem = __import__(
        "autobcj_minireplay.phase3_h1_h2_current_formula_rational_function_theorem",
        fromlist=["unused"],
    )
    loaded_before_freeze = [name for name in TARGET_MODULES if name in sys.modules]
    if loaded_before_freeze:
        raise Phase3H1H2FormalSuccessorError(
            f"target loaded before parent freeze: {loaded_before_freeze}"
        )
    freeze = theorem.freeze_candidate_maps(exact_candidates, _FREEZE_EVIDENCE)
    if tuple(freeze.candidate_maps) != formal.PROFILE_IDS:
        raise Phase3H1H2FormalSuccessorError("parent candidate freeze order changed")
    comparison = theorem.compare_after_freeze(freeze)
    if (
        comparison.get("candidate_freeze_sha256") != freeze.content_hash
        or comparison.get("target_modules_imported_only_after_candidate_freeze")
        is not True
        or comparison.get("current_formula_H1_H2_function_identity") is not True
        or len(comparison.get("comparisons", ())) != 4
        or any(
            record.get("exact_zero") is not True
            for record in comparison["comparisons"]
        )
    ):
        raise Phase3H1H2FormalSuccessorError(
            "post-freeze target comparison is incomplete"
        )
    memory_gate = {
        **memory_gate,
        "actual_spawn_lane_count": 2,
        "two_lane_executed": True,
        "selected_execution_mode": "two_lane_spawn",
        "parent_received_four_target_unread_results_before_freeze": True,
        "parent_imported_targets_only_after_freeze": True,
        "child_exitcodes": list(collection.child_exitcodes),
    }
    return TwoLaneTheoremResult(
        candidate_maps=candidate_payloads,
        profile_summaries=tuple(summaries),
        candidate_freeze_sha256=freeze.content_hash,
        comparison=_plain(dict(comparison)),
        memory_gate=memory_gate,
        completed_profile_order=collection.completed_profile_order,
    )


def _active_spec_logical_path(spec_path: Path) -> str:
    resolved = spec_path.resolve(strict=True)
    try:
        return resolved.relative_to(WORKSPACE_ROOT.resolve()).as_posix()
    except ValueError as exc:
        raise Phase3H1H2FormalSuccessorError(
            "successor StageSpec must remain inside the workspace"
        ) from exc


def _snapshot_files(
    spec: Mapping[str, Any], spec_path: Path
) -> tuple[dict[str, Path], str]:
    files = {
        logical: _workspace_path(logical)
        for logical in _source_pin_records(spec)
    }
    active_logical = _active_spec_logical_path(spec_path)
    if active_logical in files:
        raise Phase3H1H2FormalSuccessorError(
            "active successor StageSpec may not have a raw self hash"
        )
    files[active_logical] = spec_path
    return dict(sorted(files.items())), active_logical


def _load_source_stage_spec() -> dict[str, Any]:
    try:
        parsed = yaml.load(
            SOURCE_SPEC_PATH.read_text(encoding="utf-8"),
            Loader=_UniqueKeySafeLoader,
        )
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise Phase3H1H2FormalSuccessorError(
            f"cannot load immutable source StageSpec: {exc}"
        ) from exc
    source = _plain(dict(_mapping(parsed, "source StageSpec")))
    theorem = __import__(
        "autobcj_minireplay.phase3_h1_h2_current_formula_rational_function_theorem",
        fromlist=["unused"],
    )
    theorem.validate_stage_spec(source)
    return source


def _contract_evidence(source_spec: Mapping[str, Any]) -> dict[str, Any]:
    theorem = __import__(
        "autobcj_minireplay.phase3_h1_h2_current_formula_rational_function_theorem",
        fromlist=["unused"],
    )
    return {
        "pretarget_import_audit": theorem.pretarget_import_audit(),
        "pretarget_source_pin_audit": theorem.pretarget_source_pin_audit(source_spec),
        "chart_audit": theorem.chart_audit(),
        "fresh_holdout_audit": theorem.fresh_holdout_audit(source_spec),
        "symbolic_Kira_exact_bounds": source_spec["symbolic_Kira_exact_bounds"],
        "symbolic_Kira_denominator_factor_caps": source_spec[
            "symbolic_Kira_denominator_factor_caps"
        ],
        "chart_denominator_contract": source_spec["chart_denominator_contract"],
    }


def _registered_predecessor_root(spec: Mapping[str, Any]) -> str:
    registration = spec["registration"]
    root = registration["predecessor_no_store_observation_sha256"]
    if not _is_sha256(root):
        raise formal.FormalRegistrationPending(
            "immutable predecessor no-store observation is not registered"
        )
    return root


def _registered_formal_roots(spec: Mapping[str, Any]) -> dict[str, str]:
    registration = spec["registration"]
    roots = registration["registered_roots"]
    if not all(_is_sha256(roots[key]) for key in formal.ROOT_KEYS):
        raise formal.FormalRegistrationPending("formal R1 roots are not registered")
    if not _is_sha256(registration["registered_no_store_total_root_sha256"]):
        raise formal.FormalRegistrationPending(
            "formal R1 no-store total root is not registered"
        )
    return dict(roots)


@dataclass(frozen=True, slots=True)
class LiveFormalSuccessorResult:
    artifacts: formal.FormalScienceArtifacts
    theorem: TwoLaneTheoremResult
    stage_spec_scientific_sha256: str
    input_snapshots_sha256: str
    input_snapshot_count: int


def compute_live_formal_artifacts(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    *,
    authorize_two_lane_spawn: bool = False,
    authorize_full_stream: bool = False,
    authorize_post_freeze_target: bool = False,
    require_registered_R1: bool = False,
    observed_mem_available_gib: float | None = None,
    progress: Callable[[str], None] | None = None,
) -> LiveFormalSuccessorResult:
    """Freshly recompute all science and construct three live objects, no writes."""

    path = Path(spec_path)
    spec = load_stage_spec(path)
    predecessor_root = _registered_predecessor_root(spec)
    registered_no_store = None
    if require_registered_R1:
        _registered_formal_roots(spec)
        registered_no_store = spec["registration"][
            "registered_no_store_total_root_sha256"
        ]
    files, active_spec = _snapshot_files(spec, path)
    before = formal.capture_file_snapshots(files)
    scientific_hash = stage_spec_scientific_hash(spec)
    normalized_snapshots = formal.registration_normalized_snapshot_commitment(
        before,
        active_spec_path=active_spec,
        stage_spec_scientific_sha256=scientific_hash,
    )
    source_spec = _load_source_stage_spec()
    evidence = _contract_evidence(source_spec)
    live_theorem = run_two_lane_theorem_no_store(
        authorize_two_lane_spawn=authorize_two_lane_spawn,
        authorize_full_stream=authorize_full_stream,
        authorize_post_freeze_target=authorize_post_freeze_target,
        observed_mem_available_gib=observed_mem_available_gib,
        progress=progress,
    )
    after = formal.capture_file_snapshots(files)
    if after != before:
        raise Phase3H1H2FormalSuccessorError(
            "successor input bytes, sizes, or mtimes changed during recomputation"
        )
    artifacts = formal.make_formal_artifacts(
        stage_spec_scientific_sha256=scientific_hash,
        input_snapshots_sha256=normalized_snapshots,
        contract_evidence=evidence,
        pretarget_upstream_hashes=spec["pretarget_upstream_roots"],
        predecessor_no_store_observation_sha256=predecessor_root,
        candidate_maps=live_theorem.candidate_maps,
        candidate_evidence=_FREEZE_EVIDENCE,
        candidate_freeze_sha256=live_theorem.candidate_freeze_sha256,
        profile_summaries=live_theorem.profile_summaries,
        post_freeze_comparison=live_theorem.comparison,
        registered_no_store_total_root_sha256=registered_no_store,
    )
    if require_registered_R1 and not formal.registered_all_roots_match(
        spec["registration"]["registered_roots"], artifacts
    ):
        raise formal.FormalRegistrationPending(
            "live successor formal roots differ from registered R1"
        )
    return LiveFormalSuccessorResult(
        artifacts=artifacts,
        theorem=live_theorem,
        stage_spec_scientific_sha256=scientific_hash,
        input_snapshots_sha256=normalized_snapshots,
        input_snapshot_count=len(before),
    )


def _expected_output_root(spec: Mapping[str, Any]) -> Path:
    return _workspace_path(spec["artifact_plan"]["formal_root"])


def _require_output_root(output_root: str | Path, spec: Mapping[str, Any]) -> Path:
    root = Path(output_root)
    expected = _expected_output_root(spec)
    if root.resolve(strict=False) != expected.resolve(strict=False):
        raise Phase3H1H2FormalSuccessorError(
            "formal successor output root differs from StageSpec"
        )
    return root


def discover_no_store_R1(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    *,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    authorize_two_lane_spawn: bool = False,
    authorize_full_stream: bool = False,
    authorize_post_freeze_target: bool = False,
    observed_mem_available_gib: float | None = None,
    progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    if spec["registration"]["state"] != REGISTRATION_R0:
        raise formal.FormalRegistrationPending(
            "successor discovery requires immutable predecessor registration"
        )
    root = _require_output_root(output_root, spec)
    if root.exists():
        files = [path for path in root.rglob("*") if path.is_file()]
        if files:
            raise Phase3H1H2FormalSuccessorError(
                "zero-write R1 discovery requires an empty formal root"
            )
    live = compute_live_formal_artifacts(
        spec_path,
        authorize_two_lane_spawn=authorize_two_lane_spawn,
        authorize_full_stream=authorize_full_stream,
        authorize_post_freeze_target=authorize_post_freeze_target,
        observed_mem_available_gib=observed_mem_available_gib,
        progress=progress,
    )
    if root.exists() and any(root.rglob("*")):
        raise Phase3H1H2FormalSuccessorError(
            "R1 discovery unexpectedly changed the formal root"
        )
    return {
        "ok": True,
        "stage_id": STAGE_ID,
        "status": "FORMAL_SUCCESSOR_R1_DISCOVERED_ZERO_WRITE",
        "source_theorem_stage_id": SOURCE_THEOREM_STAGE_ID,
        "predecessor_no_store_observation_sha256": spec["registration"][
            "predecessor_no_store_observation_sha256"
        ],
        "stage_spec_scientific_sha256": live.stage_spec_scientific_sha256,
        "input_snapshots_sha256": live.input_snapshots_sha256,
        "input_snapshot_count": live.input_snapshot_count,
        "candidate_freeze_sha256": live.theorem.candidate_freeze_sha256,
        "profile_summaries": list(live.theorem.profile_summaries),
        "post_freeze_comparison": live.theorem.comparison,
        "memory_gate": live.theorem.memory_gate,
        "completed_profile_order": list(live.theorem.completed_profile_order),
        "registered_no_store_total_root_sha256": (
            live.artifacts.no_store_total_root_sha256
        ),
        "registered_roots": formal.formal_registration_roots(live.artifacts),
        "persistent_artifact_count": 0,
        "filesystem_writes_performed": False,
        "formal_CAS_written": False,
        "promotion_ready": False,
        "generic_reconstructed_representative_claimed": False,
        "scientific_full_numerator_certificate": False,
    }


def build_registered_three_objects(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    *,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    authorize_two_lane_spawn: bool = False,
    authorize_full_stream: bool = False,
    authorize_post_freeze_target: bool = False,
    authorize_formal_write: bool = False,
    observed_mem_available_gib: float | None = None,
    progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    if spec["registration"]["state"] != REGISTRATION_R1:
        raise formal.FormalRegistrationPending(
            "three-object build requires registered formal R1 roots"
        )
    root = _require_output_root(output_root, spec)
    live = compute_live_formal_artifacts(
        spec_path,
        authorize_two_lane_spawn=authorize_two_lane_spawn,
        authorize_full_stream=authorize_full_stream,
        authorize_post_freeze_target=authorize_post_freeze_target,
        require_registered_R1=True,
        observed_mem_available_gib=observed_mem_available_gib,
        progress=progress,
    )
    result = formal.write_registered_root_last(
        live.artifacts,
        registered_roots=spec["registration"]["registered_roots"],
        output_root=root,
        expected_output_root=_expected_output_root(spec),
        cli_authorized=authorize_formal_write,
        stage_spec_authorized=spec["registration"][
            "formal_artifact_write_authorized"
        ],
    )
    return {
        **result,
        "two_lane_execution": live.theorem.memory_gate,
        "stage_spec_scientific_sha256": live.stage_spec_scientific_sha256,
        "input_snapshots_sha256": live.input_snapshots_sha256,
    }


def replay_and_append_terminal_clean(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    *,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    authorize_two_lane_spawn: bool = False,
    authorize_full_stream: bool = False,
    authorize_post_freeze_target: bool = False,
    authorize_clean_append: bool = False,
    observed_mem_available_gib: float | None = None,
    progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    if spec["registration"]["state"] != REGISTRATION_R1:
        raise formal.FormalRegistrationPending(
            "clean append requires registered formal R1 roots"
        )
    root = _require_output_root(output_root, spec)
    roots = _registered_formal_roots(spec)
    state = formal.begin_clean_append_replay(
        roots["comparison_sha256"],
        registered_roots=roots,
        registered_no_store_total_root_sha256=spec["registration"][
            "registered_no_store_total_root_sha256"
        ],
        output_root=root,
        expected_output_root=_expected_output_root(spec),
    )
    live = compute_live_formal_artifacts(
        spec_path,
        authorize_two_lane_spawn=authorize_two_lane_spawn,
        authorize_full_stream=authorize_full_stream,
        authorize_post_freeze_target=authorize_post_freeze_target,
        require_registered_R1=True,
        observed_mem_available_gib=observed_mem_available_gib,
        progress=progress,
    )
    result = formal.replay_and_append_clean(
        state,
        live.artifacts,
        cli_authorized=authorize_clean_append,
        stage_spec_authorized=spec["registration"]["clean_append_authorized"],
    )
    return {**result, "two_lane_execution": live.theorem.memory_gate}


def public_zero_write_replay(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    *,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    authorize_two_lane_spawn: bool = False,
    authorize_full_stream: bool = False,
    authorize_post_freeze_target: bool = False,
    observed_mem_available_gib: float | None = None,
    progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    if spec["registration"]["state"] not in {
        REGISTRATION_R1,
        REGISTRATION_PUBLIC_READY,
    }:
        raise formal.FormalRegistrationPending(
            "public replay requires registered formal R1 roots"
        )
    root = _require_output_root(output_root, spec)
    roots = _registered_formal_roots(spec)
    state = formal.begin_zero_write_replay(
        roots["comparison_sha256"],
        registered_roots=roots,
        registered_no_store_total_root_sha256=spec["registration"][
            "registered_no_store_total_root_sha256"
        ],
        output_root=root,
        expected_output_root=_expected_output_root(spec),
    )
    live = compute_live_formal_artifacts(
        spec_path,
        authorize_two_lane_spawn=authorize_two_lane_spawn,
        authorize_full_stream=authorize_full_stream,
        authorize_post_freeze_target=authorize_post_freeze_target,
        require_registered_R1=True,
        observed_mem_available_gib=observed_mem_available_gib,
        progress=progress,
    )
    result = formal.finish_zero_write_replay(state, live.artifacts)
    return {**result, "two_lane_execution": live.theorem.memory_gate}


def _progress_to_stderr(profile_id: str) -> None:
    print(
        json.dumps(
            {
                "event": "target_unread_profile_complete",
                "profile_id": profile_id,
            },
            sort_keys=True,
        ),
        file=sys.stderr,
        flush=True,
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command",
        choices=(
            "status",
            "spawn-protocol-probe",
            "discover-no-store-R1",
            "build-registered-three",
            "replay-append-clean",
            "public-zero-write-replay",
        ),
    )
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT_ROOT)
    parser.add_argument("--authorize-two-lane-spawn", action="store_true")
    parser.add_argument("--authorize-full-stream", action="store_true")
    parser.add_argument("--authorize-post-freeze-target", action="store_true")
    parser.add_argument("--authorize-formal-write", action="store_true")
    parser.add_argument("--authorize-clean-append", action="store_true")
    arguments = parser.parse_args(argv)
    sys.dont_write_bytecode = True
    if arguments.command == "status":
        spec = load_stage_spec(arguments.spec)
        print(
            json.dumps(
                {
                    "stage_id": STAGE_ID,
                    "status": spec["status"],
                    "registration_state": spec["registration"]["state"],
                    "stage_spec_scientific_sha256": stage_spec_scientific_hash(spec),
                    "predecessor_R0_registered": _is_sha256(
                        spec["registration"][
                            "predecessor_no_store_observation_sha256"
                        ]
                    ),
                    "formal_R1_registered": all(
                        _is_sha256(value)
                        for value in spec["registration"][
                            "registered_roots"
                        ].values()
                    ),
                    "actual_two_lane_spawn_implemented": True,
                    "formal_CAS_written": False,
                },
                sort_keys=True,
            )
        )
        return 0
    if arguments.command == "spawn-protocol-probe":
        print(json.dumps(run_spawn_protocol_probe(), sort_keys=True))
        return 0
    common = {
        "spec_path": arguments.spec,
        "output_root": arguments.output_root,
        "authorize_two_lane_spawn": arguments.authorize_two_lane_spawn,
        "authorize_full_stream": arguments.authorize_full_stream,
        "authorize_post_freeze_target": arguments.authorize_post_freeze_target,
        "progress": _progress_to_stderr,
    }
    if arguments.command == "discover-no-store-R1":
        result = discover_no_store_R1(**common)
    elif arguments.command == "build-registered-three":
        result = build_registered_three_objects(
            **common,
            authorize_formal_write=arguments.authorize_formal_write,
        )
    elif arguments.command == "replay-append-clean":
        result = replay_and_append_terminal_clean(
            **common,
            authorize_clean_append=arguments.authorize_clean_append,
        )
    else:
        result = public_zero_write_replay(**common)
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())


__all__ = [
    "DEFAULT_OUTPUT_ROOT",
    "DEFAULT_SPEC_PATH",
    "DRAFT_STATUS",
    "PUBLIC_READY_STATUS",
    "Phase3H1H2FormalSuccessorError",
    "REGISTERED_STATUS",
    "REGISTRATION_AWAITING_R0",
    "REGISTRATION_PUBLIC_READY",
    "REGISTRATION_R0",
    "REGISTRATION_R1",
    "SOURCE_THEOREM_STAGE_ID",
    "STAGE_ID",
    "LiveFormalSuccessorResult",
    "SpawnLaneCollection",
    "TwoLaneTheoremResult",
    "build_registered_three_objects",
    "compute_live_formal_artifacts",
    "discover_no_store_R1",
    "load_stage_spec",
    "main",
    "public_zero_write_replay",
    "read_mem_available_gib",
    "reconstruct_candidate_from_transfer",
    "replay_and_append_terminal_clean",
    "require_two_lane_memory_gate",
    "run_spawn_protocol_probe",
    "run_two_lane_theorem_no_store",
    "stage_spec_scientific_hash",
    "validate_stage_spec",
]
