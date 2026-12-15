"""Shared construction checks for the domain types."""

from __future__ import annotations

from capex_engine.domain.model.distribution import Distribution


def require_distribution(owner: str, field: str, value: object) -> None:
    """Raise `TypeError` unless `value` is a `Distribution`, so no assumption can be left out."""
    if not isinstance(value, Distribution):
        raise TypeError(f"{owner}.{field} must be a Distribution, got {type(value).__name__}")
