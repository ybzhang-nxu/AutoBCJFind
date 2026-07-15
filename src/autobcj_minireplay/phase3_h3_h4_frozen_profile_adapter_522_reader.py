"""No-store H3/H4 frozen-point adapter and exact-Q(d) 522-table reader.

The stage reads only the frozen validation ledgers and the formally promoted
522-row reduction table.  It defines H3/H4 profile metadata and specializes
the canonical shifted-basis coefficients at the twelve frozen points while
leaving ``d`` symbolic.  It never opens a target, graph-source coefficient,
master-integral evaluator, or formal artifact writer.
"""

from __future__ import annotations

import ast
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
from fractions import Fraction
from hashlib import sha256
import inspect
import json
from multiprocessing import get_context
from pathlib import Path
import resource
from time import perf_counter, process_time
from typing import Any, Mapping, Sequence

import sympy as sp
import yaml

from .artifact_dag import canonical_json_bytes, canonical_json_hash, read_artifact
from .symbolic_dynamic_kira_reduction import CanonicalRational


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = (
    ROOT / "specs/phase3_h3_h4_frozen_profile_adapter_522_reader_5pt.yaml"
)
STAGE_ID = "5pt-phase3-h3-h4-frozen-profile-adapter-522-reader-v1"
DRAFT_STATUS = "DRAFT_NO_STORE_PROOF_UNREGISTERED"
REGISTERED_STATUS = (
    "PHASE3_H3_H4_FROZEN_PROFILE_ADAPTER_522_READER_NO_STORE_REGISTERED"
)
PROOF_STATUS = (
    "PHASE3_H3_H4_FROZEN_PROFILE_ADAPTER_522_READER_NO_STORE_VERIFIED"
)
BLOCKER_STATUS = "PHASE3_H3_H4_522_SPECIALIZATION_DENOMINATOR_BLOCKER"
INVARIANT_ORDER = ("s12", "s23", "s34", "s45", "s51")


class Phase3H3H4FrozenProfile522ReaderError(RuntimeError):
    """Fail-closed frozen-input, parser, or specialization error."""


class ExactSpecializationDenominatorBlocker(
    Phase3H3H4FrozenProfile522ReaderError
):
    """An input denominator became the zero polynomial after exact Q specialization."""

    def __init__(self, evidence: Mapping[str, Any]) -> None:
        self.evidence = json.loads(
            canonical_json_bytes(dict(evidence)).decode("utf-8")
        )
        super().__init__(
            f"{BLOCKER_STATUS}: "
            + canonical_json_bytes(self.evidence).decode("utf-8")
        )


def _sha256_file(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _require_hash(value: Any, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise Phase3H3H4FrozenProfile522ReaderError(f"invalid {label} hash")
    return value


def _exact_keys(value: Any, expected: Sequence[str], label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or set(value) != set(expected):
        raise Phase3H3H4FrozenProfile522ReaderError(f"{label} keys changed")
    return value


def _audit_import_tree(source: str, forbidden: Sequence[str]) -> None:
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        raise Phase3H3H4FrozenProfile522ReaderError(
            "adapter/reader source AST is invalid"
        ) from exc
    imports: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if module:
                imports.add(module)
            for alias in node.names:
                imports.add(f"{module}.{alias.name}".strip("."))
                imports.add(alias.name)
    for denied in forbidden:
        suffix = denied.rsplit(".", 1)[-1]
        if any(
            name == denied
            or name.startswith(denied + ".")
            or name == suffix
            or name.endswith("." + suffix)
            for name in imports
        ):
            raise Phase3H3H4FrozenProfile522ReaderError(
                f"forbidden production import present: {denied}"
            )


def _scientific_spec_view(spec: Mapping[str, Any]) -> dict[str, Any]:
    view = deepcopy(dict(spec))
    pins = dict(view["source_pins"])
    view["source_pins"] = {
        key: value for key, value in pins.items() if not key.endswith("sha256")
    }
    view["status"] = "NO_STORE_REGISTRATION_STATE_EXCLUDED"
    view.pop("registration", None)
    boundary = dict(view["claim_boundary"])
    boundary["status"] = "NO_STORE_REGISTRATION_STATE_EXCLUDED"
    boundary.pop("registered_no_store_proof", None)
    view["claim_boundary"] = boundary
    view["no_store_contract"].pop("default_worker_count", None)
    return view


def _validate_spec(spec: Mapping[str, Any]) -> None:
    _exact_keys(
        spec,
        (
            "schema_version",
            "stage_id",
            "status",
            "scope",
            "source_pins",
            "read_boundary",
            "frozen_protocol",
            "profile_adapter",
            "promoted_522",
            "canonical_reader",
            "no_store_contract",
            "registration",
            "claim_boundary",
        ),
        "StageSpec",
    )
    if (
        spec.get("schema_version") != 1
        or spec.get("stage_id") != STAGE_ID
        or spec.get("status") not in {DRAFT_STATUS, REGISTERED_STATUS}
        or spec.get("scope")
        != "answer_blind_frozen_H3_H4_profile_adapter_and_exact_Qd_522_reader_only"
    ):
        raise Phase3H3H4FrozenProfile522ReaderError(
            "StageSpec identity/status/scope changed"
        )
    pins = _exact_keys(
        spec["source_pins"],
        (
            "module_path",
            "module_sha256",
            "script_path",
            "script_sha256",
            "test_path",
            "test_sha256",
            "documentation_path",
            "documentation_sha256",
            "artifact_dag_path",
            "artifact_dag_sha256",
            "public_parser_path",
            "public_parser_sha256",
            "immutable_H1_H2_streaming_path",
            "immutable_H1_H2_streaming_sha256",
            "forbidden_production_imports",
        ),
        "source pins",
    )
    expected_paths = {
        "module_path": "src/autobcj_minireplay/phase3_h3_h4_frozen_profile_adapter_522_reader.py",
        "script_path": "scripts/build_phase3_h3_h4_frozen_profile_adapter_522_reader.py",
        "test_path": "tests/test_phase3_h3_h4_frozen_profile_adapter_522_reader.py",
        "documentation_path": "docs/PHASE3_H3_H4_FROZEN_PROFILE_ADAPTER_522_READER.md",
        "artifact_dag_path": "src/autobcj_minireplay/artifact_dag.py",
        "public_parser_path": "src/autobcj_minireplay/symbolic_dynamic_kira_reduction.py",
        "immutable_H1_H2_streaming_path": "src/autobcj_minireplay/phase3_h1_h2_current_formula_streaming.py",
    }
    if any(pins.get(key) != value for key, value in expected_paths.items()) or pins.get(
        "forbidden_production_imports"
    ) != [
        "autobcj_minireplay.bdk_adjacent_mhv_target",
        "autobcj_minireplay.bdk_nonadjacent_mhv_target",
        "autobcj_minireplay.phase3_h1_h2_bdk_chart_target",
        "autobcj_minireplay.current_formula",
        "autobcj_minireplay.amplitude_profile_integrand_family",
        "autobcj_minireplay.graph_color_assembly",
        "autobcj_minireplay.integrand_reduction_bridge",
        "autobcj_minireplay.scalar_integrals",
    ]:
        raise Phase3H3H4FrozenProfile522ReaderError(
            "source path/forbidden-import registry changed"
        )
    read = _exact_keys(
        spec["read_boundary"],
        (
            "external_target_module_value_or_artifact_read",
            "candidate_numerator_or_Q_lift_read",
            "graph_source_coefficient_read_or_generated",
            "MI_evaluated",
            "Kira_or_IBP_process_started",
            "QCDLoop_or_scalar_backend_started",
            "old_472_table_read_or_modified",
            "H1_H2_engine_modified",
            "formal_CAS_written",
            "no_store_only",
        ),
        "read boundary",
    )
    if read.get("no_store_only") is not True or any(
        read.get(key) is not False for key in set(read) - {"no_store_only"}
    ):
        raise Phase3H3H4FrozenProfile522ReaderError("read boundary changed")
    frozen = _exact_keys(
        spec["frozen_protocol"],
        (
            "selection_root",
            "selection_spec_sha256",
            "selection_type",
            "selection_sha256",
            "selection_bundle_type",
            "selection_bundle_sha256",
            "selection_clean_type",
            "selection_clean_sha256",
            "complex_base_order",
            "extra_parity_order",
            "physical_root",
            "physical_spec_sha256",
            "physical_certificate_type",
            "physical_certificate_sha256",
            "physical_clean_type",
            "physical_clean_sha256",
            "physical_point_type",
            "physical_point_sha256s",
            "physical_request_order",
            "composition_root",
            "composition_spec_sha256",
            "composition_type",
            "composition_sha256",
            "composition_clean_type",
            "composition_clean_sha256",
            "point_record_count",
        ),
        "frozen protocol",
    )
    if frozen.get("complex_base_order") != [
        "complex_generic_0",
        "complex_generic_1",
        "complex_generic_2",
        "complex_generic_3",
        "complex_generic_4",
    ] or frozen.get("extra_parity_order") != [
        "complex_generic_0_parity_conjugate",
        "complex_generic_1_parity_conjugate",
    ] or frozen.get("physical_request_order") != [
        "physical_2to3_request_0",
        "physical_2to3_request_1",
        "physical_2to3_request_2",
        "physical_2to3_request_3",
        "physical_2to3_request_4",
    ] or frozen.get("physical_point_sha256s") != [
        "0050ce9eb42d265b7ea614585ca3c945da5c3d4adae9e5214034625a0aa87efd",
        "62169b8315129d1e87ef75313f243dfaff8166ba8f3a332319a5bf025d222165",
        "7a6967f6d560e6bd05088ee3976b4fab309d8b236f7c6ee9381e7a525a327a0a",
        "c2aed1ca403a32cc4ead0784b41147d24f3fdff8c6c348e4349da4ecdafd4fdf",
        "fd0823c4baf4f07b1c5a64728c7603485af0fe2dea300b3729f0b4c084d9b65a",
    ] or frozen.get("point_record_count") != 12:
        raise Phase3H3H4FrozenProfile522ReaderError(
            "frozen point order/commitment registry changed"
        )
    frozen_roots = {
        "selection_root": "artifacts/phase3-h1-h4-validation-protocol-selection",
        "selection_sha256": "846271db7ba711ebb7d4c78c3d426cd1853834a8a69c5a006149a88d4e54d9fa",
        "selection_bundle_sha256": "7cb45fe84c6d4a65fed81f8bafabc46f8ee09dd37212752a932883ef89eef9e8",
        "selection_clean_sha256": "ab364043ab2e31fb18df5654aea54b34cb55c8a57e6c2fe8464f5169031405b9",
        "physical_root": "artifacts/phase3-h1-h4-physical-2to3-plus-i0-path",
        "physical_certificate_sha256": "f57b6bb78cb70ea382ffdb8c4ba777be2c10d8a061c980fa46ff56af227e9465",
        "physical_clean_sha256": "3a88b053aae27a0d3b2fe358275619ce0d337cc617a36d633925750b658db65c",
        "composition_root": "artifacts/phase3-h1-h4-validation-physical-gate-composition",
        "composition_sha256": "5d037e5b0a52f4764d7d1a93461da3b3fb0b6491da2b9585787eff07814289d8",
        "composition_clean_sha256": "52917bdb32db019babab2e5461d7c463c3479b40a310ce138c6566f3fec0fcf8",
    }
    if any(frozen.get(key) != value for key, value in frozen_roots.items()):
        raise Phase3H3H4FrozenProfile522ReaderError(
            "frozen formal input root registry changed"
        )
    profile = _exact_keys(
        spec["profile_adapter"],
        (
            "point_order",
            "adjacent_invariant_order",
            "pair_lookup",
            "reference_rule",
            "profiles",
            "profile_count_per_point",
            "total_profile_count",
            "spinor_payload_recomputed",
            "polarization_or_graph_source_evaluated",
        ),
        "profile adapter",
    )
    if (
        profile.get("point_order")
        != "complex_base_then_extra_parity_then_physical_requests"
        or profile.get("total_profile_count") != 24
        or profile.get("profile_count_per_point") != 2
        or profile.get("adjacent_invariant_order") != list(INVARIANT_ORDER)
        or profile.get("pair_lookup")
        != {"s12": "12", "s23": "23", "s34": "34", "s45": "45", "s51": "15"}
        or profile.get("reference_rule") != "cyclic_next_leg"
        or profile.get("profiles")
        != [
            {
                "helicity_id": "H3_adjacent_MHV",
                "compact": "--+++",
                "helicities": [-1, -1, 1, 1, 1],
            },
            {
                "helicity_id": "H4_nonadjacent_MHV",
                "compact": "-+-++",
                "helicities": [-1, 1, -1, 1, 1],
            },
        ]
        or profile.get("spinor_payload_recomputed") is not False
        or profile.get("polarization_or_graph_source_evaluated") is not False
    ):
        raise Phase3H3H4FrozenProfile522ReaderError(
            "profile adapter boundary changed"
        )
    promotion = _exact_keys(
        spec["promoted_522"],
        (
            "root",
            "source_spec_sha256",
            "promotion_spec_sha256",
            "raw_type",
            "raw_sha256",
            "table_type",
            "table_sha256",
            "certificate_type",
            "certificate_sha256",
            "ready_type",
            "ready_sha256",
            "clean_type",
            "clean_sha256",
            "source_count",
            "master_count",
            "dense_component_count_per_point",
            "stored_nonzero_shifted_term_count",
            "unique_canonical_expression_count",
            "output_basis_id",
        ),
        "promoted 522",
    )
    if any(
        promotion.get(key) != value
        for key, value in {
            "source_count": 522,
            "master_count": 11,
            "dense_component_count_per_point": 5742,
            "stored_nonzero_shifted_term_count": 341,
            "unique_canonical_expression_count": 327,
            "output_basis_id": "exact_shifted_scalar_5pt_v2",
        }.items()
    ):
        raise Phase3H3H4FrozenProfile522ReaderError(
            "promoted 522 contract changed"
        )
    if (
        promotion.get("root")
        != "artifacts/phase4-symbolic-dynamic-kira-522-inventory-extension-promotion"
        or promotion.get("table_sha256")
        != "ef730c49c5371cd1f20d44e4f7a0ae2349a3b3d999a3c65d437c2c644798ab40"
        or promotion.get("raw_sha256")
        != "ff51c3a70542953137199d7b833951728e0cf7f8caba19de5c9d277bfed3d45f"
        or promotion.get("certificate_sha256")
        != "833327e2ea6351f2c82ce843b5950a2ca9f28a2183213bd3316e930cbe6b60b3"
        or promotion.get("ready_sha256")
        != "df6c60a24fd27abbadcca20988a8796467b5cd1b98769fc074d39a37d886f1cd"
        or promotion.get("clean_sha256")
        != "ae76518c95f1d771dd911807af92efd544c5c2904be0e9df9d0147d8925b2605"
    ):
        raise Phase3H3H4FrozenProfile522ReaderError(
            "promoted 522 formal root registry changed"
        )
    reader = _exact_keys(
        spec["canonical_reader"],
        (
            "public_parser",
            "public_canonicalizer",
            "coefficient_field_input",
            "coefficient_field_output",
            "dimension_symbol_preserved",
            "dimension_substitution_forbidden",
            "adjacent_invariants_specialized_exactly_over_Q",
            "dense_zero_components_materialized_with_denominator_one",
            "denominator_rule",
            "denominator_zero_action",
            "stored_denominator_check_count_per_point",
            "dense_denominator_check_count_per_point",
            "total_dense_denominator_check_count",
            "Kira_or_IBP_execution",
        ),
        "canonical reader",
    )
    if (
        reader.get("dimension_symbol_preserved") != "d"
        or reader.get("dimension_substitution_forbidden") is not True
        or reader.get("coefficient_field_output") != "Frac(Q[d])"
        or reader.get("total_dense_denominator_check_count") != 68904
        or reader.get("Kira_or_IBP_execution") is not False
    ):
        raise Phase3H3H4FrozenProfile522ReaderError(
            "canonical reader contract changed"
        )
    no_store = _exact_keys(
        spec["no_store_contract"],
        (
            "proof_status",
            "blocker_status",
            "adapter_record_count",
            "point_specialization_count",
            "persistent_artifact_count",
            "default_worker_count",
            "deterministic_expression_order",
            "deterministic_point_order",
            "deterministic_dense_order",
        ),
        "no-store contract",
    )
    if (
        no_store.get("proof_status") != PROOF_STATUS
        or no_store.get("blocker_status") != BLOCKER_STATUS
        or no_store.get("adapter_record_count") != 24
        or no_store.get("point_specialization_count") != 12
        or no_store.get("persistent_artifact_count") != 0
        or no_store.get("default_worker_count") != 16
    ):
        raise Phase3H3H4FrozenProfile522ReaderError(
            "no-store execution contract changed"
        )
    registration = _exact_keys(
        spec["registration"],
        (
            "registration_state",
            "draft_status",
            "registered_status",
            "no_store_registration_authorized",
            "adapter_proof_root_sha256",
            "reader_proof_root_sha256",
            "no_store_proof_root_sha256",
            "formal_promotion_authorized",
            "formal_artifact_root",
        ),
        "registration",
    )
    if (
        registration.get("draft_status") != DRAFT_STATUS
        or registration.get("registered_status") != REGISTERED_STATUS
        or registration.get("formal_promotion_authorized") is not False
        or registration.get("formal_artifact_root") != "FORBIDDEN_UNREGISTERED"
    ):
        raise Phase3H3H4FrozenProfile522ReaderError(
            "registration/no-store/formal boundary changed"
        )
    if spec["status"] == DRAFT_STATUS:
        if (
            registration.get("registration_state") != "DRAFT"
            or registration.get("no_store_registration_authorized") is not False
            or any(
                registration.get(key) != "DRAFT_UNREGISTERED"
                for key in (
                    "adapter_proof_root_sha256",
                    "reader_proof_root_sha256",
                    "no_store_proof_root_sha256",
                )
            )
        ):
            raise Phase3H3H4FrozenProfile522ReaderError(
                "draft registration boundary changed"
            )
    else:
        if (
            registration.get("registration_state") != "REGISTERED"
            or registration.get("no_store_registration_authorized") is not True
        ):
            raise Phase3H3H4FrozenProfile522ReaderError(
                "registered no-store boundary changed"
            )
        for key in (
            "adapter_proof_root_sha256",
            "reader_proof_root_sha256",
            "no_store_proof_root_sha256",
        ):
            _require_hash(registration.get(key), f"registered {key}")
    boundary = _exact_keys(
        spec["claim_boundary"],
        (
            "status",
            "profile_adapter_implemented",
            "promoted_522_reader_implemented",
            "registered_no_store_proof",
            "complete_31_graph_522_source_stream",
            "graph_source_coefficients_read_or_generated",
            "candidate_MI_vector_frozen",
            "master_integrals_evaluated",
            "amplitude_assembled",
            "residue_or_spurious_gate_executed",
            "external_target_read",
            "Kira_or_IBP_process_started",
            "formal_CAS_written",
            "scientific_full_numerator_certificate",
        ),
        "claim boundary",
    )
    if (
        boundary.get("status") != spec["status"]
        or boundary.get("profile_adapter_implemented") is not True
        or boundary.get("promoted_522_reader_implemented") is not True
        or boundary.get("registered_no_store_proof")
        is not (spec["status"] == REGISTERED_STATUS)
        or any(
            boundary.get(key) is not False
            for key in set(boundary)
            - {
                "status",
                "profile_adapter_implemented",
                "promoted_522_reader_implemented",
                "registered_no_store_proof",
            }
        )
    ):
        raise Phase3H3H4FrozenProfile522ReaderError(
            "claim boundary changed"
        )


def _source_audit(spec: Mapping[str, Any]) -> None:
    pins = spec["source_pins"]
    entries = (
        ("module_path", "module_sha256", Path(__file__).resolve()),
        ("script_path", "script_sha256", None),
        ("test_path", "test_sha256", None),
        ("documentation_path", "documentation_sha256", None),
        ("artifact_dag_path", "artifact_dag_sha256", None),
        ("public_parser_path", "public_parser_sha256", None),
        (
            "immutable_H1_H2_streaming_path",
            "immutable_H1_H2_streaming_sha256",
            None,
        ),
    )
    for path_key, hash_key, expected in entries:
        path = (ROOT / pins[path_key]).resolve(strict=True)
        if expected is not None and path != expected:
            raise Phase3H3H4FrozenProfile522ReaderError(
                f"{path_key} path pin changed"
            )
        expected_hash = pins[hash_key]
        if expected_hash != "DRAFT" and _sha256_file(path) != expected_hash:
            raise Phase3H3H4FrozenProfile522ReaderError(
                f"{path_key} source pin changed"
            )
    source = inspect.getsource(inspect.getmodule(_source_audit))
    script = (ROOT / pins["script_path"]).read_text(encoding="utf-8")
    forbidden = pins["forbidden_production_imports"]
    _audit_import_tree(source, forbidden)
    _audit_import_tree(script, forbidden)


def load_spec(
    path: Path = DEFAULT_SPEC_PATH,
) -> tuple[dict[str, Any], str, str]:
    raw = path.read_bytes()
    spec = yaml.safe_load(raw)
    if not isinstance(spec, dict):
        raise Phase3H3H4FrozenProfile522ReaderError("StageSpec is not a mapping")
    _validate_spec(spec)
    _source_audit(spec)
    return (
        spec,
        sha256(raw).hexdigest(),
        canonical_json_hash(_scientific_spec_view(spec)),
    )


def _read_typed_path(
    path: Path, *, artifact_type: str, digest: str, spec_hash: str
) -> dict[str, Any]:
    artifact = read_artifact(
        path, expected_content_hash=_require_hash(digest, artifact_type)
    )
    if (
        artifact.get("artifact_type") != artifact_type
        or artifact.get("spec_hash") != spec_hash
    ):
        raise Phase3H3H4FrozenProfile522ReaderError(
            f"typed lineage changed for {artifact_type}"
        )
    return artifact


def _read_typed_root(
    root: Path, *, artifact_type: str, digest: str, spec_hash: str
) -> dict[str, Any]:
    return _read_typed_path(
        root / artifact_type / f"{digest}.json",
        artifact_type=artifact_type,
        digest=digest,
        spec_hash=spec_hash,
    )


def _promoted_exact5_records(spec: Mapping[str, Any]) -> list[dict[str, str]]:
    binding = spec["promoted_522"]
    records = [
        {
            "role": "raw",
            "artifact_type": binding["raw_type"],
            "content_hash": binding["raw_sha256"],
            "spec_hash": binding["source_spec_sha256"],
        },
        {
            "role": "table",
            "artifact_type": binding["table_type"],
            "content_hash": binding["table_sha256"],
            "spec_hash": binding["source_spec_sha256"],
        },
        {
            "role": "certificate",
            "artifact_type": binding["certificate_type"],
            "content_hash": binding["certificate_sha256"],
            "spec_hash": binding["source_spec_sha256"],
        },
        {
            "role": "READY",
            "artifact_type": binding["ready_type"],
            "content_hash": binding["ready_sha256"],
            "spec_hash": binding["promotion_spec_sha256"],
        },
        {
            "role": "clean",
            "artifact_type": binding["clean_type"],
            "content_hash": binding["clean_sha256"],
            "spec_hash": binding["promotion_spec_sha256"],
        },
    ]
    for record in records:
        record["relative_path"] = (
            f"{record['artifact_type']}/{record['content_hash']}.json"
        )
    return records


def _verify_promoted_exact5_layout(
    root: Path, records: Sequence[Mapping[str, str]]
) -> dict[str, Any]:
    expected = [record["relative_path"] for record in records]
    observed = sorted(
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path.is_file() or path.is_symlink()
    )
    if observed != sorted(expected):
        raise Phase3H3H4FrozenProfile522ReaderError(
            "promoted formal exact5 root file set changed: "
            f"missing={sorted(set(expected) - set(observed))}, "
            f"extra={sorted(set(observed) - set(expected))}"
        )
    paths = [root / relative for relative in expected]
    if any(path.is_symlink() or not path.is_file() for path in paths):
        raise Phase3H3H4FrozenProfile522ReaderError(
            "promoted formal exact5 contains a symlink or non-file"
        )
    mtimes = [path.stat().st_mtime_ns for path in paths]
    if any(left >= right for left, right in zip(mtimes, mtimes[1:])):
        raise Phase3H3H4FrozenProfile522ReaderError(
            "promoted formal exact5 root-last mtime order changed"
        )
    return {
        "formal_file_count": len(paths),
        "formal_role_order": [record["role"] for record in records],
        "formal_relative_paths": expected,
        "formal_mtime_ns": mtimes,
        "strict_root_last_mtime_order": True,
        "no_extra_or_missing_files": True,
    }


def _fraction(text: Any, label: str) -> Fraction:
    if not isinstance(text, str):
        raise Phase3H3H4FrozenProfile522ReaderError(f"{label} is not exact text")
    try:
        return Fraction(text)
    except (ValueError, ZeroDivisionError) as exc:
        raise Phase3H3H4FrozenProfile522ReaderError(
            f"{label} is not a rational number"
        ) from exc


def _fraction_text(value: Fraction) -> str:
    return (
        str(value.numerator)
        if value.denominator == 1
        else f"{value.numerator}/{value.denominator}"
    )


def _adjacent_invariants(
    pairs: Sequence[Mapping[str, Any]], lookup: Mapping[str, str], label: str
) -> dict[str, str]:
    by_pair = {record.get("pair"): record for record in pairs}
    if len(by_pair) != 10:
        raise Phase3H3H4FrozenProfile522ReaderError(
            f"{label} pair inventory changed"
        )
    output = {}
    for invariant in INVARIANT_ORDER:
        pair = lookup[invariant]
        if pair not in by_pair:
            raise Phase3H3H4FrozenProfile522ReaderError(
                f"{label} lacks pair {pair}"
            )
        value = _fraction(by_pair[pair]["s_ij"], f"{label}/{invariant}")
        if value == 0:
            raise Phase3H3H4FrozenProfile522ReaderError(
                f"{label}/{invariant} is zero"
            )
        output[invariant] = _fraction_text(value)
    return output


def _complex_point_record(
    raw: Mapping[str, Any], *, point_ordinal: int, point_class: str,
    selection_sha256: str, lookup: Mapping[str, str]
) -> dict[str, Any]:
    point_id = raw.get("point_id")
    spinors = raw.get("spinors")
    pairs = raw.get("pair_letters")
    if (
        not isinstance(point_id, str)
        or not isinstance(spinors, Mapping)
        or not isinstance(pairs, list)
        or canonical_json_hash(spinors) != raw.get("spinors_sha256")
        or canonical_json_hash(pairs) != raw.get("pair_letters_sha256")
    ):
        raise Phase3H3H4FrozenProfile522ReaderError(
            f"complex point {point_ordinal} commitment changed"
        )
    tr5 = _fraction(raw.get("tr5_spinor_convention"), f"{point_id}/tr5")
    invariants = _adjacent_invariants(pairs, lookup, point_id)
    return {
        "point_ordinal": point_ordinal,
        "point_id": point_id,
        "point_class": point_class,
        "parity_of": raw.get("parity_of"),
        "coefficient_domain": raw.get("coefficient_domain"),
        "source_artifact_sha256": selection_sha256,
        "source_record_sha256": canonical_json_hash(raw),
        "spinors_sha256": raw["spinors_sha256"],
        "adjacent_invariants": invariants,
        "adjacent_invariants_sha256": canonical_json_hash(invariants),
        "tr5": {"re": _fraction_text(tr5), "im": "0"},
        "plus_i0_path_sha256": None,
    }


def _physical_point_record(
    artifact: Mapping[str, Any], *, point_ordinal: int,
    expected_request: str, lookup: Mapping[str, str]
) -> dict[str, Any]:
    payload = artifact["payload"]
    point = payload.get("point")
    path = payload.get("plus_i0_path")
    if not isinstance(point, Mapping) or not isinstance(path, Mapping):
        raise Phase3H3H4FrozenProfile522ReaderError(
            f"physical point {point_ordinal} payload changed"
        )
    pairs = point.get("pair_invariants")
    spinors = point.get("spinors")
    if (
        point.get("request_id") != expected_request
        or point.get("generation_attempt") != 1
        or point.get("retry_or_parameter_adjustment") is not False
        or not isinstance(pairs, list)
        or not isinstance(spinors, Mapping)
        or canonical_json_hash(pairs) != point.get("pair_invariants_sha256")
        or canonical_json_hash(spinors) != point.get("spinors_sha256")
        or path.get("retry_eta_origin_path_or_seed_adjustment") is not False
        or path.get("kinematic_factor_count") != 15
    ):
        raise Phase3H3H4FrozenProfile522ReaderError(
            f"physical point {point_ordinal} commitment/order changed"
        )
    tr5 = point.get("tr5")
    if not isinstance(tr5, Mapping):
        raise Phase3H3H4FrozenProfile522ReaderError(
            f"physical point {point_ordinal} tr5 changed"
        )
    tr5_re = _fraction(tr5.get("re"), f"{expected_request}/tr5/re")
    tr5_im = _fraction(tr5.get("im"), f"{expected_request}/tr5/im")
    invariants = _adjacent_invariants(pairs, lookup, expected_request)
    return {
        "point_ordinal": point_ordinal,
        "point_id": expected_request,
        "point_class": "physical_2to3",
        "parity_of": None,
        "coefficient_domain": point.get("coefficient_domain"),
        "source_artifact_sha256": artifact["content_hash"],
        "source_record_sha256": canonical_json_hash(point),
        "spinors_sha256": point["spinors_sha256"],
        "adjacent_invariants": invariants,
        "adjacent_invariants_sha256": canonical_json_hash(invariants),
        "tr5": {
            "re": _fraction_text(tr5_re),
            "im": _fraction_text(tr5_im),
        },
        "plus_i0_path_sha256": canonical_json_hash(path),
    }


def materialize_frozen_profile_adapter(
    spec: Mapping[str, Any],
) -> dict[str, Any]:
    """Read the frozen ledgers and materialize twelve points plus 24 profiles."""

    binding = spec["frozen_protocol"]
    profile_spec = spec["profile_adapter"]
    lookup = profile_spec["pair_lookup"]
    selection_root = (ROOT / binding["selection_root"]).resolve(strict=True)
    selection = _read_typed_root(
        selection_root,
        artifact_type=binding["selection_type"],
        digest=binding["selection_sha256"],
        spec_hash=binding["selection_spec_sha256"],
    )
    bundle = _read_typed_root(
        selection_root,
        artifact_type=binding["selection_bundle_type"],
        digest=binding["selection_bundle_sha256"],
        spec_hash=binding["selection_spec_sha256"],
    )
    clean = _read_typed_root(
        selection_root,
        artifact_type=binding["selection_clean_type"],
        digest=binding["selection_clean_sha256"],
        spec_hash=binding["selection_spec_sha256"],
    )
    if (
        bundle["payload"].get("complex_generic_materialized") != 5
        or bundle["payload"].get("parity_record_count") != 2
        or bundle["payload"].get("external_target_module_value_or_artifact_read")
        is not False
        or clean["payload"].get("byte_identical_live_scientific_rebuild")
        is not True
    ):
        raise Phase3H3H4FrozenProfile522ReaderError(
            "selection bundle/clean boundary changed"
        )
    selection_payload = selection["payload"]
    base = selection_payload.get("complex_generic_quota", {}).get("base_points")
    parity = selection_payload.get("parity_quota", {}).get("records")
    if (
        not isinstance(base, list)
        or not isinstance(parity, list)
        or [record.get("point_id") for record in base]
        != binding["complex_base_order"]
        or [record.get("point_id") for record in parity]
        != binding["extra_parity_order"]
    ):
        raise Phase3H3H4FrozenProfile522ReaderError(
            "complex/parity frozen order changed"
        )
    points = []
    for raw in base:
        points.append(
            _complex_point_record(
                raw,
                point_ordinal=len(points),
                point_class="complex_base",
                selection_sha256=selection["content_hash"],
                lookup=lookup,
            )
        )
    for raw in parity:
        points.append(
            _complex_point_record(
                raw,
                point_ordinal=len(points),
                point_class="complex_parity",
                selection_sha256=selection["content_hash"],
                lookup=lookup,
            )
        )

    physical_root = (ROOT / binding["physical_root"]).resolve(strict=True)
    physical_certificate = _read_typed_root(
        physical_root,
        artifact_type=binding["physical_certificate_type"],
        digest=binding["physical_certificate_sha256"],
        spec_hash=binding["physical_spec_sha256"],
    )
    physical_clean = _read_typed_root(
        physical_root,
        artifact_type=binding["physical_clean_type"],
        digest=binding["physical_clean_sha256"],
        spec_hash=binding["physical_spec_sha256"],
    )
    if (
        physical_certificate["payload"].get("point_sha256s")
        != binding["physical_point_sha256s"]
        or physical_clean["payload"].get("certificate_sha256")
        != physical_certificate["content_hash"]
        or physical_clean["payload"].get(
            "candidate_numerator_MI_Kira_or_external_target_read"
        )
        is not False
    ):
        raise Phase3H3H4FrozenProfile522ReaderError(
            "physical certificate/clean closure changed"
        )
    for digest, request_id in zip(
        binding["physical_point_sha256s"],
        binding["physical_request_order"],
        strict=True,
    ):
        artifact = _read_typed_root(
            physical_root,
            artifact_type=binding["physical_point_type"],
            digest=digest,
            spec_hash=binding["physical_spec_sha256"],
        )
        points.append(
            _physical_point_record(
                artifact,
                point_ordinal=len(points),
                expected_request=request_id,
                lookup=lookup,
            )
        )

    composition_root = (ROOT / binding["composition_root"]).resolve(strict=True)
    composition = _read_typed_root(
        composition_root,
        artifact_type=binding["composition_type"],
        digest=binding["composition_sha256"],
        spec_hash=binding["composition_spec_sha256"],
    )
    composition_clean = _read_typed_root(
        composition_root,
        artifact_type=binding["composition_clean_type"],
        digest=binding["composition_clean_sha256"],
        spec_hash=binding["composition_spec_sha256"],
    )
    gate = composition["payload"].get("gate_decision", {})
    if (
        gate.get("physical_point_branch_gate") is not True
        or gate.get("candidate_MI_frozen") is not False
        or gate.get("H3_H4_amplitude_finite_gate") is not False
        or composition_clean["payload"].get("composition_sha256")
        != composition["content_hash"]
    ):
        raise Phase3H3H4FrozenProfile522ReaderError(
            "physical composition boundary changed"
        )
    if len(points) != binding["point_record_count"]:
        raise Phase3H3H4FrozenProfile522ReaderError("point count changed")

    profiles = []
    for point in points:
        for helicity in profile_spec["profiles"]:
            profiles.append(
                {
                    "profile_ordinal": len(profiles),
                    "point_ordinal": point["point_ordinal"],
                    "point_id": point["point_id"],
                    "point_class": point["point_class"],
                    "helicity_id": helicity["helicity_id"],
                    "compact": helicity["compact"],
                    "helicities": list(helicity["helicities"]),
                    "reference_rule": profile_spec["reference_rule"],
                    "spinors_sha256": point["spinors_sha256"],
                    "adjacent_invariants_sha256": point[
                        "adjacent_invariants_sha256"
                    ],
                }
            )
    if len(profiles) != profile_spec["total_profile_count"]:
        raise Phase3H3H4FrozenProfile522ReaderError("profile count changed")
    core = {
        "point_order": [point["point_id"] for point in points],
        "point_record_count": len(points),
        "point_records": points,
        "point_records_sha256": canonical_json_hash(points),
        "profile_record_count": len(profiles),
        "profile_records": profiles,
        "profile_records_sha256": canonical_json_hash(profiles),
        "H3_compact": "--+++",
        "H4_compact": "-+-++",
        "candidate_numerator_or_graph_source_evaluated": False,
        "external_target_read": False,
    }
    return {**core, "adapter_proof_root_sha256": canonical_json_hash(core)}


def _read_promoted_table(
    spec: Mapping[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    binding = spec["promoted_522"]
    root = (ROOT / binding["root"]).resolve(strict=True)
    exact5_records = _promoted_exact5_records(spec)
    layout = _verify_promoted_exact5_layout(root, exact5_records)
    raw = _read_typed_root(
        root,
        artifact_type=binding["raw_type"],
        digest=binding["raw_sha256"],
        spec_hash=binding["source_spec_sha256"],
    )
    table = _read_typed_root(
        root,
        artifact_type=binding["table_type"],
        digest=binding["table_sha256"],
        spec_hash=binding["source_spec_sha256"],
    )
    certificate = _read_typed_root(
        root,
        artifact_type=binding["certificate_type"],
        digest=binding["certificate_sha256"],
        spec_hash=binding["source_spec_sha256"],
    )
    ready = _read_typed_root(
        root,
        artifact_type=binding["ready_type"],
        digest=binding["ready_sha256"],
        spec_hash=binding["promotion_spec_sha256"],
    )
    clean = _read_typed_root(
        root,
        artifact_type=binding["clean_type"],
        digest=binding["clean_sha256"],
        spec_hash=binding["promotion_spec_sha256"],
    )
    payload = table["payload"]
    rows = payload.get("rows")
    masters = payload.get("bases", {}).get("shifted_master_ids")
    coverage = payload.get("source_coverage", {})
    if (
        not isinstance(rows, list)
        or len(rows) != 522
        or not isinstance(masters, list)
        or len(masters) != 11
        or coverage.get("source_count") != 522
        or payload.get("bases", {}).get("shifted_basis_id")
        != binding["output_basis_id"]
        or certificate["payload"].get("raw_sha256") != raw["content_hash"]
        or certificate["payload"].get("table_sha256") != table["content_hash"]
        or ready["payload"].get("source_raw_sha256") != raw["content_hash"]
        or ready["payload"].get("source_table_sha256") != table["content_hash"]
        or ready["payload"].get("downstream_consumes_only_promotion_root")
        is not True
        or clean["payload"].get("READY_sha256") != ready["content_hash"]
        or clean["payload"].get("source_raw_sha256") != raw["content_hash"]
    ):
        raise Phase3H3H4FrozenProfile522ReaderError(
            "promoted 522 READY/clean/table closure changed"
        )
    return table, {
        "rows": rows,
        "masters": masters,
        "formal_exact5_layout": layout,
        "raw_sha256": raw["content_hash"],
    }


def _sympy_rational(text: str) -> sp.Rational:
    value = _fraction(text, "specialization invariant")
    return sp.Rational(value.numerator, value.denominator)


def _specialize_canonical_expression(
    expression_text: str,
    expected_numerator: str,
    expected_denominator: str,
    invariants: Mapping[str, str],
    *,
    point_id: str,
    expression_sha256: str,
) -> dict[str, Any]:
    """Use the public parser/canonicalizer and retain an exact element of Q(d)."""

    parsed = CanonicalRational.from_text(expression_text)
    if (
        parsed.canonical_expression != expression_text
        or parsed.numerator != expected_numerator
        or parsed.denominator != expected_denominator
    ):
        raise Phase3H3H4FrozenProfile522ReaderError(
            "public canonical parser disagrees with certified serialization"
        )
    d = sp.Symbol("d")
    substitutions = {
        sp.Symbol(name): _sympy_rational(invariants[name])
        for name in INVARIANT_ORDER
    }
    numerator, denominator = sp.fraction(parsed.as_expr())
    specialized_numerator = sp.expand(numerator.subs(substitutions))
    specialized_denominator = sp.expand(denominator.subs(substitutions))
    if specialized_numerator.free_symbols - {d} or specialized_denominator.free_symbols - {d}:
        raise Phase3H3H4FrozenProfile522ReaderError(
            "exact specialization retained a kinematic symbol"
        )
    try:
        numerator_poly = sp.Poly(specialized_numerator, d, domain="QQ")
        denominator_poly = sp.Poly(specialized_denominator, d, domain="QQ")
    except Exception as exc:
        raise Phase3H3H4FrozenProfile522ReaderError(
            "exact specialization is not rational over Q(d)"
        ) from exc
    if denominator_poly.is_zero:
        raise ExactSpecializationDenominatorBlocker(
            {
                "status": BLOCKER_STATUS,
                "point_id": point_id,
                "expression_sha256": expression_sha256,
                "input_denominator": expected_denominator,
                "adjacent_invariants": dict(invariants),
                "dimension_symbol_preserved": "d",
            }
        )
    canonical = CanonicalRational.from_expr(
        numerator_poly.as_expr() / denominator_poly.as_expr()
    )
    if canonical.as_expr().free_symbols - {d}:
        raise Phase3H3H4FrozenProfile522ReaderError(
            "canonical Q(d) result retained a foreign symbol"
        )
    numerator_degree = -1 if numerator_poly.is_zero else int(numerator_poly.degree())
    return {
        "canonical_expression": canonical.canonical_expression,
        "numerator": canonical.numerator,
        "denominator": canonical.denominator,
        "numerator_degree_d": numerator_degree,
        "denominator_degree_d": int(denominator_poly.degree()),
        "denominator_nonzero_polynomial_in_Qd": True,
    }


_WORKER_POINTS: tuple[dict[str, Any], ...] = ()


def _worker_initialize(points: Sequence[Mapping[str, Any]]) -> None:
    global _WORKER_POINTS
    _WORKER_POINTS = tuple(dict(point) for point in points)


def _specialize_expression_worker(task: Mapping[str, Any]) -> dict[str, Any]:
    expression_text = task["canonical_expression"]
    expression_sha256 = task["expression_sha256"]
    specializations = []
    try:
        for point in _WORKER_POINTS:
            specializations.append(
                _specialize_canonical_expression(
                    expression_text,
                    task["numerator"],
                    task["denominator"],
                    point["adjacent_invariants"],
                    point_id=point["point_id"],
                    expression_sha256=expression_sha256,
                )
            )
    except ExactSpecializationDenominatorBlocker as exc:
        return {"ok": False, "blocker": exc.evidence}
    return {
        "ok": True,
        "expression_ordinal": task["expression_ordinal"],
        "expression_sha256": expression_sha256,
        "canonical_expression": expression_text,
        "specializations": specializations,
    }


def _expression_tasks(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    by_expression: dict[str, Mapping[str, Any]] = {}
    term_count = 0
    for source_ordinal, row in enumerate(rows):
        if row.get("source_ordinal") != source_ordinal:
            raise Phase3H3H4FrozenProfile522ReaderError(
                "promoted source ordinal changed"
            )
        for term in row.get("shifted_terms", ()):
            term_count += 1
            coefficient = term.get("coefficient")
            if not isinstance(coefficient, Mapping):
                raise Phase3H3H4FrozenProfile522ReaderError(
                    "shifted coefficient schema changed"
                )
            text = coefficient.get("canonical_expression")
            if not isinstance(text, str):
                raise Phase3H3H4FrozenProfile522ReaderError(
                    "canonical expression is missing"
                )
            prior = by_expression.setdefault(text, coefficient)
            if dict(prior) != dict(coefficient):
                raise Phase3H3H4FrozenProfile522ReaderError(
                    "one canonical expression has inconsistent serialization"
                )
    ordered = sorted(by_expression, key=lambda text: (sha256(text.encode()).hexdigest(), text))
    tasks = []
    for ordinal, text in enumerate(ordered):
        coefficient = by_expression[text]
        tasks.append(
            {
                "expression_ordinal": ordinal,
                "expression_sha256": sha256(text.encode()).hexdigest(),
                "canonical_expression": text,
                "numerator": coefficient["numerator"],
                "denominator": coefficient["denominator"],
            }
        )
    if term_count != 341 or len(tasks) != 327:
        raise Phase3H3H4FrozenProfile522ReaderError(
            "shifted expression inventory changed"
        )
    return tasks


def _run_expression_specializations(
    tasks: Sequence[Mapping[str, Any]],
    points: Sequence[Mapping[str, Any]],
    *,
    workers: int,
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, Any] | None]:
    point_inputs = [
        {
            "point_id": point["point_id"],
            "adjacent_invariants": point["adjacent_invariants"],
        }
        for point in points
    ]
    if workers == 1:
        _worker_initialize(point_inputs)
        results = map(_specialize_expression_worker, tasks)
    else:
        executor = ProcessPoolExecutor(
            max_workers=workers,
            mp_context=get_context("fork"),
            initializer=_worker_initialize,
            initargs=(point_inputs,),
        )
        results = executor.map(_specialize_expression_worker, tasks, chunksize=1)
    output: dict[str, list[dict[str, Any]]] = {}
    blocker = None
    try:
        for expected_ordinal, result in enumerate(results):
            if result.get("ok") is not True:
                blocker = result.get("blocker")
                break
            if result.get("expression_ordinal") != expected_ordinal:
                raise Phase3H3H4FrozenProfile522ReaderError(
                    "parallel expression result order changed"
                )
            output[result["canonical_expression"]] = result["specializations"]
    finally:
        if workers != 1:
            executor.shutdown(wait=True, cancel_futures=True)
    return output, blocker


def specialize_promoted_522_no_store(
    spec: Mapping[str, Any],
    adapter: Mapping[str, Any],
    *,
    workers: int,
) -> dict[str, Any]:
    """Specialize the dense 522x11 shifted table at all twelve frozen points."""

    if type(workers) is not int or not 1 <= workers <= 32:
        raise Phase3H3H4FrozenProfile522ReaderError(
            "workers must be an integer from 1 through 32"
        )
    table, table_view = _read_promoted_table(spec)
    rows = table_view["rows"]
    masters = table_view["masters"]
    tasks = _expression_tasks(rows)
    specializations, blocker = _run_expression_specializations(
        tasks, adapter["point_records"], workers=workers
    )
    if blocker is not None:
        blocker_core = {
            "status": BLOCKER_STATUS,
            "table_sha256": table["content_hash"],
            "adapter_proof_root_sha256": adapter["adapter_proof_root_sha256"],
            "denominator_blocker": blocker,
            "reader_proof_emitted": False,
            "Kira_or_IBP_process_started": False,
            "formal_CAS_written": False,
        }
        return {
            **blocker_core,
            "blocker_root_sha256": canonical_json_hash(blocker_core),
        }

    zero = CanonicalRational.from_text("0")
    zero_component = {
        "canonical_expression": zero.canonical_expression,
        "numerator": zero.numerator,
        "denominator": zero.denominator,
        "numerator_degree_d": -1,
        "denominator_degree_d": 0,
        "denominator_nonzero_polynomial_in_Qd": True,
    }
    point_summaries = []
    global_max_num_degree = -1
    global_max_den_degree = 0
    for point_index, point in enumerate(adapter["point_records"]):
        row_hashes = []
        specialized_nonzero_count = 0
        for source_ordinal, row in enumerate(rows):
            terms = {
                term["target_master"]: term["coefficient"]["canonical_expression"]
                for term in row["shifted_terms"]
            }
            if len(terms) != len(row["shifted_terms"]) or set(terms) - set(masters):
                raise Phase3H3H4FrozenProfile522ReaderError(
                    "shifted master row schema changed"
                )
            component_hashes = []
            for master in masters:
                text = terms.get(master)
                component = (
                    zero_component
                    if text is None
                    else specializations[text][point_index]
                )
                if component["canonical_expression"] != "0":
                    specialized_nonzero_count += 1
                global_max_num_degree = max(
                    global_max_num_degree, component["numerator_degree_d"]
                )
                global_max_den_degree = max(
                    global_max_den_degree, component["denominator_degree_d"]
                )
                component_hashes.append(
                    canonical_json_hash(
                        {
                            "master": master,
                            "canonical_expression": component[
                                "canonical_expression"
                            ],
                            "numerator": component["numerator"],
                            "denominator": component["denominator"],
                        }
                    )
                )
            row_hashes.append(
                canonical_json_hash(
                    {
                        "source_ordinal": source_ordinal,
                        "indices": row["indices"],
                        "ordered_shifted_component_sha256s": component_hashes,
                    }
                )
            )
        point_core = {
            "point_ordinal": point_index,
            "point_id": point["point_id"],
            "adjacent_invariants": point["adjacent_invariants"],
            "adjacent_invariants_sha256": point["adjacent_invariants_sha256"],
            "dense_component_count": len(rows) * len(masters),
            "stored_denominator_check_count": 341,
            "implicit_zero_denominator_one_check_count": 5742 - 341,
            "dense_denominator_check_count": 5742,
            "zero_denominator_count": 0,
            "specialized_nonzero_component_count": specialized_nonzero_count,
            "ordered_row_sha256s_sha256": canonical_json_hash(row_hashes),
            "dimension_symbol_preserved": "d",
        }
        point_summaries.append(
            {**point_core, "point_reader_root_sha256": canonical_json_hash(point_core)}
        )
    reader_core = {
        "raw_sha256": table_view["raw_sha256"],
        "table_sha256": table["content_hash"],
        "formal_exact5_layout": table_view["formal_exact5_layout"],
        "basis_id": spec["promoted_522"]["output_basis_id"],
        "source_count": 522,
        "master_count": 11,
        "point_specialization_count": len(point_summaries),
        "canonical_input_expression_count": len(tasks),
        "stored_nonzero_term_count": 341,
        "dense_component_count_per_point": 5742,
        "total_dense_denominator_check_count": len(point_summaries) * 5742,
        "total_stored_denominator_check_count": len(point_summaries) * 341,
        "zero_denominator_count": 0,
        "maximum_specialized_numerator_degree_d": global_max_num_degree,
        "maximum_specialized_denominator_degree_d": global_max_den_degree,
        "point_reader_summaries": point_summaries,
        "point_reader_roots_sha256": canonical_json_hash(
            [record["point_reader_root_sha256"] for record in point_summaries]
        ),
        "public_parser_used": "CanonicalRational.from_text",
        "public_canonicalizer_used": "CanonicalRational.from_expr",
        "coefficient_field": "Frac(Q[d])",
        "dimension_symbol_preserved": "d",
        "Kira_or_IBP_process_started": False,
        "graph_source_coefficients_read_or_generated": False,
        "MI_evaluated": False,
        "external_target_read": False,
        "formal_CAS_written": False,
    }
    return {**reader_core, "reader_proof_root_sha256": canonical_json_hash(reader_core)}


def _input_snapshot_entries(spec: Mapping[str, Any]) -> list[dict[str, str]]:
    frozen = spec["frozen_protocol"]
    entries: list[dict[str, str]] = []

    def typed(
        role: str, root_key: str, type_key: str, hash_key: str
    ) -> None:
        entries.append(
            {
                "role": role,
                "path": (
                    Path(frozen[root_key])
                    / frozen[type_key]
                    / f"{frozen[hash_key]}.json"
                ).as_posix(),
                "expected_content_hash": frozen[hash_key],
            }
        )

    typed("selection", "selection_root", "selection_type", "selection_sha256")
    typed(
        "selection_bundle",
        "selection_root",
        "selection_bundle_type",
        "selection_bundle_sha256",
    )
    typed(
        "selection_clean",
        "selection_root",
        "selection_clean_type",
        "selection_clean_sha256",
    )
    typed(
        "physical_certificate",
        "physical_root",
        "physical_certificate_type",
        "physical_certificate_sha256",
    )
    typed(
        "physical_clean",
        "physical_root",
        "physical_clean_type",
        "physical_clean_sha256",
    )
    for index, digest in enumerate(frozen["physical_point_sha256s"]):
        entries.append(
            {
                "role": f"physical_point_{index}",
                "path": (
                    Path(frozen["physical_root"])
                    / frozen["physical_point_type"]
                    / f"{digest}.json"
                ).as_posix(),
                "expected_content_hash": digest,
            }
        )
    typed(
        "composition",
        "composition_root",
        "composition_type",
        "composition_sha256",
    )
    typed(
        "composition_clean",
        "composition_root",
        "composition_clean_type",
        "composition_clean_sha256",
    )
    promotion_root = Path(spec["promoted_522"]["root"])
    for record in _promoted_exact5_records(spec):
        entries.append(
            {
                "role": f"promoted_522_{record['role']}",
                "path": (promotion_root / record["relative_path"]).as_posix(),
                "expected_content_hash": record["content_hash"],
            }
        )
    entries.extend(
        [
            {
                "role": "protected_immutable_H1_H2_source",
                "path": spec["source_pins"]["immutable_H1_H2_streaming_path"],
                "expected_content_hash": spec["source_pins"][
                    "immutable_H1_H2_streaming_sha256"
                ],
            },
            {
                "role": "protected_unread_old_472_table",
                "path": "artifacts/symbolic-dynamic-kira/certificates/SymbolicDynamicKiraReductionTable.json",
                "expected_content_hash": "5b7ce38dd7cafceb6f1d96605ccca0b7509019dcb87239f65fb56d5e3b628951",
            },
        ]
    )
    if len(entries) != 19 or len({entry["path"] for entry in entries}) != 19:
        raise Phase3H3H4FrozenProfile522ReaderError(
            "consumed/protected input snapshot inventory changed"
        )
    return entries


def _input_snapshots(spec: Mapping[str, Any]) -> list[dict[str, Any]]:
    records = []
    for entry in _input_snapshot_entries(spec):
        path = ROOT / entry["path"]
        stat = path.stat()
        records.append(
            {
                **entry,
                "size_bytes": stat.st_size,
                "mtime_ns": stat.st_mtime_ns,
            }
        )
    return records


def run_phase3_h3_h4_frozen_profile_522_reader_no_store(
    spec_path: Path = DEFAULT_SPEC_PATH,
    *,
    workers: int | None = None,
) -> dict[str, Any]:
    """Run the two candidate-independent successors without persistent writes."""

    spec, raw_hash, scientific_hash = load_spec(spec_path)
    active_workers = (
        spec["no_store_contract"]["default_worker_count"]
        if workers is None
        else workers
    )
    started_wall = perf_counter()
    started_cpu = process_time()
    before = _input_snapshots(spec)
    adapter = materialize_frozen_profile_adapter(spec)
    reader = specialize_promoted_522_no_store(
        spec, adapter, workers=active_workers
    )
    after = _input_snapshots(spec)
    if before != after:
        raise Phase3H3H4FrozenProfile522ReaderError(
            "immutable H1/H2 or old-472 input metadata changed during no-store run"
        )
    snapshot_root = canonical_json_hash(before)
    performance = {
        "worker_count": active_workers,
        "wall_seconds": round(perf_counter() - started_wall, 6),
        "parent_process_cpu_seconds": round(process_time() - started_cpu, 6),
        "parent_process_maxrss_kib": resource.getrusage(
            resource.RUSAGE_SELF
        ).ru_maxrss,
    }
    if reader.get("status") == BLOCKER_STATUS:
        core = {
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": BLOCKER_STATUS,
            "stage_spec_scientific_sha256": scientific_hash,
            "adapter_proof_root_sha256": adapter["adapter_proof_root_sha256"],
            "reader_blocker_root_sha256": reader["blocker_root_sha256"],
            "input_snapshot_record_count": len(before),
            "input_snapshots_sha256": snapshot_root,
            "persistent_artifact_count": 0,
            "input_snapshots_unchanged": True,
            "registration_state_excluded_from_root": True,
            "external_target_read": False,
            "graph_source_coefficients_read_or_generated": False,
            "MI_evaluated": False,
            "Kira_or_IBP_process_started": False,
            "formal_CAS_written": False,
        }
        return {
            "ok": False,
            **core,
            "stage_spec_raw_sha256": raw_hash,
            "registration_state": spec["registration"]["registration_state"],
            "registered_no_store_proof": spec["claim_boundary"][
                "registered_no_store_proof"
            ],
            "no_store_blocker_root_sha256": canonical_json_hash(core),
            "adapter_proof": adapter,
            "reader_blocker": reader,
            "input_snapshots": before,
            "performance": performance,
        }
    proof_core = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": PROOF_STATUS,
        "stage_spec_scientific_sha256": scientific_hash,
        "adapter_proof_root_sha256": adapter["adapter_proof_root_sha256"],
        "reader_proof_root_sha256": reader["reader_proof_root_sha256"],
        "point_record_count": adapter["point_record_count"],
        "profile_record_count": adapter["profile_record_count"],
        "source_count": reader["source_count"],
        "master_count": reader["master_count"],
        "point_specialization_count": reader["point_specialization_count"],
        "total_dense_denominator_check_count": reader[
            "total_dense_denominator_check_count"
        ],
        "zero_denominator_count": reader["zero_denominator_count"],
        "input_snapshot_record_count": len(before),
        "input_snapshots_sha256": snapshot_root,
        "persistent_artifact_count": 0,
        "input_snapshots_unchanged": True,
        "registration_state_excluded_from_root": True,
        "complete_31_graph_522_source_stream": False,
        "external_target_read": False,
        "graph_source_coefficients_read_or_generated": False,
        "candidate_MI_vector_frozen": False,
        "MI_evaluated": False,
        "amplitude_assembled": False,
        "Kira_or_IBP_process_started": False,
        "formal_CAS_written": False,
    }
    no_store_root = canonical_json_hash(proof_core)
    if spec["status"] == REGISTERED_STATUS:
        registered = spec["registration"]
        expected_roots = {
            "adapter_proof_root_sha256": adapter["adapter_proof_root_sha256"],
            "reader_proof_root_sha256": reader["reader_proof_root_sha256"],
            "no_store_proof_root_sha256": no_store_root,
        }
        if any(registered.get(key) != value for key, value in expected_roots.items()):
            raise Phase3H3H4FrozenProfile522ReaderError(
                "registered no-store roots differ from live proof"
            )
    return {
        "ok": True,
        **proof_core,
        "stage_spec_raw_sha256": raw_hash,
        "registration_state": spec["registration"]["registration_state"],
        "registered_no_store_proof": spec["claim_boundary"][
            "registered_no_store_proof"
        ],
        "no_store_proof_root_sha256": no_store_root,
        "adapter_proof": adapter,
        "reader_proof": reader,
        "input_snapshots": before,
        "performance": performance,
    }


__all__ = [
    "BLOCKER_STATUS",
    "DEFAULT_SPEC_PATH",
    "DRAFT_STATUS",
    "ExactSpecializationDenominatorBlocker",
    "PROOF_STATUS",
    "REGISTERED_STATUS",
    "Phase3H3H4FrozenProfile522ReaderError",
    "load_spec",
    "materialize_frozen_profile_adapter",
    "run_phase3_h3_h4_frozen_profile_522_reader_no_store",
    "specialize_promoted_522_no_store",
]
