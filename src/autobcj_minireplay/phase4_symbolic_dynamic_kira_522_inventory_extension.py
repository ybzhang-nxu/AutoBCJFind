"""Scratch-only symbolic Kira reduction of the promoted 522-source inventory.

The formal three-object inventory promotion is verified before importing any
Kira-facing module.  A fresh symbolic profile and an independent fresh-GF
profile then reduce the exact ordered union of the frozen 472 rows and the
promoted ordered 50-row extension.  The old same-472 table remains immutable
and is used only as a canonical-object overlap oracle.
"""

from __future__ import annotations

from collections import Counter
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from hashlib import sha256
import importlib
import json
from multiprocessing import get_context
from pathlib import Path
import shutil
import tempfile
from typing import Any, Mapping, Sequence

import yaml

from .artifact_dag import (
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    read_artifact,
    verify_artifact,
    write_artifact,
)


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = (
    ROOT / "specs/phase4_symbolic_dynamic_kira_522_inventory_extension_5pt.yaml"
)
DEFAULT_SCRATCH_ROOT = Path(
    "artifacts/phase4-symbolic-dynamic-kira-522-inventory-extension-cas"
)
FORMAL_PROMOTION_ROOT = (
    ROOT / "artifacts/phase4-delta-graph-source-inventory-blocker-promotion"
)
FORBIDDEN_FORMAL_ROOT = (
    ROOT / "artifacts/phase4-symbolic-dynamic-kira-522-inventory-extension"
)

STAGE_ID = "5pt-phase4-symbolic-dynamic-kira-522-inventory-extension-v1"
STATUS = "PHASE4_SYMBOLIC_DYNAMIC_KIRA_522_EXTENSION_TABLE_VERIFIED"
CLEAN_STATUS = "PHASE4_SYMBOLIC_DYNAMIC_KIRA_522_EXTENSION_CLEAN_REPLAY"

RAW_TYPE = "Phase4SymbolicDynamicKira522RawEvidence"
TABLE_TYPE = "Phase4SymbolicDynamicKira522ReductionTable"
CERTIFICATE_TYPE = "Phase4SymbolicDynamicKira522Certificate"
CLEAN_REPLAY_TYPE = "Phase4SymbolicDynamicKira522CleanReplay"

PROMOTION_SPEC_SHA256 = (
    "c7eabaf425bd0623538660b59e68e9f3332a48e29d88d8039fc727a8861775e0"
)
PROMOTION_TARGET_SHA256 = (
    "63be3e29068fd579dd76d5a70db63f67fa432aa367aa372435334859ea5f8046"
)
PROMOTION_READY_SHA256 = (
    "0251a9e9310fe62b987bc25a6230350f8c3671092d729ec06a7662fba6313bbf"
)
PROMOTION_CLEAN_SHA256 = (
    "54216afca5f7791bedaf5f573934397c04816f8a4f549de3fead8d33be479cae"
)
PROMOTION_TARGET_TYPE = "Phase4DeltaGraphSourceInventoryExtensionTarget"
PROMOTION_READY_TYPE = "Phase4DeltaGraphSourceInventoryBlockerPromotionReady"
PROMOTION_CLEAN_TYPE = "Phase4DeltaGraphSourceInventoryBlockerPromotionCleanReplay"

FROZEN_472_SHA256 = (
    "dcb8c1107b66b06cf4c22d822d4c86fa231d3cbce9ee62366696f3975cbf7111"
)
OUTSIDE_50_SHA256 = (
    "363e4adf2210fb55822b9fd8c3e4d249e50bb0a52db3a049004f41ecd27671c1"
)
COMBINED_522_SHA256 = (
    "de8bb8abb19fde775973be5e1ff1885443d71f40569705a4362055506f4e379a"
)

OLD_TABLE_PATH = (
    ROOT / "artifacts/symbolic-dynamic-kira/certificates/SymbolicDynamicKiraReductionTable.json"
)
OLD_CERTIFICATE_PATH = (
    ROOT / "artifacts/symbolic-dynamic-kira/certificates/SymbolicDynamicKiraReductionCertificate.json"
)
OLD_SPEC_PATH = ROOT / "specs/symbolic_dynamic_kira_reduction_5pt.yaml"
OLD_MODULE_PATH = ROOT / "src/autobcj_minireplay/symbolic_dynamic_kira_reduction.py"
OLD_TABLE_RAW_SHA256 = (
    "4ee7659b5b4934b8a71e7d3e9a833c5f9bca1ec69661c2c767501dd215a87ec5"
)
OLD_TABLE_CONTENT_SHA256 = (
    "5b7ce38dd7cafceb6f1d96605ccca0b7509019dcb87239f65fb56d5e3b628951"
)
OLD_ROW_TABLE_SHA256 = (
    "be9e5db55dcce3b667fa3a7c4f4c0843e7d4e998a440c8822566b1fc037252bd"
)
OLD_CERTIFICATE_RAW_SHA256 = (
    "ed69ddb07ec120da54c98837638f47d4d8b20d045985ec6365ec71f7ed6d3660"
)
OLD_CERTIFICATE_CONTENT_SHA256 = (
    "b0e1da15e52cf19e58ca0c2415ad2b10745b0cc6947bb8b8b7ac1e02637a4c1c"
)
OLD_SPEC_RAW_SHA256 = (
    "b1b2374d54f98acc6a68802b710dd1328c1146f1ffe388c73ae66388c661596e"
)
OLD_MODULE_SHA256 = (
    "d58eb246618a69c36dc91dec95910dfa2db1bd94f694005d408d4ab20efd7015"
)

STRICT_ENVELOPE_KEYS = {
    "schema_version",
    "artifact_type",
    "spec_hash",
    "payload",
    "upstream_hashes",
    "content_hash",
}

NEW_50_BUBBLE_CHANNELS = {
    (1, 3): "s12",
    (1, 4): "s45",
    (2, 4): "s23",
    (2, 5): "s51",
    (3, 5): "s34",
}
FRESH_POINT_BLOCKER_STATUS = (
    "PHASE4_SYMBOLIC_DYNAMIC_KIRA_522_FRESH_POINT_INPUT_DENOMINATOR_BLOCKER"
)


class Phase4SymbolicDynamicKira522Error(RuntimeError):
    """Raised for promotion, raw Kira, canonical overlap, or replay drift."""


class FreshPointInputDenominatorBlocker(Phase4SymbolicDynamicKira522Error):
    """Fail-closed evidence for a frozen first-attempt point before raw output."""

    def __init__(self, evidence: Mapping[str, Any]) -> None:
        self.evidence = json.loads(canonical_json_bytes(dict(evidence)).decode("utf-8"))
        super().__init__(
            f"{FRESH_POINT_BLOCKER_STATUS}: "
            + canonical_json_bytes(self.evidence).decode("utf-8")
        )


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise Phase4SymbolicDynamicKira522Error(f"{label} must be an object")
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise Phase4SymbolicDynamicKira522Error(f"{label} must be an array")
    return value


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise Phase4SymbolicDynamicKira522Error(
            f"{label} schema changed: missing={missing}, extra={extra}"
        )


def _sha256_file(path: Path) -> str:
    digest = sha256()
    try:
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1 << 20), b""):
                digest.update(block)
    except OSError as exc:
        raise Phase4SymbolicDynamicKira522Error(f"cannot hash {path}: {exc}") from exc
    return digest.hexdigest()


def _file_record(path: Path) -> dict[str, Any]:
    stat = path.stat()
    return {
        "path": path.relative_to(ROOT).as_posix(),
        "sha256": _sha256_file(path),
        "size_bytes": stat.st_size,
        "mtime_ns": stat.st_mtime_ns,
    }


def _scientific_spec_view(spec: Mapping[str, Any]) -> dict[str, Any]:
    result = json.loads(canonical_json_bytes(dict(spec)).decode("utf-8"))
    for key in ("implementation", "execution", "formal_CAS", "registered_results"):
        result.pop(key, None)
    return result


def stage_spec_scientific_hash(spec: Mapping[str, Any]) -> str:
    return canonical_json_hash(_scientific_spec_view(spec))


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    try:
        parsed = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise Phase4SymbolicDynamicKira522Error(f"cannot load StageSpec: {exc}") from exc
    if not isinstance(parsed, Mapping):
        raise Phase4SymbolicDynamicKira522Error("StageSpec must be an object")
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
            "formal_inventory_promotion",
            "old_same_472_oracle",
            "inventory_contract",
            "kira_profiles",
            "exact_audits",
            "claim_boundary",
            "implementation",
            "execution",
            "formal_CAS",
            "registered_results",
        },
        "522 symbolic-Kira StageSpec",
    )
    if (
        spec.get("schema_version") != 1
        or spec.get("stage_id") != STAGE_ID
        or spec.get("scope")
        != "symbolic_sameD_shifted_reduction_of_formal_472_plus_50_inventory_only"
    ):
        raise Phase4SymbolicDynamicKira522Error("StageSpec identity changed")
    promotion = spec["formal_inventory_promotion"]
    if promotion != {
        "formal_root": "artifacts/phase4-delta-graph-source-inventory-blocker-promotion",
        "target_type": PROMOTION_TARGET_TYPE,
        "target_sha256": PROMOTION_TARGET_SHA256,
        "ready_type": PROMOTION_READY_TYPE,
        "ready_sha256": PROMOTION_READY_SHA256,
        "clean_replay_type": PROMOTION_CLEAN_TYPE,
        "clean_replay_sha256": PROMOTION_CLEAN_SHA256,
        "spec_scientific_sha256": PROMOTION_SPEC_SHA256,
        "all_three_must_be_verified_before_any_Kira_import": True,
    }:
        raise Phase4SymbolicDynamicKira522Error("formal promotion contract changed")
    old = spec["old_same_472_oracle"]
    if old != {
        "table_path": "artifacts/symbolic-dynamic-kira/certificates/SymbolicDynamicKiraReductionTable.json",
        "table_raw_sha256": OLD_TABLE_RAW_SHA256,
        "table_content_sha256": OLD_TABLE_CONTENT_SHA256,
        "certificate_path": "artifacts/symbolic-dynamic-kira/certificates/SymbolicDynamicKiraReductionCertificate.json",
        "certificate_raw_sha256": OLD_CERTIFICATE_RAW_SHA256,
        "certificate_content_sha256": OLD_CERTIFICATE_CONTENT_SHA256,
        "spec_path": "specs/symbolic_dynamic_kira_reduction_5pt.yaml",
        "spec_raw_sha256": OLD_SPEC_RAW_SHA256,
        "module_path": "src/autobcj_minireplay/symbolic_dynamic_kira_reduction.py",
        "module_sha256": OLD_MODULE_SHA256,
        "old_same_472_API_and_artifacts_are_immutable": True,
        "old_same_472_API_cannot_substitute_for_522_table": True,
    }:
        raise Phase4SymbolicDynamicKira522Error("old 472 oracle contract changed")
    for path_key, hash_key in (
        ("table_path", "table_raw_sha256"),
        ("certificate_path", "certificate_raw_sha256"),
        ("spec_path", "spec_raw_sha256"),
        ("module_path", "module_sha256"),
    ):
        if _sha256_file(ROOT / old[path_key]) != old[hash_key]:
            raise Phase4SymbolicDynamicKira522Error(f"old 472 pin changed: {path_key}")
    inventory = spec["inventory_contract"]
    if inventory != {
        "frozen_count": 472,
        "frozen_exponents_sha256": FROZEN_472_SHA256,
        "extension_count": 50,
        "extension_exponents_sha256": OUTSIDE_50_SHA256,
        "combined_count": 522,
        "combined_exponents_sha256": COMBINED_522_SHA256,
        "combined_scaleless_count": 296,
        "combined_ordinary_count": 226,
        "derived_bounds": {"r": 5, "s": 4, "d": 0},
    }:
        raise Phase4SymbolicDynamicKira522Error("inventory contract changed")
    profiles = spec["kira_profiles"]
    if profiles != {
        "backend": "Kira",
        "version": "3.1",
        "workers_per_profile": 32,
        "profiles_run_in_parallel": True,
        "family_id": "pentagon_adjacent_5pt",
        "integral_ordering": 1,
        "symbolic_set_values": {},
        "fresh_GF": {
            "prime": 1_000_249,
            "seed": 61_001,
            "max_attempts": 1,
            "expected_attempt": 1,
            "point_id": "seed-61001-sheet-positive",
            "square_root_two": 33_575,
            "imaginary_unit": 3_606,
            "point_payload_sha256": "41a4840be6bbcf65769d3e6fe769cf3fc27ec40ef8dc154a54b4ac45bb757dfb",
            "kinematic_audit_sha256": "57cb0c0fe09c7aa6373b3490d2db1d9aa842a379337767e19eba1573adef0269",
            "adjacent_invariants": {
                "s12": 301_559,
                "s23": 798_152,
                "s34": 349_350,
                "s45": 716_257,
                "s51": 370_439,
            },
            "new_50_bubble_channel_map": {
                "1,3": "s12",
                "1,4": "s45",
                "2,4": "s23",
                "2,5": "s51",
                "3,5": "s34",
            },
            "bad_point_policy": {
                "attempt_one_only": True,
                "on_any_new_50_denominator_zero": "BLOCK_STAGE_BEFORE_RAW_OUTPUT",
                "same_version_retry_or_replacement_forbidden": True,
                "superseding_selection_requires_new_StageSpec_and_version": True,
                "retain_bad_point_evidence": True,
            },
        },
        "expected_actual": {
            "master_count": 11,
            "rule_count": 511,
            "explicit_zero_rule_count": 296,
            "coverage_count": 522,
            "unreduced_integrals": 0,
        },
    }:
        raise Phase4SymbolicDynamicKira522Error("Kira profile contract changed")
    audits = spec["exact_audits"]
    if audits != {
        "overlap_472_same_D_components": 5_192,
        "overlap_472_shifted_components": 5_192,
        "new_50_rows_independently_reduced": True,
        "all_522_same_D_to_shifted_components": 5_742,
        "fresh_GF_same_D_components": 5_742,
        "fresh_GF_shifted_components": 5_742,
        "all_residuals_zero": True,
        "pre_raw_new_50_denominator_checks": 50,
        "pre_raw_unique_new_50_channel_checks": 5,
        "bad_point_stops_before_raw_output": True,
        "same_version_point_replacement_forbidden": True,
        "superseding_point_requires_new_StageSpec_and_version": True,
        "bad_point_evidence_retained": True,
        "old_table_source_bytes_and_mtimes_unchanged": True,
    }:
        raise Phase4SymbolicDynamicKira522Error("exact-audit contract changed")
    claim = spec["claim_boundary"]
    expected_claim = {
        "status": STATUS,
        "only_522_inventory_extension_reduction_table": True,
        "old_same_472_table_or_API_modified": False,
        "P0": False,
        "P1": False,
        "P2": False,
        "integration_complete": False,
        "amplitude_complete": False,
        "scientific_full_numerator_certificate": False,
    }
    if claim != expected_claim:
        raise Phase4SymbolicDynamicKira522Error("claim boundary changed")

    implementation = spec["implementation"]
    for prefix in ("module", "cli", "test", "artifact_dag"):
        expected = implementation[f"{prefix}_sha256"]
        if expected == "DRAFT":
            if not allow_draft:
                raise Phase4SymbolicDynamicKira522Error(f"{prefix} pin is DRAFT")
        elif _sha256_file(ROOT / implementation[f"{prefix}_path"]) != expected:
            raise Phase4SymbolicDynamicKira522Error(f"{prefix} source pin changed")
    if spec["execution"] != {
        "scratch_only_under_tmp": True,
        "no_store_discovery_required": True,
        "fresh_process_replay_required": True,
        "raw_profile_parallel_workers_total": 64,
    }:
        raise Phase4SymbolicDynamicKira522Error("execution contract changed")
    if spec["formal_CAS"] != {
        "authorized_to_write": False,
        "formal_artifact_root": "artifacts/phase4-symbolic-dynamic-kira-522-inventory-extension",
    }:
        raise Phase4SymbolicDynamicKira522Error("formal CAS contract changed")
    registered = spec["registered_results"]
    if set(registered) != {
        "raw_sha256",
        "table_sha256",
        "certificate_sha256",
        "clean_replay_sha256",
    }:
        raise Phase4SymbolicDynamicKira522Error("registered-result schema changed")
    if not allow_draft and any(value == "DRAFT" for value in registered.values()):
        raise Phase4SymbolicDynamicKira522Error("registered results remain DRAFT")


def _formal_path(artifact_type: str, digest: str) -> Path:
    return FORMAL_PROMOTION_ROOT / artifact_type / f"{digest}.json"


def _assert_forbidden_formal_CAS_absent() -> None:
    if FORBIDDEN_FORMAL_ROOT.exists():
        raise Phase4SymbolicDynamicKira522Error(
            "unauthorized formal 522 Kira artifact root exists"
        )


def _load_formal_promotion(spec: Mapping[str, Any]) -> dict[str, Any]:
    """Validate all formal inputs before the first Kira-facing import."""

    expected = [
        (PROMOTION_TARGET_TYPE, PROMOTION_TARGET_SHA256),
        (PROMOTION_READY_TYPE, PROMOTION_READY_SHA256),
        (PROMOTION_CLEAN_TYPE, PROMOTION_CLEAN_SHA256),
    ]
    paths = [_formal_path(kind, digest) for kind, digest in expected]
    if sum(1 for path in FORMAL_PROMOTION_ROOT.rglob("*") if path.is_file()) != 3:
        raise Phase4SymbolicDynamicKira522Error("formal promotion root is not exactly three objects")
    artifacts = [
        read_artifact(path, expected_content_hash=digest)
        for path, (_kind, digest) in zip(paths, expected)
    ]
    target, ready, clean = artifacts
    if any(artifact["spec_hash"] != PROMOTION_SPEC_SHA256 for artifact in artifacts):
        raise Phase4SymbolicDynamicKira522Error("formal promotion spec binding changed")
    if [artifact["artifact_type"] for artifact in artifacts] != [row[0] for row in expected]:
        raise Phase4SymbolicDynamicKira522Error("formal promotion artifact types changed")
    mtimes = [path.stat().st_mtime_ns for path in paths]
    if not mtimes[0] < mtimes[1] < mtimes[2]:
        raise Phase4SymbolicDynamicKira522Error("formal promotion mtime order changed")
    target_payload = target["payload"]
    extension = target_payload["ordered_50_row_extension_target"]
    records = extension["records"]
    exponents = [record["powers_a1_to_a5"] for record in records]
    if (
        extension["record_count"] != 50
        or len(records) != 50
        or [record["extension_ordinal"] for record in records] != list(range(50))
        or canonical_json_hash(exponents) != OUTSIDE_50_SHA256
        or any(record["topology_class"] != "nonadjacent_bubble" for record in records)
        or any(record["numerator_rank"] != 3 for record in records)
        or any(record["route_scaleless"] is not False for record in records)
        or target_payload["base_inventory_commitment"]["ordered_exponents_sha256"]
        != FROZEN_472_SHA256
        or target_payload["future_522_inventory_commitment"]["ordered_exponents_sha256"]
        != COMBINED_522_SHA256
        or target_payload["future_522_inventory_commitment"]["derived_Kira_seed_bounds"]
        != {"r": 5, "s": 4, "d": 0}
        or ready["payload"]["target_sha256"] != PROMOTION_TARGET_SHA256
        or clean["payload"]["target_sha256"] != PROMOTION_TARGET_SHA256
        or clean["payload"]["ready_sha256"] != PROMOTION_READY_SHA256
    ):
        raise Phase4SymbolicDynamicKira522Error("formal ordered-50 target changed")
    return {
        "target": target,
        "ready": ready,
        "clean": clean,
        "extension_records": records,
        "extension_exponents": exponents,
        "mtime_ns": mtimes,
        "verified_before_Kira_import": True,
    }


def _load_kira_modules() -> dict[str, Any]:
    return {
        "numeric": importlib.import_module("autobcj_minireplay.dynamic_kira_reduction"),
        "symbolic": importlib.import_module("autobcj_minireplay.symbolic_dynamic_kira_reduction"),
        "helicity": importlib.import_module("autobcj_minireplay.helicity_kinematics"),
    }


def _old_file_records() -> list[dict[str, Any]]:
    return [
        _file_record(path)
        for path in (OLD_TABLE_PATH, OLD_CERTIFICATE_PATH, OLD_SPEC_PATH, OLD_MODULE_PATH)
    ]


def _fresh_point_evidence(spec: Mapping[str, Any], helicity: Any) -> tuple[Any, dict[str, Any]]:
    profile = spec["kira_profiles"]["fresh_GF"]
    try:
        point = helicity.generate_spinor_point(
            prime=profile["prime"],
            square_root_two=profile["square_root_two"],
            imaginary_unit=profile["imaginary_unit"],
            seed=profile["seed"],
            max_attempts=profile["max_attempts"],
        )
    except Exception as exc:
        raise FreshPointInputDenominatorBlocker(
            {
                "schema_version": 1,
                "stage_id": STAGE_ID,
                "status": FRESH_POINT_BLOCKER_STATUS,
                "failure": "frozen_attempt_one_point_generation_failed",
                "prime": profile["prime"],
                "seed": profile["seed"],
                "max_attempts": 1,
                "raw_Kira_started": False,
                "same_version_retry_or_replacement_forbidden": True,
                "superseding_selection_requires_new_StageSpec_and_version": True,
                "bad_point_evidence_retained": True,
                "exception_type": type(exc).__name__,
            }
        ) from exc
    audit = helicity._kinematic_audit(point)
    invariants = {
        name: helicity.mandelstam(point, left, right)
        for name, (left, right) in zip(
            ("s12", "s23", "s34", "s45", "s51"),
            ((0, 1), (1, 2), (2, 3), (3, 4), (0, 4)),
        )
    }
    if (
        point.point_id != profile["point_id"]
        or point.attempt != 1
        or canonical_json_hash(point.as_payload()) != profile["point_payload_sha256"]
        or canonical_json_hash(audit) != profile["kinematic_audit_sha256"]
        or invariants != profile["adjacent_invariants"]
        or audit["passed"] is not True
        or any(not value for value in audit["explicit_tree_internal_denominators"])
    ):
        raise Phase4SymbolicDynamicKira522Error("fresh no-retry point changed")
    return point, {
        "point_id": point.point_id,
        "prime": point.prime,
        "seed": point.seed,
        "max_attempts": 1,
        "selected_attempt": point.attempt,
        "no_retry_used": True,
        "point_payload_sha256": profile["point_payload_sha256"],
        "kinematic_audit_sha256": profile["kinematic_audit_sha256"],
        "adjacent_invariants": invariants,
        "adjacent_invariants_nonzero": True,
        "explicit_tree_internal_denominators_nonzero": True,
    }


def _inventory(
    promotion: Mapping[str, Any], old_table: Mapping[str, Any]
) -> tuple[list[dict[str, Any]], set[tuple[int, ...]], set[tuple[int, ...]]]:
    old_rows = old_table["payload"]["rows"]
    if len(old_rows) != 472:
        raise Phase4SymbolicDynamicKira522Error("old table lost 472 rows")
    old_by_indices = {tuple(row["indices"]): row for row in old_rows}
    old_set = set(old_by_indices)
    extension_set = {tuple(row) for row in promotion["extension_exponents"]}
    combined = sorted(old_set | extension_set)
    if (
        len(old_set) != 472
        or len(extension_set) != 50
        or old_set & extension_set
        or len(combined) != 522
        or canonical_json_hash([list(row) for row in sorted(old_set)]) != FROZEN_472_SHA256
        or canonical_json_hash([list(row) for row in combined]) != COMBINED_522_SHA256
    ):
        raise Phase4SymbolicDynamicKira522Error("ordered 472 union 50 changed")
    sources = []
    for ordinal, indices in enumerate(combined):
        if indices in old_by_indices:
            row = old_by_indices[indices]
            topology = row["topology"]
            scaleless = bool(row["symbolic_zero"])
        else:
            topology = "nonadjacent_bubble"
            scaleless = False
        sources.append(
            {
                "source_ordinal": ordinal,
                "indices": list(indices),
                "bridge_coefficient_mod_prime": 0,
                "topology": topology,
                "scaleless": scaleless,
            }
        )
    if sum(source["scaleless"] for source in sources) != 296:
        raise Phase4SymbolicDynamicKira522Error("522 scaleless partition changed")
    return sources, old_set, extension_set


def _pre_run_denominator_audit(
    same_rows: Mapping[tuple[int, ...], Mapping[str, Any]],
    shifted_rows: Mapping[tuple[int, ...], Mapping[str, Any]],
    *,
    extension_records: Sequence[Mapping[str, Any]],
    prime: int,
    invariants: Mapping[str, int],
    old_denominators_prevalidated: bool = False,
) -> dict[str, Any]:
    if prime < 2 or any(prime % divisor == 0 for divisor in range(2, int(prime**0.5) + 1)):
        raise FreshPointInputDenominatorBlocker(
            {
                "schema_version": 1,
                "stage_id": STAGE_ID,
                "status": FRESH_POINT_BLOCKER_STATUS,
                "failure": "frozen_finite_field_modulus_is_not_prime",
                "prime": prime,
                "raw_Kira_started": False,
                "same_version_retry_or_replacement_forbidden": True,
                "superseding_selection_requires_new_StageSpec_and_version": True,
                "bad_point_evidence_retained": True,
            }
        )

    channel_rows = []
    zero_rows = []
    for record in extension_records:
        pair = tuple(record["positive_denominator_indices_1_based"])
        channel = NEW_50_BUBBLE_CHANNELS.get(pair)
        if channel is None:
            raise Phase4SymbolicDynamicKira522Error(
                f"new-50 nonadjacent bubble channel changed: {pair}"
            )
        value = int(invariants[channel]) % prime
        row = {
            "extension_ordinal": record["extension_ordinal"],
            "powers_a1_to_a5": list(record["powers_a1_to_a5"]),
            "positive_denominator_indices_1_based": list(pair),
            "bubble_channel": channel,
            "channel_value_mod_prime": value,
            "nonzero": value != 0,
        }
        channel_rows.append(row)
        if value == 0:
            zero_rows.append(row)
    if len(channel_rows) != 50:
        raise Phase4SymbolicDynamicKira522Error(
            "pre-raw new-50 denominator audit lost source rows"
        )
    channel_counts = Counter(row["bubble_channel"] for row in channel_rows)
    if channel_counts != Counter({name: 10 for name in NEW_50_BUBBLE_CHANNELS.values()}):
        raise Phase4SymbolicDynamicKira522Error(
            "pre-raw new-50 bubble-channel multiplicities changed"
        )
    if zero_rows:
        raise FreshPointInputDenominatorBlocker(
            {
                "schema_version": 1,
                "stage_id": STAGE_ID,
                "status": FRESH_POINT_BLOCKER_STATUS,
                "failure": "one_or_more_new_50_input_bubble_denominators_are_zero",
                "prime": prime,
                "new_50_denominator_check_count": len(channel_rows),
                "zero_denominator_rows": zero_rows,
                "raw_Kira_started": False,
                "same_version_retry_or_replacement_forbidden": True,
                "superseding_selection_requires_new_StageSpec_and_version": True,
                "bad_point_evidence_retained": True,
            }
        )

    old_count = sum(
        len(row) for table in (same_rows, shifted_rows) for row in table.values()
    )
    if not old_denominators_prevalidated:
        completed = 0
        try:
            for table in (same_rows, shifted_rows):
                for row in table.values():
                    for coefficient in row.values():
                        coefficient.specialize(prime=prime, invariants=invariants)
                        completed += 1
        except Exception as exc:
            raise FreshPointInputDenominatorBlocker(
                {
                    "schema_version": 1,
                    "stage_id": STAGE_ID,
                    "status": FRESH_POINT_BLOCKER_STATUS,
                    "failure": "old_472_or_basis_map_denominator_is_zero_at_frozen_point",
                    "prime": prime,
                    "completed_old_coefficient_checks_before_failure": completed,
                    "raw_Kira_started": False,
                    "same_version_retry_or_replacement_forbidden": True,
                    "superseding_selection_requires_new_StageSpec_and_version": True,
                    "bad_point_evidence_retained": True,
                    "exception_type": type(exc).__name__,
                }
            ) from exc
    return {
        "prime_confirmed_prime": True,
        "new_50_input_bubble_denominator_check_count": len(channel_rows),
        "new_50_unique_bubble_channel_count": len(channel_counts),
        "new_50_bubble_channel_counts": dict(sorted(channel_counts.items())),
        "new_50_bubble_channel_values_mod_prime": {
            name: int(invariants[name]) % prime
            for name in sorted(channel_counts)
        },
        "all_new_50_input_bubble_denominators_nonzero": True,
        "new_50_denominator_rows_sha256": canonical_json_hash(channel_rows),
        "old_472_coefficient_denominator_specialization_count": old_count,
        "all_old_472_denominators_nonzero_at_fresh_point": True,
        "attempt_one_only_no_retry_or_same_version_replacement": True,
        "bad_point_would_stop_before_raw_output_and_retain_evidence": True,
        "superseding_selection_would_require_new_StageSpec_and_version": True,
    }


def _canonicalize_old_expression_chunk(
    task: tuple[tuple[str, ...], int, tuple[tuple[str, int], ...]]
) -> list[tuple[str, Any]]:
    texts, prime, invariant_items = task
    symbolic = importlib.import_module(
        "autobcj_minireplay.symbolic_dynamic_kira_reduction"
    )
    invariants = dict(invariant_items)
    output = []
    for text in texts:
        coefficient = symbolic.CanonicalRational.from_text(text)
        coefficient.specialize(prime=prime, invariants=invariants)
        output.append((text, coefficient))
    return output


def _canonical_expression(value: Any) -> str:
    text = value if isinstance(value, str) else value.canonical_expression
    if not isinstance(text, str) or not text:
        raise Phase4SymbolicDynamicKira522Error(
            "old oracle has an invalid canonical expression"
        )
    return text


def _old_table_expression_rows(
    payload: Mapping[str, Any], symbolic: Any
) -> tuple[
    dict[tuple[int, ...], dict[str, str]],
    dict[tuple[int, ...], dict[str, str]],
]:
    """Read the content-pinned old rows without its deliberately fast adapter."""

    if (
        payload.get("schema_version") != 1
        or payload.get("status") != "SYMBOLIC_SINGLE_KIRA_REDUCTION_TABLE_VERIFIED"
        or payload.get("row_table_sha256") != OLD_ROW_TABLE_SHA256
        or canonical_json_hash(payload.get("rows")) != OLD_ROW_TABLE_SHA256
    ):
        raise Phase4SymbolicDynamicKira522Error("old row table commitment changed")
    bases = _mapping(payload.get("bases"), "old table bases")
    if (
        bases.get("same_D_basis_id") != "same_D_scalar_5pt_dual_ibp_v2"
        or bases.get("same_D_master_ids") != list(symbolic.SAME_D_MASTER_IDS)
        or bases.get("shifted_basis_id") != "exact_shifted_scalar_5pt_v2"
        or bases.get("shifted_master_ids") != list(symbolic.EXACT_MASTER_IDS)
        or bases.get("shifted_pentagon_retained") is not True
    ):
        raise Phase4SymbolicDynamicKira522Error("old table basis order changed")
    coverage = _mapping(payload.get("source_coverage"), "old source coverage")
    if (
        coverage.get("source_count") != 472
        or coverage.get("unique_exponent_count") != 472
        or coverage.get("symbolic_zero_count") != 296
        or coverage.get("ordinary_nonzero_count") != 176
    ):
        raise Phase4SymbolicDynamicKira522Error("old source coverage changed")
    rows = _sequence(payload.get("rows"), "old table rows")
    same: dict[tuple[int, ...], dict[str, str]] = {}
    shifted: dict[tuple[int, ...], dict[str, str]] = {}

    def terms(
        values: Any, allowed: Sequence[str], label: str
    ) -> dict[str, str]:
        result = {}
        for raw_term in _sequence(values, label):
            term = _mapping(raw_term, f"{label}[]")
            _exact_keys(term, {"target_master", "coefficient"}, f"{label}[]")
            target = term["target_master"]
            coefficient = _mapping(term["coefficient"], f"{label}[].coefficient")
            _exact_keys(
                coefficient,
                {"canonical_expression", "denominator_factorization"},
                f"{label}[].coefficient",
            )
            text = coefficient["canonical_expression"]
            if target not in allowed or target in result or not isinstance(text, str):
                raise Phase4SymbolicDynamicKira522Error(
                    "old table sparse term changed"
                )
            result[target] = text
        return result

    for ordinal, raw_row in enumerate(rows):
        row = _mapping(raw_row, f"old rows[{ordinal}]")
        _exact_keys(
            row,
            {
                "indices",
                "raw_kira_status",
                "same_D_terms",
                "scaleless_witness",
                "shifted_terms",
                "source_ordinal",
                "symbolic_zero",
                "topology",
            },
            f"old rows[{ordinal}]",
        )
        raw_indices = _sequence(row["indices"], f"old rows[{ordinal}].indices")
        if (
            len(raw_indices) != 5
            or any(type(value) is not int for value in raw_indices)
            or row["source_ordinal"] != ordinal
        ):
            raise Phase4SymbolicDynamicKira522Error("old row ordering changed")
        indices = tuple(raw_indices)
        if indices in same:
            raise Phase4SymbolicDynamicKira522Error("old table repeats indices")
        same[indices] = terms(
            row["same_D_terms"], symbolic.SAME_D_MASTER_IDS, "old same-D terms"
        )
        shifted[indices] = terms(
            row["shifted_terms"], symbolic.EXACT_MASTER_IDS, "old shifted terms"
        )
        if row["symbolic_zero"] is not (not same[indices] and not shifted[indices]):
            raise Phase4SymbolicDynamicKira522Error("old symbolic-zero flag changed")
    if (
        len(same) != 472
        or sum(not row for row in same.values()) != 296
        or canonical_json_hash([list(indices) for indices in sorted(same)])
        != FROZEN_472_SHA256
    ):
        raise Phase4SymbolicDynamicKira522Error("old ordered 472 rows changed")
    return same, shifted


def _parallel_old_oracle_object_pool(
    tables: Sequence[Mapping[tuple[int, ...], Mapping[str, Any]]],
    *,
    prime: int,
    invariants: Mapping[str, int],
    worker_count: int = 16,
) -> dict[str, Any]:
    texts = sorted(
        {
            _canonical_expression(coefficient)
            for table in tables
            for row in table.values()
            for coefficient in row.values()
        }
    )
    workers = min(worker_count, len(texts))
    chunks = tuple(tuple(texts[index::workers]) for index in range(workers))
    invariant_items = tuple(
        sorted((name, int(value)) for name, value in invariants.items())
    )
    tasks = tuple((chunk, prime, invariant_items) for chunk in chunks)
    pool: dict[str, Any] = {}
    with ProcessPoolExecutor(
        max_workers=workers, mp_context=get_context("fork")
    ) as executor:
        for chunk in executor.map(_canonicalize_old_expression_chunk, tasks):
            for text, coefficient in chunk:
                if text in pool:
                    raise Phase4SymbolicDynamicKira522Error(
                        "parallel old-oracle pool repeated an expression"
                    )
                pool[text] = coefficient
    if set(pool) != set(texts):
        raise Phase4SymbolicDynamicKira522Error(
            "parallel old-oracle pool lost a canonical expression"
        )
    return pool


def _recanonicalize_old_oracle_rows(
    rows: Mapping[tuple[int, ...], Mapping[str, Any]],
    symbolic: Any,
    *,
    object_pool: Mapping[str, Any] | None = None,
) -> dict[tuple[int, ...], dict[str, Any]]:
    """Put the old serialized shortcut objects through the live raw canonicalizer.

    The immutable old-table reader intentionally avoids a second multivariate
    GCD/monic pass for API speed.  That shortcut is not a canonical-object
    oracle: e.g. it may retain a scalar in the denominator polynomial.  This
    stage therefore replays every stored canonical expression through exactly
    the same ``from_text`` constructor used for the new raw Kira coefficients.
    """

    return {
        indices: {
            master: (
                object_pool[_canonical_expression(coefficient)]
                if object_pool is not None
                else symbolic.CanonicalRational.from_text(
                    _canonical_expression(coefficient)
                )
            )
            for master, coefficient in row.items()
        }
        for indices, row in rows.items()
    }


def _run_profile_522(
    *,
    modules: Mapping[str, Any],
    artifact_root: Path,
    run_relative: str,
    project: Path,
    sources: Sequence[Mapping[str, Any]],
    command: Sequence[str],
    expected_invariants: Mapping[str, int] | None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    numeric = modules["numeric"]
    symbolic = modules["symbolic"]
    numeric.validate_dynamic_project(project, sources)
    run_root = artifact_root / run_relative
    (run_root / "config").mkdir(parents=True)
    for relative in numeric.PROJECT_FILES:
        destination = run_root / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(project / relative, destination)
    metrics = numeric._run_monitored(
        command, cwd=run_root, stdout_path=run_root / "stdout.log"
    )
    if metrics["exit_code"] != 0:
        raise Phase4SymbolicDynamicKira522Error(
            f"Kira profile failed with exit code {metrics['exit_code']}"
        )
    raw_paths = {
        "masters": run_root / "results" / numeric.FAMILY / "masters",
        "rules": run_root / "results" / numeric.FAMILY / "kira_targets.m",
        "kira_log": run_root / "kira.log",
        "stdout_log": run_root / "stdout.log",
    }
    masters_text = raw_paths["masters"].read_text(encoding="utf-8")
    rules_text = raw_paths["rules"].read_text(encoding="utf-8")
    masters = symbolic.parse_kira_masters(masters_text, family=numeric.FAMILY)
    rules = numeric.parse_dynamic_kira_rules(rules_text)
    log_evidence = symbolic._parse_profile_log(
        raw_paths["kira_log"].read_text(encoding="utf-8"),
        expected_invariants=expected_invariants,
    )
    source_indices = {tuple(source["indices"]) for source in sources}
    coverage = {tuple(row["indices"]) for row in masters} | {
        tuple(row["lhs_indices"]) for row in rules
    }
    zero_count = sum(not rule["terms"] for rule in rules)
    if (
        len(masters) != 11
        or len(rules) != 511
        or zero_count != 296
        or len(coverage) != 522
        or coverage != source_indices
        or log_evidence["unreduced_integrals"] != 0
        or log_evidence["bounds"] != {"r": 5, "s": 4, "d": 0}
    ):
        raise Phase4SymbolicDynamicKira522Error("actual Kira 522 coverage changed")
    expressions = [term["coefficient"] for rule in rules for term in rule["terms"]]
    identifiers = sorted(
        set().union(
            *(set(symbolic._IDENTIFIER_RE.findall(value)) for value in expressions)
        )
    )
    expected_identifiers = (
        set(symbolic.SYMBOL_NAMES) if expected_invariants is None else {"d"}
    )
    if set(identifiers) != expected_identifiers:
        raise Phase4SymbolicDynamicKira522Error(
            f"Kira coefficient symbols changed: {identifiers}"
        )
    input_hashes = {
        relative: _sha256_file(run_root / relative) for relative in numeric.PROJECT_FILES
    }
    deterministic = {
        "profile_kind": "symbolic" if expected_invariants is None else "fresh_GF",
        "command": list(command),
        "input_files_sha256": input_hashes,
        "input_bundle_sha256": canonical_json_hash(input_hashes),
        "masters_text_sha256": sha256(masters_text.encode("utf-8")).hexdigest(),
        "rules_text_sha256": sha256(rules_text.encode("utf-8")).hexdigest(),
        "masters": masters,
        "rules": rules,
        "log_evidence": log_evidence,
        "actual": {
            "master_count": len(masters),
            "rule_count": len(rules),
            "explicit_zero_rule_count": zero_count,
            "coverage_count": len(coverage),
            "unreduced_integrals": log_evidence["unreduced_integrals"],
        },
        "coefficient_identifiers": identifiers,
        "dimension_symbol_preserved": True,
        "regenerable_database_and_scratch_deleted": True,
    }
    operational = {
        "profile_kind": deterministic["profile_kind"],
        "wall_seconds": metrics["wall_seconds"],
        "observed_peak_process_tree_rss_bytes": metrics[
            "observed_peak_process_tree_rss_bytes"
        ],
    }
    earliest_output_mtime_ns = min(path.stat().st_mtime_ns for path in raw_paths.values())
    symbolic._clean_kira_scratch(run_root)
    deterministic["earliest_raw_output_mtime_ns_after_precommit"] = (
        earliest_output_mtime_ns
    )
    return deterministic, operational


def _canonical_table(
    *,
    modules: Mapping[str, Any],
    sources: Sequence[Mapping[str, Any]],
    old_set: set[tuple[int, ...]],
    extension_set: set[tuple[int, ...]],
    old_same: Mapping[tuple[int, ...], Mapping[str, Any]],
    old_shifted: Mapping[tuple[int, ...], Mapping[str, Any]],
    v2: Mapping[str, Any],
    symbolic_run: Mapping[str, Any],
    fresh_run: Mapping[str, Any],
    fresh_prime: int,
    fresh_invariants: Mapping[str, int],
    claim_boundary: Mapping[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    numeric = modules["numeric"]
    symbolic = modules["symbolic"]
    same_order = tuple(symbolic.SAME_D_MASTER_IDS)
    shifted_order = tuple(symbolic.EXACT_MASTER_IDS)
    index_to_master = numeric._same_d_index_map(v2)
    master_indices = {tuple(master["indices"]) for master in symbolic_run["masters"]}
    rule_by_indices = {
        tuple(rule["lhs_indices"]): rule for rule in symbolic_run["rules"]
    }
    if len(master_indices) != 11 or len(rule_by_indices) != 511:
        raise Phase4SymbolicDynamicKira522Error("symbolic raw index partition changed")
    same_rows = {}
    statuses = {}
    for source in sources:
        indices = tuple(source["indices"])
        if indices in master_indices:
            same_rows[indices] = {
                index_to_master[indices]: symbolic.CanonicalRational.from_text("1")
            }
            statuses[indices] = "KIRA_MASTER_IDENTITY"
            continue
        rule = rule_by_indices[indices]
        row = {}
        for term in rule["terms"]:
            target = index_to_master[tuple(term["master_indices"])]
            if target in row:
                raise Phase4SymbolicDynamicKira522Error("symbolic row repeats a master")
            coefficient = symbolic.CanonicalRational.from_text(term["coefficient"])
            if coefficient.numerator == "0":
                raise Phase4SymbolicDynamicKira522Error("nonempty term canonicalized to zero")
            row[target] = coefficient
        same_rows[indices] = row
        statuses[indices] = "KIRA_EXPLICIT_ZERO" if not row else "KIRA_BACKSUBSTITUTED_RULE"
    zero_set = {indices for indices, row in same_rows.items() if not row}
    expected_zero = {
        tuple(source["indices"]) for source in sources if source["scaleless"]
    }
    if zero_set != expected_zero or len(zero_set) != 296:
        raise Phase4SymbolicDynamicKira522Error("symbolic zero set changed")
    if any(not same_rows[indices] for indices in extension_set):
        raise Phase4SymbolicDynamicKira522Error("one promoted ordinary row reduced to zero")

    v2_shift = symbolic._v2_map(
        v2["same_D_to_shifted_map"]["entries"], "same_D_to_shifted_map.entries"
    )
    shifted_rows = {
        indices: symbolic._compose_symbolic_row(row, v2_shift)
        for indices, row in same_rows.items()
    }
    overlap_same_checks = 0
    overlap_shifted_checks = 0
    for indices in sorted(old_set):
        for master in same_order:
            if same_rows[indices].get(master) != old_same[indices].get(master):
                raise Phase4SymbolicDynamicKira522Error(
                    f"old same-D canonical object changed: {indices}->{master}"
                )
            overlap_same_checks += 1
        for master in shifted_order:
            if shifted_rows[indices].get(master) != old_shifted[indices].get(master):
                raise Phase4SymbolicDynamicKira522Error(
                    f"old shifted canonical object changed: {indices}->{master}"
                )
            overlap_shifted_checks += 1
    if (overlap_same_checks, overlap_shifted_checks) != (5_192, 5_192):
        raise Phase4SymbolicDynamicKira522Error("old overlap component count changed")

    composition_checks = 0
    for indices, same_row in same_rows.items():
        recomputed = symbolic._compose_symbolic_row(same_row, v2_shift)
        for master in shifted_order:
            if recomputed.get(master) != shifted_rows[indices].get(master):
                raise Phase4SymbolicDynamicKira522Error(
                    "same-D to shifted exact composition residual is nonzero"
                )
            composition_checks += 1
    if composition_checks != 5_742:
        raise Phase4SymbolicDynamicKira522Error("composition check count changed")

    symbolic_same_fresh = symbolic._specialize_rows(
        same_rows, prime=fresh_prime, invariants=fresh_invariants
    )
    symbolic_shifted_fresh = symbolic._specialize_rows(
        shifted_rows, prime=fresh_prime, invariants=fresh_invariants
    )
    direct_same_fresh = symbolic._direct_gf_same_rows(
        sources=sources,
        v2=v2,
        masters=fresh_run["masters"],
        rules=fresh_run["rules"],
        prime=fresh_prime,
    )
    v2_shift_raw = numeric._v2_entry_map(
        v2["same_D_to_shifted_map"]["entries"], "same_D_to_shifted_map.entries"
    )
    v2_shift_fresh = numeric._specialize_v2_map(
        v2_shift_raw, prime=fresh_prime, invariants=fresh_invariants
    )
    direct_shifted_fresh = {
        indices: numeric._compose_row(row, v2_shift_fresh)
        for indices, row in direct_same_fresh.items()
    }

    def compare(
        left: Mapping[tuple[int, ...], Mapping[str, Any]],
        right: Mapping[tuple[int, ...], Mapping[str, Any]],
        order: Sequence[str],
    ) -> int:
        if set(left) != set(right) or len(left) != 522:
            raise Phase4SymbolicDynamicKira522Error("fresh GF inventories differ")
        zero = numeric.GFRational.zero(fresh_prime)
        checks = 0
        for indices in left:
            for master in order:
                if left[indices].get(master, zero) != right[indices].get(master, zero):
                    raise Phase4SymbolicDynamicKira522Error(
                        f"fresh GF mismatch: {indices}->{master}"
                    )
                checks += 1
        return checks

    fresh_same_checks = compare(
        symbolic_same_fresh, direct_same_fresh, same_order
    )
    fresh_shifted_checks = compare(
        symbolic_shifted_fresh, direct_shifted_fresh, shifted_order
    )
    if (fresh_same_checks, fresh_shifted_checks) != (5_742, 5_742):
        raise Phase4SymbolicDynamicKira522Error("fresh GF component count changed")

    def coefficient_payload(coefficient: Any) -> dict[str, str]:
        return {
            "canonical_expression": coefficient.canonical_expression,
            "numerator": coefficient.numerator,
            "denominator": coefficient.denominator,
        }

    rows = []
    status_counts: Counter[str] = Counter()
    topology_counts: Counter[str] = Counter()
    for source in sources:
        indices = tuple(source["indices"])
        status_counts[statuses[indices]] += 1
        topology_counts[source["topology"]] += 1
        rows.append(
            {
                "source_ordinal": source["source_ordinal"],
                "indices": list(indices),
                "topology": source["topology"],
                "symbolic_zero": not same_rows[indices],
                "raw_kira_status": statuses[indices],
                "inventory_origin": (
                    "FROZEN_472" if indices in old_set else "PROMOTED_OUTSIDE_50"
                ),
                "same_D_terms": [
                    {
                        "target_master": master,
                        "coefficient": coefficient_payload(same_rows[indices][master]),
                    }
                    for master in same_order
                    if master in same_rows[indices]
                ],
                "shifted_terms": [
                    {
                        "target_master": master,
                        "coefficient": coefficient_payload(shifted_rows[indices][master]),
                    }
                    for master in shifted_order
                    if master in shifted_rows[indices]
                ],
            }
        )
    table_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "coefficient_field": "Frac(Q[d,s12,s23,s34,s45,s51])",
        "dimension_symbol_preserved": True,
        "bases": {
            "same_D_basis_id": v2["same_D_basis"]["basis_id"],
            "same_D_master_ids": list(same_order),
            "shifted_basis_id": v2["exact_shifted_basis"]["basis_id"],
            "shifted_master_ids": list(shifted_order),
        },
        "source_coverage": {
            "source_count": len(rows),
            "unique_exponent_count": len({tuple(row["indices"]) for row in rows}),
            "ordered_exponents_sha256": COMBINED_522_SHA256,
            "frozen_overlap_count": len(old_set),
            "promoted_extension_count": len(extension_set),
            "symbolic_zero_count": len(zero_set),
            "ordinary_nonzero_count": len(rows) - len(zero_set),
            "raw_status_counts": dict(sorted(status_counts.items())),
            "topology_counts": dict(sorted(topology_counts.items())),
        },
        "rows": rows,
        "rows_sha256": canonical_json_hash(rows),
        "exact_audits": {
            "old_472_same_D_canonical_object_component_checks": overlap_same_checks,
            "old_472_shifted_canonical_object_component_checks": overlap_shifted_checks,
            "promoted_50_rows_independently_nonzero": True,
            "same_D_to_shifted_composition_component_checks": composition_checks,
            "fresh_GF_same_D_component_checks": fresh_same_checks,
            "fresh_GF_shifted_component_checks": fresh_shifted_checks,
            "all_residuals_zero": True,
        },
        "reuse_boundary": {
            "exact_522_inventory_required": True,
            "old_same_472_API_cannot_substitute": True,
            "old_same_472_table_modified": False,
        },
        "claim_boundary": dict(claim_boundary),
    }
    internal = {
        "same_rows": same_rows,
        "shifted_rows": shifted_rows,
        "fresh_good_denominator_component_count": sum(
            len(row) for table in (same_rows, shifted_rows) for row in table.values()
        ),
    }
    return table_payload, internal


def _compute_artifacts(
    spec: Mapping[str, Any], *, allow_draft: bool = False
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
    _assert_forbidden_formal_CAS_absent()
    validate_stage_spec(spec, allow_draft=allow_draft)
    promotion = _load_formal_promotion(spec)
    modules = _load_kira_modules()
    numeric = modules["numeric"]
    symbolic = modules["symbolic"]
    helicity = modules["helicity"]

    old_before = _old_file_records()
    old_table = read_artifact(
        OLD_TABLE_PATH, expected_content_hash=OLD_TABLE_CONTENT_SHA256
    )
    read_artifact(
        OLD_CERTIFICATE_PATH, expected_content_hash=OLD_CERTIFICATE_CONTENT_SHA256
    )
    old_spec = symbolic.load_symbolic_stage_spec(OLD_SPEC_PATH)
    upstreams = symbolic._load_upstreams(old_spec, strict_numeric_raw=False)
    v2 = upstreams["v2"]
    old_same_serialized, old_shifted_serialized = _old_table_expression_rows(
        old_table["payload"], symbolic
    )
    sources, old_set, extension_set = _inventory(promotion, old_table)
    if numeric.derive_seed_bounds(sources) != {"r": 5, "s": 4, "d": 0}:
        raise Phase4SymbolicDynamicKira522Error("live 522 Kira bounds changed")
    point, point_evidence = _fresh_point_evidence(spec, helicity)
    _pre_run_denominator_audit(
        {},
        {},
        extension_records=promotion["extension_records"],
        prime=point.prime,
        invariants=point_evidence["adjacent_invariants"],
        old_denominators_prevalidated=True,
    )
    try:
        old_object_pool = _parallel_old_oracle_object_pool(
            (old_same_serialized, old_shifted_serialized),
            prime=point.prime,
            invariants=point_evidence["adjacent_invariants"],
        )
    except symbolic.SymbolicDynamicKiraError as exc:
        raise FreshPointInputDenominatorBlocker(
            {
                "schema_version": 1,
                "stage_id": STAGE_ID,
                "status": FRESH_POINT_BLOCKER_STATUS,
                "failure": "old_472_or_basis_map_denominator_is_zero_at_frozen_point",
                "prime": point.prime,
                "raw_Kira_started": False,
                "same_version_retry_or_replacement_forbidden": True,
                "superseding_selection_requires_new_StageSpec_and_version": True,
                "bad_point_evidence_retained": True,
                "exception_type": type(exc).__name__,
            }
        ) from exc
    old_same = _recanonicalize_old_oracle_rows(
        old_same_serialized, symbolic, object_pool=old_object_pool
    )
    old_shifted = _recanonicalize_old_oracle_rows(
        old_shifted_serialized, symbolic, object_pool=old_object_pool
    )
    pre_denominators = _pre_run_denominator_audit(
        old_same,
        old_shifted,
        extension_records=promotion["extension_records"],
        prime=point.prime,
        invariants=point_evidence["adjacent_invariants"],
        old_denominators_prevalidated=True,
    )
    binary = numeric._binary_provenance(
        symbolic.DEFAULT_KIRA_WRAPPER, symbolic.DEFAULT_KIRA_BINARY
    )
    binary_evidence = {
        "wrapper_sha256": binary["wrapper_sha256"],
        "binary_sha256": binary["binary_sha256"],
        "version_output": binary["version_output"],
    }

    with tempfile.TemporaryDirectory(
        prefix="phase4-symbolic-kira-522-run-", dir="/tmp"
    ) as temporary:
        run_root = Path(temporary)
        project = run_root / "project"
        numeric.write_dynamic_project(project, sources)
        precommit = {
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "formal_promotion_roots": [
                PROMOTION_TARGET_SHA256,
                PROMOTION_READY_SHA256,
                PROMOTION_CLEAN_SHA256,
            ],
            "ordered_inventory_count": 522,
            "ordered_inventory_sha256": COMBINED_522_SHA256,
            "derived_bounds": {"r": 5, "s": 4, "d": 0},
            "fresh_point": point_evidence,
            "pre_run_good_denominator_audit": pre_denominators,
            "old_files_before": old_before,
            "frozen_before_any_raw_output": True,
        }
        precommit_path = run_root / "pre_run_input_commitment.json"
        precommit_path.write_bytes(canonical_json_bytes(precommit) + b"\n")
        precommit_mtime_ns = precommit_path.stat().st_mtime_ns
        symbolic_command = symbolic._profile_command(
            wrapper=symbolic.DEFAULT_KIRA_WRAPPER,
            workers=32,
            ordering=1,
        )
        fresh_command = symbolic._profile_command(
            wrapper=symbolic.DEFAULT_KIRA_WRAPPER,
            workers=32,
            ordering=1,
            prime=point.prime,
            invariants=point_evidence["adjacent_invariants"],
        )
        with ThreadPoolExecutor(max_workers=2) as executor:
            symbolic_future = executor.submit(
                _run_profile_522,
                modules=modules,
                artifact_root=run_root,
                run_relative="raw/symbolic",
                project=project,
                sources=sources,
                command=symbolic_command,
                expected_invariants=None,
            )
            fresh_future = executor.submit(
                _run_profile_522,
                modules=modules,
                artifact_root=run_root,
                run_relative="raw/fresh-gf",
                project=project,
                sources=sources,
                command=fresh_command,
                expected_invariants=point_evidence["adjacent_invariants"],
            )
            symbolic_run, symbolic_metrics = symbolic_future.result()
            fresh_run, fresh_metrics = fresh_future.result()
        if (
            symbolic_run.pop("earliest_raw_output_mtime_ns_after_precommit")
            <= precommit_mtime_ns
            or fresh_run.pop("earliest_raw_output_mtime_ns_after_precommit")
            <= precommit_mtime_ns
        ):
            raise Phase4SymbolicDynamicKira522Error(
                "a raw output predates the frozen input commitment"
            )
        table_payload, table_internal = _canonical_table(
            modules=modules,
            sources=sources,
            old_set=old_set,
            extension_set=extension_set,
            old_same=old_same,
            old_shifted=old_shifted,
            v2=v2,
            symbolic_run=symbolic_run,
            fresh_run=fresh_run,
            fresh_prime=point.prime,
            fresh_invariants=point_evidence["adjacent_invariants"],
            claim_boundary=spec["claim_boundary"],
        )
    if run_root.exists():
        raise Phase4SymbolicDynamicKira522Error("disposable raw-run root survived")
    old_after = _old_file_records()
    if old_after != old_before:
        raise Phase4SymbolicDynamicKira522Error(
            "old 472 table/source bytes or mtimes changed"
        )
    _assert_forbidden_formal_CAS_absent()

    spec_hash = stage_spec_scientific_hash(spec)
    raw_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "input_commitment": precommit,
        "input_commitment_sha256": canonical_json_hash(precommit),
        "input_commitment_preceded_all_raw_outputs": True,
        "Kira_binary": binary_evidence,
        "symbolic_run": symbolic_run,
        "fresh_GF_run": fresh_run,
        "actual_counts_match_11_511_296_522_0": True,
        "old_files_after": old_after,
        "old_files_byte_and_mtime_identical_before_after": True,
    }
    raw = make_artifact(
        artifact_type=RAW_TYPE,
        spec_hash=spec_hash,
        payload=raw_payload,
        upstream_hashes=[
            PROMOTION_TARGET_SHA256,
            PROMOTION_READY_SHA256,
            PROMOTION_CLEAN_SHA256,
            OLD_TABLE_CONTENT_SHA256,
            OLD_CERTIFICATE_CONTENT_SHA256,
        ],
    )
    table = make_artifact(
        artifact_type=TABLE_TYPE,
        spec_hash=spec_hash,
        payload=table_payload,
        upstream_hashes=[raw["content_hash"], OLD_TABLE_CONTENT_SHA256],
    )
    certificate_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "raw_sha256": raw["content_hash"],
        "table_sha256": table["content_hash"],
        "formal_promotion_verified_before_Kira_import": promotion[
            "verified_before_Kira_import"
        ],
        "ordered_source_count": 522,
        "ordered_source_sha256": COMBINED_522_SHA256,
        "actual_master_count": 11,
        "actual_rule_count": 511,
        "actual_explicit_zero_count": 296,
        "actual_unreduced_integrals": 0,
        "old_overlap_same_D_component_checks": 5_192,
        "old_overlap_shifted_component_checks": 5_192,
        "new_50_rows_independently_reduced": True,
        "composition_component_checks": 5_742,
        "fresh_GF_same_D_component_checks": 5_742,
        "fresh_GF_shifted_component_checks": 5_742,
        "fresh_GF_all_522_times_11_residuals_zero": True,
        "fresh_point_no_retry_and_good_denominators": True,
        "old_table_source_bytes_and_mtimes_unchanged": True,
        "old_same_472_API_or_root_modified": False,
        "P0": False,
        "P1": False,
        "P2": False,
        "integration_complete": False,
        "formal_CAS_written": False,
        "claim_boundary": dict(spec["claim_boundary"]),
    }
    certificate = make_artifact(
        artifact_type=CERTIFICATE_TYPE,
        spec_hash=spec_hash,
        payload=certificate_payload,
        upstream_hashes=[raw["content_hash"], table["content_hash"]],
    )
    registered = spec["registered_results"]
    if not allow_draft and (
        raw["content_hash"] != registered["raw_sha256"]
        or table["content_hash"] != registered["table_sha256"]
        or certificate["content_hash"] != registered["certificate_sha256"]
    ):
        raise Phase4SymbolicDynamicKira522Error("registered 522 roots changed")
    operational = {
        "symbolic": symbolic_metrics,
        "fresh_GF": fresh_metrics,
        "canonical_coefficient_component_count": table_internal[
            "fresh_good_denominator_component_count"
        ],
    }
    return raw, table, certificate, operational


def _require_scratch_root(root: str | Path) -> Path:
    path = Path(root).resolve()
    if path != Path("/tmp") and Path("/tmp") not in path.parents:
        raise Phase4SymbolicDynamicKira522Error("522 Kira CAS is scratch-only under /tmp")
    return path


class ScratchCAS:
    def __init__(self, root: str | Path) -> None:
        self.root = _require_scratch_root(root)

    def path(self, artifact_type: str, digest: str) -> Path:
        return self.root / artifact_type / f"{digest}.json"

    def read(self, artifact_type: str, digest: str) -> dict[str, Any]:
        artifact = read_artifact(
            self.path(artifact_type, digest), expected_content_hash=digest
        )
        if set(artifact) != STRICT_ENVELOPE_KEYS or artifact["artifact_type"] != artifact_type:
            raise Phase4SymbolicDynamicKira522Error("scratch CAS envelope changed")
        return artifact

    def store(self, artifact: Mapping[str, Any]) -> None:
        digest = verify_artifact(artifact)
        path = self.path(str(artifact["artifact_type"]), digest)
        expected = (
            json.dumps(
                dict(artifact),
                ensure_ascii=False,
                indent=2,
                sort_keys=True,
                allow_nan=False,
            )
            + "\n"
        ).encode("utf-8")
        if path.exists():
            if path.read_bytes() != expected:
                raise Phase4SymbolicDynamicKira522Error("create-once scratch object differs")
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        write_artifact(path, artifact)
        if path.read_bytes() != expected:
            raise Phase4SymbolicDynamicKira522Error("scratch serialization changed")


def discover_no_store(
    *, spec_path: str | Path = DEFAULT_SPEC_PATH, allow_draft: bool = False
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    raw, table, certificate, operational = _compute_artifacts(
        spec, allow_draft=allow_draft
    )
    return {
        "status": STATUS,
        "spec_sha256": stage_spec_scientific_hash(spec),
        "raw_sha256": raw["content_hash"],
        "table_sha256": table["content_hash"],
        "certificate_sha256": certificate["content_hash"],
        "operational_metrics": operational,
        "persistent_artifact_count": 0,
        "raw_run_scratch_deleted_after_discovery": True,
        "formal_CAS_written": False,
    }


def build_scratch(
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    artifact_root: str | Path = DEFAULT_SCRATCH_ROOT,
    allow_draft: bool = False,
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    raw, table, certificate, operational = _compute_artifacts(
        spec, allow_draft=allow_draft
    )
    cas = ScratchCAS(artifact_root)
    for artifact in (raw, table, certificate):
        cas.store(artifact)
    return {
        "status": STATUS,
        "spec_sha256": stage_spec_scientific_hash(spec),
        "raw_sha256": raw["content_hash"],
        "table_sha256": table["content_hash"],
        "certificate_sha256": certificate["content_hash"],
        "artifact_root": str(cas.root),
        "operational_metrics": operational,
        "formal_CAS_written": False,
    }


def replay_scratch(
    certificate_sha256: str,
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    artifact_root: str | Path = DEFAULT_SCRATCH_ROOT,
    allow_draft: bool = False,
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    validate_stage_spec(spec, allow_draft=allow_draft)
    cas = ScratchCAS(artifact_root)
    stored_certificate = cas.read(CERTIFICATE_TYPE, certificate_sha256)
    raw_sha256 = stored_certificate["payload"]["raw_sha256"]
    table_sha256 = stored_certificate["payload"]["table_sha256"]
    stored_raw = cas.read(RAW_TYPE, raw_sha256)
    stored_table = cas.read(TABLE_TYPE, table_sha256)
    raw, table, certificate, operational = _compute_artifacts(
        spec, allow_draft=allow_draft
    )
    if any(
        canonical_json_bytes(left) != canonical_json_bytes(right)
        for left, right in (
            (stored_raw, raw),
            (stored_table, table),
            (stored_certificate, certificate),
        )
    ):
        raise Phase4SymbolicDynamicKira522Error("522 clean replay differs")
    clean_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": CLEAN_STATUS,
        "raw_sha256": raw["content_hash"],
        "table_sha256": table["content_hash"],
        "certificate_sha256": certificate["content_hash"],
        "all_three_artifacts_rebuilt_byte_identical": True,
        "both_Kira_profiles_rerun_fresh": True,
        "old_472_table_source_bytes_and_mtimes_unchanged": True,
        "formal_CAS_written": False,
    }
    clean = make_artifact(
        artifact_type=CLEAN_REPLAY_TYPE,
        spec_hash=stage_spec_scientific_hash(spec),
        payload=clean_payload,
        upstream_hashes=[
            raw["content_hash"], table["content_hash"], certificate["content_hash"]
        ],
    )
    registered = spec["registered_results"]["clean_replay_sha256"]
    if not allow_draft and clean["content_hash"] != registered:
        raise Phase4SymbolicDynamicKira522Error("registered clean root changed")
    cas.store(clean)
    return {
        "status": CLEAN_STATUS,
        "raw_sha256": raw["content_hash"],
        "table_sha256": table["content_hash"],
        "certificate_sha256": certificate["content_hash"],
        "clean_replay_sha256": clean["content_hash"],
        "artifact_root": str(cas.root),
        "operational_metrics": operational,
        "formal_CAS_written": False,
    }


__all__ = [
    "CERTIFICATE_TYPE",
    "CLEAN_REPLAY_TYPE",
    "CLEAN_STATUS",
    "DEFAULT_SCRATCH_ROOT",
    "DEFAULT_SPEC_PATH",
    "FRESH_POINT_BLOCKER_STATUS",
    "FreshPointInputDenominatorBlocker",
    "Phase4SymbolicDynamicKira522Error",
    "RAW_TYPE",
    "STATUS",
    "TABLE_TYPE",
    "build_scratch",
    "discover_no_store",
    "load_stage_spec",
    "replay_scratch",
    "stage_spec_scientific_hash",
    "validate_stage_spec",
]
