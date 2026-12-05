# Nifty 500 Momentum-Ranked Inside Bar Strategy: Daily Breakout (+20% Target / -10% SL + Market Breadth Gate)

This document specifies the finalized **Nifty 500 Bullish Inside Bar Breakout Strategy** based on Chartink's *Inside Bar by Vibhor* setup, protected by a **Market Breadth (>40% above 50-SMA)** regime gate, 50-SMA stock trend + liquidity filters, 6-month momentum ranking, 10% compounded position sizing, and a 2:1 reward-to-risk exit engine.

It includes the exact strategy rules, 10-year historical benchmark metrics, year-by-year returns, and a self-contained, copy-pasteable prompt for Claude (or another LLM) to independently implement and backtest the strategy from scratch.

---

## 1. Strategy Specification

### Core Concept & Universe
- **Universe**: Nifty 500 stocks (NSE tickers with `.NS` suffix, e.g., `LAURUSLABS.NS`, `COFORGE.NS`).
- **Timeframe**: Daily (`1d` OHLCV bars, unadjusted `auto_adjust=False`).
- **Lookback Period**: 10 Years (`2016-12-05` to `2026-12-04`, with signals starting June 2017 after the 126-day momentum warmup).
- **Core Premise**: Inside bars mark short-term volatility contraction inside a mother candle. Requiring broad Nifty 500 participation (`> 40%` of stocks above their 50-SMA) keeps the portfolio in cash during bear phases, while ranking uptrending, liquid breakouts by 6-month momentum captures multi-week continuation with losses capped at `-10%`.

### Step 1: Market Regime Gate (Bear Market Protection)
Checked on the breakout day `b` across all active Nifty 500 stocks:
$$\text{Market\_Breadth\_50}[b] = \frac{\text{Count}(\text{Close}[b] > \text{SMA}_{50}[b])}{\text{Count}(\text{Valid Close \& SMA}_{50})} \times 100 > 40.0\%$$
- If $\text{Market\_Breadth\_50}[b] \le 40.0\%$, **skip all new entries** (hold cash; existing open positions continue to be managed by their Target/SL exits).

### Step 2: Inside Bar Setup (Signal Bar `t`, Mother Bar `t-1`)
A stock qualifies as an Inside Bar on day `t` if ALL of the following hold (Chartink *Inside Bar by Vibhor*):
- $\text{High}[t] < \text{High}[t-1]$ (`Mother_High`)
- $\text{Low}[t] > \text{Low}[t-1]$ (`Mother_Low`)
- $\text{Volume}[t] > 100,000$
- $\text{Close}[t] > 100$ (INR)

### Step 3: Breakout Entry Trigger (1–3 Trading Day Window)
Scan forward $k \in \{1, 2, 3\}$ trading bars after the inside bar `t`:
- **Entry Trigger**: First bar `t+k` where $\text{Close}[t+k] > \text{Mother\_High}$.
- **Setup Invalidation**: Cancel the setup immediately if $\text{Low}[t+m] < \text{Mother\_Low}$ occurs on any bar before $\text{Close} > \text{Mother\_High}$.
- **De-duplication**: If overlapping consecutive inside bars break out on the exact same candle for the same stock, take at most **one** entry per `(Breakout_Date, Symbol)`.

### Step 4: Stock Trend & Liquidity Filters (Checked at Breakout Bar `b = t+k`)
- **Uptrend Filter**: $\text{Close}[b] > \text{SMA}_{50}[b]$ (50-day Simple Moving Average of Close).
- **Liquidity Filter**: 20-day Average Daily Turnover $> ₹5\text{ Cr}$:
  $$\text{Mean}_{20}(\text{Close} \times \text{Volume})[b] > 50,000,000\text{ INR}$$
- **Momentum Availability**: 6-Month (126-trading-day) return $\text{Mom\_6M}[b] = \frac{\text{Close}[b]}{\text{Close}[b-126]} - 1$ must be non-NaN.
- **Candle Color**: All candle colors allowed (no color restriction).

### Step 5: Ranking, Capital & Position Sizing
- **Starting Capital**: `₹5,00,000` (INR 5 Lakhs).
- **Max Concurrent Positions**: `10` slots.
- **Capital Per Trade (Compounded)**: `10%` of current mark-to-market portfolio equity (`Equity_t / 10`), capped by available liquid cash:
  - `Allocation = min(Cash, MTM_Equity / 10)`
  - `Shares = int(Allocation // Entry_Price)` (skip if `Shares <= 0`).
- **Entry Execution**: Buy at `Close[b]` on the breakout date.
- **Duplicate Position Rule**: Skip if the stock is already held in an active position.
- **Priority Ranking**: If multiple stocks trigger on the same day and fewer than 10 slots are open, rank candidates by **highest 6-Month Return (`Mom_6M`)** descending (tie-break alphabetically by `Symbol`).

### Step 6: Exit Rules (`2:1` Reward-to-Risk)
Starting on the trading day **after** entry:
- **Profit Target (`+20%`)**: $\text{Target\_Price} = \text{Entry\_Price} \times 1.20$
- **Stoploss (`-10%`)**: $\text{SL\_Price} = \text{Entry\_Price} \times 0.90$
- **Conservative Daily Intrabar Exit Priority**:
  1. Gap-down Stoploss: If $\text{Open} \le \text{SL\_Price}$, exit at $\text{Open}$.
  2. Gap-up Target: Else if $\text{Open} \ge \text{Target\_Price}$, exit at $\text{Open}$.
  3. Intrabar Stoploss (checked **before** Target): Else if $\text{Low} \le \text{SL\_Price}$, exit at $\text{SL\_Price}$.
  4. Intrabar Target: Else if $\text{High} \ge \text{Target\_Price}$, exit at $\text{Target\_Price}$.
- *(In daily simulation, exits are processed first on each bar to free cash/slots before scanning new entries at the day's close.)*

---

## 2. 10-Year Historical Performance Benchmark (`2016-12-05` to `2026-12-04`)

### Portfolio KPI Summary (Continuous Compounded, Raw Price Fills)

| Performance Metric | Result |
| :--- | :---: |
| **Starting Capital** | ₹5,00,000 |
| **Final Portfolio Equity** | **₹67,85,315** |
| **Total Absolute Return** | **+1,257.06%** |
| **10-Year CAGR** | **29.81%** |
| **Max Portfolio Drawdown** | **-24.75%** |
| **Closed Trades Executed** | 590 |
| **Closed Trade Win Rate** | **49.66%** (`2:1` Reward/Risk) |
| **Positive Calendar Years** | **9 out of 10** *(including `2018: +2.19%`)* |

### Year-by-Year Performance Breakdown

| Year | Continuous Portfolio Return | Continuous Max Intra-Year DD | Closed Trades | Win Rate | Standalone Year Return *(Fresh ₹5L on Jan 1)* |
| :--- | :---: | :---: | ---: | :---: | :---: |
| **2017** *(Jun–Dec)* | +19.70% | -7.87% | 24 | 54.2% | +19.70% |
| **2018** | **+2.19%** | -16.49% | 43 | 37.2% | -10.85% |
| **2019** | +34.76% | -7.02% | 32 | 62.5% | +12.38% |
| **2020** | +87.95% | -16.50% | 74 | 64.9% | +68.68% |
| **2021** | +58.82% | -10.76% | 91 | 54.9% | +47.02% |
| **2022** | +15.95% | -20.86% | 64 | 40.6% | +4.42% |
| **2023** | +67.82% | -9.22% | 61 | 63.9% | +39.40% |
| **2024** | +27.53% | -13.48% | 78 | 44.9% | +26.91% |
| **2025** | -9.58% | -16.37% | 56 | 30.4% | -11.71% |
| **2026** *(to Dec 4)* | +22.90% | -13.21% | 67 | 43.3% | +29.61% |

---

## 3. Copy-Paste Prompt for Claude / Frontier LLMs

```markdown
You are an expert quantitative researcher and Python algorithmic trading developer.

I want you to independently implement and backtest a daily swing trading strategy on Nifty 500 equities based on Inside Bar breakouts protected by a Market Breadth (>40% above 50-SMA) regime gate, stock trend and liquidity filters, 6-month momentum ranking, 10% compounded slot sizing, and +20% / -10% exits.

Please write clean, modular, production-grade Python code to fetch the historical data, generate signals, simulate the cash-constrained daily portfolio without lookahead bias, and output comprehensive analytics plus trade-level CSV/Excel logs.

---

### 1. Universe & Market Data
- **Universe**: Nifty 500 constituent list from NSE (`https://archives.nseindia.com/content/indices/ind_nifty500list.csv`), appending `.NS` for Yahoo Finance (`yfinance`).
- **Timeframe**: Daily OHLCV (`interval="1d"`, `period="10y"`, `auto_adjust=False`).
- **Data Hygiene**: Trim any incomplete trailing partial-day bar where fewer than 25% of median active tickers have valid `Close` values.

---

### 2. Signal Generation Rules (Strict No-Lookahead)
1. **Market Regime Gate (on Breakout Day `b`)**:
   - Compute `Market_Breadth_50[b]` = percentage of Nifty 500 stocks with valid `Close` and `SMA_50` where `Close[b] > SMA_50[b]`.
   - Require `Market_Breadth_50[b] > 40.0%` to allow new entries (if `<= 40.0%`, hold cash and skip new entries while still managing open positions).
2. **Inside Bar Setup on Bar `t` (relative to Mother Bar `t-1`)**:
   - `High[t] < High[t-1]` (`Mother_High`)
   - `Low[t] > Low[t-1]` (`Mother_Low`)
   - `Volume[t] > 100,000`
   - `Close[t] > 100`
3. **Breakout Entry within `1..3` Trading Days (`k = 1, 2, 3`)**:
   - Scan `k = 1, 2, 3` forward from bar `t`:
     - If `Low[t+k] < Mother_Low` occurs before a close breakout, invalidate and stop scanning this setup.
     - Otherwise, the first bar `b = t+k` where `Close[b] > Mother_High` triggers the breakout signal.
   - Deduplicate overlapping consecutive inside bars so each `(Breakout_Date, Symbol)` emits at most one signal (keep the latest setup).
4. **Breakout-Day Stock Filters (checked at bar `b`)**:
   - **Trend Filter**: `Close[b] > SMA_50[b]` (50-day simple moving average).
   - **Liquidity Filter**: 20-day mean of `(Close * Volume)` at bar `b` > `50,000,000` INR (`₹5 Cr`).
   - **Momentum Metric**: `Mom_6M = (Close[b] / Close[b - 126] - 1) * 100` must be valid (not NaN).
   - **Candle Color**: Allow all candle colors (do not filter by green/red).

---

### 3. Portfolio & Money Management Simulation
- **Starting Capital**: `₹5,00,000` (INR 5 Lakhs).
- **Max Concurrent Positions**: `10` slots.
- **Compounded Position Sizing**:
  - Before entries on day `d`, compute current mark-to-market `MTM_Equity = Cash + sum(Shares * Close[d])`.
  - Target allocation per new trade = `MTM_Equity / 10`.
  - Actual allocation = `min(Cash, MTM_Equity / 10)`.
  - `Shares = int(Actual_Allocation // Entry_Price)`. Skip if `Shares <= 0`.
- **Entry Execution & Ranking**:
  - Enter at `Close[b]` on the breakout day (only if `Market_Breadth_50[b] > 40.0%`).
  - Skip if the stock is already in `active_positions`.
  - When multiple stocks qualify on the same day, sort by **`Mom_6M` descending** (tie-break by `Symbol` ascending) and fill available slots up to 10.
- **Daily Order of Operations**:
  1. First, process exits for existing positions (entered on prior days).
  2. Next, compute `MTM_Equity` and process new entries at today's close (if `Market_Breadth_50 > 40.0%`).
  3. Record end-of-day portfolio equity, cash, holdings value, and active position count.

---

### 4. Exit Rules (+20% Target / -10% Stoploss, Conservative Fill Order)
For each active position, starting on the trading day AFTER entry:
- `Target_Price = Entry_Price * 1.20`
- `SL_Price = Entry_Price * 0.90`
- Check exits strictly in this conservative order on each bar:
  1. If `Open <= SL_Price`: exit at `Open` (`SL_GAP`)
  2. Else if `Open >= Target_Price`: exit at `Open` (`TARGET_GAP`)
  3. Else if `Low <= SL_Price`: exit at `SL_Price` (`SL`)
  4. Else if `High >= Target_Price`: exit at `Target_Price` (`TARGET`)
- Any positions still open on the final date of the dataset should be valued at final `Close` (`OPEN`) for MTM equity.

---

### 5. Required Outputs & Verification
Please run the backtest (plus a standalone sensitivity check with `10 bps/side` slippage/cost) and print:
1. **10-Year Performance Summary**: Final Equity, Total Return %, CAGR %, Max Drawdown %, Sharpe Ratio, Calmar Ratio, Total Closed Trades, Win Rate %, Profit Factor, Average Holding Days.
2. **Year-by-Year Annual Returns Table (`2017–2026`)**: Start Equity, End Equity, Annual Return %, Max Intra-Year Drawdown %, Closed Trades, Win Rate %.
3. **Standalone Annual Table** (resetting to `₹5,00,000` on Jan 1 each year) and full **Trade Ledger** (`Symbol`, `Entry_Date`, `Entry_Price`, `Target_Price`, `SL_Price`, `Exit_Date`, `Exit_Price`, `Exit_Reason`, `Holding_Days`, `Return_%`, `PnL`) exported to CSV/Excel.
```

---

## 4. Reference Code Files
- Daily Screener: [`best_bullish_screener.py`](./best_bullish_screener.py)
- Base Inside Bar Screener & Data Fetcher: [`inside_bar_screener.py`](./inside_bar_screener.py)
- Breakout Detector: [`inside_bar_breakout.py`](./inside_bar_breakout.py)
- Backtest Engine: [`inside_bar_backtest.py`](./inside_bar_backtest.py)
