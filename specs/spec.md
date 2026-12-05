# Specification: Nifty 500 Momentum-Ranked Inside Bar Strategy

**Repository**: `nifty_inside_bar`  
**Status**: Implemented & Verified  
**Benchmark Span**: 10 Years (`2016-12-05` to `2026-12-04`)

---

## 1. Purpose & Scope

This project implements an end-to-end, no-lookahead quantitative screening and backtesting pipeline for **Nifty 500 Daily Inside Bar Breakouts**, combining:
1. The Chartink **Inside Bar by Vibhor** price-action pattern (`inside-bar-by-vibhor`).
2. A `1–3` trading-day breakout trigger above `Mother_High` (`Close > Mother_High`).
3. Individual stock trend (`> 50-day SMA`) and liquidity (`> ₹5 Cr` 20-day avg turnover) filters.
4. A **Market Breadth (`> 40%` of Nifty 500 stocks above 50-SMA)** regime gate to avoid bear-market whipsaws.
5. **6-Month Momentum (`126`-day return)** ranking for capital allocation across up to `10` equal-weight compounded slots (`10%` of portfolio equity each) with `+20%` Target / `-10%` Stoploss (`2:1` Reward-to-Risk).

---

## 2. Functional Requirements

### FR-1: Universe & Data Ingestion
- Load Nifty 500 constituents from `data/nifty500_symbols.csv`; auto-fetch from NSE Archives (`https://archives.nseindia.com/content/indices/ind_nifty500list.csv`) if missing.
- Download daily OHLCV (`1d`, `auto_adjust=False`) via `yfinance` in 50-ticker chunks using `.NS` suffixes and cache locally in `data/cache/nifty500_<period>_<interval>.parquet`.
- Trim incomplete trailing partial-day bars where active ticker count `< max(2, 0.25 * median_active)`.

### FR-2: Inside Bar Base Screener (Chartink Parity)
On candle `t` relative to mother candle `t-1`, detect setups satisfying ALL conditions:
- `High[t] < High[t-1]` (`Mother_High`)
- `Low[t] > Low[t-1]` (`Mother_Low`)
- `Volume[t] > 100,000`
- `Close[t] > 100` (INR)
- Track consecutive inside-bar streaks (`Consecutive_Inside_Bars`) and `Compression_Ratio = (High[t] - Low[t]) / (Mother_High - Mother_Low)`.

### FR-3: Breakout Detection (`1–3` Day Window)
- For each inside bar on bar `t`, scan forward `k = 1..max_window` (default `3`) trading days:
  - **Bullish Trigger**: First bar `b = t+k` where `Close[b] > Mother_High`.
  - **Invalidation**: Cancel the setup immediately if `Low[t+m] < Mother_Low` occurs before closing above `Mother_High`.
  - **De-duplication**: Emit at most one record per `(Breakout_Date, Symbol)` when overlapping consecutive inside bars break out on the same candle (retain the latest setup).
- Also support `--side bearish` (`Close[b] < Mother_Low`, invalidated on `High > Mother_High`) in `inside_bar_breakout.py` and `inside_bar_backtest.py` for research symmetry.

### FR-4: Final Bullish Entry & Regime Filters (Screener & Production Strategy)
At breakout bar `b`:
1. **Market Regime Gate**: `Market_Breadth_50[b] > 40.0%`, where `Market_Breadth_50` is the percentage of active Nifty 500 stocks with `Close[b] > SMA_50[b]`.
2. **Stock Trend Filter**: `Close[b] > SMA_50[b]`.
3. **Liquidity Filter**: `20`-day average daily turnover `(Close * Volume).rolling(20).mean() > ₹50,000,000` (`₹5 Cr`).
4. **Momentum Availability**: `Mom_6M_%[b] = (Close[b] / Close[b-126] - 1) * 100` is non-NaN.
5. **Candle Color**: All candle colors allowed (no color restriction).

### FR-5: Portfolio Allocation & Ranking
- Starting capital: `₹5,00,000` (configurable via `--capital`).
- Max concurrent slots: `10` (`10%` of current mark-to-market equity per trade).
- Skip if the stock is already held in an active position or `Shares = int(min(Cash, MTM_Equity / 10) // Entry_Price) <= 0`.
- Rank same-day qualifying breakouts by **`Mom_6M_%` descending** (tie-break alphabetically by `Symbol`).

### FR-6: Exits (`2:1` Reward-to-Risk) & Conservative Fill Order
Starting on the trading day **after** entry:
- `Target_Price = Entry_Price * 1.20` (`+20%`)
- `SL_Price = Entry_Price * 0.90` (`-10%`)
- Check exits strictly in conservative order:
  1. `Open <= SL_Price` → exit at `Open` (`SL_GAP`)
  2. `Open >= Target_Price` → exit at `Open` (`TARGET_GAP`)
  3. `Low <= SL_Price` → exit at `SL_Price` (`SL`)
  4. `High >= Target_Price` → exit at `Target_Price` (`TARGET`)

### FR-7: Daily Action Screener Outputs
`best_bullish_screener.py` must produce on the latest completed trading bar:
1. **`Market Regime` status** (`BULLISH` vs `BEARISH / RISK-OFF`).
2. **`Buy_Signals_Now`**: Today's qualifying breakouts ranked by `Mom_6M_%` with exact `Entry_Price`, `Target_20pct`, `SL_10pct`, `Qty_Per_Slot` (empty with valid CSV headers when `Market_Breadth_50 <= 40%`).
3. **`Watchlist_Pending`**: Active inside bars (`1–3` days old, not yet broken out or invalidated) passing `> 50-SMA` and `> ₹5 Cr` turnover, showing `Trigger_Above` (`Mother_High`), `Invalidation_Below` (`Mother_Low`), and `Pct_To_Trigger_%`.

---

## 3. Edge Cases & Constraints

- **Partial Trailing Day**: Yahoo Finance occasionally updates a subset of tickers ahead of the full market; `trim_sparse_trailing_bars` removes trailing rows below `25%` of median active tickers.
- **No Lookahead Bias**: All indicators (`SMA_50`, `Avg_Turnover_Cr`, `Mom_6M_%`, `Market_Breadth_50_%`) are computed strictly using data available up to bar `b` close; exits only begin on bar `b + 1` and resolve SL before Target on same-bar collisions.
- **Survivorship Caveat**: Using current `nifty500_symbols.csv` introduces index-membership hindsight on 10-year historical data; liquidity (`> ₹5 Cr` turnover) and outlier-exclusion sensitivity tests are documented in [`research.md`](./research.md).

---

## 4. Acceptance Criteria (Verified)

1. `best_bullish_screener.py` passes assertions on `Entry_Price > Mother_High`, `Entry_Price > SMA_50`, `Avg_Turnover_Cr > 5.0`, `Mom_6M_%` descending rank, and `0` buy rows with valid CSV headers in Risk-Off mode (`--min-breadth 90`).
2. 10-year continuous compounded backtest (`2016-12-05` to `2026-12-04`) achieves **`29.81%` CAGR** (`₹5,00,000 → ₹67,85,315`), **`-24.75%` Max DD**, **`49.66%` Win Rate** (`590` closed trades), and **`9/10` positive calendar years**.
