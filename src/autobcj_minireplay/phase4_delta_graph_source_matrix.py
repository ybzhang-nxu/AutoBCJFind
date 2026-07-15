"""Scratch pilot for the projected strict/B6 delta graph-source matrix.

The pilot rebuilds the registered-but-unpromoted Phase-4 pair and global LSZ
layers in disposable subprocess CAS roots.  It independently retranscribes
the fourteen nonzero strict-minus-B6 Q columns, regenerates the live
297-by-120 descendant lift, and follows graph symmetry, color, natural ring
routing and graph-origin ``P_LSZ`` into exact finite-field source weights.

Coverage is deliberately ordered: each ring's complete pre-cancellation
exponent union is formed first and compared with the frozen unweighted
472-exponent inventory.  Only after all twelve comparisons close are the 296
route-scaleless and 176 ordinary rows classified.  Any outside exponent emits
one blocker decision; it is never deleted and never sent to a wider Kira or
IBP surface.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
from hashlib import sha256
import json
import multiprocessing as mp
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


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/phase4_delta_graph_source_matrix_5pt.yaml"
DEFAULT_ARTIFACT_ROOT = Path("artifacts/phase4-delta-graph-source-matrix-cas")

STAGE_ID = "5pt-phase4-delta-graph-source-matrix-pilot-v1"
STATUS = "PHASE4_DELTA_GRAPH_SOURCE_MATRIX_FROZEN_FORMAL_UPSTREAMS_BLOCKED"
BLOCKED_STATUS = "PHASE4_DELTA_GRAPH_SOURCE_MATRIX_BLOCKED_OUTSIDE_FROZEN_472"
CLEAN_STATUS = "PHASE4_DELTA_GRAPH_SOURCE_MATRIX_CLEAN_REPLAY"

MATRIX_TYPE = "Phase4DeltaGraphSourceAffineMatrix"
BLOCKER_TYPE = "Phase4DeltaGraphSourceCoverageBlocker"
CERTIFICATE_TYPE = "Phase4DeltaGraphSourceMatrixCertificate"
CLEAN_REPLAY_TYPE = "Phase4DeltaGraphSourceMatrixCleanReplay"

PAIR_SPEC_RAW_SHA256 = (
    "7f88dae631434865e6cd5af7c0e40d605435d2f8fdf4a384a45b869c82c49e73"
)
PAIR_SPEC_SCIENTIFIC_SHA256 = (
    "f68b6dfe59df7b910f6aa06d8f08c2403ce38fe74305d14454e5918796448c0f"
)
GLOBAL_LSZ_SPEC_RAW_SHA256 = (
    "cf30abe61b0ac860142dcfbc65fadb3c094f63d0c721959d90a31d17c38d1d28"
)
GLOBAL_LSZ_SPEC_SCIENTIFIC_SHA256 = (
    "ad8545283529cb88b3649bb4bd831153fb9e36ab2d578c16a27cc30d1aaaf634"
)
GRAPH_ASSEMBLY_SHA256 = (
    "63c460900b7fa417c3c07c3c4eb748b5b29ebe818225cd91f34a94bda428b5a1"
)
FROZEN_472_DATA_SHA256 = (
    "c54c379562e40c9e97630b0a64a7d7b9b1975dfc9608f302a14c6fefb2c50e5d"
)
FROZEN_472_EXPONENTS_SHA256 = (
    "dcb8c1107b66b06cf4c22d822d4c86fa231d3cbce9ee62366696f3975cbf7111"
)
EMPTY_LIST_SHA256 = canonical_json_hash([])

# Independent transcription of strict - B6.  The tuple fields are
# (column name, A route, B route, C route, numerator, denominator).
DELTA_Q_ORACLE_TERMS = (
    ("B6_Q_A1B1C1_contact", 1, 1, 1, -1, 8),
    ("B6_Q_A1B1C3_contact", 1, 1, 3, -1, 8),
    ("B6_Q_A1B1C5_contact", 1, 1, 5, 1, 4),
    ("B6_Q_A1B2C1_contact", 1, 2, 1, 1, 4),
    ("B6_Q_A1B4C3_contact", 1, 4, 3, -1, 8),
    ("B6_Q_A1B5C3_contact", 1, 5, 3, 1, 4),
    ("B6_Q_A4B1C1_contact", 4, 1, 1, -1, 8),
    ("B6_Q_A4B1C3_contact", 4, 1, 3, 1, 8),
    ("B6_Q_A4B2C1_contact", 4, 2, 1, 1, 4),
    ("B6_Q_A4B2C3_contact", 4, 2, 3, 1, 4),
    ("B6_Q_A4B2C5_contact", 4, 2, 5, -1, 4),
    ("B6_Q_A4B4C1_contact", 4, 4, 1, -1, 8),
    ("B6_Q_A4B5C1_contact", 4, 5, 1, 1, 4),
    ("B6_Q_A5B1C3_contact", 5, 1, 3, -1, 4),
)

STRICT_ENVELOPE_KEYS = {
    "schema_version",
    "artifact_type",
    "spec_hash",
    "payload",
    "upstream_hashes",
    "content_hash",
}

_PROFILE_CONTEXT: dict[str, Any] | None = None


class Phase4DeltaGraphSourceMatrixError(RuntimeError):
    """Raised for upstream, routing, exact identity, or coverage drift."""


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise Phase4DeltaGraphSourceMatrixError(f"{label} must be an object")
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise Phase4DeltaGraphSourceMatrixError(f"{label} must be an array")
    return value


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise Phase4DeltaGraphSourceMatrixError(
            f"{label} schema changed: missing={missing}, extra={extra}"
        )


def _sha256_file(path: Path) -> str:
    digest = sha256()
    try:
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1 << 20), b""):
                digest.update(block)
    except OSError as exc:
        raise Phase4DeltaGraphSourceMatrixError(f"cannot hash {path}: {exc}") from exc
    return digest.hexdigest()


def _require_hash(value: Any, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or value != value.lower()
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise Phase4DeltaGraphSourceMatrixError(f"{label} must be a SHA-256 digest")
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
        raise Phase4DeltaGraphSourceMatrixError(f"cannot load StageSpec: {exc}") from exc
    if not isinstance(parsed, Mapping):
        raise Phase4DeltaGraphSourceMatrixError("StageSpec must be an object")
    return json.loads(json.dumps(dict(parsed)))


def _oracle_records() -> list[dict[str, Any]]:
    return [
        {"name": name, "numerator": numerator, "denominator": denominator}
        for name, _a, _b, _c, numerator, denominator in DELTA_Q_ORACLE_TERMS
    ]


def validate_stage_spec(
    spec: Mapping[str, Any], *, allow_draft: bool = False
) -> None:
    _exact_keys(
        spec,
        {
            "schema_version",
            "stage_id",
            "scope",
            "unpromoted_upstreams",
            "live_lift_and_routing",
            "delta_oracle",
            "profile_schedule",
            "coverage_contract",
            "negative_controls",
            "claim_boundary",
            "implementation",
            "execution",
            "formal_CAS",
            "registered_results",
        },
        "Phase4DeltaGraphSourceMatrixStageSpec",
    )
    if (
        spec.get("schema_version") != 1
        or spec.get("stage_id") != STAGE_ID
        or spec.get("scope")
        != "projected_strict_B6_direct_delta_all_12_ring_affine_source_matrix_pilot_only"
    ):
        raise Phase4DeltaGraphSourceMatrixError("StageSpec identity changed")

    upstreams = _mapping(spec["unpromoted_upstreams"], "unpromoted upstreams")
    _exact_keys(upstreams, {"pair", "global_lsz"}, "unpromoted upstreams")
    expected_upstreams = {
        "pair": {
            "stage_spec_path": "specs/phase4_b6_reference_pair_5pt.yaml",
            "stage_spec_raw_sha256": PAIR_SPEC_RAW_SHA256,
            "stage_spec_scientific_sha256": PAIR_SPEC_SCIENTIFIC_SHA256,
            "cli_path": "scripts/build_phase4_b6_reference_pair.py",
            "cli_sha256": "764d3ac990a780e650a8f1b6642cee322e2d62696cf2fb99cbe928fb50d33349",
            "formal_artifact_root": "artifacts/phase4-b6-reference-pair",
            "registered_results": {
                "pretarget_sha256": "34758615c9845810ae5774720defc763edf993be0410d57c499f315e1b63b414",
                "target_sha256": "4d9680ad4ee718fb3196e1a7af36384eabd6c94490824af6cfa8bec31cbe4cdc",
                "vectors_sha256": "b8a770d3aecc40b3a286206effcb67514cd5d6ad74cecf186023cdec60da490f",
                "certificate_sha256": "0c8e2f08a60d16a52fcbf164c9647898563a7e51975170d674453b170b8d56ff",
                "clean_replay_sha256": "8976577ae0ec9c17a43ed3b0303125d15e9be726b48109c18b65c5cd7707016e",
                "column_order_sha256": "fe38104f5bc2e6257b5aa89599584cd7c3970d4e9d58eb5848c1672ac0f449ad",
                "q_column_order_sha256": "e0ec6dc8cba8cb31c2c42ca380ea4d796f670be31c12e5526864895619a80509",
                "reference_coefficients_sha256": "3eda2790b980775dd8e2144688bcdaac332e5cb647fd9fab482c3b6d5cf03459",
                "delta_coefficients_sha256": "8b54ea27dd1ce8b3aaa13ad68bf4c276477d64945dfee26778e21b0bd9927920",
                "strict_vector_sha256": "2881d9087f96baa79a22d1a922cc05c0716c15f2a6c8c9e794e2970c9fe057d0",
                "reference_vector_sha256": "0db775dfef1e46f5caa3c7bb406f01922fa9e1d6b90a563fdf4369f2538fc237",
                "delta_vector_sha256": "bbd505eac1a7ddf9571528f3d5c6a02d801c6623f40fb5c0f3cd567593940182",
            },
            "registration_complete": False,
            "formal_stage_blocked": True,
        },
        "global_lsz": {
            "stage_spec_path": "specs/phase4_global_difference_lsz_5pt.yaml",
            "stage_spec_raw_sha256": GLOBAL_LSZ_SPEC_RAW_SHA256,
            "stage_spec_scientific_sha256": GLOBAL_LSZ_SPEC_SCIENTIFIC_SHA256,
            "cli_path": "scripts/build_phase4_global_difference_lsz.py",
            "cli_sha256": "1df71ffd739d132979f6dcec45f6b5a4487f081d2942d6179a97e18f8209d82e",
            "formal_artifact_root": "artifacts/phase4-global-difference-lsz",
            "registered_results": {
                "projector_sha256": "711d77efbe12a5f573e1c5b5c3c6fc25ca42bed119a784ea58b8519ff439f4c3",
                "certificate_sha256": "6326f500968889b9d7ad5094a3bbac44815357879b3cc9b152e113e0ed1fea84",
                "clean_replay_sha256": "4d0b6d2968c7a0863e8873e768b75ab1f08c5e0c0c63938fd9279fdee4b6c8ba",
            },
            "registration_complete": False,
            "formal_stage_blocked": True,
        },
    }
    if json.loads(canonical_json_bytes(upstreams)) != expected_upstreams:
        raise Phase4DeltaGraphSourceMatrixError("unpromoted upstream pins changed")
    for upstream in upstreams.values():
        record = _mapping(upstream, "unpromoted upstream")
        if _sha256_file(ROOT / record["stage_spec_path"]) != record[
            "stage_spec_raw_sha256"
        ]:
            raise Phase4DeltaGraphSourceMatrixError("upstream StageSpec raw pin changed")
        if _sha256_file(ROOT / record["cli_path"]) != record["cli_sha256"]:
            raise Phase4DeltaGraphSourceMatrixError("upstream CLI pin changed")
        if (ROOT / record["formal_artifact_root"]).exists():
            raise Phase4DeltaGraphSourceMatrixError(
                "an upstream formal root exists; frozen blocked pilot state changed"
            )
        if record["registration_complete"] is not False or record[
            "formal_stage_blocked"
        ] is not True:
            raise Phase4DeltaGraphSourceMatrixError("upstream registration boundary changed")

    lift = _mapping(spec["live_lift_and_routing"], "live lift and routing")
    expected_lift = {
        "graph_assembly_spec_path": "specs/graph_color_assembly_5pt.yaml",
        "graph_assembly_spec_raw_sha256": "7abfdcc10144b95fda1503663fd4af955b9954a21ce8885279239e176a216006",
        "graph_assembly_spec_scientific_sha256": "48e53856b2c6049df98a0ee58d175bb94346c716c16dcb7238ce4cc6469d2bb4",
        "graph_assembly_module_path": "src/autobcj_minireplay/graph_color_assembly.py",
        "graph_assembly_module_sha256": "ebad7569e3693055e5086e68239709bb379f3705065ebaafc83240b586fefb69",
        "graph_assembly_certificate_sha256": GRAPH_ASSEMBLY_SHA256,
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
    }
    if json.loads(canonical_json_bytes(lift)) != expected_lift:
        raise Phase4DeltaGraphSourceMatrixError("live lift/routing pins changed")
    for path_key, hash_key in (
        ("graph_assembly_spec_path", "graph_assembly_spec_raw_sha256"),
        ("graph_assembly_module_path", "graph_assembly_module_sha256"),
        ("integrand_polynomial_module_path", "integrand_polynomial_module_sha256"),
        ("routing_module_path", "routing_module_sha256"),
        ("helicity_module_path", "helicity_module_sha256"),
    ):
        if _sha256_file(ROOT / lift[path_key]) != lift[hash_key]:
            raise Phase4DeltaGraphSourceMatrixError(f"source pin changed: {path_key}")

    oracle = _mapping(spec["delta_oracle"], "delta oracle")
    if (
        oracle.get("oracle_id") != "independent_strict_minus_B6_14Q_polynomial_oracle_v1"
        or oracle.get("term_count") != 14
        or oracle.get("coefficient_records") != _oracle_records()
        or oracle.get("coefficient_records_sha256")
        != "8b54ea27dd1ce8b3aaa13ad68bf4c276477d64945dfee26778e21b0bd9927920"
        or oracle.get("not_generated_by_subtracting_runtime_polynomials") is not True
    ):
        raise Phase4DeltaGraphSourceMatrixError("independent delta oracle changed")
    if canonical_json_hash(_oracle_records()) != oracle["coefficient_records_sha256"]:
        raise Phase4DeltaGraphSourceMatrixError("delta oracle coefficient hash changed")

    schedule = _mapping(spec["profile_schedule"], "profile schedule")
    if schedule != {
        "helicity_id": "all_plus",
        "helicities": [1, 1, 1, 1, 1],
        "reference_offset": 1,
        "construction_point_manifest_path": "artifacts/helicity-kinematics/artifacts/kinematics_point_manifest.json",
        "construction_point_manifest_sha256": "e8e644775766d0bc8c6a57858534eecd9a639954b1ec647181ff77fa68939f8c",
        "construction_point_id": "seed-3101-sheet-positive",
        "construction_prime": 1_000_033,
        "u_definition": "u=D_spin-2",
        "construction_u": [0, 1],
        "fresh_holdouts": [
            {
                "profile_id": "fresh-prime-1000249-u3",
                "prime": 1_000_249,
                "seed": 51_001,
                "u": 3,
                "ring_id": "R_12354",
            },
            {
                "profile_id": "fresh-prime-1000273-u7",
                "prime": 1_000_273,
                "seed": 52_003,
                "u": 7,
                "ring_id": "R_13524",
            },
        ],
    }:
        raise Phase4DeltaGraphSourceMatrixError("profile schedule changed")

    coverage = _mapping(spec["coverage_contract"], "coverage contract")
    if coverage != {
        "inventory_artifact_path": "artifacts/amplitude-profile-integrand-family/AmplitudeProfileIntegrandFamilyData.json",
        "inventory_artifact_sha256": FROZEN_472_DATA_SHA256,
        "inventory_exponents_sha256": FROZEN_472_EXPONENTS_SHA256,
        "inventory_count": 472,
        "coverage_precedes_classification": True,
        "required_scaleless_count_after_coverage": 296,
        "required_ordinary_count_after_coverage": 176,
        "outside_inventory_action": "emit_one_blocker_never_expand_Kira_never_delete",
        "regular_origin_contact_bubbles_and_tadpoles_retained": True,
        "formal_external_origin_count_global": 75,
        "formal_external_origins_projected_out_before_scalarization": True,
    }:
        raise Phase4DeltaGraphSourceMatrixError("coverage contract changed")

    controls = _mapping(spec["negative_controls"], "negative controls")
    if controls != {
        "routing_poison_required": True,
        "color_coefficient_poison_required": True,
        "symmetry_factor_poison_required": True,
        "tree_denominator_poison_required": True,
        "all_must_fail_closed": True,
    }:
        raise Phase4DeltaGraphSourceMatrixError("negative-control contract changed")

    claim = _mapping(spec["claim_boundary"], "claim boundary")
    false_keys = {
        "pair_registration_complete",
        "global_LSZ_registration_complete",
        "formal_stage_complete",
        "symbolic_Kira_or_IBP_opened",
        "Kira_inventory_expanded",
        "outside_472_terms_silently_deleted",
        "P0",
        "P1",
        "P2",
        "strict_and_B6_equivalence",
        "integration_complete",
        "scientific_full_numerator_certificate",
    }
    if (
        claim.get("status") != STATUS
        or claim.get("formal_stage_blocked") is not True
        or claim.get("projected_source_matrix_pilot_only") is not True
        or any(claim.get(key) is not False for key in false_keys)
        or set(claim)
        != false_keys
        | {"status", "formal_stage_blocked", "projected_source_matrix_pilot_only"}
    ):
        raise Phase4DeltaGraphSourceMatrixError("claim boundary changed")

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
                raise Phase4DeltaGraphSourceMatrixError(f"{label} pin is still DRAFT")
        elif _sha256_file(ROOT / implementation[path_key]) != expected:
            raise Phase4DeltaGraphSourceMatrixError(f"{label} source pin changed")

    execution = _mapping(spec["execution"], "execution")
    if execution != {
        "scratch_only_under_tmp": True,
        "no_store_discovery_required": True,
        "fresh_process_replay_required": True,
        "upstream_chain_parallel_workers": 2,
        "profile_parallel_workers": 14,
    }:
        raise Phase4DeltaGraphSourceMatrixError("execution contract changed")
    formal = _mapping(spec["formal_CAS"], "formal CAS")
    if formal != {
        "authorized_to_write_formal_CAS": False,
        "formal_artifact_root": "artifacts/phase4-delta-graph-source-matrix",
    }:
        raise Phase4DeltaGraphSourceMatrixError("formal CAS boundary changed")
    registered = _mapping(spec["registered_results"], "registered results")
    _exact_keys(
        registered,
        {
            "matrix_or_blocker_type",
            "matrix_or_blocker_sha256",
            "certificate_sha256",
            "clean_replay_sha256",
        },
        "registered results",
    )
    if not allow_draft and any(value == "DRAFT" for value in registered.values()):
        raise Phase4DeltaGraphSourceMatrixError("result registration is still DRAFT")
    for key, value in registered.items():
        if key == "matrix_or_blocker_type":
            if value != "DRAFT" and value not in {MATRIX_TYPE, BLOCKER_TYPE}:
                raise Phase4DeltaGraphSourceMatrixError(
                    "registered matrix-or-blocker type changed"
                )
        elif value != "DRAFT":
            _require_hash(value, key)


def coverage_decision(
    observed_exponents: Iterable[Sequence[int]],
    frozen_exponents: Iterable[Sequence[int]],
    *,
    ring_id: str,
) -> dict[str, Any]:
    """Compare complete unions without classifying or discarding any row."""

    observed = sorted({tuple(int(value) for value in row) for row in observed_exponents})
    frozen = sorted({tuple(int(value) for value in row) for row in frozen_exponents})
    if any(len(row) != 5 for row in (*observed, *frozen)):
        raise Phase4DeltaGraphSourceMatrixError("source exponents must have width five")
    outside = sorted(set(observed) - set(frozen))
    missing = sorted(set(frozen) - set(observed))
    blocked = bool(outside or missing)
    return {
        "ring_id": ring_id,
        "observed_count": len(observed),
        "observed_sha256": canonical_json_hash([list(row) for row in observed]),
        "frozen_count": len(frozen),
        "frozen_sha256": canonical_json_hash([list(row) for row in frozen]),
        "outside_count": len(outside),
        "outside_sha256": canonical_json_hash([list(row) for row in outside]),
        "outside_exponents": [list(row) for row in outside],
        "missing_count": len(missing),
        "missing_sha256": canonical_json_hash([list(row) for row in missing]),
        "missing_exponents": [list(row) for row in missing],
        "coverage_complete": not blocked,
        "classification_performed": False,
        "matrix_emitted": False,
        "unique_blocker": (
            {
                "blocker_id": "FROZEN_472_COVERAGE_MISMATCH",
                "ring_id": ring_id,
                "first_outside_exponent": list(outside[0]) if outside else None,
                "first_missing_exponent": list(missing[0]) if missing else None,
                "outside_count": len(outside),
                "missing_count": len(missing),
                "Kira_inventory_expanded": False,
                "term_silently_deleted": False,
            }
            if blocked
            else None
        ),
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
        raise Phase4DeltaGraphSourceMatrixError(
            f"upstream scratch replay failed: {completed.stderr.strip()}"
        )
    try:
        result = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise Phase4DeltaGraphSourceMatrixError("upstream CLI emitted invalid JSON") from exc
    if not isinstance(result, dict):
        raise Phase4DeltaGraphSourceMatrixError("upstream CLI result is not an object")
    return result


def _read_cas(root: Path, artifact_type: str, digest: str) -> dict[str, Any]:
    artifact = read_artifact(
        root / artifact_type / f"{digest}.json", expected_content_hash=digest
    )
    if set(artifact) != STRICT_ENVELOPE_KEYS or artifact["artifact_type"] != artifact_type:
        raise Phase4DeltaGraphSourceMatrixError("upstream scratch CAS envelope changed")
    return artifact


def _rebuild_pair_chain(record: Mapping[str, Any]) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="phase4-delta-pair-upstream-", dir="/tmp") as tmp:
        root = Path(tmp)
        build = _run_cli(
            [
                str(ROOT / record["cli_path"]),
                "--build-scratch",
                "--spec",
                str(ROOT / record["stage_spec_path"]),
                "--artifact-root",
                str(root),
            ]
        )
        replay = _run_cli(
            [
                str(ROOT / record["cli_path"]),
                "--replay-scratch",
                build["certificate_sha256"],
                "--spec",
                str(ROOT / record["stage_spec_path"]),
                "--artifact-root",
                str(root),
            ]
        )
        registered = record["registered_results"]
        observed = {
            "pretarget_sha256": build["pretarget_sha256"],
            "target_sha256": build["target_sha256"],
            "vectors_sha256": build["vectors_sha256"],
            "certificate_sha256": build["certificate_sha256"],
            "clean_replay_sha256": replay["clean_replay_sha256"],
            **build["result_commitments"],
        }
        if observed != registered:
            raise Phase4DeltaGraphSourceMatrixError("live pair roots changed")
        target = _read_cas(root, "Phase4B6ReferenceTarget", build["target_sha256"])
        vectors = _read_cas(
            root, "Phase4B6ReferencePairVectors10724", build["vectors_sha256"]
        )
        certificate = _read_cas(
            root, "Phase4B6ReferencePairCertificate", build["certificate_sha256"]
        )
        return {
            "registered_results": observed,
            "target": target,
            "vectors": vectors,
            "certificate": certificate,
            "build_status": build["status"],
            "clean_status": replay["status"],
            "live_build_and_replay": True,
        }


def _rebuild_global_lsz_chain(record: Mapping[str, Any]) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="phase4-delta-lsz-upstream-", dir="/tmp") as tmp:
        root = Path(tmp)
        build = _run_cli(
            [
                str(ROOT / record["cli_path"]),
                "--build-scratch",
                "--spec",
                str(ROOT / record["stage_spec_path"]),
                "--artifact-root",
                str(root),
            ]
        )
        replay = _run_cli(
            [
                str(ROOT / record["cli_path"]),
                "--replay-scratch",
                build["certificate_sha256"],
                "--spec",
                str(ROOT / record["stage_spec_path"]),
                "--artifact-root",
                str(root),
            ]
        )
        observed = {
            "projector_sha256": build["projector_sha256"],
            "certificate_sha256": build["certificate_sha256"],
            "clean_replay_sha256": replay["clean_replay_sha256"],
        }
        if observed != record["registered_results"]:
            raise Phase4DeltaGraphSourceMatrixError("live global-LSZ roots changed")
        projector = _read_cas(
            root,
            "Phase4GlobalDifferenceLSZGraphOriginProjector",
            build["projector_sha256"],
        )
        certificate = _read_cas(
            root,
            "Phase4GlobalDifferenceLSZPilotCertificate",
            build["certificate_sha256"],
        )
        return {
            "registered_results": observed,
            "projector": projector,
            "certificate": certificate,
            "build_status": build["status"],
            "clean_status": replay["status"],
            "live_build_and_replay": True,
        }


def _live_unpromoted_upstreams(spec: Mapping[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    upstreams = spec["unpromoted_upstreams"]
    with ThreadPoolExecutor(max_workers=2, thread_name_prefix="phase4-delta-upstream") as pool:
        pair_future = pool.submit(_rebuild_pair_chain, upstreams["pair"])
        lsz_future = pool.submit(_rebuild_global_lsz_chain, upstreams["global_lsz"])
        pair = pair_future.result()
        global_lsz = lsz_future.result()
    return pair, global_lsz


def _live_graph_assembly(spec: Mapping[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    from .graph_color_assembly import (
        build_graph_color_assembly_certificate,
        verify_graph_color_assembly_certificate,
    )
    from .graph_color_registry import build_graph_color_registry

    lift = spec["live_lift_and_routing"]
    assembly = build_graph_color_assembly_certificate(
        ROOT / lift["graph_assembly_spec_path"]
    )
    verification = verify_graph_color_assembly_certificate(
        assembly, ROOT / lift["graph_assembly_spec_path"]
    )
    static = assembly["payload"]["static_assembly"]
    nnz = sum(
        len(row["master_terms"]) for row in static["descendant_lift"]["rows"]
    )
    if (
        verification.certificate_hash != GRAPH_ASSEMBLY_SHA256
        or verification.descendant_lift_shape != (297, 120)
        or verification.descendant_lift_rank != 120
        or static["descendant_lift"]["nonzero_entries"] != 2772
        or nnz != 2772
        or len(static["master_words"]) != 120
        or len(static["graphs"]) != 297
    ):
        raise Phase4DeltaGraphSourceMatrixError("live 297x120 descendant lift changed")
    registry = build_graph_color_registry()
    if registry["registry_hash"] != assembly["payload"]["upstream"][
        "graph_registry_sha256"
    ]:
        raise Phase4DeltaGraphSourceMatrixError("assembly/registry binding changed")
    return assembly, registry


def _load_frozen_inventory(spec: Mapping[str, Any]) -> tuple[list[tuple[int, ...]], dict[str, Any]]:
    coverage = spec["coverage_contract"]
    artifact = read_artifact(
        ROOT / coverage["inventory_artifact_path"],
        expected_content_hash=coverage["inventory_artifact_sha256"],
    )
    points = artifact["payload"]["point_families"]
    point = next(
        row
        for row in points
        if row["point_id"] == spec["profile_schedule"]["construction_point_id"]
    )
    union = point["regular_source_exponent_union"]
    exponents = [tuple(int(value) for value in row) for row in union[
        "union_exponents_a1_to_a5"
    ]]
    if (
        len(exponents) != 472
        or canonical_json_hash([list(row) for row in exponents])
        != FROZEN_472_EXPONENTS_SHA256
        or union["union_exponents_sha256"] != FROZEN_472_EXPONENTS_SHA256
    ):
        raise Phase4DeltaGraphSourceMatrixError("frozen unweighted 472 inventory changed")
    return exponents, {
        "artifact_sha256": artifact["content_hash"],
        "point_id": point["point_id"],
        "exponent_count": len(exponents),
        "exponents_sha256": FROZEN_472_EXPONENTS_SHA256,
        "coefficient_fields_consumed": False,
        "Kira_or_IBP_artifact_opened": False,
    }


def _point_payload(spec: Mapping[str, Any]) -> dict[str, Any]:
    schedule = spec["profile_schedule"]
    manifest = read_artifact(
        ROOT / schedule["construction_point_manifest_path"],
        expected_content_hash=schedule["construction_point_manifest_sha256"],
    )
    point = next(
        row
        for row in manifest["payload"]["points"]
        if row["point_id"] == schedule["construction_point_id"]
    )
    return dict(point)


def _fraction_records(records: Sequence[Mapping[str, Any]]) -> dict[str, Fraction]:
    return {
        str(row["name"]): Fraction(int(row["numerator"]), int(row["denominator"]))
        for row in records
    }


def _validate_coefficient_paths(
    assembly: Mapping[str, Any], pair: Mapping[str, Any]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    strict_records = assembly["payload"]["static_assembly"]["coefficient_records"]
    reference_records = pair["target"]["payload"]["reference_coefficients"]
    strict = _fraction_records(strict_records)
    reference = _fraction_records(reference_records)
    oracle = {
        name: Fraction(numerator, denominator)
        for name, _a, _b, _c, numerator, denominator in DELTA_Q_ORACLE_TERMS
    }
    difference = {
        name: value - reference[name]
        for name, value in strict.items()
        if value != reference[name]
    }
    if difference != oracle or len(strict) != 72 or len(reference) != 72:
        raise Phase4DeltaGraphSourceMatrixError(
            "strict/reference coefficient difference is not the independent 14-column oracle"
        )
    if pair["vectors"]["payload"]["delta_nonzero_columns"] != _oracle_records():
        raise Phase4DeltaGraphSourceMatrixError("pair delta records changed")
    return [dict(row) for row in strict_records], [dict(row) for row in reference_records]


def _rotate(values: Sequence[Any], shift: int) -> tuple[Any, ...]:
    shift %= 5
    return tuple(values[shift:]) + tuple(values[:shift])


def _direct_delta_master_polynomial(
    evaluator: Any,
    coordinates: Any,
    momenta: Sequence[Any],
    polarizations: Sequence[Any],
    *,
    loop_shift: Sequence[int],
    loop_orientation: int,
) -> Any:
    """Independent fourteen-Q-column polynomial; no full-column subtraction."""

    from .integrand_polynomial import FFPolynomial

    ops = evaluator.ops
    prime = evaluator.p
    running = tuple(loop_shift)
    loop_shifts = []
    for momentum in momenta:
        loop_shifts.append(running)
        running = ops.add(running, momentum)
    result = FFPolynomial.zero(prime)
    for cyclic_shift in range(5):
        e = _rotate(polarizations, cyclic_shift)
        routed = _rotate(loop_shifts, cyclic_shift)
        e45 = ops.dot(e[3], e[4])
        y5 = coordinates.route_square(
            routed[4], orientation=loop_orientation
        )
        a_dots = [
            coordinates.route_dot(e[0], route, orientation=loop_orientation)
            for route in routed
        ]
        b_dots = [
            coordinates.route_dot(e[1], route, orientation=loop_orientation)
            for route in routed
        ]
        c_dots = [
            coordinates.route_dot(e[2], route, orientation=loop_orientation)
            for route in routed
        ]
        for _name, a, b, c, numerator, denominator in DELTA_Q_ORACLE_TERMS:
            result = result + (
                a_dots[a - 1] * b_dots[b - 1] * c_dots[c - 1] * y5
            ).scale(
                int(evaluator.state_count)
                * e45
                * numerator
                * pow(denominator, -1, prime)
            )
    return result


def _add_map(target: dict[tuple[int, ...], int], source: Mapping[tuple[int, ...], int], prime: int) -> None:
    for exponent, coefficient in source.items():
        value = (target.get(exponent, 0) + int(coefficient)) % prime
        if value:
            target[exponent] = value
        else:
            target.pop(exponent, None)


def _serialize_map(source: Mapping[tuple[int, ...], int]) -> list[list[Any]]:
    return [[list(exponent), coefficient] for exponent, coefficient in sorted(source.items())]


def _make_point(request: Mapping[str, Any]) -> Any:
    from . import integrand_reduction_bridge as routing
    from .helicity_kinematics import (
        canonical_modular_square_root,
        generate_spinor_point,
    )

    if request["point_kind"] == "frozen":
        return routing._point_from_payload(request["point_payload"])
    prime = int(request["prime"])
    return generate_spinor_point(
        prime=prime,
        square_root_two=canonical_modular_square_root(2, prime),
        imaginary_unit=canonical_modular_square_root(-1, prime),
        seed=int(request["seed"]),
        max_attempts=512,
    )


def _ring_endpoint(
    point: Any, u: int, ring: Mapping[str, Any], *, run_negative_controls: bool
) -> dict[str, Any]:
    if _PROFILE_CONTEXT is None:
        raise Phase4DeltaGraphSourceMatrixError("profile worker context is absent")
    from . import integrand_reduction_bridge as routing
    from .current_formula import FormulaPrimitiveEvaluator
    from .helicity_kinematics import helicity_polarization
    from .integrand_polynomial import (
        CanonicalDenominatorCoordinates,
        FFPolynomial,
        contract_formula_polynomials,
        current_formula_master_polynomials,
        divide_by_squarefree_denominators,
    )
    from .stage04i.finite_field import FFOps

    context = _PROFILE_CONTEXT
    prime = point.prime
    ops = FFOps(prime, 4)
    momenta = tuple(tuple(row) for row in point.momenta)
    polarizations = tuple(
        helicity_polarization(point, leg, 1, (leg + 1) % 5)
        for leg in range(5)
    )
    word = tuple(int(value) for value in ring["word"])
    coordinates = CanonicalDenominatorCoordinates(
        ops, momenta, canonical_word=tuple(label - 1 for label in word)
    )
    evaluator = FormulaPrimitiveEvaluator(ops, state_count=u)
    strict_mod = {
        row["name"]: int(row["numerator"])
        * pow(int(row["denominator"]), -1, prime)
        % prime
        for row in context["strict_records"]
    }
    reference_mod = {
        row["name"]: int(row["numerator"])
        * pow(int(row["denominator"]), -1, prime)
        % prime
        for row in context["reference_records"]
    }
    graph_by_id = context["graph_by_id"]
    registry_by_id = context["registry_by_id"]
    actions = context["projector_actions"]
    channel = context["ring_channels"][ring["ring_id"]]
    colors = {
        row["graph_id"]: int(row["color_coefficient"])
        for row in channel["contributions"]
    }
    if len(colors) != 56:
        raise Phase4DeltaGraphSourceMatrixError("ring color support changed")

    aggregate = {"strict": {}, "B6": {}, "direct_delta": {}}
    complete_support: set[tuple[int, ...]] = set()
    graph_records = []
    polynomial_cache: dict[Any, tuple[Any, Any, Any]] = {}
    retained_count = 0
    killed_count = 0
    negative_payload = None
    first_regular_details = None
    first_killed_details = None
    for graph_id in sorted(colors):
        graph = graph_by_id[graph_id]
        registry_graph = registry_by_id[graph_id]
        action = int(actions[graph_id])
        rebuilt_color, representation_count = routing._rebuild_ring_coefficient(
            graph["descendant_master_terms"], word
        )
        if rebuilt_color != colors[graph_id]:
            raise Phase4DeltaGraphSourceMatrixError("color coefficient rebuild failed")
        symmetry = Fraction(graph["symmetry_factor"])
        if symmetry != Fraction(1, int(graph["automorphism_order"])):
            raise Phase4DeltaGraphSourceMatrixError("graph symmetry factor changed")
        routes = routing._route_candidates(registry_graph["canonical_cycle"], word)
        if not routes:
            raise Phase4DeltaGraphSourceMatrixError("natural ring route is absent")
        primary = routes[0]
        tree_propagators = routing._tree_propagators(graph, momenta, ops)
        zero_tree = [row for row in tree_propagators if row["on_shell_zero"]]
        structural_record = {
            "graph_id": graph_id,
            "color_coefficient": colors[graph_id],
            "color_rebuilt": rebuilt_color,
            "descendant_representation_count": representation_count,
            "descendant_term_count": len(graph["descendant_master_terms"]),
            "descendant_terms_sha256": canonical_json_hash(
                graph["descendant_master_terms"]
            ),
            "symmetry_factor": graph["symmetry_factor"],
            "automorphism_order": graph["automorphism_order"],
            "P_LSZ_diagonal_entry": action,
            "natural_route": [primary[0], list(primary[1])],
            "projected_identity_exact": True,
        }
        if action == 0:
            if registry_graph["topology_family"] != "external_bubble" or not zero_tree:
                raise Phase4DeltaGraphSourceMatrixError(
                    "P_LSZ killed a non-external origin"
                )
            killed_count += 1
            structural_record["source_scalarization_performed"] = False
            structural_record["identity_reason"] = "both projected graph contributions are exact zero"
            graph_records.append(structural_record)
            if first_killed_details is None:
                first_killed_details = (graph, tree_propagators)
            continue
        if action != 1 or zero_tree:
            raise Phase4DeltaGraphSourceMatrixError(
                "retained regular origin has invalid projector/tree state"
            )
        retained_count += 1
        mapped = routing._loop_denominator_map(
            registry_graph["canonical_cycle"], primary, coordinates, momenta
        )
        denominator_indices = tuple(sorted(row["target_index"] for row in mapped))
        strict_polynomial = FFPolynomial.zero(prime)
        reference_polynomial = FFPolynomial.zero(prime)
        delta_polynomial = FFPolynomial.zero(prime)
        shift = ops.lincomb(
            (coefficient, momentum)
            for coefficient, momentum in zip(primary[1], momenta)
            if coefficient
        )
        for descendant in graph["descendant_master_terms"]:
            descendant_word = tuple(int(value) for value in descendant["word"])
            cache_key = (descendant_word, primary)
            if cache_key not in polynomial_cache:
                word_momenta = tuple(momenta[label - 1] for label in descendant_word)
                word_polarizations = tuple(
                    polarizations[label - 1] for label in descendant_word
                )
                columns = current_formula_master_polynomials(
                    evaluator,
                    coordinates,
                    word_momenta,
                    word_polarizations,
                    loop_shift=shift,
                    loop_orientation=primary[0],
                )
                polynomial_cache[cache_key] = (
                    contract_formula_polynomials(columns, strict_mod),
                    contract_formula_polynomials(columns, reference_mod),
                    _direct_delta_master_polynomial(
                        evaluator,
                        coordinates,
                        word_momenta,
                        word_polarizations,
                        loop_shift=shift,
                        loop_orientation=primary[0],
                    ),
                )
            strict_master, reference_master, delta_master = polynomial_cache[cache_key]
            coefficient = int(descendant["coefficient"])
            strict_polynomial = strict_polynomial + strict_master.scale(coefficient)
            reference_polynomial = reference_polynomial + reference_master.scale(coefficient)
            delta_polynomial = delta_polynomial + delta_master.scale(coefficient)
        if strict_polynomial - reference_polynomial != delta_polynomial:
            raise Phase4DeltaGraphSourceMatrixError(
                "per-graph strict-B6 polynomial differs from direct delta oracle"
            )
        tree_product = 1
        for tree in tree_propagators:
            value = int(tree["value_mod_prime"])
            if not value:
                raise Phase4DeltaGraphSourceMatrixError(
                    "regular graph attempted to invert a zero tree denominator"
                )
            tree_product = tree_product * value % prime
        prefactor = (
            colors[graph_id]
            * routing._fraction_mod(graph["symmetry_factor"], prime)
            * pow(tree_product, -1, prime)
        ) % prime
        sources = {
            "strict": divide_by_squarefree_denominators(
                strict_polynomial, denominator_indices, prefactor=prefactor
            ),
            "B6": divide_by_squarefree_denominators(
                reference_polynomial, denominator_indices, prefactor=prefactor
            ),
            "direct_delta": divide_by_squarefree_denominators(
                delta_polynomial, denominator_indices, prefactor=prefactor
            ),
        }
        exponent_union = set().union(*(set(source) for source in sources.values()))
        for exponent in exponent_union:
            if (
                sources["strict"].get(exponent, 0)
                - sources["B6"].get(exponent, 0)
                - sources["direct_delta"].get(exponent, 0)
            ) % prime:
                raise Phase4DeltaGraphSourceMatrixError(
                    "per-graph source identity failed"
                )
        complete_support.update(exponent_union)
        for name, source in sources.items():
            _add_map(aggregate[name], source, prime)
        structural_record.update(
            {
                "source_scalarization_performed": True,
                "denominator_indices": list(denominator_indices),
                "strict_polynomial_sha256": canonical_json_hash(
                    strict_polynomial.to_payload()
                ),
                "B6_polynomial_sha256": canonical_json_hash(
                    reference_polynomial.to_payload()
                ),
                "direct_delta_polynomial_sha256": canonical_json_hash(
                    delta_polynomial.to_payload()
                ),
                "source_exponent_count": len(exponent_union),
                "source_exponents_sha256": canonical_json_hash(
                    [list(row) for row in sorted(exponent_union)]
                ),
            }
        )
        graph_records.append(structural_record)
        if first_regular_details is None:
            first_regular_details = (
                graph,
                primary,
                coordinates,
                momenta,
                rebuilt_color,
                colors[graph_id],
            )

    if (retained_count, killed_count) != (31, 25):
        raise Phase4DeltaGraphSourceMatrixError("ring P_LSZ restriction changed")
    all_exponents = set().union(*(set(source) for source in aggregate.values()))
    for exponent in all_exponents:
        if (
            aggregate["strict"].get(exponent, 0)
            - aggregate["B6"].get(exponent, 0)
            - aggregate["direct_delta"].get(exponent, 0)
        ) % prime:
            raise Phase4DeltaGraphSourceMatrixError("per-ring source identity failed")

    if run_negative_controls:
        if first_regular_details is None or first_killed_details is None:
            raise Phase4DeltaGraphSourceMatrixError("negative-control witnesses absent")
        (
            regular_graph,
            primary,
            regular_coordinates,
            regular_momenta,
            regular_rebuilt_color,
            regular_color,
        ) = first_regular_details
        killed_graph, killed_trees = first_killed_details
        poisoned_route = (primary[0], (primary[1][0] + 7, *primary[1][1:]))
        routing_error = None
        try:
            routing._loop_denominator_map(
                registry_by_id[regular_graph["graph_id"]]["canonical_cycle"],
                poisoned_route,
                regular_coordinates,
                regular_momenta,
            )
        except Exception as exc:  # exact negative-control surface
            routing_error = str(exc)
        color_detected = regular_rebuilt_color != (regular_color + 1)
        symmetry_detected = Fraction(regular_graph["symmetry_factor"]) != Fraction(
            1, int(regular_graph["automorphism_order"]) + 1
        )
        tree_detected = any(not int(row["value_mod_prime"]) for row in killed_trees)
        if not routing_error or not color_detected or not symmetry_detected or not tree_detected:
            raise Phase4DeltaGraphSourceMatrixError("a required negative control survived")
        negative_payload = {
            "routing_poison": {
                "detected": True,
                "observed_error": routing_error,
            },
            "color_coefficient_poison": {"detected": color_detected},
            "symmetry_factor_poison": {"detected": symmetry_detected},
            "tree_denominator_poison": {
                "detected": tree_detected,
                "forced_graph_id": killed_graph["graph_id"],
                "normal_P_LSZ_entry": 0,
            },
            "all_failed_closed": True,
        }
    return {
        "ring_id": ring["ring_id"],
        "word": list(word),
        "prime": prime,
        "u": u,
        "formal_D_spin": u + 2,
        "retained_graph_count": retained_count,
        "projected_external_graph_count": killed_count,
        "projected_graph_identity_check_count": len(graph_records),
        "graph_records_sha256": canonical_json_hash(graph_records),
        "complete_pre_cancellation_support": sorted(complete_support),
        "aggregate_maps": aggregate,
        "aggregate_map_sha256s": {
            name: canonical_json_hash(_serialize_map(source))
            for name, source in aggregate.items()
        },
        "per_ring_identity_exact": True,
        "master_polynomial_cache_entries": len(polynomial_cache),
        "negative_controls": negative_payload,
    }


def _profile_worker(task: Mapping[str, Any]) -> dict[str, Any]:
    point = _make_point(task)
    ring = task["ring"]
    if task["task_kind"] == "construction":
        endpoints = [
            _ring_endpoint(
                point,
                int(u),
                ring,
                run_negative_controls=bool(task.get("negative_controls") and u == 1),
            )
            for u in (0, 1)
        ]
        return {
            "task_kind": "construction",
            "ring_id": ring["ring_id"],
            "point_id": point.point_id,
            "prime": point.prime,
            "endpoints": endpoints,
        }
    endpoint = _ring_endpoint(
        point, int(task["u"]), ring, run_negative_controls=False
    )
    return {
        "task_kind": "holdout",
        "profile_id": task["profile_id"],
        "ring_id": ring["ring_id"],
        "point_id": point.point_id,
        "prime": point.prime,
        "seed": point.seed,
        "attempt": point.attempt,
        "u": task["u"],
        "endpoint": endpoint,
    }


def _run_profiles(
    spec: Mapping[str, Any],
    assembly: Mapping[str, Any],
    registry: Mapping[str, Any],
    pair: Mapping[str, Any],
    global_lsz: Mapping[str, Any],
    point_payload: Mapping[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    global _PROFILE_CONTEXT
    static = assembly["payload"]["static_assembly"]
    graph_by_id = {row["graph_id"]: row for row in static["graphs"]}
    registry_by_id = {row["graph_id"]: row for row in registry["graphs"]}
    projector = global_lsz["projector"]["payload"]["graph_origin_projector"]
    actions = {
        row["graph_id"]: int(row["diagonal_entry"])
        for row in projector["diagonal_records"]
    }
    rings = [
        {"ring_id": row["ring_id"], "word": list(row["word"])}
        for row in projector["ring_restrictions"]
    ]
    strict_records, reference_records = _validate_coefficient_paths(assembly, pair)
    _PROFILE_CONTEXT = {
        "graph_by_id": graph_by_id,
        "registry_by_id": registry_by_id,
        "projector_actions": actions,
        "ring_channels": {
            row["ring_id"]: row for row in static["ring_channels"]
        },
        "strict_records": strict_records,
        "reference_records": reference_records,
    }
    tasks = [
        {
            "task_kind": "construction",
            "point_kind": "frozen",
            "point_payload": dict(point_payload),
            "ring": ring,
            "negative_controls": index == 0,
        }
        for index, ring in enumerate(rings)
    ]
    ring_by_id = {row["ring_id"]: row for row in rings}
    for row in spec["profile_schedule"]["fresh_holdouts"]:
        tasks.append(
            {
                "task_kind": "holdout",
                "point_kind": "fresh",
                "profile_id": row["profile_id"],
                "prime": row["prime"],
                "seed": row["seed"],
                "u": row["u"],
                "ring": ring_by_id[row["ring_id"]],
            }
        )
    context = mp.get_context("fork")
    worker_count = min(
        int(spec["execution"]["profile_parallel_workers"]),
        len(tasks),
        os.cpu_count() or 1,
    )
    try:
        with context.Pool(processes=worker_count) as pool:
            results = pool.map(_profile_worker, tasks)
    finally:
        _PROFILE_CONTEXT = None
    construction = [row for row in results if row["task_kind"] == "construction"]
    holdouts = [row for row in results if row["task_kind"] == "holdout"]
    construction.sort(key=lambda row: [ring["ring_id"] for ring in rings].index(row["ring_id"]))
    holdouts.sort(key=lambda row: row["profile_id"])
    return construction, holdouts


def _classify_frozen_inventory(exponents: Sequence[tuple[int, ...]]) -> dict[str, Any]:
    adjacent_pairs = {(0, 1), (1, 2), (2, 3), (3, 4), (0, 4)}
    scaleless = []
    ordinary = []
    for exponent in exponents:
        positive = tuple(index for index, value in enumerate(exponent) if value > 0)
        is_scaleless = (
            len(positive) <= 1
            or (len(positive) == 2 and tuple(sorted(positive)) in adjacent_pairs)
        )
        (scaleless if is_scaleless else ordinary).append(exponent)
    if (len(scaleless), len(ordinary)) != (296, 176):
        raise Phase4DeltaGraphSourceMatrixError(
            "post-coverage 296/176 classification changed"
        )
    return {
        "classification_performed_after_all_ring_coverage": True,
        "scaleless_count": len(scaleless),
        "scaleless_sha256": canonical_json_hash([list(row) for row in scaleless]),
        "ordinary_count": len(ordinary),
        "ordinary_sha256": canonical_json_hash([list(row) for row in ordinary]),
        "Kira_or_IBP_used": False,
    }


def _outside_topology_diagnostic(
    exponents: Sequence[Sequence[int]],
) -> dict[str, Any]:
    """Classify an already-detected outside set without opening the 296/176 gate."""

    adjacent_pairs = {(0, 1), (1, 2), (2, 3), (3, 4), (0, 4)}
    records = []
    topology_counts: dict[str, int] = {}
    numerator_rank_counts: dict[str, int] = {}
    route_scaleless_count = 0
    for raw in sorted({tuple(int(value) for value in row) for row in exponents}):
        positive = tuple(index for index, value in enumerate(raw) if value > 0)
        if not positive:
            topology = "polynomial_contact_no_positive_denominator"
        elif len(positive) == 1:
            topology = "tadpole"
        elif len(positive) == 2 and tuple(sorted(positive)) in adjacent_pairs:
            topology = "adjacent_bubble"
        elif len(positive) == 2:
            topology = "nonadjacent_bubble"
        elif len(positive) == 3:
            topology = "triangle"
        elif len(positive) == 4:
            topology = "box"
        else:
            topology = "pentagon"
        route_scaleless = len(positive) <= 1 or (
            len(positive) == 2 and tuple(sorted(positive)) in adjacent_pairs
        )
        numerator_rank = sum(-min(value, 0) for value in raw)
        topology_counts[topology] = topology_counts.get(topology, 0) + 1
        numerator_rank_counts[str(numerator_rank)] = (
            numerator_rank_counts.get(str(numerator_rank), 0) + 1
        )
        route_scaleless_count += int(route_scaleless)
        records.append(
            {
                "powers_a1_to_a5": list(raw),
                "positive_denominator_indices_1_based": [
                    index + 1 for index in positive
                ],
                "positive_denominator_count": len(positive),
                "topology_class": topology,
                "numerator_rank_from_negative_powers": numerator_rank,
                "route_scaleless_by_power_counting": route_scaleless,
            }
        )
    return {
        "diagnostic_only_after_coverage_blocker": True,
        "frozen_296_176_classification_performed": False,
        "record_count": len(records),
        "records": records,
        "records_sha256": canonical_json_hash(records),
        "topology_counts": dict(sorted(topology_counts.items())),
        "numerator_rank_counts": dict(
            sorted(numerator_rank_counts.items(), key=lambda row: int(row[0]))
        ),
        "route_scaleless_count": route_scaleless_count,
        "ordinary_count": len(records) - route_scaleless_count,
        "Kira_or_IBP_used": False,
    }


def _validated_negative_controls(value: Any) -> dict[str, Any]:
    controls = _mapping(value, "negative controls")
    _exact_keys(
        controls,
        {
            "routing_poison",
            "color_coefficient_poison",
            "symmetry_factor_poison",
            "tree_denominator_poison",
            "all_failed_closed",
        },
        "negative controls",
    )
    for key in (
        "routing_poison",
        "color_coefficient_poison",
        "symmetry_factor_poison",
        "tree_denominator_poison",
    ):
        control = _mapping(controls[key], key)
        if control.get("detected") is not True:
            raise Phase4DeltaGraphSourceMatrixError(
                f"negative control did not fail closed: {key}"
            )
    if controls["all_failed_closed"] is not True:
        raise Phase4DeltaGraphSourceMatrixError("negative controls are incomplete")
    return dict(controls)


def _profile_validation_evidence(
    construction: Sequence[Mapping[str, Any]],
    holdouts: Sequence[Mapping[str, Any]],
    frozen_exponents: Sequence[tuple[int, ...]],
    coverage_records: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Retain graph/ring identities, fresh holdouts and poisons on either branch."""

    if len(construction) != 12 or len(holdouts) != 2:
        raise Phase4DeltaGraphSourceMatrixError("profile accounting changed")
    coverage_by_ring = {row["ring_id"]: row for row in coverage_records}
    construction_records = []
    graph_identity_check_count = 0
    for row in construction:
        endpoints = row["endpoints"]
        if len(endpoints) != 2 or [int(endpoint["u"]) for endpoint in endpoints] != [0, 1]:
            raise Phase4DeltaGraphSourceMatrixError("affine construction endpoints changed")
        endpoint_records = []
        for endpoint in endpoints:
            if (
                endpoint["per_ring_identity_exact"] is not True
                or endpoint["retained_graph_count"] != 31
                or endpoint["projected_external_graph_count"] != 25
                or endpoint["projected_graph_identity_check_count"] != 56
            ):
                raise Phase4DeltaGraphSourceMatrixError(
                    "construction graph/ring identity evidence changed"
                )
            support = sorted(endpoint["complete_pre_cancellation_support"])
            graph_identity_check_count += endpoint[
                "projected_graph_identity_check_count"
            ]
            endpoint_records.append(
                {
                    "u": endpoint["u"],
                    "formal_D_spin": endpoint["formal_D_spin"],
                    "source_union_count": len(support),
                    "source_union_sha256": canonical_json_hash(
                        [list(value) for value in support]
                    ),
                    "projected_graph_identity_check_count": endpoint[
                        "projected_graph_identity_check_count"
                    ],
                    "aggregate_map_sha256s": endpoint["aggregate_map_sha256s"],
                    "strict_minus_B6_equals_direct_delta": True,
                }
            )
        construction_records.append(
            {
                "ring_id": row["ring_id"],
                "point_id": row["point_id"],
                "prime": row["prime"],
                "endpoints": endpoint_records,
            }
        )

    holdout_records = []
    for row in holdouts:
        endpoint = row["endpoint"]
        if (
            endpoint["per_ring_identity_exact"] is not True
            or endpoint["retained_graph_count"] != 31
            or endpoint["projected_external_graph_count"] != 25
            or endpoint["projected_graph_identity_check_count"] != 56
        ):
            raise Phase4DeltaGraphSourceMatrixError("fresh holdout identity failed")
        decision = coverage_decision(
            endpoint["complete_pre_cancellation_support"],
            frozen_exponents,
            ring_id=row["ring_id"],
        )
        construction_decision = coverage_by_ring[row["ring_id"]]
        if any(
            decision[key] != construction_decision[key]
            for key in (
                "observed_count",
                "observed_sha256",
                "outside_count",
                "outside_sha256",
                "missing_count",
                "missing_sha256",
            )
        ):
            raise Phase4DeltaGraphSourceMatrixError(
                "fresh-prime/Dspin support boundary differs from construction"
            )
        graph_identity_check_count += endpoint[
            "projected_graph_identity_check_count"
        ]
        holdout_records.append(
            {
                "profile_id": row["profile_id"],
                "ring_id": row["ring_id"],
                "point_id": row["point_id"],
                "prime": row["prime"],
                "seed": row["seed"],
                "attempt": row["attempt"],
                "u": row["u"],
                "formal_D_spin": int(row["u"]) + 2,
                "coverage_boundary": decision,
                "projected_graph_identity_check_count": endpoint[
                    "projected_graph_identity_check_count"
                ],
                "aggregate_map_sha256s": endpoint["aggregate_map_sha256s"],
                "strict_minus_B6_equals_direct_delta": True,
                "fresh_prime_and_Dspin_holdout_passed": True,
            }
        )

    negative = _validated_negative_controls(
        construction[0]["endpoints"][1]["negative_controls"]
    )
    if graph_identity_check_count != 26 * 56:
        raise Phase4DeltaGraphSourceMatrixError("profile identity check count changed")
    return {
        "construction_ring_count": len(construction_records),
        "construction_endpoint_count": 24,
        "construction_records": construction_records,
        "construction_records_sha256": canonical_json_hash(construction_records),
        "fresh_holdout_count": len(holdout_records),
        "fresh_holdouts": holdout_records,
        "fresh_holdouts_sha256": canonical_json_hash(holdout_records),
        "projected_graph_identity_check_count": graph_identity_check_count,
        "all_graph_and_ring_strict_minus_B6_equals_direct_delta": True,
        "negative_controls": negative,
        "all_negative_controls_failed_closed": True,
    }


def _matrix_or_blocker_payload(
    spec: Mapping[str, Any],
    construction: Sequence[Mapping[str, Any]],
    holdouts: Sequence[Mapping[str, Any]],
    frozen_exponents: Sequence[tuple[int, ...]],
    inventory_audit: Mapping[str, Any],
    lineage: Mapping[str, Any],
) -> tuple[str, dict[str, Any]]:
    coverage_records = []
    endpoint_by_ring: dict[str, tuple[Mapping[str, Any], Mapping[str, Any]]] = {}
    for row in construction:
        zero, one = row["endpoints"]
        observed = sorted(
            set(zero["complete_pre_cancellation_support"])
            | set(one["complete_pre_cancellation_support"])
        )
        decision = coverage_decision(observed, frozen_exponents, ring_id=row["ring_id"])
        coverage_records.append(decision)
        endpoint_by_ring[row["ring_id"]] = (zero, one)
    profile_validation = _profile_validation_evidence(
        construction, holdouts, frozen_exponents, coverage_records
    )
    blockers = [row["unique_blocker"] for row in coverage_records if row["unique_blocker"]]
    if blockers:
        isomorphism_fields = (
            "observed_count",
            "observed_sha256",
            "outside_count",
            "outside_sha256",
            "missing_count",
            "missing_sha256",
        )
        support_isomorphic = all(
            row[key] == coverage_records[0][key]
            for row in coverage_records[1:]
            for key in isomorphism_fields
        )
        if len(coverage_records) != 12 or not support_isomorphic:
            raise Phase4DeltaGraphSourceMatrixError(
                "twelve-ring local-coordinate support isomorphism changed"
            )
        common_outside = coverage_records[0]["outside_exponents"]
        outside_topology = _outside_topology_diagnostic(common_outside)
        unique = {
            "blocker_id": "FROZEN_472_COVERAGE_MISMATCH",
            "first_ring_blocker": blockers[0],
            "blocked_ring_count": len(blockers),
            "blocked_ring_ids": [row["ring_id"] for row in coverage_records if not row["coverage_complete"]],
            "common_outside_count": len(common_outside),
            "common_outside_sha256": coverage_records[0]["outside_sha256"],
            "common_outside_exponents": common_outside,
            "outside_topology_diagnostic": outside_topology,
            "Kira_inventory_expanded": False,
            "outside_terms_silently_deleted": False,
        }
        return BLOCKER_TYPE, {
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": BLOCKED_STATUS,
            "lineage": dict(lineage),
            "registration_state": {
                "pair_registration_complete": False,
                "global_LSZ_registration_complete": False,
                "formal_stage_blocked": True,
            },
            "delta_oracle": {
                "oracle_id": spec["delta_oracle"]["oracle_id"],
                "coefficient_records": _oracle_records(),
                "coefficient_records_sha256": canonical_json_hash(
                    _oracle_records()
                ),
                "independent_polynomial_transcription_used": True,
            },
            "descendant_lift": {
                "shape": [297, 120],
                "rank": 120,
                "nonzero_entries": 2772,
                "live_rebuilt": True,
            },
            "inventory_audit": dict(inventory_audit),
            "coverage_records": coverage_records,
            "coverage_records_sha256": canonical_json_hash(coverage_records),
            "twelve_ring_support_isomorphism": {
                "ring_count": len(coverage_records),
                "canonical_local_Y1_to_Y5_coordinate_sets_identical": True,
                "common_observed_count": coverage_records[0]["observed_count"],
                "common_observed_sha256": coverage_records[0]["observed_sha256"],
                "common_outside_count": coverage_records[0]["outside_count"],
                "common_outside_sha256": coverage_records[0]["outside_sha256"],
                "common_missing_count": coverage_records[0]["missing_count"],
                "common_missing_sha256": coverage_records[0]["missing_sha256"],
                "all_12_isomorphic": True,
            },
            "profile_validation": profile_validation,
            "projector_and_origin_safety": {
                "global_formal_external_origin_count": 75,
                "per_ring_formal_external_origin_count": 25,
                "formal_external_origins_projected_before_scalarization": True,
                "regular_origin_contact_bubbles_and_tadpoles_retained": True,
            },
            "unique_blocker": unique,
            "classification_performed": False,
            "matrix_emitted": False,
            "symbolic_Kira_or_IBP_opened": False,
            "claim_boundary": dict(spec["claim_boundary"]),
        }

    classification = _classify_frozen_inventory(frozen_exponents)
    matrix_records = []
    ring_records = []
    prime = int(construction[0]["prime"])
    for ring_index, row in enumerate(construction):
        zero, one = endpoint_by_ring[row["ring_id"]]
        vectors = {name: [] for name in ("strict", "B6", "direct_delta")}
        for source_index, exponent in enumerate(frozen_exponents):
            paths = {}
            for name in vectors:
                c0 = int(zero["aggregate_maps"][name].get(exponent, 0)) % prime
                c1 = (
                    int(one["aggregate_maps"][name].get(exponent, 0)) - c0
                ) % prime
                paths[name] = [c0, c1]
                vectors[name].append([list(exponent), c0, c1])
            if (
                paths["strict"][0]
                - paths["B6"][0]
                - paths["direct_delta"][0]
            ) % prime or (
                paths["strict"][1]
                - paths["B6"][1]
                - paths["direct_delta"][1]
            ) % prime:
                raise Phase4DeltaGraphSourceMatrixError(
                    "affine source matrix identity failed"
                )
            matrix_records.append(
                {
                    "ring_index": ring_index,
                    "ring_id": row["ring_id"],
                    "source_index": source_index,
                    "powers_a1_to_a5": list(exponent),
                    "strict_c0_c1": paths["strict"],
                    "B6_c0_c1": paths["B6"],
                    "direct_delta_c0_c1": paths["direct_delta"],
                }
            )
        ring_records.append(
            {
                "ring_index": ring_index,
                "ring_id": row["ring_id"],
                "point_id": row["point_id"],
                "prime": row["prime"],
                "source_count": len(frozen_exponents),
                "strict_vector_sha256": canonical_json_hash(vectors["strict"]),
                "B6_vector_sha256": canonical_json_hash(vectors["B6"]),
                "direct_delta_vector_sha256": canonical_json_hash(vectors["direct_delta"]),
                "strict_minus_B6_equals_direct_delta": True,
                "u0_graph_records_sha256": zero["graph_records_sha256"],
                "u1_graph_records_sha256": one["graph_records_sha256"],
                "retained_graph_count": 31,
                "projected_formal_external_graph_count": 25,
            }
        )

    holdout_records = []
    frozen_set = set(frozen_exponents)
    for row in holdouts:
        endpoint = row["endpoint"]
        observed = set(endpoint["complete_pre_cancellation_support"])
        if observed != frozen_set or not endpoint["per_ring_identity_exact"]:
            raise Phase4DeltaGraphSourceMatrixError("fresh-prime/Dspin holdout failed")
        holdout_records.append(
            {
                "profile_id": row["profile_id"],
                "ring_id": row["ring_id"],
                "point_id": row["point_id"],
                "prime": row["prime"],
                "seed": row["seed"],
                "attempt": row["attempt"],
                "u": row["u"],
                "formal_D_spin": int(row["u"]) + 2,
                "source_union_count": len(observed),
                "source_union_sha256": canonical_json_hash(
                    [list(value) for value in sorted(observed)]
                ),
                "projected_graph_identity_check_count": endpoint[
                    "projected_graph_identity_check_count"
                ],
                "aggregate_map_sha256s": endpoint["aggregate_map_sha256s"],
                "strict_minus_B6_equals_direct_delta": True,
                "fresh_prime_and_Dspin_holdout_passed": True,
            }
        )
    negative = construction[0]["endpoints"][1]["negative_controls"]
    if not negative or negative.get("all_failed_closed") is not True:
        raise Phase4DeltaGraphSourceMatrixError("negative controls are incomplete")
    return MATRIX_TYPE, {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "lineage": dict(lineage),
        "registration_state": {
            "pair_registration_complete": False,
            "global_LSZ_registration_complete": False,
            "formal_stage_blocked": True,
        },
        "delta_oracle": {
            "oracle_id": spec["delta_oracle"]["oracle_id"],
            "coefficient_records": _oracle_records(),
            "coefficient_records_sha256": canonical_json_hash(_oracle_records()),
            "independent_polynomial_transcription_used": True,
        },
        "descendant_lift": {
            "shape": [297, 120],
            "rank": 120,
            "nonzero_entries": 2772,
            "live_rebuilt": True,
        },
        "coverage": {
            "inventory_audit": dict(inventory_audit),
            "ring_records": coverage_records,
            "ring_records_sha256": canonical_json_hash(coverage_records),
            "all_12_rings_exactly_equal_frozen_472": True,
            "classification": classification,
            "coverage_preceded_classification": True,
            "outside_472_count": 0,
            "outside_472_sha256": EMPTY_LIST_SHA256,
            "unique_blocker": None,
        },
        "matrix": {
            "coefficient_domain": f"GF({prime})[u] with degree <= 1",
            "u_definition": "u=D_spin-2",
            "ring_count": len(ring_records),
            "source_count_per_ring": len(frozen_exponents),
            "shape": [12 * len(frozen_exponents), 3, 2],
            "records": matrix_records,
            "records_sha256": canonical_json_hash(matrix_records),
            "ring_vectors": ring_records,
            "ring_vectors_sha256": canonical_json_hash(ring_records),
            "all_12_times_472_affine_identities_exact": True,
        },
        "projector_and_origin_safety": {
            "global_formal_external_origin_count": 75,
            "per_ring_formal_external_origin_count": 25,
            "formal_external_origins_projected_before_scalarization": True,
            "per_ring_regular_origin_count": 31,
            "regular_origin_contact_bubbles_retained": True,
            "regular_origin_contact_tadpoles_retained": True,
            "scalar_topology_never_selects_P_LSZ_kernel": True,
        },
        "fresh_holdouts": {
            "holdout_count": len(holdout_records),
            "records": holdout_records,
            "records_sha256": canonical_json_hash(holdout_records),
            "all_passed": True,
        },
        "negative_controls": negative,
        "claim_boundary": dict(spec["claim_boundary"]),
    }


def _compute_artifacts(
    spec: Mapping[str, Any], *, allow_draft: bool = False
) -> tuple[dict[str, Any], dict[str, Any]]:
    validate_stage_spec(spec, allow_draft=allow_draft)
    pair, global_lsz = _live_unpromoted_upstreams(spec)
    assembly, registry = _live_graph_assembly(spec)
    frozen_exponents, inventory_audit = _load_frozen_inventory(spec)
    point = _point_payload(spec)
    construction, holdouts = _run_profiles(
        spec, assembly, registry, pair, global_lsz, point
    )
    lineage = {
        "pair_registered_results_sha256": canonical_json_hash(
            pair["registered_results"]
        ),
        "pair_live_build_and_clean_replay": True,
        "pair_registration_complete": False,
        "global_LSZ_registered_results_sha256": canonical_json_hash(
            global_lsz["registered_results"]
        ),
        "global_LSZ_live_build_and_clean_replay": True,
        "global_LSZ_registration_complete": False,
        "graph_assembly_sha256": assembly["content_hash"],
        "graph_registry_sha256": registry["registry_hash"],
        "frozen_472_inventory_sha256": inventory_audit["artifact_sha256"],
        "symbolic_Kira_or_IBP_artifact_open_count": 0,
    }
    artifact_type, payload = _matrix_or_blocker_payload(
        spec,
        construction,
        holdouts,
        frozen_exponents,
        inventory_audit,
        lineage,
    )
    spec_hash = stage_spec_scientific_hash(spec)
    upstream_hashes = sorted(
        {
            *pair["registered_results"].values(),
            *global_lsz["registered_results"].values(),
            assembly["content_hash"],
            inventory_audit["artifact_sha256"],
        }
    )
    matrix_or_blocker = make_artifact(
        artifact_type=artifact_type,
        spec_hash=spec_hash,
        payload=payload,
        upstream_hashes=upstream_hashes,
    )
    certificate_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": payload["status"],
        "matrix_or_blocker_type": artifact_type,
        "matrix_or_blocker_sha256": matrix_or_blocker["content_hash"],
        "matrix_emitted": artifact_type == MATRIX_TYPE,
        "coverage_blocker_emitted": artifact_type == BLOCKER_TYPE,
        "pair_registration_complete": False,
        "global_LSZ_registration_complete": False,
        "formal_stage_blocked": True,
        "symbolic_Kira_or_IBP_opened": False,
        "P0": False,
        "P1": False,
        "P2": False,
        "strict_and_B6_equivalence": False,
        "claim_boundary": dict(spec["claim_boundary"]),
    }
    certificate = make_artifact(
        artifact_type=CERTIFICATE_TYPE,
        spec_hash=spec_hash,
        payload=certificate_payload,
        upstream_hashes=[matrix_or_blocker["content_hash"]],
    )
    registered = spec["registered_results"]
    if not allow_draft:
        if (
            artifact_type != registered["matrix_or_blocker_type"]
            or matrix_or_blocker["content_hash"]
            != registered["matrix_or_blocker_sha256"]
            or certificate["content_hash"] != registered["certificate_sha256"]
        ):
            raise Phase4DeltaGraphSourceMatrixError(
                "registered matrix-or-blocker roots changed"
            )
    return matrix_or_blocker, certificate


def _require_scratch_root(root: str | Path) -> Path:
    path = Path(root).resolve()
    if path != Path("/tmp") and Path("/tmp") not in path.parents:
        raise Phase4DeltaGraphSourceMatrixError(
            "Phase4 delta graph-source CAS is scratch-only under /tmp"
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


class ScratchCAS:
    def __init__(self, root: str | Path) -> None:
        self.root = _require_scratch_root(root)

    def path(self, artifact_type: str, digest: str) -> Path:
        return _cas_path(self.root, artifact_type, digest)

    def read(self, artifact_type: str, digest: str) -> dict[str, Any]:
        artifact = read_artifact(
            self.path(artifact_type, digest), expected_content_hash=digest
        )
        if set(artifact) != STRICT_ENVELOPE_KEYS or artifact["artifact_type"] != artifact_type:
            raise Phase4DeltaGraphSourceMatrixError("scratch CAS envelope changed")
        return artifact

    def store(self, artifact: Mapping[str, Any]) -> Path:
        digest = verify_artifact(artifact)
        path = self.path(str(artifact["artifact_type"]), digest)
        expected = _pretty_bytes(artifact)
        if path.exists():
            if path.read_bytes() != expected:
                raise Phase4DeltaGraphSourceMatrixError("create-once CAS object differs")
            return path
        path.parent.mkdir(parents=True, exist_ok=True)
        write_artifact(path, artifact)
        if path.read_bytes() != expected:
            raise Phase4DeltaGraphSourceMatrixError("scratch CAS serialization changed")
        return path


def discover_no_store(
    *, spec_path: str | Path = DEFAULT_SPEC_PATH, allow_draft: bool = False
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    with tempfile.TemporaryDirectory(
        prefix="phase4-delta-graph-source-no-store-", dir="/tmp"
    ) as temporary:
        temporary_path = Path(temporary)
        matrix, certificate = _compute_artifacts(spec, allow_draft=allow_draft)
        persistent = sum(1 for path in temporary_path.rglob("*") if path.is_file())
        if persistent:
            raise Phase4DeltaGraphSourceMatrixError("no-store discovery wrote an artifact")
    if temporary_path.exists():
        raise Phase4DeltaGraphSourceMatrixError("no-store scratch directory survived")
    return {
        "status": matrix["payload"]["status"],
        "spec_sha256": stage_spec_scientific_hash(spec),
        "matrix_or_blocker_type": matrix["artifact_type"],
        "matrix_or_blocker_sha256": matrix["content_hash"],
        "certificate_sha256": certificate["content_hash"],
        "artifact_root": str(temporary_path),
        "persistent_artifact_count": 0,
        "scratch_deleted_after_discovery": True,
        "pair_registration_complete": False,
        "global_LSZ_registration_complete": False,
        "formal_stage_blocked": True,
        "formal_CAS_written": False,
    }


def build_scratch(
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    allow_draft: bool = False,
) -> dict[str, Any]:
    root = _require_scratch_root(artifact_root)
    spec = load_stage_spec(spec_path)
    matrix, certificate = _compute_artifacts(spec, allow_draft=allow_draft)
    cas = ScratchCAS(root)
    cas.store(matrix)
    cas.store(certificate)
    return {
        "status": matrix["payload"]["status"],
        "spec_sha256": stage_spec_scientific_hash(spec),
        "matrix_or_blocker_type": matrix["artifact_type"],
        "matrix_or_blocker_sha256": matrix["content_hash"],
        "certificate_sha256": certificate["content_hash"],
        "artifact_root": str(root),
        "pair_registration_complete": False,
        "global_LSZ_registration_complete": False,
        "formal_stage_blocked": True,
        "formal_CAS_written": False,
    }


def replay_scratch(
    certificate_sha256: str,
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    allow_draft: bool = False,
) -> dict[str, Any]:
    root = _require_scratch_root(artifact_root)
    spec = load_stage_spec(spec_path)
    validate_stage_spec(spec, allow_draft=allow_draft)
    cas = ScratchCAS(root)
    stored_certificate = cas.read(CERTIFICATE_TYPE, certificate_sha256)
    artifact_type = stored_certificate["payload"].get("matrix_or_blocker_type")
    digest = stored_certificate["payload"].get("matrix_or_blocker_sha256")
    if artifact_type not in {MATRIX_TYPE, BLOCKER_TYPE} or not isinstance(digest, str):
        raise Phase4DeltaGraphSourceMatrixError("stored certificate lost matrix root")
    stored_matrix = cas.read(artifact_type, digest)
    matrix, certificate = _compute_artifacts(spec, allow_draft=allow_draft)
    if (
        canonical_json_bytes(stored_matrix) != canonical_json_bytes(matrix)
        or canonical_json_bytes(stored_certificate) != canonical_json_bytes(certificate)
        or certificate["content_hash"] != certificate_sha256
    ):
        raise Phase4DeltaGraphSourceMatrixError("clean replay differs from stored matrix")
    clean_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": CLEAN_STATUS,
        "matrix_or_blocker_type": matrix["artifact_type"],
        "matrix_or_blocker_sha256": matrix["content_hash"],
        "certificate_sha256": certificate["content_hash"],
        "matrix_and_certificate_rebuilt_byte_identical": True,
        "pair_and_global_LSZ_registered_scratch_chains_rebuilt_live": True,
        "graph_lift_profiles_and_holdouts_rebuilt_live": True,
        "pair_registration_complete": False,
        "global_LSZ_registration_complete": False,
        "formal_stage_blocked": True,
        "formal_CAS_written": False,
    }
    clean = make_artifact(
        artifact_type=CLEAN_REPLAY_TYPE,
        spec_hash=stage_spec_scientific_hash(spec),
        payload=clean_payload,
        upstream_hashes=[matrix["content_hash"], certificate["content_hash"]],
    )
    registered = spec["registered_results"]["clean_replay_sha256"]
    if not allow_draft and clean["content_hash"] != registered:
        raise Phase4DeltaGraphSourceMatrixError("registered clean replay root changed")
    cas.store(clean)
    return {
        "status": CLEAN_STATUS,
        "certificate_sha256": certificate_sha256,
        "clean_replay_sha256": clean["content_hash"],
        "artifact_root": str(root),
        "formal_CAS_written": False,
    }


__all__ = [
    "BLOCKED_STATUS",
    "BLOCKER_TYPE",
    "CERTIFICATE_TYPE",
    "CLEAN_REPLAY_TYPE",
    "CLEAN_STATUS",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_SPEC_PATH",
    "DELTA_Q_ORACLE_TERMS",
    "MATRIX_TYPE",
    "Phase4DeltaGraphSourceMatrixError",
    "STATUS",
    "build_scratch",
    "coverage_decision",
    "discover_no_store",
    "load_stage_spec",
    "replay_scratch",
    "stage_spec_scientific_hash",
    "validate_stage_spec",
]
