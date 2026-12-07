import { ArrowUpRight } from "lucide-react";
import type { BuySignal, StrategyType } from "../types/api";

interface BuySignalsTableProps {
  signals: BuySignal[];
  strategy?: StrategyType;
  regimeStatus?: "BULLISH" | "BEARISH";
  onBuySignal?: (signal: BuySignal) => void;
}

export function BuySignalsTable({
  signals,
  strategy = "inside_bar",
  regimeStatus,
  onBuySignal,
}: BuySignalsTableProps) {
  const isMomentum = strategy === "momentum";
  if (regimeStatus === "BEARISH") {
    return (
      <div className="rounded-2xl border border-rose-500/30 bg-white p-8 text-center dark:bg-obsidian-900">
        <p className="text-sm font-semibold text-rose-500">
          Market Breadth is below your configured Risk-Off gate. Zero new buys permitted by strategy rules.
        </p>
      </div>
    );
  }

  if (signals.length === 0) {
    return (
      <div className="rounded-2xl border border-zinc-200 bg-white p-8 text-center text-sm text-zinc-500 dark:border-zinc-800 dark:bg-obsidian-900 dark:text-zinc-400">
        {isMomentum
          ? "No qualifying Nifty 500 momentum leaders found on the latest bar."
          : "No qualifying Inside Bar breakouts confirmed on the latest bar. Check the Pending Watchlist tab."}
      </div>
    );
  }

  return (
    <div className="overflow-hidden rounded-2xl border border-zinc-200 bg-white shadow-sm dark:border-zinc-800 dark:bg-obsidian-900">
      <div className="overflow-x-auto">
        <table className="min-w-full divide-y divide-zinc-200 text-sm dark:divide-zinc-800">
          <thead className="bg-zinc-100/80 text-xs uppercase tracking-wider text-zinc-600 dark:bg-obsidian-950 dark:text-zinc-400">
            <tr>
              <th className="px-4 py-3 text-left">Rank</th>
              <th className="px-4 py-3 text-left">Stock</th>
              <th className="px-4 py-3 text-right">Entry (₹)</th>
              <th className="px-4 py-3 text-right">Live CMP</th>
              <th className="px-4 py-3 text-right">{isMomentum ? "Target" : "Target (+20%)"}</th>
              <th className="px-4 py-3 text-right">{isMomentum ? "Init Trail SL (-20%)" : "SL (-10%)"}</th>
              <th className="px-4 py-3 text-right">Qty</th>
              <th className="px-4 py-3 text-right">6M Mom</th>
              <th className="px-4 py-3 text-right">&gt;50-SMA</th>
              <th className="px-4 py-3 text-right">Turnover</th>
              <th className="px-4 py-3 text-left">{isMomentum ? "50-SMA" : "Setup"}</th>
              {onBuySignal && <th className="px-4 py-3 text-right">Action</th>}
            </tr>
          </thead>
          <tbody className="divide-y divide-zinc-200 dark:divide-zinc-800/80">
            {signals.map((sig) => {
              const isTopThree = sig.rank <= 3;
              return (
                <tr
                  key={sig.id}
                  className="transition hover:bg-orange-500/5 dark:hover:bg-orange-500/10"
                >
                  <td className="px-4 py-3">
                    <span
                      className={`inline-flex h-6 w-6 items-center justify-center rounded-full text-xs font-bold ${
                        isTopThree
                          ? "bg-orange-500 text-black"
                          : "bg-zinc-200 text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300"
                      }`}
                    >
                      {sig.rank}
                    </span>
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex items-center gap-1.5 font-bold text-zinc-900 dark:text-white">
                      {sig.symbol}
                      <ArrowUpRight className="h-3.5 w-3.5 text-orange-500" />
                    </div>
                    <div className="max-w-[180px] truncate text-xs text-zinc-500 dark:text-zinc-400">
                      {sig.company_name}
                    </div>
                  </td>
                  <td className="px-4 py-3 text-right font-semibold tabular-nums">
                    ₹{sig.entry_price.toLocaleString("en-IN", { minimumFractionDigits: 2 })}
                  </td>
                  <td className="px-4 py-3 text-right tabular-nums text-orange-600 dark:text-orange-400">
                    ₹{(sig.live_cmp ?? sig.entry_price).toLocaleString("en-IN", { minimumFractionDigits: 2 })}
                  </td>
                  <td className="px-4 py-3 text-right font-medium tabular-nums text-emerald-600 dark:text-emerald-400">
                    {sig.target_price != null
                      ? `₹${sig.target_price.toLocaleString("en-IN", { minimumFractionDigits: 2 })}`
                      : "Trail 20%"}
                  </td>
                  <td className="px-4 py-3 text-right font-medium tabular-nums text-rose-600 dark:text-rose-400">
                    ₹{sig.sl_price.toLocaleString("en-IN", { minimumFractionDigits: 2 })}
                  </td>
                  <td className="px-4 py-3 text-right font-bold tabular-nums text-zinc-900 dark:text-white">
                    {sig.suggested_qty}
                  </td>
                  <td className="px-4 py-3 text-right font-semibold tabular-nums text-orange-600 dark:text-orange-400">
                    +{sig.mom_6m_pct.toFixed(2)}%
                  </td>
                  <td className="px-4 py-3 text-right tabular-nums text-zinc-600 dark:text-zinc-300">
                    +{sig.dist_above_sma50_pct.toFixed(2)}%
                  </td>
                  <td className="px-4 py-3 text-right tabular-nums text-zinc-600 dark:text-zinc-400">
                    ₹{sig.avg_turnover_cr.toFixed(1)} Cr
                  </td>
                  <td className="px-4 py-3 text-xs text-zinc-500 dark:text-zinc-400">
                    {isMomentum ? (
                      <div>₹{sig.sma_50.toLocaleString("en-IN", { minimumFractionDigits: 2 })}</div>
                    ) : (
                      <>
                        <div>{sig.setup_date}</div>
                        <div>
                          {sig.days_to_breakout}d &middot; {sig.color_pattern}
                        </div>
                      </>
                    )}
                  </td>
                  {onBuySignal && (
                    <td className="px-4 py-3 text-right">
                      {sig.already_held ? (
                        <span className="inline-flex rounded-lg border border-zinc-300 px-2.5 py-1 text-xs font-semibold text-zinc-500 dark:border-zinc-700 dark:text-zinc-400">
                          Held
                        </span>
                      ) : (
                        <button
                          onClick={() => onBuySignal(sig)}
                          className="rounded-lg bg-orange-500 px-3 py-1.5 text-xs font-semibold text-black shadow-sm transition hover:bg-orange-400"
                        >
                          Paper Buy
                        </button>
                      )}
                    </td>
                  )}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
