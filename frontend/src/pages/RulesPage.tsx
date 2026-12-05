const STRATEGY_RULES = [
  ["1. Market Regime Gate", "Market Breadth (% of Nifty 500 stocks > 50-SMA) must be > 40.0%. Below 40%, hold cash and skip all new entries."],
  ["2. Inside Bar Setup", "High[t] < High[t-1] (Mother_High), Low[t] > Low[t-1] (Mother_Low), Volume[t] > 100,000, Close[t] > Rs 100."],
  ["3. 1–3 Day Breakout", "Enter only when Close[t+k] > Mother_High (k = 1..3). Setup cancels immediately if Low < Mother_Low first."],
  ["4. Trend & Liquidity", "Breakout Close > 50-day SMA and 20-day Average Daily Turnover > Rs 5 Cr. All candle colors allowed."],
  ["5. Priority Ranking", "Rank qualifying signals by 6-Month Return (Mom_6M_%, 126 trading days) descending — Rank #1 highest priority."],
  ["6. Position Sizing", "Start capital Rs 5,00,000; max 10 concurrent slots; Allocation = min(Available Cash, 10% of MTM Equity)."],
  ["7. Auto Morning Open", "Optional Mon–Fri 9:25 AM IST Auto-Buy enters Top 3 ranked signals (Max 3/day) whose morning Open Gap is <= +2.0%."],
  ["8. Conservative Exits", "Target = +20% | Stoploss = -10% (2:1 R:R). Gap opens resolve first, and intrabar SL is checked before Target."],
];

const BENCHMARK_YEARS = [
  ["2017 (Jun–Dec)", "+19.70%", "-7.87%", "24", "54.2%"],
  ["2018 (Bear Phase)", "+2.19%", "-16.49%", "43", "37.2%"],
  ["2019", "+34.76%", "-7.02%", "32", "62.5%"],
  ["2020", "+87.95%", "-16.50%", "74", "64.9%"],
  ["2021", "+58.82%", "-10.76%", "91", "54.9%"],
  ["2022", "+15.95%", "-20.86%", "64", "40.6%"],
  ["2023", "+67.82%", "-9.22%", "61", "63.9%"],
  ["2024", "+27.53%", "-13.48%", "78", "44.9%"],
  ["2025", "-9.58%", "-16.37%", "56", "30.4%"],
  ["2026 (to Dec 4)", "+22.90%", "-13.21%", "67", "43.3%"],
];

export function RulesPage() {
  return (
    <div className="space-y-6">
      <div className="rounded-2xl border border-orange-500/30 bg-white p-6 shadow-sm dark:bg-obsidian-900">
        <h2 className="text-base font-bold text-zinc-900 dark:text-white">
          Nifty 500 Momentum-Ranked Inside Bar Strategy Rules
        </h2>
        <div className="mt-4 divide-y divide-zinc-200 dark:divide-zinc-800">
          {STRATEGY_RULES.map(([title, desc]) => (
            <div key={title} className="grid grid-cols-1 gap-1 py-3 sm:grid-cols-3 sm:gap-4">
              <div className="text-sm font-bold text-orange-500">{title}</div>
              <div className="text-sm text-zinc-600 sm:col-span-2 dark:text-zinc-300">{desc}</div>
            </div>
          ))}
        </div>
      </div>

      <div className="overflow-hidden rounded-2xl border border-zinc-200 bg-white shadow-sm dark:border-zinc-800 dark:bg-obsidian-900">
        <div className="border-b border-zinc-200 px-6 py-4 dark:border-zinc-800">
          <h3 className="text-sm font-bold text-zinc-900 dark:text-white">
            10-Year Historical Benchmark (2016-12-05 to 2026-12-04 &middot; ₹5,00,000 &rarr; ₹67,85,315 &middot; 29.81% CAGR)
          </h3>
        </div>
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-zinc-200 text-sm dark:divide-zinc-800">
            <thead className="bg-zinc-100/80 text-xs uppercase text-zinc-600 dark:bg-obsidian-950 dark:text-zinc-400">
              <tr>
                <th className="px-4 py-3 text-left">Calendar Year</th>
                <th className="px-4 py-3 text-right">Portfolio Return</th>
                <th className="px-4 py-3 text-right">Intra-Year Max DD</th>
                <th className="px-4 py-3 text-right">Closed Trades</th>
                <th className="px-4 py-3 text-right">Win Rate</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-200 dark:divide-zinc-800/80">
              {BENCHMARK_YEARS.map(([yr, ret, dd, cnt, wr]) => (
                <tr key={yr}>
                  <td className="px-4 py-2.5 font-semibold text-zinc-900 dark:text-white">{yr}</td>
                  <td className={`px-4 py-2.5 text-right font-bold tabular-nums ${ret.startsWith("-") ? "text-rose-500" : "text-emerald-500"}`}>
                    {ret}
                  </td>
                  <td className="px-4 py-2.5 text-right tabular-nums text-rose-500">{dd}</td>
                  <td className="px-4 py-2.5 text-right tabular-nums">{cnt}</td>
                  <td className="px-4 py-2.5 text-right tabular-nums">{wr}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
