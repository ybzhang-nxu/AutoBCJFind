"""Exact structural images of the 207 canonical Q[D_spin] kernel directions.

This stage composes the frozen factorized FullBasis integrand map with only the
canonical rational kernel vectors from the verified affine lift.  It aggregates
equal physical source descriptors over orbit members, standard columns, graphs
and descendant master words.  It does not perform IBP, tensor integration,
scaleless filtering, Jacobi solving, gauge fixing, S reduction, or validation.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from fractions import Fraction
from hashlib import blake2b, sha256
import json
import math
import multiprocessing
import os
from pathlib import Path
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
from . import full_basis_regular_integrand_map as rimap


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/full_basis_residual_support_classification_5pt.yaml"
DEFAULT_ARTIFACT_ROOT = ROOT / "artifacts/full-basis-residual-support-classification"

STAGE_ID = "5pt-full-basis-residual-support-classification-v1"
STATUS = "S_BLIND_REDUCTION_PENDING"
DESCRIPTOR_SCHEMA_ID = "FB-RSC-PHYSICAL-SOURCE-v1"
DESCRIPTOR_COMPONENT_FORMAT = (
    "canonical_Y_denominator_powers_a1_to_a5",
    "normalized_nonzero_tree_inverse_factor_subsets",
    "unresolved_zero_tree_factor_subsets",
    "noncanonical_route_square_shifts",
    "normalized_tensor_factor_multiset",
    "physical_two_particle_s_factor_multiset",
)

DESCRIPTOR_DICTIONARY_TYPE = "FullBasisPhysicalSourceDescriptorDictionary"
DESCRIPTOR_CHUNK_TYPE = "FullBasisPhysicalSourceDescriptorChunk"
ORBIT_IMAGE_AUDIT_TYPE = "FullBasisOrbitPhysicalImageAudit"
DIRECTION_CLASSIFICATION_TYPE = "FullBasisResidualDirectionClassification"
DIRECTION_SUPPORT_CHUNK_TYPE = "FullBasisResidualDirectionSupportChunk"
CERTIFICATE_TYPE = "FullBasisResidualSupportClassification"
CLEAN_REPLAY_TYPE = "FullBasisResidualSupportClassificationCleanReplay"

SUPPORT_RECORD_FORMAT = (
    "physical_source_descriptor_sha256",
    "reduced_numerator",
    "positive_denominator",
)

CATEGORIES = (
    "REGULAR",
    "FORMAL_EXTERNAL_GRAPH",
    "CONTACT_GENERATED_EXTERNAL_BUBBLE",
    "CONTACT_GENERATED_TADPOLE",
    "CONTACT_GENERATED_ZERO_DENOMINATOR",
)
CATEGORY_INDEX = {value: index for index, value in enumerate(CATEGORIES)}

STRICT_ENVELOPE_KEYS = {
    "schema_version",
    "artifact_type",
    "spec_hash",
    "payload",
    "upstream_hashes",
    "content_hash",
}


class FullBasisResidualSupportClassificationError(ValueError):
    """A frozen input, physical image, classification, or replay changed."""


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise FullBasisResidualSupportClassificationError(f"{label} must be an object")
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise FullBasisResidualSupportClassificationError(f"{label} must be an array")
    return value


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise FullBasisResidualSupportClassificationError(
            f"{label} schema mismatch: missing={missing}, extra={extra}"
        )


def _require_hash(value: Any, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or value != value.lower()
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise FullBasisResidualSupportClassificationError(
            f"{label} is not a SHA-256"
        )
    return value


def _source_sha256(relative_path: str) -> str:
    try:
        return sha256((ROOT / relative_path).read_bytes()).hexdigest()
    except OSError as exc:
        raise FullBasisResidualSupportClassificationError(
            f"cannot read source pin {relative_path}: {exc}"
        ) from exc


def _is_prime(value: int) -> bool:
    if value < 2 or value % 2 == 0:
        return value == 2
    divisor = 3
    while divisor * divisor <= value:
        if value % divisor == 0:
            return False
        divisor += 2
    return True


def stage_spec_hash(spec: Mapping[str, Any]) -> str:
    scientific = json.loads(canonical_json_bytes(dict(spec)).decode("utf-8"))
    execution = scientific["execution"]
    execution.pop("process_start_method")
    execution.pop("direction_worker_count")
    return canonical_json_hash(scientific)


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    _exact_keys(
        spec,
        {
            "schema_version",
            "stage_id",
            "scope",
            "source_pins",
            "upstream_map",
            "upstream_Q_Dspin_lift",
            "fixed_input_inventory",
            "physical_source_descriptor",
            "direction_categories",
            "canonical_support_rank_audit",
            "artifact_plan",
            "execution",
            "claim_boundary",
        },
        "ResidualSupportClassification StageSpec",
    )
    pins = _mapping(spec["source_pins"], "source pins")
    map_upstream = _mapping(spec["upstream_map"], "map upstream")
    qlift = _mapping(spec["upstream_Q_Dspin_lift"], "Q[Dspin] upstream")
    fixed = _mapping(spec["fixed_input_inventory"], "fixed input inventory")
    descriptor = _mapping(spec["physical_source_descriptor"], "physical descriptor")
    categories = _mapping(spec["direction_categories"], "direction categories")
    rank_audit = _mapping(spec["canonical_support_rank_audit"], "rank audit")
    artifacts = _mapping(spec["artifact_plan"], "artifact plan")
    execution = _mapping(spec["execution"], "execution")
    claim = _mapping(spec["claim_boundary"], "claim boundary")
    _exact_keys(
        pins,
        {
            "module_path",
            "module_sha256",
            "script_path",
            "script_sha256",
            "artifact_dag_path",
            "artifact_dag_sha256",
            "map_module_path",
            "map_module_sha256",
            "qlift_module_path",
            "qlift_module_sha256",
        },
        "source pins",
    )
    _exact_keys(
        map_upstream,
        {
            "stage_spec_path",
            "stage_spec_raw_sha256",
            "stage_spec_sha256",
            "artifact_root",
            "graph_inventory_sha256",
            "orbit_inventory_sha256",
            "support_inventory_sha256",
            "certificate_sha256",
            "clean_replay_sha256",
        },
        "map upstream",
    )
    _exact_keys(
        qlift,
        {
            "stage_spec_path",
            "stage_spec_raw_sha256",
            "stage_spec_sha256",
            "artifact_root",
            "manifest_sha256",
            "clean_replay_sha256",
            "rational_vector_count",
            "rational_vector_sha256_list_sha256",
            "canonical_kernel_direction_count",
            "canonical_kernel_vector_sha256_list_sha256",
            "orbit_coordinates_sha256",
            "free_coordinates_sha256",
            "live_rank_pivot_nullity_signatures_sha256",
            "affine_intercept_and_slope_are_lineage_only_and_never_classified",
            "only_CANONICAL_KERNEL_DIRECTION_vectors_are_consumed",
        },
        "Q[Dspin] upstream",
    )
    _exact_keys(
        fixed,
        {
            "orbit_coordinate_count",
            "active_standard_column_count",
            "selected_graph_descendant_pair_count",
            "kernel_union_orbit_coordinate_count",
            "kernel_union_standard_member_count",
            "kernel_union_structural_atom_count",
            "total_kernel_sparse_orbit_entry_count",
            "total_direction_standard_member_count",
            "total_direction_structural_atom_update_count",
            "pilot_direction_index",
            "pilot_orbit_nonzero_count",
            "pilot_standard_member_count",
            "pilot_structural_atom_count",
            "pilot_pre_cancellation_physical_key_count",
            "pilot_exact_zero_physical_key_count",
            "pilot_nonzero_physical_support_count",
        },
        "fixed input inventory",
    )
    _exact_keys(
        descriptor,
        {
            "schema_id",
            "canonical_descriptor_component_format",
            "descriptor_hash_preimage_format",
            "quotient_relations_used",
            "relations_not_used",
            "key_components",
            "provenance_fields_excluded_from_key",
            "exact_rational_cancellation_across_excluded_provenance",
        },
        "physical descriptor",
    )
    _exact_keys(
        categories,
        {
            "partition_order",
            "exact_zero_label",
            "multi_category_label",
            "formal_external_graph_precedes_contact_sector_subclassification",
            "no_source_is_dropped_by_category",
        },
        "direction categories",
    )
    _exact_keys(
        rank_audit,
        {
            "no_expected_image_rank_or_kernel_dimension_frozen",
            "exact_Q_upper_bound",
            "full_modular_row_rank_is_a_rigorous_Q_rank_lower_bound",
            "audit_profiles",
            "forbidden_reconstruction_primes",
            "forbidden_validation_primes",
            "audit_primes_are_not_reconstruction_or_validation",
            "no_kinematics_or_seed_namespace_is_opened",
            "exact_Q_fallback_required_if_full_rank_is_not_certified",
        },
        "rank audit",
    )
    _exact_keys(
        artifacts,
        {
            "physical_descriptor_dictionary_type",
            "physical_descriptor_chunk_type",
            "orbit_image_audit_type",
            "direction_classification_type",
            "direction_support_chunk_type",
            "certificate_type",
            "clean_replay_type",
            "physical_descriptor_chunk_record_count",
            "direction_support_chunk_record_count",
            "descriptor_dictionary_is_ordered_chunk_manifest",
            "every_direction_complete_support_is_ordered_chunk_replayable",
            "content_addressed_create_once",
            "direction_artifact_count",
            "aggregate_support_lists_stored_by_hash_not_duplicated_in_direction_artifacts",
        },
        "artifact plan",
    )
    _exact_keys(
        execution,
        {
            "process_start_method",
            "direction_worker_count",
            "deterministic_ordered_results",
            "execution_tuning_has_no_effect_on_scientific_payload",
        },
        "execution",
    )
    _exact_keys(
        claim,
        {
            "status",
            "structural_support_classification_complete",
            "scientific_full_numerator_certificate",
            "S_layer_opened",
            "IBP_or_scaleless_rule_consumed",
            "integration_reduction_complete",
            "integration_zero_claim_made",
            "Jacobi_determined_claim_made",
            "canonical_gauge_fixed_claim_made",
            "current_207_dimensional_kernel_eliminated",
            "particular_vectors_used_to_eliminate_kernel",
            "sealed_validation_opened",
            "validation_primes_or_seed_namespaces_consumed",
            "known_numerator_formula_or_benchmark_consumed",
        },
        "claim boundary",
    )
    for label, value in (
        *((key, value) for key, value in pins.items() if key.endswith("sha256")),
        *((key, value) for key, value in map_upstream.items() if key.endswith("sha256")),
        *((key, value) for key, value in qlift.items() if key.endswith("sha256")),
    ):
        _require_hash(value, label)
    map_spec_path = ROOT / map_upstream["stage_spec_path"]
    qlift_spec_path = ROOT / qlift["stage_spec_path"]
    map_spec = rimap.load_stage_spec(map_spec_path)
    profiles = list(_sequence(rank_audit["audit_profiles"], "audit profiles"))
    primes = [int(_mapping(profile, "audit profile")["prime"]) for profile in profiles]
    forbidden = set(rank_audit["forbidden_reconstruction_primes"]) | set(
        rank_audit["forbidden_validation_primes"]
    )
    false_claims = {
        "scientific_full_numerator_certificate",
        "S_layer_opened",
        "IBP_or_scaleless_rule_consumed",
        "integration_reduction_complete",
        "integration_zero_claim_made",
        "Jacobi_determined_claim_made",
        "canonical_gauge_fixed_claim_made",
        "current_207_dimensional_kernel_eliminated",
        "particular_vectors_used_to_eliminate_kernel",
        "sealed_validation_opened",
        "validation_primes_or_seed_namespaces_consumed",
        "known_numerator_formula_or_benchmark_consumed",
    }
    if (
        spec["schema_version"] != 1
        or spec["stage_id"] != STAGE_ID
        or spec["scope"]
        != "exact_structural_classification_of_207_canonical_kernel_images"
        or any(_source_sha256(pins[key]) != pins[key.replace("path", "sha256")] for key in (
            "module_path",
            "script_path",
            "artifact_dag_path",
            "map_module_path",
            "qlift_module_path",
        ))
        or sha256(map_spec_path.read_bytes()).hexdigest()
        != map_upstream["stage_spec_raw_sha256"]
        or rimap.stage_spec_hash(map_spec) != map_upstream["stage_spec_sha256"]
        or sha256(qlift_spec_path.read_bytes()).hexdigest()
        != qlift["stage_spec_raw_sha256"]
        or canonical_json_hash(yaml.safe_load(qlift_spec_path.read_text(encoding="utf-8")))
        != qlift["stage_spec_sha256"]
        or qlift["rational_vector_count"] != 209
        or qlift["canonical_kernel_direction_count"] != 207
        or qlift["affine_intercept_and_slope_are_lineage_only_and_never_classified"]
        is not True
        or qlift["only_CANONICAL_KERNEL_DIRECTION_vectors_are_consumed"] is not True
        or fixed["orbit_coordinate_count"] != 1127
        or fixed["active_standard_column_count"] != 10463
        or fixed["selected_graph_descendant_pair_count"] != 351
        or descriptor["schema_id"] != DESCRIPTOR_SCHEMA_ID
        or descriptor["canonical_descriptor_component_format"]
        != list(DESCRIPTOR_COMPONENT_FORMAT)
        or descriptor["descriptor_hash_preimage_format"]
        != ["descriptor_schema_id", "canonical_descriptor_components"]
        or descriptor["exact_rational_cancellation_across_excluded_provenance"]
        is not True
        or categories["partition_order"] != list(CATEGORIES)
        or categories["exact_zero_label"] != "EXACT_ZERO_IMAGE"
        or categories["multi_category_label"] != "MIXED"
        or categories[
            "formal_external_graph_precedes_contact_sector_subclassification"
        ]
        is not True
        or categories["no_source_is_dropped_by_category"] is not True
        or len(profiles) != 2
        or len(set(primes)) != 2
        or any(not _is_prime(prime) or prime in forbidden for prime in primes)
        or rank_audit["no_expected_image_rank_or_kernel_dimension_frozen"]
        is not True
        or rank_audit["exact_Q_upper_bound"] != 207
        or rank_audit[
            "full_modular_row_rank_is_a_rigorous_Q_rank_lower_bound"
        ]
        is not True
        or rank_audit["audit_primes_are_not_reconstruction_or_validation"]
        is not True
        or rank_audit["no_kinematics_or_seed_namespace_is_opened"] is not True
        or rank_audit["exact_Q_fallback_required_if_full_rank_is_not_certified"]
        is not True
        or artifacts["physical_descriptor_dictionary_type"]
        != DESCRIPTOR_DICTIONARY_TYPE
        or artifacts["physical_descriptor_chunk_type"] != DESCRIPTOR_CHUNK_TYPE
        or artifacts["orbit_image_audit_type"] != ORBIT_IMAGE_AUDIT_TYPE
        or artifacts["direction_classification_type"]
        != DIRECTION_CLASSIFICATION_TYPE
        or artifacts["direction_support_chunk_type"]
        != DIRECTION_SUPPORT_CHUNK_TYPE
        or artifacts["certificate_type"] != CERTIFICATE_TYPE
        or artifacts["clean_replay_type"] != CLEAN_REPLAY_TYPE
        or artifacts["physical_descriptor_chunk_record_count"] != 4096
        or artifacts["direction_support_chunk_record_count"] != 4096
        or artifacts["descriptor_dictionary_is_ordered_chunk_manifest"]
        is not True
        or artifacts[
            "every_direction_complete_support_is_ordered_chunk_replayable"
        ]
        is not True
        or artifacts["content_addressed_create_once"] is not True
        or artifacts["direction_artifact_count"] != 207
        or artifacts[
            "aggregate_support_lists_stored_by_hash_not_duplicated_in_direction_artifacts"
        ]
        is not True
        or execution["process_start_method"] != "fork"
        or not 1 <= execution["direction_worker_count"] <= 64
        or execution["deterministic_ordered_results"] is not True
        or execution["execution_tuning_has_no_effect_on_scientific_payload"]
        is not True
        or claim["status"] != STATUS
        or claim["structural_support_classification_complete"] is not True
        or any(claim[key] is not False for key in false_claims)
    ):
        raise FullBasisResidualSupportClassificationError(
            "ResidualSupportClassification StageSpec contract changed"
        )


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    try:
        parsed = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise FullBasisResidualSupportClassificationError(
            f"cannot load StageSpec: {exc}"
        ) from exc
    spec = dict(_mapping(parsed, "StageSpec"))
    validate_stage_spec(spec)
    return spec


def _read_typed(
    path: Path, artifact_type: str, content_hash: str, spec_hash: str | None = None
) -> dict[str, Any]:
    artifact = read_artifact(path, expected_content_hash=content_hash)
    _exact_keys(artifact, STRICT_ENVELOPE_KEYS, f"{artifact_type} envelope")
    if artifact["artifact_type"] != artifact_type:
        raise FullBasisResidualSupportClassificationError(
            f"foreign {artifact_type} artifact"
        )
    if spec_hash is not None and artifact["spec_hash"] != spec_hash:
        raise FullBasisResidualSupportClassificationError(
            f"foreign {artifact_type} StageSpec"
        )
    return artifact


@dataclass(frozen=True, slots=True)
class FrozenInputs:
    map_graph_payload: dict[str, Any]
    map_orbit_payload: dict[str, Any]
    map_certificate: dict[str, Any]
    qlift_manifest: dict[str, Any]
    kernel_vectors: tuple[dict[str, Any], ...]
    kernel_vector_hashes: tuple[str, ...]
    mbtd_witness: dict[str, Any]
    mbtd_witness_sha256: str


def _strict_kernel_vector(
    *,
    root: Path,
    content_hash: str,
    qlift_spec_hash: str,
    expected_index: int,
    expected_free_coordinate: int,
    expected_upstreams: list[str],
) -> dict[str, Any]:
    artifact = _read_typed(
        root / "LayeredQDsAffineSparseRationalVector" / f"{content_hash}.json",
        "LayeredQDsAffineSparseRationalVector",
        content_hash,
        qlift_spec_hash,
    )
    payload = dict(_mapping(artifact["payload"], "kernel vector payload"))
    required = {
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
    _exact_keys(payload, required, "kernel vector payload")
    entries = list(_sequence(payload["sparse_entries"], "kernel sparse entries"))
    dense = [[0, 1] for _ in range(1127)]
    previous = -1
    for entry_raw in entries:
        entry = _mapping(entry_raw, "kernel sparse entry")
        _exact_keys(
            entry,
            {
                "coordinate_index",
                "numerator",
                "denominator",
                "residues_in_reconstruction_prime_order",
                "CRT_residue",
            },
            "kernel sparse entry",
        )
        index = entry["coordinate_index"]
        numerator = entry["numerator"]
        denominator = entry["denominator"]
        if (
            type(index) is not int
            or not previous < index < 1127
            or type(numerator) is not int
            or type(denominator) is not int
            or denominator <= 0
            or numerator == 0
            or math.gcd(abs(numerator), denominator) != 1
        ):
            raise FullBasisResidualSupportClassificationError(
                "kernel rational sparse entry changed"
            )
        dense[index] = [numerator, denominator]
        previous = index
    if (
        artifact["upstream_hashes"] != expected_upstreams
        or payload["schema_version"] != 1
        or payload["vector_kind"] != "CANONICAL_KERNEL_DIRECTION"
        or payload["vector_index"] != expected_index
        or payload["free_coordinate_index"] != expected_free_coordinate
        or payload["coordinate_count"] != 1127
        or payload["nonzero_entry_count"] != len(entries)
        or payload["sparse_entries_sha256"] != canonical_json_hash(entries)
        or payload["dense_rational_vector_sha256"] != canonical_json_hash(dense)
        or payload["all_coordinates_uniquely_reconstructed_within_bound"]
        is not True
        or payload["exact_remap_to_all_reconstruction_primes_verified"]
        is not True
    ):
        raise FullBasisResidualSupportClassificationError(
            "kernel rational vector binding changed"
        )
    return payload


def _load_frozen_inputs(spec: Mapping[str, Any]) -> FrozenInputs:
    map_upstream = spec["upstream_map"]
    map_root = ROOT / map_upstream["artifact_root"]
    map_spec_hash = map_upstream["stage_spec_sha256"]
    graph = _read_typed(
        map_root
        / rimap.GRAPH_INVENTORY_TYPE
        / f"{map_upstream['graph_inventory_sha256']}.json",
        rimap.GRAPH_INVENTORY_TYPE,
        map_upstream["graph_inventory_sha256"],
        map_spec_hash,
    )
    orbit = _read_typed(
        map_root
        / rimap.ORBIT_INVENTORY_TYPE
        / f"{map_upstream['orbit_inventory_sha256']}.json",
        rimap.ORBIT_INVENTORY_TYPE,
        map_upstream["orbit_inventory_sha256"],
        map_spec_hash,
    )
    support = _read_typed(
        map_root
        / rimap.SUPPORT_INVENTORY_TYPE
        / f"{map_upstream['support_inventory_sha256']}.json",
        rimap.SUPPORT_INVENTORY_TYPE,
        map_upstream["support_inventory_sha256"],
        map_spec_hash,
    )
    map_certificate = _read_typed(
        map_root
        / rimap.CERTIFICATE_TYPE
        / f"{map_upstream['certificate_sha256']}.json",
        rimap.CERTIFICATE_TYPE,
        map_upstream["certificate_sha256"],
        map_spec_hash,
    )
    map_clean = _read_typed(
        map_root
        / rimap.CLEAN_REPLAY_TYPE
        / f"{map_upstream['clean_replay_sha256']}.json",
        rimap.CLEAN_REPLAY_TYPE,
        map_upstream["clean_replay_sha256"],
        map_spec_hash,
    )
    map_payload = map_certificate["payload"]
    if (
        map_certificate["upstream_hashes"]
        != sorted(
            {
                map_upstream["graph_inventory_sha256"],
                map_upstream["orbit_inventory_sha256"],
                map_upstream["support_inventory_sha256"],
            }
        )
        or map_payload["graph_inventory_sha256"]
        != map_upstream["graph_inventory_sha256"]
        or map_payload["orbit_inventory_sha256"]
        != map_upstream["orbit_inventory_sha256"]
        or map_payload["support_inventory_sha256"]
        != map_upstream["support_inventory_sha256"]
        or map_payload["status"]
        != "STRUCTURAL_INTEGRAND_MAP_ONLY_AWAITING_Q_LIFT_AND_BLIND_REDUCTION"
        or map_payload["current_207_dimensional_kernel_eliminated"] is not False
        or map_clean["payload"]["certificate_sha256"]
        != map_upstream["certificate_sha256"]
        or map_clean["payload"]["integration_reduction_or_zero_claim_verified"]
        is not False
        or support["payload"]["integration_zero_claim"] is not False
    ):
        raise FullBasisResidualSupportClassificationError(
            "final factorized map binding or claim boundary changed"
        )

    qlift = spec["upstream_Q_Dspin_lift"]
    qroot = ROOT / qlift["artifact_root"]
    manifest = _read_typed(
        qroot / "LayeredQDsAffineLiftManifest" / f"{qlift['manifest_sha256']}.json",
        "LayeredQDsAffineLiftManifest",
        qlift["manifest_sha256"],
        qlift["stage_spec_sha256"],
    )
    clean = _read_typed(
        qroot
        / "LayeredQDsAffineLiftCleanReplay"
        / f"{qlift['clean_replay_sha256']}.json",
        "LayeredQDsAffineLiftCleanReplay",
        qlift["clean_replay_sha256"],
        qlift["stage_spec_sha256"],
    )
    payload = manifest["payload"]
    rational = payload["rational_reconstruction"]
    kernel_hashes = tuple(rational["canonical_kernel_vector_sha256s"])
    vector_hashes = [
        rational["affine_intercept_vector_sha256"],
        rational["affine_slope_vector_sha256"],
        *kernel_hashes,
    ]
    free_coordinates = payload["canonical_affine_gauge"]["free_coordinates"]
    signatures = payload["parallel_live_closure"][
        "live_rank_pivot_nullity_signatures"
    ]
    if not signatures or any(
        signature["layer_ranks"] != [547, 265, 104, 4]
        or signature["layer_cumulative_ranks"] != [547, 812, 916, 920]
        or signature["final_rank"] != 920
        or signature["final_nullity"] != 207
        or signature["all_three_augmented_systems_consistent"] is not True
        for signature in signatures
    ):
        raise FullBasisResidualSupportClassificationError(
            "M/B/T/D kernel upstream witness changed"
        )
    unique_layer_pivot_hashes = {
        tuple(signature["layer_pivots_sha256"]) for signature in signatures
    }
    if len(unique_layer_pivot_hashes) != 1:
        raise FullBasisResidualSupportClassificationError(
            "M/B/T/D pivot witnesses differ across live groups"
        )
    mbtd_witness = {
        "layer_order": ["M", "B", "T", "D"],
        "layer_ranks": [547, 265, 104, 4],
        "layer_cumulative_ranks": [547, 812, 916, 920],
        "layer_pivots_sha256": list(next(iter(unique_layer_pivot_hashes))),
        "final_rank": 920,
        "final_nullity": 207,
        "live_group_count": len(signatures),
        "all_augmented_systems_consistent": True,
        "upstream_live_signature_list_sha256": payload["parallel_live_closure"][
            "live_rank_pivot_nullity_signatures_sha256"
        ],
    }
    expected_vector_upstreams = sorted(
        {
            payload["production_batch_manifest_sha256"],
            *payload["parallel_live_closure"]["candidate_sha256s"],
        }
    )
    if (
        payload["status"] != "Q_DS_AFFINE_CANONICAL_GAUGE_LIFT_S_PENDING"
        or payload["basis_binding"]["orbit_coordinates_sha256"]
        != qlift["orbit_coordinates_sha256"]
        or payload["basis_binding"]["orbit_coordinate_count"] != 1127
        or payload["canonical_affine_gauge"]["free_coordinates_sha256"]
        != qlift["free_coordinates_sha256"]
        or payload["parallel_live_closure"][
            "live_rank_pivot_nullity_signatures_sha256"
        ]
        != qlift["live_rank_pivot_nullity_signatures_sha256"]
        or len(vector_hashes) != qlift["rational_vector_count"]
        or canonical_json_hash(vector_hashes)
        != qlift["rational_vector_sha256_list_sha256"]
        or len(kernel_hashes) != qlift["canonical_kernel_direction_count"]
        or canonical_json_hash(list(kernel_hashes))
        != qlift["canonical_kernel_vector_sha256_list_sha256"]
        or len(free_coordinates) != len(kernel_hashes)
        or clean["payload"]["lift_manifest_sha256"] != qlift["manifest_sha256"]
        or clean["payload"]["rational_vector_live_rebuild_count"] != 209
        or clean["payload"]["all_sparse_rational_vectors_default_live_rebuilt"]
        is not True
        or clean["payload"]["S_layer_opened"] is not False
        or clean["payload"]["sealed_validation_opened"] is not False
        or payload["claim_boundary"]["S_layer_opened"] is not False
        or payload["claim_boundary"]["sealed_validation_opened"] is not False
    ):
        raise FullBasisResidualSupportClassificationError(
            "Q[Dspin] manifest, 209-vector list, or clean replay binding changed"
        )
    kernel_vectors = tuple(
        _strict_kernel_vector(
            root=qroot,
            content_hash=content_hash,
            qlift_spec_hash=qlift["stage_spec_sha256"],
            expected_index=index,
            expected_free_coordinate=free_coordinates[index],
            expected_upstreams=expected_vector_upstreams,
        )
        for index, content_hash in enumerate(kernel_hashes)
    )
    if graph["payload"]["graph_count"] != 297 or orbit["payload"][
        "orbit_coordinates_sha256"
    ] != qlift["orbit_coordinates_sha256"]:
        raise FullBasisResidualSupportClassificationError(
            "map/Q[Dspin] coordinate interface changed"
        )
    return FrozenInputs(
        map_graph_payload=graph["payload"],
        map_orbit_payload=orbit["payload"],
        map_certificate=map_certificate,
        qlift_manifest=manifest,
        kernel_vectors=kernel_vectors,
        kernel_vector_hashes=kernel_hashes,
        mbtd_witness=mbtd_witness,
        mbtd_witness_sha256=canonical_json_hash(mbtd_witness),
    )


def _canonical_tree_subset(leaves: Sequence[int]) -> tuple[int, ...]:
    subset = tuple(sorted(int(value) for value in leaves))
    complement = tuple(value for value in range(1, 6) if value not in subset)
    return min((subset, complement), key=lambda value: (len(value), value))


def _quotient_linear_vector(
    coefficients: Sequence[int], physical_polarization_leg: int
) -> tuple[int, ...]:
    values = [int(value) for value in coefficients]
    polarization_index = physical_polarization_leg - 1
    anchor = next(index for index in range(5) if index != polarization_index)
    baseline = values[anchor]
    values = [value - baseline for value in values]
    values[polarization_index] = 0
    return tuple(values)


def _normalize_external_linear_factor(
    coefficients: Sequence[int], physical_polarization_leg: int
) -> tuple[int, tuple[int, ...]]:
    vector = _quotient_linear_vector(coefficients, physical_polarization_leg)
    first = next((value for value in vector if value), None)
    if first is None:
        raise FullBasisResidualSupportClassificationError(
            "external linear tensor factor became zero"
        )
    sign = 1 if first > 0 else -1
    return sign, tuple(sign * value for value in vector)


def _source_category(graph: Mapping[str, Any], sector: str) -> str:
    if graph["channel_class"] == "FORMAL_EXTERNAL_BUBBLE_RETAINED":
        return "FORMAL_EXTERNAL_GRAPH"
    if sector == "EXTERNAL_BUBBLE_SCALAR_SOURCE":
        return "CONTACT_GENERATED_EXTERNAL_BUBBLE"
    if sector == "TADPOLE_SCALAR_SOURCE":
        return "CONTACT_GENERATED_TADPOLE"
    if sector == "NO_DENOMINATOR_SCALAR_SOURCE":
        return "CONTACT_GENERATED_ZERO_DENOMINATOR"
    return "REGULAR"


def _physical_descriptor(
    graph: Mapping[str, Any],
    descendant: Mapping[str, Any],
    descriptor: Mapping[str, Any],
) -> tuple[list[Any], int, str]:
    denominator_indices = {
        record["target_index"] for record in graph["loop_denominator_map"]
    }
    positions = descendant["master_route_positions"]
    contact = rimap._contact_transcription(
        descriptor["contact_tag"], positions, denominator_indices
    )
    loop_support = rimap._loop_polarization_support(descriptor, positions)
    external_tensor = rimap._external_tensor_support(descriptor, positions)
    external_s = rimap._external_s_support(descriptor, positions)
    coefficient_sign = 1
    inverse_tree_factors = []
    zero_tree_factors = []
    for propagator in graph["propagators"]:
        if propagator["kind"] != "tree":
            continue
        subset = list(_canonical_tree_subset(propagator["leaf_set"]))
        if propagator["formal_inverse_retained"]:
            inverse_tree_factors.append(subset)
        elif propagator["inverse_forbidden_due_to_zero_factor"]:
            zero_tree_factors.append(subset)
        else:
            raise FullBasisResidualSupportClassificationError(
                "tree propagator has neither inverse nor zero-factor status"
            )
    noncanonical_squares = sorted(
        list(record["effective_square_shift_mod_momentum_conservation"])
        for record in contact["noncanonical_route_square_factors"]
    )
    tensor_factors: list[list[Any]] = []
    for factor in loop_support:
        orientation = factor["loop_orientation"]
        effective = [
            orientation * value for value in factor["actual_shift_coefficients"]
        ]
        shift = _quotient_linear_vector(
            effective, factor["physical_polarization_leg"]
        )
        coefficient_sign *= orientation
        tensor_factors.append(
            ["L", factor["physical_polarization_leg"], list(shift)]
        )
    for factor in external_tensor:
        if factor["tensor_kind"] == "EXTERNAL_POLARIZATION_DOT_POLARIZATION":
            tensor_factors.append(
                ["E", *sorted(factor["physical_polarization_legs"])]
            )
            continue
        raw = [0] * 5
        for term in factor["terms"]:
            raw[term["physical_momentum_leg"] - 1] += term["coefficient"]
        sign, vector = _normalize_external_linear_factor(
            raw, factor["physical_polarization_leg"]
        )
        coefficient_sign *= sign
        tensor_factors.append(
            ["KDOT_E", factor["physical_polarization_leg"], list(vector)]
        )
    s_factors: Counter[tuple[int, int]] = Counter()
    for factor in external_s:
        pair = tuple(sorted(factor["physical_momentum_legs"]))
        s_factors[pair] += factor["exponent"]
    powers = list(contact["denominator_powers_a1_to_a5_after_contact"])
    sector = rimap._raw_denominator_sector(powers)
    # This compact positional record is the canonical physical key.  The
    # component order is committed once in the descriptor-dictionary artifact.
    # Avoiding millions of repeated JSON object keys keeps the 1.59M-record
    # dictionary auditable without multiplying memory and disk use.
    payload: list[Any] = [
        powers,
        sorted(inverse_tree_factors),
        sorted(zero_tree_factors),
        noncanonical_squares,
        sorted(tensor_factors),
        [
            [*pair, exponent]
            for pair, exponent in sorted(s_factors.items())
            if exponent
        ],
    ]
    return payload, coefficient_sign, _source_category(graph, sector)


def _validate_physical_descriptor_components(components: Any) -> None:
    if not isinstance(components, list) or len(components) != len(
        DESCRIPTOR_COMPONENT_FORMAT
    ):
        raise FullBasisResidualSupportClassificationError(
            "physical descriptor must have exactly six positional components"
        )
    powers, inverse_trees, zero_trees, route_squares, tensors, s_factors = (
        components
    )
    if (
        not isinstance(powers, list)
        or len(powers) != 5
        or any(type(value) is not int for value in powers)
    ):
        raise FullBasisResidualSupportClassificationError(
            "physical descriptor denominator powers changed"
        )
    for label, factors, allowed_lengths in (
        ("nonzero tree inverse", inverse_trees, {2}),
        ("unresolved zero tree", zero_trees, {0, 1}),
    ):
        if not isinstance(factors, list) or factors != sorted(factors):
            raise FullBasisResidualSupportClassificationError(
                f"physical descriptor {label} factors are not canonical"
            )
        for factor in factors:
            if (
                not isinstance(factor, list)
                or len(factor) not in allowed_lengths
                or factor != sorted(set(factor))
                or any(type(value) is not int or not 1 <= value <= 5 for value in factor)
            ):
                raise FullBasisResidualSupportClassificationError(
                    f"physical descriptor {label} factor changed"
                )
    if not isinstance(route_squares, list) or route_squares != sorted(route_squares):
        raise FullBasisResidualSupportClassificationError(
            "physical descriptor route-square factors are not canonical"
        )
    for shift in route_squares:
        if (
            not isinstance(shift, list)
            or len(shift) != 5
            or shift[-1] != 0
            or any(type(value) is not int for value in shift)
        ):
            raise FullBasisResidualSupportClassificationError(
                "physical descriptor route-square shift changed"
            )
    if not isinstance(tensors, list) or tensors != sorted(tensors):
        raise FullBasisResidualSupportClassificationError(
            "physical descriptor tensor factors are not canonical"
        )
    for factor in tensors:
        if not isinstance(factor, list) or not factor:
            raise FullBasisResidualSupportClassificationError(
                "physical descriptor tensor factor changed"
            )
        kind = factor[0]
        if kind == "E":
            valid = (
                len(factor) == 3
                and all(type(value) is int and 1 <= value <= 5 for value in factor[1:])
                and factor[1] <= factor[2]
            )
        elif kind in {"L", "KDOT_E"}:
            valid = (
                len(factor) == 3
                and type(factor[1]) is int
                and 1 <= factor[1] <= 5
                and isinstance(factor[2], list)
                and len(factor[2]) == 5
                and factor[2][factor[1] - 1] == 0
                and (kind == "L" or any(factor[2]))
                and all(type(value) is int for value in factor[2])
            )
        else:
            valid = False
        if not valid:
            raise FullBasisResidualSupportClassificationError(
                "physical descriptor tensor factor changed"
            )
    if not isinstance(s_factors, list) or s_factors != sorted(s_factors):
        raise FullBasisResidualSupportClassificationError(
            "physical descriptor physical-s factors are not canonical"
        )
    for factor in s_factors:
        if (
            not isinstance(factor, list)
            or len(factor) != 3
            or any(type(value) is not int for value in factor)
            or not (1 <= factor[0] < factor[1] <= 5)
            or factor[2] == 0
        ):
            raise FullBasisResidualSupportClassificationError(
                "physical descriptor physical-s factor changed"
            )


@dataclass(slots=True)
class OrbitImageBuild:
    rows: dict[int, tuple[tuple[int, int, int], ...]]
    descriptor_hashes: tuple[bytes, ...]
    descriptor_payloads: tuple[list[Any], ...]
    orbit_audit_payload: dict[str, Any]
    pilot_metrics: dict[str, int]


def _scaled_vector_entries(payload: Mapping[str, Any]) -> tuple[int, list[tuple[int, int]]]:
    scale = 1
    for entry in payload["sparse_entries"]:
        scale = math.lcm(scale, entry["denominator"])
    return scale, [
        (
            entry["coordinate_index"],
            entry["numerator"] * (scale // entry["denominator"]),
        )
        for entry in payload["sparse_entries"]
    ]


def _build_orbit_images(
    spec: Mapping[str, Any], inputs: FrozenInputs
) -> OrbitImageBuild:
    graph_payload = inputs.map_graph_payload
    orbit_payload = inputs.map_orbit_payload
    selected_graphs = [
        graph
        for graph in graph_payload["graphs"]
        if graph["channel_class"]
        in {"REGULAR_RETAINED", "FORMAL_EXTERNAL_BUBBLE_RETAINED"}
    ]
    graph_descendant_pair_count = sum(
        len(graph["descendant_master_terms"]) for graph in selected_graphs
    )
    descriptors = {
        record["standard_column_id"]: record
        for record in orbit_payload["standard_descriptors"]
    }
    coordinates = {
        record["coordinate_index"]: record
        for record in orbit_payload["orbit_coordinates"]
    }
    needed_coordinates = sorted(
        {
            entry["coordinate_index"]
            for vector in inputs.kernel_vectors
            for entry in vector["sparse_entries"]
        }
    )
    pilot_scale, pilot_entries = _scaled_vector_entries(
        inputs.kernel_vectors[spec["fixed_input_inventory"]["pilot_direction_index"]]
    )
    pilot_weights = dict(pilot_entries)
    descriptor_index_by_hash: dict[bytes, int] = {}
    descriptor_hashes: list[bytes] = []
    descriptor_payloads: list[list[Any]] = []
    rows: dict[int, tuple[tuple[int, int, int], ...]] = {}
    orbit_records = []
    pilot_direct: dict[int, int] = {}
    union_member_count = 0
    union_atom_count = 0
    for coordinate_index in needed_coordinates:
        coordinate = coordinates[coordinate_index]
        union_member_count += len(coordinate["members"])
        raw_atom_count = len(coordinate["members"]) * graph_descendant_pair_count
        union_atom_count += raw_atom_count
        accumulator: dict[int, int] = {}
        for member in coordinate["members"]:
            standard = descriptors[member["standard_column_id"]]
            member_coefficient = member["coefficient"]
            for graph in selected_graphs:
                graph_weight = Fraction(graph["ring_channel_coefficient"]) * Fraction(
                    graph["symmetry_factor"]
                )
                if graph_weight.denominator != 1:
                    raise FullBasisResidualSupportClassificationError(
                        "selected graph ring/symmetry weight is not integral"
                    )
                for descendant in graph["descendant_master_terms"]:
                    physical, normalization_sign, category = _physical_descriptor(
                        graph, descendant, standard
                    )
                    digest = sha256(
                        canonical_json_bytes([DESCRIPTOR_SCHEMA_ID, physical])
                    ).digest()
                    descriptor_index = descriptor_index_by_hash.get(digest)
                    if descriptor_index is None:
                        _validate_physical_descriptor_components(physical)
                        descriptor_index = len(descriptor_hashes)
                        descriptor_index_by_hash[digest] = descriptor_index
                        descriptor_hashes.append(digest)
                        descriptor_payloads.append(physical)
                    elif descriptor_payloads[descriptor_index] != physical:
                        raise FullBasisResidualSupportClassificationError(
                            "physical descriptor SHA-256 collision detected"
                        )
                    category_index = CATEGORY_INDEX[category]
                    combined_index = descriptor_index * len(CATEGORIES) + category_index
                    coefficient = (
                        member_coefficient
                        * int(graph_weight)
                        * descendant["coefficient"]
                        * normalization_sign
                    )
                    value = accumulator.get(combined_index, 0) + coefficient
                    if value:
                        accumulator[combined_index] = value
                    else:
                        accumulator.pop(combined_index, None)
                    pilot_weight = pilot_weights.get(coordinate_index)
                    if pilot_weight is not None:
                        pilot_value = pilot_direct.get(descriptor_index, 0) + (
                            pilot_weight * coefficient
                        )
                        pilot_direct[descriptor_index] = pilot_value
        entries = tuple(
            (combined // len(CATEGORIES), combined % len(CATEGORIES), coefficient)
            for combined, coefficient in sorted(accumulator.items())
        )
        rows[coordinate_index] = entries
        row_commitment = [
            [descriptor_hashes[index].hex(), CATEGORIES[category], coefficient]
            for index, category, coefficient in entries
        ]
        orbit_records.append(
            {
                "coordinate_index": coordinate_index,
                "coordinate_id": coordinate["coordinate_id"],
                "standard_member_count": len(coordinate["members"]),
                "raw_structural_atom_count": raw_atom_count,
                "nonzero_orbit_image_category_entry_count": len(entries),
                "orbit_image_sha256": canonical_json_hash(row_commitment),
            }
        )
    pilot_nonzero = sum(value != 0 for value in pilot_direct.values())
    pilot_metrics = {
        "direction_index": spec["fixed_input_inventory"]["pilot_direction_index"],
        "integer_normalization_scale": pilot_scale,
        "pre_cancellation_physical_key_count": len(pilot_direct),
        "exact_zero_physical_key_count": len(pilot_direct) - pilot_nonzero,
        "nonzero_physical_support_count": pilot_nonzero,
    }
    fixed = spec["fixed_input_inventory"]
    total_sparse_entries = sum(
        vector["nonzero_entry_count"] for vector in inputs.kernel_vectors
    )
    total_direction_members = sum(
        sum(len(coordinates[entry["coordinate_index"]]["members"]) for entry in vector["sparse_entries"])
        for vector in inputs.kernel_vectors
    )
    if (
        graph_descendant_pair_count != fixed["selected_graph_descendant_pair_count"]
        or len(needed_coordinates) != fixed["kernel_union_orbit_coordinate_count"]
        or union_member_count != fixed["kernel_union_standard_member_count"]
        or union_atom_count != fixed["kernel_union_structural_atom_count"]
        or total_sparse_entries != fixed["total_kernel_sparse_orbit_entry_count"]
        or total_direction_members != fixed["total_direction_standard_member_count"]
        or total_direction_members * graph_descendant_pair_count
        != fixed["total_direction_structural_atom_update_count"]
        or len(pilot_weights) != fixed["pilot_orbit_nonzero_count"]
        or sum(len(coordinates[index]["members"]) for index in pilot_weights)
        != fixed["pilot_standard_member_count"]
        or fixed["pilot_standard_member_count"] * graph_descendant_pair_count
        != fixed["pilot_structural_atom_count"]
        or pilot_metrics["pre_cancellation_physical_key_count"]
        != fixed["pilot_pre_cancellation_physical_key_count"]
        or pilot_metrics["exact_zero_physical_key_count"]
        != fixed["pilot_exact_zero_physical_key_count"]
        or pilot_metrics["nonzero_physical_support_count"]
        != fixed["pilot_nonzero_physical_support_count"]
    ):
        raise FullBasisResidualSupportClassificationError(
            "kernel-union inventory or registered pilot metrics changed"
        )
    orbit_audit_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "kernel_union_orbit_coordinate_count": len(needed_coordinates),
        "kernel_union_standard_member_count": union_member_count,
        "kernel_union_structural_atom_count": union_atom_count,
        "physical_descriptor_count": len(descriptor_hashes),
        "orbit_records": orbit_records,
        "orbit_records_sha256": canonical_json_hash(orbit_records),
        "registered_direction_zero_pilot": pilot_metrics,
        "particular_vectors_consumed": False,
        "integration_or_scaleless_filter_applied": False,
    }
    return OrbitImageBuild(
        rows=rows,
        descriptor_hashes=tuple(descriptor_hashes),
        descriptor_payloads=tuple(descriptor_payloads),
        orbit_audit_payload=orbit_audit_payload,
        pilot_metrics=pilot_metrics,
    )


def _standard_support(
    orbit_payload: Mapping[str, Any], vector: Mapping[str, Any]
) -> list[dict[str, Any]]:
    coordinates = {
        record["coordinate_index"]: record
        for record in orbit_payload["orbit_coordinates"]
    }
    descriptors = {
        record["standard_column_id"]: record
        for record in orbit_payload["standard_descriptors"]
    }
    result = []
    for entry in vector["sparse_entries"]:
        coordinate = coordinates[entry["coordinate_index"]]
        coordinate_coefficient = Fraction(entry["numerator"], entry["denominator"])
        for member in coordinate["members"]:
            coefficient = coordinate_coefficient * member["coefficient"]
            descriptor = descriptors[member["standard_column_id"]]
            result.append(
                {
                    "standard_index": descriptor["standard_index"],
                    "standard_column_id": member["standard_column_id"],
                    "module": descriptor["module"],
                    "orbit_coordinate_index": entry["coordinate_index"],
                    "numerator": coefficient.numerator,
                    "denominator": coefficient.denominator,
                }
            )
    result.sort(key=lambda record: record["standard_index"])
    if len({record["standard_column_id"] for record in result}) != len(result):
        raise FullBasisResidualSupportClassificationError(
            "kernel direction standard support repeats a frozen column"
        )
    return result


_WORKER_ROWS: dict[int, tuple[tuple[int, int, int], ...]] = {}
_WORKER_DESCRIPTOR_HASHES: tuple[bytes, ...] = ()
_WORKER_AUDIT_PROFILES: tuple[tuple[str, int, int], ...] = ()
_WORKER_MBTD_WITNESS_SHA256 = ""
_WORKER_SUPPORT_RUNTIME: dict[str, Any] | None = None


def _projection_bucket_and_weight(
    implementation: str, digest: bytes, prime: int, bucket_count: int
) -> tuple[int, int]:
    domain = implementation.encode("ascii") + b"\0" + digest
    if implementation == "sha256_sparse_bucket_projection_v1":
        projected = sha256(domain).digest()
    elif implementation == "blake2b_sparse_bucket_projection_v1":
        projected = blake2b(domain, digest_size=32).digest()
    else:
        raise FullBasisResidualSupportClassificationError(
            "unknown support-rank projection implementation"
        )
    bucket = int.from_bytes(projected[:8], "big") % bucket_count
    weight = int.from_bytes(projected[8:16], "big") % (prime - 1) + 1
    return bucket, weight


def _reduced_pair(numerator: int, denominator: int) -> tuple[int, int]:
    divisor = math.gcd(abs(numerator), denominator)
    return numerator // divisor, denominator // divisor


def _classify_direction_task(task: Mapping[str, Any]) -> dict[str, Any]:
    vector = task["vector"]
    vector_hash = task["vector_sha256"]
    standard_support = task["standard_support"]
    scale, scaled_entries = _scaled_vector_entries(vector)
    accumulator: dict[int, int] = {}
    row_entry_update_count = 0
    for coordinate_index, coordinate_coefficient in scaled_entries:
        row = _WORKER_ROWS[coordinate_index]
        row_entry_update_count += len(row)
        for descriptor_index, category_index, coefficient in row:
            combined = descriptor_index * len(CATEGORIES) + category_index
            value = accumulator.get(combined, 0) + coordinate_coefficient * coefficient
            if value:
                accumulator[combined] = value
            else:
                accumulator.pop(combined, None)
    category_entries = sorted(
        (
            combined // len(CATEGORIES),
            combined % len(CATEGORIES),
            coefficient,
        )
        for combined, coefficient in accumulator.items()
        if coefficient
    )
    aggregate_records: list[list[Any]] = []
    category_records: dict[str, list[list[Any]]] = {category: [] for category in CATEGORIES}
    mixed_descriptor_count = 0
    cross_category_zero_descriptor_count = 0
    sketch_rows = [
        [0] * bucket_count
        for _, _, bucket_count in _WORKER_AUDIT_PROFILES
    ]
    index = 0
    while index < len(category_entries):
        descriptor_index = category_entries[index][0]
        group = []
        while index < len(category_entries) and category_entries[index][0] == descriptor_index:
            group.append(category_entries[index])
            index += 1
        total = sum(record[2] for record in group)
        digest = _WORKER_DESCRIPTOR_HASHES[descriptor_index]
        for _, category_index, coefficient in group:
            category = CATEGORIES[category_index]
            category_numerator, category_denominator = _reduced_pair(coefficient, scale)
            category_records[category].append(
                [digest.hex(), category_numerator, category_denominator]
            )
        if len(group) > 1:
            mixed_descriptor_count += 1
        if total == 0:
            cross_category_zero_descriptor_count += 1
            continue
        numerator, denominator = _reduced_pair(total, scale)
        aggregate_records.append([digest.hex(), numerator, denominator])
        for profile_index, (implementation, prime, bucket_count) in enumerate(
            _WORKER_AUDIT_PROFILES
        ):
            bucket, weight = _projection_bucket_and_weight(
                implementation, digest, prime, bucket_count
            )
            sketch_rows[profile_index][bucket] = (
                sketch_rows[profile_index][bucket] + (total % prime) * weight
            ) % prime
    aggregate_records.sort(key=lambda record: record[0])
    for records in category_records.values():
        records.sort(key=lambda record: record[0])
    active_categories = [
        category for category in CATEGORIES if category_records[category]
    ]
    if not aggregate_records:
        classification = "EXACT_ZERO_IMAGE"
    elif len(active_categories) == 1:
        classification = active_categories[0]
    else:
        classification = "MIXED"
    category_summary = [
        {
            "category": category,
            "nonzero_physical_descriptor_count": len(category_records[category]),
            "contiguous_category_expanded_support_start": sum(
                len(category_records[previous])
                for previous in CATEGORIES[:CATEGORY_INDEX[category]]
            ),
            "contiguous_category_expanded_support_count": len(
                category_records[category]
            ),
            "aggregate_category_support_sha256": canonical_json_hash(
                category_records[category]
            ),
        }
        for category in CATEGORIES
    ]
    payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "direction_index": vector["vector_index"],
        "free_coordinate_index": vector["free_coordinate_index"],
        "Q_Dspin_kernel_vector_sha256": vector_hash,
        "Q_Dspin_sparse_entries_sha256": vector["sparse_entries_sha256"],
        "Q_Dspin_dense_rational_vector_sha256": vector[
            "dense_rational_vector_sha256"
        ],
        "orbit_sparse_entry_count": vector["nonzero_entry_count"],
        "integer_row_normalization_scale": scale,
        "standard_basis_support": standard_support,
        "standard_basis_support_count": len(standard_support),
        "standard_basis_support_sha256": canonical_json_hash(standard_support),
        "orbit_image_category_entry_update_count": row_entry_update_count,
        "nonzero_category_entry_count_after_exact_cancellation": len(
            category_entries
        ),
        "cross_category_exact_zero_physical_descriptor_count": (
            cross_category_zero_descriptor_count
        ),
        "nonzero_aggregate_physical_support_count": len(aggregate_records),
        "aggregate_physical_support_sha256": canonical_json_hash(aggregate_records),
        "aggregate_support_record_format": list(SUPPORT_RECORD_FORMAT),
        "category_support": category_summary,
        "category_expanded_support_record_format": [
            "category_index",
            *SUPPORT_RECORD_FORMAT,
        ],
        "active_nonzero_categories": active_categories,
        "mixed_provenance_physical_descriptor_count": mixed_descriptor_count,
        "direction_classification": classification,
        "M_B_T_D_kernel_upstream_witness_sha256": _WORKER_MBTD_WITNESS_SHA256,
        "particular_vector_consumed": False,
        "IBP_scaleless_or_integration_rule_consumed": False,
        "direction_integrates_to_zero_claim": False,
        "current_207_dimensional_kernel_eliminated": False,
    }
    category_expanded_records = [
        [CATEGORY_INDEX[category], *record]
        for category in CATEGORIES
        for record in category_records[category]
    ]
    payload["category_expanded_support_record_count"] = len(
        category_expanded_records
    )
    payload["category_expanded_support_sha256"] = canonical_json_hash(
        category_expanded_records
    )
    payload[
        "aggregate_support_exactly_derivable_from_category_expanded_support"
    ] = True
    return {
        "payload": payload,
        "sketch_rows": sketch_rows,
        "category_expanded_records": category_expanded_records,
    }


def _rank_mod(matrix: Sequence[Sequence[int]], prime: int) -> tuple[int, list[int]]:
    rows = [list(int(value) % prime for value in row) for row in matrix]
    if not rows:
        return 0, []
    row_count = len(rows)
    column_count = len(rows[0])
    pivot_row = 0
    pivots = []
    for column in range(column_count):
        selected = next(
            (row for row in range(pivot_row, row_count) if rows[row][column]),
            None,
        )
        if selected is None:
            continue
        rows[pivot_row], rows[selected] = rows[selected], rows[pivot_row]
        inverse = pow(rows[pivot_row][column], -1, prime)
        rows[pivot_row] = [value * inverse % prime for value in rows[pivot_row]]
        for row in range(row_count):
            if row == pivot_row or not rows[row][column]:
                continue
            factor = rows[row][column]
            rows[row] = [
                (left - factor * right) % prime
                for left, right in zip(rows[row], rows[pivot_row])
            ]
        pivots.append(column)
        pivot_row += 1
        if pivot_row == row_count:
            break
    return pivot_row, pivots


def _aggregate_integer_support_row(
    task: Mapping[str, Any],
) -> tuple[int, dict[int, int]]:
    """Regenerate one exact aggregate image row without retaining categories.

    This path is deliberately separate from the fast modular sketches.  It is
    invoked only if either registered projection fails to have full row rank.
    The returned integer row is the rational image multiplied by the positive
    LCM of the direction's coordinate denominators.
    """

    scale, scaled_entries = _scaled_vector_entries(task["vector"])
    aggregate: dict[int, int] = {}
    for coordinate_index, coordinate_coefficient in scaled_entries:
        for descriptor_index, _category_index, coefficient in _WORKER_ROWS[
            coordinate_index
        ]:
            value = aggregate.get(descriptor_index, 0) + (
                coordinate_coefficient * coefficient
            )
            if value:
                aggregate[descriptor_index] = value
            else:
                aggregate.pop(descriptor_index, None)
    return scale, aggregate


def _normalise_coupled_integer_rows(
    row: dict[int, int], combination: dict[int, int]
) -> tuple[dict[int, int], dict[int, int]]:
    divisor = 0
    for value in (*row.values(), *combination.values()):
        divisor = math.gcd(divisor, abs(value))
    if divisor > 1:
        row = {key: value // divisor for key, value in row.items()}
        combination = {
            key: value // divisor for key, value in combination.items()
        }
    leading = row[min(row)] if row else combination[min(combination)]
    if leading < 0:
        row = {key: -value for key, value in row.items()}
        combination = {key: -value for key, value in combination.items()}
    return row, combination


def _fraction_free_eliminate(
    row: dict[int, int],
    combination: dict[int, int],
    pivot: int,
    basis_row: Mapping[int, int],
    basis_combination: Mapping[int, int],
) -> tuple[dict[int, int], dict[int, int]]:
    left_multiplier = basis_row[pivot]
    right_multiplier = row[pivot]
    reduced = {
        key: left_multiplier * value for key, value in row.items()
    }
    for key, value in basis_row.items():
        updated = reduced.get(key, 0) - right_multiplier * value
        if updated:
            reduced[key] = updated
        else:
            reduced.pop(key, None)
    reduced_combination = {
        key: left_multiplier * value for key, value in combination.items()
    }
    for key, value in basis_combination.items():
        updated = reduced_combination.get(key, 0) - right_multiplier * value
        if updated:
            reduced_combination[key] = updated
        else:
            reduced_combination.pop(key, None)
    return _normalise_coupled_integer_rows(reduced, reduced_combination)


def _exact_Q_rank_fallback(tasks: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Perform deterministic sparse fraction-free elimination over Q.

    The fallback also tracks relations between the normalized integer rows.
    Those relations are rescaled back to the original rational kernel images,
    so a non-full result carries an exact kernel basis rather than a guessed
    dimension.
    """

    basis: dict[int, tuple[dict[int, int], dict[int, int]]] = {}
    scales: list[int] = []
    row_hashes: list[str] = []
    kernel_basis: list[list[list[int]]] = []
    for task_index, task in enumerate(tasks):
        scale, row = _aggregate_integer_support_row(task)
        scales.append(scale)
        row_hashes.append(
            canonical_json_hash(
                [
                    [_WORKER_DESCRIPTOR_HASHES[index].hex(), coefficient]
                    for index, coefficient in sorted(row.items())
                ]
            )
        )
        combination = {task_index: 1}
        row, combination = _normalise_coupled_integer_rows(row, combination)
        for pivot in sorted(basis):
            if pivot not in row:
                continue
            basis_row, basis_combination = basis[pivot]
            row, combination = _fraction_free_eliminate(
                row,
                combination,
                pivot,
                basis_row,
                basis_combination,
            )
        if row:
            basis[min(row)] = (row, combination)
            continue
        original_image_relation = {
            tasks[index]["vector"]["vector_index"]: coefficient * scales[index]
            for index, coefficient in combination.items()
            if coefficient
        }
        divisor = 0
        for coefficient in original_image_relation.values():
            divisor = math.gcd(divisor, abs(coefficient))
        if divisor > 1:
            original_image_relation = {
                index: coefficient // divisor
                for index, coefficient in original_image_relation.items()
            }
        first_index = min(original_image_relation)
        if original_image_relation[first_index] < 0:
            original_image_relation = {
                index: -coefficient
                for index, coefficient in original_image_relation.items()
            }
        kernel_basis.append(
            [
                [index, coefficient, 1]
                for index, coefficient in sorted(original_image_relation.items())
            ]
        )
    rank = len(basis)
    if len(kernel_basis) != len(tasks) - rank:
        raise FullBasisResidualSupportClassificationError(
            "exact Q fallback rank/nullity bookkeeping changed"
        )
    pivot_hashes = [
        _WORKER_DESCRIPTOR_HASHES[index].hex() for index in sorted(basis)
    ]
    return {
        "implementation": "sparse_fraction_free_integer_elimination_over_Q_v1",
        "executed": True,
        "input_integer_support_row_sha256s": row_hashes,
        "input_integer_support_row_sha256s_sha256": canonical_json_hash(
            row_hashes
        ),
        "rank_over_Q": rank,
        "pivot_physical_source_descriptor_sha256s": pivot_hashes,
        "pivot_physical_source_descriptor_sha256s_sha256": canonical_json_hash(
            pivot_hashes
        ),
        "kernel_basis_record_format": [
            "direction_index",
            "reduced_integer_numerator",
            "positive_denominator",
        ],
        "kernel_basis": kernel_basis,
        "kernel_basis_sha256": canonical_json_hash(kernel_basis),
    }


def _atomic_write(path: Path, artifact: Mapping[str, Any]) -> Path:
    verify_artifact(artifact)
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = (
        json.dumps(artifact, ensure_ascii=False, allow_nan=False, indent=2, sort_keys=True)
        + "\n"
    ).encode("utf-8")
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
            existing = read_artifact(path)
            if canonical_json_bytes(existing) != canonical_json_bytes(dict(artifact)):
                raise FullBasisResidualSupportClassificationError(
                    f"immutable artifact conflict at {path}"
                )
    finally:
        temporary.unlink(missing_ok=True)
    return path


def _store(root: Path, artifact: Mapping[str, Any]) -> Path:
    return _atomic_write(
        root / artifact["artifact_type"] / f"{artifact['content_hash']}.json",
        artifact,
    )


def _store_or_verify_generated_component(
    root: Path,
    artifact: Mapping[str, Any],
    *,
    spec_hash: str,
    store: bool,
    verify_existing: bool,
) -> None:
    if store and verify_existing:
        raise FullBasisResidualSupportClassificationError(
            "cannot store and verify a generated component simultaneously"
        )
    if store:
        _store(root, artifact)
        return
    if not verify_existing:
        return
    on_disk = _read_typed(
        root
        / artifact["artifact_type"]
        / f"{artifact['content_hash']}.json",
        artifact["artifact_type"],
        artifact["content_hash"],
        spec_hash,
    )
    if canonical_json_bytes(on_disk) != canonical_json_bytes(dict(artifact)):
        raise FullBasisResidualSupportClassificationError(
            "strict clean replay chunk differs from exact regeneration"
        )


def _descriptor_dictionary_from_ordered_chunks(
    spec: Mapping[str, Any],
    *,
    spec_hash: str,
    orbit_build: OrbitImageBuild,
    artifact_root: Path,
    store: bool,
    verify_existing: bool,
) -> tuple[dict[str, Any], int]:
    records = sorted(
        (
            [digest.hex(), payload]
            for digest, payload in zip(
                orbit_build.descriptor_hashes, orbit_build.descriptor_payloads
            )
        ),
        key=lambda record: record[0],
    )
    chunk_size = spec["artifact_plan"][
        "physical_descriptor_chunk_record_count"
    ]
    commitments = []
    map_hash = spec["upstream_map"]["certificate_sha256"]
    for chunk_index, offset in enumerate(range(0, len(records), chunk_size)):
        chunk_records = records[offset : offset + chunk_size]
        records_sha256 = canonical_json_hash(chunk_records)
        payload = {
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": STATUS,
            "descriptor_schema_id": DESCRIPTOR_SCHEMA_ID,
            "descriptor_record_format": [
                "physical_source_descriptor_sha256",
                "canonical_descriptor_components",
            ],
            "canonical_descriptor_component_format": list(
                DESCRIPTOR_COMPONENT_FORMAT
            ),
            "descriptor_hash_preimage_format": [
                "descriptor_schema_id",
                "canonical_descriptor_components",
            ],
            "chunk_index": chunk_index,
            "record_offset": offset,
            "record_count": len(chunk_records),
            "first_physical_source_descriptor_sha256": chunk_records[0][0],
            "last_physical_source_descriptor_sha256": chunk_records[-1][0],
            "records": chunk_records,
            "records_sha256": records_sha256,
        }
        artifact = make_artifact(
            artifact_type=DESCRIPTOR_CHUNK_TYPE,
            spec_hash=spec_hash,
            payload=payload,
            upstream_hashes=[map_hash],
        )
        _store_or_verify_generated_component(
            artifact_root,
            artifact,
            spec_hash=spec_hash,
            store=store,
            verify_existing=verify_existing,
        )
        commitments.append(
            {
                "chunk_index": chunk_index,
                "record_offset": offset,
                "record_count": len(chunk_records),
                "first_physical_source_descriptor_sha256": chunk_records[0][0],
                "last_physical_source_descriptor_sha256": chunk_records[-1][0],
                "records_sha256": records_sha256,
                "chunk_sha256": artifact["content_hash"],
            }
        )
    if sum(record["record_count"] for record in commitments) != len(records):
        raise FullBasisResidualSupportClassificationError(
            "descriptor chunk partition changed"
        )
    descriptor_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "descriptor_schema_id": DESCRIPTOR_SCHEMA_ID,
        "descriptor_record_format": [
            "physical_source_descriptor_sha256",
            "canonical_descriptor_components",
        ],
        "canonical_descriptor_component_format": list(
            DESCRIPTOR_COMPONENT_FORMAT
        ),
        "descriptor_hash_preimage_format": [
            "descriptor_schema_id",
            "canonical_descriptor_components",
        ],
        "physical_source_descriptor_count": len(records),
        "ordered_chunk_record_limit": chunk_size,
        "ordered_chunk_count": len(commitments),
        "ordered_chunk_commitments": commitments,
        "ordered_chunk_commitments_sha256": canonical_json_hash(commitments),
        "all_descriptor_records_replayable_from_ordered_chunks": True,
        "all_descriptor_hashes_bind_schema_and_components": True,
        "all_descriptor_components_strictly_validated_during_streaming_construction": True,
        "provenance_fields_excluded_from_physical_key": spec[
            "physical_source_descriptor"
        ]["provenance_fields_excluded_from_key"],
        "integration_or_scaleless_quotient_applied": False,
    }
    descriptor_artifact = make_artifact(
        artifact_type=DESCRIPTOR_DICTIONARY_TYPE,
        spec_hash=spec_hash,
        payload=descriptor_payload,
        upstream_hashes=[
            map_hash,
            *(record["chunk_sha256"] for record in commitments),
        ],
    )
    # The generated chunk artifacts now own the canonical payload.  Releasing
    # the construction copies before forking keeps the worker RSS shared and
    # bounded by the row table plus digest table.
    records.clear()
    orbit_build.descriptor_payloads = ()
    return descriptor_artifact, len(commitments)


def _validate_category_expanded_support(
    records: Sequence[Sequence[Any]], payload: Mapping[str, Any]
) -> None:
    previous: tuple[int, str] | None = None
    aggregate: dict[str, Fraction] = {}
    for raw in records:
        if not isinstance(raw, list) or len(raw) != 4:
            raise FullBasisResidualSupportClassificationError(
                "category-expanded support record shape changed"
            )
        category_index, digest, numerator, denominator = raw
        _require_hash(digest, "category-expanded support descriptor hash")
        if (
            type(category_index) is not int
            or not 0 <= category_index < len(CATEGORIES)
            or type(numerator) is not int
            or type(denominator) is not int
            or numerator == 0
            or denominator <= 0
            or math.gcd(abs(numerator), denominator) != 1
        ):
            raise FullBasisResidualSupportClassificationError(
                "category-expanded support record is not canonical"
            )
        key = (category_index, digest)
        if previous is not None and key <= previous:
            raise FullBasisResidualSupportClassificationError(
                "category-expanded support record order changed"
            )
        previous = key
        aggregate[digest] = aggregate.get(digest, Fraction()) + Fraction(
            numerator, denominator
        )
    aggregate_records = [
        [digest, value.numerator, value.denominator]
        for digest, value in sorted(aggregate.items())
        if value
    ]
    if (
        len(records) != payload["category_expanded_support_record_count"]
        or canonical_json_hash(list(records))
        != payload["category_expanded_support_sha256"]
        or len(aggregate_records)
        != payload["nonzero_aggregate_physical_support_count"]
        or canonical_json_hash(aggregate_records)
        != payload["aggregate_physical_support_sha256"]
    ):
        raise FullBasisResidualSupportClassificationError(
            "category-expanded support does not reproduce aggregate support"
        )
    offset = 0
    for category_index, summary in enumerate(payload["category_support"]):
        count = summary["contiguous_category_expanded_support_count"]
        category_records = [record[1:] for record in records[offset : offset + count]]
        if (
            summary["category"] != CATEGORIES[category_index]
            or summary["contiguous_category_expanded_support_start"] != offset
            or summary["nonzero_physical_descriptor_count"] != count
            or any(record[0] != category_index for record in records[offset : offset + count])
            or canonical_json_hash(category_records)
            != summary["aggregate_category_support_sha256"]
        ):
            raise FullBasisResidualSupportClassificationError(
                "category contiguous support range changed"
            )
        offset += count
    if offset != len(records):
        raise FullBasisResidualSupportClassificationError(
            "category support ranges do not partition expanded support"
        )


def _direction_support_from_ordered_chunks(
    spec: Mapping[str, Any],
    *,
    spec_hash: str,
    task: Mapping[str, Any],
    payload: dict[str, Any],
    records: list[list[Any]],
    descriptor_dictionary_sha256: str,
    orbit_audit_sha256: str,
    artifact_root: Path,
    store: bool,
    verify_existing: bool,
) -> tuple[dict[str, Any], list[str]]:
    _validate_category_expanded_support(records, payload)
    chunk_size = spec["artifact_plan"][
        "direction_support_chunk_record_count"
    ]
    commitments = []
    chunk_hashes = []
    common_upstreams = [
        descriptor_dictionary_sha256,
        orbit_audit_sha256,
        spec["upstream_map"]["certificate_sha256"],
        spec["upstream_Q_Dspin_lift"]["manifest_sha256"],
        task["vector_sha256"],
    ]
    for chunk_index, offset in enumerate(range(0, len(records), chunk_size)):
        chunk_records = records[offset : offset + chunk_size]
        records_sha256 = canonical_json_hash(chunk_records)
        chunk_payload = {
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": STATUS,
            "direction_index": payload["direction_index"],
            "Q_Dspin_kernel_vector_sha256": task["vector_sha256"],
            "support_kind": "CATEGORY_EXPANDED_PHYSICAL_SUPPORT",
            "record_format": ["category_index", *SUPPORT_RECORD_FORMAT],
            "chunk_index": chunk_index,
            "record_offset": offset,
            "record_count": len(chunk_records),
            "records": chunk_records,
            "records_sha256": records_sha256,
        }
        artifact = make_artifact(
            artifact_type=DIRECTION_SUPPORT_CHUNK_TYPE,
            spec_hash=spec_hash,
            payload=chunk_payload,
            upstream_hashes=common_upstreams,
        )
        _store_or_verify_generated_component(
            artifact_root,
            artifact,
            spec_hash=spec_hash,
            store=store,
            verify_existing=verify_existing,
        )
        chunk_hashes.append(artifact["content_hash"])
        commitments.append(
            {
                "chunk_index": chunk_index,
                "record_offset": offset,
                "record_count": len(chunk_records),
                "records_sha256": records_sha256,
                "chunk_sha256": artifact["content_hash"],
            }
        )
    if sum(record["record_count"] for record in commitments) != len(records):
        raise FullBasisResidualSupportClassificationError(
            "direction support chunk partition changed"
        )
    payload["category_expanded_support_ordered_chunks"] = {
        "ordered_chunk_record_limit": chunk_size,
        "ordered_chunk_count": len(commitments),
        "ordered_chunk_commitments": commitments,
        "ordered_chunk_commitments_sha256": canonical_json_hash(commitments),
        "complete_support_replayable_from_ordered_chunks": True,
        "each_nonzero_category_support_record_stored_exactly_once": True,
    }
    return payload, chunk_hashes


def _classify_and_chunk_direction_task(task: Mapping[str, Any]) -> dict[str, Any]:
    runtime = _WORKER_SUPPORT_RUNTIME
    if runtime is None:
        raise FullBasisResidualSupportClassificationError(
            "direction support runtime was not initialized before worker fork"
        )
    result = _classify_direction_task(task)
    records = result.pop("category_expanded_records")
    payload, chunk_hashes = _direction_support_from_ordered_chunks(
        runtime["spec"],
        spec_hash=runtime["spec_hash"],
        task=task,
        payload=result["payload"],
        records=records,
        descriptor_dictionary_sha256=runtime["descriptor_dictionary_sha256"],
        orbit_audit_sha256=runtime["orbit_audit_sha256"],
        artifact_root=runtime["artifact_root"],
        store=runtime["store"],
        verify_existing=runtime["verify_existing"],
    )
    record_count = len(records)
    records.clear()
    return {
        "payload": payload,
        "sketch_rows": result["sketch_rows"],
        "support_chunk_hashes": chunk_hashes,
        "category_expanded_support_record_count": record_count,
    }


@dataclass(frozen=True, slots=True)
class ComputedClassification:
    descriptor_artifact: dict[str, Any]
    orbit_audit_artifact: dict[str, Any]
    direction_artifacts: tuple[dict[str, Any], ...]
    certificate: dict[str, Any]


def _compute_classification(
    spec: Mapping[str, Any],
    *,
    artifact_root: Path,
    store: bool,
    verify_existing_chunks: bool = False,
) -> ComputedClassification:
    spec_hash = stage_spec_hash(spec)
    inputs = _load_frozen_inputs(spec)
    orbit_build = _build_orbit_images(spec, inputs)
    descriptor_artifact, descriptor_chunk_count = (
        _descriptor_dictionary_from_ordered_chunks(
            spec,
            spec_hash=spec_hash,
            orbit_build=orbit_build,
            artifact_root=artifact_root,
            store=store,
            verify_existing=verify_existing_chunks,
        )
    )
    orbit_audit_artifact = make_artifact(
        artifact_type=ORBIT_IMAGE_AUDIT_TYPE,
        spec_hash=spec_hash,
        payload=orbit_build.orbit_audit_payload,
        upstream_hashes=[
            descriptor_artifact["content_hash"],
            spec["upstream_map"]["certificate_sha256"],
            spec["upstream_Q_Dspin_lift"]["manifest_sha256"],
        ],
    )
    if store:
        _store(artifact_root, descriptor_artifact)
        _store(artifact_root, orbit_audit_artifact)

    global _WORKER_ROWS
    global _WORKER_DESCRIPTOR_HASHES
    global _WORKER_AUDIT_PROFILES
    global _WORKER_MBTD_WITNESS_SHA256
    global _WORKER_SUPPORT_RUNTIME
    _WORKER_ROWS = orbit_build.rows
    _WORKER_DESCRIPTOR_HASHES = orbit_build.descriptor_hashes
    _WORKER_AUDIT_PROFILES = tuple(
        (
            profile["implementation"],
            profile["prime"],
            profile["bucket_count"],
        )
        for profile in spec["canonical_support_rank_audit"]["audit_profiles"]
    )
    _WORKER_MBTD_WITNESS_SHA256 = inputs.mbtd_witness_sha256
    _WORKER_SUPPORT_RUNTIME = {
        "spec": spec,
        "spec_hash": spec_hash,
        "descriptor_dictionary_sha256": descriptor_artifact["content_hash"],
        "orbit_audit_sha256": orbit_audit_artifact["content_hash"],
        "artifact_root": artifact_root,
        "store": store,
        "verify_existing": verify_existing_chunks,
    }
    tasks = [
        {
            "vector": vector,
            "vector_sha256": vector_hash,
            "standard_support": _standard_support(inputs.map_orbit_payload, vector),
        }
        for vector, vector_hash in zip(
            inputs.kernel_vectors, inputs.kernel_vector_hashes
        )
    ]
    worker_count = min(
        spec["execution"]["direction_worker_count"], len(tasks), os.cpu_count() or 1
    )
    direction_artifacts = []
    sketch_matrices = [
        [] for _ in spec["canonical_support_rank_audit"]["audit_profiles"]
    ]
    support_chunk_hashes: list[str] = []
    category_expanded_support_record_total = 0
    executor: ProcessPoolExecutor | None = None
    if worker_count == 1:
        result_iterator: Iterable[dict[str, Any]] = map(
            _classify_and_chunk_direction_task, tasks
        )
    else:
        context = multiprocessing.get_context(
            spec["execution"]["process_start_method"]
        )
        executor = ProcessPoolExecutor(max_workers=worker_count, mp_context=context)
        result_iterator = executor.map(
            _classify_and_chunk_direction_task, tasks, chunksize=1
        )
    try:
        for task, result in zip(tasks, result_iterator):
            for profile_index, row in enumerate(result["sketch_rows"]):
                sketch_matrices[profile_index].append(row)
            payload = result["payload"]
            direction_chunk_hashes = result["support_chunk_hashes"]
            category_expanded_support_record_total += result[
                "category_expanded_support_record_count"
            ]
            support_chunk_hashes.extend(direction_chunk_hashes)
            artifact = make_artifact(
                artifact_type=DIRECTION_CLASSIFICATION_TYPE,
                spec_hash=spec_hash,
                payload=payload,
                upstream_hashes=[
                    descriptor_artifact["content_hash"],
                    orbit_audit_artifact["content_hash"],
                    *direction_chunk_hashes,
                    spec["upstream_map"]["certificate_sha256"],
                    spec["upstream_Q_Dspin_lift"]["manifest_sha256"],
                    task["vector_sha256"],
                ],
            )
            direction_artifacts.append(artifact)
            if store:
                _store(artifact_root, artifact)
    finally:
        if executor is not None:
            executor.shutdown(wait=True, cancel_futures=True)

    rank_records = []
    for profile, matrix in zip(
        spec["canonical_support_rank_audit"]["audit_profiles"], sketch_matrices
    ):
        rank, pivots = _rank_mod(matrix, profile["prime"])
        rank_records.append(
            {
                "implementation": profile["implementation"],
                "prime": profile["prime"],
                "bucket_count": profile["bucket_count"],
                "projected_matrix_shape": [len(matrix), profile["bucket_count"]],
                "projected_matrix_sha256": canonical_json_hash(matrix),
                "rank": rank,
                "pivot_columns": pivots,
                "pivot_columns_sha256": canonical_json_hash(pivots),
                "full_row_rank": rank == len(tasks),
                "reconstruction_or_validation_prime_consumed": False,
            }
        )
    if all(record["full_row_rank"] for record in rank_records):
        exact_rank = len(tasks)
        exact_kernel_basis: list[list[list[int]]] = []
        exact_fallback = {
            "implementation": "sparse_fraction_free_integer_elimination_over_Q_v1",
            "executed": False,
            "reason_not_executed": (
                "both independent registered sparse projections have full row rank"
            ),
            "rank_over_Q": None,
            "kernel_basis": None,
        }
        rank_logic = (
            "both independent sparse bucket projections are linear and have "
            "full 207-row rank modulo non-reconstruction non-validation primes; "
            "this is a rigorous Q-rank lower bound of 207, matching the exact "
            "207-dimensional domain upper bound"
        )
    else:
        exact_fallback = _exact_Q_rank_fallback(tasks)
        exact_rank = exact_fallback["rank_over_Q"]
        exact_kernel_basis = exact_fallback["kernel_basis"]
        rank_logic = (
            "at least one registered sparse projection was not full row rank, "
            "so deterministic sparse fraction-free elimination computed the "
            "exact rational rank and an exact image-kernel basis"
        )
    classifications: dict[str, list[dict[str, Any]]] = {
        "EXACT_ZERO_IMAGE": [],
        **{category: [] for category in CATEGORIES},
        "MIXED": [],
    }
    for artifact in direction_artifacts:
        payload = artifact["payload"]
        classifications[payload["direction_classification"]].append(
            {
                "direction_index": payload["direction_index"],
                "free_coordinate_index": payload["free_coordinate_index"],
                "Q_Dspin_kernel_vector_sha256": payload[
                    "Q_Dspin_kernel_vector_sha256"
                ],
                "direction_artifact_sha256": artifact["content_hash"],
            }
        )
    classification_records = [
        {
            "classification": label,
            "direction_count": len(classifications[label]),
            "directions": classifications[label],
            "directions_sha256": canonical_json_hash(classifications[label]),
        }
        for label in ("EXACT_ZERO_IMAGE", *CATEGORIES, "MIXED")
    ]
    direction_hashes = [artifact["content_hash"] for artifact in direction_artifacts]
    certificate_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "map_certificate_sha256": spec["upstream_map"]["certificate_sha256"],
        "map_clean_replay_sha256": spec["upstream_map"]["clean_replay_sha256"],
        "Q_Dspin_lift_manifest_sha256": spec["upstream_Q_Dspin_lift"][
            "manifest_sha256"
        ],
        "Q_Dspin_lift_clean_replay_sha256": spec["upstream_Q_Dspin_lift"][
            "clean_replay_sha256"
        ],
        "rational_209_vector_sha256_list_sha256": spec[
            "upstream_Q_Dspin_lift"
        ]["rational_vector_sha256_list_sha256"],
        "canonical_kernel_207_vector_sha256_list_sha256": spec[
            "upstream_Q_Dspin_lift"
        ]["canonical_kernel_vector_sha256_list_sha256"],
        "physical_descriptor_dictionary_sha256": descriptor_artifact["content_hash"],
        "orbit_physical_image_audit_sha256": orbit_audit_artifact["content_hash"],
        "direction_artifact_count": len(direction_artifacts),
        "direction_artifact_sha256s": direction_hashes,
        "direction_artifact_sha256s_sha256": canonical_json_hash(direction_hashes),
        "physical_descriptor_ordered_chunk_count": descriptor_chunk_count,
        "direction_support_ordered_chunk_count": len(support_chunk_hashes),
        "direction_support_chunk_sha256s_sha256": canonical_json_hash(
            support_chunk_hashes
        ),
        "category_expanded_support_record_total": (
            category_expanded_support_record_total
        ),
        "all_207_complete_category_supports_replayable_from_ordered_chunks": True,
        "aggregate_supports_exactly_derivable_from_category_expanded_chunks": True,
        "direction_classification_records": classification_records,
        "direction_classification_records_sha256": canonical_json_hash(
            classification_records
        ),
        "canonical_support_image_rank_over_Q": exact_rank,
        "canonical_support_image_kernel_dimension_over_Q": len(tasks)
        - exact_rank,
        "canonical_support_image_kernel_basis": exact_kernel_basis,
        "canonical_support_image_kernel_basis_sha256": canonical_json_hash(
            exact_kernel_basis
        ),
        "Q_rank_certificate_logic": rank_logic,
        "dual_implementation_rank_records": rank_records,
        "dual_implementation_rank_records_sha256": canonical_json_hash(rank_records),
        "exact_Q_rank_fallback": exact_fallback,
        "exact_Q_rank_fallback_sha256": canonical_json_hash(exact_fallback),
        "M_B_T_D_kernel_upstream_witness": inputs.mbtd_witness,
        "M_B_T_D_kernel_upstream_witness_sha256": inputs.mbtd_witness_sha256,
        "particular_vectors_consumed_for_kernel_classification": False,
        "claim_boundary": spec["claim_boundary"],
    }
    certificate = make_artifact(
        artifact_type=CERTIFICATE_TYPE,
        spec_hash=spec_hash,
        payload=certificate_payload,
        upstream_hashes=[
            descriptor_artifact["content_hash"],
            orbit_audit_artifact["content_hash"],
            *direction_hashes,
            spec["upstream_map"]["certificate_sha256"],
            spec["upstream_map"]["clean_replay_sha256"],
            spec["upstream_Q_Dspin_lift"]["manifest_sha256"],
            spec["upstream_Q_Dspin_lift"]["clean_replay_sha256"],
        ],
    )
    if store:
        _store(artifact_root, certificate)
    return ComputedClassification(
        descriptor_artifact=descriptor_artifact,
        orbit_audit_artifact=orbit_audit_artifact,
        direction_artifacts=tuple(direction_artifacts),
        certificate=certificate,
    )


@dataclass(frozen=True, slots=True)
class ResidualSupportClassificationBundle:
    stage_spec_sha256: str
    physical_descriptor_dictionary_sha256: str
    orbit_image_audit_sha256: str
    direction_artifact_sha256s_sha256: str
    certificate_sha256: str
    clean_replay_sha256: str | None


def build_residual_support_classification(
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    clean_replay: bool = True,
) -> ResidualSupportClassificationBundle:
    spec = load_stage_spec(spec_path)
    root = Path(artifact_root)
    computed = _compute_classification(spec, artifact_root=root, store=True)
    replay_hash = None
    if clean_replay:
        replay = replay_residual_support_classification(
            computed.certificate["content_hash"],
            spec_path=spec_path,
            artifact_root=root,
        )
        replay_hash = replay["clean_replay_sha256"]
    return ResidualSupportClassificationBundle(
        stage_spec_sha256=stage_spec_hash(spec),
        physical_descriptor_dictionary_sha256=computed.descriptor_artifact[
            "content_hash"
        ],
        orbit_image_audit_sha256=computed.orbit_audit_artifact["content_hash"],
        direction_artifact_sha256s_sha256=computed.certificate["payload"][
            "direction_artifact_sha256s_sha256"
        ],
        certificate_sha256=computed.certificate["content_hash"],
        clean_replay_sha256=replay_hash,
    )


def replay_residual_support_classification(
    certificate_sha256: str,
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    spec_hash = stage_spec_hash(spec)
    root = Path(artifact_root)
    stored = _read_typed(
        root / CERTIFICATE_TYPE / f"{certificate_sha256}.json",
        CERTIFICATE_TYPE,
        certificate_sha256,
        spec_hash,
    )
    expected = _compute_classification(
        spec,
        artifact_root=root,
        store=False,
        verify_existing_chunks=True,
    )
    if canonical_json_bytes(stored) != canonical_json_bytes(expected.certificate):
        raise FullBasisResidualSupportClassificationError(
            "strict clean replay differs from stored residual-support certificate"
        )
    component_artifacts = (
        expected.descriptor_artifact,
        expected.orbit_audit_artifact,
        *expected.direction_artifacts,
    )
    for artifact in component_artifacts:
        on_disk = _read_typed(
            root
            / artifact["artifact_type"]
            / f"{artifact['content_hash']}.json",
            artifact["artifact_type"],
            artifact["content_hash"],
            spec_hash,
        )
        if canonical_json_bytes(on_disk) != canonical_json_bytes(artifact):
            raise FullBasisResidualSupportClassificationError(
                "strict clean replay component differs from exact regeneration"
            )
    replay_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "certificate_sha256": certificate_sha256,
        "physical_descriptor_dictionary_rebuilt_byte_identical": True,
        "orbit_image_audit_rebuilt_byte_identical": True,
        "direction_artifact_replay_count": len(expected.direction_artifacts),
        "all_direction_artifacts_rebuilt_byte_identical": True,
        "physical_descriptor_chunk_replay_count": expected.certificate["payload"][
            "physical_descriptor_ordered_chunk_count"
        ],
        "direction_support_chunk_replay_count": expected.certificate["payload"][
            "direction_support_ordered_chunk_count"
        ],
        "all_descriptor_and_direction_support_chunks_rebuilt_byte_identical": True,
        "all_207_complete_category_supports_replayed": True,
        "all_207_aggregate_supports_exactly_rederived": True,
        "canonical_support_image_rank_over_Q": expected.certificate["payload"][
            "canonical_support_image_rank_over_Q"
        ],
        "canonical_support_image_kernel_dimension_over_Q": expected.certificate[
            "payload"
        ]["canonical_support_image_kernel_dimension_over_Q"],
        "S_layer_opened": False,
        "integration_or_scaleless_claim_verified": False,
        "current_207_dimensional_kernel_eliminated": False,
    }
    replay = make_artifact(
        artifact_type=CLEAN_REPLAY_TYPE,
        spec_hash=spec_hash,
        payload=replay_payload,
        upstream_hashes=[certificate_sha256],
    )
    _store(root, replay)
    return {
        "certificate_sha256": certificate_sha256,
        "clean_replay_sha256": replay["content_hash"],
        "canonical_support_image_rank_over_Q": replay_payload[
            "canonical_support_image_rank_over_Q"
        ],
        "canonical_support_image_kernel_dimension_over_Q": replay_payload[
            "canonical_support_image_kernel_dimension_over_Q"
        ],
        "status": STATUS,
    }


__all__ = [
    "CERTIFICATE_TYPE",
    "CLEAN_REPLAY_TYPE",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_SPEC_PATH",
    "DESCRIPTOR_DICTIONARY_TYPE",
    "DIRECTION_CLASSIFICATION_TYPE",
    "FullBasisResidualSupportClassificationError",
    "ORBIT_IMAGE_AUDIT_TYPE",
    "ResidualSupportClassificationBundle",
    "build_residual_support_classification",
    "load_stage_spec",
    "replay_residual_support_classification",
    "stage_spec_hash",
    "validate_stage_spec",
]
