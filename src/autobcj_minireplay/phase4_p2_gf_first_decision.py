"""Answer-blind Phase-4 P2 first decision over GF(p)(d).

This successor consumes four formal promotion roots, reuses only the frozen
graph/routing core of the blocked 472-row pilot, constructs the complete
strict/B6/direct-delta 522-source matrix, and reduces all three routes against
the formal 522 Kira table.  It stops after the first deterministic GF nonzero
witness (or an all-zero-profile expansion blocker).  It never evaluates at an
exact-Q point and never claims P0, P1, or P2.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from hashlib import sha256
import json
import multiprocessing as mp
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from typing import Any, Mapping, Sequence

import sympy as sp
import yaml

from .artifact_dag import (
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    read_artifact,
    verify_artifact,
)
from . import dynamic_kira_reduction as numeric
from . import phase4_b6_reference_pair_promotion as pair_promotion
from . import phase4_delta_graph_source_inventory_blocker_promotion as inventory_promotion
from . import phase4_delta_graph_source_matrix as pilot
from . import phase4_global_difference_lsz_promotion as global_promotion
from . import phase4_symbolic_dynamic_kira_522_inventory_extension_promotion as kira_promotion
from . import symbolic_dynamic_kira_reduction as symbolic


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/phase4_p2_gf_first_decision_5pt.yaml"
DEFAULT_OUTPUT_ROOT = ROOT / "artifacts/phase4-p2-gf-first-decision"
STAGE_ID = "5pt-phase4-p2-gf-first-decision-v1"
READY_STATUS = "PHASE4_P2_GF_FIRST_DECISION_READY"
NONZERO_STATUS = "PHASE4_P2_GF_NONZERO_WITNESS_FOUND_EXACT_Q_REQUIRED"
ZERO_STATUS = "PHASE4_P2_GF_ALL_ZERO_PROFILE_EXPANSION_REQUIRED"

INPUT_TYPE = "Phase4P2GFFirstDecisionInputFreeze"
SOURCE_MATRIX_TYPE = "Phase4P2GFThreeRoute522SourceMatrix"
REDUCED_MATRIX_TYPE = "Phase4P2GFThreeRoute11MIReducedMatrix"
WITNESS_TYPE = "Phase4P2GFDirectDeltaNonzeroWitness"
BLOCKER_TYPE = "Phase4P2GFAllZeroProfileExpansionBlocker"
READY_TYPE = "Phase4P2GFFirstDecisionReady"
CLEAN_TYPE = "Phase4P2GFFirstDecisionCleanReplay"

PRIME = 1_000_033
INVARIANTS = {
    "s12": 79_969,
    "s23": 915_322,
    "s34": 32_710,
    "s45": 465_741,
    "s51": 621_609,
}
RING_ORDER = (
    "R_12345",
    "R_12354",
    "R_12435",
    "R_12453",
    "R_12534",
    "R_12543",
    "R_13245",
    "R_13254",
    "R_13425",
    "R_13524",
    "R_14235",
    "R_14325",
)
ENDPOINTS = (
    {"D_spin_ordinal": 0, "endpoint_id": "E0", "u": 0, "D_spin": 2},
    {"D_spin_ordinal": 1, "endpoint_id": "E1", "u": 1, "D_spin": 3},
)
SHIFTED_MASTER_ORDER = (
    "P5_Dplus2",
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
WITNESS_MASTER_ORDER = (
    "B4_hat1",
    "B4_hat2",
    "B4_hat3",
    "B4_hat4",
    "B4_hat5",
    "P5_Dplus2",
    "U2_13",
    "U2_14",
    "U2_24",
    "U2_25",
    "U2_35",
)
COMBINED_522_SHA256 = "de8bb8abb19fde775973be5e1ff1885443d71f40569705a4362055506f4e379a"
FROZEN_472_SHA256 = "dcb8c1107b66b06cf4c22d822d4c86fa231d3cbce9ee62366696f3975cbf7111"
OUTSIDE_50_SHA256 = "363e4adf2210fb55822b9fd8c3e4d249e50bb0a52db3a049004f41ecd27671c1"
FROZEN_DATA_SHA256 = "c54c379562e40c9e97630b0a64a7d7b9b1975dfc9608f302a14c6fefb2c50e5d"

_CAPABILITY = object()
_REDUCTION_CONTEXT: tuple[
    Mapping[str, list[list[tuple[int, ...]]]],
    Sequence[Mapping[str, numeric.GFRational]],
] | None = None


class Phase4P2GFFirstDecisionError(RuntimeError):
    """A frozen input, live replay, matrix identity, or reduction changed."""


class RegistrationPending(Phase4P2GFFirstDecisionError):
    """No-store roots or explicit formal authorization are absent."""


def _sha(path: Path) -> str:
    digest = sha256()
    try:
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1 << 20), b""):
                digest.update(block)
    except OSError as exc:
        raise Phase4P2GFFirstDecisionError(f"cannot hash {path}: {exc}") from exc
    return digest.hexdigest()


def _exact(value: Mapping[str, Any], keys: set[str], label: str) -> None:
    if set(value) != keys:
        raise Phase4P2GFFirstDecisionError(
            f"{label} schema changed: missing={sorted(keys-set(value))}, "
            f"extra={sorted(set(value)-keys)}"
        )


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    try:
        parsed = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise Phase4P2GFFirstDecisionError(f"cannot load StageSpec: {exc}") from exc
    if not isinstance(parsed, Mapping):
        raise Phase4P2GFFirstDecisionError("StageSpec must be an object")
    return json.loads(json.dumps(dict(parsed)))


def stage_spec_hash(spec: Mapping[str, Any]) -> str:
    scientific = json.loads(canonical_json_bytes(dict(spec)).decode("utf-8"))
    scientific.pop("source_pins", None)
    scientific.pop("execution_gate", None)
    return canonical_json_hash(scientific)


def _expected_upstreams() -> dict[str, Any]:
    return {
        "pair_promotion": {
            "spec_path": "specs/phase4_b6_reference_pair_promotion_5pt.yaml",
            "spec_raw_sha256": "159fdaefc12c9f8459a44690410deb540744253f2ff8a5959a65c337638cfb2e",
            "spec_scientific_sha256": "dbcf04a3c5358d5c3a9b530b1f7b75f7a45d7097ffece5a4cf0877cf4e9fadb3",
            "module_path": "src/autobcj_minireplay/phase4_b6_reference_pair_promotion.py",
            "module_sha256": "c4108a749c18a08868af014de2d619e51b5c16e9cd64ae01472599c6049b2b5d",
            "cli_path": "scripts/build_phase4_b6_reference_pair_promotion.py",
            "cli_sha256": "5fb9e81866c1a8fce2896956003021bc5bf1d5f112684d2e14dd85e29f9d7b90",
            "formal_root": "artifacts/phase4-b6-reference-pair-promotion",
            "objects_in_order": [
                {"type": "Phase4B6ReferencePreTargetFreeze", "sha256": "34758615c9845810ae5774720defc763edf993be0410d57c499f315e1b63b414", "bytes_sha256": "824738a966894f341d449cd4aae5dd582bf949d1d4a7103833c9f02f96690a34"},
                {"type": "Phase4B6ReferenceTarget", "sha256": "4d9680ad4ee718fb3196e1a7af36384eabd6c94490824af6cfa8bec31cbe4cdc", "bytes_sha256": "e0a7fdbb7db10176db591aef9804644103397d49ea3c0be78ed5c1119892713f"},
                {"type": "Phase4B6ReferencePairVectors10724", "sha256": "b8a770d3aecc40b3a286206effcb67514cd5d6ad74cecf186023cdec60da490f", "bytes_sha256": "a9dd423913a13556d795725e8ab65aa0864c9666f417998e0f88b26405a5ff4d"},
                {"type": "Phase4B6ReferencePairCertificate", "sha256": "0c8e2f08a60d16a52fcbf164c9647898563a7e51975170d674453b170b8d56ff", "bytes_sha256": "3dbc8177cc4ff71effe1d262e5e28cd042a795c152fe28cad00ea26f3a442692"},
                {"type": "Phase4B6ReferencePairPromotionReady", "sha256": "e4a0ee4ce558cff963c196bf5dec16757166f99ed9d6b2975262ad75b9d7eb88", "bytes_sha256": "d02be16ab64c832cd8d5e71ef42642a8e4158ef1365107046a381ec4d579948e"},
                {"type": "Phase4B6ReferencePairPromotionCleanReplay", "sha256": "a9d55ae446ee4f4111d8123d37bd9fb658deb2c73f381280b85dbdabab26e926", "bytes_sha256": "72e84f6e5c5607922084ae11601514e0a4e8396e1dac25af3907301fcb982255"},
            ],
            "object_spec_hashes_in_order": [
                "f68b6dfe59df7b910f6aa06d8f08c2403ce38fe74305d14454e5918796448c0f",
                "f68b6dfe59df7b910f6aa06d8f08c2403ce38fe74305d14454e5918796448c0f",
                "f68b6dfe59df7b910f6aa06d8f08c2403ce38fe74305d14454e5918796448c0f",
                "f68b6dfe59df7b910f6aa06d8f08c2403ce38fe74305d14454e5918796448c0f",
                "dbcf04a3c5358d5c3a9b530b1f7b75f7a45d7097ffece5a4cf0877cf4e9fadb3",
                "dbcf04a3c5358d5c3a9b530b1f7b75f7a45d7097ffece5a4cf0877cf4e9fadb3",
            ],
            "public_live_replay_required": True,
        },
        "global_lsz_promotion": {
            "spec_path": "specs/phase4_global_difference_lsz_promotion_5pt.yaml",
            "spec_raw_sha256": "fc71e6bfbaacccb63cbd7079d354cd849e38347323bdd2bd74611b0013635917",
            "spec_scientific_sha256": "09ed95874f49e10273bc01663b10feb7ec1253f49bfaab9f632f464a989c9079",
            "module_path": "src/autobcj_minireplay/phase4_global_difference_lsz_promotion.py",
            "module_sha256": "b464418777b050e9b5e4265be24746dfaa0d3dc9b8f096f612f329a5d154f117",
            "cli_path": "scripts/build_phase4_global_difference_lsz_promotion.py",
            "cli_sha256": "8685708a9eb17b0bd863b6861206af4bd3469c10cb83b31728cc9cb523856c88",
            "formal_root": "artifacts/phase4-global-difference-lsz-promotion",
            "objects_in_order": [
                {"type": "Phase4GlobalDifferenceLSZGraphOriginProjector", "sha256": "711d77efbe12a5f573e1c5b5c3c6fc25ca42bed119a784ea58b8519ff439f4c3", "bytes_sha256": "0b7147f8bd9c7dab68c09a032ebc9a1d22fafea15112b21798736a425844725d"},
                {"type": "Phase4GlobalDifferenceLSZPilotCertificate", "sha256": "6326f500968889b9d7ad5094a3bbac44815357879b3cc9b152e113e0ed1fea84", "bytes_sha256": "a99feb231aefa2bbf103e648fb5f38ea754e388c1efb4d4e21ec0d2e8d9a6c05"},
                {"type": "Phase4GlobalDifferenceLSZPromotionReady", "sha256": "8c040d088c6e2ffa852bc583bf763bfc174eb36e2ec59164dbc767736453ac06", "bytes_sha256": "713c15d71ed34b3478947c77b65ad5a2ac019a9a3db3cb2a9dd269e4e3b51bd5"},
                {"type": "Phase4GlobalDifferenceLSZPromotionCleanReplay", "sha256": "5247b6ed1db1cec87f4e222598eb403c75d0f61f41a3a0fe39b13370b6cd9498", "bytes_sha256": "ec10f01301bd3aabfc53f71046679531c899b777f6ef48879de7033054189571"},
            ],
            "object_spec_hashes_in_order": [
                "ad8545283529cb88b3649bb4bd831153fb9e36ab2d578c16a27cc30d1aaaf634",
                "ad8545283529cb88b3649bb4bd831153fb9e36ab2d578c16a27cc30d1aaaf634",
                "09ed95874f49e10273bc01663b10feb7ec1253f49bfaab9f632f464a989c9079",
                "09ed95874f49e10273bc01663b10feb7ec1253f49bfaab9f632f464a989c9079",
            ],
            "public_live_replay_required": True,
        },
        "inventory_promotion": {
            "spec_path": "specs/phase4_delta_graph_source_inventory_blocker_promotion_5pt.yaml",
            "spec_raw_sha256": "f4e252f8b2c6c98777145452d54972315e08242b4c9a2a9ef0c718da496d539f",
            "spec_scientific_sha256": "c7eabaf425bd0623538660b59e68e9f3332a48e29d88d8039fc727a8861775e0",
            "module_path": "src/autobcj_minireplay/phase4_delta_graph_source_inventory_blocker_promotion.py",
            "module_sha256": "41b8ae5db84389bf9927186ac7f2647e19d22dd6c65ef5655bae94a3b5b7cd17",
            "cli_path": "scripts/build_phase4_delta_graph_source_inventory_blocker_promotion.py",
            "cli_sha256": "d6c55634b38b3e7bb3717cdac4cf32d69ce27081ff4a6d78aaffcc5972d93df0",
            "formal_root": "artifacts/phase4-delta-graph-source-inventory-blocker-promotion",
            "objects_in_order": [
                {"type": "Phase4DeltaGraphSourceInventoryExtensionTarget", "sha256": "63be3e29068fd579dd76d5a70db63f67fa432aa367aa372435334859ea5f8046", "bytes_sha256": "94aac67f42785694da2967ea7fa2d3047a3284838e44213718a5ff50a485044f"},
                {"type": "Phase4DeltaGraphSourceInventoryBlockerPromotionReady", "sha256": "0251a9e9310fe62b987bc25a6230350f8c3671092d729ec06a7662fba6313bbf", "bytes_sha256": "f4786ab295780567e2043f67749db2abd666715c6ef95d0d94bf125bf2c32c31"},
                {"type": "Phase4DeltaGraphSourceInventoryBlockerPromotionCleanReplay", "sha256": "54216afca5f7791bedaf5f573934397c04816f8a4f549de3fead8d33be479cae", "bytes_sha256": "d03734e903b50803ac16e169682efdf79f8f4a8f4e454a8ae8a92e49ecb583a5"},
            ],
            "object_spec_hashes_in_order": [
                "c7eabaf425bd0623538660b59e68e9f3332a48e29d88d8039fc727a8861775e0",
                "c7eabaf425bd0623538660b59e68e9f3332a48e29d88d8039fc727a8861775e0",
                "c7eabaf425bd0623538660b59e68e9f3332a48e29d88d8039fc727a8861775e0",
            ],
            "public_live_replay_required": True,
        },
        "kira_522_promotion": {
            "spec_path": "specs/phase4_symbolic_dynamic_kira_522_inventory_extension_promotion_5pt.yaml",
            "spec_raw_sha256": "f32a24cbc4ece19ca14256b1488c083cf8ea6bd5c6cbc118b93cc86f296017dd",
            "spec_scientific_sha256": "577a4604ca25593dab3833f1efdc7a93281fdd986b3dbeb5846ece10ee844295",
            "module_path": "src/autobcj_minireplay/phase4_symbolic_dynamic_kira_522_inventory_extension_promotion.py",
            "module_sha256": "57210cd7ffee4b6893af8f925a0f4b471fab180aa72366bb8634e5f4e0fc2f8c",
            "cli_path": "scripts/build_phase4_symbolic_dynamic_kira_522_inventory_extension_promotion.py",
            "cli_sha256": "e260a4c2171977f0594c9f4d23088ccbc5676f5f47758e209d2e53ff036ed854",
            "formal_root": "artifacts/phase4-symbolic-dynamic-kira-522-inventory-extension-promotion",
            "objects_in_order": [
                {"type": "Phase4SymbolicDynamicKira522RawEvidence", "sha256": "ff51c3a70542953137199d7b833951728e0cf7f8caba19de5c9d277bfed3d45f", "bytes_sha256": "f2afc39c222d2b946bbf3bc6be2b5d48aaeb61bc0859d59a4abdb1a0fb3c0031"},
                {"type": "Phase4SymbolicDynamicKira522ReductionTable", "sha256": "ef730c49c5371cd1f20d44e4f7a0ae2349a3b3d999a3c65d437c2c644798ab40", "bytes_sha256": "44cf8f56a905d37911b8b9d79be35c63b537ddcd7619b88243cfd79d48afeade"},
                {"type": "Phase4SymbolicDynamicKira522Certificate", "sha256": "833327e2ea6351f2c82ce843b5950a2ca9f28a2183213bd3316e930cbe6b60b3", "bytes_sha256": "3e1ec6434e46bbaf19d340a5638f9e12aa27fcc136eab79bd4d69325f9094380"},
                {"type": "Phase4SymbolicDynamicKira522InventoryExtensionPromotionReady", "sha256": "df6c60a24fd27abbadcca20988a8796467b5cd1b98769fc074d39a37d886f1cd", "bytes_sha256": "05ba5cc80d7800da6294a13f541c0c500e6719645e1a03eb5add9d5bafae7587"},
                {"type": "Phase4SymbolicDynamicKira522InventoryExtensionPromotionCleanReplay", "sha256": "ae76518c95f1d771dd911807af92efd544c5c2904be0e9df9d0147d8925b2605", "bytes_sha256": "83f6ff9c5d385e0558185e255812e70763c0e8f9544312858fe809b543fb984a"},
            ],
            "object_spec_hashes_in_order": [
                "f25939cb04b48f00c5e0dd7b19ac33a44e383bf9ea22775fd58a567dd7dc5c24",
                "f25939cb04b48f00c5e0dd7b19ac33a44e383bf9ea22775fd58a567dd7dc5c24",
                "f25939cb04b48f00c5e0dd7b19ac33a44e383bf9ea22775fd58a567dd7dc5c24",
                "577a4604ca25593dab3833f1efdc7a93281fdd986b3dbeb5846ece10ee844295",
                "577a4604ca25593dab3833f1efdc7a93281fdd986b3dbeb5846ece10ee844295",
            ],
            "public_live_replay_required": True,
        },
    }


def validate_stage_spec(spec: Mapping[str, Any], *, allow_draft: bool = False) -> None:
    _exact(
        spec,
        {
            "schema_version", "stage_id", "scope", "formal_upstreams",
            "pilot_core", "construction_profile", "matrix_contract",
            "reduction_contract", "witness_contract", "artifact_plan",
            "claim_boundary", "source_pins", "execution_gate",
        },
        "GF first-decision StageSpec",
    )
    if (
        spec.get("schema_version") != 1
        or spec.get("stage_id") != STAGE_ID
        or spec.get("scope")
        != "answer_blind_GF_source_and_11MI_first_nonzero_decision_only"
    ):
        raise Phase4P2GFFirstDecisionError("StageSpec identity changed")
    if spec["formal_upstreams"] != _expected_upstreams():
        raise Phase4P2GFFirstDecisionError("formal-upstream closure changed")
    for record in spec["formal_upstreams"].values():
        for prefix in ("spec", "module", "cli"):
            key = "spec_raw_sha256" if prefix == "spec" else f"{prefix}_sha256"
            if _sha(ROOT / record[f"{prefix}_path"]) != record[key]:
                raise Phase4P2GFFirstDecisionError(f"upstream {prefix} pin changed")
    pair_spec = pair_promotion.load_stage_spec()
    pair_promotion.validate_stage_spec(pair_spec)
    global_spec = global_promotion.load_stage_spec()
    global_promotion.validate_stage_spec(global_spec)
    inventory_spec = inventory_promotion.load_stage_spec()
    inventory_promotion.validate_stage_spec(inventory_spec)
    kira_spec = kira_promotion.load_stage_spec()
    kira_promotion.validate_stage_spec(kira_spec)
    sciences = (
        pair_promotion.stage_spec_hash(pair_spec),
        global_promotion.stage_spec_hash(global_spec),
        inventory_promotion.stage_spec_scientific_hash(inventory_spec),
        kira_promotion.stage_spec_hash(kira_spec),
    )
    expected_sciences = tuple(
        spec["formal_upstreams"][key]["spec_scientific_sha256"]
        for key in (
            "pair_promotion", "global_lsz_promotion",
            "inventory_promotion", "kira_522_promotion",
        )
    )
    if sciences != expected_sciences:
        raise Phase4P2GFFirstDecisionError("upstream scientific binding changed")

    core = spec["pilot_core"]
    expected_core = {
        "module_path": "src/autobcj_minireplay/phase4_delta_graph_source_matrix.py",
        "module_sha256": "51d86c44fcfc94b3395b0943bbdc90183379b49823905e8c141dee4f1a373e46",
        "reuse_only": ["_live_graph_assembly", "_point_payload", "_run_profiles", "_ring_endpoint", "_direct_delta_master_polynomial"],
        "old_472_payload_and_classification_forbidden": True,
        "delta_oracle_term_count": 14,
        "delta_oracle_coefficients_sha256": "8b54ea27dd1ce8b3aaa13ad68bf4c276477d64945dfee26778e21b0bd9927920",
        "live_lift_and_routing": {
            "graph_assembly_spec_path": "specs/graph_color_assembly_5pt.yaml",
            "graph_assembly_spec_raw_sha256": "7abfdcc10144b95fda1503663fd4af955b9954a21ce8885279239e176a216006",
            "graph_assembly_spec_scientific_sha256": "48e53856b2c6049df98a0ee58d175bb94346c716c16dcb7238ce4cc6469d2bb4",
            "graph_assembly_module_path": "src/autobcj_minireplay/graph_color_assembly.py",
            "graph_assembly_module_sha256": "ebad7569e3693055e5086e68239709bb379f3705065ebaafc83240b586fefb69",
            "graph_assembly_certificate_sha256": "63c460900b7fa417c3c07c3c4eb748b5b29ebe818225cd91f34a94bda428b5a1",
            "integrand_polynomial_module_path": "src/autobcj_minireplay/integrand_polynomial.py",
            "integrand_polynomial_module_sha256": "e15f7493ae8f2687c4025c80de4638d4953bdc196211d23d0cd6226cb5115bb2",
            "routing_module_path": "src/autobcj_minireplay/integrand_reduction_bridge.py",
            "routing_module_sha256": "48b17cf8810e006f79cb6c6fb7547174ea4b460c452c5295081d5531f27e15b6",
            "helicity_module_path": "src/autobcj_minireplay/helicity_kinematics.py",
            "helicity_module_sha256": "b770fa0d641d979adc9c489421791a35b164aa55269b789fbbe1314c987974ee",
            "descendant_lift_shape": [297, 120],
            "descendant_lift_rank": 120,
            "descendant_lift_nonzero_entries": 2772,
            "ring_channel_count": 12,
            "natural_ring_routing_required": True,
            "graph_origin_P_LSZ_precedes_scalarization": True,
        },
        "additional_direct_pins": {
            "current_formula_path": "src/autobcj_minireplay/current_formula.py",
            "current_formula_sha256": "7a3fd2c66ba268979f92604deba813673e6fbe327b7ee3bca3e63b9e15326715",
            "graph_registry_path": "src/autobcj_minireplay/graph_color_registry.py",
            "graph_registry_sha256": "575f85132633fd7c75c3a40424cee027d85728576598c353034bc37824ae7c25",
            "finite_field_path": "src/autobcj_minireplay/stage04i/finite_field.py",
            "finite_field_sha256": "10fcd5131c513c338c9d490f39b2dd463d8f9e9f9b6e6755c7e3d1c2e55b0de5",
            "symbolic_kira_path": "src/autobcj_minireplay/symbolic_dynamic_kira_reduction.py",
            "symbolic_kira_sha256": "d58eb246618a69c36dc91dec95910dfa2db1bd94f694005d408d4ab20efd7015",
            "dynamic_kira_path": "src/autobcj_minireplay/dynamic_kira_reduction.py",
            "dynamic_kira_sha256": "b624c8d880d68edff56094653dafd69aaa7380b7d7b0c9b2a223765dac30b54f",
        },
    }
    if core != expected_core:
        raise Phase4P2GFFirstDecisionError("pilot-core adapter changed")
    live = core["live_lift_and_routing"]
    for path_key, hash_key in (
        ("graph_assembly_spec_path", "graph_assembly_spec_raw_sha256"),
        ("graph_assembly_module_path", "graph_assembly_module_sha256"),
        ("integrand_polynomial_module_path", "integrand_polynomial_module_sha256"),
        ("routing_module_path", "routing_module_sha256"),
        ("helicity_module_path", "helicity_module_sha256"),
    ):
        if _sha(ROOT / live[path_key]) != live[hash_key]:
            raise Phase4P2GFFirstDecisionError(
                f"core source pin changed: {path_key}"
            )
    direct = core["additional_direct_pins"]
    for key, value in direct.items():
        if key.endswith("_path"):
            hash_key = key[:-5] + "_sha256"
            if _sha(ROOT / value) != direct[hash_key]:
                raise Phase4P2GFFirstDecisionError(f"core source pin changed: {key}")
    if _sha(ROOT / core["module_path"]) != core["module_sha256"]:
        raise Phase4P2GFFirstDecisionError("old pilot module pin changed")

    if spec["construction_profile"] != {
        "profile_id": "all_plus",
        "helicities": [1, 1, 1, 1, 1],
        "manifest_path": "artifacts/helicity-kinematics/artifacts/kinematics_point_manifest.json",
        "manifest_raw_sha256": "96d9a842752ba9631c7f7836af4a571f5aa2182244ddf70f65996cc8089ea00e",
        "manifest_content_sha256": "e8e644775766d0bc8c6a57858534eecd9a639954b1ec647181ff77fa68939f8c",
        "point_id": "seed-3101-sheet-positive",
        "prime": PRIME,
        "attempt": 1,
        "adjacent_invariants": INVARIANTS,
        "u_definition": "u=D_spin-2",
        "endpoints": list(ENDPOINTS),
        "same_version_point_or_prime_retry_forbidden": True,
    }:
        raise Phase4P2GFFirstDecisionError("construction profile changed")
    if _sha(ROOT / spec["construction_profile"]["manifest_path"]) != spec[
        "construction_profile"
    ]["manifest_raw_sha256"]:
        raise Phase4P2GFFirstDecisionError("construction manifest raw pin changed")
    if spec["matrix_contract"] != {
        "ring_order": list(RING_ORDER),
        "shape": [12, 2, 522, 3],
        "route_order": ["strict", "B6", "direct_delta"],
        "ordered_inventory_count": 522,
        "ordered_inventory_sha256": COMBINED_522_SHA256,
        "symbolic_zero_count": 296,
        "ordinary_nonzero_count": 226,
        "coverage_precedes_classification": True,
        "coverage_scope": "per_ring_union_of_E0_and_E1_pre_cancellation_support",
        "required_coverage_checks": 12,
        "retain_522_zero_filled_rows_at_each_endpoint": True,
        "per_source_difference_identity": "C_strict-C_B6=C_direct_delta",
        "required_source_identity_checks": 12528,
    }:
        raise Phase4P2GFFirstDecisionError("source-matrix contract changed")
    if spec["reduction_contract"] != {
        "table_basis": "exact_shifted_scalar_5pt_v2",
        "master_order": list(SHIFTED_MASTER_ORDER),
        "shape": [12, 2, 11, 3],
        "coefficient_field": "GF(1000033)(d)",
        "specialize_s12_s23_s34_s45_s51_retain_d": True,
        "scalar_denominator_checks": 158,
        "specialized_table_denominator_checks": 677,
        "unique_canonical_expression_specializations": 327,
        "independent_route_reductions": 3,
        "canonical_normalization": "gcd_cancel_then_monic_denominator",
        "reduced_difference_identity": "C_strict-C_B6=C_direct_delta",
        "required_reduced_identity_checks": 264,
    }:
        raise Phase4P2GFFirstDecisionError("reduction contract changed")
    if spec["witness_contract"] != {
        "answer_blind": True,
        "ring_order": list(RING_ORDER),
        "helicity_profile_order": ["all_plus"],
        "D_spin_endpoint_order": ["E0", "E1"],
        "master_scan_order": list(WITNESS_MASTER_ORDER),
        "nonzero_definition": "canonical_numerator_polynomial_in_d_is_nonzero",
        "scan_only_after_full_source_and_reduced_identities": True,
        "nonzero_implication": "exact_good_reduction_nonzero_implies_characteristic_zero_rational_nonidentity",
        "all_zero_action": "emit_profile_expansion_blocker_no_P0_claim",
        "no_next_witness_or_profile_in_same_version": True,
    }:
        raise Phase4P2GFFirstDecisionError("witness contract changed")
    if spec["artifact_plan"] != {
        "formal_root": "artifacts/phase4-p2-gf-first-decision",
        "object_order": ["input_freeze", "source_matrix", "reduced_matrix", "decision", "READY", "clean"],
        "formal_object_count": 6,
        "decision_type_answer_dependent": [WITNESS_TYPE, BLOCKER_TYPE],
        "content_addressed_create_once": True,
        "root_last": True,
    }:
        raise Phase4P2GFFirstDecisionError("artifact plan changed")
    if spec["claim_boundary"] != {
        "status": READY_STATUS,
        "GF_first_decision_complete": True,
        "exact_Q_started": False,
        "MI_evaluated": False,
        "P0": False,
        "P1": False,
        "P2": False,
        "integration_complete": False,
        "strict_and_B6_prescription_equivalence": False,
        "scientific_full_numerator_certificate": False,
    }:
        raise Phase4P2GFFirstDecisionError("claim boundary changed")
    pins = spec["source_pins"]
    _exact(pins, {"module_path", "module_sha256", "cli_path", "cli_sha256", "test_path", "test_sha256", "artifact_dag_path", "artifact_dag_sha256"}, "source pins")
    for prefix in ("module", "cli", "test", "artifact_dag"):
        expected = pins[f"{prefix}_sha256"]
        if expected == "DRAFT":
            if not allow_draft:
                raise RegistrationPending(f"{prefix} pin is DRAFT")
        elif _sha(ROOT / pins[f"{prefix}_path"]) != expected:
            raise Phase4P2GFFirstDecisionError(f"successor {prefix} pin changed")
    gate = spec["execution_gate"]
    _exact(gate, {"no_store_live_proof_registered", "registered_input_sha256", "registered_source_matrix_sha256", "registered_reduced_matrix_sha256", "registered_decision_type", "registered_decision_sha256", "registered_READY_sha256", "registered_clean_sha256", "formal_artifact_write_authorized", "profile_parallel_workers", "table_specialization_workers", "reduction_parallel_workers", "upstream_replays_parallel"}, "execution gate")
    for key in ("registered_input_sha256", "registered_source_matrix_sha256", "registered_reduced_matrix_sha256", "registered_decision_sha256", "registered_READY_sha256", "registered_clean_sha256"):
        value = gate[key]
        if value == "DRAFT":
            if not allow_draft:
                raise RegistrationPending(f"{key} is DRAFT")
        elif not isinstance(value, str) or len(value) != 64:
            raise Phase4P2GFFirstDecisionError(f"{key} changed")
    if gate["registered_decision_type"] == "DRAFT":
        if not allow_draft:
            raise RegistrationPending("decision type is DRAFT")
    elif gate["registered_decision_type"] not in (WITNESS_TYPE, BLOCKER_TYPE):
        raise Phase4P2GFFirstDecisionError("registered decision type changed")
    if (
        gate["profile_parallel_workers"] != 12
        or gate["table_specialization_workers"] != 12
        or gate["reduction_parallel_workers"] != 12
        or gate["upstream_replays_parallel"] is not True
    ):
        raise Phase4P2GFFirstDecisionError("execution resource policy changed")
    if gate["formal_artifact_write_authorized"] is True and gate["no_store_live_proof_registered"] is not True:
        raise Phase4P2GFFirstDecisionError("formal authorization precedes registration")
    if gate["formal_artifact_write_authorized"] is not True and DEFAULT_OUTPUT_ROOT.exists():
        raise Phase4P2GFFirstDecisionError("unauthorized formal successor root exists")


@dataclass(frozen=True)
class FormalInputs:
    roots: Mapping[str, Path]
    paths: Mapping[str, tuple[Path, ...]]
    artifacts: Mapping[str, tuple[Mapping[str, Any], ...]]
    snapshots: Mapping[str, tuple[tuple[str, int, int, str], ...]]


@dataclass(frozen=True)
class UpstreamLiveProof:
    capability: object
    results: Mapping[str, Mapping[str, Any]]
    before: Mapping[str, tuple[tuple[str, int, int, str], ...]]
    after: Mapping[str, tuple[tuple[str, int, int, str], ...]]
    inventory_scratch_before: tuple[tuple[str, int, int, str], ...]
    inventory_scratch_after: tuple[tuple[str, int, int, str], ...]


@dataclass(frozen=True)
class ScientificResult:
    input_payload: Mapping[str, Any]
    source_payload: Mapping[str, Any]
    reduced_payload: Mapping[str, Any]
    decision_type: str
    decision_payload: Mapping[str, Any]


def _root_paths(record: Mapping[str, Any]) -> tuple[Path, tuple[Path, ...]]:
    root = (ROOT / record["formal_root"]).resolve(strict=True)
    paths = tuple(
        root / row["type"] / f"{row['sha256']}.json"
        for row in record["objects_in_order"]
    )
    return root, paths


def _snapshot_root(
    root: Path, paths: Sequence[Path], rows: Sequence[Mapping[str, Any]], label: str
) -> tuple[tuple[str, int, int, str], ...]:
    actual = sorted(path for path in root.rglob("*") if path.is_file())
    if actual != sorted(paths):
        raise Phase4P2GFFirstDecisionError(f"{label} formal inventory changed")
    records = []
    for path, expected in zip(paths, rows):
        raw = _sha(path)
        if raw != expected["bytes_sha256"]:
            raise Phase4P2GFFirstDecisionError(f"{label} serialized bytes changed")
        stat = path.stat()
        records.append(
            (str(path.relative_to(root)), stat.st_size, stat.st_mtime_ns, raw)
        )
    mtimes = [record[2] for record in records]
    if not all(left < right for left, right in zip(mtimes, mtimes[1:])):
        raise Phase4P2GFFirstDecisionError(f"{label} root-last mtime order changed")
    return tuple(records)


def _load_formal_inputs(spec: Mapping[str, Any]) -> FormalInputs:
    roots: dict[str, Path] = {}
    paths_by_name: dict[str, tuple[Path, ...]] = {}
    artifacts_by_name: dict[str, tuple[Mapping[str, Any], ...]] = {}
    snapshots: dict[str, tuple[tuple[str, int, int, str], ...]] = {}
    for name, record in spec["formal_upstreams"].items():
        root, paths = _root_paths(record)
        rows = record["objects_in_order"]
        snapshot = _snapshot_root(root, paths, rows, name)
        artifacts = tuple(
            read_artifact(path, expected_content_hash=row["sha256"])
            for path, row in zip(paths, rows)
        )
        if [artifact["artifact_type"] for artifact in artifacts] != [
            row["type"] for row in rows
        ]:
            raise Phase4P2GFFirstDecisionError(f"{name} artifact types changed")
        if [artifact["spec_hash"] for artifact in artifacts] != record[
            "object_spec_hashes_in_order"
        ]:
            raise Phase4P2GFFirstDecisionError(f"{name} spec binding changed")
        roots[name] = root
        paths_by_name[name] = paths
        artifacts_by_name[name] = artifacts
        snapshots[name] = snapshot

    pair = artifacts_by_name["pair_promotion"]
    global_lsz = artifacts_by_name["global_lsz_promotion"]
    inventory = artifacts_by_name["inventory_promotion"]
    kira = artifacts_by_name["kira_522_promotion"]
    if (
        pair[4]["payload"].get("status") != pair_promotion.STATUS
        or pair[5]["payload"].get("READY_sha256") != pair[4]["content_hash"]
        or pair[4]["payload"].get("claim_boundary", {}).get("P2") is not False
        or global_lsz[2]["payload"].get("status") != global_promotion.STATUS
        or global_lsz[3]["payload"].get("READY_sha256")
        != global_lsz[2]["content_hash"]
        or global_lsz[2]["payload"].get("claim_boundary", {}).get("P2") is not False
        or inventory[1]["payload"].get("target_sha256")
        != inventory[0]["content_hash"]
        or inventory[2]["payload"].get("ready_sha256")
        != inventory[1]["content_hash"]
        or inventory[0]["payload"]["future_522_inventory_commitment"].get(
            "ordered_exponents_sha256"
        )
        != COMBINED_522_SHA256
        or kira[3]["payload"].get("source_table_sha256")
        != kira[1]["content_hash"]
        or kira[4]["payload"].get("READY_sha256") != kira[3]["content_hash"]
        or kira[3]["payload"].get("claim_boundary", {}).get("P2") is not False
    ):
        raise Phase4P2GFFirstDecisionError("formal upstream READY/clean lineage changed")
    return FormalInputs(roots, paths_by_name, artifacts_by_name, snapshots)


def _inventory_scratch_paths(root: Path) -> tuple[Path, ...]:
    record = _expected_upstreams()["inventory_promotion"]
    return tuple(
        root / row["type"] / f"{row['sha256']}.json"
        for row in record["objects_in_order"]
    )


def _inventory_scratch_snapshot(
    root: str | Path,
) -> tuple[tuple[str, int, int, str], ...]:
    path = Path(root).resolve(strict=True)
    tmp = Path("/tmp").resolve()
    if path != tmp and tmp not in path.parents:
        raise Phase4P2GFFirstDecisionError("inventory scratch root must be under /tmp")
    record = _expected_upstreams()["inventory_promotion"]
    return _snapshot_root(
        path,
        _inventory_scratch_paths(path),
        record["objects_in_order"],
        "inventory scratch",
    )


def _start_replays(
    *,
    pair_source_scratch_root: str | Path,
    global_source_scratch_root: str | Path,
    inventory_source_scratch_root: str | Path,
    kira_source_scratch_root: str | Path,
) -> dict[str, subprocess.Popen[str]]:
    commands = {
        "pair_promotion": [
            sys.executable,
            str(ROOT / "scripts/build_phase4_b6_reference_pair_promotion.py"),
            "--replay-ready",
            "e4a0ee4ce558cff963c196bf5dec16757166f99ed9d6b2975262ad75b9d7eb88",
            "--source-scratch-root",
            str(Path(pair_source_scratch_root).resolve(strict=True)),
        ],
        "global_lsz_promotion": [
            sys.executable,
            str(ROOT / "scripts/build_phase4_global_difference_lsz_promotion.py"),
            "--replay-ready",
            "8c040d088c6e2ffa852bc583bf763bfc174eb36e2ec59164dbc767736453ac06",
            "--source-scratch-root",
            str(Path(global_source_scratch_root).resolve(strict=True)),
            "--pair-source-scratch-root",
            str(Path(pair_source_scratch_root).resolve(strict=True)),
        ],
        "inventory_promotion": [
            sys.executable,
            str(
                ROOT
                / "scripts/build_phase4_delta_graph_source_inventory_blocker_promotion.py"
            ),
            "--replay-scratch",
            "0251a9e9310fe62b987bc25a6230350f8c3671092d729ec06a7662fba6313bbf",
            "--artifact-root",
            str(Path(inventory_source_scratch_root).resolve(strict=True)),
        ],
        "kira_522_promotion": [
            sys.executable,
            str(
                ROOT
                / "scripts/build_phase4_symbolic_dynamic_kira_522_inventory_extension_promotion.py"
            ),
            "--replay-ready",
            "df6c60a24fd27abbadcca20988a8796467b5cd1b98769fc074d39a37d886f1cd",
            "--source-scratch-root",
            str(Path(kira_source_scratch_root).resolve(strict=True)),
        ],
    }
    environment = dict(os.environ)
    environment["PYTHONPATH"] = str(ROOT / "src")
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    return {
        name: subprocess.Popen(
            command,
            cwd=ROOT,
            env=environment,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        for name, command in commands.items()
    }


def _terminate_replays(processes: Mapping[str, subprocess.Popen[str]]) -> None:
    for process in processes.values():
        if process.poll() is None:
            process.terminate()
    for process in processes.values():
        if process.poll() is None:
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()


def _collect_replays(
    processes: Mapping[str, subprocess.Popen[str]],
) -> dict[str, dict[str, Any]]:
    results = {}
    for name, process in processes.items():
        stdout, stderr = process.communicate()
        if process.returncode:
            _terminate_replays(processes)
            raise Phase4P2GFFirstDecisionError(
                f"{name} public replay failed: {stderr.strip()}"
            )
        try:
            parsed = json.loads(stdout)
        except json.JSONDecodeError as exc:
            raise Phase4P2GFFirstDecisionError(
                f"{name} public replay emitted invalid JSON"
            ) from exc
        if not isinstance(parsed, dict):
            raise Phase4P2GFFirstDecisionError(f"{name} replay result changed")
        results[name] = parsed
    return results


def _validate_replay_results(results: Mapping[str, Mapping[str, Any]]) -> None:
    pair = results["pair_promotion"]
    global_lsz = results["global_lsz_promotion"]
    inventory = results["inventory_promotion"]
    kira = results["kira_522_promotion"]
    if (
        pair.get("READY_sha256")
        != "e4a0ee4ce558cff963c196bf5dec16757166f99ed9d6b2975262ad75b9d7eb88"
        or pair.get("clean_sha256")
        != "a9d55ae446ee4f4111d8123d37bd9fb658deb2c73f381280b85dbdabab26e926"
        or pair.get("artifact_write_count") != 0
        or pair.get("formal_bytes_and_mtimes_unchanged") is not True
        or global_lsz.get("READY_sha256")
        != "8c040d088c6e2ffa852bc583bf763bfc174eb36e2ec59164dbc767736453ac06"
        or global_lsz.get("clean_sha256")
        != "5247b6ed1db1cec87f4e222598eb403c75d0f61f41a3a0fe39b13370b6cd9498"
        or global_lsz.get("artifact_write_count") != 0
        or global_lsz.get("formal_bytes_and_mtimes_unchanged") is not True
        or inventory.get("target_sha256")
        != "63be3e29068fd579dd76d5a70db63f67fa432aa367aa372435334859ea5f8046"
        or inventory.get("ready_sha256")
        != "0251a9e9310fe62b987bc25a6230350f8c3671092d729ec06a7662fba6313bbf"
        or inventory.get("clean_replay_sha256")
        != "54216afca5f7791bedaf5f573934397c04816f8a4f549de3fead8d33be479cae"
        or inventory.get("formal_CAS_written") is not False
        or kira.get("READY_sha256")
        != "df6c60a24fd27abbadcca20988a8796467b5cd1b98769fc074d39a37d886f1cd"
        or kira.get("clean_sha256")
        != "ae76518c95f1d771dd911807af92efd544c5c2904be0e9df9d0147d8925b2605"
        or kira.get("artifact_write_count") != 0
        or kira.get("all_five_stored_objects_byte_identical") is not True
    ):
        raise Phase4P2GFFirstDecisionError("a public formal-upstream replay changed")


def _replay_proof(
    inputs: FormalInputs,
    results: Mapping[str, Mapping[str, Any]],
    inventory_scratch_before: tuple[tuple[str, int, int, str], ...],
    inventory_source_scratch_root: str | Path,
) -> UpstreamLiveProof:
    _validate_replay_results(results)
    after = {}
    for name, record in _expected_upstreams().items():
        after[name] = _snapshot_root(
            inputs.roots[name], inputs.paths[name], record["objects_in_order"], name
        )
        if after[name] != inputs.snapshots[name]:
            raise Phase4P2GFFirstDecisionError(
                f"{name} public replay modified formal bytes, sizes, or mtimes"
            )
    inventory_scratch_after = _inventory_scratch_snapshot(
        inventory_source_scratch_root
    )
    if inventory_scratch_after != inventory_scratch_before:
        raise Phase4P2GFFirstDecisionError(
            "inventory public replay modified scratch bytes, sizes, or mtimes"
        )
    return UpstreamLiveProof(
        _CAPABILITY,
        results,
        inputs.snapshots,
        after,
        inventory_scratch_before,
        inventory_scratch_after,
    )


def _require_proof(value: Any) -> UpstreamLiveProof:
    if not isinstance(value, UpstreamLiveProof) or value.capability is not _CAPABILITY:
        raise Phase4P2GFFirstDecisionError(
            "READY requires four concrete public formal-upstream live replays"
        )
    if value.before != value.after or value.inventory_scratch_before != value.inventory_scratch_after:
        raise Phase4P2GFFirstDecisionError("live-replay snapshots changed")
    _validate_replay_results(value.results)
    return value


def _ordered_inventory(
    spec: Mapping[str, Any], inputs: FormalInputs
) -> tuple[list[dict[str, Any]], list[Mapping[str, Any]]]:
    target = inputs.artifacts["inventory_promotion"][0]
    table = inputs.artifacts["kira_522_promotion"][1]
    table_payload = table["payload"]
    rows = table_payload["rows"]
    if (
        table_payload.get("coefficient_field")
        != "Frac(Q[d,s12,s23,s34,s45,s51])"
        or table_payload.get("dimension_symbol_preserved") is not True
        or table_payload.get("bases", {}).get("shifted_master_ids")
        != list(SHIFTED_MASTER_ORDER)
        or table_payload.get("source_coverage", {}).get("source_count") != 522
        or table_payload.get("source_coverage", {}).get("symbolic_zero_count") != 296
        or table_payload.get("source_coverage", {}).get("ordinary_nonzero_count")
        != 226
        or table_payload.get("source_coverage", {}).get("ordered_exponents_sha256")
        != COMBINED_522_SHA256
        or len(rows) != 522
        or [row.get("source_ordinal") for row in rows] != list(range(522))
    ):
        raise Phase4P2GFFirstDecisionError("formal 522 table coverage changed")
    indices = [tuple(int(value) for value in row["indices"]) for row in rows]
    if (
        indices != sorted(indices)
        or len(set(indices)) != 522
        or canonical_json_hash([list(row) for row in indices])
        != COMBINED_522_SHA256
    ):
        raise Phase4P2GFFirstDecisionError("ordered 522 table indices changed")

    base_path = ROOT / "artifacts/amplitude-profile-integrand-family/AmplitudeProfileIntegrandFamilyData.json"
    base = read_artifact(base_path, expected_content_hash=FROZEN_DATA_SHA256)
    point = next(
        row
        for row in base["payload"]["point_families"]
        if row["point_id"] == spec["construction_profile"]["point_id"]
    )
    frozen = [
        tuple(int(value) for value in row)
        for row in point["regular_source_exponent_union"]["union_exponents_a1_to_a5"]
    ]
    extension_records = target["payload"]["ordered_50_row_extension_target"][
        "records"
    ]
    extension = [
        tuple(int(value) for value in row["powers_a1_to_a5"])
        for row in extension_records
    ]
    if (
        len(frozen) != 472
        or canonical_json_hash([list(row) for row in frozen]) != FROZEN_472_SHA256
        or len(extension) != 50
        or canonical_json_hash([list(row) for row in extension]) != OUTSIDE_50_SHA256
        or set(frozen) & set(extension)
        or sorted(set(frozen) | set(extension)) != indices
    ):
        raise Phase4P2GFFirstDecisionError("formal 472 union ordered-50 inventory changed")
    records = []
    for row in rows:
        records.append(
            {
                "source_ordinal": row["source_ordinal"],
                "indices": list(row["indices"]),
                "topology": row["topology"],
                "inventory_origin": row["inventory_origin"],
                "symbolic_zero": row["symbolic_zero"],
            }
        )
    if (
        sum(record["symbolic_zero"] for record in records) != 296
        or sum(not record["symbolic_zero"] for record in records) != 226
        or sum(record["inventory_origin"] == "PROMOTED_OUTSIDE_50" for record in records)
        != 50
    ):
        raise Phase4P2GFFirstDecisionError("522 classification changed")
    return records, rows


def _pilot_adapter(spec: Mapping[str, Any]) -> dict[str, Any]:
    profile = spec["construction_profile"]
    return {
        "live_lift_and_routing": dict(spec["pilot_core"]["live_lift_and_routing"]),
        "profile_schedule": {
            "construction_point_manifest_path": profile["manifest_path"],
            "construction_point_manifest_sha256": profile["manifest_content_sha256"],
            "construction_point_id": profile["point_id"],
            "fresh_holdouts": [],
        },
        "execution": {
            "profile_parallel_workers": spec["execution_gate"][
                "profile_parallel_workers"
            ]
        },
    }


def _point_invariants(point_payload: Mapping[str, Any]) -> dict[str, int]:
    pair_values = {
        tuple(record["legs"]): int(record["s_ij"])
        for record in point_payload["kinematic_audit"]["pair_relations"]
    }
    return {
        "s12": pair_values[(1, 2)],
        "s23": pair_values[(2, 3)],
        "s34": pair_values[(3, 4)],
        "s45": pair_values[(4, 5)],
        "s51": pair_values[(1, 5)],
    }


def _build_source_matrix(
    spec: Mapping[str, Any],
    inputs: FormalInputs,
    inventory_records: Sequence[Mapping[str, Any]],
) -> tuple[dict[str, Any], dict[str, list[list[tuple[int, ...]]]], dict[str, Any]]:
    adapter = _pilot_adapter(spec)
    pair_artifacts = inputs.artifacts["pair_promotion"]
    global_artifacts = inputs.artifacts["global_lsz_promotion"]
    pair = {"target": pair_artifacts[1], "vectors": pair_artifacts[2]}
    global_lsz = {"projector": global_artifacts[0]}
    assembly, registry = pilot._live_graph_assembly(adapter)
    point_payload = pilot._point_payload(adapter)
    if (
        point_payload.get("point_id") != spec["construction_profile"]["point_id"]
        or point_payload.get("prime") != PRIME
        or point_payload.get("attempt") != 1
        or _point_invariants(point_payload) != INVARIANTS
        or point_payload.get("kinematic_audit", {}).get("passed") is not True
    ):
        raise Phase4P2GFFirstDecisionError("frozen construction point changed")

    strict_records = assembly["payload"]["static_assembly"]["coefficient_records"]
    reference_records = pair["target"]["payload"]["reference_coefficients"]
    delta_records = [
        {"name": name, "numerator": numerator, "denominator": denominator}
        for name, _a, _b, _c, numerator, denominator in pilot.DELTA_Q_ORACLE_TERMS
    ]
    scalar_records = [*strict_records, *reference_records, *delta_records]
    if len(scalar_records) != 158 or any(
        int(row["denominator"]) % PRIME == 0 for row in scalar_records
    ):
        raise Phase4P2GFFirstDecisionError("scalar denominator audit failed")
    pilot._validate_coefficient_paths(assembly, pair)

    construction, holdouts = pilot._run_profiles(
        adapter, assembly, registry, pair, global_lsz, point_payload
    )
    if holdouts or [row["ring_id"] for row in construction] != list(RING_ORDER):
        raise Phase4P2GFFirstDecisionError("construction ring order changed")
    source_indices = [tuple(record["indices"]) for record in inventory_records]
    source_set = set(source_indices)
    weights: dict[str, list[list[tuple[int, ...]]]] = {
        route: [] for route in ("strict", "B6", "direct_delta")
    }
    ring_payloads = []
    source_identity_checks = 0
    graph_identity_checks = 0
    all_coverage_closed = True
    for ring_index, ring in enumerate(construction):
        endpoint_payloads = []
        route_ring_values = {route: [] for route in weights}
        endpoints = ring["endpoints"]
        if [endpoint["u"] for endpoint in endpoints] != [0, 1]:
            raise Phase4P2GFFirstDecisionError("endpoint order changed")
        endpoint_union = set().union(
            *(set(endpoint["complete_pre_cancellation_support"]) for endpoint in endpoints)
        )
        outside_union = sorted(endpoint_union - source_set)
        missing_union = sorted(source_set - endpoint_union)
        coverage_closed = endpoint_union == source_set and len(endpoint_union) == 522
        all_coverage_closed = all_coverage_closed and coverage_closed
        if not coverage_closed:
            raise Phase4P2GFFirstDecisionError(
                "522 ring endpoint-union coverage changed at "
                f"{ring['ring_id']}: observed={len(endpoint_union)}, "
                f"outside={len(outside_union)}, missing={len(missing_union)}, "
                f"observed_sha256={canonical_json_hash([list(row) for row in sorted(endpoint_union)])}, "
                f"outside_first={list(outside_union[0]) if outside_union else None}, "
                f"missing_first={list(missing_union[0]) if missing_union else None}"
            )
        for endpoint_index, endpoint in enumerate(endpoints):
            observed = set(endpoint["complete_pre_cancellation_support"])
            outside = sorted(observed - source_set)
            if outside:
                raise Phase4P2GFFirstDecisionError(
                    "endpoint source support escaped frozen 522 at "
                    f"{ring['ring_id']}/u{endpoint['u']}: "
                    f"outside={len(outside)}, outside_first={list(outside[0])}"
                )
            for route in weights:
                aggregate_keys = set(endpoint["aggregate_maps"][route])
                if not aggregate_keys <= observed or not aggregate_keys <= source_set:
                    escaped = sorted(aggregate_keys - (observed & source_set))
                    raise Phase4P2GFFirstDecisionError(
                        f"{route} aggregate map escaped declared endpoint support: "
                        f"{ring['ring_id']}/u{endpoint['u']}, "
                        f"first={list(escaped[0]) if escaped else None}"
                    )
            route_vectors: dict[str, tuple[int, ...]] = {}
            for route in weights:
                vector = tuple(
                    int(endpoint["aggregate_maps"][route].get(indices, 0)) % PRIME
                    for indices in source_indices
                )
                route_vectors[route] = vector
                route_ring_values[route].append(vector)
            rows = []
            for source_ordinal in range(522):
                strict_value = route_vectors["strict"][source_ordinal]
                b6_value = route_vectors["B6"][source_ordinal]
                delta_value = route_vectors["direct_delta"][source_ordinal]
                if (strict_value - b6_value - delta_value) % PRIME:
                    raise Phase4P2GFFirstDecisionError(
                        "per-source GF difference identity failed"
                    )
                source_identity_checks += 1
                rows.append(
                    {
                        "source_ordinal": source_ordinal,
                        "strict": strict_value,
                        "B6": b6_value,
                        "direct_delta": delta_value,
                    }
                )
            graph_identity_checks += int(endpoint["projected_graph_identity_check_count"])
            endpoint_payloads.append(
                {
                    **dict(ENDPOINTS[endpoint_index]),
                    "coverage_count": len(observed),
                    "coverage_sha256": canonical_json_hash(
                        [list(row) for row in sorted(observed)]
                    ),
                    "coverage_is_subset_of_frozen_522": True,
                    "rows": rows,
                    "rows_sha256": canonical_json_hash(rows),
                    "route_vector_sha256s": {
                        route: canonical_json_hash(list(vector))
                        for route, vector in route_vectors.items()
                    },
                    "aggregate_map_sha256s": endpoint["aggregate_map_sha256s"],
                    "retained_graph_count": endpoint["retained_graph_count"],
                    "projected_external_graph_count": endpoint[
                        "projected_external_graph_count"
                    ],
                    "projected_graph_identity_check_count": endpoint[
                        "projected_graph_identity_check_count"
                    ],
                    "strict_minus_B6_equals_direct_delta_for_all_522_sources": True,
                }
            )
        for route in weights:
            weights[route].append(route_ring_values[route])
        ring_payloads.append(
            {
                "ring_index": ring_index,
                "ring_id": ring["ring_id"],
                "endpoint_union_count": len(endpoint_union),
                "endpoint_union_sha256": canonical_json_hash(
                    [list(row) for row in sorted(endpoint_union)]
                ),
                "endpoint_union_exactly_covers_frozen_522": True,
                "endpoints": endpoint_payloads,
            }
        )
    if (
        not all_coverage_closed
        or source_identity_checks != 12_528
        or graph_identity_checks != 1_344
        or any(
            endpoint["retained_graph_count"] != 31
            or endpoint["projected_external_graph_count"] != 25
            for ring in construction
            for endpoint in ring["endpoints"]
        )
    ):
        raise Phase4P2GFFirstDecisionError("full source-matrix audit count changed")
    negative = construction[0]["endpoints"][1]["negative_controls"]
    if not negative or negative.get("all_failed_closed") is not True:
        raise Phase4P2GFFirstDecisionError("pilot-core negative controls changed")
    source_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": "PHASE4_P2_GF_THREE_ROUTE_522_SOURCE_MATRIX_VERIFIED",
        "field": f"GF({PRIME})",
        "profile_id": "all_plus",
        "u_definition": "u=D_spin-2",
        "shape": [12, 2, 522, 3],
        "route_order": ["strict", "B6", "direct_delta"],
        "ring_order": list(RING_ORDER),
        "ordered_inventory_count": 522,
        "ordered_inventory_sha256": COMBINED_522_SHA256,
        "coverage_preceded_classification": True,
        "coverage_ring_union_check_count": 12,
        "all_12_ring_endpoint_unions_exactly_cover_522": True,
        "classification": {
            "symbolic_zero_count": sum(
                bool(record["symbolic_zero"]) for record in inventory_records
            ),
            "ordinary_nonzero_count": sum(
                not bool(record["symbolic_zero"]) for record in inventory_records
            ),
            "classification_source": "formal_522_Kira_table_after_exact_coverage",
        },
        "rings": ring_payloads,
        "rings_sha256": canonical_json_hash(ring_payloads),
        "per_source_difference_identity_check_count": source_identity_checks,
        "all_source_identities_strict_minus_B6_equals_direct_delta": True,
        "projected_graph_identity_check_count": graph_identity_checks,
        "negative_controls": negative,
        "all_negative_controls_failed_closed": True,
        "old_472_matrix_payload_used": False,
        "exact_Q_started": False,
        "P0": False,
        "P1": False,
        "P2": False,
    }
    scalar_audit = {
        "prime": PRIME,
        "prime_verified": bool(sp.isprime(PRIME)),
        "strict_scalar_denominator_count": len(strict_records),
        "B6_scalar_denominator_count": len(reference_records),
        "direct_delta_scalar_denominator_count": len(delta_records),
        "scalar_denominator_check_count": len(scalar_records),
        "all_scalar_denominators_nonzero_mod_prime": True,
        "strict_records_sha256": canonical_json_hash(strict_records),
        "B6_records_sha256": canonical_json_hash(reference_records),
        "direct_delta_records_sha256": canonical_json_hash(delta_records),
    }
    return source_payload, weights, scalar_audit


def _specialize_expression_worker(
    expression: str,
) -> tuple[str, numeric.GFRational]:
    return (
        expression,
        symbolic._serialized_canonical_rational(expression).specialize(
            prime=PRIME, invariants=INVARIANTS
        ),
    )


def _specialized_table(
    table_rows: Sequence[Mapping[str, Any]], *, workers: int = 12
) -> tuple[list[dict[str, numeric.GFRational]], dict[str, Any]]:
    if workers < 1 or workers > 12:
        raise Phase4P2GFFirstDecisionError("table specialization worker count changed")
    shifted: list[dict[str, numeric.GFRational]] = []
    same_checks = 0
    shifted_checks = 0
    expressions = []
    seen = set()
    for row in table_rows:
        for field in ("same_D_terms", "shifted_terms"):
            for term in row[field]:
                expression = term["coefficient"]["canonical_expression"]
                if expression not in seen:
                    seen.add(expression)
                    expressions.append(expression)
    if len(expressions) != 327:
        raise Phase4P2GFFirstDecisionError("unique table expression count changed")
    if workers == 1:
        specialized = [_specialize_expression_worker(value) for value in expressions]
    else:
        with mp.get_context("fork").Pool(processes=workers) as pool:
            specialized = pool.map(_specialize_expression_worker, expressions)
    cache = dict(specialized)

    for row in table_rows:
        for term in row["same_D_terms"]:
            coefficient = cache[term["coefficient"]["canonical_expression"]]
            if coefficient.denominator == (0,):
                raise Phase4P2GFFirstDecisionError(
                    "same-D table denominator specialized to zero"
                )
            same_checks += 1
        shifted_row = {}
        for term in row["shifted_terms"]:
            master = term["target_master"]
            if master in shifted_row:
                raise Phase4P2GFFirstDecisionError("shifted table repeats a master")
            coefficient = cache[term["coefficient"]["canonical_expression"]]
            if coefficient.denominator == (0,):
                raise Phase4P2GFFirstDecisionError(
                    "shifted table denominator specialized to zero"
                )
            shifted_row[master] = coefficient
            shifted_checks += 1
        shifted.append(shifted_row)
    if (same_checks, shifted_checks, len(cache)) != (336, 341, 327):
        raise Phase4P2GFFirstDecisionError("formal table nonempty component count changed")
    shifted_payload = [
        [
            {"target_master": master, "coefficient": row[master].payload()}
            for master in SHIFTED_MASTER_ORDER
            if master in row
        ]
        for row in shifted
    ]
    return shifted, {
        "same_D_denominator_checks": same_checks,
        "shifted_denominator_checks": shifted_checks,
        "specialized_table_denominator_check_count": same_checks + shifted_checks,
        "unique_canonical_expression_specialization_count": len(cache),
        "duplicate_expressions_reused_from_deterministic_cache": 350,
        "table_specialization_workers": workers,
        "specialized_shifted_table_sha256": canonical_json_hash(shifted_payload),
        "all_specialized_denominator_polynomials_nonzero": True,
        "invariant_substitution": dict(INVARIANTS),
        "dimension_symbol_d_retained": True,
    }


def _reduce_route(
    route: str,
    weights: Mapping[str, list[list[tuple[int, ...]]]],
    table: Sequence[Mapping[str, numeric.GFRational]],
) -> tuple[list[list[dict[str, numeric.GFRational]]], int]:
    output: list[list[dict[str, numeric.GFRational]]] = []
    application_count = 0
    for ring_index in range(12):
        ring_rows = []
        for endpoint_index in range(2):
            row = {}
            vector = weights[route][ring_index][endpoint_index]
            for master in SHIFTED_MASTER_ORDER:
                total = numeric.GFRational.zero(PRIME)
                for source_ordinal, weight in enumerate(vector):
                    coefficient = table[source_ordinal].get(master)
                    if weight and coefficient is not None:
                        total = total + coefficient.scale(weight)
                        application_count += 1
                row[master] = total
            ring_rows.append(row)
        output.append(ring_rows)
    return output, application_count


def _reduce_ring_worker(
    task: tuple[str, int],
) -> tuple[str, int, list[dict[str, numeric.GFRational]], int]:
    if _REDUCTION_CONTEXT is None:
        raise Phase4P2GFFirstDecisionError("reduction worker context is absent")
    route, ring_index = task
    weights, table = _REDUCTION_CONTEXT
    endpoint_rows = []
    application_count = 0
    for endpoint_index in range(2):
        row = {}
        vector = weights[route][ring_index][endpoint_index]
        for master in SHIFTED_MASTER_ORDER:
            total = numeric.GFRational.zero(PRIME)
            for source_ordinal, weight in enumerate(vector):
                coefficient = table[source_ordinal].get(master)
                if weight and coefficient is not None:
                    total = total + coefficient.scale(weight)
                    application_count += 1
            row[master] = total
        endpoint_rows.append(row)
    return route, ring_index, endpoint_rows, application_count


def _difference(
    strict: numeric.GFRational,
    b6: numeric.GFRational,
    delta: numeric.GFRational,
) -> numeric.GFRational:
    return strict + b6.scale(-1) + delta.scale(-1)


def _reduce_three_routes(
    weights: Mapping[str, list[list[tuple[int, ...]]]],
    table_rows: Sequence[Mapping[str, Any]],
    scalar_audit: Mapping[str, Any],
    table_specialization_workers: int = 12,
    reduction_workers: int = 12,
    operational_metrics: dict[str, float] | None = None,
) -> tuple[
    dict[str, Any],
    dict[str, list[list[dict[str, numeric.GFRational]]]],
    list[dict[str, numeric.GFRational]],
]:
    table_start = time.perf_counter()
    table, table_audit = _specialized_table(
        table_rows, workers=table_specialization_workers
    )
    if operational_metrics is not None:
        operational_metrics["table_specialization_seconds"] = (
            time.perf_counter() - table_start
        )
    global _REDUCTION_CONTEXT
    routes = ("strict", "B6", "direct_delta")
    reduced: dict[str, list[Any]] = {route: [None] * 12 for route in routes}
    applications = {route: 0 for route in routes}
    _REDUCTION_CONTEXT = (weights, table)
    tasks = [(route, ring_index) for route in routes for ring_index in range(12)]
    reduction_start = time.perf_counter()
    try:
        with mp.get_context("fork").Pool(processes=reduction_workers) as pool:
            results = pool.map(_reduce_ring_worker, tasks)
    finally:
        _REDUCTION_CONTEXT = None
    for route, ring_index, endpoint_rows, application_count in results:
        reduced[route][ring_index] = endpoint_rows
        applications[route] += application_count
    if operational_metrics is not None:
        operational_metrics["three_route_reduction_seconds"] = (
            time.perf_counter() - reduction_start
        )
    records = []
    identity_checks = 0
    for ring_index, ring_id in enumerate(RING_ORDER):
        endpoint_records = []
        for endpoint_index, endpoint in enumerate(ENDPOINTS):
            components = []
            for master in SHIFTED_MASTER_ORDER:
                strict = reduced["strict"][ring_index][endpoint_index][master]
                b6 = reduced["B6"][ring_index][endpoint_index][master]
                delta = reduced["direct_delta"][ring_index][endpoint_index][master]
                if not _difference(strict, b6, delta).is_zero:
                    raise Phase4P2GFFirstDecisionError(
                        "reduced GF difference identity failed"
                    )
                identity_checks += 1
                components.append(
                    {
                        "master_id": master,
                        "strict": strict.payload(),
                        "B6": b6.payload(),
                        "direct_delta": delta.payload(),
                        "strict_minus_B6_equals_direct_delta": True,
                    }
                )
            endpoint_records.append(
                {
                    **dict(endpoint),
                    "components": components,
                    "components_sha256": canonical_json_hash(components),
                }
            )
        records.append(
            {
                "ring_index": ring_index,
                "ring_id": ring_id,
                "endpoints": endpoint_records,
            }
        )
    if identity_checks != 264:
        raise Phase4P2GFFirstDecisionError("reduced identity-check count changed")
    payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": "PHASE4_P2_GF_THREE_ROUTE_11MI_REDUCTION_VERIFIED",
        "field": f"GF({PRIME})(d)",
        "dimension_symbol_d_retained": True,
        "shape": [12, 2, 11, 3],
        "route_order": ["strict", "B6", "direct_delta"],
        "ring_order": list(RING_ORDER),
        "shifted_master_order": list(SHIFTED_MASTER_ORDER),
        "canonical_normalization": "gcd_cancel_then_monic_denominator",
        "denominator_audit": {
            **dict(scalar_audit),
            **table_audit,
        },
        "independent_route_reduction_count": 3,
        "term_application_counts": applications,
        "records": records,
        "records_sha256": canonical_json_hash(records),
        "reduced_difference_identity_check_count": identity_checks,
        "all_reduced_identities_strict_minus_B6_equals_direct_delta": True,
        "MI_evaluated": False,
        "exact_Q_started": False,
        "P0": False,
        "P1": False,
        "P2": False,
    }
    return payload, reduced, table


def _decision(
    reduced: Mapping[str, list[list[Mapping[str, numeric.GFRational]]]],
    weights: Mapping[str, list[list[tuple[int, ...]]]],
    specialized_table: Sequence[Mapping[str, numeric.GFRational]],
) -> tuple[str, dict[str, Any]]:
    for ring_index, ring_id in enumerate(RING_ORDER):
        for endpoint_index, endpoint in enumerate(ENDPOINTS):
            for master_ordinal, master in enumerate(WITNESS_MASTER_ORDER):
                coefficient = reduced["direct_delta"][ring_index][endpoint_index][master]
                if coefficient.is_zero:
                    continue
                support = []
                vector = weights["direct_delta"][ring_index][endpoint_index]
                for source_ordinal, weight in enumerate(vector):
                    table_coefficient = specialized_table[source_ordinal].get(master)
                    if weight and table_coefficient is not None:
                        support.append(
                            {
                                "source_ordinal": source_ordinal,
                                "source_weight_mod_prime": weight,
                                "table_coefficient": table_coefficient.payload(),
                            }
                        )
                return WITNESS_TYPE, {
                    "schema_version": 1,
                    "stage_id": STAGE_ID,
                    "status": NONZERO_STATUS,
                    "profile_id": "all_plus",
                    "frozen_scan_order_exhausted_before_witness": {
                        "ring_count_before": ring_index,
                        "D_spin_endpoint_count_before_within_ring": endpoint_index,
                        "master_count_before_within_endpoint": master_ordinal,
                    },
                    "witness_key": {
                        "ring_index": ring_index,
                        "ring_id": ring_id,
                        "helicity_profile_id": "all_plus",
                        **dict(endpoint),
                        "master_scan_ordinal": master_ordinal,
                        "master_id": master,
                    },
                    "direct_delta_coefficient": coefficient.payload(),
                    "canonical_numerator_polynomial_nonzero": True,
                    "good_reduction_denominator_polynomial_nonzero": True,
                    "one_sided_exact_implication": "GF_nonzero_implies_characteristic_zero_rational_nonidentity",
                    "support_source_count": len(support),
                    "support_source_ordinals": [
                        record["source_ordinal"] for record in support
                    ],
                    "support_records_sha256": canonical_json_hash(support),
                    "exact_Q_started": False,
                    "MI_evaluated": False,
                    "P0": False,
                    "P1": False,
                    "P2": False,
                }
    return BLOCKER_TYPE, {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": ZERO_STATUS,
        "profile_id": "all_plus",
        "scanned_component_count": 264,
        "all_direct_delta_components_zero_at_frozen_GF_point": True,
        "zero_evaluation_is_not_a_rational_identity_proof": True,
        "required_next_action": "separately_preregistered_helicity_profile_expansion",
        "same_version_next_witness_or_profile_forbidden": True,
        "exact_Q_started": False,
        "MI_evaluated": False,
        "P0": False,
        "P1": False,
        "P2": False,
    }


def _compute_science(
    spec: Mapping[str, Any],
    inputs: FormalInputs,
    operational_metrics: dict[str, float] | None = None,
) -> ScientificResult:
    science_start = time.perf_counter()
    inventory_records, table_rows = _ordered_inventory(spec, inputs)
    source_start = time.perf_counter()
    source_payload, weights, scalar_audit = _build_source_matrix(
        spec, inputs, inventory_records
    )
    if operational_metrics is not None:
        operational_metrics["source_matrix_seconds"] = time.perf_counter() - source_start
    reduced_payload, reduced, specialized_table = _reduce_three_routes(
        weights,
        table_rows,
        scalar_audit,
        spec["execution_gate"]["table_specialization_workers"],
        spec["execution_gate"]["reduction_parallel_workers"],
        operational_metrics,
    )
    decision_start = time.perf_counter()
    decision_type, decision_payload = _decision(
        reduced, weights, specialized_table
    )
    if operational_metrics is not None:
        operational_metrics["witness_scan_seconds"] = time.perf_counter() - decision_start
    input_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": "PHASE4_P2_GF_FIRST_DECISION_INPUTS_FROZEN",
        "answer_blind": True,
        "formal_upstream_roots": {
            name: [row["sha256"] for row in record["objects_in_order"]]
            for name, record in spec["formal_upstreams"].items()
        },
        "profile": dict(spec["construction_profile"]),
        "ring_order": list(RING_ORDER),
        "endpoint_order": list(ENDPOINTS),
        "shifted_master_storage_order": list(SHIFTED_MASTER_ORDER),
        "witness_master_scan_order": list(WITNESS_MASTER_ORDER),
        "ordered_inventory": inventory_records,
        "ordered_inventory_sha256": canonical_json_hash(inventory_records),
        "ordered_exponents_sha256": COMBINED_522_SHA256,
        "source_count": 522,
        "symbolic_zero_count": 296,
        "ordinary_nonzero_count": 226,
        "no_expected_witness_key_or_value_preregistered": True,
        "exact_Q_started": False,
        "P0": False,
        "P1": False,
        "P2": False,
    }
    result = ScientificResult(
        input_payload,
        source_payload,
        reduced_payload,
        decision_type,
        decision_payload,
    )
    if operational_metrics is not None:
        operational_metrics["science_total_seconds"] = time.perf_counter() - science_start
    return result


def _make_artifacts(
    spec: Mapping[str, Any], science: ScientificResult, proof: Any
) -> tuple[dict[str, Any], ...]:
    live = _require_proof(proof)
    spec_hash = stage_spec_hash(spec)
    upstream_roots = [
        row["sha256"]
        for record in spec["formal_upstreams"].values()
        for row in record["objects_in_order"][-2:]
    ]
    input_freeze = make_artifact(
        artifact_type=INPUT_TYPE,
        spec_hash=spec_hash,
        payload=dict(science.input_payload),
        upstream_hashes=upstream_roots,
    )
    source_matrix = make_artifact(
        artifact_type=SOURCE_MATRIX_TYPE,
        spec_hash=spec_hash,
        payload=dict(science.source_payload),
        upstream_hashes=[
            input_freeze["content_hash"],
            "e4a0ee4ce558cff963c196bf5dec16757166f99ed9d6b2975262ad75b9d7eb88",
            "a9d55ae446ee4f4111d8123d37bd9fb658deb2c73f381280b85dbdabab26e926",
            "8c040d088c6e2ffa852bc583bf763bfc174eb36e2ec59164dbc767736453ac06",
            "5247b6ed1db1cec87f4e222598eb403c75d0f61f41a3a0fe39b13370b6cd9498",
        ],
    )
    reduced_matrix = make_artifact(
        artifact_type=REDUCED_MATRIX_TYPE,
        spec_hash=spec_hash,
        payload=dict(science.reduced_payload),
        upstream_hashes=[
            input_freeze["content_hash"],
            source_matrix["content_hash"],
            "df6c60a24fd27abbadcca20988a8796467b5cd1b98769fc074d39a37d886f1cd",
            "ae76518c95f1d771dd911807af92efd544c5c2904be0e9df9d0147d8925b2605",
        ],
    )
    decision = make_artifact(
        artifact_type=science.decision_type,
        spec_hash=spec_hash,
        payload=dict(science.decision_payload),
        upstream_hashes=[
            input_freeze["content_hash"],
            source_matrix["content_hash"],
            reduced_matrix["content_hash"],
        ],
    )
    ready = make_artifact(
        artifact_type=READY_TYPE,
        spec_hash=spec_hash,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": READY_STATUS,
            "decision_status": decision["payload"]["status"],
            "input_freeze_sha256": input_freeze["content_hash"],
            "source_matrix_sha256": source_matrix["content_hash"],
            "reduced_matrix_sha256": reduced_matrix["content_hash"],
            "decision_type": decision["artifact_type"],
            "decision_sha256": decision["content_hash"],
            "four_public_formal_upstream_live_replays_completed_before_READY": True,
            "all_four_formal_roots_bytes_sizes_mtimes_unchanged": True,
            "inventory_replay_scratch_bytes_sizes_mtimes_unchanged": True,
            "upstream_replay_statuses": {
                name: result.get("status") for name, result in live.results.items()
            },
            "complete_522_source_matrix_verified": True,
            "source_and_reduced_difference_identities_verified": True,
            "answer_blind_frozen_scan_completed": True,
            "exact_Q_started": False,
            "MI_evaluated": False,
            "P0": False,
            "P1": False,
            "P2": False,
            "claim_boundary": dict(spec["claim_boundary"]),
        },
        upstream_hashes=[
            input_freeze["content_hash"],
            source_matrix["content_hash"],
            reduced_matrix["content_hash"],
            decision["content_hash"],
            *upstream_roots,
        ],
    )
    clean = make_artifact(
        artifact_type=CLEAN_TYPE,
        spec_hash=spec_hash,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": "PHASE4_P2_GF_FIRST_DECISION_CLEAN_REPLAY",
            "READY_sha256": ready["content_hash"],
            "input_freeze_sha256": input_freeze["content_hash"],
            "source_matrix_sha256": source_matrix["content_hash"],
            "reduced_matrix_sha256": reduced_matrix["content_hash"],
            "decision_type": decision["artifact_type"],
            "decision_sha256": decision["content_hash"],
            "all_five_scientific_objects_rebuilt_byte_identical": True,
            "four_public_upstream_live_replays_repeated": True,
            "formal_replay_is_zero_write": True,
            "exact_Q_started": False,
            "MI_evaluated": False,
            "P0": False,
            "P1": False,
            "P2": False,
        },
        upstream_hashes=[
            input_freeze["content_hash"],
            source_matrix["content_hash"],
            reduced_matrix["content_hash"],
            decision["content_hash"],
            ready["content_hash"],
        ],
    )
    return input_freeze, source_matrix, reduced_matrix, decision, ready, clean


def _gate_matches(
    gate: Mapping[str, Any], artifacts: Sequence[Mapping[str, Any]]
) -> bool:
    input_freeze, source_matrix, reduced_matrix, decision, ready, clean = artifacts
    return (
        gate["registered_input_sha256"] == input_freeze["content_hash"]
        and gate["registered_source_matrix_sha256"] == source_matrix["content_hash"]
        and gate["registered_reduced_matrix_sha256"] == reduced_matrix["content_hash"]
        and gate["registered_decision_type"] == decision["artifact_type"]
        and gate["registered_decision_sha256"] == decision["content_hash"]
        and gate["registered_READY_sha256"] == ready["content_hash"]
        and gate["registered_clean_sha256"] == clean["content_hash"]
    )


def _compute_with_live_replays(
    spec: Mapping[str, Any],
    *,
    pair_source_scratch_root: str | Path,
    global_source_scratch_root: str | Path,
    inventory_source_scratch_root: str | Path,
    kira_source_scratch_root: str | Path,
) -> tuple[tuple[dict[str, Any], ...], UpstreamLiveProof, dict[str, float]]:
    overall_start = time.perf_counter()
    metrics: dict[str, float] = {}
    inputs = _load_formal_inputs(spec)
    inventory_before = _inventory_scratch_snapshot(inventory_source_scratch_root)
    processes = _start_replays(
        pair_source_scratch_root=pair_source_scratch_root,
        global_source_scratch_root=global_source_scratch_root,
        inventory_source_scratch_root=inventory_source_scratch_root,
        kira_source_scratch_root=kira_source_scratch_root,
    )
    try:
        science = _compute_science(spec, inputs, metrics)
        results = _collect_replays(processes)
    except BaseException:
        _terminate_replays(processes)
        raise
    proof = _replay_proof(
        inputs, results, inventory_before, inventory_source_scratch_root
    )
    metrics["live_replays_and_science_wall_seconds"] = time.perf_counter() - overall_start
    return _make_artifacts(spec, science, proof), proof, metrics


def build_no_store(
    *,
    pair_source_scratch_root: str | Path,
    global_source_scratch_root: str | Path,
    inventory_source_scratch_root: str | Path,
    kira_source_scratch_root: str | Path,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    allow_draft: bool = False,
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    validate_stage_spec(spec, allow_draft=allow_draft)
    artifacts, _proof_value, metrics = _compute_with_live_replays(
        spec,
        pair_source_scratch_root=pair_source_scratch_root,
        global_source_scratch_root=global_source_scratch_root,
        inventory_source_scratch_root=inventory_source_scratch_root,
        kira_source_scratch_root=kira_source_scratch_root,
    )
    if not allow_draft and not _gate_matches(spec["execution_gate"], artifacts):
        raise Phase4P2GFFirstDecisionError("registered no-store roots changed")
    input_freeze, source_matrix, reduced_matrix, decision, ready, clean = artifacts
    return {
        "ok": True,
        "status": READY_STATUS,
        "mode": "ANSWER_BLIND_GF_FIRST_DECISION_NO_STORE",
        "stage_spec_sha256": stage_spec_hash(spec),
        "input_freeze_sha256": input_freeze["content_hash"],
        "source_matrix_sha256": source_matrix["content_hash"],
        "reduced_matrix_sha256": reduced_matrix["content_hash"],
        "decision_type": decision["artifact_type"],
        "decision_status": decision["payload"]["status"],
        "decision_sha256": decision["content_hash"],
        "READY_sha256": ready["content_hash"],
        "clean_sha256": clean["content_hash"],
        "upstream_public_live_replay_count": 4,
        "formal_upstream_object_count_verified": 18,
        "artifact_write_count": 0,
        "formal_CAS_written": False,
        "operational_metrics_seconds": {
            key: round(value, 6) for key, value in sorted(metrics.items())
        },
        "exact_Q_started": False,
        "MI_evaluated": False,
        "P0": False,
        "P1": False,
        "P2": False,
    }


def readiness(spec_path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    validate_stage_spec(spec, allow_draft=True)
    gate = spec["execution_gate"]
    return {
        "ok": gate["no_store_live_proof_registered"] is True,
        "status": READY_STATUS,
        "stage_spec_sha256": stage_spec_hash(spec),
        "no_store_live_proof_registered": gate["no_store_live_proof_registered"],
        "formal_artifact_write_authorized": gate[
            "formal_artifact_write_authorized"
        ],
        "artifact_write_count": 0,
    }


def _artifact_bytes(artifact: Mapping[str, Any]) -> bytes:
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


def _create_once(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(
        prefix=f".{path.stem}.", suffix=".tmp", dir=path.parent
    )
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(temporary, path)
        except FileExistsError:
            if path.read_bytes() != data:
                raise Phase4P2GFFirstDecisionError(
                    f"create-once conflict at {path}"
                )
    finally:
        temporary.unlink(missing_ok=True)


def _formal_paths(
    root: Path, gate: Mapping[str, Any]
) -> tuple[Path, ...]:
    rows = (
        (INPUT_TYPE, gate["registered_input_sha256"]),
        (SOURCE_MATRIX_TYPE, gate["registered_source_matrix_sha256"]),
        (REDUCED_MATRIX_TYPE, gate["registered_reduced_matrix_sha256"]),
        (gate["registered_decision_type"], gate["registered_decision_sha256"]),
        (READY_TYPE, gate["registered_READY_sha256"]),
        (CLEAN_TYPE, gate["registered_clean_sha256"]),
    )
    return tuple(root / kind / f"{digest}.json" for kind, digest in rows)


def _formal_snapshot(
    root: Path, paths: Sequence[Path]
) -> tuple[tuple[str, int, int, str], ...]:
    actual = sorted(path for path in root.rglob("*") if path.is_file())
    if actual != sorted(paths):
        raise Phase4P2GFFirstDecisionError("formal successor inventory changed")
    records = []
    for path in paths:
        stat = path.stat()
        records.append(
            (str(path.relative_to(root)), stat.st_size, stat.st_mtime_ns, _sha(path))
        )
    return tuple(records)


def build_formal(
    *,
    pair_source_scratch_root: str | Path,
    global_source_scratch_root: str | Path,
    inventory_source_scratch_root: str | Path,
    kira_source_scratch_root: str | Path,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    authorize_formal_cas: bool = False,
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    validate_stage_spec(spec)
    gate = spec["execution_gate"]
    root = Path(output_root).resolve(strict=False)
    if root != DEFAULT_OUTPUT_ROOT.resolve(strict=False):
        raise Phase4P2GFFirstDecisionError("formal root changed")
    if not authorize_formal_cas:
        raise Phase4P2GFFirstDecisionError("formal CAS requires explicit authorization")
    if gate["formal_artifact_write_authorized"] is not True:
        raise RegistrationPending("formal write is not StageSpec-authorized")
    artifacts, _proof_value, metrics = _compute_with_live_replays(
        spec,
        pair_source_scratch_root=pair_source_scratch_root,
        global_source_scratch_root=global_source_scratch_root,
        inventory_source_scratch_root=inventory_source_scratch_root,
        kira_source_scratch_root=kira_source_scratch_root,
    )
    if not _gate_matches(gate, artifacts):
        raise Phase4P2GFFirstDecisionError("live roots changed before formal build")
    paths = _formal_paths(root, gate)
    actual = sorted(path for path in root.rglob("*") if path.is_file()) if root.exists() else []
    if actual not in [sorted(paths[:count]) for count in range(7)]:
        raise Phase4P2GFFirstDecisionError("formal root is not a root-last prefix")
    for path, artifact in zip(paths, artifacts):
        _create_once(path, _artifact_bytes(artifact))
        if path.read_bytes() != _artifact_bytes(artifact):
            raise Phase4P2GFFirstDecisionError("formal readback changed")
    _formal_snapshot(root, paths)
    mtimes = [path.stat().st_mtime_ns for path in paths]
    if not all(left < right for left, right in zip(mtimes, mtimes[1:])):
        raise Phase4P2GFFirstDecisionError("formal root-last mtime order changed")
    return {
        "ok": True,
        "status": READY_STATUS,
        "mode": "BUILD_ROOT_LAST_6_OBJECT_GF_FIRST_DECISION",
        "artifact_root": str(root),
        "artifact_count": 6,
        "decision_type": artifacts[3]["artifact_type"],
        "decision_sha256": artifacts[3]["content_hash"],
        "READY_sha256": artifacts[4]["content_hash"],
        "clean_sha256": artifacts[5]["content_hash"],
        "root_last_order_verified": True,
        "operational_metrics_seconds": {
            key: round(value, 6) for key, value in sorted(metrics.items())
        },
    }


def replay_formal(
    ready_sha256: str,
    *,
    pair_source_scratch_root: str | Path,
    global_source_scratch_root: str | Path,
    inventory_source_scratch_root: str | Path,
    kira_source_scratch_root: str | Path,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    validate_stage_spec(spec)
    gate = spec["execution_gate"]
    if ready_sha256 != gate["registered_READY_sha256"]:
        raise RegistrationPending("READY is not registered")
    root = Path(output_root).resolve(strict=True)
    if root != DEFAULT_OUTPUT_ROOT.resolve(strict=True):
        raise Phase4P2GFFirstDecisionError("formal replay root changed")
    paths = _formal_paths(root, gate)
    before = _formal_snapshot(root, paths)
    artifacts, _proof_value, metrics = _compute_with_live_replays(
        spec,
        pair_source_scratch_root=pair_source_scratch_root,
        global_source_scratch_root=global_source_scratch_root,
        inventory_source_scratch_root=inventory_source_scratch_root,
        kira_source_scratch_root=kira_source_scratch_root,
    )
    if not _gate_matches(gate, artifacts):
        raise Phase4P2GFFirstDecisionError("formal replay roots changed")
    if _formal_snapshot(root, paths) != before:
        raise Phase4P2GFFirstDecisionError(
            "public replays modified formal successor bytes, sizes, or mtimes"
        )
    for path, artifact in zip(paths, artifacts):
        if path.read_bytes() != _artifact_bytes(artifact):
            raise Phase4P2GFFirstDecisionError("formal object bytes changed")
    if _formal_snapshot(root, paths) != before:
        raise Phase4P2GFFirstDecisionError(
            "formal replay modified bytes, sizes, or mtimes"
        )
    return {
        "ok": True,
        "status": READY_STATUS,
        "mode": "STRICT_ANSWER_BLIND_GF_FIRST_DECISION_REPLAY_NO_WRITE",
        "READY_sha256": ready_sha256,
        "clean_sha256": gate["registered_clean_sha256"],
        "decision_type": gate["registered_decision_type"],
        "decision_sha256": gate["registered_decision_sha256"],
        "all_six_stored_objects_byte_identical": True,
        "formal_bytes_and_mtimes_unchanged": True,
        "upstream_public_live_replay_count": 4,
        "artifact_write_count": 0,
        "operational_metrics_seconds": {
            key: round(value, 6) for key, value in sorted(metrics.items())
        },
        "exact_Q_started": False,
        "MI_evaluated": False,
        "P0": False,
        "P1": False,
        "P2": False,
    }


__all__ = [
    "BLOCKER_TYPE", "CLEAN_TYPE", "DEFAULT_OUTPUT_ROOT", "DEFAULT_SPEC_PATH",
    "INPUT_TYPE", "NONZERO_STATUS", "Phase4P2GFFirstDecisionError",
    "READY_STATUS", "READY_TYPE", "REDUCED_MATRIX_TYPE", "RegistrationPending",
    "SOURCE_MATRIX_TYPE", "STAGE_ID", "WITNESS_TYPE", "ZERO_STATUS",
    "build_formal", "build_no_store", "load_stage_spec", "readiness",
    "replay_formal", "stage_spec_hash", "validate_stage_spec",
]
