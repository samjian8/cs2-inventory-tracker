"use client";

import { useEffect, useState, useCallback } from "react";
import { useRouter } from "next/navigation";
import { getToken, isLoggedIn } from "@/lib/auth";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

// Module-level cache — survives navigation within the session
const CACHE_TTL_MS = 5 * 60 * 1000; // 5 minutes
let cachedRows: SignalRow[] | null = null;
let cachedAt: number | null = null;

type SignalRow = {
  market_hash_name: string;
  current_price_usd: number;
  signal_score: number;
  vs_30d_pct: number | null;
  vs_60d_pct: number | null;
  vs_90d_pct: number | null;
  avg_30d_usd: number | null;
  yr_position: number | null;
  yr_high_usd: number | null;
  yr_low_usd: number | null;
  trend_14d_pct_per_day: number | null;
  data_points: number;
};

type SortKey = "signal_score" | "current_price_usd" | "vs_30d_pct" | "yr_position";
type LoadState = "idle" | "loading" | "seeding" | "loaded" | "error" | "unauthed";
type SeedStatus = { seeded_count: number; seeding_in_progress: boolean; wave1_target: number; wave2_target: number } | null;

function formatUsd(v: number | null): string {
  if (v === null) return "—";
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(v);
}

function formatPct(v: number | null): string {
  if (v === null) return "—";
  const sign = v >= 0 ? "+" : "";
  return `${sign}${v.toFixed(1)}%`;
}

function ScoreBadge({ score }: { score: number }) {
  let bg = "bg-gray-700 text-gray-300";
  if (score >= 80) bg = "bg-green-500/20 text-green-400 ring-1 ring-green-500/30";
  else if (score >= 60) bg = "bg-emerald-500/15 text-emerald-400 ring-1 ring-emerald-500/25";
  else if (score >= 40) bg = "bg-yellow-500/10 text-yellow-400 ring-1 ring-yellow-500/20";
  else if (score >= 20) bg = "bg-orange-500/10 text-orange-400 ring-1 ring-orange-500/20";
  return (
    <span className={`inline-flex items-center rounded-md px-2 py-0.5 text-xs font-bold tabular-nums ${bg}`}>
      {score.toFixed(0)}
    </span>
  );
}

function PctCell({ value }: { value: number | null }) {
  if (value === null) return <span className="text-gray-600">—</span>;
  const positive = value >= 0;
  return (
    <span className={`tabular-nums font-medium ${positive ? "text-green-400" : "text-red-400"}`}>
      {formatPct(value)}
    </span>
  );
}

function YrBar({ position }: { position: number | null }) {
  if (position === null) return <span className="text-gray-600">—</span>;
  const pct = Math.round(position * 100);
  const fill = position <= 0.3 ? "bg-green-500" : position <= 0.6 ? "bg-yellow-500" : "bg-red-500";
  return (
    <div className="flex items-center gap-2">
      <div className="relative h-1.5 w-16 overflow-hidden rounded-full bg-white/10">
        <div className={`absolute left-0 top-0 h-full rounded-full ${fill}`} style={{ width: `${pct}%` }} />
      </div>
      <span className="text-xs text-gray-500 tabular-nums">{pct}%</span>
    </div>
  );
}

function TrendCell({ value }: { value: number | null }) {
  if (value === null) return <span className="text-gray-600">—</span>;
  const up = value > 0.05;
  const down = value < -0.05;
  return (
    <span className={`text-xs tabular-nums ${up ? "text-green-400" : down ? "text-red-400" : "text-gray-500"}`}>
      {up ? "▲" : down ? "▼" : "─"} {Math.abs(value).toFixed(2)}%/d
    </span>
  );
}

function SortHeader({
  label,
  sortKey,
  current,
  onClick,
}: {
  label: string;
  sortKey: SortKey;
  current: SortKey;
  onClick: (k: SortKey) => void;
}) {
  const active = current === sortKey;
  return (
    <th
      className="cursor-pointer select-none px-4 py-3 text-right text-xs font-medium uppercase tracking-widest hover:text-gray-200"
      onClick={() => onClick(sortKey)}
    >
      <span className={active ? "text-accent" : "text-gray-500"}>
        {label} {active ? "▾" : ""}
      </span>
    </th>
  );
}

export default function InvestPage() {
  const router = useRouter();
  const isCacheHit = cachedRows !== null && cachedAt !== null && Date.now() - cachedAt < CACHE_TTL_MS;
  const [rows, setRows] = useState<SignalRow[]>(cachedRows ?? []);
  const [loadState, setLoadState] = useState<LoadState>(isCacheHit ? "loaded" : "idle");
  const [seedStatus, setSeedStatus] = useState<SeedStatus>(null);
  const [sortKey, setSortKey] = useState<SortKey>("signal_score");
  const [minPrice, setMinPrice] = useState(1);
  const [limit, setLimit] = useState(50);

  const fetchStatus = useCallback(async () => {
    const token = getToken();
    try {
      const res = await fetch(`${API_URL}/signals/screener/status`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (res.ok) setSeedStatus(await res.json());
    } catch { /* non-critical */ }
  }, []);

  const fetchScreener = useCallback(async (force = false) => {
    if (!isLoggedIn()) {
      setLoadState("unauthed");
      return;
    }
    // Use cache if fresh and not a forced refresh
    if (!force && cachedRows !== null && cachedAt !== null && Date.now() - cachedAt < CACHE_TTL_MS) {
      setRows(cachedRows);
      setLoadState("loaded");
      return;
    }
    setLoadState("loading");
    try {
      const token = getToken();
      const url = `${API_URL}/signals/screener?limit=${limit}&min_price_usd=${minPrice}${force ? "&force=true" : ""}`;
      const [res] = await Promise.all([
        fetch(url, {
          headers: { Authorization: `Bearer ${token}` },
        }),
        fetchStatus(),
      ]);
      if (res.status === 401) {
        setLoadState("unauthed");
        return;
      }
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data: SignalRow[] = await res.json();
      cachedRows = data;
      cachedAt = Date.now();
      setRows(data);
      setLoadState(data.length === 0 ? "seeding" : "loaded");
    } catch {
      setLoadState("error");
    }
  }, [limit, minPrice, fetchStatus]);

  useEffect(() => {
    if (!isLoggedIn()) {
      router.replace("/");
      return;
    }
    // isCacheHit is captured at render time — skip fetch if we already populated from cache
    if (!isCacheHit) {
      fetchScreener();
    }
  }, [router, fetchScreener, isCacheHit]);

  // Auto-poll every 20s while seeding so results appear without manual refresh
  useEffect(() => {
    if (loadState !== "seeding") return;
    const interval = setInterval(() => {
      fetchScreener();
    }, 20_000);
    return () => clearInterval(interval);
  }, [loadState, fetchScreener]);

  const sorted = [...rows].sort((a, b) => {
    if (sortKey === "vs_30d_pct") {
      return (b.vs_30d_pct ?? -Infinity) - (a.vs_30d_pct ?? -Infinity);
    }
    if (sortKey === "yr_position") {
      // lower = better, so sort ascending
      return (a.yr_position ?? Infinity) - (b.yr_position ?? Infinity);
    }
    if (sortKey === "current_price_usd") {
      return b.current_price_usd - a.current_price_usd;
    }
    return b.signal_score - a.signal_score;
  });

  return (
    <div className="min-h-screen bg-surface">
      {/* Header */}
      <header className="border-b border-white/5 bg-surface-raised px-6 py-4">
        <div className="mx-auto flex max-w-7xl items-center justify-between">
          <div className="flex items-center gap-4">
            <button
              onClick={() => router.push("/dashboard")}
              className="flex h-8 w-8 items-center justify-center rounded-lg bg-accent text-surface font-black text-sm"
            >
              CS
            </button>
            <nav className="flex items-center gap-1 text-sm">
              <button
                onClick={() => router.push("/dashboard")}
                className="rounded px-3 py-1.5 text-gray-400 hover:text-white transition"
              >
                Portfolio
              </button>
              <span className="text-gray-700">/</span>
              <span className="rounded px-3 py-1.5 text-white font-medium">Market Screener</span>
            </nav>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-6 py-8">
        {/* Page header */}
        <div className="mb-6">
          <h1 className="text-2xl font-bold text-white">Market Screener</h1>
          <p className="mt-1 text-sm text-gray-500">
            Investment signals across the CS2 market. Higher score = stronger buy opportunity based on historical price patterns.
          </p>
        </div>

        {/* Disclaimer */}
        <div className="mb-6 rounded-lg border border-yellow-500/15 bg-yellow-500/5 px-4 py-3 text-xs text-yellow-500/80">
          <strong>Disclaimer:</strong> Signals are based on historical price patterns only. CS2 skin prices can spike or crash
          due to game updates, case releases, and Valve decisions that no model can predict. This is informational, not financial advice.
        </div>

        {/* Controls */}
        <div className="mb-4 flex flex-wrap items-center gap-4">
          <div className="flex items-center gap-2 text-sm">
            <label className="text-gray-500">Min price</label>
            <select
              value={minPrice}
              onChange={(e) => setMinPrice(Number(e.target.value))}
              className="rounded-md border border-white/10 bg-surface-raised px-3 py-1.5 text-sm text-gray-200 focus:outline-none focus:ring-1 focus:ring-accent"
            >
              {[0, 1, 5, 10, 25, 50, 100].map((v) => (
                <option key={v} value={v}>${v}</option>
              ))}
            </select>
          </div>
          <div className="flex items-center gap-2 text-sm">
            <label className="text-gray-500">Show</label>
            <select
              value={limit}
              onChange={(e) => setLimit(Number(e.target.value))}
              className="rounded-md border border-white/10 bg-surface-raised px-3 py-1.5 text-sm text-gray-200 focus:outline-none focus:ring-1 focus:ring-accent"
            >
              {[25, 50, 100, 200].map((v) => (
                <option key={v} value={v}>{v} items</option>
              ))}
            </select>
          </div>
          <button
            onClick={() => fetchScreener(true)}
            disabled={loadState === "loading"}
            className="ml-auto rounded-md bg-accent px-4 py-1.5 text-sm font-medium text-surface hover:bg-accent-hover disabled:opacity-50 transition"
          >
            {loadState === "loading" ? "Loading…" : "Refresh"}
          </button>
        </div>

        {/* States */}
        {loadState === "loading" && (
          <div className="flex flex-col items-center gap-3 py-24 text-gray-500">
            <div className="h-8 w-8 animate-spin rounded-full border-2 border-gray-600 border-t-accent" />
            <p className="text-sm">Scoring items…</p>
          </div>
        )}

        {loadState === "seeding" && (
          <div className="rounded-xl border border-accent/20 bg-accent/5 px-6 py-10 text-center">
            <div className="mb-4 flex justify-center">
              <div className="h-7 w-7 animate-spin rounded-full border-2 border-accent/30 border-t-accent" />
            </div>
            <p className="text-lg font-semibold text-accent">Building price history cache…</p>
            {seedStatus && (
              <>
                <p className="mt-2 text-sm text-gray-400">
                  {seedStatus.seeded_count} / {seedStatus.wave2_target} items fetched from Steam
                </p>
                <div className="mx-auto mt-3 h-1.5 w-48 overflow-hidden rounded-full bg-white/10">
                  <div
                    className="h-full rounded-full bg-accent transition-all duration-500"
                    style={{ width: `${Math.min(100, (seedStatus.seeded_count / seedStatus.wave2_target) * 100)}%` }}
                  />
                </div>
                <p className="mt-2 text-xs text-gray-600">
                  First results appear after ~{seedStatus.wave1_target} items · auto-refreshing every 20s
                </p>
              </>
            )}
            {!seedStatus && (
              <p className="mt-2 text-sm text-gray-400">
                Seeding top 500 CS2 items from Steam — auto-refreshing every 20s
              </p>
            )}
          </div>
        )}

        {loadState === "error" && (
          <div className="rounded-xl border border-red-500/20 bg-red-500/5 px-6 py-8 text-center">
            <p className="text-lg font-semibold text-red-400">Failed to load screener</p>
            <p className="mt-2 text-sm text-gray-400">Check that the backend is running and try again.</p>
          </div>
        )}

        {/* Screener table */}
        {loadState === "loaded" && sorted.length > 0 && (
          <>
            <div className="mb-2 text-xs text-gray-600">
              {sorted.length} items scored &middot; click column headers to sort
            </div>
            <div className="overflow-hidden rounded-xl border border-white/5">
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-white/5 bg-surface-raised text-left">
                      <th className="px-4 py-3 text-xs font-medium uppercase tracking-widest text-gray-500">
                        Item
                      </th>
                      <SortHeader
                        label="Score"
                        sortKey="signal_score"
                        current={sortKey}
                        onClick={setSortKey}
                      />
                      <SortHeader
                        label="Price"
                        sortKey="current_price_usd"
                        current={sortKey}
                        onClick={setSortKey}
                      />
                      <SortHeader
                        label="vs 30d avg"
                        sortKey="vs_30d_pct"
                        current={sortKey}
                        onClick={setSortKey}
                      />
                      <th className="px-4 py-3 text-right text-xs font-medium uppercase tracking-widest text-gray-500">
                        vs 60d avg
                      </th>
                      <th className="px-4 py-3 text-right text-xs font-medium uppercase tracking-widest text-gray-500">
                        vs 90d avg
                      </th>
                      <SortHeader
                        label="1yr position"
                        sortKey="yr_position"
                        current={sortKey}
                        onClick={setSortKey}
                      />
                      <th className="px-4 py-3 text-right text-xs font-medium uppercase tracking-widest text-gray-500">
                        14d trend
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {sorted.map((row) => (
                      <tr
                        key={row.market_hash_name}
                        className="border-b border-white/5 bg-surface last:border-0 hover:bg-surface-raised transition-colors"
                      >
                        <td className="px-4 py-3">
                          <span className="text-white">{row.market_hash_name}</span>
                          <span className="ml-2 text-xs text-gray-600">
                            {row.data_points}d data
                          </span>
                        </td>
                        <td className="px-4 py-3 text-right">
                          <ScoreBadge score={row.signal_score} />
                        </td>
                        <td className="px-4 py-3 text-right text-gray-300 tabular-nums">
                          {formatUsd(row.current_price_usd)}
                        </td>
                        <td className="px-4 py-3 text-right">
                          <PctCell value={row.vs_30d_pct} />
                        </td>
                        <td className="px-4 py-3 text-right">
                          <PctCell value={row.vs_60d_pct} />
                        </td>
                        <td className="px-4 py-3 text-right">
                          <PctCell value={row.vs_90d_pct} />
                        </td>
                        <td className="px-4 py-3 text-right">
                          <YrBar position={row.yr_position} />
                        </td>
                        <td className="px-4 py-3 text-right">
                          <TrendCell value={row.trend_14d_pct_per_day} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </>
        )}
      </main>
    </div>
  );
}
