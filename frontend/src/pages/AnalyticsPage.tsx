import { useCallback, useEffect, useState } from "react";
import {
  fetchAnalyticsSummary,
  fetchEquityCurve,
  fetchMonthlyAnalytics,
  fetchTrades,
  fetchYearlyAnalytics,
} from "../api/client";
import { ClosedTradesTable } from "../components/ClosedTradesTable";
import { EquityChart } from "../components/EquityChart";
import { MonthlyBarChart } from "../components/MonthlyBarChart";
import type {
  AccountType,
  AnalyticsSummary,
  EquityPoint,
  MonthlyAnalyticsRow,
  PaperTrade,
  YearlyAnalyticsRow,
} from "../types/api";

interface AnalyticsPageProps {
  refreshSignal: number;
}

export function AnalyticsPage({ refreshSignal }: AnalyticsPageProps) {
  const [account, setAccount] = useState<AccountType>("combined");
  const [summary, setSummary] = useState<AnalyticsSummary | null>(null);
  const [monthly, setMonthly] = useState<MonthlyAnalyticsRow[]>([]);
  const [yearly, setYearly] = useState<YearlyAnalyticsRow[]>([]);
  const [equity, setEquity] = useState<EquityPoint[]>([]);
  const [closedTrades, setClosedTrades] = useState<PaperTrade[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAnalytics = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [sumRes, monRes, yrRes, eqRes, trRes] = await Promise.all([
        fetchAnalyticsSummary(account),
        fetchMonthlyAnalytics(account),
        fetchYearlyAnalytics(account),
        fetchEquityCurve(account),
        fetchTrades({ account, status: "CLOSED" }),
      ]);
      setSummary(sumRes);
      setMonthly(monRes);
      setYearly(yrRes);
      setEquity(eqRes);
      setClosedTrades(trRes);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load analytics");
    } finally {
      setLoading(false);
    }
  }, [account]);

  useEffect(() => {
    void loadAnalytics();
  }, [loadAnalytics, refreshSignal]);

  if (loading && !summary) {
    return (
      <div className="flex h-64 items-center justify-center rounded-2xl border border-zinc-200 bg-white dark:border-zinc-800 dark:bg-obsidian-900">
        <div className="text-sm font-medium text-orange-500">Loading MoM &amp; YoY Analytics...</div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-bold text-zinc-900 dark:text-white">
            Forward-Test Performance Analytics
          </h2>
          <p className="text-xs text-zinc-500 dark:text-zinc-400">
            Track Combined ₹10L Blend, Inside Bar ₹5L, Weekly Momentum ₹5L, or Kiran&apos;s Manual Portfolio
          </p>
        </div>

        <div className="inline-flex flex-wrap rounded-xl border border-zinc-200 bg-white p-1 dark:border-zinc-800 dark:bg-obsidian-900">
          {(
            [
              ["combined", "Combined ₹10L"],
              ["auto", "Inside Bar ₹5L"],
              ["momentum", "Momentum ₹5L"],
              ["manual", "Kiran's Manual"],
            ] as const
          ).map(([acc, lbl]) => (
            <button
              key={acc}
              onClick={() => setAccount(acc)}
              className={`rounded-lg px-3.5 py-1.5 text-xs font-semibold transition sm:text-sm ${
                account === acc
                  ? "bg-orange-500 text-black shadow-sm"
                  : "text-zinc-600 hover:text-zinc-900 dark:text-zinc-400 dark:hover:text-white"
              }`}
            >
              {lbl}
            </button>
          ))}
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-500">
          {error}
        </div>
      )}

      {summary && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
          <div className="rounded-2xl border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-obsidian-900">
            <div className="text-[11px] uppercase tracking-wider text-zinc-500">Forward Return</div>
            <div className="mt-1 text-lg font-extrabold text-orange-500">
              {summary.cumulative_return_pct >= 0 ? "+" : ""}
              {summary.cumulative_return_pct.toFixed(2)}%
            </div>
            <div className="text-xs text-zinc-500">
              15Y Bench: {summary.benchmark_10y.cagr_pct}% CAGR
            </div>
          </div>
          <div className="rounded-2xl border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-obsidian-900">
            <div className="text-[11px] uppercase tracking-wider text-zinc-500">Win Rate</div>
            <div className="mt-1 text-lg font-extrabold text-zinc-900 dark:text-white">
              {summary.win_rate_pct.toFixed(2)}%
            </div>
            <div className="text-xs text-zinc-500">
              15Y Bench: {summary.benchmark_10y.win_rate_pct}%
            </div>
          </div>
          <div className="rounded-2xl border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-obsidian-900">
            <div className="text-[11px] uppercase tracking-wider text-zinc-500">Closed Trades</div>
            <div className="mt-1 text-lg font-extrabold text-zinc-900 dark:text-white">
              {summary.total_closed_trades}
            </div>
            <div className="text-xs text-zinc-500">
              {summary.wins}W / {summary.losses}L
            </div>
          </div>
          <div className="rounded-2xl border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-obsidian-900">
            <div className="text-[11px] uppercase tracking-wider text-zinc-500">Profit Factor</div>
            <div className="mt-1 text-lg font-extrabold text-orange-500">
              {summary.profit_factor != null ? summary.profit_factor.toFixed(2) : "—"}
            </div>
            <div className="text-xs text-zinc-500">Avg Hold: {summary.avg_hold_days}d</div>
          </div>
          <div className="rounded-2xl border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-obsidian-900">
            <div className="text-[11px] uppercase tracking-wider text-zinc-500">Max Drawdown</div>
            <div className="mt-1 text-lg font-extrabold text-rose-500">
              {summary.max_drawdown_pct.toFixed(2)}%
            </div>
            <div className="text-xs text-zinc-500">
              15Y Bench: {summary.benchmark_10y.max_drawdown_pct}%
            </div>
          </div>
          <div className="rounded-2xl border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-obsidian-900">
            <div className="text-[11px] uppercase tracking-wider text-zinc-500">Avg Win / Loss</div>
            <div className="mt-1 text-sm font-bold text-zinc-900 dark:text-white">
              <span className="text-emerald-500">+{summary.avg_win_pct.toFixed(1)}%</span> /{" "}
              <span className="text-rose-500">{summary.avg_loss_pct.toFixed(1)}%</span>
            </div>
            <div className="text-xs text-zinc-500">
              {account === "momentum"
                ? "20% Trail SL · No Target"
                : account === "combined"
                ? "50/50 Blend (IB + Mom)"
                : "Target +20% / SL -10%"}
            </div>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <EquityChart points={equity} />
        <MonthlyBarChart rows={monthly} />
      </div>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <div className="overflow-hidden rounded-2xl border border-zinc-200 bg-white shadow-sm dark:border-zinc-800 dark:bg-obsidian-900">
          <div className="border-b border-zinc-200 px-5 py-3.5 dark:border-zinc-800">
            <h3 className="text-sm font-bold text-zinc-900 dark:text-white">Year-on-Year Breakdown</h3>
          </div>
          {yearly.length === 0 ? (
            <div className="p-6 text-center text-xs text-zinc-500">No yearly data recorded yet.</div>
          ) : (
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-zinc-200 text-xs sm:text-sm dark:divide-zinc-800">
                <thead className="bg-zinc-100/80 text-xs uppercase text-zinc-600 dark:bg-obsidian-950 dark:text-zinc-400">
                  <tr>
                    <th className="px-4 py-2.5 text-left">Year</th>
                    <th className="px-4 py-2.5 text-right">Trades</th>
                    <th className="px-4 py-2.5 text-right">Win Rate</th>
                    <th className="px-4 py-2.5 text-right">Return %</th>
                    <th className="px-4 py-2.5 text-right">Max DD</th>
                    <th className="px-4 py-2.5 text-right">P&amp;L (₹)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-zinc-200 dark:divide-zinc-800/80">
                  {yearly.map((y) => (
                    <tr key={y.year}>
                      <td className="px-4 py-2.5 font-bold text-orange-500">{y.year}</td>
                      <td className="px-4 py-2.5 text-right tabular-nums">{y.closed_trades}</td>
                      <td className="px-4 py-2.5 text-right tabular-nums">{y.win_rate_pct.toFixed(1)}%</td>
                      <td className={`px-4 py-2.5 text-right font-semibold tabular-nums ${y.annual_return_pct >= 0 ? "text-emerald-500" : "text-rose-500"}`}>
                        {y.annual_return_pct >= 0 ? "+" : ""}
                        {y.annual_return_pct.toFixed(2)}%
                      </td>
                      <td className="px-4 py-2.5 text-right tabular-nums text-rose-500">
                        {y.max_drawdown_pct.toFixed(2)}%
                      </td>
                      <td className={`px-4 py-2.5 text-right font-bold tabular-nums ${y.realized_pnl >= 0 ? "text-emerald-500" : "text-rose-500"}`}>
                        {y.realized_pnl >= 0 ? "+" : "-"}₹{Math.abs(Math.round(y.realized_pnl)).toLocaleString("en-IN")}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        <div className="overflow-hidden rounded-2xl border border-zinc-200 bg-white shadow-sm dark:border-zinc-800 dark:bg-obsidian-900">
          <div className="border-b border-zinc-200 px-5 py-3.5 dark:border-zinc-800">
            <h3 className="text-sm font-bold text-zinc-900 dark:text-white">Month-by-Month Breakdown</h3>
          </div>
          {monthly.length === 0 ? (
            <div className="p-6 text-center text-xs text-zinc-500">No monthly data recorded yet.</div>
          ) : (
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-zinc-200 text-xs sm:text-sm dark:divide-zinc-800">
                <thead className="bg-zinc-100/80 text-xs uppercase text-zinc-600 dark:bg-obsidian-950 dark:text-zinc-400">
                  <tr>
                    <th className="px-4 py-2.5 text-left">Month</th>
                    <th className="px-4 py-2.5 text-right">Trades</th>
                    <th className="px-4 py-2.5 text-right">W / L</th>
                    <th className="px-4 py-2.5 text-right">Win Rate</th>
                    <th className="px-4 py-2.5 text-right">Return %</th>
                    <th className="px-4 py-2.5 text-right">P&amp;L (₹)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-zinc-200 dark:divide-zinc-800/80">
                  {monthly.map((m) => (
                    <tr key={m.month}>
                      <td className="px-4 py-2.5 font-bold text-orange-500">{m.month}</td>
                      <td className="px-4 py-2.5 text-right tabular-nums">{m.closed_trades}</td>
                      <td className="px-4 py-2.5 text-right tabular-nums">
                        {m.wins}/{m.losses}
                      </td>
                      <td className="px-4 py-2.5 text-right tabular-nums">{m.win_rate_pct.toFixed(1)}%</td>
                      <td className={`px-4 py-2.5 text-right font-semibold tabular-nums ${m.monthly_return_pct >= 0 ? "text-emerald-500" : "text-rose-500"}`}>
                        {m.monthly_return_pct >= 0 ? "+" : ""}
                        {m.monthly_return_pct.toFixed(2)}%
                      </td>
                      <td className={`px-4 py-2.5 text-right font-bold tabular-nums ${m.realized_pnl >= 0 ? "text-emerald-500" : "text-rose-500"}`}>
                        {m.realized_pnl >= 0 ? "+" : "-"}₹{Math.abs(Math.round(m.realized_pnl)).toLocaleString("en-IN")}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>

      <ClosedTradesTable trades={closedTrades} account={account} />
    </div>
  );
}
