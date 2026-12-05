# Nifty 500 Momentum-Ranked Inside Bar Strategy

Daily swing trading screener and backtester built on the Chartink **Inside Bar by Vibhor** setup ([chartink.com/screener/inside-bar-by-vibhor](https://chartink.com/screener/inside-bar-by-vibhor)), protected by a **Market Breadth (>40% above 50-SMA)** regime gate across the **Nifty 500** universe.

---

## 1. Strategy Rules & Entry Criteria

1. **Market Regime Gate (Bear Market Protection)**:
   - `% of Nifty 500 stocks closing above their 50-day SMA > 40.0%` (`--min-breadth 40`).
   - If breadth `<= 40.0%`, hold cash and skip all new entries while managing existing positions.
2. **Universe & Liquidity**:
   - Nifty 500 NSE stocks (`data/nifty500_symbols.csv`, auto-synced from NSE Archives if absent)
   - 20-day average daily turnover **`> ₹5 Cr`** (`Avg_Turnover_Cr > 5.0`)
   - Price **`> ₹100`** (`Close > 100`)
3. **Inside Bar Setup (Day `t`)**:
   - `High[t] < High[t-1]` (`Mother_High`)
   - `Low[t] > Low[t-1]` (`Mother_Low`)
   - `Volume[t] > 100,000`
4. **Breakout Entry Trigger**:
   - **`Close > Mother_High`** within **`1–3` trading days** after the inside bar.
   - **Invalidation**: Setup is cancelled if `Low < Mother_Low` occurs before closing above `Mother_High`.
5. **Trend Filter**:
   - **`Breakout_Close > 50-day SMA`** (`Above_SMA50`).
6. **Selection Ranking**:
   - Rank qualifying breakouts by **highest 6-Month Return (`Mom_6M_%` = 126 trading days)** descending.
7. **Position Sizing**:
   - Max **`10` concurrent positions**, allocating **`10%` of current portfolio equity** per trade.
8. **Exit Rules (`2:1` Reward-to-Risk)**:
   - **Target**: **`+20%`** above entry price
   - **Stoploss**: **`-10%`** below entry price

---

## 2. 10-Year Benchmark (`2016-12-05` to `2026-12-04`)

- **Starting Capital → Final Equity**: `₹5,00,000` → **`₹67,85,315`** (`+1,257.06%`)
- **10-Year CAGR**: **`29.81%`** | **Max Drawdown**: **`-24.75%`**
- **Closed Trades**: `590` (**`49.66%` Win Rate**) | **Positive Years**: `9 / 10`

---

## 3. Setup & Usage

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Run daily EOD screener (auto-downloads & caches Nifty 500 data on first run)
python best_bullish_screener.py

# Refresh Nifty 500 market data via yfinance
python best_bullish_screener.py --no-cache

# Custom portfolio capital (e.g. Rs 10,00,000 -> Rs 1,00,000 per slot)
python best_bullish_screener.py --capital 1000000

# Run breakout detector or parameter sweep backtester
python inside_bar_breakout.py --period 10y
python inside_bar_backtest.py --period 10y --trend-filter sma50 --targets 20 --stoplosses 10
```

---

## 4. Repository Files

- [`best_bullish_screener.py`](./best_bullish_screener.py) — Final daily screener (`Buy_Signals_Now` + `Watchlist_Pending`) with Market Breadth gate.
- [`inside_bar_screener.py`](./inside_bar_screener.py) — Shared Nifty 500 universe & Parquet data loader (`data/cache/`) and base Chartink Inside Bar screener.
- [`inside_bar_breakout.py`](./inside_bar_breakout.py) — Inside bar breakout/breakdown detector (`Close > Mother_High` within `1–3` days) with `Mom_6M_%`, `Avg_Turnover_Cr`, and `Market_Breadth_50_%`.
- [`inside_bar_backtest.py`](./inside_bar_backtest.py) — Configurable Target/SL portfolio backtester & parameter sweep engine.
- [`CLAUDE_BACKTEST_PROMPT.md`](./CLAUDE_BACKTEST_PROMPT.md) — Complete strategy specification, 10-year benchmark, and copy-paste LLM backtest prompt.
