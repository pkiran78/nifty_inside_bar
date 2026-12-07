const INSIDE_BAR_RULES = [
  ["1. Capital & Slots", "₹5,00,000 allocation (50% of ₹10L Blend), max 10 slots (10% of sleeve equity each)."],
  ["2. Trend Protection", "Market Breadth gate OFF (0%): relies naturally on each stock's own Close > 50-day SMA (+20.17% CAGR / -26.27% DD vs 15.92% with >40% gate)."],
  ["3. Inside Bar Setup", "High[t] < High[t-1] (Mother_High), Low[t] > Low[t-1] (Mother_Low), Volume[t] > 100,000, Close[t] > ₹100."],
  ["4. 1–3 Day Breakout", "Enter when Close[t+k] > Mother_High (k = 1..3). Setup cancels if Low < Mother_Low first."],
  ["5. Trend & Liquidity", "Breakout Close > 50-day SMA and 20-day Average Daily Turnover > ₹5 Cr."],
  ["6. Auto Morning Open", "Mon–Fri 9:25 AM IST Auto-Buy enters Top 3 Mom_6M_% signals whose morning Open Gap is <= +2.0%."],
  ["7. Conservative Exits", "Fixed Target = +20% | Stoploss = -10% (2:1 R:R). Gap opens resolve first; SL checked before Target."],
];

const MOMENTUM_RULES = [
  ["1. Capital & Slots", "₹5,00,000 allocation (50% of ₹10L Blend), max 20 slots (5% of sleeve equity each) for lower luck sensitivity."],
  ["2. Trend Protection", "Market Breadth gate OFF (0%): relies naturally on each stock's own Close > 50-day SMA (+22.10% CAGR / -32.10% DD)."],
  ["3. Stock Filters", "Close > 50-day SMA, 20-day Average Daily Turnover > ₹5 Cr, Close > ₹100, Volume > 100,000."],
  ["4. Ranking & Schedule", "Rank qualifying stocks by 6-Month Return (Mom_6M_%) descending. Weekly Auto-Buy runs Mondays 9:25 AM IST from Friday scan (Max 5/Monday to stagger 20 slots over 4 weeks; Gap <= +5%)."],
  ["5. Trailing Stoploss", "No fixed profit target. Exit only when price falls 20% below its highest price since entry (Peak_Price * 0.80), ratcheted daily EOD."],
];

const BENCHMARKS_15Y = [
  ["50/50 All-Weather Blend (₹10L)", "21.19% Net CAGR", "-27.20%", "1.20+", "12 / 15"],
  ["Weekly 20-Slot Momentum (₹5L)", "22.10% Net CAGR", "-32.10%", "1.18", "12 / 15"],
  ["Inside Bar +20% / -10% (₹5L)", "20.17% Net CAGR", "-26.27%", "1.20", "11 / 15"],
];

export function RulesPage() {
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <div className="rounded-2xl border border-orange-500/30 bg-white p-6 shadow-sm dark:bg-obsidian-900">
          <h2 className="text-base font-bold text-zinc-900 dark:text-white">
            Sleeve A: Inside Bar Swing (₹5,00,000)
          </h2>
          <p className="mt-1 text-xs text-zinc-500 dark:text-zinc-400">
            Sideways &amp; choppy market protector · 10 slots · +20% Target / -10% SL
          </p>
          <div className="mt-4 divide-y divide-zinc-200 dark:divide-zinc-800">
            {INSIDE_BAR_RULES.map(([title, desc]) => (
              <div key={title} className="grid grid-cols-1 gap-1 py-2.5 sm:grid-cols-3 sm:gap-3">
                <div className="text-xs font-bold text-orange-500 sm:text-sm">{title}</div>
                <div className="text-xs text-zinc-600 sm:col-span-2 sm:text-sm dark:text-zinc-300">{desc}</div>
              </div>
            ))}
          </div>
        </div>

        <div className="rounded-2xl border border-orange-500/30 bg-white p-6 shadow-sm dark:bg-obsidian-900">
          <h2 className="text-base font-bold text-zinc-900 dark:text-white">
            Sleeve B: Weekly Momentum (₹5,00,000)
          </h2>
          <p className="mt-1 text-xs text-zinc-500 dark:text-zinc-400">
            Bull-trend multi-bagger rider · 20 slots · 20% Trailing SL (Monday Open)
          </p>
          <div className="mt-4 divide-y divide-zinc-200 dark:divide-zinc-800">
            {MOMENTUM_RULES.map(([title, desc]) => (
              <div key={title} className="grid grid-cols-1 gap-1 py-2.5 sm:grid-cols-3 sm:gap-3">
                <div className="text-xs font-bold text-orange-500 sm:text-sm">{title}</div>
                <div className="text-xs text-zinc-600 sm:col-span-2 sm:text-sm dark:text-zinc-300">{desc}</div>
              </div>
            ))}
          </div>
        </div>
      </div>

      <div className="overflow-hidden rounded-2xl border border-zinc-200 bg-white shadow-sm dark:border-zinc-800 dark:bg-obsidian-900">
        <div className="border-b border-zinc-200 px-6 py-4 dark:border-zinc-800">
          <h3 className="text-sm font-bold text-zinc-900 dark:text-white">
            15-Year Survivorship-Free NSE Bhavcopy Benchmarks (2011-12-05 to 2026-12-04 · 1,403 Dynamic Top-500 Equities · Net of 10 bps/side Slippage)
          </h3>
        </div>
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-zinc-200 text-sm dark:divide-zinc-800">
            <thead className="bg-zinc-100/80 text-xs uppercase text-zinc-600 dark:bg-obsidian-950 dark:text-zinc-400">
              <tr>
                <th className="px-4 py-3 text-left">Strategy Sleeve</th>
                <th className="px-4 py-3 text-right">15Y Net CAGR</th>
                <th className="px-4 py-3 text-right">Max Drawdown</th>
                <th className="px-4 py-3 text-right">Sharpe</th>
                <th className="px-4 py-3 text-right">Positive Years</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-200 dark:divide-zinc-800/80">
              {BENCHMARKS_15Y.map(([name, cagr, dd, sharpe, posYrs]) => (
                <tr key={name}>
                  <td className="px-4 py-3 font-bold text-zinc-900 dark:text-white">{name}</td>
                  <td className="px-4 py-3 text-right font-bold tabular-nums text-emerald-500">{cagr}</td>
                  <td className="px-4 py-3 text-right tabular-nums text-rose-500">{dd}</td>
                  <td className="px-4 py-3 text-right font-semibold tabular-nums text-orange-500">{sharpe}</td>
                  <td className="px-4 py-3 text-right tabular-nums">{posYrs}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
