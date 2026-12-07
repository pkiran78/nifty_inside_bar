import { AlertTriangle, CheckCircle2, RefreshCw } from "lucide-react";
import type { ScanRun } from "../types/api";

interface RegimeBannerProps {
  scan: ScanRun | null;
  slotAllocation: number;
  minBreadthPct: number;
  refreshing: boolean;
  onRefreshScan: () => void;
}

export function RegimeBanner({
  scan,
  slotAllocation,
  minBreadthPct,
  refreshing,
  onRefreshScan,
}: RegimeBannerProps) {
  if (!scan) {
    return (
      <div className="rounded-2xl border border-orange-500/30 bg-white p-6 shadow-sm dark:bg-obsidian-900">
        <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-orange-600 dark:text-orange-400">
              No EOD Scan Persisted Yet
            </p>
            <h2 className="mt-1 text-lg font-bold text-zinc-900 dark:text-zinc-100">
              Run your first Nifty 500 Inside Bar scan to populate signals
            </h2>
          </div>
          <button
            onClick={onRefreshScan}
            disabled={refreshing}
            className="inline-flex items-center gap-2 rounded-xl bg-orange-500 px-4 py-2.5 text-sm font-semibold text-black shadow-sm transition hover:bg-orange-400 disabled:opacity-60"
          >
            <RefreshCw className={`h-4 w-4 ${refreshing ? "animate-spin" : ""}`} />
            {refreshing ? "Scanning 500 Stocks..." : "Run First Scan"}
          </button>
        </div>
      </div>
    );
  }

  const isBullish = scan.regime_status === "BULLISH";

  return (
    <div
      className={`rounded-2xl border p-5 shadow-sm transition ${
        isBullish
          ? "border-orange-500/40 bg-white dark:bg-obsidian-900"
          : "border-rose-500/40 bg-white dark:bg-obsidian-900"
      }`}
    >
      <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-center">
        <div className="flex items-start gap-3.5">
          <div
            className={`mt-0.5 flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border ${
              isBullish
                ? "border-orange-500/40 bg-orange-500/15 text-orange-500"
                : "border-rose-500/40 bg-rose-500/15 text-rose-500"
            }`}
          >
            {isBullish ? <CheckCircle2 className="h-6 w-6" /> : <AlertTriangle className="h-6 w-6" />}
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span
                className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-bold tracking-wide ${
                  isBullish
                    ? "bg-orange-500 text-black"
                    : "bg-rose-500/20 text-rose-600 dark:text-rose-400"
                }`}
              >
                {isBullish ? "BULLISH — NEW ENTRIES ALLOWED" : "BEARISH / RISK-OFF — HOLD CASH"}
              </span>
              <span className="text-xs font-medium text-zinc-500 dark:text-zinc-400">
                Latest NSE Bar: <strong className="text-zinc-800 dark:text-zinc-200">{scan.bar_date}</strong>
              </span>
            </div>
            <p className="mt-1.5 text-sm text-zinc-600 dark:text-zinc-400">
              Market Breadth (&gt; 50-SMA):{" "}
              <strong className="text-zinc-900 dark:text-white">{scan.breadth_pct.toFixed(2)}%</strong>{" "}
              <span className="text-xs">
                ({scan.above_sma50_count}/{scan.total_valid_count} stocks above 50-SMA;{" "}
                {minBreadthPct <= 0 ? "gate OFF — stock > 50-SMA only" : `gate > ${minBreadthPct}%`})
              </span>
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <div className="rounded-xl border border-zinc-200 bg-zinc-50 px-3.5 py-2 dark:border-zinc-800 dark:bg-obsidian-950">
            <div className="text-[11px] uppercase tracking-wider text-zinc-500 dark:text-zinc-400">
              Buy / Watchlist
            </div>
            <div className="text-sm font-bold text-zinc-900 dark:text-zinc-100">
              <span className="text-orange-500">{scan.buy_count}</span> Buy &middot;{" "}
              <span>{scan.watchlist_count}</span> Watch
            </div>
          </div>

          <div className="rounded-xl border border-zinc-200 bg-zinc-50 px-3.5 py-2 dark:border-zinc-800 dark:bg-obsidian-950">
            <div className="text-[11px] uppercase tracking-wider text-zinc-500 dark:text-zinc-400">
              10% Slot Capital
            </div>
            <div className="text-sm font-bold text-zinc-900 dark:text-zinc-100">
              ₹{Math.round(slotAllocation).toLocaleString("en-IN")}
            </div>
          </div>

          <button
            onClick={onRefreshScan}
            disabled={refreshing}
            className="inline-flex items-center gap-2 rounded-xl bg-orange-500 px-4 py-2.5 text-sm font-semibold text-black shadow-sm transition hover:bg-orange-400 disabled:opacity-60"
          >
            <RefreshCw className={`h-4 w-4 ${refreshing ? "animate-spin" : ""}`} />
            {refreshing ? "Scanning..." : "Refresh EOD Scan"}
          </button>
        </div>
      </div>
    </div>
  );
}
