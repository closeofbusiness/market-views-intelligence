"""Where do published forecasts cluster, and who stands outside?"""
from __future__ import annotations

from datetime import date, timedelta
from statistics import median

MIN_SOURCES = 4
STALE_DAYS = 90
MAD_SCALE = 1.4826      # makes the median absolute deviation comparable to a standard deviation


def consensus(forecasts: list[dict], floor: float) -> dict | None:
    """`forecasts` for ONE variable and ONE target period: {source, value, as_of (date)}.

    The latest value per source counts. Forecasts more than 90 days older than the newest are
    left out. None with fewer than four sources: three opinions are not a consensus.
    `floor` is the variable's outlier floor, so a tight cluster does not turn rounding into news."""
    latest: dict[str, dict] = {}
    for f in sorted(forecasts, key=lambda f: f["as_of"]):
        latest[f["source"]] = f
    if not latest:
        return None
    newest: date = max(f["as_of"] for f in latest.values())
    fresh = [f for f in latest.values() if newest - f["as_of"] <= timedelta(days=STALE_DAYS)]
    if len(fresh) < MIN_SOURCES:
        return None
    mid = median(f["value"] for f in fresh)
    limit = max(floor, 3 * MAD_SCALE * median(abs(f["value"] - mid) for f in fresh))
    return {"median": mid, "low": min(f["value"] for f in fresh),
            "high": max(f["value"] for f in fresh), "sources": len(fresh),
            "stale": sorted(set(latest) - {f["source"] for f in fresh}),
            "outliers": sorted(f["source"] for f in fresh if abs(f["value"] - mid) > limit)}
