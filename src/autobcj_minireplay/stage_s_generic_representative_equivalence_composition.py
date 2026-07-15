"""Root-last formal composition of generic Stage-S representative equivalence.

The public StageSpec remains fail-closed while the generic Stage-S roots are
unregistered.  Once those roots are registered, this module can build a
three-object composition chain and, only in a separate fresh replay, append a
clean root after reopening the 207 generic ledgers and the five-object affine
coordinate chain.  No reduction or current-formula implementation is imported.
"""

from __future__ import annotations

import ast
from copy import deepcopy
from hashlib import sha256
import inspect
import os
from pathlib import Path, PurePosixPath
import tempfile
from typing import Any, Mapping, Sequence

import yaml

from .artifact_dag import (
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    read_artifact,
    verify_artifact,
)


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = (
    ROOT
    / "specs/stage_s_generic_representative_equivalence_composition_5pt.yaml"
)
DEFAULT_ARTIFACT_ROOT = (
    ROOT / "artifacts/stage-s-generic-representative-equivalence-composition"
)

STAGE_ID = "5pt-stage-s-generic-representative-equivalence-composition-v1"
BLOCKED_STATUS = "BLOCKED_ON_GENERIC_STAGE_S_FORMAL_ROOTS"
READY_STATUS = "GENERIC_REPRESENTATIVE_EQUIVALENCE_COMPOSITION_INPUTS_READY"
BUILD_STATUS = "GENERIC_REPRESENTATIVE_EQUIVALENCE_FORMAL_BUILD_WRITTEN"
CERTIFIED_STATUS = "GENERIC_REPRESENTATIVE_EQUIVALENCE_CERTIFIED"

MAPPING_AUDIT_TYPE = "StageSGenericRepresentativeDirectionKernelMappingAudit"
ALPHA_COMPOSITION_TYPE = "StageSGenericRepresentativeAlphaCompositionWitness"
CERTIFICATE_TYPE = "StageSGenericRepresentativeEquivalenceCertificate"
CLEAN_REPLAY_TYPE = "StageSGenericRepresentativeEquivalenceCleanReplay"

SOURCE_PIN_PATHS = {
    "module_path": "src/autobcj_minireplay/stage_s_generic_representative_equivalence_composition.py",
    "script_path": "scripts/build_stage_s_generic_representative_equivalence_composition.py",
    "test_path": "tests/test_stage_s_generic_representative_equivalence_composition.py",
    "documentation_path": "docs/STAGE_S_GENERIC_REPRESENTATIVE_EQUIVALENCE_COMPOSITION.md",
    "artifact_dag_path": "src/autobcj_minireplay/artifact_dag.py",
}


class StageSGenericRepresentativeEquivalenceError(RuntimeError):
    """Fail-closed lineage, ordering, or readiness error."""


class _UniqueKeySafeLoader(yaml.SafeLoader):
    """Safe YAML loader rejecting duplicate keys at every mapping depth."""


def _construct_unique_mapping(
    loader: _UniqueKeySafeLoader, node: yaml.MappingNode, deep: bool = False
) -> dict[Any, Any]:
    loader.flatten_mapping(node)
    mapping: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        try:
            duplicate = key in mapping
        except TypeError as exc:
            raise yaml.constructor.ConstructorError(
                "while constructing a mapping",
                node.start_mark,
                "found an unhashable mapping key",
                key_node.start_mark,
            ) from exc
        if duplicate:
            raise yaml.constructor.ConstructorError(
                "while constructing a mapping",
                node.start_mark,
                f"found duplicate key {key!r}",
                key_node.start_mark,
            )
        mapping[key] = loader.construct_object(value_node, deep=deep)
    return mapping


_UniqueKeySafeLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
    _construct_unique_mapping,
)


def _require_hash(value: Any, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or any(char not in "0123456789abcdef" for char in value)
    ):
        raise StageSGenericRepresentativeEquivalenceError(
            f"invalid {label} hash"
        )
    return value


def _sha256_file(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _audit_import_tree(source: str, forbidden_modules: Sequence[str]) -> None:
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        raise StageSGenericRepresentativeEquivalenceError(
            "composition source AST is invalid"
        ) from exc
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if module:
                imported.add(module)
            for alias in node.names:
                imported.add(f"{module}.{alias.name}".strip("."))
                imported.add(alias.name)
    for forbidden in forbidden_modules:
        suffix = forbidden.rsplit(".", 1)[-1]
        for module in imported:
            if (
                module == forbidden
                or module.startswith(forbidden + ".")
                or module == suffix
                or module.endswith("." + suffix)
            ):
                raise StageSGenericRepresentativeEquivalenceError(
                    f"forbidden production import present: {module}"
                )


def _scientific_spec_view(spec: Mapping[str, Any]) -> dict[str, Any]:
    scientific = deepcopy(dict(spec))
    # These fields are promotion state, not theorem data.  In particular the
    # scientific hash must remain stable when discovered roots are registered.
    scientific.pop("status", None)
    pins = scientific.get("source_pins", {})
    scientific["source_pins"] = {
        "forbidden_source_tokens": list(pins.get("forbidden_source_tokens", []))
    }
    generic = dict(scientific.get("future_generic_stage_s", {}))
    for key in (
        "promotion_authorized",
        "all207_global_proof_root_sha256",
        "direction_ledger_artifact_root_sha256",
        "certificate_sha256",
        "clean_replay_sha256",
    ):
        generic.pop(key, None)
    scientific["future_generic_stage_s"] = generic
    scientific.pop("formal_promotion_registry", None)
    return scientific


def _source_audit(spec: Mapping[str, Any]) -> None:
    pins = spec["source_pins"]
    source_specs = (
        ("module_path", "module_sha256", "module"),
        ("script_path", "script_sha256", "script"),
        ("test_path", "test_sha256", "test"),
        ("documentation_path", "documentation_sha256", "documentation"),
        ("artifact_dag_path", "artifact_dag_sha256", "artifact DAG"),
    )
    for path_key, hash_key, label in source_specs:
        logical = pins[path_key]
        if not isinstance(logical, str):
            raise StageSGenericRepresentativeEquivalenceError(
                f"{label} path pin must be a string"
            )
        pure = PurePosixPath(logical)
        if "__pycache__" in pure.parts or pure.suffix in {".pyc", ".pyo"}:
            raise StageSGenericRepresentativeEquivalenceError(
                f"{label} bytecode source pin is forbidden"
            )
        if logical != SOURCE_PIN_PATHS[path_key]:
            raise StageSGenericRepresentativeEquivalenceError(
                f"{label} path pin changed"
            )
        if SOURCE_PIN_PATHS[path_key].endswith(".py") and pure.suffix != ".py":
            raise StageSGenericRepresentativeEquivalenceError(
                f"{label} code pin must be a .py source"
            )
        unresolved = ROOT / logical
        if unresolved.is_symlink():
            raise StageSGenericRepresentativeEquivalenceError(
                f"{label} source pin may not be a symlink"
            )
        path = unresolved.resolve(strict=True)
        if not path.is_file() or not path.is_relative_to(ROOT.resolve(strict=True)):
            raise StageSGenericRepresentativeEquivalenceError(
                f"{label} source pin is not a repository file"
            )
        expected_hash = pins[hash_key]
        if expected_hash != "DRAFT" and _sha256_file(path) != expected_hash:
            raise StageSGenericRepresentativeEquivalenceError(
                f"{label} source pin changed"
            )
    source = inspect.getsource(inspect.getmodule(_source_audit))
    _audit_import_tree(source, pins["forbidden_source_tokens"])
    script = (ROOT / pins["script_path"]).read_text(encoding="utf-8")
    _audit_import_tree(script, pins["forbidden_source_tokens"])


def _validate_spec_contract(spec: Mapping[str, Any]) -> None:
    future = spec.get("future_generic_stage_s")
    if not isinstance(future, Mapping) or (
        future.get("direction_ledger_type")
        != "StageSGenericResidualDirectionProofLedger"
        or future.get("direction_ledger_count") != 207
        or future.get("certificate_type")
        != "StageSGenericResidualTheoremCertificate"
        or future.get("clean_replay_type")
        != "StageSGenericResidualTheoremCleanReplay"
    ):
        raise StageSGenericRepresentativeEquivalenceError(
            "future generic Stage-S interface changed"
        )
    root_keys = (
        "all207_global_proof_root_sha256",
        "direction_ledger_artifact_root_sha256",
        "certificate_sha256",
        "clean_replay_sha256",
    )
    if type(future.get("promotion_authorized")) is not bool:
        raise StageSGenericRepresentativeEquivalenceError(
            "future generic promotion flag changed"
        )
    if future["promotion_authorized"] is False:
        if any(future.get(key) != "DRAFT_UNAUTHORIZED" for key in root_keys):
            raise StageSGenericRepresentativeEquivalenceError(
                "unpromoted generic input contains a formal root"
            )
    else:
        for key in root_keys:
            _require_hash(future.get(key), f"future generic {key}")
    if future.get("required_direction_ledger_payload_fields") != [
        "direction_index",
        "direction_map_sha256",
        "upstream_direction_sha256",
        "ordered_direction_row_proofs",
        "ordered_direction_row_proof_sha256s",
        "direction_ledger_sha256",
    ]:
        raise StageSGenericRepresentativeEquivalenceError(
            "future generic direction-ledger interface changed"
        )

    coordinate = spec.get("coordinate_bridge")
    coordinate_types = {
        "pretarget_type": "FullBasisAffineCandidateCurrentFormulaPreTargetFreeze",
        "known_vector_type": "FullBasisAffineCandidateCurrentFormulaKnownVector10724",
        "projection_type": "FullBasisAffineCandidateCurrentFormulaProjection1127",
        "kernel_coordinates_type": (
            "FullBasisAffineCandidateCurrentFormulaKernelCoordinates207"
        ),
        "certificate_type": (
            "FullBasisAffineCandidateCurrentFormulaCoordinateBridgeCertificate"
        ),
        "clean_replay_type": (
            "FullBasisAffineCandidateCurrentFormulaCoordinateBridgeCleanReplay"
        ),
    }
    if not isinstance(coordinate, Mapping) or any(
        coordinate.get(key) != value for key, value in coordinate_types.items()
    ):
        raise StageSGenericRepresentativeEquivalenceError(
            "coordinate five-object interface changed"
        )
    for key in (
        "stage_spec_scientific_sha256",
        "pretarget_sha256",
        "known_vector_sha256",
        "projection_sha256",
        "kernel_coordinates_sha256",
        "certificate_sha256",
        "clean_replay_sha256",
        "ordered_five_artifact_sha256s_sha256",
        "alpha_sha256",
        "alpha_records_sha256",
        "alpha_direction_records_sha256",
    ):
        _require_hash(coordinate.get(key), f"coordinate {key}")
    if (
        coordinate.get("kernel_dimension") != 207
        or coordinate.get("q_candidate_particular_vector_count") != 2
        or coordinate.get("alpha_sparse_record_count") != 15
        or coordinate.get("alpha_intercept_nonzero_count") != 15
        or coordinate.get("alpha_slope_nonzero_count") != 9
        or coordinate.get("alpha_active_direction_indices")
        != [14, 23, 28, 43, 72, 76, 81, 88, 94, 106, 140, 150, 164, 176, 177]
    ):
        raise StageSGenericRepresentativeEquivalenceError(
            "coordinate affine-kernel contract changed"
        )
    order = spec.get("direction_kernel_order_isomorphism")
    if not isinstance(order, Mapping) or (
        order.get("direction_count") != 207
        or order.get("mapping_mismatch_count") != 0
        or order.get("rule")
        != "stage_s_direction_d_equals_q_candidate_rational_vector_index_d_plus_2"
    ):
        raise StageSGenericRepresentativeEquivalenceError(
            "direction/kernel order contract changed"
        )
    artifact_plan = spec.get("artifact_plan")
    if artifact_plan != {
        "mapping_audit_type": MAPPING_AUDIT_TYPE,
        "alpha_composition_type": ALPHA_COMPOSITION_TYPE,
        "certificate_type": CERTIFICATE_TYPE,
        "clean_replay_type": CLEAN_REPLAY_TYPE,
        "formal_build_order": (
            "mapping_audit_then_alpha_witness_then_certificate_root_last"
        ),
        "formal_replay_order": "strict_rebuild_then_clean_replay_root_last",
        "content_addressed_create_once": True,
    }:
        raise StageSGenericRepresentativeEquivalenceError(
            "composition artifact plan changed"
        )
    execution = spec.get("execution")
    if not isinstance(execution, Mapping) or dict(execution) != {
        "default_store": False,
        "CLI_inspection_action": "--inspect-readiness",
        "CLI_formal_build_action": "--build-formal",
        "CLI_formal_replay_action": "--replay-formal",
        "programmatic_formal_write_authorization_default": False,
    }:
        raise StageSGenericRepresentativeEquivalenceError(
            "composition write-authorization boundary changed"
        )
    promotion = spec.get("formal_promotion_registry")
    build_keys = (
        "mapping_audit_sha256",
        "alpha_composition_sha256",
        "certificate_sha256",
    )
    if not isinstance(promotion, Mapping) or type(
        promotion.get("promotion_authorized")
    ) is not bool:
        raise StageSGenericRepresentativeEquivalenceError(
            "composition formal registry changed"
        )
    if promotion["promotion_authorized"] is False:
        if any(
            promotion.get(key) != "DRAFT_UNAUTHORIZED"
            for key in (*build_keys, "clean_replay_sha256")
        ):
            raise StageSGenericRepresentativeEquivalenceError(
                "unauthorized composition registry contains a formal root"
            )
    else:
        if future["promotion_authorized"] is not True:
            raise StageSGenericRepresentativeEquivalenceError(
                "composition promotion precedes generic Stage-S promotion"
            )
        for key in build_keys:
            _require_hash(promotion.get(key), f"composition registry {key}")
        clean_root = promotion.get("clean_replay_sha256")
        if clean_root != "DRAFT_PENDING_REPLAY":
            _require_hash(clean_root, "composition registry clean_replay_sha256")
    if future["promotion_authorized"] is False:
        expected_status = BLOCKED_STATUS
    elif promotion["promotion_authorized"] is False:
        expected_status = READY_STATUS
    elif promotion["clean_replay_sha256"] == "DRAFT_PENDING_REPLAY":
        expected_status = BUILD_STATUS
    else:
        expected_status = CERTIFIED_STATUS
    if spec.get("status") != expected_status:
        raise StageSGenericRepresentativeEquivalenceError(
            "composition promotion phase/status mismatch"
        )
    boundary = spec.get("claim_boundary")
    if not isinstance(boundary, Mapping) or (
        boundary.get("readiness_inspection_only") is not True
        or boundary.get("generic_representative_equivalence_certified") is not False
        or boundary.get("formal_CAS_written") is not False
    ):
        raise StageSGenericRepresentativeEquivalenceError(
            "readiness-only claim boundary changed"
        )


def load_spec(
    path: Path = DEFAULT_SPEC_PATH,
) -> tuple[dict[str, Any], str, str]:
    raw = path.read_bytes()
    try:
        spec = yaml.load(raw, Loader=_UniqueKeySafeLoader)
    except yaml.YAMLError as exc:
        raise StageSGenericRepresentativeEquivalenceError(
            "invalid or duplicate-key composition StageSpec YAML"
        ) from exc
    if not isinstance(spec, dict) or spec.get("stage_id") != STAGE_ID:
        raise StageSGenericRepresentativeEquivalenceError(
            "wrong or invalid composition StageSpec"
        )
    _validate_spec_contract(spec)
    _source_audit(spec)
    return spec, sha256(raw).hexdigest(), canonical_json_hash(
        _scientific_spec_view(spec)
    )


def _read_typed(
    root: Path, artifact_type: str, digest: str, spec_hash: str
) -> dict[str, Any]:
    digest = _require_hash(digest, artifact_type)
    artifact = read_artifact(
        root / artifact_type / f"{digest}.json",
        expected_content_hash=digest,
    )
    if (
        artifact.get("artifact_type") != artifact_type
        or artifact.get("spec_hash") != spec_hash
    ):
        raise StageSGenericRepresentativeEquivalenceError(
            f"typed artifact lineage changed for {artifact_type}"
        )
    return artifact


def _coordinate_mapping_audit(
    spec: Mapping[str, Any],
) -> dict[str, Any]:
    coordinate = spec["coordinate_bridge"]
    coordinate_root = (ROOT / coordinate["artifact_root"]).resolve(strict=True)
    coordinate_spec_hash = coordinate["stage_spec_scientific_sha256"]
    pretarget = _read_typed(
        coordinate_root,
        coordinate["pretarget_type"],
        coordinate["pretarget_sha256"],
        coordinate_spec_hash,
    )
    known = _read_typed(
        coordinate_root,
        coordinate["known_vector_type"],
        coordinate["known_vector_sha256"],
        coordinate_spec_hash,
    )
    projection = _read_typed(
        coordinate_root,
        coordinate["projection_type"],
        coordinate["projection_sha256"],
        coordinate_spec_hash,
    )
    kernel = _read_typed(
        coordinate_root,
        coordinate["kernel_coordinates_type"],
        coordinate["kernel_coordinates_sha256"],
        coordinate_spec_hash,
    )
    certificate = _read_typed(
        coordinate_root,
        coordinate["certificate_type"],
        coordinate["certificate_sha256"],
        coordinate_spec_hash,
    )
    clean = _read_typed(
        coordinate_root,
        coordinate["clean_replay_type"],
        coordinate["clean_replay_sha256"],
        coordinate_spec_hash,
    )
    ordered_five = [
        pretarget["content_hash"],
        known["content_hash"],
        projection["content_hash"],
        kernel["content_hash"],
        certificate["content_hash"],
    ]
    if (
        certificate["payload"].get("pretarget_freeze_artifact_sha256")
        != pretarget["content_hash"]
        or certificate["payload"].get("known_vector_10724_sha256")
        != known["content_hash"]
        or certificate["payload"].get("projection_1127_sha256")
        != projection["content_hash"]
        or certificate["payload"].get("kernel_coordinates_207_sha256")
        != kernel["content_hash"]
        or clean["payload"].get("ordered_five_artifact_sha256s")
        != ordered_five
        or canonical_json_hash(ordered_five)
        != coordinate["ordered_five_artifact_sha256s_sha256"]
        or clean["payload"].get("ordered_five_artifact_sha256s_sha256")
        != coordinate["ordered_five_artifact_sha256s_sha256"]
    ):
        raise StageSGenericRepresentativeEquivalenceError(
            "coordinate five-object root chain changed"
        )
    q_candidate = pretarget["payload"].get("q_candidate")
    if not isinstance(q_candidate, dict):
        raise StageSGenericRepresentativeEquivalenceError(
            "coordinate pretarget q-candidate changed"
        )
    rational_hashes = q_candidate.get("rational_vector_sha256s")
    dense_hashes = q_candidate.get("dense_vector_sha256s")
    if (
        not isinstance(rational_hashes, list)
        or not isinstance(dense_hashes, list)
        or len(rational_hashes) != 209
        or len(dense_hashes) != 209
    ):
        raise StageSGenericRepresentativeEquivalenceError(
            "coordinate q-candidate vector inventory changed"
        )
    kernel_payload = kernel["payload"]
    alpha_records = kernel_payload.get("records")
    if (
        kernel_payload.get("kernel_dimension") != coordinate["kernel_dimension"]
        or kernel_payload.get("alpha_sha256") != coordinate["alpha_sha256"]
        or kernel_payload.get("sparse_record_count")
        != coordinate["alpha_sparse_record_count"]
        or kernel_payload.get("records_sha256")
        != coordinate["alpha_records_sha256"]
        or canonical_json_hash(alpha_records)
        != coordinate["alpha_records_sha256"]
        or kernel_payload.get("intercept_nonzero_count")
        != coordinate["alpha_intercept_nonzero_count"]
        or kernel_payload.get("slope_nonzero_count")
        != coordinate["alpha_slope_nonzero_count"]
    ):
        raise StageSGenericRepresentativeEquivalenceError(
            "coordinate alpha artifact changed"
        )
    if (
        certificate["payload"].get("kernel_coordinates_207_sha256")
        != kernel["content_hash"]
        or certificate["payload"].get("alpha_sha256")
        != coordinate["alpha_sha256"]
        or clean["payload"].get("certificate_sha256")
        != certificate["content_hash"]
        or clean["payload"].get(
            "all_five_stored_artifacts_byte_identical_to_live_rebuild"
        )
        is not True
    ):
        raise StageSGenericRepresentativeEquivalenceError(
            "coordinate certificate/clean closure changed"
        )

    order = spec["direction_kernel_order_isomorphism"]
    stage_a_root = (ROOT / order["stage_a_artifact_root"]).resolve(strict=True)
    residual_root = (ROOT / order["residual_artifact_root"]).resolve(strict=True)
    batch = _read_typed(
        stage_a_root,
        order["stage_a_batch_type"],
        order["stage_a_batch_sha256"],
        order["stage_a_spec_sha256"],
    )
    map_hashes = batch["payload"].get("direction_scalar_map_sha256s")
    if not isinstance(map_hashes, list) or len(map_hashes) != 207:
        raise StageSGenericRepresentativeEquivalenceError(
            "Stage-A direction-map inventory changed"
        )
    mapping_records = []
    for direction_index, map_hash in enumerate(map_hashes):
        direction_map = _read_typed(
            stage_a_root,
            order["stage_a_direction_map_type"],
            map_hash,
            order["stage_a_spec_sha256"],
        )
        map_payload = direction_map["payload"]
        upstream_hash = map_payload.get("upstream_direction_sha256")
        direction = _read_typed(
            residual_root,
            order["residual_direction_type"],
            upstream_hash,
            order["residual_spec_sha256"],
        )
        payload = direction["payload"]
        rational_index = direction_index + coordinate[
            "q_candidate_particular_vector_count"
        ]
        record = {
            "direction_index": direction_index,
            "direction_map_sha256": map_hash,
            "upstream_direction_sha256": upstream_hash,
            "free_coordinate_index": payload.get("free_coordinate_index"),
            "Q_Dspin_kernel_vector_sha256": payload.get(
                "Q_Dspin_kernel_vector_sha256"
            ),
            "Q_Dspin_dense_rational_vector_sha256": payload.get(
                "Q_Dspin_dense_rational_vector_sha256"
            ),
            "q_candidate_rational_vector_index": rational_index,
            "q_candidate_rational_vector_sha256": rational_hashes[rational_index],
            "q_candidate_dense_vector_sha256": dense_hashes[rational_index],
        }
        if (
            map_payload.get("direction_index") != direction_index
            or payload.get("direction_index") != direction_index
            or record["Q_Dspin_kernel_vector_sha256"]
            != record["q_candidate_rational_vector_sha256"]
            or record["Q_Dspin_dense_rational_vector_sha256"]
            != record["q_candidate_dense_vector_sha256"]
        ):
            raise StageSGenericRepresentativeEquivalenceError(
                f"direction/kernel mapping mismatch at {direction_index}"
            )
        mapping_records.append(record)
    if (
        canonical_json_hash(mapping_records) != order["mapping_records_sha256"]
        or canonical_json_hash(
            [record["free_coordinate_index"] for record in mapping_records]
        )
        != order["free_coordinate_records_sha256"]
        or canonical_json_hash(
            [record["upstream_direction_sha256"] for record in mapping_records]
        )
        != order["ordered_upstream_direction_sha256s_sha256"]
        or canonical_json_hash(map_hashes)
        != order["ordered_direction_map_sha256s_sha256"]
    ):
        raise StageSGenericRepresentativeEquivalenceError(
            "direction/kernel mapping commitment changed"
        )
    alpha_direction_records = []
    seen_kernel_indices = set()
    for alpha_record in alpha_records:
        kernel_index = alpha_record.get("kernel_index")
        if (
            type(kernel_index) is not int
            or not 0 <= kernel_index < 207
            or kernel_index in seen_kernel_indices
            or alpha_record.get("free_coordinate_index")
            != mapping_records[kernel_index]["free_coordinate_index"]
        ):
            raise StageSGenericRepresentativeEquivalenceError(
                "alpha record left the ordered direction/kernel interface"
            )
        seen_kernel_indices.add(kernel_index)
        alpha_direction_records.append(
            {
                **alpha_record,
                "direction_index": kernel_index,
                "direction_map_sha256": mapping_records[kernel_index][
                    "direction_map_sha256"
                ],
                "upstream_direction_sha256": mapping_records[kernel_index][
                    "upstream_direction_sha256"
                ],
                "Q_Dspin_kernel_vector_sha256": mapping_records[kernel_index][
                    "Q_Dspin_kernel_vector_sha256"
                ],
            }
        )
    if (
        canonical_json_hash(alpha_direction_records)
        != coordinate["alpha_direction_records_sha256"]
        or sorted(seen_kernel_indices)
        != coordinate["alpha_active_direction_indices"]
    ):
        raise StageSGenericRepresentativeEquivalenceError(
            "alpha/direction composition commitment changed"
        )
    return {
        "coordinate_ordered_five_artifact_sha256s": ordered_five,
        "coordinate_ordered_five_artifact_sha256s_sha256": (
            canonical_json_hash(ordered_five)
        ),
        "coordinate_certificate_sha256": certificate["content_hash"],
        "coordinate_clean_replay_sha256": clean["content_hash"],
        "kernel_coordinates_sha256": kernel["content_hash"],
        "alpha_sha256": coordinate["alpha_sha256"],
        "alpha_records_sha256": coordinate["alpha_records_sha256"],
        "alpha_direction_records": alpha_direction_records,
        "alpha_direction_records_sha256": canonical_json_hash(
            alpha_direction_records
        ),
        "alpha_active_direction_indices": sorted(seen_kernel_indices),
        "direction_kernel_mapping_records": mapping_records,
        "direction_kernel_mapping_records_sha256": canonical_json_hash(
            mapping_records
        ),
    }


def _validate_direction_ledger(
    payload: Mapping[str, Any],
    mapping_record: Mapping[str, Any],
) -> None:
    required = {
        "direction_index",
        "direction_map_sha256",
        "upstream_direction_sha256",
        "ordered_direction_row_proofs",
        "ordered_direction_row_proof_sha256s",
        "direction_ledger_sha256",
    }
    if not required.issubset(payload):
        raise StageSGenericRepresentativeEquivalenceError(
            "generic direction ledger interface is incomplete"
        )
    entries = payload["ordered_direction_row_proofs"]
    hashes = payload["ordered_direction_row_proof_sha256s"]
    ledger_core = {
        key: payload[key]
        for key in (
            "direction_index",
            "direction_map_sha256",
            "upstream_direction_sha256",
            "non_scaleless_row_count",
            "ordered_direction_row_proofs",
            "ordered_direction_row_proof_sha256s",
            "all_direction_rows_zero",
        )
    }
    if (
        payload["direction_index"] != mapping_record["direction_index"]
        or payload["direction_map_sha256"]
        != mapping_record["direction_map_sha256"]
        or payload["upstream_direction_sha256"]
        != mapping_record["upstream_direction_sha256"]
        or payload.get("direction_is_an_external_coefficient_lane") is not True
        or payload.get("all_direction_rows_zero") is not True
        or not isinstance(entries, list)
        or not isinstance(hashes, list)
        or len(entries) != len(hashes)
        or payload.get("non_scaleless_row_count") != len(entries)
        or canonical_json_hash(ledger_core) != payload["direction_ledger_sha256"]
    ):
        raise StageSGenericRepresentativeEquivalenceError(
            "generic direction ledger lineage/root changed"
        )
    for position, (entry, entry_hash) in enumerate(zip(entries, hashes)):
        if not isinstance(entry, dict):
            raise StageSGenericRepresentativeEquivalenceError(
                "generic direction row is not an object"
            )
        core = dict(entry)
        claimed = core.pop("direction_row_proof_sha256", None)
        if (
            entry_hash != claimed
            or canonical_json_hash(core) != claimed
            or entry.get("direction_row_position") != position
            or entry.get("direction_index") != payload["direction_index"]
            or entry.get("coefficient_lane_index") != payload["direction_index"]
            or entry.get("all_243_ZZ_polynomial_coefficients_zero") is not True
        ):
            raise StageSGenericRepresentativeEquivalenceError(
                "generic direction row proof changed"
            )


def _future_generic_audit(
    spec: Mapping[str, Any], coordinate_audit: Mapping[str, Any]
) -> dict[str, Any] | None:
    generic = spec["future_generic_stage_s"]
    if generic["promotion_authorized"] is False:
        return None
    root = (ROOT / generic["artifact_root"]).resolve(strict=True)
    certificate = _read_typed(
        root,
        generic["certificate_type"],
        generic["certificate_sha256"],
        generic["stage_spec_scientific_sha256"],
    )
    clean = _read_typed(
        root,
        generic["clean_replay_type"],
        generic["clean_replay_sha256"],
        generic["stage_spec_scientific_sha256"],
    )
    payload = certificate["payload"]
    ledger_hashes = payload.get("ordered_direction_ledger_artifact_sha256s")
    if (
        payload.get("all207_global_proof_root_sha256")
        != generic["all207_global_proof_root_sha256"]
        or payload.get("direction_ledger_artifact_root_sha256")
        != generic["direction_ledger_artifact_root_sha256"]
        or payload.get("direction_ledger_artifact_count") != 207
        or not isinstance(ledger_hashes, list)
        or len(ledger_hashes) != 207
        or canonical_json_hash(ledger_hashes)
        != generic["direction_ledger_artifact_root_sha256"]
        or payload.get("nonzero_generic_residual_coefficient_count") != 0
        or payload.get("all_direct_non_scaleless_coefficients_zero_over_ZZ")
        is not True
        or payload.get("all_remaining_direct_rows_are_registered_route_scaleless")
        is not True
        or payload.get("all_blocked_support_is_bound_to_upstream_P_LSZ")
        is not True
    ):
        raise StageSGenericRepresentativeEquivalenceError(
            "generic Stage-S certificate payload changed"
        )
    mapping = coordinate_audit["direction_kernel_mapping_records"]
    ledger_payload_commitments = []
    for direction_index, ledger_hash in enumerate(ledger_hashes):
        ledger = _read_typed(
            root,
            generic["direction_ledger_type"],
            ledger_hash,
            generic["stage_spec_scientific_sha256"],
        )
        _validate_direction_ledger(ledger["payload"], mapping[direction_index])
        ledger_payload_commitments.append(
            ledger["payload"]["direction_ledger_sha256"]
        )
    if (
        clean["payload"].get("certificate_sha256")
        != certificate["content_hash"]
        or clean["payload"].get(
            "all_207_direction_ledgers_rebuilt_byte_identical"
        )
        is not True
        or clean["payload"].get("certificate_rebuilt_byte_identical") is not True
    ):
        raise StageSGenericRepresentativeEquivalenceError(
            "generic Stage-S clean replay changed"
        )
    return {
        "generic_certificate_sha256": certificate["content_hash"],
        "generic_clean_replay_sha256": clean["content_hash"],
        "ordered_direction_ledger_artifact_sha256s": list(ledger_hashes),
        "ordered_direction_ledger_artifact_sha256s_sha256": (
            canonical_json_hash(ledger_hashes)
        ),
        "all207_global_proof_root_sha256": payload[
            "all207_global_proof_root_sha256"
        ],
        "direction_ledger_artifact_root_sha256": payload[
            "direction_ledger_artifact_root_sha256"
        ],
        "direction_ledger_payload_commitments_sha256": canonical_json_hash(
            ledger_payload_commitments
        ),
        "all_207_ordered_kernel_directions_generic_stage_s_zero": True,
    }


def _strict_live_composition_inputs(
    spec: Mapping[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Reopen both registered proof chains without invoking a proof backend."""

    if spec["future_generic_stage_s"]["promotion_authorized"] is not True:
        raise StageSGenericRepresentativeEquivalenceError(
            "generic Stage-S formal roots are not authorized"
        )
    coordinate = _coordinate_mapping_audit(spec)
    generic = _future_generic_audit(spec, coordinate)
    if generic is None:  # pragma: no cover - guarded before the live reads
        raise StageSGenericRepresentativeEquivalenceError(
            "generic Stage-S formal roots are not live"
        )
    return coordinate, generic


def build_generic_representative_equivalence_artifacts(
    spec: Mapping[str, Any],
    spec_hash: str,
    coordinate_audit: Mapping[str, Any],
    generic_audit: Mapping[str, Any],
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Construct the deterministic three-object composition chain in memory."""

    spec_hash = _require_hash(spec_hash, "composition scientific StageSpec")
    mapping_records = coordinate_audit.get(
        "direction_kernel_mapping_records"
    )
    alpha_records = coordinate_audit.get("alpha_direction_records")
    coordinate_five = coordinate_audit.get(
        "coordinate_ordered_five_artifact_sha256s"
    )
    ledger_hashes = generic_audit.get(
        "ordered_direction_ledger_artifact_sha256s"
    )
    active_indices = coordinate_audit.get("alpha_active_direction_indices")
    if (
        not isinstance(mapping_records, list)
        or len(mapping_records) != 207
        or canonical_json_hash(mapping_records)
        != coordinate_audit.get("direction_kernel_mapping_records_sha256")
        or not isinstance(alpha_records, list)
        or len(alpha_records) != 15
        or canonical_json_hash(alpha_records)
        != coordinate_audit.get("alpha_direction_records_sha256")
        or not isinstance(active_indices, list)
        or active_indices != spec["coordinate_bridge"]["alpha_active_direction_indices"]
        or not isinstance(coordinate_five, list)
        or len(coordinate_five) != 5
        or canonical_json_hash(coordinate_five)
        != coordinate_audit.get(
            "coordinate_ordered_five_artifact_sha256s_sha256"
        )
        or not isinstance(ledger_hashes, list)
        or len(ledger_hashes) != 207
        or len(set(ledger_hashes)) != 207
        or canonical_json_hash(ledger_hashes)
        != generic_audit.get(
            "ordered_direction_ledger_artifact_sha256s_sha256"
        )
        or generic_audit.get(
            "all_207_ordered_kernel_directions_generic_stage_s_zero"
        )
        is not True
    ):
        raise StageSGenericRepresentativeEquivalenceError(
            "fresh composition input inventory changed"
        )
    for digest in [*coordinate_five, *ledger_hashes]:
        _require_hash(digest, "fresh composition input")
    if [record.get("direction_index") for record in mapping_records] != list(
        range(207)
    ):
        raise StageSGenericRepresentativeEquivalenceError(
            "fresh direction/kernel order changed"
        )
    if [record.get("direction_index") for record in alpha_records] != active_indices:
        raise StageSGenericRepresentativeEquivalenceError(
            "fresh alpha/direction order changed"
        )

    mapping_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": CERTIFIED_STATUS,
        "direction_count": 207,
        "mapping_rule": spec["direction_kernel_order_isomorphism"]["rule"],
        "mapping_mismatch_count": 0,
        "direction_kernel_mapping_records": list(mapping_records),
        "direction_kernel_mapping_records_sha256": coordinate_audit[
            "direction_kernel_mapping_records_sha256"
        ],
        "coordinate_ordered_five_artifact_sha256s": list(coordinate_five),
        "coordinate_ordered_five_artifact_sha256s_sha256": coordinate_audit[
            "coordinate_ordered_five_artifact_sha256s_sha256"
        ],
        "coordinate_clean_replay_sha256": coordinate_audit[
            "coordinate_clean_replay_sha256"
        ],
        "ordered_generic_direction_ledger_sha256s": list(ledger_hashes),
        "ordered_generic_direction_ledger_sha256s_sha256": generic_audit[
            "ordered_direction_ledger_artifact_sha256s_sha256"
        ],
        "generic_direction_ledger_count": 207,
        "generic_certificate_sha256": generic_audit[
            "generic_certificate_sha256"
        ],
        "generic_clean_replay_sha256": generic_audit[
            "generic_clean_replay_sha256"
        ],
        "all_207_mapping_records_live_reopened": True,
        "all_207_generic_direction_ledgers_live_reopened": True,
        "finite_field_or_PIT_used": False,
    }
    mapping_upstreams = [
        *coordinate_five,
        coordinate_audit["coordinate_clean_replay_sha256"],
        *ledger_hashes,
        generic_audit["generic_certificate_sha256"],
        generic_audit["generic_clean_replay_sha256"],
        spec["direction_kernel_order_isomorphism"]["stage_a_batch_sha256"],
    ]
    mapping = make_artifact(
        artifact_type=MAPPING_AUDIT_TYPE,
        spec_hash=spec_hash,
        payload=mapping_payload,
        upstream_hashes=mapping_upstreams,
    )

    active_ledger_hashes = [ledger_hashes[index] for index in active_indices]
    alpha_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": CERTIFIED_STATUS,
        "mapping_audit_sha256": mapping["content_hash"],
        "alpha_sha256": coordinate_audit["alpha_sha256"],
        "alpha_direction_records": list(alpha_records),
        "alpha_direction_records_sha256": coordinate_audit[
            "alpha_direction_records_sha256"
        ],
        "alpha_active_direction_indices": list(active_indices),
        "alpha_active_direction_count": 15,
        "alpha_active_generic_direction_ledger_sha256s": active_ledger_hashes,
        "alpha_active_generic_direction_ledger_sha256s_sha256": (
            canonical_json_hash(active_ledger_hashes)
        ),
        "affine_identity": spec["composition_theorem"]["affine_identity"],
        "known_alpha_composition_is_stage_s_zero": True,
        "all_207_kernel_directions_are_stage_s_zero": True,
        "linearity_over_Q_of_D_spin_applied_exactly": True,
        "finite_field_or_PIT_used": False,
    }
    alpha = make_artifact(
        artifact_type=ALPHA_COMPOSITION_TYPE,
        spec_hash=spec_hash,
        payload=alpha_payload,
        upstream_hashes=[
            mapping["content_hash"],
            coordinate_audit["kernel_coordinates_sha256"],
            generic_audit["generic_certificate_sha256"],
            *active_ledger_hashes,
        ],
    )

    capability_core = {
        "stage_id": STAGE_ID,
        "mapping_audit_sha256": mapping["content_hash"],
        "alpha_composition_sha256": alpha["content_hash"],
        "coordinate_certificate_sha256": coordinate_audit[
            "coordinate_certificate_sha256"
        ],
        "coordinate_clean_replay_sha256": coordinate_audit[
            "coordinate_clean_replay_sha256"
        ],
        "generic_certificate_sha256": generic_audit[
            "generic_certificate_sha256"
        ],
        "generic_clean_replay_sha256": generic_audit[
            "generic_clean_replay_sha256"
        ],
        "all207_global_proof_root_sha256": generic_audit[
            "all207_global_proof_root_sha256"
        ],
        "direction_ledger_artifact_root_sha256": generic_audit[
            "direction_ledger_artifact_root_sha256"
        ],
        "known_representative_stage_s_equivalent_to_affine_particular": True,
        "arbitrary_Q_of_D_spin_kernel_linear_combination_is_stage_s_zero": True,
        "all_representatives_in_frozen_affine_family_are_stage_s_equivalent": True,
        "finite_field_or_PIT_used": False,
    }
    certificate_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": CERTIFIED_STATUS,
        **capability_core,
        "composition_capability_sha256": canonical_json_hash(capability_core),
        "generic_affine_family_direction_count": 207,
        "known_alpha_active_direction_count": 15,
        "coordinate_bridge_recomputed": False,
        "generic_stage_s_backend_recomputed": False,
        "registered_artifacts_only": True,
        "representative_equivalence_within_frozen_affine_family_certified": True,
        "prescription_equivalence_certified": False,
        "full_numerator_certified": False,
        "amplitude_or_integration_certified": False,
    }
    certificate = make_artifact(
        artifact_type=CERTIFICATE_TYPE,
        spec_hash=spec_hash,
        payload=certificate_payload,
        upstream_hashes=[
            mapping["content_hash"],
            alpha["content_hash"],
            coordinate_audit["coordinate_certificate_sha256"],
            coordinate_audit["coordinate_clean_replay_sha256"],
            generic_audit["generic_certificate_sha256"],
            generic_audit["generic_clean_replay_sha256"],
        ],
    )
    return mapping, alpha, certificate


def _artifact_bytes(artifact: Mapping[str, Any]) -> bytes:
    verify_artifact(artifact)
    return canonical_json_bytes(dict(artifact)) + b"\n"


def _atomic_create_once(path: Path, encoded: bytes) -> bool:
    """Atomically create immutable bytes; return false for an identical file."""

    if path.is_symlink():
        raise StageSGenericRepresentativeEquivalenceError(
            f"create-once path is a symlink: {path}"
        )
    if path.exists():
        if not path.is_file() or path.read_bytes() != encoded:
            raise StageSGenericRepresentativeEquivalenceError(
                f"create-once conflict at {path}"
            )
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.parent.is_symlink():
        raise StageSGenericRepresentativeEquivalenceError(
            f"create-once parent is a symlink: {path.parent}"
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
                raise StageSGenericRepresentativeEquivalenceError(
                    f"create-once conflict at {path}"
                )
            return False
    finally:
        temporary.unlink(missing_ok=True)


def _artifact_path(root: Path, artifact: Mapping[str, Any]) -> Path:
    digest = _require_hash(artifact.get("content_hash"), "formal artifact")
    return root / str(artifact["artifact_type"]) / f"{digest}.json"


def _formal_inventory(root: Path) -> tuple[str, ...]:
    """Return a strict recursive inventory and reject path indirection."""

    if not root.exists():
        return ()
    if root.is_symlink() or not root.is_dir():
        raise StageSGenericRepresentativeEquivalenceError(
            "formal artifact root is not a real directory"
        )
    allowed_directories = {
        MAPPING_AUDIT_TYPE,
        ALPHA_COMPOSITION_TYPE,
        CERTIFICATE_TYPE,
        CLEAN_REPLAY_TYPE,
    }
    files: list[str] = []
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise StageSGenericRepresentativeEquivalenceError(
                "formal artifact inventory contains a symlink"
            )
        relative = path.relative_to(root).as_posix()
        if path.is_dir():
            if len(path.relative_to(root).parts) != 1 or path.name not in allowed_directories:
                raise StageSGenericRepresentativeEquivalenceError(
                    f"unexpected formal artifact directory: {relative}"
                )
        elif path.is_file():
            files.append(relative)
        else:
            raise StageSGenericRepresentativeEquivalenceError(
                f"unexpected formal artifact inventory entry: {relative}"
            )
    return tuple(files)


def _validate_root_last_prefix(
    root: Path,
    artifacts: Sequence[Mapping[str, Any]],
    *,
    required_prefix_length: int | None = None,
) -> int:
    paths = [_artifact_path(root, artifact) for artifact in artifacts]
    expected_relatives = [path.relative_to(root).as_posix() for path in paths]
    inventory = _formal_inventory(root)
    unexpected = sorted(set(inventory) - set(expected_relatives))
    if unexpected:
        raise StageSGenericRepresentativeEquivalenceError(
            f"formal artifact inventory contains unexpected files: {unexpected}"
        )
    present = [relative in inventory for relative in expected_relatives]
    prefix_length = 0
    while prefix_length < len(present) and present[prefix_length]:
        prefix_length += 1
    if any(present[prefix_length:]):
        raise StageSGenericRepresentativeEquivalenceError(
            "formal artifact root is not a root-last prefix"
        )
    if required_prefix_length is not None and prefix_length != required_prefix_length:
        raise StageSGenericRepresentativeEquivalenceError(
            "formal artifact inventory does not match the registered prefix"
        )
    return prefix_length


def _tree_snapshot(root: Path) -> tuple[tuple[Any, ...], ...]:
    """Snapshot bytes and metadata used to prove a registered replay is zero-write."""

    if not root.exists():
        return ()
    _formal_inventory(root)
    snapshot: list[tuple[Any, ...]] = []
    for path in sorted(root.rglob("*")):
        stat = path.stat()
        relative = path.relative_to(root).as_posix()
        if path.is_dir():
            snapshot.append(("dir", relative, stat.st_mode, stat.st_mtime_ns))
        else:
            snapshot.append(
                (
                    "file",
                    relative,
                    stat.st_mode,
                    stat.st_size,
                    stat.st_mtime_ns,
                    sha256(path.read_bytes()).hexdigest(),
                )
            )
    return tuple(snapshot)


def _validate_registered_build_roots(
    promotion: Mapping[str, Any],
    artifacts: Sequence[Mapping[str, Any]],
    *,
    required: bool,
) -> None:
    keys = (
        "mapping_audit_sha256",
        "alpha_composition_sha256",
        "certificate_sha256",
    )
    if promotion.get("promotion_authorized") is not True:
        if required:
            raise StageSGenericRepresentativeEquivalenceError(
                "composition formal build roots are not authorized"
            )
        return
    for key, artifact in zip(keys, artifacts):
        registered = _require_hash(promotion.get(key), f"composition registry {key}")
        if registered != artifact["content_hash"]:
            raise StageSGenericRepresentativeEquivalenceError(
                f"composition registry {key} differs from fresh reconstruction"
            )


def promote_generic_representative_equivalence_composition(
    spec: Mapping[str, Any],
    spec_hash: str,
    *,
    artifact_root: Path = DEFAULT_ARTIFACT_ROOT,
    formal_write_authorized: bool = False,
) -> dict[str, Any]:
    """Build the three formal objects; all programmatic writes are opt-in."""

    if formal_write_authorized is not True:
        raise StageSGenericRepresentativeEquivalenceError(
            "formal build requires explicit write authorization"
        )
    coordinate, generic = _strict_live_composition_inputs(spec)
    artifacts = build_generic_representative_equivalence_artifacts(
        spec, spec_hash, coordinate, generic
    )
    _validate_registered_build_roots(
        spec["formal_promotion_registry"], artifacts, required=False
    )
    root = artifact_root.resolve(strict=False)
    before = _tree_snapshot(root)
    prefix_length = _validate_root_last_prefix(root, artifacts)
    created = []
    for index in range(prefix_length, len(artifacts)):
        path = _artifact_path(root, artifacts[index])
        created.append(_atomic_create_once(path, _artifact_bytes(artifacts[index])))
        _validate_root_last_prefix(
            root, artifacts, required_prefix_length=index + 1
        )
    after = _tree_snapshot(root)
    return {
        "ok": True,
        "stage_id": STAGE_ID,
        "status": BUILD_STATUS,
        "mapping_audit_sha256": artifacts[0]["content_hash"],
        "alpha_composition_sha256": artifacts[1]["content_hash"],
        "certificate_sha256": artifacts[2]["content_hash"],
        "formal_artifact_count": 3,
        "root_last_order_verified": True,
        "formal_CAS_written": any(created),
        "idempotent_zero_write": before == after,
    }


def _reopen_composition_build(
    root: Path,
    artifacts: Sequence[Mapping[str, Any]],
    *,
    registered_clean_sha256: str | None = None,
) -> None:
    expected = {
        _artifact_path(root, artifact).relative_to(root).as_posix()
        for artifact in artifacts
    }
    if registered_clean_sha256 is not None:
        registered_clean_sha256 = _require_hash(
            registered_clean_sha256, "registered clean replay"
        )
        expected.add(
            (
                Path(CLEAN_REPLAY_TYPE)
                / f"{registered_clean_sha256}.json"
            ).as_posix()
        )
    if set(_formal_inventory(root)) != expected:
        raise StageSGenericRepresentativeEquivalenceError(
            "formal artifact inventory does not match the registered chain"
        )
    for artifact in artifacts:
        stored = _read_typed(
            root,
            artifact["artifact_type"],
            artifact["content_hash"],
            artifact["spec_hash"],
        )
        if canonical_json_bytes(stored) != canonical_json_bytes(dict(artifact)):
            raise StageSGenericRepresentativeEquivalenceError(
                "stored composition build differs from fresh reconstruction"
            )


def replay_and_promote_generic_representative_equivalence_composition(
    spec: Mapping[str, Any],
    spec_hash: str,
    certificate_sha256: str,
    *,
    artifact_root: Path = DEFAULT_ARTIFACT_ROOT,
    formal_write_authorized: bool = False,
) -> dict[str, Any]:
    """Freshly reopen all inputs and append the clean object root last."""

    if formal_write_authorized is not True:
        raise StageSGenericRepresentativeEquivalenceError(
            "formal replay requires explicit write authorization"
        )
    certificate_sha256 = _require_hash(certificate_sha256, "composition certificate")
    promotion = spec["formal_promotion_registry"]
    if (
        promotion.get("promotion_authorized") is not True
        or promotion.get("certificate_sha256") != certificate_sha256
    ):
        raise StageSGenericRepresentativeEquivalenceError(
            "formal replay certificate is not authorized by StageSpec"
        )
    root = artifact_root.resolve(strict=True)
    before = _tree_snapshot(root)

    # This call reopens the generic certificate, its clean replay and all 207
    # ledgers, plus the affine coordinate chain.  No cached build object is used.
    coordinate, generic = _strict_live_composition_inputs(spec)
    build_artifacts = build_generic_representative_equivalence_artifacts(
        spec, spec_hash, coordinate, generic
    )
    _validate_registered_build_roots(promotion, build_artifacts, required=True)
    if build_artifacts[2]["content_hash"] != certificate_sha256:
        raise StageSGenericRepresentativeEquivalenceError(
            "fresh composition certificate differs from requested root"
        )
    registered_clean_before_replay = promotion.get("clean_replay_sha256")
    _reopen_composition_build(
        root,
        build_artifacts,
        registered_clean_sha256=(
            None
            if registered_clean_before_replay == "DRAFT_PENDING_REPLAY"
            else registered_clean_before_replay
        ),
    )

    clean_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": CERTIFIED_STATUS,
        "mapping_audit_sha256": build_artifacts[0]["content_hash"],
        "alpha_composition_sha256": build_artifacts[1]["content_hash"],
        "certificate_sha256": build_artifacts[2]["content_hash"],
        "fresh_coordinate_ordered_five_artifact_sha256s_sha256": coordinate[
            "coordinate_ordered_five_artifact_sha256s_sha256"
        ],
        "fresh_coordinate_clean_replay_sha256": coordinate[
            "coordinate_clean_replay_sha256"
        ],
        "fresh_generic_direction_ledger_artifact_root_sha256": generic[
            "direction_ledger_artifact_root_sha256"
        ],
        "fresh_generic_certificate_sha256": generic[
            "generic_certificate_sha256"
        ],
        "fresh_generic_clean_replay_sha256": generic[
            "generic_clean_replay_sha256"
        ],
        "all_207_generic_direction_ledgers_strictly_reopened": True,
        "generic_certificate_and_clean_replay_strictly_reopened": True,
        "coordinate_five_object_chain_strictly_reopened": True,
        "coordinate_clean_replay_strictly_reopened": True,
        "all_three_composition_build_objects_rebuilt_byte_identical": True,
        "formal_CAS_root_written_last": True,
        "finite_field_or_PIT_used": False,
    }
    clean = make_artifact(
        artifact_type=CLEAN_REPLAY_TYPE,
        spec_hash=spec_hash,
        payload=clean_payload,
        upstream_hashes=[
            *(artifact["content_hash"] for artifact in build_artifacts),
            *coordinate["coordinate_ordered_five_artifact_sha256s"],
            coordinate["coordinate_clean_replay_sha256"],
            *generic["ordered_direction_ledger_artifact_sha256s"],
            generic["generic_certificate_sha256"],
            generic["generic_clean_replay_sha256"],
        ],
    )
    registered_clean = promotion.get("clean_replay_sha256")
    full_chain = (*build_artifacts, clean)
    if registered_clean == "DRAFT_PENDING_REPLAY":
        _validate_root_last_prefix(root, full_chain, required_prefix_length=3)
        _atomic_create_once(_artifact_path(root, clean), _artifact_bytes(clean))
        _validate_root_last_prefix(root, full_chain, required_prefix_length=4)
        zero_write = False
    else:
        registered_clean = _require_hash(
            registered_clean, "composition registry clean_replay_sha256"
        )
        if registered_clean != clean["content_hash"]:
            raise StageSGenericRepresentativeEquivalenceError(
                "registered clean replay differs from fresh reconstruction"
            )
        _validate_root_last_prefix(root, full_chain, required_prefix_length=4)
        stored_clean = _read_typed(
            root, CLEAN_REPLAY_TYPE, clean["content_hash"], spec_hash
        )
        if canonical_json_bytes(stored_clean) != canonical_json_bytes(clean):
            raise StageSGenericRepresentativeEquivalenceError(
                "stored clean replay differs from fresh reconstruction"
            )
        zero_write = before == _tree_snapshot(root)
        if not zero_write:
            raise StageSGenericRepresentativeEquivalenceError(
                "registered formal replay changed the public artifact tree"
            )
    return {
        "ok": True,
        "stage_id": STAGE_ID,
        "status": CERTIFIED_STATUS,
        "certificate_sha256": certificate_sha256,
        "clean_replay_sha256": clean["content_hash"],
        "generic_direction_ledger_count": 207,
        "coordinate_chain_artifact_count": 5,
        "root_last_order_verified": True,
        "registered_replay_zero_write": zero_write,
        "formal_CAS_written": registered_clean == "DRAFT_PENDING_REPLAY",
    }


def inspect_generic_representative_equivalence_readiness(
    spec_path: Path = DEFAULT_SPEC_PATH,
) -> dict[str, Any]:
    spec, raw_hash, scientific_hash = load_spec(spec_path)
    coordinate_audit = _coordinate_mapping_audit(spec)
    generic_audit = _future_generic_audit(spec, coordinate_audit)
    if generic_audit is None:
        return {
            "ok": True,
            "stage_id": STAGE_ID,
            "status": BLOCKED_STATUS,
            "stage_spec_raw_sha256": raw_hash,
            "stage_spec_scientific_sha256": scientific_hash,
            "coordinate_bridge_and_alpha_live_validated": True,
            "direction_kernel_mapping_count": 207,
            "direction_kernel_mapping_records_sha256": coordinate_audit[
                "direction_kernel_mapping_records_sha256"
            ],
            "alpha_direction_records_sha256": coordinate_audit[
                "alpha_direction_records_sha256"
            ],
            "alpha_active_direction_indices": coordinate_audit[
                "alpha_active_direction_indices"
            ],
            "missing_formal_inputs": [
                "207 generic direction ledger artifacts",
                "generic Stage-S theorem certificate",
                "generic Stage-S clean replay",
            ],
            "ready_for_future_formal_composition": False,
            "generic_representative_equivalence_claimed": False,
            "formal_CAS_written": False,
        }
    capability_core = {
        "stage_id": STAGE_ID,
        "coordinate_certificate_sha256": coordinate_audit[
            "coordinate_certificate_sha256"
        ],
        "coordinate_clean_replay_sha256": coordinate_audit[
            "coordinate_clean_replay_sha256"
        ],
        "alpha_sha256": coordinate_audit["alpha_sha256"],
        "alpha_direction_records_sha256": coordinate_audit[
            "alpha_direction_records_sha256"
        ],
        "direction_kernel_mapping_records_sha256": coordinate_audit[
            "direction_kernel_mapping_records_sha256"
        ],
        **generic_audit,
        "arbitrary_Q_of_D_spin_kernel_linear_combination_is_stage_s_zero": True,
        "finite_field_or_PIT_used": False,
    }
    return {
        "ok": True,
        "stage_id": STAGE_ID,
        "status": READY_STATUS,
        "stage_spec_raw_sha256": raw_hash,
        "stage_spec_scientific_sha256": scientific_hash,
        **capability_core,
        "composition_capability_sha256": canonical_json_hash(capability_core),
        "ready_for_future_formal_composition": True,
        "generic_representative_equivalence_claimed": False,
        "formal_CAS_written": False,
    }


__all__ = [
    "ALPHA_COMPOSITION_TYPE",
    "BLOCKED_STATUS",
    "BUILD_STATUS",
    "CERTIFICATE_TYPE",
    "CERTIFIED_STATUS",
    "CLEAN_REPLAY_TYPE",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_SPEC_PATH",
    "MAPPING_AUDIT_TYPE",
    "READY_STATUS",
    "StageSGenericRepresentativeEquivalenceError",
    "build_generic_representative_equivalence_artifacts",
    "inspect_generic_representative_equivalence_readiness",
    "load_spec",
    "promote_generic_representative_equivalence_composition",
    "replay_and_promote_generic_representative_equivalence_composition",
]
