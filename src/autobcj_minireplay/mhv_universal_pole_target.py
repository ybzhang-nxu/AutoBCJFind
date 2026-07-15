"""Post-audit universal pole target for the five-gluon MHV gate.

This module is intentionally isolated from the production prediction module.
It derives every target coefficient from the public convention bridge instead
of storing a five-point answer table.
"""

from __future__ import annotations

from typing import Any

from .conventions import massless_gluon_pole_bridge


def derive_universal_pole_target(n: int, b0: str) -> dict[str, Any]:
    """Return the exact bare/MSbar/FDH-HV bridge derived from conventions."""

    bridge = massless_gluon_pole_bridge(n, b0)
    return {
        "schema_version": 1,
        "target_id": "massless-gluon-universal-pole-and-scheme-bridge",
        "derivation": {
            "function": "conventions.massless_gluon_pole_bridge",
            "arguments": {"n": n, "b0": b0},
            "independent_five_point_constants_stored": False,
        },
        "bridge": bridge.as_payload(),
        "interpretation": {
            "pole_normalization": "cGamma_times_tree_amplitude",
            "bare_formula": (
                "-n/epsilon^2+(sum_i L_si-b0)/epsilon"
            ),
            "msbar_formula": (
                "bare_constant-(n-2)*b0/2"
            ),
            "scheme_difference_direction": "HV_minus_FDH",
        },
    }


__all__ = ["derive_universal_pole_target"]
