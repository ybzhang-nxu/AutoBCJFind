"""Target-unread P5 complex-path holomorphy composition for frozen H3/H4.

This layer derives the massless one-loop pentagon Symanzik polynomial, its
complete ten-vertex/153-nonempty-face specialized principal-A certificate,
and independent Cayley/chord-Gram cross-checks in process.  It then
reconstructs five new complex-base paths and the five registered physical +i0 paths and proves,
factor by factor, that their exact real and imaginary path polynomials have
unit gcd and nonzero endpoints.  Two parity records reuse the corresponding
scalar paths after an exact invariant/sheet audit.

The path result is composed with the registered Euclidean P5 holomorphy germ,
the sector endpoint margins, a live replay of all 24 FDH/HV P5 coefficient
valuations, and epsilon-regular normalization factors.  The only authorized
conclusion is that each coefficient-times-P5 product has zero coefficients
through epsilon^0 at the frozen endpoints reached along those paths.  The P5 integral itself is not set to
zero, no exact-in-epsilon statement is made, and no target or amplitude is
read or assembled.
"""
from __future__ import annotations

import ast
from fractions import Fraction
from hashlib import sha256
import itertools
import json
from pathlib import Path
import resource
import sys
from time import perf_counter, process_time
from typing import Any, Mapping, Sequence

import sympy as sp
import yaml

from .artifact_dag import canonical_json_bytes, canonical_json_hash, read_artifact
from . import phase3_h3_h4_affine_u_hv_source_mi_stream as affine
from . import phase3_h3_h4_frozen_profile_adapter_522_reader as reader


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = (
    ROOT / "specs/phase3_h3_h4_p5_complex_path_holomorphy_composition_5pt.yaml"
)
STAGE_ID = "5pt-phase3-h3-h4-p5-complex-path-holomorphy-composition-v1"
DRAFT_STATUS = "DRAFT_P5_COMPLEX_PATH_HOLOMORPHY_COMPOSITION_UNREGISTERED"
REGISTERED_STATUS = (
    "PHASE3_H3_H4_P5_COMPLEX_PATH_HOLOMORPHY_COMPOSITION_NO_STORE_REGISTERED"
)
PROOF_STATUS = "PHASE3_H3_H4_P5_COMPLEX_PATH_EPSILON0_PRODUCT_ZERO_VERIFIED"
COMPLETENESS_BLOCKER_STATUS = "P5_LANDAU_FACTOR_COMPLETENESS_BLOCKER"
PATH_BLOCKER_STATUS = "P5_COMPLEX_PATH_FACTOR_ZERO_BLOCKER"

INVARIANT_NAMES = ("s12", "s23", "s34", "s45", "s51")
S12, S23, S34, S45, S51 = sp.symbols("s12 s23 s34 s45 s51")
INVARIANT_SYMBOLS = (S12, S23, S34, S45, S51)
X = sp.Symbol("x", real=True)
ALPHAS = sp.symbols("alpha1:6")
COMPLEX_EUCLIDEAN_ORIGIN = (-101, -103, -107, -109, -113)
COMPLEX_IMAGINARY_LIFT = (2, 3, 5, 7, 11)
SELECTION_SPEC_HASH = (
    "928f1434467f26a7085952588b162cf5aebb0090ca18c9e4700d425f4b82f1f6"
)
SELECTION_CONTENT_HASH = (
    "846271db7ba711ebb7d4c78c3d426cd1853834a8a69c5a006149a88d4e54d9fa"
)
PHYSICAL_SPEC_HASH = (
    "4618d1963742377d0c628ee4ba4ce7951896a03a586fc720403e56996dd6cceb"
)
PHYSICAL_CERTIFICATE_HASH = (
    "f57b6bb78cb70ea382ffdb8c4ba777be2c10d8a061c980fa46ff56af227e9465"
)
PHYSICAL_CLEAN_HASH = (
    "3a88b053aae27a0d3b2fe358275619ce0d337cc617a36d633925750b658db65c"
)
PHYSICAL_POINT_HASHES = (
    "0050ce9eb42d265b7ea614585ca3c945da5c3d4adae9e5214034625a0aa87efd",
    "62169b8315129d1e87ef75313f243dfaff8166ba8f3a332319a5bf025d222165",
    "7a6967f6d560e6bd05088ee3976b4fab309d8b236f7c6ee9381e7a525a327a0a",
    "c2aed1ca403a32cc4ead0784b41147d24f3fdff8c6c348e4349da4ecdafd4fdf",
    "fd0823c4baf4f07b1c5a64728c7603485af0fe2dea300b3729f0b4c084d9b65a",
)

PAIR_CHANNELS = {
    "s12": S12,
    "s23": S23,
    "s34": S34,
    "s45": S45,
    "s51": S51,
    "s13": S45 - S12 - S23,
    "s24": S51 - S23 - S34,
    "s35": S12 - S34 - S45,
    "s14": S23 - S45 - S51,
    "s25": S34 - S51 - S12,
}

# Triangle subdiagrams have second-type Gram loci which are not pair channels.
# They must be derived from chord differences for each active propagator subset;
# principal minors of the five original external legs do not expose them.
TRIANGLE_SUBDIAGRAM_GRAM_FACTORS = {
    "triangle_q013_s23_minus_s45": S23 - S45,
    "triangle_q023_s12_minus_s45": S12 - S45,
    "triangle_q024_s12_minus_s34": S12 - S34,
    "triangle_q124_s34_minus_s51": S34 - S51,
    "triangle_q134_s23_minus_s51": S23 - S51,
}

DELTA5 = sp.expand(
    S12**2 * S23**2
    - 2 * S12**2 * S23 * S51
    + S12**2 * S51**2
    - 2 * S12 * S23**2 * S34
    + 2 * S12 * S23 * S34 * S45
    + 2 * S12 * S23 * S34 * S51
    + 2 * S12 * S23 * S45 * S51
    + 2 * S12 * S34 * S45 * S51
    - 2 * S12 * S45 * S51**2
    + S23**2 * S34**2
    - 2 * S23 * S34**2 * S45
    + 2 * S23 * S34 * S45 * S51
    + S34**2 * S45**2
    - 2 * S34 * S45**2 * S51
    + S45**2 * S51**2
)

REQUIRED_FACTOR_EXPRESSIONS = {
    **PAIR_CHANNELS,
    **TRIANGLE_SUBDIAGRAM_GRAM_FACTORS,
    "Delta5": DELTA5,
}
RELATIVE_CYCLE_THEOREM_STATEMENT = {
    "theorem_id": "one_loop_principal_A_relative_cycle_joint_meromorphy_v1",
    "graph_polynomial": "Lee_Pomeransky_G=U+F",
    "hypothesis": "exact_specialized_support_principal_A_divisor_and_Euclidean_sector_germ_supplied_separately",
    "face_discriminant_identification": "exact_n5_10_monomial_face_lattice_and_saturated_torus_critical_elimination_not_a_generic_zero_mass_formula",
    "period_conclusion": "dimensionally_regulated_relative_cycle_period_is_jointly_meromorphic_in_epsilon_and_multivalued_holomorphic_in_kinematics_off_the_principal_A_divisor",
    "coefficient_conclusion": "Laurent_coefficients_are_multivalued_holomorphic_and_a_zero_Euclidean_germ_continues_identically_zero_along_every_nonsingular_relative_cycle_path",
    "continuation_primary_source": "Klausen_arXiv_2302.13184v1_Theorems_3.3.2_and_5.4.7",
    "continuation_primary_pdf_sha256": "e54353c9846053fedf404e6c10483b6234c834128b430a2cfe562081207be760",
    "principal_A_face_factorization_source": "GKZ_Discriminants_Resultants_and_Multidimensional_Determinants_Chapter_10",
    "zero_mass_generic_formula_risk_source": "Fevola_Mizera_Telen_arXiv_2311.16219v2_Conjecture_4.15",
    "zero_mass_generic_formula_risk_pdf_sha256": "6b30d306e1313ae166c72acef2957a73469f7bb8473c6c2f895da45d8d3283c6",
    "generic_zero_mass_conjecture_used": False,
}
RELATIVE_CYCLE_THEOREM_STATEMENT_SHA256 = canonical_json_hash(
    RELATIVE_CYCLE_THEOREM_STATEMENT
)

LEE_POMERANSKY_VERTEX_IDS = (
    "L0",
    "L1",
    "L2",
    "L3",
    "L4",
    "Q02",
    "Q13",
    "Q24",
    "Q03",
    "Q14",
)
LEE_POMERANSKY_EXPONENTS = (
    (1, 0, 0, 0, 0),
    (0, 1, 0, 0, 0),
    (0, 0, 1, 0, 0),
    (0, 0, 0, 1, 0),
    (0, 0, 0, 0, 1),
    (1, 0, 1, 0, 0),
    (0, 1, 0, 1, 0),
    (0, 0, 1, 0, 1),
    (1, 0, 0, 1, 0),
    (0, 1, 0, 0, 1),
)
# Homogenizing G with x0 turns every support monomial into a weighted edge on
# vertices x0,alpha1,...,alpha5.  This gives an independent exact critical-
# matrix audit of every Newton face.
LEE_POMERANSKY_HOMOGENIZED_EDGES = (
    (0, 1),
    (0, 2),
    (0, 3),
    (0, 4),
    (0, 5),
    (1, 3),
    (2, 4),
    (3, 5),
    (1, 4),
    (2, 5),
)
HOMOGENIZED_VARIABLES = sp.symbols("x0:6")
SATURATION_TAU = sp.Symbol("saturation_tau")
FORBIDDEN_TARGET_MODULES = (
    "autobcj_minireplay.bdk_adjacent_mhv_target",
    "autobcj_minireplay.bdk_nonadjacent_mhv_target",
    "autobcj_minireplay.mhv_universal_pole_target",
    "autobcj_minireplay.phase3_h1_h2_bdk_chart_target",
)


class Phase3H3H4P5PathError(RuntimeError):
    """Raised when factor completeness, a path, or a frozen boundary changes."""


class _UniqueKeySafeLoader(yaml.SafeLoader):
    """Safe YAML loader which rejects duplicate keys at every mapping depth."""


def _construct_unique_mapping(
    loader: _UniqueKeySafeLoader, node: yaml.MappingNode, deep: bool = False
) -> dict[Any, Any]:
    mapping: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in mapping:
            raise Phase3H3H4P5PathError(
                f"duplicate StageSpec YAML key rejected: {key!r}"
            )
        mapping[key] = loader.construct_object(value_node, deep=deep)
    return mapping


_UniqueKeySafeLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
    _construct_unique_mapping,
)


def _sha256_file(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _exact_keys(value: Any, expected: Sequence[str], label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or set(value) != set(expected):
        raise Phase3H3H4P5PathError(f"{label} keys changed")
    return value


def _is_sha256(value: Any) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(character in "0123456789abcdef" for character in value)
    )


def _fraction_text(value: Any) -> str:
    exact = sp.Rational(value)
    return str(exact.p) if exact.q == 1 else f"{exact.p}/{exact.q}"


def _expr_text(expression: sp.Expr) -> str:
    return sp.sstr(sp.factor(expression), order="lex")


def _primitive_factor(expression: sp.Expr) -> sp.Expr:
    poly = sp.Poly(expression, *INVARIANT_SYMBOLS, domain=sp.QQ)
    _content, primitive = poly.primitive()
    if primitive.LC() < 0:
        primitive = -primitive
    return sp.expand(primitive.as_expr())


def _factor_set(expression: sp.Expr) -> set[sp.Expr]:
    if expression == 0:
        return set()
    _constant, factors = sp.factor_list(expression, *INVARIANT_SYMBOLS)
    return {_primitive_factor(factor) for factor, _multiplicity in factors}


def _scientific_spec_view(spec: Mapping[str, Any]) -> dict[str, Any]:
    view = json.loads(canonical_json_bytes(dict(spec)).decode("utf-8"))
    view["source_pins"] = {
        key: value
        for key, value in view["source_pins"].items()
        if not key.endswith("_sha256")
    }
    view["status"] = "NO_STORE_REGISTRATION_STATE_EXCLUDED"
    view.pop("registration", None)
    view["claim_boundary"]["status"] = "NO_STORE_REGISTRATION_STATE_EXCLUDED"
    view["claim_boundary"].pop("registered_no_store_proof", None)
    view["claim_boundary"][
        "frozen_profile_endpoint_P5_product_zero_through_epsilon0"
    ] = "NO_STORE_REGISTRATION_STATE_EXCLUDED"
    for key in (
        "default_source_workers",
        "default_reader_workers",
        "master_polynomial_cache_entries",
    ):
        view["execution"].pop(key, None)
    return view


def _audit_forbidden_imports(path: Path) -> None:
    tree = ast.parse(path.read_text())
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
    if imported.intersection(FORBIDDEN_TARGET_MODULES):
        raise Phase3H3H4P5PathError(f"forbidden target import in {path}")


def _validate_spec(spec: Mapping[str, Any]) -> None:
    _exact_keys(
        spec,
        (
            "schema_version",
            "stage_id",
            "status",
            "scope",
            "source_pins",
            "artifact_inputs",
            "registered_affine_predecessor",
            "execution",
            "landau_completeness_contract",
            "path_contract",
            "relative_cycle_theorem_contract",
            "composition_contract",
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
        != "target_unread_P5_complex_physical_path_holomorphy_and_epsilon0_product_composition"
    ):
        raise Phase3H3H4P5PathError("StageSpec identity changed")
    paths = {
        "module_path": "src/autobcj_minireplay/phase3_h3_h4_p5_complex_path_holomorphy_composition.py",
        "script_path": "scripts/build_phase3_h3_h4_p5_complex_path_holomorphy_composition.py",
        "test_path": "tests/test_phase3_h3_h4_p5_complex_path_holomorphy_composition.py",
        "documentation_path": "docs/PHASE3_H3_H4_P5_COMPLEX_PATH_HOLOMORPHY_COMPOSITION.md",
        "affine_spec_path": "specs/phase3_h3_h4_affine_u_hv_source_mi_stream_5pt.yaml",
        "affine_module_path": "src/autobcj_minireplay/phase3_h3_h4_affine_u_hv_source_mi_stream.py",
        "reader_spec_path": "specs/phase3_h3_h4_frozen_profile_adapter_522_reader_5pt.yaml",
        "reader_module_path": "src/autobcj_minireplay/phase3_h3_h4_frozen_profile_adapter_522_reader.py",
        "conventions_spec_path": "specs/conventions_5pt.yaml",
        "scalar_certificate_path": "artifacts/scalar-toolchain/certificates/ScalarIntegralToolchainCertificate.json",
        "p5_conditional_theorem_path": "artifacts/shifted-pentagon-nlo/certificates/ShiftedPentagonNLOOmissionConditionalTheoremCertificate.json",
        "p5_holomorphy_path": "artifacts/shifted-pentagon-nlo/certificates/ShiftedPentagonSixDimensionalFinitenessCertificate.json",
    }
    pins = spec["source_pins"]
    expected_pin_keys = set(paths) | {
        key.removesuffix("_path") + "_sha256" for key in paths
    } | {"forbidden_target_modules"}
    _exact_keys(pins, tuple(sorted(expected_pin_keys)), "source pins")
    if any(pins.get(key) != value for key, value in paths.items()):
        raise Phase3H3H4P5PathError("source path registry changed")
    if pins.get("forbidden_target_modules") != list(FORBIDDEN_TARGET_MODULES):
        raise Phase3H3H4P5PathError("forbidden target registry changed")
    for path_key, path_text in paths.items():
        hash_key = path_key.removesuffix("_path") + "_sha256"
        path = ROOT / path_text
        if not path.is_file() or _sha256_file(path) != pins.get(hash_key):
            raise Phase3H3H4P5PathError(f"pinned input changed: {path_text}")
    artifacts = spec["artifact_inputs"]
    _exact_keys(
        artifacts,
        (
            "selection_path",
            "selection_content_hash",
            "selection_spec_hash",
            "physical_root",
            "physical_spec_hash",
            "physical_certificate_hash",
            "physical_clean_hash",
            "physical_point_hashes",
        ),
        "artifact inputs",
    )
    if (
        artifacts["selection_content_hash"]
        != SELECTION_CONTENT_HASH
        or artifacts["selection_spec_hash"] != SELECTION_SPEC_HASH
        or artifacts["selection_path"]
        != (
            "artifacts/phase3-h1-h4-validation-protocol-selection/"
            "Phase3H1H4ValidationProtocolSelection/"
            f"{SELECTION_CONTENT_HASH}.json"
        )
        or artifacts["physical_root"]
        != "artifacts/phase3-h1-h4-physical-2to3-plus-i0-path"
        or artifacts["physical_spec_hash"] != PHYSICAL_SPEC_HASH
        or artifacts["physical_certificate_hash"]
        != PHYSICAL_CERTIFICATE_HASH
        or artifacts["physical_clean_hash"] != PHYSICAL_CLEAN_HASH
        or artifacts["physical_point_hashes"] != list(PHYSICAL_POINT_HASHES)
    ):
        raise Phase3H3H4P5PathError("artifact lineage changed")
    predecessor = spec["registered_affine_predecessor"]
    if predecessor != {
        "stage_id": affine.STAGE_ID,
        "status": affine.REGISTERED_STATUS,
        "scientific_spec_sha256": "1fef3841680979af87a1534da71e794ef29165a95dbd13b1b09118daeadf0631",
        "P5_valuation_audit_root_sha256": "3d7315dbcc8b63c55e6c51646c6cebdd55bf5b8e410e26b08a8e7a1115740088",
        "input_snapshots_sha256": "95718f446a5519ffe8878682e47762e481eba3cb20a55fcbe5d753466e8f23a1",
        "total_root_sha256": "f11f71aa4cb17047252efc711ff1ede2020480d04d653fbd8562377ea98af269",
        "live_registered_replay_required": True,
    }:
        raise Phase3H3H4P5PathError("registered affine predecessor changed")
    execution = _exact_keys(
        spec["execution"],
        (
            "complex_unique_path_count",
            "physical_unique_path_count",
            "parity_reuse_count",
            "profile_count",
            "scheme_count_per_profile",
            "default_source_workers",
            "default_reader_workers",
            "master_polynomial_cache_entries",
        ),
        "execution",
    )
    if (
        execution.get("complex_unique_path_count") != 5
        or execution.get("physical_unique_path_count") != 5
        or execution.get("parity_reuse_count") != 2
        or execution.get("profile_count") != 24
        or execution.get("scheme_count_per_profile") != 2
        or not 1 <= execution.get("default_source_workers", 0) <= 24
        or not 1 <= execution.get("default_reader_workers", 0) <= 32
        or not 1 <= execution.get("master_polynomial_cache_entries", 0) <= 256
    ):
        raise Phase3H3H4P5PathError("execution contract changed")
    if spec["landau_completeness_contract"] != {
        "specialized_support_vertex_count": 10,
        "specialized_nonempty_face_count": 153,
        "specialized_face_f_vector": [10, 35, 55, 40, 12, 1],
        "specialized_unit_face_count": 137,
        "specialized_factor_carrier_count": 16,
        "structural_zero_face_saturated_unit_ideal_count": 91,
        "generic_zero_mass_n_gon_conjecture_used": False,
        "singleton_scaleless_stratum_count": 5,
        "cayley_active_subset_count": 26,
        "cayley_structural_zero_minor_count": 15,
        "fixed_massless_boundary_stratum_count": 5,
        "structural_identities_without_full_active_support_count": 10,
        "second_type_chord_subdiagram_Gram_count": 26,
        "second_type_structural_zero_Gram_count": 5,
        "required_factor_ids": list(REQUIRED_FACTOR_EXPRESSIONS),
        "first_type_covered_by_all_Cayley_principal_subsets": True,
        "second_type_covered_by_all_active_chord_subdiagram_Grams": True,
        "Cayley_and_bordered_Cayley_are_candidate_crosschecks_only": True,
        "specialized_153_face_proof_required_for_authorization": True,
        "external_leg_principal_minors_are_not_a_valid_substitute": True,
        "structural_massless_boundaries_require_sector_margin": True,
        "factor_completeness_required_for_authorization": True,
    }:
        raise Phase3H3H4P5PathError("Landau completeness contract changed")
    if spec["path_contract"] != {
        "formula": "z_i(x)=(1-x)*E_i+x*T_i+i*eta_i*x*(1-x)",
        "complex_Euclidean_origin": list(COMPLEX_EUCLIDEAN_ORIGIN),
        "complex_imaginary_lift": list(COMPLEX_IMAGINARY_LIFT),
        "factor_count_per_path": 16,
        "exact_Re_Im_polynomial_gcd_degree": 0,
        "endpoint_nonzero_required": True,
        "physical_paths_reconstructed_from_registered_artifacts": True,
        "parity_paths_reused_only_after_invariant_and_Delta_sheet_audit": True,
    }:
        raise Phase3H3H4P5PathError("path contract changed")
    if spec["relative_cycle_theorem_contract"] != {
        **RELATIVE_CYCLE_THEOREM_STATEMENT,
        "theorem_statement_sha256": RELATIVE_CYCLE_THEOREM_STATEMENT_SHA256,
        "external_leg_principal_minor_substitution_forbidden": True,
        "upstream_non_euclidean_claim_may_not_be_promoted_without_this_theorem": True,
    }:
        raise Phase3H3H4P5PathError("relative-cycle theorem contract changed")
    if spec["composition_contract"] != {
        "specialized_principal_A_153_face_proof_required": True,
        "generic_zero_mass_n_gon_conjecture_used": False,
        "P5_integral_Euclidean_germ_holomorphic_at_epsilon0": True,
        "analytic_continuation_off_complete_Landau_discriminant": True,
        "sector_epsilon0_margin": "1/3",
        "P5_coefficient_minimum_epsilon_valuation": 1,
        "rGamma_and_cGamma_regular_nonzero_at_epsilon0": True,
        "external_inverse_epsilon_multiplication": False,
        "authorized_conclusion": "P5_coefficient_times_integral_has_zero_coefficients_through_epsilon0_at_frozen_profile_endpoints_reached_along_certified_paths",
        "P5_integral_set_to_zero": False,
        "exact_in_epsilon_claim": False,
    }:
        raise Phase3H3H4P5PathError("composition contract changed")
    no_store = _exact_keys(
        spec["no_store_contract"],
        (
            "proof_status",
            "completeness_blocker_status",
            "path_blocker_status",
            "persistent_artifact_count",
            "external_target_or_target_value_read",
            "numerical_P5_evaluation",
            "P5_integral_set_to_zero",
            "exact_in_epsilon_claim",
            "generic_zero_mass_n_gon_conjecture_used",
            "amplitude_assembled",
            "formal_CAS_written",
        ),
        "no-store contract",
    )
    if (
        no_store.get("proof_status") != PROOF_STATUS
        or no_store.get("completeness_blocker_status")
        != COMPLETENESS_BLOCKER_STATUS
        or no_store.get("path_blocker_status") != PATH_BLOCKER_STATUS
        or no_store.get("persistent_artifact_count") != 0
        or any(
            no_store.get(key) is not False
            for key in (
                "external_target_or_target_value_read",
                "numerical_P5_evaluation",
                "P5_integral_set_to_zero",
                "exact_in_epsilon_claim",
                "generic_zero_mass_n_gon_conjecture_used",
                "amplitude_assembled",
                "formal_CAS_written",
            )
        )
    ):
        raise Phase3H3H4P5PathError("no-store boundary changed")
    registration = spec["registration"]
    root_keys = (
        "scientific_spec_sha256",
        "input_snapshots_sha256",
        "landau_factor_inventory_root_sha256",
        "specialized_principal_A_face_certificate_root_sha256",
        "unique_path_gate_root_sha256",
        "parity_reuse_root_sha256",
        "P5_valuation_composition_root_sha256",
        "normalization_root_sha256",
        "analytic_continuation_root_sha256",
        "P5_product_authorization_root_sha256",
        "ordered_profile_P5_product_roots_sha256",
        "registered_total_root_sha256",
    )
    _exact_keys(
        registration,
        (
            "registration_state",
            "no_store_registration_authorized",
            *root_keys,
            "formal_promotion_authorized",
            "formal_artifact_root",
        ),
        "registration",
    )
    draft = {
        "registration_state": "UNREGISTERED",
        "no_store_registration_authorized": False,
        **{key: "UNAUTHORIZED" for key in root_keys},
        "formal_promotion_authorized": False,
        "formal_artifact_root": "FORBIDDEN_UNREGISTERED",
    }
    registered_shape = (
        registration["registration_state"] == "REGISTERED_NO_STORE"
        and registration["no_store_registration_authorized"] is True
        and all(_is_sha256(registration[key]) for key in root_keys)
        and registration["formal_promotion_authorized"] is False
        and registration["formal_artifact_root"] == "FORBIDDEN_REGISTERED_NO_STORE"
    )
    if dict(registration) != draft and not registered_shape:
        raise Phase3H3H4P5PathError("registration boundary changed")
    if (spec["status"] == REGISTERED_STATUS) != registered_shape:
        raise Phase3H3H4P5PathError("status/registration mismatch")
    claim = _exact_keys(
        spec["claim_boundary"],
        (
            "status",
            "registered_no_store_proof",
            "frozen_profile_endpoint_P5_product_zero_through_epsilon0",
            "coefficient_function_along_path_claimed",
            "generic_zero_mass_n_gon_conjecture_used",
            "P5_integral_zero",
            "exact_in_epsilon",
            "external_target_read",
            "amplitude_complete",
            "formal_CAS_written",
        ),
        "claim boundary",
    )
    if (
        claim.get("status") != spec["status"]
        or claim.get("registered_no_store_proof")
        != (spec["status"] == REGISTERED_STATUS)
        or claim.get(
            "frozen_profile_endpoint_P5_product_zero_through_epsilon0"
        )
        is not (spec["status"] == REGISTERED_STATUS)
        or claim.get("coefficient_function_along_path_claimed") is not False
        or claim.get("generic_zero_mass_n_gon_conjecture_used") is not False
        or any(
            claim.get(key) is not False
            for key in (
                "P5_integral_zero",
                "exact_in_epsilon",
                "external_target_read",
                "amplitude_complete",
                "formal_CAS_written",
            )
        )
    ):
        raise Phase3H3H4P5PathError("claim boundary changed")


def load_spec(spec_path: Path = DEFAULT_SPEC_PATH) -> tuple[dict[str, Any], str, str]:
    raw = spec_path.resolve(strict=True).read_bytes()
    try:
        spec = yaml.load(raw, Loader=_UniqueKeySafeLoader)
    except yaml.YAMLError as exc:
        raise Phase3H3H4P5PathError("invalid P5 path StageSpec") from exc
    _validate_spec(spec)
    return dict(spec), sha256(raw).hexdigest(), canonical_json_hash(
        _scientific_spec_view(spec)
    )


def _cayley_matrix() -> sp.Matrix:
    matrix = sp.zeros(5)
    for (left, right), value in {
        (0, 2): S12,
        (1, 3): S23,
        (2, 4): S34,
        (0, 3): S45,
        (1, 4): S51,
    }.items():
        matrix[left, right] = matrix[right, left] = value
    return matrix


def _external_gram_matrix() -> sp.Matrix:
    """Auxiliary five-external-leg Gram (not the subdiagram inventory)."""
    matrix = sp.zeros(5)
    pair_by_indices = {
        (0, 1): PAIR_CHANNELS["s12"],
        (1, 2): PAIR_CHANNELS["s23"],
        (2, 3): PAIR_CHANNELS["s34"],
        (3, 4): PAIR_CHANNELS["s45"],
        (0, 4): PAIR_CHANNELS["s51"],
        (0, 2): PAIR_CHANNELS["s13"],
        (1, 3): PAIR_CHANNELS["s24"],
        (2, 4): PAIR_CHANNELS["s35"],
        (0, 3): PAIR_CHANNELS["s14"],
        (1, 4): PAIR_CHANNELS["s25"],
    }
    for (left, right), value in pair_by_indices.items():
        matrix[left, right] = matrix[right, left] = value
    return matrix


def _chord_difference_gram(
    cayley: sp.Matrix, subset: Sequence[int], reference: int
) -> sp.Matrix:
    """Return `2 (q_i-q_r).(q_j-q_r)` for an active chord subset."""

    if reference not in subset or len(set(subset)) != len(subset):
        raise Phase3H3H4P5PathError("invalid chord Gram subset/reference")
    others = [index for index in subset if index != reference]
    return sp.Matrix(
        [
            [
                sp.expand(
                    cayley[left, reference]
                    + cayley[right, reference]
                    - cayley[left, right]
                )
                for right in others
            ]
            for left in others
        ]
    )


def _support_affine_dimension(indices: Sequence[int]) -> int:
    ordered = sorted(indices)
    if not ordered:
        return -1
    if len(ordered) == 1:
        return 0
    origin = sp.Matrix(LEE_POMERANSKY_EXPONENTS[ordered[0]])
    differences = sp.Matrix.hstack(
        *(
            sp.Matrix(LEE_POMERANSKY_EXPONENTS[index]) - origin
            for index in ordered[1:]
        )
    )
    return int(differences.rank())


def _brute_force_newton_facets() -> set[frozenset[int]]:
    """Find every support facet using exact rational supporting hyperplanes."""

    facets: set[frozenset[int]] = set()
    for candidate in itertools.combinations(range(10), 5):
        if _support_affine_dimension(candidate) != 4:
            continue
        origin = sp.Matrix(LEE_POMERANSKY_EXPONENTS[candidate[0]])
        difference_rows = sp.Matrix(
            [
                (
                    sp.Matrix(LEE_POMERANSKY_EXPONENTS[index]) - origin
                ).T.tolist()[0]
                for index in candidate[1:]
            ]
        )
        normal_space = difference_rows.nullspace()
        if len(normal_space) != 1:
            continue
        normal = normal_space[0]
        offset = (normal.T * origin)[0]
        values = [
            sp.expand(
                (normal.T * sp.Matrix(exponent))[0] - offset
            )
            for exponent in LEE_POMERANSKY_EXPONENTS
        ]
        if not (all(value >= 0 for value in values) or all(value <= 0 for value in values)):
            continue
        facet = frozenset(
            index for index, value in enumerate(values) if value == 0
        )
        if _support_affine_dimension(facet) == 4:
            facets.add(facet)
    return facets


def _h_description_facets() -> tuple[list[dict[str, Any]], set[frozenset[int]]]:
    exponents = LEE_POMERANSKY_EXPONENTS
    records: list[dict[str, Any]] = []
    masks: set[frozenset[int]] = set()

    def add(inequality_id: str, relation: str, mask: frozenset[int]) -> None:
        records.append(
            {
                "inequality_id": inequality_id,
                "primitive_relation": relation,
                "tight_vertex_indices": sorted(mask),
            }
        )
        masks.add(mask)

    add(
        "degree_lower",
        "sum_i(a_i)>=1",
        frozenset(index for index, value in enumerate(exponents) if sum(value) == 1),
    )
    add(
        "degree_upper",
        "sum_i(a_i)<=2",
        frozenset(index for index, value in enumerate(exponents) if sum(value) == 2),
    )
    for index in range(5):
        add(
            f"coordinate_{index}_lower",
            f"a{index}>=0",
            frozenset(
                ordinal
                for ordinal, value in enumerate(exponents)
                if value[index] == 0
            ),
        )
    for index in range(5):
        right = (index + 1) % 5
        add(
            f"cyclic_pair_{index}_{right}_upper",
            f"a{index}+a{right}<=1",
            frozenset(
                ordinal
                for ordinal, value in enumerate(exponents)
                if value[index] + value[right] == 1
            ),
        )
    records.sort(key=lambda row: row["inequality_id"])
    return records, masks


def _newton_face_lattice() -> tuple[list[dict[str, Any]], set[frozenset[int]], list[dict[str, Any]]]:
    h_records, h_facets = _h_description_facets()
    brute_facets = _brute_force_newton_facets()
    if h_facets != brute_facets:
        raise Phase3H3H4P5PathError(
            "exact H-description and brute Newton facets disagree"
        )
    faces: set[frozenset[int]] = {frozenset(), frozenset(range(10))}
    while True:
        new_faces = {
            face & facet for face in faces for facet in h_facets
        }
        if new_faces <= faces:
            break
        faces.update(new_faces)
    records = [
        {
            "dimension": _support_affine_dimension(face),
            "vertex_indices": sorted(face),
        }
        for face in faces
    ]
    records.sort(
        key=lambda row: (
            row["dimension"],
            len(row["vertex_indices"]),
            row["vertex_indices"],
        )
    )
    return records, h_facets, h_records


def _face_coefficient(index: int) -> sp.Expr:
    return (
        sp.Integer(1)
        if index < 5
        else -INVARIANT_SYMBOLS[index - 5]
    )


def _face_augmented_support_kernel(face: Sequence[int]) -> list[sp.Matrix]:
    ordered = sorted(face)
    augmented = sp.Matrix(
        [[1] * len(ordered)]
        + [
            [LEE_POMERANSKY_EXPONENTS[index][coordinate] for index in ordered]
            for coordinate in range(5)
        ]
    )
    return augmented.nullspace()


def _primitive_integer_relation(vector: sp.Matrix) -> list[int]:
    denominator = sp.ilcm(*(value.q for value in vector))
    relation = [int(value * denominator) for value in vector]
    divisor = abs(sp.igcd(*relation))
    relation = [value // divisor for value in relation]
    first = next(value for value in relation if value)
    return relation if first > 0 else [-value for value in relation]


def _circuit_discriminant(face: Sequence[int], relation: Sequence[int]) -> sp.Expr:
    positive = sp.Integer(1)
    negative = sp.Integer(1)
    for index, weight in zip(sorted(face), relation, strict=True):
        if weight > 0:
            positive *= (_face_coefficient(index) / weight) ** weight
        elif weight < 0:
            negative *= (_face_coefficient(index) / (-weight)) ** (-weight)
    numerator = sp.together(positive - negative).as_numer_denom()[0]
    factors = _factor_set(numerator)
    if len(factors) != 1:
        raise Phase3H3H4P5PathError(
            "specialized circuit discriminant did not have one factor"
        )
    return next(iter(factors))


def _face_critical_matrix(
    face: Sequence[int],
) -> tuple[list[int], sp.Matrix]:
    incident = sorted(
        {
            vertex
            for index in face
            for vertex in LEE_POMERANSKY_HOMOGENIZED_EDGES[index]
        }
    )
    position = {vertex: ordinal for ordinal, vertex in enumerate(incident)}
    matrix = sp.zeros(len(incident))
    for index in face:
        left, right = LEE_POMERANSKY_HOMOGENIZED_EDGES[index]
        weight = _face_coefficient(index)
        matrix[position[left], position[right]] = weight
        matrix[position[right], position[left]] = weight
    return incident, matrix


def _saturated_torus_elimination(
    face: Sequence[int], incident: Sequence[int], matrix: sp.Matrix
) -> list[sp.Expr]:
    variables = [HOMOGENIZED_VARIABLES[index] for index in incident]
    used_invariants = [
        symbol
        for index, symbol in enumerate(INVARIANT_SYMBOLS, start=5)
        if index in face
    ]
    equations = list(matrix * sp.Matrix(variables))
    equations.append(
        SATURATION_TAU
        * sp.prod(variables)
        * sp.prod(used_invariants)
        - 1
    )
    basis = sp.groebner(
        equations,
        *variables,
        SATURATION_TAU,
        *used_invariants,
        order="lex",
    )
    eliminated = set(variables) | {SATURATION_TAU}
    return [
        sp.expand(poly.as_expr())
        for poly in basis.polys
        if not (poly.as_expr().free_symbols & eliminated)
    ]


def _sector_boundary_binding_records() -> list[dict[str, Any]]:
    records = []
    for root in range(5):
        plus = (root + 1) % 5
        minus = (root - 1) % 5
        partition_supports = sorted(
            [
                [(root + 2) % 5],
                [(root + 3) % 5],
                sorted((plus, (root + 4) % 5)),
            ]
        )
        records.append(
            {
                "chart_root": root,
                "exact_LP_dual_partition_supports": partition_supports,
                "minimal_active_pair_components": [
                    sorted((root, plus)),
                    sorted((root, minus)),
                ],
                "component_intersection_singleton": [root],
                "epsilon0_exponent_margin": "1/3",
            }
        )
    return records


def derive_specialized_p5_principal_a_face_certificate() -> dict[str, Any]:
    """Prove the specialized n=5 principal-A divisor face by face.

    This is the replacement for any generic zero-mass n-gon conjecture.  Every
    nonempty face of the actual ten-monomial support is materialized exactly.
    """

    lattice_records, facets, h_records = _newton_face_lattice()
    nonempty_records = [row for row in lattice_records if row["dimension"] >= 0]
    f_vector = {
        str(dimension): sum(
            row["dimension"] == dimension for row in nonempty_records
        )
        for dimension in range(6)
    }
    if (
        len(lattice_records) != 154
        or len(nonempty_records) != 153
        or f_vector
        != {"0": 10, "1": 35, "2": 55, "3": 40, "4": 12, "5": 1}
        or sorted(len(facet) for facet in facets)
        != [5, 5, 6, 6, 6, 6, 6, 7, 7, 7, 7, 7]
    ):
        raise Phase3H3H4P5PathError("specialized Newton face lattice changed")

    detailed_faces: list[dict[str, Any]] = []
    carrier_records: list[dict[str, Any]] = []
    determinant_factor_union: set[sp.Expr] = set()
    zero_matrix_breakdown: dict[str, int] = {}
    determinant_nonzero_count = 0
    determinant_zero_count = 0
    unit_face_count = 0
    pyramid_count = 0
    circuit_count = 0
    box_count = 0
    full_count = 0

    for minimal in nonempty_records:
        face = minimal["vertex_indices"]
        dimension = minimal["dimension"]
        kernel = _face_augmented_support_kernel(face)
        corank = len(kernel)
        incident, critical_matrix = _face_critical_matrix(face)
        determinant = sp.factor(critical_matrix.det())
        determinant_factors = _factor_set(determinant)
        determinant_factor_union.update(determinant_factors)
        generic_nullspace = critical_matrix.nullspace() if determinant == 0 else []
        generic_coordinate_support = [
            any(sp.cancel(vector[index]) != 0 for vector in generic_nullspace)
            for index in range(len(incident))
        ]
        generic_full_support = bool(generic_nullspace) and all(
            generic_coordinate_support
        )
        saturated_unit = None
        if determinant == 0:
            determinant_zero_count += 1
            eliminated = _saturated_torus_elimination(
                face, incident, critical_matrix
            )
            saturated_unit = eliminated == [sp.Integer(1)]
            if generic_full_support or not saturated_unit:
                raise Phase3H3H4P5PathError(
                    "structural face acquired a torus critical component"
                )
            breakdown_key = (
                f"edges={len(face)},incident={len(incident)},"
                "generic_full_support=false"
            )
            zero_matrix_breakdown[breakdown_key] = (
                zero_matrix_breakdown.get(breakdown_key, 0) + 1
            )
        else:
            determinant_nonzero_count += 1

        classification: str
        specialized_factor = sp.Integer(1)
        relation: list[int] | None = None
        if dimension == 0:
            coefficient_factors = _factor_set(_face_coefficient(face[0]))
            if coefficient_factors:
                if len(coefficient_factors) != 1:
                    raise Phase3H3H4P5PathError(
                        "vertex coefficient factorization changed"
                    )
                specialized_factor = next(iter(coefficient_factors))
                classification = "quadratic_vertex_coefficient_boundary"
            else:
                classification = "linear_vertex_unit"
        elif corank == 0:
            classification = "affinely_independent_simplex_unit"
        elif corank == 1:
            relation = _primitive_integer_relation(kernel[0])
            if all(relation):
                specialized_factor = _circuit_discriminant(face, relation)
                classification = "full_support_four_point_circuit"
                circuit_count += 1
            else:
                classification = "forced_zero_coordinate_pyramid_unit"
                pyramid_count += 1
        elif corank == 2 and dimension == 4 and len(face) == 7:
            eliminated = _saturated_torus_elimination(
                face, incident, critical_matrix
            )
            factors: set[sp.Expr] = set()
            for polynomial in eliminated:
                factors.update(_factor_set(polynomial))
            if len(factors) != 1:
                raise Phase3H3H4P5PathError(
                    "seven-point box-face elimination changed"
                )
            specialized_factor = next(iter(factors))
            classification = "seven_point_box_face_exact_saturated_elimination"
            box_count += 1
        elif corank == 4 and dimension == 5 and len(face) == 10:
            if _factor_set(determinant) != {_primitive_factor(DELTA5)}:
                raise Phase3H3H4P5PathError("full-face determinant changed")
            delta_basis = sp.groebner([DELTA5], *INVARIANT_SYMBOLS, order="lex")
            adjugate = critical_matrix.adjugate()
            full_column = None
            for column in range(adjugate.cols):
                remainders = [
                    delta_basis.reduce(sp.expand(adjugate[row, column]))[1]
                    for row in range(adjugate.rows)
                ]
                if all(remainder != 0 for remainder in remainders):
                    full_column = column
                    break
            if full_column is None:
                raise Phase3H3H4P5PathError(
                    "full-face Delta5 kernel lost generic torus support"
                )
            specialized_factor = _primitive_factor(DELTA5)
            classification = "full_ten_point_face_bordered_Hessian_elimination"
            full_count += 1
        else:
            raise Phase3H3H4P5PathError(
                "unclassified specialized Newton face"
            )

        if specialized_factor == 1:
            unit_face_count += 1
        else:
            carrier_records.append(
                {
                    "face_dimension": dimension,
                    "face_vertex_indices": face,
                    "classification": classification,
                    "specialized_square_free_factor": _expr_text(
                        specialized_factor
                    ),
                }
            )
        detailed_faces.append(
            {
                **minimal,
                "vertex_ids": [LEE_POMERANSKY_VERTEX_IDS[index] for index in face],
                "affine_corank": corank,
                "augmented_support_kernel_relation": relation,
                "classification": classification,
                "specialized_face_factor": _expr_text(specialized_factor),
                "homogenized_incident_vertices": incident,
                "homogenized_critical_determinant": _expr_text(determinant),
                "homogenized_critical_determinant_identically_zero": determinant
                == 0,
                "generic_kernel_coordinate_support": generic_coordinate_support,
                "generic_full_coordinate_support_kernel": generic_full_support,
                "saturated_coefficient_and_coordinate_torus_critical_ideal_is_unit": saturated_unit,
            }
        )

    expected_factors = {
        _primitive_factor(expression)
        for expression in REQUIRED_FACTOR_EXPRESSIONS.values()
    }
    carrier_factors = {
        _primitive_factor(sp.sympify(record["specialized_square_free_factor"]))
        for record in carrier_records
    }
    expected_breakdown = {
        "edges=2,incident=3,generic_full_support=false": 25,
        "edges=3,incident=4,generic_full_support=false": 15,
        "edges=3,incident=5,generic_full_support=false": 15,
        "edges=4,incident=5,generic_full_support=false": 15,
        "edges=4,incident=6,generic_full_support=false": 5,
        "edges=5,incident=5,generic_full_support=false": 10,
        "edges=5,incident=6,generic_full_support=false": 1,
        "edges=6,incident=6,generic_full_support=false": 5,
    }
    if (
        unit_face_count != 137
        or len(carrier_records) != 16
        or circuit_count != 5
        or pyramid_count != 20
        or box_count != 5
        or full_count != 1
        or determinant_nonzero_count != 62
        or determinant_zero_count != 91
        or zero_matrix_breakdown != expected_breakdown
        or determinant_factor_union != expected_factors
        or carrier_factors != expected_factors
    ):
        raise Phase3H3H4P5PathError(
            "specialized principal-A face classification incomplete"
        )

    factor_to_id = {
        _expr_text(_primitive_factor(expression)): factor_id
        for factor_id, expression in REQUIRED_FACTOR_EXPRESSIONS.items()
    }
    for record in carrier_records:
        record["factor_id"] = factor_to_id[
            _expr_text(
                _primitive_factor(sp.sympify(record["specialized_square_free_factor"]))
            )
        ]
    carrier_records.sort(key=lambda row: row["factor_id"])
    sector_records = _sector_boundary_binding_records()
    _full_incident, full_critical_matrix = _face_critical_matrix(range(10))
    principal_minor_records = []
    principal_minor_factor_union: set[sp.Expr] = set()
    for size in range(4, 7):
        for subset in itertools.combinations(range(6), size):
            determinant = sp.factor(
                full_critical_matrix.extract(subset, subset).det()
            )
            if determinant == 0:
                raise Phase3H3H4P5PathError(
                    "bordered-Cayley principal-minor cross-check vanished"
                )
            factors = _factor_set(determinant)
            principal_minor_factor_union.update(factors)
            principal_minor_records.append(
                {
                    "subset": list(subset),
                    "size": size,
                    "determinant": _expr_text(determinant),
                    "factors": sorted(_expr_text(factor) for factor in factors),
                }
            )
    if (
        len(principal_minor_records) != 22
        or principal_minor_factor_union != expected_factors
    ):
        raise Phase3H3H4P5PathError(
            "bordered-Cayley principal-minor cross-check changed"
        )
    support_records = [
        {
            "vertex_index": index,
            "vertex_id": LEE_POMERANSKY_VERTEX_IDS[index],
            "exponent": list(LEE_POMERANSKY_EXPONENTS[index]),
            "homogenized_edge": list(LEE_POMERANSKY_HOMOGENIZED_EDGES[index]),
            "coefficient": _expr_text(_face_coefficient(index)),
        }
        for index in range(10)
    ]
    core = {
        "support_vertex_count": 10,
        "support_records_sha256": canonical_json_hash(support_records),
        "support_affine_dimension": 5,
        "H_description_primitive_inequality_count": 12,
        "H_description_records_sha256": canonical_json_hash(h_records),
        "facet_count": len(facets),
        "sorted_facet_vertex_indices_sha256": canonical_json_hash(
            sorted(sorted(facet) for facet in facets)
        ),
        "face_count_including_empty": len(lattice_records),
        "nonempty_face_count": len(nonempty_records),
        "face_f_vector": f_vector,
        "face_lattice_including_empty_sha256": canonical_json_hash(lattice_records),
        "face_lattice_nonempty_sha256": canonical_json_hash(nonempty_records),
        "unit_specialized_face_count": unit_face_count,
        "nonconstant_specialized_face_factor_count": len(carrier_records),
        "full_support_circuit_face_count": circuit_count,
        "forced_zero_coordinate_pyramid_face_count": pyramid_count,
        "seven_point_box_face_count": box_count,
        "full_ten_point_face_count": full_count,
        "dominant_permanent_torus_incidence_component_count": 0,
        "no_face_discriminant_pulls_back_identically_zero": True,
        "homogenized_critical_determinant_nonzero_face_count": determinant_nonzero_count,
        "homogenized_critical_determinant_structural_zero_face_count": determinant_zero_count,
        "all_91_structural_zero_face_saturated_torus_critical_ideals_are_unit": True,
        "structural_zero_face_breakdown": zero_matrix_breakdown,
        "all_face_critical_records_sha256": canonical_json_hash(detailed_faces),
        "specialized_factor_carrier_records_sha256": canonical_json_hash(
            carrier_records
        ),
        "specialized_square_free_factor_union": sorted(
            _expr_text(factor) for factor in carrier_factors
        ),
        "homogenized_determinant_factor_union": sorted(
            _expr_text(factor) for factor in determinant_factor_union
        ),
        "bordered_Cayley_principal_minor_candidate_crosscheck_count": 22,
        "bordered_Cayley_principal_minor_candidate_crosscheck_nonzero_count": 22,
        "bordered_Cayley_principal_minor_candidate_records_sha256": canonical_json_hash(
            principal_minor_records
        ),
        "bordered_Cayley_candidate_factor_union_matches_exact_face_proof": True,
        "bordered_Cayley_candidate_used_as_proof": False,
        "generic_zero_mass_n_gon_conjecture_used": False,
        "fixed_massless_simplex_boundary_stratum_count": 10,
        "sector_chart_binding_records_sha256": canonical_json_hash(sector_records),
        "five_sector_charts_cover_each_singleton_once_and_adjacent_pair_twice": True,
    }
    return {
        **core,
        "specialized_principal_A_face_certificate_root_sha256": canonical_json_hash(
            core
        ),
        "_face_records": detailed_faces,
        "_factor_carrier_records": carrier_records,
        "_sector_binding_records": sector_records,
    }


def _structural_minor_record(matrix: sp.Matrix, subset: tuple[int, ...]) -> dict[str, Any]:
    minor = matrix.extract(subset, subset)
    exact_nullspace = minor.nullspace()
    exact_rank = int(minor.rank())
    coordinate_present = [
        any(sp.cancel(vector[index]) != 0 for vector in exact_nullspace)
        for index in range(len(subset))
    ]
    # Over the infinite rational-function field, a generic linear combination
    # of kernel vectors has full support iff no coordinate vanishes on the
    # whole kernel.  This is an exact support test, not a sampled rank claim.
    full_support_kernel_possible = bool(exact_nullspace) and all(coordinate_present)
    numeric = minor.subs(
        dict(zip(INVARIANT_SYMBOLS, (2, 3, 5, 7, 11), strict=True))
    )
    return {
        "exact_rational_function_rank": exact_rank,
        "exact_rational_function_nullity": len(exact_nullspace),
        "exact_kernel_coordinate_support": coordinate_present,
        "exact_kernel_basis": [
            [_expr_text(value) for value in vector] for vector in exact_nullspace
        ],
        "generic_rank_witness": int(numeric.rank()),
        "generic_nullity_witness": len(numeric.nullspace()),
        "full_support_kernel_possible": full_support_kernel_possible,
        "classification": (
            "fixed_massless_boundary_stratum_sector_controlled"
            if full_support_kernel_possible
            else "determinant_identity_without_full_active_support_kernel"
        ),
    }


def derive_landau_factor_inventory() -> dict[str, Any]:
    """Derive every first- and second-type principal-minor factor in process."""

    cayley = _cayley_matrix()
    singleton_records = [
        {
            "active_subset_one_based": [index + 1],
            "size": 1,
            "Cayley_determinant": _expr_text(cayley[index, index]),
            "classification": "fixed_massless_scaleless_singleton_sector_boundary",
            "new_kinematic_discriminant_factor": False,
        }
        for index in range(5)
    ]
    symanzik = -sum(
        value * ALPHAS[left] * ALPHAS[right]
        for (left, right), value in {
            (0, 2): S12,
            (1, 3): S23,
            (2, 4): S34,
            (0, 3): S45,
            (1, 4): S51,
        }.items()
    )
    symanzik_residual = sp.expand(
        symanzik + (sp.Matrix(ALPHAS).T * cayley * sp.Matrix(ALPHAS))[0] / 2
    )
    if symanzik_residual != 0:
        raise Phase3H3H4P5PathError("Symanzik/Cayley identity failed")
    cayley_records = []
    cayley_factors: set[sp.Expr] = set()
    for size in range(2, 6):
        for subset in itertools.combinations(range(5), size):
            determinant = sp.factor(cayley.extract(subset, subset).det())
            record = {
                "active_subset_one_based": [index + 1 for index in subset],
                "size": size,
                "determinant": _expr_text(determinant),
                "identically_zero": determinant == 0,
            }
            if determinant == 0:
                record["structural_zero_audit"] = _structural_minor_record(
                    cayley, subset
                )
            else:
                factors = _factor_set(determinant)
                cayley_factors.update(factors)
                record["irreducible_factors"] = sorted(_expr_text(f) for f in factors)
            cayley_records.append(record)
    gram_records = []
    gram_factors: set[sp.Expr] = set()
    for size in range(2, 6):
        for subset in itertools.combinations(range(5), size):
            reference_determinants = [
                sp.factor(_chord_difference_gram(cayley, subset, reference).det())
                for reference in subset
            ]
            determinant = reference_determinants[0]
            if any(
                sp.expand(candidate - determinant) != 0
                for candidate in reference_determinants[1:]
            ):
                raise Phase3H3H4P5PathError(
                    "chord-subdiagram Gram reference independence failed"
                )
            cayley_submatrix = cayley.extract(subset, subset)
            bordered_cayley = cayley_submatrix.row_join(
                sp.ones(size, 1)
            ).col_join(sp.ones(1, size).row_join(sp.zeros(1)))
            bordered_determinant = sp.factor(bordered_cayley.det())
            if sp.expand(bordered_determinant - (-1) ** size * determinant) != 0:
                raise Phase3H3H4P5PathError(
                    "bordered-Cayley/chord-Gram identity failed"
                )
            factors = _factor_set(determinant)
            gram_factors.update(factors)
            gram_records.append(
                {
                    "active_chord_subset_one_based": [
                        index + 1 for index in subset
                    ],
                    "size": size,
                    "difference_vector_count": size - 1,
                    "all_reference_choices_equal": True,
                    "bordered_Cayley_determinant": _expr_text(
                        bordered_determinant
                    ),
                    "bordered_Cayley_equals_minus_one_power_size_times_Gram": True,
                    "determinant": _expr_text(determinant),
                    "identically_zero": determinant == 0,
                    "irreducible_factors": sorted(_expr_text(f) for f in factors),
                }
            )
    expected_factors = {_primitive_factor(value) for value in REQUIRED_FACTOR_EXPRESSIONS.values()}
    derived_factors = cayley_factors | gram_factors
    specialized_face_certificate = (
        derive_specialized_p5_principal_a_face_certificate()
    )
    specialized_face_factors = {
        _primitive_factor(sp.sympify(expression))
        for expression in specialized_face_certificate[
            "specialized_square_free_factor_union"
        ]
    }
    structural_records = [
        record["structural_zero_audit"]
        for record in cayley_records
        if record["identically_zero"]
    ]
    core = {
        "Symanzik_F": _expr_text(symanzik),
        "Symanzik_equals_minus_half_alpha_C_alpha": True,
        "cayley_matrix": [[_expr_text(value) for value in row] for row in cayley.tolist()],
        "singleton_scaleless_stratum_count": len(singleton_records),
        "singleton_scaleless_records_sha256": canonical_json_hash(
            singleton_records
        ),
        "all_singletons_fixed_massless_scaleless_sector_boundaries": True,
        "cayley_active_subset_count": len(cayley_records),
        "cayley_structural_zero_minor_count": sum(
            record["identically_zero"] for record in cayley_records
        ),
        "cayley_fixed_massless_boundary_stratum_count": sum(
            record["full_support_kernel_possible"] for record in structural_records
        ),
        "cayley_no_full_active_support_structural_identity_count": sum(
            not record["full_support_kernel_possible"]
            for record in structural_records
        ),
        "cayley_records_sha256": canonical_json_hash(cayley_records),
        "second_type_chord_subdiagram_Gram_count": len(gram_records),
        "second_type_structural_zero_Gram_count": sum(
            record["identically_zero"] for record in gram_records
        ),
        "second_type_all_reference_choices_equal": all(
            record["all_reference_choices_equal"] for record in gram_records
        ),
        "second_type_bordered_Cayley_chord_Gram_identity_exact": all(
            record[
                "bordered_Cayley_equals_minus_one_power_size_times_Gram"
            ]
            for record in gram_records
        ),
        "second_type_chord_Gram_records_sha256": canonical_json_hash(gram_records),
        "required_factor_expressions": {
            factor_id: _expr_text(expression)
            for factor_id, expression in REQUIRED_FACTOR_EXPRESSIONS.items()
        },
        "derived_factor_expressions": sorted(_expr_text(f) for f in derived_factors),
        "all_nonstructural_principal_minor_factors_covered": (
            derived_factors == expected_factors
        ),
        "specialized_principal_A_face_certificate_root_sha256": specialized_face_certificate[
            "specialized_principal_A_face_certificate_root_sha256"
        ],
        "specialized_principal_A_nonempty_face_count": specialized_face_certificate[
            "nonempty_face_count"
        ],
        "specialized_principal_A_unit_face_count": specialized_face_certificate[
            "unit_specialized_face_count"
        ],
        "specialized_principal_A_nonconstant_factor_carrier_count": specialized_face_certificate[
            "nonconstant_specialized_face_factor_count"
        ],
        "specialized_principal_A_factor_union": specialized_face_certificate[
            "specialized_square_free_factor_union"
        ],
        "specialized_principal_A_factor_union_is_complete": specialized_face_factors
        == expected_factors,
        "generic_zero_mass_n_gon_conjecture_used": False,
        "first_type_all_active_subsets_enumerated": len(cayley_records) == 26,
        "second_type_all_active_chord_subsets_enumerated": len(gram_records) == 26,
        "structural_massless_boundary_strata_require_sector_control": True,
    }
    assert_landau_inventory_complete(core)
    return {
        **core,
        "landau_factor_inventory_root_sha256": canonical_json_hash(core),
        "_factor_expressions": dict(REQUIRED_FACTOR_EXPRESSIONS),
        "_cayley_records": cayley_records,
        "_gram_records": gram_records,
        "_specialized_face_certificate": specialized_face_certificate,
    }


def assert_landau_inventory_complete(inventory: Mapping[str, Any]) -> None:
    """Fail closed if any active subset or derived discriminant factor is absent."""

    expected_required = {
        factor_id: _expr_text(expression)
        for factor_id, expression in REQUIRED_FACTOR_EXPRESSIONS.items()
    }
    expected_derived = sorted(
        _expr_text(_primitive_factor(expression))
        for expression in REQUIRED_FACTOR_EXPRESSIONS.values()
    )
    if (
        inventory.get("Symanzik_F")
        != _expr_text(
            -S12 * ALPHAS[0] * ALPHAS[2]
            - S23 * ALPHAS[1] * ALPHAS[3]
            - S34 * ALPHAS[2] * ALPHAS[4]
            - S45 * ALPHAS[0] * ALPHAS[3]
            - S51 * ALPHAS[1] * ALPHAS[4]
        )
        or inventory.get("Symanzik_equals_minus_half_alpha_C_alpha") is not True
        or inventory.get("cayley_matrix")
        != [[_expr_text(value) for value in row] for row in _cayley_matrix().tolist()]
        or inventory.get("singleton_scaleless_stratum_count") != 5
        or inventory.get(
            "all_singletons_fixed_massless_scaleless_sector_boundaries"
        )
        is not True
        or inventory.get("cayley_active_subset_count") != 26
        or inventory.get("cayley_structural_zero_minor_count") != 15
        or inventory.get("cayley_fixed_massless_boundary_stratum_count") != 5
        or inventory.get(
            "cayley_no_full_active_support_structural_identity_count"
        )
        != 10
        or inventory.get("second_type_chord_subdiagram_Gram_count") != 26
        or inventory.get("second_type_structural_zero_Gram_count") != 5
        or inventory.get("second_type_all_reference_choices_equal") is not True
        or inventory.get(
            "second_type_bordered_Cayley_chord_Gram_identity_exact"
        )
        is not True
        or inventory.get("all_nonstructural_principal_minor_factors_covered")
        is not True
        or not _is_sha256(
            inventory.get(
                "specialized_principal_A_face_certificate_root_sha256"
            )
        )
        or inventory.get("specialized_principal_A_nonempty_face_count") != 153
        or inventory.get("specialized_principal_A_unit_face_count") != 137
        or inventory.get(
            "specialized_principal_A_nonconstant_factor_carrier_count"
        )
        != 16
        or inventory.get("specialized_principal_A_factor_union")
        != expected_derived
        or inventory.get("specialized_principal_A_factor_union_is_complete")
        is not True
        or inventory.get("generic_zero_mass_n_gon_conjecture_used") is not False
        or inventory.get("first_type_all_active_subsets_enumerated") is not True
        or inventory.get("second_type_all_active_chord_subsets_enumerated")
        is not True
        or inventory.get("required_factor_expressions") != expected_required
        or inventory.get("derived_factor_expressions") != expected_derived
        or inventory.get("structural_massless_boundary_strata_require_sector_control")
        is not True
    ):
        raise Phase3H3H4P5PathError(COMPLETENESS_BLOCKER_STATUS)


def _poly_payload(poly: sp.Poly) -> dict[str, Any]:
    if poly.is_zero:
        return {"degree": -1, "coefficients_descending": []}
    return {
        "degree": int(poly.degree()),
        "coefficients_descending": [_fraction_text(value) for value in poly.all_coeffs()],
    }


def _complex_payload(value: sp.Expr) -> dict[str, str]:
    real, imaginary = sp.expand(value).as_real_imag()
    return {"re": _fraction_text(real), "im": _fraction_text(imaginary)}


def exact_path_factor_record(
    factor_id: str, expression: sp.Expr, substitutions: Mapping[sp.Symbol, sp.Expr]
) -> dict[str, Any]:
    path_expression = sp.expand(expression.subs(substitutions))
    real, imaginary = path_expression.as_real_imag()
    real_poly = sp.Poly(real, X, domain=sp.QQ)
    imaginary_poly = sp.Poly(imaginary, X, domain=sp.QQ)
    if real_poly.is_zero and imaginary_poly.is_zero:
        raise Phase3H3H4P5PathError(f"{PATH_BLOCKER_STATUS}: {factor_id}")
    gcd = sp.gcd(real_poly, imaginary_poly).monic()
    endpoint0 = sp.expand(path_expression.subs(X, 0))
    endpoint1 = sp.expand(path_expression.subs(X, 1))
    passed = gcd.degree() == 0 and endpoint0 != 0 and endpoint1 != 0
    core = {
        "factor_id": factor_id,
        "factor_expression": _expr_text(expression),
        "real": _poly_payload(real_poly),
        "imaginary": _poly_payload(imaginary_poly),
        "monic_gcd": _poly_payload(gcd),
        "endpoint_x0": _complex_payload(endpoint0),
        "endpoint_x1": _complex_payload(endpoint1),
        "real_imaginary_have_no_common_complex_root": gcd.degree() == 0,
        "endpoints_nonzero": endpoint0 != 0 and endpoint1 != 0,
        "therefore_no_zero_for_real_x_in_closed_interval": passed,
    }
    if not passed:
        raise Phase3H3H4P5PathError(f"{PATH_BLOCKER_STATUS}: {factor_id}")
    return {**core, "path_factor_record_sha256": canonical_json_hash(core)}


def _path_substitutions(
    origin: Sequence[Any], target: Sequence[Any], eta: Sequence[Any]
) -> dict[sp.Symbol, sp.Expr]:
    if not len(origin) == len(target) == len(eta) == 5:
        raise Phase3H3H4P5PathError("path coordinate count changed")
    return {
        symbol: (1 - X) * sp.Rational(left)
        + X * sp.Rational(right)
        + sp.I * sp.Rational(lift) * X * (1 - X)
        for symbol, left, right, lift in zip(
            INVARIANT_SYMBOLS, origin, target, eta, strict=True
        )
    }


def _path_record(
    *,
    path_id: str,
    point_class: str,
    origin: Sequence[Any],
    target: Sequence[Any],
    eta: Sequence[Any],
    factors: Mapping[str, sp.Expr],
    upstream_path_sha256: str | None,
) -> dict[str, Any]:
    if any(sp.Rational(value) >= 0 for value in origin):
        raise Phase3H3H4P5PathError("path origin left all-negative Euclidean region")
    if any(sp.Rational(value) <= 0 for value in eta):
        raise Phase3H3H4P5PathError("path lost common positive imaginary lift")
    substitutions = _path_substitutions(origin, target, eta)
    factor_records = [
        exact_path_factor_record(factor_id, expression, substitutions)
        for factor_id, expression in factors.items()
    ]
    core = {
        "path_id": path_id,
        "point_class": point_class,
        "formula": "z_i(x)=(1-x)*E_i+x*T_i+i*eta_i*x*(1-x)",
        "Euclidean_origin": [_fraction_text(value) for value in origin],
        "target_endpoint": [_fraction_text(value) for value in target],
        "imaginary_lift_eta": [_fraction_text(value) for value in eta],
        "origin_is_all_negative_Euclidean": True,
        "all_adjacent_imaginary_lifts_strictly_positive_on_open_path": True,
        "open_path_Symanzik_imaginary_part_has_fixed_sign_off_structural_strata": True,
        "upstream_path_sha256": upstream_path_sha256,
        "factor_count": len(factor_records),
        "factor_records_sha256": canonical_json_hash(factor_records),
        "all_required_Landau_factors_nonzero_on_closed_path": True,
        "Delta5_sqrt_sheet_transport_nonsingular": True,
    }
    return {**core, "path_root_sha256": canonical_json_hash(core)}


def _artifact_path(artifact_type: str, digest: str, root: str) -> Path:
    return ROOT / root / artifact_type / f"{digest}.json"


def _materialize_path_inputs(
    spec: Mapping[str, Any], factors: Mapping[str, sp.Expr]
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    reader_spec, _raw, _scientific = reader.load_spec(
        ROOT / spec["source_pins"]["reader_spec_path"]
    )
    adapter = reader.materialize_frozen_profile_adapter(reader_spec)
    artifacts = spec["artifact_inputs"]
    selection = read_artifact(
        ROOT / artifacts["selection_path"],
        expected_content_hash=artifacts["selection_content_hash"],
    )
    physical_certificate = read_artifact(
        _artifact_path(
            "Phase3H1H4Physical2to3PlusI0Path",
            artifacts["physical_certificate_hash"],
            artifacts["physical_root"],
        ),
        expected_content_hash=artifacts["physical_certificate_hash"],
    )
    physical_clean = read_artifact(
        _artifact_path(
            "Phase3H1H4Physical2to3PlusI0PathCleanReplay",
            artifacts["physical_clean_hash"],
            artifacts["physical_root"],
        ),
        expected_content_hash=artifacts["physical_clean_hash"],
    )
    if (
        selection.get("artifact_type")
        != "Phase3H1H4ValidationProtocolSelection"
        or selection.get("spec_hash") != artifacts["selection_spec_hash"]
        or physical_certificate.get("artifact_type")
        != "Phase3H1H4Physical2to3PlusI0Path"
        or physical_certificate.get("spec_hash") != artifacts["physical_spec_hash"]
        or physical_certificate["payload"].get("accepted_selection_sha256")
        != artifacts["selection_content_hash"]
        or physical_certificate["payload"].get("point_sha256s")
        != artifacts["physical_point_hashes"]
        or physical_clean.get("artifact_type")
        != "Phase3H1H4Physical2to3PlusI0PathCleanReplay"
        or physical_clean.get("spec_hash") != artifacts["physical_spec_hash"]
        or physical_clean["payload"].get("certificate_sha256")
        != artifacts["physical_certificate_hash"]
        or physical_clean["payload"].get("point_sha256s")
        != artifacts["physical_point_hashes"]
        or physical_clean["payload"].get("byte_identical_live_scientific_rebuild")
        is not True
    ):
        raise Phase3H3H4P5PathError("selection/physical certificate lineage changed")
    base_points = selection["payload"]["complex_generic_quota"]["base_points"]
    if [row["point_id"] for row in base_points] != [
        point["point_id"] for point in adapter["point_records"][:5]
    ]:
        raise Phase3H3H4P5PathError("selection base-point order changed")
    complex_paths = []
    for point in adapter["point_records"][:5]:
        target = [point["adjacent_invariants"][name] for name in INVARIANT_NAMES]
        complex_paths.append(
            _path_record(
                path_id=f"complex_path_{point['point_id']}",
                point_class="complex_base",
                origin=COMPLEX_EUCLIDEAN_ORIGIN,
                target=target,
                eta=COMPLEX_IMAGINARY_LIFT,
                factors=factors,
                upstream_path_sha256=None,
            )
        )
    physical_paths = []
    for digest, point in zip(
        artifacts["physical_point_hashes"],
        adapter["point_records"][7:],
        strict=True,
    ):
        artifact = read_artifact(
            _artifact_path(
                "Phase3H1H4Physical2to3PlusI0PathPoint",
                digest,
                artifacts["physical_root"],
            ),
            expected_content_hash=digest,
        )
        upstream = artifact["payload"]["plus_i0_path"]
        upstream_root = canonical_json_hash(upstream)
        if (
            artifact.get("artifact_type")
            != "Phase3H1H4Physical2to3PlusI0PathPoint"
            or artifact.get("spec_hash") != artifacts["physical_spec_hash"]
            or artifact.get("upstream_hashes")
            != [artifacts["selection_content_hash"]]
            or artifact["payload"]["point"].get("request_id") != point["point_id"]
            or point.get("source_artifact_sha256") != digest
            or point.get("plus_i0_path_sha256") != upstream_root
            or upstream.get("formula")
            != "z_i(x)=(1-x)*E_i+x*P_i+i*eta_i*x*(1-x)"
            or upstream.get("adjacent_invariant_order") != list(INVARIANT_NAMES)
            or upstream.get(
                "adjacent_imaginary_parts_positive_for_0_lt_x_lt_1"
            )
            is not True
            or upstream.get("x_to_1_minus_is_positive_i0_for_each_adjacent_invariant")
            is not True
        ):
            raise Phase3H3H4P5PathError("physical path formula changed")
        target = [point["adjacent_invariants"][name] for name in INVARIANT_NAMES]
        if [sp.Rational(value) for value in upstream["physical_endpoint"]] != [
            sp.Rational(value) for value in target
        ]:
            raise Phase3H3H4P5PathError("physical endpoint binding changed")
        physical_paths.append(
            _path_record(
                path_id=f"physical_path_{point['point_id']}",
                point_class="physical_2to3_plus_i0_boundary",
                origin=upstream["Euclidean_origin"],
                target=target,
                eta=upstream["imaginary_lift_eta"],
                factors=factors,
                upstream_path_sha256=upstream_root,
            )
        )
    return adapter, complex_paths, physical_paths


def _parity_reuse(adapter: Mapping[str, Any], complex_paths: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    by_id = {point["point_id"]: point for point in adapter["point_records"][:5]}
    path_by_base = {
        path["path_id"].removeprefix("complex_path_"): path for path in complex_paths
    }
    records = []
    for point in adapter["point_records"][5:7]:
        base_id = point["parity_of"]
        base = by_id.get(base_id)
        if (
            base is None
            or point["adjacent_invariants"] != base["adjacent_invariants"]
            or sp.Rational(point["tr5"]["re"]) != -sp.Rational(base["tr5"]["re"])
            or point["tr5"]["im"] != "0"
            or base["tr5"]["im"] != "0"
        ):
            raise Phase3H3H4P5PathError("parity path reuse audit failed")
        records.append(
            {
                "parity_point_id": point["point_id"],
                "base_point_id": base_id,
                "reused_scalar_path_root_sha256": path_by_base[base_id][
                    "path_root_sha256"
                ],
                "adjacent_invariants_identical": True,
                "tr5_sheet_sign_flipped": True,
                "Delta5_path_nonzero": True,
            }
        )
    core = {
        "parity_reuse_count": len(records),
        "records_sha256": canonical_json_hash(records),
        "scalar_P5_depends_only_on_invariants_not_parity_sheet_sign": True,
    }
    if len(records) != 2:
        raise Phase3H3H4P5PathError("parity reuse count changed")
    return {**core, "parity_reuse_root_sha256": canonical_json_hash(core)}


def _load_holomorphy_evidence(spec: Mapping[str, Any]) -> dict[str, Any]:
    pins = spec["source_pins"]
    theorem = read_artifact(
        ROOT / pins["p5_conditional_theorem_path"],
        expected_content_hash="ed71ad19b09450f33f6c09ef3181b309d8a3f2e87776323637b7603eff12a554",
    )
    holomorphy = read_artifact(
        ROOT / pins["p5_holomorphy_path"],
        expected_content_hash="773dbd35f052b7b075861ef6f35f86c535b3c9034afbc820d4c034d7c88d19a5",
    )
    charts = holomorphy["payload"]["primary_chart_proof"]["charts"]
    chart_supports = [
        [term["support"] for term in chart["polynomial_supports"]]
        for chart in charts
    ]
    sector_binding_records = _sector_boundary_binding_records()
    chart_by_root = {chart["chart_root"]: chart for chart in charts}
    sector_binding_matches = all(
        sorted(
            sorted(support)
            for support in chart_by_root[record["chart_root"]]["exact_lp_dual"][
                "partition_supports"
            ]
        )
        == record["exact_LP_dual_partition_supports"]
        and chart_by_root[record["chart_root"]]["epsilon0_exponent_margin"]
        == record["epsilon0_exponent_margin"]
        for record in sector_binding_records
    )
    if (
        theorem["payload"].get("status") != "CONDITIONAL_THEOREM_VERIFIED"
        or holomorphy["payload"].get("status")
        != "P5_6_MINUS_2EPS_HOLOMORPHIC_AT_EPSILON_ZERO_GENERIC_EUCLIDEAN"
        or holomorphy["payload"]["analyticity"].get("absolute_convergence_strip")
        != "-2<Re(epsilon)<1"
        or len(charts) != 5
        or any(chart.get("epsilon0_exponent_margin") != "1/3" for chart in charts)
        or any(len(supports) != 5 for supports in chart_supports)
        or set(chart_by_root) != set(range(5))
        or not sector_binding_matches
        or holomorphy["payload"]["primary_chart_proof"][
            "elementary_integrability_reduction"
        ].get("ir_condition")
        != "Re(epsilon)<1"
        or holomorphy["payload"]["analyticity"].get(
            "gamma_prefactor_holomorphic_in_strip"
        )
        is not True
        or holomorphy["payload"]["proof_boundary"].get(
            "non_euclidean_continuation_claimed"
        )
        is not False
    ):
        raise Phase3H3H4P5PathError("P5 holomorphy evidence changed")
    return {
        "conditional_theorem_content_hash": theorem["content_hash"],
        "Euclidean_holomorphy_content_hash": holomorphy["content_hash"],
        "absolute_convergence_strip": "-2<Re(epsilon)<1",
        "five_sector_chart_epsilon0_margin": "1/3",
        "five_chart_monomial_supports_sha256": canonical_json_hash(
            chart_supports
        ),
        "sector_chart_binding_records_sha256": canonical_json_hash(
            sector_binding_records
        ),
        "five_sector_charts_cover_fixed_singleton_and_adjacent_pair_strata": True,
        "sector_Newton_supports_are_kinematic_coefficient_independent": True,
        "sector_IR_integrability_condition": "Re(epsilon)<1",
        "gamma_prefactor_holomorphic_in_strip": True,
        "upstream_non_euclidean_continuation_claimed": False,
    }


def _normalization_audit(spec: Mapping[str, Any]) -> dict[str, Any]:
    pins = spec["source_pins"]
    scalar = read_artifact(
        ROOT / pins["scalar_certificate_path"],
        expected_content_hash="e05b3dc05cfba9f299d0b78dd5e597d30da70ca2d4f9ac2e2065924b9e7ec606",
    )
    conventions = yaml.safe_load((ROOT / pins["conventions_spec_path"]).read_text())
    normalization = scalar["payload"]["normalization"]
    dimensional = conventions["dimensional_regularization"]
    bridge = dimensional["bridge"]
    epsilon = sp.Symbol("epsilon")
    r_gamma = (
        sp.gamma(1 + epsilon)
        * sp.gamma(1 - epsilon) ** 2
        / sp.gamma(1 - 2 * epsilon)
    )
    c_gamma = (
        (4 * sp.pi) ** epsilon
        * sp.gamma(1 + epsilon)
        * sp.gamma(1 - epsilon) ** 2
        / (16 * sp.pi**2 * sp.gamma(1 - 2 * epsilon))
    )
    if (
        normalization.get("normalization_id") != "qcdloop_native_rGamma_divided"
        or normalization.get("integral_basis_bridge")
        != "I_n^normalized_i_pi_D_over_2=rGamma*I_n^QCDLoop"
        or sp.limit(r_gamma, epsilon, 0) != 1
        or sp.limit(c_gamma, epsilon, 0) != 1 / (16 * sp.pi**2)
        or dimensional.get("regulator") != "D=4-2*epsilon"
        or dimensional["schemes"].get("FDH")
        != "D_loop=4-2*epsilon; D_spin=4"
        or dimensional["schemes"].get("HV")
        != "D_loop=4-2*epsilon; D_spin=4-2*epsilon"
        or "A_n^(1,MSbar,FDH)=A_n^(1,bare,FDH)-" not in bridge["bare_to_msbar"]
        or "A_n^(1,HV)=A_n^(1,FDH)-" not in bridge["fdh_to_hv"]
    ):
        raise Phase3H3H4P5PathError("epsilon normalization audit changed")
    core = {
        "scalar_certificate_content_hash": scalar["content_hash"],
        "normalization_id": "qcdloop_native_rGamma_divided",
        "rGamma_limit_epsilon0": "1",
        "cGamma_limit_epsilon0": "1/(16*pi^2)",
        "dimension_substitution": "d=D_loop=4-2*epsilon",
        "d_minus_4_equals_minus_2_epsilon": True,
        "FDH_and_HV_share_D_loop_substitution": True,
        "rGamma_and_cGamma_holomorphic_nonzero_at_epsilon0": True,
        "MSbar_and_FDH_HV_bridges_are_additive_not_inverse_epsilon_multipliers_of_P5": True,
        "external_inverse_epsilon_multiplication_of_P5": False,
    }
    return {**core, "normalization_root_sha256": canonical_json_hash(core)}


def _run_affine_valuation_replay(
    spec: Mapping[str, Any], *, source_workers: int, reader_workers: int, cache_entries: int
) -> tuple[dict[str, Any], dict[str, Any], list[Mapping[str, Any]]]:
    run = affine.run_phase3_h3_h4_affine_u_hv_source_mi_no_store(
        ROOT / spec["source_pins"]["affine_spec_path"],
        source_workers=source_workers,
        reader_workers=reader_workers,
        cache_entries=cache_entries,
    )
    predecessor = spec["registered_affine_predecessor"]
    if (
        run.get("ok") is not True
        or run.get("registration_state") != "REGISTERED_NO_STORE"
        or run.get("stage_spec_scientific_sha256")
        != predecessor["scientific_spec_sha256"]
        or run.get("ordered_profile_P5_Dplus2_d4_valuation_audits_sha256")
        != predecessor["P5_valuation_audit_root_sha256"]
        or run.get("input_snapshots_sha256") != predecessor["input_snapshots_sha256"]
        or run.get("no_store_total_root_sha256") != predecessor["total_root_sha256"]
    ):
        raise Phase3H3H4P5PathError("registered affine valuation replay failed")
    profiles = run["profile_affine_HV_MI_summaries"]
    audits = [profile["P5_Dplus2_d4_valuation_audit"] for profile in profiles]
    if (
        len(audits) != 24
        or canonical_json_hash(audits)
        != predecessor["P5_valuation_audit_root_sha256"]
        or any(
            audit["FDH_u2_d_minus_4_valuation"] < 1
            or audit["HV_d_minus_4_valuation"] < 1
            for audit in audits
        )
    ):
        raise Phase3H3H4P5PathError("actual P5 coefficient valuation failed")
    core = {
        "profile_count": 24,
        "scheme_count_per_profile": 2,
        "actual_coefficient_audit_root_sha256": canonical_json_hash(audits),
        "minimum_FDH_d_minus_4_valuation": min(
            audit["FDH_u2_d_minus_4_valuation"] for audit in audits
        ),
        "minimum_HV_d_minus_4_valuation": min(
            audit["HV_d_minus_4_valuation"] for audit in audits
        ),
        "d_minus_4_equals_minus_2_epsilon_consumed": True,
        "all_48_profile_scheme_coefficients_are_O_epsilon": True,
    }
    return run, {**core, "P5_valuation_composition_root_sha256": canonical_json_hash(core)}, profiles


def prove_relative_cycle_joint_epsilon_holomorphy(
    *,
    inventory: Mapping[str, Any],
    unique_paths: Sequence[Mapping[str, Any]],
    holomorphy: Mapping[str, Any],
    theorem_contract: Mapping[str, Any],
) -> dict[str, Any]:
    """Compose the Landau audit with relative-cycle and sector isotopy.

    The direct specialized face calculation supplies the actual principal-A
    divisor without a generic zero-mass formula.  The pinned proved
    Euler--Mellin/GKZ theorem then supplies multivalued analytic continuation
    and meromorphy in epsilon off that divisor.  Exact sector charts supply the
    initial Euclidean epsilon-holomorphic germ.
    """

    assert_landau_inventory_complete(inventory)
    face_certificate = inventory.get("_specialized_face_certificate")
    if not isinstance(face_certificate, Mapping):
        raise Phase3H3H4P5PathError(COMPLETENESS_BLOCKER_STATUS)
    face_public_core = {
        key: value
        for key, value in face_certificate.items()
        if not key.startswith("_")
        and key != "specialized_principal_A_face_certificate_root_sha256"
    }
    specialized_face_gate = (
        canonical_json_hash(face_public_core)
        == face_certificate.get(
            "specialized_principal_A_face_certificate_root_sha256"
        )
        == inventory.get("specialized_principal_A_face_certificate_root_sha256")
        and face_certificate.get("nonempty_face_count") == 153
        and face_certificate.get("unit_specialized_face_count") == 137
        and face_certificate.get("nonconstant_specialized_face_factor_count")
        == 16
        and face_certificate.get(
            "all_91_structural_zero_face_saturated_torus_critical_ideals_are_unit"
        )
        is True
        and face_certificate.get("dominant_permanent_torus_incidence_component_count")
        == 0
        and face_certificate.get("generic_zero_mass_n_gon_conjecture_used")
        is False
        and face_certificate.get("sector_chart_binding_records_sha256")
        == holomorphy.get("sector_chart_binding_records_sha256")
    )
    expected_theorem = {
        **RELATIVE_CYCLE_THEOREM_STATEMENT,
        "theorem_statement_sha256": RELATIVE_CYCLE_THEOREM_STATEMENT_SHA256,
        "external_leg_principal_minor_substitution_forbidden": True,
        "upstream_non_euclidean_claim_may_not_be_promoted_without_this_theorem": True,
    }
    theorem_gate = dict(theorem_contract) == expected_theorem
    U = sp.Add(*ALPHAS)
    F = -sum(
        value * ALPHAS[left] * ALPHAS[right]
        for (left, right), value in {
            (0, 2): S12,
            (1, 3): S23,
            (2, 4): S34,
            (0, 3): S45,
            (1, 4): S51,
        }.items()
    )
    G = sp.expand(U + F)
    graph_polynomial_gate = (
        _expr_text(F) == inventory.get("Symanzik_F")
        and len(sp.Poly(G, *ALPHAS).terms()) == 10
    )
    path_gate = (
        len(unique_paths) == 10
        and sum(path.get("point_class") == "complex_base" for path in unique_paths)
        == 5
        and sum(
            path.get("point_class") == "physical_2to3_plus_i0_boundary"
            for path in unique_paths
        )
        == 5
        and all(
            path.get("factor_count") == len(REQUIRED_FACTOR_EXPRESSIONS)
            and path.get("all_required_Landau_factors_nonzero_on_closed_path")
            is True
            and path.get("origin_is_all_negative_Euclidean") is True
            and path.get(
                "all_adjacent_imaginary_lifts_strictly_positive_on_open_path"
            )
            is True
            and path.get(
                "open_path_Symanzik_imaginary_part_has_fixed_sign_off_structural_strata"
            )
            is True
            for path in unique_paths
        )
    )
    Euclidean_gate = (
        holomorphy.get("absolute_convergence_strip") == "-2<Re(epsilon)<1"
        and holomorphy.get("five_sector_chart_epsilon0_margin") == "1/3"
        and holomorphy.get(
            "sector_Newton_supports_are_kinematic_coefficient_independent"
        )
        is True
        and holomorphy.get("sector_IR_integrability_condition")
        == "Re(epsilon)<1"
        and holomorphy.get("gamma_prefactor_holomorphic_in_strip") is True
        and holomorphy.get(
            "five_sector_charts_cover_fixed_singleton_and_adjacent_pair_strata"
        )
        is True
        and holomorphy.get("upstream_non_euclidean_continuation_claimed") is False
    )
    if not theorem_gate or not graph_polynomial_gate or not specialized_face_gate:
        raise Phase3H3H4P5PathError(COMPLETENESS_BLOCKER_STATUS)
    if not path_gate:
        raise Phase3H3H4P5PathError(PATH_BLOCKER_STATUS)
    if not Euclidean_gate:
        raise Phase3H3H4P5PathError(COMPLETENESS_BLOCKER_STATUS)
    core = {
        "theorem_id": theorem_contract["theorem_id"],
        "theorem_statement_sha256": theorem_contract[
            "theorem_statement_sha256"
        ],
        "continuation_primary_source": theorem_contract[
            "continuation_primary_source"
        ],
        "continuation_primary_pdf_sha256": theorem_contract[
            "continuation_primary_pdf_sha256"
        ],
        "zero_mass_generic_formula_risk_source": theorem_contract[
            "zero_mass_generic_formula_risk_source"
        ],
        "Lee_Pomeransky_U": _expr_text(U),
        "Lee_Pomeransky_F": _expr_text(F),
        "Lee_Pomeransky_G": _expr_text(G),
        "Lee_Pomeransky_G_monomial_count": 10,
        "specialized_principal_A_face_certificate_root_sha256": face_certificate[
            "specialized_principal_A_face_certificate_root_sha256"
        ],
        "specialized_Newton_nonempty_face_count": 153,
        "specialized_unit_face_count": 137,
        "specialized_nonconstant_factor_carrier_count": 16,
        "all_specialized_face_torus_critical_ideals_classified_exactly": True,
        "dominant_permanent_torus_incidence_component_count": 0,
        "generic_zero_mass_n_gon_conjecture_used": False,
        "principal_A_face_factorization_theorem_applied_to_exact_specialized_faces": True,
        "Symanzik_incidence_stratified_by_active_Feynman_parameters": True,
        "five_singleton_scaleless_strata_explicitly_sector_resolved": True,
        "five_adjacent_massless_pair_strata_explicitly_sector_resolved": True,
        "ten_structural_Cayley_identities_have_no_full_active_support_kernel": True,
        "Cayley_and_bordered_Cayley_minors_used_only_as_independent_candidate_crosscheck": True,
        "generic_Cayley_minor_formula_used_as_specialized_completeness_proof": False,
        "external_leg_principal_minor_substitution_used": False,
        "complete_first_and_second_type_Landau_factor_inventory": True,
        "landau_factor_inventory_root_sha256": inventory[
            "landau_factor_inventory_root_sha256"
        ],
        "all_ten_unique_paths_avoid_complete_discriminant": True,
        "ordered_unique_path_roots_sha256": canonical_json_hash(
            [path["path_root_sha256"] for path in unique_paths]
        ),
        "open_path_common_sign_imaginary_Symanzik_excludes_unresolved_real_cycle_crossings": True,
        "real_oriented_blowup_of_fixed_strata_has_five_pinned_sector_charts": True,
        "fixed_massless_singleton_strata_covered_once": True,
        "fixed_massless_adjacent_pair_strata_covered_twice": True,
        "sector_chart_binding_records_sha256": face_certificate[
            "sector_chart_binding_records_sha256"
        ],
        "pinned_Euler_Mellin_GKZ_continuation_theorem_hypotheses_satisfied": True,
        "multivalued_analytic_continuation_of_Euclidean_relative_cycle_germ_constructed": True,
        "physical_endpoints_are_limits_of_registered_plus_i0_relative_cycles": True,
        "physical_real_neighborhood_across_cut_claimed": False,
        "dimensionally_regulated_period_jointly_meromorphic_in_epsilon_off_principal_A_divisor": True,
        "Euclidean_negative_epsilon_Laurent_coefficient_germs_all_zero": True,
        "Laurent_coefficient_germs_multivalued_holomorphic_off_principal_A_divisor": True,
        "identity_theorem_continues_each_negative_Laurent_coefficient_as_zero": True,
        "Euclidean_sector_epsilon0_exponent_margin": "1/3",
        "joint_relative_cycle_integral_holomorphic_in_epsilon_at_zero": True,
        "Euclidean_holomorphic_germ_continues_along_each_open_path": True,
        "P5_holomorphic_in_epsilon_at_zero_on_frozen_paths": True,
        "upstream_non_euclidean_claim_used_as_if_already_proved": False,
    }
    return {**core, "analytic_continuation_root_sha256": canonical_json_hash(core)}


def _root_matches(evidence: Mapping[str, Any], root_key: str) -> bool:
    root = evidence.get(root_key)
    core = {key: value for key, value in evidence.items() if key != root_key}
    return _is_sha256(root) and canonical_json_hash(core) == root


def compose_p5_product_authorization(
    *,
    analytic_evidence: Mapping[str, Any],
    valuation_evidence: Mapping[str, Any],
    normalization_evidence: Mapping[str, Any],
) -> dict[str, Any]:
    """Authorize only the coefficient-times-integral epsilon-zero product."""

    minimum_valuation = min(
        valuation_evidence.get("minimum_FDH_d_minus_4_valuation", -10**6),
        valuation_evidence.get("minimum_HV_d_minus_4_valuation", -10**6),
    )
    authorized = (
        _root_matches(analytic_evidence, "analytic_continuation_root_sha256")
        and analytic_evidence.get(
            "joint_relative_cycle_integral_holomorphic_in_epsilon_at_zero"
        )
        is True
        and analytic_evidence.get("P5_holomorphic_in_epsilon_at_zero_on_frozen_paths")
        is True
        and _root_matches(
            valuation_evidence, "P5_valuation_composition_root_sha256"
        )
        and valuation_evidence.get("profile_count") == 24
        and valuation_evidence.get("scheme_count_per_profile") == 2
        and valuation_evidence.get("all_48_profile_scheme_coefficients_are_O_epsilon")
        is True
        and valuation_evidence.get(
            "d_minus_4_equals_minus_2_epsilon_consumed"
        )
        is True
        and minimum_valuation >= 1
        and _root_matches(normalization_evidence, "normalization_root_sha256")
        and normalization_evidence.get(
            "rGamma_and_cGamma_holomorphic_nonzero_at_epsilon0"
        )
        is True
        and normalization_evidence.get("d_minus_4_equals_minus_2_epsilon")
        is True
        and normalization_evidence.get("FDH_and_HV_share_D_loop_substitution")
        is True
        and normalization_evidence.get(
            "external_inverse_epsilon_multiplication_of_P5"
        )
        is False
    )
    if not authorized:
        raise Phase3H3H4P5PathError(COMPLETENESS_BLOCKER_STATUS)
    core = {
        "analytic_continuation_root_sha256": analytic_evidence[
            "analytic_continuation_root_sha256"
        ],
        "P5_valuation_composition_root_sha256": valuation_evidence[
            "P5_valuation_composition_root_sha256"
        ],
        "normalization_root_sha256": normalization_evidence[
            "normalization_root_sha256"
        ],
        "P5_holomorphic_in_epsilon_at_zero_on_all_frozen_path_endpoints": True,
        "minimum_actual_coefficient_epsilon_valuation": minimum_valuation,
        "epsilon_normalization_regular_nonzero": True,
        "P5_coefficient_times_integral_zero_through_epsilon0_at_frozen_profile_endpoints": True,
        "P5_integral_set_to_zero": False,
        "exact_in_epsilon_claim": False,
        "target_or_amplitude_claim": False,
    }
    return {
        **core,
        "P5_product_authorization_root_sha256": canonical_json_hash(core),
    }


def _snapshot_paths(spec: Mapping[str, Any], spec_path: Path) -> list[str]:
    paths = {
        value
        for key, value in spec["source_pins"].items()
        if key.endswith("_path") and isinstance(value, str)
    }
    artifacts = spec["artifact_inputs"]
    paths.add(artifacts["selection_path"])
    for artifact_type, digest in (
        ("Phase3H1H4Physical2to3PlusI0Path", artifacts["physical_certificate_hash"]),
        ("Phase3H1H4Physical2to3PlusI0PathCleanReplay", artifacts["physical_clean_hash"]),
    ):
        paths.add(
            _artifact_path(artifact_type, digest, artifacts["physical_root"])
            .relative_to(ROOT)
            .as_posix()
        )
    for digest in artifacts["physical_point_hashes"]:
        paths.add(
            _artifact_path(
                "Phase3H1H4Physical2to3PlusI0PathPoint",
                digest,
                artifacts["physical_root"],
            )
            .relative_to(ROOT)
            .as_posix()
        )
    paths.add(spec_path.resolve(strict=True).relative_to(ROOT).as_posix())
    return sorted(paths)


def _snapshots(paths: Sequence[str]) -> list[dict[str, Any]]:
    output = []
    for path_text in paths:
        path = ROOT / path_text
        stat = path.stat()
        output.append(
            {
                "path": path_text,
                "size_bytes": stat.st_size,
                "mtime_ns": stat.st_mtime_ns,
                "file_sha256": _sha256_file(path),
            }
        )
    return output


def _normalized_snapshot_root(
    snapshots: Sequence[Mapping[str, Any]], spec_path: Path, scientific_hash: str
) -> str:
    active = spec_path.resolve(strict=True).relative_to(ROOT).as_posix()
    normalized = []
    for row in snapshots:
        normalized.append(
            {"path": active, "scientific_spec_sha256": scientific_hash}
            if row["path"] == active
            else {"path": row["path"], "file_sha256": row["file_sha256"]}
        )
    if sum(row["path"] == active for row in snapshots) != 1:
        raise Phase3H3H4P5PathError("active StageSpec snapshot changed")
    return canonical_json_hash(normalized)


def run_phase3_h3_h4_p5_complex_path_holomorphy_composition_no_store(
    spec_path: Path = DEFAULT_SPEC_PATH,
    *,
    source_workers: int | None = None,
    reader_workers: int | None = None,
    cache_entries: int | None = None,
) -> dict[str, Any]:
    spec, raw_hash, scientific_hash = load_spec(spec_path)
    execution = spec["execution"]
    source_worker_count = (
        execution["default_source_workers"]
        if source_workers is None
        else source_workers
    )
    reader_worker_count = (
        execution["default_reader_workers"]
        if reader_workers is None
        else reader_workers
    )
    cache_count = (
        execution["master_polynomial_cache_entries"]
        if cache_entries is None
        else cache_entries
    )
    if (
        not 1 <= source_worker_count <= 24
        or not 1 <= reader_worker_count <= 32
        or not 1 <= cache_count <= 256
    ):
        raise Phase3H3H4P5PathError("runtime worker/cache bounds changed")
    started_wall = perf_counter()
    started_cpu = process_time()
    paths = _snapshot_paths(spec, spec_path)
    before = _snapshots(paths)
    for key in ("module_path", "script_path"):
        _audit_forbidden_imports(ROOT / spec["source_pins"][key])
    if set(sys.modules).intersection(FORBIDDEN_TARGET_MODULES):
        raise Phase3H3H4P5PathError("target module loaded before P5 composition")
    inventory = derive_landau_factor_inventory()
    holomorphy = _load_holomorphy_evidence(spec)
    adapter, complex_paths, physical_paths = _materialize_path_inputs(
        spec, inventory["_factor_expressions"]
    )
    unique_paths = [*complex_paths, *physical_paths]
    if len(unique_paths) != 10 or any(
        path["all_required_Landau_factors_nonzero_on_closed_path"] is not True
        for path in unique_paths
    ):
        raise Phase3H3H4P5PathError(PATH_BLOCKER_STATUS)
    path_core = {
        "complex_unique_path_count": len(complex_paths),
        "physical_unique_path_count": len(physical_paths),
        "ordered_unique_path_roots_sha256": canonical_json_hash(
            [path["path_root_sha256"] for path in unique_paths]
        ),
        "factor_count_per_path": len(REQUIRED_FACTOR_EXPRESSIONS),
        "all_160_path_factor_gcd_and_endpoint_gates_passed": True,
    }
    unique_path_root = canonical_json_hash(path_core)
    parity = _parity_reuse(adapter, complex_paths)
    normalization = _normalization_audit(spec)
    affine_run, valuation, profile_records = _run_affine_valuation_replay(
        spec,
        source_workers=source_worker_count,
        reader_workers=reader_worker_count,
        cache_entries=cache_count,
    )
    analytic = prove_relative_cycle_joint_epsilon_holomorphy(
        inventory=inventory,
        unique_paths=unique_paths,
        holomorphy=holomorphy,
        theorem_contract=spec["relative_cycle_theorem_contract"],
    )
    authorization = compose_p5_product_authorization(
        analytic_evidence=analytic,
        valuation_evidence=valuation,
        normalization_evidence=normalization,
    )
    path_root_by_point = {
        path["path_id"].removeprefix("complex_path_").removeprefix("physical_path_"): path[
            "path_root_sha256"
        ]
        for path in unique_paths
    }
    for point in adapter["point_records"][5:7]:
        path_root_by_point[point["point_id"]] = path_root_by_point[point["parity_of"]]
    product_roots = []
    for profile in profile_records:
        point_id = profile["point_id"]
        audit = profile["P5_Dplus2_d4_valuation_audit"]
        core = {
            "profile_ordinal": profile["profile_ordinal"],
            "point_id": point_id,
            "helicity_id": profile["helicity_id"],
            "path_root_sha256": path_root_by_point[point_id],
            "analytic_continuation_root_sha256": analytic[
                "analytic_continuation_root_sha256"
            ],
            "P5_product_authorization_root_sha256": authorization[
                "P5_product_authorization_root_sha256"
            ],
            "claim_location": "frozen_profile_endpoint_reached_along_certified_path",
            "d_minus_4_equals_minus_2_epsilon": True,
            "FDH_coefficient_epsilon_valuation": audit[
                "FDH_u2_d_minus_4_valuation"
            ],
            "HV_coefficient_epsilon_valuation": audit["HV_d_minus_4_valuation"],
            "FDH_P5_product_zero_through_epsilon0": True,
            "HV_P5_product_zero_through_epsilon0": True,
            "P5_integral_set_to_zero": False,
        }
        product_roots.append(canonical_json_hash(core))
    after = _snapshots(paths)
    if before != after:
        raise Phase3H3H4P5PathError("P5 composition inputs changed during run")
    if set(sys.modules).intersection(FORBIDDEN_TARGET_MODULES):
        raise Phase3H3H4P5PathError("target module loaded during P5 composition")
    normalized_snapshot = _normalized_snapshot_root(before, spec_path, scientific_hash)
    proof_core = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": PROOF_STATUS,
        "stage_spec_scientific_sha256": scientific_hash,
        "landau_factor_inventory_root_sha256": inventory[
            "landau_factor_inventory_root_sha256"
        ],
        "specialized_principal_A_face_certificate_root_sha256": inventory[
            "specialized_principal_A_face_certificate_root_sha256"
        ],
        "unique_path_gate_root_sha256": unique_path_root,
        "parity_reuse_root_sha256": parity["parity_reuse_root_sha256"],
        "P5_valuation_composition_root_sha256": valuation[
            "P5_valuation_composition_root_sha256"
        ],
        "normalization_root_sha256": normalization["normalization_root_sha256"],
        "analytic_continuation_root_sha256": analytic[
            "analytic_continuation_root_sha256"
        ],
        "P5_product_authorization_root_sha256": authorization[
            "P5_product_authorization_root_sha256"
        ],
        "ordered_profile_P5_product_roots_sha256": canonical_json_hash(product_roots),
        "complex_unique_path_count": 5,
        "physical_unique_path_count": 5,
        "parity_reuse_count": 2,
        "path_factor_gate_count": 160,
        "profile_count": 24,
        "profile_scheme_P5_product_count": 48,
        "all_frozen_profile_endpoint_P5_products_zero_through_epsilon0": True,
        "coefficient_function_along_path_claimed": False,
        "generic_zero_mass_n_gon_conjecture_used": False,
        "P5_integral_set_to_zero": False,
        "exact_in_epsilon_claim": False,
        "external_target_or_target_value_read": False,
        "numerical_P5_evaluation": False,
        "amplitude_assembled": False,
        "input_snapshot_record_count": len(before),
        "input_snapshot_commitment_kind": (
            "content_only_registration_normalized_active_spec_scientific_v1"
        ),
        "input_snapshots_sha256": normalized_snapshot,
        "input_content_hashes_recomputed_at_end": True,
        "formal_CAS_written": False,
        "persistent_artifact_count": 0,
        "registration_state_excluded_from_root": True,
    }
    total_root = canonical_json_hash(proof_core)
    if spec["status"] == REGISTERED_STATUS:
        registration = spec["registration"]
        live = {
            "scientific_spec_sha256": scientific_hash,
            "input_snapshots_sha256": normalized_snapshot,
            "landau_factor_inventory_root_sha256": proof_core[
                "landau_factor_inventory_root_sha256"
            ],
            "specialized_principal_A_face_certificate_root_sha256": proof_core[
                "specialized_principal_A_face_certificate_root_sha256"
            ],
            "unique_path_gate_root_sha256": proof_core["unique_path_gate_root_sha256"],
            "parity_reuse_root_sha256": proof_core["parity_reuse_root_sha256"],
            "P5_valuation_composition_root_sha256": proof_core[
                "P5_valuation_composition_root_sha256"
            ],
            "normalization_root_sha256": proof_core["normalization_root_sha256"],
            "analytic_continuation_root_sha256": proof_core[
                "analytic_continuation_root_sha256"
            ],
            "P5_product_authorization_root_sha256": proof_core[
                "P5_product_authorization_root_sha256"
            ],
            "ordered_profile_P5_product_roots_sha256": proof_core[
                "ordered_profile_P5_product_roots_sha256"
            ],
            "registered_total_root_sha256": total_root,
        }
        mismatches = {
            key: {"registered": registration.get(key), "live": value}
            for key, value in live.items()
            if registration.get(key) != value
        }
        if mismatches:
            raise Phase3H3H4P5PathError(f"registered P5 roots changed: {mismatches}")
    return {
        "ok": True,
        **proof_core,
        "stage_spec_raw_sha256": raw_hash,
        "registration_state": spec["registration"]["registration_state"],
        "registered_no_store_proof": spec["claim_boundary"][
            "registered_no_store_proof"
        ],
        "no_store_total_root_sha256": total_root,
        "path_gate": {**path_core, "unique_path_gate_root_sha256": unique_path_root},
        "parity_reuse": parity,
        "landau_inventory": {
            key: value for key, value in inventory.items() if not key.startswith("_")
        },
        "specialized_principal_A_face_certificate": {
            key: value
            for key, value in inventory["_specialized_face_certificate"].items()
            if not key.startswith("_")
        },
        "holomorphy_evidence": holomorphy,
        "normalization": normalization,
        "valuation": valuation,
        "analytic_continuation": analytic,
        "P5_product_authorization": authorization,
        "live_full_snapshot_sha256": canonical_json_hash(before),
        "performance": {
            "source_worker_count": source_worker_count,
            "reader_worker_count": reader_worker_count,
            "master_polynomial_cache_entries": cache_count,
            "wall_seconds": round(perf_counter() - started_wall, 6),
            "parent_process_cpu_seconds": round(process_time() - started_cpu, 6),
            "parent_process_maxrss_kib": resource.getrusage(
                resource.RUSAGE_SELF
            ).ru_maxrss,
            "registered_affine_replay_wall_seconds": affine_run["performance"][
                "wall_seconds"
            ],
        },
    }


__all__ = [
    "COMPLETENESS_BLOCKER_STATUS",
    "DEFAULT_SPEC_PATH",
    "DRAFT_STATUS",
    "PATH_BLOCKER_STATUS",
    "PROOF_STATUS",
    "REGISTERED_STATUS",
    "Phase3H3H4P5PathError",
    "assert_landau_inventory_complete",
    "compose_p5_product_authorization",
    "derive_landau_factor_inventory",
    "derive_specialized_p5_principal_a_face_certificate",
    "exact_path_factor_record",
    "load_spec",
    "prove_relative_cycle_joint_epsilon_holomorphy",
    "run_phase3_h3_h4_p5_complex_path_holomorphy_composition_no_store",
]
