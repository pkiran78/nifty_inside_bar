# Data Model: Forward-Testing Web Application

**Feature Directory**: `specs/001-forward-test-webapp`  
**ORM**: SQLAlchemy 2.x (`PostgreSQL` in Railway production, `SQLite` in local dev)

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
        float target_pct
        float sl_pct
        float min_breadth_pct
        float min_turnover_cr
        bool auto_trade_enabled
        int max_buys_per_day
        float max_gap_up_pct
        datetime updated_at
    }

    SCAN_RUNS {
        int id PK
        date bar_date UK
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
        float target_price
        float sl_price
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
```

---

## 2. Table Definitions & Validation Rules

### A. `portfolio_config` (Per Account: `account` ∈ `{"auto", "manual"}`)
- Two rows auto-seeded on startup (`"auto"` = Automated Bot, `"manual"` = Kiran's Portfolio):
  - `account`: unique string (`"auto"` | `"manual"`)
  - `initial_capital`: `500000.0` (`> 0`)
  - `max_slots`: `10` (`1..50`)
  - `target_pct`: `20.0` (`> 0`)
  - `sl_pct`: `10.0` (`> 0` and `< 100`)
  - `min_breadth_pct`: `40.0` (`0..100`)
  - `min_turnover_cr`: `5.0` (`>= 0`)
  - `auto_trade_enabled`: `True` for `"auto"`, `False` for `"manual"`
  - `max_buys_per_day`: `3` (`1..20`)
  - `max_gap_up_pct`: `2.0` (`0.0..50.0`)

### B. `scan_runs`
- Shared universe scan per `bar_date` (unique index on `bar_date`, re-runs replace child rows atomically inside a DB transaction).
- `regime_status`: `"BULLISH"` when `breadth_pct > min_breadth_pct` else `"BEARISH"`.
- `status`: `"COMPLETED"` | `"RUNNING"` | `"FAILED"`.

### C. `paper_trades`
- Scoped by `account` (`"auto"` | `"manual"`).
- **State Machine**: `OPEN` -> `CLOSED`.
- **Entry Invariants**:
  - `qty >= 1` (`int`).
  - `invested_amount = round(entry_price * qty, 2)`.
  - Unless `allow_regime_override=True`:
    - `symbol` must not already exist with `status == 'OPEN'` in the **same** `account` (`409 Conflict`).
    - Active open count in `account` `< config.max_slots`.
    - `invested_amount <= available_cash` of `account`.
    - Latest `scan_run.breadth_pct > config.min_breadth_pct` (when scan exists).
- **Exit Invariants**:
  - `exit_date >= entry_date` (`process_eod_exits` only evaluates bars strictly `> entry_date`).
  - `exit_reason` ∈ `{"TARGET", "TARGET_GAP", "SL", "SL_GAP", "MANUAL"}`.
  - `realized_pnl = round((exit_price * qty) - invested_amount, 2)`.
  - `return_pct = round((realized_pnl / invested_amount) * 100.0, 2)`.
  - `hold_days = (exit_date - entry_date).days`.

### D. `equity_snapshots` & Aggregations
- Composite unique constraint `uq_equity_account_date` on `(account, snapshot_date)`.
- **Available Cash (`account`)**: `config.initial_capital + sum(closed.realized_pnl) - sum(open.invested_amount)`
- **MTM Equity (`account`)**: `available_cash + sum(open.qty * live_cmp)`
- **Suggested Next Slot Allocation (`account`)**: `round(max(0, min(available_cash, mtm_equity / config.max_slots)), 2)`
- **Monthly (`YYYY-MM`)** & **Yearly (`YYYY`)**: Grouped per `account` across `closed` trades and `equity_snapshots`.
