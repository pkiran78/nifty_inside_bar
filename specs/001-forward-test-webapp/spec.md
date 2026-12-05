# Feature Specification: Nifty 500 Inside Bar Screener & Forward-Testing Web App

**Feature Directory**: `specs/001-forward-test-webapp`  
**Created**: 2026-12-05  
**Status**: Implemented & Verified  
**Input**: Web-based application to display daily Nifty 500 Inside Bar screener signals and track forward testing across an automated 9:25 AM bot (`Auto Bot ₹5L`) and a separate manual ledger (`Kiran's Portfolio`), with Month-by-Month and Year-on-Year performance analytics, Black & Orange UI with theme toggle, and Username/Password login for mutations, using FastAPI (Railway) + React (Vercel).

---

## User Scenarios & Testing *(mandatory)*

### User Story 1 — Daily Screener & Market Regime View (Priority: P1)

As a swing trader, I want to open a mobile-friendly web page after NSE market close (`3:30–4:05 PM IST`) without sitting at my computer, immediately see whether the Nifty 500 Market Regime is **BULLISH (`Market Breadth > 40%`)** or **BEARISH / RISK-OFF**, and review today's ranked **Buy Signals** and **Pending Watchlist** setups.

**Why this priority**: Without reliable daily screener visibility and Market Breadth gating, no forward-testing trades can be selected according to strategy rules.

**Independent Test**: Open the web app after a completed scheduled scan (or trigger a manual refresh while signed in) and verify it displays latest bar date, Market Breadth %, Regime badge, ranked Buy Signals (`Rank 1..N` by `Mom_6M_%`), exact `Entry_Price`, `Target_20pct`, `SL_10pct`, dynamically computed `Qty_Per_Slot`, and Watchlist Pending items without requiring local script execution.

**Acceptance Scenarios**:

1. **Given** the latest NSE trading bar has `Market_Breadth_50_% > 40.0%`, **When** I load the Screener view, **Then** the Regime banner shows `BULLISH — NEW ENTRIES ALLOWED` along with the exact `%` and `[above/total > 50-SMA]` counts, and lists today's qualifying breakouts sorted by `Rank` (`Mom_6M_%` descending).
2. **Given** `Market_Breadth_50_% <= 40.0%`, **When** I load the Screener view, **Then** the Regime banner shows `BEARISH / RISK-OFF — HOLD CASH`, `Buy Signals Today` shows `0` entries allowed, and `Watchlist Pending` continues showing tightening setups for monitoring.
3. **Given** new market data is available after NSE close, **When** the daily EOD job runs (scheduled Mon–Fri `4:05 PM IST` or manual `Refresh EOD Scan`), **Then** the latest scan snapshot is persisted and immediately visible on reload.

---

### User Story 2 — Dual ₹5,00,000 Portfolios: Auto Bot (9:25 AM Open) & Kiran's Manual Portfolio (Priority: P2)

As a trader forward-testing the strategy with `₹5,00,000` starting capital per ledger, I want **two completely isolated portfolios**:
1. **`Auto Bot ₹5L` (`account="auto"`)**: Automatically buys up to **3 top-ranked signals per day** at **9:25 AM IST Morning Open** when `Market Breadth > 40%` and morning `Open` gap is `<= +2.0%` vs yesterday's `Breakout_Close`, and automatically processes conservative Target/SL exits at `4:05 PM IST`.
2. **`Kiran's Portfolio` (`account="manual"`)**: Lets me manually log paper buys directly from ranked Screener signals (`Paper Buy`) or via `Manual Paper Buy`, track live unrealized P&L and `TARGET HIT` / `SL HIT` alerts, and close trades manually or via EOD checks without colliding with the Auto Bot's slots or duplicate rules.

**Why this priority**: Tracking an automated baseline (`9:25 AM` rule-based bot) alongside a personal manual discretionary/paper ledger lets me evaluate real-world execution vs pure systematic rules independently.

**Independent Test**: Buy `LAURUSLABS` in `account="auto"` and verify `GET /api/screener/latest?account=manual` still marks `already_held = false` and allows buying `LAURUSLABS` in `Kiran's Portfolio`; trigger `auto_buy_next_open` with a mock `+4.5%` gap-up on Rank #2 and verify Rank #2 is skipped while up to 3 remaining qualifying signals fill.

**Acceptance Scenarios**:

1. **Given** initial capital `₹5,00,000`, `0` open trades in `Kiran's Portfolio`, and a Rank #1 signal `LAURUSLABS` at `₹2,592.00`, **When** I execute a Paper Buy in `Kiran's Portfolio`, **Then** allocation is `min(Cash, MTM_Equity / 10) = ₹50,000`, `Qty = 19`, `Target = ₹3,110.40`, `SL = ₹2,332.80`, Cash reduces by `₹49,248.00`, and `1/10` manual slots are used while `Auto Bot` retains `₹5,00,000` cash.
2. **Given** `10/10` slots are filled OR the ticker is already `OPEN` in the **same** account, **When** I submit another buy without `allow_regime_override=true`, **Then** the system rejects duplicate buys (`409 Conflict`) or over-capacity/insufficient-cash/Risk-Off buys (`400 Bad Request`).
3. **Given** yesterday's `ScanRun` has `5` ranked signals and `09:25 AM IST` opens show Rank #2 gapping `+4.5%` (`> +2.0%`), **When** `auto_buy_next_open` executes, **Then** Rank #2 is skipped, `Rank #1, #3, #4` (`<= +2.0%` gap) are bought (`max_buys_per_day = 3`), and a second call the same day opens `0` additional trades (idempotent).
4. **Given** prior open trades and new daily OHLC bars at EOD, **When** `Auto-Check EOD Exits` runs, **Then** exits resolve strictly in conservative order (`Open <= SL` -> `Open >= Target` -> `Low <= SL` -> `High >= Target`) strictly on bars `> entry_date`.

---

### User Story 3 — Month-by-Month & Year-on-Year Analytics (Priority: P3)

As a strategy evaluator, I want to inspect forward-test performance broken down **Month-by-Month (`YYYY-MM`)** and **Year-on-Year (`YYYY`)** alongside an interactive equity curve, with an **Account Switcher** (`Auto Bot ₹5L` vs `Kiran's Portfolio`) so I can track each account against the 10-year benchmark (`29.81%` CAGR, `49.66%` win rate, `9/10` positive years).

**Why this priority**: Aggregated monthly and yearly rollups allow side-by-side comparison of automated vs manual execution over time.

**Independent Test**: Seed closed trades in both accounts across months/years, switch between `auto` and `manual` in Analytics, and verify Month-by-Month, Year-on-Year, Equity Curve, and CSV exports reconcile accurately per account.

**Acceptance Scenarios**:

1. **Given** closed trades exist across multiple months and years, **When** I select `Auto Bot ₹5L` or `Kiran's Portfolio` on the Analytics tab, **Then** Month-by-Month, Year-on-Year, Equity Curve, KPI cards, and CSV download reflect only that account's trades.
2. **Given** zero closed trades exist in an account, **When** I inspect Analytics, **Then** all KPIs and charts render cleanly (`0%`, empty chart states, no division errors).

---

### User Story 4 — Fail-Closed Owner Authentication, Theme & Configurable Rules (Priority: P4)

As the owner hosting the frontend publicly on Vercel and backend on Railway, I want anyone opening the link to view the Screener and Analytics in read-only mode, while immediately prompting a **Trader Sign In (Username + Password)** modal whenever a logged-out user clicks **Paper Buy**, **Close**, **Delete**, **Run Scan**, **Run 9:25 Auto-Buy**, **Auto-Check EOD Exits**, or **Save Rules**, and letting me toggle between **Black & Orange** dark theme and **Light & Orange** theme.

**Why this priority**: Protects paper trade ledgers and Yahoo Finance scan endpoints from anonymous mutations while providing fast read access and clean UX.

**Independent Test**: Click `Paper Buy` while logged out -> `LoginModal` opens immediately; `POST /api/trades/buy` without auth returns `401`; logging in with `AUTH_USERNAME`/`AUTH_PASSWORD` issues an HMAC-signed Bearer token (`7`-day TTL) allowing mutations; `X-Write-Key` remains valid for automated cron jobs.

**Acceptance Scenarios**:

1. **Given** the user is signed out, **When** they click `Paper Buy`, `Manual Paper Buy`, `Close`, or `Refresh EOD Scan`, **Then** `LoginModal` opens immediately; submitting invalid credentials returns `401` and valid credentials store the Bearer session for `7` days.
2. **Given** `AUTH_PASSWORD` and `APP_WRITE_KEY` are both empty on a misconfigured server, **When** any write request arrives, **Then** the backend fails closed (`401` on write endpoints, `503` on `/api/auth/login`).
3. **Given** the top-right theme toggle, **When** clicked, **Then** the UI switches between default **Black & Orange** (`dark`) and **Light & Orange** (`light`) persisted in `localStorage`.

---

### Edge Cases

- **NSE Holidays / Pre-Open**: `_fetch_todays_open_prices()` checks that each Yahoo Finance bar date equals `trade_date`; on NSE holidays, empty opens skip `9:25 AM` auto-buys cleanly (`0` trades opened).
- **Partial Trailing Trading Day**: `trim_sparse_trailing_bars()` drops trailing rows below `25%` of median active tickers so Market Breadth and Inside Bars are never computed on partial data.
- **Same-Day Re-Runs (Idempotency)**: `ScanRun` upserts by `bar_date`, `EquitySnapshot` upserts by `(account, snapshot_date)`, and `auto_buy_next_open` counts existing `entry_date == trade_date` trades in `account="auto"` so re-running never exceeds `max_buys_per_day`.
- **Same-Bar Target & SL Collision**: Conservative exit resolution triggers `SL` before `Target` strictly on bars after `entry_date`.
- **Railway Container Ephemeral Disk**: PostgreSQL (`DATABASE_URL`) persists all trades, scans, configs, and snapshots across deploys; local development loads `.env` from repository root with SQLite fallback.

---

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001 (Universe & Ingestion)**: Load Nifty 500 symbols (`data/nifty500_symbols.csv` with NSE fallback), fetch `1d` `auto_adjust=False` OHLCV via `yfinance`, and trim sparse trailing bars (`< 25%` median active tickers).
- **FR-002 (Market Regime Gate)**: Compute `Market_Breadth_50_% = count(Close > SMA_50) / count(valid Close & SMA_50) * 100` on the latest completed bar; block new entries when `<= min_breadth_pct` (default `40.0%`).
- **FR-003 (Inside Bar & Breakout Detection)**: Replicate `inside_bar_breakout.py` (`High[t] < High[t-1]`, `Low[t] > Low[t-1]`, `Volume[t] > 100,000`, `Close[t] > 100`, `1–3` day breakout `Close > Mother_High` before `Low < Mother_Low`, deduplicated per `(Breakout_Date, Symbol)`).
- **FR-004 (Stock Filters & Momentum Ranking)**: Filter to `Close > SMA_50`, 20d avg turnover `> ₹5 Cr`, valid `Mom_6M_%` (`126` bars), allow all colors, and rank Buy Signals & Watchlist by `Mom_6M_%` descending (`Rank 1..N`).
- **FR-005 (Dual Account Sizing & Isolation)**: Isolate `account="auto"` (`Auto Bot ₹5L`) and `account="manual"` (`Kiran's Portfolio`), each defaulting to `₹5,00,000` initial capital, `10` slots, `+20%` Target, `-10%` SL, and `Allocation = min(Available_Cash, MTM_Equity / Max_Slots)`.
- **FR-006 (Morning Auto-Buy Scheduler)**: At `09:25 IST` (`03:55 UTC`) Mon–Fri when `auto_trade_enabled=true`, auto-buy up to `max_buys_per_day` (`3`) ranked signals from yesterday's scan into `account="auto"` where today's `Open` satisfies `Gap <= max_gap_up_pct` (`+2.0%`), skipping holidays.
- **FR-007 (Manual Trade Lifecycle & Conservative Exits)**: Support opening, closing, deleting, and `process_eod_exits` per account (`SL_GAP -> TARGET_GAP -> SL -> TARGET` strictly after `entry_date`).
- **FR-008 (Persistent Scan Snapshots & EOD Scheduler)**: Persist `scan_runs`, `scan_signals`, and `scan_watchlist` to DB; run automated `16:05 IST` (`10:35 UTC`) Mon–Fri scan + auto-bot EOD exits + equity snapshots for both accounts.
- **FR-009 (Live Quote Cache)**: Cache `yfinance` prices (`TTL = 60s`) for open & watchlist symbols to display live CMP, Unrealized P&L, `Live Gap %`, and `TARGET HIT` / `SL HIT` alerts.
- **FR-010 (Per-Account Analytics & CSV Export)**: Expose Summary KPIs (with 10Y benchmark), Month-by-Month (`YYYY-MM`), Year-on-Year (`YYYY`), Equity Curve, and filtered CSV export per `account`.
- **FR-011 (Fail-Closed Auth & Login)**: Protect all mutating routes fail-closed (`401`) requiring either a valid `Authorization: Bearer <token>` (issued by `POST /api/auth/login` against `AUTH_USERNAME` / `AUTH_PASSWORD`) or `X-Write-Key` (`APP_WRITE_KEY` for cron); prompt `LoginModal` immediately in the UI on trade actions when signed out.
- **FR-012 (Theme & UI Controls)**: Default to Obsidian Black + Vibrant Orange dark theme with a top-bar toggle switching cleanly to Light + Orange (`localStorage` persisted).

---

## Success Criteria *(mandatory)*

- **SC-001**: Opening Vercel UI loads Dashboard and latest Screener in `< 1.0s` (`p95`) from persisted PostgreSQL snapshots.
- **SC-002**: Screener output matches `python best_bullish_screener.py` 100% (`breadth_pct`, `regime_status`, `buy_count`, `watchlist_count`, `Rank` order).
- **SC-003**: Complete isolation between `Auto Bot ₹5L` and `Kiran's Portfolio` (cash, slots, duplicate ticker check, `already_held`, equity snapshots, MoM/YoY analytics, and CSV exports).
- **SC-004**: Unauthenticated write requests return `401` even if env credentials are omitted (fail-closed), while valid Bearer tokens and `X-Write-Key` succeed (`200`/`201`).
- **SC-005**: `Auto-Buy` respects `Gap <= +2.0%`, `Max 3/day`, Risk-Off blocking, NSE holiday skipping, and same-day idempotency.

---

## Assumptions

- Single owner account (`AUTH_USERNAME` / `AUTH_PASSWORD`) manages both the automated forward-test ledger and Kiran's manual paper trading ledger; public read access (`GET`) is intentional for viewing Screener/Analytics without login.
- Cash-settled INR delivery paper fills (`₹0` brokerage/slippage parity with the 10-year benchmark).
