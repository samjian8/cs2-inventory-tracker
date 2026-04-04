"""
Investment signal generation service.

For each item's price history, computes:
  - current price vs 30/60/90-day averages (% above or below)
  - position within 1-year high/low range  (0 = at low, 1 = at high)
  - 14-day price trend via linear regression slope
  - composite signal score  (0–100; higher = stronger buy opportunity)

Signal score interpretation:
  80–100  Strong buy signal
  60–79   Moderate buy signal
  40–59   Neutral
  20–39   Hold / slight caution
  0–19    Near year high / poor risk-reward

All math uses only the standard library — no numpy/scipy dependency.
"""
from __future__ import annotations

import statistics
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Optional


@dataclass
class ItemSignal:
    market_hash_name: str
    current_price_usd: float
    # vs moving averages: positive = below average (potential value)
    vs_30d_pct: Optional[float]   # (avg30 - current) / avg30 * 100
    vs_60d_pct: Optional[float]
    vs_90d_pct: Optional[float]
    avg_30d_usd: Optional[float]
    avg_60d_usd: Optional[float]
    avg_90d_usd: Optional[float]
    # 1-year range position (0 = at yr low, 1 = at yr high)
    yr_position: Optional[float]
    yr_high_usd: Optional[float]
    yr_low_usd: Optional[float]
    # 14-day trend: positive = rising, negative = falling (% per day)
    trend_14d_pct_per_day: Optional[float]
    # composite signal score 0–100
    signal_score: float
    data_points: int   # how many history rows were available


def _simple_linear_slope(values: list[float]) -> float:
    """Return the OLS slope of values against an index [0, 1, ..., n-1]."""
    n = len(values)
    if n < 2:
        return 0.0
    x_mean = (n - 1) / 2.0
    y_mean = statistics.mean(values)
    num = sum((i - x_mean) * (v - y_mean) for i, v in enumerate(values))
    den = sum((i - x_mean) ** 2 for i in range(n))
    return num / den if den else 0.0


def _safe_mean(values: list[float]) -> Optional[float]:
    return statistics.mean(values) if values else None


def compute_signal(
    market_hash_name: str,
    history_rows: list[dict],
    current_price_usd: Optional[float] = None,
) -> Optional[ItemSignal]:
    """
    Compute an investment signal from cached price history rows.

    history_rows: list of {price_date: str, price_usd: float, volume: int|None}
      sorted by date ascending (as returned by history service).

    current_price_usd: if None, uses the most recent history row price.
    Returns None if there is insufficient data (< 14 rows).
    """
    if not history_rows or len(history_rows) < 14:
        return None

    # Parse and sort by date
    parsed: list[tuple[date, float]] = []
    for row in history_rows:
        try:
            d = date.fromisoformat(row["price_date"])
            p = float(row["price_usd"])
            if p > 0:
                parsed.append((d, p))
        except (ValueError, KeyError, TypeError):
            continue

    if len(parsed) < 14:
        return None

    parsed.sort(key=lambda x: x[0])
    prices = [p for _, p in parsed]

    current = current_price_usd if current_price_usd and current_price_usd > 0 else prices[-1]

    # --- Moving averages (using last N rows, not calendar days — simpler + robust) ---
    avg_30d = _safe_mean(prices[-30:]) if len(prices) >= 14 else None
    avg_60d = _safe_mean(prices[-60:]) if len(prices) >= 30 else None
    avg_90d = _safe_mean(prices[-90:]) if len(prices) >= 60 else None

    def vs_avg(avg: Optional[float]) -> Optional[float]:
        if avg is None or avg == 0:
            return None
        return (avg - current) / avg * 100  # positive = below average

    vs_30d = vs_avg(avg_30d)
    vs_60d = vs_avg(avg_60d)
    vs_90d = vs_avg(avg_90d)

    # --- 1-year range position ---
    yr_prices = prices[-365:]
    yr_high = max(yr_prices)
    yr_low = min(yr_prices)
    yr_range = yr_high - yr_low
    yr_position = (current - yr_low) / yr_range if yr_range > 0 else None

    # --- 14-day trend ---
    last_14 = prices[-14:]
    slope = _simple_linear_slope(last_14)
    # Express as % per day relative to current price
    trend_pct_per_day = (slope / current * 100) if current > 0 else 0.0

    # --- Composite signal score (0–100) ---
    score = 0.0

    # 1. Below 30d average: up to 30 pts
    #    Full 30 pts if ≥10% below avg; scaled linearly for smaller discounts
    if vs_30d is not None:
        score += max(0.0, min(30.0, vs_30d * 3.0))

    # 2. Below 90d average: up to 20 pts
    #    Full 20 pts if ≥10% below avg
    if vs_90d is not None:
        score += max(0.0, min(20.0, vs_90d * 2.0))

    # 3. Year-range position: up to 30 pts
    #    Full 30 pts at the year low; 0 pts at the year high
    if yr_position is not None:
        score += max(0.0, (1.0 - yr_position) * 30.0)

    # 4. 14-day trend: up to 20 pts (mild uptrend is good; strong downtrend subtracts)
    #    +20 if rising >1%/day, +10 flat, –10 if falling >1%/day
    trend_pts = trend_pct_per_day * 10.0  # scale
    score += max(-10.0, min(20.0, trend_pts))

    signal_score = max(0.0, min(100.0, score))

    return ItemSignal(
        market_hash_name=market_hash_name,
        current_price_usd=round(current, 2),
        vs_30d_pct=round(vs_30d, 1) if vs_30d is not None else None,
        vs_60d_pct=round(vs_60d, 1) if vs_60d is not None else None,
        vs_90d_pct=round(vs_90d, 1) if vs_90d is not None else None,
        avg_30d_usd=round(avg_30d, 2) if avg_30d is not None else None,
        avg_60d_usd=round(avg_60d, 2) if avg_60d is not None else None,
        avg_90d_usd=round(avg_90d, 2) if avg_90d is not None else None,
        yr_position=round(yr_position, 3) if yr_position is not None else None,
        yr_high_usd=round(yr_high, 2),
        yr_low_usd=round(yr_low, 2),
        trend_14d_pct_per_day=round(trend_pct_per_day, 3),
        signal_score=round(signal_score, 1),
        data_points=len(parsed),
    )


def compute_signals_bulk(
    items: list[tuple[str, list[dict], Optional[float]]],
) -> list[ItemSignal]:
    """
    Compute signals for multiple items.
    items: list of (market_hash_name, history_rows, current_price_usd)
    Returns list sorted by signal_score descending, skipping items with insufficient data.
    """
    results = []
    for name, rows, price in items:
        sig = compute_signal(name, rows, price)
        if sig is not None:
            results.append(sig)
    results.sort(key=lambda s: s.signal_score, reverse=True)
    return results
