"""Source-pinned strict/B6 reference-pair prerequisite for Phase 4.

The stage has a hard two-process target boundary.  A fresh child first reads
and stores only the strict solve, coordinate-bridge, and graph-assembly
commitments.  During that operation an I/O guard rejects reads of the B6
target, the versioned paper, ``legacy_q_data.py`` and ``five_point.py``.  Only
after the stored pre-target artifact has been re-read does the parent lazily
open :mod:`phase4_b6_reference_target`.

The result freezes two 72-column coefficient vectors and their exact 10,724
FullBasis embeddings.  It deliberately records the reference/Difference D5
mismatch as a preregistered negative witness.  It performs no graph sum, LSZ,
IBP, Kira reduction, integration, or prescription-equivalence decision.
"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import replace
from fractions import Fraction
from hashlib import sha256
import ast
import builtins
import importlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from typing import Any, Iterable, Iterator, Mapping, Sequence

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
DEFAULT_SPEC_PATH = ROOT / "specs/phase4_b6_reference_pair_5pt.yaml"
DEFAULT_ARTIFACT_ROOT = Path("artifacts/phase4-b6-reference-pair-cas")
CLI_PATH = ROOT / "scripts/build_phase4_b6_reference_pair.py"

STAGE_ID = "5pt-phase4-b6-reference-pair-v1"
STATUS = "PHASE4_B6_REFERENCE_PAIR_FROZEN_NO_INTEGRATION_CLAIM"

PRETARGET_TYPE = "Phase4B6ReferencePreTargetFreeze"
TARGET_TYPE = "Phase4B6ReferenceTarget"
VECTORS_TYPE = "Phase4B6ReferencePairVectors10724"
CERTIFICATE_TYPE = "Phase4B6ReferencePairCertificate"
CLEAN_REPLAY_TYPE = "Phase4B6ReferencePairCleanReplay"

CURRENT_FORMULA_SOLVE_PATH = (
    ROOT / "artifacts/current-formula/solve/current_formula_coefficients.json"
)
CURRENT_FORMULA_SOLVE_SHA256 = (
    "4ff8b4f08fb3368160d059e6103f93dbad3be3df0bb7ee7831a2e8fe6ecc659e"
)
CURRENT_FORMULA_COEFFICIENT_SHA256 = (
    "53c7db35554a99cfac0ecd40961800156a0bc220b0bb3e6a75bcc0ad9e60792f"
)
GRAPH_ASSEMBLY_PATH = (
    ROOT / "artifacts/graph-color-assembly/graph_color_assembly_certificate.json"
)
GRAPH_ASSEMBLY_SHA256 = (
    "63c460900b7fa417c3c07c3c4eb748b5b29ebe818225cd91f34a94bda428b5a1"
)
COORDINATE_ROOT = (
    ROOT / "artifacts/full-basis-affine-candidate-current-formula-coordinate-bridge"
)
COORDINATE_KNOWN_SHA256 = (
    "0794e1764a21af6b7ef559b7c301db51c30f5c18acb00dc7c989857449b3a8d3"
)
COORDINATE_PROJECTION_SHA256 = (
    "29f79c2195ad63d7990352a23ad589de11bb7d3ac3da2423a033ddf8fdd83e26"
)
COORDINATE_KERNEL_SHA256 = (
    "05282e78d445b5a2ab6d71183a0a36b51961c787e8e91bf5ce9620dd2e8401c9"
)
COORDINATE_CERTIFICATE_SHA256 = (
    "ca2111403204cd8d2eae924c9a85ff4488514ad3e9b0cafa55648d5c86a61c46"
)
COORDINATE_CLEAN_SHA256 = (
    "ad70cd34a844feab3f2dc3b2c21db2cba77a286e0b8963845b7f88d92163af0d"
)
STRICT_AFFINE_VECTOR_SHA256 = (
    "2881d9087f96baa79a22d1a922cc05c0716c15f2a6c8c9e794e2970c9fe057d0"
)

TARGET_MODULE_NAME = "autobcj_minireplay.phase4_b6_reference_target"
FORBIDDEN_PRETARGET_MODULES = (
    TARGET_MODULE_NAME,
    "autobcj_minireplay.stage04i.legacy_q_data",
    "autobcj_minireplay.stage04i.five_point",
)

STRICT_ENVELOPE_KEYS = {
    "schema_version",
    "artifact_type",
    "spec_hash",
    "payload",
    "upstream_hashes",
    "content_hash",
}


class Phase4B6ReferencePairError(RuntimeError):
    """A target gate, exact vector, source pin, or claim boundary changed."""


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise Phase4B6ReferencePairError(f"{label} must be an object")
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise Phase4B6ReferencePairError(f"{label} must be an array")
    return value


def _sha256_file(path: Path) -> str:
    digest = sha256()
    try:
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1 << 20), b""):
                digest.update(block)
    except OSError as exc:
        raise Phase4B6ReferencePairError(f"cannot hash {path}: {exc}") from exc
    return digest.hexdigest()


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
        raise Phase4B6ReferencePairError(f"cannot load StageSpec: {exc}") from exc
    if not isinstance(parsed, Mapping):
        raise Phase4B6ReferencePairError("StageSpec must be an object")
    return json.loads(json.dumps(dict(parsed)))


def _audit_imports(path: Path, forbidden: Sequence[str]) -> None:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    imported: set[str] = set()
    # The post-target holdout function is intentionally allowed to contain a
    # local reference-evaluator import.  Only module-scope imports execute in
    # the fresh pre-target child and therefore belong to this static gate.
    for node in tree.body:
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if module:
                imported.add(module)
            imported.update(alias.name for alias in node.names)
    for name in forbidden:
        suffix = name.rsplit(".", 1)[-1]
        if any(
            module == name
            or module.startswith(name + ".")
            or module == suffix
            or module.endswith("." + suffix)
            for module in imported
        ):
            raise Phase4B6ReferencePairError(
                f"pretarget implementation imports forbidden module {name}"
            )


def validate_stage_spec(
    spec: Mapping[str, Any], *, posttarget: bool = False, allow_draft: bool = False
) -> None:
    required = {
        "schema_version",
        "stage_id",
        "scope",
        "strict_upstreams",
        "lazy_target",
        "pretarget_contract",
        "posttarget_contract",
        "holdouts",
        "expected_D5_negative_witness",
        "claim_boundary",
        "implementation",
        "execution",
        "formal_CAS",
        "registered_results",
    }
    if set(spec) != required:
        raise Phase4B6ReferencePairError("StageSpec top-level schema changed")
    if (
        spec["schema_version"] != 1
        or spec["stage_id"] != STAGE_ID
        or spec["scope"]
        != "source_pinned_strict_and_B6_reference_72_column_pair_with_10724_coordinate_audit_only"
    ):
        raise Phase4B6ReferencePairError("StageSpec identity changed")

    upstream = _mapping(spec["strict_upstreams"], "strict upstreams")
    expected_upstreams = {
        "current_formula_solve_sha256": CURRENT_FORMULA_SOLVE_SHA256,
        "current_formula_coefficient_sha256": CURRENT_FORMULA_COEFFICIENT_SHA256,
        "graph_assembly_sha256": GRAPH_ASSEMBLY_SHA256,
        "coordinate_known_vector_sha256": COORDINATE_KNOWN_SHA256,
        "coordinate_projection_sha256": COORDINATE_PROJECTION_SHA256,
        "coordinate_kernel_sha256": COORDINATE_KERNEL_SHA256,
        "coordinate_certificate_sha256": COORDINATE_CERTIFICATE_SHA256,
        "coordinate_clean_sha256": COORDINATE_CLEAN_SHA256,
        "strict_affine_vector_sha256": STRICT_AFFINE_VECTOR_SHA256,
    }
    if dict(upstream) != expected_upstreams:
        raise Phase4B6ReferencePairError("strict upstream commitments changed")

    pretarget = _mapping(spec["pretarget_contract"], "pretarget contract")
    if (
        pretarget.get("fresh_process_required") is not True
        or pretarget.get("artifact_stored_before_target_open") is not True
        or pretarget.get("forbidden_modules") != list(FORBIDDEN_PRETARGET_MODULES)
        or pretarget.get("forbidden_file_read_count") != 0
    ):
        raise Phase4B6ReferencePairError("pretarget isolation contract changed")

    post = _mapping(spec["posttarget_contract"], "posttarget contract")
    if (
        post.get("complete_reference_column_count") != 72
        or post.get("common_column_count") != 8
        or post.get("q_column_count") != 64
        or post.get("required_delta_nonzero_q_column_count") != 14
        or post.get("ambient_coordinate_count") != 10_724
        or post.get("reference_target_must_precede_runtime_holdout_imports") is not True
    ):
        raise Phase4B6ReferencePairError("posttarget contract changed")

    holdouts = _sequence(spec["holdouts"], "holdouts")
    if len(holdouts) != 2:
        raise Phase4B6ReferencePairError("exactly two fresh holdouts are required")
    for row in holdouts:
        record = _mapping(row, "holdout")
        if (
            type(record.get("prime")) is not int
            or type(record.get("dimension")) is not int
            or type(record.get("seed")) is not int
            or record["prime"] in {1_000_003, 1_000_033, 1_000_037}
            or record["dimension"] not in {6, 8}
        ):
            raise Phase4B6ReferencePairError("holdout schedule changed")

    witness = _mapping(spec["expected_D5_negative_witness"], "D5 witness")
    if (
        witness.get("coordinate_index") != 102
        or witness.get("first_basis_index") != 9775
        or witness.get("basis_index") != 7515
        or witness.get("first_coefficient") != 1
        or witness.get("member_coefficient") != 1
        or witness.get("delta_observed") != [[-3, 8], [3, 16]]
        or witness.get("delta_required") != [[-1, 8], [1, 16]]
        or witness.get("witness_sha256")
        != "34c4ae7ef6e566228b376c2bdc3b563c5670b352aeafc19e60e5bf0d36596124"
        or witness.get("expected_negative_not_stage_failure") is not True
    ):
        raise Phase4B6ReferencePairError("preregistered D5 negative witness changed")

    claim = _mapping(spec["claim_boundary"], "claim boundary")
    false_fields = {
        "graph_sum_complete",
        "P_LSZ_complete",
        "Kira_or_IBP_opened",
        "integration_complete",
        "prescription_equivalence_complete",
        "P0",
        "P1",
        "P2",
        "scientific_full_numerator_certificate",
    }
    if claim.get("status") != STATUS or any(claim.get(key) is not False for key in false_fields):
        raise Phase4B6ReferencePairError("claim boundary changed")

    implementation = _mapping(spec["implementation"], "implementation")
    implementation_keys = {
        "pair_module_path",
        "pair_module_sha256",
        "target_module_path",
        "target_module_sha256",
        "cli_path",
        "cli_sha256",
        "artifact_dag_path",
        "artifact_dag_sha256",
        "test_path",
        "test_sha256",
    }
    if set(implementation) != implementation_keys:
        raise Phase4B6ReferencePairError("implementation pin schema changed")
    pair_path = ROOT / implementation["pair_module_path"]
    cli_path = ROOT / implementation["cli_path"]
    artifact_path = ROOT / implementation["artifact_dag_path"]
    test_path = ROOT / implementation["test_path"]
    for name, path in (
        ("pair_module", pair_path),
        ("cli", cli_path),
        ("artifact_dag", artifact_path),
        ("test", test_path),
    ):
        expected = implementation[f"{name}_sha256"]
        if expected != "DRAFT" and _sha256_file(path) != expected:
            raise Phase4B6ReferencePairError(f"{name} source pin changed")
        if expected == "DRAFT" and not allow_draft:
            raise Phase4B6ReferencePairError(f"{name} source pin is still DRAFT")
    _audit_imports(pair_path, FORBIDDEN_PRETARGET_MODULES)

    if posttarget:
        lazy = _mapping(spec["lazy_target"], "lazy target")
        target_path = ROOT / lazy["module_path"]
        pdf_path = ROOT / lazy["local_pdf_path"]
        if (
            lazy.get("module_name") != TARGET_MODULE_NAME
            or lazy.get("source_arxiv") != "2509.25129"
            or lazy.get("source_version") != "v1"
            or lazy.get("equation_refs")
            != ["(B1)", "(B2)", "(B3)", "(B4)", "(B5)", "(B6)"]
            or _sha256_file(pdf_path)
            != "69c3d1fafe31e77695982f78175785079919fc2527b3993792f924ff4685a220"
        ):
            raise Phase4B6ReferencePairError("lazy target paper pin changed")
        target_expected = lazy["module_sha256"]
        if (
            implementation.get("target_module_path") != lazy["module_path"]
            or implementation.get("target_module_sha256") != target_expected
        ):
            raise Phase4B6ReferencePairError(
                "implementation/lazy target source pins disagree"
            )
        if target_expected != "DRAFT" and _sha256_file(target_path) != target_expected:
            raise Phase4B6ReferencePairError("lazy target source pin changed")
        if target_expected == "DRAFT" and not allow_draft:
            raise Phase4B6ReferencePairError("lazy target source pin is still DRAFT")

    registered = _mapping(spec["registered_results"], "registered results")
    if not allow_draft and any(value == "DRAFT" for value in registered.values()):
        raise Phase4B6ReferencePairError("result registration is still DRAFT")


def _cas_path(root: Path, artifact_type: str, content_hash: str) -> Path:
    return root / artifact_type / f"{content_hash}.json"


def _pretty_bytes(artifact: Mapping[str, Any]) -> bytes:
    verify_artifact(artifact)
    return (
        json.dumps(dict(artifact), ensure_ascii=False, allow_nan=False, indent=2, sort_keys=True)
        + "\n"
    ).encode("utf-8")


class ScratchCAS:
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root).resolve()

    def path(self, artifact_type: str, content_hash: str) -> Path:
        return _cas_path(self.root, artifact_type, content_hash)

    def read(self, artifact_type: str, content_hash: str) -> dict[str, Any]:
        artifact = read_artifact(
            self.path(artifact_type, content_hash), expected_content_hash=content_hash
        )
        if artifact["artifact_type"] != artifact_type:
            raise Phase4B6ReferencePairError("scratch CAS artifact type changed")
        return artifact

    def store(self, artifact: Mapping[str, Any]) -> Path:
        content_hash = verify_artifact(artifact)
        path = self.path(str(artifact["artifact_type"]), content_hash)
        expected = _pretty_bytes(artifact)
        if path.exists():
            if path.read_bytes() != expected:
                raise Phase4B6ReferencePairError("create-once CAS object differs")
            self.read(str(artifact["artifact_type"]), content_hash)
            return path
        path.parent.mkdir(parents=True, exist_ok=True)
        write_artifact(path, artifact)
        if path.read_bytes() != expected:
            raise Phase4B6ReferencePairError("scratch CAS serialization changed")
        return path


def _require_scratch_root(root: str | Path) -> Path:
    path = Path(root).resolve()
    if path != Path("/tmp") and Path("/tmp") not in path.parents:
        raise Phase4B6ReferencePairError(
            "Phase4 B6 reference-pair CAS is scratch-only under /tmp"
        )
    return path


@contextmanager
def _forbidden_pretarget_reads(paths: Iterable[Path]) -> Iterator[None]:
    forbidden = {path.resolve() for path in paths}
    original_builtin_open = builtins.open
    original_io_open = io.open
    attempts: list[str] = []

    def guarded(file: Any, *args: Any, **kwargs: Any) -> Any:
        if isinstance(file, (str, bytes, os.PathLike)):
            try:
                resolved = Path(file).resolve()
            except (OSError, RuntimeError, ValueError):
                resolved = None
            if resolved in forbidden:
                attempts.append(str(resolved))
                raise Phase4B6ReferencePairError(
                    f"pretarget attempted forbidden file read: {resolved}"
                )
        return original_builtin_open(file, *args, **kwargs)

    def guarded_io(file: Any, *args: Any, **kwargs: Any) -> Any:
        if isinstance(file, (str, bytes, os.PathLike)):
            try:
                resolved = Path(file).resolve()
            except (OSError, RuntimeError, ValueError):
                resolved = None
            if resolved in forbidden:
                attempts.append(str(resolved))
                raise Phase4B6ReferencePairError(
                    f"pretarget attempted forbidden file read: {resolved}"
                )
        return original_io_open(file, *args, **kwargs)

    builtins.open = guarded
    io.open = guarded_io
    try:
        yield
    finally:
        builtins.open = original_builtin_open
        io.open = original_io_open
        if attempts:
            raise Phase4B6ReferencePairError("pretarget forbidden-file guard fired")


def _strict_artifact(path: Path, artifact_type: str, content_hash: str) -> dict[str, Any]:
    artifact = read_artifact(path, expected_content_hash=content_hash)
    if set(artifact) != STRICT_ENVELOPE_KEYS or artifact["artifact_type"] != artifact_type:
        raise Phase4B6ReferencePairError(f"upstream {artifact_type} envelope changed")
    return artifact


def _coordinate_artifact(artifact_type: str, content_hash: str) -> dict[str, Any]:
    return _strict_artifact(
        COORDINATE_ROOT / artifact_type / f"{content_hash}.json",
        artifact_type,
        content_hash,
    )


def _make_pretarget_artifact(spec: Mapping[str, Any]) -> dict[str, Any]:
    if any(name in sys.modules for name in FORBIDDEN_PRETARGET_MODULES):
        raise Phase4B6ReferencePairError("forbidden target module loaded before freeze")
    lazy = _mapping(spec["lazy_target"], "lazy target")
    guarded_paths = (
        ROOT / lazy["module_path"],
        ROOT / lazy["local_pdf_path"],
        ROOT / "src/autobcj_minireplay/stage04i/legacy_q_data.py",
        ROOT / "src/autobcj_minireplay/stage04i/five_point.py",
    )
    with _forbidden_pretarget_reads(guarded_paths):
        solve = _strict_artifact(
            CURRENT_FORMULA_SOLVE_PATH,
            "current_formula_unique_solution",
            CURRENT_FORMULA_SOLVE_SHA256,
        )
        graph = _strict_artifact(
            GRAPH_ASSEMBLY_PATH,
            "five_point_formula_shaped_graph_color_assembly_certificate",
            GRAPH_ASSEMBLY_SHA256,
        )
        known = _coordinate_artifact(
            "FullBasisAffineCandidateCurrentFormulaKnownVector10724",
            COORDINATE_KNOWN_SHA256,
        )
        projection = _coordinate_artifact(
            "FullBasisAffineCandidateCurrentFormulaProjection1127",
            COORDINATE_PROJECTION_SHA256,
        )
        kernel = _coordinate_artifact(
            "FullBasisAffineCandidateCurrentFormulaKernelCoordinates207",
            COORDINATE_KERNEL_SHA256,
        )
        coordinate_certificate = _coordinate_artifact(
            "FullBasisAffineCandidateCurrentFormulaCoordinateBridgeCertificate",
            COORDINATE_CERTIFICATE_SHA256,
        )
        coordinate_clean = _coordinate_artifact(
            "FullBasisAffineCandidateCurrentFormulaCoordinateBridgeCleanReplay",
            COORDINATE_CLEAN_SHA256,
        )

    strict_records = solve["payload"].get("coefficients")
    if (
        not isinstance(strict_records, list)
        or len(strict_records) != 72
        or solve["payload"].get("coefficient_hash")
        != CURRENT_FORMULA_COEFFICIENT_SHA256
    ):
        raise Phase4B6ReferencePairError("strict 72-column solve changed")
    strict_names = [record["name"] for record in strict_records]
    static = graph["payload"]["static_assembly"]
    if (
        static.get("coefficient_records") != strict_records
        or static.get("coefficient_hash") != CURRENT_FORMULA_COEFFICIENT_SHA256
        or len(static.get("graphs", ())) != 297
        or static.get("graph_to_ring", {}).get("shape") != [297, 12]
        or static.get("graph_to_ring", {}).get("rank") != 12
    ):
        raise Phase4B6ReferencePairError("strict graph-assembly commitment changed")
    if (
        known["payload"].get("affine_vector_sha256") != STRICT_AFFINE_VECTOR_SHA256
        or known["payload"].get("coordinate_count") != 10_724
        or projection["payload"].get("coordinate_count") != 1_127
        or kernel["payload"].get("kernel_dimension") != 207
        or coordinate_certificate["payload"].get("known_vector_10724_sha256")
        != COORDINATE_KNOWN_SHA256
        or coordinate_clean["payload"].get("certificate_sha256")
        != COORDINATE_CERTIFICATE_SHA256
    ):
        raise Phase4B6ReferencePairError("strict coordinate-bridge commitment changed")

    payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": "STRICT_INPUTS_FROZEN_B6_TARGET_UNOPENED",
        "fresh_process_required_and_used": True,
        "strict_72_coefficients": strict_records,
        "strict_72_coefficients_sha256": canonical_json_hash(strict_records),
        "strict_72_column_order": strict_names,
        "strict_72_column_order_sha256": canonical_json_hash(strict_names),
        "strict_solve_sha256": solve["content_hash"],
        "strict_coefficient_sha256": CURRENT_FORMULA_COEFFICIENT_SHA256,
        "graph_assembly": {
            "certificate_sha256": graph["content_hash"],
            "formula_basis_sha256": static["formula_basis_hash"],
            "graph_assembly_manifest_sha256": static["graph_assembly_manifest_hash"],
            "ring_channel_hashes_sha256": canonical_json_hash(
                [row["channel_hash"] for row in static["ring_channels"]]
            ),
            "trace_channel_hashes_sha256": canonical_json_hash(
                [row["channel_hash"] for row in static["trace_channels"]]
            ),
            "graph_count": len(static["graphs"]),
            "ring_channel_count": len(static["ring_channels"]),
        },
        "coordinate_bridge": {
            "known_vector_sha256": known["content_hash"],
            "known_affine_vector_sha256": known["payload"]["affine_vector_sha256"],
            "projection_sha256": projection["content_hash"],
            "kernel_coordinates_sha256": kernel["content_hash"],
            "certificate_sha256": coordinate_certificate["content_hash"],
            "clean_replay_sha256": coordinate_clean["content_hash"],
        },
        "target_gate": {
            "forbidden_modules_absent": all(
                name not in sys.modules for name in FORBIDDEN_PRETARGET_MODULES
            ),
            "forbidden_file_read_count": 0,
            "target_source_read": False,
            "target_pdf_read": False,
            "legacy_q_data_read_or_imported": False,
            "five_point_q_known_read_or_imported": False,
            "artifact_must_be_stored_before_lazy_target_open": True,
        },
        "claim_boundary": {
            "B6_target_opened": False,
            "graph_sum_complete": False,
            "Kira_or_IBP_opened": False,
            "integration_complete": False,
            "prescription_equivalence_complete": False,
        },
    }
    return make_artifact(
        artifact_type=PRETARGET_TYPE,
        spec_hash=stage_spec_scientific_hash(spec),
        payload=payload,
        upstream_hashes=[
            solve["content_hash"],
            graph["content_hash"],
            known["content_hash"],
            projection["content_hash"],
            kernel["content_hash"],
            coordinate_certificate["content_hash"],
            coordinate_clean["content_hash"],
        ],
    )


def freeze_pretarget_to_cas(
    *, spec_path: str | Path, artifact_root: str | Path, allow_draft: bool = False
) -> dict[str, Any]:
    root = _require_scratch_root(artifact_root)
    spec = load_stage_spec(spec_path)
    validate_stage_spec(spec, posttarget=False, allow_draft=allow_draft)
    artifact = _make_pretarget_artifact(spec)
    path = ScratchCAS(root).store(artifact)
    return {
        "artifact_type": PRETARGET_TYPE,
        "content_hash": artifact["content_hash"],
        "path": str(path),
        "status": artifact["payload"]["status"],
    }


def _fresh_pretarget(
    *, spec_path: Path, artifact_root: Path, allow_draft: bool
) -> dict[str, Any]:
    environment = dict(os.environ)
    environment["PYTHONPATH"] = str(ROOT / "src")
    environment["PHASE4_B6_INTERNAL_FREEZE"] = "1"
    command = [
        sys.executable,
        str(CLI_PATH),
        "--internal-freeze",
        "--spec",
        str(spec_path),
        "--artifact-root",
        str(artifact_root),
    ]
    if allow_draft:
        command.append("--allow-draft")
    completed = subprocess.run(
        command,
        cwd=ROOT,
        env=environment,
        text=True,
        capture_output=True,
        check=False,
    )
    if completed.returncode != 0:
        raise Phase4B6ReferencePairError(
            "fresh pretarget child failed: " + completed.stderr.strip()
        )
    try:
        result = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise Phase4B6ReferencePairError("fresh pretarget child emitted invalid JSON") from exc
    if result.get("artifact_type") != PRETARGET_TYPE:
        raise Phase4B6ReferencePairError("fresh pretarget child returned wrong type")
    return result


def _fraction_records(records: Sequence[Mapping[str, Any]]) -> tuple[tuple[str, Fraction], ...]:
    result = []
    for record in records:
        result.append(
            (
                str(record["name"]),
                Fraction(int(record["numerator"]), int(record["denominator"])),
            )
        )
    return tuple(result)


def _affine_records(
    vector: Mapping[int, Any], *, coordinate_count: int
) -> list[dict[str, int]]:
    records = [
        {
            "coordinate_index": index,
            "intercept_numerator": value.intercept.numerator,
            "intercept_denominator": value.intercept.denominator,
            "slope_numerator": value.slope.numerator,
            "slope_denominator": value.slope.denominator,
        }
        for index, value in sorted(vector.items())
        if not value.is_zero
    ]
    if any(not 0 <= row["coordinate_index"] < coordinate_count for row in records):
        raise Phase4B6ReferencePairError("affine vector coordinate is out of range")
    return records


def _first_D5_witness(coordinate: Any, vector: Mapping[int, Any]) -> dict[str, Any] | None:
    interface = read_artifact(
        coordinate.FULL_BASIS_INTERFACE_PATH,
        expected_content_hash=coordinate.FULL_BASIS_INTERFACE_SHA256,
    )["payload"]
    zero = coordinate.AffineQ()
    projection = interface["symmetry_restricted_projection"]
    for coordinate_index, orbit in enumerate(
        projection["active_required_character_orbit_expansions"]
    ):
        expansion = orbit["expansion"]
        first = expansion[0]
        expected = vector.get(first["basis_index"], zero).scale(
            Fraction(1, first["coefficient"])
        )
        for member in expansion:
            observed = vector.get(member["basis_index"], zero)
            required = expected.scale(member["coefficient"])
            if observed != required:
                return {
                    "kind": "active_mismatch",
                    "coordinate_index": coordinate_index,
                    "basis_index": member["basis_index"],
                    "first_basis_index": first["basis_index"],
                    "first_coefficient": first["coefficient"],
                    "member_coefficient": member["coefficient"],
                    "observed": observed.payload(),
                    "required": required.payload(),
                }
    for orbit in projection["symmetry_forced_zero_orbits"]:
        for basis_index in orbit["member_basis_indices"]:
            observed = vector.get(basis_index, zero)
            if not observed.is_zero:
                return {
                    "kind": "forced_nonzero",
                    "basis_index": basis_index,
                    "observed": observed.payload(),
                }
    return None


def _mod_fraction(value: Fraction, prime: int) -> int:
    return value.numerator * pow(value.denominator, -1, prime) % prime


def _posttarget_holdouts(
    spec: Mapping[str, Any],
    strict_coefficients: tuple[tuple[str, Fraction], ...],
    reference_coefficients: tuple[tuple[str, Fraction], ...],
) -> dict[str, Any]:
    # These imports are intentionally after the stored target artifact exists.
    from .current_formula import (
        FormulaPrimitiveEvaluator,
        current_formula_master_columns,
    )
    from .stage04i.finite_field import FFOps, KinematicsFactory
    from .stage04i.five_point import FivePointNumerator

    records = []
    for request in spec["holdouts"]:
        prime = request["prime"]
        dimension = request["dimension"]
        seed = request["seed"]
        ops = FFOps(prime, dimension)
        factory = KinematicsFactory(ops, seed=seed)
        momenta = factory.massless(5)
        polarizations = tuple(factory.transverse(momentum) for momentum in momenta)
        loop = factory.random_vector()
        columns = current_formula_master_columns(
            FormulaPrimitiveEvaluator(ops), momenta, polarizations, loop
        )
        strict_value = sum(
            columns[name] * _mod_fraction(value, prime)
            for name, value in strict_coefficients
        ) % prime
        reference_value = sum(
            columns[name] * _mod_fraction(value, prime)
            for name, value in reference_coefficients
        ) % prime
        evaluator = FivePointNumerator(ops)
        direct_strict = evaluator.evaluate(momenta, polarizations, loop, "strict")
        direct_reference = evaluator.evaluate(momenta, polarizations, loop, "known")
        direct_difference = evaluator.strict_minus_known(
            momenta, polarizations, loop
        )
        if (
            strict_value != direct_strict
            or reference_value != direct_reference
            or (strict_value - reference_value) % prime != direct_difference
        ):
            raise Phase4B6ReferencePairError("fresh B6 reference holdout failed")
        record = {
            "prime": prime,
            "dimension": dimension,
            "seed": seed,
            "strict_value": strict_value,
            "reference_value": reference_value,
            "difference_value": (strict_value - reference_value) % prime,
            "strict_matches_runtime_evaluator": True,
            "reference_matches_runtime_evaluator": True,
            "difference_matches_runtime_direct_evaluator": True,
        }
        record["record_sha256"] = canonical_json_hash(record)
        records.append(record)
    return {
        "holdout_count": len(records),
        "holdouts": records,
        "holdouts_sha256": canonical_json_hash(records),
        "runtime_reference_evaluator_imported_only_after_target_artifact_built": True,
        "runtime_reference_evaluator_generated_target": False,
    }


def _make_posttarget_artifacts(
    spec: Mapping[str, Any],
    pretarget: Mapping[str, Any],
    *,
    allow_draft: bool = False,
) -> dict[str, dict[str, Any]]:
    if pretarget["artifact_type"] != PRETARGET_TYPE:
        raise Phase4B6ReferencePairError("stored pretarget artifact type changed")
    if TARGET_MODULE_NAME in sys.modules:
        raise Phase4B6ReferencePairError("B6 target was loaded before lazy target gate")

    # Build the coordinate capability before opening the B6 target.  This does
    # not import current_formula and consumes no B6/reference data.
    coordinate = importlib.import_module(
        "autobcj_minireplay.full_basis_affine_candidate_current_formula_coordinate_bridge"
    )
    freeze = coordinate.freeze_pretarget()

    target_module = importlib.import_module(TARGET_MODULE_NAME)
    validate_stage_spec(spec, posttarget=True, allow_draft=allow_draft)
    target_payload = target_module.build_b6_reference_target()
    reference_coefficients = _fraction_records(
        target_payload["reference_coefficients"]
    )
    strict_coefficients = _fraction_records(
        pretarget["payload"]["strict_72_coefficients"]
    )
    strict_names = tuple(name for name, _ in strict_coefficients)
    reference_names = tuple(name for name, _ in reference_coefficients)
    if strict_names != reference_names or list(reference_names) != target_payload["column_order"]:
        raise Phase4B6ReferencePairError("strict/reference 72-column order differs")

    strict_map = dict(strict_coefficients)
    reference_map = dict(reference_coefficients)
    common_names = tuple(target_payload["non_q_column_names"])
    if len(common_names) != 8 or any(
        strict_map[name] != reference_map[name] for name in common_names
    ):
        raise Phase4B6ReferencePairError("strict/reference common eight sectors differ")
    delta_coefficients = tuple(
        (name, strict_map[name] - reference_map[name]) for name in strict_names
    )
    delta_records = [
        {
            "name": name,
            "numerator": value.numerator,
            "denominator": value.denominator,
        }
        for name, value in delta_coefficients
        if value
    ]
    q_names = set(target_payload["q_column_order"])
    if len(delta_records) != 14 or any(row["name"] not in q_names for row in delta_records):
        raise Phase4B6ReferencePairError("strict/reference delta is not exactly 14 Q columns")

    strict_target = coordinate.CurrentFormulaTarget(
        column_names=strict_names,
        q_column_names=tuple(target_payload["q_column_order"]),
        q_monomials=tuple(tuple(row) for row in target_module.Q_MONOMIALS),
        coefficients=strict_coefficients,
        basis_definitions_sha256=pretarget["payload"]["graph_assembly"][
            "formula_basis_sha256"
        ],
        solve_artifact_sha256=CURRENT_FORMULA_SOLVE_SHA256,
        coefficient_sha256=CURRENT_FORMULA_COEFFICIENT_SHA256,
        current_formula_source_sha256=freeze.current_formula_source_sha256,
        pretarget_freeze_sha256=freeze.freeze_sha256,
    )
    reference_target = replace(
        strict_target,
        coefficients=reference_coefficients,
        solve_artifact_sha256="B6_REFERENCE_TARGET_NOT_A_SOLVE",
        coefficient_sha256=target_payload["reference_coefficients_sha256"],
    )
    columns = coordinate.transcribe_current_formula_columns(freeze, strict_target)
    embedded, coverage = coordinate.embed_formula_columns(freeze, columns)
    if coverage.get("missing_term_count") != 0 or coordinate.formula_embedding_rank(embedded) != 72:
        raise Phase4B6ReferencePairError("72-column FullBasis embedding changed")
    strict_vector = coordinate.contract_target(strict_target, embedded)
    reference_vector = coordinate.contract_target(reference_target, embedded)
    zero = coordinate.AffineQ()
    delta_vector = {
        index: strict_vector.get(index, zero) - reference_vector.get(index, zero)
        for index in set(strict_vector) | set(reference_vector)
    }
    delta_vector = {
        index: value for index, value in delta_vector.items() if not value.is_zero
    }
    strict_hash = coordinate.affine_vector_sha256(
        strict_vector, coordinate_count=10_724
    )
    reference_hash = coordinate.affine_vector_sha256(
        reference_vector, coordinate_count=10_724
    )
    delta_hash = coordinate.affine_vector_sha256(delta_vector, coordinate_count=10_724)
    if strict_hash != STRICT_AFFINE_VECTOR_SHA256:
        raise Phase4B6ReferencePairError("strict FullBasis vector changed")

    known = _coordinate_artifact(
        "FullBasisAffineCandidateCurrentFormulaKnownVector10724",
        COORDINATE_KNOWN_SHA256,
    )
    strict_records = _affine_records(strict_vector, coordinate_count=10_724)
    reference_records = _affine_records(reference_vector, coordinate_count=10_724)
    delta_vector_records = _affine_records(delta_vector, coordinate_count=10_724)
    if strict_records != known["payload"]["records"]:
        raise Phase4B6ReferencePairError("strict vector records differ from coordinate artifact")
    if (
        len(strict_records) != 1_422
        or len(reference_records) != 1_422
        or len(delta_vector_records) != 155
        or sum(bool(row["slope_numerator"]) for row in delta_vector_records) != 155
    ):
        raise Phase4B6ReferencePairError("strict/reference/delta sparse counts changed")

    strict_projection, strict_D5 = coordinate.project_required_D5_character(
        freeze, strict_vector
    )
    if len(strict_projection) != 1_127 or strict_D5["active_orbit_mismatch_count"]:
        raise Phase4B6ReferencePairError("strict D5 projection changed")
    reference_witness = _first_D5_witness(coordinate, reference_vector)
    delta_witness = _first_D5_witness(coordinate, delta_vector)
    expected = spec["expected_D5_negative_witness"]
    if (
        reference_witness is None
        or delta_witness is None
        or delta_witness["coordinate_index"] != expected["coordinate_index"]
        or delta_witness["first_basis_index"] != expected["first_basis_index"]
        or delta_witness["basis_index"] != expected["basis_index"]
        or delta_witness["observed"] != expected["delta_observed"]
        or delta_witness["required"] != expected["delta_required"]
        or canonical_json_hash(delta_witness) != expected["witness_sha256"]
    ):
        raise Phase4B6ReferencePairError("expected D5 negative witness changed")

    spec_hash = stage_spec_scientific_hash(spec)
    target_artifact = make_artifact(
        artifact_type=TARGET_TYPE,
        spec_hash=spec_hash,
        payload={
            **target_payload,
            "lazy_open": {
                "pretarget_artifact_sha256": pretarget["content_hash"],
                "pretarget_artifact_reverified_before_import": True,
                "target_source_and_pdf_opened_only_postfreeze": True,
            },
            "status": "B6_REFERENCE_72_TARGET_SOURCE_PINNED",
        },
        upstream_hashes=[pretarget["content_hash"]],
    )
    holdouts = _posttarget_holdouts(
        spec, strict_coefficients, reference_coefficients
    )
    vectors_artifact = make_artifact(
        artifact_type=VECTORS_TYPE,
        spec_hash=spec_hash,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": "STRICT_B6_REFERENCE_PAIR_10724_VECTORS_FROZEN",
            "column_order_sha256": target_payload["column_order_sha256"],
            "q_column_order_sha256": target_payload["q_column_order_sha256"],
            "strict_72_coefficients_sha256": pretarget["payload"][
                "strict_72_coefficients_sha256"
            ],
            "reference_72_coefficients_sha256": target_payload[
                "reference_coefficients_sha256"
            ],
            "common_eight_equal": True,
            "delta_nonzero_column_count": len(delta_records),
            "delta_nonzero_columns": delta_records,
            "delta_nonzero_columns_sha256": canonical_json_hash(delta_records),
            "embedding_coverage": coverage,
            "formula_embedding_rank": 72,
            "coordinate_count": 10_724,
            "strict": {
                "nonzero_record_count": len(strict_records),
                "records": strict_records,
                "records_sha256": canonical_json_hash(strict_records),
                "affine_vector_sha256": strict_hash,
                "required_D5_character_passed": True,
            },
            "reference": {
                "nonzero_record_count": len(reference_records),
                "records": reference_records,
                "records_sha256": canonical_json_hash(reference_records),
                "affine_vector_sha256": reference_hash,
                "required_D5_character_passed": False,
                "first_expected_negative_witness": reference_witness,
                "first_expected_negative_witness_sha256": canonical_json_hash(
                    reference_witness
                ),
            },
            "delta": {
                "nonzero_record_count": len(delta_vector_records),
                "intercept_nonzero_count": sum(
                    bool(row["intercept_numerator"]) for row in delta_vector_records
                ),
                "slope_nonzero_count": sum(
                    bool(row["slope_numerator"]) for row in delta_vector_records
                ),
                "records": delta_vector_records,
                "records_sha256": canonical_json_hash(delta_vector_records),
                "affine_vector_sha256": delta_hash,
                "required_D5_character_passed": False,
                "expected_negative_witness": delta_witness,
                "expected_negative_witness_sha256": canonical_json_hash(delta_witness),
                "D5_negative_is_preregistered_and_not_stage_failure": True,
            },
            "fresh_GF_holdouts": holdouts,
            "claim_boundary": dict(spec["claim_boundary"]),
        },
        upstream_hashes=[pretarget["content_hash"], target_artifact["content_hash"]],
    )
    certificate = make_artifact(
        artifact_type=CERTIFICATE_TYPE,
        spec_hash=spec_hash,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": STATUS,
            "pretarget_sha256": pretarget["content_hash"],
            "target_sha256": target_artifact["content_hash"],
            "vectors_sha256": vectors_artifact["content_hash"],
            "strict_72_coefficients_sha256": pretarget["payload"][
                "strict_72_coefficients_sha256"
            ],
            "reference_72_coefficients_sha256": target_payload[
                "reference_coefficients_sha256"
            ],
            "delta_14_coefficients_sha256": canonical_json_hash(delta_records),
            "strict_affine_vector_sha256": strict_hash,
            "reference_affine_vector_sha256": reference_hash,
            "delta_affine_vector_sha256": delta_hash,
            "common_eight_equal": True,
            "delta_exactly_14_Q_columns": True,
            "strict_reference_delta_coordinate_identity_count": 10_724,
            "fresh_GF_holdout_count": holdouts["holdout_count"],
            "fresh_GF_holdouts_sha256": holdouts["holdouts_sha256"],
            "reference_and_delta_D5_mismatch_expected": True,
            "D5_expected_negative_witness_sha256": canonical_json_hash(delta_witness),
            "target_generated_by_runtime_reference_evaluator": False,
            "claim_boundary": dict(spec["claim_boundary"]),
        },
        upstream_hashes=[
            pretarget["content_hash"],
            target_artifact["content_hash"],
            vectors_artifact["content_hash"],
        ],
    )
    return {
        TARGET_TYPE: target_artifact,
        VECTORS_TYPE: vectors_artifact,
        CERTIFICATE_TYPE: certificate,
    }


def _registered_check(spec: Mapping[str, Any], artifacts: Mapping[str, Mapping[str, Any]]) -> None:
    registered = spec["registered_results"]
    expected = {
        "pretarget_sha256": artifacts[PRETARGET_TYPE]["content_hash"],
        "target_sha256": artifacts[TARGET_TYPE]["content_hash"],
        "vectors_sha256": artifacts[VECTORS_TYPE]["content_hash"],
        "certificate_sha256": artifacts[CERTIFICATE_TYPE]["content_hash"],
        "column_order_sha256": artifacts[TARGET_TYPE]["payload"]["column_order_sha256"],
        "q_column_order_sha256": artifacts[TARGET_TYPE]["payload"]["q_column_order_sha256"],
        "reference_coefficients_sha256": artifacts[TARGET_TYPE]["payload"][
            "reference_coefficients_sha256"
        ],
        "delta_coefficients_sha256": artifacts[VECTORS_TYPE]["payload"][
            "delta_nonzero_columns_sha256"
        ],
        "strict_vector_sha256": artifacts[VECTORS_TYPE]["payload"]["strict"][
            "affine_vector_sha256"
        ],
        "reference_vector_sha256": artifacts[VECTORS_TYPE]["payload"]["reference"][
            "affine_vector_sha256"
        ],
        "delta_vector_sha256": artifacts[VECTORS_TYPE]["payload"]["delta"][
            "affine_vector_sha256"
        ],
    }
    science_registered = {
        key: value for key, value in registered.items() if key != "clean_replay_sha256"
    }
    if any(value == "DRAFT" for value in science_registered.values()):
        return
    if science_registered != expected:
        raise Phase4B6ReferencePairError("registered result commitments changed")


def build_pair_scratch(
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    store_posttarget: bool = True,
    allow_draft: bool = False,
) -> dict[str, Any]:
    root = _require_scratch_root(artifact_root)
    spec_path = Path(spec_path).resolve(strict=True)
    spec = load_stage_spec(spec_path)
    validate_stage_spec(spec, posttarget=False, allow_draft=allow_draft)
    if any(name in sys.modules for name in FORBIDDEN_PRETARGET_MODULES):
        raise Phase4B6ReferencePairError("build process did not start target-clean")

    child = _fresh_pretarget(
        spec_path=spec_path, artifact_root=root, allow_draft=allow_draft
    )
    cas = ScratchCAS(root)
    pretarget = cas.read(PRETARGET_TYPE, child["content_hash"])
    if pretarget["payload"]["target_gate"]["forbidden_file_read_count"] != 0:
        raise Phase4B6ReferencePairError("stored pretarget target gate changed")
    post = _make_posttarget_artifacts(spec, pretarget, allow_draft=allow_draft)
    artifacts = {PRETARGET_TYPE: pretarget, **post}
    _registered_check(spec, artifacts)
    if store_posttarget:
        for artifact in post.values():
            cas.store(artifact)
    return {
        "status": STATUS,
        "spec_sha256": stage_spec_scientific_hash(spec),
        "pretarget_sha256": pretarget["content_hash"],
        "target_sha256": post[TARGET_TYPE]["content_hash"],
        "vectors_sha256": post[VECTORS_TYPE]["content_hash"],
        "certificate_sha256": post[CERTIFICATE_TYPE]["content_hash"],
        "artifact_root": str(root),
        "stored_posttarget": store_posttarget,
        "formal_CAS_written": False,
        "result_commitments": {
            "column_order_sha256": post[TARGET_TYPE]["payload"]["column_order_sha256"],
            "q_column_order_sha256": post[TARGET_TYPE]["payload"]["q_column_order_sha256"],
            "reference_coefficients_sha256": post[TARGET_TYPE]["payload"][
                "reference_coefficients_sha256"
            ],
            "delta_coefficients_sha256": post[VECTORS_TYPE]["payload"][
                "delta_nonzero_columns_sha256"
            ],
            "strict_vector_sha256": post[VECTORS_TYPE]["payload"]["strict"][
                "affine_vector_sha256"
            ],
            "reference_vector_sha256": post[VECTORS_TYPE]["payload"]["reference"][
                "affine_vector_sha256"
            ],
            "delta_vector_sha256": post[VECTORS_TYPE]["payload"]["delta"][
                "affine_vector_sha256"
            ],
        },
    }


def replay_pair_scratch(
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    certificate_sha256: str,
    allow_draft: bool = False,
) -> dict[str, Any]:
    root = _require_scratch_root(artifact_root)
    cas = ScratchCAS(root)
    stored_certificate = cas.read(CERTIFICATE_TYPE, certificate_sha256)
    result = build_pair_scratch(
        spec_path=spec_path,
        artifact_root=root,
        store_posttarget=False,
        allow_draft=allow_draft,
    )
    spec = load_stage_spec(spec_path)
    expected_hashes = {
        TARGET_TYPE: stored_certificate["payload"]["target_sha256"],
        VECTORS_TYPE: stored_certificate["payload"]["vectors_sha256"],
        CERTIFICATE_TYPE: certificate_sha256,
    }
    live_hashes = {
        TARGET_TYPE: result["target_sha256"],
        VECTORS_TYPE: result["vectors_sha256"],
        CERTIFICATE_TYPE: result["certificate_sha256"],
    }
    if live_hashes != expected_hashes:
        raise Phase4B6ReferencePairError("scratch replay changed scientific artifacts")
    for artifact_type, digest in expected_hashes.items():
        stored = cas.read(artifact_type, digest)
        if _pretty_bytes(stored) != cas.path(artifact_type, digest).read_bytes():
            raise Phase4B6ReferencePairError(
                f"stored scratch bytes changed for {artifact_type}"
            )
    clean = make_artifact(
        artifact_type=CLEAN_REPLAY_TYPE,
        spec_hash=stage_spec_scientific_hash(spec),
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": "PHASE4_B6_REFERENCE_PAIR_CLEAN_REPLAY",
            "certificate_sha256": certificate_sha256,
            "all_four_scientific_artifacts_byte_identical": True,
            "fresh_process_pretarget_repeated": True,
            "pretarget_stored_before_each_lazy_target_open": True,
            "forbidden_pretarget_file_read_count": 0,
            "formal_CAS_written": False,
            "graph_sum_complete": False,
            "Kira_or_IBP_opened": False,
            "integration_complete": False,
            "prescription_equivalence_complete": False,
            "P0": False,
            "P1": False,
            "P2": False,
        },
        upstream_hashes=[certificate_sha256],
    )
    cas.store(clean)
    registered_clean = spec["registered_results"].get("clean_replay_sha256")
    if registered_clean not in (None, "DRAFT", clean["content_hash"]):
        raise Phase4B6ReferencePairError("registered clean replay hash changed")
    return {
        "status": clean["payload"]["status"],
        "certificate_sha256": certificate_sha256,
        "clean_replay_sha256": clean["content_hash"],
        "artifact_root": str(root),
        "formal_CAS_written": False,
    }


def discover_no_store(
    *, spec_path: str | Path = DEFAULT_SPEC_PATH, allow_draft: bool = False
) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(
        prefix="phase4-b6-reference-pair-no-store-", dir="/tmp"
    ) as temporary:
        result = build_pair_scratch(
            spec_path=spec_path,
            artifact_root=temporary,
            store_posttarget=False,
            allow_draft=allow_draft,
        )
    result["scratch_deleted_after_discovery"] = True
    result["persistent_artifact_count"] = 0
    return result


__all__ = [
    "CERTIFICATE_TYPE",
    "CLEAN_REPLAY_TYPE",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_SPEC_PATH",
    "PRETARGET_TYPE",
    "Phase4B6ReferencePairError",
    "STATUS",
    "TARGET_TYPE",
    "VECTORS_TYPE",
    "build_pair_scratch",
    "discover_no_store",
    "freeze_pretarget_to_cas",
    "load_stage_spec",
    "replay_pair_scratch",
    "stage_spec_scientific_hash",
    "validate_stage_spec",
]
