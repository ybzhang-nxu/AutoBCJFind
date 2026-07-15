"""Canonical exact values and JSON hashing used by the public harness."""

from __future__ import annotations

import hashlib
import json
import math
from fractions import Fraction
from typing import Any


class CanonicalValueError(ValueError):
    """Raised when a value cannot be represented by the public schema."""


def as_fraction(value: object) -> Fraction:
    """Convert an integer or rational string to :class:`Fraction` exactly.

    Floating-point inputs are intentionally rejected.  A StageSpec is a
    scientific input and must not silently inherit a binary rounding choice.
    """

    if isinstance(value, Fraction):
        return value
    if isinstance(value, bool):
        raise CanonicalValueError("booleans are not exact rational numbers")
    if isinstance(value, int):
        return Fraction(value)
    if isinstance(value, str):
        try:
            return Fraction(value.strip())
        except (ValueError, ZeroDivisionError) as exc:
            raise CanonicalValueError(f"invalid rational value: {value!r}") from exc
    raise CanonicalValueError(
        f"expected an integer or rational string, got {type(value).__name__}"
    )


def fraction_text(value: Fraction) -> str:
    """Return the unique schema representation of a rational number."""

    value = as_fraction(value)
    if value.denominator == 1:
        return str(value.numerator)
    return f"{value.numerator}/{value.denominator}"


def _validate_json(value: Any, location: str = "$") -> None:
    if value is None or isinstance(value, (str, bool, int)):
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise CanonicalValueError(f"{location}: non-finite float")
        return
    if isinstance(value, list):
        for index, item in enumerate(value):
            _validate_json(item, f"{location}[{index}]")
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise CanonicalValueError(f"{location}: object keys must be strings")
            _validate_json(item, f"{location}.{key}")
        return
    raise CanonicalValueError(
        f"{location}: unsupported canonical JSON type {type(value).__name__}"
    )


def canonical_json_bytes(value: Any) -> bytes:
    """Encode a JSON tree identically across runs and machines."""

    _validate_json(value)
    return json.dumps(
        value,
        ensure_ascii=False,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def canonical_hash(value: Any) -> str:
    """Return the SHA-256 digest of canonical JSON data."""

    return hashlib.sha256(canonical_json_bytes(value)).hexdigest()


__all__ = [
    "CanonicalValueError",
    "as_fraction",
    "canonical_hash",
    "canonical_json_bytes",
    "fraction_text",
]
