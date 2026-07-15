"""Target-unread Phase-3 H6 subleading-trace/full-color successor.

The registered H5/H6 structural bundle proves exact color algebra before
integration.  This successor independently bridges its ten double-trace
columns to the standard cyclic-COP/U(1)-decoupling convention and rechecks the
explicit SU(2)/SU(3) color-index realization.  It deliberately remains
BLOCKED until two *integrated, function-valued* roots exist: a complete
twelve-ring amplitude family and a post-IBP graph-to-ring routing ledger.

No external amplitude target is imported or read.  Formal publication is
create-once and root-last; a clean object can only be appended by a separate
fresh replay after the complete build tree has been rederived byte for byte.
"""

from __future__ import annotations

import ast
from copy import deepcopy
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
import itertools
import json
import os
from pathlib import Path
import sys
import tempfile
from typing import Any, Mapping, Sequence

import yaml

from . import color_projection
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
DEFAULT_SPEC_PATH = (
    ROOT / "specs/phase3_h6_subleading_trace_full_color_successor_5pt.yaml"
)
DEFAULT_ARTIFACT_ROOT = (
    ROOT / "artifacts/phase3-h6-subleading-trace-full-color-successor"
)

STAGE_ID = "5pt-phase3-h6-subleading-trace-full-color-successor-v1"
BLOCKED_STATUS = (
    "BLOCKED_ON_INTEGRATED_TWELVE_RING_FUNCTION_FAMILY_AND_POST_IBP_"
    "FULL_COLOR_ROUTE_LEDGER"
)
REGISTERED_STATUS = "PHASE3_H6_SUBLEADING_TRACE_FULL_COLOR_HARD_GATE_REGISTERED"
PROOF_STATUS = "PHASE3_H6_SUBLEADING_TRACE_FULL_COLOR_NO_STORE_VERIFIED"
READY_STATUS = "PHASE3_H6_SUBLEADING_TRACE_FULL_COLOR_HARD_GATE_READY"

FUNCTION_TYPE = "Phase3IntegratedTwelveRingFunctionFamily"
ROUTE_TYPE = "Phase3PostIBPFullColorRouteLedger"
CONTRACT_TYPE = "Phase3H6FullColorHardGateContract"
EVIDENCE_TYPE = "Phase3H6FullColorIntegratedEvidence"
READY_TYPE = "Phase3H6SubleadingTraceFullColorReady"
CLEAN_TYPE = "Phase3H6SubleadingTraceFullColorCleanReplay"

RING_COUNT = 12
GRAPH_COUNT = 297
SINGLE_TRACE_COUNT = 12
DOUBLE_TRACE_COUNT = 10

FORBIDDEN_TARGET_MODULES = (
    "autobcj_minireplay.bdk_adjacent_mhv_target",
    "autobcj_minireplay.bdk_nonadjacent_mhv_target",
    "autobcj_minireplay.phase3_h1_h2_bdk_chart_target",
    "autobcj_minireplay.all_plus_benchmark",
    "autobcj_minireplay.single_minus_bdk_target",
)


class Phase3H6FullColorSuccessorError(RuntimeError):
    """A pin, exact color contract, integrated root, or formal tree changed."""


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
            raise Phase3H6FullColorSuccessorError(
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
        raise Phase3H6FullColorSuccessorError(
            f"cannot read StageSpec {path}: {exc}"
        ) from exc
    if not isinstance(value, dict):
        raise Phase3H6FullColorSuccessorError("StageSpec must be a mapping")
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
        raise Phase3H6FullColorSuccessorError(f"invalid {label} hash")
    return value


def _exact_keys(value: Any, expected: Sequence[str], label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or set(value) != set(expected):
        raise Phase3H6FullColorSuccessorError(f"{label} keys changed")
    return value


def _resolve_path(value: Any) -> Path:
    path = Path(str(value))
    return path if path.is_absolute() else ROOT / path


def _audit_forbidden_imports(path: Path) -> None:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, SyntaxError) as exc:
        raise Phase3H6FullColorSuccessorError(f"cannot audit imports in {path}") from exc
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
            raise Phase3H6FullColorSuccessorError(
                f"forbidden amplitude-target import in {path}: {forbidden}"
            )


def _scientific_spec_view(spec: Mapping[str, Any]) -> dict[str, Any]:
    view = deepcopy(dict(spec))
    view["status"] = "REGISTRATION_STATE_NORMALIZED"
    for key in tuple(view["source_pins"]):
        if key.endswith("_sha256"):
            view["source_pins"][key] = "SOURCE_PIN_NORMALIZED"
    registry = view["formal_promotion_registry"]
    registry.update(
        {
            "promotion_authorized": False,
            "formal_replay_authorized": False,
            "contract_sha256": "REGISTRATION_NORMALIZED",
            "integrated_evidence_sha256": "REGISTRATION_NORMALIZED",
            "ready_sha256": "REGISTRATION_NORMALIZED",
            "manifest_sha256": "REGISTRATION_NORMALIZED",
            "clean_replay_sha256": "REGISTRATION_NORMALIZED",
        }
    )
    claim = view["claim_boundary"]
    claim["status"] = "REGISTRATION_STATE_NORMALIZED"
    claim["readiness_inspection_only"] = False
    claim["integrated_twelve_ring_function_family_ready"] = False
    claim["post_IBP_full_color_route_ledger_ready"] = False
    claim["H6_final_hard_gate_complete"] = False
    claim["registered_formal_hard_gate"] = False
    claim["persistent_artifact_count"] = 0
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
            "registered_structural_upstreams",
            "minimum_function_routing_upstreams",
            "color_hard_gate_contract",
            "formal_artifact_contract",
            "formal_promotion_registry",
            "claim_boundary",
        ),
        "top-level H6 successor StageSpec",
    )
    status = spec.get("status")
    if (
        spec.get("schema_version") != 1
        or spec.get("stage_id") != STAGE_ID
        or status not in {BLOCKED_STATUS, REGISTERED_STATUS}
        or spec.get("scope")
        != "target_unread_integrated_subleading_trace_and_full_color_hard_gate"
    ):
        raise Phase3H6FullColorSuccessorError("H6 successor identity changed")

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
            "structural_module_path",
            "structural_module_sha256",
            "structural_spec_path",
            "structural_spec_sha256",
            "color_projection_module_path",
            "color_projection_module_sha256",
            "color_projection_spec_path",
            "color_projection_spec_sha256",
        ),
        "source pins",
    )
    for path_key in sorted(key for key in pins if key.endswith("_path")):
        digest_key = path_key.removesuffix("_path") + "_sha256"
        path = _resolve_path(pins[path_key]).resolve(strict=True)
        expected = pins[digest_key]
        if expected != "DRAFT" and _sha256_file(path) != _require_hash(
            expected, digest_key
        ):
            raise Phase3H6FullColorSuccessorError(f"source pin changed: {path_key}")

    structural = _exact_keys(
        spec["registered_structural_upstreams"],
        ("bundle", "H6_contract", "clean_replay", "color_projection"),
        "registered structural upstreams",
    )
    expected_types = {
        "bundle": "Phase3H5H6StructuralBundle",
        "H6_contract": "Phase3H6FullColorAffineAssemblyContract",
        "clean_replay": "Phase3H5H6StructuralCleanReplay",
        "color_projection": "five_point_color_projection_certificate",
    }
    for key, artifact_type in expected_types.items():
        row = _exact_keys(
            structural[key],
            ("path", "content_sha256", "artifact_type"),
            f"structural upstream {key}",
        )
        if row["artifact_type"] != artifact_type:
            raise Phase3H6FullColorSuccessorError(f"{key} artifact type changed")
        _require_hash(row["content_sha256"], f"{key} content")

    minimum = _exact_keys(
        spec["minimum_function_routing_upstreams"],
        ("integrated_twelve_ring_function_family", "post_IBP_full_color_route_ledger"),
        "minimum integrated upstreams",
    )
    function = _exact_keys(
        minimum["integrated_twelve_ring_function_family"],
        (
            "ready",
            "artifact_path",
            "artifact_sha256",
            "artifact_type",
            "required_status",
            "required_ring_component_count",
        ),
        "integrated function-family upstream",
    )
    route = _exact_keys(
        minimum["post_IBP_full_color_route_ledger"],
        (
            "ready",
            "artifact_path",
            "artifact_sha256",
            "artifact_type",
            "required_status",
            "required_graph_count",
            "required_ring_count",
        ),
        "post-IBP route upstream",
    )
    if (
        function["artifact_type"] != FUNCTION_TYPE
        or function["required_ring_component_count"] != RING_COUNT
        or route["artifact_type"] != ROUTE_TYPE
        or route["required_graph_count"] != GRAPH_COUNT
        or route["required_ring_count"] != RING_COUNT
        or not isinstance(function["ready"], bool)
        or not isinstance(route["ready"], bool)
    ):
        raise Phase3H6FullColorSuccessorError("minimum integrated scope changed")

    contract = _exact_keys(
        spec["color_hard_gate_contract"],
        (
            "graph_count",
            "ring_count",
            "single_trace_count",
            "double_trace_count",
            "ring_basis_order",
            "graph_to_ring_matrix_sha256",
            "ring_to_trace_matrix_sha256",
            "structural_relation_sha256",
            "standard_COP_U1_relation_sha256",
            "COP_coefficient_check_count",
            "explicit_SU2_sample_count",
            "explicit_SU2_ring_rank",
            "explicit_SU3_sample_count",
            "explicit_SU3_ring_rank",
            "explicit_ring_trace_index_check_count",
            "explicit_amplitude_probe_check_count",
            "generic_N_proof_source",
        ),
        "color hard-gate contract",
    )
    if (
        contract["graph_count"] != GRAPH_COUNT
        or contract["ring_count"] != RING_COUNT
        or contract["single_trace_count"] != SINGLE_TRACE_COUNT
        or contract["double_trace_count"] != DOUBLE_TRACE_COUNT
        or len(contract["ring_basis_order"]) != RING_COUNT
        or contract["COP_coefficient_check_count"] != RING_COUNT * DOUBLE_TRACE_COUNT
        or contract["explicit_SU2_sample_count"] != 12
        or contract["explicit_SU2_ring_rank"] != 6
        or contract["explicit_SU3_sample_count"] != 16
        or contract["explicit_SU3_ring_rank"] != 12
        or contract["explicit_ring_trace_index_check_count"] != 336
        or contract["explicit_amplitude_probe_check_count"] != 84
        or contract["generic_N_proof_source"]
        != "exact_Z_ring_to_reduced_trace_transform_not_finite_N_rank"
    ):
        raise Phase3H6FullColorSuccessorError("color contract cardinality changed")
    for key in (
        "graph_to_ring_matrix_sha256",
        "ring_to_trace_matrix_sha256",
        "structural_relation_sha256",
        "standard_COP_U1_relation_sha256",
    ):
        _require_hash(contract[key], key)

    artifact_contract = _exact_keys(
        spec["formal_artifact_contract"],
        (
            "artifact_root",
            "ordered_artifact_types",
            "content_addressed_create_once",
            "build_manifest_root_last",
            "clean_replay_separate_fresh_run_root_last",
            "recursive_inventory_exact",
        ),
        "formal artifact contract",
    )
    if (
        artifact_contract["artifact_root"]
        != "artifacts/phase3-h6-subleading-trace-full-color-successor"
        or artifact_contract["ordered_artifact_types"]
        != [CONTRACT_TYPE, EVIDENCE_TYPE, READY_TYPE, BUNDLE_MANIFEST_TYPE, CLEAN_TYPE]
        or any(
            artifact_contract[key] is not True
            for key in (
                "content_addressed_create_once",
                "build_manifest_root_last",
                "clean_replay_separate_fresh_run_root_last",
                "recursive_inventory_exact",
            )
        )
    ):
        raise Phase3H6FullColorSuccessorError("formal artifact contract changed")

    registry = _exact_keys(
        spec["formal_promotion_registry"],
        (
            "promotion_authorized",
            "formal_replay_authorized",
            "contract_sha256",
            "integrated_evidence_sha256",
            "ready_sha256",
            "manifest_sha256",
            "clean_replay_sha256",
        ),
        "formal promotion registry",
    )
    if not isinstance(registry["promotion_authorized"], bool) or not isinstance(
        registry["formal_replay_authorized"], bool
    ):
        raise Phase3H6FullColorSuccessorError("formal authorization changed")

    claim = _exact_keys(
        spec["claim_boundary"],
        (
            "status",
            "readiness_inspection_only",
            "registered_structural_color_prerequisite_reused",
            "COP_U1_decoupling_bridge_verified",
            "explicit_color_index_contract_verified",
            "generic_N_basis_transform_verified",
            "integrated_twelve_ring_function_family_ready",
            "post_IBP_full_color_route_ledger_ready",
            "integrand_color_structure_used_as_integrated_amplitude",
            "external_target_read",
            "H6_final_hard_gate_complete",
            "registered_formal_hard_gate",
            "scientific_full_numerator_certificate",
            "persistent_artifact_count",
        ),
        "claim boundary",
    )
    if (
        claim["status"] != status
        or claim["registered_structural_color_prerequisite_reused"] is not True
        or claim["COP_U1_decoupling_bridge_verified"] is not True
        or claim["explicit_color_index_contract_verified"] is not True
        or claim["generic_N_basis_transform_verified"] is not True
        or claim["integrand_color_structure_used_as_integrated_amplitude"] is not False
        or claim["external_target_read"] is not False
        or claim["scientific_full_numerator_certificate"] is not False
    ):
        raise Phase3H6FullColorSuccessorError("claim boundary broadened")

    registered = status == REGISTERED_STATUS
    if registered:
        if (
            not function["ready"]
            or not route["ready"]
            or registry["promotion_authorized"] is not True
            or registry["formal_replay_authorized"] is not True
            or claim["readiness_inspection_only"] is not False
            or claim["integrated_twelve_ring_function_family_ready"] is not True
            or claim["post_IBP_full_color_route_ledger_ready"] is not True
            or claim["H6_final_hard_gate_complete"] is not True
            or claim["registered_formal_hard_gate"] is not True
            or claim["persistent_artifact_count"] != 5
        ):
            raise Phase3H6FullColorSuccessorError("registered H6 state is incomplete")
        for row, label in ((function, "function family"), (route, "route ledger")):
            _require_hash(row["artifact_sha256"], label)
        for key in ("contract_sha256", "integrated_evidence_sha256", "ready_sha256", "manifest_sha256"):
            _require_hash(registry[key], f"registered {key}")
        if registry["clean_replay_sha256"] != "DRAFT_PENDING_REPLAY":
            _require_hash(registry["clean_replay_sha256"], "registered clean replay")
    else:
        if (
            function["ready"]
            or route["ready"]
            or registry["promotion_authorized"]
            or registry["formal_replay_authorized"]
            or claim["readiness_inspection_only"] is not True
            or claim["integrated_twelve_ring_function_family_ready"] is not False
            or claim["post_IBP_full_color_route_ledger_ready"] is not False
            or claim["H6_final_hard_gate_complete"] is not False
            or claim["registered_formal_hard_gate"] is not False
            or claim["persistent_artifact_count"] != 0
        ):
            raise Phase3H6FullColorSuccessorError("blocked H6 state was promoted")


def load_spec(
    spec_path: Path = DEFAULT_SPEC_PATH,
) -> tuple[dict[str, Any], str, str]:
    path = spec_path.resolve(strict=True)
    spec = _load_yaml_unique(path)
    _validate_spec(spec)
    return spec, _sha256_file(path), canonical_json_hash(_scientific_spec_view(spec))


def _source_audit(spec: Mapping[str, Any], *, require_registered: bool) -> list[dict[str, str]]:
    records = []
    pins = spec["source_pins"]
    for path_key in sorted(key for key in pins if key.endswith("_path")):
        hash_key = path_key.removesuffix("_path") + "_sha256"
        path = _resolve_path(pins[path_key]).resolve(strict=True)
        digest = _sha256_file(path)
        expected = pins[hash_key]
        if require_registered and expected == "DRAFT":
            raise Phase3H6FullColorSuccessorError(
                f"formal production rejects DRAFT source pin: {hash_key}"
            )
        if expected != "DRAFT" and digest != expected:
            raise Phase3H6FullColorSuccessorError(f"source changed: {path}")
        records.append({"path": str(pins[path_key]), "file_sha256": digest})
    _audit_forbidden_imports(_resolve_path(pins["module_path"]))
    _audit_forbidden_imports(_resolve_path(pins["script_path"]))
    return records


def _input_snapshot(
    spec: Mapping[str, Any], spec_path: Path, scientific_hash: str
) -> tuple[dict[str, str], ...]:
    paths = {
        _resolve_path(value).resolve(strict=True)
        for key, value in spec["source_pins"].items()
        if key.endswith("_path")
    }
    for row in spec["registered_structural_upstreams"].values():
        paths.add(_resolve_path(row["path"]).resolve(strict=True))
    for row in spec["minimum_function_routing_upstreams"].values():
        if row["ready"]:
            paths.add(_resolve_path(row["artifact_path"]).resolve(strict=True))
    active_spec = spec_path.resolve(strict=True)
    records = [
        {"path": str(path), "file_sha256": _sha256_file(path)}
        for path in sorted(paths)
        if path != active_spec
    ]
    records.append(
        {"path": str(active_spec), "scientific_spec_sha256": scientific_hash}
    )
    return tuple(sorted(records, key=lambda row: row["path"]))


def _dense_trace_matrix(trace: Mapping[str, Any]) -> tuple[list[str], list[list[int]]]:
    basis = trace["reduced_basis"]
    trace_ids = [str(entry["trace_structure_id"]) for entry in basis]
    if len(trace_ids) != 22 or len(set(trace_ids)) != 22:
        raise Phase3H6FullColorSuccessorError("reduced trace basis changed")
    index = {trace_id: ordinal for ordinal, trace_id in enumerate(trace_ids)}
    matrix = []
    for sparse in trace["reduced_sparse_matrix"]:
        row = [0] * 22
        for term in sparse["terms"]:
            row[index[str(term["trace_structure_id"])]] = int(term["coefficient"])
        matrix.append(row)
    if len(matrix) != 12:
        raise Phase3H6FullColorSuccessorError("ring-to-trace row count changed")
    return trace_ids, matrix


def _cyclic_equal(left: Sequence[int], right: Sequence[int]) -> bool:
    a, b = tuple(left), tuple(right)
    return len(a) == len(b) and any(a == b[index:] + b[:index] for index in range(len(b)))


def _oriented_ring_coordinate(
    word: Sequence[int], ring_words: Sequence[Sequence[int]]
) -> tuple[int, int]:
    candidate = tuple(word)
    pivot = candidate.index(1)
    candidate = candidate[pivot:] + candidate[:pivot]
    lookup = {tuple(entry): ordinal for ordinal, entry in enumerate(ring_words)}
    if candidate in lookup:
        return lookup[candidate], 1
    reversed_candidate = (candidate[0],) + tuple(reversed(candidate[1:]))
    if reversed_candidate in lookup:
        return lookup[reversed_candidate], -1
    raise Phase3H6FullColorSuccessorError("word left the signed ring basis")


def _standard_cyclic_COP_column(
    positive_triple: Sequence[int], ring_words: Sequence[Sequence[int]]
) -> list[int]:
    """Return the standard reduced one-loop double-trace COP column.

    Overall cyclicity is quotiented by fixing label 1 first.  The three-letter
    trace keeps the declared positive cyclic order; the two-letter trace has a
    unique cyclic order.  Reflection is mapped to the stored 12-ring
    coordinate with sign ``S_reverse=-S``.  The resulting 12 signed words are
    precisely the U(1)-decoupling/COP relation in this reduced convention.
    """

    triple = tuple(int(value) for value in positive_triple)
    if len(triple) != 3 or len(set(triple)) != 3:
        raise Phase3H6FullColorSuccessorError("COP positive triple changed")
    column = [0] * 12
    accepted = 0
    for tail in itertools.permutations((2, 3, 4, 5)):
        word = (1,) + tail
        restriction = tuple(value for value in word if value in triple)
        if not _cyclic_equal(restriction, triple):
            continue
        ordinal, sign = _oriented_ring_coordinate(word, ring_words)
        column[ordinal] += sign
        accepted += 1
    if accepted != 12 or any(abs(value) != 1 for value in column):
        raise Phase3H6FullColorSuccessorError("standard cyclic-COP coverage changed")
    return column


def audit_COP_U1_decoupling_transform(
    trace: Mapping[str, Any], matrix: Sequence[Sequence[int]] | None = None
) -> dict[str, Any]:
    trace_ids, live_matrix = _dense_trace_matrix(trace)
    active = [list(map(int, row)) for row in (matrix if matrix is not None else live_matrix)]
    if len(active) != 12 or any(len(row) != 22 for row in active):
        raise Phase3H6FullColorSuccessorError("candidate trace matrix shape changed")
    if any(active[row][column] != int(row == column) for row in range(12) for column in range(12)):
        raise Phase3H6FullColorSuccessorError("ordered single-trace identity block changed")
    ring_words = [tuple(entry["word"]) for entry in trace["ring_basis_binding"]]
    raw_by_id = {entry["trace_id"]: entry for entry in trace["raw_basis"]}
    expected_columns = []
    residuals = []
    relation_records = []
    for double_ordinal, reduced in enumerate(trace["reduced_basis"][12:]):
        positive = reduced["definition"][0]
        if int(positive["coefficient"]) != 1:
            raise Phase3H6FullColorSuccessorError("positive reduced-trace orientation changed")
        raw = raw_by_id[str(positive["raw_trace_id"])]
        triples = [tuple(term) for term in raw["traces"] if len(term) == 3]
        if len(triples) != 1:
            raise Phase3H6FullColorSuccessorError("double trace lacks one positive triple")
        expected = _standard_cyclic_COP_column(triples[0], ring_words)
        actual = [active[row][12 + double_ordinal] for row in range(12)]
        expected_columns.append(expected)
        column_residuals = [left - right for left, right in zip(actual, expected)]
        residuals.extend(column_residuals)
        relation_records.append(
            {
                "double_trace_id": trace_ids[12 + double_ordinal],
                "positive_triple": list(triples[0]),
                "standard_cyclic_COP_signed_single_trace_coefficients": expected,
            }
        )
    if any(residuals):
        raise Phase3H6FullColorSuccessorError(
            "12x22 transform disagrees with standard cyclic-COP/U(1) convention"
        )
    return {
        "convention": (
            "fix label 1 modulo C5; preserve the positive three-trace cyclic order; "
            "the two-trace cyclic order is unique; reduce reflection by S_reverse=-S"
        ),
        "relation": (
            "each reduced double-trace coefficient is the signed sum of the 12 "
            "leading single-trace coefficients selected by cyclic COP"
        ),
        "double_trace_relation_count": 10,
        "coefficient_check_count": len(residuals),
        "all_residuals_zero": True,
        "ordered_relation_records": relation_records,
        "standard_COP_U1_relation_sha256": canonical_json_hash(relation_records),
        "expected_double_block_sha256": canonical_json_hash(expected_columns),
    }


def trace_coefficients_from_ring(
    ring_coefficients: Sequence[int | Fraction], matrix: Sequence[Sequence[int]]
) -> tuple[Fraction, ...]:
    if len(ring_coefficients) != 12 or len(matrix) != 12 or any(len(row) != 22 for row in matrix):
        raise Phase3H6FullColorSuccessorError("ring/trace coefficient shape changed")
    return tuple(
        sum(
            (Fraction(ring_coefficients[row]) * int(matrix[row][column]) for row in range(12)),
            Fraction(0),
        )
        for column in range(22)
    )


def _fraction(value: Any) -> Fraction:
    try:
        return Fraction(value)
    except (ValueError, ZeroDivisionError, TypeError) as exc:
        raise Phase3H6FullColorSuccessorError(f"invalid exact color value: {value!r}") from exc


def _raw_trace_value(
    raw: Mapping[str, Any], generators: Sequence[Any], assignment: Sequence[int]
) -> Fraction:
    n = len(generators[0])
    value = Fraction(n ** int(raw["nc_power_in_ring_map"]))
    for trace_word in raw["traces"]:
        matrices = [generators[assignment[int(label) - 1]] for label in trace_word]
        value *= Fraction(color_projection._matrix_trace(color_projection._matrix_product(matrices)))  # noqa: SLF001
    return value


def audit_explicit_color_index_contract(
    trace: Mapping[str, Any], explicit: Mapping[str, Any], matrix: Sequence[Sequence[int]]
) -> dict[str, Any]:
    if len(matrix) != 12 or any(len(row) != 22 for row in matrix):
        raise Phase3H6FullColorSuccessorError("explicit-index matrix shape changed")
    raw_by_id = {entry["trace_id"]: entry for entry in trace["raw_basis"]}
    basis = trace["reduced_basis"]
    groups = {int(group["N_c"]): group for group in explicit["groups"]}
    if (
        set(groups) != {2, 3}
        or explicit.get("total_graph_checks") != 8_316
        or explicit.get("total_ring_trace_checks") != 336
        or explicit.get("total_vertex_tensor_checks") != 336
    ):
        raise Phase3H6FullColorSuccessorError("explicit SU(N) groups changed")
    ring_trace_checks = 0
    amplitude_probe_checks = 0
    probes = (
        tuple(range(1, 13)),
        tuple((-1 if ordinal % 2 else 1) * (ordinal + 1) for ordinal in range(12)),
        tuple((ordinal * ordinal + 3 * ordinal + 7) for ordinal in range(12)),
    )
    rank_by_group: dict[int, int] = {}
    for n in (2, 3):
        group = groups[n]
        generators = color_projection._rational_generators(n)  # noqa: SLF001
        ring_rows = []
        for sample in group["samples"]:
            assignment = tuple(int(value) for value in sample["external_indices"])
            ring_values = [_fraction(value) for value in sample["ring_values"]]
            if (
                len(ring_values) != 12
                or canonical_json_hash(sample["ring_values"])
                != sample["ring_value_hash"]
                or sample["tilde_f_tensor_value_hash"] != sample["ring_value_hash"]
            ):
                raise Phase3H6FullColorSuccessorError("explicit ring vector changed")
            ring_rows.append(ring_values)
            trace_values = []
            for reduced in basis:
                total = Fraction(0)
                for definition in reduced["definition"]:
                    raw = raw_by_id[str(definition["raw_trace_id"])]
                    if int(definition["nc_power"]) != int(raw["nc_power_in_ring_map"]):
                        raise Phase3H6FullColorSuccessorError("trace N_c power changed")
                    total += int(definition["coefficient"]) * _raw_trace_value(
                        raw, generators, assignment
                    )
                trace_values.append(total)
            projected = [
                sum((int(coefficient) * value for coefficient, value in zip(row, trace_values)), Fraction(0))
                for row in matrix
            ]
            if projected != ring_values:
                raise Phase3H6FullColorSuccessorError(
                    f"explicit SU({n}) ring/trace color-index mismatch"
                )
            ring_trace_checks += 12
            for probe in probes:
                coefficients = trace_coefficients_from_ring(probe, matrix)
                ring_side = sum(
                    (Fraction(coefficient) * value for coefficient, value in zip(probe, ring_values)),
                    Fraction(0),
                )
                trace_side = sum(
                    (coefficient * value for coefficient, value in zip(coefficients, trace_values)),
                    Fraction(0),
                )
                if ring_side != trace_side:
                    raise Phase3H6FullColorSuccessorError(
                        f"explicit SU({n}) amplitude-level color reconstruction failed"
                    )
                amplitude_probe_checks += 1
        rank = color_projection._rank_rational(ring_rows)  # noqa: SLF001
        if rank != int(group["ring_evaluation_rank"]):
            raise Phase3H6FullColorSuccessorError(f"explicit SU({n}) rank changed")
        rank_by_group[n] = rank
    if (
        len(groups[2]["samples"]) != 12
        or rank_by_group[2] != 6
        or len(groups[3]["samples"]) != 16
        or rank_by_group[3] != 12
        or ring_trace_checks != 336
        or amplitude_probe_checks != 84
    ):
        raise Phase3H6FullColorSuccessorError("explicit color-index coverage changed")
    return {
        "SU2_sample_count": 12,
        "SU2_ring_rank": 6,
        "SU2_rank6_is_finite_N_degeneracy_negative_control": True,
        "SU3_sample_count": 16,
        "SU3_ring_rank": 12,
        "ring_trace_color_index_check_count": ring_trace_checks,
        "amplitude_level_probe_check_count": amplitude_probe_checks,
        "generic_N_proof_comes_from_exact_12x22_transform": True,
        "finite_N_rank_used_as_generic_N_proof": False,
    }


@dataclass(frozen=True)
class StructuralColorAudit:
    payload: Mapping[str, Any]
    matrix: tuple[tuple[int, ...], ...]
    ring_order: tuple[str, ...]


def audit_registered_structural_color(spec: Mapping[str, Any]) -> StructuralColorAudit:
    rows = spec["registered_structural_upstreams"]
    artifacts = {}
    for key, row in rows.items():
        path = _resolve_path(row["path"]).resolve(strict=True)
        artifact = read_artifact(path, expected_content_hash=row["content_sha256"])
        if artifact["artifact_type"] != row["artifact_type"]:
            raise Phase3H6FullColorSuccessorError(f"foreign {key} artifact")
        artifacts[key] = artifact
    bundle = artifacts["bundle"]
    h6 = artifacts["H6_contract"]
    clean = artifacts["clean_replay"]
    color = artifacts["color_projection"]
    if (
        bundle["payload"]["H6_certificate_sha256"] != h6["content_hash"]
        or clean["payload"]["bundle_sha256"] != bundle["content_hash"]
        or clean["payload"]["H6_certificate_sha256"] != h6["content_hash"]
        or bundle["payload"]["H5_or_H6_final_hard_gate_complete"] is not False
        or h6["payload"]["claim_boundary"]["H6_final_hard_gate_complete"] is not False
    ):
        raise Phase3H6FullColorSuccessorError("registered structural lineage changed")
    color_payload = color["payload"]
    trace = deepcopy(color_payload["trace_projection"])
    trace["ring_basis_binding"] = deepcopy(color_payload["ring_projection"]["basis"])
    trace_ids, matrix = _dense_trace_matrix(trace)
    ring_order = tuple(str(entry["ring_id"]) for entry in trace["ring_basis_binding"])
    ring_index = {ring_id: ordinal for ordinal, ring_id in enumerate(ring_order)}
    graph_matrix = []
    for sparse in color_payload["ring_projection"]["sparse_matrix"]:
        row = [0] * 12
        for term in sparse["terms"]:
            row[ring_index[str(term["ring_id"])]] = int(term["coefficient"])
        graph_matrix.append(row)
    contract = spec["color_hard_gate_contract"]
    h6_payload = h6["payload"]
    graph_audit = h6_payload["graph_to_ring_audit"]
    trace_audit = h6_payload["ring_to_reduced_trace_audit"]
    if (
        list(ring_order) != contract["ring_basis_order"]
        or trace_ids[:12] != trace_audit["single_trace_ids"]
        or trace_ids[12:] != trace_audit["double_trace_ids"]
        or len(graph_matrix) != 297
        or color_projection._rank_rational(graph_matrix) != 12  # noqa: SLF001
        or sum(not any(row) for row in graph_matrix) != 105
        or canonical_json_hash(graph_matrix) != contract["graph_to_ring_matrix_sha256"]
        or graph_audit["shape"] != [297, 12]
        or graph_audit["rank_over_Q"] != 12
        or graph_audit["zero_row_count"] != 105
        or graph_audit["jacobi_triplet_count"] != 265
        or graph_audit["jacobi_scalar_check_count"] != 3_180
        or graph_audit["all_jacobi_residuals_zero"] is not True
        or graph_audit["matrix_sha256"] != contract["graph_to_ring_matrix_sha256"]
        or canonical_json_hash(matrix) != contract["ring_to_trace_matrix_sha256"]
        or color_projection._rank_rational(matrix) != 12  # noqa: SLF001
        or trace_audit["shape"] != [12, 22]
        or trace_audit["rank_over_Q"] != 12
        or trace_audit["matrix_sha256"] != contract["ring_to_trace_matrix_sha256"]
        or trace_audit["arbitrary_ring_double_trace_relations_sha256"]
        != contract["structural_relation_sha256"]
    ):
        raise Phase3H6FullColorSuccessorError("registered color transform changed")
    cop = audit_COP_U1_decoupling_transform(trace, matrix)
    if cop["standard_COP_U1_relation_sha256"] != contract["standard_COP_U1_relation_sha256"]:
        raise Phase3H6FullColorSuccessorError("standard COP/U(1) root changed")
    explicit = audit_explicit_color_index_contract(
        trace, color_payload["explicit_suN_audit"], matrix
    )
    audit_payload = {
        "structural_bundle_sha256": bundle["content_hash"],
        "H6_structural_contract_sha256": h6["content_hash"],
        "structural_clean_replay_sha256": clean["content_hash"],
        "color_projection_certificate_sha256": color["content_hash"],
        "graph_count": h6_payload["graph_to_ring_audit"]["shape"][0],
        "graph_to_ring_rank": h6_payload["graph_to_ring_audit"]["rank_over_Q"],
        "ring_to_trace_shape": h6_payload["ring_to_reduced_trace_audit"]["shape"],
        "ring_basis_order": list(ring_order),
        "COP_U1_decoupling_audit": cop,
        "explicit_color_index_audit": explicit,
        "structural_certificate_is_not_integrated_amplitude": True,
    }
    return StructuralColorAudit(
        payload={**audit_payload, "structural_color_audit_sha256": canonical_json_hash(audit_payload)},
        matrix=tuple(tuple(row) for row in matrix),
        ring_order=ring_order,
    )


def _load_integrated_roots(
    spec: Mapping[str, Any], structural: StructuralColorAudit
) -> tuple[dict[str, Any] | None, list[str]]:
    minimum = spec["minimum_function_routing_upstreams"]
    function_row = minimum["integrated_twelve_ring_function_family"]
    route_row = minimum["post_IBP_full_color_route_ledger"]
    blockers = []
    if not function_row["ready"]:
        blockers.append("INTEGRATED_TWELVE_RING_FUNCTION_FAMILY_ROOT_PENDING")
    if not route_row["ready"]:
        blockers.append("POST_IBP_297_GRAPH_TO_TWELVE_RING_ROUTE_LEDGER_ROOT_PENDING")
    if blockers:
        return None, blockers
    function = read_artifact(
        _resolve_path(function_row["artifact_path"]).resolve(strict=True),
        expected_content_hash=function_row["artifact_sha256"],
    )
    route = read_artifact(
        _resolve_path(route_row["artifact_path"]).resolve(strict=True),
        expected_content_hash=route_row["artifact_sha256"],
    )
    if function["artifact_type"] != FUNCTION_TYPE or route["artifact_type"] != ROUTE_TYPE:
        raise Phase3H6FullColorSuccessorError("integrated upstream type changed")
    fp = function["payload"]
    rp = route["payload"]
    required_function_true = (
        "H1_H4_integrated_functional_hard_gates_complete",
        "H5_all_cyclic_reflection_parity_image_routes_complete",
        "all_required_scheme_sheet_epsilon_orders_complete",
        "full_function_not_endpoint_samples",
        "integrated_amplitude_not_integrand",
    )
    if (
        fp.get("status") != function_row["required_status"]
        or fp.get("ring_component_count") != 12
        or fp.get("ring_basis_order") != list(structural.ring_order)
        or not isinstance(fp.get("ordered_ring_function_roots"), list)
        or len(fp["ordered_ring_function_roots"]) != 12
        or any(
            _require_hash(value, "ring function component") != value
            for value in fp["ordered_ring_function_roots"]
        )
        or any(fp.get(key) is not True for key in required_function_true)
        or fp.get("external_target_read") is not False
    ):
        raise Phase3H6FullColorSuccessorError("integrated function-family contract incomplete")
    required_route_true = (
        "post_IBP_graph_sum_to_ring_complete",
        "canonical_MI_to_integrated_function_linearity_complete",
        "H5_functional_image_routing_complete",
        "graph_routing_and_normalization_complete",
        "integrand_structure_not_used_as_integrated_substitute",
    )
    if (
        rp.get("status") != route_row["required_status"]
        or rp.get("function_family_sha256") != function["content_hash"]
        or rp.get("structural_bundle_sha256")
        != structural.payload["structural_bundle_sha256"]
        or rp.get("H6_structural_contract_sha256")
        != structural.payload["H6_structural_contract_sha256"]
        or rp.get("color_projection_certificate_sha256")
        != structural.payload["color_projection_certificate_sha256"]
        or rp.get("graph_count") != 297
        or rp.get("ring_count") != 12
        or rp.get("ring_basis_order") != list(structural.ring_order)
        or any(rp.get(key) is not True for key in required_route_true)
        or rp.get("external_target_read") is not False
    ):
        raise Phase3H6FullColorSuccessorError("post-IBP route-ledger contract incomplete")
    return {
        "integrated_twelve_ring_function_family_sha256": function["content_hash"],
        "post_IBP_full_color_route_ledger_sha256": route["content_hash"],
        "ordered_ring_function_roots_sha256": canonical_json_hash(
            fp["ordered_ring_function_roots"]
        ),
        "complete_function_and_route_contract": True,
    }, []


def run_phase3_h6_subleading_trace_full_color_no_store(
    spec_path: Path = DEFAULT_SPEC_PATH,
) -> dict[str, Any]:
    spec, raw_hash, scientific_hash = load_spec(spec_path)
    registered = spec["status"] == REGISTERED_STATUS
    before = _input_snapshot(spec, spec_path, scientific_hash)
    source_records = _source_audit(spec, require_registered=registered)
    loaded_before = sorted(set(sys.modules).intersection(FORBIDDEN_TARGET_MODULES))
    if loaded_before:
        raise Phase3H6FullColorSuccessorError(
            f"external amplitude target loaded before H6 audit: {loaded_before}"
        )
    structural = audit_registered_structural_color(spec)
    integrated, blockers = _load_integrated_roots(spec, structural)
    loaded_after = sorted(set(sys.modules).intersection(FORBIDDEN_TARGET_MODULES))
    if loaded_after:
        raise Phase3H6FullColorSuccessorError(
            f"external amplitude target loaded during H6 audit: {loaded_after}"
        )
    complete = integrated is not None and not blockers
    if registered != complete:
        raise Phase3H6FullColorSuccessorError("StageSpec status disagrees with live readiness")
    after = _input_snapshot(spec, spec_path, scientific_hash)
    if before != after:
        raise Phase3H6FullColorSuccessorError("H6 inputs changed during no-store audit")
    core = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": PROOF_STATUS if complete else BLOCKED_STATUS,
        "stage_spec_scientific_sha256": scientific_hash,
        "source_pin_records_sha256": canonical_json_hash(source_records),
        "input_snapshot_sha256": canonical_json_hash(list(before)),
        "structural_color_audit": structural.payload,
        "minimum_integrated_upstream_evidence": integrated,
        "ordered_blockers": blockers,
        "blocker_count": len(blockers),
        "target_unread": True,
        "external_target_read": False,
        "integrand_color_structure_used_as_integrated_amplitude": False,
        "H6_final_hard_gate_complete": complete,
        "scientific_full_numerator_certificate": False,
        "persistent_artifact_count": 0,
    }
    return {
        "ok": True,
        **core,
        "stage_spec_raw_sha256": raw_hash,
        "no_store_total_root_sha256": canonical_json_hash(core),
    }


def _build_formal_objects(
    spec: Mapping[str, Any], scientific_hash: str, run: Mapping[str, Any]
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if run.get("H6_final_hard_gate_complete") is not True or run.get("blocker_count") != 0:
        raise Phase3H6FullColorSuccessorError("blocked readiness cannot build H6 artifacts")
    contract = make_artifact(
        artifact_type=CONTRACT_TYPE,
        spec_hash=scientific_hash,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": READY_STATUS,
            "color_hard_gate_contract": spec["color_hard_gate_contract"],
            "target_unread": True,
        },
    )
    evidence = make_artifact(
        artifact_type=EVIDENCE_TYPE,
        spec_hash=scientific_hash,
        payload={
            "no_store_total_root_sha256": run["no_store_total_root_sha256"],
            "structural_color_audit": run["structural_color_audit"],
            "minimum_integrated_upstream_evidence": run[
                "minimum_integrated_upstream_evidence"
            ],
            "external_target_read": False,
        },
        upstream_hashes=[contract["content_hash"]],
    )
    ready = make_artifact(
        artifact_type=READY_TYPE,
        spec_hash=scientific_hash,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": READY_STATUS,
            "contract_sha256": contract["content_hash"],
            "integrated_evidence_sha256": evidence["content_hash"],
            "COP_U1_decoupling_verified": True,
            "explicit_color_index_verified": True,
            "generic_N_exact_basis_transform_verified": True,
            "integrated_twelve_ring_function_family_ready": True,
            "post_IBP_full_color_route_ledger_ready": True,
            "integrand_color_structure_used_as_integrated_amplitude": False,
            "external_target_read": False,
            "H6_final_hard_gate_complete": True,
            "scientific_full_numerator_certificate": False,
        },
        upstream_hashes=[evidence["content_hash"]],
    )
    objects = [contract, evidence, ready]
    mapping = {
        _artifact_path(Path("."), artifact).as_posix().removeprefix("./"): artifact
        for artifact in objects
    }
    manifest = make_bundle_manifest(
        mapping,
        spec_hash=scientific_hash,
        root_hashes=[ready["content_hash"]],
        metadata={"stage_id": STAGE_ID, "phase": "H6_full_color_hard_gate"},
    )
    verify_bundle_manifest(manifest, mapping)
    return objects, manifest


def _artifact_path(root: Path, artifact: Mapping[str, Any]) -> Path:
    return root / str(artifact["artifact_type"]) / f"{artifact['content_hash']}.json"


def _artifact_bytes(artifact: Mapping[str, Any]) -> bytes:
    verify_artifact(artifact)
    return canonical_json_bytes(dict(artifact)) + b"\n"


def _atomic_create_once(path: Path, encoded: bytes) -> bool:
    if path.is_symlink():
        raise Phase3H6FullColorSuccessorError(f"artifact path is symlink: {path}")
    if path.exists():
        if not path.is_file() or path.read_bytes() != encoded:
            raise Phase3H6FullColorSuccessorError(f"create-once conflict at {path}")
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.parent.is_symlink():
        raise Phase3H6FullColorSuccessorError(f"artifact parent is symlink: {path.parent}")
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
                raise Phase3H6FullColorSuccessorError(f"create-once conflict at {path}")
            return False
    finally:
        temporary.unlink(missing_ok=True)


def _formal_inventory(root: Path) -> tuple[str, ...]:
    if not root.exists():
        return ()
    if root.is_symlink() or not root.is_dir():
        raise Phase3H6FullColorSuccessorError("formal root is not a real directory")
    allowed = {CONTRACT_TYPE, EVIDENCE_TYPE, READY_TYPE, BUNDLE_MANIFEST_TYPE, CLEAN_TYPE}
    files = []
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise Phase3H6FullColorSuccessorError("formal tree contains a symlink")
        relative = path.relative_to(root)
        if path.is_dir():
            if len(relative.parts) != 1 or path.name not in allowed:
                raise Phase3H6FullColorSuccessorError(
                    f"unexpected formal directory: {relative.as_posix()}"
                )
        elif path.is_file():
            files.append(relative.as_posix())
        else:
            raise Phase3H6FullColorSuccessorError("unexpected formal tree entry")
    return tuple(files)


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
                ("file", relative, stat.st_mode, stat.st_size, stat.st_mtime_ns, _sha256_file(path))
            )
    return tuple(rows)


def _validate_build_tree(
    root: Path,
    objects: Sequence[Mapping[str, Any]],
    manifest: Mapping[str, Any],
    clean_sha256: str | None = None,
) -> None:
    expected = {
        _artifact_path(root, artifact).relative_to(root).as_posix()
        for artifact in (*objects, manifest)
    }
    if clean_sha256 is not None:
        expected.add((Path(CLEAN_TYPE) / f"{clean_sha256}.json").as_posix())
    if set(_formal_inventory(root)) != expected:
        raise Phase3H6FullColorSuccessorError("formal inventory changed")
    for artifact in (*objects, manifest):
        stored = read_artifact(
            _artifact_path(root, artifact), expected_content_hash=artifact["content_hash"]
        )
        if canonical_json_bytes(stored) != canonical_json_bytes(dict(artifact)):
            raise Phase3H6FullColorSuccessorError("stored formal object changed")
    verify_bundle_manifest(_artifact_path(root, manifest), bundle_root=root)


def build_and_write_phase3_h6_subleading_trace_full_color(
    spec_path: Path = DEFAULT_SPEC_PATH,
    *,
    artifact_root: Path = DEFAULT_ARTIFACT_ROOT,
) -> dict[str, Any]:
    spec, _raw, scientific_hash = load_spec(spec_path)
    registry = spec["formal_promotion_registry"]
    if spec["status"] != REGISTERED_STATUS or registry["promotion_authorized"] is not True:
        raise Phase3H6FullColorSuccessorError("H6 formal promotion is not authorized")
    run = run_phase3_h6_subleading_trace_full_color_no_store(spec_path)
    objects, manifest = _build_formal_objects(spec, scientific_hash, run)
    expected_roots = {
        "contract_sha256": objects[0]["content_hash"],
        "integrated_evidence_sha256": objects[1]["content_hash"],
        "ready_sha256": objects[2]["content_hash"],
        "manifest_sha256": manifest["content_hash"],
    }
    if any(registry[key] != value for key, value in expected_roots.items()):
        raise Phase3H6FullColorSuccessorError("registered formal build roots changed")
    root = artifact_root.resolve()
    inventory_before = _formal_inventory(root)
    if inventory_before:
        _validate_build_tree(root, objects, manifest)
    write_order = []
    writes = 0
    for artifact in (*objects, manifest):
        wrote = _atomic_create_once(_artifact_path(root, artifact), _artifact_bytes(artifact))
        if wrote:
            writes += 1
            write_order.append(artifact["artifact_type"])
    _validate_build_tree(root, objects, manifest)
    if write_order and write_order[-1] != BUNDLE_MANIFEST_TYPE:
        raise Phase3H6FullColorSuccessorError("build manifest was not written root-last")
    return {
        "ok": True,
        "status": READY_STATUS,
        **expected_roots,
        "formal_write_count": writes,
        "write_order": write_order,
        "build_manifest_root_last": True,
        "clean_replay_written": False,
        "external_target_read": False,
    }


def _make_clean(
    scientific_hash: str,
    run: Mapping[str, Any],
    objects: Sequence[Mapping[str, Any]],
    manifest: Mapping[str, Any],
) -> dict[str, Any]:
    return make_artifact(
        artifact_type=CLEAN_TYPE,
        spec_hash=scientific_hash,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": READY_STATUS,
            "fresh_no_store_total_root_sha256": run["no_store_total_root_sha256"],
            "contract_sha256": objects[0]["content_hash"],
            "integrated_evidence_sha256": objects[1]["content_hash"],
            "ready_sha256": objects[2]["content_hash"],
            "manifest_sha256": manifest["content_hash"],
            "fresh_structural_COP_index_and_integrated_roots_reopened": True,
            "stored_build_byte_identical_to_fresh_rederivation": True,
            "clean_replay_root_last": True,
            "external_target_read": False,
        },
        upstream_hashes=[manifest["content_hash"], objects[2]["content_hash"]],
    )


def replay_and_promote_phase3_h6_subleading_trace_full_color(
    spec_path: Path = DEFAULT_SPEC_PATH,
    *,
    artifact_root: Path = DEFAULT_ARTIFACT_ROOT,
) -> dict[str, Any]:
    spec, _raw, scientific_hash = load_spec(spec_path)
    registry = spec["formal_promotion_registry"]
    if spec["status"] != REGISTERED_STATUS or registry["formal_replay_authorized"] is not True:
        raise Phase3H6FullColorSuccessorError("H6 formal replay is not authorized")
    root = artifact_root.resolve(strict=True)
    run = run_phase3_h6_subleading_trace_full_color_no_store(spec_path)
    objects, manifest = _build_formal_objects(spec, scientific_hash, run)
    expected_roots = [
        registry["contract_sha256"],
        registry["integrated_evidence_sha256"],
        registry["ready_sha256"],
        registry["manifest_sha256"],
    ]
    live_roots = [artifact["content_hash"] for artifact in (*objects, manifest)]
    if live_roots != expected_roots:
        raise Phase3H6FullColorSuccessorError("fresh replay changed formal build roots")
    registered_clean = registry["clean_replay_sha256"]
    clean_is_registered = registered_clean != "DRAFT_PENDING_REPLAY"
    _validate_build_tree(
        root, objects, manifest, registered_clean if clean_is_registered else None
    )
    before = _tree_snapshot(root)
    clean = _make_clean(scientific_hash, run, objects, manifest)
    if clean_is_registered and _require_hash(registered_clean, "clean replay") != clean["content_hash"]:
        raise Phase3H6FullColorSuccessorError("registered clean replay root changed")
    wrote = False
    if clean_is_registered:
        stored = read_artifact(
            _artifact_path(root, clean), expected_content_hash=clean["content_hash"]
        )
        if canonical_json_bytes(stored) != canonical_json_bytes(clean):
            raise Phase3H6FullColorSuccessorError("stored clean replay changed")
    else:
        wrote = _atomic_create_once(_artifact_path(root, clean), _artifact_bytes(clean))
        if not wrote:
            raise Phase3H6FullColorSuccessorError("fresh clean replay was not appended")
    _validate_build_tree(root, objects, manifest, clean["content_hash"])
    after = _tree_snapshot(root)
    if clean_is_registered and before != after:
        raise Phase3H6FullColorSuccessorError("registered replay mutated the formal tree")
    if not clean_is_registered:
        new_files = set(_formal_inventory(root)) - {
            row[1] for row in before if row and row[0] == "file"
        }
        expected_new = (Path(CLEAN_TYPE) / f"{clean['content_hash']}.json").as_posix()
        if new_files != {expected_new}:
            raise Phase3H6FullColorSuccessorError("clean replay was not the sole root-last append")
    return {
        "ok": True,
        "status": READY_STATUS,
        "clean_replay_sha256": clean["content_hash"],
        "formal_write_count": int(wrote),
        "clean_replay_root_last": True,
        "registered_replay_zero_write": clean_is_registered,
        "external_target_read": False,
    }


__all__ = [
    "BLOCKED_STATUS",
    "CLEAN_TYPE",
    "CONTRACT_TYPE",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_SPEC_PATH",
    "EVIDENCE_TYPE",
    "FUNCTION_TYPE",
    "Phase3H6FullColorSuccessorError",
    "READY_TYPE",
    "REGISTERED_STATUS",
    "ROUTE_TYPE",
    "STAGE_ID",
    "audit_COP_U1_decoupling_transform",
    "audit_explicit_color_index_contract",
    "audit_registered_structural_color",
    "build_and_write_phase3_h6_subleading_trace_full_color",
    "load_spec",
    "replay_and_promote_phase3_h6_subleading_trace_full_color",
    "run_phase3_h6_subleading_trace_full_color_no_store",
    "trace_coefficients_from_ring",
]
