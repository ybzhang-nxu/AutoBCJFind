"""Project the promoted affine particular support with the frozen graph-space P_LSZ.

This stage deliberately starts from the immutable category-expanded support
roots.  It reopens every root-declared chunk and retranscribes every exact
rational record before it consults the P_LSZ artifacts.  Category 1 is then
resolved only through its graph-origin provenance and the coefficientwise
graph-space projector; categories 0, 2, 3, and 4 are retained unchanged.

No affine/Q-lift vector, candidate numerator, master-integral vector, Kira
output, benchmark, or target is opened here.  In particular, this module does
not call category 1 scaleless, IBP zero, off-shell zero, or integration zero.
"""

from __future__ import annotations

import ast
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from hashlib import sha256
import json
import math
import multiprocessing
import os
from pathlib import Path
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
DEFAULT_SPEC_PATH = (
    ROOT / "specs/full_basis_affine_particular_p_lsz_projection_5pt.yaml"
)
DEFAULT_OUTPUT_ROOT = (
    ROOT / "artifacts/full-basis-affine-particular-p-lsz-projection"
)

STAGE_ID = "5pt-full-basis-affine-particular-p-lsz-projection-v1"
STATUS = "FULL_BASIS_AFFINE_PARTICULAR_P_LSZ_PROJECTED_DIRECT_REDUCTION_PENDING"
VECTOR_PROJECTION_TYPE = "FullBasisAffineParticularPLSZVectorProjection"
CERTIFICATE_TYPE = "FullBasisAffineParticularPLSZProjection"
CLEAN_REPLAY_TYPE = "FullBasisAffineParticularPLSZProjectionCleanReplay"

PROMOTION_CERTIFICATE_SHA256 = (
    "17c1014d0a17b959217d4e259a7485b10c8f51c8c2017e9454d9cb2d9fe969fa"
)
PROMOTION_CLEAN_SHA256 = (
    "3b8321ab3fe4f0983eac879547b8755f15b571672143ee8134d7fdf4e711830f"
)
P_LSZ_CERTIFICATE_SHA256 = (
    "344acd52f185bcb16fb1d2c919b01f14a6c90d147ad11b9426a7a0237eb6c51b"
)
P_LSZ_CLEAN_SHA256 = (
    "c457e361ed6353eb86e6fcba29cad7de308f93dc0afbebc9b36739df24364e89"
)
P_LSZ_GRAPH_AUDIT_SHA256 = (
    "1efb1cc1908eb32ff0c0bd794eee3f3a56dc0ff444062e5a426c6fff7f679e3d"
)
GRAPH_INVENTORY_SHA256 = (
    "7a70b4e14db9b85ee50750fec38851b9ce5815e20c8d1718b774af3fd35cd8cd"
)
EMPTY_RECORDS_SHA256 = (
    "4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945"
)

CATEGORIES = (
    "REGULAR",
    "FORMAL_EXTERNAL_GRAPH",
    "CONTACT_GENERATED_EXTERNAL_BUBBLE",
    "CONTACT_GENERATED_TADPOLE",
    "CONTACT_GENERATED_ZERO_DENOMINATOR",
)
FORMAL_CATEGORY_INDEX = 1
RETAINED_CATEGORY_INDICES = (0, 2, 3, 4)

STRICT_ENVELOPE_KEYS = {
    "schema_version",
    "artifact_type",
    "spec_hash",
    "payload",
    "upstream_hashes",
    "content_hash",
}

_VECTOR_CONSTANTS = (
    {
        "vector_kind": "AFFINE_INTERCEPT",
        "vector_index": 0,
        "vector_sha256": "7a2a1793d614479f0c67fa30514d4516b8f88c6ac8664b90ab0b92fe085e784b",
        "vector_support_sha256": "9866e4f0e62b2e64a3e06ab8170ddedc166df95c82b67c549c7f8dedc37a908e",
        "category_support_sha256": "4836ed39877d293d7e13dddd27613a8e400dd5f004524e99d88995d3a5c1e6ec",
        "category_record_count": 909_517,
        "category_records_sha256": "d570205478e4acb5e641f9dab0acd97b465bc7a476a6ff306c9768e5604f54ca",
        "category_counts": [315_297, 504_940, 35_820, 53_020, 440],
        "ordered_chunk_count": 56,
        "ordered_chunk_sha256s_sha256": "17e441dd117a1c1b060324e0954a5c33391985138879765410a772790d314d85",
        "ordered_chunk_commitments_sha256": "a170eb17b647531a19e96bf56e860ccb7ec78ef5c5c8fc79c67124a982a34d60",
        "category1_record_count": 504_940,
        "category1_records_sha256": "1a49bf4017079b53a63ec88c263c51a5dc08a76ced1d551ca3517a8fdd14edb4",
        "retained_record_count": 404_577,
        "retained_records_sha256": "4640e59d9d17a345924e50c1a785c717a4df950e8fbe7f18a4c9129aac1266ce",
    },
    {
        "vector_kind": "AFFINE_SLOPE",
        "vector_index": 1,
        "vector_sha256": "8a8597d6236fc6634b34c225e16f5064e785076f9a3ee2eb7306cbbcd163fe26",
        "vector_support_sha256": "2ef8d546b2e7dde598001240918fc98927b46d1b0179af79e15a23becc253644",
        "category_support_sha256": "cb27719e9d50afff5044487af483e457263ef1212404d09bdebf0f51450df298",
        "category_record_count": 449_631,
        "category_records_sha256": "9d0c3b0fcda23194fe4858fc67e57d64436974d408a2ff2a4ee9096307148b0a",
        "category_counts": [128_861, 254_840, 26_550, 38_940, 440],
        "ordered_chunk_count": 28,
        "ordered_chunk_sha256s_sha256": "5568c7a831ce6d29172d466aebded2dfd85e4419bf8da62bb3851d4fb751cb35",
        "ordered_chunk_commitments_sha256": "3c65c38c6718a07f93b509d5951a8045ed91854f74b2e1e33381663c3492d253",
        "category1_record_count": 254_840,
        "category1_records_sha256": "f1d6156f4f1f4b2d18296edf0259e45687bc24ae4c1332e00820adcb67acfa02",
        "retained_record_count": 194_791,
        "retained_records_sha256": "283cf16726c42aa53bcec3a8cb7a75cf04c4bd9ad070cc14865676830e461f31",
    },
)


class FullBasisAffineParticularPLSZProjectionError(ValueError):
    """A source pin, upstream root, transcription, or graph proof changed."""


@dataclass(frozen=True, slots=True)
class VectorTranscription:
    vector_kind: str
    vector_index: int
    input_record_count: int
    input_records_sha256: str
    category_counts: tuple[int, ...]
    category1_record_count: int
    category1_records_sha256: str
    retained_record_count: int
    retained_records_sha256: str
    chunk_count: int
    chunk_sha256s_sha256: str
    every_record_live_matched: bool = True


@dataclass(frozen=True, slots=True)
class _PromotionVectorInput:
    config: Mapping[str, Any]
    category_root: Mapping[str, Any]
    vector_root: Mapping[str, Any]


@dataclass(frozen=True, slots=True)
class _PromotionInputs:
    certificate: Mapping[str, Any]
    clean_replay: Mapping[str, Any]
    vectors: tuple[_PromotionVectorInput, ...]


@dataclass(frozen=True, slots=True)
class _KernelProof:
    payload: Mapping[str, Any]


@dataclass(frozen=True, slots=True)
class _ComputedProjection:
    vector_projections: tuple[Mapping[str, Any], ...]
    certificate: Mapping[str, Any]
    transcriptions: tuple[VectorTranscription, ...]
    read_paths: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class FullBasisAffineParticularPLSZProjectionVerification:
    certificate_sha256: str
    clean_replay_sha256: str
    vector_projection_sha256s: tuple[str, str]
    intercept_category1_record_count: int
    slope_category1_record_count: int
    intercept_retained_record_count: int
    slope_retained_record_count: int
    formal_graph_count: int
    status: str


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise FullBasisAffineParticularPLSZProjectionError(
            f"{label} must be a string-keyed mapping"
        )
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise FullBasisAffineParticularPLSZProjectionError(
            f"{label} must be a sequence"
        )
    return value


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise FullBasisAffineParticularPLSZProjectionError(
            f"{label} schema mismatch: missing={missing}, extra={extra}"
        )


def _require_hash(value: Any, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or value != value.lower()
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise FullBasisAffineParticularPLSZProjectionError(
            f"{label} must be a lowercase SHA-256"
        )
    return value


def _source_sha256(relative_path: str) -> str:
    try:
        return sha256((ROOT / relative_path).read_bytes()).hexdigest()
    except OSError as exc:
        raise FullBasisAffineParticularPLSZProjectionError(
            f"cannot read pinned source {relative_path}: {exc}"
        ) from exc


def _raw_and_canonical_yaml_hash(relative_path: str) -> tuple[str, str]:
    try:
        raw = (ROOT / relative_path).read_bytes()
        parsed = yaml.safe_load(raw)
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise FullBasisAffineParticularPLSZProjectionError(
            f"cannot read pinned StageSpec {relative_path}: {exc}"
        ) from exc
    if not isinstance(parsed, Mapping):
        raise FullBasisAffineParticularPLSZProjectionError(
            f"pinned StageSpec {relative_path} is not a mapping"
        )
    return sha256(raw).hexdigest(), canonical_json_hash(dict(parsed))


def _ast_function_hash(tree: ast.Module, function_name: str) -> str:
    matches = [
        node
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == function_name
    ]
    if len(matches) != 1:
        raise FullBasisAffineParticularPLSZProjectionError(
            f"classifier function {function_name} is not unique"
        )
    return sha256(
        ast.dump(matches[0], include_attributes=False).encode("utf-8")
    ).hexdigest()


def _production_import_audit(
    spec: Mapping[str, Any], module_source: str
) -> dict[str, Any]:
    tree = ast.parse(module_source)
    imported: set[str] = set()
    enumerators: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr in {"glob", "rglob", "iterdir"}:
                enumerators.add(node.func.attr)
    forbidden = tuple(spec["read_boundary"]["forbidden_import_prefixes"])
    intersection = sorted(
        module
        for module in imported
        if any(module == prefix or module.startswith(prefix + ".") for prefix in forbidden)
    )
    if intersection or enumerators:
        raise FullBasisAffineParticularPLSZProjectionError(
            "forbidden production import or filesystem artifact enumeration detected"
        )
    return {
        "AST_import_count": len(imported),
        "forbidden_import_intersection": [],
        "filesystem_artifact_enumeration_calls": [],
        "candidate_numerator_or_Q_lift_vector_artifact_open_count": 0,
        "candidate_MI_artifact_open_count": 0,
        "Kira_artifact_open_count": 0,
        "external_target_artifact_open_count": 0,
    }


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    required = {
        "schema_version",
        "stage_id",
        "scope",
        "source_pins",
        "upstream_particular_promotion",
        "upstream_P_LSZ",
        "category_preimage_contract",
        "execution_contract",
        "read_boundary",
        "artifact_plan",
        "claim_boundary",
    }
    if (
        spec.get("schema_version") != 1
        or spec.get("stage_id") != STAGE_ID
        or spec.get("scope")
        != "exact_graph_space_P_LSZ_projection_of_promoted_affine_particular_intercept_and_slope"
        or set(spec) != required
    ):
        raise FullBasisAffineParticularPLSZProjectionError(
            "affine-particular P_LSZ StageSpec identity/schema changed"
        )

    pins = _mapping(spec["source_pins"], "source pins")
    pin_prefixes = (
        "module",
        "script",
        "artifact_dag",
        "promotion_module",
        "classifier_module",
        "lsz_module",
        "regular_map_module",
    )
    for prefix in pin_prefixes:
        path = str(pins[f"{prefix}_path"])
        expected = _require_hash(pins[f"{prefix}_sha256"], f"{prefix} source hash")
        if _source_sha256(path) != expected:
            raise FullBasisAffineParticularPLSZProjectionError(
                f"stale source pin: {prefix}"
            )
    module_source = (ROOT / str(pins["module_path"])).read_text(encoding="utf-8")
    _production_import_audit(spec, module_source)

    promotion = _mapping(
        spec["upstream_particular_promotion"], "particular promotion"
    )
    promotion_raw, promotion_canonical = _raw_and_canonical_yaml_hash(
        str(promotion["stage_spec_path"])
    )
    if (
        promotion_raw != promotion["stage_spec_raw_sha256"]
        or promotion_canonical != promotion["stage_spec_sha256"]
        or promotion["certificate_sha256"] != PROMOTION_CERTIFICATE_SHA256
        or promotion["clean_replay_sha256"] != PROMOTION_CLEAN_SHA256
        or promotion["category_record_format"]
        != [
            "category_index",
            "physical_source_descriptor_sha256",
            "reduced_numerator",
            "positive_denominator",
        ]
        or list(promotion["vectors"]) != [dict(value) for value in _VECTOR_CONSTANTS]
    ):
        raise FullBasisAffineParticularPLSZProjectionError(
            "particular-promotion contract changed"
        )

    lsz = _mapping(spec["upstream_P_LSZ"], "P_LSZ upstream")
    lsz_raw, lsz_canonical = _raw_and_canonical_yaml_hash(str(lsz["stage_spec_path"]))
    expected_lsz = {
        "certificate_sha256": P_LSZ_CERTIFICATE_SHA256,
        "clean_replay_sha256": P_LSZ_CLEAN_SHA256,
        "graph_audit_sha256": P_LSZ_GRAPH_AUDIT_SHA256,
        "graph_inventory_sha256": GRAPH_INVENTORY_SHA256,
        "projection_id": "P_LSZ_R_12345_all_plus_u6",
        "domain_dimension": 56,
        "rank": 31,
        "kernel_dimension": 25,
        "formal_graph_count": 25,
        "formal_graph_ids_sha256": "8914e234aac5b8f7878432411112dbcc9693abd22f5479b5ddd5bd72cfe34cdf",
        "formal_graph_records_sha256": "f152e295304289c7facd7d6a920af9aae0b6928a16e13570d10b65d06098cbf9",
        "compact_formal_graph_projection_records_sha256": "229b385c79a501418e47f4cbfcb320f863b396985826d593c8ae61b0d959591b",
    }
    if (
        lsz_raw != lsz["stage_spec_raw_sha256"]
        or lsz_canonical != lsz["stage_spec_sha256"]
        or any(lsz.get(key) != value for key, value in expected_lsz.items())
    ):
        raise FullBasisAffineParticularPLSZProjectionError("P_LSZ contract changed")

    preimage = _mapping(spec["category_preimage_contract"], "preimage contract")
    if (
        preimage.get("classifier_categories") != list(CATEGORIES)
        or preimage.get("formal_external_graph_category_index")
        != FORMAL_CATEGORY_INDEX
        or preimage.get("retained_category_indices")
        != list(RETAINED_CATEGORY_INDICES)
        or preimage.get("projected_category1_output_record_count") != 0
        or preimage.get("projected_category1_output_records_sha256")
        != EMPTY_RECORDS_SHA256
        or any(
            preimage.get(key) is not True
            for key in (
                "classifier_assigns_category1_only_from_FORMAL_EXTERNAL_BUBBLE_RETAINED",
                "selected_graph_space_is_live_filtered_from_graph_inventory",
                "every_category1_preimage_is_in_exact_25_graph_formal_set",
                "P_LSZ_is_coefficientwise_over_free_descriptor_module",
                "every_formal_graph_diagonal_entry_is_zero",
                "categories_0_2_3_4_are_retained_coefficientwise_unchanged",
                "category1_is_not_called_scaleless_IBP_offshell_or_integration_zero",
            )
        )
    ):
        raise FullBasisAffineParticularPLSZProjectionError(
            "category-preimage contract changed"
        )

    execution = _mapping(spec["execution_contract"], "execution contract")
    if execution.get("live_retranscription_process_count") != 2 or any(
        execution.get(key) is not True
        for key in (
            "projection_conclusion_must_follow_both_complete_live_category_retranscriptions",
            "chunk_paths_are_opened_only_from_pinned_category_root_commitments",
            "all_chunk_offsets_records_hashes_and_sort_keys_live_revalidated",
            "no_filesystem_artifact_enumeration",
            "pilot_is_no_store_and_performs_two_independent_live_computations",
            "formal_CAS_requires_explicit_post_pilot_authorization",
        )
    ):
        raise FullBasisAffineParticularPLSZProjectionError(
            "execution contract changed"
        )
    reads = _mapping(spec["read_boundary"], "read boundary")
    if any(
        reads.get(key) != 0
        for key in (
            "candidate_numerator_or_Q_lift_vector_artifact_open_count",
            "candidate_MI_artifact_open_count",
            "Kira_artifact_open_count",
            "external_target_artifact_open_count",
        )
    ):
        raise FullBasisAffineParticularPLSZProjectionError(
            "read boundary changed"
        )
    plan = _mapping(spec["artifact_plan"], "artifact plan")
    if (
        plan.get("vector_projection_type") != VECTOR_PROJECTION_TYPE
        or plan.get("vector_projection_count") != 2
        or plan.get("certificate_type") != CERTIFICATE_TYPE
        or plan.get("clean_replay_type") != CLEAN_REPLAY_TYPE
        or any(
            plan.get(key) is not True
            for key in (
                "certificate_written_after_both_vector_projection_roots",
                "clean_replay_written_only_after_strict_live_rebuild",
                "content_addressed_create_once",
            )
        )
    ):
        raise FullBasisAffineParticularPLSZProjectionError("artifact plan changed")
    claim = _mapping(spec["claim_boundary"], "claim boundary")
    true_claims = (
        "exact_affine_particular_intercept_and_slope_P_LSZ_projected",
        "all_category1_support_projected_in_graph_space",
        "categories_0_2_3_4_retained_coefficientwise_unchanged",
    )
    false_claims = (
        "category1_called_scaleless_or_IBP_zero",
        "offshell_cancellation_claim_made",
        "integration_zero_claim_made",
        "integration_reduction_complete",
        "candidate_numerator_or_Q_lift_vector_artifacts_opened",
        "candidate_MI_artifacts_opened",
        "Kira_artifacts_opened",
        "external_target_artifacts_opened",
        "current_207_dimensional_kernel_eliminated",
        "full_reconstructed_canonical_candidate_amplitude_certified",
        "scientific_full_numerator_certificate",
    )
    if (
        claim.get("status") != STATUS
        or any(claim.get(key) is not True for key in true_claims)
        or any(claim.get(key) is not False for key in false_claims)
    ):
        raise FullBasisAffineParticularPLSZProjectionError("claim boundary changed")


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    source = Path(path)
    try:
        parsed = yaml.safe_load(source.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise FullBasisAffineParticularPLSZProjectionError(
            f"cannot read StageSpec {source}: {exc}"
        ) from exc
    if not isinstance(parsed, dict):
        raise FullBasisAffineParticularPLSZProjectionError(
            "StageSpec must be a mapping"
        )
    validate_stage_spec(parsed)
    return parsed


def stage_spec_hash(spec: Mapping[str, Any]) -> str:
    validate_stage_spec(spec)
    return canonical_json_hash(dict(spec))


@dataclass(slots=True)
class _ReadAudit:
    forbidden_fragments: tuple[str, ...]
    paths: list[str]

    @classmethod
    def from_spec(cls, spec: Mapping[str, Any]) -> "_ReadAudit":
        return cls(
            tuple(spec["read_boundary"]["forbidden_artifact_type_fragments"]),
            [],
        )

    def read(
        self,
        relative_path: str,
        *,
        artifact_type: str,
        content_hash: str,
        spec_hash: str,
    ) -> dict[str, Any]:
        if any(fragment in relative_path for fragment in self.forbidden_fragments):
            raise FullBasisAffineParticularPLSZProjectionError(
                f"forbidden artifact read requested: {relative_path}"
            )
        if Path(relative_path).is_absolute() or ".." in Path(relative_path).parts:
            raise FullBasisAffineParticularPLSZProjectionError(
                "scientific artifact path escaped repository root"
            )
        artifact = read_artifact(
            ROOT / relative_path, expected_content_hash=content_hash
        )
        _exact_keys(artifact, STRICT_ENVELOPE_KEYS, f"{artifact_type} envelope")
        if artifact["artifact_type"] != artifact_type:
            raise FullBasisAffineParticularPLSZProjectionError(
                f"foreign artifact type at {relative_path}"
            )
        if artifact["spec_hash"] != spec_hash:
            raise FullBasisAffineParticularPLSZProjectionError(
                f"foreign StageSpec lineage at {relative_path}"
            )
        self.paths.append(relative_path)
        return artifact


def _artifact_relative_path(root: str, artifact_type: str, digest: str) -> str:
    _require_hash(digest, "artifact path hash")
    return f"{root}/{artifact_type}/{digest}.json"


def _load_promotion_inputs(
    spec: Mapping[str, Any], reads: _ReadAudit
) -> _PromotionInputs:
    upstream = spec["upstream_particular_promotion"]
    root = str(upstream["artifact_root"])
    spec_hash = str(upstream["stage_spec_sha256"])
    certificate = reads.read(
        _artifact_relative_path(
            root, str(upstream["certificate_type"]), PROMOTION_CERTIFICATE_SHA256
        ),
        artifact_type=str(upstream["certificate_type"]),
        content_hash=PROMOTION_CERTIFICATE_SHA256,
        spec_hash=spec_hash,
    )
    clean = reads.read(
        _artifact_relative_path(
            root, str(upstream["clean_replay_type"]), PROMOTION_CLEAN_SHA256
        ),
        artifact_type=str(upstream["clean_replay_type"]),
        content_hash=PROMOTION_CLEAN_SHA256,
        spec_hash=spec_hash,
    )
    cert_payload = _mapping(certificate["payload"], "promotion certificate payload")
    clean_payload = _mapping(clean["payload"], "promotion clean payload")
    if (
        cert_payload.get("formal_zero_tree_support_retained") is not True
        or cert_payload.get("integration_zero_claim_made") is not False
        or cert_payload.get("IBP_scaleless_tensor_integration_or_LSZ_rule_consumed")
        is not False
        or cert_payload.get("canonical_kernel_vector_artifact_open_count") != 0
        or clean_payload.get("certificate_sha256") != PROMOTION_CERTIFICATE_SHA256
        or clean_payload.get("both_exact_affine_vectors_live_retranscribed_before_dictionary_open")
        is not True
        or clean_payload.get("all_168_support_chunks_rebuilt_byte_identical")
        is not True
        or clean_payload.get("formal_zero_tree_support_retained") is not True
        or clean_payload.get("integration_or_scaleless_rule_consumed") is not False
    ):
        raise FullBasisAffineParticularPLSZProjectionError(
            "promotion certificate or clean replay contract changed"
        )
    exact_support = _mapping(
        cert_payload["exact_support_commitments"], "exact support commitments"
    )
    topology = _mapping(cert_payload["artifact_topology"], "promotion topology")
    if (
        topology.get("vector_root_sha256s")
        != [value["vector_support_sha256"] for value in _VECTOR_CONSTANTS]
        or topology.get("support_root_sha256s", [])[::2]
        != [value["category_support_sha256"] for value in _VECTOR_CONSTANTS]
    ):
        raise FullBasisAffineParticularPLSZProjectionError(
            "promotion topology roots changed"
        )

    vectors: list[_PromotionVectorInput] = []
    for config in upstream["vectors"]:
        kind = str(config["vector_kind"])
        registered = _mapping(exact_support[kind], f"{kind} registered support")
        if (
            registered.get("category_expanded_support_record_count")
            != config["category_record_count"]
            or registered.get("category_expanded_support_sha256")
            != config["category_records_sha256"]
            or registered.get("category_nonzero_record_counts")
            != config["category_counts"]
            or registered.get("formal_zero_tree_support_record_count")
            != config["category1_record_count"]
        ):
            raise FullBasisAffineParticularPLSZProjectionError(
                f"{kind} promotion commitments changed"
            )
        category_root = reads.read(
            _artifact_relative_path(
                root,
                str(upstream["category_support_type"]),
                str(config["category_support_sha256"]),
            ),
            artifact_type=str(upstream["category_support_type"]),
            content_hash=str(config["category_support_sha256"]),
            spec_hash=spec_hash,
        )
        vector_root = reads.read(
            _artifact_relative_path(
                root,
                str(upstream["vector_support_type"]),
                str(config["vector_support_sha256"]),
            ),
            artifact_type=str(upstream["vector_support_type"]),
            content_hash=str(config["vector_support_sha256"]),
            spec_hash=spec_hash,
        )
        category_payload = _mapping(
            category_root["payload"], f"{kind} category root payload"
        )
        commitments = list(
            _sequence(
                category_payload["ordered_chunk_commitments"],
                f"{kind} chunk commitments",
            )
        )
        chunk_hashes = [str(item["chunk_sha256"]) for item in commitments]
        if (
            category_payload.get("vector_kind") != kind
            or category_payload.get("vector_index") != config["vector_index"]
            or category_payload.get("vector_sha256") != config["vector_sha256"]
            or category_payload.get("support_kind") != "CATEGORY_EXPANDED"
            or category_payload.get("support_record_count")
            != config["category_record_count"]
            or category_payload.get("ordered_support_records_sha256")
            != config["category_records_sha256"]
            or category_payload.get("ordered_chunk_count")
            != config["ordered_chunk_count"]
            or category_payload.get("ordered_chunk_sha256s_sha256")
            != config["ordered_chunk_sha256s_sha256"]
            or category_payload.get("ordered_chunk_commitments_sha256")
            != config["ordered_chunk_commitments_sha256"]
            or canonical_json_hash(chunk_hashes)
            != config["ordered_chunk_sha256s_sha256"]
            or canonical_json_hash(commitments)
            != config["ordered_chunk_commitments_sha256"]
            or category_payload.get("formal_zero_tree_records_retained") is not True
            or category_payload.get("integration_or_scaleless_rule_consumed")
            is not False
            or category_payload.get("descriptor_components_stored") is not False
            or not set(chunk_hashes).issubset(set(category_root["upstream_hashes"]))
        ):
            raise FullBasisAffineParticularPLSZProjectionError(
                f"{kind} category-root contract changed"
            )
        vector_payload = _mapping(
            vector_root["payload"], f"{kind} vector root payload"
        )
        if (
            vector_payload.get("vector_kind") != kind
            or vector_payload.get("vector_index") != config["vector_index"]
            or vector_payload.get("vector_sha256") != config["vector_sha256"]
            or vector_payload.get("category_support_root_sha256")
            != config["category_support_sha256"]
            or vector_payload.get("category_expanded_provenance_preserved")
            is not True
            or vector_payload.get("formal_zero_tree_support_retained") is not True
            or vector_payload.get("canonical_kernel_vector_artifact_open_count") != 0
            or vector_payload.get("integration_or_scaleless_rule_consumed") is not False
        ):
            raise FullBasisAffineParticularPLSZProjectionError(
                f"{kind} vector-support root changed"
            )
        vectors.append(
            _PromotionVectorInput(
                config=dict(config),
                category_root=category_root,
                vector_root=vector_root,
            )
        )
    return _PromotionInputs(certificate, clean, tuple(vectors))


class _CanonicalArrayHasher:
    __slots__ = ("_hasher", "_count")

    def __init__(self) -> None:
        self._hasher = sha256()
        self._hasher.update(b"[")
        self._count = 0

    @property
    def count(self) -> int:
        return self._count

    def add_encoded(self, encoded_record: bytes) -> None:
        if self._count:
            self._hasher.update(b",")
        self._hasher.update(encoded_record)
        self._count += 1

    def hexdigest(self) -> str:
        completed = self._hasher.copy()
        completed.update(b"]")
        return completed.hexdigest()


def _validate_category_record(record: Any, label: str) -> tuple[int, str]:
    if not isinstance(record, list) or len(record) != 4:
        raise FullBasisAffineParticularPLSZProjectionError(
            f"{label} category record shape changed"
        )
    category, digest, numerator, denominator = record
    if type(category) is not int or not 0 <= category < len(CATEGORIES):
        raise FullBasisAffineParticularPLSZProjectionError(
            f"{label} category index changed"
        )
    _require_hash(digest, f"{label} descriptor hash")
    if (
        type(numerator) is not int
        or numerator == 0
        or type(denominator) is not int
        or denominator <= 0
        or math.gcd(abs(numerator), denominator) != 1
    ):
        raise FullBasisAffineParticularPLSZProjectionError(
            f"{label} rational coefficient is not canonical"
        )
    return category, digest


def _live_retranscribe_vector(
    spec: Mapping[str, Any], reads: _ReadAudit, vector: _PromotionVectorInput
) -> VectorTranscription:
    upstream = spec["upstream_particular_promotion"]
    config = vector.config
    kind = str(config["vector_kind"])
    root_payload = vector.category_root["payload"]
    commitments = root_payload["ordered_chunk_commitments"]
    full = _CanonicalArrayHasher()
    category1 = _CanonicalArrayHasher()
    retained = _CanonicalArrayHasher()
    category_counts = [0] * len(CATEGORIES)
    previous_key: tuple[int, str] | None = None
    expected_offset = 0
    opened_chunk_hashes: list[str] = []
    root = str(upstream["artifact_root"])
    promotion_spec_hash = str(upstream["stage_spec_sha256"])
    chunk_type = str(upstream["category_chunk_type"])
    record_format = list(upstream["category_record_format"])
    for expected_index, commitment_raw in enumerate(commitments):
        commitment = _mapping(commitment_raw, f"{kind} chunk commitment")
        digest = _require_hash(commitment["chunk_sha256"], "category chunk hash")
        chunk = reads.read(
            _artifact_relative_path(root, chunk_type, digest),
            artifact_type=chunk_type,
            content_hash=digest,
            spec_hash=promotion_spec_hash,
        )
        payload = _mapping(chunk["payload"], f"{kind} category chunk payload")
        records = list(_sequence(payload["records"], f"{kind} category records"))
        chunk_hasher = _CanonicalArrayHasher()
        first_key: tuple[int, str] | None = None
        last_key: tuple[int, str] | None = None
        for local_index, record in enumerate(records):
            key = _validate_category_record(
                record, f"{kind} chunk {expected_index} record {local_index}"
            )
            if previous_key is not None and key <= previous_key:
                raise FullBasisAffineParticularPLSZProjectionError(
                    f"{kind} category record ordering changed"
                )
            previous_key = key
            if first_key is None:
                first_key = key
            last_key = key
            encoded = canonical_json_bytes(record)
            chunk_hasher.add_encoded(encoded)
            full.add_encoded(encoded)
            category_counts[key[0]] += 1
            if key[0] == FORMAL_CATEGORY_INDEX:
                category1.add_encoded(encoded)
            else:
                retained.add_encoded(encoded)
        first_sort_key = list(first_key) if first_key is not None else None
        last_sort_key = list(last_key) if last_key is not None else None
        if (
            payload.get("schema_version") != 1
            or payload.get("stage_id")
            != "5pt-full-basis-affine-particular-support-promotion-v1"
            or payload.get("vector_kind") != kind
            or payload.get("vector_index") != config["vector_index"]
            or payload.get("vector_sha256") != config["vector_sha256"]
            or payload.get("support_kind") != "CATEGORY_EXPANDED"
            or payload.get("support_record_format") != record_format
            or payload.get("chunk_index") != expected_index
            or payload.get("record_offset") != expected_offset
            or payload.get("record_count") != len(records)
            or payload.get("records_sha256") != chunk_hasher.hexdigest()
            or payload.get("first_record_sort_key") != first_sort_key
            or payload.get("last_record_sort_key") != last_sort_key
            or payload.get("descriptor_components_stored") is not False
            or payload.get("formal_zero_tree_records_retained") is not True
            or payload.get("integration_or_scaleless_rule_consumed") is not False
            or commitment.get("chunk_index") != expected_index
            or commitment.get("record_offset") != expected_offset
            or commitment.get("record_count") != len(records)
            or commitment.get("records_sha256") != chunk_hasher.hexdigest()
            or commitment.get("first_record_sort_key") != first_sort_key
            or commitment.get("last_record_sort_key") != last_sort_key
        ):
            raise FullBasisAffineParticularPLSZProjectionError(
                f"{kind} category chunk {expected_index} commitment changed"
            )
        expected_offset += len(records)
        opened_chunk_hashes.append(digest)
    transcription = VectorTranscription(
        vector_kind=kind,
        vector_index=int(config["vector_index"]),
        input_record_count=full.count,
        input_records_sha256=full.hexdigest(),
        category_counts=tuple(category_counts),
        category1_record_count=category1.count,
        category1_records_sha256=category1.hexdigest(),
        retained_record_count=retained.count,
        retained_records_sha256=retained.hexdigest(),
        chunk_count=len(opened_chunk_hashes),
        chunk_sha256s_sha256=canonical_json_hash(opened_chunk_hashes),
    )
    expected = (
        config["category_record_count"],
        config["category_records_sha256"],
        tuple(config["category_counts"]),
        config["category1_record_count"],
        config["category1_records_sha256"],
        config["retained_record_count"],
        config["retained_records_sha256"],
        config["ordered_chunk_count"],
        config["ordered_chunk_sha256s_sha256"],
    )
    observed = (
        transcription.input_record_count,
        transcription.input_records_sha256,
        transcription.category_counts,
        transcription.category1_record_count,
        transcription.category1_records_sha256,
        transcription.retained_record_count,
        transcription.retained_records_sha256,
        transcription.chunk_count,
        transcription.chunk_sha256s_sha256,
    )
    if observed != expected or expected_offset != config["category_record_count"]:
        raise FullBasisAffineParticularPLSZProjectionError(
            f"{kind} complete live retranscription changed"
        )
    return transcription


def _live_retranscribe_vectors(
    spec: Mapping[str, Any], reads: _ReadAudit, promotion: _PromotionInputs
) -> tuple[VectorTranscription, VectorTranscription]:
    context = multiprocessing.get_context("fork")
    with ProcessPoolExecutor(max_workers=2, mp_context=context) as executor:
        futures = [
            executor.submit(_retranscription_worker, dict(spec), vector)
            for vector in promotion.vectors
        ]
        ordered = [future.result() for future in futures]
    results = tuple(item[0] for item in ordered)
    for _transcription, worker_paths in ordered:
        reads.paths.extend(worker_paths)
    if len(results) != 2:
        raise FullBasisAffineParticularPLSZProjectionError(
            "both affine vectors were not retranscribed"
        )
    return results  # type: ignore[return-value]


def _retranscription_worker(
    spec: Mapping[str, Any], vector: _PromotionVectorInput
) -> tuple[VectorTranscription, tuple[str, ...]]:
    """Replay one vector in an isolated process and return its exact read ledger."""

    reads = _ReadAudit.from_spec(spec)
    transcription = _live_retranscribe_vector(spec, reads, vector)
    return transcription, tuple(reads.paths)


def _classifier_semantics(spec: Mapping[str, Any]) -> dict[str, Any]:
    pins = spec["source_pins"]
    path = ROOT / str(pins["classifier_module_path"])
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    category_assignments = [
        node
        for node in tree.body
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "CATEGORIES" for target in node.targets)
    ]
    if len(category_assignments) != 1:
        raise FullBasisAffineParticularPLSZProjectionError(
            "classifier CATEGORIES assignment is not unique"
        )
    try:
        categories = tuple(ast.literal_eval(category_assignments[0].value))
    except (ValueError, TypeError) as exc:
        raise FullBasisAffineParticularPLSZProjectionError(
            "classifier categories are not literal"
        ) from exc
    source_category_hash = _ast_function_hash(tree, "_source_category")
    orbit_build_hash = _ast_function_hash(tree, "_build_orbit_images")
    if (
        categories != CATEGORIES
        or source_category_hash != pins["classifier_source_category_ast_sha256"]
        or orbit_build_hash != pins["classifier_build_orbit_images_ast_sha256"]
    ):
        raise FullBasisAffineParticularPLSZProjectionError(
            "classifier category or graph-selection semantics changed"
        )
    return {
        "classifier_categories": list(categories),
        "formal_external_graph_category_index": FORMAL_CATEGORY_INDEX,
        "source_category_function_AST_sha256": source_category_hash,
        "build_orbit_images_function_AST_sha256": orbit_build_hash,
        "category1_is_assigned_before_contact_sector_subclassification": True,
        "category1_is_assigned_only_to_FORMAL_EXTERNAL_BUBBLE_RETAINED": True,
        "promotion_category_expanded_records_preserve_this_origin_index": True,
    }


def _load_plsz_inputs_after_transcription(
    spec: Mapping[str, Any], reads: _ReadAudit
) -> _KernelProof:
    semantics = _classifier_semantics(spec)
    upstream = spec["upstream_P_LSZ"]
    root = str(upstream["artifact_root"])
    lsz_spec_hash = str(upstream["stage_spec_sha256"])
    certificate = reads.read(
        _artifact_relative_path(
            root, str(upstream["certificate_type"]), P_LSZ_CERTIFICATE_SHA256
        ),
        artifact_type=str(upstream["certificate_type"]),
        content_hash=P_LSZ_CERTIFICATE_SHA256,
        spec_hash=lsz_spec_hash,
    )
    clean = reads.read(
        _artifact_relative_path(
            root, str(upstream["clean_replay_type"]), P_LSZ_CLEAN_SHA256
        ),
        artifact_type=str(upstream["clean_replay_type"]),
        content_hash=P_LSZ_CLEAN_SHA256,
        spec_hash=lsz_spec_hash,
    )
    audit = reads.read(
        _artifact_relative_path(
            root, str(upstream["graph_audit_type"]), P_LSZ_GRAPH_AUDIT_SHA256
        ),
        artifact_type=str(upstream["graph_audit_type"]),
        content_hash=P_LSZ_GRAPH_AUDIT_SHA256,
        spec_hash=lsz_spec_hash,
    )
    inventory = reads.read(
        _artifact_relative_path(
            str(upstream["graph_inventory_artifact_root"]),
            str(upstream["graph_inventory_type"]),
            GRAPH_INVENTORY_SHA256,
        ),
        artifact_type=str(upstream["graph_inventory_type"]),
        content_hash=GRAPH_INVENTORY_SHA256,
        spec_hash=str(upstream["graph_inventory_stage_spec_sha256"]),
    )
    certificate_payload = _mapping(certificate["payload"], "P_LSZ certificate")
    clean_payload = _mapping(clean["payload"], "P_LSZ clean replay")
    audit_payload = _mapping(audit["payload"], "P_LSZ graph audit")
    inventory_payload = _mapping(inventory["payload"], "graph inventory")
    resolution = _mapping(certificate_payload["P_LSZ_resolution"], "P_LSZ resolution")
    if (
        certificate_payload.get("graph_kernel_audit_sha256")
        != P_LSZ_GRAPH_AUDIT_SHA256
        or certificate_payload.get("P_LSZ_kernel_dimension") != 25
        or resolution.get("all_formal_graph_sources_projected") is not True
        or resolution.get("formal_origin_contact_descendants_follow_the_parent_graph_projection")
        is not True
        or resolution.get("regular_origin_contact_bubbles_tadpoles_and_zero_denominator_terms_retained")
        is not True
        or resolution.get("scaleless_IBP_offshell_or_integration_zero_rule_used")
        is not False
        or clean_payload.get("certificate_sha256") != P_LSZ_CERTIFICATE_SHA256
        or clean_payload.get("graph_kernel_audit_live_rebuilt") is not True
        or clean_payload.get("formal_external_graphs_called_scaleless_IBP_or_integration_zero")
        is not False
        or clean_payload.get("regular_origin_contact_sectors_retained") is not True
    ):
        raise FullBasisAffineParticularPLSZProjectionError(
            "P_LSZ certificate or clean replay changed"
        )

    graphs = list(_sequence(inventory_payload["graphs"], "graph inventory records"))
    formal_graphs = [
        graph
        for graph in graphs
        if graph.get("channel_class") == "FORMAL_EXTERNAL_BUBBLE_RETAINED"
    ]
    regular_graphs = [
        graph for graph in graphs if graph.get("channel_class") == "REGULAR_RETAINED"
    ]
    formal_ids = [str(graph["graph_id"]) for graph in formal_graphs]
    regular_ids = [str(graph["graph_id"]) for graph in regular_graphs]
    if (
        len(graphs) != 297
        or len(formal_graphs) != 25
        or len(regular_graphs) != 31
        or inventory_payload.get("formal_external_bubble_graph_ids") != formal_ids
        or inventory_payload.get("regular_graph_ids") != regular_ids
        or canonical_json_hash(formal_ids)
        != upstream["formal_graph_ids_sha256"]
        or inventory_payload.get("formal_external_bubble_graph_ids_sha256")
        != upstream["formal_graph_ids_sha256"]
        or any(
            graph.get("topology_family") != "external_bubble"
            or graph.get("loop_core_length") != 2
            or graph.get("zero_tree_factors_retained_without_inverse") != 1
            or graph.get("integration_zero_claim") is not False
            for graph in formal_graphs
        )
    ):
        raise FullBasisAffineParticularPLSZProjectionError(
            "live formal graph inventory filter changed"
        )

    formal_records = list(
        _sequence(audit_payload["formal_graph_records"], "formal graph audit records")
    )
    compact_records = [
        [
            record["graph_id"],
            record["P_LSZ_column"],
            record["P_LSZ_diagonal_entry"],
            record["external_leg"],
        ]
        for record in formal_records
    ]
    audit_ids = [str(record["graph_id"]) for record in formal_records]
    if (
        audit_payload.get("projection_id") != upstream["projection_id"]
        or audit_payload.get("P_LSZ_domain_dimension") != 56
        or audit_payload.get("P_LSZ_rank") != 31
        or audit_payload.get("P_LSZ_kernel_dimension") != 25
        or audit_payload.get("formal_graph_count") != 25
        or audit_payload.get("regular_graph_count") != 31
        or audit_payload.get("P_LSZ_is_topology_diagonal_and_idempotent") is not True
        or audit_payload.get("P_LSZ_action_is_coefficientwise_over_the_free_descriptor_module")
        is not True
        or audit_payload.get("every_formal_graph_is_in_P_LSZ_kernel") is not True
        or audit_payload.get("every_regular_graph_is_retained_by_P_LSZ") is not True
        or audit_payload.get("regular_origin_contact_bubbles_or_tadpoles_removed_by_P_LSZ")
        is not False
        or audit_payload.get("formal_external_bubbles_called_scaleless_IBP_or_integration_zero")
        is not False
        or canonical_json_hash(formal_records)
        != upstream["formal_graph_records_sha256"]
        or audit_payload.get("formal_graph_records_sha256")
        != upstream["formal_graph_records_sha256"]
        or canonical_json_hash(compact_records)
        != upstream["compact_formal_graph_projection_records_sha256"]
        or audit_ids != formal_ids
        or any(
            record.get("graph_origin_class") != "FORMAL_EXTERNAL_GRAPH"
            or record.get("P_LSZ_diagonal_entry") != 0
            or record.get("raw_contact_sector_irrelevant_to_P_LSZ_membership")
            is not True
            for record in formal_records
        )
    ):
        raise FullBasisAffineParticularPLSZProjectionError(
            "P_LSZ live 25-graph kernel proof changed"
        )
    return _KernelProof(
        {
            "classifier_semantics": semantics,
            "selected_graph_space": {
                "selected_graph_count": 56,
                "regular_graph_count": 31,
                "formal_external_graph_count": 25,
                "formal_graph_ids_sha256": upstream["formal_graph_ids_sha256"],
                "formal_graph_records_sha256": upstream[
                    "formal_graph_records_sha256"
                ],
                "compact_formal_graph_projection_records_sha256": upstream[
                    "compact_formal_graph_projection_records_sha256"
                ],
                "inventory_formal_set_equals_P_LSZ_audit_formal_set": True,
                "every_category1_preimage_comes_from_this_exact_25_graph_set": True,
            },
            "P_LSZ_action": {
                "projection_id": upstream["projection_id"],
                "domain_dimension": 56,
                "rank": 31,
                "kernel_dimension": 25,
                "topology_diagonal_and_idempotent": True,
                "coefficientwise_over_free_descriptor_module": True,
                "every_formal_graph_diagonal_entry": 0,
                "every_regular_graph_diagonal_entry": 1,
                "formal_origin_contact_descendants_follow_parent_projection": True,
                "regular_origin_contact_categories_2_3_4_retained": True,
            },
            "scientific_language_boundary": {
                "category1_called_scaleless": False,
                "category1_called_IBP_zero": False,
                "offshell_cancellation_claim_made": False,
                "integration_zero_claim_made": False,
                "operation": "coefficientwise_observable_graph_space_projection",
            },
        }
    )


def _transcription_payload(transcription: VectorTranscription) -> dict[str, Any]:
    return {
        "input_category_record_count": transcription.input_record_count,
        "input_category_records_sha256": transcription.input_records_sha256,
        "category_counts": list(transcription.category_counts),
        "category1_record_count": transcription.category1_record_count,
        "category1_records_sha256": transcription.category1_records_sha256,
        "retained_record_count": transcription.retained_record_count,
        "retained_records_sha256": transcription.retained_records_sha256,
        "root_declared_chunk_count": transcription.chunk_count,
        "ordered_chunk_sha256s_sha256": transcription.chunk_sha256s_sha256,
        "all_chunk_offsets_contiguous_and_complete": True,
        "every_record_shape_order_digest_and_exact_rational_live_revalidated": True,
        "every_record_live_matched_before_projection_conclusion": True,
    }


def _make_vector_projection(
    spec: Mapping[str, Any],
    promotion_vector: _PromotionVectorInput,
    transcription: VectorTranscription,
    kernel: _KernelProof,
) -> dict[str, Any]:
    config = promotion_vector.config
    payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "vector_kind": config["vector_kind"],
        "vector_index": config["vector_index"],
        "input_affine_vector_lineage_sha256": config["vector_sha256"],
        "input_vector_support_sha256": config["vector_support_sha256"],
        "input_category_support_sha256": config["category_support_sha256"],
        "live_category_retranscription": _transcription_payload(transcription),
        "category_preimage_proof": kernel.payload["selected_graph_space"],
        "P_LSZ_projection": {
            "formal_category_index": FORMAL_CATEGORY_INDEX,
            "formal_category_name": CATEGORIES[FORMAL_CATEGORY_INDEX],
            "projected_input_record_count": transcription.category1_record_count,
            "projected_input_records_sha256": transcription.category1_records_sha256,
            "projected_output_record_count": 0,
            "projected_output_records_sha256": EMPTY_RECORDS_SHA256,
            "retained_category_indices": list(RETAINED_CATEGORY_INDICES),
            "retained_record_count": transcription.retained_record_count,
            "retained_records_sha256": transcription.retained_records_sha256,
            "retained_coefficients_byte_identical_to_input_records": True,
            "category1_killed_by_coefficientwise_graph_space_diagonal_zero": True,
        },
        "read_boundary": {
            "affine_or_Q_lift_vector_artifact_open_count": 0,
            "candidate_numerator_artifact_open_count": 0,
            "candidate_MI_artifact_open_count": 0,
            "Kira_artifact_open_count": 0,
            "external_target_artifact_open_count": 0,
        },
        "scientific_language_boundary": kernel.payload[
            "scientific_language_boundary"
        ],
    }
    upstream_hashes = [
        str(config["category_support_sha256"]),
        str(config["vector_support_sha256"]),
        PROMOTION_CERTIFICATE_SHA256,
        PROMOTION_CLEAN_SHA256,
        P_LSZ_CERTIFICATE_SHA256,
        P_LSZ_CLEAN_SHA256,
        P_LSZ_GRAPH_AUDIT_SHA256,
        GRAPH_INVENTORY_SHA256,
    ]
    return make_artifact(
        artifact_type=VECTOR_PROJECTION_TYPE,
        spec_hash=stage_spec_hash(spec),
        payload=payload,
        upstream_hashes=upstream_hashes,
    )


def _read_audit_payload(spec: Mapping[str, Any], reads: _ReadAudit) -> dict[str, Any]:
    category_chunk_type = str(
        spec["upstream_particular_promotion"]["category_chunk_type"]
    )
    chunk_reads = sum(
        f"/{category_chunk_type}/" in path for path in reads.paths
    )
    if chunk_reads != 84 or len(reads.paths) != 94:
        raise FullBasisAffineParticularPLSZProjectionError(
            "scientific artifact read count changed"
        )
    return {
        "scientific_artifact_open_count": len(reads.paths),
        "root_declared_category_chunk_open_count": chunk_reads,
        "observed_scientific_artifact_paths_sha256": canonical_json_hash(reads.paths),
        "all_artifact_paths_exact_or_root_declared_without_enumeration": True,
        **_production_import_audit(
            spec,
            (ROOT / spec["source_pins"]["module_path"]).read_text(encoding="utf-8"),
        ),
    }


def _make_certificate(
    spec: Mapping[str, Any],
    vector_projections: Sequence[Mapping[str, Any]],
    transcriptions: Sequence[VectorTranscription],
    kernel: _KernelProof,
    reads: _ReadAudit,
) -> dict[str, Any]:
    payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "upstream_particular_promotion": {
            "certificate_sha256": PROMOTION_CERTIFICATE_SHA256,
            "clean_replay_sha256": PROMOTION_CLEAN_SHA256,
            "category_support_sha256s": [
                value["category_support_sha256"] for value in _VECTOR_CONSTANTS
            ],
            "vector_support_sha256s": [
                value["vector_support_sha256"] for value in _VECTOR_CONSTANTS
            ],
        },
        "upstream_P_LSZ": {
            "certificate_sha256": P_LSZ_CERTIFICATE_SHA256,
            "clean_replay_sha256": P_LSZ_CLEAN_SHA256,
            "graph_audit_sha256": P_LSZ_GRAPH_AUDIT_SHA256,
            "graph_inventory_sha256": GRAPH_INVENTORY_SHA256,
        },
        "live_retranscription_completed_before_P_LSZ_artifacts_opened": True,
        "vector_live_retranscriptions": [
            {
                "vector_kind": item.vector_kind,
                **_transcription_payload(item),
            }
            for item in transcriptions
        ],
        "graph_preimage_and_projection_proof": dict(kernel.payload),
        "vector_projection_sha256s": [
            artifact["content_hash"] for artifact in vector_projections
        ],
        "vector_projection_sha256s_sha256": canonical_json_hash(
            [artifact["content_hash"] for artifact in vector_projections]
        ),
        "projection_summary": {
            "input_category_record_count": sum(
                item.input_record_count for item in transcriptions
            ),
            "category1_graph_space_projected_record_count": sum(
                item.category1_record_count for item in transcriptions
            ),
            "retained_category_0_2_3_4_record_count": sum(
                item.retained_record_count for item in transcriptions
            ),
            "projected_category1_output_record_count": 0,
            "projected_category1_output_records_sha256": EMPTY_RECORDS_SHA256,
            "categories_0_2_3_4_retained_coefficientwise_unchanged": True,
        },
        "source_and_read_audit": _read_audit_payload(spec, reads),
        "claim_boundary": dict(spec["claim_boundary"]),
    }
    return make_artifact(
        artifact_type=CERTIFICATE_TYPE,
        spec_hash=stage_spec_hash(spec),
        payload=payload,
        upstream_hashes=[
            artifact["content_hash"] for artifact in vector_projections
        ],
    )


def _compute_projection(spec: Mapping[str, Any]) -> _ComputedProjection:
    reads = _ReadAudit.from_spec(spec)
    promotion = _load_promotion_inputs(spec, reads)
    transcriptions = _live_retranscribe_vectors(spec, reads, promotion)

    # This call is intentionally after both complete streams.  No P_LSZ
    # conclusion or artifact is even opened before every input record matches.
    kernel = _load_plsz_inputs_after_transcription(spec, reads)

    vector_projections = tuple(
        _make_vector_projection(spec, vector, transcription, kernel)
        for vector, transcription in zip(promotion.vectors, transcriptions)
    )
    certificate = _make_certificate(
        spec, vector_projections, transcriptions, kernel, reads
    )
    return _ComputedProjection(
        vector_projections=vector_projections,
        certificate=certificate,
        transcriptions=transcriptions,
        read_paths=tuple(reads.paths),
    )


def _make_clean_replay(
    spec: Mapping[str, Any], computed: _ComputedProjection
) -> dict[str, Any]:
    projections = [
        artifact["content_hash"] for artifact in computed.vector_projections
    ]
    payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "certificate_sha256": computed.certificate["content_hash"],
        "vector_projection_sha256s": projections,
        "both_category_roots_live_reopened": True,
        "all_84_root_declared_category_chunks_live_reopened": True,
        "all_1359148_category_records_live_retranscribed": True,
        "intercept_category1_record_count": 504_940,
        "intercept_category1_records_sha256": _VECTOR_CONSTANTS[0][
            "category1_records_sha256"
        ],
        "slope_category1_record_count": 254_840,
        "slope_category1_records_sha256": _VECTOR_CONSTANTS[1][
            "category1_records_sha256"
        ],
        "intercept_retained_record_count": 404_577,
        "intercept_retained_records_sha256": _VECTOR_CONSTANTS[0][
            "retained_records_sha256"
        ],
        "slope_retained_record_count": 194_791,
        "slope_retained_records_sha256": _VECTOR_CONSTANTS[1][
            "retained_records_sha256"
        ],
        "exact_25_graph_preimage_set_and_P_LSZ_diagonal_live_revalidated": True,
        "both_vector_projection_roots_and_certificate_rebuilt_byte_identical": True,
        "category1_called_scaleless_IBP_offshell_or_integration_zero": False,
        "candidate_numerator_or_Q_lift_vector_artifact_open_count": 0,
        "candidate_MI_artifact_open_count": 0,
        "Kira_artifact_open_count": 0,
        "external_target_artifact_open_count": 0,
        "scientific_full_numerator_certificate": False,
    }
    return make_artifact(
        artifact_type=CLEAN_REPLAY_TYPE,
        spec_hash=stage_spec_hash(spec),
        payload=payload,
        upstream_hashes=[computed.certificate["content_hash"], *projections],
    )


def _scientific_artifacts_equal(
    first: _ComputedProjection, second: _ComputedProjection
) -> bool:
    first_artifacts = [*first.vector_projections, first.certificate]
    second_artifacts = [*second.vector_projections, second.certificate]
    return all(
        canonical_json_bytes(dict(left)) == canonical_json_bytes(dict(right))
        for left, right in zip(first_artifacts, second_artifacts)
    ) and first.read_paths == second.read_paths


def pilot_full_basis_affine_particular_p_lsz_projection(
    *, spec_path: str | Path = DEFAULT_SPEC_PATH
) -> dict[str, Any]:
    """Run two independent complete computations without writing any artifact."""

    spec = load_stage_spec(spec_path)
    first = _compute_projection(spec)
    second = _compute_projection(spec)
    if not _scientific_artifacts_equal(first, second):
        raise FullBasisAffineParticularPLSZProjectionError(
            "no-store pilot computations were not byte-identical"
        )
    clean = _make_clean_replay(spec, second)
    return {
        "mode": "NO_STORE_PILOT",
        "status": STATUS,
        "stage_spec_sha256": stage_spec_hash(spec),
        "vector_projection_sha256s": [
            artifact["content_hash"] for artifact in second.vector_projections
        ],
        "certificate_sha256": second.certificate["content_hash"],
        "clean_replay_sha256": clean["content_hash"],
        "intercept_category1_record_count": 504_940,
        "slope_category1_record_count": 254_840,
        "intercept_retained_record_count": 404_577,
        "slope_retained_record_count": 194_791,
        "formal_graph_count": 25,
        "artifact_write_count": 0,
        "independent_live_computation_count": 2,
    }


def _atomic_store(root: Path, artifact: Mapping[str, Any]) -> Path:
    digest = verify_artifact(artifact)
    target = root / str(artifact["artifact_type"]) / f"{digest}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    encoded = (
        json.dumps(
            artifact,
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")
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
            stored = read_artifact(target, expected_content_hash=digest)
            if canonical_json_bytes(stored) != canonical_json_bytes(dict(artifact)):
                raise FullBasisAffineParticularPLSZProjectionError(
                    f"immutable CAS conflict at {target}"
                )
    finally:
        temporary.unlink(missing_ok=True)
    return target


def build_full_basis_affine_particular_p_lsz_projection(
    *,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    authorize_formal_cas: bool = False,
) -> dict[str, Any]:
    """Build the two vector roots and certificate after explicit authorization."""

    if not authorize_formal_cas:
        raise FullBasisAffineParticularPLSZProjectionError(
            "formal CAS promotion requires explicit post-pilot authorization"
        )
    spec = load_stage_spec(spec_path)
    computed = _compute_projection(spec)
    root = Path(output_root)
    for artifact in computed.vector_projections:
        _atomic_store(root, artifact)
    _atomic_store(root, computed.certificate)
    return {
        "status": STATUS,
        "stage_spec_sha256": stage_spec_hash(spec),
        "vector_projection_sha256s": [
            artifact["content_hash"] for artifact in computed.vector_projections
        ],
        "certificate_sha256": computed.certificate["content_hash"],
        "formal_graph_count": 25,
        "clean_replay_written": False,
    }


def replay_full_basis_affine_particular_p_lsz_projection(
    certificate_sha256: str,
    *,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    store_clean_replay: bool = False,
    authorize_formal_cas: bool = False,
) -> FullBasisAffineParticularPLSZProjectionVerification:
    """Strictly rebuild a stored projection and optionally promote its clean replay."""

    _require_hash(certificate_sha256, "certificate hash")
    if store_clean_replay and not authorize_formal_cas:
        raise FullBasisAffineParticularPLSZProjectionError(
            "clean-replay CAS promotion requires explicit authorization"
        )
    spec = load_stage_spec(spec_path)
    root = Path(output_root)
    try:
        stored_certificate = read_artifact(
            root / CERTIFICATE_TYPE / f"{certificate_sha256}.json",
            expected_content_hash=certificate_sha256,
        )
    except (ArtifactValidationError, OSError) as exc:
        raise FullBasisAffineParticularPLSZProjectionError(
            f"cannot read stored projection certificate: {exc}"
        ) from exc
    if stored_certificate["artifact_type"] != CERTIFICATE_TYPE:
        raise FullBasisAffineParticularPLSZProjectionError(
            "foreign stored projection certificate"
        )
    projection_hashes = tuple(
        stored_certificate["payload"].get("vector_projection_sha256s", ())
    )
    if len(projection_hashes) != 2:
        raise FullBasisAffineParticularPLSZProjectionError(
            "stored vector projection roots changed"
        )
    stored_vectors = []
    for digest in projection_hashes:
        _require_hash(digest, "stored vector projection hash")
        artifact = read_artifact(
            root / VECTOR_PROJECTION_TYPE / f"{digest}.json",
            expected_content_hash=digest,
        )
        if artifact["artifact_type"] != VECTOR_PROJECTION_TYPE:
            raise FullBasisAffineParticularPLSZProjectionError(
                "foreign stored vector projection"
            )
        stored_vectors.append(artifact)
    live = _compute_projection(spec)
    if (
        canonical_json_bytes(stored_certificate)
        != canonical_json_bytes(dict(live.certificate))
        or any(
            canonical_json_bytes(stored) != canonical_json_bytes(dict(rebuilt))
            for stored, rebuilt in zip(stored_vectors, live.vector_projections)
        )
    ):
        raise FullBasisAffineParticularPLSZProjectionError(
            "stored projection differs from strict live replay"
        )
    clean = _make_clean_replay(spec, live)
    if store_clean_replay:
        _atomic_store(root, clean)
    return FullBasisAffineParticularPLSZProjectionVerification(
        certificate_sha256=certificate_sha256,
        clean_replay_sha256=str(clean["content_hash"]),
        vector_projection_sha256s=(str(projection_hashes[0]), str(projection_hashes[1])),
        intercept_category1_record_count=504_940,
        slope_category1_record_count=254_840,
        intercept_retained_record_count=404_577,
        slope_retained_record_count=194_791,
        formal_graph_count=25,
        status=STATUS,
    )


__all__ = [
    "CERTIFICATE_TYPE",
    "CLEAN_REPLAY_TYPE",
    "DEFAULT_OUTPUT_ROOT",
    "DEFAULT_SPEC_PATH",
    "FullBasisAffineParticularPLSZProjectionError",
    "FullBasisAffineParticularPLSZProjectionVerification",
    "STATUS",
    "VECTOR_PROJECTION_TYPE",
    "build_full_basis_affine_particular_p_lsz_projection",
    "load_stage_spec",
    "pilot_full_basis_affine_particular_p_lsz_projection",
    "replay_full_basis_affine_particular_p_lsz_projection",
    "stage_spec_hash",
]
