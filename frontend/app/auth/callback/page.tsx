"use client";

import { useEffect, useRef } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { saveToken } from "@/lib/auth";

export default function AuthCallback() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const handled = useRef(false);

  useEffect(() => {
    if (handled.current) return;
    handled.current = true;

    const token = searchParams.get("token");

    if (!token) {
      router.replace("/?error=auth_failed");
      return;
    }

    saveToken(token);
    router.replace("/dashboard");
  }, [router, searchParams]);

  return (
    <div className="flex min-h-screen items-center justify-center">
      <div className="flex flex-col items-center gap-4 text-center">
        <div className="h-8 w-8 animate-spin rounded-full border-2 border-gray-600 border-t-accent" />
        <p className="text-sm text-gray-400">Signing you in…</p>
      </div>
    </div>
  );
}
