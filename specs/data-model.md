# Data Model & File Contracts

---

## 1. Input Datasets

### `data/nifty500_symbols.csv`
Downloaded from `https://archives.nseindia.com/content/indices/ind_nifty500list.csv`:
- `Company Name` (`str`)
- `Industry` (`str`)
- `Symbol` (`str`, NSE symbol without `.NS`)
- `Series` (`str`, e.g. `EQ`)
- `ISIN Code` (`str`)

### `data/cache/nifty500_<period>_<interval>.parquet`
MultiIndex DataFrame produced by `yfinance.download(..., auto_adjust=False)`:
- **Index**: `DatetimeIndex` (trading dates)
- **Columns**: 2-level MultiIndex `(Price, Ticker)`
  - Level 0 (`Price`): `Adj Close`, `Close`, `High`, `Low`, `Open`, `Volume`
  - Level 1 (`Ticker`): `<SYMBOL>.NS`

---

## 2. Output Schemas

### A. `best_bullish_screener_daily_<period>_buy_now.csv` (and `Buy_Signals_Now` Excel Sheet)
| Column | Type | Description |
| :--- | :--- | :--- |
| `Rank` | `int` | Same-day priority rank (`1` = highest `Mom_6M_%`) |
| `Breakout_Date` | `str` | YYYY-MM-DD of `Close > Mother_High` |
| `Symbol`, `Company_Name`, `Industry` | `str` | NSE symbol & metadata |
| `Setup_Date`, `Mother_Date` | `str` | Inside bar date (`t`) and Mother bar date (`t-1`) |
| `Days_To_Breakout` | `int` | `1`, `2`, or `3` trading days |
| `Color_Pattern` | `str` | `M-I-B` candle colors (e.g. `G-R-G`) |
| `Entry_Price` | `float` | `Breakout_Close` (INR) |
| `Target_20pct` | `float` | `round(Entry_Price * 1.20, 2)` |
| `SL_10pct` | `float` | `round(Entry_Price * 0.90, 2)` |
| `Mom_6M_%` | `float` | Trailing 126-trading-day price return (%) |
| `Avg_Turnover_Cr` | `float` | 20-day mean `(Close * Volume) / 1e7` (INR Crores) |
| `Mother_High`, `Mother_Low` | `float` | Mother candle range extremes |
| `SMA_50`, `Dist_Above_SMA50_%` | `float` | 50-day SMA and % extension above 50-SMA |
| `Breakout_Pct`, `Vol_Ratio` | `float` | % above `Mother_High`; breakout volume / 20d Vol SMA |
| `Slot_Allocation`, `Qty_Per_Slot` | `float/int` | `capital / max_slots` and `int(Slot_Allocation // Entry_Price)` |

### B. `best_bullish_screener_daily_<period>_watchlist.csv` (and `Watchlist_Pending` Excel Sheet)
| Column | Type | Description |
| :--- | :--- | :--- |
| `Rank` | `int` | Priority rank across pending setups (`1` = highest `Mom_6M_%`) |
| `Setup_Date`, `Mother_Date` | `str` | Active inside bar and mother bar dates |
| `Symbol`, `Company_Name`, `Industry` | `str` | NSE symbol & metadata |
| `Setup_Colors` | `str` | `Mother-Inside` colors (`G-R`, `G-G`, `R-G`, `R-R`) |
| `Age_Bars`, `Days_Left_To_Breakout` | `int` | Bars elapsed since setup (`0..2`) and remaining days (`3..1`) |
| `Last_Close` | `float` | Latest closing price |
| `Trigger_Above` | `float` | `Mother_High` level required on close to trigger entry |
| `Pct_To_Trigger_%` | `float` | `(Trigger_Above - Last_Close) / Last_Close * 100` |
| `Invalidation_Below` | `float` | `Mother_Low` level that cancels the setup |
| `Mom_6M_%`, `Avg_Turnover_Cr` | `float` | 6-month return (%) and 20d avg turnover (Cr) |
| `SMA_50`, `Dist_Above_SMA50_%` | `float` | 50-day SMA and % distance above it |
| `Compression_Ratio`, `Inside_Volume`, `Vol_Ratio` | `float/int` | Tightness `(Inside Range / Mother Range)` and volume stats |

### C. `inside_bar_breakouts_<tf>_<period>_w<N>.csv` (Detector Output)
Includes `Rank` (same-day `Mom_6M_%` descending), all setup, mother, inside, breakout OHLCV fields, `Direction` (`bullish`/`bearish`), `Consecutive_Inside_Bars`, `SMA_50`, `SMA_200`, `Above_SMA50`, `Above_SMA200`, `Below_SMA50`, `Below_SMA200`, `Market_Breadth_50_%`, `Market_Regime_OK`, and observational forward returns (`Next_1d/5d/10d/20d_Return_%`).

### D. Backtest Outputs (`*_trades.csv`, `*_equity.csv`, `*.xlsx`)
- **Trades**: `Trade_ID`, `Side`, `Symbol`, `Setup_Date`, `Entry_Date`, `Exit_Date`, `Status`, `Exit_Reason`, `Days_To_Breakout`, `Color_Pattern`, `Above_SMA50`, `Shares`, `Entry_Price`, `Target_Price`, `SL_Price`, `Exit_Price`, `Invested`, `PnL`, `Return_%`, `Holding_Bars`, `MFE_%`, `MAE_%`.
- **Equity**: `Date`, `Cash`, `Holdings_Value`, `Total_Equity`, `Active_Positions`.
