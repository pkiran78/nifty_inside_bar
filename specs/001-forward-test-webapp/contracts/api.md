# REST API Contract: Nifty 500 Inside Bar Forward-Test Backend

**Base URL**: `/api`  
**Auth (Write Endpoints Only)**: `Authorization: Bearer <token>` (from `POST /api/auth/login`) **or** `X-Write-Key: <APP_WRITE_KEY>` *(for automated cron triggers; returns `401 Unauthorized` if missing/invalid when auth is configured)*.

---

## 1. Health & Auth

### `GET /api/health`
Returns service health, DB connectivity, and latest scan date.
```json
{
  "status": "ok",
  "database": "connected",
  "latest_scan_date": "2026-12-04",
  "scheduler_enabled": true
}
```

### `POST /api/auth/login` & `GET /api/auth/status`
Validates `{ "username": "...", "password": "..." }` against `AUTH_USERNAME` / `AUTH_PASSWORD` and returns `{ "access_token": "...", "token_type": "bearer", "username": "...", "expires_at": ... }`.

---

## 2. Screener & Quotes

### `GET /api/screener/latest`
Returns the latest persisted `ScanRun`, ranked `buy_signals`, ranked `watchlist`, and live dynamic `suggested_qty` & `already_held` flags scoped to `?account=manual|auto` (default `manual` so Screener `Paper Buy` checks Kiran's Portfolio).
- Query params: `include_live_quotes: bool = true`, `account: str = "manual"` (`auto` | `manual`)

```json
{
  "scan": {
    "id": 12,
    "bar_date": "2026-12-04",
    "ran_at": "2026-12-05T10:35:42Z",
    "breadth_pct": 55.0,
    "above_sma50_count": 187,
    "total_valid_count": 340,
    "regime_status": "BULLISH",
    "buy_count": 8,
    "watchlist_count": 27,
    "status": "COMPLETED"
  },
  "slot_allocation": 50000.0,
  "buy_signals": [
    {
      "id": 101,
      "rank": 1,
      "symbol": "LAURUSLABS",
      "company_name": "Laurus Labs Ltd.",
      "industry": "Healthcare",
      "setup_date": "2026-12-03",
      "days_to_breakout": 1,
      "color_pattern": "G-R-G",
      "entry_price": 2592.0,
      "live_cmp": 2592.0,
      "target_price": 3110.4,
      "sl_price": 2332.8,
      "suggested_qty": 19,
      "mom_6m_pct": 85.9,
      "avg_turnover_cr": 627.23,
      "dist_above_sma50_pct": 16.77,
      "already_held": false
    }
  ],
  "watchlist": [
    {
      "id": 201,
      "rank": 1,
      "symbol": "WELSPUNLIV",
      "company_name": "Welspun Living Ltd.",
      "setup_date": "2026-12-02",
      "days_left": 1,
      "last_close": 283.9,
      "live_cmp": 283.9,
      "trigger_above": 293.15,
      "pct_to_trigger_pct": 3.26,
      "invalidation_below": 277.5,
      "mom_6m_pct": 95.03,
      "avg_turnover_cr": 163.58,
      "dist_above_sma50_pct": 17.28,
      "compression_ratio": 0.68
    }
  ]
}
```

### `GET /api/screener/history`
Returns recent scan runs (`limit=30`) for Regime/Breadth audit trail.

### `POST /api/scan/run` *(Auth Required)*
Triggers a fresh EOD Nifty 500 download & scan, saves `ScanRun` + child signals/watchlist, runs EOD exit checks on open positions, and records today's `EquitySnapshot`.
- Request body: `{ "force": false, "period": "2y" }`
- Response (`200` or `202`): Latest `ScanRun` summary.

---

## 3. Portfolio & Paper Trades

### `GET /api/dashboard`
- Query param: `account: str = "auto"` (`auto` | `manual`)
Returns full executive summary for the requested account (`PortfolioConfig`, Cash, Deployed Cost, Realized P&L, Unrealized P&L, MTM Equity, Cumulative Return %, Active Slots Used/Max, Next Trade Allocation, Win Rate %, Latest Scan summary).

### `GET /api/trades`
- Query params: `account` (`auto` | `manual`), `status` (`OPEN` | `CLOSED` | `ALL`), `year` (`int`), `month` (`YYYY-MM`), `symbol` (`str`).
- Returns trades list; `OPEN` trades include live `live_cmp`, `current_value`, `unrealized_pnl`, `unrealized_pct`, `dist_to_target_pct`, `dist_to_sl_pct`, and `action_alert` (`TARGET HIT` | `SL HIT` | `HOLD`).

### `POST /api/trades/buy` *(Auth Required)*
Opens a new paper position in `account` (`"auto"` or `"manual"`).
```json
{
  "account": "manual",
  "symbol": "LAURUSLABS",
  "entry_date": "2026-12-04",
  "entry_price": 2592.0,
  "qty": 19,
  "scan_signal_id": 101,
  "notes": "Rank #1 breakout",
  "allow_regime_override": false
}
```
- Validation rules (unless `allow_regime_override=true`):
  - Symbol not already `OPEN` (`409 Conflict`)
  - Open trades `< max_slots` (`400 Bad Request`)
  - `entry_price * qty <= available_cash` (`400 Bad Request`)
  - Latest regime is `BULLISH` (`400 Bad Request`)

### `POST /api/trades/{trade_id}/close` *(Auth Required)*
Manually closes an open paper trade.
```json
{
  "exit_date": "2026-12-18",
  "exit_price": 3110.4,
  "exit_reason": "TARGET",
  "notes": "Booked +20% target"
}
```

### `DELETE /api/trades/{trade_id}` *(Auth Required)*
Deletes an erroneous trade entry (audit/cleanup).

### `POST /api/trades/process-eod-exits` *(Auth Required)*
Query param: `account: str = "auto"` (`auto` | `manual`). Evaluates `OPEN` trades in that account against OHLC daily bars strictly `> entry_date` using conservative priority (`SL_GAP` -> `TARGET_GAP` -> `SL` -> `TARGET`) and closes hit positions.

### `POST /api/trades/auto-buy` *(Auth Required)*
Runs automatically at `09:25 AM IST` (`03:55 UTC`) Mon–Fri (or manually via `?ignore_disabled=true`). Reads yesterday's `ScanRun` signals ordered by `Rank`, checks `BULLISH` regime (`> 40%`), fetches today's live morning `Open` (skipping NSE holidays), filters `Gap <= max_gap_up_pct` (`+2.0%`), and buys up to `max_buys_per_day` (`3`) new positions into `account="auto"`.

### `GET /api/portfolio/config` & `PATCH /api/portfolio/config` *(PATCH Auth Required)*
Query param: `account: str = "auto"` (`auto` | `manual`). Reads or updates `initial_capital`, `max_slots`, `target_pct`, `sl_pct`, `min_breadth_pct`, `min_turnover_cr`, `auto_trade_enabled`, `max_buys_per_day`, and `max_gap_up_pct`.

---

## 4. Analytics (MoM, YoY, Equity Curve — All support `?account=auto|manual`)

### `GET /api/analytics/summary`
Returns overall forward-test KPIs alongside the 10-year historical benchmark reference (`29.81%` CAGR, `49.66%` WR, `-24.75%` Max DD, `590` closed trades).

### `GET /api/analytics/monthly`
Returns **Month-by-Month (`YYYY-MM`)** performance rows:
`[{ "month": "2026-12", "closed_trades": 4, "wins": 3, "losses": 1, "win_rate_pct": 75.0, "avg_return_pct": 12.5, "realized_pnl": 25000.0, "monthly_return_pct": 5.0 }]`

### `GET /api/analytics/yearly`
Returns **Year-on-Year (`YYYY`)** performance rows:
`[{ "year": 2026, "closed_trades": 4, "wins": 3, "losses": 1, "win_rate_pct": 75.0, "avg_return_pct": 12.5, "realized_pnl": 25000.0, "annual_return_pct": 5.0, "max_drawdown_pct": -3.2 }]`

### `GET /api/analytics/equity-curve`
Returns chronological `EquitySnapshot` points (`date`, `total_equity`, `cash`, `holdings_value`, `drawdown_pct`, `open_positions_count`, `breadth_pct`).

### `GET /api/trades/export.csv`
Streams Closed Trades (or filtered Open/All trades) as downloadable CSV.
