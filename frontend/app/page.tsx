import Link from "next/link";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export default function LandingPage() {
  return (
    <main className="flex min-h-screen flex-col items-center justify-center px-4">
      {/* Background grid decoration */}
      <div
        aria-hidden
        className="pointer-events-none fixed inset-0 bg-[linear-gradient(to_right,#ffffff06_1px,transparent_1px),linear-gradient(to_bottom,#ffffff06_1px,transparent_1px)] bg-[size:48px_48px]"
      />

      <div className="relative z-10 flex max-w-lg flex-col items-center gap-8 text-center">
        {/* Logo / wordmark */}
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-accent text-surface font-black text-lg">
            CS
          </div>
          <span className="text-xl font-semibold tracking-tight text-white">
            CS2 Portfolio
          </span>
        </div>

        {/* Headline */}
        <div className="flex flex-col gap-3">
          <h1 className="text-4xl font-bold tracking-tight text-white sm:text-5xl">
            Your CS2 skins,{" "}
            <span className="text-accent">like a portfolio.</span>
          </h1>
          <p className="text-lg text-gray-400">
            Connect your Steam account to see your inventory value,
            track P&amp;L on every item, and get alerted when prices move.
          </p>
        </div>

        {/* Stats row */}
        <div className="flex gap-8 text-center">
          {[
            { label: "Live prices", value: "100+" },
            { label: "Items tracked", value: "∞" },
            { label: "Price sources", value: "3" },
          ].map(({ label, value }) => (
            <div key={label} className="flex flex-col">
              <span className="text-2xl font-bold text-white">{value}</span>
              <span className="text-xs text-gray-500 uppercase tracking-wider">
                {label}
              </span>
            </div>
          ))}
        </div>

        {/* Steam login button */}
        <a
          href={`${API_URL}/auth/steam/login`}
          className="group flex items-center gap-3 rounded-lg bg-[#1b2838] px-6 py-3.5 text-sm font-semibold text-white shadow-lg ring-1 ring-white/10 transition hover:bg-[#2a3f5f] hover:ring-white/20 active:scale-95"
        >
          <SteamIcon className="h-5 w-5 text-gray-300 group-hover:text-white transition-colors" />
          Sign in through Steam
        </a>

        <p className="text-xs text-gray-600">
          No passwords. No email. Just your Steam account.
        </p>
      </div>
    </main>
  );
}

function SteamIcon({ className }: { className?: string }) {
  return (
    <svg
      className={className}
      viewBox="0 0 24 24"
      fill="currentColor"
      xmlns="http://www.w3.org/2000/svg"
    >
      <path d="M11.979 0C5.678 0 .511 4.86.022 11.037l6.432 2.658c.545-.371 1.203-.59 1.912-.59.063 0 .125.004.188.006l2.861-4.142V8.91c0-2.495 2.028-4.524 4.524-4.524 2.494 0 4.524 2.031 4.524 4.527s-2.03 4.525-4.524 4.525h-.105l-4.076 2.911c0 .052.004.105.004.159 0 1.875-1.515 3.396-3.39 3.396-1.635 0-3.016-1.173-3.331-2.727L.436 15.27C1.862 20.307 6.486 24 11.979 24c6.627 0 11.999-5.373 11.999-12S18.606 0 11.979 0zM7.54 18.21l-1.473-.61c.262.543.714.999 1.314 1.25 1.297.539 2.793-.076 3.332-1.375.263-.63.264-1.319.005-1.949s-.75-1.121-1.377-1.383c-.624-.26-1.29-.249-1.878-.03l1.523.63c.956.4 1.409 1.497 1.009 2.455-.397.957-1.497 1.41-2.455 1.012zm11.415-9.303c0-1.662-1.353-3.015-3.015-3.015-1.665 0-3.015 1.353-3.015 3.015 0 1.665 1.35 3.015 3.015 3.015 1.663 0 3.015-1.35 3.015-3.015zm-5.273.016c0-1.252 1.013-2.266 2.266-2.266 1.251 0 2.265 1.014 2.265 2.266 0 1.251-1.014 2.265-2.265 2.265-1.253 0-2.266-1.014-2.266-2.265z" />
    </svg>
  );
}
