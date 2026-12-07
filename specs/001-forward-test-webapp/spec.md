# Feature Specification: Nifty 500 Dual-Strategy Forward-Testing Web App (₹10L Blend + Manual Ledger)

**Feature Directory**: `specs/001-forward-test-webapp`  
**Created**: 2026-12-05  
**Updated**: 2026-12-07 (v2 — Dual-Strategy ₹10L Blend, Staggered Weekly Momentum, 1y Async Scan & Breadth Gate OFF)  
**Status**: Implemented & Verified  
**Input**: Web-based application hosted on **Render (FastAPI Docker) + Neon PostgreSQL + Vercel (React + TypeScript) + GitHub Actions** displaying dual Nifty 500 screeners (**Inside Bar** & **Weekly Momentum Leaderboard**) and tracking forward testing across two `₹5,00,000` automated strategy sleeves (**Combined `₹10L` Blend**) plus **Kiran's Portfolio (`₹5L` Manual)**, with Month-by-Month and Year-on-Year analytics, Obsidian Black & Orange theme toggle, and fail-closed Username/Password + `X-Write-Key` authentication.

---

## User Scenarios & Testing *(mandatory)*

### User Story 1 — Dual Daily Screeners & Regime Visibility (Priority: P1)

As a swing/momentum trader, I want to open a mobile-friendly web page after NSE market close (`3:30–4:05 PM IST`) and review **two dedicated Nifty 500 screeners** without running local Python scripts:
1. **Inside Bar Screener (`strategy="inside_bar"`)**: Daily 1–3 day Inside Bar breakouts above `Mother_High` (`Close > 50-SMA`, `Close > ₹100`, `Volume > 100k`, `20d Turnover > ₹5 Cr`), ranked by `Mom_6M_%` descending, plus **Pending Watchlist** setups.
2. **Momentum Leaderboard (`strategy="momentum"`)**: Top 40 liquid Nifty 500 stocks above their `50-SMA` (`Close > ₹100`, `Volume > 100k`, `20d Turnover > ₹5 Cr`), ranked by `Mom_6M_%` descending, displaying an initial `20%` Trailing SL (`Close * 0.80`).

**Trend Gate Rule (`min_breadth_pct = 0.0` default)**:
- Over the 15-year NSE Bhavcopy Dynamic Top-500 test, disabling the global `40%` Market Breadth cutoff (`min_breadth_pct = 0.0`) and relying naturally on each stock's own `Close > 50-SMA` filter raises the 50/50 Blend CAGR from `17.39% → 21.19%` (`-27.20%` Max DD). Market Breadth (`% > 50-SMA`) remains prominently displayed in the banner and `min_breadth_pct` remains configurable in Settings (`> 0` re-enables Risk-Off gating).

**Independent Test**: Open either **Inside Bar Screener** or **Momentum Leaderboard**, trigger **Run EOD Scan** (`POST /api/scan/start` + polling `GET /api/scan/status` with `1y` window and `strategy="all"`), and verify both strategies persist independent `(strategy, bar_date)` `ScanRun` snapshots with ranked signals and dynamic `suggested_qty`.

**Acceptance Scenarios**:

1. **Given** `min_breadth_pct = 0.0` (default) or `breadth_pct > min_breadth_pct`, **When** I load Inside Bar or Momentum Screener, **Then** the Regime banner shows `BULLISH — NEW ENTRIES ALLOWED`, exact Market Breadth % (`[above/total > 50-SMA]`), and ranked signals sorted by `Mom_6M_%` descending.
2. **Given** a user configures `min_breadth_pct > 0` (e.g. `40.0%`) and `breadth_pct <= min_breadth_pct`, **When** a scan runs, **Then** `regime_status` is `BEARISH`, Buy Signals / Momentum Leaderboard show `0` allowed entries, while Watchlist continues showing pending setups.
3. **Given** cloud deployment on Render Free Tier (`~100s` ingress limit), **When** a scan runs via UI or GitHub Actions, **Then** `POST /api/scan/start` dispatches the `1y` scan in a background worker and callers poll `GET /api/scan/status` cleanly without HTTP proxy timeouts.

---

### User Story 2 — Dual ₹5,00,000 Strategy Sleeves (`₹10L` Combined) & Kiran's Manual Portfolio (Priority: P2)

As a trader forward-testing a **`₹10,00,000` 50/50 All-Weather Blend** alongside discretionary manual trades, I want **three isolated physical portfolios** plus one **Combined `₹10L` Bot aggregate view**:
1. **`Inside Bar Bot ₹5L` (`account="auto"`)**: `₹5,00,000`, **`10` slots** (`10%` equity/trade), fixed `+20%` Target / `-10%` SL, Mon–Fri `9:25 AM IST` auto-buy (`max_buys_per_day = 3`, `max_gap_up_pct = 2.0%`), EOD conservative exits (`SL_GAP -> TARGET_GAP -> SL -> TARGET`), **manual Buy/Close also allowed**.
2. **`Weekly Momentum ₹5L` (`account="momentum"`)**: `₹5,00,000`, **`20` slots** (`5%` equity/trade), `exit_mode="trailing_sl"` (`20%` Trailing SL, no fixed target), **Mondays-only `9:25 AM IST`** auto-buy from Friday scan (`max_buys_per_day = 5` to stagger 20-slot deployment across 4 Mondays, `max_gap_up_pct = 5.0%`), chronological EOD `peak_price` ratcheting (`TRAIL_SL_GAP -> TRAIL_SL`), **manual Buy/Close also allowed**.
3. **`Combined ₹10L` (`account="combined"`, read/analytics view)**: Aggregates `"auto"` + `"momentum"` (`₹10,00,000` initial capital, `30` combined slots) while completely excluding `"manual"`.
4. **`Kiran's Portfolio` (`account="manual"`)**: Independent `₹5,00,000` discretionary manual paper ledger (`auto_trade_enabled = False`) supporting manual Buy/Close/EOD Exit checks without colliding with either strategy sleeve.

**Independent Test**: Open `PERSISTENT` in `account="momentum"` (`exit_mode="trailing_sl"`, `trail_pct=20.0`), feed bars (`High=1500` -> `peak_price=1500`, `sl_price=1200`; next day `Low=1190`), confirm `process_eod_exits` closes at `1200.0` (`TRAIL_SL`) without lookahead; verify Tuesday scheduled `auto_buy_next_open(account="momentum")` skips (`Mondays only`) while Monday buys up to `5` signals within `+5.0%` gap; verify `GET /api/dashboard?account=combined` excludes `"manual"`.

**Acceptance Scenarios**:

1. **Given** an `OPEN` trailing-SL trade (`entry_price=1000`, `trail_pct=20.0`), **When** Day+1 hits `High=1500` (`Open/Low > 800`), **Then** `peak_price` ratchets to `1500.0`, `sl_price` updates to `1200.0`, and `last_trail_bar_date` records Day+1 so re-running EOD exits is strictly idempotent.
2. **Given** `account="momentum"` has `max_buys_per_day=5`, `max_gap_up_pct=5.0`, and Friday signals, **When** scheduled auto-buy runs on **Monday** (`9:25 AM IST`), **Then** stocks gapping `> +5.0%` are skipped, already-open or same-day exited stocks are skipped (`Exited today (no same-day rebuy)`), and at most `5` ranked positions open. On **Tue–Fri**, scheduled `auto_buy_next_open(account="momentum", ignore_disabled=False)` returns `opened_count=0`.
3. **Given** open positions in `"auto"` and `"momentum"` plus trades in `"manual"`, **When** querying `account="combined"` on `/api/dashboard`, `/api/trades`, or `/api/analytics/*`, **Then** only `"auto"` + `"momentum"` cash, holdings, equity snapshots, and closed trades are aggregated (`initial_capital = 1,000,000.0`).

---

### User Story 3 — Per-Sleeve & Combined 10L Month-by-Month / Year-on-Year Analytics (Priority: P3)

As a strategy evaluator, I want Month-by-Month (`YYYY-MM`), Year-on-Year (`YYYY`), Equity Curve, Drawdown %, and CSV export across **`Combined ₹10L` (`combined`)**, **`Inside Bar ₹5L` (`auto`)**, **`Weekly Momentum ₹5L` (`momentum`)**, and **`Kiran's Portfolio` (`manual`)**, benchmarked against the verified **15-year NSE Bhavcopy Dynamic Top-500 (`2011–2026`, `10 bps/side` slippage, Breadth Gate OFF)** results:
- **Combined 50/50 Blend (`₹10L`)**: `21.19%` Net CAGR, `-27.20%` Max DD, `12/15` positive years, `43.40%` WR (`1,894` closed trades).
- **Inside Bar (`₹5L`)**: `20.17%` Net CAGR, `-26.27%` Max DD, `11/15` positive years, `44.63%` WR (`968` closed trades).
- **Weekly Momentum (`₹5L`)**: `22.10%` Net CAGR, `-32.10%` Max DD, `12/15` positive years, `42.12%` WR (`926` closed trades).

**Independent Test**: Seed closed trades and snapshots across `auto`, `momentum`, and `manual`, verify `/api/analytics/summary?account=combined` and `/api/analytics/equity-curve?account=combined` align with `(auto + momentum)` on union of snapshot dates while excluding `manual`.

---

### User Story 4 — Fail-Closed Owner Authentication, Theme & Configurable Rules (Priority: P4)

Unchanged security model: public read (`GET`) access on Screener/Portfolio/Analytics, fail-closed (`401`) on all mutations (`POST`, `PATCH`, `DELETE`) without valid `Authorization: Bearer <token>` (7-day HMAC-SHA256 from `POST /api/auth/login`) or `X-Write-Key` (`APP_WRITE_KEY`), Obsidian Black & Orange default dark theme + Light toggle, and live `SettingsKeyModal` editor per physical account (`auto`, `momentum`, `manual`) covering `exit_mode`, `trail_pct`, `max_buys_per_day`, `max_gap_up_pct`, and `min_breadth_pct`.

---

### Edge Cases

- **NSE Holidays / Pre-Open**: `_fetch_todays_open_prices()` verifies bar date `== trade_date`; empty opens skip auto-buy cleanly (`0` trades).
- **Partial Trailing Trading Day**: `trim_sparse_trailing_bars()` drops trailing bars with `< 25%` median active tickers.
- **v1 -> v2 & Breadth Migration Idempotency**: `ensure_schema_migrations()` detects v1 schemas missing `scan_runs.strategy` to recreate clean v2 tables once, and uses `schema_meta` (`breadth_gate_off_v1`) so `min_breadth_pct = 40.0 -> 0.0` migrates strictly once without overriding later user edits.
- **Render Free Tier Timeout Avoidance**: `1y` download (`chunk_size=100`) halves RAM and Yahoo round-trips, while `POST /api/scan/start` + `GET /api/scan/status` avoids Render's ~100s synchronous HTTP proxy timeout.
- **Live Trailing SL Ratchet Preview**: `enrich_trade_out()` displays live peak/trail-SL preview for UI readability while only `process_eod_exits()` mutates persisted `peak_price`, `sl_price`, and `last_trail_bar_date`.

---

## Requirements *(mandatory)*

- **FR-001 (Universe & 1y Ingestion)**: Load Nifty 500 symbols (`data/nifty500_symbols.csv`), fetch `1d` `auto_adjust=False` OHLCV via `yfinance` (`period="1y"` default, `chunk_size=100`), trim sparse trailing bars (`< 25%` median active).
- **FR-002 (Stock-Level Trend Filter & Optional Market Breadth Gate)**: Filter stocks to `Close > 50-SMA`, `Close > ₹100`, `Volume > 100k`, `20d Avg Turnover > ₹5 Cr`, valid `Mom_6M_%` (`126` bars); compute `Market_Breadth_50_%` and enforce breadth cutoff only when configured `min_breadth_pct > 0` (`0.0` default = gate OFF).
- **FR-003 (Dual Screener Execution)**: `execute_all_scans()` loads market data once and persists independent `ScanRun` rows per `(strategy, bar_date)` for `"inside_bar"` (Buy Signals + Watchlist) and `"momentum"` (Top 40 `Mom_6M_%` Leaderboard, `target_price=None`).
- **FR-004 (Async Scan Endpoints)**: Expose synchronous `POST /api/scan/run` and background `POST /api/scan/start` + `GET /api/scan/status` (`ScanStatusResponse`) plus root `GET /` health summary.
- **FR-005 (Three Physical Accounts + Combined Aggregate)**: Isolate `"auto"`, `"momentum"`, and `"manual"` in `portfolio_config`, `paper_trades`, and `equity_snapshots`, with read-only `"combined"` aggregating `"auto" + "momentum"`. Dynamic slot sizing: `alloc = min(available_cash, mtm_equity / max_slots)`.
- **FR-006 (Morning Auto-Buy Rules)**: `09:25 IST` Mon–Fri for `"auto"` (`max_buys_per_day=3`, `max_gap_up_pct=2.0%`) and **Mondays only** (`weekday() == 0`) for `"momentum"` (`max_buys_per_day=5`, `max_gap_up_pct=5.0%`, same-day rebuy blocked).
- **FR-007 (Fixed & Trailing SL EOD Exits)**: Support fixed `+20% / -10%` conservative exits (`SL_GAP -> TARGET_GAP -> SL -> TARGET`) and chronological `20%` Trailing SL (`TRAIL_SL_GAP -> TRAIL_SL`, ratcheting `peak_price` via prior High without intrabar lookahead using `last_trail_bar_date`).
- **FR-008 (Analytics, 15Y Benchmarks & CSV)**: Expose per-account and `"combined"` summary KPIs (against `BENCHMARKS_15Y`), MoM, YoY, union equity curves, and CSV exports.
- **FR-009 (Fail-Closed Auth & Theme)**: Bear token (`POST /api/auth/login`) + `X-Write-Key` fail-closed write protection + Obsidian Black & Orange / Light UI toggle.

---

## Success Criteria *(mandatory)*

- **SC-001**: All 20 automated tests across `backend/tests/` (`pytest backend/tests -v`) and frontend production build (`tsc -b && vite build`) pass cleanly.
- **SC-002**: Dual `(strategy, bar_date)` scans run reliably inside Render Free (`512 MB` RAM) via `1y` async background polling without proxy timeouts.
- **SC-003**: Complete accounting isolation among `"auto"` (`₹5L`), `"momentum"` (`₹5L`), and `"manual"` (`₹5L`), with `"combined"` (`₹10L`) accurately summing `"auto" + "momentum"` only.
- **SC-004**: Chronological trailing SL evaluation ratchets `peak_price` and `sl_price` without intrabar lookahead or duplicate processing (`last_trail_bar_date`).
