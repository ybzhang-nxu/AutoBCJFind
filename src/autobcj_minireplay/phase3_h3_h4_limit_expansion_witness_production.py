"""Produce exact H3/H4 factorization limit-expansion sidecars.

The downstream limit-input stage deliberately publishes its forty dedicated
tau-chart definitions before any exact function is available.  This producer
pins that public definition root and, once the registered H3/H4 full-function
artifacts exist, derives the two ``Phase3ExactHelicityFunctionLimitExpansion``
sidecars consumed by that stage.

No coefficient is inferred from a content hash.  A registered exact-function
artifact must have exactly one content-addressed
``Phase3ExactHelicityFunctionLimitTermTable`` in its upstream closure.  That
table contains canonical Q(i)[tau] asymptotic terms and logarithmic letters;
this module performs the epsilon-first/tau-second extraction and proves
letter nonvanishing over ``0 <= tau <= 1`` using exact Bernstein
coefficients.  Target, known-answer, superseded, finite-field-log, and
ordinary-reducer endpoint paths are rejected.
"""

from __future__ import annotations

import ast
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
import multiprocessing
import os
from pathlib import Path
import sys
from typing import Any, Callable, Mapping, Sequence

import yaml

from . import phase3_adjacent_factorization_hard_gate_production as adjacent_gate
from . import phase3_factorization_limit_input_family_production as limit_inputs
from .artifact_dag import (
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    read_artifact,
)


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = (
    ROOT / "specs/phase3_h3_h4_limit_expansion_witness_production_5pt.yaml"
)
DEFAULT_ARTIFACT_ROOT = (
    ROOT / "artifacts/phase3-h3-h4-limit-expansion-witness-production"
)

STAGE_ID = "5pt-phase3-h3-h4-limit-expansion-witness-production-v1"
BLOCKED_STATUS = "BLOCKED_ON_H3_H4_FULL_FUNCTIONAL_EXACT_FUNCTION_ROOTS"
BUILD_STATUS = "PHASE3_H3_H4_LIMIT_EXPANSION_WITNESS_BUILD_AUTHORIZED"
REGISTERED_STATUS = "PHASE3_H3_H4_LIMIT_EXPANSION_WITNESS_REGISTERED"
NO_STORE_STATUS = "PHASE3_H3_H4_LIMIT_EXPANSION_WITNESS_NO_STORE_VERIFIED"

EXACT_FUNCTION_TYPE = adjacent_gate.EXACT_FUNCTION_TYPE
TERM_TABLE_TYPE = "Phase3ExactHelicityFunctionLimitTermTable"
LIMIT_EXPANSION_TYPE = limit_inputs.LIMIT_EXPANSION_TYPE
CONTRACT_TYPE = "Phase3H3H4LimitExpansionWitnessContract"
READY_TYPE = "Phase3H3H4LimitExpansionWitnessReady"
MANIFEST_TYPE = "Phase3H3H4LimitExpansionWitnessManifest"
CLEAN_TYPE = "Phase3H3H4LimitExpansionWitnessCleanReplay"

FUNCTION_IDS = ("H3", "H4")
FUNCTION_ORDINALS = (2, 3)
EPSILON_ORDERS = (-2, -1, 0)
SCHEME_PROFILES = ("FDH", "HV")
REQUEST_COUNT_PER_FUNCTION = 20
TOTAL_REQUEST_COUNT = 40
GIB = 1 << 30

FORBIDDEN_IMPORTS = (
    "autobcj_minireplay.bdk_adjacent_mhv_target",
    "autobcj_minireplay.bdk_nonadjacent_mhv_target",
    "autobcj_minireplay.phase3_h1_h2_bdk_chart_target",
    "autobcj_minireplay.mhv_universal_pole_target",
    "autobcj_minireplay.all_plus_benchmark",
)
FORBIDDEN_PATH_TOKENS = (
    "superseded",
    "known-answer",
    "known_answer",
    "benchmark",
    "target-root",
    "target_root",
)


class Phase3H3H4LimitExpansionWitnessError(RuntimeError):
    """A source, exact-function, limit, resource, or formal invariant failed."""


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
            raise Phase3H3H4LimitExpansionWitnessError(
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
        raise Phase3H3H4LimitExpansionWitnessError(
            f"cannot read StageSpec {path}: {exc}"
        ) from exc
    if not isinstance(value, dict):
        raise Phase3H3H4LimitExpansionWitnessError("StageSpec must be a mapping")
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
        raise Phase3H3H4LimitExpansionWitnessError(f"invalid {label} hash")
    return value


def _exact_keys(value: Any, expected: Sequence[str], label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or set(value) != set(expected):
        raise Phase3H3H4LimitExpansionWitnessError(f"{label} keys changed")
    return value


def _resolve_path(value: Any) -> Path:
    path = Path(str(value))
    return path if path.is_absolute() else ROOT / path


def _reject_path(path: Path, label: str) -> None:
    lowered = path.as_posix().lower()
    if any(token in lowered for token in FORBIDDEN_PATH_TOKENS):
        raise Phase3H3H4LimitExpansionWitnessError(
            f"forbidden {label} provenance path: {path}"
        )


def _audit_imports(path: Path) -> None:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, SyntaxError) as exc:
        raise Phase3H3H4LimitExpansionWitnessError(
            f"cannot audit imports in {path}"
        ) from exc
    imports: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if module:
                imports.add(module)
            imports.update(f"{module}.{alias.name}".strip(".") for alias in node.names)
    for forbidden in FORBIDDEN_IMPORTS:
        suffix = forbidden.rsplit(".", 1)[-1]
        if any(
            name == forbidden
            or name.startswith(forbidden + ".")
            or name == suffix
            or name.endswith("." + suffix)
            for name in imports
        ):
            raise Phase3H3H4LimitExpansionWitnessError(
                f"forbidden target import: {forbidden}"
            )


def _scientific_spec_view(spec: Mapping[str, Any]) -> dict[str, Any]:
    view = deepcopy(dict(spec))
    view["status"] = "REGISTRATION_STATE_NORMALIZED"
    for key in tuple(view["source_pins"]):
        if key.endswith("_sha256"):
            view["source_pins"][key] = "SOURCE_PIN_NORMALIZED"
    view["execution"]["worker_count"] = 0
    registry = view["formal_promotion_registry"]
    registry.update(
        {
            "promotion_authorized": False,
            "formal_replay_authorized": False,
            "contract_sha256": "REGISTRATION_NORMALIZED",
            "ordered_limit_expansion_sha256s": [
                "REGISTRATION_NORMALIZED",
                "REGISTRATION_NORMALIZED",
            ],
            "ready_sha256": "REGISTRATION_NORMALIZED",
            "manifest_sha256": "REGISTRATION_NORMALIZED",
            "clean_replay_sha256": "REGISTRATION_NORMALIZED",
        }
    )
    claim = view["claim_boundary"]
    claim.update(
        {
            "status": "REGISTRATION_STATE_NORMALIZED",
            "exact_function_root_count_ready": 0,
            "limit_expansion_sidecar_count": 0,
            "exact_extraction_count": 0,
            "exact_branch_witness_count": 0,
            "registered_formal_production": False,
            "persistent_artifact_count": 0,
        }
    )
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
            "public_chart_contract",
            "future_input_registry",
            "exact_limit_contract",
            "execution",
            "formal_artifact_contract",
            "formal_promotion_registry",
            "claim_boundary",
        ),
        "top-level limit witness StageSpec",
    )
    status = spec["status"]
    if (
        spec["schema_version"] != 1
        or spec["stage_id"] != STAGE_ID
        or status not in {BLOCKED_STATUS, BUILD_STATUS, REGISTERED_STATUS}
        or spec["scope"]
        != "H3_H4_exact_function_to_factorization_limit_expansion_sidecars"
    ):
        raise Phase3H3H4LimitExpansionWitnessError("stage identity changed")

    pins = spec["source_pins"]
    if not isinstance(pins, Mapping):
        raise Phase3H3H4LimitExpansionWitnessError("source pins must be a mapping")
    for path_key in sorted(key for key in pins if key.endswith("_path")):
        hash_key = path_key.removesuffix("_path") + "_sha256"
        if hash_key not in pins:
            raise Phase3H3H4LimitExpansionWitnessError(
                f"missing source hash for {path_key}"
            )
        path = _resolve_path(pins[path_key]).resolve(strict=True)
        expected = pins[hash_key]
        if expected != "DRAFT" and _sha256_file(path) != _require_hash(expected, hash_key):
            raise Phase3H3H4LimitExpansionWitnessError(
                f"source pin changed: {path_key}"
            )
    if any(
        key.endswith("_sha256") and key.removesuffix("_sha256") + "_path" not in pins
        for key in pins
    ):
        raise Phase3H3H4LimitExpansionWitnessError("orphan source hash pin")

    chart = _exact_keys(
        spec["public_chart_contract"],
        (
            "producer_stage_id",
            "producer_spec_path",
            "ordered_chart_definitions_sha256",
            "ordered_limit_chart_sha256s_sha256",
            "chart_definition_count",
            "H3_chart_count",
            "H4_chart_count",
            "physical_path_certificate_sha256",
            "physical_gate_composition_sha256",
            "target_artifact_read",
        ),
        "public chart contract",
    )
    for key in (
        "ordered_chart_definitions_sha256",
        "ordered_limit_chart_sha256s_sha256",
        "physical_path_certificate_sha256",
        "physical_gate_composition_sha256",
    ):
        _require_hash(chart[key], key)
    if (
        chart["producer_stage_id"] != limit_inputs.STAGE_ID
        or chart["producer_spec_path"]
        != "specs/phase3_factorization_limit_input_family_production_5pt.yaml"
        or chart["chart_definition_count"] != TOTAL_REQUEST_COUNT
        or chart["H3_chart_count"] != REQUEST_COUNT_PER_FUNCTION
        or chart["H4_chart_count"] != REQUEST_COUNT_PER_FUNCTION
        or chart["target_artifact_read"] is not False
    ):
        raise Phase3H3H4LimitExpansionWitnessError("public chart contract changed")

    inputs = _exact_keys(
        spec["future_input_registry"],
        ("exact_function_roots",),
        "future input registry",
    )
    rows = inputs["exact_function_roots"]
    if not isinstance(rows, list) or len(rows) != 2:
        raise Phase3H3H4LimitExpansionWitnessError("exact function registry changed")
    for index, (row, function_id, ordinal) in enumerate(
        zip(rows, FUNCTION_IDS, FUNCTION_ORDINALS, strict=True)
    ):
        _exact_keys(
            row,
            (
                "function_ordinal",
                "function_id",
                "ready",
                "artifact_path",
                "artifact_sha256",
                "artifact_type",
            ),
            f"exact function {index}",
        )
        if (
            row["function_ordinal"] != ordinal
            or row["function_id"] != function_id
            or row["artifact_type"] != EXACT_FUNCTION_TYPE
            or not isinstance(row["ready"], bool)
        ):
            raise Phase3H3H4LimitExpansionWitnessError("exact function order changed")
        if row["ready"]:
            _require_hash(row["artifact_sha256"], f"{function_id} function")
            _reject_path(_resolve_path(row["artifact_path"]), f"{function_id} function")

    contract = _exact_keys(
        spec["exact_limit_contract"],
        (
            "term_table_artifact_type",
            "term_table_in_exact_function_upstream_closure",
            "request_count_per_function",
            "total_request_count",
            "epsilon_orders",
            "scheme_profiles",
            "epsilon_then_limit_operation_order",
            "tau_domain",
            "tau_direction",
            "log_coordinate",
            "feynman_prescription",
            "coefficient_field",
            "dedicated_limit_atom_components",
            "ordinary_reducer_singular_substitution_forbidden",
            "finite_field_log_comparison_forbidden",
            "target_read_forbidden",
            "known_answer_read_forbidden",
            "superseded_root_read_forbidden",
        ),
        "exact limit contract",
    )
    if (
        contract["term_table_artifact_type"] != TERM_TABLE_TYPE
        or contract["term_table_in_exact_function_upstream_closure"] is not True
        or contract["request_count_per_function"] != REQUEST_COUNT_PER_FUNCTION
        or contract["total_request_count"] != TOTAL_REQUEST_COUNT
        or contract["epsilon_orders"] != list(EPSILON_ORDERS)
        or contract["scheme_profiles"] != list(SCHEME_PROFILES)
        or contract["epsilon_then_limit_operation_order"]
        != "expand_epsilon_first_then_tau_to_zero_plus"
        or contract["tau_domain"] != "closed_unit_interval_with_limit_from_positive_side"
        or contract["tau_direction"] != "positive_real"
        or contract["log_coordinate"] != "principal_Log_tau"
        or contract["feynman_prescription"] != "+i0"
        or contract["coefficient_field"] != "Q(i)"
        or contract["dedicated_limit_atom_components"] != ["one", "i"]
        or any(
            contract[key] is not True
            for key in (
                "ordinary_reducer_singular_substitution_forbidden",
                "finite_field_log_comparison_forbidden",
                "target_read_forbidden",
                "known_answer_read_forbidden",
                "superseded_root_read_forbidden",
            )
        )
    ):
        raise Phase3H3H4LimitExpansionWitnessError("exact limit contract changed")

    execution = _exact_keys(
        spec["execution"],
        (
            "worker_count",
            "minimum_MemAvailable_bytes",
            "maximum_SwapUsed_bytes",
            "conflicting_command_tokens",
            "fork_copy_on_write",
        ),
        "execution contract",
    )
    if (
        not isinstance(execution["worker_count"], int)
        or not 1 <= execution["worker_count"] <= 2
        or not isinstance(execution["minimum_MemAvailable_bytes"], int)
        or execution["minimum_MemAvailable_bytes"] < 4 * GIB
        or not isinstance(execution["maximum_SwapUsed_bytes"], int)
        or execution["maximum_SwapUsed_bytes"] < 0
        or not isinstance(execution["conflicting_command_tokens"], list)
        or not execution["conflicting_command_tokens"]
        or execution["fork_copy_on_write"] is not True
    ):
        raise Phase3H3H4LimitExpansionWitnessError("execution contract changed")

    formal = _exact_keys(
        spec["formal_artifact_contract"],
        (
            "artifact_root",
            "science_object_count",
            "build_object_count",
            "registered_object_count",
            "content_addressed_create_once",
            "manifest_written_last",
            "clean_replay_separate_fresh_run_last",
            "registered_public_replay_zero_write",
            "recursive_inventory_exact",
        ),
        "formal artifact contract",
    )
    if (
        formal["artifact_root"]
        != "artifacts/phase3-h3-h4-limit-expansion-witness-production"
        or formal["science_object_count"] != 4
        or formal["build_object_count"] != 5
        or formal["registered_object_count"] != 6
        or any(
            formal[key] is not True
            for key in (
                "content_addressed_create_once",
                "manifest_written_last",
                "clean_replay_separate_fresh_run_last",
                "registered_public_replay_zero_write",
                "recursive_inventory_exact",
            )
        )
    ):
        raise Phase3H3H4LimitExpansionWitnessError("formal contract changed")

    registry = _exact_keys(
        spec["formal_promotion_registry"],
        (
            "promotion_authorized",
            "formal_replay_authorized",
            "contract_sha256",
            "ordered_limit_expansion_sha256s",
            "ready_sha256",
            "manifest_sha256",
            "clean_replay_sha256",
        ),
        "formal promotion registry",
    )
    if (
        not isinstance(registry["promotion_authorized"], bool)
        or not isinstance(registry["formal_replay_authorized"], bool)
        or not isinstance(registry["ordered_limit_expansion_sha256s"], list)
        or len(registry["ordered_limit_expansion_sha256s"]) != 2
    ):
        raise Phase3H3H4LimitExpansionWitnessError("formal registry changed")

    claim = _exact_keys(
        spec["claim_boundary"],
        (
            "status",
            "public_chart_definitions_directly_pinned",
            "public_chart_definition_count",
            "exact_function_root_count_ready",
            "limit_expansion_sidecar_count",
            "exact_extraction_count",
            "exact_branch_witness_count",
            "dedicated_atom_whitelist_enforced",
            "epsilon_expanded_before_tau_limit",
            "exact_Q_i_log_letter_nonvanishing_proved",
            "physical_plus_i0_branch_transport_proved",
            "ordinary_reducer_singular_substitution_used",
            "finite_field_log_comparison_used",
            "target_artifact_read",
            "known_answer_read",
            "superseded_root_read",
            "registered_formal_production",
            "factorization_theorem_claimed",
            "scientific_full_numerator_certificate",
            "persistent_artifact_count",
        ),
        "claim boundary",
    )
    ready_count = sum(bool(row["ready"]) for row in rows)
    if (
        claim["status"] != status
        or claim["public_chart_definitions_directly_pinned"] is not True
        or claim["public_chart_definition_count"] != TOTAL_REQUEST_COUNT
        or claim["exact_function_root_count_ready"] != ready_count
        or any(
            claim[key] is not False
            for key in (
                "ordinary_reducer_singular_substitution_used",
                "finite_field_log_comparison_used",
                "target_artifact_read",
                "known_answer_read",
                "superseded_root_read",
                "factorization_theorem_claimed",
                "scientific_full_numerator_certificate",
            )
        )
    ):
        raise Phase3H3H4LimitExpansionWitnessError("claim boundary changed")
    ready = ready_count == 2
    if status == BLOCKED_STATUS:
        if (
            ready
            or registry["promotion_authorized"]
            or registry["formal_replay_authorized"]
            or claim["limit_expansion_sidecar_count"] != 0
            or claim["exact_extraction_count"] != 0
            or claim["exact_branch_witness_count"] != 0
            or claim["registered_formal_production"]
            or claim["persistent_artifact_count"] != 0
        ):
            raise Phase3H3H4LimitExpansionWitnessError("blocked claim overreaches")
    elif status == BUILD_STATUS:
        if (
            not ready
            or registry["promotion_authorized"] is not True
            or registry["formal_replay_authorized"]
            or claim["limit_expansion_sidecar_count"] != 2
            or claim["exact_extraction_count"] != 40
            or claim["exact_branch_witness_count"] != 40
            or claim["registered_formal_production"]
            or claim["persistent_artifact_count"] != 0
        ):
            raise Phase3H3H4LimitExpansionWitnessError("build claim incomplete")
    else:
        if (
            not ready
            or registry["promotion_authorized"] is not True
            or registry["formal_replay_authorized"] is not True
            or claim["limit_expansion_sidecar_count"] != 2
            or claim["exact_extraction_count"] != 40
            or claim["exact_branch_witness_count"] != 40
            or claim["registered_formal_production"] is not True
            or claim["persistent_artifact_count"] != 6
        ):
            raise Phase3H3H4LimitExpansionWitnessError("registered claim incomplete")
        for key in ("contract_sha256", "ready_sha256", "manifest_sha256"):
            _require_hash(registry[key], key)
        for value in registry["ordered_limit_expansion_sha256s"]:
            _require_hash(value, "limit expansion")
        if registry["clean_replay_sha256"] != "DRAFT_PENDING_REPLAY":
            _require_hash(registry["clean_replay_sha256"], "clean replay")
    if status != BLOCKED_STATUS and any(
        claim[key] is not True
        for key in (
            "dedicated_atom_whitelist_enforced",
            "epsilon_expanded_before_tau_limit",
            "exact_Q_i_log_letter_nonvanishing_proved",
            "physical_plus_i0_branch_transport_proved",
        )
    ):
        raise Phase3H3H4LimitExpansionWitnessError("complete scientific claim missing")


def load_spec(spec_path: Path = DEFAULT_SPEC_PATH) -> tuple[dict[str, Any], str, str]:
    spec = _load_yaml_unique(spec_path)
    _validate_spec(spec)
    return spec, _sha256_file(spec_path), canonical_json_hash(_scientific_spec_view(spec))


def _source_audit(spec: Mapping[str, Any]) -> list[dict[str, str]]:
    records = []
    for path_key in sorted(key for key in spec["source_pins"] if key.endswith("_path")):
        path = _resolve_path(spec["source_pins"][path_key]).resolve(strict=True)
        if path.suffix == ".py":
            _audit_imports(path)
        records.append(
            {
                "path_id": path_key.removesuffix("_path"),
                "path": path.relative_to(ROOT).as_posix()
                if path.is_relative_to(ROOT)
                else str(path),
                "raw_sha256": _sha256_file(path),
            }
        )
    return records


def _public_charts(spec: Mapping[str, Any]) -> tuple[list[dict[str, Any]], dict[str, str]]:
    chart_spec = _resolve_path(spec["public_chart_contract"]["producer_spec_path"])
    before = _sha256_file(chart_spec)
    run = limit_inputs.run_phase3_factorization_limit_inputs_no_store(chart_spec)
    after = _sha256_file(chart_spec)
    charts = run.get("ordered_chart_definitions")
    contract = spec["public_chart_contract"]
    if before != after:
        raise Phase3H3H4LimitExpansionWitnessError("public chart StageSpec changed")
    if (
        not isinstance(charts, list)
        or len(charts) != TOTAL_REQUEST_COUNT
        or canonical_json_hash(charts) != contract["ordered_chart_definitions_sha256"]
        or canonical_json_hash([row.get("limit_chart_sha256") for row in charts])
        != contract["ordered_limit_chart_sha256s_sha256"]
        or run.get("target_artifact_read") is not False
    ):
        raise Phase3H3H4LimitExpansionWitnessError("public chart definitions changed")
    expected = adjacent_gate._expected_requests()
    if [row.get("request_id") for row in charts] != [row["request_id"] for row in expected]:
        raise Phase3H3H4LimitExpansionWitnessError("public chart order changed")
    counts = {
        function_id: sum(row["source_function_id"] == function_id for row in expected)
        for function_id in FUNCTION_IDS
    }
    if counts != {"H3": 20, "H4": 20}:
        raise Phase3H3H4LimitExpansionWitnessError("public H3/H4 chart coverage changed")
    upstream = run["upstream_roots"]
    physical = {
        "physical_path_certificate_sha256": upstream[
            "physical_path_certificate_sha256"
        ],
        "physical_gate_composition_sha256": upstream[
            "physical_gate_composition_sha256"
        ],
    }
    if any(physical[key] != contract[key] for key in physical):
        raise Phase3H3H4LimitExpansionWitnessError("physical chart lineage changed")
    return [dict(row) for row in charts], physical


@dataclass(frozen=True)
class ResourceSnapshot:
    mem_available_bytes: int
    swap_used_bytes: int
    conflicting_commands: tuple[str, ...]


def _live_resource_snapshot(tokens: Sequence[str]) -> ResourceSnapshot:
    values: dict[str, int] = {}
    for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
        key, raw = line.split(":", 1)
        if key in {"MemAvailable", "SwapTotal", "SwapFree"}:
            values[key] = int(raw.strip().split()[0]) * 1024
    conflicts: list[str] = []
    own = {os.getpid(), os.getppid()}
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit() or int(entry.name) in own:
            continue
        try:
            command = (entry / "cmdline").read_bytes().replace(b"\0", b" ").decode(
                "utf-8", "replace"
            )
        except (OSError, UnicodeError):
            continue
        if command and any(token in command for token in tokens):
            conflicts.append(f"{entry.name}:{command[:240]}")
    return ResourceSnapshot(
        mem_available_bytes=values["MemAvailable"],
        swap_used_bytes=values["SwapTotal"] - values["SwapFree"],
        conflicting_commands=tuple(sorted(conflicts)),
    )


def production_resource_gate(
    spec: Mapping[str, Any],
    probe: Callable[[Sequence[str]], ResourceSnapshot] | None = None,
) -> dict[str, Any]:
    execution = spec["execution"]
    snapshot = (probe or _live_resource_snapshot)(execution["conflicting_command_tokens"])
    if snapshot.mem_available_bytes < execution["minimum_MemAvailable_bytes"]:
        raise Phase3H3H4LimitExpansionWitnessError("insufficient MemAvailable")
    if snapshot.swap_used_bytes > execution["maximum_SwapUsed_bytes"]:
        raise Phase3H3H4LimitExpansionWitnessError("swap-use ceiling exceeded")
    if snapshot.conflicting_commands:
        raise Phase3H3H4LimitExpansionWitnessError(
            "conflicting heavy command is active: " + snapshot.conflicting_commands[0]
        )
    return {
        "mem_available_bytes": snapshot.mem_available_bytes,
        "swap_used_bytes": snapshot.swap_used_bytes,
        "conflicting_command_count": 0,
    }


def _read_artifact(path_value: Any, digest: str, artifact_type: str, label: str) -> dict[str, Any]:
    path = _resolve_path(path_value).resolve(strict=True)
    _reject_path(path, label)
    try:
        artifact = read_artifact(path, expected_content_hash=_require_hash(digest, label))
    except Exception as exc:
        raise Phase3H3H4LimitExpansionWitnessError(f"cannot read {label}: {exc}") from exc
    if artifact["artifact_type"] != artifact_type:
        raise Phase3H3H4LimitExpansionWitnessError(f"{label} type changed")
    return artifact


def _locate_term_table(function_path: Path, function: Mapping[str, Any]) -> tuple[Path, dict[str, Any]]:
    roots = [function_path.parent, function_path.parent.parent]
    if function_path.parent.name == EXACT_FUNCTION_TYPE:
        roots.insert(0, function_path.parent.parent)
    candidates: list[tuple[Path, dict[str, Any]]] = []
    pending = list(function["upstream_hashes"])
    visited: set[str] = set()
    while pending:
        digest = pending.pop(0)
        if digest in visited:
            continue
        visited.add(digest)
        located: dict[Path, dict[str, Any]] = {}
        for root in roots:
            paths = [root / f"{digest}.json"]
            if root.is_dir():
                paths.extend(root.glob(f"*/{digest}.json"))
            for path in paths:
                if not path.is_file() or path.is_symlink():
                    continue
                try:
                    artifact = read_artifact(path, expected_content_hash=digest)
                except Exception:
                    continue
                located[path.resolve()] = artifact
                if artifact["artifact_type"] == TERM_TABLE_TYPE:
                    candidates.append((path.resolve(), artifact))
        for artifact in located.values():
            pending.extend(
                upstream
                for upstream in artifact["upstream_hashes"]
                if upstream not in visited
            )
    unique = {artifact["content_hash"]: (path, artifact) for path, artifact in candidates}
    if len(unique) != 1:
        raise Phase3H3H4LimitExpansionWitnessError(
            "exact function must bind exactly one limit term table upstream"
        )
    return next(iter(unique.values()))


def _read_exact_functions(spec: Mapping[str, Any]) -> list[dict[str, Any]]:
    output = []
    for row in spec["future_input_registry"]["exact_function_roots"]:
        path = _resolve_path(row["artifact_path"]).resolve(strict=True)
        function = _read_artifact(
            path, row["artifact_sha256"], EXACT_FUNCTION_TYPE, f"{row['function_id']} function"
        )
        payload = _exact_keys(
            function["payload"],
            (
                "schema_version",
                "status",
                "function_ordinal",
                "function_id",
                "canonical_function_basis_sha256",
                "canonical_exact_function_terms_sha256",
                "epsilon_orders",
                "scheme_profiles",
                "exact_full_function",
                "endpoint_samples_only",
                "ordinary_reducer_singular_endpoint_substitution",
                "physical_plus_i0_compatible",
                "external_target_read",
                "benchmark_target_read",
                "known_answer_consumed",
                "superseded_root_consumed",
            ),
            f"{row['function_id']} exact function payload",
        )
        if (
            payload["schema_version"] != 1
            or payload["status"] != "PHASE3_EXACT_HELICITY_FUNCTION_REGISTERED"
            or payload["function_ordinal"] != row["function_ordinal"]
            or payload["function_id"] != row["function_id"]
            or payload["epsilon_orders"] != list(EPSILON_ORDERS)
            or payload["scheme_profiles"] != list(SCHEME_PROFILES)
            or payload["exact_full_function"] is not True
            or payload["endpoint_samples_only"] is not False
            or payload["ordinary_reducer_singular_endpoint_substitution"] is not False
            or payload["physical_plus_i0_compatible"] is not True
            or any(
                payload[key] is not False
                for key in (
                    "external_target_read",
                    "benchmark_target_read",
                    "known_answer_consumed",
                    "superseded_root_consumed",
                )
            )
        ):
            raise Phase3H3H4LimitExpansionWitnessError(
                f"{row['function_id']} exact function contract failed"
            )
        for key in ("canonical_function_basis_sha256", "canonical_exact_function_terms_sha256"):
            _require_hash(payload[key], key)
        table_path, table = _locate_term_table(path, function)
        _reject_path(table_path, f"{row['function_id']} term table")
        output.append(
            {
                "function_id": row["function_id"],
                "function_ordinal": row["function_ordinal"],
                "content_sha256": function["content_hash"],
                "canonical_function_basis_sha256": payload[
                    "canonical_function_basis_sha256"
                ],
                "canonical_exact_function_terms_sha256": payload[
                    "canonical_exact_function_terms_sha256"
                ],
                "term_table_path": str(table_path),
                "term_table": table,
            }
        )
    return output


def _fraction(numerator: Any, denominator: Any, label: str) -> Fraction:
    if (
        not isinstance(numerator, int)
        or isinstance(numerator, bool)
        or not isinstance(denominator, int)
        or isinstance(denominator, bool)
        or denominator <= 0
    ):
        raise Phase3H3H4LimitExpansionWitnessError(f"invalid exact fraction at {label}")
    value = Fraction(numerator, denominator)
    if value.numerator != numerator or value.denominator != denominator:
        raise Phase3H3H4LimitExpansionWitnessError(f"noncanonical exact fraction at {label}")
    return value


def _fraction_record(value: Fraction) -> dict[str, int]:
    return {"numerator": value.numerator, "denominator": value.denominator}


def _bernstein_coefficients(power: Sequence[Fraction]) -> list[Fraction]:
    from math import comb

    degree = len(power) - 1
    return [
        sum(
            power[j] * Fraction(comb(k, j), comb(degree, j))
            for j in range(k + 1)
        )
        for k in range(degree + 1)
    ]


def _log_letter_proof(value: Any, request_id: str, expected_ordinal: int) -> dict[str, Any]:
    letter = _exact_keys(
        value,
        (
            "letter_ordinal",
            "letter_id",
            "ordered_Q_i_power_coefficients",
            "feynman_prescription",
            "log_argument_i0_sign",
            "tau_direction",
            "principal_log_branch",
        ),
        f"log letter {request_id}:{expected_ordinal}",
    )
    coefficients = letter["ordered_Q_i_power_coefficients"]
    if (
        letter["letter_ordinal"] != expected_ordinal
        or not isinstance(letter["letter_id"], str)
        or not letter["letter_id"]
        or not isinstance(coefficients, list)
        or not coefficients
        or letter["feynman_prescription"] != "+i0"
        or letter["log_argument_i0_sign"] != -1
        or letter["tau_direction"] != "positive_real"
        or letter["principal_log_branch"] is not True
    ):
        raise Phase3H3H4LimitExpansionWitnessError(
            f"physical branch metadata failed at {request_id}"
        )
    real: list[Fraction] = []
    imag: list[Fraction] = []
    canonical = []
    for degree, coefficient in enumerate(coefficients):
        row = _exact_keys(
            coefficient,
            (
                "tau_degree",
                "real_numerator",
                "real_denominator",
                "imag_numerator",
                "imag_denominator",
            ),
            f"Q(i) coefficient {request_id}:{expected_ordinal}:{degree}",
        )
        if row["tau_degree"] != degree:
            raise Phase3H3H4LimitExpansionWitnessError("log-letter power order changed")
        a = _fraction(row["real_numerator"], row["real_denominator"], request_id)
        b = _fraction(row["imag_numerator"], row["imag_denominator"], request_id)
        real.append(a)
        imag.append(b)
        canonical.append(dict(row))
    rotations = (
        (Fraction(1), Fraction(0)),
        (Fraction(-1), Fraction(0)),
        (Fraction(0), Fraction(1)),
        (Fraction(0), Fraction(-1)),
        (Fraction(1), Fraction(1)),
        (Fraction(1), Fraction(-1)),
        (Fraction(-1), Fraction(1)),
        (Fraction(-1), Fraction(-1)),
    )
    proof: tuple[Fraction, Fraction, list[Fraction]] | None = None
    for rotation_real, rotation_imag in rotations:
        projected = [
            rotation_real * a - rotation_imag * b for a, b in zip(real, imag, strict=True)
        ]
        bernstein = _bernstein_coefficients(projected)
        if all(item > 0 for item in bernstein) or all(item < 0 for item in bernstein):
            proof = (rotation_real, rotation_imag, bernstein)
            break
    if proof is None:
        raise Phase3H3H4LimitExpansionWitnessError(
            f"exact Q(i) nonvanishing proof failed at {request_id}"
        )
    rotation_real, rotation_imag, bernstein = proof
    core = {
        "letter_ordinal": expected_ordinal,
        "letter_id": letter["letter_id"],
        "ordered_Q_i_power_coefficients_sha256": canonical_json_hash(canonical),
        "rotation_real": _fraction_record(rotation_real),
        "rotation_imag": _fraction_record(rotation_imag),
        "ordered_Bernstein_projection_coefficients": [
            _fraction_record(item) for item in bernstein
        ],
        "Bernstein_projection_strict_same_sign": True,
        "exact_Q_i_polynomial_nonvanishing_on_closed_unit_interval": True,
        "feynman_prescription": "+i0",
        "log_argument_i0_sign": -1,
        "principal_log_transport_complete": True,
        "branch_crossing_count": 0,
    }
    return {**core, "log_letter_proof_sha256": canonical_json_hash(core)}


def _extract_evaluation(
    evaluation: Any,
    expected: Mapping[str, Any],
    chart: Mapping[str, Any],
    function: Mapping[str, Any],
    physical: Mapping[str, str],
    ordinal: int,
) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]:
    request_id = expected["request_id"]
    row = _exact_keys(
        evaluation,
        (
            "request_ordinal",
            "request_id",
            "request_kind",
            "profile_id",
            "source_function_id",
            "branch_family",
            "leading_power",
            "limit_chart_sha256",
            "epsilon_orders",
            "epsilon_then_limit_operation_order",
            "ordered_asymptotic_Q_i_terms",
            "ordered_log_letters",
            "dedicated_tau_chart_evaluation",
            "ordinary_reducer_direct_singular_substitution",
            "finite_field_log_comparison_used",
            "external_target_read",
            "known_answer_consumed",
            "superseded_root_consumed",
        ),
        f"evaluation {request_id}",
    )
    if (
        row["request_ordinal"] != ordinal
        or row["request_id"] != request_id
        or row["request_kind"] != expected["request_kind"]
        or row["profile_id"] != expected["profile_id"]
        or row["source_function_id"] != function["function_id"]
        or row["branch_family"] != expected["branch_family"]
        or row["leading_power"] != expected["leading_power"]
        or row["limit_chart_sha256"] != chart["limit_chart_sha256"]
        or row["epsilon_orders"] != list(EPSILON_ORDERS)
        or row["epsilon_then_limit_operation_order"]
        != "expand_epsilon_first_then_tau_to_zero_plus"
        or row["dedicated_tau_chart_evaluation"] is not True
        or any(
            row[key] is not False
            for key in (
                "ordinary_reducer_direct_singular_substitution",
                "finite_field_log_comparison_used",
                "external_target_read",
                "known_answer_consumed",
                "superseded_root_consumed",
            )
        )
    ):
        raise Phase3H3H4LimitExpansionWitnessError(
            f"limit evaluation metadata failed at {request_id}"
        )
    terms = row["ordered_asymptotic_Q_i_terms"]
    if not isinstance(terms, list):
        raise Phase3H3H4LimitExpansionWitnessError("asymptotic terms must be a list")
    last_key: tuple[int, int, int, int] | None = None
    accum: dict[tuple[int, int, str], Fraction] = {}
    for index, term_value in enumerate(terms):
        term = _exact_keys(
            term_value,
            (
                "epsilon_order",
                "tau_power_offset",
                "log_power",
                "Q_i_component",
                "coefficient_numerator",
                "coefficient_denominator",
            ),
            f"asymptotic term {request_id}:{index}",
        )
        epsilon = term["epsilon_order"]
        tau_power = term["tau_power_offset"]
        log_power = term["log_power"]
        component = term["Q_i_component"]
        if (
            epsilon not in EPSILON_ORDERS
            or not isinstance(tau_power, int)
            or isinstance(tau_power, bool)
            or tau_power < 0
            or not isinstance(log_power, int)
            or isinstance(log_power, bool)
            or not 0 <= log_power <= 8
            or component not in {"one", "i"}
        ):
            raise Phase3H3H4LimitExpansionWitnessError(
                f"term lies outside dedicated atom grading at {request_id}"
            )
        coefficient = _fraction(
            term["coefficient_numerator"],
            term["coefficient_denominator"],
            request_id,
        )
        key = (EPSILON_ORDERS.index(epsilon), tau_power, log_power, 0 if component == "one" else 1)
        if last_key is not None and key <= last_key:
            raise Phase3H3H4LimitExpansionWitnessError(
                f"asymptotic term order/uniqueness changed at {request_id}"
            )
        last_key = key
        if coefficient and tau_power == 0:
            accum[(epsilon, log_power, component)] = coefficient
    output_terms = []
    for (epsilon, log_power, component), coefficient in accum.items():
        if coefficient:
            output_terms.append(
                {
                    "epsilon_order": epsilon,
                    "log_power": log_power,
                    "limit_basis_atom_sha256": limit_inputs.limit_basis_atom_sha256(
                        chart["limit_chart_sha256"], epsilon, log_power, component
                    ),
                    "coefficient_numerator": coefficient.numerator,
                    "coefficient_denominator": coefficient.denominator,
                }
            )
    output_terms.sort(
        key=lambda item: (
            EPSILON_ORDERS.index(item["epsilon_order"]),
            item["log_power"],
            item["limit_basis_atom_sha256"],
        )
    )
    if expected.get("forced_zero", False):
        if output_terms:
            raise Phase3H3H4LimitExpansionWitnessError(
                f"forced-zero extraction is nonzero at {request_id}"
            )
    elif not output_terms:
        raise Phase3H3H4LimitExpansionWitnessError(
            f"nonzero extraction is vacuous at {request_id}"
        )
    letters = row["ordered_log_letters"]
    if not isinstance(letters, list) or not letters:
        raise Phase3H3H4LimitExpansionWitnessError(
            f"log-letter proof set is empty at {request_id}"
        )
    proofs = [
        _log_letter_proof(letter, request_id, index)
        for index, letter in enumerate(letters)
    ]
    extraction = {
        "request_ordinal": ordinal,
        "request_id": request_id,
        "request_kind": expected["request_kind"],
        "profile_id": expected["profile_id"],
        "source_function_id": function["function_id"],
        "source_function_sha256": function["content_sha256"],
        "branch_family": expected["branch_family"],
        "leading_power": expected["leading_power"],
        "epsilon_orders": list(EPSILON_ORDERS),
        "candidate_leading_log_coefficients": output_terms,
        "candidate_leading_log_coefficients_sha256": canonical_json_hash(output_terms),
        "limit_chart_sha256": chart["limit_chart_sha256"],
        "asymptotic_limit_basis_used": True,
        "ordinary_reducer_direct_singular_substitution": False,
    }
    branch = {
        "request_ordinal": ordinal,
        "request_id": request_id,
        "branch_family": expected["branch_family"],
        "limit_chart_sha256": chart["limit_chart_sha256"],
        "physical_path_certificate_sha256": physical[
            "physical_path_certificate_sha256"
        ],
        "physical_gate_composition_sha256": physical[
            "physical_gate_composition_sha256"
        ],
        "ordered_log_letter_proofs_sha256": canonical_json_hash(proofs),
        "exact_Q_i_polynomial_nonvanishing_proof": True,
        "principal_log_transport_complete": True,
        "branch_crossing_count": 0,
        "finite_field_log_comparison_used": False,
    }
    return extraction, branch, proofs


def _derive_sidecar_payload(
    function: Mapping[str, Any],
    expected_all: Sequence[Mapping[str, Any]],
    charts: Sequence[Mapping[str, Any]],
    physical: Mapping[str, str],
) -> dict[str, Any]:
    table = function["term_table"]
    payload = _exact_keys(
        table["payload"],
        (
            "schema_version",
            "status",
            "function_ordinal",
            "function_id",
            "canonical_function_basis_sha256",
            "canonical_exact_function_terms_sha256",
            "ordered_chart_evaluations",
            "evaluation_count",
            "epsilon_orders",
            "scheme_profiles",
            "exact_Q_i_tau_polynomials",
            "epsilon_expanded_before_tau_limit",
            "ordinary_reducer_direct_singular_substitution",
            "finite_field_log_comparison_used",
            "external_target_read",
            "known_answer_consumed",
            "superseded_root_consumed",
        ),
        f"{function['function_id']} term table payload",
    )
    function_id = function["function_id"]
    expected_pairs = [
        (ordinal, row, charts[ordinal])
        for ordinal, row in enumerate(expected_all)
        if row["source_function_id"] == function_id
    ]
    evaluations = payload["ordered_chart_evaluations"]
    if (
        payload["schema_version"] != 1
        or payload["status"]
        != "PHASE3_EXACT_HELICITY_FUNCTION_LIMIT_TERM_TABLE_REGISTERED"
        or payload["function_ordinal"] != function["function_ordinal"]
        or payload["function_id"] != function_id
        or payload["canonical_function_basis_sha256"]
        != function["canonical_function_basis_sha256"]
        or payload["canonical_exact_function_terms_sha256"]
        != function["canonical_exact_function_terms_sha256"]
        or payload["evaluation_count"] != REQUEST_COUNT_PER_FUNCTION
        or payload["epsilon_orders"] != list(EPSILON_ORDERS)
        or payload["scheme_profiles"] != list(SCHEME_PROFILES)
        or payload["exact_Q_i_tau_polynomials"] is not True
        or payload["epsilon_expanded_before_tau_limit"] is not True
        or any(
            payload[key] is not False
            for key in (
                "ordinary_reducer_direct_singular_substitution",
                "finite_field_log_comparison_used",
                "external_target_read",
                "known_answer_consumed",
                "superseded_root_consumed",
            )
        )
        or not isinstance(evaluations, list)
        or len(evaluations) != REQUEST_COUNT_PER_FUNCTION
    ):
        raise Phase3H3H4LimitExpansionWitnessError(
            f"{function_id} exact limit term-table contract failed"
        )
    extractions = []
    branches = []
    proof_roots = []
    proof_records_by_request = []
    for evaluation, (ordinal, expected, chart) in zip(
        evaluations, expected_pairs, strict=True
    ):
        extraction, branch, proofs = _extract_evaluation(
            evaluation, expected, chart, function, physical, ordinal
        )
        extractions.append(extraction)
        branches.append(branch)
        proof_roots.append(canonical_json_hash(proofs))
        proof_records_by_request.append(proofs)
    return {
        "schema_version": 1,
        "status": "PHASE3_EXACT_HELICITY_LIMIT_EXPANSION_REGISTERED",
        "function_ordinal": function["function_ordinal"],
        "function_id": function_id,
        "exact_function_sha256": function["content_sha256"],
        "canonical_exact_function_terms_sha256": function[
            "canonical_exact_function_terms_sha256"
        ],
        "ordered_extractions": extractions,
        "extraction_count": len(extractions),
        "epsilon_orders": list(EPSILON_ORDERS),
        "ordered_branch_witnesses": branches,
        "branch_witness_count": len(branches),
        "scheme_profiles": list(SCHEME_PROFILES),
        "dedicated_tau_chart_extraction": True,
        "asymptotic_expansion_before_endpoint": True,
        "physical_plus_i0_limit_transport_complete": True,
        "ordinary_reducer_direct_singular_substitution": False,
        "finite_field_log_comparison_used": False,
        "external_target_read": False,
        "benchmark_target_read": False,
        "known_answer_consumed": False,
        "superseded_root_consumed": False,
        "_private_ordered_log_letter_proofs": [
            {
                "request_ordinal": extraction["request_ordinal"],
                "request_id": extraction["request_id"],
                "ordered_log_letter_proofs": proofs,
                "ordered_log_letter_proofs_sha256": proof_root,
            }
            for extraction, proofs, proof_root in zip(
                extractions,
                proof_records_by_request,
                proof_roots,
                strict=True,
            )
        ],
    }


_FORK_SIDE_CAR_JOBS: tuple[
    tuple[Mapping[str, Any], Sequence[Mapping[str, Any]], Sequence[Mapping[str, Any]], Mapping[str, str]],
    ...,
] | None = None


def _derive_sidecar_from_fork_cache(index: int) -> dict[str, Any]:
    if _FORK_SIDE_CAR_JOBS is None:
        raise Phase3H3H4LimitExpansionWitnessError("fork sidecar cache unavailable")
    function, expected, charts, physical = _FORK_SIDE_CAR_JOBS[index]
    return _derive_sidecar_payload(function, expected, charts, physical)


def _derive_sidecar_payloads(
    functions: Sequence[Mapping[str, Any]],
    expected: Sequence[Mapping[str, Any]],
    charts: Sequence[Mapping[str, Any]],
    physical: Mapping[str, str],
    workers: int,
) -> list[dict[str, Any]]:
    global _FORK_SIDE_CAR_JOBS
    jobs = tuple((function, expected, charts, physical) for function in functions)
    if workers == 1:
        return [_derive_sidecar_payload(*job) for job in jobs]
    if workers != 2 or len(jobs) != 2:
        raise Phase3H3H4LimitExpansionWitnessError("invalid function-lane decomposition")
    _FORK_SIDE_CAR_JOBS = jobs
    try:
        context = multiprocessing.get_context("fork")
        with ProcessPoolExecutor(max_workers=2, mp_context=context) as pool:
            return list(pool.map(_derive_sidecar_from_fork_cache, range(2)))
    finally:
        _FORK_SIDE_CAR_JOBS = None


def _blockers(spec: Mapping[str, Any]) -> list[str]:
    return [
        f"{row['function_id']}_FULL_FUNCTIONAL_EXACT_FUNCTION_ROOT_PENDING"
        for row in spec["future_input_registry"]["exact_function_roots"]
        if not row["ready"]
    ]


def _snapshot_paths(spec: Mapping[str, Any], spec_path: Path) -> tuple[Path, ...]:
    paths = {spec_path.resolve(strict=True)}
    paths.update(
        _resolve_path(value).resolve(strict=True)
        for key, value in spec["source_pins"].items()
        if key.endswith("_path")
    )
    paths.add(_resolve_path(spec["public_chart_contract"]["producer_spec_path"]).resolve(strict=True))
    for row in spec["future_input_registry"]["exact_function_roots"]:
        if row["ready"]:
            function_path = _resolve_path(row["artifact_path"]).resolve(strict=True)
            paths.add(function_path)
            function = read_artifact(
                function_path, expected_content_hash=row["artifact_sha256"]
            )
            table_path, _table = _locate_term_table(function_path, function)
            paths.add(table_path)
    return tuple(sorted(paths))


def _snapshot(spec: Mapping[str, Any], spec_path: Path, science_hash: str) -> tuple[tuple[Any, ...], ...]:
    active = spec_path.resolve(strict=True)
    output = []
    for path in _snapshot_paths(spec, spec_path):
        if path == active:
            output.append((str(path), "scientific_spec_sha256", science_hash))
        else:
            output.append((str(path), path.stat().st_size, _sha256_file(path)))
    return tuple(output)


def run_phase3_h3_h4_limit_expansion_witness_no_store(
    spec_path: Path = DEFAULT_SPEC_PATH,
    *,
    workers: int | None = None,
    resource_probe: Callable[[Sequence[str]], ResourceSnapshot] | None = None,
) -> dict[str, Any]:
    spec, raw_hash, science_hash = load_spec(spec_path)
    worker_count = spec["execution"]["worker_count"] if workers is None else workers
    if not isinstance(worker_count, int) or not 1 <= worker_count <= 2:
        raise Phase3H3H4LimitExpansionWitnessError("workers must be 1 or 2")
    before = _snapshot(spec, spec_path, science_hash)
    loaded_before = sorted(set(sys.modules).intersection(FORBIDDEN_IMPORTS))
    if loaded_before:
        raise Phase3H3H4LimitExpansionWitnessError(
            f"forbidden module loaded before production: {loaded_before}"
        )
    source_records = _source_audit(spec)
    charts, physical = _public_charts(spec)
    blockers = _blockers(spec)
    complete = not blockers
    if (spec["status"] == BLOCKED_STATUS) == complete:
        raise Phase3H3H4LimitExpansionWitnessError(
            "StageSpec status disagrees with live exact-function readiness"
        )
    resources = None
    functions = None
    payloads = None
    if complete:
        resources = production_resource_gate(spec, resource_probe)
        functions = _read_exact_functions(spec)
        expected = adjacent_gate._expected_requests()
        payloads = _derive_sidecar_payloads(
            functions, expected, charts, physical, worker_count
        )
    after = _snapshot(spec, spec_path, science_hash)
    if before != after:
        raise Phase3H3H4LimitExpansionWitnessError("production inputs changed")
    loaded_after = sorted(set(sys.modules).intersection(FORBIDDEN_IMPORTS))
    if loaded_after:
        raise Phase3H3H4LimitExpansionWitnessError(
            f"forbidden module loaded during production: {loaded_after}"
        )
    public = spec["public_chart_contract"]
    core = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": NO_STORE_STATUS if complete else BLOCKED_STATUS,
        "stage_spec_scientific_sha256": science_hash,
        "source_pin_records_sha256": canonical_json_hash(source_records),
        "ordered_blockers": blockers,
        "blocker_count": len(blockers),
        "complete": complete,
        "public_chart_definitions_sha256": public[
            "ordered_chart_definitions_sha256"
        ],
        "ordered_limit_chart_sha256s_sha256": public[
            "ordered_limit_chart_sha256s_sha256"
        ],
        "public_chart_definition_count": len(charts),
        "physical_path_certificate_sha256": physical[
            "physical_path_certificate_sha256"
        ],
        "physical_gate_composition_sha256": physical[
            "physical_gate_composition_sha256"
        ],
        "ordered_exact_function_roots": (
            [row["content_sha256"] for row in functions] if functions else None
        ),
        "ordered_term_table_roots": (
            [row["term_table"]["content_hash"] for row in functions] if functions else None
        ),
        "ordered_sidecar_payloads": payloads,
        "limit_expansion_sidecar_count": len(payloads or []),
        "exact_extraction_count": sum(
            row["extraction_count"] for row in payloads or []
        ),
        "exact_branch_witness_count": sum(
            row["branch_witness_count"] for row in payloads or []
        ),
        "resource_gate": resources,
        "worker_count": worker_count,
        "dedicated_atom_whitelist_enforced": complete,
        "epsilon_expanded_before_tau_limit": complete,
        "exact_Q_i_log_letter_nonvanishing_proved": complete,
        "physical_plus_i0_branch_transport_proved": complete,
        "ordinary_reducer_singular_substitution_used": False,
        "finite_field_log_comparison_used": False,
        "target_artifact_read": False,
        "known_answer_read": False,
        "superseded_root_read": False,
        "formal_write_count": 0,
        "persistent_artifact_count": 0,
        "factorization_theorem_claimed": False,
        "scientific_full_numerator_certificate": False,
    }
    return {
        "ok": True,
        **core,
        "stage_spec_raw_sha256": raw_hash,
        "no_store_total_root_sha256": canonical_json_hash(core),
    }


def _public_sidecar_payload(payload: Mapping[str, Any]) -> dict[str, Any]:
    output = dict(payload)
    output.pop("_private_ordered_log_letter_proofs", None)
    return output


def _build_formal_objects(
    spec: Mapping[str, Any], science_hash: str, run: Mapping[str, Any]
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if run.get("complete") is not True or run.get("blocker_count") != 0:
        raise Phase3H3H4LimitExpansionWitnessError("formal build is incomplete")
    functions = run["ordered_exact_function_roots"]
    tables = run["ordered_term_table_roots"]
    chart_root = run["public_chart_definitions_sha256"]
    physical_roots = [
        run["physical_path_certificate_sha256"],
        run["physical_gate_composition_sha256"],
    ]
    contract = make_artifact(
        artifact_type=CONTRACT_TYPE,
        spec_hash=science_hash,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": NO_STORE_STATUS,
            "ordered_exact_function_roots": functions,
            "ordered_term_table_roots": tables,
            "public_chart_definitions_sha256": chart_root,
            "ordered_limit_chart_sha256s_sha256": run[
                "ordered_limit_chart_sha256s_sha256"
            ],
            "request_count_per_function": 20,
            "total_request_count": 40,
            "epsilon_orders": list(EPSILON_ORDERS),
            "epsilon_then_limit_operation_order": "expand_epsilon_first_then_tau_to_zero_plus",
            "coefficient_field": "Q(i)",
            "dedicated_atom_whitelist_enforced": True,
            "ordered_log_letter_proofs_by_function": [
                {
                    "function_ordinal": payload["function_ordinal"],
                    "function_id": payload["function_id"],
                    "ordered_request_proofs": payload[
                        "_private_ordered_log_letter_proofs"
                    ],
                    "request_proof_count": len(
                        payload["_private_ordered_log_letter_proofs"]
                    ),
                    "ordered_request_proofs_sha256": canonical_json_hash(
                        payload["_private_ordered_log_letter_proofs"]
                    ),
                }
                for payload in run["ordered_sidecar_payloads"]
            ],
            "exact_Q_i_nonvanishing_proof_request_count": 40,
            "target_artifact_read": False,
        },
        upstream_hashes=[*functions, *tables, chart_root, *physical_roots],
    )
    sidecars = []
    for function_root, table_root, payload in zip(
        functions, tables, run["ordered_sidecar_payloads"], strict=True
    ):
        sidecars.append(
            make_artifact(
                artifact_type=LIMIT_EXPANSION_TYPE,
                spec_hash=science_hash,
                payload=_public_sidecar_payload(payload),
                upstream_hashes=[
                    contract["content_hash"],
                    function_root,
                    table_root,
                    chart_root,
                    *physical_roots,
                ],
            )
        )
    ready = make_artifact(
        artifact_type=READY_TYPE,
        spec_hash=science_hash,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": REGISTERED_STATUS,
            "contract_sha256": contract["content_hash"],
            "ordered_limit_expansion_sha256s": [
                artifact["content_hash"] for artifact in sidecars
            ],
            "ordered_function_ids": list(FUNCTION_IDS),
            "exact_extraction_count": 40,
            "exact_branch_witness_count": 40,
            "limit_input_registered_validator_schema_compatible": True,
            "adjacent_gate_request_order_compatible": True,
            "dedicated_atom_whitelist_enforced": True,
            "exact_Q_i_log_letter_nonvanishing_proved": True,
            "physical_plus_i0_branch_transport_proved": True,
            "target_artifact_read": False,
        },
        upstream_hashes=[contract["content_hash"], *[row["content_hash"] for row in sidecars]],
    )
    objects = [contract, *sidecars, ready]
    members = [
        {
            "artifact_ordinal": ordinal,
            "artifact_type": artifact["artifact_type"],
            "content_sha256": artifact["content_hash"],
            "relative_path": _artifact_path(Path("."), artifact).as_posix(),
        }
        for ordinal, artifact in enumerate(objects)
    ]
    manifest = make_artifact(
        artifact_type=MANIFEST_TYPE,
        spec_hash=science_hash,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": REGISTERED_STATUS,
            "ordered_members": members,
            "member_count": 4,
            "root_sha256": ready["content_hash"],
            "manifest_written_last": True,
            "target_artifact_read": False,
        },
        upstream_hashes=[artifact["content_hash"] for artifact in objects],
    )
    return objects, manifest


def _formal_roots(
    objects: Sequence[Mapping[str, Any]], manifest: Mapping[str, Any]
) -> dict[str, Any]:
    return {
        "contract_sha256": objects[0]["content_hash"],
        "ordered_limit_expansion_sha256s": [
            objects[1]["content_hash"],
            objects[2]["content_hash"],
        ],
        "ready_sha256": objects[3]["content_hash"],
        "manifest_sha256": manifest["content_hash"],
    }


def _artifact_path(root: Path, artifact: Mapping[str, Any]) -> Path:
    return root / str(artifact["artifact_type"]) / f"{artifact['content_hash']}.json"


def _atomic_create_once(path: Path, encoded: bytes) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    except FileExistsError:
        if path.is_symlink() or not path.is_file() or path.read_bytes() != encoded:
            raise Phase3H3H4LimitExpansionWitnessError(
                f"content-addressed artifact collision: {path}"
            )
        return False
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return True


def _inventory(root: Path) -> tuple[str, ...]:
    if not root.exists():
        return ()
    if root.is_symlink() or not root.is_dir():
        raise Phase3H3H4LimitExpansionWitnessError("artifact root is not a directory")
    allowed = {
        CONTRACT_TYPE,
        LIMIT_EXPANSION_TYPE,
        READY_TYPE,
        MANIFEST_TYPE,
        CLEAN_TYPE,
    }
    files = []
    for path in root.rglob("*"):
        if path.is_symlink():
            raise Phase3H3H4LimitExpansionWitnessError("artifact tree contains symlink")
        if path.is_file():
            relative = path.relative_to(root).as_posix()
            if path.parent.name not in allowed or path.suffix != ".json":
                raise Phase3H3H4LimitExpansionWitnessError(
                    f"unexpected artifact path: {relative}"
                )
            files.append(relative)
        elif not path.is_dir():
            raise Phase3H3H4LimitExpansionWitnessError("non-regular inventory entry")
    return tuple(sorted(files))


def build_and_write_phase3_h3_h4_limit_expansion_witnesses(
    spec_path: Path = DEFAULT_SPEC_PATH,
    *,
    artifact_root: Path = DEFAULT_ARTIFACT_ROOT,
    workers: int | None = None,
    resource_probe: Callable[[Sequence[str]], ResourceSnapshot] | None = None,
) -> dict[str, Any]:
    spec, _raw, science_hash = load_spec(spec_path)
    if (
        spec["status"] != BUILD_STATUS
        or spec["formal_promotion_registry"]["promotion_authorized"] is not True
    ):
        raise Phase3H3H4LimitExpansionWitnessError("formal build is not authorized")
    if _inventory(artifact_root):
        raise Phase3H3H4LimitExpansionWitnessError("formal build requires an empty root")
    run = run_phase3_h3_h4_limit_expansion_witness_no_store(
        spec_path, workers=workers, resource_probe=resource_probe
    )
    objects, manifest = _build_formal_objects(spec, science_hash, run)
    writes = 0
    paths = []
    for artifact in objects:
        path = _artifact_path(artifact_root, artifact)
        writes += int(_atomic_create_once(path, canonical_json_bytes(artifact) + b"\n"))
        paths.append(path.relative_to(artifact_root).as_posix())
    manifest_path = _artifact_path(artifact_root, manifest)
    writes += int(_atomic_create_once(manifest_path, canonical_json_bytes(manifest) + b"\n"))
    paths.append(manifest_path.relative_to(artifact_root).as_posix())
    inventory = _inventory(artifact_root)
    if writes != 5 or inventory != tuple(sorted(paths)):
        raise Phase3H3H4LimitExpansionWitnessError("formal build inventory failed")
    return {
        "ok": True,
        "status": "PHASE3_H3_H4_LIMIT_EXPANSION_WITNESS_FORMAL_BUILD_COMPLETE",
        **_formal_roots(objects, manifest),
        "formal_write_count": writes,
        "persistent_artifact_count": len(inventory),
        "manifest_written_last": True,
        "target_artifact_read": False,
    }


def replay_and_promote_phase3_h3_h4_limit_expansion_witnesses(
    spec_path: Path = DEFAULT_SPEC_PATH,
    *,
    artifact_root: Path = DEFAULT_ARTIFACT_ROOT,
    workers: int | None = None,
    resource_probe: Callable[[Sequence[str]], ResourceSnapshot] | None = None,
) -> dict[str, Any]:
    spec, _raw, science_hash = load_spec(spec_path)
    if (
        spec["status"] != REGISTERED_STATUS
        or spec["formal_promotion_registry"]["formal_replay_authorized"] is not True
    ):
        raise Phase3H3H4LimitExpansionWitnessError("formal replay is not authorized")
    run = run_phase3_h3_h4_limit_expansion_witness_no_store(
        spec_path, workers=workers, resource_probe=resource_probe
    )
    objects, manifest = _build_formal_objects(spec, science_hash, run)
    roots = _formal_roots(objects, manifest)
    registry = spec["formal_promotion_registry"]
    if any(registry[key] != value for key, value in roots.items()):
        raise Phase3H3H4LimitExpansionWitnessError("registered formal root changed")
    prefix = [*objects, manifest]
    prefix_paths = [_artifact_path(artifact_root, artifact) for artifact in prefix]
    for path, artifact in zip(prefix_paths, prefix, strict=True):
        if (
            path.is_symlink()
            or not path.is_file()
            or path.read_bytes() != canonical_json_bytes(artifact) + b"\n"
        ):
            raise Phase3H3H4LimitExpansionWitnessError(
                f"registered artifact changed: {path}"
            )
    clean = make_artifact(
        artifact_type=CLEAN_TYPE,
        spec_hash=science_hash,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": REGISTERED_STATUS,
            **roots,
            "byte_identical_live_scientific_rebuild": True,
            "manifest_was_already_present": True,
            "fresh_exact_functions_and_term_tables_reopened": True,
            "target_artifact_read": False,
            "formal_write_count_before_clean": 0,
        },
        upstream_hashes=[manifest["content_hash"], objects[3]["content_hash"]],
    )
    clean_path = _artifact_path(artifact_root, clean)
    registered_clean = registry["clean_replay_sha256"]
    if registered_clean not in {"DRAFT_PENDING_REPLAY", clean["content_hash"]}:
        raise Phase3H3H4LimitExpansionWitnessError("registered clean root changed")
    wrote = _atomic_create_once(clean_path, canonical_json_bytes(clean) + b"\n")
    expected_inventory = tuple(
        sorted(
            [path.relative_to(artifact_root).as_posix() for path in prefix_paths]
            + [clean_path.relative_to(artifact_root).as_posix()]
        )
    )
    inventory = _inventory(artifact_root)
    if inventory != expected_inventory:
        raise Phase3H3H4LimitExpansionWitnessError("replay inventory changed")
    if registered_clean == clean["content_hash"] and wrote:
        raise Phase3H3H4LimitExpansionWitnessError(
            "registered public replay wrote unexpectedly"
        )
    return {
        "ok": True,
        "status": "PHASE3_H3_H4_LIMIT_EXPANSION_WITNESS_CLEAN_REPLAY_VERIFIED",
        **roots,
        "clean_replay_sha256": clean["content_hash"],
        "formal_write_count": int(wrote),
        "persistent_artifact_count": len(inventory),
        "registered_public_replay_zero_write": registered_clean == clean["content_hash"] and not wrote,
        "target_artifact_read": False,
    }


__all__ = [
    "BLOCKED_STATUS",
    "BUILD_STATUS",
    "CLEAN_TYPE",
    "CONTRACT_TYPE",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_SPEC_PATH",
    "EXACT_FUNCTION_TYPE",
    "LIMIT_EXPANSION_TYPE",
    "MANIFEST_TYPE",
    "NO_STORE_STATUS",
    "Phase3H3H4LimitExpansionWitnessError",
    "READY_TYPE",
    "REGISTERED_STATUS",
    "ResourceSnapshot",
    "STAGE_ID",
    "TERM_TABLE_TYPE",
    "build_and_write_phase3_h3_h4_limit_expansion_witnesses",
    "load_spec",
    "production_resource_gate",
    "replay_and_promote_phase3_h3_h4_limit_expansion_witnesses",
    "run_phase3_h3_h4_limit_expansion_witness_no_store",
]
