"""Answer-blind H3/H4 functional affine-u residue readiness stage.

This successor deliberately stops before a full 31-graph functional stream.
It supplies the exact dominant spinor chart for H3/H4 and parity, binds the
promoted 522-row reduction table, records all 50 promoted rows as explicit
``0 + u*0`` source slots, and freezes the residue taxonomy.  A selected-graph
probe is provided to exercise the characteristic-zero source path at u=0,1
and independent finite-field checks at u=2,3 without claiming a full result.

There is no target import, target value, master-integral evaluation, or
production formal write in the registered StageSpec.  The formal writer is
fail-closed behind an explicit no-store-success authorization and uses a
create-once, root-last prefix followed by a separately replayed clean root.
"""

from __future__ import annotations

import ast
from collections import OrderedDict
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from time import perf_counter, time_ns
from typing import Any, Mapping, Sequence

from flint import fmpq_mpoly, fmpq_mpoly_ctx
import sympy as sp
import yaml

from . import amplitude_profile_integrand_family as numeric_family
from . import phase3_h1_h2_current_formula_streaming as source_core
from . import phase3_h3_h4_affine_u_hv_source_mi_stream as affine_upstream
from .artifact_dag import (
    canonical_json_hash,
    make_artifact,
    read_artifact,
    verify_artifact,
)
from .graph_color_registry import build_graph_color_registry
from .integrand_polynomial import FFPolynomial, divide_by_squarefree_denominators


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = (
    ROOT / "specs/phase3_h3_h4_functional_affine_u_residue_spurious_5pt.yaml"
)
STAGE_ID = "5pt-phase3-h3-h4-functional-affine-u-residue-spurious-v1"
READINESS_STATUS = "PHASE3_H3_H4_FUNCTIONAL_AFFINE_U_RESIDUE_READINESS_VERIFIED"
FULL_GATE_STATUS = "PHASE3_H3_H4_FUNCTIONAL_RESIDUE_AND_SPURIOUS_GATE_VERIFIED"
ADJACENT_BLOCKER_STATUS = "BLOCKED_ON_FOUR_POINT_OR_SPLITTING_TARGET_THEOREM"
FULL_STREAM_BLOCKER_STATUS = "BLOCKED_ON_FULL_31_GRAPH_FUNCTIONAL_522_SOURCE_STREAM"

PROFILE_HELICITIES: OrderedDict[str, tuple[int, ...]] = OrderedDict(
    (
        ("H3_positive", (-1, -1, 1, 1, 1)),
        ("H3_parity_swap", (-1, -1, 1, 1, 1)),
        ("H4_positive", (-1, 1, -1, 1, 1)),
        ("H4_parity_swap", (-1, 1, -1, 1, 1)),
    )
)
INVARIANT_ORDER = ("s12", "s23", "s34", "s45", "s51")
NONADJACENT_COLOR_FACTORS = ("f06", "f08", "f09", "f12", "f14")
KIRA_RATIONAL_FACTORS = ("f07", "f10", "f13", "f15", "f17")
ADJACENT_PHYSICAL_FACTORS = ("f05", "f11", "f16", "f18", "f19")
ALL_RESIDUE_FACTORS = tuple(
    sorted(
        NONADJACENT_COLOR_FACTORS
        + KIRA_RATIONAL_FACTORS
        + ADJACENT_PHYSICAL_FACTORS
    )
)
FORBIDDEN_TARGET_MODULES = (
    "autobcj_minireplay.bdk_adjacent_mhv_target",
    "autobcj_minireplay.bdk_nonadjacent_mhv_target",
    "autobcj_minireplay.phase3_h1_h2_bdk_chart_target",
    "autobcj_minireplay.mhv_universal_pole_target",
)
FORMAL_TYPES = (
    "Phase3H3H4FunctionalResidueContract",
    "Phase3H3H4FunctionalResidueReadiness",
    "Phase3H3H4FunctionalResidueReadinessCleanReplay",
)


class Phase3H3H4FunctionalResidueError(RuntimeError):
    """A StageSpec, chart, reader, residue, or formal boundary changed."""


class _UniqueKeySafeLoader(yaml.SafeLoader):
    """Reject duplicate YAML keys recursively, not only at the root."""


def _construct_unique_mapping(
    loader: _UniqueKeySafeLoader, node: yaml.MappingNode, deep: bool = False
) -> dict[Any, Any]:
    mapping: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in mapping:
            raise Phase3H3H4FunctionalResidueError(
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


def _is_sha256(value: Any) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(character in "0123456789abcdef" for character in value)
    )


def _exact_keys(value: Any, expected: Sequence[str], label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or set(value) != set(expected):
        raise Phase3H3H4FunctionalResidueError(f"{label} keys changed")
    return value


def _poly_text(value: fmpq_mpoly) -> str:
    return str(value).replace("^", "**")


def _load_unique_yaml(path: Path) -> dict[str, Any]:
    try:
        value = yaml.load(path.read_text(encoding="utf-8"), Loader=_UniqueKeySafeLoader)
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise Phase3H3H4FunctionalResidueError(
            f"cannot load unique-key StageSpec {path}: {exc}"
        ) from exc
    if not isinstance(value, dict):
        raise Phase3H3H4FunctionalResidueError("StageSpec must be a mapping")
    return value


def load_spec(spec_path: Path = DEFAULT_SPEC_PATH) -> tuple[dict[str, Any], str]:
    spec = _load_unique_yaml(spec_path)
    _validate_spec(spec)
    return spec, _sha256_file(spec_path)


def _audit_static_imports(paths: Sequence[Path]) -> dict[str, Any]:
    records = []
    all_imports: list[str] = []
    for path in paths:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        imports = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                imports.append(("." * node.level) + module)
        records.append(
            {
                "path": str(path.relative_to(ROOT)),
                "imports": sorted(imports),
            }
        )
        all_imports.extend(imports)
    forbidden = []
    for imported in all_imports:
        normalized = imported.lstrip(".")
        for target in FORBIDDEN_TARGET_MODULES:
            if normalized == target or normalized.endswith(target.rsplit(".", 1)[-1]):
                forbidden.append(imported)
    if forbidden:
        raise Phase3H3H4FunctionalResidueError(
            f"target import present in pretarget stage: {sorted(set(forbidden))}"
        )
    return {
        "audited_module_count": len(records),
        "records": records,
        "forbidden_static_imports": [],
    }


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
            "functional_chart",
            "promoted_522_reader",
            "registered_endpoint_lineage",
            "residue_taxonomy",
            "selected_probe",
            "formal_protocol",
            "registration",
            "claim_boundary",
        ),
        "top-level StageSpec",
    )
    if (
        spec.get("schema_version") != 1
        or spec.get("stage_id") != STAGE_ID
        or spec.get("status") != READINESS_STATUS
        or spec.get("scope")
        != "answer_blind_H3_H4_functional_affine_u_residue_readiness_only"
    ):
        raise Phase3H3H4FunctionalResidueError("StageSpec identity changed")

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
            "affine_spec_path",
            "affine_spec_raw_sha256",
            "affine_module_path",
            "affine_module_sha256",
            "reader_module_path",
            "reader_module_sha256",
            "source_core_path",
            "source_core_sha256",
            "artifact_dag_path",
            "artifact_dag_sha256",
            "promoted_table_path",
            "promoted_table_file_sha256",
            "forbidden_target_modules",
        ),
        "source pins",
    )
    if pins["forbidden_target_modules"] != list(FORBIDDEN_TARGET_MODULES):
        raise Phase3H3H4FunctionalResidueError("target denylist changed")
    for path_key, hash_key in (
        ("module_path", "module_sha256"),
        ("script_path", "script_sha256"),
        ("test_path", "test_sha256"),
        ("documentation_path", "documentation_sha256"),
        ("affine_spec_path", "affine_spec_raw_sha256"),
        ("affine_module_path", "affine_module_sha256"),
        ("reader_module_path", "reader_module_sha256"),
        ("source_core_path", "source_core_sha256"),
        ("artifact_dag_path", "artifact_dag_sha256"),
        ("promoted_table_path", "promoted_table_file_sha256"),
    ):
        expected = pins[hash_key]
        path = (ROOT / pins[path_key]).resolve(strict=True)
        if expected != "DRAFT" and (
            not _is_sha256(expected) or _sha256_file(path) != expected
        ):
            raise Phase3H3H4FunctionalResidueError(
                f"source pin changed: {path_key}"
            )

    expected_read = {
        "external_target_module_value_or_artifact_read": False,
        "external_target_imported": False,
        "master_integral_evaluated": False,
        "full_31_graph_functional_stream_executed": False,
        "formal_CAS_written_by_no_store": False,
        "promoted_522_table_read_only": True,
        "upstream_registered_specs_read_only": True,
    }
    if spec["read_boundary"] != expected_read:
        raise Phase3H3H4FunctionalResidueError("read boundary changed")

    chart = spec["functional_chart"]
    if chart != {
        "variable_order": ["x", "y", "z", "a", "b"],
        "coefficient_ring": "Frac(Q(d,x,y,z,a,b))[u]_degree_le_1",
        "state_count_symbol": "u",
        "fit_endpoints": [0, 1],
        "FDH_lineage_endpoint": 2,
        "fresh_lineage_holdout": 3,
        "profiles": [
            {"profile_id": key, "helicities": list(value)}
            for key, value in PROFILE_HELICITIES.items()
        ],
        "parity_preserves_invariants_and_flips_tr5": True,
    }:
        raise Phase3H3H4FunctionalResidueError("functional chart contract changed")

    reader = spec["promoted_522_reader"]
    if reader != {
        "table_artifact_type": "Phase4SymbolicDynamicKira522ReductionTable",
        "table_content_sha256": "ef730c49c5371cd1f20d44e4f7a0ae2349a3b3d999a3c65d437c2c644798ab40",
        "source_count": 522,
        "frozen_472_count": 472,
        "promoted_outside_50_count": 50,
        "shifted_master_count": 11,
        "explicit_promoted_source_coefficient": "0+u*0",
        "full_functional_zero_claim": False,
    }:
        raise Phase3H3H4FunctionalResidueError("promoted-522 reader contract changed")

    lineage = spec["registered_endpoint_lineage"]
    required_lineage = {
        "affine_stage_id": "5pt-phase3-h3-h4-affine-u-hv-source-mi-stream-v1",
        "affine_registered_status": "PHASE3_H3_H4_AFFINE_U_HV_SOURCE_MI_STREAM_NO_STORE_REGISTERED",
        "u2_predecessor_ordered_profile_source_roots_sha256": "1bee3330fe8f778e1bd92da58398de6b6010a77d7cee266689945db4062b6467",
        "u2_predecessor_ordered_profile_MI_roots_sha256": "33c223eb3cc6e58da381e802e4c3e7bb0d2397b7ee60adda322640d6883baef9",
        "u3_holdout_root_sha256": "d8492d80bb301b4ce5177f13accdfc1ced8d4e9c17844efacb91d163aebbe8ca",
        "affine_registered_total_root_sha256": "f11f71aa4cb17047252efc711ff1ede2020480d04d653fbd8562377ea98af269",
        "lineage_is_pointwise_not_functional_residue_proof": True,
    }
    if lineage != required_lineage:
        raise Phase3H3H4FunctionalResidueError("registered endpoint lineage changed")

    taxonomy = spec["residue_taxonomy"]
    if taxonomy != {
        "nonadjacent_color_ordered_required_zero_gate": list(NONADJACENT_COLOR_FACTORS),
        "Kira_rational_coefficient_required_zero_gate": list(KIRA_RATIONAL_FACTORS),
        "adjacent_physical_blocked": list(ADJACENT_PHYSICAL_FACTORS),
        "adjacent_blocker_status": ADJACENT_BLOCKER_STATUS,
        "Kira_gate_does_not_claim_master_has_no_Landau_locus": True,
        "expected_zero_not_executed": True,
        "full_candidate_gate_not_executed": True,
    }:
        raise Phase3H3H4FunctionalResidueError("residue taxonomy changed")

    selected = spec["selected_probe"]
    if (
        selected.get("default_profiles") != ["H3_positive", "H4_parity_swap"]
        or selected.get("state_counts") != [0, 1, 2, 3]
        or selected.get("formal_source_count") != 522
        or selected.get("promoted_zero_fill_count") != 50
        or selected.get("probe_is_not_full_stream") is not True
    ):
        raise Phase3H3H4FunctionalResidueError("selected probe contract changed")

    formal = spec["formal_protocol"]
    if formal != {
        "artifact_types_root_last": list(FORMAL_TYPES),
        "build_prefix_length": 2,
        "clean_replay_appends_terminal_root": True,
        "create_once": True,
        "zero_write_rebuild_before_clean": True,
        "requires_registered_no_store_success_root": True,
    }:
        raise Phase3H3H4FunctionalResidueError("formal protocol changed")

    registration = spec["registration"]
    if registration != {
        "registration_state": "DRAFT_READINESS_UNREGISTERED",
        "no_store_registration_authorized": False,
        "registered_no_store_success_root_sha256": "UNREGISTERED",
        "formal_promotion_authorized": False,
        "formal_artifact_root": "FORBIDDEN_UNREGISTERED",
    }:
        raise Phase3H3H4FunctionalResidueError("draft registration boundary changed")

    claims = spec["claim_boundary"]
    if claims != {
        "status": READINESS_STATUS,
        "functional_profile_chart_complete": True,
        "promoted_522_reader_contract_complete": True,
        "registered_u2_u3_lineage_bound": True,
        "explicit_promoted_50_zero_slots_materialized": True,
        "full_31_graph_functional_522_source_stream_complete": False,
        "functional_Kira_coefficient_residue_gate_executed": False,
        "functional_nonadjacent_color_residue_gate_executed": False,
        "adjacent_factorization_gate_executed": False,
        "master_integrals_evaluated": False,
        "external_target_read": False,
        "formal_CAS_written": False,
        "scientific_full_numerator_certificate": False,
    }:
        raise Phase3H3H4FunctionalResidueError("claim boundary changed")


def _build_profile_context(profile_id: str) -> source_core.SymbolicProfileContext:
    """Build H3/H4 on the same dominant chart without changing source_core."""

    if profile_id not in PROFILE_HELICITIES:
        raise Phase3H3H4FunctionalResidueError(f"unknown H3/H4 profile: {profile_id}")
    context = fmpq_mpoly_ctx.get(
        ("x", "y", "z", "a", "b", "Y1", "Y2", "Y3", "Y4", "Y5")
    )
    x, y, z, a, b, *Y = context.gens()
    zero, one = context.constant(0), context.constant(1)
    lambdas = (
        (one, zero),
        (zero, one),
        (one, one),
        (one, x),
        (one, y),
    )
    tilde = (
        (-one - a, -z - b),
        (-one - y * a, -x * z - y * b),
        (one, zero),
        (zero, z),
        (a, b),
    )
    if profile_id.endswith("parity_swap"):
        lambdas, tilde = tilde, lambdas
    momenta = tuple(
        tuple(source_core._outer2(lambdas[index], tilde[index]))
        for index in range(5)
    )
    polarizations = []
    polarization_denominator = one
    for leg, helicity in enumerate(PROFILE_HELICITIES[profile_id]):
        reference = (leg + 1) % 5
        if helicity == 1:
            polarizations.append(
                tuple(source_core._outer2(lambdas[reference], tilde[leg]))
            )
            polarization_denominator *= (
                lambdas[reference][0] * lambdas[leg][1]
                - lambdas[reference][1] * lambdas[leg][0]
            )
        else:
            polarizations.append(
                tuple(source_core._outer2(lambdas[leg], tilde[reference]))
            )
            polarization_denominator *= -(
                tilde[leg][0] * tilde[reference][1]
                - tilde[leg][1] * tilde[reference][0]
            )

    system = [source_core._lower(momenta[index]) for index in range(4)]
    determinant = source_core._determinant(system, zero, one)
    adjugate = [
        [
            (-1 if (row + column) % 2 else 1)
            * source_core._determinant(
                [
                    [
                        system[source_row][source_column]
                        for source_column in range(4)
                        if source_column != row
                    ]
                    for source_row in range(4)
                    if source_row != column
                ],
                zero,
                one,
            )
            for column in range(4)
        ]
        for row in range(4)
    ]
    prefix = [zero, zero, zero, zero]
    rhs = []
    for index in range(4):
        before = source_core._dot(prefix, prefix, zero)
        prefix = source_core._vadd(prefix, momenta[index])
        after = source_core._dot(prefix, prefix, zero)
        rhs.append((Y[index + 1] - Y[index] - (after - before)) / 2)
    loop_numerators = tuple(
        sum(
            (adjugate[row][column] * rhs[column] for column in range(4)),
            zero,
        )
        for row in range(4)
    )
    return source_core.SymbolicProfileContext(
        profile_id=profile_id,
        context=context,
        variables=(x, y, z, a, b),
        Y=tuple(Y),
        zero=zero,
        one=one,
        lambdas=tuple(lambdas),
        tilde_lambdas=tuple(tilde),
        momenta=momenta,
        polarizations=tuple(polarizations),
        polarization_denominator=polarization_denominator,
        determinant=determinant,
        loop_component_numerators=loop_numerators,
    )


def _angle(profile: source_core.SymbolicProfileContext, left: int, right: int) -> fmpq_mpoly:
    return (
        profile.lambdas[left][0] * profile.lambdas[right][1]
        - profile.lambdas[left][1] * profile.lambdas[right][0]
    )


def _square(profile: source_core.SymbolicProfileContext, left: int, right: int) -> fmpq_mpoly:
    return -(
        profile.tilde_lambdas[left][0] * profile.tilde_lambdas[right][1]
        - profile.tilde_lambdas[left][1] * profile.tilde_lambdas[right][0]
    )


def _adjacent_invariants(
    profile: source_core.SymbolicProfileContext,
) -> tuple[fmpq_mpoly, ...]:
    return tuple(
        _angle(profile, index, (index + 1) % 5)
        * _square(profile, (index + 1) % 5, index)
        for index in range(5)
    )


def _tr5(profile: source_core.SymbolicProfileContext) -> fmpq_mpoly:
    return (
        _angle(profile, 0, 1)
        * _square(profile, 1, 2)
        * _angle(profile, 2, 3)
        * _square(profile, 3, 0)
        - _square(profile, 0, 1)
        * _angle(profile, 1, 2)
        * _square(profile, 2, 3)
        * _angle(profile, 3, 0)
    )


@dataclass(frozen=True)
class AffineUPolynomial:
    """An exact ``A + u B`` polynomial with no hidden higher-u terms."""

    intercept: fmpq_mpoly
    slope: fmpq_mpoly

    def __post_init__(self) -> None:
        if self.intercept.context() != self.slope.context():
            raise Phase3H3H4FunctionalResidueError("affine-u contexts differ")

    def at(self, state_count: int) -> fmpq_mpoly:
        if type(state_count) is not int:
            raise Phase3H3H4FunctionalResidueError("state count must be integral")
        return self.intercept + state_count * self.slope

    def payload(self) -> dict[str, str]:
        return {
            "intercept": _poly_text(self.intercept),
            "slope": _poly_text(self.slope),
            "formal_u_degree": "0" if not self.slope else "1",
        }


def parse_affine_u_polynomial(polynomial: fmpq_mpoly) -> AffineUPolynomial:
    """Split a Q[x,y,z,a,b,u] polynomial and reject degree(u)>1."""

    if polynomial.context().nvars() != 6:
        raise Phase3H3H4FunctionalResidueError(
            "affine-u parser requires variables x,y,z,a,b,u"
        )
    base = fmpq_mpoly_ctx.get(("x", "y", "z", "a", "b"))
    intercept_terms: dict[tuple[int, ...], Any] = {}
    slope_terms: dict[tuple[int, ...], Any] = {}
    for monomial, coefficient in polynomial.terms():
        u_degree = int(monomial[5])
        if u_degree > 1:
            raise Phase3H3H4FunctionalResidueError("formal u degree exceeded one")
        destination = intercept_terms if u_degree == 0 else slope_terms
        key = tuple(int(value) for value in monomial[:5])
        destination[key] = destination.get(key, 0) + coefficient
    return AffineUPolynomial(
        base.from_dict(intercept_terms),
        base.from_dict(slope_terms),
    )


def functional_chart_audit() -> dict[str, Any]:
    profiles = {key: _build_profile_context(key) for key in PROFILE_HELICITIES}
    positive = profiles["H3_positive"]
    parity = profiles["H3_parity_swap"]
    zero, one = positive.zero, positive.one

    momentum_components = [
        sum((momentum[index] for momentum in positive.momenta), zero)
        for index in range(4)
    ]
    if any(momentum_components):
        raise Phase3H3H4FunctionalResidueError(
            "functional chart violates momentum conservation"
        )
    invariants = _adjacent_invariants(positive)
    if invariants != _adjacent_invariants(parity):
        raise Phase3H3H4FunctionalResidueError("parity changed adjacent invariants")
    x, y, z, a, b = positive.variables
    tau = x * y * z * a + x * y * a * b - x * z * a + x * b - y * a * b - y * b
    tr5 = _tr5(positive)
    if tr5 != z * tau or _tr5(parity) != -tr5:
        raise Phase3H3H4FunctionalResidueError("tr5 parity identity changed")
    jacobian = source_core._determinant(
        [[value.derivative(index) for index in range(5)] for value in invariants],
        zero,
        one,
    )
    if jacobian != z**2 * tau:
        raise Phase3H3H4FunctionalResidueError("chart Jacobian identity changed")

    profile_records = []
    for profile_id, profile in profiles.items():
        denominator = source_core._convert_chart_polynomial(
            profile, profile.polarization_denominator
        )
        if not denominator:
            raise Phase3H3H4FunctionalResidueError(
                f"zero polarization denominator: {profile_id}"
            )
        profile_records.append(
            {
                "profile_id": profile_id,
                "helicities": list(PROFILE_HELICITIES[profile_id]),
                "parity_swap": profile_id.endswith("parity_swap"),
                "polarization_denominator": _poly_text(denominator),
                "polarization_denominator_sha256": canonical_json_hash(
                    _poly_text(denominator)
                ),
            }
        )

    u_context = fmpq_mpoly_ctx.get(("x", "y", "z", "a", "b", "u"))
    ux, uy, uz, ua, ub, u = u_context.gens()
    affine_witness = parse_affine_u_polynomial(ux + 2 * uy * u + uz * ua - ub * u)
    if affine_witness.at(2).context().nvars() != 5:
        raise Phase3H3H4FunctionalResidueError("affine-u witness left base ring")

    core = {
        "variable_order": ["x", "y", "z", "a", "b"],
        "state_count_symbol": "u",
        "coefficient_ring": "Frac(Q(d,x,y,z,a,b))[u]_degree_le_1",
        "momentum_conservation_component_count": 4,
        "momentum_conservation_exact_zero_count": 4,
        "adjacent_invariants": [_poly_text(value) for value in invariants],
        "parity_preserves_adjacent_invariants": True,
        "tr5": _poly_text(tr5),
        "parity_flips_tr5": True,
        "jacobian": _poly_text(jacobian),
        "jacobian_equals_z_squared_tau": True,
        "profiles": profile_records,
        "formal_u_degree_cap": 1,
        "affine_u_parser_live_witness": affine_witness.payload(),
    }
    return {**core, "functional_chart_root_sha256": canonical_json_hash(core)}


def _factor_expressions_sympy() -> OrderedDict[str, sp.Expr]:
    s12, s23, s34, s45, s51 = sp.symbols("s12 s23 s34 s45 s51")
    return OrderedDict(
        (
            ("f05", s12),
            ("f06", s12 + s23 - s45),
            ("f07", s12 - s34),
            ("f08", s12 - s34 + s51),
            ("f09", s12 - s34 - s45),
            ("f10", s12 - s45),
            ("f11", s23),
            ("f12", s23 + s34 - s51),
            ("f13", s23 - s45),
            ("f14", s23 - s45 - s51),
            ("f15", s23 - s51),
            ("f16", s34),
            ("f17", s34 - s51),
            ("f18", s45),
            ("f19", s51),
        )
    )


def residue_taxonomy_audit() -> dict[str, Any]:
    expressions = _factor_expressions_sympy()
    if tuple(expressions) != ALL_RESIDUE_FACTORS:
        raise Phase3H3H4FunctionalResidueError("factor order/coverage changed")
    categories = {
        **{
            factor: "NONADJACENT_COLOR_ORDERED_REQUIRED_ZERO_GATE_NOT_EXECUTED"
            for factor in NONADJACENT_COLOR_FACTORS
        },
        **{
            factor: "KIRA_RATIONAL_COEFFICIENT_REQUIRED_ZERO_GATE_NOT_EXECUTED"
            for factor in KIRA_RATIONAL_FACTORS
        },
        **{factor: ADJACENT_BLOCKER_STATUS for factor in ADJACENT_PHYSICAL_FACTORS},
    }
    records = [
        {
            "factor_id": factor,
            "expression": str(expressions[factor]),
            "category": categories[factor],
        }
        for factor in expressions
    ]
    core = {
        "factor_count": 15,
        "nonadjacent_color_ordered_factor_count": 5,
        "Kira_rational_coefficient_factor_count": 5,
        "adjacent_physical_blocked_factor_count": 5,
        "records": records,
        "Kira_gate_scope": "rational_coefficient_regular_or_zero_residue_only",
        "Kira_gate_claims_master_has_no_Landau_locus": False,
        "expected_zero_not_executed": True,
        "full_candidate_gate_not_executed": True,
        "adjacent_factorization_target_theorem_present": False,
        "adjacent_blocker_status": ADJACENT_BLOCKER_STATUS,
    }
    return {**core, "residue_taxonomy_root_sha256": canonical_json_hash(core)}


def _factor_multiplicity(
    polynomial: sp.Expr, factor: sp.Expr, variables: Sequence[sp.Symbol]
) -> int:
    # Dimension, chart, and state-count symbols are coefficient parameters
    # for this valuation.  EX keeps them exact instead of rejecting the live
    # Q(d,x,y,z,a,b,u) coefficient field.
    current = sp.Poly(polynomial, *variables, domain=sp.EX)
    divisor = sp.Poly(factor, *variables, domain=sp.EX)
    if current.is_zero:
        return 10**9
    count = 0
    while True:
        quotient, remainder = sp.div(current, divisor)
        if not remainder.is_zero:
            return count
        count += 1
        current = quotient


def rational_factor_valuation(expression: sp.Expr, factor: sp.Expr) -> int:
    """Exact valuation after canonical cancellation over Q(s12,...,s51)."""

    variables = sp.symbols("s12 s23 s34 s45 s51")
    cancelled = sp.cancel(expression)
    numerator, denominator = sp.fraction(cancelled)
    if sp.expand(numerator) == 0:
        return 10**9
    return _factor_multiplicity(numerator, factor, variables) - _factor_multiplicity(
        denominator, factor, variables
    )


def execute_residue_gate(
    *,
    coefficient_maps: Mapping[str, Mapping[str, sp.Expr]] | None,
    nonadjacent_residue_numerators: Mapping[str, Mapping[str, sp.Expr]] | None,
    adjacent_factorization_theorem: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Execute only the mathematically scoped gates, fail-closed on omissions.

    ``coefficient_maps`` are canonical 11MI rational coefficients.  Regularity
    at the five Kira-only factors is checked coefficient by coefficient.  The
    nonadjacent input is the already assembled color-ordered residue numerator;
    coefficient regularity alone is intentionally not substituted for it.
    """

    expressions = _factor_expressions_sympy()
    if coefficient_maps is None or nonadjacent_residue_numerators is None:
        return {
            "status": FULL_STREAM_BLOCKER_STATUS,
            "full_candidate_functional_maps_present": False,
            "Kira_rational_coefficient_gate_executed": False,
            "nonadjacent_color_ordered_gate_executed": False,
            "adjacent_gate_executed": False,
            "adjacent_blockers": list(ADJACENT_PHYSICAL_FACTORS),
            "master_Landau_locus_absence_claimed": False,
        }
    if tuple(coefficient_maps) != tuple(PROFILE_HELICITIES):
        raise Phase3H3H4FunctionalResidueError(
            "residue gate requires all four ordered functional profiles"
        )
    kira_records = []
    for profile_id, components in coefficient_maps.items():
        if not components:
            raise Phase3H3H4FunctionalResidueError("empty functional MI map")
        for factor_id in KIRA_RATIONAL_FACTORS:
            bad = [
                master
                for master, expression in components.items()
                if rational_factor_valuation(expression, expressions[factor_id]) < 0
            ]
            if bad:
                raise Phase3H3H4FunctionalResidueError(
                    f"uncancelled Kira rational pole {factor_id}: {profile_id}/{bad[0]}"
                )
            kira_records.append(
                {
                    "profile_id": profile_id,
                    "factor_id": factor_id,
                    "coefficient_count": len(components),
                    "all_coefficient_valuations_nonnegative": True,
                    "master_Landau_locus_absence_claimed": False,
                }
            )

    nonadjacent_records = []
    for profile_id in PROFILE_HELICITIES:
        factors = nonadjacent_residue_numerators.get(profile_id)
        if not isinstance(factors, Mapping) or set(factors) != set(
            NONADJACENT_COLOR_FACTORS
        ):
            raise Phase3H3H4FunctionalResidueError(
                "nonadjacent residue numerator coverage changed"
            )
        for factor_id in NONADJACENT_COLOR_FACTORS:
            if sp.expand(factors[factor_id]) != 0:
                raise Phase3H3H4FunctionalResidueError(
                    f"nonadjacent color-ordered residue is nonzero: {profile_id}/{factor_id}"
                )
            nonadjacent_records.append(
                {
                    "profile_id": profile_id,
                    "factor_id": factor_id,
                    "cleared_residue_numerator_exact_zero": True,
                }
            )

    theorem_ok = isinstance(adjacent_factorization_theorem, Mapping) and (
        adjacent_factorization_theorem.get("covers_profiles")
        == list(PROFILE_HELICITIES)
        and adjacent_factorization_theorem.get("covers_factors")
        == list(ADJACENT_PHYSICAL_FACTORS)
        and adjacent_factorization_theorem.get("exact_four_point_or_splitting_target")
        is True
    )
    core = {
        "status": FULL_GATE_STATUS if theorem_ok else ADJACENT_BLOCKER_STATUS,
        "full_candidate_functional_maps_present": True,
        "Kira_rational_coefficient_gate_executed": True,
        "Kira_records": kira_records,
        "nonadjacent_color_ordered_gate_executed": True,
        "nonadjacent_records": nonadjacent_records,
        "adjacent_gate_executed": theorem_ok,
        "adjacent_blockers": [] if theorem_ok else list(ADJACENT_PHYSICAL_FACTORS),
        "master_Landau_locus_absence_claimed": False,
    }
    return {**core, "residue_gate_root_sha256": canonical_json_hash(core)}


def _read_promoted_table(spec: Mapping[str, Any]) -> dict[str, Any]:
    pins = spec["source_pins"]
    contract = spec["promoted_522_reader"]
    artifact = read_artifact(
        ROOT / pins["promoted_table_path"],
        expected_content_hash=contract["table_content_sha256"],
    )
    if artifact.get("artifact_type") != contract["table_artifact_type"]:
        raise Phase3H3H4FunctionalResidueError("promoted table type changed")
    payload = artifact["payload"]
    rows = payload.get("rows")
    bases = payload.get("bases")
    if not isinstance(rows, list) or len(rows) != 522 or not isinstance(bases, Mapping):
        raise Phase3H3H4FunctionalResidueError("promoted table shape changed")
    if len(bases.get("shifted_master_ids", [])) != 11:
        raise Phase3H3H4FunctionalResidueError("shifted master basis changed")
    return artifact


def promoted_522_reader_contract_audit(spec: Mapping[str, Any]) -> dict[str, Any]:
    table = _read_promoted_table(spec)
    rows = table["payload"]["rows"]
    if [row.get("source_ordinal") for row in rows] != list(range(522)):
        raise Phase3H3H4FunctionalResidueError("promoted source ordinal order changed")
    indices = [tuple(row.get("indices", ())) for row in rows]
    if any(len(item) != 5 for item in indices) or len(set(indices)) != 522:
        raise Phase3H3H4FunctionalResidueError("promoted source inventory changed")
    promoted = [
        row for row in rows if row.get("inventory_origin") == "PROMOTED_OUTSIDE_50"
    ]
    frozen = [row for row in rows if row.get("inventory_origin") == "FROZEN_472"]
    if len(promoted) != 50 or len(frozen) != 472:
        raise Phase3H3H4FunctionalResidueError("472+50 partition changed")
    expression_texts = sorted(
        {
            term["coefficient"]["canonical_expression"]
            for row in rows
            for term in row.get("shifted_terms", [])
        }
    )
    if any(not isinstance(text, str) or not text for text in expression_texts):
        raise Phase3H3H4FunctionalResidueError("canonical coefficient text changed")
    zero_rows = [
        {
            "source_ordinal": row["source_ordinal"],
            "indices": list(row["indices"]),
            "inventory_origin": "PROMOTED_OUTSIDE_50",
            "functional_source_coefficient": {
                "intercept": "0",
                "slope": "0",
                "formal_u_degree": 0,
            },
            "contract_slot_only_pending_full_functional_stream": True,
        }
        for row in promoted
    ]
    core = {
        "table_content_sha256": table["content_hash"],
        "source_count": 522,
        "frozen_source_count": 472,
        "promoted_source_count": 50,
        "shifted_master_count": 11,
        "unique_shifted_expression_count": len(expression_texts),
        "unique_shifted_expressions_sha256": canonical_json_hash(expression_texts),
        "ordered_source_indices_sha256": canonical_json_hash(
            [list(item) for item in indices]
        ),
        "explicit_promoted_zero_rows": zero_rows,
        "explicit_promoted_zero_rows_sha256": canonical_json_hash(zero_rows),
        "full_functional_zero_proof_claimed": False,
    }
    return {**core, "promoted_522_reader_contract_root_sha256": canonical_json_hash(core)}


def registered_endpoint_lineage_audit(spec: Mapping[str, Any]) -> dict[str, Any]:
    pins = spec["source_pins"]
    upstream = _load_unique_yaml(ROOT / pins["affine_spec_path"])
    expected = spec["registered_endpoint_lineage"]
    if (
        upstream.get("stage_id") != expected["affine_stage_id"]
        or upstream.get("status") != expected["affine_registered_status"]
        or upstream.get("registered_FDH_predecessor", {}).get(
            "ordered_profile_source_roots_sha256"
        )
        != expected["u2_predecessor_ordered_profile_source_roots_sha256"]
        or upstream.get("registered_FDH_predecessor", {}).get(
            "ordered_profile_MI_roots_sha256"
        )
        != expected["u2_predecessor_ordered_profile_MI_roots_sha256"]
        or upstream.get("registration", {}).get("third_u_holdout_root_sha256")
        != expected["u3_holdout_root_sha256"]
        or upstream.get("registration", {}).get("registered_total_root_sha256")
        != expected["affine_registered_total_root_sha256"]
        or upstream.get("claim_boundary", {}).get("FDH_u2_roots_reproduced") is not True
    ):
        raise Phase3H3H4FunctionalResidueError(
            "live registered u=2/u=3 affine lineage changed"
        )
    core = {
        **expected,
        "live_affine_spec_raw_sha256": _sha256_file(ROOT / pins["affine_spec_path"]),
        "u2_source_and_MI_lineage_live_verified": True,
        "u3_independent_finite_field_holdout_live_verified": True,
    }
    return {**core, "registered_endpoint_lineage_root_sha256": canonical_json_hash(core)}


class FunctionalProbeExtractor(source_core.StreamingGraphExtractor):
    """One-graph exact-Q extractor for H3/H4 at a chosen integer u."""

    def __init__(
        self, profile_id: str, *, state_count: int, cache_entries: int = 2
    ) -> None:
        if profile_id not in PROFILE_HELICITIES or type(state_count) is not int:
            raise Phase3H3H4FunctionalResidueError("invalid probe profile/state count")
        self.profile = _build_profile_context(profile_id)
        self.assembly = read_artifact(source_core.DEFAULT_ASSEMBLY_PATH)
        self.static = self.assembly["payload"]["static_assembly"]
        self.graph_by_id = {
            graph["graph_id"]: graph for graph in self.static["graphs"]
        }
        registry = build_graph_color_registry()
        self.registry_by_id = {
            graph["graph_id"]: graph for graph in registry["graphs"]
        }
        ring = next(
            channel
            for channel in self.static["ring_channels"]
            if channel["ring_id"] == "R_12345"
        )
        self.color_by_id = {
            contribution["graph_id"]: contribution["color_coefficient"]
            for contribution in ring["contributions"]
        }
        coefficients = {
            record["name"]: Fraction(record["numerator"], record["denominator"])
            for record in self.static["coefficient_records"]
            if record["numerator"]
        }
        if len(coefficients) != 30:
            raise Phase3H3H4FunctionalResidueError(
                "current-formula coefficient count changed"
            )
        self.state_count = state_count
        self.cache = affine_upstream.StateCountMasterPolynomialCache(
            self.profile,
            coefficients,
            state_count=state_count,
            max_entries=cache_entries,
        )


def _numeric_graph_sources(
    profile_id: str,
    graph_id: str,
    prime: int,
    coordinates: Sequence[int],
    *,
    state_count: int,
) -> dict[tuple[int, ...], int]:
    point = source_core._chart_point(
        prime, coordinates, parity_swap=profile_id.endswith("parity_swap")
    )
    payload = point.as_payload()
    payload["point_id"] = "phase3-h3-h4-functional-selected-probe"
    assembly = read_artifact(source_core.DEFAULT_ASSEMBLY_PATH)
    snapshot = numeric_family._compute_point_u_snapshot(
        (
            payload,
            state_count,
            {
                "helicities": list(PROFILE_HELICITIES[profile_id]),
                "reference_offset": 1,
                "canonical_word": [1, 2, 3, 4, 5],
                "emitted_ring_id": "R_12345",
            },
            assembly,
            build_graph_color_registry(),
        )
    )
    metadata = snapshot["graph_metadata"][graph_id]
    polynomial = FFPolynomial(
        prime=prime,
        terms=tuple(snapshot["graph_polynomials"][graph_id]),
    )
    raw = divide_by_squarefree_denominators(
        polynomial,
        metadata["denominator_indices_Y1_to_Y5_zero_based"],
        prefactor=metadata["tree_and_color_prefactor_mod_prime"],
    )
    normalization = pow(point.square_root_two, 5, prime)
    return {
        exponent: coefficient * normalization % prime
        for exponent, coefficient in raw.items()
        if coefficient * normalization % prime
    }


def run_selected_graph_probe(
    spec: Mapping[str, Any],
    *,
    profile_id: str = "H3_positive",
    graph_id: str = source_core.TREE_SYMMETRY_SUBSET_GRAPH_ID,
    prime: int = 2129999953,
    coordinates: Sequence[int] = (2, 5, 7, 11, 13),
) -> dict[str, Any]:
    """Run one exact functional graph with u=2 and fresh u=3 holdouts."""

    started = perf_counter()
    if profile_id not in PROFILE_HELICITIES:
        raise Phase3H3H4FunctionalResidueError("selected probe profile changed")
    endpoint0 = FunctionalProbeExtractor(
        profile_id, state_count=0, cache_entries=2
    ).extract(graph_id)
    endpoint1 = FunctionalProbeExtractor(
        profile_id, state_count=1, cache_entries=2
    ).extract(graph_id)
    if (
        endpoint0.denominator_indices != endpoint1.denominator_indices
        or endpoint0.color_coefficient != endpoint1.color_coefficient
        or endpoint0.symmetry_factor != endpoint1.symmetry_factor
    ):
        raise Phase3H3H4FunctionalResidueError("probe metadata changed with u")
    support = sorted(set(endpoint0.source_weights) | set(endpoint1.source_weights))
    functional_records = []
    values_by_u: dict[int, dict[tuple[int, ...], int]] = {2: {}, 3: {}}
    for exponent in support:
        left = endpoint0.source_weights.get(exponent)
        right = endpoint1.source_weights.get(exponent)
        denominator = (left or right).denominator
        if left is not None and left.denominator != denominator:
            raise Phase3H3H4FunctionalResidueError("probe endpoint denominator changed")
        if right is not None and right.denominator != denominator:
            raise Phase3H3H4FunctionalResidueError("probe endpoint denominator changed")
        zero = denominator.context().constant(0)
        intercept = left.numerator if left is not None else zero
        endpoint_one = right.numerator if right is not None else zero
        slope = endpoint_one - intercept
        functional_records.append(
            {
                "indices": list(exponent),
                "numerator_intercept": _poly_text(intercept),
                "numerator_slope": _poly_text(slope),
                "denominator": _poly_text(denominator),
                "formal_u_degree": 0 if not slope else 1,
            }
        )
        left_mod = left.evaluate_mod(coordinates, prime) if left is not None else 0
        right_mod = right.evaluate_mod(coordinates, prime) if right is not None else 0
        for state_count in (2, 3):
            value = (left_mod + state_count * (right_mod - left_mod)) % prime
            if value:
                values_by_u[state_count][exponent] = value

    numeric_roots = {}
    for state_count in (2, 3):
        numeric = _numeric_graph_sources(
            profile_id,
            graph_id,
            prime,
            coordinates,
            state_count=state_count,
        )
        if numeric != values_by_u[state_count]:
            union = sorted(set(numeric) | set(values_by_u[state_count]))
            first = next(
                item
                for item in union
                if numeric.get(item, 0) != values_by_u[state_count].get(item, 0)
            )
            raise Phase3H3H4FunctionalResidueError(
                f"selected functional probe failed at u={state_count}, indices={first}"
            )
        numeric_roots[str(state_count)] = canonical_json_hash(
            [
                {"indices": list(key), "value_mod_prime": numeric[key]}
                for key in sorted(numeric)
            ]
        )

    table = _read_promoted_table(spec)
    rows = table["payload"]["rows"]
    formal_set = {tuple(row["indices"]) for row in rows}
    if set(support) - formal_set:
        raise Phase3H3H4FunctionalResidueError("selected graph left 522 inventory")
    promoted = [
        row for row in rows if row["inventory_origin"] == "PROMOTED_OUTSIDE_50"
    ]
    promoted_nonzero = [row for row in promoted if tuple(row["indices"]) in support]
    if promoted_nonzero:
        raise Phase3H3H4FunctionalResidueError(
            "selected graph populated a promoted outside-50 source slot"
        )
    promoted_zero_rows = [
        {
            "source_ordinal": row["source_ordinal"],
            "indices": list(row["indices"]),
            "coefficient": {"intercept": "0", "slope": "0"},
        }
        for row in promoted
    ]
    core = {
        "profile_id": profile_id,
        "helicities": list(PROFILE_HELICITIES[profile_id]),
        "graph_id": graph_id,
        "prime": prime,
        "coordinates_x_y_z_a_b": list(coordinates),
        "fit_state_counts": [0, 1],
        "registered_lineage_endpoint_state_count": 2,
        "fresh_selected_probe_holdout_state_count": 3,
        "functional_source_term_count": len(functional_records),
        "all_functional_u_degrees_at_most_one": all(
            row["formal_u_degree"] <= 1 for row in functional_records
        ),
        "functional_source_records_sha256": canonical_json_hash(functional_records),
        "u2_u3_numeric_roots": numeric_roots,
        "u2_residual_nonzero_count": 0,
        "u3_residual_nonzero_count": 0,
        "formal_source_count": 522,
        "explicit_promoted_zero_fill_count": len(promoted_zero_rows),
        "explicit_promoted_zero_fill_sha256": canonical_json_hash(promoted_zero_rows),
        "probe_is_one_graph_not_full_stream": True,
        "external_target_read": False,
        "formal_CAS_written": False,
    }
    return {
        **core,
        "selected_probe_root_sha256": canonical_json_hash(core),
        "wall_seconds": round(perf_counter() - started, 6),
    }


def _snapshot_paths(paths: Sequence[Path]) -> list[dict[str, Any]]:
    records = []
    for path in sorted(set(path.resolve(strict=True) for path in paths)):
        stat = path.stat()
        records.append(
            {
                "path": str(path.relative_to(ROOT)),
                "size": stat.st_size,
                "mtime_ns": stat.st_mtime_ns,
                "sha256": _sha256_file(path),
            }
        )
    return records


def run_no_store_readiness(
    spec_path: Path = DEFAULT_SPEC_PATH,
    *,
    selected_probe: bool = False,
    probe_profile: str = "H3_positive",
) -> dict[str, Any]:
    started = perf_counter()
    spec, raw_spec_hash = load_spec(spec_path)
    pins = spec["source_pins"]
    tracked = [
        (ROOT / pins[key])
        for key in (
            "module_path",
            "script_path",
            "test_path",
            "documentation_path",
            "affine_spec_path",
            "affine_module_path",
            "reader_module_path",
            "source_core_path",
            "artifact_dag_path",
            "promoted_table_path",
        )
    ]
    before = _snapshot_paths(tracked)
    forbidden_before = [name for name in FORBIDDEN_TARGET_MODULES if name in sys.modules]
    if forbidden_before:
        raise Phase3H3H4FunctionalResidueError(
            f"target module already loaded before no-store run: {forbidden_before}"
        )
    import_audit = _audit_static_imports(
        [ROOT / pins["module_path"], ROOT / pins["script_path"]]
    )
    chart = functional_chart_audit()
    reader = promoted_522_reader_contract_audit(spec)
    lineage = registered_endpoint_lineage_audit(spec)
    taxonomy = residue_taxonomy_audit()
    readiness = execute_residue_gate(
        coefficient_maps=None,
        nonadjacent_residue_numerators=None,
    )
    probe = (
        run_selected_graph_probe(spec, profile_id=probe_profile)
        if selected_probe
        else None
    )
    after = _snapshot_paths(tracked)
    if before != after:
        raise Phase3H3H4FunctionalResidueError("no-store input snapshot changed")
    forbidden_after = [name for name in FORBIDDEN_TARGET_MODULES if name in sys.modules]
    if forbidden_after:
        raise Phase3H3H4FunctionalResidueError(
            f"target module loaded during no-store run: {forbidden_after}"
        )
    formal_root = ROOT / "artifacts/phase3-h3-h4-functional-affine-u-residue-spurious"
    artifact_count = len(list(formal_root.rglob("*.json"))) if formal_root.exists() else 0
    if artifact_count:
        raise Phase3H3H4FunctionalResidueError(
            "forbidden unregistered formal artifact root is nonempty"
        )
    core = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": READINESS_STATUS,
        "raw_spec_sha256": raw_spec_hash,
        "functional_chart_root_sha256": chart["functional_chart_root_sha256"],
        "promoted_522_reader_contract_root_sha256": reader[
            "promoted_522_reader_contract_root_sha256"
        ],
        "registered_endpoint_lineage_root_sha256": lineage[
            "registered_endpoint_lineage_root_sha256"
        ],
        "residue_taxonomy_root_sha256": taxonomy[
            "residue_taxonomy_root_sha256"
        ],
        "selected_probe_root_sha256": (
            probe["selected_probe_root_sha256"] if probe else None
        ),
        "full_gate_readiness": readiness,
        "input_snapshots_sha256": canonical_json_hash(before),
        "input_snapshots_unchanged": True,
        "forbidden_target_modules_loaded": [],
        "persistent_artifact_count": 0,
        "formal_CAS_written": False,
        "full_31_graph_functional_stream_complete": False,
    }
    return {
        **core,
        "no_store_success_root_sha256": canonical_json_hash(core),
        "chart": chart,
        "reader": reader,
        "lineage": lineage,
        "taxonomy": taxonomy,
        "selected_probe": probe,
        "import_audit": import_audit,
        "wall_seconds": round(perf_counter() - started, 6),
    }


@dataclass(frozen=True)
class FormalAuthorization:
    """Explicit authorization issued only after a registered no-store root."""

    registered_no_store_success_root_sha256: str
    formal_promotion_authorized: bool


def _formal_artifacts(
    no_store_result: Mapping[str, Any], *, spec_hash: str
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    no_store_root = no_store_result.get("no_store_success_root_sha256")
    if (
        no_store_result.get("status") != READINESS_STATUS
        or not _is_sha256(no_store_root)
        or no_store_result.get("persistent_artifact_count") != 0
        or no_store_result.get("formal_CAS_written") is not False
    ):
        raise Phase3H3H4FunctionalResidueError(
            "formal protocol requires a valid no-store success result"
        )
    contract = make_artifact(
        artifact_type=FORMAL_TYPES[0],
        spec_hash=spec_hash,
        payload={
            "stage_id": STAGE_ID,
            "no_store_success_root_sha256": no_store_root,
            "functional_chart_root_sha256": no_store_result[
                "functional_chart_root_sha256"
            ],
            "promoted_522_reader_contract_root_sha256": no_store_result[
                "promoted_522_reader_contract_root_sha256"
            ],
            "full_functional_stream_complete": False,
        },
    )
    readiness = make_artifact(
        artifact_type=FORMAL_TYPES[1],
        spec_hash=spec_hash,
        payload={
            "status": READINESS_STATUS,
            "no_store_success_root_sha256": no_store_root,
            "residue_taxonomy_root_sha256": no_store_result[
                "residue_taxonomy_root_sha256"
            ],
            "adjacent_blocker_status": ADJACENT_BLOCKER_STATUS,
            "scientific_full_numerator_certificate": False,
        },
        upstream_hashes=[contract["content_hash"]],
    )
    clean = make_artifact(
        artifact_type=FORMAL_TYPES[2],
        spec_hash=spec_hash,
        payload={
            "contract_sha256": contract["content_hash"],
            "readiness_sha256": readiness["content_hash"],
            "fresh_no_store_success_root_sha256": no_store_root,
            "zero_write_rebuild_before_clean": True,
            "root_last": True,
        },
        upstream_hashes=[contract["content_hash"], readiness["content_hash"]],
    )
    return contract, readiness, clean


def _artifact_path(root: Path, artifact: Mapping[str, Any]) -> Path:
    return root / artifact["artifact_type"] / f"{artifact['content_hash']}.json"


def _artifact_bytes(artifact: Mapping[str, Any]) -> bytes:
    verify_artifact(artifact)
    return (
        json.dumps(
            artifact,
            ensure_ascii=False,
            allow_nan=False,
            indent=2,
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def _create_once(path: Path, artifact: Mapping[str, Any], *, mtime_ns: int) -> None:
    if path.is_symlink() or path.parent.is_symlink():
        raise Phase3H3H4FunctionalResidueError("formal create-once path is a symlink")
    data = _artifact_bytes(artifact)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != data:
            raise Phase3H3H4FunctionalResidueError(
                f"formal create-once conflict at {path}"
            )
        return
    temporary = path.with_name(f".{path.name}.tmp-{os.getpid()}-{time_ns()}")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(temporary, path)
        except FileExistsError:
            if path.read_bytes() != data:
                raise Phase3H3H4FunctionalResidueError(
                    f"formal create-once race conflict at {path}"
                )
        os.utime(path, ns=(mtime_ns, mtime_ns))
    finally:
        temporary.unlink(missing_ok=True)


def _formal_inventory(root: Path) -> list[dict[str, Any]]:
    if not root.exists():
        return []
    records = []
    for path in sorted(root.rglob("*.json")):
        if path.is_symlink():
            raise Phase3H3H4FunctionalResidueError("formal inventory contains symlink")
        records.append(
            {
                "path": str(path.relative_to(root)),
                "sha256": _sha256_file(path),
                "size": path.stat().st_size,
                "mtime_ns": path.stat().st_mtime_ns,
            }
        )
    return records


def _require_authorization(
    no_store_result: Mapping[str, Any], authorization: FormalAuthorization
) -> None:
    root = no_store_result.get("no_store_success_root_sha256")
    if (
        not authorization.formal_promotion_authorized
        or not _is_sha256(authorization.registered_no_store_success_root_sha256)
        or authorization.registered_no_store_success_root_sha256 != root
    ):
        raise Phase3H3H4FunctionalResidueError(
            "formal write is not authorized by the registered no-store success root"
        )


def write_formal_prefix_root_last(
    root: Path,
    no_store_result: Mapping[str, Any],
    *,
    spec_hash: str,
    authorization: FormalAuthorization,
) -> dict[str, Any]:
    """Write contract/readiness only; CleanReplay is forbidden in this call."""

    _require_authorization(no_store_result, authorization)
    artifacts = _formal_artifacts(no_store_result, spec_hash=spec_hash)
    paths = [_artifact_path(root, artifact) for artifact in artifacts]
    existing = _formal_inventory(root)
    allowed_prefixes = [[], [str(paths[0].relative_to(root))], [str(path.relative_to(root)) for path in paths[:2]]]
    if [record["path"] for record in existing] not in allowed_prefixes:
        raise Phase3H3H4FunctionalResidueError("formal root is not a build prefix")
    base_time = time_ns()
    for index, (path, artifact) in enumerate(zip(paths[:2], artifacts[:2], strict=True)):
        _create_once(path, artifact, mtime_ns=base_time + index)
    inventory = _formal_inventory(root)
    if [record["path"] for record in inventory] != [
        str(path.relative_to(root)) for path in paths[:2]
    ]:
        raise Phase3H3H4FunctionalResidueError("formal prefix is not root-last")
    if inventory[0]["mtime_ns"] >= inventory[1]["mtime_ns"]:
        raise Phase3H3H4FunctionalResidueError("formal prefix mtime order changed")
    return {
        "prefix_length": 2,
        "contract_sha256": artifacts[0]["content_hash"],
        "readiness_sha256": artifacts[1]["content_hash"],
        "clean_sha256": artifacts[2]["content_hash"],
        "root_last_prefix_verified": True,
    }


def replay_formal_clean_root_last(
    root: Path,
    no_store_result: Mapping[str, Any],
    *,
    spec_hash: str,
    authorization: FormalAuthorization,
) -> dict[str, Any]:
    """Rebuild with zero writes, then append the clean object terminally."""

    _require_authorization(no_store_result, authorization)
    artifacts = _formal_artifacts(no_store_result, spec_hash=spec_hash)
    paths = [_artifact_path(root, artifact) for artifact in artifacts]
    before = _formal_inventory(root)
    if [record["path"] for record in before] != [
        str(path.relative_to(root)) for path in paths[:2]
    ]:
        raise Phase3H3H4FunctionalResidueError("clean replay requires exact two-object prefix")
    for path, artifact in zip(paths[:2], artifacts[:2], strict=True):
        if path.read_bytes() != _artifact_bytes(artifact):
            raise Phase3H3H4FunctionalResidueError("formal zero-write rebuild differs")
    if _formal_inventory(root) != before:
        raise Phase3H3H4FunctionalResidueError("formal rebuild wrote before clean")
    clean_mtime = max(record["mtime_ns"] for record in before) + 1
    _create_once(paths[2], artifacts[2], mtime_ns=clean_mtime)
    after = _formal_inventory(root)
    if [record["path"] for record in after] != [
        str(path.relative_to(root)) for path in paths
    ]:
        raise Phase3H3H4FunctionalResidueError("terminal clean is not root-last")
    if not (after[0]["mtime_ns"] < after[1]["mtime_ns"] < after[2]["mtime_ns"]):
        raise Phase3H3H4FunctionalResidueError("terminal root-last mtime order changed")
    return {
        "artifact_count": 3,
        "clean_sha256": artifacts[2]["content_hash"],
        "zero_write_rebuild_verified": True,
        "root_last_order_verified": True,
    }


__all__ = [
    "ADJACENT_BLOCKER_STATUS",
    "ADJACENT_PHYSICAL_FACTORS",
    "AffineUPolynomial",
    "DEFAULT_SPEC_PATH",
    "FormalAuthorization",
    "FULL_STREAM_BLOCKER_STATUS",
    "KIRA_RATIONAL_FACTORS",
    "NONADJACENT_COLOR_FACTORS",
    "PROFILE_HELICITIES",
    "Phase3H3H4FunctionalResidueError",
    "execute_residue_gate",
    "functional_chart_audit",
    "load_spec",
    "parse_affine_u_polynomial",
    "promoted_522_reader_contract_audit",
    "rational_factor_valuation",
    "registered_endpoint_lineage_audit",
    "replay_formal_clean_root_last",
    "residue_taxonomy_audit",
    "run_no_store_readiness",
    "run_selected_graph_probe",
    "write_formal_prefix_root_last",
]
