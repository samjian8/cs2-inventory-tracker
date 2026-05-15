"""
Investment signal generation service.

For each item's price history, computes:
  - current price vs 30/60/90-day VWAP (volume-weighted, calendar-day windows)
  - position within 1-year high/low range  (0 = at low, 1 = at high)
  - 14-day price trend via linear regression slope
  - liquidity gate: -20 pt penalty if no trade in the last 7 days
  - composite signal score  (0–100; higher = stronger buy opportunity)

Signal score interpretation:
  80–100  Strong buy signal
  60–79   Moderate buy signal
  40–59   Neutral
  20–39   Hold / slight caution
  0–19    Near year high / poor risk-reward

Falling-knife guard:
  Items in the bottom 25% of their 1-year range with a negative 14-day trend
  are capped at 40 (Neutral) until the slope turns non-negative.

All math uses only the standard library — no numpy/scipy dependency.
"""
from __future__ import annotations

import statistics
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Optional

# (date, price_usd, volume) — canonical parsed row type used throughout
_Row = tuple[date, float, int]


@dataclass
class ItemSignal:
    market_hash_name: str
    current_price_usd: float
    # vs moving averages: positive = below average (potential value)
    vs_30d_pct: Optional[float]   # (vwap30 - current) / vwap30 * 100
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
    data_points: int            # how many history rows were available
    days_since_last_trade: Optional[int]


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


def _vwap(entries: list[_Row]) -> Optional[float]:
    """Volume-weighted average price. Filters low-volume manipulation."""
    if not entries:
        return None
    total_vol = sum(v for _, _, v in entries)
    if total_vol == 0:
        return None
    return sum(p * v for _, p, v in entries) / total_vol


def _entries_in_window(parsed: list[_Row], most_recent: date, days: int) -> list[_Row]:
    """Return rows whose date falls within `days` calendar days of `most_recent`."""
    cutoff = most_recent - timedelta(days=days)
    return [(d, p, v) for d, p, v in parsed if d >= cutoff]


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

    # --- Parse rows: extract date, price, volume (default volume=1 if missing) ---
    parsed: list[_Row] = []
    for row in history_rows:
        try:
            d = date.fromisoformat(row["price_date"])
            p = float(row["price_usd"])
            if p <= 0:
                continue
            vol = int(row["volume"]) if row.get("volume") is not None else 1
            vol = max(1, vol)  # ensure positive weight
            parsed.append((d, p, vol))
        except (ValueError, KeyError, TypeError):
            continue

    if len(parsed) < 14:
        return None

    parsed.sort(key=lambda x: x[0])
    most_recent_date = parsed[-1][0]
    prices = [p for _, p, _ in parsed]

    current = current_price_usd if current_price_usd and current_price_usd > 0 else prices[-1]

    # --- Liquidity gate: days since the most recent trade ---
    days_since_last_trade: Optional[int] = (datetime.now(timezone.utc).date() - most_recent_date).days

    # --- VWAP moving averages (calendar-day windows, not row count) ---
    w30 = _entries_in_window(parsed, most_recent_date, 30)
    w60 = _entries_in_window(parsed, most_recent_date, 60)
    w90 = _entries_in_window(parsed, most_recent_date, 90)

    # Require at least 7 data points per window to produce a meaningful VWAP
    avg_30d = _vwap(w30) if len(w30) >= 7 else None
    avg_60d = _vwap(w60) if len(w60) >= 7 else None
    avg_90d = _vwap(w90) if len(w90) >= 7 else None

    def vs_avg(avg: Optional[float]) -> Optional[float]:
        if avg is None or avg == 0:
            return None
        return (avg - current) / avg * 100  # positive = below average

    vs_30d = vs_avg(avg_30d)
    vs_60d = vs_avg(avg_60d)
    vs_90d = vs_avg(avg_90d)

    # --- 1-year range position (calendar-day window) ---
    yr_entries = _entries_in_window(parsed, most_recent_date, 365)
    yr_prices = [p for _, p, _ in yr_entries]
    yr_high = max(yr_prices)
    yr_low = min(yr_prices)
    yr_range = yr_high - yr_low
    yr_position = (current - yr_low) / yr_range if yr_range > 0 else None

    # --- 14-day trend (calendar-day window) ---
    last_14_entries = _entries_in_window(parsed, most_recent_date, 14)
    last_14_prices = [p for _, p, _ in last_14_entries]
    slope = _simple_linear_slope(last_14_prices)
    trend_pct_per_day = (slope / current * 100) if current > 0 else 0.0

    # --- Composite signal score (0–100) ---
    score = 0.0

    # 1. Below 30d VWAP: up to 30 pts
    #    Full 30 pts if ≥10% below avg; scaled linearly for smaller discounts
    if vs_30d is not None:
        score += max(0.0, min(30.0, vs_30d * 3.0))

    # 2. Below 90d VWAP: up to 20 pts
    #    Full 20 pts if ≥10% below avg
    if vs_90d is not None:
        score += max(0.0, min(20.0, vs_90d * 2.0))

    # 3. Year-range position: up to 30 pts
    #    Full 30 pts at the year low; 0 pts at the year high
    if yr_position is not None:
        score += max(0.0, (1.0 - yr_position) * 30.0)

    # 4. 14-day trend: up to 20 pts (mild uptrend is good; strong downtrend subtracts)
    #    +20 if rising >1%/day, +10 flat, –10 if falling >1%/day
    trend_pts = trend_pct_per_day * 10.0
    score += max(-10.0, min(20.0, trend_pts))

    # 5. Liquidity penalty: -20 pts if no trade in the last 7 days
    if days_since_last_trade is not None and days_since_last_trade > 7:
        score -= 20.0

    # 6. Falling-knife guard: items in the bottom 25% of their 1-year range with a
    #    negative 14-day trend are capped at 40 until the slope turns non-negative.
    if yr_position is not None and yr_position <= 0.25 and trend_pct_per_day < 0.0:
        score = min(score, 40.0)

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
        days_since_last_trade=days_since_last_trade,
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
