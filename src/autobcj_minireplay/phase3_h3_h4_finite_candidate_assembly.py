"""Target-unread H3/H4 endpoint finite-candidate assembly.

This stage is deliberately narrower than an amplitude gate.  It live-replays
the registered coefficient-Laurent and shifted-pentagon proofs, live-runs the
complete complex scalar inventory, contracts exact ``Q(i)`` coefficient
series with FLINT Acb enclosures, and freezes forty-eight endpoint
profile/scheme predictions.  Residue, spurious-pole, external-target, and
amplitude claims remain false.

The registered Laurent implementation is never edited.  A temporary wrapper
observes the return value of its unchanged projection function exactly forty-
eight times and is restored in a ``finally`` block.  The public formal writer
is opt-in, content-addressed, create-once, and root-last.  Its clean object is
created only by a separate fresh live replay.
"""

from __future__ import annotations

import ast
from copy import deepcopy
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
import inspect
import json
import os
from pathlib import Path
import resource
import sys
import tempfile
from time import perf_counter, process_time
from typing import Any, Callable, Mapping, Sequence

from flint import acb, arb, ctx, fmpq
import yaml

from . import complex_scalar_laurent as scalar_core
from . import phase3_h3_h4_complex_scalar_path_inventory as scalar_inventory
from . import phase3_h3_h4_laurent_pole_log_pretarget as laurent
from . import phase3_h3_h4_p5_complex_path_holomorphy_composition as p5
from .artifact_dag import (
    BUNDLE_MANIFEST_TYPE,
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    make_bundle_manifest,
    read_artifact,
    verify_artifact,
    verify_bundle_manifest,
)


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/phase3_h3_h4_finite_candidate_assembly_5pt.yaml"
DEFAULT_ARTIFACT_ROOT = ROOT / "artifacts/phase3-h3-h4-finite-candidate-assembly"

STAGE_ID = "5pt-phase3-h3-h4-finite-candidate-assembly-v1"
DRAFT_STATUS = "DRAFT_PHASE3_H3_H4_FINITE_CANDIDATE_ASSEMBLY_UNREGISTERED"
REGISTERED_STATUS = "PHASE3_H3_H4_FINITE_CANDIDATE_ASSEMBLY_FORMAL_REGISTERED"
PROOF_STATUS = "PHASE3_H3_H4_FINITE_CANDIDATE_ASSEMBLY_NO_STORE_VERIFIED"
BUILD_STATUS = "PHASE3_H3_H4_FINITE_CANDIDATE_ASSEMBLY_FORMAL_BUILT"
READY_STATUS = "PHASE3_H3_H4_FINITE_CANDIDATE_ASSEMBLY_READY"

CONTRACT_TYPE = "Phase3H3H4FiniteAssemblyContract"
INPUT_TYPE = "Phase3H3H4FiniteAssemblyInputEvidence"
LAURENT_TYPE = "Phase3H3H4ExactCoefficientLaurentCapture"
SCALAR_TYPE = "Phase3H3H4ComplexScalarInventoryCapture"
P5_TYPE = "Phase3H3H4P5EndpointOmissionComposition"
PREDICTION_TYPE = "Phase3H3H4FinitePredictionChunk"
READY_TYPE = "Phase3H3H4FiniteCandidateAssemblyReady"
CLEAN_TYPE = "Phase3H3H4FiniteCandidateAssemblyCleanReplay"

PROFILE_COUNT = 24
SCHEMES = ("FDH", "HV")
PREDICTION_COUNT = PROFILE_COUNT * len(SCHEMES)
MASTER_ORDER = (
    "B4_hat1",
    "B4_hat2",
    "B4_hat3",
    "B4_hat4",
    "B4_hat5",
    "U2_13",
    "U2_24",
    "U2_35",
    "U2_14",
    "U2_25",
)
BOX_IDS = MASTER_ORDER[:5]
BUBBLE_IDS = MASTER_ORDER[5:]
POINT_TO_SCALAR_ORDINAL = (0, 1, 2, 3, 4, 0, 1, 5, 6, 7, 8, 9)

FORBIDDEN_TARGET_MODULES = (
    "autobcj_minireplay.bdk_adjacent_mhv_target",
    "autobcj_minireplay.bdk_nonadjacent_mhv_target",
    "autobcj_minireplay.phase3_h1_h2_bdk_chart_target",
    "autobcj_minireplay.all_plus_benchmark",
    "autobcj_minireplay.single_minus_bdk_target",
)


class Phase3H3H4FiniteCandidateAssemblyError(RuntimeError):
    """A source pin, live replay, ball enclosure, or formal root changed."""


class _UniqueKeySafeLoader(yaml.SafeLoader):
    pass


def _construct_unique_mapping(
    loader: _UniqueKeySafeLoader, node: yaml.MappingNode, deep: bool = False
) -> dict[Any, Any]:
    loader.flatten_mapping(node)
    output: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in output:
            raise Phase3H3H4FiniteCandidateAssemblyError(
                f"duplicate YAML key at line {key_node.start_mark.line + 1}: {key!r}"
            )
        output[key] = loader.construct_object(value_node, deep=deep)
    return output


_UniqueKeySafeLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_unique_mapping
)


def _load_yaml_unique(path: Path) -> dict[str, Any]:
    try:
        value = yaml.load(path.read_text(encoding="utf-8"), Loader=_UniqueKeySafeLoader)
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise Phase3H3H4FiniteCandidateAssemblyError(
            f"cannot read StageSpec {path}: {exc}"
        ) from exc
    if not isinstance(value, dict):
        raise Phase3H3H4FiniteCandidateAssemblyError("StageSpec must be a mapping")
    return value


def _sha256_file(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _require_hash(value: Any, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or value != value.lower()
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise Phase3H3H4FiniteCandidateAssemblyError(f"invalid {label} hash")
    return value


def _exact_keys(value: Any, expected: Sequence[str], label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or set(value) != set(expected):
        raise Phase3H3H4FiniteCandidateAssemblyError(f"{label} keys changed")
    return value


def _audit_forbidden_imports(path: Path) -> None:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, SyntaxError) as exc:
        raise Phase3H3H4FiniteCandidateAssemblyError(
            f"cannot audit imports in {path}"
        ) from exc
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if module:
                imported.add(module)
            imported.update(f"{module}.{alias.name}".strip(".") for alias in node.names)
    for forbidden in FORBIDDEN_TARGET_MODULES:
        suffix = forbidden.rsplit(".", 1)[-1]
        if any(
            name == forbidden
            or name.startswith(forbidden + ".")
            or name == suffix
            or name.endswith("." + suffix)
            for name in imported
        ):
            raise Phase3H3H4FiniteCandidateAssemblyError(
                f"forbidden target import present in {path}: {forbidden}"
            )


def _scientific_spec_view(spec: Mapping[str, Any]) -> dict[str, Any]:
    view = deepcopy(dict(spec))
    view["status"] = "REGISTRATION_STATE_NORMALIZED"
    for key in tuple(view.get("source_pins", {})):
        if key.endswith("_sha256"):
            view["source_pins"][key] = "SOURCE_HASH_BOUND_IN_INPUT_EVIDENCE"
    registry = view["formal_promotion_registry"]
    registry.update(
        {
            "formal_build_authorized": False,
            "formal_replay_authorized": False,
            "contract_sha256": "REGISTRATION_NORMALIZED",
            "input_evidence_sha256": "REGISTRATION_NORMALIZED",
            "laurent_capture_sha256": "REGISTRATION_NORMALIZED",
            "scalar_capture_sha256": "REGISTRATION_NORMALIZED",
            "P5_composition_sha256": "REGISTRATION_NORMALIZED",
            "ordered_prediction_chunks_sha256": "REGISTRATION_NORMALIZED",
            "ready_sha256": "REGISTRATION_NORMALIZED",
            "manifest_sha256": "REGISTRATION_NORMALIZED",
            "clean_replay_sha256": "REGISTRATION_NORMALIZED",
        }
    )
    claim = view["claim_boundary"]
    claim["status"] = "REGISTRATION_STATE_NORMALIZED"
    claim["registered_formal_assembly"] = False
    claim["finite_candidate_assembled"] = False
    claim["candidate_prediction_content_frozen"] = False
    return view


def _validate_spec(spec: Mapping[str, Any]) -> None:
    _exact_keys(
        spec,
        (
            "schema_version",
            "stage_id",
            "status",
            "scope",
            "source_pins",
            "registered_upstreams",
            "execution_contract",
            "assembly_contract",
            "formal_artifact_contract",
            "formal_promotion_registry",
            "claim_boundary",
        ),
        "top-level StageSpec",
    )
    if (
        spec.get("schema_version") != 1
        or spec.get("stage_id") != STAGE_ID
        or spec.get("status") not in {DRAFT_STATUS, REGISTERED_STATUS}
        or spec.get("scope")
        != "target_unread_frozen_endpoint_exact_coefficient_times_Acb_scalar_finite_assembly"
    ):
        raise Phase3H3H4FiniteCandidateAssemblyError("StageSpec identity changed")
    pins = _exact_keys(
        spec["source_pins"],
        (
            "module_path",
            "module_sha256",
            "script_path",
            "script_sha256",
            "test_path",
            "test_sha256",
            "documentation_path",
            "documentation_sha256",
            "artifact_dag_path",
            "artifact_dag_sha256",
            "laurent_module_path",
            "laurent_module_sha256",
            "laurent_spec_path",
            "laurent_spec_sha256",
            "scalar_inventory_module_path",
            "scalar_inventory_module_sha256",
            "scalar_inventory_spec_path",
            "scalar_inventory_spec_sha256",
            "scalar_core_module_path",
            "scalar_core_module_sha256",
            "P5_module_path",
            "P5_module_sha256",
            "P5_spec_path",
            "P5_spec_sha256",
            "conventions_spec_path",
            "conventions_spec_sha256",
        ),
        "source pins",
    )
    for path_key, digest_key in tuple(
        (key, key.removesuffix("_path") + "_sha256")
        for key in pins
        if key.endswith("_path")
    ):
        path = (ROOT / str(pins[path_key])).resolve(strict=True)
        expected = pins[digest_key]
        if expected != "DRAFT" and _sha256_file(path) != _require_hash(
            expected, digest_key
        ):
            raise Phase3H3H4FiniteCandidateAssemblyError(
                f"source pin changed: {path_key}"
            )
    upstreams = _exact_keys(
        spec["registered_upstreams"],
        ("laurent", "scalar_inventory", "P5"),
        "registered upstreams",
    )
    laurent_pin = _exact_keys(
        upstreams["laurent"],
        (
            "registered_total_root_sha256",
            "scientific_spec_sha256",
            "ordered_formal_roots_sha256",
            "ordered_coefficient_roots_sha256",
            "profile_count",
            "scheme_order",
        ),
        "Laurent upstream",
    )
    if (
        laurent_pin["profile_count"] != PROFILE_COUNT
        or tuple(laurent_pin["scheme_order"]) != SCHEMES
    ):
        raise Phase3H3H4FiniteCandidateAssemblyError("Laurent scope changed")
    for key in (
        "registered_total_root_sha256",
        "scientific_spec_sha256",
        "ordered_formal_roots_sha256",
        "ordered_coefficient_roots_sha256",
    ):
        _require_hash(laurent_pin[key], f"Laurent {key}")
    scalar_pin = _exact_keys(
        upstreams["scalar_inventory"],
        (
            "certificate_sha256",
            "inventory_root_sha256",
            "reuse_ledger_root_sha256",
            "unique_path_count",
            "scalar_job_count",
            "primary_bits",
            "repeat_bits",
        ),
        "scalar upstream",
    )
    if dict(scalar_pin) != {
        "certificate_sha256": "ada4732c4539efab8e64860fdf5d259af3cfe1bcc69b6137cebda39234379c9a",
        "inventory_root_sha256": "f0d00909518879debc1c14457440d91cce84340e52ddc0c7e7b68f3cda9b211b",
        "reuse_ledger_root_sha256": "7d32607e285b48a6678ec93fd4a441a4649024c3d60270e289c86468897d819b",
        "unique_path_count": 10,
        "scalar_job_count": 100,
        "primary_bits": 192,
        "repeat_bits": 224,
    }:
        raise Phase3H3H4FiniteCandidateAssemblyError("scalar registry changed")
    p5_pin = _exact_keys(
        upstreams["P5"],
        (
            "registered_total_root_sha256",
            "scientific_spec_sha256",
            "product_authorization_root_sha256",
            "ordered_profile_product_roots_sha256",
            "profile_count",
            "scheme_product_count",
        ),
        "P5 upstream",
    )
    for key in (
        "registered_total_root_sha256",
        "scientific_spec_sha256",
        "product_authorization_root_sha256",
        "ordered_profile_product_roots_sha256",
    ):
        _require_hash(p5_pin[key], f"P5 {key}")
    if p5_pin["profile_count"] != 24 or p5_pin["scheme_product_count"] != 48:
        raise Phase3H3H4FiniteCandidateAssemblyError("P5 scope changed")
    execution = _exact_keys(
        spec["execution_contract"],
        (
            "profile_count",
            "scheme_order",
            "prediction_count",
            "laurent_projection_capture_count",
            "scalar_unique_path_count",
            "scalar_parity_alias_count",
            "default_source_workers",
            "default_reader_workers",
            "default_scalar_workers",
            "default_cache_entries",
            "live_replays_are_sequential_by_default",
        ),
        "execution contract",
    )
    if (
        execution["profile_count"] != PROFILE_COUNT
        or execution["prediction_count"] != PREDICTION_COUNT
        or execution["laurent_projection_capture_count"] != PREDICTION_COUNT
        or tuple(execution["scheme_order"]) != SCHEMES
        or execution["scalar_unique_path_count"] != 10
        or execution["scalar_parity_alias_count"] != 2
        or execution["live_replays_are_sequential_by_default"] is not True
    ):
        raise Phase3H3H4FiniteCandidateAssemblyError("execution scope changed")
    assembly = _exact_keys(
        spec["assembly_contract"],
        (
            "master_order",
            "point_to_scalar_ordinal",
            "box_finite_contraction",
            "bubble_finite_contraction",
            "Acb_primary_and_repeat_enclosures_required",
            "midpoint_only_contraction_forbidden",
            "assembled_primary_repeat_overlap_required",
            "P5_zero_through_epsilon0_only",
            "P5_integral_set_to_zero",
            "additional_sqrt2_power5_bridge",
            "additional_numeric_delta_Z",
        ),
        "assembly contract",
    )
    if assembly != {
        "master_order": list(MASTER_ORDER),
        "point_to_scalar_ordinal": list(POINT_TO_SCALAR_ORDINAL),
        "box_finite_contraction": "C0*I0+C1*I-1+C2*I-2",
        "bubble_finite_contraction": "C-1*I1+C0*I0+C1*I-1",
        "Acb_primary_and_repeat_enclosures_required": True,
        "midpoint_only_contraction_forbidden": True,
        "assembled_primary_repeat_overlap_required": True,
        "P5_zero_through_epsilon0_only": True,
        "P5_integral_set_to_zero": False,
        "additional_sqrt2_power5_bridge": False,
        "additional_numeric_delta_Z": False,
    }:
        raise Phase3H3H4FiniteCandidateAssemblyError("assembly contract changed")
    artifact_contract = _exact_keys(
        spec["formal_artifact_contract"],
        (
            "artifact_root",
            "ordered_artifact_types",
            "prediction_chunk_count",
            "content_addressed_create_once",
            "build_manifest_root_last",
            "clean_replay_separate_fresh_live_run_root_last",
            "recursive_inventory_exact",
        ),
        "formal artifact contract",
    )
    if (
        artifact_contract["artifact_root"]
        != "artifacts/phase3-h3-h4-finite-candidate-assembly"
        or artifact_contract["ordered_artifact_types"]
        != [
            CONTRACT_TYPE,
            INPUT_TYPE,
            LAURENT_TYPE,
            SCALAR_TYPE,
            P5_TYPE,
            f"{PREDICTION_COUNT}x{PREDICTION_TYPE}",
            READY_TYPE,
            BUNDLE_MANIFEST_TYPE,
            CLEAN_TYPE,
        ]
        or artifact_contract["prediction_chunk_count"] != PREDICTION_COUNT
        or any(
            artifact_contract[key] is not True
            for key in (
                "content_addressed_create_once",
                "build_manifest_root_last",
                "clean_replay_separate_fresh_live_run_root_last",
                "recursive_inventory_exact",
            )
        )
    ):
        raise Phase3H3H4FiniteCandidateAssemblyError("artifact contract changed")
    registry = _exact_keys(
        spec["formal_promotion_registry"],
        (
            "formal_build_authorized",
            "formal_replay_authorized",
            "contract_sha256",
            "input_evidence_sha256",
            "laurent_capture_sha256",
            "scalar_capture_sha256",
            "P5_composition_sha256",
            "ordered_prediction_chunks_sha256",
            "ready_sha256",
            "manifest_sha256",
            "clean_replay_sha256",
        ),
        "formal promotion registry",
    )
    if not isinstance(registry["formal_build_authorized"], bool) or not isinstance(
        registry["formal_replay_authorized"], bool
    ):
        raise Phase3H3H4FiniteCandidateAssemblyError("formal authorization changed")
    claim = _exact_keys(
        spec["claim_boundary"],
        (
            "status",
            "registered_formal_assembly",
            "finite_candidate_assembled",
            "candidate_prediction_content_frozen",
            "P5_endpoint_product_zero_through_epsilon0",
            "residue_gate_executed",
            "spurious_pole_cancellation_verified",
            "post_freeze_target_read_authorized",
            "external_target_read",
            "H3_H4_amplitude_finite_gate",
            "P5_integral_zero",
            "general_scheme_physical_amplitude",
            "scientific_full_numerator_certificate",
        ),
        "claim boundary",
    )
    if claim["status"] != spec["status"] or any(
        claim[key] is not False
        for key in (
            "residue_gate_executed",
            "spurious_pole_cancellation_verified",
            "post_freeze_target_read_authorized",
            "external_target_read",
            "H3_H4_amplitude_finite_gate",
            "P5_integral_zero",
            "general_scheme_physical_amplitude",
            "scientific_full_numerator_certificate",
        )
    ):
        raise Phase3H3H4FiniteCandidateAssemblyError("claim boundary broadened")
    registered = spec["status"] == REGISTERED_STATUS
    if claim["registered_formal_assembly"] is not registered:
        raise Phase3H3H4FiniteCandidateAssemblyError("registration claim mismatch")
    if (
        claim["finite_candidate_assembled"] is not registered
        or claim["candidate_prediction_content_frozen"] is not registered
        or claim["P5_endpoint_product_zero_through_epsilon0"] is not True
    ):
        raise Phase3H3H4FiniteCandidateAssemblyError(
            "finite-assembly registration claim mismatch"
        )
    if registered:
        if (
            registry["formal_build_authorized"] is not True
            or registry["formal_replay_authorized"] is not True
        ):
            raise Phase3H3H4FiniteCandidateAssemblyError(
                "registered assembly lacks formal authorization"
            )
        for key, value in registry.items():
            if key.endswith("_sha256"):
                _require_hash(value, f"registered {key}")


def load_spec(
    spec_path: Path = DEFAULT_SPEC_PATH,
) -> tuple[dict[str, Any], str, str]:
    path = spec_path.resolve(strict=True)
    spec = _load_yaml_unique(path)
    _validate_spec(spec)
    raw_hash = _sha256_file(path)
    return spec, raw_hash, canonical_json_hash(_scientific_spec_view(spec))


def _source_audit(spec: Mapping[str, Any], *, require_registered: bool) -> list[dict[str, str]]:
    records = []
    pins = spec["source_pins"]
    for path_key in sorted(key for key in pins if key.endswith("_path")):
        digest_key = path_key.removesuffix("_path") + "_sha256"
        path_text = str(pins[path_key])
        path = (ROOT / path_text).resolve(strict=True)
        digest = _sha256_file(path)
        expected = pins[digest_key]
        if require_registered and expected == "DRAFT":
            raise Phase3H3H4FiniteCandidateAssemblyError(
                f"formal production rejects DRAFT source pin: {digest_key}"
            )
        if expected != "DRAFT" and digest != expected:
            raise Phase3H3H4FiniteCandidateAssemblyError(
                f"source changed: {path_text}"
            )
        records.append({"path": path_text, "file_sha256": digest})
    for key in ("module_path", "script_path"):
        _audit_forbidden_imports(ROOT / str(pins[key]))
    return records


def _snapshot_records(spec: Mapping[str, Any], spec_path: Path) -> list[dict[str, Any]]:
    paths = {
        str(value)
        for key, value in spec["source_pins"].items()
        if key.endswith("_path") and isinstance(value, str)
    }
    paths.add(spec_path.resolve(strict=True).relative_to(ROOT).as_posix())
    output = []
    for path_text in sorted(paths):
        path = ROOT / path_text
        stat = path.stat()
        output.append(
            {
                "path": path_text,
                "size_bytes": stat.st_size,
                "mtime_ns": stat.st_mtime_ns,
                "file_sha256": _sha256_file(path),
            }
        )
    return output


def _normalized_snapshot_root(
    snapshots: Sequence[Mapping[str, Any]],
    *,
    spec_path: Path,
    scientific_spec_sha256: str,
) -> str:
    active = spec_path.resolve(strict=True).relative_to(ROOT).as_posix()
    normalized = []
    for record in snapshots:
        if record["path"] == active:
            normalized.append(
                {
                    "path": active,
                    "scientific_spec_sha256": scientific_spec_sha256,
                }
            )
        else:
            normalized.append(
                {"path": record["path"], "file_sha256": record["file_sha256"]}
            )
    if sum(record["path"] == active for record in snapshots) != 1:
        raise Phase3H3H4FiniteCandidateAssemblyError(
            "active StageSpec snapshot changed"
        )
    return canonical_json_hash(normalized)


def _sanitized_projection(result: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "formal_payload": result["formal_payload"],
        "formal_root_sha256": result["formal_root_sha256"],
        "master_records": result["master_records"],
        "master_records_sha256": result["master_records_sha256"],
        "simple_bubble_coefficient_pole_count": result[
            "simple_bubble_coefficient_pole_count"
        ],
        "P5_root_sha256": result["P5_root_sha256"],
    }


def capture_registered_laurent_projections(
    spec: Mapping[str, Any],
    *,
    source_workers: int,
    reader_workers: int,
    cache_entries: int,
    runner: Callable[..., Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Live-replay registered Laurent science and capture 48 unchanged returns."""

    if set(sys.modules).intersection(FORBIDDEN_TARGET_MODULES):
        raise Phase3H3H4FiniteCandidateAssemblyError(
            "target module loaded before Laurent capture"
        )
    original = laurent.extract_box_bubble_formal_laurent
    captured: list[dict[str, Any]] = []

    def tee(*args: Any, **kwargs: Any) -> dict[str, Any]:
        result = original(*args, **kwargs)
        captured.append(_sanitized_projection(result))
        return result

    active_runner = runner or laurent.run_phase3_h3_h4_laurent_pole_log_pretarget_no_store
    laurent.extract_box_bubble_formal_laurent = tee
    try:
        run = active_runner(
            ROOT / spec["source_pins"]["laurent_spec_path"],
            source_workers=source_workers,
            reader_workers=reader_workers,
            cache_entries=cache_entries,
        )
    finally:
        laurent.extract_box_bubble_formal_laurent = original
    if laurent.extract_box_bubble_formal_laurent is not original:
        raise Phase3H3H4FiniteCandidateAssemblyError(
            "Laurent projection function was not restored"
        )
    pin = spec["registered_upstreams"]["laurent"]
    if (
        run.get("ok") is not True
        or run.get("status") != laurent.PROOF_STATUS
        or run.get("registration_state") != "REGISTERED_NO_STORE"
        or run.get("registered_no_store_proof") is not True
        or run.get("no_store_total_root_sha256")
        != pin["registered_total_root_sha256"]
        or run.get("stage_spec_scientific_sha256")
        != pin["scientific_spec_sha256"]
        or run.get("ordered_profile_box_bubble_formal_roots_sha256")
        != pin["ordered_formal_roots_sha256"]
        or run.get("ordered_profile_coefficient_Laurent_roots_sha256")
        != pin["ordered_coefficient_roots_sha256"]
        or len(captured) != PREDICTION_COUNT
    ):
        raise Phase3H3H4FiniteCandidateAssemblyError(
            "registered Laurent replay or 48-call capture failed"
        )
    summaries = run.get("profile_summaries")
    if not isinstance(summaries, list) or len(summaries) != PROFILE_COUNT:
        raise Phase3H3H4FiniteCandidateAssemblyError("Laurent profile summaries changed")
    records = []
    for capture_ordinal, projection in enumerate(captured):
        profile_ordinal = capture_ordinal // 2
        scheme = SCHEMES[capture_ordinal % 2]
        summary = summaries[profile_ordinal]
        if summary.get("profile_ordinal") != profile_ordinal:
            raise Phase3H3H4FiniteCandidateAssemblyError("Laurent profile order changed")
        expected_formal = summary.get(f"{scheme}_formal_root_sha256")
        if projection["formal_root_sha256"] != expected_formal:
            raise Phase3H3H4FiniteCandidateAssemblyError(
                "captured Laurent formal root differs from registered summary"
            )
        records.append(
            {
                "capture_ordinal": capture_ordinal,
                "profile_ordinal": profile_ordinal,
                "point_id": summary["point_id"],
                "helicity_id": summary["helicity_id"],
                "scheme": scheme,
                "projection": projection,
            }
        )
    return {
        "registered_total_root_sha256": run["no_store_total_root_sha256"],
        "registered_replay_live": True,
        "original_projection_called_unchanged": True,
        "projection_function_restored": True,
        "capture_count": len(records),
        "ordered_captures": records,
        "ordered_capture_roots_sha256": canonical_json_hash(
            [record["projection"]["master_records_sha256"] for record in records]
        ),
    }


def run_registered_scalar_inventory(
    spec: Mapping[str, Any], *, scalar_workers: int
) -> dict[str, Any]:
    run = scalar_inventory.build_inventory_certificate(
        ROOT / spec["source_pins"]["scalar_inventory_spec_path"],
        mode="full",
        max_workers=scalar_workers,
        include_qcdloop=True,
        include_wolfram=True,
        allow_draft=False,
    )
    pin = spec["registered_upstreams"]["scalar_inventory"]
    certificate = run.get("certificate")
    if (
        run.get("ok") is not True
        or run.get("status") != scalar_inventory.VERIFIED_STATUS
        or run.get("certificate_sha256") != pin["certificate_sha256"]
        or not isinstance(certificate, Mapping)
        or certificate.get("scalar_vector_inventory_root_sha256")
        != pin["inventory_root_sha256"]
        or certificate.get("reuse_ledger_root_sha256")
        != pin["reuse_ledger_root_sha256"]
        or certificate.get("coverage", {}).get("full_100_job_inventory_complete")
        is not True
        or run.get("artifact_write_count") != 0
    ):
        raise Phase3H3H4FiniteCandidateAssemblyError(
            "full registered-source scalar inventory replay failed"
        )
    return {
        "certificate_sha256": run["certificate_sha256"],
        "certificate": dict(certificate),
        "registered_source_pins_live": True,
        "artifact_write_count": 0,
    }


def run_registered_P5_composition(
    spec: Mapping[str, Any],
    *,
    source_workers: int,
    reader_workers: int,
    cache_entries: int,
) -> dict[str, Any]:
    run = p5.run_phase3_h3_h4_p5_complex_path_holomorphy_composition_no_store(
        ROOT / spec["source_pins"]["P5_spec_path"],
        source_workers=source_workers,
        reader_workers=reader_workers,
        cache_entries=cache_entries,
    )
    pin = spec["registered_upstreams"]["P5"]
    authorization = run.get("P5_product_authorization", {})
    if (
        run.get("ok") is not True
        or run.get("status") != p5.PROOF_STATUS
        or run.get("registration_state") != "REGISTERED_NO_STORE"
        or run.get("registered_no_store_proof") is not True
        or run.get("no_store_total_root_sha256")
        != pin["registered_total_root_sha256"]
        or run.get("stage_spec_scientific_sha256")
        != pin["scientific_spec_sha256"]
        or run.get("P5_product_authorization_root_sha256")
        != pin["product_authorization_root_sha256"]
        or run.get("ordered_profile_P5_product_roots_sha256")
        != pin["ordered_profile_product_roots_sha256"]
        or run.get("all_frozen_profile_endpoint_P5_products_zero_through_epsilon0")
        is not True
        or authorization.get(
            "P5_coefficient_times_integral_zero_through_epsilon0_at_frozen_profile_endpoints"
        )
        is not True
        or authorization.get("P5_integral_set_to_zero") is not False
    ):
        raise Phase3H3H4FiniteCandidateAssemblyError(
            "registered P5 live replay or endpoint authorization failed"
        )
    return {
        "registered_total_root_sha256": run["no_store_total_root_sha256"],
        "scientific_spec_sha256": run["stage_spec_scientific_sha256"],
        "P5_product_authorization_root_sha256": run[
            "P5_product_authorization_root_sha256"
        ],
        "ordered_profile_P5_product_roots_sha256": run[
            "ordered_profile_P5_product_roots_sha256"
        ],
        "registered_replay_live": True,
        "all_48_endpoint_products_zero_through_epsilon0": True,
        "P5_integral_set_to_zero": False,
    }


def _fraction(text: str) -> Fraction:
    try:
        return Fraction(text)
    except (ValueError, ZeroDivisionError) as exc:
        raise Phase3H3H4FiniteCandidateAssemblyError(
            f"invalid exact rational coefficient: {text!r}"
        ) from exc


def _coefficient_acb(payload: Mapping[str, Any]) -> acb:
    if not isinstance(payload, Mapping) or set(payload) != {"re", "im"}:
        raise Phase3H3H4FiniteCandidateAssemblyError("Gaussian coefficient changed")
    real = _fraction(str(payload["re"]))
    imaginary = _fraction(str(payload["im"]))
    return acb(
        fmpq(real.numerator, real.denominator),
        fmpq(imaginary.numerator, imaginary.denominator),
    )


def _rehydrate_acb(payload: Mapping[str, Any], *, bits: int) -> acb:
    if (
        not isinstance(payload, Mapping)
        or payload.get("encoding") != "python_flint_acb_real_imag_arb_v1"
        or payload.get("working_bits") != bits
        or set(payload) != {
            "encoding",
            "working_bits",
            "real",
            "imag",
            "relative_accuracy_bits",
        }
    ):
        raise Phase3H3H4FiniteCandidateAssemblyError("serialized Acb payload changed")
    components = []
    for name in ("real", "imag"):
        component = payload[name]
        if not isinstance(component, Mapping) or set(component) != {
            "ball",
            "midpoint",
            "radius",
            "relative_accuracy_bits",
        }:
            raise Phase3H3H4FiniteCandidateAssemblyError("serialized Arb changed")
        radius = str(component["radius"])
        if radius.startswith("-"):
            raise Phase3H3H4FiniteCandidateAssemblyError("negative Arb radius")
        accuracy = component["relative_accuracy_bits"]
        if not isinstance(accuracy, int):
            raise Phase3H3H4FiniteCandidateAssemblyError(
                "serialized Arb accuracy changed"
            )
        try:
            declared_ball = arb(str(component["ball"]))
            reconstructed = arb(str(component["midpoint"]), radius)
        except Exception as exc:
            raise Phase3H3H4FiniteCandidateAssemblyError(
                "serialized Arb text is not parseable"
            ) from exc
        # ``ball`` is printed with fewer radius digits than the dedicated
        # midpoint/radius fields.  The canonical serializer deliberately
        # rounds that display outwards, so it must enclose the more precise
        # reconstruction.  Merely ignoring the display field would allow a
        # self-consistent-hash tamper to cross this local parser boundary.
        if not declared_ball.contains(reconstructed):
            raise Phase3H3H4FiniteCandidateAssemblyError(
                "serialized Arb ball disagrees with midpoint/radius"
            )
        # The dedicated decimal midpoint/radius fields are printed with guard
        # digits and rounded outwards.  Re-parsing can therefore lose exactly
        # one reported accuracy bit, but never more.  Zero-centred and exact
        # components legitimately use FLINT's signed sentinel accuracies, so
        # Acb accuracy is not the minimum of the two component metadata values.
        if accuracy - int(reconstructed.rel_accuracy_bits()) not in (0, 1):
            raise Phase3H3H4FiniteCandidateAssemblyError(
                "serialized Arb accuracy disagrees with midpoint/radius"
            )
        components.append(reconstructed)
    reconstructed_value = acb(components[0], components[1])
    overall_accuracy = payload["relative_accuracy_bits"]
    if not isinstance(overall_accuracy, int) or (
        overall_accuracy - int(reconstructed_value.rel_accuracy_bits())
    ) not in (0, 1):
        raise Phase3H3H4FiniteCandidateAssemblyError(
            "serialized Acb accuracy disagrees with reconstructed rectangle"
        )
    return reconstructed_value


def _series_coefficient(record: Mapping[str, Any], power: int) -> Mapping[str, Any]:
    series = record.get("coefficient_series")
    if not isinstance(series, Mapping):
        raise Phase3H3H4FiniteCandidateAssemblyError("coefficient series missing")
    coefficients = series.get("coefficients")
    if not isinstance(coefficients, Mapping):
        raise Phase3H3H4FiniteCandidateAssemblyError("coefficient series malformed")
    return coefficients.get(f"epsilon^{power}", {"re": "0", "im": "0"})


def _evaluation_maps(
    scalar_evidence: Mapping[str, Any], key: str
) -> dict[tuple[int, str], Mapping[str, Any]]:
    certificate = scalar_evidence.get("certificate")
    if not isinstance(certificate, Mapping):
        raise Phase3H3H4FiniteCandidateAssemblyError("scalar certificate missing")
    rows = certificate.get(key)
    if not isinstance(rows, list) or len(rows) != 100:
        raise Phase3H3H4FiniteCandidateAssemblyError(f"{key} coverage changed")
    output: dict[tuple[int, str], Mapping[str, Any]] = {}
    for row in rows:
        evaluation = row.get("evaluation", {})
        pair = (row.get("point_ordinal"), evaluation.get("job_id", "").split("::")[-1])
        if pair in output:
            raise Phase3H3H4FiniteCandidateAssemblyError("duplicate scalar evaluation")
        output[pair] = evaluation
    return output


def _serialize_ball(value: acb, *, bits: int) -> dict[str, Any]:
    return scalar_core.serialize_acb(value, bits=bits)


def assemble_profile_scheme_prediction(
    capture: Mapping[str, Any],
    scalar_evidence: Mapping[str, Any],
    *,
    point_ordinal: int,
) -> dict[str, Any]:
    """Contract exact coefficients with both 192/224-bit Acb enclosures."""

    if not 0 <= point_ordinal < len(POINT_TO_SCALAR_ORDINAL):
        raise Phase3H3H4FiniteCandidateAssemblyError("point ordinal changed")
    scalar_ordinal = POINT_TO_SCALAR_ORDINAL[point_ordinal]
    projection = capture.get("projection")
    records = projection.get("master_records") if isinstance(projection, Mapping) else None
    if not isinstance(records, list) or [row.get("master") for row in records] != list(
        MASTER_ORDER
    ):
        raise Phase3H3H4FiniteCandidateAssemblyError("Laurent master order changed")
    primary = _evaluation_maps(scalar_evidence, "ordered_primary_evaluations")
    repeat = _evaluation_maps(scalar_evidence, "ordered_repeat_evaluations")
    outputs: dict[str, Any] = {}
    assembled_values: dict[str, acb] = {}
    for label, bits, evaluations in (
        ("primary_192", 192, primary),
        ("repeat_224", 224, repeat),
    ):
        with ctx.workprec(bits):
            total = acb(0)
            contributions = []
            for record in records:
                master = record["master"]
                evaluation = evaluations.get((scalar_ordinal, master))
                if not isinstance(evaluation, Mapping):
                    raise Phase3H3H4FiniteCandidateAssemblyError(
                        f"missing scalar evaluation for {scalar_ordinal}/{master}"
                    )
                scalar_series = evaluation.get("laurent_coefficients")
                if not isinstance(scalar_series, Mapping):
                    raise Phase3H3H4FiniteCandidateAssemblyError(
                        "scalar Laurent coefficients missing"
                    )
                pairs = (
                    ((0, 0), (1, -1), (2, -2))
                    if master in BOX_IDS
                    else ((-1, 1), (0, 0), (1, -1))
                )
                master_total = acb(0)
                term_roots = []
                for coefficient_power, scalar_power in pairs:
                    coefficient_payload = _series_coefficient(record, coefficient_power)
                    coefficient = _coefficient_acb(coefficient_payload)
                    scalar_payload = scalar_series.get(str(scalar_power))
                    if not isinstance(scalar_payload, Mapping):
                        raise Phase3H3H4FiniteCandidateAssemblyError(
                            f"missing scalar epsilon^{scalar_power} for {master}"
                        )
                    scalar_ball = _rehydrate_acb(scalar_payload, bits=bits)
                    product = coefficient * scalar_ball
                    master_total += product
                    term_roots.append(
                        canonical_json_hash(
                            {
                                "coefficient_power": coefficient_power,
                                "scalar_power": scalar_power,
                                "coefficient": dict(coefficient_payload),
                                "scalar_evaluation_sha256": evaluation[
                                    "evaluation_sha256"
                                ],
                                "product_ball": _serialize_ball(product, bits=bits),
                            }
                        )
                    )
                total += master_total
                contributions.append(
                    {
                        "master": master,
                        "term_count": 3,
                        "ordered_term_roots_sha256": canonical_json_hash(term_roots),
                        "finite_contribution_ball": _serialize_ball(
                            master_total, bits=bits
                        ),
                    }
                )
            assembled_values[label] = total
            outputs[label] = {
                "working_bits": bits,
                "ordered_master_contributions": contributions,
                "ordered_master_contributions_sha256": canonical_json_hash(
                    contributions
                ),
                "finite_prediction_ball": _serialize_ball(total, bits=bits),
                "midpoint_only_contraction": False,
            }
    if not assembled_values["primary_192"].overlaps(assembled_values["repeat_224"]):
        raise Phase3H3H4FiniteCandidateAssemblyError(
            "assembled primary/repeat finite balls do not overlap"
        )
    return {
        **outputs,
        "primary_repeat_assembled_balls_overlap": True,
        "scalar_point_ordinal": scalar_ordinal,
        "parity_scalar_reuse": scalar_ordinal != point_ordinal,
        "nonP5_master_count": 10,
        "coefficient_times_scalar_product_count": 30,
        "P5_product_zero_through_epsilon0": True,
        "P5_integral_set_to_zero": False,
    }


@dataclass(frozen=True)
class AssemblyScience:
    proof: Mapping[str, Any]
    laurent_evidence: Mapping[str, Any]
    scalar_evidence: Mapping[str, Any]
    P5_evidence: Mapping[str, Any]
    predictions: tuple[Mapping[str, Any], ...]


def build_science_from_evidence(
    spec: Mapping[str, Any],
    *,
    scientific_spec_sha256: str,
    source_pin_records: Sequence[Mapping[str, str]],
    input_snapshot_sha256: str,
    laurent_evidence: Mapping[str, Any],
    scalar_evidence: Mapping[str, Any],
    P5_evidence: Mapping[str, Any],
) -> AssemblyScience:
    if laurent_evidence.get("capture_count") != PREDICTION_COUNT:
        raise Phase3H3H4FiniteCandidateAssemblyError("Laurent capture count is not 48")
    if scalar_evidence.get("certificate_sha256") != spec["registered_upstreams"][
        "scalar_inventory"
    ]["certificate_sha256"]:
        raise Phase3H3H4FiniteCandidateAssemblyError("scalar certificate root changed")
    if (
        P5_evidence.get("P5_product_authorization_root_sha256")
        != spec["registered_upstreams"]["P5"]["product_authorization_root_sha256"]
        or P5_evidence.get("all_48_endpoint_products_zero_through_epsilon0")
        is not True
        or P5_evidence.get("P5_integral_set_to_zero") is not False
    ):
        raise Phase3H3H4FiniteCandidateAssemblyError("P5 endpoint authorization missing")
    captures = laurent_evidence.get("ordered_captures")
    if not isinstance(captures, list) or len(captures) != PREDICTION_COUNT:
        raise Phase3H3H4FiniteCandidateAssemblyError("ordered captures changed")
    predictions = []
    for expected_ordinal, capture in enumerate(captures):
        profile_ordinal = expected_ordinal // 2
        scheme = SCHEMES[expected_ordinal % 2]
        if (
            capture.get("capture_ordinal") != expected_ordinal
            or capture.get("profile_ordinal") != profile_ordinal
            or capture.get("scheme") != scheme
        ):
            raise Phase3H3H4FiniteCandidateAssemblyError("capture order changed")
        assembled = assemble_profile_scheme_prediction(
            capture, scalar_evidence, point_ordinal=profile_ordinal // 2
        )
        core = {
            "prediction_ordinal": expected_ordinal,
            "profile_ordinal": profile_ordinal,
            "point_id": capture["point_id"],
            "helicity_id": capture["helicity_id"],
            "scheme": scheme,
            "coefficient_projection_root_sha256": capture["projection"][
                "master_records_sha256"
            ],
            **assembled,
            "residue_gate_executed": False,
            "spurious_pole_cancellation_verified": False,
            "target_read_authorized": False,
            "external_target_read": False,
        }
        predictions.append({**core, "prediction_sha256": canonical_json_hash(core)})
    proof_core = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": PROOF_STATUS,
        "stage_spec_scientific_sha256": scientific_spec_sha256,
        "source_pin_records_sha256": canonical_json_hash(list(source_pin_records)),
        "input_snapshot_sha256": input_snapshot_sha256,
        "registered_Laurent_total_root_sha256": laurent_evidence[
            "registered_total_root_sha256"
        ],
        "registered_scalar_certificate_sha256": scalar_evidence[
            "certificate_sha256"
        ],
        "registered_P5_total_root_sha256": P5_evidence[
            "registered_total_root_sha256"
        ],
        "P5_product_authorization_root_sha256": P5_evidence[
            "P5_product_authorization_root_sha256"
        ],
        "Laurent_projection_capture_count": PREDICTION_COUNT,
        "prediction_count": len(predictions),
        "ordered_prediction_roots_sha256": canonical_json_hash(
            [prediction["prediction_sha256"] for prediction in predictions]
        ),
        "nonP5_master_contribution_count": PREDICTION_COUNT * 10,
        "coefficient_times_scalar_product_count": PREDICTION_COUNT * 30,
        "Acb_primary_192_and_repeat_224_assembled": True,
        "all_48_primary_repeat_prediction_balls_overlap": True,
        "midpoint_only_contraction": False,
        "all_48_P5_products_zero_through_epsilon0": True,
        "P5_integral_set_to_zero": False,
        "finite_candidate_assembled": True,
        "candidate_prediction_content_frozen": True,
        "residue_gate_executed": False,
        "spurious_pole_cancellation_verified": False,
        "post_freeze_target_read_authorized": False,
        "external_target_read": False,
        "H3_H4_amplitude_finite_gate": False,
        "persistent_artifact_count": 0,
    }
    proof = {**proof_core, "no_store_total_root_sha256": canonical_json_hash(proof_core)}
    return AssemblyScience(
        proof=proof,
        laurent_evidence=laurent_evidence,
        scalar_evidence=scalar_evidence,
        P5_evidence=P5_evidence,
        predictions=tuple(predictions),
    )


def run_phase3_h3_h4_finite_candidate_assembly_no_store(
    spec_path: Path = DEFAULT_SPEC_PATH,
    *,
    source_workers: int | None = None,
    reader_workers: int | None = None,
    scalar_workers: int | None = None,
    cache_entries: int | None = None,
) -> dict[str, Any]:
    spec, raw_hash, scientific_hash = load_spec(spec_path)
    execution = spec["execution_contract"]
    source_count = source_workers or execution["default_source_workers"]
    reader_count = reader_workers or execution["default_reader_workers"]
    scalar_count = scalar_workers or execution["default_scalar_workers"]
    cache_count = cache_entries or execution["default_cache_entries"]
    if not 1 <= source_count <= 24 or not 1 <= reader_count <= 32:
        raise Phase3H3H4FiniteCandidateAssemblyError("source/reader worker bounds changed")
    if not 1 <= scalar_count <= 48 or not 1 <= cache_count <= 256:
        raise Phase3H3H4FiniteCandidateAssemblyError("scalar/cache bounds changed")
    source_records = _source_audit(spec, require_registered=True)
    loaded_before = sorted(set(sys.modules).intersection(FORBIDDEN_TARGET_MODULES))
    if loaded_before:
        raise Phase3H3H4FiniteCandidateAssemblyError(
            f"target module loaded before assembly: {loaded_before}"
        )
    started_wall = perf_counter()
    started_cpu = process_time()
    before = _snapshot_records(spec, spec_path)
    laurent_evidence = capture_registered_laurent_projections(
        spec,
        source_workers=source_count,
        reader_workers=reader_count,
        cache_entries=cache_count,
    )
    scalar_evidence = run_registered_scalar_inventory(spec, scalar_workers=scalar_count)
    P5_evidence = run_registered_P5_composition(
        spec,
        source_workers=source_count,
        reader_workers=reader_count,
        cache_entries=cache_count,
    )
    snapshot_root = _normalized_snapshot_root(
        before,
        spec_path=spec_path,
        scientific_spec_sha256=scientific_hash,
    )
    science = build_science_from_evidence(
        spec,
        scientific_spec_sha256=scientific_hash,
        source_pin_records=source_records,
        input_snapshot_sha256=snapshot_root,
        laurent_evidence=laurent_evidence,
        scalar_evidence=scalar_evidence,
        P5_evidence=P5_evidence,
    )
    after = _snapshot_records(spec, spec_path)
    if before != after:
        raise Phase3H3H4FiniteCandidateAssemblyError("assembly inputs changed during run")
    loaded_after = sorted(set(sys.modules).intersection(FORBIDDEN_TARGET_MODULES))
    if loaded_after:
        raise Phase3H3H4FiniteCandidateAssemblyError(
            f"target module loaded during assembly: {loaded_after}"
        )
    return {
        "ok": True,
        **science.proof,
        "stage_spec_raw_sha256": raw_hash,
        "registration_state": spec["status"],
        "predictions": list(science.predictions),
        "laurent_evidence": science.laurent_evidence,
        "scalar_evidence": science.scalar_evidence,
        "P5_evidence": science.P5_evidence,
        "formal_CAS_written": False,
        "performance": {
            "live_replay_order": ["Laurent", "scalar_inventory", "P5"],
            "source_workers": source_count,
            "reader_workers": reader_count,
            "scalar_workers": scalar_count,
            "cache_entries": cache_count,
            "wall_seconds": round(perf_counter() - started_wall, 6),
            "parent_process_cpu_seconds": round(process_time() - started_cpu, 6),
            "parent_process_maxrss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        },
    }


def _science_from_run(run: Mapping[str, Any]) -> AssemblyScience:
    return AssemblyScience(
        proof={
            key: value
            for key, value in run.items()
            if key
            not in {
                "ok",
                "stage_spec_raw_sha256",
                "registration_state",
                "predictions",
                "laurent_evidence",
                "scalar_evidence",
                "P5_evidence",
                "formal_CAS_written",
                "performance",
            }
        },
        laurent_evidence=run["laurent_evidence"],
        scalar_evidence=run["scalar_evidence"],
        P5_evidence=run["P5_evidence"],
        predictions=tuple(run["predictions"]),
    )


def build_formal_artifacts(
    spec: Mapping[str, Any], scientific_hash: str, science: AssemblyScience
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    contract = make_artifact(
        artifact_type=CONTRACT_TYPE,
        spec_hash=scientific_hash,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": BUILD_STATUS,
            "scientific_spec_sha256": scientific_hash,
            "assembly_contract": spec["assembly_contract"],
            "target_modules_forbidden": list(FORBIDDEN_TARGET_MODULES),
            "residue_spurious_and_target_authorization_remain_false": True,
        },
    )
    input_evidence = make_artifact(
        artifact_type=INPUT_TYPE,
        spec_hash=scientific_hash,
        payload={
            "no_store_total_root_sha256": science.proof["no_store_total_root_sha256"],
            "input_snapshot_sha256": science.proof["input_snapshot_sha256"],
            "source_pin_records_sha256": science.proof["source_pin_records_sha256"],
            "all_three_upstreams_live_replayed": True,
            "external_target_read": False,
        },
        upstream_hashes=[contract["content_hash"]],
    )
    laurent_artifact = make_artifact(
        artifact_type=LAURENT_TYPE,
        spec_hash=scientific_hash,
        payload=dict(science.laurent_evidence),
        upstream_hashes=[input_evidence["content_hash"]],
    )
    scalar_artifact = make_artifact(
        artifact_type=SCALAR_TYPE,
        spec_hash=scientific_hash,
        payload=dict(science.scalar_evidence),
        upstream_hashes=[input_evidence["content_hash"]],
    )
    p5_artifact = make_artifact(
        artifact_type=P5_TYPE,
        spec_hash=scientific_hash,
        payload=dict(science.P5_evidence),
        upstream_hashes=[input_evidence["content_hash"]],
    )
    chunks = []
    for prediction in science.predictions:
        chunks.append(
            make_artifact(
                artifact_type=PREDICTION_TYPE,
                spec_hash=scientific_hash,
                payload=dict(prediction),
                upstream_hashes=[
                    laurent_artifact["content_hash"],
                    scalar_artifact["content_hash"],
                    p5_artifact["content_hash"],
                ],
            )
        )
    ready = make_artifact(
        artifact_type=READY_TYPE,
        spec_hash=scientific_hash,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": READY_STATUS,
            "no_store_total_root_sha256": science.proof["no_store_total_root_sha256"],
            "prediction_count": len(chunks),
            "ordered_prediction_chunk_sha256s": [chunk["content_hash"] for chunk in chunks],
            "ordered_prediction_chunks_sha256": canonical_json_hash(
                [chunk["content_hash"] for chunk in chunks]
            ),
            "Acb_primary_192_and_repeat_224_assembled": True,
            "P5_zero_through_epsilon0_at_all_endpoints": True,
            "residue_gate_executed": False,
            "spurious_pole_cancellation_verified": False,
            "post_freeze_target_read_authorized": False,
            "external_target_read": False,
            "H3_H4_amplitude_finite_gate": False,
        },
        upstream_hashes=[chunk["content_hash"] for chunk in chunks],
    )
    build = [
        contract,
        input_evidence,
        laurent_artifact,
        scalar_artifact,
        p5_artifact,
        *chunks,
        ready,
    ]
    mapping = {
        _artifact_path(Path("."), artifact).as_posix().removeprefix("./"): artifact
        for artifact in build
    }
    manifest = make_bundle_manifest(
        mapping,
        spec_hash=scientific_hash,
        root_hashes=[ready["content_hash"]],
        metadata={"stage_id": STAGE_ID, "phase": "pretarget_finite_candidate_ready"},
    )
    verify_bundle_manifest(manifest, mapping)
    return build, manifest


def _artifact_bytes(artifact: Mapping[str, Any]) -> bytes:
    verify_artifact(artifact)
    return canonical_json_bytes(dict(artifact)) + b"\n"


def _atomic_create_once(path: Path, encoded: bytes) -> bool:
    if path.is_symlink():
        raise Phase3H3H4FiniteCandidateAssemblyError(f"artifact path is symlink: {path}")
    if path.exists():
        if not path.is_file() or path.read_bytes() != encoded:
            raise Phase3H3H4FiniteCandidateAssemblyError(f"create-once conflict at {path}")
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.parent.is_symlink():
        raise Phase3H3H4FiniteCandidateAssemblyError(
            f"artifact parent is symlink: {path.parent}"
        )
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
            return True
        except FileExistsError:
            if path.is_symlink() or not path.is_file() or path.read_bytes() != encoded:
                raise Phase3H3H4FiniteCandidateAssemblyError(
                    f"create-once conflict at {path}"
                )
            return False
    finally:
        temporary.unlink(missing_ok=True)


def _artifact_path(root: Path, artifact: Mapping[str, Any]) -> Path:
    return root / str(artifact["artifact_type"]) / f"{artifact['content_hash']}.json"


def _formal_inventory(root: Path) -> tuple[str, ...]:
    if not root.exists():
        return ()
    if root.is_symlink() or not root.is_dir():
        raise Phase3H3H4FiniteCandidateAssemblyError("formal root is not a real directory")
    allowed = {
        CONTRACT_TYPE,
        INPUT_TYPE,
        LAURENT_TYPE,
        SCALAR_TYPE,
        P5_TYPE,
        PREDICTION_TYPE,
        READY_TYPE,
        BUNDLE_MANIFEST_TYPE,
        CLEAN_TYPE,
    }
    files = []
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise Phase3H3H4FiniteCandidateAssemblyError("formal tree contains symlink")
        relative = path.relative_to(root)
        if path.is_dir():
            if len(relative.parts) != 1 or path.name not in allowed:
                raise Phase3H3H4FiniteCandidateAssemblyError(
                    f"unexpected formal directory: {relative.as_posix()}"
                )
        elif path.is_file():
            files.append(relative.as_posix())
        else:
            raise Phase3H3H4FiniteCandidateAssemblyError("unexpected formal tree entry")
    return tuple(files)


def _expected_paths(
    root: Path, build: Sequence[Mapping[str, Any]], manifest: Mapping[str, Any], clean: Mapping[str, Any] | None = None
) -> list[Path]:
    paths = [_artifact_path(root, artifact) for artifact in build]
    paths.append(_artifact_path(root, manifest))
    if clean is not None:
        paths.append(_artifact_path(root, clean))
    return paths


def _validate_prefix(root: Path, paths: Sequence[Path], required: int | None = None) -> int:
    expected = [path.relative_to(root).as_posix() for path in paths]
    inventory = _formal_inventory(root)
    unexpected = sorted(set(inventory) - set(expected))
    if unexpected:
        raise Phase3H3H4FiniteCandidateAssemblyError(
            f"formal inventory has unexpected files: {unexpected}"
        )
    present = [relative in inventory for relative in expected]
    prefix = 0
    while prefix < len(present) and present[prefix]:
        prefix += 1
    if any(present[prefix:]):
        raise Phase3H3H4FiniteCandidateAssemblyError("formal root is not a prefix")
    if required is not None and prefix != required:
        raise Phase3H3H4FiniteCandidateAssemblyError("formal prefix length changed")
    return prefix


def _tree_snapshot(root: Path) -> tuple[tuple[Any, ...], ...]:
    if not root.exists():
        return ()
    _formal_inventory(root)
    rows = []
    for path in sorted(root.rglob("*")):
        stat = path.stat()
        relative = path.relative_to(root).as_posix()
        if path.is_dir():
            rows.append(("dir", relative, stat.st_mode, stat.st_mtime_ns))
        else:
            rows.append(
                (
                    "file",
                    relative,
                    stat.st_mode,
                    stat.st_size,
                    stat.st_mtime_ns,
                    _sha256_file(path),
                )
            )
    return tuple(rows)


def _registered_build_roots(
    spec: Mapping[str, Any], build: Sequence[Mapping[str, Any]], manifest: Mapping[str, Any], *, required: bool
) -> None:
    registry = spec["formal_promotion_registry"]
    roots = {
        "contract_sha256": build[0]["content_hash"],
        "input_evidence_sha256": build[1]["content_hash"],
        "laurent_capture_sha256": build[2]["content_hash"],
        "scalar_capture_sha256": build[3]["content_hash"],
        "P5_composition_sha256": build[4]["content_hash"],
        "ordered_prediction_chunks_sha256": canonical_json_hash(
            [artifact["content_hash"] for artifact in build[5 : 5 + PREDICTION_COUNT]]
        ),
        "ready_sha256": build[-1]["content_hash"],
        "manifest_sha256": manifest["content_hash"],
    }
    for key, actual in roots.items():
        expected = registry[key]
        if expected in {"DRAFT_PENDING_BUILD", "DRAFT_PENDING_REPLAY"} and not required:
            continue
        if _require_hash(expected, key) != actual:
            raise Phase3H3H4FiniteCandidateAssemblyError(
                f"registered formal root changed: {key}"
            )


def _write_formal_build(
    spec: Mapping[str, Any], build: Sequence[Mapping[str, Any]], manifest: Mapping[str, Any], root: Path
) -> dict[str, Any]:
    if spec["formal_promotion_registry"]["formal_build_authorized"] is not True:
        raise Phase3H3H4FiniteCandidateAssemblyError("formal build is not authorized")
    _registered_build_roots(spec, build, manifest, required=False)
    resolved = root.resolve(strict=False)
    paths = _expected_paths(resolved, build, manifest)
    before = _tree_snapshot(resolved)
    prefix = _validate_prefix(resolved, paths)
    created = []
    objects = [*build, manifest]
    for index in range(prefix, len(objects)):
        created.append(
            _atomic_create_once(paths[index], _artifact_bytes(objects[index]))
        )
        _validate_prefix(resolved, paths, required=index + 1)
    manifest_path = paths[-1]
    verify_bundle_manifest(manifest_path, bundle_root=resolved)
    return {
        "ok": True,
        "status": BUILD_STATUS,
        "formal_artifact_count": len(objects),
        "manifest_sha256": manifest["content_hash"],
        "ready_sha256": build[-1]["content_hash"],
        "ordered_prediction_chunks_sha256": canonical_json_hash(
            [artifact["content_hash"] for artifact in build[5 : 5 + PREDICTION_COUNT]]
        ),
        "root_last_order_verified": True,
        "formal_CAS_written": any(created),
        "idempotent_zero_write": before == _tree_snapshot(resolved),
    }


def promote_phase3_h3_h4_finite_candidate_assembly(
    spec_path: Path = DEFAULT_SPEC_PATH,
    *,
    artifact_root: Path = DEFAULT_ARTIFACT_ROOT,
    formal_write_authorized: bool = False,
    source_workers: int | None = None,
    reader_workers: int | None = None,
    scalar_workers: int | None = None,
    cache_entries: int | None = None,
) -> dict[str, Any]:
    if formal_write_authorized is not True:
        raise Phase3H3H4FiniteCandidateAssemblyError(
            "formal build requires explicit write authorization"
        )
    spec, _raw, scientific = load_spec(spec_path)
    run = run_phase3_h3_h4_finite_candidate_assembly_no_store(
        spec_path,
        source_workers=source_workers,
        reader_workers=reader_workers,
        scalar_workers=scalar_workers,
        cache_entries=cache_entries,
    )
    build, manifest = build_formal_artifacts(spec, scientific, _science_from_run(run))
    return _write_formal_build(spec, build, manifest, artifact_root)


def _reopen_build(
    root: Path,
    build: Sequence[Mapping[str, Any]],
    manifest: Mapping[str, Any],
    *,
    registered_clean: str | None,
) -> None:
    expected = {_artifact_path(root, artifact).relative_to(root).as_posix() for artifact in build}
    expected.add(_artifact_path(root, manifest).relative_to(root).as_posix())
    if registered_clean is not None:
        expected.add((Path(CLEAN_TYPE) / f"{registered_clean}.json").as_posix())
    if set(_formal_inventory(root)) != expected:
        raise Phase3H3H4FiniteCandidateAssemblyError("formal build inventory changed")
    for artifact in (*build, manifest):
        stored = read_artifact(
            _artifact_path(root, artifact), expected_content_hash=artifact["content_hash"]
        )
        if canonical_json_bytes(stored) != canonical_json_bytes(dict(artifact)):
            raise Phase3H3H4FiniteCandidateAssemblyError("stored build is not byte-identical")
    verify_bundle_manifest(_artifact_path(root, manifest), bundle_root=root)


def _make_clean(
    scientific: str, build: Sequence[Mapping[str, Any]], manifest: Mapping[str, Any]
) -> dict[str, Any]:
    return make_artifact(
        artifact_type=CLEAN_TYPE,
        spec_hash=scientific,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": REGISTERED_STATUS,
            "manifest_sha256": manifest["content_hash"],
            "ready_sha256": build[-1]["content_hash"],
            "ordered_prediction_chunks_sha256": canonical_json_hash(
                [artifact["content_hash"] for artifact in build[5 : 5 + PREDICTION_COUNT]]
            ),
            "fresh_live_Laurent_scalar_and_P5_replays_complete": True,
            "all_build_objects_rebuilt_byte_identical": True,
            "formal_CAS_root_written_last": True,
            "residue_gate_executed": False,
            "spurious_pole_cancellation_verified": False,
            "post_freeze_target_read_authorized": False,
            "external_target_read": False,
            "H3_H4_amplitude_finite_gate": False,
        },
        upstream_hashes=[manifest["content_hash"]],
    )


def replay_and_promote_phase3_h3_h4_finite_candidate_assembly(
    manifest_sha256: str,
    spec_path: Path = DEFAULT_SPEC_PATH,
    *,
    artifact_root: Path = DEFAULT_ARTIFACT_ROOT,
    formal_write_authorized: bool = False,
    source_workers: int | None = None,
    reader_workers: int | None = None,
    scalar_workers: int | None = None,
    cache_entries: int | None = None,
) -> dict[str, Any]:
    if formal_write_authorized is not True:
        raise Phase3H3H4FiniteCandidateAssemblyError(
            "formal replay requires explicit write authorization"
        )
    manifest_sha256 = _require_hash(manifest_sha256, "manifest")
    spec, _raw, scientific = load_spec(spec_path)
    registry = spec["formal_promotion_registry"]
    if (
        registry["formal_replay_authorized"] is not True
        or registry["manifest_sha256"] != manifest_sha256
    ):
        raise Phase3H3H4FiniteCandidateAssemblyError("formal replay root not authorized")
    root = artifact_root.resolve(strict=True)
    before = _tree_snapshot(root)
    run = run_phase3_h3_h4_finite_candidate_assembly_no_store(
        spec_path,
        source_workers=source_workers,
        reader_workers=reader_workers,
        scalar_workers=scalar_workers,
        cache_entries=cache_entries,
    )
    build, manifest = build_formal_artifacts(spec, scientific, _science_from_run(run))
    _registered_build_roots(spec, build, manifest, required=True)
    registered_clean = registry["clean_replay_sha256"]
    clean_registered = registered_clean not in {"DRAFT_PENDING_REPLAY", "DRAFT_PENDING_BUILD"}
    _reopen_build(
        root,
        build,
        manifest,
        registered_clean=registered_clean if clean_registered else None,
    )
    if before != _tree_snapshot(root):
        raise Phase3H3H4FiniteCandidateAssemblyError(
            "fresh replay changed formal tree before clean append"
        )
    clean = _make_clean(scientific, build, manifest)
    full_paths = _expected_paths(root, build, manifest, clean)
    if clean_registered:
        if _require_hash(registered_clean, "clean replay") != clean["content_hash"]:
            raise Phase3H3H4FiniteCandidateAssemblyError("registered clean root changed")
        _validate_prefix(root, full_paths, required=len(full_paths))
        stored = read_artifact(
            _artifact_path(root, clean), expected_content_hash=clean["content_hash"]
        )
        if canonical_json_bytes(stored) != canonical_json_bytes(clean):
            raise Phase3H3H4FiniteCandidateAssemblyError("stored clean replay changed")
        if before != _tree_snapshot(root):
            raise Phase3H3H4FiniteCandidateAssemblyError("registered replay was not zero-write")
        wrote = False
    else:
        _validate_prefix(root, full_paths, required=len(full_paths) - 1)
        wrote = _atomic_create_once(_artifact_path(root, clean), _artifact_bytes(clean))
        _validate_prefix(root, full_paths, required=len(full_paths))
    return {
        "ok": True,
        "status": REGISTERED_STATUS,
        "manifest_sha256": manifest["content_hash"],
        "ready_sha256": build[-1]["content_hash"],
        "clean_replay_sha256": clean["content_hash"],
        "prediction_count": PREDICTION_COUNT,
        "root_last_order_verified": True,
        "registered_replay_zero_write": clean_registered,
        "formal_CAS_written": wrote,
        "residue_gate_executed": False,
        "spurious_pole_cancellation_verified": False,
        "post_freeze_target_read_authorized": False,
        "external_target_read": False,
        "H3_H4_amplitude_finite_gate": False,
    }


def inspect_readiness_v2(spec_path: Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    spec, raw, scientific = load_spec(spec_path)
    _source_audit(spec, require_registered=False)
    registry = spec["formal_promotion_registry"]
    return {
        "ok": True,
        "stage_id": STAGE_ID,
        "status": spec["status"],
        "stage_spec_raw_sha256": raw,
        "stage_spec_scientific_sha256": scientific,
        "registered_adapter_522_reader_ready": True,
        "registered_affine_FDH_HV_MI_ready": True,
        "registered_Laurent_ready": True,
        "full_complex_scalar_inventory_ready": True,
        "registered_P5_endpoint_omission_ready": True,
        "endpoint_finite_assembly_implemented": True,
        "formal_build_authorized": registry["formal_build_authorized"],
        "formal_replay_authorized": registry["formal_replay_authorized"],
        "registered_formal_assembly": spec["claim_boundary"][
            "registered_formal_assembly"
        ],
        "residue_gate_executed": False,
        "spurious_pole_cancellation_verified": False,
        "post_freeze_target_read_authorized": False,
        "external_target_read": False,
        "H3_H4_amplitude_finite_gate": False,
        "v1_readiness_is_historical_only": True,
    }


__all__ = [
    "BUILD_STATUS",
    "CLEAN_TYPE",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_SPEC_PATH",
    "DRAFT_STATUS",
    "MASTER_ORDER",
    "PREDICTION_COUNT",
    "PROOF_STATUS",
    "Phase3H3H4FiniteCandidateAssemblyError",
    "REGISTERED_STATUS",
    "assemble_profile_scheme_prediction",
    "build_formal_artifacts",
    "build_science_from_evidence",
    "capture_registered_laurent_projections",
    "inspect_readiness_v2",
    "load_spec",
    "promote_phase3_h3_h4_finite_candidate_assembly",
    "replay_and_promote_phase3_h3_h4_finite_candidate_assembly",
    "run_phase3_h3_h4_finite_candidate_assembly_no_store",
]
