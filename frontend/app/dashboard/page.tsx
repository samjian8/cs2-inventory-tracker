"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { fetchMe, clearToken, isLoggedIn } from "@/lib/auth";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

type User = {
  id: string;
  steam_id: string;
  steam_display_name: string | null;
  avatar_url: string | null;
};

export default function Dashboard() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!isLoggedIn()) {
      router.replace("/");
      return;
    }

    fetchMe(API_URL).then((data) => {
      if (!data) {
        router.replace("/");
      } else {
        setUser(data);
      }
      setLoading(false);
    });
  }, [router]);

  function handleLogout() {
    clearToken();
    router.replace("/");
  }

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <div className="h-8 w-8 animate-spin rounded-full border-2 border-gray-600 border-t-accent" />
      </div>
    );
  }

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

      {/* Main content placeholder — inventory coming next */}
      <main className="mx-auto max-w-6xl px-6 py-16">
        <div className="flex flex-col items-center gap-4 text-center">
          <div className="rounded-xl border border-white/5 bg-surface-raised px-8 py-12">
            <h2 className="text-2xl font-bold text-white">
              Welcome{user?.steam_display_name ? `, ${user.steam_display_name}` : ""}!
            </h2>
            <p className="mt-2 text-gray-400">
              You&apos;re logged in. Inventory sync coming next.
            </p>
            <p className="mt-1 text-xs text-gray-600">Steam ID: {user?.steam_id}</p>
          </div>
        </div>
      </main>
    </div>
  );
}
