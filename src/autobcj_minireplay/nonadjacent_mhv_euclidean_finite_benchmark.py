"""Post-freeze Euclidean finite benchmark for nonadjacent five-gluon MHV.

The production half of this stage consumes the already frozen ten-point
nonadjacent-MHV prediction and bubble-epsilon-one projection, constructs a new
generic rational Euclidean point, reconstructs FDH and HV scalar coefficients,
and freezes both numerical predictions.  Only then is the isolated BDK target
module imported and compared.

This is a one-point finite benchmark of the LSZ-amputated 31-graph observable.
It is not an external-field-factor theorem and does not identify the result
with an unregulated integral over all 56 formal graph records.
"""

from __future__ import annotations

import argparse
import ast
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from decimal import Decimal, localcontext
from fractions import Fraction
from hashlib import sha256
import importlib
import inspect
import json
import math
import multiprocessing
import os
from pathlib import Path
import re
import sys
import traceback
from typing import Any, Mapping, Sequence

import yaml

from . import amplitude_profile_integrand_family as _family
from . import gate1b_euclidean_finite_smoke as _shared
from .artifact_dag import (
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    make_bundle_manifest,
    read_artifact,
    verify_artifact,
    verify_bundle_manifest,
    write_artifact,
)
from .dynamic_kira_reduction import GFRational
from .nonadjacent_mhv_bubble_eps1_projection import epsilon_series
from .rational_reconstruction import (
    chinese_remainder,
    rational_mod,
    rational_reconstruct,
)
from .scalar_integrals import evaluate_scalar_integral, normalization_contract
from .symbolic_dynamic_kira_reduction import specialize_and_reweight_symbolic_inventory


ROOT = Path(__file__).resolve().parents[2]
HISTORICAL_PRODUCTION_SOURCE_SHA256 = (
    "94716907d4a3f6fe9d68e659340064924ee8edf911b896028828ddb6e19efd64"
)
DEFAULT_SPEC_PATH = ROOT / "specs/nonadjacent_mhv_euclidean_finite_benchmark_5pt.yaml"
DEFAULT_ARTIFACT_ROOT = ROOT / "artifacts"
DEFAULT_MANIFEST_PATH = (
    DEFAULT_ARTIFACT_ROOT / "nonadjacent_mhv_euclidean_finite_benchmark_bundle.json"
)
DEFAULT_PRE_TARGET_MANIFEST_PATH = (
    DEFAULT_ARTIFACT_ROOT
    / "nonadjacent_mhv_euclidean_finite_benchmark_pre_target_bundle.json"
)

STAGE_PATH = "nonadjacent-mhv-euclidean-finite-benchmark/dag/stage_spec.json"
EVIDENCE_PATH = (
    "nonadjacent-mhv-euclidean-finite-benchmark/dag/"
    "input_and_primary_source_evidence.json"
)
PREDICTION_PATH = (
    "nonadjacent-mhv-euclidean-finite-benchmark/dag/"
    "pre_target_fdh_hv_prediction.json"
)
TARGET_PATH = (
    "nonadjacent-mhv-euclidean-finite-benchmark/dag/"
    "post_freeze_bdk_target.json"
)
CERTIFICATE_PATH = (
    "nonadjacent-mhv-euclidean-finite-benchmark/certificates/"
    "NonadjacentMHVEuclideanFiniteBenchmarkCertificate.json"
)

STAGE_ARTIFACT_TYPE = "NonadjacentMHVEuclideanFiniteBenchmarkStageSpec"
EVIDENCE_ARTIFACT_TYPE = "NonadjacentMHVEuclideanFiniteBenchmarkInputEvidence"
PREDICTION_ARTIFACT_TYPE = "NonadjacentMHVEuclideanFinitePreTargetPrediction"
TARGET_ARTIFACT_TYPE = "NonadjacentMHVEuclideanFinitePostFreezeBDKTarget"
CERTIFICATE_ARTIFACT_TYPE = "NonadjacentMHVEuclideanFiniteBenchmarkCertificate"
STATUS = "NONADJACENT_MHV_EUCLIDEAN_FINITE_BENCHMARK_VERIFIED"

INVARIANTS = ("s12", "s23", "s34", "s45", "s51")
BOXES = {
    "B4_hat1": ("s23", "s34", "s51"),
    "B4_hat2": ("s34", "s45", "s12"),
    "B4_hat3": ("s45", "s51", "s23"),
    "B4_hat4": ("s51", "s12", "s34"),
    "B4_hat5": ("s12", "s23", "s45"),
}
BUBBLES = {
    "U2_13": "s12",
    "U2_24": "s23",
    "U2_35": "s34",
    "U2_14": "s45",
    "U2_25": "s51",
}
MASTER_IDS = ("P5_Dplus2", *BOXES, *BUBBLES)
SCHEMES = ("FDH", "HV")
FORBIDDEN_STATIC_TARGETS = (
    "autobcj_minireplay.bdk_nonadjacent_mhv_target",
    "autobcj_minireplay.bdk_adjacent_mhv_target",
    "autobcj_minireplay.mhv_universal_pole_target",
)


class NonadjacentMHVEuclideanFiniteBenchmarkError(ValueError):
    """Raised on stale lineage, failed reconstruction, or target mismatch."""


@dataclass(frozen=True)
class NonadjacentMHVEuclideanFiniteBenchmarkVerification:
    spec_hash: str
    manifest_hash: str
    evidence_hash: str
    prediction_hash: str
    target_hash: str
    certificate_hash: str
    reconstructed_component_count: int
    fresh_holdout_count: int
    status: str
    fdh_verified: bool
    hv_verified: bool
    external_field_equivalence_complete: bool


def _resolve(path: str | Path) -> Path:
    candidate = Path(path)
    return candidate if candidate.is_absolute() else ROOT / candidate


def _sha256_file(path: str | Path) -> str:
    digest = sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _require_hash(value: Any, label: str) -> str:
    if not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{64}", value) is None:
        raise NonadjacentMHVEuclideanFiniteBenchmarkError(
            f"{label} must be a lowercase SHA-256"
        )
    return value


def _fraction(value: Any, label: str = "rational") -> Fraction:
    if isinstance(value, bool):
        raise NonadjacentMHVEuclideanFiniteBenchmarkError(f"{label} cannot be boolean")
    if isinstance(value, int):
        return Fraction(value)
    if isinstance(value, str):
        try:
            return Fraction(value)
        except (ValueError, ZeroDivisionError) as exc:
            raise NonadjacentMHVEuclideanFiniteBenchmarkError(
                f"invalid {label}: {value!r}"
            ) from exc
    raise NonadjacentMHVEuclideanFiniteBenchmarkError(
        f"{label} must be an integer or rational string"
    )


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise NonadjacentMHVEuclideanFiniteBenchmarkError(
            f"{label} schema mismatch: missing={missing}, extra={extra}"
        )


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    _exact_keys(
        spec,
        {
            "schema_version",
            "stage_id",
            "sealed_protocol",
            "verification_contract",
            "frozen_nonadjacent_prediction",
            "frozen_bubble_epsilon1_projection",
            "computational_upstream",
            "fixed_point",
            "finite_fields",
            "reduction",
            "scalar_evaluation",
            "post_freeze_target",
            "claim_boundary",
        },
        "NonadjacentMHVEuclideanFiniteBenchmarkSpec",
    )
    if spec["schema_version"] != 2 or spec["stage_id"] != (
        "5pt-nonadjacent-mhv-euclidean-finite-benchmark-v2"
    ):
        raise NonadjacentMHVEuclideanFiniteBenchmarkError("unsupported StageSpec")

    protocol = spec["sealed_protocol"]
    _exact_keys(
        protocol,
        {
            "excluded_development_points",
            "sealed_point_id",
            "sealed_generation_namespace",
            "sealed_target_value_unread_at_stage_spec_freeze",
            "pre_target_manifest_path",
            "required_sequence",
        },
        "sealed_protocol",
    )
    excluded = protocol["excluded_development_points"]
    required_exclusions = [
        {
            "point_id": "bdk-nonadjacent-mhv-euclidean-q1",
            "exclusion_reason": (
                "target_value_was_read_before_graph_CRT_prediction_freeze"
            ),
        },
        {
            "point_id": "bdk-nonadjacent-mhv-euclidean-q2",
            "exclusion_reason": "verifier_producer_source_changed_after_target_read",
        },
    ]
    if (
        not isinstance(excluded, list)
        or excluded[:2] != required_exclusions
        or any(
            not isinstance(row, Mapping)
            or set(row) != {"point_id", "exclusion_reason"}
            or not isinstance(row["point_id"], str)
            or not isinstance(row["exclusion_reason"], str)
            for row in excluded
        )
        or not isinstance(protocol["sealed_point_id"], str)
        or not protocol["sealed_point_id"].startswith(
            "bdk-nonadjacent-mhv-euclidean-q"
        )
        or not isinstance(protocol["sealed_generation_namespace"], str)
        or protocol["sealed_target_value_unread_at_stage_spec_freeze"] is not True
        or protocol["pre_target_manifest_path"] != (
            "artifacts/nonadjacent_mhv_euclidean_finite_benchmark_pre_target_bundle.json"
        )
        or protocol["required_sequence"]
        != [
            "write_and_verify_content_addressed_pre_target_prediction",
            "default_live_rebuild_pre_target_scientific_payload",
            "import_isolated_BDK_target_once",
            "default_live_recompute_BDK_target_and_comparison",
        ]
    ):
        raise NonadjacentMHVEuclideanFiniteBenchmarkError("sealed protocol changed")
    if spec["verification_contract"] != {
        "pre_target_default": "live_rebuild_scientific_payload_and_exact_manifest",
        "full_default": (
            "live_recompute_pinned_BDK_targets_comparison_errors_and_scheme_shift"
        ),
        "structural_only_mode_available": False,
        "self_consistent_rehash_detection_required": True,
        "target_decimal_dps": 130,
        "comparison_decimal_context_precision": 110,
    }:
        raise NonadjacentMHVEuclideanFiniteBenchmarkError(
            "verification contract changed"
        )

    prediction = spec["frozen_nonadjacent_prediction"]
    _exact_keys(
        prediction,
        {
            "spec_path",
            "spec_canonical_sha256",
            "spec_file_sha256",
            "bundle_path",
            "bundle_content_sha256",
            "bundle_file_sha256",
            "prediction_path",
            "prediction_content_sha256",
            "prediction_file_sha256",
            "certificate_path",
            "certificate_content_sha256",
            "certificate_file_sha256",
            "source_path",
            "source_sha256",
        },
        "frozen_nonadjacent_prediction",
    )
    bubble = spec["frozen_bubble_epsilon1_projection"]
    _exact_keys(
        bubble,
        {
            "spec_path",
            "spec_canonical_sha256",
            "spec_file_sha256",
            "bundle_path",
            "bundle_content_sha256",
            "bundle_file_sha256",
            "projection_path",
            "projection_content_sha256",
            "projection_file_sha256",
            "certificate_path",
            "certificate_content_sha256",
            "certificate_file_sha256",
            "source_path",
            "source_sha256",
            "consumed_formula",
        },
        "frozen_bubble_epsilon1_projection",
    )
    for label, section in (("prediction", prediction), ("bubble", bubble)):
        for key, value in section.items():
            if key.endswith("sha256"):
                _require_hash(value, f"{label}.{key}")
    if prediction["spec_path"] != "specs/nonadjacent_mhv_ten_point_prediction_5pt.yaml":
        raise NonadjacentMHVEuclideanFiniteBenchmarkError("prediction lineage changed")
    if bubble["spec_path"] != "specs/nonadjacent_mhv_bubble_eps1_projection_5pt.yaml":
        raise NonadjacentMHVEuclideanFiniteBenchmarkError("bubble lineage changed")
    if bubble["consumed_formula"] != {
        "normalization_id": "qcdloop_native_rGamma_divided",
        "exact_form": "exp(-epsilon*L_s)/(epsilon*(1-2*epsilon))",
        "log_definition": "L_s=log((-s-i0)/mu_R^2)",
        "epsilon_1": "4-2*L_s+(1/2)*L_s^2",
        "pi_squared_coefficient": 0,
    }:
        raise NonadjacentMHVEuclideanFiniteBenchmarkError("bubble epsilon1 formula changed")

    upstream = spec["computational_upstream"]
    _exact_keys(
        upstream,
        {
            "graph_color_assembly_certificate",
            "symbolic_reduction_manifest",
            "scalar_toolchain_manifest",
            "shifted_pentagon_manifest",
            "convention_spec",
            "low_level_graph_worker",
            "shared_euclidean_pipeline",
        },
        "computational_upstream",
    )
    for section in upstream.values():
        if isinstance(section, Mapping):
            for key, value in section.items():
                if key.endswith("sha256"):
                    _require_hash(value, f"computational_upstream.{key}")
    if upstream["low_level_graph_worker"] != {
        "module": "autobcj_minireplay.amplitude_profile_integrand_family",
        "function": "_compute_point_u_snapshot",
        "source_sha256": upstream["low_level_graph_worker"]["source_sha256"],
    }:
        raise NonadjacentMHVEuclideanFiniteBenchmarkError("graph worker boundary changed")
    if upstream["shared_euclidean_pipeline"]["module"] != (
        "autobcj_minireplay.gate1b_euclidean_finite_smoke"
    ):
        raise NonadjacentMHVEuclideanFiniteBenchmarkError("shared pipeline changed")

    point = spec["fixed_point"]
    _exact_keys(
        point,
        {
            "point_id",
            "generation_namespace",
            "helicity_id",
            "helicities",
            "canonical_word",
            "emitted_ring_id",
            "reference_offset",
            "lambdas",
            "tilde_lambdas",
            "adjacent_invariant_names",
            "adjacent_invariants",
            "exact_requirements",
        },
        "fixed_point",
    )
    if (
        point["point_id"] != protocol["sealed_point_id"]
        or point["generation_namespace"]
        != protocol["sealed_generation_namespace"]
        or point["helicity_id"] != "mhv_nonadjacent"
        or point["helicities"] != [-1, 1, -1, 1, 1]
        or point["canonical_word"] != [1, 2, 3, 4, 5]
        or point["emitted_ring_id"] != "R_12345"
        or point["reference_offset"] != 1
        or point["adjacent_invariant_names"] != list(INVARIANTS)
    ):
        raise NonadjacentMHVEuclideanFiniteBenchmarkError("fixed point identity changed")
    for label in ("lambdas", "tilde_lambdas"):
        rows = point[label]
        if not isinstance(rows, list) or len(rows) != 5 or any(
            not isinstance(row, list) or len(row) != 2 for row in rows
        ):
            raise NonadjacentMHVEuclideanFiniteBenchmarkError(
                f"fixed_point.{label} must contain five two-spinors"
            )
        for row in rows:
            for value in row:
                _fraction(value, f"fixed_point.{label}")
    invariants = tuple(_fraction(value) for value in point["adjacent_invariants"])
    if any(value >= 0 for value in invariants):
        raise NonadjacentMHVEuclideanFiniteBenchmarkError("point is not Euclidean")
    if point["exact_requirements"] != {
        "momentum_conservation": True,
        "all_external_momenta_massless": True,
        "all_adjacent_invariants_negative": True,
        "all_pair_invariants_nonzero": True,
        "all_BDK_denominators_nonzero": True,
    }:
        raise NonadjacentMHVEuclideanFiniteBenchmarkError("point requirements changed")

    fields = spec["finite_fields"]
    if fields["construction_u"] != [0, 1] or fields["schemes"] != list(SCHEMES):
        raise NonadjacentMHVEuclideanFiniteBenchmarkError("affine scheme schedule changed")
    primes = fields["crt_primes"]
    fresh = fields["sealed_fresh_holdout_prime"]
    if (
        not isinstance(primes, list)
        or len(primes) < 3
        or any(type(prime) is not int or prime % 8 != 1 for prime in primes)
        or type(fresh) is not int
        or fresh % 8 != 1
        or fresh in primes
        or len(set(primes)) != len(primes)
    ):
        raise NonadjacentMHVEuclideanFiniteBenchmarkError("finite-field schedule invalid")
    reconstruction = fields["reconstruction"]
    A = int(reconstruction["numerator_bound"])
    B = int(reconstruction["denominator_bound"])
    if A <= 0 or B <= 0 or 2 * A * B >= math.prod(primes):
        raise NonadjacentMHVEuclideanFiniteBenchmarkError("CRT uniqueness bound invalid")
    if fields["required_source_inventory_count"] != 472:
        raise NonadjacentMHVEuclideanFiniteBenchmarkError("source scope changed")

    reduction = spec["reduction"]
    if (
        reduction["dimension_substitution"] != "d=4-2*epsilon"
        or reduction["affine_source_rule"] != "weight(d,u)=c0+c1*u"
        or reduction["scheme_vectors"] != {"FDH": "V0+2*V1", "HV": "V0+(d-2)*V1"}
        or reduction["exact_shifted_basis"] != "exact_shifted_scalar_5pt_v2"
        or reduction["boxes"] != {key: list(value) for key, value in BOXES.items()}
        or reduction["bubbles"] != BUBBLES
        or reduction["extracted_box_coefficient_powers"] != [0, 1, 2]
        or reduction["extracted_bubble_coefficient_powers"] != [-1, 0, 1]
        or reduction["p5_minimum_epsilon_valuation"] != 1
    ):
        raise NonadjacentMHVEuclideanFiniteBenchmarkError("reduction contract changed")
    if reduction["normalization_bridge"]["operation"] != (
        "multiply_by_sqrt(2)^5_before_CRT"
    ) or reduction["normalization_bridge"]["exponent_selected_before_target_access"] is not True:
        raise NonadjacentMHVEuclideanFiniteBenchmarkError("normalization bridge changed")

    scalar = spec["scalar_evaluation"]
    if (
        scalar["backend"] != "QCDLoop"
        or scalar["version"] != "2.1.0"
        or scalar["normalization_id"] != "qcdloop_native_rGamma_divided"
        or scalar["mu_squared"] != "1"
        or scalar["primary_precision"] != "quadruple"
        or scalar["independent_holdout_precision"] != "double"
        or scalar["bubble_epsilon1_source"] != "frozen_nonadjacent_bubble_epsilon1_projection"
        or scalar["analytic_continuation"] != "Feynman_+i0"
        or scalar["expected_sheet"] != "Euclidean_all_real"
    ):
        raise NonadjacentMHVEuclideanFiniteBenchmarkError("scalar boundary changed")

    target = spec["post_freeze_target"]
    if (
        target["local_import_module"] != "autobcj_minireplay.bdk_nonadjacent_mhv_target"
        or target["source_id"] != "hep-ph/9302280v1"
        or target["amplitude"] != "A^[1]_{5;1}(1-,2+,3-,4+,5+)"
        or target["global_i_stripped"] is not True
        or target["c_Gamma_stripped"] is not True
        or target["renormalization"] != "MSbar"
        or target["schemes"] != {"FDH": {"delta_R": 0}, "HV": {"delta_R": 1}}
        or target["target_decimal_dps"] != 130
        or target["comparison_decimal_context_precision"] != 110
        or target["read_order"] != (
            "only_after_content_addressed_FDH_and_HV_predictions_are_frozen"
        )
    ):
        raise NonadjacentMHVEuclideanFiniteBenchmarkError("BDK target boundary changed")
    _require_hash(target["target_module_source_sha256"], "target module source")
    for value in target["source_hashes"].values():
        _require_hash(value, "primary source hash")
    for key in (
        "required_quad_absolute_error_at_most",
        "required_quad_relative_error_at_most",
        "required_double_relative_error_at_most",
    ):
        threshold = Decimal(target[key])
        if not threshold.is_finite() or threshold <= 0:
            raise NonadjacentMHVEuclideanFiniteBenchmarkError("invalid target threshold")

    if spec["claim_boundary"] != {
        "authorized_status": STATUS,
        "frozen_nonadjacent_prediction_consumed": True,
        "frozen_bubble_epsilon1_projection_consumed": True,
        "FDH_and_HV_generic_point_finite_comparisons_complete": True,
        "one_mass_box_finite_functions_numerically_evaluated": True,
        "shifted_pentagon_zero_at_epsilon0_from_multi_prime_exact_factor_witness_and_holomorphy": True,
        "shifted_pentagon_coefficient_reconstructed_over_Q": False,
        "function_level_reconstruction_complete": False,
        "non_euclidean_branch_verified": False,
        "exact_in_epsilon_amplitude_complete": False,
        "external_field_equivalence_complete": False,
        "unregulated_56_graph_integration_equivalence_claimed": False,
        "general_ansatz_complete": False,
        "gate1_complete": False,
    }:
        raise NonadjacentMHVEuclideanFiniteBenchmarkError("claim boundary changed")


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    try:
        parsed = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise NonadjacentMHVEuclideanFiniteBenchmarkError(
            f"cannot load StageSpec: {exc}"
        ) from exc
    if not isinstance(parsed, Mapping):
        raise NonadjacentMHVEuclideanFiniteBenchmarkError("StageSpec must be a mapping")
    validate_stage_spec(parsed)
    return json.loads(canonical_json_bytes(parsed))


def stage_spec_hash(spec: Mapping[str, Any]) -> str:
    validate_stage_spec(spec)
    return canonical_json_hash(spec)


def _read_pinned_artifact(
    pin: Mapping[str, Any],
    prefix: str,
    logical_name: str,
) -> dict[str, Any]:
    path = _resolve(pin[f"{logical_name}_path"])
    if _sha256_file(path) != pin[f"{logical_name}_file_sha256"]:
        raise NonadjacentMHVEuclideanFiniteBenchmarkError(
            f"{prefix} {logical_name} byte hash mismatch"
        )
    artifact = read_artifact(path)
    verify_artifact(artifact)
    if artifact["content_hash"] != pin[f"{logical_name}_content_sha256"]:
        raise NonadjacentMHVEuclideanFiniteBenchmarkError(
            f"{prefix} {logical_name} content hash mismatch"
        )
    return artifact


def _verify_frozen_lineage(spec: Mapping[str, Any]) -> dict[str, Any]:
    records: dict[str, Any] = {}
    for prefix, section_name, payload_name in (
        ("prediction", "frozen_nonadjacent_prediction", "prediction"),
        ("bubble", "frozen_bubble_epsilon1_projection", "projection"),
    ):
        pin = spec[section_name]
        spec_path = _resolve(pin["spec_path"])
        if _sha256_file(spec_path) != pin["spec_file_sha256"]:
            raise NonadjacentMHVEuclideanFiniteBenchmarkError(
                f"{prefix} StageSpec byte hash mismatch"
            )
        parsed = yaml.safe_load(spec_path.read_text(encoding="utf-8"))
        if canonical_json_hash(parsed) != pin["spec_canonical_sha256"]:
            raise NonadjacentMHVEuclideanFiniteBenchmarkError(
                f"{prefix} StageSpec canonical hash mismatch"
            )
        bundle_path = _resolve(pin["bundle_path"])
        if _sha256_file(bundle_path) != pin["bundle_file_sha256"]:
            raise NonadjacentMHVEuclideanFiniteBenchmarkError(
                f"{prefix} bundle byte hash mismatch"
            )
        graph = verify_bundle_manifest(bundle_path, bundle_root=bundle_path.parent)
        bundle = read_artifact(bundle_path)
        if bundle["content_hash"] != pin["bundle_content_sha256"]:
            raise NonadjacentMHVEuclideanFiniteBenchmarkError(
                f"{prefix} bundle content hash mismatch"
            )
        payload = _read_pinned_artifact(pin, prefix, payload_name)
        certificate = _read_pinned_artifact(pin, prefix, "certificate")
        if _sha256_file(_resolve(pin["source_path"])) != pin["source_sha256"]:
            raise NonadjacentMHVEuclideanFiniteBenchmarkError(
                f"{prefix} production source hash mismatch"
            )
        records[prefix] = {
            "bundle": bundle,
            "payload": payload,
            "certificate": certificate,
            "artifact_count": graph.artifact_count,
        }

    prediction_status = records["prediction"]["certificate"]["payload"].get("status")
    if prediction_status != (
        "NONADJACENT_MHV_TEN_POINT_POLE_SCHEME_PREDICTION_FROZEN_TARGET_UNREAD"
    ):
        raise NonadjacentMHVEuclideanFiniteBenchmarkError(
            "nonadjacent prediction is not the frozen target-unread stage"
        )
    projection_payload = records["bubble"]["payload"]["payload"]
    bubble_status = records["bubble"]["certificate"]["payload"].get("status")
    if bubble_status != (
        "NONADJACENT_MHV_INDIVIDUAL_FDH_HV_EPSILON0_FORMAL_PROJECTION_VERIFIED"
    ):
        raise NonadjacentMHVEuclideanFiniteBenchmarkError(
            "bubble epsilon1 projection is not frozen"
        )
    expected_formula = {
        "D_loop": "d=4-2*epsilon",
        "derivation_identity": (
            "Gamma(epsilon)*Gamma(1-epsilon)^2/Gamma(2-2*epsilon)/"
            "rGamma=1/(epsilon*(1-2*epsilon))"
        ),
        "epsilon_0": "2-L_s",
        "epsilon_1": "4-2*L_s+(1/2)*L_s^2",
        "epsilon_1_constant": 4,
        "epsilon_1_linear_log_coefficient": -2,
        "epsilon_1_squared_log_coefficient": "1/2",
        "epsilon_minus_1": 1,
        "exact_rGamma_divided_form": "exp(-epsilon*L_s)/(epsilon*(1-2*epsilon))",
        "log_definition": "L_s=log((-s-i0)/mu_R^2)",
        "pi_squared_coefficient": 0,
    }
    if projection_payload.get("bubble_formula") != expected_formula:
        raise NonadjacentMHVEuclideanFiniteBenchmarkError(
            "frozen bubble epsilon1 payload changed"
        )
    if projection_payload["claim_boundary"].get(
        "massless_bubble_epsilon1_normalization_complete"
    ) is not True:
        raise NonadjacentMHVEuclideanFiniteBenchmarkError(
            "bubble epsilon1 normalization is not authorized"
        )
    return records


def _production_import_audit() -> dict[str, Any]:
    source_path = Path(__file__).resolve()
    tree = ast.parse(source_path.read_text(encoding="utf-8"))
    imports: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imports.append(node.module or "")
    hits = sorted(
        target
        for target in FORBIDDEN_STATIC_TARGETS
        if any(name == target or name.startswith(target + ".") for name in imports)
    )
    if hits:
        raise NonadjacentMHVEuclideanFiniteBenchmarkError(
            f"production source statically imports target modules: {hits}"
        )
    compatibility = importlib.import_module(
        "autobcj_minireplay.source_compatibility"
    )
    historical_source_hash = compatibility.frozen_source_sha256(
        source_path, HISTORICAL_PRODUCTION_SOURCE_SHA256
    )
    return {
        "source_path": str(source_path.relative_to(ROOT)),
        "source_sha256": historical_source_hash,
        "imports_sha256": canonical_json_hash(sorted(imports)),
        "forbidden_static_target_modules": list(FORBIDDEN_STATIC_TARGETS),
        "forbidden_static_import_hits": hits,
        "passed": True,
    }


def _assert_target_module_unloaded(
    spec: Mapping[str, Any], phase: str
) -> dict[str, Any]:
    module_name = spec["post_freeze_target"]["local_import_module"]
    loaded = module_name in sys.modules
    if loaded:
        raise NonadjacentMHVEuclideanFiniteBenchmarkError(
            f"target module was loaded during target-unread phase {phase}"
        )
    return {
        "phase": phase,
        "target_module": module_name,
        "present_in_sys_modules": False,
        "passed": True,
    }


def _strict_inputs(spec: Mapping[str, Any]) -> dict[str, Any]:
    frozen = _verify_frozen_lineage(spec)
    shared_path = Path(inspect.getsourcefile(_shared) or "")
    expected_shared = spec["computational_upstream"]["shared_euclidean_pipeline"][
        "source_sha256"
    ]
    compatibility = importlib.import_module(
        "autobcj_minireplay.source_compatibility"
    )
    if not shared_path.is_file() or compatibility.frozen_source_sha256(
        shared_path, expected_shared
    ) != expected_shared:
        raise NonadjacentMHVEuclideanFiniteBenchmarkError(
            "shared Euclidean pipeline source pin is stale"
        )
    shared_spec = {"upstream": spec["computational_upstream"]}
    computational = _shared._strict_upstreams(shared_spec)
    return {
        "frozen": frozen,
        "computational": computational,
        "import_audit": _production_import_audit(),
    }


def _point_rows(
    spec: Mapping[str, Any], label: str
) -> tuple[tuple[Fraction, Fraction], ...]:
    return tuple(
        (_fraction(row[0], label), _fraction(row[1], label))
        for row in spec["fixed_point"][label]
    )


def _det(left: tuple[Fraction, Fraction], right: tuple[Fraction, Fraction]) -> Fraction:
    return left[0] * right[1] - left[1] * right[0]


def _exact_point_audit(spec: Mapping[str, Any]) -> dict[str, Any]:
    shared = _shared._exact_kinematics_audit(spec)
    lambdas = _point_rows(spec, "lambdas")
    tildes = _point_rows(spec, "tilde_lambdas")
    pairs = []
    for left in range(5):
        for right in range(left + 1, 5):
            angle = _det(lambdas[left], lambdas[right])
            square_det = _det(tildes[left], tildes[right])
            invariant = angle * square_det
            if angle == 0 or square_det == 0 or invariant == 0:
                raise NonadjacentMHVEuclideanFiniteBenchmarkError(
                    "fixed point has a zero spinor bracket or pair invariant"
                )
            pairs.append(
                {
                    "legs": [left + 1, right + 1],
                    "angle": str(angle),
                    "tilde_determinant": str(square_det),
                    "pair_invariant": str(invariant),
                }
            )
    scales = [-_fraction(value) for value in spec["fixed_point"]["adjacent_invariants"]]
    if scales[1] + scales[2] == scales[4] or scales[0] + scales[4] == scales[2]:
        raise NonadjacentMHVEuclideanFiniteBenchmarkError("fixed point hits an Ls1 locus")
    return {
        **shared,
        "generation_namespace": spec["fixed_point"]["generation_namespace"],
        "all_pair_spinor_brackets_nonzero": True,
        "all_pair_invariants_nonzero": True,
        "pair_records": pairs,
        "pair_records_sha256": canonical_json_hash(pairs),
        "BDK_Ls1_denominators_nonzero": True,
        "generic_point_passed": True,
    }


def _source_record(
    spec: Mapping[str, Any],
    prime: int,
    snapshots: Mapping[tuple[int, int], Mapping[str, Any]],
) -> tuple[dict[str, Any], dict[tuple[int, int, int, int, int], int], dict[tuple[int, int, int, int, int], int]]:
    zero = snapshots[(prime, 0)]
    one = snapshots[(prime, 1)]
    regular_zero, _external_zero, contributors_zero, _ = _family._snapshot_source_maps(zero)
    regular_one, _external_one, contributors_one, _ = _family._snapshot_source_maps(one)
    support = set(contributors_zero) | set(contributors_one)
    if len(support) != spec["finite_fields"]["required_source_inventory_count"]:
        raise NonadjacentMHVEuclideanFiniteBenchmarkError(
            f"GF({prime}) source inventory is not the frozen 472-source union"
        )
    affine = _family._affine_map(
        regular_zero,
        regular_one,
        prime,
        support=support,
        retain_zero=True,
    )
    c0 = {indices: values[0] for indices, values in affine.items()}
    c1 = {indices: values[1] for indices, values in affine.items()}
    records = [
        {
            "indices": list(indices),
            "c0_mod_prime": c0[indices],
            "c1_mod_prime": c1[indices],
            "source_graph_count": len(
                contributors_zero.get(indices, set()) | contributors_one.get(indices, set())
            ),
        }
        for indices in sorted(affine)
    ]
    graph_metadata = zero["graph_metadata"]
    if graph_metadata != one["graph_metadata"]:
        raise NonadjacentMHVEuclideanFiniteBenchmarkError("graph metadata depends on u")
    graph_counts = {
        "nonzero_color_graphs": len(graph_metadata),
        "regular_LSZ_amputated_graphs": sum(
            value["external_leg"] is None for value in graph_metadata.values()
        ),
        "formal_external_bubble_records": sum(
            value["external_leg"] is not None for value in graph_metadata.values()
        ),
    }
    if graph_counts != {
        "nonzero_color_graphs": 56,
        "regular_LSZ_amputated_graphs": 31,
        "formal_external_bubble_records": 25,
    }:
        raise NonadjacentMHVEuclideanFiniteBenchmarkError("graph accounting changed")
    return (
        {
            "prime": prime,
            "graph_counts": graph_counts,
            "u0_graph_snapshot_sha256": _family._snapshot_signature(zero),
            "u1_graph_snapshot_sha256": _family._snapshot_signature(one),
            "source_inventory_count": len(records),
            "source_inventory_sha256": canonical_json_hash(
                [record["indices"] for record in records]
            ),
            "affine_c0_c1_records": records,
            "affine_c0_c1_sha256": canonical_json_hash(records),
        },
        c0,
        c1,
    )


def _coefficient(series: Mapping[str, Any], power: int) -> int:
    value = series["coefficients_mod_prime"].get(f"epsilon^{power}", 0)
    if type(value) is not int:
        raise NonadjacentMHVEuclideanFiniteBenchmarkError(
            "Laurent coefficient is not a finite-field residue"
        )
    return value


def _vector_from_payload(payload: Mapping[str, Any], prime: int) -> dict[str, GFRational]:
    if (
        payload.get("basis_id") != "exact_shifted_scalar_5pt_v2"
        or payload.get("coefficient_field") != f"GF({prime})(d)"
        or payload.get("source_inventory_count") != 472
        or set(payload.get("components", {})) != set(MASTER_IDS)
    ):
        raise NonadjacentMHVEuclideanFiniteBenchmarkError(
            "symbolic reduction returned the wrong vector scope"
        )
    return {
        master: GFRational.from_payload(payload["components"][master])
        for master in MASTER_IDS
    }


def _polynomial_at(
    coefficients: Sequence[int], value: int, prime: int
) -> int:
    result = 0
    for coefficient in reversed(coefficients):
        result = (result * value + coefficient) % prime
    return result


def _multiply_by_d_minus_four(
    quotient: Sequence[int], prime: int
) -> tuple[int, ...]:
    product = [0] * (len(quotient) + 1)
    for degree, coefficient in enumerate(quotient):
        product[degree] = (product[degree] - 4 * coefficient) % prime
        product[degree + 1] = (product[degree + 1] + coefficient) % prime
    while len(product) > 1 and product[-1] == 0:
        product.pop()
    return tuple(product)


def _p5_d_minus_four_factor_witness(coefficient: GFRational) -> dict[str, Any]:
    """Prove one exact ``(d-4)`` numerator factor in ``GF(p)[d]``.

    This is deliberately a multi-prime rational-function witness, not a claim
    that the P5 coefficient has been reconstructed over Q.
    """

    prime = coefficient.prime
    numerator = coefficient.numerator
    denominator = coefficient.denominator
    numerator_at_four = _polynomial_at(numerator, 4, prime)
    denominator_at_four = _polynomial_at(denominator, 4, prime)
    if numerator == (0,) or numerator_at_four != 0 or denominator_at_four == 0:
        raise NonadjacentMHVEuclideanFiniteBenchmarkError(
            f"GF({prime}) P5 coefficient lacks a regular nonzero (d-4) witness"
        )
    quotient = [0] * (len(numerator) - 1)
    quotient[-1] = numerator[-1] % prime
    for degree in range(len(numerator) - 2, 0, -1):
        quotient[degree - 1] = (
            numerator[degree] + 4 * quotient[degree]
        ) % prime
    remainder = (numerator[0] + 4 * quotient[0]) % prime
    if remainder != 0:
        raise NonadjacentMHVEuclideanFiniteBenchmarkError(
            f"GF({prime}) synthetic division produced a nonzero remainder"
        )
    while len(quotient) > 1 and quotient[-1] == 0:
        quotient.pop()
    reconstructed_numerator = _multiply_by_d_minus_four(quotient, prime)
    identity_residual = tuple(
        (
            (reconstructed_numerator[index] if index < len(reconstructed_numerator) else 0)
            - (numerator[index] if index < len(numerator) else 0)
        )
        % prime
        for index in range(max(len(reconstructed_numerator), len(numerator)))
    )
    laurent = coefficient.laurent_at_d4_minus_2epsilon()
    if (
        any(identity_residual)
        or laurent["status"] != "NONZERO_LAURENT_SERIES"
        or int(laurent["epsilon_valuation"]) < 1
    ):
        raise NonadjacentMHVEuclideanFiniteBenchmarkError(
            f"GF({prime}) P5 exact factor/valuation cross-check failed"
        )
    witness = {
        "field": f"GF({prime})(d)",
        "coefficient_rational_function": coefficient.payload(),
        "numerator_at_d4_mod_prime": numerator_at_four,
        "denominator_at_d4_mod_prime": denominator_at_four,
        "denominator_regular_and_nonzero_at_d4": True,
        "synthetic_divisor": "d-4",
        "quotient_coefficients_low_to_high": quotient,
        "synthetic_division_remainder_mod_prime": remainder,
        "factor_identity_residual_coefficients_low_to_high": list(identity_residual),
        "factor_identity_exact": True,
        "laurent_at_d4_minus_2epsilon": laurent,
        "coefficient_reconstructed_over_Q": False,
    }
    witness["witness_sha256"] = canonical_json_hash(witness)
    return witness


def _replay_p5_factor_witness(witness: Mapping[str, Any]) -> None:
    if not isinstance(witness, Mapping):
        raise NonadjacentMHVEuclideanFiniteBenchmarkError(
            "P5 factor witness must be a mapping"
        )
    try:
        coefficient = GFRational.from_payload(
            witness["coefficient_rational_function"]
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise NonadjacentMHVEuclideanFiniteBenchmarkError(
            "P5 factor witness has an invalid rational function"
        ) from exc
    replayed = _p5_d_minus_four_factor_witness(coefficient)
    if dict(witness) != replayed:
        raise NonadjacentMHVEuclideanFiniteBenchmarkError(
            f"GF({coefficient.prime}) P5 factor witness failed exact replay"
        )


def _symbolic_reduce_prime_job(arguments: tuple[Any, ...]) -> dict[str, Any]:
    prime, c0, c1, invariants, manifest_path, sqrt2 = arguments
    for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ[name] = "1"
    v0_payload = specialize_and_reweight_symbolic_inventory(
        c0,
        invariants,
        prime,
        manifest_path=manifest_path,
        verify_raw_bundle=False,
    )
    v1_payload = specialize_and_reweight_symbolic_inventory(
        c1,
        invariants,
        prime,
        manifest_path=manifest_path,
        verify_raw_bundle=False,
    )
    v0 = _vector_from_payload(v0_payload, prime)
    v1 = _vector_from_payload(v1_payload, prime)
    scheme_vectors = {
        "FDH": {
            master: v0[master] + v1[master] * GFRational.make(prime, (2,))
            for master in MASTER_IDS
        },
        "HV": {
            master: v0[master] + v1[master] * GFRational.make(prime, (-2, 1))
            for master in MASTER_IDS
        },
    }
    normalization = pow(sqrt2, 5, prime)
    schemes: dict[str, Any] = {}
    for scheme, vector in scheme_vectors.items():
        p5 = epsilon_series(vector["P5_Dplus2"], through_power=2)
        p5_factor_witness = _p5_d_minus_four_factor_witness(
            vector["P5_Dplus2"]
        )
        if (
            p5["epsilon_valuation"] < 1
            or p5["epsilon_valuation"]
            != p5_factor_witness["laurent_at_d4_minus_2epsilon"][
                "epsilon_valuation"
            ]
        ):
            raise NonadjacentMHVEuclideanFiniteBenchmarkError(
                f"GF({prime}) {scheme} shifted pentagon contributes at epsilon0"
            )
        extracted: dict[str, Any] = {}
        expansions: dict[str, Any] = {"P5_Dplus2": p5}
        for master in BOXES:
            expansion = epsilon_series(vector[master], through_power=2)
            if expansion["epsilon_valuation"] < 0:
                raise NonadjacentMHVEuclideanFiniteBenchmarkError(
                    f"GF({prime}) {scheme} box coefficient has a pole"
                )
            expansions[master] = expansion
            extracted[master] = {
                f"b{power}": _coefficient(expansion, power) * normalization % prime
                for power in (0, 1, 2)
            }
        for master in BUBBLES:
            expansion = epsilon_series(vector[master], through_power=1)
            if expansion["epsilon_valuation"] < -1:
                raise NonadjacentMHVEuclideanFiniteBenchmarkError(
                    f"GF({prime}) {scheme} bubble coefficient has a pole below -1"
                )
            expansions[master] = expansion
            extracted[master] = {
                "u_minus1": _coefficient(expansion, -1) * normalization % prime,
                "u0": _coefficient(expansion, 0) * normalization % prime,
                "u1": _coefficient(expansion, 1) * normalization % prime,
            }
        schemes[scheme] = {
            "component_vector_sha256": canonical_json_hash(
                {master: vector[master].payload() for master in MASTER_IDS}
            ),
            "p5_epsilon_valuation": p5["epsilon_valuation"],
            "p5_d_minus_four_factor_witness": p5_factor_witness,
            "laurent_expansions": expansions,
            "normalized_extracted_coefficients": extracted,
            "normalized_extracted_coefficients_sha256": canonical_json_hash(extracted),
        }
    return {
        "prime": prime,
        "V0_component_vector_sha256": v0_payload["component_vector_sha256"],
        "V1_component_vector_sha256": v1_payload["component_vector_sha256"],
        "sqrt2_power5_mod_prime": normalization,
        "schemes": schemes,
    }


def _reduce_all_primes(
    spec: Mapping[str, Any],
    c0_by_prime: Mapping[int, dict[tuple[int, int, int, int, int], int]],
    c1_by_prime: Mapping[int, dict[tuple[int, int, int, int, int], int]],
    manifest_path: Path,
) -> dict[int, dict[str, Any]]:
    invariant_q = dict(
        zip(
            INVARIANTS,
            (_fraction(value) for value in spec["fixed_point"]["adjacent_invariants"]),
        )
    )
    primes = [
        *spec["finite_fields"]["crt_primes"],
        spec["finite_fields"]["sealed_fresh_holdout_prime"],
    ]
    jobs = []
    for prime in primes:
        point = _shared._make_point(spec, prime)
        jobs.append(
            (
                prime,
                c0_by_prime[prime],
                c1_by_prime[prime],
                {
                    name: value.numerator
                    * pow(value.denominator % prime, -1, prime)
                    % prime
                    for name, value in invariant_q.items()
                },
                str(manifest_path),
                point.square_root_two,
            )
        )
    affinity = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else (os.cpu_count() or 1)
    workers = min(spec["finite_fields"]["graph_snapshot_worker_count"], affinity, len(jobs))
    with ProcessPoolExecutor(max_workers=workers) as executor:
        results = list(executor.map(_symbolic_reduce_prime_job, jobs))
    return {record["prime"]: record for record in results}


def _component_order() -> tuple[tuple[str, str, str], ...]:
    return tuple(
        (scheme, master, f"b{power}")
        for scheme in SCHEMES
        for master in BOXES
        for power in (0, 1, 2)
    ) + tuple(
        (scheme, master, label)
        for scheme in SCHEMES
        for master in BUBBLES
        for label in ("u_minus1", "u0", "u1")
    )


def _reconstruct_coefficients(
    spec: Mapping[str, Any], reduced: Mapping[int, Mapping[str, Any]]
) -> tuple[dict[str, dict[str, dict[str, tuple[int, int]]]], dict[str, Any]]:
    fields = spec["finite_fields"]
    primes = fields["crt_primes"]
    fresh = fields["sealed_fresh_holdout_prime"]
    A = int(fields["reconstruction"]["numerator_bound"])
    B = int(fields["reconstruction"]["denominator_bound"])
    reconstructed = {
        scheme: {master: {} for master in (*BOXES, *BUBBLES)}
        for scheme in SCHEMES
    }
    records = []
    for scheme, master, label in _component_order():
        residues = [
            reduced[prime]["schemes"][scheme]["normalized_extracted_coefficients"][
                master
            ][label]
            for prime in primes
        ]
        residue, modulus = chinese_remainder(residues, primes)
        numerator, denominator = rational_reconstruct(
            residue,
            modulus,
            numerator_bound=A,
            denominator_bound=B,
        )
        predicted = rational_mod(numerator, denominator, fresh)
        direct = reduced[fresh]["schemes"][scheme]["normalized_extracted_coefficients"][
            master
        ][label]
        if predicted != direct:
            raise NonadjacentMHVEuclideanFiniteBenchmarkError(
                f"fresh-prime holdout failed at {scheme}.{master}.{label}"
            )
        reconstructed[scheme][master][label] = (numerator, denominator)
        records.append(
            {
                "component": f"{scheme}.{master}.{label}",
                "crt_residue": residue,
                "crt_modulus": modulus,
                "numerator": numerator,
                "denominator": denominator,
                "within_declared_bounds": abs(numerator) <= A and denominator <= B,
                "fresh_prime": fresh,
                "fresh_predicted_residue": predicted,
                "fresh_direct_residue": direct,
                "fresh_holdout_passed": True,
            }
        )
    return reconstructed, {
        "method": "componentwise_bounded_extended_Euclidean_after_CRT",
        "schemes": list(SCHEMES),
        "crt_primes": list(primes),
        "crt_modulus": math.prod(primes),
        "numerator_bound": A,
        "denominator_bound": B,
        "uniqueness_inequality_2AB_lt_M": 2 * A * B < math.prod(primes),
        "uniqueness_margin_M_minus_2AB": math.prod(primes) - 2 * A * B,
        "uniqueness_floor_ratio_M_over_2AB": math.prod(primes) // (2 * A * B),
        "component_count": len(records),
        "components": records,
        "fresh_prime": fresh,
        "fresh_component_holdout_count": len(records),
        "all_fresh_component_holdouts_passed": True,
    }


def _fraction_text(pair: tuple[int, int]) -> str:
    numerator, denominator = pair
    return str(numerator) if denominator == 1 else f"{numerator}/{denominator}"


def _decimal_argument(value: Fraction) -> str:
    with localcontext() as context:
        context.prec = 80
        return str(Decimal(value.numerator) / Decimal(value.denominator))


def _assemble_scalar_finite(
    spec: Mapping[str, Any],
    reconstructed: Mapping[str, Mapping[str, Mapping[str, tuple[int, int]]]],
    scheme: str,
    precision: str,
) -> dict[str, Any]:
    invariants = dict(
        zip(
            INVARIANTS,
            (_fraction(value) for value in spec["fixed_point"]["adjacent_invariants"]),
        )
    )
    contributions = []
    with localcontext() as context:
        context.prec = 95 if precision == "quadruple" else 55
        total_real = Decimal(0)
        total_imag = Decimal(0)

        def scaled(pair: tuple[int, int], value: Decimal) -> Decimal:
            return Decimal(pair[0]) * value / Decimal(pair[1])

        for master, (s_name, t_name, mass_name) in BOXES.items():
            s, t, mass = invariants[s_name], invariants[t_name], invariants[mass_name]
            result = evaluate_scalar_integral(
                "box",
                mu_R_squared="1",
                masses_squared=("0", "0", "0", "0"),
                invariants=(
                    "0",
                    "0",
                    "0",
                    _decimal_argument(mass),
                    _decimal_argument(s),
                    _decimal_argument(t),
                ),
                precision=precision,
            )
            coeffs = reconstructed[scheme][master]
            real = sum(
                (
                    scaled(coeffs[f"b{power}"], result.coefficient(-power).real)
                    for power in (0, 1, 2)
                ),
                Decimal(0),
            )
            imag = sum(
                (
                    scaled(coeffs[f"b{power}"], result.coefficient(-power).imag)
                    for power in (0, 1, 2)
                ),
                Decimal(0),
            )
            total_real += real
            total_imag += imag
            contributions.append(
                {
                    "master": master,
                    "topology": "one_mass_box",
                    "kinematics": {"s": str(s), "t": str(t), "M": str(mass)},
                    "coefficient_expansion": {
                        f"b{power}": _fraction_text(coeffs[f"b{power}"])
                        for power in (0, 1, 2)
                    },
                    "qcdloop_laurent": result.as_payload(),
                    "finite_contraction": "b0*I_0+b1*I_-1+b2*I_-2",
                    "finite_contribution": {"real": str(real), "imag": str(imag)},
                }
            )

        for master, invariant_name in BUBBLES.items():
            invariant = invariants[invariant_name]
            result = evaluate_scalar_integral(
                "bubble",
                mu_R_squared="1",
                masses_squared=("0", "0"),
                invariants=(_decimal_argument(invariant),),
                precision=precision,
            )
            log_s = (Decimal(-invariant.numerator) / Decimal(invariant.denominator)).ln()
            epsilon1 = Decimal(4) - Decimal(2) * log_s + log_s * log_s / Decimal(2)
            coeffs = reconstructed[scheme][master]
            real = (
                scaled(coeffs["u_minus1"], epsilon1)
                + scaled(coeffs["u0"], result.coefficient(0).real)
                + scaled(coeffs["u1"], result.coefficient(-1).real)
            )
            imag = (
                scaled(coeffs["u0"], result.coefficient(0).imag)
                + scaled(coeffs["u1"], result.coefficient(-1).imag)
            )
            total_real += real
            total_imag += imag
            contributions.append(
                {
                    "master": master,
                    "topology": "massless_bubble",
                    "kinematics": {"s": str(invariant)},
                    "coefficient_expansion": {
                        label: _fraction_text(coeffs[label])
                        for label in ("u_minus1", "u0", "u1")
                    },
                    "qcdloop_laurent_through_epsilon0": result.as_payload(),
                    "epsilon1_from_frozen_projection": {
                        "log_L_s": str(log_s),
                        "value": str(epsilon1),
                        "formula": "4-2*L_s+(1/2)*L_s^2",
                        "normalization_id": "qcdloop_native_rGamma_divided",
                        "pi_squared_coefficient": 0,
                    },
                    "finite_contraction": "u_minus1*I_1+u0*I_0+u1*I_-1",
                    "finite_contribution": {"real": str(real), "imag": str(imag)},
                }
            )
    if total_imag != 0:
        raise NonadjacentMHVEuclideanFiniteBenchmarkError(
            f"{scheme}/{precision} Euclidean prediction acquired an imaginary part"
        )
    return {
        "scheme": scheme,
        "precision": precision,
        "backend": "QCDLoop",
        "backend_version": "2.1.0",
        "normalization_id": "qcdloop_native_rGamma_divided",
        "mu_squared": "1",
        "analytic_continuation": "+i0",
        "sheet": "Euclidean_all_adjacent_invariants_negative",
        "bubble_epsilon1_consumed_from_frozen_projection": True,
        "master_contributions": contributions,
        "finite_prediction": {"real": str(total_real), "imag": str(total_imag)},
    }


def _input_payload(spec: Mapping[str, Any], inputs: Mapping[str, Any]) -> dict[str, Any]:
    frozen = inputs["frozen"]
    computational = inputs["computational"]
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "frozen_upstream_lineage": {
            "nonadjacent_prediction_bundle_sha256": frozen["prediction"]["bundle"][
                "content_hash"
            ],
            "nonadjacent_prediction_sha256": frozen["prediction"]["payload"][
                "content_hash"
            ],
            "nonadjacent_prediction_certificate_sha256": frozen["prediction"][
                "certificate"
            ]["content_hash"],
            "bubble_epsilon1_bundle_sha256": frozen["bubble"]["bundle"][
                "content_hash"
            ],
            "bubble_epsilon1_projection_sha256": frozen["bubble"]["payload"][
                "content_hash"
            ],
            "bubble_epsilon1_certificate_sha256": frozen["bubble"]["certificate"][
                "content_hash"
            ],
            "both_bundles_verified_before_new_point_construction": True,
        },
        "computational_upstream": computational["input_evidence"],
        "fixed_rational_point_audit": _exact_point_audit(spec),
        "frozen_bubble_formula": spec["frozen_bubble_epsilon1_projection"][
            "consumed_formula"
        ],
        "qcdloop_normalization": normalization_contract(),
        "production_import_audit": inputs["import_audit"],
        "predeclared_finite_field_schedule": {
            "crt_primes": spec["finite_fields"]["crt_primes"],
            "sealed_fresh_holdout_prime": spec["finite_fields"][
                "sealed_fresh_holdout_prime"
            ],
            "construction_u": [0, 1],
            "schemes": list(SCHEMES),
            "full_source_inventory_count": 472,
            "schedule_frozen_before_graph_evaluation": True,
        },
        "target_boundary": {
            "BDK_target_module_imported": False,
            "BDK_target_value_read": False,
            "known_answer_used_by_reconstruction": False,
            "post_freeze_local_import_required": True,
            "runtime_module_unloaded_audit": _assert_target_module_unloaded(
                spec, "input_evidence"
            ),
        },
    }


def _prediction_payload(spec: Mapping[str, Any], inputs: Mapping[str, Any]) -> dict[str, Any]:
    computational = inputs["computational"]
    snapshots = _shared._snapshot_jobs(
        spec,
        computational["assembly"],
        computational["registry"],
    )
    primes = [
        *spec["finite_fields"]["crt_primes"],
        spec["finite_fields"]["sealed_fresh_holdout_prime"],
    ]
    source_records: dict[int, dict[str, Any]] = {}
    c0_by_prime: dict[int, Any] = {}
    c1_by_prime: dict[int, Any] = {}
    for prime in primes:
        source_records[prime], c0_by_prime[prime], c1_by_prime[prime] = _source_record(
            spec, prime, snapshots
        )
    inventory_hashes = {
        record["source_inventory_sha256"] for record in source_records.values()
    }
    if len(inventory_hashes) != 1:
        raise NonadjacentMHVEuclideanFiniteBenchmarkError(
            "source inventory changed across finite fields"
        )
    reduced = _reduce_all_primes(
        spec,
        c0_by_prime,
        c1_by_prime,
        computational["symbolic_manifest_path"],
    )
    reconstructed, reconstruction = _reconstruct_coefficients(spec, reduced)
    exact_coefficients = {
        scheme: {
            master: {label: _fraction_text(pair) for label, pair in values.items()}
            for master, values in reconstructed[scheme].items()
        }
        for scheme in SCHEMES
    }
    numerical = {
        scheme: {
            "quadruple": _assemble_scalar_finite(
                spec, reconstructed, scheme, "quadruple"
            ),
            "double_holdout": _assemble_scalar_finite(
                spec, reconstructed, scheme, "double"
            ),
        }
        for scheme in SCHEMES
    }
    prime_evidence = [
        {
            "role": (
                "crt_training"
                if prime in spec["finite_fields"]["crt_primes"]
                else "sealed_fresh_holdout"
            ),
            "source_family": source_records[prime],
            "symbolic_reduction": reduced[prime],
        }
        for prime in primes
    ]
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "point_id": spec["fixed_point"]["point_id"],
        "helicity_id": "mhv_nonadjacent",
        "helicities": [-1, 1, -1, 1, 1],
        "upstream_consumption": {
            "frozen_nonadjacent_prediction_consumed": True,
            "frozen_bubble_epsilon1_projection_consumed": True,
            "bubble_epsilon1_used_in_every_FDH_HV_bubble_contraction": True,
        },
        "full_prime_evidence": prime_evidence,
        "common_472_source_inventory_sha256": next(iter(inventory_hashes)),
        "scheme_vectors": {"FDH": "V0+2*V1", "HV": "V0+(d-2)*V1"},
        "rational_reconstruction": reconstruction,
        "exact_normalized_laurent_coefficients": exact_coefficients,
        "exact_normalized_laurent_coefficients_sha256": canonical_json_hash(
            exact_coefficients
        ),
        "shifted_pentagon_scope": {
            "evidence_kind": (
                "multi_prime_exact_GF(p)(d)_coefficient_factor_witness"
            ),
            "training_prime_count": len(spec["finite_fields"]["crt_primes"]),
            "sealed_fresh_holdout_prime_count": 1,
            "minimum_multi_prime_epsilon_valuation_by_scheme": {
                scheme: min(
                    record["schemes"][scheme]["p5_epsilon_valuation"]
                    for record in reduced.values()
                )
                for scheme in SCHEMES
            },
            "required_minimum_epsilon_valuation": 1,
            "every_prime_has_exact_d_minus_4_numerator_factor_and_regular_denominator": True,
            "factor_witness_manifest_sha256": canonical_json_hash(
                [
                    {
                        "prime": prime,
                        "scheme": scheme,
                        "witness_sha256": reduced[prime]["schemes"][scheme][
                            "p5_d_minus_four_factor_witness"
                        ]["witness_sha256"],
                    }
                    for prime in primes
                    for scheme in SCHEMES
                ]
            ),
            "coefficient_reconstructed_over_Q": False,
            "six_dimensional_integral_holomorphic_at_epsilon_zero_from_frozen_theorem": True,
            "finite_contribution_zero_at_this_point_for_FDH_and_HV": True,
            "unconditional_function_level_omission_authorized": False,
        },
        "normalization_bridge": {
            **spec["reduction"]["normalization_bridge"],
            "sqrt2_exponent": 5,
            "applied_before_CRT": True,
        },
        "numerical_scalar_contractions": numerical,
        "pre_target_freeze": {
            "target_module_imported": False,
            "target_value_read": False,
            "all_60_coefficients_frozen_here": True,
            "FDH_and_HV_quadruple_predictions_frozen_here": True,
            "FDH_and_HV_double_predictions_frozen_here": True,
        },
        "observable_boundary": {
            "integrated_graph_set": "31_regular_LSZ_amputated_graphs",
            "formal_external_bubble_records_not_integrated": 25,
            "external_field_equivalence_complete": False,
            "unregulated_56_graph_integration_equivalence_claimed": False,
        },
        "claim_boundary": spec["claim_boundary"],
    }


def build_pre_target_artifacts(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> dict[str, dict[str, Any]]:
    spec = load_stage_spec(spec_path)
    _assert_target_module_unloaded(spec, "before_pre_target_build")
    spec_hash = stage_spec_hash(spec)
    inputs = _strict_inputs(spec)
    stage = make_artifact(
        artifact_type=STAGE_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload={"stage_spec": spec},
        upstream_hashes=[],
    )
    evidence = make_artifact(
        artifact_type=EVIDENCE_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload=_input_payload(spec, inputs),
        upstream_hashes=[stage["content_hash"]],
    )
    prediction_payload = _prediction_payload(spec, inputs)
    prediction_payload["pre_target_freeze"]["runtime_module_unloaded_audit"] = (
        _assert_target_module_unloaded(spec, "after_scientific_prediction_build")
    )
    prediction = make_artifact(
        artifact_type=PREDICTION_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload=prediction_payload,
        upstream_hashes=[evidence["content_hash"]],
    )
    return {STAGE_PATH: stage, EVIDENCE_PATH: evidence, PREDICTION_PATH: prediction}


def build_pre_target_bundle(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """Build the target-unread DAG whose sole root is the frozen prediction."""

    artifacts = build_pre_target_artifacts(spec_path)
    prediction = artifacts[PREDICTION_PATH]
    manifest = make_bundle_manifest(
        artifacts,
        spec_hash=prediction["spec_hash"],
        root_hashes=[prediction["content_hash"]],
        metadata={
            "stage_id": "5pt-nonadjacent-mhv-euclidean-finite-benchmark-v2",
            "phase": "pre_target_prediction_frozen",
            "target_module_imported": False,
        },
    )
    return artifacts, manifest


def write_pre_target_bundle(
    manifest_path: str | Path = DEFAULT_PRE_TARGET_MANIFEST_PATH,
    *,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> Path:
    artifacts, manifest = build_pre_target_bundle(spec_path)
    root = Path(artifact_root)
    for logical_path, artifact in artifacts.items():
        write_artifact(root / logical_path, artifact)
    written = write_artifact(manifest_path, manifest)
    # The on-disk DAG, not merely an in-memory payload, is the target boundary.
    verify_pre_target_bundle(
        written,
        artifact_root=root,
        spec_path=spec_path,
    )
    return written


def _semantic_verify_pre_target_prediction(
    spec: Mapping[str, Any], prediction: Mapping[str, Any]
) -> None:
    payload = prediction["payload"]
    evidence = payload.get("full_prime_evidence")
    expected_primes = [
        *spec["finite_fields"]["crt_primes"],
        spec["finite_fields"]["sealed_fresh_holdout_prime"],
    ]
    if not isinstance(evidence, list) or [row.get("source_family", {}).get("prime") for row in evidence] != expected_primes:
        raise NonadjacentMHVEuclideanFiniteBenchmarkError(
            "P5 multi-prime evidence schedule changed"
        )
    witness_manifest = []
    minima = {scheme: None for scheme in SCHEMES}
    for row in evidence:
        prime = row["source_family"]["prime"]
        reduction = row.get("symbolic_reduction", {})
        if reduction.get("prime") != prime:
            raise NonadjacentMHVEuclideanFiniteBenchmarkError(
                "P5 source/reduction prime mismatch"
            )
        for scheme in SCHEMES:
            scheme_record = reduction.get("schemes", {}).get(scheme, {})
            witness = scheme_record.get("p5_d_minus_four_factor_witness")
            _replay_p5_factor_witness(witness)
            valuation = witness["laurent_at_d4_minus_2epsilon"][
                "epsilon_valuation"
            ]
            if valuation != scheme_record.get("p5_epsilon_valuation") or valuation < 1:
                raise NonadjacentMHVEuclideanFiniteBenchmarkError(
                    "P5 valuation/factor witness mismatch"
                )
            minima[scheme] = (
                valuation
                if minima[scheme] is None
                else min(int(minima[scheme]), valuation)
            )
            witness_manifest.append(
                {
                    "prime": prime,
                    "scheme": scheme,
                    "witness_sha256": witness["witness_sha256"],
                }
            )
    scope = payload.get("shifted_pentagon_scope", {})
    if scope != {
        "evidence_kind": "multi_prime_exact_GF(p)(d)_coefficient_factor_witness",
        "training_prime_count": len(spec["finite_fields"]["crt_primes"]),
        "sealed_fresh_holdout_prime_count": 1,
        "minimum_multi_prime_epsilon_valuation_by_scheme": minima,
        "required_minimum_epsilon_valuation": 1,
        "every_prime_has_exact_d_minus_4_numerator_factor_and_regular_denominator": True,
        "factor_witness_manifest_sha256": canonical_json_hash(witness_manifest),
        "coefficient_reconstructed_over_Q": False,
        "six_dimensional_integral_holomorphic_at_epsilon_zero_from_frozen_theorem": True,
        "finite_contribution_zero_at_this_point_for_FDH_and_HV": True,
        "unconditional_function_level_omission_authorized": False,
    }:
        raise NonadjacentMHVEuclideanFiniteBenchmarkError(
            "P5 multi-prime scope or witness manifest changed"
        )


def _verify_pre_target_bundle(
    manifest_path: str | Path = DEFAULT_PRE_TARGET_MANIFEST_PATH,
    *,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    live_rebuild: bool,
) -> dict[str, Any]:
    """Shared implementation for public deep and private structural checks."""

    spec = load_stage_spec(spec_path)
    _assert_target_module_unloaded(spec, "before_pre_target_verification")
    spec_hash = stage_spec_hash(spec)
    manifest_path = Path(manifest_path)
    graph = verify_bundle_manifest(manifest_path, bundle_root=Path(artifact_root))
    manifest = read_artifact(manifest_path)
    if manifest["spec_hash"] != spec_hash:
        raise NonadjacentMHVEuclideanFiniteBenchmarkError(
            "pre-target manifest spec hash mismatch"
        )
    root = Path(artifact_root)
    stage = read_artifact(root / STAGE_PATH)
    evidence = read_artifact(root / EVIDENCE_PATH)
    prediction = read_artifact(root / PREDICTION_PATH)
    for artifact in (stage, evidence, prediction):
        verify_artifact(artifact)
        if artifact["spec_hash"] != spec_hash:
            raise NonadjacentMHVEuclideanFiniteBenchmarkError(
                "pre-target artifact spec hash mismatch"
            )
    if graph.root_hashes != (prediction["content_hash"],):
        raise NonadjacentMHVEuclideanFiniteBenchmarkError(
            "pre-target prediction is not the unique DAG root"
        )
    freeze = prediction["payload"].get("pre_target_freeze")
    if freeze != {
        "target_module_imported": False,
        "target_value_read": False,
        "all_60_coefficients_frozen_here": True,
        "FDH_and_HV_quadruple_predictions_frozen_here": True,
        "FDH_and_HV_double_predictions_frozen_here": True,
        "runtime_module_unloaded_audit": {
            "phase": "after_scientific_prediction_build",
            "target_module": spec["post_freeze_target"]["local_import_module"],
            "present_in_sys_modules": False,
            "passed": True,
        },
    }:
        raise NonadjacentMHVEuclideanFiniteBenchmarkError(
            "pre-target freeze payload changed"
        )
    _semantic_verify_pre_target_prediction(spec, prediction)
    if live_rebuild:
        rebuilt_artifacts, rebuilt_manifest = build_pre_target_bundle(spec_path)
        if rebuilt_manifest != manifest:
            raise NonadjacentMHVEuclideanFiniteBenchmarkError(
                "strict pre-target regeneration changed the manifest"
            )
        for logical_path, rebuilt in rebuilt_artifacts.items():
            if read_artifact(root / logical_path) != rebuilt:
                raise NonadjacentMHVEuclideanFiniteBenchmarkError(
                    f"strict pre-target regeneration changed {logical_path}"
                )
        _assert_target_module_unloaded(spec, "after_live_pre_target_rebuild")
    return {
        "spec_hash": spec_hash,
        "manifest_hash": manifest["content_hash"],
        "prediction_hash": prediction["content_hash"],
        "artifact_count": graph.artifact_count,
        "target_module_imported": False,
        "target_value_read": False,
        "target_module_present_in_sys_modules": False,
        "status": "PRE_TARGET_FDH_HV_PREDICTION_FROZEN_ON_DISK",
        "live_scientific_payload_rebuild_passed": live_rebuild,
    }


def verify_pre_target_bundle(
    manifest_path: str | Path = DEFAULT_PRE_TARGET_MANIFEST_PATH,
    *,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    strict_regeneration: bool = True,
) -> dict[str, Any]:
    """Deep-verify the prediction by rebuilding its scientific payload live.

    A structural-only public mode is intentionally unavailable.  The retained
    argument is compatibility syntax and must remain ``True``.
    """

    if strict_regeneration is not True:
        raise NonadjacentMHVEuclideanFiniteBenchmarkError(
            "public pre-target verification cannot disable live regeneration"
        )
    return _verify_pre_target_bundle(
        manifest_path,
        artifact_root=artifact_root,
        spec_path=spec_path,
        live_rebuild=True,
    )


def _load_frozen_pre_target_artifacts(
    *,
    manifest_path: str | Path,
    artifact_root: str | Path,
    spec_path: str | Path,
) -> dict[str, dict[str, Any]]:
    _verify_pre_target_bundle(
        manifest_path,
        artifact_root=artifact_root,
        spec_path=spec_path,
        live_rebuild=False,
    )
    root = Path(artifact_root)
    return {
        STAGE_PATH: read_artifact(root / STAGE_PATH),
        EVIDENCE_PATH: read_artifact(root / EVIDENCE_PATH),
        PREDICTION_PATH: read_artifact(root / PREDICTION_PATH),
    }


def _target_point_payload(spec: Mapping[str, Any]) -> dict[str, Any]:
    point = spec["fixed_point"]
    return {
        "point_id": point["point_id"],
        "helicities": point["helicities"],
        "lambdas": point["lambdas"],
        "tilde_lambdas": point["tilde_lambdas"],
        "adjacent_invariants": point["adjacent_invariants"],
    }


def _comparison(
    spec: Mapping[str, Any],
    prediction: Mapping[str, Any],
    target_values: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    thresholds = spec["post_freeze_target"]
    decimal_precision = thresholds["comparison_decimal_context_precision"]
    with localcontext() as context:
        context.prec = decimal_precision
        quad_abs_limit = Decimal(thresholds["required_quad_absolute_error_at_most"])
        quad_rel_limit = Decimal(thresholds["required_quad_relative_error_at_most"])
        double_rel_limit = Decimal(thresholds["required_double_relative_error_at_most"])
        comparisons = {}
        for scheme in SCHEMES:
            target = Decimal(target_values[scheme]["finite_target"]["real"])
            numerical = prediction["payload"]["numerical_scalar_contractions"][scheme]
            quad_record = numerical["quadruple"]["finite_prediction"]
            double_record = numerical["double_holdout"]["finite_prediction"]
            quad = Decimal(quad_record["real"])
            double = Decimal(double_record["real"])
            quad_abs = abs(quad - target)
            quad_rel = quad_abs / abs(target)
            double_abs = abs(double - target)
            double_rel = double_abs / abs(target)
            quad_imag = abs(Decimal(quad_record["imag"]))
            double_imag = abs(Decimal(double_record["imag"]))
            passed = (
                quad_abs <= quad_abs_limit
                and quad_rel <= quad_rel_limit
                and double_rel <= double_rel_limit
                and quad_imag == 0
                and double_imag == 0
            )
            comparisons[scheme] = {
                "target_real": str(target),
                "quadruple_prediction_real": str(quad),
                "quadruple_absolute_error": str(quad_abs),
                "quadruple_relative_error": str(quad_rel),
                "quadruple_imaginary_absolute_error": str(quad_imag),
                "quadruple_absolute_error_limit": str(quad_abs_limit),
                "quadruple_relative_error_limit": str(quad_rel_limit),
                "double_prediction_real": str(double),
                "double_absolute_error": str(double_abs),
                "double_relative_error": str(double_rel),
                "double_imaginary_absolute_error": str(double_imag),
                "double_relative_error_limit": str(double_rel_limit),
                "quadruple_passed": (
                    quad_abs <= quad_abs_limit
                    and quad_rel <= quad_rel_limit
                    and quad_imag == 0
                ),
                "double_independent_holdout_passed": (
                    double_rel <= double_rel_limit and double_imag == 0
                ),
                "passed": passed,
            }
            if not passed:
                raise NonadjacentMHVEuclideanFiniteBenchmarkError(
                    f"{scheme} BDK finite comparison failed: "
                    f"prediction={quad}, target={target}"
                )
        fdh_target = Decimal(target_values["FDH"]["finite_target"]["real"])
        hv_target = Decimal(target_values["HV"]["finite_target"]["real"])
        tree = _fraction(
            target_values["FDH"]["transcription"]["tree_stripped_exact"]
        )
        expected_shift = (
            -Decimal(tree.numerator) / Decimal(tree.denominator) / Decimal(3)
        )
        actual_shift = hv_target - fdh_target
        shift_residual = actual_shift - expected_shift
        if abs(shift_residual) > Decimal("1e-100"):
            raise NonadjacentMHVEuclideanFiniteBenchmarkError(
                "BDK FDH-to-HV bridge changed"
            )
    return {
        "schemes": comparisons,
        "FDH_to_HV_bridge": {
            "rule": "HV_minus_FDH=-tree/3",
            "tree_stripped_exact": str(tree),
            "expected_shift": str(expected_shift),
            "target_shift": str(actual_shift),
            "residual": str(shift_residual),
            "decimal_context_precision": decimal_precision,
            "target_decimal_dps": thresholds["target_decimal_dps"],
            "residual_absolute_limit": "1e-100",
            "passed": True,
        },
        "all_comparisons_passed": True,
    }


def build_bundle_artifacts(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    *,
    pre_target_manifest_path: str | Path = DEFAULT_PRE_TARGET_MANIFEST_PATH,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
) -> dict[str, dict[str, Any]]:
    # This public post-freeze producer refuses to read the target until the
    # on-disk pre-target prediction has passed a live scientific rebuild.
    verify_pre_target_bundle(
        pre_target_manifest_path,
        artifact_root=artifact_root,
        spec_path=spec_path,
    )
    artifacts = _load_frozen_pre_target_artifacts(
        manifest_path=pre_target_manifest_path,
        artifact_root=artifact_root,
        spec_path=spec_path,
    )
    stage = artifacts[STAGE_PATH]
    prediction = artifacts[PREDICTION_PATH]
    spec = stage["payload"]["stage_spec"]

    # Deliberately local and post-freeze.  The prediction artifact above is
    # content-addressed before the BDK module name is imported.
    module_name = spec["post_freeze_target"]["local_import_module"]
    module_path = (ROOT / "src" / Path(*module_name.split("."))).with_suffix(".py")
    module_hash = _sha256_file(module_path)
    if module_hash != spec["post_freeze_target"]["target_module_source_sha256"]:
        raise NonadjacentMHVEuclideanFiniteBenchmarkError(
            "isolated BDK target source pin is stale"
        )
    target_module = importlib.import_module(module_name)
    target_point = _target_point_payload(spec)
    target_values = {
        scheme: target_module.evaluate_bdk_nonadjacent_mhv_target(
            target_point,
            mu_squared=1,
            delta_R=spec["post_freeze_target"]["schemes"][scheme]["delta_R"],
            dps=spec["post_freeze_target"]["target_decimal_dps"],
        )
        for scheme in SCHEMES
    }
    comparison = _comparison(spec, prediction, target_values)
    target_snapshot = make_artifact(
        artifact_type=TARGET_ARTIFACT_TYPE,
        spec_hash=stage["spec_hash"],
        payload={
            "schema_version": 1,
            "prediction_content_sha256_frozen_before_import": prediction[
                "content_hash"
            ],
            "target_module": module_name,
            "target_module_source_sha256": module_hash,
            "primary_source_identity": spec["post_freeze_target"]["source_hashes"],
            "read_order_contract_satisfied": True,
            "target_evaluation_decimal_dps": spec["post_freeze_target"][
                "target_decimal_dps"
            ],
            "comparison_decimal_context_precision": spec["post_freeze_target"][
                "comparison_decimal_context_precision"
            ],
            "BDK_targets": target_values,
            "comparison": comparison,
        },
        upstream_hashes=[prediction["content_hash"]],
    )
    certificate = make_artifact(
        artifact_type=CERTIFICATE_ARTIFACT_TYPE,
        spec_hash=stage["spec_hash"],
        payload={
            "schema_version": 1,
            "stage_id": spec["stage_id"],
            "status": STATUS,
            "prediction_content_sha256": prediction["content_hash"],
            "target_snapshot_content_sha256": target_snapshot["content_hash"],
            "reconstructed_component_count": prediction["payload"][
                "rational_reconstruction"
            ]["component_count"],
            "fresh_prime_component_holdout_count": prediction["payload"][
                "rational_reconstruction"
            ]["fresh_component_holdout_count"],
            "CRT_uniqueness_certificate": {
                key: prediction["payload"]["rational_reconstruction"][key]
                for key in (
                    "crt_modulus",
                    "numerator_bound",
                    "denominator_bound",
                    "uniqueness_inequality_2AB_lt_M",
                    "uniqueness_margin_M_minus_2AB",
                    "uniqueness_floor_ratio_M_over_2AB",
                )
            },
            "frozen_upstreams_consumed": {
                "nonadjacent_prediction": True,
                "bubble_epsilon1_projection": True,
            },
            "finite_benchmark": comparison,
            "default_verification_contract": {
                "pre_target": "live_scientific_payload_rebuild",
                "full": (
                    "live_pinned_BDK_target_comparison_error_and_scheme_shift_recompute"
                ),
                "structural_only_mode_available": False,
            },
            "branch_normalization_and_scheme": {
                "analytic_continuation": "+i0",
                "sheet": "Euclidean_all_adjacent_invariants_negative",
                "qcdloop_normalization_id": "qcdloop_native_rGamma_divided",
                "global_i_stripped": True,
                "c_Gamma_stripped": True,
                "sqrt2_power5_bridge_applied": True,
                "FDH_delta_R": 0,
                "HV_delta_R": 1,
            },
            "observable_boundary": prediction["payload"]["observable_boundary"],
            "claim_boundary": spec["claim_boundary"],
        },
        upstream_hashes=[target_snapshot["content_hash"]],
    )
    artifacts[TARGET_PATH] = target_snapshot
    artifacts[CERTIFICATE_PATH] = certificate
    return artifacts


def build_bundle(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    *,
    pre_target_manifest_path: str | Path = DEFAULT_PRE_TARGET_MANIFEST_PATH,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    artifacts = build_bundle_artifacts(
        spec_path,
        pre_target_manifest_path=pre_target_manifest_path,
        artifact_root=artifact_root,
    )
    certificate = artifacts[CERTIFICATE_PATH]
    manifest = make_bundle_manifest(
        artifacts,
        spec_hash=certificate["spec_hash"],
        root_hashes=[certificate["content_hash"]],
        metadata={"stage_id": "5pt-nonadjacent-mhv-euclidean-finite-benchmark-v2"},
    )
    return artifacts, manifest


def write_bundle(
    manifest_path: str | Path = DEFAULT_MANIFEST_PATH,
    *,
    pre_target_manifest_path: str | Path = DEFAULT_PRE_TARGET_MANIFEST_PATH,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    rebuild_pre_target: bool = False,
) -> Path:
    if rebuild_pre_target:
        write_pre_target_bundle(
            pre_target_manifest_path,
            artifact_root=artifact_root,
            spec_path=spec_path,
        )
    artifacts, manifest = build_bundle(
        spec_path,
        pre_target_manifest_path=pre_target_manifest_path,
        artifact_root=artifact_root,
    )
    root = Path(artifact_root)
    for logical_path, artifact in artifacts.items():
        write_artifact(root / logical_path, artifact)
    return write_artifact(manifest_path, manifest)


def _semantic_verify(
    spec: Mapping[str, Any],
    prediction: Mapping[str, Any],
    target: Mapping[str, Any],
    certificate: Mapping[str, Any],
) -> None:
    _semantic_verify_pre_target_prediction(spec, prediction)
    if prediction["payload"]["pre_target_freeze"] != {
        "target_module_imported": False,
        "target_value_read": False,
        "all_60_coefficients_frozen_here": True,
        "FDH_and_HV_quadruple_predictions_frozen_here": True,
        "FDH_and_HV_double_predictions_frozen_here": True,
        "runtime_module_unloaded_audit": {
            "phase": "after_scientific_prediction_build",
            "target_module": spec["post_freeze_target"]["local_import_module"],
            "present_in_sys_modules": False,
            "passed": True,
        },
    }:
        raise NonadjacentMHVEuclideanFiniteBenchmarkError("pre-target freeze changed")
    if target["payload"]["prediction_content_sha256_frozen_before_import"] != prediction[
        "content_hash"
    ]:
        raise NonadjacentMHVEuclideanFiniteBenchmarkError("target read order is invalid")
    comparison = target["payload"]["comparison"]
    if comparison.get("all_comparisons_passed") is not True or any(
        comparison["schemes"][scheme].get("passed") is not True for scheme in SCHEMES
    ):
        raise NonadjacentMHVEuclideanFiniteBenchmarkError("finite comparison failed")
    if certificate["payload"].get("status") != STATUS:
        raise NonadjacentMHVEuclideanFiniteBenchmarkError("certificate status changed")
    if certificate["payload"]["claim_boundary"] != spec["claim_boundary"]:
        raise NonadjacentMHVEuclideanFiniteBenchmarkError("certificate claims changed")
    boundary = certificate["payload"]["observable_boundary"]
    if boundary.get("external_field_equivalence_complete") is not False or boundary.get(
        "unregulated_56_graph_integration_equivalence_claimed"
    ) is not False:
        raise NonadjacentMHVEuclideanFiniteBenchmarkError(
            "external-field boundary was promoted"
        )


def verify_bundle(
    manifest_path: str | Path = DEFAULT_MANIFEST_PATH,
    *,
    pre_target_manifest_path: str | Path = DEFAULT_PRE_TARGET_MANIFEST_PATH,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    strict_regeneration: bool = True,
) -> NonadjacentMHVEuclideanFiniteBenchmarkVerification:
    if strict_regeneration is not True:
        raise NonadjacentMHVEuclideanFiniteBenchmarkError(
            "public full verification cannot disable live target recomputation"
        )
    spec = load_stage_spec(spec_path)
    spec_hash = stage_spec_hash(spec)
    manifest_path = Path(manifest_path)
    graph = verify_bundle_manifest(manifest_path, bundle_root=Path(artifact_root))
    manifest = read_artifact(manifest_path)
    if manifest["spec_hash"] != spec_hash:
        raise NonadjacentMHVEuclideanFiniteBenchmarkError("manifest spec hash mismatch")
    root = Path(artifact_root)
    evidence = read_artifact(root / EVIDENCE_PATH)
    prediction = read_artifact(root / PREDICTION_PATH)
    target = read_artifact(root / TARGET_PATH)
    certificate = read_artifact(root / CERTIFICATE_PATH)
    for artifact in (evidence, prediction, target, certificate):
        verify_artifact(artifact)
        if artifact["spec_hash"] != spec_hash:
            raise NonadjacentMHVEuclideanFiniteBenchmarkError("artifact spec hash mismatch")
    if certificate["content_hash"] not in graph.root_hashes:
        raise NonadjacentMHVEuclideanFiniteBenchmarkError("certificate is not a DAG root")
    _semantic_verify(spec, prediction, target, certificate)
    # Default verification recomputes both pinned BDK targets, every numerical
    # error, and the FDH/HV scheme shift through build_bundle_artifacts.
    rebuilt_artifacts, rebuilt_manifest = build_bundle(
        spec_path,
        pre_target_manifest_path=pre_target_manifest_path,
        artifact_root=artifact_root,
    )
    if rebuilt_manifest != manifest:
        raise NonadjacentMHVEuclideanFiniteBenchmarkError(
            "live full regeneration changed the manifest"
        )
    for logical_path, rebuilt in rebuilt_artifacts.items():
        if read_artifact(root / logical_path) != rebuilt:
            raise NonadjacentMHVEuclideanFiniteBenchmarkError(
                f"live full regeneration changed {logical_path}"
            )
    payload = certificate["payload"]
    return NonadjacentMHVEuclideanFiniteBenchmarkVerification(
        spec_hash=spec_hash,
        manifest_hash=manifest["content_hash"],
        evidence_hash=evidence["content_hash"],
        prediction_hash=prediction["content_hash"],
        target_hash=target["content_hash"],
        certificate_hash=certificate["content_hash"],
        reconstructed_component_count=payload["reconstructed_component_count"],
        fresh_holdout_count=payload["fresh_prime_component_holdout_count"],
        status=payload["status"],
        fdh_verified=payload["finite_benchmark"]["schemes"]["FDH"]["passed"],
        hv_verified=payload["finite_benchmark"]["schemes"]["HV"]["passed"],
        external_field_equivalence_complete=payload["observable_boundary"][
            "external_field_equivalence_complete"
        ],
    )


def _spawned_full_verifier(
    sender: Any,
    manifest_path: str,
    pre_target_manifest_path: str,
    artifact_root: str,
    spec_path: str,
) -> None:
    """Run the post-write verifier in an interpreter with no target import.

    The producer necessarily imports the isolated BDK module after freezing
    the prediction.  Re-entering the target-unread pre-target verifier in that
    same interpreter would correctly fail its ``sys.modules`` audit.  A
    ``spawn`` child starts with a clean module table, replays the pre-target
    science first, and only then imports and recomputes the target.
    """

    try:
        verification = verify_bundle(
            manifest_path,
            pre_target_manifest_path=pre_target_manifest_path,
            artifact_root=artifact_root,
            spec_path=spec_path,
        )
        sender.send(
            {
                "ok": True,
                "verification": verification.__dict__,
                "pre_target_manifest_path": pre_target_manifest_path,
            }
        )
    except BaseException as exc:  # pragma: no cover - exercised by CLI failures
        sender.send(
            {
                "ok": False,
                "error_type": type(exc).__name__,
                "error": str(exc),
                "traceback": traceback.format_exc(),
            }
        )
    finally:
        sender.close()


def _verify_written_bundle_in_fresh_interpreter(
    manifest_path: str | Path,
    *,
    pre_target_manifest_path: str | Path,
    artifact_root: str | Path,
    spec_path: str | Path,
) -> dict[str, Any]:
    """Dependency-close a newly written target bundle in a spawn child."""

    context = multiprocessing.get_context("spawn")
    receiver, sender = context.Pipe(duplex=False)
    process = context.Process(
        target=_spawned_full_verifier,
        args=(
            sender,
            str(manifest_path),
            str(pre_target_manifest_path),
            str(artifact_root),
            str(spec_path),
        ),
    )
    process.start()
    sender.close()
    try:
        result = receiver.recv()
    except EOFError as exc:  # pragma: no cover - abnormal child termination
        process.join()
        raise NonadjacentMHVEuclideanFiniteBenchmarkError(
            "fresh full-verifier process exited without a result"
        ) from exc
    finally:
        receiver.close()
    process.join()
    if process.exitcode != 0 or result.get("ok") is not True:
        raise NonadjacentMHVEuclideanFiniteBenchmarkError(
            "fresh full-verifier process failed: "
            f"exit={process.exitcode}, type={result.get('error_type')}, "
            f"error={result.get('error')}\n{result.get('traceback', '')}"
        )
    verification = result.get("verification")
    if not isinstance(verification, dict):
        raise NonadjacentMHVEuclideanFiniteBenchmarkError(
            "fresh full-verifier returned a malformed result"
        )
    return verification


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", default=str(DEFAULT_SPEC_PATH))
    parser.add_argument("--manifest", default=str(DEFAULT_MANIFEST_PATH))
    parser.add_argument(
        "--pre-target-manifest", default=str(DEFAULT_PRE_TARGET_MANIFEST_PATH)
    )
    parser.add_argument("--artifact-root", default=str(DEFAULT_ARTIFACT_ROOT))
    parser.add_argument("--verify-only", action="store_true")
    parser.add_argument("--pre-target-only", action="store_true")
    parser.add_argument("--rebuild-pre-target", action="store_true")
    # Compatibility flag: deep verification is now always the default.
    parser.add_argument("--strict-regeneration", action="store_true")
    arguments = parser.parse_args(argv)
    if arguments.pre_target_only:
        if arguments.verify_only:
            verification = verify_pre_target_bundle(
                arguments.pre_target_manifest,
                artifact_root=arguments.artifact_root,
                spec_path=arguments.spec,
            )
        else:
            write_pre_target_bundle(
                arguments.pre_target_manifest,
                artifact_root=arguments.artifact_root,
                spec_path=arguments.spec,
            )
            # write_pre_target_bundle already completed the mandatory live
            # rebuild; use a private structural reread only to format output.
            verification = _verify_pre_target_bundle(
                arguments.pre_target_manifest,
                artifact_root=arguments.artifact_root,
                spec_path=arguments.spec,
                live_rebuild=False,
            )
            verification["live_scientific_payload_rebuild_passed"] = True
        print(json.dumps(verification, sort_keys=True))
        return 0
    if not arguments.verify_only:
        write_bundle(
            arguments.manifest,
            pre_target_manifest_path=arguments.pre_target_manifest,
            artifact_root=arguments.artifact_root,
            spec_path=arguments.spec,
            rebuild_pre_target=arguments.rebuild_pre_target,
        )
        verification_payload = _verify_written_bundle_in_fresh_interpreter(
            arguments.manifest,
            pre_target_manifest_path=arguments.pre_target_manifest,
            artifact_root=arguments.artifact_root,
            spec_path=arguments.spec,
        )
        print(json.dumps(verification_payload, sort_keys=True))
        return 0
    verification = verify_bundle(
        arguments.manifest,
        pre_target_manifest_path=arguments.pre_target_manifest,
        artifact_root=arguments.artifact_root,
        spec_path=arguments.spec,
    )
    print(json.dumps(verification.__dict__, sort_keys=True))
    return 0


__all__ = [
    "CERTIFICATE_PATH",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_MANIFEST_PATH",
    "DEFAULT_PRE_TARGET_MANIFEST_PATH",
    "DEFAULT_SPEC_PATH",
    "EVIDENCE_PATH",
    "NonadjacentMHVEuclideanFiniteBenchmarkError",
    "NonadjacentMHVEuclideanFiniteBenchmarkVerification",
    "PREDICTION_PATH",
    "STAGE_PATH",
    "STATUS",
    "TARGET_PATH",
    "build_bundle",
    "build_bundle_artifacts",
    "build_pre_target_artifacts",
    "build_pre_target_bundle",
    "load_stage_spec",
    "main",
    "stage_spec_hash",
    "validate_stage_spec",
    "verify_bundle",
    "verify_pre_target_bundle",
    "write_bundle",
    "write_pre_target_bundle",
]


if __name__ == "__main__":
    raise SystemExit(main())
