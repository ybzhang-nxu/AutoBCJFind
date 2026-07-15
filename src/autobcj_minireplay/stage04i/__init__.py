"""Vendored Stage-04I replay engine.

This subpackage contains the compact five-point Q-sector engine from the
verified 04I legacy release.  It is intentionally namespaced under
``autobcj_minireplay.stage04i`` so the public CLI can stay focused on the
minimal replay workflow.

The compatibility exports below are resolved lazily (PEP 562).  Keeping the
package initializer light is important for the raw ``full_cut`` trust
boundary: importing that submodule must not execute the legacy numerator or
reference-coefficient modules merely as a side effect of package loading.
"""
from __future__ import annotations

from importlib import import_module


__all__ = [
    "CUT_TYPES",
    "ODD28_BASIS_NAMES",
    "PHYSICAL_Q_SUPPORT",
    "REFLECTION_BASIS_NAMES",
    "STRICT_Q_COEFFICIENTS",
    "STRICT_ODD_COORDINATES",
    "compact_q_strict_covariant",
    "full_q_cut_rank_profile",
    "master_feature_rank_audit",
    "minimality_audit",
    "physical_quotient_symbolic_audit",
    "reconstruct_full_q_from_triple",
    "reconstruct_reflection_q_from_triple",
    "reconstruct_q_in_odd_basis",
    "reduce_physical_polynomial",
    "reflection_feature_audit",
    "reflection_symbolic_audit",
    "route_odd_symbolic_audit",
    "validate_physical_q_coefficients_on_cut_suite",
]


_FULL_Q_SPACE_EXPORTS = frozenset(
    {
        "CUT_TYPES",
        "ODD28_BASIS_NAMES",
        "PHYSICAL_Q_SUPPORT",
        "REFLECTION_BASIS_NAMES",
        "STRICT_Q_COEFFICIENTS",
        "full_q_cut_rank_profile",
        "master_feature_rank_audit",
        "minimality_audit",
        "physical_quotient_symbolic_audit",
        "reconstruct_full_q_from_triple",
        "reconstruct_reflection_q_from_triple",
        "reduce_physical_polynomial",
        "reflection_feature_audit",
        "reflection_symbolic_audit",
        "validate_physical_q_coefficients_on_cut_suite",
    }
)
_ANALYTIC_TRIPLE_EXPORTS = frozenset(
    {
        "STRICT_ODD_COORDINATES",
        "compact_q_strict_covariant",
        "reconstruct_q_in_odd_basis",
        "route_odd_symbolic_audit",
    }
)
_EXPORT_MODULES = {
    **{name: ".full_q_space" for name in _FULL_Q_SPACE_EXPORTS},
    **{name: ".analytic_triple" for name in _ANALYTIC_TRIPLE_EXPORTS},
}


def __getattr__(name: str) -> object:
    """Resolve a compatibility export on first use and cache the result."""

    module_name = _EXPORT_MODULES.get(name)
    if module_name is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(import_module(module_name, __name__), name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    """Advertise lazy compatibility exports to introspection tools."""

    return sorted(set(globals()).union(__all__))
