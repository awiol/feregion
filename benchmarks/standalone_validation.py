"""Shared narrow validators for standalone diagnostic report arithmetic."""

from __future__ import annotations

import math
from typing import Any


def positive(value: Any) -> float:
    """Reject coercion, nonfinite values and nonpositive timing/rate fields."""
    if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
        raise ValueError("measurement must be a finite positive number")
    return float(value)


def index_loads(rows: Any) -> dict[int, dict[str, Any]]:
    """Index only unambiguous positive integral point counts."""
    if not isinstance(rows, list):
        raise ValueError("load section must be a list")
    indexed = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("load row must be an object")
        points = row.get("points")
        if type(points) is not int or points <= 0 or points in indexed:
            raise ValueError("invalid or duplicate load")
        indexed[points] = row
    return indexed


def validate_summary(row: dict[str, Any], *, operations: int, strict: bool) -> float:
    """Validate reported rate; require producer arithmetic for current schema 8.

    Older supported summaries can omit operation counts and durations. They
    remain diagnostic only and cannot acquire release authority here.
    """
    rate = positive(row["median_operations_per_second"])
    if strict or "operations" in row or "median_seconds" in row:
        if type(row.get("operations")) is not int or row["operations"] != operations:
            raise ValueError("operation count does not match workload")
        elapsed = positive(row.get("median_seconds"))
        if not math.isclose(rate, operations / elapsed, rel_tol=1e-12, abs_tol=0):
            raise ValueError("throughput does not agree with elapsed statistic")
    return rate
