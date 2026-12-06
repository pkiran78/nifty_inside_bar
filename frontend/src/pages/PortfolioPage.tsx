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
import type { DashboardSummary, PaperTrade, TradeAccountType } from "../types/api";

interface PortfolioPageProps {
  account: TradeAccountType;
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
  const [combinedDash, setCombinedDash] = useState<DashboardSummary | null>(null);
  const [openTrades, setOpenTrades] = useState<PaperTrade[]>([]);
  const [loading, setLoading] = useState(true);
  const [processing, setProcessing] = useState(false);
  const [autoBuying, setAutoBuying] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [buyModalOpen, setBuyModalOpen] = useState(false);
  const [closingTrade, setClosingTrade] = useState<PaperTrade | null>(null);

  const isBot = account === "auto" || account === "momentum";
  const isMomentum = account === "momentum";

  const titleLabel =
    account === "momentum"
      ? "Weekly Momentum Bot ₹5L"
      : account === "auto"
      ? "Inside Bar Bot ₹5L"
      : "Kiran's Manual Portfolio";

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [dash, trades, blend] = await Promise.all([
        fetchDashboard(account),
        fetchTrades({ account, status: "OPEN" }),
        isBot ? fetchDashboard("combined") : Promise.resolve(null),
      ]);
      setDashboard(dash);
      setOpenTrades(trades);
      setCombinedDash(blend);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load portfolio");
    } finally {
      setLoading(false);
    }
  }, [account, isBot]);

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
        `Evaluated ${res.evaluated_open_trades} open positions; ${res.closed_count} hit exit criteria.`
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
    if (account === "manual") return;
    setAutoBuying(true);
    setError(null);
    setNotice(null);
    try {
      const res = await runMorningAutoBuy(account, true);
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
        <div className="text-sm font-medium text-orange-500">Loading {titleLabel}...</div>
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

      {isBot && combinedDash && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-orange-500/30 bg-orange-500/5 px-4 py-3 text-xs dark:bg-orange-500/10">
          <div className="font-semibold text-zinc-800 dark:text-zinc-200">
            <span className="text-orange-500">Combined ₹10L 50/50 Blend</span> (Inside Bar ₹5L + Weekly Momentum ₹5L)
          </div>
          <div className="flex flex-wrap items-center gap-4 tabular-nums">
            <span>
              MTM Equity:{" "}
              <strong className="text-zinc-900 dark:text-white">
                ₹{Math.round(combinedDash.mtm_equity).toLocaleString("en-IN")}
              </strong>
            </span>
            <span className={combinedDash.cumulative_return_pct >= 0 ? "font-bold text-emerald-500" : "font-bold text-rose-500"}>
              {combinedDash.cumulative_return_pct >= 0 ? "+" : ""}
              {combinedDash.cumulative_return_pct.toFixed(2)}%
            </span>
            <span className="text-zinc-500 dark:text-zinc-400">
              Open Slots: {combinedDash.open_slots} / {combinedDash.max_slots}
            </span>
          </div>
        </div>
      )}

      {dashboard && <KpiGrid dashboard={dashboard} />}

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-bold text-zinc-900 dark:text-white">
            {titleLabel} Positions ({openTrades.length})
          </h2>
          <p className="text-xs text-zinc-500 dark:text-zinc-400">
            {isMomentum
              ? `Weekly Auto-Buy runs Mondays 9:25 AM IST from Friday scan (Top ${dashboard?.config.max_buys_per_day ?? 5}/wk into 20 slots, Gap <= +${dashboard?.config.max_gap_up_pct ?? 5}%). Exits at 20% drop from Peak Price.`
              : account === "auto"
              ? `Auto-Buy runs Mon–Fri 9:25 AM IST (Top ${dashboard?.config.max_buys_per_day ?? 3}, Gap <= +${dashboard?.config.max_gap_up_pct ?? 2}%). Fixed +20% Target / -10% SL.`
              : "Independent manual paper trading ledger. Click Paper Buy on either Screener or Manual Paper Buy here."}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {isBot && (
            <button
              onClick={handleMorningAutoBuy}
              disabled={autoBuying}
              className="inline-flex items-center gap-1.5 rounded-xl border border-orange-500/40 bg-orange-500/10 px-3.5 py-2 text-xs font-semibold text-orange-600 transition hover:bg-orange-500/20 disabled:opacity-50 dark:text-orange-400"
            >
              <Sunrise className="h-3.5 w-3.5" />
              {autoBuying
                ? "Checking Open..."
                : isMomentum
                ? "Run Momentum Auto-Buy"
                : "Run 9:25 Auto-Buy"}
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
            Manual Paper Buy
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
        slotAllocation={dashboard?.next_slot_allocation ?? (isMomentum ? 25000 : 50000)}
        targetPct={dashboard?.config.target_pct ?? (isMomentum ? 0 : 20)}
        slPct={dashboard?.config.sl_pct ?? (isMomentum ? 20 : 10)}
        exitMode={dashboard?.config.exit_mode === "trailing_sl" ? "trailing_sl" : "fixed"}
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
