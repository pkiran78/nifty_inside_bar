import { Play, Plus, Sunrise } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import {
  AuthRequiredError,
  deletePaperTrade,
  fetchDashboard,
  fetchTrades,
  processEodExits,
  runMorningAutoBuy,
} from "../api/client";
import { BuyTradeModal } from "../components/BuyTradeModal";
import { CloseTradeModal } from "../components/CloseTradeModal";
import { KpiGrid } from "../components/KpiGrid";
import { OpenPositionsTable } from "../components/OpenPositionsTable";
import type { AccountType, DashboardSummary, PaperTrade } from "../types/api";

interface PortfolioPageProps {
  account: AccountType;
  isAuthenticated: boolean;
  onRequireKey: () => void;
  refreshSignal: number;
}

export function PortfolioPage({
  account,
  isAuthenticated,
  onRequireKey,
  refreshSignal,
}: PortfolioPageProps) {
  const [dashboard, setDashboard] = useState<DashboardSummary | null>(null);
  const [openTrades, setOpenTrades] = useState<PaperTrade[]>([]);
  const [loading, setLoading] = useState(true);
  const [processing, setProcessing] = useState(false);
  const [autoBuying, setAutoBuying] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [buyModalOpen, setBuyModalOpen] = useState(false);
  const [closingTrade, setClosingTrade] = useState<PaperTrade | null>(null);

  const isAuto = account === "auto";

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [dash, trades] = await Promise.all([
        fetchDashboard(account),
        fetchTrades({ account, status: "OPEN" }),
      ]);
      setDashboard(dash);
      setOpenTrades(trades);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load portfolio");
    } finally {
      setLoading(false);
    }
  }, [account]);

  useEffect(() => {
    void loadData();
  }, [loadData, refreshSignal]);

  const handleAutoEodExits = async () => {
    if (!isAuthenticated) {
      onRequireKey();
      return;
    }
    setProcessing(true);
    setError(null);
    setNotice(null);
    try {
      const res = await processEodExits(account);
      setNotice(
        `Evaluated ${res.evaluated_open_trades} open positions; ${res.closed_count} hit Target/SL.`
      );
      await loadData();
    } catch (err) {
      if (err instanceof AuthRequiredError) {
        onRequireKey();
      }
      setError(err instanceof Error ? err.message : "Failed EOD exit check");
    } finally {
      setProcessing(false);
    }
  };

  const handleMorningAutoBuy = async () => {
    if (!isAuthenticated) {
      onRequireKey();
      return;
    }
    setAutoBuying(true);
    setError(null);
    setNotice(null);
    try {
      const res = await runMorningAutoBuy(true);
      const skipTxt =
        res.skipped.length > 0
          ? ` Skipped: ${res.skipped.map((s) => `${s.symbol} (${s.reason})`).join(", ")}`
          : "";
      setNotice(`${res.status_message}${skipTxt}`);
      await loadData();
    } catch (err) {
      if (err instanceof AuthRequiredError) {
        onRequireKey();
      }
      setError(err instanceof Error ? err.message : "Morning auto-buy failed");
    } finally {
      setAutoBuying(false);
    }
  };

  const handleDeleteTrade = async (trade: PaperTrade) => {
    if (!isAuthenticated) {
      onRequireKey();
      return;
    }
    setError(null);
    try {
      await deletePaperTrade(trade.id);
      await loadData();
    } catch (err) {
      if (err instanceof AuthRequiredError) {
        onRequireKey();
      }
      setError(err instanceof Error ? err.message : "Delete failed");
    }
  };

  if (loading && !dashboard) {
    return (
      <div className="flex h-64 items-center justify-center rounded-2xl border border-zinc-200 bg-white dark:border-zinc-800 dark:bg-obsidian-900">
        <div className="text-sm font-medium text-orange-500">
          Loading {isAuto ? "Auto Bot" : "Kiran's"} Portfolio...
        </div>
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
      {notice && (
        <div className="rounded-xl border border-orange-500/40 bg-orange-500/10 px-4 py-3 text-sm text-orange-500">
          {notice}
        </div>
      )}

      {dashboard && <KpiGrid dashboard={dashboard} />}

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-bold text-zinc-900 dark:text-white">
            {isAuto ? "Auto Bot Positions" : "Kiran's Manual Positions"} ({openTrades.length})
          </h2>
          <p className="text-xs text-zinc-500 dark:text-zinc-400">
            {isAuto
              ? `Auto-Buy runs Mon–Fri 9:25 AM IST (Top ${dashboard?.config.max_buys_per_day ?? 3}, Gap <= +${dashboard?.config.max_gap_up_pct ?? 2}%). Exits run at 4:05 PM IST.`
              : "Independent manual paper trading ledger. Click Paper Buy on Screener or Manual Paper Buy here to log trades."}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {isAuto && (
            <button
              onClick={handleMorningAutoBuy}
              disabled={autoBuying}
              className="inline-flex items-center gap-1.5 rounded-xl border border-orange-500/40 bg-orange-500/10 px-3.5 py-2 text-xs font-semibold text-orange-600 transition hover:bg-orange-500/20 disabled:opacity-50 dark:text-orange-400"
            >
              <Sunrise className="h-3.5 w-3.5" />
              {autoBuying ? "Checking 9:25 Open..." : "Run 9:25 Auto-Buy"}
            </button>
          )}

          <button
            onClick={handleAutoEodExits}
            disabled={processing || openTrades.length === 0}
            className="inline-flex items-center gap-1.5 rounded-xl border border-orange-500/40 bg-orange-500/10 px-3.5 py-2 text-xs font-semibold text-orange-600 transition hover:bg-orange-500/20 disabled:opacity-50 dark:text-orange-400"
          >
            <Play className="h-3.5 w-3.5" />
            {processing ? "Evaluating Bars..." : "Auto-Check EOD Exits"}
          </button>

          <button
            onClick={() => {
              if (!isAuthenticated) {
                onRequireKey();
                return;
              }
              setBuyModalOpen(true);
            }}
            className="inline-flex items-center gap-1.5 rounded-xl bg-orange-500 px-3.5 py-2 text-xs font-semibold text-black shadow-sm transition hover:bg-orange-400"
          >
            <Plus className="h-4 w-4" />
            {isAuto ? "Manual Override Buy" : "Manual Paper Buy"}
          </button>
        </div>
      </div>

      <OpenPositionsTable
        trades={openTrades}
        onCloseTrade={(t) => {
          if (!isAuthenticated) {
            onRequireKey();
            return;
          }
          setClosingTrade(t);
        }}
        onDeleteTrade={handleDeleteTrade}
      />

      <BuyTradeModal
        open={buyModalOpen}
        account={account}
        prefillSignal={null}
        defaultDate={dashboard?.latest_scan?.bar_date ?? new Date().toISOString().slice(0, 10)}
        slotAllocation={dashboard?.next_slot_allocation ?? 50000}
        targetPct={dashboard?.config.target_pct ?? 20}
        slPct={dashboard?.config.sl_pct ?? 10}
        onClose={() => setBuyModalOpen(false)}
        onSuccess={() => void loadData()}
        onRequireKey={onRequireKey}
      />

      <CloseTradeModal
        trade={closingTrade}
        onClose={() => setClosingTrade(null)}
        onSuccess={() => void loadData()}
        onRequireKey={onRequireKey}
      />
    </div>
  );
}
