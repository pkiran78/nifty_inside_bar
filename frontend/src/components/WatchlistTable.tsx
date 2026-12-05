import type { WatchlistItem } from "../types/api";

interface WatchlistTableProps {
  items: WatchlistItem[];
}

export function WatchlistTable({ items }: WatchlistTableProps) {
  if (items.length === 0) {
    return (
      <div className="rounded-2xl border border-zinc-200 bg-white p-8 text-center text-sm text-zinc-500 dark:border-zinc-800 dark:bg-obsidian-900 dark:text-zinc-400">
        No pending Inside Bar setups within the 1–3 day breakout window.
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
              <th className="px-4 py-3 text-center">Days Left</th>
              <th className="px-4 py-3 text-right">Last / Live CMP</th>
              <th className="px-4 py-3 text-right">Trigger Above</th>
              <th className="px-4 py-3 text-right">Gap %</th>
              <th className="px-4 py-3 text-right">Invalid Below</th>
              <th className="px-4 py-3 text-right">6M Mom</th>
              <th className="px-4 py-3 text-right">Compression</th>
              <th className="px-4 py-3 text-right">Turnover</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-zinc-200 dark:divide-zinc-800/80">
            {items.map((wl) => (
              <tr
                key={wl.id}
                className="transition hover:bg-orange-500/5 dark:hover:bg-orange-500/10"
              >
                <td className="px-4 py-3">
                  <span
                    className={`inline-flex h-6 w-6 items-center justify-center rounded-full text-xs font-bold ${
                      wl.rank <= 5
                        ? "bg-orange-500 text-black"
                        : "bg-zinc-200 text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300"
                    }`}
                  >
                    {wl.rank}
                  </span>
                </td>
                <td className="px-4 py-3">
                  <div className="font-bold text-zinc-900 dark:text-white">{wl.symbol}</div>
                  <div className="max-w-[190px] truncate text-xs text-zinc-500 dark:text-zinc-400">
                    {wl.company_name}
                  </div>
                </td>
                <td className="px-4 py-3 text-center">
                  <span className="rounded-md border border-orange-500/30 bg-orange-500/10 px-2 py-0.5 text-xs font-semibold text-orange-600 dark:text-orange-400">
                    {wl.days_left}d
                  </span>
                </td>
                <td className="px-4 py-3 text-right tabular-nums">
                  ₹{(wl.live_cmp ?? wl.last_close).toLocaleString("en-IN", { minimumFractionDigits: 2 })}
                </td>
                <td className="px-4 py-3 text-right font-semibold tabular-nums text-emerald-600 dark:text-emerald-400">
                  ₹{wl.trigger_above.toLocaleString("en-IN", { minimumFractionDigits: 2 })}
                </td>
                <td
                  className={`px-4 py-3 text-right font-semibold tabular-nums ${
                    wl.pct_to_trigger_pct <= 0
                      ? "text-emerald-500"
                      : "text-orange-600 dark:text-orange-400"
                  }`}
                >
                  {wl.pct_to_trigger_pct <= 0 ? "CROSSING " : "+"}
                  {wl.pct_to_trigger_pct.toFixed(2)}%
                </td>
                <td className="px-4 py-3 text-right tabular-nums text-rose-600 dark:text-rose-400">
                  ₹{wl.invalidation_below.toLocaleString("en-IN", { minimumFractionDigits: 2 })}
                </td>
                <td className="px-4 py-3 text-right font-semibold tabular-nums">
                  {wl.mom_6m_pct >= 0 ? `+${wl.mom_6m_pct.toFixed(2)}%` : `${wl.mom_6m_pct.toFixed(2)}%`}
                </td>
                <td className="px-4 py-3 text-right tabular-nums text-zinc-600 dark:text-zinc-400">
                  {wl.compression_ratio != null ? wl.compression_ratio.toFixed(2) : "—"}
                </td>
                <td className="px-4 py-3 text-right tabular-nums text-zinc-600 dark:text-zinc-400">
                  ₹{wl.avg_turnover_cr.toFixed(1)} Cr
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
