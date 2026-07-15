"""Root-last promotion of the Phase-4 50-row source-inventory extension.

Every READY computation live rebuilds and clean-replays the scratch-only
strict/B6/direct-delta pilot.  The promotion retains only the ordered fifty
rows outside the frozen 472 inventory as a future 522-row Kira target
extension.  It neither runs IBP nor promotes a source matrix.
"""

from __future__ import annotations

from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from typing import Any, Iterable, Mapping, Sequence

import yaml

from .artifact_dag import (
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    read_artifact,
    verify_artifact,
    write_artifact,
)
from . import phase4_delta_graph_source_matrix as pilot


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = (
    ROOT / "specs/phase4_delta_graph_source_inventory_blocker_promotion_5pt.yaml"
)
DEFAULT_SCRATCH_ROOT = Path(
    "artifacts/phase4-delta-graph-source-inventory-blocker-promotion-cas"
)
DEFAULT_FORMAL_ROOT = (
    ROOT / "artifacts/phase4-delta-graph-source-inventory-blocker-promotion"
)
PILOT_FORMAL_ROOT = ROOT / "artifacts/phase4-delta-graph-source-matrix"

STAGE_ID = "5pt-phase4-delta-graph-source-inventory-blocker-promotion-v1"
TARGET_STATUS = "PHASE4_DELTA_GRAPH_SOURCE_522_INVENTORY_EXTENSION_TARGET_READY"
READY_STATUS = "PHASE4_DELTA_GRAPH_SOURCE_INVENTORY_BLOCKER_PROMOTION_READY"
CLEAN_STATUS = "PHASE4_DELTA_GRAPH_SOURCE_INVENTORY_BLOCKER_PROMOTION_CLEAN_REPLAY"

TARGET_TYPE = "Phase4DeltaGraphSourceInventoryExtensionTarget"
READY_TYPE = "Phase4DeltaGraphSourceInventoryBlockerPromotionReady"
CLEAN_REPLAY_TYPE = "Phase4DeltaGraphSourceInventoryBlockerPromotionCleanReplay"

PILOT_SPEC_RAW_SHA256 = (
    "f48a1d23c1217881a4b4c116a4ad95272fcfc8e054091162796bad3c24df4189"
)
PILOT_SPEC_SCIENTIFIC_SHA256 = (
    "090aada0f288bb83afd6481410dfe9693774ccc9f80aa1c82e3b46bf1b3cbedc"
)
PILOT_BLOCKER_SHA256 = (
    "a8ce35bdf8e45e25ea8d7ca322beb656b1d64038ca606b1287c85f7ef13fc446"
)
PILOT_CERTIFICATE_SHA256 = (
    "cf9d24c429aee57b6f66c6265279a4b4691a741dc6b76f15496e6df989fdb12c"
)
PILOT_CLEAN_REPLAY_SHA256 = (
    "dff9e8c49874dc4c13fe82ab46249ca4073c01df962da47cb41d94c68567e2a8"
)
FROZEN_DATA_SHA256 = (
    "c54c379562e40c9e97630b0a64a7d7b9b1975dfc9608f302a14c6fefb2c50e5d"
)
FROZEN_472_SHA256 = (
    "dcb8c1107b66b06cf4c22d822d4c86fa231d3cbce9ee62366696f3975cbf7111"
)
OUTSIDE_50_SHA256 = (
    "363e4adf2210fb55822b9fd8c3e4d249e50bb0a52db3a049004f41ecd27671c1"
)
COMBINED_522_SHA256 = (
    "de8bb8abb19fde775973be5e1ff1885443d71f40569705a4362055506f4e379a"
)
OUTSIDE_DIAGNOSTIC_SHA256 = (
    "a1f8f757566ba0c4f79cbc7750ca2c7a5dd2560ae3f599d5283f1be856771c09"
)

STRICT_ENVELOPE_KEYS = {
    "schema_version",
    "artifact_type",
    "spec_hash",
    "payload",
    "upstream_hashes",
    "content_hash",
}


class Phase4DeltaGraphSourceInventoryBlockerPromotionError(RuntimeError):
    """Raised when the live blocker, inventory target, or create-once CAS drifts."""


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
            f"{label} must be an object"
        )
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
            f"{label} must be an array"
        )
    return value


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
            f"{label} schema changed: missing={missing}, extra={extra}"
        )


def _sha256_file(path: Path) -> str:
    digest = sha256()
    try:
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1 << 20), b""):
                digest.update(block)
    except OSError as exc:
        raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
            f"cannot hash {path}: {exc}"
        ) from exc
    return digest.hexdigest()


def _require_hash(value: Any, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
            f"{label} must be a lowercase SHA-256"
        )
    return value


def _scientific_spec_view(spec: Mapping[str, Any]) -> dict[str, Any]:
    scientific = json.loads(canonical_json_bytes(dict(spec)).decode("utf-8"))
    for key in ("implementation", "execution", "formal_CAS", "registered_results"):
        scientific.pop(key, None)
    return scientific


def stage_spec_scientific_hash(spec: Mapping[str, Any]) -> str:
    return canonical_json_hash(_scientific_spec_view(spec))


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    try:
        parsed = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
            f"cannot load StageSpec: {exc}"
        ) from exc
    if not isinstance(parsed, Mapping):
        raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
            "StageSpec must be an object"
        )
    return json.loads(json.dumps(dict(parsed)))


def validate_stage_spec(
    spec: Mapping[str, Any], *, allow_draft: bool = False
) -> None:
    _exact_keys(
        spec,
        {
            "schema_version",
            "stage_id",
            "scope",
            "upstream_pilot",
            "inventory_contract",
            "evidence_contract",
            "successor_boundary",
            "claim_boundary",
            "implementation",
            "execution",
            "formal_CAS",
            "registered_results",
        },
        "inventory-blocker-promotion StageSpec",
    )
    if (
        spec.get("schema_version") != 1
        or spec.get("stage_id") != STAGE_ID
        or spec.get("scope")
        != "ordered_50_row_extension_target_for_future_522_inventory_only"
    ):
        raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
            "StageSpec identity changed"
        )

    upstream = _mapping(spec["upstream_pilot"], "upstream pilot")
    expected_upstream = {
        "stage_spec_path": "specs/phase4_delta_graph_source_matrix_5pt.yaml",
        "stage_spec_raw_sha256": PILOT_SPEC_RAW_SHA256,
        "stage_spec_scientific_sha256": PILOT_SPEC_SCIENTIFIC_SHA256,
        "module_path": "src/autobcj_minireplay/phase4_delta_graph_source_matrix.py",
        "module_sha256": "51d86c44fcfc94b3395b0943bbdc90183379b49823905e8c141dee4f1a373e46",
        "cli_path": "scripts/build_phase4_delta_graph_source_matrix.py",
        "cli_sha256": "454c3aa3949bd4a75e5eb92a849297781d0aba5bf9214d1126d0a941a005b89d",
        "blocker_type": pilot.BLOCKER_TYPE,
        "blocker_sha256": PILOT_BLOCKER_SHA256,
        "certificate_type": pilot.CERTIFICATE_TYPE,
        "certificate_sha256": PILOT_CERTIFICATE_SHA256,
        "clean_replay_type": pilot.CLEAN_REPLAY_TYPE,
        "clean_replay_sha256": PILOT_CLEAN_REPLAY_SHA256,
        "pair_registration_complete": False,
        "global_LSZ_registration_complete": False,
        "formal_stage_blocked": True,
        "live_build_and_clean_replay_before_every_READY": True,
    }
    if json.loads(canonical_json_bytes(upstream)) != expected_upstream:
        raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
            "upstream pilot contract changed"
        )
    pilot_spec_path = ROOT / upstream["stage_spec_path"]
    pilot_spec = pilot.load_stage_spec(pilot_spec_path)
    pilot.validate_stage_spec(pilot_spec)
    if (
        _sha256_file(pilot_spec_path) != PILOT_SPEC_RAW_SHA256
        or pilot.stage_spec_scientific_hash(pilot_spec)
        != PILOT_SPEC_SCIENTIFIC_SHA256
        or _sha256_file(ROOT / upstream["module_path"]) != upstream["module_sha256"]
        or _sha256_file(ROOT / upstream["cli_path"]) != upstream["cli_sha256"]
        or pilot_spec["registered_results"]["matrix_or_blocker_type"]
        != pilot.BLOCKER_TYPE
        or pilot_spec["registered_results"]["matrix_or_blocker_sha256"]
        != PILOT_BLOCKER_SHA256
        or pilot_spec["registered_results"]["certificate_sha256"]
        != PILOT_CERTIFICATE_SHA256
        or pilot_spec["registered_results"]["clean_replay_sha256"]
        != PILOT_CLEAN_REPLAY_SHA256
    ):
        raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
            "live pilot pins changed"
        )

    inventory = _mapping(spec["inventory_contract"], "inventory contract")
    if inventory != {
        "frozen_inventory_artifact_path": "artifacts/amplitude-profile-integrand-family/AmplitudeProfileIntegrandFamilyData.json",
        "frozen_inventory_artifact_sha256": FROZEN_DATA_SHA256,
        "frozen_point_id": "seed-3101-sheet-positive",
        "frozen_count": 472,
        "frozen_exponents_sha256": FROZEN_472_SHA256,
        "extension_count": 50,
        "extension_exponents_sha256": OUTSIDE_50_SHA256,
        "combined_count": 522,
        "combined_exponents_sha256": COMBINED_522_SHA256,
        "extension_topology": "nonadjacent_bubble",
        "extension_numerator_rank": 3,
        "extension_route_scaleless_count": 0,
        "extension_ordinary_count": 50,
        "combined_route_scaleless_count": 296,
        "combined_ordinary_count": 226,
        "ordered_50_rows_are_the_only_promoted_target_payload": True,
        "frozen_472_artifact_not_modified_or_rewritten": True,
    }:
        raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
            "inventory contract changed"
        )

    evidence = _mapping(spec["evidence_contract"], "evidence contract")
    if evidence != {
        "ring_count": 12,
        "observed_count_per_ring": 522,
        "outside_count_per_ring": 50,
        "missing_count_per_ring": 0,
        "observed_exponents_sha256": COMBINED_522_SHA256,
        "outside_diagnostic_records_sha256": OUTSIDE_DIAGNOSTIC_SHA256,
        "construction_endpoint_count": 24,
        "fresh_holdout_count": 2,
        "fresh_holdout_profiles": [
            {
                "profile_id": "fresh-prime-1000249-u3",
                "ring_id": "R_12354",
                "prime": 1_000_249,
                "u": 3,
            },
            {
                "profile_id": "fresh-prime-1000273-u7",
                "ring_id": "R_13524",
                "prime": 1_000_273,
                "u": 7,
            },
        ],
        "projected_graph_identity_check_count": 1_456,
        "negative_controls": [
            "routing_poison",
            "color_coefficient_poison",
            "symmetry_factor_poison",
            "tree_denominator_poison",
        ],
        "all_negative_controls_must_fail_closed": True,
    }:
        raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
            "evidence contract changed"
        )

    successor = _mapping(spec["successor_boundary"], "successor boundary")
    if successor != {
        "family_id": "pentagon_adjacent_5pt",
        "extension_derived_bounds": {"r": 2, "s": 3, "d": 0},
        "combined_derived_bounds": {"r": 5, "s": 4, "d": 0},
        "existing_472_raw_job_bounds": {"r": 5, "s": 4, "d": 0},
        "existing_472_raw_artifacts_are_immutable": True,
        "future_522_job_must_consume_formal_ordered_50_target": True,
        "Kira_or_IBP_run_by_this_stage": False,
    }:
        raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
            "successor boundary changed"
        )

    claim = _mapping(spec["claim_boundary"], "claim boundary")
    expected_claim = {
        "status": READY_STATUS,
        "only_522_inventory_extension_target_promoted": True,
        "source_matrix_promoted": False,
        "pair_registration_complete": False,
        "global_LSZ_registration_complete": False,
        "P0": False,
        "P1": False,
        "P2": False,
        "strict_and_B6_equivalence": False,
        "Kira_or_IBP_opened": False,
        "Kira_inventory_expanded_by_this_stage": False,
        "integration_complete": False,
        "scientific_full_numerator_certificate": False,
    }
    if claim != expected_claim:
        raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
            "claim boundary changed"
        )

    implementation = _mapping(spec["implementation"], "implementation")
    _exact_keys(
        implementation,
        {
            "module_path",
            "module_sha256",
            "cli_path",
            "cli_sha256",
            "test_path",
            "test_sha256",
            "artifact_dag_path",
            "artifact_dag_sha256",
        },
        "implementation",
    )
    for label, path_key, hash_key in (
        ("module", "module_path", "module_sha256"),
        ("CLI", "cli_path", "cli_sha256"),
        ("test", "test_path", "test_sha256"),
        ("artifact DAG", "artifact_dag_path", "artifact_dag_sha256"),
    ):
        expected = implementation[hash_key]
        if expected == "DRAFT":
            if not allow_draft:
                raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
                    f"{label} pin is still DRAFT"
                )
        elif _sha256_file(ROOT / implementation[path_key]) != expected:
            raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
                f"{label} source pin changed"
            )

    if spec["execution"] != {
        "scratch_only_under_tmp_before_authorization": True,
        "no_store_discovery_required": True,
        "pilot_live_build_count_per_READY": 1,
        "pilot_live_clean_replay_count_per_READY": 1,
        "formal_create_once_requires_explicit_authorization": True,
    }:
        raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
            "execution contract changed"
        )
    if spec["formal_CAS"] != {
        "formal_artifact_root": "artifacts/phase4-delta-graph-source-inventory-blocker-promotion",
        "must_not_alias_pilot_root": True,
        "create_once": True,
        "authorization_required": True,
    }:
        raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
            "formal CAS contract changed"
        )

    registered = _mapping(spec["registered_results"], "registered results")
    _exact_keys(
        registered,
        {"target_sha256", "ready_sha256", "clean_replay_sha256"},
        "registered results",
    )
    if not allow_draft and any(value == "DRAFT" for value in registered.values()):
        raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
            "registered results are still DRAFT"
        )
    for key, value in registered.items():
        if value != "DRAFT":
            _require_hash(value, key)


def derive_seed_bounds(exponents: Iterable[Sequence[int]]) -> dict[str, int]:
    rows = [tuple(int(value) for value in row) for row in exponents]
    if not rows or any(len(row) != 5 for row in rows):
        raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
            "seed-bound exponents must be nonempty width-five rows"
        )
    return {
        "r": max(sum(max(value, 0) for value in row) for row in rows),
        "s": max(sum(max(-value, 0) for value in row) for row in rows),
        "d": max(sum(max(value - 1, 0) for value in row) for row in rows),
    }


def _run_cli(arguments: Sequence[str]) -> dict[str, Any]:
    environment = dict(os.environ)
    environment["PYTHONPATH"] = str(ROOT / "src")
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    completed = subprocess.run(
        [sys.executable, *arguments],
        cwd=ROOT,
        env=environment,
        text=True,
        capture_output=True,
        check=False,
    )
    if completed.returncode:
        raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
            f"live pilot command failed: {completed.stderr.strip()}"
        )
    try:
        result = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
            "live pilot command did not return JSON"
        ) from exc
    return dict(_mapping(result, "live pilot result"))


def _live_pilot_chain(spec: Mapping[str, Any]) -> dict[str, Any]:
    upstream = spec["upstream_pilot"]
    with tempfile.TemporaryDirectory(
        prefix="phase4-inventory-promotion-pilot-", dir="/tmp"
    ) as temporary:
        root = Path(temporary)
        build = _run_cli(
            [
                upstream["cli_path"],
                "--build-scratch",
                "--spec",
                upstream["stage_spec_path"],
                "--artifact-root",
                str(root),
            ]
        )
        if (
            build.get("matrix_or_blocker_type") != pilot.BLOCKER_TYPE
            or build.get("matrix_or_blocker_sha256") != PILOT_BLOCKER_SHA256
            or build.get("certificate_sha256") != PILOT_CERTIFICATE_SHA256
            or build.get("formal_CAS_written") is not False
        ):
            raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
                "live pilot build roots changed"
            )
        replay = _run_cli(
            [
                upstream["cli_path"],
                "--replay-scratch",
                PILOT_CERTIFICATE_SHA256,
                "--spec",
                upstream["stage_spec_path"],
                "--artifact-root",
                str(root),
            ]
        )
        if (
            replay.get("clean_replay_sha256") != PILOT_CLEAN_REPLAY_SHA256
            or replay.get("certificate_sha256") != PILOT_CERTIFICATE_SHA256
            or replay.get("formal_CAS_written") is not False
        ):
            raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
                "live pilot clean replay root changed"
            )
        blocker = read_artifact(
            root / pilot.BLOCKER_TYPE / f"{PILOT_BLOCKER_SHA256}.json",
            expected_content_hash=PILOT_BLOCKER_SHA256,
        )
        certificate = read_artifact(
            root / pilot.CERTIFICATE_TYPE / f"{PILOT_CERTIFICATE_SHA256}.json",
            expected_content_hash=PILOT_CERTIFICATE_SHA256,
        )
        clean = read_artifact(
            root / pilot.CLEAN_REPLAY_TYPE / f"{PILOT_CLEAN_REPLAY_SHA256}.json",
            expected_content_hash=PILOT_CLEAN_REPLAY_SHA256,
        )
    if root.exists():
        raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
            "disposable pilot CAS survived"
        )
    return {
        "build_result": build,
        "replay_result": replay,
        "blocker": blocker,
        "certificate": certificate,
        "clean_replay": clean,
        "disposable_CAS_deleted": True,
    }


def _validate_live_blocker(blocker: Mapping[str, Any]) -> tuple[list[list[int]], dict[str, Any]]:
    if (
        verify_artifact(blocker) != PILOT_BLOCKER_SHA256
        or blocker.get("artifact_type") != pilot.BLOCKER_TYPE
    ):
        raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
            "live pilot blocker envelope changed"
        )
    payload = _mapping(blocker["payload"], "pilot blocker payload")
    unique = _mapping(payload.get("unique_blocker"), "unique blocker")
    outside = [
        [int(value) for value in _sequence(row, "outside exponent")]
        for row in _sequence(unique.get("common_outside_exponents"), "outside exponents")
    ]
    if (
        payload.get("status") != pilot.BLOCKED_STATUS
        or payload.get("classification_performed") is not False
        or payload.get("matrix_emitted") is not False
        or payload.get("symbolic_Kira_or_IBP_opened") is not False
        or len(outside) != 50
        or outside != sorted(outside)
        or len({tuple(row) for row in outside}) != 50
        or canonical_json_hash(outside) != OUTSIDE_50_SHA256
        or unique.get("common_outside_count") != 50
        or unique.get("common_outside_sha256") != OUTSIDE_50_SHA256
        or unique.get("Kira_inventory_expanded") is not False
        or unique.get("outside_terms_silently_deleted") is not False
    ):
        raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
            "ordered outside-50 blocker evidence changed"
        )

    diagnostic = _mapping(
        unique.get("outside_topology_diagnostic"), "outside topology diagnostic"
    )
    if (
        diagnostic.get("record_count") != 50
        or diagnostic.get("records_sha256") != OUTSIDE_DIAGNOSTIC_SHA256
        or diagnostic.get("topology_counts") != {"nonadjacent_bubble": 50}
        or diagnostic.get("numerator_rank_counts") != {"3": 50}
        or diagnostic.get("route_scaleless_count") != 0
        or diagnostic.get("ordinary_count") != 50
        or diagnostic.get("Kira_or_IBP_used") is not False
    ):
        raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
            "outside-50 topology evidence changed"
        )

    coverage = _sequence(payload.get("coverage_records"), "coverage records")
    if len(coverage) != 12:
        raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
            "twelve-ring coverage evidence changed"
        )
    for row in coverage:
        record = _mapping(row, "coverage record")
        if (
            record.get("observed_count") != 522
            or record.get("observed_sha256") != COMBINED_522_SHA256
            or record.get("frozen_count") != 472
            or record.get("frozen_sha256") != FROZEN_472_SHA256
            or record.get("outside_count") != 50
            or record.get("outside_sha256") != OUTSIDE_50_SHA256
            or record.get("outside_exponents") != outside
            or record.get("missing_count") != 0
            or record.get("coverage_complete") is not False
            or record.get("classification_performed") is not False
            or record.get("matrix_emitted") is not False
        ):
            raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
                "per-ring 522/50/0 evidence changed"
            )
    isomorphism = _mapping(
        payload.get("twelve_ring_support_isomorphism"), "ring isomorphism"
    )
    if (
        isomorphism.get("all_12_isomorphic") is not True
        or isomorphism.get("ring_count") != 12
        or isomorphism.get("common_observed_count") != 522
        or isomorphism.get("common_observed_sha256") != COMBINED_522_SHA256
        or isomorphism.get("common_outside_count") != 50
        or isomorphism.get("common_outside_sha256") != OUTSIDE_50_SHA256
        or isomorphism.get("common_missing_count") != 0
    ):
        raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
            "twelve-ring isomorphism commitment changed"
        )

    profiles = _mapping(payload.get("profile_validation"), "profile validation")
    holdouts = _sequence(profiles.get("fresh_holdouts"), "fresh holdouts")
    expected_holdouts = [
        ("fresh-prime-1000249-u3", "R_12354", 1_000_249, 3),
        ("fresh-prime-1000273-u7", "R_13524", 1_000_273, 7),
    ]
    if (
        profiles.get("construction_ring_count") != 12
        or profiles.get("construction_endpoint_count") != 24
        or profiles.get("fresh_holdout_count") != 2
        or profiles.get("projected_graph_identity_check_count") != 1_456
        or profiles.get("all_graph_and_ring_strict_minus_B6_equals_direct_delta")
        is not True
        or len(holdouts) != 2
    ):
        raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
            "graph identity/profile commitment changed"
        )
    compact_holdouts = []
    for raw, expected in zip(holdouts, expected_holdouts):
        row = _mapping(raw, "fresh holdout")
        boundary = _mapping(row.get("coverage_boundary"), "holdout boundary")
        if (
            (row.get("profile_id"), row.get("ring_id"), row.get("prime"), row.get("u"))
            != expected
            or boundary.get("observed_count") != 522
            or boundary.get("observed_sha256") != COMBINED_522_SHA256
            or boundary.get("outside_count") != 50
            or boundary.get("outside_sha256") != OUTSIDE_50_SHA256
            or boundary.get("missing_count") != 0
            or row.get("projected_graph_identity_check_count") != 56
            or row.get("strict_minus_B6_equals_direct_delta") is not True
            or row.get("fresh_prime_and_Dspin_holdout_passed") is not True
        ):
            raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
                "fresh-prime/Dspin commitment changed"
            )
        compact_holdouts.append(
            {
                "profile_id": row["profile_id"],
                "ring_id": row["ring_id"],
                "prime": row["prime"],
                "u": row["u"],
                "formal_D_spin": row["formal_D_spin"],
                "source_union_count": boundary["observed_count"],
                "source_union_sha256": boundary["observed_sha256"],
                "outside_count": boundary["outside_count"],
                "outside_sha256": boundary["outside_sha256"],
                "aggregate_map_sha256s": row["aggregate_map_sha256s"],
            }
        )

    controls = pilot._validated_negative_controls(profiles.get("negative_controls"))
    if profiles.get("all_negative_controls_failed_closed") is not True:
        raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
            "negative controls lost fail-closed commitment"
        )
    registration = _mapping(payload.get("registration_state"), "registration state")
    if (
        registration.get("pair_registration_complete") is not False
        or registration.get("global_LSZ_registration_complete") is not False
        or registration.get("formal_stage_blocked") is not True
    ):
        raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
            "pilot registration boundary changed"
        )
    return outside, {
        "coverage_records_sha256": payload["coverage_records_sha256"],
        "twelve_ring_support_isomorphism": dict(isomorphism),
        "construction_records_sha256": profiles["construction_records_sha256"],
        "fresh_holdouts": compact_holdouts,
        "fresh_holdouts_sha256": canonical_json_hash(compact_holdouts),
        "projected_graph_identity_check_count": 1_456,
        "all_graph_and_ring_identities_exact": True,
        "negative_controls": controls,
        "all_negative_controls_failed_closed": True,
    }


def _load_frozen_inventory(spec: Mapping[str, Any]) -> list[list[int]]:
    contract = spec["inventory_contract"]
    artifact = read_artifact(
        ROOT / contract["frozen_inventory_artifact_path"],
        expected_content_hash=FROZEN_DATA_SHA256,
    )
    point = next(
        row
        for row in artifact["payload"]["point_families"]
        if row["point_id"] == contract["frozen_point_id"]
    )
    rows = point["regular_source_exponent_union"]["union_exponents_a1_to_a5"]
    if len(rows) != 472 or canonical_json_hash(rows) != FROZEN_472_SHA256:
        raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
            "frozen 472 inventory changed"
        )
    return [[int(value) for value in row] for row in rows]


def _route_scaleless(row: Sequence[int]) -> bool:
    positive = tuple(index for index, value in enumerate(row) if value > 0)
    adjacent = {(0, 1), (1, 2), (2, 3), (3, 4), (0, 4)}
    return len(positive) <= 1 or (
        len(positive) == 2 and tuple(sorted(positive)) in adjacent
    )


def _extension_records(outside: Sequence[Sequence[int]]) -> list[dict[str, Any]]:
    records = []
    for ordinal, raw in enumerate(outside):
        row = [int(value) for value in raw]
        positive = [index + 1 for index, value in enumerate(row) if value > 0]
        numerator_rank = sum(-min(value, 0) for value in row)
        if len(positive) != 2 or numerator_rank != 3 or _route_scaleless(row):
            raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
                "extension target is not a rank-three nonadjacent bubble"
            )
        records.append(
            {
                "extension_ordinal": ordinal,
                "powers_a1_to_a5": row,
                "family_id": "pentagon_adjacent_5pt",
                "positive_denominator_indices_1_based": positive,
                "topology_class": "nonadjacent_bubble",
                "numerator_rank": numerator_rank,
                "route_scaleless": False,
            }
        )
    return records


def _compute_artifacts(
    spec: Mapping[str, Any], *, allow_draft: bool = False
) -> tuple[dict[str, Any], dict[str, Any]]:
    validate_stage_spec(spec, allow_draft=allow_draft)
    chain = _live_pilot_chain(spec)
    blocker = chain["blocker"]
    certificate = chain["certificate"]
    clean = chain["clean_replay"]
    if (
        verify_artifact(certificate) != PILOT_CERTIFICATE_SHA256
        or verify_artifact(clean) != PILOT_CLEAN_REPLAY_SHA256
        or certificate["payload"].get("matrix_or_blocker_sha256")
        != PILOT_BLOCKER_SHA256
        or clean["payload"].get("matrix_or_blocker_sha256")
        != PILOT_BLOCKER_SHA256
        or clean["payload"].get("certificate_sha256")
        != PILOT_CERTIFICATE_SHA256
        or clean["payload"].get("matrix_and_certificate_rebuilt_byte_identical")
        is not True
    ):
        raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
            "pilot blocker/certificate/clean lineage changed"
        )
    outside, evidence = _validate_live_blocker(blocker)
    frozen = _load_frozen_inventory(spec)
    combined = sorted({tuple(row) for row in frozen} | {tuple(row) for row in outside})
    if (
        len(combined) != 522
        or canonical_json_hash([list(row) for row in combined])
        != COMBINED_522_SHA256
        or set(map(tuple, frozen)) & set(map(tuple, outside))
    ):
        raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
            "472 plus 50 inventory union changed"
        )
    extension_bounds = derive_seed_bounds(outside)
    combined_bounds = derive_seed_bounds(combined)
    if extension_bounds != {"r": 2, "s": 3, "d": 0} or combined_bounds != {
        "r": 5,
        "s": 4,
        "d": 0,
    }:
        raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
            "522 successor seed bounds changed"
        )
    scaleless = sum(_route_scaleless(row) for row in combined)
    if scaleless != 296:
        raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
            "522 route classification changed"
        )
    records = _extension_records(outside)
    spec_hash = stage_spec_scientific_hash(spec)
    target_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": TARGET_STATUS,
        "source_pilot": {
            "blocker_sha256": PILOT_BLOCKER_SHA256,
            "certificate_sha256": PILOT_CERTIFICATE_SHA256,
            "clean_replay_sha256": PILOT_CLEAN_REPLAY_SHA256,
            "blocker_live_built_before_target": True,
            "blocker_live_clean_replayed_before_target": True,
            "disposable_pilot_CAS_deleted": chain["disposable_CAS_deleted"],
        },
        "base_inventory_commitment": {
            "artifact_sha256": FROZEN_DATA_SHA256,
            "ordered_exponent_count": 472,
            "ordered_exponents_sha256": FROZEN_472_SHA256,
            "artifact_modified_or_rewritten": False,
        },
        "ordered_50_row_extension_target": {
            "record_count": len(records),
            "exponents_sha256": OUTSIDE_50_SHA256,
            "records": records,
            "records_sha256": canonical_json_hash(records),
            "topology_counts": {"nonadjacent_bubble": 50},
            "numerator_rank_counts": {"3": 50},
            "route_scaleless_count": 0,
            "ordinary_count": 50,
            "derived_Kira_seed_bounds": extension_bounds,
        },
        "future_522_inventory_commitment": {
            "ordered_exponent_count": len(combined),
            "ordered_exponents_sha256": COMBINED_522_SHA256,
            "base_count": 472,
            "extension_count": 50,
            "base_intersection_extension_count": 0,
            "route_scaleless_count": scaleless,
            "ordinary_count": len(combined) - scaleless,
            "derived_Kira_seed_bounds": combined_bounds,
            "same_bounds_as_existing_472_raw_job": True,
            "combined_522_rows_embedded": False,
            "successor_must_join_frozen_472_with_this_ordered_50_target": True,
        },
        "live_evidence_commitments": evidence,
        "successor_boundary": dict(spec["successor_boundary"]),
        "claim_boundary": dict(spec["claim_boundary"]),
        "Kira_or_IBP_opened": False,
        "P0": False,
        "P1": False,
        "P2": False,
    }
    target = make_artifact(
        artifact_type=TARGET_TYPE,
        spec_hash=spec_hash,
        payload=target_payload,
        upstream_hashes=[
            FROZEN_DATA_SHA256,
            PILOT_BLOCKER_SHA256,
            PILOT_CERTIFICATE_SHA256,
            PILOT_CLEAN_REPLAY_SHA256,
        ],
    )
    ready_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": READY_STATUS,
        "target_type": TARGET_TYPE,
        "target_sha256": target["content_hash"],
        "ordered_extension_count": 50,
        "ordered_extension_exponents_sha256": OUTSIDE_50_SHA256,
        "future_inventory_count": 522,
        "future_inventory_exponents_sha256": COMBINED_522_SHA256,
        "pilot_blocker_sha256": PILOT_BLOCKER_SHA256,
        "pilot_certificate_sha256": PILOT_CERTIFICATE_SHA256,
        "pilot_clean_replay_sha256": PILOT_CLEAN_REPLAY_SHA256,
        "pilot_live_build_and_clean_replay_completed_before_READY": True,
        "only_522_inventory_extension_target_promoted": True,
        "source_matrix_promoted": False,
        "pair_registration_complete": False,
        "global_LSZ_registration_complete": False,
        "Kira_or_IBP_opened": False,
        "P0": False,
        "P1": False,
        "P2": False,
        "formal_CAS_written": False,
        "claim_boundary": dict(spec["claim_boundary"]),
    }
    ready = make_artifact(
        artifact_type=READY_TYPE,
        spec_hash=spec_hash,
        payload=ready_payload,
        upstream_hashes=[
            target["content_hash"],
            PILOT_BLOCKER_SHA256,
            PILOT_CERTIFICATE_SHA256,
            PILOT_CLEAN_REPLAY_SHA256,
        ],
    )
    registered = spec["registered_results"]
    if not allow_draft and (
        target["content_hash"] != registered["target_sha256"]
        or ready["content_hash"] != registered["ready_sha256"]
    ):
        raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
            "registered target/READY roots changed"
        )
    return target, ready


def _require_scratch_root(root: str | Path) -> Path:
    path = Path(root).resolve()
    if path != Path("/tmp") and Path("/tmp") not in path.parents:
        raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
            "inventory-blocker promotion scratch CAS must be under /tmp"
        )
    return path


def _cas_path(root: Path, artifact_type: str, digest: str) -> Path:
    return root / artifact_type / f"{digest}.json"


def _pretty_bytes(artifact: Mapping[str, Any]) -> bytes:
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


class CreateOnceCAS:
    def __init__(self, root: str | Path, *, scratch_only: bool) -> None:
        self.root = _require_scratch_root(root) if scratch_only else Path(root).resolve()

    def path(self, artifact_type: str, digest: str) -> Path:
        return _cas_path(self.root, artifact_type, digest)

    def read(self, artifact_type: str, digest: str) -> dict[str, Any]:
        artifact = read_artifact(
            self.path(artifact_type, digest), expected_content_hash=digest
        )
        if set(artifact) != STRICT_ENVELOPE_KEYS or artifact["artifact_type"] != artifact_type:
            raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
                "CAS envelope changed"
            )
        return artifact

    def store(self, artifact: Mapping[str, Any]) -> Path:
        digest = verify_artifact(artifact)
        path = self.path(str(artifact["artifact_type"]), digest)
        expected = _pretty_bytes(artifact)
        if path.exists():
            if path.read_bytes() != expected:
                raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
                    "create-once CAS object differs"
                )
            return path
        path.parent.mkdir(parents=True, exist_ok=True)
        write_artifact(path, artifact)
        if path.read_bytes() != expected:
            raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
                "CAS serialization changed"
            )
        return path


def discover_no_store(
    *, spec_path: str | Path = DEFAULT_SPEC_PATH, allow_draft: bool = False
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    with tempfile.TemporaryDirectory(
        prefix="phase4-inventory-promotion-no-store-", dir="/tmp"
    ) as temporary:
        temporary_path = Path(temporary)
        target, ready = _compute_artifacts(spec, allow_draft=allow_draft)
        persistent = sum(1 for path in temporary_path.rglob("*") if path.is_file())
        if persistent:
            raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
                "no-store discovery wrote a promotion artifact"
            )
    if temporary_path.exists():
        raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
            "no-store directory survived"
        )
    return {
        "status": READY_STATUS,
        "spec_sha256": stage_spec_scientific_hash(spec),
        "target_sha256": target["content_hash"],
        "ready_sha256": ready["content_hash"],
        "artifact_root": str(temporary_path),
        "persistent_artifact_count": 0,
        "scratch_deleted_after_discovery": True,
        "pilot_blocker_live_built_and_clean_replayed": True,
        "formal_CAS_written": False,
    }


def build_scratch(
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    artifact_root: str | Path = DEFAULT_SCRATCH_ROOT,
    allow_draft: bool = False,
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    target, ready = _compute_artifacts(spec, allow_draft=allow_draft)
    cas = CreateOnceCAS(artifact_root, scratch_only=True)
    cas.store(target)
    cas.store(ready)
    return {
        "status": READY_STATUS,
        "spec_sha256": stage_spec_scientific_hash(spec),
        "target_sha256": target["content_hash"],
        "ready_sha256": ready["content_hash"],
        "artifact_root": str(cas.root),
        "pilot_blocker_live_built_and_clean_replayed": True,
        "formal_CAS_written": False,
    }


def _clean_artifact(
    spec: Mapping[str, Any], target: Mapping[str, Any], ready: Mapping[str, Any]
) -> dict[str, Any]:
    payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": CLEAN_STATUS,
        "target_sha256": target["content_hash"],
        "ready_sha256": ready["content_hash"],
        "target_and_READY_rebuilt_byte_identical": True,
        "pilot_blocker_build_and_clean_replay_rerun_live": True,
        "pilot_blocker_sha256": PILOT_BLOCKER_SHA256,
        "pilot_certificate_sha256": PILOT_CERTIFICATE_SHA256,
        "pilot_clean_replay_sha256": PILOT_CLEAN_REPLAY_SHA256,
        "ordered_extension_count": 50,
        "future_inventory_count": 522,
        "Kira_or_IBP_opened": False,
        "P0": False,
        "P1": False,
        "P2": False,
        "formal_CAS_written": False,
    }
    return make_artifact(
        artifact_type=CLEAN_REPLAY_TYPE,
        spec_hash=stage_spec_scientific_hash(spec),
        payload=payload,
        upstream_hashes=[
            target["content_hash"],
            ready["content_hash"],
            PILOT_BLOCKER_SHA256,
            PILOT_CERTIFICATE_SHA256,
            PILOT_CLEAN_REPLAY_SHA256,
        ],
    )


def replay_scratch(
    ready_sha256: str,
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    artifact_root: str | Path = DEFAULT_SCRATCH_ROOT,
    allow_draft: bool = False,
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    validate_stage_spec(spec, allow_draft=allow_draft)
    cas = CreateOnceCAS(artifact_root, scratch_only=True)
    stored_ready = cas.read(READY_TYPE, ready_sha256)
    target_sha256 = stored_ready["payload"].get("target_sha256")
    if not isinstance(target_sha256, str):
        raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
            "stored READY lost target root"
        )
    stored_target = cas.read(TARGET_TYPE, target_sha256)
    target, ready = _compute_artifacts(spec, allow_draft=allow_draft)
    if (
        canonical_json_bytes(stored_target) != canonical_json_bytes(target)
        or canonical_json_bytes(stored_ready) != canonical_json_bytes(ready)
        or ready["content_hash"] != ready_sha256
    ):
        raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
            "promotion clean replay differs from stored READY"
        )
    clean = _clean_artifact(spec, target, ready)
    registered = spec["registered_results"]["clean_replay_sha256"]
    if not allow_draft and clean["content_hash"] != registered:
        raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
            "registered promotion clean-replay root changed"
        )
    cas.store(clean)
    return {
        "status": CLEAN_STATUS,
        "target_sha256": target["content_hash"],
        "ready_sha256": ready["content_hash"],
        "clean_replay_sha256": clean["content_hash"],
        "artifact_root": str(cas.root),
        "pilot_blocker_live_built_and_clean_replayed": True,
        "formal_CAS_written": False,
    }


def promote_formal_create_once(
    ready_sha256: str,
    clean_replay_sha256: str,
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    scratch_root: str | Path = DEFAULT_SCRATCH_ROOT,
    formal_root: str | Path = DEFAULT_FORMAL_ROOT,
    authorize: bool = False,
) -> dict[str, Any]:
    if not authorize:
        raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
            "formal create-once promotion requires explicit authorization"
        )
    spec = load_stage_spec(spec_path)
    validate_stage_spec(spec)
    expected_formal = (ROOT / spec["formal_CAS"]["formal_artifact_root"]).resolve()
    actual_formal = Path(formal_root).resolve()
    if actual_formal != expected_formal or actual_formal == PILOT_FORMAL_ROOT.resolve():
        raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
            "formal promotion root changed or aliases pilot root"
        )
    replayed = replay_scratch(
        ready_sha256,
        spec_path=spec_path,
        artifact_root=scratch_root,
    )
    if replayed["clean_replay_sha256"] != clean_replay_sha256:
        raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
            "authorized clean replay hash differs"
        )
    scratch = CreateOnceCAS(scratch_root, scratch_only=True)
    ready = scratch.read(READY_TYPE, ready_sha256)
    target = scratch.read(TARGET_TYPE, ready["payload"]["target_sha256"])
    clean = scratch.read(CLEAN_REPLAY_TYPE, clean_replay_sha256)
    registered = spec["registered_results"]
    if (
        target["content_hash"] != registered["target_sha256"]
        or ready["content_hash"] != registered["ready_sha256"]
        or clean["content_hash"] != registered["clean_replay_sha256"]
    ):
        raise Phase4DeltaGraphSourceInventoryBlockerPromotionError(
            "authorized objects differ from registered roots"
        )
    formal = CreateOnceCAS(actual_formal, scratch_only=False)
    formal.store(target)
    formal.store(ready)
    formal.store(clean)
    return {
        "status": READY_STATUS,
        "target_sha256": target["content_hash"],
        "ready_sha256": ready["content_hash"],
        "clean_replay_sha256": clean["content_hash"],
        "formal_artifact_root": str(actual_formal),
        "formal_CAS_written": True,
        "create_once": True,
    }


__all__ = [
    "CLEAN_REPLAY_TYPE",
    "CLEAN_STATUS",
    "DEFAULT_FORMAL_ROOT",
    "DEFAULT_SCRATCH_ROOT",
    "DEFAULT_SPEC_PATH",
    "Phase4DeltaGraphSourceInventoryBlockerPromotionError",
    "READY_STATUS",
    "READY_TYPE",
    "TARGET_STATUS",
    "TARGET_TYPE",
    "build_scratch",
    "derive_seed_bounds",
    "discover_no_store",
    "load_stage_spec",
    "promote_formal_create_once",
    "replay_scratch",
    "stage_spec_scientific_hash",
    "validate_stage_spec",
]
