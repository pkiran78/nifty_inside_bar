# Architecture & Technical Plan: `nifty_inside_bar`

---

## 1. System Architecture

The repository is structured as a layered, import-clean Python pipeline at the repo root (`PROJECT_ROOT = SCRIPT_DIR`):

```mermaid
flowchart LR
    NSE["NSE Archives (ind_nifty500list.csv)"] --> U["inside_bar_screener.py (Universe & Parquet Cache)"]
    YF["yfinance (1d / 1wk / 1mo OHLCV)"] --> U
    U -->|"data/cache/nifty500_*.parquet"| B["inside_bar_breakout.py (1-3d Breakout + Features)"]
    U -->|"OHLCV Matrix"| S["best_bullish_screener.py (Daily EOD Screener)"]
    B -->|"Breakout Signals"| S
    B -->|"Historical Signals"| BT["inside_bar_backtest.py (Portfolio Simulator & Sweeps)"]
    U -->|"OHLCV Matrix"| BT
    S -->|"output/best_bullish_screener_*.{csv,xlsx}"| OUT["Reports"]
    BT -->|"output/backtest_*.{csv,xlsx}"| OUT
```

---

## 2. Module Responsibilities

| File | Role | Key Functions |
| :--- | :--- | :--- |
| `inside_bar_screener.py` | Universe & Market Data Layer + Chartink Scanner | `get_nifty500_metadata`, `fetch_market_data`, `trim_sparse_trailing_bars`, `screen_inside_bars`, `export_results` |
| `inside_bar_breakout.py` | `1–3` Day Breakout/Breakdown Engine + Feature Engineering | `detect_inside_bar_breakouts`, `display_breakout_summary` |
| `best_bullish_screener.py` | Production Daily EOD Action Screener | `compute_market_breadth`, `build_buy_signals_table`, `find_pending_watchlist`, `export_screener_workbook` |
| `inside_bar_backtest.py` | Configurable Portfolio Backtester & Parameter Sweep Engine | `filter_breakout_signals`, `run_backtest`, `build_sweep_configs`, `export_single_backtest` |

---

## 3. Daily Simulation Execution Loop

For every trading date `d` in chronological order:
1. **Phase 1 — Exits (Prior Open Positions)**:
   - Update holding bar count and `max_high` / `min_low`.
   - Check `Open <= SL`, `Open >= Target`, `Low <= SL`, `High >= Target`, and optional `max_hold`.
   - Credit cash proceeds and record closed trade metrics (`PnL`, `Return_%`, `Holding_Bars`, `MFE_%`, `MAE_%`).
2. **Phase 2 — Mark-to-Market Valuation**:
   - Compute `MTM_Equity = Cash + sum(Shares * Close[d])` after exits settle.
3. **Phase 3 — New Entries (Breakout Close)**:
   - Verify `Market_Breadth_50[d] > 40.0%` (when breadth gate is enabled).
   - Rank same-day candidates by `Mom_6M_%` (or configured ranking metric) descending.
   - Skip tickers already in `active_positions`.
   - Allocate `min(Cash, MTM_Equity / max_slots)` and enter `int(Allocation // Close[d])` shares.
4. **Phase 4 — EOD Equity Snapshot**:
   - Record `Date`, `Cash`, `Holdings_Value`, `Total_Equity`, and `Active_Positions`.

---

## 4. Storage & Git Hygiene

- Tracked in Git: Python modules, `requirements.txt`, `README.md`, `CLAUDE_BACKTEST_PROMPT.md`, `specs/`, `data/nifty500_symbols.csv`, `.gitkeep` placeholders.
- Gitignored locally: `data/cache/*.parquet`, `output/*.csv`, `output/*.xlsx`, `__pycache__/`, `.venv/`.
