"""Fail-closed physical support of the frozen affine particular vectors.

Only the exact Q[D_spin] affine intercept and slope are opened.  Their
R_12345 physical-source images are transcribed with the frozen regular map and
committed before the residual descriptor dictionary is opened.  The current
dictionary is incomplete for that image, so this module may publish only a
coverage blocker; support chunks, a support certificate, and a clean-replay
artifact are reserved for a later descriptor-extension stage.
"""

from __future__ import annotations

import ast
from bisect import bisect_left
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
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
from . import full_basis_regular_integrand_map as regular_map
from . import full_basis_residual_support_classification as residual


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/full_basis_affine_particular_support_5pt.yaml"
DEFAULT_ARTIFACT_ROOT = ROOT / "artifacts/full-basis-affine-particular-support"
DEFAULT_MAP_ARTIFACT_ROOT = regular_map.DEFAULT_ARTIFACT_ROOT
DEFAULT_QDS_ARTIFACT_ROOT = (
    ROOT
    / "artifacts/layered-full-numerator/reconstruction-production-v1/qds-affine-cas"
)
DEFAULT_DICTIONARY_ARTIFACT_ROOT = residual.DEFAULT_ARTIFACT_ROOT

STAGE_ID = "5pt-full-basis-affine-particular-support-v1"
BLOCKED_STATUS = "AFFINE_PARTICULAR_SUPPORT_BLOCKED_DESCRIPTOR_COVERAGE"
REASON_CODE = (
    "FROZEN_PHYSICAL_DESCRIPTOR_DICTIONARY_INCOMPLETE_FOR_AFFINE_PARTICULAR_SUPPORT"
)
BLOCKER_TYPE = "FullBasisAffineParticularSupportCoverageBlocker"

# These names are deliberately reserved but never written by this blocked
# stage.  They make the forbidden promotion surface explicit and testable.
RESERVED_CATEGORY_SUPPORT_CHUNK_TYPE = (
    "FullBasisAffineParticularCategorySupportChunk"
)
RESERVED_AGGREGATE_SUPPORT_CHUNK_TYPE = (
    "FullBasisAffineParticularAggregateSupportChunk"
)
RESERVED_VECTOR_SUPPORT_TYPE = "FullBasisAffineParticularVectorSupport"
RESERVED_CERTIFICATE_TYPE = "FullBasisAffineParticularSupport"
RESERVED_CLEAN_REPLAY_TYPE = "FullBasisAffineParticularSupportCleanReplay"

STRICT_ENVELOPE_KEYS = {
    "schema_version",
    "artifact_type",
    "spec_hash",
    "payload",
    "upstream_hashes",
    "content_hash",
}

VECTOR_PAYLOAD_KEYS = {
    "schema_version",
    "vector_kind",
    "vector_index",
    "free_coordinate_index",
    "coordinate_count",
    "reconstruction_prime_order",
    "CRT_numerator_bound_A",
    "CRT_denominator_bound_B",
    "CRT_modulus_M",
    "sparse_entries",
    "sparse_entries_sha256",
    "nonzero_entry_count",
    "dense_rational_vector_sha256",
    "source_modular_vector_sha256_by_prime",
    "exact_remap_sha256_by_prime",
    "all_coordinates_uniquely_reconstructed_within_bound",
    "exact_remap_to_all_reconstruction_primes_verified",
}

VECTOR_ENTRY_KEYS = {
    "coordinate_index",
    "numerator",
    "denominator",
    "residues_in_reconstruction_prime_order",
    "CRT_residue",
}

_HASH_RE = re.compile(r"[0-9a-f]{64}\Z")


class FullBasisAffineParticularSupportError(ValueError):
    """A source pin, affine vector, map image, or dictionary gate changed."""


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise FullBasisAffineParticularSupportError(f"{label} must be an object")
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise FullBasisAffineParticularSupportError(f"{label} must be an array")
    return value


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise FullBasisAffineParticularSupportError(
            f"{label} schema mismatch: missing={missing}, extra={extra}"
        )


def _require_hash(value: Any, label: str) -> str:
    if not isinstance(value, str) or _HASH_RE.fullmatch(value) is None:
        raise FullBasisAffineParticularSupportError(
            f"{label} must be a lowercase SHA-256"
        )
    return value


def _sha256_file(path: Path) -> str:
    digest = sha256()
    try:
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(block)
    except OSError as exc:
        raise FullBasisAffineParticularSupportError(
            f"cannot hash {path}: {exc}"
        ) from exc
    return digest.hexdigest()


def _source_sha256(relative_path: str) -> str:
    return _sha256_file(ROOT / relative_path)


def _imported_modules(source: str) -> set[str]:
    modules: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                modules.add(node.module)
            else:
                modules.update(alias.name for alias in node.names)
    return modules


def stage_spec_hash(spec: Mapping[str, Any]) -> str:
    return canonical_json_hash(dict(spec))


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    _exact_keys(
        spec,
        {
            "schema_version",
            "stage_id",
            "scope",
            "source_pins",
            "upstream_regular_map",
            "upstream_Q_Dspin_lift",
            "upstream_residual_dictionary",
            "affine_vectors",
            "physical_descriptor_contract",
            "registered_live_transcription",
            "coverage_requirement",
            "artifact_plan",
            "claim_boundary",
        },
        "affine particular support StageSpec",
    )
    if (
        spec["schema_version"] != 1
        or spec["stage_id"] != STAGE_ID
        or spec["scope"]
        != "answer_blind_exact_affine_intercept_slope_physical_support_with_frozen_dictionary_coverage_gate"
    ):
        raise FullBasisAffineParticularSupportError("StageSpec identity changed")

    pins = _mapping(spec["source_pins"], "source pins")
    for prefix in (
        "module",
        "script",
        "artifact_dag",
        "residual_classifier",
        "regular_map",
    ):
        if _source_sha256(pins[f"{prefix}_path"]) != pins[f"{prefix}_sha256"]:
            raise FullBasisAffineParticularSupportError(
                f"source pin {prefix} changed"
            )
    forbidden = set(
        _sequence(pins["forbidden_production_imports"], "forbidden imports")
    )
    source = (ROOT / pins["module_path"]).read_text(encoding="utf-8")
    imports = _imported_modules(source)
    forbidden_suffixes = {module.rsplit(".", 1)[-1] for module in forbidden}
    opened = {
        module
        for module in imports
        if module in forbidden or module.rsplit(".", 1)[-1] in forbidden_suffixes
    }
    if opened:
        raise FullBasisAffineParticularSupportError(
            f"forbidden production import opened: {sorted(opened)}"
        )

    map_spec = _mapping(spec["upstream_regular_map"], "regular map upstream")
    map_stage_path = ROOT / map_spec["stage_spec_path"]
    live_map_spec = regular_map.load_stage_spec(map_stage_path)
    if (
        _sha256_file(map_stage_path) != map_spec["stage_spec_raw_sha256"]
        or regular_map.stage_spec_hash(live_map_spec)
        != map_spec["stage_spec_sha256"]
        or map_spec["target_color_channel"] != "R_12345"
        or map_spec["target_word"] != [1, 2, 3, 4, 5]
        or map_spec["selected_graph_count"] != 56
        or map_spec["selected_graph_descendant_pair_count"] != 351
        or map_spec["orbit_coordinate_count"] != 1127
    ):
        raise FullBasisAffineParticularSupportError(
            "frozen regular-map contract changed"
        )

    qds = _mapping(spec["upstream_Q_Dspin_lift"], "Q[Dspin] upstream")
    qds_spec_path = ROOT / qds["stage_spec_path"]
    try:
        parsed_qds = yaml.safe_load(qds_spec_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise FullBasisAffineParticularSupportError(
            f"cannot load frozen Q[Dspin] StageSpec: {exc}"
        ) from exc
    if (
        _sha256_file(qds_spec_path) != qds["stage_spec_raw_sha256"]
        or canonical_json_hash(dict(_mapping(parsed_qds, "Q[Dspin] StageSpec")))
        != qds["stage_spec_sha256"]
        or qds["rational_vector_count"] != 209
        or qds["canonical_kernel_direction_count"] != 207
        or qds["rational_coordinate_reconstruction_count"] != 235_543
        or qds["only_affine_intercept_and_slope_vector_artifacts_may_be_opened"]
        is not True
        or qds["canonical_kernel_hashes_are_manifest_lineage_only"] is not True
        or qds["canonical_kernel_vector_artifact_open_count"] != 0
    ):
        raise FullBasisAffineParticularSupportError(
            "frozen Q[Dspin] contract changed"
        )

    dictionary = _mapping(
        spec["upstream_residual_dictionary"], "residual dictionary upstream"
    )
    residual_spec_path = ROOT / dictionary["stage_spec_path"]
    residual_spec = residual.load_stage_spec(residual_spec_path)
    if (
        _sha256_file(residual_spec_path) != dictionary["stage_spec_raw_sha256"]
        or residual.stage_spec_hash(residual_spec)
        != dictionary["stage_spec_sha256"]
        or dictionary["dictionary_sha256"]
        != "d1bec8584a866250309ce031cdaa7cc6363ea12ad026dc95f346df0d8e6c1c8e"
        or dictionary["descriptor_schema_id"] != residual.DESCRIPTOR_SCHEMA_ID
        or dictionary["physical_source_descriptor_count"] != 1_591_610
        or dictionary["ordered_chunk_count"] != 389
        or any(
            dictionary[key] is not True
            for key in (
                "residual_certificate_not_opened",
                "residual_direction_artifacts_not_opened",
                "canonical_kernel_vector_artifacts_not_opened",
            )
        )
    ):
        raise FullBasisAffineParticularSupportError(
            "frozen residual dictionary contract changed"
        )

    vectors = _mapping(spec["affine_vectors"], "affine vectors")
    records = list(_sequence(vectors["records"], "affine vector records"))
    if (
        records
        != [
            [
                "AFFINE_INTERCEPT",
                qds["affine_intercept_vector_sha256"],
                "b21ac4a6531e1d0d8efbfb3e73615ae6af72e8093e518926f0c01002fee9ba1e",
                "57d40f32617a9e88e9aef7c1da9d2e5bc87ff44fa0f6423c860446650920302f",
                304,
                260_384,
            ],
            [
                "AFFINE_SLOPE",
                qds["affine_slope_vector_sha256"],
                "fd08a1a3cc7c8d1f7088cb157ec68401c83c75a4d39cec518ae6295825256da3",
                "02be69e09e3e8240aed80391095ffefddef809f4ef83733aabe3dd718b61845d",
                139,
                520_768,
            ],
        ]
        or vectors["slope_nonzero_coordinate_set_is_subset_of_intercept"]
        is not True
        or vectors["union_nonzero_orbit_coordinate_count"] != 304
        or vectors["union_standard_member_count"] != 2_857
        or vectors["union_structural_atom_count"] != 1_002_807
    ):
        raise FullBasisAffineParticularSupportError(
            "registered affine-vector inventory changed"
        )

    descriptor = _mapping(
        spec["physical_descriptor_contract"], "physical descriptor contract"
    )
    if (
        descriptor["schema_id"] != residual.DESCRIPTOR_SCHEMA_ID
        or descriptor["component_format"]
        != list(residual.DESCRIPTOR_COMPONENT_FORMAT)
        or descriptor["categories"] != list(residual.CATEGORIES)
        or descriptor["formal_zero_tree_support_is_retained"] is not True
        or descriptor["integration_or_scaleless_quotient_applied"] is not False
    ):
        raise FullBasisAffineParticularSupportError(
            "physical descriptor contract changed"
        )

    registered = _mapping(
        spec["registered_live_transcription"], "registered transcription"
    )
    if (
        registered["AFFINE_INTERCEPT"][
            "category_expanded_support_record_count"
        ]
        != 909_517
        or registered["AFFINE_INTERCEPT"]["formal_zero_tree_support_record_count"]
        != 504_940
        or registered["AFFINE_SLOPE"]["category_expanded_support_record_count"]
        != 449_631
        or registered["AFFINE_SLOPE"]["formal_zero_tree_support_record_count"]
        != 254_840
    ):
        raise FullBasisAffineParticularSupportError(
            "registered live transcription changed"
        )

    coverage = _mapping(spec["coverage_requirement"], "coverage requirement")
    if (
        coverage["output_descriptor_union_count"] != 909_517
        or coverage["covered_output_descriptor_count"] != 585_880
        or coverage["missing_output_descriptor_count"] != 323_637
        or coverage["required_blocked_status"] != BLOCKED_STATUS
        or coverage["required_reason_code"] != REASON_CODE
        or coverage["every_output_descriptor_must_exist_in_frozen_dictionary"]
        is not True
        or coverage["support_chunks_must_not_be_written_before_complete_coverage"]
        is not True
        or coverage["descriptor_extension_stage_required"] is not True
    ):
        raise FullBasisAffineParticularSupportError(
            "registered dictionary-coverage blocker changed"
        )

    plan = _mapping(spec["artifact_plan"], "artifact plan")
    expected_plan = {
        "blocker_type": BLOCKER_TYPE,
        "reserved_category_support_chunk_type": RESERVED_CATEGORY_SUPPORT_CHUNK_TYPE,
        "reserved_aggregate_support_chunk_type": RESERVED_AGGREGATE_SUPPORT_CHUNK_TYPE,
        "reserved_vector_support_type": RESERVED_VECTOR_SUPPORT_TYPE,
        "reserved_certificate_type": RESERVED_CERTIFICATE_TYPE,
        "reserved_clean_replay_type": RESERVED_CLEAN_REPLAY_TYPE,
        "current_frozen_input_allows_only_blocker": True,
        "blocker_is_content_addressed_create_once": True,
        "blocker_replay_recomputes_both_exact_supports_and_all_389_dictionary_chunks": True,
        "no_reserved_success_artifact_may_be_written_while_coverage_is_incomplete": True,
    }
    if dict(plan) != expected_plan:
        raise FullBasisAffineParticularSupportError("artifact plan changed")

    claim = _mapping(spec["claim_boundary"], "claim boundary")
    true_claims = {
        "exact_affine_intercept_and_slope_transcribed",
        "exact_support_commitments_computed",
        "formal_zero_tree_support_retained",
        "descriptor_extension_required",
    }
    false_claims = set(claim) - {"status"} - true_claims
    if (
        claim["status"] != BLOCKED_STATUS
        or any(claim[key] is not True for key in true_claims)
        or any(claim[key] is not False for key in false_claims)
    ):
        raise FullBasisAffineParticularSupportError("claim boundary changed")


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    try:
        parsed = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise FullBasisAffineParticularSupportError(
            f"cannot load StageSpec: {exc}"
        ) from exc
    spec = dict(_mapping(parsed, "StageSpec"))
    validate_stage_spec(spec)
    return spec


def _cas_path(root: Path, artifact_type: str, content_hash: str) -> Path:
    return root / artifact_type / f"{content_hash}.json"


def _strict_artifact(
    root: Path,
    artifact_type: str,
    content_hash: str,
    spec_hash: str,
) -> dict[str, Any]:
    artifact = read_artifact(
        _cas_path(root, artifact_type, content_hash),
        expected_content_hash=content_hash,
    )
    _exact_keys(artifact, STRICT_ENVELOPE_KEYS, f"{artifact_type} envelope")
    if artifact["artifact_type"] != artifact_type or artifact["spec_hash"] != spec_hash:
        raise FullBasisAffineParticularSupportError(
            f"foreign {artifact_type} artifact"
        )
    return artifact


@dataclass(frozen=True, slots=True)
class _MapInputs:
    graph_payload: Mapping[str, Any]
    orbit_payload: Mapping[str, Any]
    upstream_hashes: tuple[str, ...]


def _load_map_inputs(spec: Mapping[str, Any], root: Path) -> _MapInputs:
    upstream = spec["upstream_regular_map"]
    spec_hash = upstream["stage_spec_sha256"]
    graph = _strict_artifact(
        root,
        upstream["graph_inventory_type"],
        upstream["graph_inventory_sha256"],
        spec_hash,
    )
    orbit = _strict_artifact(
        root,
        upstream["orbit_inventory_type"],
        upstream["orbit_inventory_sha256"],
        spec_hash,
    )
    support = _strict_artifact(
        root,
        upstream["support_inventory_type"],
        upstream["support_inventory_sha256"],
        spec_hash,
    )
    certificate = _strict_artifact(
        root,
        upstream["certificate_type"],
        upstream["certificate_sha256"],
        spec_hash,
    )
    clean = _strict_artifact(
        root,
        upstream["clean_replay_type"],
        upstream["clean_replay_sha256"],
        spec_hash,
    )
    payload = _mapping(certificate["payload"], "regular map certificate")
    graph_payload = _mapping(graph["payload"], "regular map graph inventory")
    orbit_payload = _mapping(orbit["payload"], "regular map orbit inventory")
    if (
        certificate["upstream_hashes"]
        != sorted(
            {
                upstream["graph_inventory_sha256"],
                upstream["orbit_inventory_sha256"],
                upstream["support_inventory_sha256"],
            }
        )
        or payload.get("graph_inventory_sha256")
        != upstream["graph_inventory_sha256"]
        or payload.get("orbit_inventory_sha256")
        != upstream["orbit_inventory_sha256"]
        or payload.get("support_inventory_sha256")
        != upstream["support_inventory_sha256"]
        or payload.get("status")
        != "STRUCTURAL_INTEGRAND_MAP_ONLY_AWAITING_Q_LIFT_AND_BLIND_REDUCTION"
        or payload.get("current_207_dimensional_kernel_eliminated") is not False
        or clean["payload"].get("certificate_sha256")
        != upstream["certificate_sha256"]
        or clean["payload"].get("integration_reduction_or_zero_claim_verified")
        is not False
        or support["payload"].get("integration_zero_claim") is not False
        or graph_payload.get("graph_count") != 297
        or orbit_payload.get("orbit_coordinates_sha256")
        != upstream["orbit_coordinates_sha256"]
        or len(orbit_payload.get("orbit_coordinates", [])) != 1127
    ):
        raise FullBasisAffineParticularSupportError(
            "frozen regular-map artifact closure changed"
        )
    return _MapInputs(
        graph_payload=graph_payload,
        orbit_payload=orbit_payload,
        upstream_hashes=(
            upstream["graph_inventory_sha256"],
            upstream["orbit_inventory_sha256"],
            upstream["support_inventory_sha256"],
            upstream["certificate_sha256"],
            upstream["clean_replay_sha256"],
        ),
    )


def _crt(residues: Sequence[int], primes: Sequence[int]) -> int:
    modulus = math.prod(primes)
    total = 0
    for residue, prime in zip(residues, primes):
        partial = modulus // prime
        total += residue * partial * pow(partial % prime, -1, prime)
    return total % modulus


def _strict_affine_vector(
    spec: Mapping[str, Any],
    root: Path,
    *,
    content_hash: str,
    vector_kind: str,
    expected_sparse_hash: str,
    expected_dense_hash: str,
    expected_nonzero_count: int,
    expected_upstreams: Sequence[str],
) -> dict[str, Any]:
    qds = spec["upstream_Q_Dspin_lift"]
    artifact = _strict_artifact(
        root,
        qds["rational_vector_type"],
        content_hash,
        qds["stage_spec_sha256"],
    )
    payload = dict(_mapping(artifact["payload"], f"{vector_kind} payload"))
    _exact_keys(payload, VECTOR_PAYLOAD_KEYS, f"{vector_kind} payload")
    entries = list(_sequence(payload["sparse_entries"], "affine sparse entries"))
    primes = qds["reconstruction_prime_order"]
    dense = [[0, 1] for _ in range(1127)]
    remaps = [[0] * 1127 for _ in primes]
    previous = -1
    for raw_entry in entries:
        entry = _mapping(raw_entry, "affine sparse entry")
        _exact_keys(entry, VECTOR_ENTRY_KEYS, "affine sparse entry")
        index = entry["coordinate_index"]
        numerator = entry["numerator"]
        denominator = entry["denominator"]
        residues = entry["residues_in_reconstruction_prime_order"]
        if (
            type(index) is not int
            or not previous < index < 1127
            or type(numerator) is not int
            or numerator == 0
            or abs(numerator) > qds["CRT_numerator_bound_A"]
            or type(denominator) is not int
            or not 0 < denominator <= qds["CRT_denominator_bound_B"]
            or math.gcd(abs(numerator), denominator) != 1
            or not isinstance(residues, list)
            or len(residues) != len(primes)
            or any(type(value) is not int for value in residues)
            or type(entry["CRT_residue"]) is not int
        ):
            raise FullBasisAffineParticularSupportError(
                "affine rational sparse entry changed"
            )
        expected_residues = [
            numerator % prime * pow(denominator % prime, -1, prime) % prime
            for prime in primes
        ]
        if (
            residues != expected_residues
            or entry["CRT_residue"] != _crt(residues, primes)
        ):
            raise FullBasisAffineParticularSupportError(
                "affine sparse entry rational/residue/CRT identity changed"
            )
        dense[index] = [numerator, denominator]
        for remap, residue in zip(remaps, residues):
            remap[index] = residue
        previous = index
    remap_hashes = {
        str(prime): canonical_json_hash(remap)
        for prime, remap in zip(primes, remaps)
    }
    if (
        artifact["upstream_hashes"] != list(expected_upstreams)
        or payload["schema_version"] != 1
        or payload["vector_kind"] != vector_kind
        or payload["vector_index"] != 0
        or payload["free_coordinate_index"] is not None
        or payload["coordinate_count"] != 1127
        or payload["reconstruction_prime_order"] != primes
        or payload["CRT_numerator_bound_A"] != qds["CRT_numerator_bound_A"]
        or payload["CRT_denominator_bound_B"] != qds["CRT_denominator_bound_B"]
        or payload["CRT_modulus_M"] != qds["CRT_modulus_M"]
        or payload["sparse_entries_sha256"] != expected_sparse_hash
        or payload["sparse_entries_sha256"] != canonical_json_hash(entries)
        or payload["nonzero_entry_count"] != expected_nonzero_count
        or len(entries) != expected_nonzero_count
        or payload["dense_rational_vector_sha256"] != expected_dense_hash
        or canonical_json_hash(dense) != expected_dense_hash
        or payload["source_modular_vector_sha256_by_prime"] != remap_hashes
        or payload["exact_remap_sha256_by_prime"] != remap_hashes
        or payload["all_coordinates_uniquely_reconstructed_within_bound"]
        is not True
        or payload["exact_remap_to_all_reconstruction_primes_verified"]
        is not True
    ):
        raise FullBasisAffineParticularSupportError(
            f"frozen {vector_kind} rational vector binding changed"
        )
    return payload


@dataclass(frozen=True, slots=True)
class _QInputs:
    vectors: tuple[dict[str, Any], dict[str, Any]]
    upstream_hashes: tuple[str, ...]
    closure_payload: dict[str, Any]


def _load_q_inputs(spec: Mapping[str, Any], root: Path) -> _QInputs:
    qds = spec["upstream_Q_Dspin_lift"]
    manifest = _strict_artifact(
        root,
        qds["manifest_type"],
        qds["manifest_sha256"],
        qds["stage_spec_sha256"],
    )
    clean = _strict_artifact(
        root,
        qds["clean_replay_type"],
        qds["clean_replay_sha256"],
        qds["stage_spec_sha256"],
    )
    payload = _mapping(manifest["payload"], "Q[Dspin] lift manifest")
    rational = _mapping(payload["rational_reconstruction"], "rational closure")
    kernel_hashes = list(
        _sequence(
            rational["canonical_kernel_vector_sha256s"],
            "canonical kernel hash list",
        )
    )
    for content_hash in kernel_hashes:
        _require_hash(content_hash, "canonical kernel vector lineage hash")
    vector_hashes = [
        rational["affine_intercept_vector_sha256"],
        rational["affine_slope_vector_sha256"],
        *kernel_hashes,
    ]
    closure = _mapping(payload["parallel_live_closure"], "Q[Dspin] live closure")
    candidate_hashes = list(
        _sequence(closure["candidate_sha256s"], "candidate hashes")
    )
    expected_vector_upstreams = sorted(
        {payload["production_batch_manifest_sha256"], *candidate_hashes}
    )
    if (
        payload["status"] != "Q_DS_AFFINE_CANONICAL_GAUGE_LIFT_S_PENDING"
        or payload["basis_binding"]
        != {
            "orbit_coordinate_count": 1127,
            "orbit_coordinates_sha256": spec["upstream_regular_map"][
                "orbit_coordinates_sha256"
            ],
        }
        or rational["affine_intercept_vector_sha256"]
        != qds["affine_intercept_vector_sha256"]
        or rational["affine_slope_vector_sha256"]
        != qds["affine_slope_vector_sha256"]
        or rational["rational_vector_count"] != qds["rational_vector_count"]
        or len(kernel_hashes) != qds["canonical_kernel_direction_count"]
        or len(vector_hashes) != qds["rational_vector_count"]
        or len(set(vector_hashes)) != len(vector_hashes)
        or canonical_json_hash(vector_hashes)
        != qds["rational_vector_sha256_list_sha256"]
        or canonical_json_hash(kernel_hashes)
        != qds["canonical_kernel_vector_sha256_list_sha256"]
        or rational["rational_coordinate_reconstruction_count"]
        != qds["rational_coordinate_reconstruction_count"]
        or rational["total_sparse_nonzero_entry_count"]
        != qds["total_sparse_nonzero_entry_count"]
        or rational["reconstruction_prime_order"]
        != qds["reconstruction_prime_order"]
        or rational["CRT_numerator_bound_A"] != qds["CRT_numerator_bound_A"]
        or rational["CRT_denominator_bound_B"]
        != qds["CRT_denominator_bound_B"]
        or rational["CRT_modulus_M"] != qds["CRT_modulus_M"]
        or rational["all_affine_and_kernel_entries_uniquely_reconstructed"]
        is not True
        or rational[
            "all_rational_vectors_exactly_remap_to_three_reconstruction_primes"
        ]
        is not True
        or rational[
            "all_rational_affine_vectors_exactly_remap_to_all_36_D_spin_cells"
        ]
        is not True
        or len(expected_vector_upstreams) != qds["vector_upstream_hash_count"]
        or canonical_json_hash(expected_vector_upstreams)
        != qds["vector_upstream_hashes_sha256"]
        or clean["payload"].get("lift_manifest_sha256")
        != qds["manifest_sha256"]
        or clean["payload"].get("rational_vector_live_rebuild_count") != 209
        or clean["payload"].get("rational_coordinate_live_rebuild_count")
        != 235_543
        or clean["payload"].get(
            "all_sparse_rational_vectors_default_live_rebuilt"
        )
        is not True
        or clean["payload"].get("S_layer_opened") is not False
        or clean["payload"].get("known_numerator_formula_or_benchmark_consumed")
        is not False
    ):
        raise FullBasisAffineParticularSupportError(
            "Q[Dspin] 209-vector manifest closure changed"
        )

    affine_records = spec["affine_vectors"]["records"]
    intercept = _strict_affine_vector(
        spec,
        root,
        content_hash=affine_records[0][1],
        vector_kind="AFFINE_INTERCEPT",
        expected_sparse_hash=affine_records[0][2],
        expected_dense_hash=affine_records[0][3],
        expected_nonzero_count=affine_records[0][4],
        expected_upstreams=expected_vector_upstreams,
    )
    slope = _strict_affine_vector(
        spec,
        root,
        content_hash=affine_records[1][1],
        vector_kind="AFFINE_SLOPE",
        expected_sparse_hash=affine_records[1][2],
        expected_dense_hash=affine_records[1][3],
        expected_nonzero_count=affine_records[1][4],
        expected_upstreams=expected_vector_upstreams,
    )
    closure_payload = {
        "manifest_sha256": qds["manifest_sha256"],
        "clean_replay_sha256": qds["clean_replay_sha256"],
        "rational_vector_count": len(vector_hashes),
        "canonical_kernel_hash_count": len(kernel_hashes),
        "rational_vector_sha256_list_sha256": canonical_json_hash(vector_hashes),
        "canonical_kernel_vector_sha256_list_sha256": canonical_json_hash(
            kernel_hashes
        ),
        "affine_vector_artifact_open_count": 2,
        "canonical_kernel_vector_artifact_open_count": 0,
        "canonical_kernel_hashes_read_as_manifest_lineage_only": True,
        "no_kernel_direction_used_to_select_or_modify_particular_support": True,
    }
    return _QInputs(
        vectors=(intercept, slope),
        upstream_hashes=(
            qds["manifest_sha256"],
            qds["clean_replay_sha256"],
            qds["affine_intercept_vector_sha256"],
            qds["affine_slope_vector_sha256"],
        ),
        closure_payload=closure_payload,
    )


@dataclass(slots=True)
class _Transcription:
    accumulators: tuple[dict[tuple[int, bytes], int], dict[tuple[int, bytes], int]]
    descriptor_sets: tuple[set[bytes], set[bytes]]
    support_metrics: tuple[dict[str, Any], dict[str, Any]]
    first_missing_preimage: dict[str, Any]
    audit_payload: dict[str, Any]


def _scaled_vector_entries(payload: Mapping[str, Any]) -> tuple[int, dict[int, int]]:
    scale = 1
    for entry in payload["sparse_entries"]:
        scale = math.lcm(scale, entry["denominator"])
    return scale, {
        entry["coordinate_index"]: entry["numerator"]
        * (scale // entry["denominator"])
        for entry in payload["sparse_entries"]
    }


def _support_metrics(
    accumulator: Mapping[tuple[int, bytes], int],
    scale: int,
) -> tuple[dict[str, Any], set[bytes]]:
    category_records: list[list[Any]] = []
    category_counts = [0] * len(residual.CATEGORIES)
    grouped: dict[bytes, list[tuple[int, int]]] = {}
    for (category_index, digest), coefficient in sorted(accumulator.items()):
        divisor = math.gcd(abs(coefficient), scale)
        numerator = coefficient // divisor
        denominator = scale // divisor
        category_records.append(
            [category_index, digest.hex(), numerator, denominator]
        )
        category_counts[category_index] += 1
        grouped.setdefault(digest, []).append((numerator, denominator))
    category_hash = canonical_json_hash(category_records)
    aggregate_records: list[list[Any]] = []
    mixed_count = 0
    cross_zero_count = 0
    for digest, values in sorted(grouped.items()):
        if len(values) > 1:
            mixed_count += 1
        total = sum((Fraction(a, b) for a, b in values), Fraction())
        if not total:
            cross_zero_count += 1
            continue
        aggregate_records.append(
            [digest.hex(), total.numerator, total.denominator]
        )
    aggregate_hash = canonical_json_hash(aggregate_records)
    metrics = {
        "category_expanded_support_record_count": len(category_records),
        "category_expanded_support_sha256": category_hash,
        "aggregate_support_record_count": len(aggregate_records),
        "aggregate_support_sha256": aggregate_hash,
        "category_nonzero_record_counts": category_counts,
        "formal_zero_tree_support_record_count": category_counts[
            residual.CATEGORY_INDEX["FORMAL_EXTERNAL_GRAPH"]
        ],
        "cross_category_exact_zero_descriptor_count": cross_zero_count,
        "mixed_provenance_descriptor_count": mixed_count,
    }
    category_records.clear()
    aggregate_records.clear()
    return metrics, set(grouped)


def _transcribe_affine_vectors(
    spec: Mapping[str, Any], map_inputs: _MapInputs, q_inputs: _QInputs
) -> _Transcription:
    graph_payload = map_inputs.graph_payload
    orbit_payload = map_inputs.orbit_payload
    selected_graphs = [
        graph
        for graph in graph_payload["graphs"]
        if graph["channel_class"]
        in {"REGULAR_RETAINED", "FORMAL_EXTERNAL_BUBBLE_RETAINED"}
    ]
    pair_count = sum(
        len(graph["descendant_master_terms"]) for graph in selected_graphs
    )
    coordinates = {
        record["coordinate_index"]: record
        for record in orbit_payload["orbit_coordinates"]
    }
    descriptors = {
        record["standard_column_id"]: record
        for record in orbit_payload["standard_descriptors"]
    }
    scaled = [_scaled_vector_entries(vector) for vector in q_inputs.vectors]
    scales = [record[0] for record in scaled]
    weights = [record[1] for record in scaled]
    coordinate_sets = [set(record) for record in weights]
    vectors_spec = spec["affine_vectors"]
    if (
        len(selected_graphs) != spec["upstream_regular_map"]["selected_graph_count"]
        or pair_count
        != spec["upstream_regular_map"]["selected_graph_descendant_pair_count"]
        or len(coordinates) != 1127
        or canonical_json_hash(sorted(coordinate_sets[0]))
        != vectors_spec["affine_intercept_coordinate_indices_sha256"]
        or canonical_json_hash(sorted(coordinate_sets[1]))
        != vectors_spec["affine_slope_coordinate_indices_sha256"]
        or not coordinate_sets[1] <= coordinate_sets[0]
        or len(coordinate_sets[0] | coordinate_sets[1])
        != vectors_spec["union_nonzero_orbit_coordinate_count"]
        or scales != [record[5] for record in vectors_spec["records"]]
    ):
        raise FullBasisAffineParticularSupportError(
            "affine orbit support or selected graph inventory changed"
        )
    union_coordinates = sorted(coordinate_sets[0] | coordinate_sets[1])
    union_member_count = sum(
        len(coordinates[index]["members"]) for index in union_coordinates
    )
    slope_member_count = sum(
        len(coordinates[index]["members"]) for index in coordinate_sets[1]
    )
    if (
        union_member_count != vectors_spec["union_standard_member_count"]
        or union_member_count * pair_count
        != vectors_spec["union_structural_atom_count"]
        or slope_member_count != vectors_spec["slope_standard_member_count"]
        or slope_member_count * pair_count
        != vectors_spec["slope_structural_atom_count"]
    ):
        raise FullBasisAffineParticularSupportError(
            "affine standard-member or structural-atom inventory changed"
        )

    accumulators: tuple[
        dict[tuple[int, bytes], int], dict[tuple[int, bytes], int]
    ] = ({}, {})
    first_target = spec["coverage_requirement"]["first_missing_descriptor_sha256"]
    first_preimage: dict[str, Any] | None = None
    atom_count = 0
    for coordinate_index in union_coordinates:
        coordinate = coordinates[coordinate_index]
        coordinate_weights = (
            weights[0].get(coordinate_index, 0),
            weights[1].get(coordinate_index, 0),
        )
        for member in coordinate["members"]:
            standard = descriptors[member["standard_column_id"]]
            member_coefficient = member["coefficient"]
            for graph in selected_graphs:
                graph_weight = Fraction(
                    graph["ring_channel_coefficient"]
                ) * Fraction(graph["symmetry_factor"])
                if graph_weight.denominator != 1:
                    raise FullBasisAffineParticularSupportError(
                        "selected graph ring/symmetry weight is not integral"
                    )
                for descendant in graph["descendant_master_terms"]:
                    physical, normalization_sign, category = (
                        residual._physical_descriptor(
                            graph, descendant, standard
                        )
                    )
                    residual._validate_physical_descriptor_components(physical)
                    digest = sha256(
                        canonical_json_bytes(
                            [residual.DESCRIPTOR_SCHEMA_ID, physical]
                        )
                    ).digest()
                    category_index = residual.CATEGORY_INDEX[category]
                    key = (category_index, digest)
                    coefficient = (
                        member_coefficient
                        * int(graph_weight)
                        * descendant["coefficient"]
                        * normalization_sign
                    )
                    for vector_index, weight in enumerate(coordinate_weights):
                        if not weight:
                            continue
                        updated = (
                            accumulators[vector_index].get(key, 0)
                            + weight * coefficient
                        )
                        if updated:
                            accumulators[vector_index][key] = updated
                        else:
                            accumulators[vector_index].pop(key, None)
                    if digest.hex() == first_target and first_preimage is None:
                        first_preimage = {
                            "canonical_descriptor_components": physical,
                            "provenance_witness_only_not_part_of_descriptor_key": {
                                "orbit_coordinate_index": coordinate_index,
                                "standard_column_id": member["standard_column_id"],
                                "graph_id": graph["graph_id"],
                                "descendant_index": descendant["descendant_index"],
                                "category": category,
                            },
                        }
                    atom_count += 1
    if atom_count != vectors_spec["union_structural_atom_count"]:
        raise FullBasisAffineParticularSupportError(
            "affine structural atom traversal changed"
        )

    metrics_and_sets = [
        _support_metrics(accumulator, scale)
        for accumulator, scale in zip(accumulators, scales)
    ]
    metrics = (metrics_and_sets[0][0], metrics_and_sets[1][0])
    descriptor_sets = (metrics_and_sets[0][1], metrics_and_sets[1][1])
    registered = spec["registered_live_transcription"]
    if (
        metrics[0] != registered["AFFINE_INTERCEPT"]
        or metrics[1] != registered["AFFINE_SLOPE"]
        or first_preimage
        != spec["coverage_requirement"]["first_missing_descriptor_preimage"]
    ):
        raise FullBasisAffineParticularSupportError(
            "live affine support transcription changed"
        )
    assert first_preimage is not None
    audit = {
        "target_color_channel": spec["upstream_regular_map"][
            "target_color_channel"
        ],
        "selected_graph_count": len(selected_graphs),
        "selected_graph_descendant_pair_count": pair_count,
        "union_nonzero_orbit_coordinate_count": len(union_coordinates),
        "union_standard_member_count": union_member_count,
        "union_structural_atom_count": atom_count,
        "slope_nonzero_coordinate_set_is_subset_of_intercept": True,
        "dictionary_artifact_opened_during_support_transcription": False,
        "formal_zero_tree_support_retained": True,
        "integration_or_scaleless_quotient_applied": False,
    }
    return _Transcription(
        accumulators=accumulators,
        descriptor_sets=descriptor_sets,
        support_metrics=metrics,
        first_missing_preimage=first_preimage,
        audit_payload=audit,
    )


@dataclass(frozen=True, slots=True)
class _Coverage:
    payload: dict[str, Any]
    chunk_hashes: tuple[str, ...]


def _ordered_hashes_hash(values: set[bytes]) -> str:
    return canonical_json_hash([value.hex() for value in sorted(values)])


def _scan_dictionary_coverage(
    spec: Mapping[str, Any],
    root: Path,
    transcription: _Transcription,
) -> _Coverage:
    upstream = spec["upstream_residual_dictionary"]
    dictionary = _strict_artifact(
        root,
        upstream["dictionary_type"],
        upstream["dictionary_sha256"],
        upstream["stage_spec_sha256"],
    )
    payload = _mapping(dictionary["payload"], "physical descriptor dictionary")
    commitments = list(
        _sequence(payload["ordered_chunk_commitments"], "dictionary commitments")
    )
    if (
        payload.get("status") != residual.STATUS
        or payload.get("descriptor_schema_id") != residual.DESCRIPTOR_SCHEMA_ID
        or payload.get("canonical_descriptor_component_format")
        != list(residual.DESCRIPTOR_COMPONENT_FORMAT)
        or payload.get("physical_source_descriptor_count")
        != upstream["physical_source_descriptor_count"]
        or payload.get("ordered_chunk_record_limit")
        != upstream["ordered_chunk_record_limit"]
        or payload.get("ordered_chunk_count") != upstream["ordered_chunk_count"]
        or len(commitments) != upstream["ordered_chunk_count"]
        or canonical_json_hash(commitments)
        != upstream["ordered_chunk_commitments_sha256"]
        or payload.get("all_descriptor_records_replayable_from_ordered_chunks")
        is not True
        or payload.get("all_descriptor_hashes_bind_schema_and_components")
        is not True
        or payload.get("integration_or_scaleless_quotient_applied") is not False
    ):
        raise FullBasisAffineParticularSupportError(
            "frozen descriptor dictionary root changed"
        )

    vector_missing = [set(values) for values in transcription.descriptor_sets]
    union = transcription.descriptor_sets[0] | transcription.descriptor_sets[1]
    missing = set(union)
    chunk_hashes: list[str] = []
    offset = 0
    previous_digest: str | None = None
    first_chunk_records: list[str] | None = None
    for chunk_index, raw_commitment in enumerate(commitments):
        commitment = _mapping(raw_commitment, "dictionary chunk commitment")
        chunk_hash = _require_hash(commitment["chunk_sha256"], "dictionary chunk")
        chunk = _strict_artifact(
            root,
            upstream["chunk_type"],
            chunk_hash,
            upstream["stage_spec_sha256"],
        )
        chunk_payload = _mapping(chunk["payload"], "dictionary chunk payload")
        records = list(_sequence(chunk_payload["records"], "dictionary records"))
        record_hashes: list[str] = []
        for record in records:
            if not isinstance(record, list) or len(record) != 2:
                raise FullBasisAffineParticularSupportError(
                    "dictionary record width changed"
                )
            digest = _require_hash(record[0], "dictionary descriptor hash")
            if previous_digest is not None and digest <= previous_digest:
                raise FullBasisAffineParticularSupportError(
                    "dictionary descriptor ordering changed"
                )
            previous_digest = digest
            record_hashes.append(digest)
            binary = bytes.fromhex(digest)
            missing.discard(binary)
            vector_missing[0].discard(binary)
            vector_missing[1].discard(binary)
        if (
            chunk["upstream_hashes"]
            != [spec["upstream_regular_map"]["certificate_sha256"]]
            or commitment["chunk_index"] != chunk_index
            or commitment["record_offset"] != offset
            or commitment["record_count"] != len(records)
            or commitment["records_sha256"] != canonical_json_hash(records)
            or commitment["first_physical_source_descriptor_sha256"]
            != record_hashes[0]
            or commitment["last_physical_source_descriptor_sha256"]
            != record_hashes[-1]
            or chunk_payload.get("chunk_index") != chunk_index
            or chunk_payload.get("record_offset") != offset
            or chunk_payload.get("record_count") != len(records)
            or chunk_payload.get("records_sha256") != canonical_json_hash(records)
            or chunk_payload.get("first_physical_source_descriptor_sha256")
            != record_hashes[0]
            or chunk_payload.get("last_physical_source_descriptor_sha256")
            != record_hashes[-1]
            or chunk_payload.get("descriptor_schema_id")
            != residual.DESCRIPTOR_SCHEMA_ID
        ):
            raise FullBasisAffineParticularSupportError(
                "dictionary chunk partition or lineage changed"
            )
        if chunk_index == 0:
            first_chunk_records = record_hashes
        offset += len(records)
        chunk_hashes.append(chunk_hash)
    if offset != upstream["physical_source_descriptor_count"]:
        raise FullBasisAffineParticularSupportError(
            "dictionary record coverage changed"
        )

    requirement = spec["coverage_requirement"]
    covered = union - missing
    first_missing = min(missing).hex() if missing else None
    last_missing = max(missing).hex() if missing else None
    per_vector = {}
    for vector_index, vector_kind in enumerate(("AFFINE_INTERCEPT", "AFFINE_SLOPE")):
        category_counts = [
            sum(
                digest in vector_missing[vector_index]
                for (category_index, digest) in transcription.accumulators[
                    vector_index
                ]
                if category_index == target_category
            )
            for target_category in range(len(residual.CATEGORIES))
        ]
        per_vector[vector_kind] = {
            "missing_count": len(vector_missing[vector_index]),
            "ordered_missing_sha256": _ordered_hashes_hash(
                vector_missing[vector_index]
            ),
            "missing_category_counts": category_counts,
        }

    witness_expected = requirement["first_missing_ordered_absence_witness"]
    if first_chunk_records is None:
        raise FullBasisAffineParticularSupportError("dictionary has no first chunk")
    position = bisect_left(first_chunk_records, first_missing)
    ordered_witness = {
        "dictionary_chunk_index": 0,
        "dictionary_chunk_sha256": chunk_hashes[0],
        "insertion_position_within_chunk": position,
        "predecessor_descriptor_sha256": first_chunk_records[position - 1]
        if position
        else None,
        "missing_descriptor_sha256": first_missing,
        "successor_descriptor_sha256": first_chunk_records[position]
        if position < len(first_chunk_records)
        else commitments[1]["first_physical_source_descriptor_sha256"],
    }
    live = {
        "dictionary_sha256": upstream["dictionary_sha256"],
        "dictionary_ordered_chunk_count": len(chunk_hashes),
        "dictionary_ordered_chunk_sha256s_sha256": canonical_json_hash(chunk_hashes),
        "dictionary_record_count": offset,
        "output_descriptor_union_count": len(union),
        "output_descriptor_union_sha256": _ordered_hashes_hash(union),
        "covered_output_descriptor_count": len(covered),
        "covered_output_descriptor_sha256": _ordered_hashes_hash(covered),
        "missing_output_descriptor_count": len(missing),
        "ordered_missing_output_descriptor_sha256": _ordered_hashes_hash(missing),
        "first_missing_descriptor_sha256": first_missing,
        "last_missing_descriptor_sha256": last_missing,
        "per_vector_missing": per_vector,
        "first_missing_descriptor_preimage": transcription.first_missing_preimage,
        "first_missing_ordered_absence_witness": ordered_witness,
        "complete_389_chunk_dictionary_scan_performed": True,
        "every_output_descriptor_exists_in_frozen_dictionary": not missing,
        "coverage_blocker_required": bool(missing),
    }
    expected_live = {
        key: requirement[key]
        for key in (
            "output_descriptor_union_count",
            "output_descriptor_union_sha256",
            "covered_output_descriptor_count",
            "covered_output_descriptor_sha256",
            "missing_output_descriptor_count",
            "ordered_missing_output_descriptor_sha256",
            "first_missing_descriptor_sha256",
            "last_missing_descriptor_sha256",
            "per_vector_missing",
            "first_missing_descriptor_preimage",
            "first_missing_ordered_absence_witness",
        )
    }
    if (
        {key: live[key] for key in expected_live} != expected_live
        or ordered_witness != witness_expected
        or not missing
        or first_missing in first_chunk_records
    ):
        raise FullBasisAffineParticularSupportError(
            "live frozen-dictionary coverage result changed"
        )
    return _Coverage(payload=live, chunk_hashes=tuple(chunk_hashes))


def _compute_blocker(
    spec: Mapping[str, Any],
    *,
    map_artifact_root: Path,
    qds_artifact_root: Path,
    dictionary_artifact_root: Path,
) -> dict[str, Any]:
    map_inputs = _load_map_inputs(spec, map_artifact_root)
    q_inputs = _load_q_inputs(spec, qds_artifact_root)
    transcription = _transcribe_affine_vectors(spec, map_inputs, q_inputs)

    # The dictionary is intentionally opened only after both exact supports and
    # their hashes are frozen in memory.  It can gate promotion but cannot
    # select, filter, or modify either affine image.
    coverage = _scan_dictionary_coverage(
        spec, dictionary_artifact_root, transcription
    )
    if coverage.payload["every_output_descriptor_exists_in_frozen_dictionary"]:
        raise FullBasisAffineParticularSupportError(
            "registered blocker unexpectedly has complete descriptor coverage"
        )
    blocker_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": BLOCKED_STATUS,
        "reason_code": REASON_CODE,
        "regular_map_certificate_sha256": spec["upstream_regular_map"][
            "certificate_sha256"
        ],
        "Q_Dspin_209_vector_closure": q_inputs.closure_payload,
        "affine_vector_sha256s": [
            spec["upstream_Q_Dspin_lift"]["affine_intercept_vector_sha256"],
            spec["upstream_Q_Dspin_lift"]["affine_slope_vector_sha256"],
        ],
        "support_transcription_audit": transcription.audit_payload,
        "exact_support_commitments": {
            "AFFINE_INTERCEPT": transcription.support_metrics[0],
            "AFFINE_SLOPE": transcription.support_metrics[1],
        },
        "frozen_dictionary_coverage": coverage.payload,
        "support_chunk_artifact_write_count": 0,
        "vector_support_artifact_write_count": 0,
        "particular_support_certificate_write_count": 0,
        "clean_replay_artifact_write_count": 0,
        "reserved_success_artifacts_promoted": False,
        "descriptor_extension_stage_required": True,
        "canonical_kernel_vector_artifact_open_count": 0,
        "kernel_direction_used_to_select_or_modify_particular_support": False,
        "formal_zero_tree_support_retained": True,
        "IBP_scaleless_tensor_integration_or_LSZ_rule_consumed": False,
        "integration_zero_claim_made": False,
        "known_numerator_formula_Kira_or_benchmark_consumed": False,
        "scientific_full_numerator_certificate": False,
        "claim_boundary": dict(spec["claim_boundary"]),
    }
    return make_artifact(
        artifact_type=BLOCKER_TYPE,
        spec_hash=stage_spec_hash(spec),
        payload=blocker_payload,
        upstream_hashes=[
            *map_inputs.upstream_hashes,
            *q_inputs.upstream_hashes,
            spec["upstream_residual_dictionary"]["dictionary_sha256"],
            *coverage.chunk_hashes,
        ],
    )


def _atomic_store(root: Path, artifact: Mapping[str, Any]) -> Path:
    verify_artifact(artifact)
    path = _cas_path(root, artifact["artifact_type"], artifact["content_hash"])
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = (
        json.dumps(
            artifact,
            ensure_ascii=False,
            allow_nan=False,
            indent=2,
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{artifact['content_hash']}.",
        suffix=".tmp",
        dir=path.parent,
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
            stored = read_artifact(
                path, expected_content_hash=artifact["content_hash"]
            )
            if canonical_json_bytes(stored) != canonical_json_bytes(dict(artifact)):
                raise FullBasisAffineParticularSupportError(
                    "create-once blocker path contains a different artifact"
                )
    finally:
        temporary.unlink(missing_ok=True)
    return path


def _resolve_public_paths(
    spec_path: str | Path,
    artifact_root: str | Path,
    map_artifact_root: str | Path,
    qds_artifact_root: str | Path,
    dictionary_artifact_root: str | Path,
) -> tuple[Path, Path, Path, Path, Path, Path]:
    return (
        Path.cwd().resolve(strict=False),
        Path(spec_path).resolve(strict=True),
        Path(artifact_root).resolve(strict=False),
        Path(map_artifact_root).resolve(strict=True),
        Path(qds_artifact_root).resolve(strict=True),
        Path(dictionary_artifact_root).resolve(strict=True),
    )


def build_full_basis_affine_particular_support(
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    map_artifact_root: str | Path = DEFAULT_MAP_ARTIFACT_ROOT,
    qds_artifact_root: str | Path = DEFAULT_QDS_ARTIFACT_ROOT,
    dictionary_artifact_root: str | Path = DEFAULT_DICTIONARY_ARTIFACT_ROOT,
) -> dict[str, Any]:
    """Build only the create-once coverage blocker for the frozen inputs."""

    (
        frozen_cwd,
        resolved_spec,
        resolved_output,
        resolved_map,
        resolved_qds,
        resolved_dictionary,
    ) = _resolve_public_paths(
        spec_path,
        artifact_root,
        map_artifact_root,
        qds_artifact_root,
        dictionary_artifact_root,
    )
    frozen_spec_bytes = resolved_spec.read_bytes()
    spec = load_stage_spec(resolved_spec)
    blocker = _compute_blocker(
        spec,
        map_artifact_root=resolved_map,
        qds_artifact_root=resolved_qds,
        dictionary_artifact_root=resolved_dictionary,
    )
    if (
        Path.cwd().resolve(strict=False) != frozen_cwd
        or resolved_spec.read_bytes() != frozen_spec_bytes
    ):
        raise FullBasisAffineParticularSupportError(
            "CWD or StageSpec changed during coverage computation"
        )
    _atomic_store(resolved_output, blocker)
    return {
        "status": BLOCKED_STATUS,
        "reason_code": REASON_CODE,
        "blocker_sha256": blocker["content_hash"],
        "output_descriptor_union_count": 909_517,
        "covered_output_descriptor_count": 585_880,
        "missing_output_descriptor_count": 323_637,
        "support_artifacts_promoted": False,
        "scientific_full_numerator_certificate": False,
    }


def replay_full_basis_affine_particular_support_blocker(
    blocker_sha256: str,
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    map_artifact_root: str | Path = DEFAULT_MAP_ARTIFACT_ROOT,
    qds_artifact_root: str | Path = DEFAULT_QDS_ARTIFACT_ROOT,
    dictionary_artifact_root: str | Path = DEFAULT_DICTIONARY_ARTIFACT_ROOT,
) -> dict[str, Any]:
    """Recompute both supports and all 389 dictionary chunks without writes."""

    blocker_sha256 = _require_hash(blocker_sha256, "coverage blocker")
    (
        frozen_cwd,
        resolved_spec,
        resolved_output,
        resolved_map,
        resolved_qds,
        resolved_dictionary,
    ) = _resolve_public_paths(
        spec_path,
        artifact_root,
        map_artifact_root,
        qds_artifact_root,
        dictionary_artifact_root,
    )
    frozen_spec_bytes = resolved_spec.read_bytes()
    spec = load_stage_spec(resolved_spec)
    expected = _compute_blocker(
        spec,
        map_artifact_root=resolved_map,
        qds_artifact_root=resolved_qds,
        dictionary_artifact_root=resolved_dictionary,
    )
    if blocker_sha256 != expected["content_hash"]:
        raise FullBasisAffineParticularSupportError(
            "requested blocker differs from the live coverage computation"
        )
    stored = read_artifact(
        _cas_path(resolved_output, BLOCKER_TYPE, blocker_sha256),
        expected_content_hash=blocker_sha256,
    )
    if canonical_json_bytes(stored) != canonical_json_bytes(expected):
        raise FullBasisAffineParticularSupportError(
            "stored coverage blocker differs from live recomputation"
        )
    if (
        Path.cwd().resolve(strict=False) != frozen_cwd
        or resolved_spec.read_bytes() != frozen_spec_bytes
    ):
        raise FullBasisAffineParticularSupportError(
            "CWD or StageSpec changed during blocker replay"
        )
    return {
        "status": BLOCKED_STATUS,
        "reason_code": REASON_CODE,
        "blocker_sha256": blocker_sha256,
        "live_support_and_389_chunk_coverage_recomputed": True,
        "support_artifacts_promoted": False,
        "scientific_full_numerator_certificate": False,
    }


__all__ = [
    "BLOCKED_STATUS",
    "BLOCKER_TYPE",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_DICTIONARY_ARTIFACT_ROOT",
    "DEFAULT_MAP_ARTIFACT_ROOT",
    "DEFAULT_QDS_ARTIFACT_ROOT",
    "DEFAULT_SPEC_PATH",
    "FullBasisAffineParticularSupportError",
    "REASON_CODE",
    "RESERVED_AGGREGATE_SUPPORT_CHUNK_TYPE",
    "RESERVED_CATEGORY_SUPPORT_CHUNK_TYPE",
    "RESERVED_CERTIFICATE_TYPE",
    "RESERVED_CLEAN_REPLAY_TYPE",
    "RESERVED_VECTOR_SUPPORT_TYPE",
    "STAGE_ID",
    "build_full_basis_affine_particular_support",
    "load_stage_spec",
    "replay_full_basis_affine_particular_support_blocker",
    "stage_spec_hash",
    "validate_stage_spec",
]
