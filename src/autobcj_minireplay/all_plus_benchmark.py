"""Isolated exact BDK five-gluon all-plus post-audit target.

The known amplitude in this module is deliberately downstream-only.  It is
not imported by the cut targets, numerator solve, graph assembly, or IBP
reduction.  The certificate freezes the source-to-project normalization and
evaluates the rational formula on the already certified exact helicity points;
it does not compare a reconstructed or integrated amplitude.
"""

from __future__ import annotations

import json
from pathlib import Path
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
from .conventions import convention_spec_hash, load_convention_spec
from .helicity_kinematics import (
    SpinorPoint,
    angle_bracket,
    little_group_rescale,
    mandelstam,
    square_bracket,
    tr5,
    verify_helicity_kinematics_bundle,
)


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/all_plus_benchmark_5pt.yaml"
DEFAULT_CONVENTION_PATH = ROOT / "specs/conventions_5pt.yaml"
DEFAULT_HELICITY_BUNDLE = ROOT / "artifacts/helicity-kinematics/bundle.json"
DEFAULT_POINT_MANIFEST = (
    ROOT
    / "artifacts/helicity-kinematics/artifacts/kinematics_point_manifest.json"
)
DEFAULT_CERTIFICATE_PATH = (
    ROOT / "artifacts/all-plus-benchmark/AllPlusPostAuditTargetCertificate.json"
)

ARTIFACT_TYPE = "five_point_all_plus_post_audit_target_certificate"
TARGET_STATUS = "POST_AUDIT_ALL_PLUS_TARGET_FROZEN_NOT_COMPARED"


class AllPlusBenchmarkError(ValueError):
    """Raised when the isolated target or its lineage is malformed."""


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise AllPlusBenchmarkError(f"{label} must be a string-keyed mapping")
    return value


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise AllPlusBenchmarkError(
            f"{label} schema mismatch: missing={missing}, extra={extra}"
        )


def _validate_spec(
    spec: Mapping[str, Any],
    *,
    convention_hash: str,
    helicity_hash: str,
    point_hash: str,
) -> None:
    _exact_keys(
        spec,
        {
            "schema_version",
            "stage_id",
            "known_answer_policy",
            "upstream",
            "source",
            "normalization_bridge",
            "kinematics",
            "acceptance",
        },
        "AllPlusBenchmarkSpec",
    )
    if spec["schema_version"] != 1 or isinstance(spec["schema_version"], bool):
        raise AllPlusBenchmarkError("schema_version must be integer 1")
    if spec["stage_id"] != "5pt-bdk-all-plus-post-audit-target-v1":
        raise AllPlusBenchmarkError("unexpected all-plus stage_id")

    policy = _mapping(spec["known_answer_policy"], "known_answer_policy")
    if policy.get("role") != "post_audit_only":
        raise AllPlusBenchmarkError("the known answer must remain post-audit only")
    forbidden = policy.get("forbidden_consumers")
    if forbidden != [
        "numerator_solver",
        "cut_target_builder",
        "graph_integrand_builder",
        "ibp_reducer",
    ]:
        raise AllPlusBenchmarkError("known-answer forbidden-consumer boundary changed")

    upstream = _mapping(spec["upstream"], "upstream")
    if upstream.get("convention_spec_sha256") != convention_hash:
        raise AllPlusBenchmarkError("all-plus target has a stale convention hash")
    if upstream.get("helicity_bundle_sha256") != helicity_hash:
        raise AllPlusBenchmarkError("all-plus target has a stale helicity bundle hash")
    if upstream.get("helicity_point_manifest_sha256") != point_hash:
        raise AllPlusBenchmarkError("all-plus target has a stale point-manifest hash")

    source = _mapping(spec["source"], "source")
    required_source = {
        "source_id": "bern-dixon-kosower-five-gluon",
        "arxiv": "hep-ph/9302280",
        "version": "v1",
        "pdf_sha256": "476f1e2fc9e27053b8753279e689618daf57d85f95a033ea9d169b228ccfe182",
        "equation_refs": ["(1)", "(2)", "(4)", "(6)"],
    }
    for key, expected in required_source.items():
        if source.get(key) != expected:
            raise AllPlusBenchmarkError(f"BDK source pin changed: {key}")
    if "i/(96*pi^2)" not in source.get("source_formula", ""):
        raise AllPlusBenchmarkError("BDK all-plus source formula changed")
    if "Tr(T^a T^b)=delta^ab" not in source.get(
        "source_color_normalization", ""
    ):
        raise AllPlusBenchmarkError("BDK color normalization bridge changed")

    bridge = _mapping(spec["normalization_bridge"], "normalization_bridge")
    if bridge.get("source_cGamma_at_epsilon0") != "1/(16*pi^2)":
        raise AllPlusBenchmarkError("cGamma epsilon-zero normalization changed")
    if bridge.get("project_global_i") != "stripped":
        raise AllPlusBenchmarkError("global-i stripping policy changed")
    if bridge.get("rational_prefactor") != "1/6":
        raise AllPlusBenchmarkError("BDK-to-cGamma rational prefactor changed")
    if bridge.get("epsilon_map") != (
        "epsilon_BDK(1,2,3,4)=-tr5_project(1,2,3,4)"
    ):
        raise AllPlusBenchmarkError("BDK epsilon/tr5 bridge changed")

    kinematics = _mapping(spec["kinematics"], "kinematics")
    if kinematics.get("prime") != 1_000_033:
        raise AllPlusBenchmarkError("all-plus target prime changed")
    if kinematics.get("helicities") != [1, 1, 1, 1, 1]:
        raise AllPlusBenchmarkError("all-plus helicity assignment changed")
    if kinematics.get("point_count") != 10:
        raise AllPlusBenchmarkError("all-plus point count changed")
    if kinematics.get("parity_sheets") != ["positive", "negative"]:
        raise AllPlusBenchmarkError("both parity sheets are required")
    if kinematics.get("cyclic_order") != [1, 2, 3, 4, 5]:
        raise AllPlusBenchmarkError("canonical color order changed")

    acceptance = _mapping(spec["acceptance"], "acceptance")
    if acceptance.get("status_on_success") != TARGET_STATUS:
        raise AllPlusBenchmarkError("target-only status changed")
    for key in (
        "amplitude_value_compared",
        "integration_complete",
        "gate1a_complete",
        "gate1b_complete",
    ):
        if acceptance.get(key) is not False:
            raise AllPlusBenchmarkError(f"post-audit target cannot promote {key}")


def _load_inputs(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    *,
    convention_path: str | Path = DEFAULT_CONVENTION_PATH,
    helicity_bundle_path: str | Path = DEFAULT_HELICITY_BUNDLE,
    point_manifest_path: str | Path = DEFAULT_POINT_MANIFEST,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], str]:
    try:
        spec = yaml.safe_load(Path(spec_path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise AllPlusBenchmarkError(f"cannot load all-plus spec: {exc}") from exc
    if not isinstance(spec, dict):
        raise AllPlusBenchmarkError("all-plus spec must contain a mapping")
    convention = load_convention_spec(convention_path)
    convention_hash = convention_spec_hash(convention)
    helicity = verify_helicity_kinematics_bundle(helicity_bundle_path)
    point_manifest = read_artifact(point_manifest_path)
    verify_artifact(point_manifest)
    _validate_spec(
        spec,
        convention_hash=convention_hash,
        helicity_hash=helicity["manifest_hash"],
        point_hash=point_manifest["content_hash"],
    )
    return (
        json.loads(canonical_json_bytes(spec)),
        point_manifest,
        read_artifact(helicity_bundle_path),
        convention_hash,
    )


def _point_from_payload(payload: Mapping[str, Any]) -> SpinorPoint:
    return SpinorPoint(
        prime=payload["prime"],
        square_root_two=payload["square_root_two"],
        imaginary_unit=payload["imaginary_unit"],
        seed=payload["seed"],
        attempt=payload["attempt"],
        parity_sheet=payload["parity_sheet"],
        lambdas=tuple(tuple(value) for value in payload["lambdas"]),
        tilde_lambdas=tuple(tuple(value) for value in payload["tilde_lambdas"]),
    )


def bdk_epsilon_spinor(
    point: SpinorPoint, order: Sequence[int] = (0, 1, 2, 3)
) -> int:
    """Evaluate BDK Eq. (2)'s Levi-Civita contraction exactly."""

    if len(order) != 4 or len(set(order)) != 4 or any(
        isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < 5
        for index in order
    ):
        raise AllPlusBenchmarkError("BDK epsilon order must contain four distinct legs")
    i, j, m, n = order
    prime = point.prime
    return (
        square_bracket(point, i, j)
        * angle_bracket(point, j, m)
        * square_bracket(point, m, n)
        * angle_bracket(point, n, i)
        - angle_bracket(point, i, j)
        * square_bracket(point, j, m)
        * angle_bracket(point, m, n)
        * square_bracket(point, n, i)
    ) % prime


def project_tr5_spinor(
    point: SpinorPoint, order: Sequence[int] = (0, 1, 2, 3)
) -> int:
    """Evaluate the project's spinor ordering for ``tr5``."""

    i, j, m, n = order
    prime = point.prime
    return (
        angle_bracket(point, i, j)
        * square_bracket(point, j, m)
        * angle_bracket(point, m, n)
        * square_bracket(point, n, i)
        - square_bracket(point, i, j)
        * angle_bracket(point, j, m)
        * square_bracket(point, m, n)
        * angle_bracket(point, n, i)
    ) % prime


def all_plus_target(
    point: SpinorPoint, order: Sequence[int] = (0, 1, 2, 3, 4)
) -> int:
    """Return ``A/(i*cGamma)`` at epsilon zero with the common ``i`` stripped."""

    if len(order) != 5 or sorted(order) != list(range(5)):
        raise AllPlusBenchmarkError("all-plus order must permute the five legs")
    word = tuple(order)
    prime = point.prime
    adjacent = [
        mandelstam(point, word[index], word[(index + 1) % 5])
        for index in range(5)
    ]
    even = sum(
        adjacent[index] * adjacent[(index + 1) % 5] for index in range(5)
    ) % prime
    epsilon_bdk = bdk_epsilon_spinor(point, word[:4])
    denominator = 1
    for index in range(5):
        denominator = (
            denominator
            * angle_bracket(point, word[index], word[(index + 1) % 5])
        ) % prime
    if denominator == 0:
        raise ZeroDivisionError("all-plus Parke--Taylor denominator vanished")
    return (even + epsilon_bdk) * pow(6 * denominator % prime, -1, prime) % prime


def _build_payload(
    spec: Mapping[str, Any], point_manifest: Mapping[str, Any]
) -> dict[str, Any]:
    scales = (2, 3, 5, 7, 11)
    records = []
    for payload in point_manifest["payload"]["points"]:
        point = _point_from_payload(payload)
        epsilon_bdk = bdk_epsilon_spinor(point)
        project_value = project_tr5_spinor(point)
        if project_value != tr5(point):
            raise AllPlusBenchmarkError("project tr5 spinor and helicity adapter disagree")
        epsilon_residual = (epsilon_bdk + project_value) % point.prime
        if epsilon_residual:
            raise AllPlusBenchmarkError("BDK epsilon is not minus project tr5")
        value = all_plus_target(point)
        cyclic_residuals = [
            (
                all_plus_target(point, tuple(range(shift, 5)) + tuple(range(shift)))
                - value
            )
            % point.prime
            for shift in range(1, 5)
        ]
        little_group_residuals = []
        for leg, scale in enumerate(scales):
            transformed = all_plus_target(little_group_rescale(point, leg, scale))
            expected = value * pow(scale, -2, point.prime) % point.prime
            little_group_residuals.append((transformed - expected) % point.prime)
        if any(cyclic_residuals) or any(little_group_residuals):
            raise AllPlusBenchmarkError("all-plus symmetry or little-group audit failed")
        records.append(
            {
                "point_id": point.point_id,
                "seed": point.seed,
                "parity_sheet": point.parity_sheet,
                "bdk_epsilon": epsilon_bdk,
                "project_tr5": project_value,
                "epsilon_bridge_residual": epsilon_residual,
                "normalized_target_mod_prime": value,
                "cyclic_residuals": cyclic_residuals,
                "little_group_residuals": little_group_residuals,
                "passed": True,
            }
        )
    if len(records) != 10:
        raise AllPlusBenchmarkError("the target must cover ten exact helicity points")
    by_seed: dict[int, dict[str, int]] = {}
    for record in records:
        by_seed.setdefault(record["seed"], {})[record["parity_sheet"]] = record[
            "normalized_target_mod_prime"
        ]
    parity_pairs = [
        {
            "seed": seed,
            "positive_target": sheets["positive"],
            "negative_target": sheets["negative"],
            "distinct": sheets["positive"] != sheets["negative"],
        }
        for seed, sheets in sorted(by_seed.items())
    ]
    return {
        "schema_version": 1,
        "status": TARGET_STATUS,
        "stage_id": spec["stage_id"],
        "spec_hash": canonical_json_hash(dict(spec)),
        "source": dict(spec["source"]),
        "normalization_bridge": dict(spec["normalization_bridge"]),
        "prime": spec["kinematics"]["prime"],
        "point_count": len(records),
        "parity_pair_count": len(parity_pairs),
        "records": records,
        "parity_pairs": parity_pairs,
        "target_vector_hash": canonical_json_hash(
            [record["normalized_target_mod_prime"] for record in records]
        ),
        "exact_check_counts": {
            "epsilon_sign_bridge": len(records),
            "cyclic": 4 * len(records),
            "little_group": 5 * len(records),
        },
        "claim_boundary": {
            "post_audit_target_only": True,
            "integrated_amplitude_consumed": False,
            "amplitude_value_compared": False,
            "integration_complete": False,
            "gate1a_complete": False,
            "gate1b_complete": False,
        },
    }


def build_all_plus_target_certificate(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    **kwargs: Any,
) -> dict[str, Any]:
    spec, points, helicity_manifest, convention_hash = _load_inputs(
        spec_path, **kwargs
    )
    payload = _build_payload(spec, points)
    return make_artifact(
        artifact_type=ARTIFACT_TYPE,
        spec_hash=canonical_json_hash(spec),
        payload=payload,
        upstream_hashes=[helicity_manifest["content_hash"], convention_hash],
    )


def verify_all_plus_target_certificate(
    certificate: Mapping[str, Any] | str | Path = DEFAULT_CERTIFICATE_PATH,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    **kwargs: Any,
) -> dict[str, Any]:
    observed = read_artifact(certificate) if isinstance(certificate, (str, Path)) else dict(certificate)
    verify_artifact(observed)
    if observed.get("artifact_type") != ARTIFACT_TYPE:
        raise AllPlusBenchmarkError("wrong all-plus target artifact type")
    expected = build_all_plus_target_certificate(spec_path, **kwargs)
    if canonical_json_bytes(observed) != canonical_json_bytes(expected):
        raise AllPlusBenchmarkError("all-plus target differs from strict regeneration")
    payload = observed["payload"]
    if payload["status"] != TARGET_STATUS:
        raise AllPlusBenchmarkError("all-plus target emitted an unauthorized status")
    if any(
        payload["claim_boundary"][key]
        for key in (
            "integrated_amplitude_consumed",
            "amplitude_value_compared",
            "integration_complete",
            "gate1a_complete",
            "gate1b_complete",
        )
    ):
        raise AllPlusBenchmarkError("target-only certificate crossed its claim boundary")
    return {
        "status": TARGET_STATUS,
        "spec_hash": observed["spec_hash"],
        "certificate_hash": observed["content_hash"],
        "point_count": payload["point_count"],
        "parity_pair_count": payload["parity_pair_count"],
        "target_vector_hash": payload["target_vector_hash"],
        "amplitude_value_compared": False,
        "gate1a_complete": False,
    }


def write_all_plus_target_certificate(
    path: str | Path = DEFAULT_CERTIFICATE_PATH,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    **kwargs: Any,
) -> Path:
    certificate = build_all_plus_target_certificate(spec_path, **kwargs)
    destination = write_artifact(path, certificate)
    verify_all_plus_target_certificate(destination, spec_path, **kwargs)
    return destination


__all__ = [
    "ARTIFACT_TYPE",
    "AllPlusBenchmarkError",
    "DEFAULT_CERTIFICATE_PATH",
    "TARGET_STATUS",
    "all_plus_target",
    "bdk_epsilon_spinor",
    "build_all_plus_target_certificate",
    "project_tr5_spinor",
    "verify_all_plus_target_certificate",
    "write_all_plus_target_certificate",
]
