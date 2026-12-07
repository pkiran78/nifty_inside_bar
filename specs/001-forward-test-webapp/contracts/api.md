# REST API Contract: Nifty 500 Dual-Strategy Forward-Test Backend

**Base URL**: `/api` (plus root `GET /`)  
**Auth (Write Endpoints Only)**: `Authorization: Bearer <token>` (from `POST /api/auth/login`) **or** `X-Write-Key: <APP_WRITE_KEY>` *(returns `401 Unauthorized` fail-closed when auth fails or is unconfigured)*.

---

## 1. System Health & Auth

### `GET /`
Returns root metadata (`{"service": "nifty-inside-bar-api", "status": "ok", "health": "/api/health"}`) so Render root probes return `200 OK`.

### `GET /api/health`
Returns `{ "status": "ok", "database": "connected", "latest_scan_date": "2026-12-04", "scheduler_enabled": false }`.

### `POST /api/auth/login` & `GET /api/auth/status`
Validates `{ "username": "...", "password": "..." }` against `AUTH_USERNAME` / `AUTH_PASSWORD` and issues a 7-day HMAC-SHA256 Bearer token.

---

## 2. Screeners & Async Background Scans

### `GET /api/screener/latest`
- Query params:
  - `include_live_quotes: bool = true`
  - `strategy: "inside_bar" | "momentum" = "inside_bar"`
  - `account?: "auto" | "momentum" | "manual"` *(defaults to `"momentum"` when `strategy="momentum"`, else `"manual"`)*
- Returns latest `ScanRun` for that `strategy`, current `slot_allocation`, `min_breadth_pct`, ranked `buy_signals` (`target_price` is `null` for `momentum`), and `watchlist` (for `inside_bar`).

### `GET /api/screener/history`
- Query params: `strategy: "inside_bar" | "momentum" = "inside_bar"`, `limit: int = 30` (`1..250`).

### `POST /api/scan/run` *(Auth Required)*
- Request body (`ScanRunRequest`):
  `{ "force": false, "period": "1y", "use_cache": false, "strategy": "all" }` (`strategy`: `"inside_bar" | "momentum" | "all"`, `period`: `"6mo" | "1y" | "2y" | "5y" | "10y"`).
- Synchronously runs scan(s), processes EOD exits for `"auto"` & `"momentum"`, records equity snapshots for `"auto"`, `"momentum"`, & `"manual"`, and returns primary `ScanRunOut`.

### `POST /api/scan/start` *(Auth Required)* & `GET /api/scan/status`
- Non-blocking background scan endpoints designed for Render Free Tier (`~100s` proxy timeout avoidance).
- `POST /api/scan/start` accepts `ScanRunRequest` (`default period="1y", strategy="all"`), deduplicates concurrent runs via `_SCAN_LOCK`, and returns `ScanStatusResponse`:
  `{ "running": true, "status": "RUNNING", "started_at": "...", "finished_at": null, "bar_date": null, "error": null }`.
- `GET /api/scan/status` returns current/last `ScanStatusResponse` (`status`: `"IDLE" | "RUNNING" | "COMPLETED" | "FAILED"`).

---

## 3. Portfolios, Auto-Buy & Paper Trades

### `GET /api/dashboard`
- Query param: `account: "auto" | "momentum" | "manual" | "combined" = "auto"`.
- For `"combined"`, aggregates `"auto"` + `"momentum"` (`initial_capital = 1000000.0`, `max_slots = 30`, weighted `win_rate_pct`).

### `GET /api/trades` & `GET /api/trades/export.csv`
- Query params: `account: "auto" | "momentum" | "manual" | "combined" = "auto"`, `status` (`OPEN` | `CLOSED` | `ALL`), `year`, `month` (`YYYY-MM`), `symbol`.
- `OPEN` trades include live `live_cmp`, `current_value`, `unrealized_pnl`, `unrealized_pct`, `live_peak_price`, `live_trail_sl`, `dist_to_target_pct` (`null` for `trailing_sl`), `dist_to_sl_pct`, and `action_alert` (`TARGET HIT` | `SL HIT` | `TRAIL SL HIT` | `HOLD`).

### `POST /api/trades/buy` *(Auth Required)*
- Request (`PaperTradeBuyRequest`): `account: "auto" | "momentum" | "manual"`, `symbol`, `entry_date`, `entry_price`, `qty`, optional `exit_mode`, `target_price`, `sl_price`, `trail_pct`, `scan_signal_id`, `notes`, `allow_regime_override`.

### `POST /api/trades/{trade_id}/close` *(Auth Required)* & `DELETE /api/trades/{trade_id}` *(Auth Required)*
- Closes (`exit_reason`: `"TARGET" | "TARGET_GAP" | "SL" | "SL_GAP" | "TRAIL_SL" | "TRAIL_SL_GAP" | "MANUAL"`) or deletes a trade and updates the account's `EquitySnapshot`.

### `POST /api/trades/process-eod-exits` *(Auth Required)*
- Query param: `account: "auto" | "momentum" | "manual" = "auto"`.
- Evaluates `"fixed"` or `"trailing_sl"` EOD OHLC bars strictly after entry / `last_trail_bar_date`.

### `POST /api/trades/auto-buy` *(Auth Required)*
- Query params: `account: "auto" | "momentum" = "auto"`, `ignore_disabled: bool = false`.
- `"auto"`: buys Mon–Fri up to `max_buys_per_day` (`3`) from latest `inside_bar` scan where `Gap <= +2.0%`.
- `"momentum"`: scheduled `ignore_disabled=false` runs **Mondays only** (`weekday() == 0`), buys up to `max_buys_per_day` (`5`) from latest `momentum` scan where `Gap <= +5.0%`, preventing same-day rebuy.

### `GET /api/portfolio/config` & `PATCH /api/portfolio/config` *(PATCH Auth Required)*
- Query param: `account: "auto" | "momentum" | "manual" = "auto"`.
- Configures `initial_capital`, `max_slots` (`1..50`), `exit_mode`, `target_pct`, `sl_pct`, `trail_pct`, `min_breadth_pct`, `min_turnover_cr`, `auto_trade_enabled`, `max_buys_per_day` (`1..50`), `max_gap_up_pct`.

---

## 4. Analytics (`account` ∈ `{"auto", "momentum", "manual", "combined"}`)

- `GET /api/analytics/summary`: Returns live forward-test KPIs + `benchmark_10y` holding the **15-year NSE Bhavcopy benchmark** for the selected account (`auto`: `20.17%` CAGR / `-26.27%` DD; `momentum`: `22.10%` CAGR / `-32.10%` DD; `combined`: `21.19%` CAGR / `-27.20%` DD).
- `GET /api/analytics/monthly`: Chronological `YYYY-MM` rollups.
- `GET /api/analytics/yearly`: Chronological `YYYY` rollups with intra-year Max DD %.
- `GET /api/analytics/equity-curve`: Daily `EquitySnapshot` series (union forward-fill for `"combined"`).
