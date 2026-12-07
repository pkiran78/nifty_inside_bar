# Data Model: Forward-Testing Web Application (v2 Dual-Strategy Blend)

**Feature Directory**: `specs/001-forward-test-webapp`  
**ORM**: SQLAlchemy 2.x (`Neon PostgreSQL` in Render production, `SQLite` in local dev)

---

## 1. Entity Relationship Diagram

```mermaid
erDiagram
    PORTFOLIO_CONFIG ||--o{ PAPER_TRADES : governs_per_account
    SCAN_RUNS ||--o{ SCAN_SIGNALS : produces
    SCAN_RUNS ||--o{ SCAN_WATCHLIST : produces
    SCAN_SIGNALS ||--o{ PAPER_TRADES : optionally_triggers
    PAPER_TRADES }o--|| EQUITY_SNAPSHOTS : valued_in_per_account

    PORTFOLIO_CONFIG {
        int id PK
        string account UK
        float initial_capital
        int max_slots
        string exit_mode
        float target_pct
        float sl_pct
        float trail_pct
        float min_breadth_pct
        float min_turnover_cr
        bool auto_trade_enabled
        int max_buys_per_day
        float max_gap_up_pct
        datetime updated_at
    }

    SCAN_RUNS {
        int id PK
        string strategy
        date bar_date
        datetime ran_at
        float breadth_pct
        int above_sma50_count
        int total_valid_count
        string regime_status
        int buy_count
        int watchlist_count
        string status
        string error_message
    }

    SCAN_SIGNALS {
        int id PK
        int scan_run_id FK
        int rank
        string symbol
        string company_name
        string industry
        date setup_date
        date mother_date
        int days_to_breakout
        string color_pattern
        float entry_price
        float target_price
        float sl_price
        float mom_6m_pct
        float avg_turnover_cr
        float mother_high
        float mother_low
        float sma_50
        float dist_above_sma50_pct
        float breakout_pct
        float vol_ratio
    }

    SCAN_WATCHLIST {
        int id PK
        int scan_run_id FK
        int rank
        string symbol
        string company_name
        string industry
        string setup_colors
        date setup_date
        date mother_date
        int age_bars
        int days_left
        float last_close
        float trigger_above
        float pct_to_trigger_pct
        float invalidation_below
        float mom_6m_pct
        float avg_turnover_cr
        float sma_50
        float dist_above_sma50_pct
        float compression_ratio
    }

    PAPER_TRADES {
        int id PK
        string account
        string symbol
        string company_name
        string status
        date entry_date
        float entry_price
        int qty
        float invested_amount
        string exit_mode
        float target_price
        float sl_price
        float trail_pct
        float peak_price
        date last_trail_bar_date
        float mom_6m_pct
        date setup_date
        int scan_signal_id FK
        date exit_date
        float exit_price
        string exit_reason
        float realized_pnl
        float return_pct
        int hold_days
        string notes
        bool allow_regime_override
        datetime created_at
    }

    EQUITY_SNAPSHOTS {
        int id PK
        string account
        date snapshot_date
        float cash
        float holdings_value
        float total_equity
        int open_positions_count
        float realized_pnl_cum
        float breadth_pct
        datetime updated_at
    }

    SCHEMA_META {
        string key PK
    }
```

---

## 2. Table Definitions & Validation Rules

### A. `portfolio_config` (`account` ∈ `{"auto", "momentum", "manual"}`)
Three physical rows seeded on startup via `ensure_portfolio_config`:

| Field | `auto` (Inside Bar ₹5L) | `momentum` (Weekly Momentum ₹5L) | `manual` (Kiran's Manual ₹5L) | Validation |
|---|---|---|---|---|
| `initial_capital` | `500000.0` | `500000.0` | `500000.0` | `> 0` |
| `max_slots` | `10` | `20` | `10` | `1..50` |
| `exit_mode` | `"fixed"` | `"trailing_sl"` | `"fixed"` | `"fixed"` \| `"trailing_sl"` |
| `target_pct` | `20.0` | `0.0` | `20.0` | `>= 0` |
| `sl_pct` | `10.0` | `20.0` | `10.0` | `> 0` and `< 100` |
| `trail_pct` | `NULL` | `20.0` | `NULL` | nullable `0..100` |
| `min_breadth_pct` | `0.0` | `0.0` | `0.0` | `0..100` (`<= 0` disables gate) |
| `min_turnover_cr` | `5.0` | `5.0` | `5.0` | `>= 0` |
| `auto_trade_enabled` | `True` | `True` | `False` | `bool` |
| `max_buys_per_day` | `3` | `5` *(4-week stagger)* | `3` | `1..50` |
| `max_gap_up_pct` | `2.0` | `5.0` | `2.0` | `0.0..50.0` |

### B. `scan_runs` & `scan_signals`
- **Composite Unique Constraint**: `uq_scan_strategy_date` on `(strategy, bar_date)`, where `strategy` ∈ `{"inside_bar", "momentum"}`.
- `regime_status`: `"BULLISH"` when `min_breadth_pct <= 0` or `breadth_pct > min_breadth_pct`, else `"BEARISH"`.
- `scan_signals.target_price`: nullable (`NULL` for Momentum Leaderboard entries, which use `days_to_breakout=0`, `color_pattern="MOM"`, `mother_high=entry_price`, `mother_low=sl_price`, `breakout_pct=0.0`).

### C. `paper_trades`
- Scoped by `account` ∈ `{"auto", "momentum", "manual"}`. Virtual `"combined"` queries aggregate `account IN ("auto", "momentum")`.
- **State Machine**: `OPEN` -> `CLOSED`.
- **Exit Modes**:
  - `"fixed"`: Conservative order `SL_GAP` -> `TARGET_GAP` -> `SL` -> `TARGET` on bars strictly `> entry_date`.
  - `"trailing_sl"`: Chronological daily evaluation on bars strictly `> (last_trail_bar_date or entry_date)`. Uses prior `peak_price * (1 - trail_pct / 100)` (`TRAIL_SL_GAP` on `Open <= trail_sl`, `TRAIL_SL` on `Low <= trail_sl`), then updates `peak_price = max(peak_price, High)`, `sl_price`, and `last_trail_bar_date`.
- `exit_reason` ∈ `{"TARGET", "TARGET_GAP", "SL", "SL_GAP", "TRAIL_SL", "TRAIL_SL_GAP", "MANUAL"}`.
- **Entry Invariants** (unless `allow_regime_override=True`):
  - Symbol not already `OPEN` in the **same** `account` (`409 Conflict`).
  - Open count in `account` `< config.max_slots`.
  - `invested_amount <= available_cash` of `account`.
  - When `config.min_breadth_pct > 0`, latest `scan_run.breadth_pct > config.min_breadth_pct`.

### D. `equity_snapshots` & `schema_meta`
- `equity_snapshots`: Composite unique constraint `uq_equity_account_date` on `(account, snapshot_date)`. Combined (`"combined"`) curve merges `"auto"` and `"momentum"` by forward-filling latest known snapshot on union of dates.
- **Dynamic Slot Sizing**: `round(max(0, min(available_cash, mtm_equity / max_slots)), 2)`.
- `schema_meta`: Records one-time data migrations (e.g. `breadth_gate_off_v1` for updating legacy `40.0 -> 0.0` defaults once without overriding future user config edits).
