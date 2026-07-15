"""Matrix-first symbolic-Kira reduction of the affine particular solution.

The stage is deliberately split at a hard visibility barrier.  It first
verifies the complete sixteen-profile affine source matrix and every formal
promotion needed to interpret that matrix.  Only after that closure succeeds
does it import the symbolic-Kira implementation, strictly verify the frozen
472-source table, and reduce the intercept and slope independently.

The checked-in StageSpec is initially a blocked draft because the exact
sixteen-profile source maps and the particular P_LSZ clean replay are not yet
both formally registered.
No coefficient, expected MI vector, or formal CAS object is fabricated while
that gate is closed.
"""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
import multiprocessing as mp
import os
from pathlib import Path
import re
import tempfile
from typing import Any, Callable, Mapping, Sequence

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
    ROOT
    / "specs/full_basis_affine_particular_symbolic_kira_reduction_matrix_5pt.yaml"
)
DEFAULT_OUTPUT_ROOT = (
    ROOT / "artifacts/full-basis-affine-particular-symbolic-kira-reduction-matrix"
)

STAGE_ID = "5pt-full-basis-affine-particular-symbolic-kira-reduction-matrix-v1"
PENDING_STATUS = (
    "FULL_BASIS_AFFINE_PARTICULAR_SYMBOLIC_KIRA_MATRIX_BLOCKED_UPSTREAM_REGISTRATION"
)
READY_STATUS = "FULL_BASIS_AFFINE_PARTICULAR_SYMBOLIC_KIRA_MATRIX_READY"
PROFILE_REDUCTION_TYPE = "FullBasisAffineParticularSymbolicKiraProfileReduction"
MATRIX_TYPE = "FullBasisAffineParticularSymbolicKiraReductionMatrix"
CLEAN_REPLAY_TYPE = (
    "FullBasisAffineParticularSymbolicKiraReductionMatrixCleanReplay"
)

INVARIANTS = ("s12", "s23", "s34", "s45", "s51")
VECTOR_KINDS = ("AFFINE_INTERCEPT", "AFFINE_SLOPE")
SOURCE_FAMILY = "pentagon_adjacent_5pt"
SOURCE_COUNT = 472
SCALELESS_COUNT = 296
NON_SCALELESS_COUNT = 176
MASTER_COUNT = 11
ORDERED_EXPONENTS_SHA256 = (
    "dcb8c1107b66b06cf4c22d822d4c86fa231d3cbce9ee62366696f3975cbf7111"
)
SCALELESS_EXPONENTS_SHA256 = (
    "53e7edb2ca5adda2aff43bb4ac7a77dc30fdafbd7854fdff26af32c23adb9ef3"
)
NON_SCALELESS_EXPONENTS_SHA256 = (
    "e7a6e6c05441958938f152a16e1002dbeffa49b6694cde6bb5b13c1a1b6cc764"
)

_HASH_RE = re.compile(r"[0-9a-f]{64}\Z")
_PROFILE_RECORD_FORMAT = [
    "source_exponent_a1_to_a5",
    "affine_intercept_coefficient_mod_prime",
    "affine_slope_coefficient_mod_prime",
]


class FullBasisAffineParticularSymbolicKiraReductionMatrixError(ValueError):
    """A StageSpec, upstream closure, source map, or reduction changed."""


class UpstreamRegistrationPending(
    FullBasisAffineParticularSymbolicKiraReductionMatrixError
):
    """The fail-closed formal-upstream registration gate is not open."""


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            f"{label} must be an object"
        )
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            f"{label} must be an array"
        )
    return value


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            f"{label} schema mismatch: missing={missing}, extra={extra}"
        )


def _require_hash(value: Any, label: str) -> str:
    if not isinstance(value, str) or _HASH_RE.fullmatch(value) is None:
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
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
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            f"cannot hash {path}: {exc}"
        ) from exc
    return digest.hexdigest()


def _source_sha256(relative_path: str) -> str:
    return _sha256_file(ROOT / relative_path)


def _verify_yaml_spec_pin(
    relative_path: str, raw_sha256: str, scientific_sha256: str, label: str
) -> None:
    path = ROOT / relative_path
    if _sha256_file(path) != raw_sha256:
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            f"{label} raw StageSpec pin changed"
        )
    try:
        parsed = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            f"cannot parse pinned {label} StageSpec: {exc}"
        ) from exc
    if (
        not isinstance(parsed, Mapping)
        or canonical_json_hash(dict(parsed)) != scientific_sha256
    ):
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            f"{label} scientific StageSpec pin changed"
        )


def stage_spec_scientific_hash(spec: Mapping[str, Any]) -> str:
    """Hash scientific configuration without implementation/execution state.

    ``source_pins`` are verified directly by :func:`validate_stage_spec` and
    ``execution_gate`` controls registration and write authorization.  Neither
    may make a no-store scientific result self-referential.  Every upstream,
    reduction, artifact-plan and claim-boundary field remains in this hash.
    """

    scientific = json.loads(canonical_json_bytes(dict(spec)).decode("utf-8"))
    scientific.pop("source_pins", None)
    scientific.pop("execution_gate", None)
    return canonical_json_hash(scientific)


def stage_spec_hash(spec: Mapping[str, Any]) -> str:
    """Backward-compatible public name for the scientific StageSpec hash."""

    return stage_spec_scientific_hash(spec)


def _registration_hash(value: Any, complete: bool, label: str) -> str | None:
    if complete:
        return _require_hash(value, label)
    if value is not None:
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            f"{label} must remain null before formal registration"
        )
    return None


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    """Validate both the blocked draft and the future registered form."""

    _exact_keys(
        spec,
        {
            "schema_version",
            "stage_id",
            "scope",
            "source_pins",
            "upstream_profile_matrix",
            "upstream_particular_promotion",
            "upstream_particular_p_lsz",
            "upstream_symbolic_kira",
            "non_consumed_fixed_quotient_reference",
            "reduction_contract",
            "execution_gate",
            "artifact_plan",
            "claim_boundary",
        },
        "affine symbolic-Kira matrix StageSpec",
    )
    if (
        spec["schema_version"] != 1
        or spec["stage_id"] != STAGE_ID
        or spec["scope"]
        != "matrix_first_exact_16_profile_affine_particular_reduction_to_canonical_shifted_11_MI_pairs"
    ):
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            "StageSpec identity changed"
        )

    pins = _mapping(spec["source_pins"], "source pins")
    _exact_keys(
        pins,
        {
            "module_path",
            "module_sha256",
            "script_path",
            "script_sha256",
            "test_path",
            "test_sha256",
            "artifact_dag_path",
            "artifact_dag_sha256",
            "symbolic_kira_module_path",
            "symbolic_kira_module_sha256",
            "dynamic_kira_module_path",
            "dynamic_kira_module_sha256",
            "symbolic_kira_import_must_be_lazy_after_pre_kira_closure",
        },
        "source pins",
    )
    for prefix in (
        "module",
        "script",
        "test",
        "artifact_dag",
        "symbolic_kira_module",
        "dynamic_kira_module",
    ):
        if _source_sha256(str(pins[f"{prefix}_path"])) != pins[f"{prefix}_sha256"]:
            raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
                f"source pin {prefix} changed"
            )
    if pins["symbolic_kira_import_must_be_lazy_after_pre_kira_closure"] is not True:
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            "matrix-first import barrier changed"
        )

    matrix = _mapping(spec["upstream_profile_matrix"], "profile matrix upstream")
    _exact_keys(
        matrix,
        {
            "registration_complete",
            "stage_spec_path",
            "stage_spec_raw_sha256",
            "stage_spec_sha256",
            "artifact_root",
            "promotion_stage_spec_path",
            "promotion_stage_spec_raw_sha256",
            "promotion_stage_spec_sha256",
            "ready_type",
            "ready_sha256",
            "promotion_clean_replay_type",
            "promotion_clean_replay_sha256",
            "profile_map_type",
            "matrix_type",
            "matrix_sha256",
            "clean_replay_type",
            "clean_replay_sha256",
            "profile_count",
            "record_count_per_profile",
            "record_format",
            "source_family",
            "ordered_exponents_sha256",
            "registered_pilot_result_sha256",
            "all_exact_records_required_not_only_hashes",
        },
        "profile matrix upstream",
    )
    matrix_complete = matrix["registration_complete"] is True
    if matrix["registration_complete"] not in (True, False):
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            "matrix registration flag must be boolean"
        )
    for key in (
        "stage_spec_raw_sha256",
        "stage_spec_sha256",
        "matrix_sha256",
        "clean_replay_sha256",
        "promotion_stage_spec_raw_sha256",
        "promotion_stage_spec_sha256",
        "ready_sha256",
        "promotion_clean_replay_sha256",
    ):
        _registration_hash(matrix[key], matrix_complete, f"profile matrix {key}")
    if (
        matrix["profile_map_type"]
        != "FullBasisAffineParticularPhysicalHelicityProfileAffineMap"
        or matrix["artifact_root"]
        != "artifacts/full-basis-affine-particular-physical-helicity-profile-matrix-promotion"
        or matrix["promotion_stage_spec_path"]
        != "specs/full_basis_affine_particular_physical_helicity_profile_matrix_promotion_5pt.yaml"
        or matrix["ready_type"]
        != "FullBasisAffineParticularPhysicalHelicityProfileMatrixReady"
        or matrix["promotion_clean_replay_type"]
        != "FullBasisAffineParticularPhysicalHelicityProfileMatrixPromotionCleanReplay"
        or matrix["matrix_type"]
        != "FullBasisAffineParticularPhysicalHelicityProfileMatrix"
        or matrix["clean_replay_type"]
        != "FullBasisAffineParticularPhysicalHelicityProfileMatrixCleanReplay"
        or matrix["profile_count"] != 16
        or matrix["record_count_per_profile"] != SOURCE_COUNT
        or matrix["record_format"] != _PROFILE_RECORD_FORMAT
        or matrix["source_family"] != SOURCE_FAMILY
        or matrix["ordered_exponents_sha256"] != ORDERED_EXPONENTS_SHA256
        or matrix["registered_pilot_result_sha256"]
        != "b510ec11d29a3e55a210301b79616b908d8cb38c5add9309b70265d33fe273d2"
        or matrix["all_exact_records_required_not_only_hashes"] is not True
    ):
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            "exact profile-matrix contract changed"
        )

    promotion = _mapping(
        spec["upstream_particular_promotion"], "particular promotion upstream"
    )
    for key in (
        "stage_spec_raw_sha256",
        "stage_spec_sha256",
        "certificate_sha256",
        "clean_replay_sha256",
    ):
        _require_hash(promotion[key], f"particular promotion {key}")
    if (
        promotion["registration_complete"] is not True
        or promotion["stage_spec_raw_sha256"]
        != "6bcb227318cd9274cb74b82a5dbc9943717ce2262e3f7e1ea6feddb99f06dbc8"
        or promotion["stage_spec_sha256"]
        != "e885fd28a539f8e637e4cf22a1b456146a67ddaa84b13af05a6588883a5a5f46"
        or promotion["certificate_sha256"]
        != "17c1014d0a17b959217d4e259a7485b10c8f51c8c2017e9454d9cb2d9fe969fa"
        or promotion["clean_replay_sha256"]
        != "3b8321ab3fe4f0983eac879547b8755f15b571672143ee8134d7fdf4e711830f"
        or promotion["support_union_count"] != 909_517
    ):
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            "particular support promotion closure changed"
        )

    plsz = _mapping(spec["upstream_particular_p_lsz"], "particular P_LSZ upstream")
    plsz_complete = plsz["registration_complete"] is True
    if plsz["registration_complete"] not in (True, False):
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            "P_LSZ registration flag must be boolean"
        )
    for key in (
        "stage_spec_raw_sha256",
        "stage_spec_sha256",
        "certificate_sha256",
        "clean_replay_sha256",
    ):
        _registration_hash(plsz[key], plsz_complete, f"particular P_LSZ {key}")
    vector_hashes = plsz["vector_projection_sha256s"]
    if plsz_complete:
        if len(_sequence(vector_hashes, "P_LSZ vector roots")) != 2:
            raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
                "P_LSZ must register two vector roots"
            )
        for index, value in enumerate(vector_hashes):
            _require_hash(value, f"P_LSZ vector root {index}")
    elif vector_hashes is not None:
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            "P_LSZ vector roots must remain null before registration"
        )
    if (
        plsz["retained_record_counts"] != [404_577, 194_791]
        or plsz["projected_category1_record_counts"] != [504_940, 254_840]
        or plsz["category1_called_scaleless_or_IBP_zero"] is not False
    ):
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            "particular P_LSZ projection contract changed"
        )

    kira = _mapping(spec["upstream_symbolic_kira"], "symbolic Kira upstream")
    for key in (
        "stage_spec_sha256",
        "manifest_sha256",
        "table_sha256",
        "certificate_sha256",
    ):
        _require_hash(kira[key], f"symbolic Kira {key}")
    if (
        kira["registration_complete"] is not True
        or kira["stage_spec_sha256"]
        != "7a94d58a4c02c5dae67950933461301b5aeb480a1c8b5a4d6f6f72da8ed4b8d6"
        or kira["manifest_sha256"]
        != "7cbd306025e28b93d34fc883450f00e552170095533024a797cedff9130457bf"
        or kira["table_sha256"]
        != "5b7ce38dd7cafceb6f1d96605ccca0b7509019dcb87239f65fb56d5e3b628951"
        or kira["certificate_sha256"]
        != "b0e1da15e52cf19e58ca0c2415ad2b10745b0cc6947bb8b8b7ac1e02637a4c1c"
        or kira["source_count"] != SOURCE_COUNT
        or kira["symbolic_zero_count"] != SCALELESS_COUNT
        or kira["ordinary_nonzero_count"] != NON_SCALELESS_COUNT
        or kira["shifted_master_count"] != MASTER_COUNT
        or kira["coefficient_field"]
        != "Frac(Q[d,s12,s23,s34,s45,s51])"
    ):
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            "symbolic Kira table contract changed"
        )

    fixed = _mapping(
        spec["non_consumed_fixed_quotient_reference"], "fixed quotient reference"
    )
    if (
        fixed["certificate_sha256"]
        != "b0f46add9b01a8f8ae9d73ccc9697d23e44acb4ed4652d349cb74c1b1940174f"
        or fixed["clean_replay_sha256"]
        != "0e09b69c5067e2ccf97e1240ec2839b938eb2d76a18567c59d1babc53c194baa"
        or fixed["consumed"] is not False
        or fixed["reason"]
        != "fixed_all_plus_207_direction_quotient_is_not_the_affine_particular_source_matrix"
    ):
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            "fixed-profile quotient separation changed"
        )

    contract = _mapping(spec["reduction_contract"], "reduction contract")
    if (
        contract["profile_count"] != 16
        or contract["source_count_per_vector"] != SOURCE_COUNT
        or contract["scaleless_zero_source_count"] != SCALELESS_COUNT
        or contract["non_scaleless_reduced_source_count"] != NON_SCALELESS_COUNT
        or contract["ordered_source_exponents_sha256"] != ORDERED_EXPONENTS_SHA256
        or contract["scaleless_source_exponents_sha256"]
        != SCALELESS_EXPONENTS_SHA256
        or contract["non_scaleless_source_exponents_sha256"]
        != NON_SCALELESS_EXPONENTS_SHA256
        or contract["vector_order"] != list(VECTOR_KINDS)
        or contract["master_count"] != MASTER_COUNT
        or contract["output_basis_id"] != "exact_shifted_scalar_5pt_v2"
        or contract["Dspin_affine_interpretation"]
        != "MI_intercept + Dspin*MI_slope"
        or contract["cross_prime_arithmetic_forbidden"] is not True
        or contract["profile_reduction_worker_count"] != 8
        or contract["process_start_method"] != "fork"
        or contract["fork_workers_created_only_after_pre_kira_closure"] is not True
        or contract["scaleless_weights_must_not_be_dropped_before_inventory_audit"]
        is not True
    ):
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            "reduction contract changed"
        )

    gate = _mapping(spec["execution_gate"], "execution gate")
    all_registered = matrix_complete and plsz_complete
    _exact_keys(
        gate,
        {
            "all_formal_upstreams_registered",
            "Kira_parse_or_import_before_gate_count",
            "no_store_result_registered",
            "registered_profile_reduction_sha256s",
            "registered_matrix_sha256",
            "formal_artifact_write_authorized",
        },
        "execution gate",
    )
    result_registered = gate["no_store_result_registered"] is True
    if gate["no_store_result_registered"] not in (True, False):
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            "no-store registration flag must be boolean"
        )
    if result_registered:
        result_hashes = _sequence(
            gate["registered_profile_reduction_sha256s"],
            "registered profile reductions",
        )
        if len(result_hashes) != 16:
            raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
                "registered no-store result must contain 16 profile roots"
            )
        for index, value in enumerate(result_hashes):
            _require_hash(value, f"registered profile reduction {index}")
        _require_hash(gate["registered_matrix_sha256"], "registered matrix")
    elif (
        gate["registered_profile_reduction_sha256s"] is not None
        or gate["registered_matrix_sha256"] is not None
    ):
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            "result hashes must remain null before no-store registration"
        )
    if (
        gate["all_formal_upstreams_registered"] is not all_registered
        or gate["Kira_parse_or_import_before_gate_count"] != 0
        or (result_registered and not all_registered)
        or gate["formal_artifact_write_authorized"]
        not in (True, False)
        or (
            gate["formal_artifact_write_authorized"] is True
            and (not all_registered or not result_registered)
        )
    ):
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            "formal execution gate changed"
        )
    expected_status = READY_STATUS if all_registered else PENDING_STATUS
    plan = _mapping(spec["artifact_plan"], "artifact plan")
    if dict(plan) != {
        "profile_reduction_type": PROFILE_REDUCTION_TYPE,
        "profile_reduction_count": 16,
        "matrix_type": MATRIX_TYPE,
        "clean_replay_type": CLEAN_REPLAY_TYPE,
        "no_store_required_before_formal_CAS": True,
        "content_addressed_create_once": True,
        "clean_replay_required_after_formal_CAS": True,
    }:
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            "artifact plan changed"
        )
    claim = _mapping(spec["claim_boundary"], "claim boundary")
    if claim["status"] != expected_status:
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            "claim status disagrees with registration gate"
        )
    allowed_true = {
        "matrix_first_visibility_enforced",
        "symbolic_Kira_table_frozen",
    }
    for key, value in claim.items():
        if key == "status":
            continue
        if key in allowed_true:
            if value is not True:
                raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
                    f"required boundary flag {key} changed"
                )
        elif value is not False:
            raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
                f"pending claim {key} crossed its boundary"
            )


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    try:
        parsed = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            f"cannot load StageSpec: {exc}"
        ) from exc
    spec = dict(_mapping(parsed, "StageSpec"))
    validate_stage_spec(spec)
    return json.loads(canonical_json_bytes(spec))


def readiness(spec_path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    pending = [
        name
        for name, block in (
            ("profile_matrix", spec["upstream_profile_matrix"]),
            ("particular_p_lsz", spec["upstream_particular_p_lsz"]),
        )
        if block["registration_complete"] is not True
    ]
    return {
        "ok": not pending,
        "status": spec["claim_boundary"]["status"],
        "stage_spec_sha256": stage_spec_hash(spec),
        "pending_formal_upstreams": pending,
        "Kira_artifact_or_module_open_count": 0,
        "artifact_write_count": 0,
    }


def _require_registered(spec: Mapping[str, Any]) -> None:
    if spec["execution_gate"]["all_formal_upstreams_registered"] is not True:
        pending = readiness_from_spec(spec)
        raise UpstreamRegistrationPending(
            "formal matrix-first reduction is blocked: pending="
            + ",".join(pending)
        )


def readiness_from_spec(spec: Mapping[str, Any]) -> list[str]:
    return [
        name
        for name, block in (
            ("profile_matrix", spec["upstream_profile_matrix"]),
            ("particular_p_lsz", spec["upstream_particular_p_lsz"]),
        )
        if block["registration_complete"] is not True
    ]


def _cas_path(root: Path, artifact_type: str, content_hash: str) -> Path:
    return root / artifact_type / f"{content_hash}.json"


def _strict_artifact(
    root: Path,
    artifact_type: str,
    content_hash: str,
    *,
    spec_hash: str | None = None,
) -> dict[str, Any]:
    _require_hash(content_hash, f"{artifact_type} content hash")
    try:
        artifact = read_artifact(
            _cas_path(root, artifact_type, content_hash),
            expected_content_hash=content_hash,
        )
    except (ArtifactValidationError, OSError) as exc:
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            f"cannot read pinned {artifact_type}: {exc}"
        ) from exc
    if artifact["artifact_type"] != artifact_type:
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            f"foreign artifact at {artifact_type}/{content_hash}"
        )
    if spec_hash is not None and artifact["spec_hash"] != spec_hash:
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            f"{artifact_type} StageSpec pin changed"
        )
    return artifact


def _indices(value: Any, label: str) -> tuple[int, int, int, int, int]:
    raw = _sequence(value, label)
    if len(raw) != 5 or any(type(item) is not int for item in raw):
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            f"{label} must contain five integer exponents"
        )
    return tuple(raw)  # type: ignore[return-value]


@dataclass(frozen=True, slots=True)
class ProfileAffineMap:
    artifact_hash: str
    profile_index: int
    prime_index: int
    profile_id: str
    profile_sha256: str
    selection_seed: int
    prime: int
    invariants: Mapping[str, int]
    records: tuple[tuple[tuple[int, int, int, int, int], int, int], ...]
    records_sha256: str


@dataclass(frozen=True, slots=True)
class PreKiraClosure:
    profiles: tuple[ProfileAffineMap, ...]
    source_inventory: tuple[tuple[int, int, int, int, int], ...]
    upstream_hashes: tuple[str, ...]
    audit: Mapping[str, Any]


@dataclass(frozen=True, slots=True)
class SymbolicKiraAdapter:
    master_order: tuple[str, ...]
    reduce: Callable[[Mapping[tuple[int, int, int, int, int], int], Mapping[str, int], int], Mapping[str, Any]]
    audit: Mapping[str, Any]


_FORK_ADAPTER: SymbolicKiraAdapter | None = None


def _validate_profile_map_payload(
    artifact: Mapping[str, Any],
    *,
    expected_profile_index: int,
    expected_inventory: Sequence[tuple[int, int, int, int, int]],
    expected_spec_hash: str | None = None,
) -> ProfileAffineMap:
    """Validate one exact 472-by-two source map without consulting Kira."""

    verify_artifact(artifact)
    if artifact["artifact_type"] != (
        "FullBasisAffineParticularPhysicalHelicityProfileAffineMap"
    ):
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            "foreign profile affine map artifact"
        )
    if expected_spec_hash is not None and artifact["spec_hash"] != expected_spec_hash:
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            "profile affine map StageSpec pin changed"
        )
    payload = _mapping(artifact["payload"], "profile affine map payload")
    required = {
        "schema_version",
        "stage_id",
        "profile_index",
        "prime_index",
        "profile_id",
        "profile_sha256",
        "selection_seed",
        "prime",
        "adjacent_invariants_mod_prime",
        "coefficient_field",
        "source_basis_id",
        "Dspin_convention",
        "record_format",
        "record_count",
        "records_sha256",
        "ordered_exponents_sha256",
        "records",
        "status",
        "actual_exponent_union_count",
        "actual_exponent_union_sha256",
        "outside_pre_registered_472_count",
        "outside_pre_registered_472_sha256",
        "route_scaleless_count",
        "route_scaleless_sha256",
        "non_scaleless_count",
        "non_scaleless_sha256",
        "first_non_scaleless_witness",
        "P_LSZ_projected_category1_count_by_vector",
        "P_LSZ_projected_category1_records_excluded_from_scalar_map",
        "P_LSZ_category1_called_scaleless_or_IBP_zero",
        "direct_reduction_still_pending",
        "canonical_kernel_vector_artifact_open_count",
        "Kira_backend_or_artifact_opened",
        "IBP_or_reduction_table_consumed",
        "scientific_full_numerator_certificate",
    }
    _exact_keys(payload, required, "profile affine map payload")
    prime = payload["prime"]
    if (
        payload["schema_version"] != 1
        or payload["profile_index"] != expected_profile_index
        or type(payload["prime_index"]) is not int
        or not isinstance(payload["profile_id"], str)
        or not payload["profile_id"]
        or _HASH_RE.fullmatch(str(payload["profile_sha256"])) is None
        or type(payload["selection_seed"]) is not int
        or type(prime) is not int
        or prime < 3
        or payload["source_basis_id"] != SOURCE_FAMILY
        or payload["record_format"] != _PROFILE_RECORD_FORMAT
        or payload["record_count"] != len(expected_inventory)
        or payload["ordered_exponents_sha256"]
        != canonical_json_hash([list(value) for value in expected_inventory])
    ):
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            f"profile {expected_profile_index} identity/source contract changed"
        )
    if payload["coefficient_field"] != {
        "field_id": f"GF({prime})",
        "kind": "prime_field",
        "modulus": prime,
    } or payload["Dspin_convention"] != {
        "symbol": "Dspin",
        "affine_formula": "c_intercept + Dspin*c_slope",
        "intercept_vector_kind": "AFFINE_INTERCEPT",
        "slope_vector_kind": "AFFINE_SLOPE",
    }:
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            f"profile {expected_profile_index} field/Dspin convention changed"
        )
    if (
        payload["status"]
        != "AFFINE_PARTICULAR_PHYSICAL_HELICITY_FULL16_SCRATCH_COMPLETE"
        or payload["actual_exponent_union_count"] != SOURCE_COUNT
        or payload["actual_exponent_union_sha256"] != ORDERED_EXPONENTS_SHA256
        or payload["outside_pre_registered_472_count"] != 0
        or payload["outside_pre_registered_472_sha256"]
        != "4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945"
        or payload["route_scaleless_count"] != SCALELESS_COUNT
        or payload["route_scaleless_sha256"] != SCALELESS_EXPONENTS_SHA256
        or payload["non_scaleless_count"] != NON_SCALELESS_COUNT
        or payload["non_scaleless_sha256"] != NON_SCALELESS_EXPONENTS_SHA256
        or payload["P_LSZ_projected_category1_count_by_vector"]
        != [504_940, 254_840]
        or payload["P_LSZ_projected_category1_records_excluded_from_scalar_map"]
        is not True
        or payload["P_LSZ_category1_called_scaleless_or_IBP_zero"] is not False
        or payload["direct_reduction_still_pending"] is not True
        or payload["canonical_kernel_vector_artifact_open_count"] != 0
        or payload["Kira_backend_or_artifact_opened"] is not False
        or payload["IBP_or_reduction_table_consumed"] is not False
        or payload["scientific_full_numerator_certificate"] is not False
    ):
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            f"profile {expected_profile_index} scientific boundary changed"
        )
    invariants = _mapping(
        payload["adjacent_invariants_mod_prime"], "adjacent invariants"
    )
    if set(invariants) != set(INVARIANTS) or any(
        type(invariants[name]) is not int or not 0 <= invariants[name] < prime
        for name in INVARIANTS
    ):
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            f"profile {expected_profile_index} invariants are not canonical residues"
        )
    raw_records = list(_sequence(payload["records"], "profile source records"))
    if (
        len(raw_records) != len(expected_inventory)
        or canonical_json_hash(raw_records) != payload["records_sha256"]
    ):
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            f"profile {expected_profile_index} record count/hash changed"
        )
    records = []
    for ordinal, (raw, expected_exponent) in enumerate(
        zip(raw_records, expected_inventory)
    ):
        row = _sequence(raw, f"profile record {ordinal}")
        if len(row) != 3:
            raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
                f"profile record {ordinal} must have three fields"
            )
        exponent = _indices(row[0], f"profile record {ordinal} exponent")
        intercept, slope = row[1], row[2]
        if (
            exponent != expected_exponent
            or type(intercept) is not int
            or type(slope) is not int
            or not 0 < intercept < prime
            or not 0 < slope < prime
        ):
            raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
                f"profile record {ordinal} is out of order or noncanonical/zero"
            )
        records.append((exponent, intercept, slope))
    return ProfileAffineMap(
        artifact_hash=str(artifact["content_hash"]),
        profile_index=expected_profile_index,
        prime_index=int(payload["prime_index"]),
        profile_id=str(payload["profile_id"]),
        profile_sha256=str(payload["profile_sha256"]),
        selection_seed=int(payload["selection_seed"]),
        prime=prime,
        invariants={name: int(invariants[name]) for name in INVARIANTS},
        records=tuple(records),
        records_sha256=str(payload["records_sha256"]),
    )


def _inventory_from_first_profile_artifact(
    artifact: Mapping[str, Any], matrix_payload: Mapping[str, Any]
) -> tuple[tuple[int, int, int, int, int], ...]:
    payload = _mapping(artifact.get("payload"), "first profile affine map payload")
    raw_records = _sequence(payload.get("records"), "first profile source records")
    inventory = tuple(
        _indices(
            _sequence(record, f"first profile record {index}")[0],
            f"first profile record {index} exponent",
        )
        for index, record in enumerate(raw_records)
    )
    if (
        len(inventory) != SOURCE_COUNT
        or tuple(sorted(set(inventory))) != inventory
        or canonical_json_hash([list(value) for value in inventory])
        != ORDERED_EXPONENTS_SHA256
        or payload.get("ordered_exponents_sha256") != ORDERED_EXPONENTS_SHA256
        or matrix_payload.get("ordered_exponents_sha256")
        != ORDERED_EXPONENTS_SHA256
    ):
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            "first profile/matrix exact 472-source inventory changed"
        )
    return inventory


def _verify_profile_matrix_promotion_ready(
    config: Mapping[str, Any], root: Path
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Require the root-last READY/terminal-clean pair before discovery maps."""

    _verify_yaml_spec_pin(
        config["promotion_stage_spec_path"],
        config["promotion_stage_spec_raw_sha256"],
        config["promotion_stage_spec_sha256"],
        "profile matrix promotion",
    )
    ready = _strict_artifact(
        root,
        config["ready_type"],
        config["ready_sha256"],
        spec_hash=config["promotion_stage_spec_sha256"],
    )
    clean = _strict_artifact(
        root,
        config["promotion_clean_replay_type"],
        config["promotion_clean_replay_sha256"],
        spec_hash=config["promotion_stage_spec_sha256"],
    )
    ready_payload = _mapping(ready["payload"], "profile matrix READY payload")
    clean_payload = _mapping(
        clean["payload"], "profile matrix promotion clean payload"
    )
    profile_hashes = list(
        _sequence(
            ready_payload.get("profile_map_sha256s"),
            "READY profile map hashes",
        )
    )
    if (
        ready_payload.get("status")
        != "FULL_BASIS_AFFINE_PARTICULAR_PHYSICAL_HELICITY_PROFILE_MATRIX_READY"
        or ready_payload.get("discovery_stage_spec_raw_sha256")
        != config["stage_spec_raw_sha256"]
        or ready_payload.get("discovery_stage_spec_sha256")
        != config["stage_spec_sha256"]
        or ready_payload.get("profile_map_count") != 16
        or len(profile_hashes) != 16
        or ready_payload.get("profile_map_sha256s_sha256")
        != canonical_json_hash(profile_hashes)
        or ready_payload.get("record_count_per_profile") != SOURCE_COUNT
        or ready_payload.get("total_affine_record_count") != 16 * SOURCE_COUNT
        or ready_payload.get("matrix_sha256") != config["matrix_sha256"]
        or ready_payload.get("discovery_clean_replay_sha256")
        != config["clean_replay_sha256"]
        or ready_payload.get(
            "all_16_profile_maps_formally_live_rebuilt_from_repository_upstreams"
        )
        is not True
        or ready_payload.get("all_16_times_472_exact_affine_records_formally_stored")
        is not True
        or ready_payload.get(
            "formal_matrix_and_discovery_clean_byte_identical_to_registered_discovery"
        )
        is not True
        or ready_payload.get("scratch_path_read_or_required") is not False
        or ready_payload.get("READY_certificate_is_root_last_after_all_18_discovery_objects")
        is not True
        or ready_payload.get("direct_reduction_complete") is not False
        or ready_payload.get("Kira_backend_or_artifact_opened") is not False
        or ready_payload.get("IBP_or_reduction_table_consumed") is not False
        or ready_payload.get("scientific_full_numerator_certificate") is not False
        or clean_payload.get("READY_certificate_sha256") != ready["content_hash"]
        or clean_payload.get("matrix_sha256") != config["matrix_sha256"]
        or clean_payload.get("discovery_clean_replay_sha256")
        != config["clean_replay_sha256"]
        or clean_payload.get("profile_map_sha256s_sha256")
        != canonical_json_hash(profile_hashes)
        or clean_payload.get("all_20_formal_objects_dependency_closed") is not True
        or clean_payload.get("all_16_profile_maps_and_matrix_live_rebuilt_twice")
        is not True
        or clean_payload.get(
            "all_16_times_472_exact_affine_records_second_rebuild_byte_identical"
        )
        is not True
        or clean_payload.get("READY_certificate_read_back_and_verified_before_promotion_clean")
        is not True
        or clean_payload.get("scratch_path_read_or_required") is not False
        or clean_payload.get("promotion_clean_replay_written_last") is not True
        or clean_payload.get("artifact_mutation_or_overwrite_count") != 0
        or clean_payload.get("Kira_backend_or_artifact_opened") is not False
        or clean_payload.get("IBP_or_reduction_table_consumed") is not False
        or clean_payload.get("scientific_full_numerator_certificate") is not False
        or ready["content_hash"] not in clean["upstream_hashes"]
        or config["matrix_sha256"] not in ready["upstream_hashes"]
        or config["clean_replay_sha256"] not in ready["upstream_hashes"]
        or not set(profile_hashes) <= set(ready["upstream_hashes"])
    ):
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            "profile matrix promotion READY/clean closure changed"
        )
    return ready, clean


def _verify_profile_matrix(
    spec: Mapping[str, Any], root: Path
) -> tuple[tuple[ProfileAffineMap, ...], tuple[tuple[int, int, int, int, int], ...], list[str], dict[str, Any]]:
    config = spec["upstream_profile_matrix"]
    ready, promotion_clean = _verify_profile_matrix_promotion_ready(config, root)
    _verify_yaml_spec_pin(
        config["stage_spec_path"],
        config["stage_spec_raw_sha256"],
        config["stage_spec_sha256"],
        "profile matrix",
    )
    matrix = _strict_artifact(
        root,
        config["matrix_type"],
        config["matrix_sha256"],
        spec_hash=config["stage_spec_sha256"],
    )
    clean = _strict_artifact(
        root,
        config["clean_replay_type"],
        config["clean_replay_sha256"],
        spec_hash=config["stage_spec_sha256"],
    )
    payload = _mapping(matrix["payload"], "profile matrix payload")
    commitments = list(
        _sequence(payload.get("profile_map_commitments"), "profile commitments")
    )
    clean_payload = _mapping(clean["payload"], "profile matrix clean replay")
    if (
        payload.get("status")
        != "AFFINE_PARTICULAR_PHYSICAL_HELICITY_FULL16_SCRATCH_COMPLETE"
        or payload.get("profile_count") != 16
        or len(commitments) != 16
        or payload.get("record_count_per_profile") != SOURCE_COUNT
        or payload.get("total_affine_record_count") != 16 * SOURCE_COUNT
        or payload.get("profile_map_commitments_sha256")
        != canonical_json_hash(commitments)
        or payload.get("registered_pilot_result_sha256")
        != config["registered_pilot_result_sha256"]
        or payload.get("promotion_certificate_sha256")
        != spec["upstream_particular_promotion"]["certificate_sha256"]
        or payload.get("promotion_clean_replay_sha256")
        != spec["upstream_particular_promotion"]["clean_replay_sha256"]
        or payload.get("particular_P_LSZ_vector_projection_sha256s")
        != spec["upstream_particular_p_lsz"]["vector_projection_sha256s"]
        or payload.get("particular_P_LSZ_certificate_sha256")
        != spec["upstream_particular_p_lsz"]["certificate_sha256"]
        or payload.get("particular_P_LSZ_clean_replay_sha256")
        != spec["upstream_particular_p_lsz"]["clean_replay_sha256"]
        or payload.get("all_16_profile_maps_contain_exact_472_affine_records")
        is not True
        or payload.get(
            "P_LSZ_projected_category1_records_excluded_from_all_scalar_maps"
        )
        is not True
        or payload.get("P_LSZ_category1_called_scaleless_or_IBP_zero") is not False
        or payload.get("Kira_backend_or_artifact_opened") is not False
        or payload.get("IBP_or_reduction_table_consumed") is not False
        or payload.get("scientific_full_numerator_certificate") is not False
        or clean_payload.get("matrix_sha256") != config["matrix_sha256"]
        or clean_payload.get("all_16_profile_maps_live_rebuilt_byte_identical")
        is not True
        or clean_payload.get(
            "all_16_times_472_exact_affine_records_live_rebuilt_byte_identical"
        )
        is not True
        or not {
            spec["upstream_particular_promotion"]["certificate_sha256"],
            spec["upstream_particular_promotion"]["clean_replay_sha256"],
            spec["upstream_particular_p_lsz"]["certificate_sha256"],
            spec["upstream_particular_p_lsz"]["clean_replay_sha256"],
            *spec["upstream_particular_p_lsz"]["vector_projection_sha256s"],
        }
        <= set(matrix["upstream_hashes"])
    ):
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            "profile matrix root/clean closure changed"
        )
    first_commitment = _mapping(commitments[0], "profile commitment 0")
    first_hash = _require_hash(
        first_commitment.get("profile_map_sha256"), "profile map 0"
    )
    first_artifact = _strict_artifact(
        root,
        config["profile_map_type"],
        first_hash,
        spec_hash=config["stage_spec_sha256"],
    )
    inventory = _inventory_from_first_profile_artifact(first_artifact, payload)
    profiles = []
    profile_hashes = []
    for index, raw_commitment in enumerate(commitments):
        commitment = _mapping(raw_commitment, f"profile commitment {index}")
        if commitment.get("profile_index") != index:
            raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
                "profile commitments are not in frozen order"
            )
        digest = _require_hash(
            commitment.get("profile_map_sha256"), f"profile map {index}"
        )
        artifact = (
            first_artifact
            if index == 0
            else _strict_artifact(
                root,
                config["profile_map_type"],
                digest,
                spec_hash=config["stage_spec_sha256"],
            )
        )
        profile = _validate_profile_map_payload(
            artifact,
            expected_profile_index=index,
            expected_inventory=inventory,
            expected_spec_hash=config["stage_spec_sha256"],
        )
        if (
            commitment.get("records_sha256") != profile.records_sha256
            or commitment.get("profile_sha256") != profile.profile_sha256
            or commitment.get("prime") != profile.prime
            or commitment.get("prime_index") != profile.prime_index
            or commitment.get("profile_id") != profile.profile_id
            or commitment.get("ordered_exponents_sha256")
            != ORDERED_EXPONENTS_SHA256
        ):
            raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
                f"profile commitment {index} differs from exact map"
            )
        profiles.append(profile)
        profile_hashes.append(digest)
    if (
        payload.get("profile_map_sha256s") != profile_hashes
        or payload.get("profile_map_sha256s_sha256")
        != canonical_json_hash(profile_hashes)
        or clean_payload.get("profile_map_sha256s") != profile_hashes
        or clean_payload.get("profile_map_sha256s_sha256")
        != canonical_json_hash(profile_hashes)
        or clean_payload.get("profile_map_count") != 16
        or clean_payload.get("record_count_per_profile") != SOURCE_COUNT
        or clean_payload.get("total_affine_record_count") != 16 * SOURCE_COUNT
        or not set(profile_hashes) <= set(matrix["upstream_hashes"])
        or ready["payload"].get("profile_map_sha256s") != profile_hashes
    ):
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            "profile-map root commitments changed"
        )
    return (
        tuple(profiles),
        inventory,
        [
            ready["content_hash"],
            promotion_clean["content_hash"],
            matrix["content_hash"],
            clean["content_hash"],
            *profile_hashes,
        ],
        {
            "READY_sha256": ready["content_hash"],
            "promotion_clean_replay_sha256": promotion_clean["content_hash"],
            "matrix_sha256": matrix["content_hash"],
            "clean_replay_sha256": clean["content_hash"],
            "profile_count": len(profiles),
            "exact_source_record_count": len(profiles) * SOURCE_COUNT,
            "all_profile_records_opened_and_rehashed": True,
        },
    )


def _verify_particular_promotion(
    spec: Mapping[str, Any], root: Path
) -> tuple[list[str], dict[str, Any]]:
    config = spec["upstream_particular_promotion"]
    _verify_yaml_spec_pin(
        config["stage_spec_path"],
        config["stage_spec_raw_sha256"],
        config["stage_spec_sha256"],
        "particular promotion",
    )
    certificate = _strict_artifact(
        root,
        config["certificate_type"],
        config["certificate_sha256"],
        spec_hash=config["stage_spec_sha256"],
    )
    clean = _strict_artifact(
        root,
        config["clean_replay_type"],
        config["clean_replay_sha256"],
        spec_hash=config["stage_spec_sha256"],
    )
    payload = certificate["payload"]
    if (
        payload.get("status") != "FULL_BASIS_AFFINE_PARTICULAR_SUPPORT_PROMOTED"
        or payload.get("canonical_kernel_vector_artifact_open_count") != 0
        or payload.get("formal_zero_tree_support_retained") is not True
        or payload.get("integration_zero_claim_made") is not False
        or clean["payload"].get("certificate_sha256")
        != config["certificate_sha256"]
        or clean["payload"].get("all_168_support_chunks_rebuilt_byte_identical")
        is not True
    ):
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            "particular promotion certificate/clean closure changed"
        )
    return [certificate["content_hash"], clean["content_hash"]], {
        "certificate_sha256": certificate["content_hash"],
        "clean_replay_sha256": clean["content_hash"],
        "support_union_count": config["support_union_count"],
    }


def _verify_particular_p_lsz(
    spec: Mapping[str, Any], root: Path
) -> tuple[list[str], dict[str, Any]]:
    config = spec["upstream_particular_p_lsz"]
    _verify_yaml_spec_pin(
        config["stage_spec_path"],
        config["stage_spec_raw_sha256"],
        config["stage_spec_sha256"],
        "particular P_LSZ",
    )
    certificate = _strict_artifact(
        root,
        config["certificate_type"],
        config["certificate_sha256"],
        spec_hash=config["stage_spec_sha256"],
    )
    clean = _strict_artifact(
        root,
        config["clean_replay_type"],
        config["clean_replay_sha256"],
        spec_hash=config["stage_spec_sha256"],
    )
    vector_hashes = list(config["vector_projection_sha256s"])
    vectors = [
        _strict_artifact(
            root,
            config["vector_projection_type"],
            digest,
            spec_hash=config["stage_spec_sha256"],
        )
        for digest in vector_hashes
    ]
    payload = certificate["payload"]
    summary = payload.get("projection_summary", {})
    if (
        payload.get("vector_projection_sha256s") != vector_hashes
        or not set(vector_hashes) <= set(certificate["upstream_hashes"])
        or summary.get("projected_category1_output_record_count") != 0
        or summary.get("categories_0_2_3_4_retained_coefficientwise_unchanged")
        is not True
        or clean["payload"].get("certificate_sha256")
        != config["certificate_sha256"]
        or clean["payload"].get("category1_called_scaleless_IBP_offshell_or_integration_zero")
        is not False
    ):
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            "particular P_LSZ certificate/clean closure changed"
        )
    return [certificate["content_hash"], clean["content_hash"], *vector_hashes], {
        "certificate_sha256": certificate["content_hash"],
        "clean_replay_sha256": clean["content_hash"],
        "vector_projection_sha256s": vector_hashes,
        "retained_record_counts": config["retained_record_counts"],
        "category1_projected_before_scalar_reduction": True,
    }


def _verify_pre_kira_closure(
    spec: Mapping[str, Any],
    *,
    profile_matrix_root: Path,
    particular_promotion_root: Path,
    particular_p_lsz_root: Path,
) -> PreKiraClosure:
    """Complete every non-Kira validation before Kira can be imported."""

    profiles, inventory, matrix_hashes, matrix_audit = _verify_profile_matrix(
        spec, profile_matrix_root
    )
    promotion_hashes, promotion_audit = _verify_particular_promotion(
        spec, particular_promotion_root
    )
    plsz_hashes, plsz_audit = _verify_particular_p_lsz(
        spec, particular_p_lsz_root
    )
    return PreKiraClosure(
        profiles=profiles,
        source_inventory=inventory,
        upstream_hashes=tuple(
            sorted(set(matrix_hashes + promotion_hashes + plsz_hashes))
        ),
        audit={
            "profile_matrix": matrix_audit,
            "particular_promotion": promotion_audit,
            "particular_p_lsz": plsz_audit,
            "pre_kira_closure_complete": True,
            "Kira_artifact_or_module_open_count_before_closure": 0,
        },
    )


def _validate_symbolic_table_payload(
    payload: Mapping[str, Any],
    expected_inventory: Sequence[tuple[int, int, int, int, int]],
) -> tuple[str, ...]:
    rows = list(_sequence(payload.get("rows"), "symbolic Kira rows"))
    if len(rows) != SOURCE_COUNT:
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            "symbolic Kira row count changed"
        )
    indices = tuple(
        _indices(row.get("indices"), f"symbolic Kira row {ordinal}")
        for ordinal, row in enumerate(rows)
    )
    zero_indices = tuple(
        indices[ordinal]
        for ordinal, row in enumerate(rows)
        if row.get("symbolic_zero") is True
    )
    nonzero_indices = tuple(value for value in indices if value not in set(zero_indices))
    bases = _mapping(payload.get("bases"), "symbolic Kira bases")
    masters = tuple(_sequence(bases.get("shifted_master_ids"), "shifted masters"))
    coverage = _mapping(payload.get("source_coverage"), "symbolic source coverage")
    if (
        indices != tuple(expected_inventory)
        or canonical_json_hash([list(value) for value in indices])
        != ORDERED_EXPONENTS_SHA256
        or len(zero_indices) != SCALELESS_COUNT
        or canonical_json_hash([list(value) for value in zero_indices])
        != SCALELESS_EXPONENTS_SHA256
        or len(nonzero_indices) != NON_SCALELESS_COUNT
        or canonical_json_hash([list(value) for value in nonzero_indices])
        != NON_SCALELESS_EXPONENTS_SHA256
        or coverage.get("source_count") != SOURCE_COUNT
        or coverage.get("symbolic_zero_count") != SCALELESS_COUNT
        or coverage.get("ordinary_nonzero_count") != NON_SCALELESS_COUNT
        or len(masters) != MASTER_COUNT
        or len(set(masters)) != MASTER_COUNT
        or bases.get("shifted_basis_id") != "exact_shifted_scalar_5pt_v2"
    ):
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            "symbolic Kira inventory/zero set/master order changed"
        )
    for ordinal, row in enumerate(rows):
        if row.get("symbolic_zero") is True and (
            row.get("raw_kira_status") != "KIRA_EXPLICIT_ZERO"
            or row.get("scaleless_witness") is None
            or row.get("same_D_terms") != []
            or row.get("shifted_terms") != []
        ):
            raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
                f"symbolic zero row {ordinal} lacks its explicit-zero closure"
            )
        if row.get("symbolic_zero") is False and (
            not row.get("same_D_terms") or not row.get("shifted_terms")
        ):
            raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
                f"ordinary row {ordinal} lost its same-D or shifted reduction"
            )
    return masters  # type: ignore[return-value]


def _read_symbolic_kira_manifest(
    path: str | Path, expected_content_hash: str
) -> dict[str, Any]:
    """Read the Kira bundle by scientific content address, not file bytes."""

    return read_artifact(path, expected_content_hash=expected_content_hash)


def _load_symbolic_kira_after_closure(
    spec: Mapping[str, Any], closure: PreKiraClosure
) -> SymbolicKiraAdapter:
    """Lazy import and strict table verification; closure is a required token."""

    if closure.audit.get("pre_kira_closure_complete") is not True:
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            "Kira import attempted without complete pre-Kira closure"
        )
    # Importing here, and nowhere at module scope, is part of the matrix-first
    # security boundary.  Tests inspect this ordering directly.
    from . import symbolic_dynamic_kira_reduction as symbolic

    config = spec["upstream_symbolic_kira"]
    manifest = ROOT / config["manifest_path"]
    # ``manifest_sha256`` is the bundle artifact's scientific content hash,
    # not the pretty-printed JSON file's raw-byte hash.  Reading it through
    # the artifact gate verifies both the envelope and the declared content
    # address before the stricter bundle replay below.
    _read_symbolic_kira_manifest(manifest, config["manifest_sha256"])
    verification = symbolic.verify_symbolic_dynamic_kira_bundle(
        manifest,
        check_runtime=False,
        strict_numeric_raw=True,
        check_live_spec=True,
    )
    if (
        verification["manifest_hash"] != config["manifest_sha256"]
        or verification["table_hash"] != config["table_sha256"]
        or verification["certificate_hash"] != config["certificate_sha256"]
        or verification["source_count"] != SOURCE_COUNT
        or verification["symbolic_zero_count"] != SCALELESS_COUNT
    ):
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            "strict symbolic Kira verification changed"
        )
    table = read_artifact(
        manifest.parent / config["table_path"],
        expected_content_hash=config["table_sha256"],
    )
    masters = _validate_symbolic_table_payload(
        table["payload"], closure.source_inventory
    )

    def reduce(
        weights: Mapping[tuple[int, int, int, int, int], int],
        invariants: Mapping[str, int],
        prime: int,
    ) -> Mapping[str, Any]:
        return symbolic.specialize_and_reweight_symbolic_inventory(
            weights,
            invariants,
            prime,
            manifest_path=manifest,
            verify_raw_bundle=False,
        )

    return SymbolicKiraAdapter(
        master_order=masters,
        reduce=reduce,
        audit={
            "manifest_sha256": verification["manifest_hash"],
            "table_sha256": verification["table_hash"],
            "certificate_sha256": verification["certificate_hash"],
            "source_count": SOURCE_COUNT,
            "symbolic_zero_count": SCALELESS_COUNT,
            "ordinary_nonzero_count": NON_SCALELESS_COUNT,
            "shifted_master_order": list(masters),
            "strict_raw_derived_bundle_verified_after_pre_kira_closure": True,
        },
    )


def _validate_reduction_result(
    result: Mapping[str, Any],
    profile: ProfileAffineMap,
    master_order: Sequence[str],
    expected_weights: Mapping[tuple[int, int, int, int, int], int],
) -> None:
    components = _mapping(result.get("components"), "MI components")
    expected_weight_hash = canonical_json_hash(
        [
            {
                "indices": list(indices),
                "weight_mod_prime": expected_weights[indices] % profile.prime,
            }
            for indices in sorted(expected_weights)
        ]
    )
    if (
        result.get("representation") != "canonical_mi_vector"
        or result.get("basis_id") != "exact_shifted_scalar_5pt_v2"
        or result.get("coefficient_field") != f"GF({profile.prime})(d)"
        or result.get("prime") != profile.prime
        or result.get("adjacent_invariants") != dict(profile.invariants)
        or result.get("source_inventory_count") != SOURCE_COUNT
        or result.get("source_inventory_sha256") != ORDERED_EXPONENTS_SHA256
        or list(components) != list(master_order)
        or len(components) != MASTER_COUNT
        or result.get("weight_vector_sha256") != expected_weight_hash
        or result.get("component_vector_sha256") != canonical_json_hash(components)
        or result.get("reuse_boundary", {}).get("same_472_exponent_inventory_only")
        is not True
        or result.get("reuse_boundary", {}).get(
            "partial_amplitude_interpretation_claimed"
        )
        is not False
    ):
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            f"profile {profile.profile_index} symbolic reduction contract changed"
        )
    for master in master_order:
        component = _mapping(components[master], f"{master} GF(p)(d) component")
        if set(component) != {
            "field",
            "numerator_coefficients_low_to_high",
            "denominator_coefficients_low_to_high",
            "canonical_expression",
        }:
            raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
                f"profile {profile.profile_index} {master} component schema changed"
            )
        numerator = _sequence(
            component["numerator_coefficients_low_to_high"], "GF numerator"
        )
        denominator = _sequence(
            component["denominator_coefficients_low_to_high"], "GF denominator"
        )
        if (
            component["field"] != f"GF({profile.prime})(d)"
            or not numerator
            or not denominator
            or any(
                type(value) is not int or not 0 <= value < profile.prime
                for value in (*numerator, *denominator)
            )
            or not any(denominator)
            or not isinstance(component["canonical_expression"], str)
            or not component["canonical_expression"]
        ):
            raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
                f"profile {profile.profile_index} {master} GF(p)(d) payload changed"
            )


def _reduce_profile(
    profile: ProfileAffineMap,
    adapter: SymbolicKiraAdapter,
    *,
    spec_hash: str,
) -> dict[str, Any]:
    intercept = {row[0]: row[1] for row in profile.records}
    slope = {row[0]: row[2] for row in profile.records}
    if len(intercept) != SOURCE_COUNT or len(slope) != SOURCE_COUNT:
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            "profile maps lost exact source rows before reduction"
        )
    try:
        intercept_result = adapter.reduce(
            intercept, profile.invariants, profile.prime
        )
        slope_result = adapter.reduce(slope, profile.invariants, profile.prime)
    except Exception as exc:
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            f"profile {profile.profile_index} symbolic Kira specialization failed: "
            f"{type(exc).__name__}: {exc}"
        ) from exc
    _validate_reduction_result(
        intercept_result, profile, adapter.master_order, intercept
    )
    _validate_reduction_result(slope_result, profile, adapter.master_order, slope)
    pairs = [
        {
            "master_id": master,
            "affine_intercept": intercept_result["components"][master],
            "affine_slope": slope_result["components"][master],
        }
        for master in adapter.master_order
    ]
    payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": READY_STATUS,
        "profile_index": profile.profile_index,
        "prime_index": profile.prime_index,
        "profile_id": profile.profile_id,
        "profile_sha256": profile.profile_sha256,
        "profile_affine_map_sha256": profile.artifact_hash,
        "selection_seed": profile.selection_seed,
        "prime": profile.prime,
        "adjacent_invariants_mod_prime": dict(profile.invariants),
        "source_family": SOURCE_FAMILY,
        "source_count_per_vector": SOURCE_COUNT,
        "source_records_sha256": profile.records_sha256,
        "symbolic_zero_source_count": SCALELESS_COUNT,
        "non_scaleless_reduced_source_count": NON_SCALELESS_COUNT,
        "output_basis_id": "exact_shifted_scalar_5pt_v2",
        "master_order": list(adapter.master_order),
        "master_count": MASTER_COUNT,
        "Dspin_affine_interpretation": "MI_intercept + Dspin*MI_slope",
        "Dspin_affine_component_pairs": pairs,
        "Dspin_affine_component_pairs_sha256": canonical_json_hash(pairs),
        "intercept_weight_vector_sha256": intercept_result["weight_vector_sha256"],
        "slope_weight_vector_sha256": slope_result["weight_vector_sha256"],
        "intercept_component_vector_sha256": intercept_result[
            "component_vector_sha256"
        ],
        "slope_component_vector_sha256": slope_result["component_vector_sha256"],
        "intercept_and_slope_reduced_independently": True,
        "cross_prime_arithmetic_performed": False,
        "master_integrals_evaluated": False,
        "partial_amplitude_interpretation_claimed": False,
    }
    return make_artifact(
        artifact_type=PROFILE_REDUCTION_TYPE,
        spec_hash=spec_hash,
        payload=payload,
        upstream_hashes=[profile.artifact_hash],
    )


def _fork_reduce_profile(
    task: tuple[ProfileAffineMap, str]
) -> dict[str, Any]:
    profile, spec_hash = task
    if _FORK_ADAPTER is None:
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            "fork worker started without the post-closure Kira adapter"
        )
    return _reduce_profile(profile, _FORK_ADAPTER, spec_hash=spec_hash)


def _reduce_all_profiles(
    profiles: Sequence[ProfileAffineMap],
    adapter: SymbolicKiraAdapter,
    *,
    spec_hash: str,
    worker_count: int,
) -> tuple[dict[str, Any], ...]:
    if worker_count == 1:
        return tuple(
            _reduce_profile(profile, adapter, spec_hash=spec_hash)
            for profile in profiles
        )
    if worker_count < 1 or worker_count > len(profiles):
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            "invalid profile reduction worker count"
        )
    global _FORK_ADAPTER
    if _FORK_ADAPTER is not None:
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            "nested profile reduction pool is forbidden"
        )
    _FORK_ADAPTER = adapter
    try:
        context = mp.get_context("fork")
        with context.Pool(processes=worker_count) as pool:
            output = pool.map(
                _fork_reduce_profile,
                [(profile, spec_hash) for profile in profiles],
                chunksize=1,
            )
    finally:
        _FORK_ADAPTER = None
    if [item["payload"]["profile_index"] for item in output] != [
        profile.profile_index for profile in profiles
    ]:
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            "parallel profile reductions returned out of frozen order"
        )
    return tuple(output)


def _compute_reduction_matrix(
    spec: Mapping[str, Any],
    *,
    profile_matrix_root: Path,
    particular_promotion_root: Path,
    particular_p_lsz_root: Path,
) -> tuple[tuple[dict[str, Any], ...], dict[str, Any]]:
    _require_registered(spec)
    closure = _verify_pre_kira_closure(
        spec,
        profile_matrix_root=profile_matrix_root,
        particular_promotion_root=particular_promotion_root,
        particular_p_lsz_root=particular_p_lsz_root,
    )
    adapter = _load_symbolic_kira_after_closure(spec, closure)
    spec_hash = stage_spec_hash(spec)
    worker_count = spec["reduction_contract"]["profile_reduction_worker_count"]
    profiles = _reduce_all_profiles(
        closure.profiles,
        adapter,
        spec_hash=spec_hash,
        worker_count=worker_count,
    )
    profile_hashes = [artifact["content_hash"] for artifact in profiles]
    payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": READY_STATUS,
        "profile_count": len(profiles),
        "vector_count_per_profile": 2,
        "source_count_per_vector": SOURCE_COUNT,
        "symbolic_zero_source_count": SCALELESS_COUNT,
        "non_scaleless_reduced_source_count": NON_SCALELESS_COUNT,
        "canonical_shifted_master_count": MASTER_COUNT,
        "canonical_shifted_master_order": list(adapter.master_order),
        "Dspin_affine_interpretation": "MI_intercept + Dspin*MI_slope",
        "ordered_profile_reduction_sha256s": profile_hashes,
        "ordered_profile_reduction_sha256s_sha256": canonical_json_hash(
            profile_hashes
        ),
        "pre_kira_closure_audit": dict(closure.audit),
        "symbolic_kira_audit": dict(adapter.audit),
        "symbolic_kira_opened_only_after_complete_pre_kira_closure": True,
        "symbolic_kira_reweight_call_count": len(profiles) * 2,
        "profile_reduction_worker_count": worker_count,
        "process_start_method": "fork",
        "fork_workers_created_only_after_pre_kira_closure_and_Kira_verification": True,
        "cross_prime_arithmetic_performed": False,
        "fixed_all_plus_207_direction_quotient_consumed": False,
        "master_integrals_evaluated": False,
        "candidate_amplitude_assembled": False,
        "scientific_full_numerator_certificate": False,
    }
    matrix = make_artifact(
        artifact_type=MATRIX_TYPE,
        spec_hash=spec_hash,
        payload=payload,
        upstream_hashes=[*closure.upstream_hashes, *profile_hashes],
    )
    return profiles, matrix


def build_no_store(
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    profile_matrix_root: str | Path,
    particular_promotion_root: str | Path,
    particular_p_lsz_root: str | Path,
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    profiles, matrix = _compute_reduction_matrix(
        spec,
        profile_matrix_root=Path(profile_matrix_root),
        particular_promotion_root=Path(particular_promotion_root),
        particular_p_lsz_root=Path(particular_p_lsz_root),
    )
    return {
        "ok": True,
        "mode": "NO_STORE",
        "status": READY_STATUS,
        "profile_reduction_sha256s": [item["content_hash"] for item in profiles],
        "matrix_sha256": matrix["content_hash"],
        "artifact_write_count": 0,
    }


def _atomic_store(root: Path, artifact: Mapping[str, Any]) -> Path:
    digest = verify_artifact(artifact)
    target = _cas_path(root, str(artifact["artifact_type"]), digest)
    target.parent.mkdir(parents=True, exist_ok=True)
    encoded = canonical_json_bytes(dict(artifact)) + b"\n"
    descriptor, name = tempfile.mkstemp(
        prefix=f".{digest}.", suffix=".tmp", dir=target.parent
    )
    temporary = Path(name)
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
                raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
                    f"immutable CAS conflict at {target}"
                )
    finally:
        temporary.unlink(missing_ok=True)
    return target


def build_formal(
    *,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    authorize_formal_cas: bool = False,
    **kwargs: Any,
) -> dict[str, Any]:
    if not authorize_formal_cas:
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            "formal CAS requires explicit authorization"
        )
    spec = load_stage_spec(kwargs.pop("spec_path", DEFAULT_SPEC_PATH))
    if spec["execution_gate"]["formal_artifact_write_authorized"] is not True:
        raise UpstreamRegistrationPending(
            "StageSpec has not authorized formal CAS promotion"
        )
    profiles, matrix = _compute_reduction_matrix(spec, **kwargs)
    expected_profiles = spec["execution_gate"][
        "registered_profile_reduction_sha256s"
    ]
    expected_matrix = spec["execution_gate"]["registered_matrix_sha256"]
    actual_profiles = [item["content_hash"] for item in profiles]
    if actual_profiles != expected_profiles or matrix["content_hash"] != expected_matrix:
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            "live reduction differs from the pre-registered no-store result"
        )
    root = Path(output_root)
    for artifact in profiles:
        _atomic_store(root, artifact)
    _atomic_store(root, matrix)
    return {
        "ok": True,
        "status": READY_STATUS,
        "profile_reduction_sha256s": [item["content_hash"] for item in profiles],
        "matrix_sha256": matrix["content_hash"],
        "clean_replay_written": False,
    }


def _make_clean_replay(
    spec: Mapping[str, Any],
    profiles: Sequence[Mapping[str, Any]],
    matrix: Mapping[str, Any],
) -> dict[str, Any]:
    profile_hashes = [str(item["content_hash"]) for item in profiles]
    payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": READY_STATUS,
        "matrix_sha256": matrix["content_hash"],
        "ordered_profile_reduction_sha256s": profile_hashes,
        "all_16_exact_affine_source_maps_reopened_and_rehashed": True,
        "particular_promotion_certificate_and_clean_reopened": True,
        "particular_P_LSZ_two_roots_certificate_and_clean_reopened": True,
        "symbolic_Kira_raw_derived_bundle_reverified_after_pre_kira_closure": True,
        "all_32_complete_472_weight_reductions_recomputed": True,
        "all_16_profile_roots_and_matrix_rebuilt_byte_identical": True,
        "cross_prime_arithmetic_performed": False,
        "fixed_all_plus_207_direction_quotient_consumed": False,
        "master_integrals_evaluated": False,
        "partial_amplitude_assembled": False,
        "scientific_full_numerator_certificate": False,
    }
    return make_artifact(
        artifact_type=CLEAN_REPLAY_TYPE,
        spec_hash=stage_spec_hash(spec),
        payload=payload,
        upstream_hashes=[matrix["content_hash"], *profile_hashes],
    )


def replay_formal(
    matrix_sha256: str,
    *,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    profile_matrix_root: str | Path,
    particular_promotion_root: str | Path,
    particular_p_lsz_root: str | Path,
    store_clean_replay: bool = False,
    authorize_formal_cas: bool = False,
) -> dict[str, Any]:
    """Strictly rebuild a stored matrix and optionally store its clean replay."""

    matrix_sha256 = _require_hash(matrix_sha256, "stored reduction matrix")
    spec = load_stage_spec(spec_path)
    _require_registered(spec)
    if (
        spec["execution_gate"]["no_store_result_registered"] is not True
        or matrix_sha256 != spec["execution_gate"]["registered_matrix_sha256"]
    ):
        raise UpstreamRegistrationPending(
            "stored matrix is not the pre-registered no-store result"
        )
    if store_clean_replay and (
        not authorize_formal_cas
        or spec["execution_gate"]["formal_artifact_write_authorized"] is not True
    ):
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            "clean replay CAS requires both CLI and StageSpec authorization"
        )
    root = Path(output_root)
    stored_matrix = _strict_artifact(
        root,
        MATRIX_TYPE,
        matrix_sha256,
        spec_hash=stage_spec_hash(spec),
    )
    profile_hashes = list(
        _sequence(
            stored_matrix["payload"].get("ordered_profile_reduction_sha256s"),
            "stored profile reduction roots",
        )
    )
    if profile_hashes != spec["execution_gate"][
        "registered_profile_reduction_sha256s"
    ]:
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            "stored profile reduction roots differ from registration"
        )
    stored_profiles = [
        _strict_artifact(
            root,
            PROFILE_REDUCTION_TYPE,
            _require_hash(digest, f"stored profile reduction {index}"),
            spec_hash=stage_spec_hash(spec),
        )
        for index, digest in enumerate(profile_hashes)
    ]
    live_profiles, live_matrix = _compute_reduction_matrix(
        spec,
        profile_matrix_root=Path(profile_matrix_root),
        particular_promotion_root=Path(particular_promotion_root),
        particular_p_lsz_root=Path(particular_p_lsz_root),
    )
    if (
        canonical_json_bytes(stored_matrix) != canonical_json_bytes(live_matrix)
        or any(
            canonical_json_bytes(stored) != canonical_json_bytes(live)
            for stored, live in zip(stored_profiles, live_profiles)
        )
    ):
        raise FullBasisAffineParticularSymbolicKiraReductionMatrixError(
            "stored reduction matrix differs from strict live replay"
        )
    clean = _make_clean_replay(spec, live_profiles, live_matrix)
    if store_clean_replay:
        _atomic_store(root, clean)
    return {
        "ok": True,
        "status": READY_STATUS,
        "matrix_sha256": matrix_sha256,
        "profile_reduction_sha256s": profile_hashes,
        "clean_replay_sha256": clean["content_hash"],
        "clean_replay_written": store_clean_replay,
    }


__all__ = [
    "CLEAN_REPLAY_TYPE",
    "DEFAULT_OUTPUT_ROOT",
    "DEFAULT_SPEC_PATH",
    "FullBasisAffineParticularSymbolicKiraReductionMatrixError",
    "MATRIX_TYPE",
    "NON_SCALELESS_COUNT",
    "PENDING_STATUS",
    "PROFILE_REDUCTION_TYPE",
    "READY_STATUS",
    "SCALELESS_COUNT",
    "SOURCE_COUNT",
    "STAGE_ID",
    "UpstreamRegistrationPending",
    "build_formal",
    "build_no_store",
    "load_stage_spec",
    "readiness",
    "replay_formal",
    "stage_spec_hash",
    "validate_stage_spec",
]
