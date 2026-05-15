"use client";

import { useEffect, useState, useCallback } from "react";
import { useRouter } from "next/navigation";
import { getToken, isLoggedIn } from "@/lib/auth";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

const CACHE_TTL_MS = 5 * 60 * 1000;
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
type SeedStatus = {
  seeded_count: number;
  seeding_in_progress: boolean;
  wave1_target: number;
  wave2_target: number;
} | null;

function usd(v: number | null): string {
  if (v === null) return "—";
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(v);
}

function signedPct(v: number | null): string {
  if (v === null) return "—";
  return `${v >= 0 ? "+" : ""}${v.toFixed(1)}%`;
}

function ScoreBadge({ score }: { score: number }) {
  const [bg, text] =
    score >= 80 ? ["bg-green-500/15 ring-green-500/25", "text-green-400"] :
    score >= 60 ? ["bg-emerald-500/10 ring-emerald-500/20", "text-emerald-400"] :
    score >= 40 ? ["bg-yellow-500/10 ring-yellow-500/20", "text-yellow-400"] :
    score >= 20 ? ["bg-orange-500/10 ring-orange-500/20", "text-orange-400"] :
                  ["bg-white/5 ring-white/10", "text-gray-500"];
  return (
    <span className={`inline-flex items-center rounded px-2 py-0.5 font-mono text-xs font-bold ring-1 ${bg} ${text}`}>
      {score.toFixed(0)}
    </span>
  );
}

function PctCell({ value }: { value: number | null }) {
  if (value === null) return <span className="text-gray-700">—</span>;
  return (
    <span className={`font-mono text-xs ${value >= 0 ? "text-green-400" : "text-red-400"}`}>
      {signedPct(value)}
    </span>
  );
}

function YrBar({ position }: { position: number | null }) {
  if (position === null) return <span className="text-gray-700">—</span>;
  const pct = Math.round(position * 100);
  const fill =
    position <= 0.3 ? "bg-green-500" :
    position <= 0.6 ? "bg-yellow-500" :
    "bg-red-500";
  return (
    <div className="flex items-center justify-end gap-2">
      <div className="relative h-1 w-12 overflow-hidden rounded-full bg-white/8">
        <div className={`absolute left-0 top-0 h-full rounded-full ${fill}`} style={{ width: `${pct}%` }} />
      </div>
      <span className="w-7 text-right font-mono text-xs text-gray-500">{pct}%</span>
    </div>
  );
}

function TrendCell({ value }: { value: number | null }) {
  if (value === null) return <span className="text-gray-700">—</span>;
  const up = value > 0.05;
  const dn = value < -0.05;
  return (
    <span className={`font-mono text-xs ${up ? "text-green-400" : dn ? "text-red-400" : "text-gray-600"}`}>
      {up ? "▲" : dn ? "▼" : "─"} {Math.abs(value).toFixed(2)}%/d
    </span>
  );
}

function SortTh({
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
      className="cursor-pointer select-none px-4 py-2.5 text-right text-xs font-medium uppercase tracking-wider text-gray-600 hover:text-gray-300 transition-colors"
      onClick={() => onClick(sortKey)}
    >
      <span className={active ? "text-accent" : ""}>{label}{active ? " ▾" : ""}</span>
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
    if (!isLoggedIn()) { setLoadState("unauthed"); return; }
    if (!force && cachedRows !== null && cachedAt !== null && Date.now() - cachedAt < CACHE_TTL_MS) {
      setRows(cachedRows); setLoadState("loaded"); return;
    }
    setLoadState("loading");
    try {
      const token = getToken();
      // Always fetch the full 200-item list and filter client-side so that
      // changing limit/minPrice dropdowns never requires a new network request.
      const url = `${API_URL}/signals/screener?limit=200&min_price_usd=0${force ? "&force=true" : ""}`;
      const [res] = await Promise.all([
        fetch(url, { headers: { Authorization: `Bearer ${token}` } }),
        fetchStatus(),
      ]);
      if (res.status === 401) { setLoadState("unauthed"); return; }
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data: SignalRow[] = await res.json();
      cachedRows = data; cachedAt = Date.now();
      setRows(data);
      setLoadState(data.length === 0 ? "seeding" : "loaded");
    } catch {
      setLoadState("error");
    }
  }, [fetchStatus]);

  useEffect(() => {
    if (!isLoggedIn()) { router.replace("/"); return; }
    if (!isCacheHit) fetchScreener();
  }, [router, fetchScreener, isCacheHit]);

  useEffect(() => {
    if (loadState !== "seeding") return;
    const id = setInterval(() => fetchScreener(), 20_000);
    return () => clearInterval(id);
  }, [loadState, fetchScreener]);

  const sorted = rows
    .filter((r) => r.current_price_usd >= minPrice)
    .sort((a, b) => {
      if (sortKey === "vs_30d_pct") return (b.vs_30d_pct ?? -Infinity) - (a.vs_30d_pct ?? -Infinity);
      if (sortKey === "yr_position") return (a.yr_position ?? Infinity) - (b.yr_position ?? Infinity);
      if (sortKey === "current_price_usd") return b.current_price_usd - a.current_price_usd;
      return b.signal_score - a.signal_score;
    })
    .slice(0, limit);

  return (
    <div className="min-h-screen bg-surface">
      <header className="border-b border-white/5 bg-surface-raised">
        <div className="mx-auto flex h-12 max-w-7xl items-center justify-between px-6">
          <div className="flex items-center gap-5">
            <div className="flex items-center gap-2">
              <button
                onClick={() => router.push("/dashboard")}
                className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-accent font-black text-xs text-surface select-none"
              >
                CS
              </button>
              <span className="text-sm font-semibold text-white">CS2 Portfolio</span>
            </div>
            <nav className="hidden items-center gap-0.5 sm:flex">
              <button
                onClick={() => router.push("/dashboard")}
                className="rounded px-2.5 py-1 text-xs text-gray-500 hover:text-white transition-colors"
              >
                Portfolio
              </button>
              <span className="rounded px-2.5 py-1 text-xs font-medium text-white bg-white/5">
                Screener
              </span>
            </nav>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-6 py-8">
        <div className="mb-6">
          <h1 className="text-lg font-semibold text-white">Market Screener</h1>
          <p className="mt-0.5 text-xs text-gray-600">
            Investment signals across the CS2 market. Higher score = stronger buy opportunity based on historical price patterns.
          </p>
        </div>

        {/* Disclaimer */}
        <div className="mb-5 rounded-lg border border-yellow-500/10 bg-yellow-500/5 px-4 py-2.5 text-xs text-yellow-600">
          Signals are based on historical price patterns only — not financial advice. CS2 skin prices can spike or crash due to game updates or Valve decisions.
        </div>

        {/* Controls */}
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-2 rounded-lg border border-white/5 bg-surface-raised px-3 py-2 text-xs">
            <span className="text-gray-600">Min price</span>
            <select
              value={minPrice}
              onChange={(e) => setMinPrice(Number(e.target.value))}
              className="bg-transparent text-gray-300 outline-none"
            >
              {[0, 1, 5, 10, 25, 50, 100].map((v) => (
                <option key={v} value={v} className="bg-surface-raised">${v}</option>
              ))}
            </select>
          </div>
          <div className="flex items-center gap-2 rounded-lg border border-white/5 bg-surface-raised px-3 py-2 text-xs">
            <span className="text-gray-600">Show</span>
            <select
              value={limit}
              onChange={(e) => setLimit(Number(e.target.value))}
              className="bg-transparent text-gray-300 outline-none"
            >
              {[25, 50, 100, 200].map((v) => (
                <option key={v} value={v} className="bg-surface-raised">{v}</option>
              ))}
            </select>
          </div>
          <button
            onClick={() => fetchScreener(true)}
            disabled={loadState === "loading"}
            className="ml-auto rounded-lg border border-white/5 bg-surface-raised px-4 py-2 text-xs text-gray-400 hover:text-white hover:border-white/10 disabled:opacity-40 transition"
          >
            {loadState === "loading" ? "Loading…" : "Refresh"}
          </button>
        </div>

        {loadState === "loading" && (
          <div className="flex flex-col items-center gap-3 py-32 text-gray-600">
            <div className="h-5 w-5 animate-spin rounded-full border-2 border-gray-700 border-t-accent" />
            <p className="text-xs">Scoring items…</p>
          </div>
        )}

        {loadState === "seeding" && (
          <div className="rounded-xl border border-accent/10 bg-accent/5 px-6 py-10 text-center">
            <div className="mb-4 flex justify-center">
              <div className="h-5 w-5 animate-spin rounded-full border-2 border-accent/20 border-t-accent" />
            </div>
            <p className="text-sm font-medium text-accent">Building price history cache…</p>
            {seedStatus && (
              <>
                <p className="mt-2 text-xs text-gray-500">
                  {seedStatus.seeded_count} / {seedStatus.wave2_target} items fetched from Steam
                </p>
                <div className="mx-auto mt-3 h-0.5 w-40 overflow-hidden rounded-full bg-white/5">
                  <div
                    className="h-full bg-accent transition-all duration-500"
                    style={{ width: `${Math.min(100, (seedStatus.seeded_count / seedStatus.wave2_target) * 100)}%` }}
                  />
                </div>
                <p className="mt-3 text-xs text-gray-700">Auto-refreshing every 20s</p>
              </>
            )}
          </div>
        )}

        {loadState === "error" && (
          <div className="rounded-xl border border-red-500/15 bg-red-500/5 px-6 py-8 text-center">
            <p className="text-sm font-medium text-red-400">Failed to load screener</p>
            <p className="mt-1 text-xs text-gray-600">Check that the backend is running and try again.</p>
          </div>
        )}

        {loadState === "loaded" && sorted.length > 0 && (
          <>
            <p className="mb-2 text-xs text-gray-700">
              {sorted.length} items scored
            </p>
            <div className="overflow-hidden rounded-xl border border-white/5">
              <div className="overflow-x-auto">
                <table className="w-full">
                  <thead>
                    <tr className="border-b border-white/5 bg-surface-raised">
                      <th className="px-4 py-2.5 text-left text-xs font-medium uppercase tracking-wider text-gray-600">
                        Item
                      </th>
                      <SortTh label="Score" sortKey="signal_score" current={sortKey} onClick={setSortKey} />
                      <SortTh label="Price" sortKey="current_price_usd" current={sortKey} onClick={setSortKey} />
                      <SortTh label="vs 30d" sortKey="vs_30d_pct" current={sortKey} onClick={setSortKey} />
                      <th className="px-4 py-2.5 text-right text-xs font-medium uppercase tracking-wider text-gray-600">vs 60d</th>
                      <th className="px-4 py-2.5 text-right text-xs font-medium uppercase tracking-wider text-gray-600">vs 90d</th>
                      <SortTh label="1yr pos" sortKey="yr_position" current={sortKey} onClick={setSortKey} />
                      <th className="px-4 py-2.5 text-right text-xs font-medium uppercase tracking-wider text-gray-600">14d trend</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/5">
                    {sorted.map((row) => (
                      <tr key={row.market_hash_name} className="bg-surface hover:bg-surface-raised transition-colors">
                        <td className="px-4 py-2.5">
                          <span className="text-sm text-white">{row.market_hash_name}</span>
                          <span className="ml-2 font-mono text-xs text-gray-700">{row.data_points}d</span>
                        </td>
                        <td className="px-4 py-2.5 text-right"><ScoreBadge score={row.signal_score} /></td>
                        <td className="px-4 py-2.5 text-right font-mono text-sm text-gray-300">{usd(row.current_price_usd)}</td>
                        <td className="px-4 py-2.5 text-right"><PctCell value={row.vs_30d_pct} /></td>
                        <td className="px-4 py-2.5 text-right"><PctCell value={row.vs_60d_pct} /></td>
                        <td className="px-4 py-2.5 text-right"><PctCell value={row.vs_90d_pct} /></td>
                        <td className="px-4 py-2.5 text-right"><YrBar position={row.yr_position} /></td>
                        <td className="px-4 py-2.5 text-right"><TrendCell value={row.trend_14d_pct_per_day} /></td>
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
