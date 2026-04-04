"use client";

import { useEffect, useState } from "react";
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

async function fetchSnapshots(apiUrl: string): Promise<SnapshotPoint[]> {
  const token = getToken();
  const res = await fetch(`${apiUrl}/snapshots`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) return [];
  return res.json();
}

async function fetchInventory(apiUrl: string): Promise<InventoryItem[] | "private" | "no_api_key" | "error"> {
  const token = getToken();
  const res = await fetch(`${apiUrl}/inventory/sync`, {
    headers: { Authorization: `Bearer ${token}` },
  });

  if (res.status === 403) return "private";
  if (res.status === 500) {
    const body = await res.json().catch(() => ({}));
    if (body?.detail?.includes("API key")) return "no_api_key";
  }
  if (!res.ok) return "error";
  return res.json();
}

function formatUsd(value: number | null): string {
  if (value === null) return "—";
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: 2,
  }).format(value);
}

export default function Dashboard() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [items, setItems] = useState<InventoryItem[]>([]);
  const [snapshots, setSnapshots] = useState<SnapshotPoint[]>([]);
  const [inventoryState, setInventoryState] = useState<
    "loading" | "loaded" | "private" | "no_api_key" | "error"
  >("loading");

  useEffect(() => {
    if (!isLoggedIn()) {
      router.replace("/");
      return;
    }

    fetchMe(API_URL).then((data) => {
      if (!data) {
        router.replace("/");
        return;
      }
      setUser(data);
    });

    fetchSnapshots(API_URL).then(setSnapshots);

    fetchInventory(API_URL).then((result) => {
      if (result === "private" || result === "error") {
        setInventoryState(result);
      } else {
        setItems(result);
        setInventoryState("loaded");
      }
    });
  }, [router]);

  function handleLogout() {
    clearToken();
    router.replace("/");
  }

  const totalValue = items.reduce(
    (sum, item) => sum + (item.current_price_usd ?? 0),
    0
  );

  const pricedCount = items.filter((i) => i.current_price_usd !== null).length;

  return (
    <div className="min-h-screen bg-surface">
      {/* Topbar */}
      <header className="border-b border-white/5 bg-surface-raised px-6 py-4">
        <div className="mx-auto flex max-w-6xl items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-accent text-surface font-black text-sm">
              CS
            </div>
            <span className="font-semibold text-white">CS2 Portfolio</span>
          </div>

          <nav className="hidden sm:flex items-center gap-1 text-sm">
            <span className="rounded px-3 py-1.5 text-white font-medium">Portfolio</span>
            <a
              href="/invest"
              className="rounded px-3 py-1.5 text-gray-400 hover:text-white transition"
            >
              Market Screener
            </a>
          </nav>

          <div className="flex items-center gap-4">
            {user?.avatar_url && (
              // eslint-disable-next-line @next/next/no-img-element
              <img
                src={user.avatar_url}
                alt="Steam avatar"
                className="h-8 w-8 rounded-full ring-1 ring-white/10"
              />
            )}
            <span className="text-sm text-gray-400">
              {user?.steam_display_name ?? `Steam ID: ${user?.steam_id}`}
            </span>
            <button
              onClick={handleLogout}
              className="rounded-md px-3 py-1.5 text-xs font-medium text-gray-400 ring-1 ring-white/10 hover:text-white hover:ring-white/20 transition"
            >
              Log out
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-6 py-8">
        {/* Portfolio total + chart */}
        {inventoryState === "loaded" && items.length > 0 && (
          <div className="mb-8 rounded-xl border border-white/5 bg-surface-raised px-6 py-5">
            <p className="text-xs font-medium uppercase tracking-widest text-gray-500">
              Total Portfolio Value
            </p>
            <p className="mt-1 text-4xl font-bold text-white">
              {formatUsd(totalValue)}
            </p>
            <p className="mt-1 text-xs text-gray-600">
              {items.length} items &middot; {pricedCount} priced &middot; prices
              from CSGOTrader (updated daily)
            </p>
            <div className="mt-6">
              <PortfolioChart data={snapshots} />
            </div>
          </div>
        )}

        {/* States */}
        {inventoryState === "loading" && (
          <div className="flex flex-col items-center gap-3 py-24 text-gray-500">
            <div className="h-8 w-8 animate-spin rounded-full border-2 border-gray-600 border-t-accent" />
            <p className="text-sm">Syncing inventory…</p>
          </div>
        )}

        {inventoryState === "no_api_key" && (
          <div className="rounded-xl border border-orange-500/20 bg-orange-500/5 px-6 py-8 text-center">
            <p className="text-lg font-semibold text-orange-400">
              Steam API key not configured
            </p>
            <p className="mt-2 text-sm text-gray-400">
              Add <code className="text-white">STEAM_API_KEY</code> to{" "}
              <code className="text-white">backend/.env</code> and restart the
              server.
            </p>
          </div>
        )}

        {inventoryState === "private" && (
          <div className="rounded-xl border border-yellow-500/20 bg-yellow-500/5 px-6 py-8 text-center">
            <p className="text-lg font-semibold text-yellow-400">
              Inventory is private
            </p>
            <p className="mt-2 text-sm text-gray-400">
              Set your Steam inventory to{" "}
              <strong className="text-white">Public</strong> in Steam &rsaquo;
              Privacy Settings, then refresh.
            </p>
          </div>
        )}

        {inventoryState === "error" && (
          <div className="rounded-xl border border-red-500/20 bg-red-500/5 px-6 py-8 text-center">
            <p className="text-lg font-semibold text-red-400">
              Failed to load inventory
            </p>
            <p className="mt-2 text-sm text-gray-400">
              Steam may be temporarily unavailable. Try refreshing in a moment.
            </p>
          </div>
        )}

        {inventoryState === "loaded" && items.length === 0 && (
          <div className="py-24 text-center text-gray-500">
            <p>No CS2 items found in your inventory.</p>
          </div>
        )}

        {/* Inventory table */}
        {inventoryState === "loaded" && items.length > 0 && (
          <div className="overflow-hidden rounded-xl border border-white/5">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-white/5 bg-surface-raised text-left text-xs font-medium uppercase tracking-widest text-gray-500">
                  <th className="px-4 py-3">Item</th>
                  <th className="px-4 py-3 text-right">Current Price</th>
                  <th className="px-4 py-3 text-right">Cost Basis</th>
                  <th className="px-4 py-3 text-right">P&amp;L</th>
                </tr>
              </thead>
              <tbody>
                {items.map((item) => {
                  const pnl =
                    item.current_price_usd !== null &&
                    item.cost_basis_usd !== null
                      ? item.current_price_usd - item.cost_basis_usd
                      : null;

                  return (
                    <tr
                      key={item.asset_id}
                      className="border-b border-white/5 bg-surface last:border-0 hover:bg-surface-raised transition-colors"
                    >
                      <td className="flex items-center gap-3 px-4 py-3">
                        {item.icon_url ? (
                          // eslint-disable-next-line @next/next/no-img-element
                          <img
                            src={item.icon_url}
                            alt=""
                            className="h-10 w-10 rounded object-contain"
                          />
                        ) : (
                          <div className="h-10 w-10 rounded bg-white/5" />
                        )}
                        <span className="text-white">{item.market_hash_name}</span>
                      </td>
                      <td className="px-4 py-3 text-right text-gray-300">
                        {formatUsd(item.current_price_usd)}
                      </td>
                      <td className="px-4 py-3 text-right text-gray-500">
                        {formatUsd(item.cost_basis_usd)}
                      </td>
                      <td
                        className={`px-4 py-3 text-right font-medium ${
                          pnl === null
                            ? "text-gray-600"
                            : pnl >= 0
                            ? "text-green-400"
                            : "text-red-400"
                        }`}
                      >
                        {pnl === null
                          ? "—"
                          : `${pnl >= 0 ? "+" : ""}${formatUsd(pnl)}`}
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
