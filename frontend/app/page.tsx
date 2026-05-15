const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export default function LandingPage() {
  return (
    <main className="relative flex min-h-screen flex-col items-center justify-center overflow-hidden px-6">
      {/* Accent glow — subtle, centered at top */}
      <div
        aria-hidden
        className="pointer-events-none absolute top-0 left-1/2 -translate-x-1/2 h-72 w-[600px] rounded-full bg-accent/8 blur-3xl"
      />

      <div className="relative z-10 flex w-full max-w-sm flex-col gap-10">
        {/* Wordmark */}
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-accent font-black text-xs text-surface select-none">
            CS
          </div>
          <span className="text-sm font-semibold tracking-tight text-white">
            CS2 Portfolio
          </span>
        </div>

        {/* Headline */}
        <div className="flex flex-col gap-3">
          <h1 className="text-4xl font-bold leading-[1.1] tracking-tight text-white">
            Your skins,<br />
            <span className="text-accent">tracked properly.</span>
          </h1>
          <p className="text-sm leading-relaxed text-gray-400">
            Connect your Steam account. See what your inventory is worth,
            track what you paid, and find what&apos;s worth buying.
          </p>
        </div>

        {/* Features */}
        <ul className="flex flex-col gap-2.5 border-l border-white/8 pl-4">
          {[
            "Portfolio value synced from Steam",
            "Per-item P&L with cost basis",
            "Market screener across 200+ skins",
          ].map((f) => (
            <li key={f} className="text-sm text-gray-400">
              {f}
            </li>
          ))}
        </ul>

        {/* CTA */}
        <div className="flex flex-col gap-3">
          <a
            href={`${API_URL}/auth/steam/login`}
            className="group flex items-center justify-center gap-2.5 rounded-lg bg-[#1b2838] px-5 py-3 text-sm font-medium text-white ring-1 ring-white/10 transition hover:bg-[#1f3347] hover:ring-white/20 active:scale-[0.98]"
          >
            <SteamIcon className="h-4 w-4 text-gray-400 transition-colors group-hover:text-white" />
            Sign in through Steam
          </a>
          <p className="text-center text-xs text-gray-600">
            No account creation &middot; Steam only
          </p>
        </div>
      </div>
    </main>
  );
}

function SteamIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="currentColor">
      <path d="M11.979 0C5.678 0 .511 4.86.022 11.037l6.432 2.658c.545-.371 1.203-.59 1.912-.59.063 0 .125.004.188.006l2.861-4.142V8.91c0-2.495 2.028-4.524 4.524-4.524 2.494 0 4.524 2.031 4.524 4.527s-2.03 4.525-4.524 4.525h-.105l-4.076 2.911c0 .052.004.105.004.159 0 1.875-1.515 3.396-3.39 3.396-1.635 0-3.016-1.173-3.331-2.727L.436 15.27C1.862 20.307 6.486 24 11.979 24c6.627 0 11.999-5.373 11.999-12S18.606 0 11.979 0zM7.54 18.21l-1.473-.61c.262.543.714.999 1.314 1.25 1.297.539 2.793-.076 3.332-1.375.263-.63.264-1.319.005-1.949s-.75-1.121-1.377-1.383c-.624-.26-1.29-.249-1.878-.03l1.523.63c.956.4 1.409 1.497 1.009 2.455-.397.957-1.497 1.41-2.455 1.012zm11.415-9.303c0-1.662-1.353-3.015-3.015-3.015-1.665 0-3.015 1.353-3.015 3.015 0 1.665 1.35 3.015 3.015 3.015 1.663 0 3.015-1.35 3.015-3.015zm-5.273.016c0-1.252 1.013-2.266 2.266-2.266 1.251 0 2.265 1.014 2.265 2.266 0 1.251-1.014 2.265-2.265 2.265-1.253 0-2.266-1.014-2.266-2.265z" />
    </svg>
  );
}
