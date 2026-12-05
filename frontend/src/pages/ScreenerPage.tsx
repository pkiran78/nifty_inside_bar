import { useCallback, useEffect, useState } from "react";
import { AuthRequiredError, fetchLatestScreener, triggerEodScan } from "../api/client";
import { BuySignalsTable } from "../components/BuySignalsTable";
import { BuyTradeModal } from "../components/BuyTradeModal";
import { RegimeBanner } from "../components/RegimeBanner";
import { WatchlistTable } from "../components/WatchlistTable";
import type { BuySignal, LatestScreenerResponse } from "../types/api";

interface ScreenerPageProps {
  isAuthenticated: boolean;
  onRequireKey: () => void;
  onTradeChanged?: () => void;
}

export function ScreenerPage({
  isAuthenticated,
  onRequireKey,
  onTradeChanged,
}: ScreenerPageProps) {
  const [data, setData] = useState<LatestScreenerResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [activeSubTab, setActiveSubTab] = useState<"buy" | "watchlist">("buy");
  const [selectedSignal, setSelectedSignal] = useState<BuySignal | null>(null);

  const loadScreener = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchLatestScreener(true, "manual");
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load screener data");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadScreener();
  }, [loadScreener]);

  const handleRefreshScan = async () => {
    if (!isAuthenticated) {
      onRequireKey();
      return;
    }
    setRefreshing(true);
    setError(null);
    try {
      await triggerEodScan(true, false);
      await loadScreener();
    } catch (err) {
      if (err instanceof AuthRequiredError) {
        onRequireKey();
      }
      setError(err instanceof Error ? err.message : "Scan failed");
    } finally {
      setRefreshing(false);
    }
  };

  if (loading && !data) {
    return (
      <div className="flex h-64 items-center justify-center rounded-2xl border border-zinc-200 bg-white dark:border-zinc-800 dark:bg-obsidian-900">
        <div className="text-sm font-medium text-orange-500">Loading Nifty 500 Screener...</div>
      </div>
    );
  }

  return (
    <div className="space-y-5">
      {error && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-500">
          {error}
        </div>
      )}

      <RegimeBanner
        scan={data?.scan ?? null}
        slotAllocation={data?.slot_allocation ?? 50000}
        minBreadthPct={data?.min_breadth_pct ?? 40}
        refreshing={refreshing}
        onRefreshScan={handleRefreshScan}
      />

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="inline-flex rounded-xl border border-zinc-200 bg-white p-1 dark:border-zinc-800 dark:bg-obsidian-900">
          <button
            onClick={() => setActiveSubTab("buy")}
            className={`rounded-lg px-4 py-2 text-sm font-semibold transition ${
              activeSubTab === "buy"
                ? "bg-orange-500 text-black shadow-sm"
                : "text-zinc-600 hover:text-zinc-900 dark:text-zinc-400 dark:hover:text-white"
            }`}
          >
            Buy Signals Now ({data?.buy_signals.length ?? 0})
          </button>
          <button
            onClick={() => setActiveSubTab("watchlist")}
            className={`rounded-lg px-4 py-2 text-sm font-semibold transition ${
              activeSubTab === "watchlist"
                ? "bg-orange-500 text-black shadow-sm"
                : "text-zinc-600 hover:text-zinc-900 dark:text-zinc-400 dark:hover:text-white"
            }`}
          >
            Watchlist Pending ({data?.watchlist.length ?? 0})
          </button>
        </div>

        <p className="text-xs text-zinc-500 dark:text-zinc-400">
          Priority sorted by <strong className="text-orange-500">6-Month Momentum</strong> &middot; +20% Target / -10% SL
        </p>
      </div>

      {activeSubTab === "buy" ? (
        <BuySignalsTable
          signals={data?.buy_signals ?? []}
          regimeStatus={data?.scan?.regime_status}
          onBuySignal={(sig) => {
            if (!isAuthenticated) {
              onRequireKey();
              return;
            }
            setSelectedSignal(sig);
          }}
        />
      ) : (
        <WatchlistTable items={data?.watchlist ?? []} />
      )}

      <BuyTradeModal
        open={selectedSignal !== null}
        account="manual"
        prefillSignal={selectedSignal}
        defaultDate={data?.scan?.bar_date ?? new Date().toISOString().slice(0, 10)}
        slotAllocation={data?.slot_allocation ?? 50000}
        targetPct={20}
        slPct={10}
        onClose={() => setSelectedSignal(null)}
        onSuccess={() => {
          void loadScreener();
          onTradeChanged?.();
        }}
        onRequireKey={onRequireKey}
      />
    </div>
  );
}
