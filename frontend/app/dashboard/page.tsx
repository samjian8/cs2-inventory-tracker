"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { fetchMe, clearToken, getToken, isLoggedIn } from "@/lib/auth";
import PortfolioChart, { SnapshotPoint } from "@/components/PortfolioChart";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

type User = {
  id: string;
  steam_id: string;
  steam_display_name: string | null;
  avatar_url: string | null;
};

type InventoryItem = {
  asset_id: string;
  market_hash_name: string;
  icon_url: string | null;
  current_price_usd: number | null;
  cost_basis_usd: number | null;
};

type SortKey = "current_price_usd" | "cost_basis_usd" | "pnl";
type SortDir = "asc" | "desc";

async function fetchSnapshots(apiUrl: string): Promise<SnapshotPoint[]> {
  const token = getToken();
  const res = await fetch(`${apiUrl}/snapshots`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) return [];
  return res.json();
}

async function updateCostBasis(
  apiUrl: string,
  assetId: string,
  costBasisUsd: number | null
): Promise<boolean> {
  const token = getToken();
  const res = await fetch(`${apiUrl}/inventory/${assetId}/cost-basis`, {
    method: "PATCH",
    headers: {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ cost_basis_usd: costBasisUsd }),
  });
  return res.ok;
}

async function fetchInventory(
  apiUrl: string
): Promise<InventoryItem[] | "private" | "no_api_key" | "rate_limited" | "error"> {
  const token = getToken();
  const res = await fetch(`${apiUrl}/inventory/sync`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (res.status === 403) return "private";
  if (res.status === 429) return "rate_limited";
  if (res.status === 500) {
    const body = await res.json().catch(() => ({}));
    if (body?.detail?.includes("API key")) return "no_api_key";
  }
  if (!res.ok) return "error";
  return res.json();
}

function usd(value: number | null): string {
  if (value === null) return "—";
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: 2,
  }).format(value);
}

function pct(value: number): string {
  return `${value >= 0 ? "+" : ""}${value.toFixed(1)}%`;
}

function SortTh({
  label,
  sortKey,
  current,
  dir,
  onSort,
}: {
  label: string;
  sortKey: SortKey;
  current: SortKey;
  dir: SortDir;
  onSort: (k: SortKey) => void;
}) {
  const active = current === sortKey;
  return (
    <th
      className="cursor-pointer select-none px-4 py-2.5 text-right text-xs font-medium uppercase tracking-wider text-gray-600 hover:text-gray-300 transition-colors"
      onClick={() => onSort(sortKey)}
    >
      <span className={active ? "text-accent" : ""}>
        {label}
        {active ? (dir === "desc" ? " ▾" : " ▴") : ""}
      </span>
    </th>
  );
}

export default function Dashboard() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [items, setItems] = useState<InventoryItem[]>([]);
  const [snapshots, setSnapshots] = useState<SnapshotPoint[]>([]);
  const [inventoryState, setInventoryState] = useState<
    "loading" | "loaded" | "private" | "no_api_key" | "rate_limited" | "error"
  >("loading");
  const [sortKey, setSortKey] = useState<SortKey>("current_price_usd");
  const [sortDir, setSortDir] = useState<SortDir>("desc");
  const [editingAssetId, setEditingAssetId] = useState<string | null>(null);
  const [editDraft, setEditDraft] = useState<string>("");
  const isSavingRef = useRef(false);

  useEffect(() => {
    if (!isLoggedIn()) { router.replace("/"); return; }
    fetchMe(API_URL).then((data) => {
      if (!data) { router.replace("/"); return; }
      setUser(data);
    });
    fetchSnapshots(API_URL).then(setSnapshots);
    fetchInventory(API_URL).then((result) => {
      if (result === "private" || result === "error" || result === "no_api_key" || result === "rate_limited") {
        setInventoryState(result);
      } else {
        setItems(result);
        setInventoryState("loaded");
      }
    });
  }, [router]);

  function handleSort(key: SortKey) {
    if (sortKey === key) setSortDir((d) => (d === "desc" ? "asc" : "desc"));
    else { setSortKey(key); setSortDir("desc"); }
  }

  function handleEditStart(assetId: string, currentValue: number | null) {
    setEditingAssetId(assetId);
    setEditDraft(currentValue !== null ? String(currentValue) : "");
  }

  function handleEditCancel() {
    isSavingRef.current = false;
    setEditingAssetId(null);
    setEditDraft("");
  }

  async function handleEditSave(assetId: string) {
    if (isSavingRef.current) return;
    isSavingRef.current = true;

    const trimmed = editDraft.trim();
    const parsed = trimmed === "" ? null : parseFloat(trimmed);
    if (trimmed !== "" && (isNaN(parsed!) || parsed! < 0)) {
      handleEditCancel();
      return;
    }

    const ok = await updateCostBasis(API_URL, assetId, parsed);
    if (ok) {
      setItems((prev) =>
        prev.map((item) =>
          item.asset_id === assetId ? { ...item, cost_basis_usd: parsed } : item
        )
      );
    }
    isSavingRef.current = false;
    setEditingAssetId(null);
    setEditDraft("");
  }

  const totalValue = items.reduce((s, i) => s + (i.current_price_usd ?? 0), 0);
  const pricedCount = items.filter((i) => i.current_price_usd !== null).length;
  const investedItems = items.filter(
    (i) => i.cost_basis_usd !== null && i.current_price_usd !== null
  );
  const totalInvested = investedItems.reduce((s, i) => s + i.cost_basis_usd!, 0);
  const totalPnL = investedItems.reduce(
    (s, i) => s + (i.current_price_usd! - i.cost_basis_usd!),
    0
  );
  const pnlPct = totalInvested > 0 ? (totalPnL / totalInvested) * 100 : null;

  const sortedItems = [...items].sort((a, b) => {
    let av: number, bv: number;
    if (sortKey === "pnl") {
      av = a.current_price_usd !== null && a.cost_basis_usd !== null ? a.current_price_usd - a.cost_basis_usd : -Infinity;
      bv = b.current_price_usd !== null && b.cost_basis_usd !== null ? b.current_price_usd - b.cost_basis_usd : -Infinity;
    } else if (sortKey === "cost_basis_usd") {
      av = a.cost_basis_usd ?? -Infinity;
      bv = b.cost_basis_usd ?? -Infinity;
    } else {
      av = a.current_price_usd ?? -Infinity;
      bv = b.current_price_usd ?? -Infinity;
    }
    return sortDir === "desc" ? bv - av : av - bv;
  });

  return (
    <div className="min-h-screen bg-surface">
      <header className="border-b border-white/5 bg-surface-raised">
        <div className="mx-auto flex h-12 max-w-6xl items-center justify-between px-6">
          <div className="flex items-center gap-5">
            <div className="flex items-center gap-2">
              <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-accent font-black text-xs text-surface select-none">
                CS
              </div>
              <span className="text-sm font-semibold text-white">CS2 Portfolio</span>
            </div>
            <nav className="hidden items-center gap-0.5 sm:flex">
              <span className="rounded px-2.5 py-1 text-xs font-medium text-white bg-white/5">
                Portfolio
              </span>
              <a
                href="/invest"
                className="rounded px-2.5 py-1 text-xs text-gray-500 hover:text-white transition-colors"
              >
                Screener
              </a>
            </nav>
          </div>

          <div className="flex items-center gap-3">
            {user?.avatar_url && (
              // eslint-disable-next-line @next/next/no-img-element
              <img
                src={user.avatar_url}
                alt=""
                className="h-6 w-6 rounded-full opacity-80"
              />
            )}
            <span className="hidden text-xs text-gray-500 sm:block">
              {user?.steam_display_name ?? user?.steam_id}
            </span>
            <button
              onClick={() => { clearToken(); router.replace("/"); }}
              className="text-xs text-gray-600 hover:text-gray-300 transition-colors"
            >
              Sign out
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-6 py-8">
        {inventoryState === "loaded" && items.length > 0 && (
          <div className="mb-6 rounded-xl border border-white/5 bg-surface-raised">
            {/* Portfolio header */}
            <div className="border-b border-white/5 px-6 py-5">
              <p className="mb-1 text-xs font-medium uppercase tracking-widest text-gray-600">
                Portfolio Value
              </p>
              <div className="flex flex-wrap items-baseline gap-x-8 gap-y-2">
                <span className="font-mono text-3xl font-bold text-white">
                  {usd(totalValue)}
                </span>
                {pnlPct !== null && (
                  <div className="flex items-baseline gap-2">
                    <span
                      className={`font-mono text-lg font-semibold ${
                        totalPnL >= 0 ? "text-green-400" : "text-red-400"
                      }`}
                    >
                      {totalPnL >= 0 ? "+" : ""}
                      {usd(totalPnL)}
                    </span>
                    <span
                      className={`font-mono text-sm ${
                        totalPnL >= 0 ? "text-green-500" : "text-red-500"
                      }`}
                    >
                      ({pct(pnlPct)})
                    </span>
                  </div>
                )}
              </div>
              <div className="mt-2 flex items-center gap-3 text-xs text-gray-600">
                <span>{items.length} items</span>
                <span>·</span>
                <span>{pricedCount} priced</span>
                {totalInvested > 0 && (
                  <>
                    <span>·</span>
                    <span>
                      {usd(totalInvested)} invested
                    </span>
                  </>
                )}
                <span>·</span>
                <span>CSGOTrader prices · daily</span>
              </div>
            </div>
            {/* Chart */}
            <div className="px-6 py-4">
              <PortfolioChart data={snapshots} />
            </div>
          </div>
        )}

        {/* States */}
        {inventoryState === "loading" && (
          <div className="flex flex-col items-center gap-3 py-32 text-gray-600">
            <div className="h-5 w-5 animate-spin rounded-full border-2 border-gray-700 border-t-accent" />
            <p className="text-xs">Syncing inventory…</p>
          </div>
        )}

        {inventoryState === "no_api_key" && (
          <Notice
            color="orange"
            title="Steam API key not configured"
            body={
              <>
                Add <code className="text-white">STEAM_API_KEY</code> to{" "}
                <code className="text-white">backend/.env</code> and restart the server.
              </>
            }
          />
        )}

        {inventoryState === "rate_limited" && (
          <Notice
            color="yellow"
            title="Steam is rate-limiting requests"
            body="Too many requests in a short window. Wait a minute and refresh — cached data will be served once available."
          />
        )}

        {inventoryState === "private" && (
          <Notice
            color="yellow"
            title="Inventory is private"
            body={
              <>
                Set your Steam inventory to{" "}
                <strong className="text-white">Public</strong> in Steam › Privacy
                Settings, then refresh.
              </>
            }
          />
        )}

        {inventoryState === "error" && (
          <Notice
            color="red"
            title="Failed to load inventory"
            body="Steam may be temporarily unavailable. Try refreshing in a moment."
          />
        )}

        {inventoryState === "loaded" && items.length === 0 && (
          <div className="py-32 text-center text-xs text-gray-600">
            No CS2 items found in your inventory.
          </div>
        )}

        {inventoryState === "loaded" && sortedItems.length > 0 && (
          <div className="overflow-hidden rounded-xl border border-white/5">
            <table className="w-full">
              <thead>
                <tr className="border-b border-white/5 bg-surface-raised">
                  <th className="px-4 py-2.5 text-left text-xs font-medium uppercase tracking-wider text-gray-600">
                    Item
                  </th>
                  <SortTh label="Price" sortKey="current_price_usd" current={sortKey} dir={sortDir} onSort={handleSort} />
                  <SortTh label="Paid" sortKey="cost_basis_usd" current={sortKey} dir={sortDir} onSort={handleSort} />
                  <SortTh label="P&L" sortKey="pnl" current={sortKey} dir={sortDir} onSort={handleSort} />
                </tr>
              </thead>
              <tbody className="divide-y divide-white/5">
                {sortedItems.map((item) => {
                  const pnlVal =
                    item.current_price_usd !== null && item.cost_basis_usd !== null
                      ? item.current_price_usd - item.cost_basis_usd
                      : null;
                  const pnlPctItem =
                    pnlVal !== null && item.cost_basis_usd
                      ? (pnlVal / item.cost_basis_usd) * 100
                      : null;

                  return (
                    <tr key={item.asset_id} className="bg-surface hover:bg-surface-raised transition-colors">
                      <td className="flex items-center gap-3 px-4 py-2.5">
                        {item.icon_url ? (
                          // eslint-disable-next-line @next/next/no-img-element
                          <img src={item.icon_url} alt="" className="h-9 w-9 shrink-0 rounded object-contain" />
                        ) : (
                          <div className="h-9 w-9 shrink-0 rounded bg-white/5" />
                        )}
                        <span className="text-sm text-white">{item.market_hash_name}</span>
                      </td>
                      <td className="px-4 py-2.5 text-right">
                        <span className="font-mono text-sm text-gray-300">
                          {usd(item.current_price_usd)}
                        </span>
                      </td>
                      <td className="px-4 py-2.5 text-right">
                        {editingAssetId === item.asset_id ? (
                          <input
                            autoFocus
                            type="number"
                            step="0.01"
                            min="0"
                            placeholder="0.00"
                            value={editDraft}
                            onChange={(e) => setEditDraft(e.target.value)}
                            onBlur={() => handleEditSave(item.asset_id)}
                            onKeyDown={(e) => {
                              if (e.key === "Enter") e.currentTarget.blur();
                              if (e.key === "Escape") {
                                isSavingRef.current = true;
                                e.currentTarget.blur();
                                handleEditCancel();
                              }
                            }}
                            className="w-24 rounded bg-white/10 px-2 py-0.5 text-right font-mono text-sm text-white outline-none focus:ring-1 focus:ring-accent [appearance:textfield] [&::-webkit-inner-spin-button]:appearance-none [&::-webkit-outer-spin-button]:appearance-none"
                          />
                        ) : (
                          <button
                            onClick={() => handleEditStart(item.asset_id, item.cost_basis_usd)}
                            className="group inline-flex items-center justify-end gap-1.5 w-full"
                            title="Click to set purchase price"
                          >
                            <span className={`font-mono text-sm ${item.cost_basis_usd !== null ? "text-gray-400" : "text-gray-700 group-hover:text-gray-500"}`}>
                              {usd(item.cost_basis_usd)}
                            </span>
                            <span className="text-gray-700 group-hover:text-gray-400 transition-colors text-xs leading-none">
                              ✎
                            </span>
                          </button>
                        )}
                      </td>
                      <td className="px-4 py-2.5 text-right">
                        {pnlVal === null ? (
                          <span className="text-sm text-gray-700">—</span>
                        ) : (
                          <div className="flex flex-col items-end">
                            <span
                              className={`font-mono text-sm font-medium ${
                                pnlVal >= 0 ? "text-green-400" : "text-red-400"
                              }`}
                            >
                              {pnlVal >= 0 ? "+" : ""}
                              {usd(pnlVal)}
                            </span>
                            {pnlPctItem !== null && (
                              <span
                                className={`font-mono text-xs ${
                                  pnlVal >= 0 ? "text-green-600" : "text-red-600"
                                }`}
                              >
                                {pct(pnlPctItem)}
                              </span>
                            )}
                          </div>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </main>
    </div>
  );
}

function Notice({
  color,
  title,
  body,
}: {
  color: "orange" | "yellow" | "red";
  title: string;
  body: React.ReactNode;
}) {
  const palette = {
    orange: "border-orange-500/20 bg-orange-500/5 text-orange-400",
    yellow: "border-yellow-500/20 bg-yellow-500/5 text-yellow-400",
    red: "border-red-500/20 bg-red-500/5 text-red-400",
  }[color];
  return (
    <div className={`rounded-xl border px-6 py-8 text-center ${palette}`}>
      <p className="font-semibold">{title}</p>
      <p className="mt-1.5 text-sm text-gray-400">{body}</p>
    </div>
  );
}
