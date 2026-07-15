"""Scratch-only global graph-origin ``P_LSZ`` pilot for the Phase-4 pair.

This layer consumes the frozen *registration* of the strict/B6 reference
pair, but deliberately does not promote that pair: its formal CAS remains
unauthorized and absent.  Independently of helicity and numerator
coefficients, the layer rebuilds the 297-graph registry, the exact 297-by-12
color projection, and the all-ring crossing pilot.  It then defines one
diagonal graph-origin projector on the 192 nonzero-color graph union.

Only the 75 external-leg bubble origins are in the kernel.  The 117 remaining
origins are retained, while 105 color-zero tadpoles stay in a separate
structural inventory.  Contact-generated bubbles and tadpoles whose *origin*
is regular inherit diagonal entry one because projection precedes
scalarization.  No raw graph-sum equivalence, IBP, Kira, integration, source
comparison, or P0/P1/P2 claim is made.
"""

from __future__ import annotations

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys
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
from .color_projection import (
    build_color_projection_certificate,
    verify_color_projection_certificate,
)
from .full_basis_all_ring_regular_integrand_map import (
    load_stage_spec as load_all_ring_stage_spec,
    run_pilot as run_all_ring_pilot,
    stage_spec_hash as all_ring_stage_spec_hash,
)
from .full_basis_residual_support_classification import _source_category
from .graph_color_registry import (
    build_graph_color_registry,
    graph_color_spec_hash,
    graph_crossing_action,
    load_graph_color_spec,
    verify_graph_color_registry,
)
from .phase4_b6_reference_pair import (
    load_stage_spec as load_pair_stage_spec,
    stage_spec_scientific_hash as pair_stage_spec_scientific_hash,
    validate_stage_spec as validate_pair_stage_spec,
)


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/phase4_global_difference_lsz_5pt.yaml"
DEFAULT_ARTIFACT_ROOT = Path("artifacts/phase4-global-difference-lsz-cas")

STAGE_ID = "5pt-phase4-global-difference-lsz-pilot-v1"
STATUS = "PHASE4_GLOBAL_DIFFERENCE_P_LSZ_WELL_DEFINED_FORMAL_PAIR_BLOCKED"
CLEAN_STATUS = "PHASE4_GLOBAL_DIFFERENCE_P_LSZ_CLEAN_REPLAY"

PROJECTOR_TYPE = "Phase4GlobalDifferenceLSZGraphOriginProjector"
CERTIFICATE_TYPE = "Phase4GlobalDifferenceLSZPilotCertificate"
CLEAN_REPLAY_TYPE = "Phase4GlobalDifferenceLSZPilotCleanReplay"

PAIR_STAGE_ID = "5pt-phase4-b6-reference-pair-v1"
PAIR_STATUS = "PHASE4_B6_REFERENCE_PAIR_FROZEN_NO_INTEGRATION_CLAIM"
PAIR_SPEC_RAW_SHA256 = (
    "7f88dae631434865e6cd5af7c0e40d605435d2f8fdf4a384a45b869c82c49e73"
)
PAIR_SPEC_SCIENTIFIC_SHA256 = (
    "f68b6dfe59df7b910f6aa06d8f08c2403ce38fe74305d14454e5918796448c0f"
)

GRAPH_REGISTRY_SHA256 = (
    "53952a1c42be539dfb90fee221d059dfb198fea543f8a03ca7b3ac3166883066"
)
COLOR_CERTIFICATE_SHA256 = (
    "507891fcbd09dadeb22e0a0ab560600d4b274489682ee0ef27523cbb1b62b91b"
)
ALL_RING_CROSSING_SHA256 = (
    "6e13a88362aa4599f4787a8619fa367caf19679c3e41ce269a1f199d79732c3c"
)
ALL_RING_PILOT_SHA256 = (
    "29ea2ee0562070440f7df945a16721f2ec9bf27d60b863d555f6858f276d88d4"
)

FORBIDDEN_RUNTIME_PREFIXES = (
    "autobcj_minireplay.phase4_b6_reference_target",
    "autobcj_minireplay.current_formula",
    "autobcj_minireplay.stage04i.five_point",
    "autobcj_minireplay.dynamic_kira_reduction",
    "autobcj_minireplay.symbolic_dynamic_kira_reduction",
    "autobcj_minireplay.kira_explicit_reduction",
    "autobcj_minireplay.helicity_kinematics",
)

STRICT_ENVELOPE_KEYS = {
    "schema_version",
    "artifact_type",
    "spec_hash",
    "payload",
    "upstream_hashes",
    "content_hash",
}


class Phase4GlobalDifferenceLSZError(RuntimeError):
    """Raised when a frozen input, count, projector, or claim boundary drifts."""


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise Phase4GlobalDifferenceLSZError(f"{label} must be an object")
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise Phase4GlobalDifferenceLSZError(f"{label} must be an array")
    return value


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise Phase4GlobalDifferenceLSZError(
            f"{label} schema changed: missing={missing}, extra={extra}"
        )


def _sha256_file(path: Path) -> str:
    digest = sha256()
    try:
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1 << 20), b""):
                digest.update(block)
    except OSError as exc:
        raise Phase4GlobalDifferenceLSZError(f"cannot hash {path}: {exc}") from exc
    return digest.hexdigest()


def _require_hash(value: Any, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or value != value.lower()
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise Phase4GlobalDifferenceLSZError(f"{label} must be a SHA-256 digest")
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
        raise Phase4GlobalDifferenceLSZError(f"cannot load StageSpec: {exc}") from exc
    if not isinstance(parsed, Mapping):
        raise Phase4GlobalDifferenceLSZError("StageSpec must be an object")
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
            "pair_dependency",
            "live_upstreams",
            "projection_contract",
            "ordering_contract",
            "difference_contract",
            "claim_boundary",
            "implementation",
            "execution",
            "formal_CAS",
            "registered_results",
        },
        "Phase4GlobalDifferenceLSZStageSpec",
    )
    if (
        spec.get("schema_version") != 1
        or spec.get("stage_id") != STAGE_ID
        or spec.get("scope")
        != "helicity_independent_global_graph_origin_P_LSZ_for_strict_minus_B6_pair_only"
    ):
        raise Phase4GlobalDifferenceLSZError("StageSpec identity changed")

    pair = _mapping(spec["pair_dependency"], "pair dependency")
    _exact_keys(
        pair,
        {
            "stage_spec_path",
            "stage_spec_raw_sha256",
            "stage_spec_scientific_sha256",
            "stage_id",
            "status",
            "formal_artifact_root",
            "expected_registered_results",
            "registration_complete",
            "formal_stage_blocked",
        },
        "pair dependency",
    )
    if (
        pair.get("stage_spec_path") != "specs/phase4_b6_reference_pair_5pt.yaml"
        or pair.get("stage_spec_raw_sha256") != PAIR_SPEC_RAW_SHA256
        or pair.get("stage_spec_scientific_sha256")
        != PAIR_SPEC_SCIENTIFIC_SHA256
        or pair.get("stage_id") != PAIR_STAGE_ID
        or pair.get("status") != PAIR_STATUS
        or pair.get("formal_artifact_root")
        != "artifacts/phase4-b6-reference-pair"
        or pair.get("registration_complete") is not False
        or pair.get("formal_stage_blocked") is not True
    ):
        raise Phase4GlobalDifferenceLSZError("pair dependency boundary changed")
    registered_pair = _mapping(
        pair["expected_registered_results"], "expected pair registrations"
    )
    expected_pair_keys = {
        "pretarget_sha256",
        "target_sha256",
        "vectors_sha256",
        "certificate_sha256",
        "clean_replay_sha256",
        "column_order_sha256",
        "q_column_order_sha256",
        "reference_coefficients_sha256",
        "delta_coefficients_sha256",
        "strict_vector_sha256",
        "reference_vector_sha256",
        "delta_vector_sha256",
    }
    _exact_keys(registered_pair, expected_pair_keys, "pair registrations")
    for key, value in registered_pair.items():
        _require_hash(value, f"pair registration {key}")

    live = _mapping(spec["live_upstreams"], "live upstreams")
    _exact_keys(
        live,
        {"graph_registry", "color_projection", "all_ring_crossing", "classifier"},
        "live upstreams",
    )
    expected_live = {
        "graph_registry": {
            "spec_path": "specs/graph_color_registry_5pt.yaml",
            "spec_raw_sha256": "c126e25b43adf31b0fc5f8134eac0b3fbfaadda4069b3f008d456f4c1f80cb59",
            "spec_scientific_sha256": "1996003f1946605b991db136c6d7e4f1f9ad6cacb4fcdee75b6ef6c41ed8d217",
            "module_path": "src/autobcj_minireplay/graph_color_registry.py",
            "module_sha256": "575f85132633fd7c75c3a40424cee027d85728576598c353034bc37824ae7c25",
            "registry_sha256": GRAPH_REGISTRY_SHA256,
        },
        "color_projection": {
            "spec_path": "specs/color_projection_5pt.yaml",
            "spec_raw_sha256": "1acce09de1a5ddc28301b02f4b3ad4a06f7e0bed6843bc8ecfa80a31277d107b",
            "spec_scientific_sha256": "c7cd205291716f2a4bafe58114bf45eb8a1b7801ba814da96789da5a59306a3b",
            "module_path": "src/autobcj_minireplay/color_projection.py",
            "module_sha256": "459d4dff01b5aa7fb57d5e58dcac7afbf5e22baf17b04594b704036fca5f5bfb",
            "certificate_sha256": COLOR_CERTIFICATE_SHA256,
        },
        "all_ring_crossing": {
            "spec_path": "specs/full_basis_all_ring_regular_integrand_map_5pt.yaml",
            "spec_raw_sha256": "256636fc3062ddf0ee1cfebaca82145ac8d861a19dd2f9e04c080169d933a0f1",
            "spec_scientific_sha256": "167e9f8790f67333d9322d0d4224700364169bc4f4fd3ef5b554ec55b3d550fe",
            "module_path": "src/autobcj_minireplay/full_basis_all_ring_regular_integrand_map.py",
            "module_sha256": "9ceb15e4a2469ca417b671d128931c34e8951da46977b8834cd9ae269cc60cc7",
            "crossing_commitment_sha256": ALL_RING_CROSSING_SHA256,
            "pilot_sha256": ALL_RING_PILOT_SHA256,
        },
        "classifier": {
            "module_path": "src/autobcj_minireplay/full_basis_residual_support_classification.py",
            "module_sha256": "44ed658d4e56d2bb4d116b7b7da7982ffb276c864ad3581b6d98d3fa625ef015",
            "categories": [
                "REGULAR",
                "FORMAL_EXTERNAL_GRAPH",
                "CONTACT_GENERATED_EXTERNAL_BUBBLE",
                "CONTACT_GENERATED_TADPOLE",
                "CONTACT_GENERATED_ZERO_DENOMINATOR",
            ],
        },
    }
    if json.loads(canonical_json_bytes(live)) != expected_live:
        raise Phase4GlobalDifferenceLSZError("live upstream pins changed")
    for record in live.values():
        pinned = _mapping(record, "live upstream pin")
        for key in ("spec_path", "module_path"):
            if key in pinned and not (ROOT / str(pinned[key])).is_file():
                raise Phase4GlobalDifferenceLSZError(f"missing pinned path {pinned[key]}")
        if "spec_path" in pinned and _sha256_file(ROOT / pinned["spec_path"]) != pinned[
            "spec_raw_sha256"
        ]:
            raise Phase4GlobalDifferenceLSZError("live upstream StageSpec raw pin changed")
        if "module_path" in pinned and _sha256_file(ROOT / pinned["module_path"]) != pinned[
            "module_sha256"
        ]:
            raise Phase4GlobalDifferenceLSZError("live upstream module pin changed")

    projection = _mapping(spec["projection_contract"], "projection contract")
    if projection != {
        "graph_universe_count": 297,
        "nonzero_color_union_count": 192,
        "global_rank": 117,
        "global_kernel_dimension": 75,
        "kernel_topology_family": "external_bubble",
        "color_zero_tadpole_count": 105,
        "color_zero_tadpoles_are_outside_projector_domain": True,
        "ring_channel_count": 12,
        "per_ring_support_count": 56,
        "per_ring_rank": 31,
        "per_ring_kernel_dimension": 25,
        "projector_is_helicity_independent": True,
        "projector_is_idempotent": True,
    }:
        raise Phase4GlobalDifferenceLSZError("projection contract changed")

    ordering = _mapping(spec["ordering_contract"], "ordering contract")
    if ordering != {
        "operation_order": [
            "graph_origin_registry",
            "color_nonzero_union",
            "P_LSZ_graph_origin_projection",
            "numerator_descendant_expansion",
            "scalarization",
        ],
        "projection_precedes_scalarization": True,
        "formal_external_graph_origins_are_killed": True,
        "regular_origin_contact_generated_external_bubbles_are_retained": True,
        "regular_origin_contact_generated_tadpoles_are_retained": True,
        "pilot_coordinate_indices": [0, 1, 2, 3, 7, 11, 19, 31],
        "per_ring_pilot_contact_external_bubble_count": 940,
        "per_ring_pilot_contact_tadpole_count": 1700,
    }:
        raise Phase4GlobalDifferenceLSZError("ordering contract changed")

    difference = _mapping(spec["difference_contract"], "difference contract")
    if difference != {
        "observable": "P_LSZ(A_strict-A_B6)",
        "external_field_identity": "A_LSZ=P_LSZ(A_graph)+(1/2 sum_i delta_Z_i) A_tree",
        "same_external_states_and_scheme_for_both_representations": True,
        "external_field_term_cancels_in_representation_difference": True,
        "tree_zero_or_helicity_specialization_required": False,
        "representation_independent_external_field_term": True,
        "raw_unregulated_graph_sum_equivalence": False,
    }:
        raise Phase4GlobalDifferenceLSZError("difference contract changed")

    claim = _mapping(spec["claim_boundary"], "claim boundary")
    expected_false = {
        "pair_registration_complete",
        "formal_stage_complete",
        "raw_unregulated_graph_sum_equivalence",
        "strict_and_B6_prescription_equivalence",
        "source_comparison_started",
        "Kira_or_IBP_opened",
        "integration_complete",
        "P0",
        "P1",
        "P2",
        "scientific_full_numerator_certificate",
    }
    if (
        claim.get("status") != STATUS
        or claim.get("P_LSZ_global_difference_observable_well_defined") is not True
        or claim.get("formal_stage_blocked") is not True
        or any(claim.get(key) is not False for key in expected_false)
        or set(claim)
        != expected_false
        | {
            "status",
            "P_LSZ_global_difference_observable_well_defined",
            "formal_stage_blocked",
        }
    ):
        raise Phase4GlobalDifferenceLSZError("claim boundary changed")

    implementation = _mapping(spec["implementation"], "implementation")
    implementation_keys = {
        "module_path",
        "module_sha256",
        "cli_path",
        "cli_sha256",
        "test_path",
        "test_sha256",
        "artifact_dag_path",
        "artifact_dag_sha256",
    }
    _exact_keys(implementation, implementation_keys, "implementation")
    for label, path_key, hash_key in (
        ("module", "module_path", "module_sha256"),
        ("CLI", "cli_path", "cli_sha256"),
        ("test", "test_path", "test_sha256"),
        ("artifact DAG", "artifact_dag_path", "artifact_dag_sha256"),
    ):
        expected = implementation[hash_key]
        if expected == "DRAFT":
            if not allow_draft:
                raise Phase4GlobalDifferenceLSZError(f"{label} pin is still DRAFT")
        elif _sha256_file(ROOT / implementation[path_key]) != expected:
            raise Phase4GlobalDifferenceLSZError(f"{label} source pin changed")

    execution = _mapping(spec["execution"], "execution")
    if execution != {
        "scratch_only_under_tmp": True,
        "no_store_discovery_required": True,
        "fresh_process_replay_required": True,
    }:
        raise Phase4GlobalDifferenceLSZError("execution contract changed")
    formal = _mapping(spec["formal_CAS"], "formal CAS")
    if formal != {
        "authorized_to_write_formal_CAS": False,
        "formal_artifact_root": "artifacts/phase4-global-difference-lsz",
    }:
        raise Phase4GlobalDifferenceLSZError("formal CAS boundary changed")
    registered = _mapping(spec["registered_results"], "registered results")
    _exact_keys(
        registered,
        {"projector_sha256", "certificate_sha256", "clean_replay_sha256"},
        "registered results",
    )
    if not allow_draft and any(value == "DRAFT" for value in registered.values()):
        raise Phase4GlobalDifferenceLSZError("result registration is still DRAFT")
    for key, value in registered.items():
        if value != "DRAFT":
            _require_hash(value, key)


def _forbidden_loaded() -> list[str]:
    return sorted(
        name
        for name in sys.modules
        if any(name == prefix or name.startswith(prefix + ".") for prefix in FORBIDDEN_RUNTIME_PREFIXES)
    )


def _pair_dependency_payload(spec: Mapping[str, Any]) -> dict[str, Any]:
    dependency = spec["pair_dependency"]
    path = ROOT / dependency["stage_spec_path"]
    if _sha256_file(path) != dependency["stage_spec_raw_sha256"]:
        raise Phase4GlobalDifferenceLSZError("pair StageSpec raw hash changed")
    pair_spec = load_pair_stage_spec(path)
    validate_pair_stage_spec(pair_spec, posttarget=True)
    if (
        pair_stage_spec_scientific_hash(pair_spec)
        != dependency["stage_spec_scientific_sha256"]
        or pair_spec.get("stage_id") != PAIR_STAGE_ID
        or pair_spec["claim_boundary"].get("status") != PAIR_STATUS
        or pair_spec.get("registered_results")
        != dependency["expected_registered_results"]
    ):
        raise Phase4GlobalDifferenceLSZError("pair StageSpec registration changed")
    formal = pair_spec["formal_CAS"]
    formal_root = ROOT / dependency["formal_artifact_root"]
    if (
        formal.get("authorized_to_write_formal_CAS") is not False
        or formal.get("formal_artifact_root") != dependency["formal_artifact_root"]
        or formal_root.exists()
    ):
        raise Phase4GlobalDifferenceLSZError(
            "pair formal registration state changed; this blocked pilot cannot proceed"
        )
    registrations = dict(pair_spec["registered_results"])
    return {
        "stage_id": PAIR_STAGE_ID,
        "status": PAIR_STATUS,
        "stage_spec_raw_sha256": dependency["stage_spec_raw_sha256"],
        "stage_spec_scientific_sha256": dependency[
            "stage_spec_scientific_sha256"
        ],
        "registered_results": registrations,
        "registered_results_sha256": canonical_json_hash(registrations),
        "registered_result_count": len(registrations),
        "formal_artifact_root": dependency["formal_artifact_root"],
        "formal_CAS_authorized": False,
        "formal_CAS_materialized": False,
        "registration_complete": False,
        "formal_stage_blocked": True,
    }


def _coefficient_rows(color: Mapping[str, Any]) -> tuple[list[dict[str, Any]], dict[str, dict[str, int]]]:
    sparse = color["payload"]["ring_projection"]["sparse_matrix"]
    rows: dict[str, dict[str, int]] = {}
    for row in sparse:
        graph_id = row["graph_id"]
        if graph_id in rows:
            raise Phase4GlobalDifferenceLSZError("color projection repeats a graph")
        coefficients = {
            term["ring_id"]: int(term["coefficient"])
            for term in row["terms"]
            if int(term["coefficient"])
        }
        rows[graph_id] = coefficients
    return list(sparse), rows


def _live_projector_payload(spec: Mapping[str, Any]) -> dict[str, Any]:
    forbidden_before = _forbidden_loaded()
    if forbidden_before:
        raise Phase4GlobalDifferenceLSZError(
            f"forbidden runtime modules loaded before pilot: {forbidden_before}"
        )
    pair = _pair_dependency_payload(spec)

    graph_pin = spec["live_upstreams"]["graph_registry"]
    graph_spec = load_graph_color_spec(ROOT / graph_pin["spec_path"])
    if graph_color_spec_hash(graph_spec) != graph_pin["spec_scientific_sha256"]:
        raise Phase4GlobalDifferenceLSZError("graph registry StageSpec changed")
    registry = build_graph_color_registry(ROOT / graph_pin["spec_path"])
    graph_verification = verify_graph_color_registry(
        registry, ROOT / graph_pin["spec_path"]
    )
    if graph_verification.registry_hash != GRAPH_REGISTRY_SHA256:
        raise Phase4GlobalDifferenceLSZError("live graph registry hash changed")

    color_pin = spec["live_upstreams"]["color_projection"]
    color = build_color_projection_certificate(ROOT / color_pin["spec_path"])
    color_verification = verify_color_projection_certificate(
        color, ROOT / color_pin["spec_path"]
    )
    if (
        color_verification.certificate_hash != COLOR_CERTIFICATE_SHA256
        or color_verification.graph_registry_hash != GRAPH_REGISTRY_SHA256
        or color_verification.ring_matrix_shape != (297, 12)
        or color_verification.ring_rank != 12
    ):
        raise Phase4GlobalDifferenceLSZError("live color projection changed")

    all_ring_pin = spec["live_upstreams"]["all_ring_crossing"]
    all_ring_spec = load_all_ring_stage_spec(ROOT / all_ring_pin["spec_path"])
    if all_ring_stage_spec_hash(all_ring_spec) != all_ring_pin[
        "spec_scientific_sha256"
    ]:
        raise Phase4GlobalDifferenceLSZError("all-ring StageSpec changed")
    all_ring_pilot = run_all_ring_pilot(spec_path=ROOT / all_ring_pin["spec_path"])
    if (
        all_ring_pilot.get("crossing_commitment_sha256")
        != ALL_RING_CROSSING_SHA256
        or all_ring_pilot.get("pilot_sha256") != ALL_RING_PILOT_SHA256
        or all_ring_pilot.get("full_scan_or_CAS_written") is not False
    ):
        raise Phase4GlobalDifferenceLSZError("live all-ring crossing pilot changed")

    graphs = sorted(registry["graphs"], key=lambda row: row["graph_id"])
    graph_by_id = {row["graph_id"]: row for row in graphs}
    _, rows = _coefficient_rows(color)
    if len(graphs) != 297 or set(rows) != set(graph_by_id):
        raise Phase4GlobalDifferenceLSZError("graph/color row registry changed")

    domain_ids = sorted(graph_id for graph_id, row in rows.items() if row)
    zero_ids = sorted(graph_id for graph_id, row in rows.items() if not row)
    kernel_ids = sorted(
        graph_id
        for graph_id in domain_ids
        if graph_by_id[graph_id]["topology_family"] == "external_bubble"
    )
    retained_ids = sorted(set(domain_ids) - set(kernel_ids))
    if (len(domain_ids), len(retained_ids), len(kernel_ids), len(zero_ids)) != (
        192,
        117,
        75,
        105,
    ):
        raise Phase4GlobalDifferenceLSZError(
            "global 192=117+75 and 105 color-zero counts changed"
        )
    if any(
        graph_by_id[graph_id]["topology_family"] != "color_zero_tadpole"
        for graph_id in zero_ids
    ):
        raise Phase4GlobalDifferenceLSZError("color-zero inventory is not 105 tadpoles")

    diagonal_records = [
        {
            "column": index,
            "graph_id": graph_id,
            "origin_topology_family": graph_by_id[graph_id]["topology_family"],
            "diagonal_entry": 0 if graph_id in set(kernel_ids) else 1,
        }
        for index, graph_id in enumerate(domain_ids)
    ]
    diagonal = [row["diagonal_entry"] for row in diagonal_records]
    if (
        sum(diagonal) != 117
        or len(diagonal) - sum(diagonal) != 75
        or [value * value for value in diagonal] != diagonal
    ):
        raise Phase4GlobalDifferenceLSZError("global projector rank or idempotence changed")

    ring_basis = color["payload"]["ring_projection"]["basis"]
    ring_restrictions = []
    for basis in ring_basis:
        ring_id = basis["ring_id"]
        coefficient_records = sorted(
            [graph_id, rows[graph_id].get(ring_id, 0)]
            for graph_id in domain_ids
            if rows[graph_id].get(ring_id, 0)
        )
        support = [row[0] for row in coefficient_records]
        killed = [graph_id for graph_id in support if graph_id in set(kernel_ids)]
        retained = [graph_id for graph_id in support if graph_id in set(retained_ids)]
        if (len(support), len(retained), len(killed)) != (56, 31, 25):
            raise Phase4GlobalDifferenceLSZError(
                f"ring restriction count changed for {ring_id}"
            )
        ring_restrictions.append(
            {
                "ring_id": ring_id,
                "word": basis["word"],
                "support_count": 56,
                "retained_count": 31,
                "kernel_count": 25,
                "support_graph_ids_sha256": canonical_json_hash(support),
                "retained_graph_ids_sha256": canonical_json_hash(retained),
                "kernel_graph_ids_sha256": canonical_json_hash(killed),
                "color_coefficient_records_sha256": canonical_json_hash(
                    coefficient_records
                ),
            }
        )

    crossing_records = []
    base_ring_id = "R_12345"
    base_ids = sorted(graph_by_id)
    for channel in all_ring_spec["ring_channels"]:
        ring_id = channel["ring_id"]
        permutation = tuple(channel["base_to_channel_permutation"])
        records = []
        selected = []
        for base_graph_id in base_ids:
            target_graph_id, sign = graph_crossing_action(
                registry, base_graph_id, permutation
            )
            base_coefficient = rows[base_graph_id].get(base_ring_id, 0)
            target_coefficient = rows[target_graph_id].get(ring_id, 0)
            base_action = 0 if base_graph_id in set(kernel_ids) else (
                1 if base_graph_id in set(retained_ids) else None
            )
            target_action = 0 if target_graph_id in set(kernel_ids) else (
                1 if target_graph_id in set(retained_ids) else None
            )
            if (
                target_coefficient != sign * base_coefficient
                or graph_by_id[target_graph_id]["topology_family"]
                != graph_by_id[base_graph_id]["topology_family"]
                or target_action != base_action
            ):
                raise Phase4GlobalDifferenceLSZError(
                    f"direct graph/color/projector crossing failed in {ring_id}"
                )
            record = [
                base_graph_id,
                target_graph_id,
                sign,
                base_coefficient,
                target_coefficient,
                base_action,
            ]
            records.append(record)
            if base_coefficient:
                selected.append(record)
        if len(records) != 297 or len(selected) != 56:
            raise Phase4GlobalDifferenceLSZError(
                f"direct crossing count changed in {ring_id}"
            )
        crossing_records.append(
            {
                "ring_id": ring_id,
                "base_to_channel_permutation": list(permutation),
                "graph_check_count": len(records),
                "selected_graph_check_count": len(selected),
                "records_sha256": canonical_json_hash(records),
                "selected_records_sha256": canonical_json_hash(selected),
                "P_LSZ_commutes_with_crossing": True,
            }
        )

    pilot_contacts = []
    for summary in all_ring_pilot["channel_summaries"]:
        categories = dict(summary["raw_structural_atom_category_counts"])
        if (
            summary["raw_structural_atom_count"] != 24_570
            or categories.get("REGULAR") != 7_930
            or categories.get("FORMAL_EXTERNAL_GRAPH") != 14_000
            or categories.get("CONTACT_GENERATED_EXTERNAL_BUBBLE") != 940
            or categories.get("CONTACT_GENERATED_TADPOLE") != 1_700
            or categories.get("CONTACT_GENERATED_ZERO_DENOMINATOR") != 0
        ):
            raise Phase4GlobalDifferenceLSZError(
                f"pilot contact count changed for {summary['ring_id']}"
            )
        pilot_contacts.append(
            {
                "ring_id": summary["ring_id"],
                "pilot_raw_atom_count": summary["raw_structural_atom_count"],
                "formal_external_origin_atom_count": categories[
                    "FORMAL_EXTERNAL_GRAPH"
                ],
                "regular_origin_contact_external_bubble_count": categories[
                    "CONTACT_GENERATED_EXTERNAL_BUBBLE"
                ],
                "regular_origin_contact_tadpole_count": categories[
                    "CONTACT_GENERATED_TADPOLE"
                ],
                "regular_origin_contacts_inherit_diagonal_entry": 1,
            }
        )

    semantic_checks = {
        "formal_origin_preempts_contact_subclassification": _source_category(
            {"channel_class": "FORMAL_EXTERNAL_BUBBLE_RETAINED"},
            "TADPOLE_SCALAR_SOURCE",
        )
        == "FORMAL_EXTERNAL_GRAPH",
        "regular_origin_external_bubble_contact_is_not_formal": _source_category(
            {"channel_class": "REGULAR_RETAINED"},
            "EXTERNAL_BUBBLE_SCALAR_SOURCE",
        )
        == "CONTACT_GENERATED_EXTERNAL_BUBBLE",
        "regular_origin_tadpole_contact_is_not_formal": _source_category(
            {"channel_class": "REGULAR_RETAINED"}, "TADPOLE_SCALAR_SOURCE"
        )
        == "CONTACT_GENERATED_TADPOLE",
    }
    if not all(semantic_checks.values()):
        raise Phase4GlobalDifferenceLSZError("graph-origin category semantics changed")

    forbidden_after = _forbidden_loaded()
    if forbidden_after:
        raise Phase4GlobalDifferenceLSZError(
            f"forbidden runtime modules loaded by pilot: {forbidden_after}"
        )
    topology_counts = Counter(row["topology_family"] for row in graphs)
    payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "pair_registration": pair,
        "live_rebuild": {
            "graph_registry_sha256": registry["registry_hash"],
            "graph_registry_count": len(graphs),
            "graph_topology_counts": [
                [name, count] for name, count in sorted(topology_counts.items())
            ],
            "color_projection_certificate_sha256": color["content_hash"],
            "color_projection_shape": [297, 12],
            "color_projection_rank": 12,
            "color_projection_zero_row_count": len(zero_ids),
            "all_ring_crossing_commitment_sha256": all_ring_pilot[
                "crossing_commitment_sha256"
            ],
            "all_ring_pilot_sha256": all_ring_pilot["pilot_sha256"],
            "all_ring_crossing_check_count": sum(
                row["graph_check_count"] for row in crossing_records
            ),
            "crossing_records": crossing_records,
            "crossing_records_sha256": canonical_json_hash(crossing_records),
            "all_live_rebuilds_passed": True,
        },
        "graph_origin_projector": {
            "projector_id": "P_LSZ_global_nonzero_color_graph_union_v1",
            "definition": "diagonal on graph origins before descendant expansion and scalarization",
            "domain_dimension": len(domain_ids),
            "rank": sum(diagonal),
            "kernel_dimension": len(diagonal) - sum(diagonal),
            "idempotent": True,
            "helicity_independent": True,
            "numerator_coefficient_independent": True,
            "domain_graph_ids_sha256": canonical_json_hash(domain_ids),
            "diagonal_records": diagonal_records,
            "diagonal_records_sha256": canonical_json_hash(diagonal_records),
            "retained_graph_count": len(retained_ids),
            "retained_graph_ids_sha256": canonical_json_hash(retained_ids),
            "kernel_graph_count": len(kernel_ids),
            "kernel_graph_ids_sha256": canonical_json_hash(kernel_ids),
            "kernel_origin_topology_family": "external_bubble",
            "ring_restrictions": ring_restrictions,
            "ring_restrictions_sha256": canonical_json_hash(ring_restrictions),
        },
        "separate_color_zero_inventory": {
            "graph_count": len(zero_ids),
            "topology_family": "color_zero_tadpole",
            "graph_ids_sha256": canonical_json_hash(zero_ids),
            "outside_nonzero_color_projector_domain": True,
            "not_counted_as_P_LSZ_kernel": True,
            "not_confused_with_regular_origin_contact_tadpoles": True,
        },
        "pre_scalarization_contact_safety": {
            "operation_order": spec["ordering_contract"]["operation_order"],
            "pilot_coordinate_indices": all_ring_pilot[
                "pilot_coordinate_indices"
            ],
            "classifier_semantic_checks": semantic_checks,
            "per_ring_records": pilot_contacts,
            "per_ring_records_sha256": canonical_json_hash(pilot_contacts),
            "formal_external_origin_killed": True,
            "regular_origin_contact_external_bubbles_retained": True,
            "regular_origin_contact_tadpoles_retained": True,
            "scalar_sector_name_alone_never_selects_the_kernel": True,
        },
        "runtime_read_boundary": {
            "forbidden_prefixes": list(FORBIDDEN_RUNTIME_PREFIXES),
            "forbidden_modules_loaded_before": forbidden_before,
            "forbidden_modules_loaded_after": forbidden_after,
            "helicity_specialization_used": False,
            "numerator_or_runtime_reference_evaluator_used": False,
            "Kira_or_IBP_opened": False,
        },
    }
    return payload


def _certificate_payload(
    spec: Mapping[str, Any], projector_artifact: Mapping[str, Any]
) -> dict[str, Any]:
    projector = projector_artifact["payload"]
    pair = projector["pair_registration"]
    roots = pair["registered_results"]
    graph_projector = projector["graph_origin_projector"]
    if (
        graph_projector["domain_dimension"] != 192
        or graph_projector["rank"] != 117
        or graph_projector["kernel_dimension"] != 75
        or projector["separate_color_zero_inventory"]["graph_count"] != 105
        or pair["registration_complete"] is not False
    ):
        raise Phase4GlobalDifferenceLSZError("certificate prerequisite changed")
    return {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "projector_sha256": projector_artifact["content_hash"],
        "pair_registration": {
            "stage_spec_raw_sha256": pair["stage_spec_raw_sha256"],
            "stage_spec_scientific_sha256": pair[
                "stage_spec_scientific_sha256"
            ],
            "registered_results_sha256": pair["registered_results_sha256"],
            "pair_certificate_sha256": roots["certificate_sha256"],
            "pair_clean_replay_sha256": roots["clean_replay_sha256"],
            "delta_coefficients_sha256": roots["delta_coefficients_sha256"],
            "delta_vector_sha256": roots["delta_vector_sha256"],
            "registration_complete": False,
            "formal_stage_blocked": True,
        },
        "global_projector_summary": {
            "domain_dimension": 192,
            "rank": 117,
            "kernel_dimension": 75,
            "ring_channel_count": 12,
            "per_ring_rank": 31,
            "per_ring_kernel_dimension": 25,
            "separate_color_zero_tadpole_count": 105,
            "helicity_independent": True,
            "acts_on_graph_origin_before_scalarization": True,
            "regular_origin_contact_bubbles_and_tadpoles_retained": True,
        },
        "external_field_difference": {
            "one_loop_identity": spec["difference_contract"][
                "external_field_identity"
            ],
            "common_external_state_and_scheme_assumption": True,
            "strict_external_field_term": "(1/2 sum_i delta_Z_i) A_tree",
            "B6_external_field_term": "(1/2 sum_i delta_Z_i) A_tree",
            "difference": 0,
            "representation_independent": True,
            "tree_zero_or_helicity_specialization_used": False,
        },
        "observable_conclusion": {
            "observable": "P_LSZ(A_strict-A_B6)",
            "well_defined_on_frozen_graph_origin_space": True,
            "raw_unregulated_graph_sum_equivalence": False,
            "strict_and_B6_prescription_equivalence": False,
            "integration_or_IBP_statement": False,
            "conclusion_scope": (
                "only the projected representation difference is well-defined; "
                "no equality of either unregulated graph sum is asserted"
            ),
        },
        "claim_boundary": dict(spec["claim_boundary"]),
    }


def _compute_artifacts(
    spec: Mapping[str, Any], *, allow_draft: bool = False
) -> tuple[dict[str, Any], dict[str, Any]]:
    validate_stage_spec(spec, allow_draft=allow_draft)
    spec_hash = stage_spec_scientific_hash(spec)
    projector_payload = _live_projector_payload(spec)
    pair_roots = projector_payload["pair_registration"]["registered_results"]
    projector = make_artifact(
        artifact_type=PROJECTOR_TYPE,
        spec_hash=spec_hash,
        payload=projector_payload,
        upstream_hashes=sorted(
            {
                *pair_roots.values(),
                GRAPH_REGISTRY_SHA256,
                COLOR_CERTIFICATE_SHA256,
                ALL_RING_CROSSING_SHA256,
                ALL_RING_PILOT_SHA256,
            }
        ),
    )
    certificate = make_artifact(
        artifact_type=CERTIFICATE_TYPE,
        spec_hash=spec_hash,
        payload=_certificate_payload(spec, projector),
        upstream_hashes=[projector["content_hash"]],
    )
    registered = spec["registered_results"]
    if not allow_draft:
        if (
            projector["content_hash"] != registered["projector_sha256"]
            or certificate["content_hash"] != registered["certificate_sha256"]
        ):
            raise Phase4GlobalDifferenceLSZError("registered artifact root changed")
    return projector, certificate


def _require_scratch_root(root: str | Path) -> Path:
    path = Path(root).resolve()
    if path != Path("/tmp") and Path("/tmp") not in path.parents:
        raise Phase4GlobalDifferenceLSZError(
            "Phase4 global-difference LSZ CAS is scratch-only under /tmp"
        )
    return path


def _cas_path(root: Path, artifact_type: str, content_hash: str) -> Path:
    return root / artifact_type / f"{content_hash}.json"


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

    def path(self, artifact_type: str, content_hash: str) -> Path:
        return _cas_path(self.root, artifact_type, content_hash)

    def read(self, artifact_type: str, content_hash: str) -> dict[str, Any]:
        artifact = read_artifact(
            self.path(artifact_type, content_hash),
            expected_content_hash=content_hash,
        )
        if set(artifact) != STRICT_ENVELOPE_KEYS or artifact["artifact_type"] != artifact_type:
            raise Phase4GlobalDifferenceLSZError("scratch CAS envelope changed")
        return artifact

    def store(self, artifact: Mapping[str, Any]) -> Path:
        content_hash = verify_artifact(artifact)
        path = self.path(str(artifact["artifact_type"]), content_hash)
        expected = _pretty_bytes(artifact)
        if path.exists():
            if path.read_bytes() != expected:
                raise Phase4GlobalDifferenceLSZError("create-once CAS object differs")
            return path
        path.parent.mkdir(parents=True, exist_ok=True)
        write_artifact(path, artifact)
        if path.read_bytes() != expected:
            raise Phase4GlobalDifferenceLSZError("scratch CAS serialization changed")
        return path


def discover_no_store(
    *, spec_path: str | Path = DEFAULT_SPEC_PATH, allow_draft: bool = False
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    temporary_path: Path
    with tempfile.TemporaryDirectory(
        prefix="phase4-global-difference-lsz-no-store-", dir="/tmp"
    ) as temporary:
        temporary_path = Path(temporary)
        projector, certificate = _compute_artifacts(spec, allow_draft=allow_draft)
        persistent_count = sum(1 for path in temporary_path.rglob("*") if path.is_file())
        if persistent_count:
            raise Phase4GlobalDifferenceLSZError("no-store discovery wrote an artifact")
    if temporary_path.exists():
        raise Phase4GlobalDifferenceLSZError("no-store scratch directory was not deleted")
    return {
        "status": STATUS,
        "spec_sha256": stage_spec_scientific_hash(spec),
        "projector_sha256": projector["content_hash"],
        "certificate_sha256": certificate["content_hash"],
        "artifact_root": str(temporary_path),
        "persistent_artifact_count": 0,
        "scratch_deleted_after_discovery": True,
        "pair_registration_complete": False,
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
    projector, certificate = _compute_artifacts(spec, allow_draft=allow_draft)
    cas = ScratchCAS(root)
    cas.store(projector)
    cas.store(certificate)
    return {
        "status": STATUS,
        "spec_sha256": stage_spec_scientific_hash(spec),
        "projector_sha256": projector["content_hash"],
        "certificate_sha256": certificate["content_hash"],
        "artifact_root": str(root),
        "pair_registration_complete": False,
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
    stored_projector_sha256 = stored_certificate["payload"].get("projector_sha256")
    if not isinstance(stored_projector_sha256, str):
        raise Phase4GlobalDifferenceLSZError("stored certificate lost projector root")
    stored_projector = cas.read(PROJECTOR_TYPE, stored_projector_sha256)
    projector, certificate = _compute_artifacts(spec, allow_draft=allow_draft)
    if (
        canonical_json_bytes(stored_projector) != canonical_json_bytes(projector)
        or canonical_json_bytes(stored_certificate) != canonical_json_bytes(certificate)
        or certificate["content_hash"] != certificate_sha256
    ):
        raise Phase4GlobalDifferenceLSZError("clean replay differs from stored pilot")
    clean_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": CLEAN_STATUS,
        "projector_sha256": projector["content_hash"],
        "certificate_sha256": certificate["content_hash"],
        "projector_rebuilt_byte_identical": True,
        "certificate_rebuilt_byte_identical": True,
        "graph_registry_color_and_all_ring_crossing_rebuilt_live": True,
        "pair_registration_complete": False,
        "formal_stage_blocked": True,
        "formal_CAS_written": False,
    }
    clean = make_artifact(
        artifact_type=CLEAN_REPLAY_TYPE,
        spec_hash=stage_spec_scientific_hash(spec),
        payload=clean_payload,
        upstream_hashes=[projector["content_hash"], certificate["content_hash"]],
    )
    registered = spec["registered_results"]["clean_replay_sha256"]
    if not allow_draft and clean["content_hash"] != registered:
        raise Phase4GlobalDifferenceLSZError("registered clean replay root changed")
    cas.store(clean)
    return {
        "status": CLEAN_STATUS,
        "certificate_sha256": certificate_sha256,
        "clean_replay_sha256": clean["content_hash"],
        "artifact_root": str(root),
        "formal_CAS_written": False,
    }


__all__ = [
    "CERTIFICATE_TYPE",
    "CLEAN_REPLAY_TYPE",
    "CLEAN_STATUS",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_SPEC_PATH",
    "PROJECTOR_TYPE",
    "Phase4GlobalDifferenceLSZError",
    "STATUS",
    "build_scratch",
    "discover_no_store",
    "load_stage_spec",
    "replay_scratch",
    "stage_spec_scientific_hash",
    "validate_stage_spec",
]
