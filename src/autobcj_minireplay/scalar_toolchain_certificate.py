"""Content-addressed certificate for the pinned scalar-integral toolchain.

The strict verifier treats bundle booleans as untrusted.  It re-reads the live
configuration and selected convention fields, re-hashes every installed file,
and reruns both Euclidean and timelike QCDLoop normalization smokes through the
doctor before accepting the certificate payload.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
from typing import Any, Mapping

from .artifact_dag import (
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    make_bundle_manifest,
    read_artifact,
    verify_bundle_manifest,
    write_artifact,
)
from .scalar_integrals import (
    ROOT,
    selected_spec_binding_hashes,
    selected_spec_binding_snapshot,
)


CERTIFICATE_SCHEMA_VERSION = 1
CERTIFICATE_ID = "5pt-scalar-integral-toolchain-qcdloop-v1"
CERTIFICATE_STATUS = "SCALAR_BUBBLE_TRIANGLE_BOX_EVALUATOR_DEPLOYED"

_ARTIFACT_PATHS = {
    "inputs": "manifests/scalar_integral_toolchain_inputs.json",
    "certificate": "certificates/ScalarIntegralToolchainCertificate.json",
}
_BUNDLE_NAME = "bundle.json"


class ScalarToolchainCertificateError(ValueError):
    """Raised when the bundle is valid JSON/DAG but scientifically inconsistent."""


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _json_clone(value: Any) -> Any:
    return json.loads(canonical_json_bytes(value).decode("utf-8"))


def _load_config(config_path: Path) -> dict[str, Any]:
    try:
        value = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ScalarToolchainCertificateError(
            f"cannot load scalar toolchain config {config_path}: {exc}"
        ) from exc
    if not isinstance(value, dict):
        raise ScalarToolchainCertificateError("scalar toolchain config must be an object")
    return value


def _relative_to_repo(path: Path, repo_root: Path) -> str:
    try:
        return path.resolve().relative_to(repo_root.resolve()).as_posix()
    except ValueError as exc:
        raise ScalarToolchainCertificateError(
            f"config path {path} is outside repository root {repo_root}"
        ) from exc


def _build_input_payload(config_path: Path, repo_root: Path) -> dict[str, Any]:
    config_path = config_path.resolve()
    config = _load_config(config_path)
    selected = selected_spec_binding_snapshot(repo_root)
    selected_hashes = selected_spec_binding_hashes(repo_root)
    pinned_combined = config.get("spec_bindings", {}).get("selected_fields_sha256")
    if pinned_combined != selected_hashes["combined_selected_fields_sha256"]:
        raise ScalarToolchainCertificateError(
            "live convention/integral-basis projection differs from the scalar pin"
        )
    return {
        "certificate_schema_version": CERTIFICATE_SCHEMA_VERSION,
        "certificate_id": CERTIFICATE_ID,
        "config_path": _relative_to_repo(config_path, repo_root),
        "config_file_sha256": _file_sha256(config_path),
        "config_canonical_sha256": canonical_json_hash(config),
        "config": _json_clone(config),
        "selected_spec_fields": selected,
        "selected_spec_field_hashes": selected_hashes,
    }


def _certificate_spec_hash(input_payload: Mapping[str, Any]) -> str:
    return canonical_json_hash(
        {
            "certificate_schema_version": CERTIFICATE_SCHEMA_VERSION,
            "certificate_id": CERTIFICATE_ID,
            "config_canonical_sha256": input_payload["config_canonical_sha256"],
            "selected_spec_field_hashes": input_payload[
                "selected_spec_field_hashes"
            ],
        }
    )


def _load_doctor_module(repo_root: Path):
    path = repo_root / "scripts/scalar_doctor.py"
    spec = importlib.util.spec_from_file_location(
        "autobcj_scalar_doctor_for_certificate", path
    )
    if spec is None or spec.loader is None:
        raise ScalarToolchainCertificateError(f"cannot load scalar doctor {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run_doctor(config_path: Path, repo_root: Path) -> dict[str, Any]:
    doctor = _load_doctor_module(repo_root)
    result = doctor.inspect_scalar_toolchain(config_path, run_smoke=True)
    if result.get("status") != "PASS":
        raise ScalarToolchainCertificateError(
            f"live scalar-toolchain doctor did not pass: {result.get('checks')}"
        )
    return result


def _build_certificate_payload(
    input_artifact: Mapping[str, Any], doctor_result: Mapping[str, Any]
) -> dict[str, Any]:
    inputs = input_artifact["payload"]
    config = inputs["config"]
    return {
        "certificate_schema_version": CERTIFICATE_SCHEMA_VERSION,
        "certificate_id": CERTIFICATE_ID,
        "status": CERTIFICATE_STATUS,
        "config_hashes": {
            "file_sha256": inputs["config_file_sha256"],
            "canonical_sha256": inputs["config_canonical_sha256"],
        },
        "selected_spec_field_hashes": inputs["selected_spec_field_hashes"],
        "live_file_hashes": _json_clone(doctor_result["observed_hashes"]),
        "runtime_version": doctor_result["version_output"],
        "doctor_checks": _json_clone(doctor_result["checks"]),
        "normalization": _json_clone(doctor_result["normalization"]),
        "smoke": _json_clone(doctor_result["smoke"]),
        "capabilities": _json_clone(config["capabilities"]),
        "upstream_verification": _json_clone(config["upstream_verification"]),
        "scientific_scope": _json_clone(doctor_result["scientific_scope"]),
        "claim_boundary": {
            "five_point_benchmark_completed": False,
            "exact_in_epsilon_completed": False,
            "shifted_Dplus2_pentagon_completed": False,
            "validated_topologies": ["tadpole", "bubble", "triangle", "box"],
            "validated_laurent_powers": [-2, -1, 0],
        },
    }


def _write_bundle(
    config_path: Path, output_dir: Path, repo_root: Path
) -> tuple[Path, dict[str, Any], dict[str, Any]]:
    input_payload = _build_input_payload(config_path, repo_root)
    spec_hash = _certificate_spec_hash(input_payload)
    input_artifact = make_artifact(
        artifact_type="ScalarIntegralToolchainInputManifest",
        spec_hash=spec_hash,
        payload=input_payload,
    )
    doctor_result = _run_doctor(config_path, repo_root)
    certificate = make_artifact(
        artifact_type="ScalarIntegralToolchainCertificate",
        spec_hash=spec_hash,
        payload=_build_certificate_payload(input_artifact, doctor_result),
        upstream_hashes=[input_artifact["content_hash"]],
    )
    artifacts = {
        _ARTIFACT_PATHS["inputs"]: input_artifact,
        _ARTIFACT_PATHS["certificate"]: certificate,
    }
    manifest = make_bundle_manifest(
        artifacts,
        spec_hash=spec_hash,
        root_hashes=[certificate["content_hash"]],
    )
    for logical_path, artifact in artifacts.items():
        write_artifact(output_dir / logical_path, artifact)
    manifest_path = write_artifact(output_dir / _BUNDLE_NAME, manifest)
    return manifest_path, certificate, manifest


def _assert_equal(name: str, observed: Any, expected: Any) -> None:
    if canonical_json_bytes(observed) != canonical_json_bytes(expected):
        raise ScalarToolchainCertificateError(
            f"{name} differs from independent live regeneration"
        )


def verify_scalar_toolchain_bundle(
    bundle: str | Path,
    *,
    repo_root: str | Path = ROOT,
    expected_manifest_hash: str | None = None,
) -> dict[str, Any]:
    """Strictly verify the DAG and independently rerun every live check."""

    repo = Path(repo_root).resolve()
    source = Path(bundle)
    manifest_path = source / _BUNDLE_NAME if source.is_dir() else source
    graph = verify_bundle_manifest(
        manifest_path, expected_manifest_hash=expected_manifest_hash
    )
    if graph.artifact_count != 2:
        raise ScalarToolchainCertificateError(
            f"scalar toolchain bundle must contain 2 artifacts, found {graph.artifact_count}"
        )

    inputs = read_artifact(manifest_path.parent / _ARTIFACT_PATHS["inputs"])
    certificate = read_artifact(
        manifest_path.parent / _ARTIFACT_PATHS["certificate"]
    )
    if inputs["artifact_type"] != "ScalarIntegralToolchainInputManifest":
        raise ScalarToolchainCertificateError("unexpected input artifact type")
    if certificate["artifact_type"] != "ScalarIntegralToolchainCertificate":
        raise ScalarToolchainCertificateError("unexpected certificate artifact type")
    if certificate["upstream_hashes"] != [inputs["content_hash"]]:
        raise ScalarToolchainCertificateError("certificate does not depend on its input manifest")
    if graph.root_hashes != (certificate["content_hash"],):
        raise ScalarToolchainCertificateError("certificate is not the sole bundle root")

    relative_config = inputs["payload"].get("config_path")
    if not isinstance(relative_config, str):
        raise ScalarToolchainCertificateError("input artifact has no valid config path")
    config_path = repo / relative_config
    expected_inputs = _build_input_payload(config_path, repo)
    _assert_equal("ScalarIntegralToolchainInputManifest", inputs["payload"], expected_inputs)
    expected_spec_hash = _certificate_spec_hash(expected_inputs)
    if inputs["spec_hash"] != expected_spec_hash or certificate["spec_hash"] != expected_spec_hash:
        raise ScalarToolchainCertificateError("certificate spec hash differs from live inputs")

    doctor_result = _run_doctor(config_path, repo)
    expected_certificate = _build_certificate_payload(inputs, doctor_result)
    _assert_equal(
        "ScalarIntegralToolchainCertificate",
        certificate["payload"],
        expected_certificate,
    )
    if certificate["payload"]["status"] != CERTIFICATE_STATUS:
        raise ScalarToolchainCertificateError("certificate emitted an unauthorized status")
    boundary = certificate["payload"]["claim_boundary"]
    if any(
        boundary[key]
        for key in (
            "five_point_benchmark_completed",
            "exact_in_epsilon_completed",
            "shifted_Dplus2_pentagon_completed",
        )
    ):
        raise ScalarToolchainCertificateError("certificate exceeded QCDLoop capabilities")

    return {
        "status": certificate["payload"]["status"],
        "manifest_path": str(manifest_path),
        "manifest_hash": graph.manifest_hash,
        "artifact_count": graph.artifact_count,
        "certificate_content_hash": certificate["content_hash"],
        "input_manifest_content_hash": inputs["content_hash"],
        "selected_spec_field_hashes": dict(
            certificate["payload"]["selected_spec_field_hashes"]
        ),
        "blocker": certificate["payload"]["scientific_scope"]["blocker"],
    }


def run_scalar_toolchain_certificate(
    config_path: str | Path,
    output_dir: str | Path,
    *,
    repo_root: str | Path = ROOT,
) -> dict[str, Any]:
    """Build and immediately strict-verify the persistent certificate bundle."""

    repo = Path(repo_root).resolve()
    config = Path(config_path).resolve()
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    manifest_path, _, manifest = _write_bundle(config, output, repo)
    return verify_scalar_toolchain_bundle(
        manifest_path,
        repo_root=repo,
        expected_manifest_hash=manifest["content_hash"],
    )


strict_verify_scalar_toolchain_bundle = verify_scalar_toolchain_bundle


__all__ = [
    "CERTIFICATE_ID",
    "CERTIFICATE_SCHEMA_VERSION",
    "CERTIFICATE_STATUS",
    "ScalarToolchainCertificateError",
    "run_scalar_toolchain_certificate",
    "strict_verify_scalar_toolchain_bundle",
    "verify_scalar_toolchain_bundle",
]
