# Tasks: Nifty 500 Inside Bar Screener & ₹5L Forward-Testing Web App

**Input**: Design documents from `specs/001-forward-test-webapp/`  
**Prerequisites**: [`plan.md`](./plan.md), [`spec.md`](./spec.md), [`research.md`](./research.md), [`data-model.md`](./data-model.md), [`contracts/api.md`](./contracts/api.md), [`quickstart.md`](./quickstart.md)

**Format**: `- [ ] [TaskID] [P?] [Story?] Description with exact file path`  
- **[P]**: Parallelizable (independent file, no incomplete dependency)  
- **[Story]**: Maps directly to `spec.md` User Stories (`US1`..`US4`)

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Initialize `backend/` (FastAPI) and `frontend/` (React + TypeScript + Vite) workspaces and container/deployment configuration.

- [x] T001 Create `backend/` and `frontend/` directory skeleton (`backend/app/routers/`, `backend/app/services/`, `backend/tests/`, `frontend/src/api/`, `frontend/src/types/`, `frontend/src/components/`, `frontend/src/pages/`) per `specs/001-forward-test-webapp/plan.md`
- [x] T002 Create backend dependency manifest including `fastapi`, `uvicorn[standard]`, `sqlalchemy>=2.0`, `psycopg[binary]`, `pydantic-settings`, `apscheduler`, `pytest`, `httpx`, and root strategy libraries in `backend/requirements.txt`
- [x] T003 [P] Create Railway production container using repo root context (`PYTHONPATH=/app`) and startup command `uvicorn backend.app.main:app --host 0.0.0.0 --port ${PORT:-8000}` in `backend/Dockerfile` and `.dockerignore`
- [x] T004 [P] Initialize Vite + React 18 + TypeScript + Tailwind CSS + Recharts + `lucide-react` project with Vercel SPA routing (`vercel.json`) in `frontend/package.json`, `frontend/vite.config.ts`, `frontend/tailwind.config.ts`, and `frontend/vercel.json`
- [x] T005 [P] Update `.gitignore` to exclude local SQLite databases (`*.db`), `frontend/node_modules/`, `frontend/dist/`, and `.env.local` in `.gitignore`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core database schema, Pydantic contracts, owner auth middleware, FastAPI entrypoint, and typed frontend API client required by all user stories.

**⚠️ CRITICAL**: Complete this phase before beginning Phase 3+ user stories.

- [x] T006 Implement environment settings (`DATABASE_URL` with `sqlite:///./forward_test.db` local fallback, `APP_WRITE_KEY`, `CORS_ORIGINS`, `ENABLE_SCHEDULER`, `QUOTE_CACHE_TTL_SEC=60`) in `backend/app/config.py`
- [x] T007 Configure SQLAlchemy 2.x engine (`pool_pre_ping=True`), `SessionLocal`, `Base`, and `get_db()` dependency in `backend/app/database.py`
- [x] T008 Define ORM models in `backend/app/models.py` matching `data-model.md` constraints: `PortfolioConfig` (singleton `id=1`, `initial_capital=500000.0 > 0`, `max_slots=10` `1..50`, `target_pct=20.0 > 0`, `sl_pct=10.0` `> 0 and < 100`, `min_breadth_pct=40.0` `0..100`, `min_turnover_cr=5.0 >= 0`), `ScanRun` (unique `bar_date`, `regime_status` `"BULLISH"`/`"BEARISH"`, `status` `"COMPLETED"`/`"RUNNING"`/`"FAILED"`), `ScanSignal`, `ScanWatchlistItem`, `PaperTrade` (`status` `"OPEN"`/`"CLOSED"`, `exit_reason` `"TARGET"`/`"TARGET_GAP"`/`"SL"`/`"SL_GAP"`/`"MANUAL"`), and `EquitySnapshot` (unique `snapshot_date`)
- [x] T009 [P] Define Pydantic v2 request/response schemas matching `contracts/api.md` in `backend/app/schemas.py`
- [x] T010 [P] Implement constant-time `X-Write-Key` header guard (`require_write_key` dependency returning `401 Unauthorized` when `APP_WRITE_KEY` is configured and header mismatches) in `backend/app/auth.py`
- [x] T011 Implement FastAPI application skeleton with DB table auto-creation, singleton `PortfolioConfig` seeding (`id=1`), CORS middleware (`CORS_ORIGINS`), and `GET /api/health` endpoint in `backend/app/main.py`
- [x] T012 [P] Define frontend TypeScript API interfaces (`ScanRun`, `BuySignal`, `WatchlistItem`, `PaperTrade`, `DashboardSummary`, `MonthlyAnalyticsRow`, `YearlyAnalyticsRow`, `EquityPoint`, `PortfolioConfig`) and typed `fetch` client (`get`, `post`, `patch`, `del`) with `X-Write-Key` `localStorage` injection in `frontend/src/types/api.ts` and `frontend/src/api/client.ts`
- [x] T013 [P] Build shared navigation shell, responsive header with Write Key unlock indicator, and tab routing (`Screener`, `Portfolio`, `Analytics`, `Rules`) in `frontend/src/App.tsx`

**Checkpoint**: Backend boots on `GET /api/health` with seeded `PortfolioConfig`, and frontend renders layout shell.

---

## Phase 3: User Story 1 — Daily Screener & Market Regime View (Priority: P1) 🎯 MVP

**Goal**: Automatically run and persist daily Nifty 500 Inside Bar scans (`4:05 PM IST` Mon–Fri + manual refresh), compute Market Breadth regime (`> 40%`), serve ranked Buy Signals and Watchlist instantly from DB with 60s cached live CMP quotes, and render the mobile-friendly Screener view.

**Independent Test**: Run `POST /api/scan/run` (or seed a `ScanRun`), open `ScreenerPage`, and verify `Market Breadth %`, `BULLISH`/`RISK-OFF` banner, ranked `Buy Signals` (`Rank 1..N` by `Mom_6M_%`), dynamic `Suggested Qty`, and `Watchlist Pending` match `python best_bullish_screener.py` identically.

### Tests for User Story 1

- [x] T014 [P] [US1] Write unit & integration tests verifying `scanner_service` output parity with `best_bullish_screener.py` (Market Breadth `> 40%` gate, `Mom_6M_%` descending rank, and `0` buy rows in Risk-Off regime) in `backend/tests/test_scanner_service.py`

### Implementation for User Story 1

- [x] T015 [P] [US1] Implement 60s TTL batch `yfinance` quote service (`get_live_quotes(symbols)` fetching `OPEN` + `Watchlist` tickers with graceful fallback when market is closed/offline) in `backend/app/services/quote_service.py`
- [x] T016 [US1] Implement `scanner_service.py` wrapping root `get_nifty500_metadata`, `fetch_market_data`, `trim_sparse_trailing_bars`, `compute_market_breadth`, `detect_inside_bar_breakouts`, `build_buy_signals_table`, and `find_pending_watchlist` to atomically upsert `ScanRun`, `ScanSignal`, and `ScanWatchlistItem` by `bar_date` in `backend/app/services/scanner_service.py`
- [x] T017 [US1] Implement screener router endpoints (`GET /api/screener/latest` with dynamic `suggested_qty = floor(slot_allocation / entry_price)` and `already_held` flags, `GET /api/screener/history`, and `X-Write-Key` protected `POST /api/scan/run` chaining scan -> EOD exits -> equity snapshot) in `backend/app/routers/screener.py`
- [x] T018 [US1] Configure `APScheduler` (`AsyncIOScheduler` cron `hour=10, minute=35, day_of_week='mon-fri'` UTC / `16:05 IST`) in FastAPI lifespan when `ENABLE_SCHEDULER=true` in `backend/app/main.py`
- [x] T019 [P] [US1] Build `RegimeBanner`, `BuySignalsTable` (showing `Rank`, `Symbol`, `Entry`, `Live CMP`, `Target +20%`, `SL -10%`, `Suggested Qty`, `Mom_6M_%`, `>50-SMA %`, and `Paper Buy` action button), and `WatchlistTable` (showing `Rank`, `Days_Left`, `Trigger_Above`, `Invalidation_Below`, `Live_CMP`, `Gap %`) in `frontend/src/components/RegimeBanner.tsx`, `frontend/src/components/BuySignalsTable.tsx`, and `frontend/src/components/WatchlistTable.tsx`
- [x] T020 [US1] Implement `ScreenerPage` integrating latest scan metrics, Refresh Scan button, Buy Signals tab, and Pending Watchlist tab in `frontend/src/pages/ScreenerPage.tsx`

**Checkpoint**: User Story 1 MVP is live — trader can view daily Market Regime, ranked Buy Signals, and Watchlist from any browser in `< 1s`.

---

## Phase 4: User Story 2 — ₹5,00,000 Paper Portfolio & Forward-Test Trade Execution (Priority: P2)

**Goal**: Enable one-click Paper Buy from screener signals (and manual entry), enforce `10`-slot / available-cash / duplicate-ticker / breadth-regime guards (with optional override flag), show live Unrealized P&L & `TARGET HIT` / `SL HIT` alerts, and close trades manually or via conservative EOD OHLC evaluation.

**Independent Test**: Open a paper trade from Rank #1 signal -> confirm Cash drops by `entry_price * qty` and `1/10` slots are used -> verify duplicate ticker returns `409` -> trigger `process-eod-exits` on mock bars where both `SL` and `Target` hit same day and verify conservative `SL` fills first.

### Tests for User Story 2

- [x] T021 [P] [US2] Write unit tests for `portfolio_service` entry guards (`409` duplicate active ticker, `400` max slots / insufficient cash / bearish regime block, and `allow_regime_override=True`) in `backend/tests/test_portfolio_rules.py`
- [x] T022 [P] [US2] Write unit tests for conservative EOD exit precedence (`SL_GAP` -> `TARGET_GAP` -> `SL` -> `TARGET` strictly on bars `> entry_date`, verifying same-bar `SL` priority over `Target`) in `backend/tests/test_eod_exits.py`

### Implementation for User Story 2

- [x] T023 [US2] Implement `portfolio_service.py` with `get_portfolio_state()` (Cash, Deployed Cost, Realized P&L, Unrealized P&L, MTM Equity, Next Slot Allocation), `open_paper_trade()`, `close_paper_trade()`, `delete_paper_trade()`, `process_eod_exits()`, and `record_equity_snapshot()` in `backend/app/services/portfolio_service.py`
- [x] T024 [US2] Implement dashboard & trades routers (`GET /api/dashboard`, `GET /api/trades` with `status`/`year`/`month`/`symbol` filters + live quote enrichment + `action_alert`, `POST /api/trades/buy`, `POST /api/trades/{trade_id}/close`, `DELETE /api/trades/{trade_id}`, and `POST /api/trades/process-eod-exits`) in `backend/app/routers/trades.py` and `backend/app/routers/portfolio.py`
- [x] T025 [P] [US2] Build `KpiGrid` (`MTM Equity`, `Available Cash`, `Realized P&L`, `Unrealized P&L`, `Slots Used / 10`, `Next Slot ₹`), `OpenPositionsTable` (with live CMP, Unrealized P&L/%, Target/SL progress indicator, and `TARGET HIT`/`SL HIT` alert badge), `BuyTradeModal`, and `CloseTradeModal` in `frontend/src/components/KpiGrid.tsx`, `frontend/src/components/OpenPositionsTable.tsx`, `frontend/src/components/BuyTradeModal.tsx`, and `frontend/src/components/CloseTradeModal.tsx`
- [x] T026 [US2] Implement `PortfolioPage` connecting Open Positions, `Auto-Process EOD Exits` button, and manual/screener `Paper Buy` & `Close` flows in `frontend/src/pages/PortfolioPage.tsx` (and wire `BuyTradeModal` trigger on `ScreenerPage`)

**Checkpoint**: Full ₹5L paper trading loop works end-to-end with live P&L tracking and conservative EOD exits.

---

## Phase 5: User Story 3 — Month-by-Month & Year-on-Year Analytics (Priority: P3)

**Goal**: Compute and visualize portfolio Equity Curve, Drawdown %, Month-by-Month (`YYYY-MM`) returns, Year-on-Year (`YYYY`) performance, closed trade ledger, and CSV export.

**Independent Test**: Seed closed trades across 2 months and 2 years -> call `/api/analytics/monthly`, `/api/analytics/yearly`, and `/api/analytics/equity-curve` -> verify sum of monthly `realized_pnl` == sum of yearly `realized_pnl` == sum of closed trades P&L, and render charts cleanly in `AnalyticsPage`.

### Tests for User Story 3

- [x] T027 [P] [US3] Write unit tests verifying Month-by-Month (`YYYY-MM`), Year-on-Year (`YYYY`), Win Rate %, and Drawdown % reconciliation including empty-portfolio (`0` trades) edge cases in `backend/tests/test_analytics.py`

### Implementation for User Story 3

- [x] T028 [US3] Implement `analytics_service.py` computing summary KPIs (with 10Y benchmark comparison constants `29.81%` CAGR, `49.66%` WR, `-24.75%` Max DD, `590` trades), Month-by-Month rollups, Year-on-Year rollups (with intra-year Max Drawdown %), equity curve series, and CSV streaming helper in `backend/app/services/analytics_service.py`
- [x] T029 [US3] Implement analytics endpoints (`GET /api/analytics/summary`, `GET /api/analytics/monthly`, `GET /api/analytics/yearly`, `GET /api/analytics/equity-curve`) and `GET /api/trades/export.csv` in `backend/app/routers/analytics.py`
- [x] T030 [P] [US3] Build `EquityChart` (Total Equity & Drawdown % via Recharts), `MonthlyBarChart` (`YYYY-MM` P&L & Return %), and `ClosedTradesTable` (Year/Month/Reason filters + CSV export button) in `frontend/src/components/EquityChart.tsx`, `frontend/src/components/MonthlyBarChart.tsx`, and `frontend/src/components/ClosedTradesTable.tsx`
- [x] T031 [US3] Implement `AnalyticsPage` combining Summary Benchmark comparison cards, Equity Curve chart, Year-on-Year table, Month-by-Month table, and Closed Trades ledger in `frontend/src/pages/AnalyticsPage.tsx`

**Checkpoint**: User Story 3 completes Month-by-Month, Year-on-Year, and Equity Curve forward-test reporting.

---

## Phase 6: User Story 4 — Write-Key Security, Settings & Strategy Benchmark Reference (Priority: P4)

**Goal**: Provide a clean UI for saving/validating the owner `X-Write-Key`, editing `PortfolioConfig` (`initial_capital`, `max_slots`, `target_pct`, `sl_pct`, `min_breadth_pct`, `min_turnover_cr`), and viewing the strategy rules & 10-year benchmark table.

**Independent Test**: Verify `POST`/`PATCH`/`DELETE` return `401` without `X-Write-Key` when `APP_WRITE_KEY` is set; enter valid Write Key in `SettingsKeyModal`, update `initial_capital` via `PATCH /api/portfolio/config`, and observe recalculated `Suggested Next Slot Capital`.

### Tests for User Story 4

- [x] T032 [P] [US4] Write API contract tests asserting `401 Unauthorized` on unauthenticated mutations and `200`/`201` with valid `X-Write-Key` across `scan`, `trades`, and `portfolio/config` endpoints in `backend/tests/test_api_auth.py`

### Implementation for User Story 4

- [x] T033 [US4] Add `GET /api/portfolio/config` and `PATCH /api/portfolio/config` validation (quoting constraints: `initial_capital > 0`, `1 <= max_slots <= 50`, `target_pct > 0`, `0 < sl_pct < 100`, `0 <= min_breadth_pct <= 100`, `min_turnover_cr >= 0`) in `backend/app/routers/portfolio.py`
- [x] T034 [P] [US4] Build `SettingsKeyModal` (Write Key storage + Portfolio Config editor) and `RulesPage` (7-rule checklist + 10-year historical benchmark table) in `frontend/src/components/SettingsKeyModal.tsx` and `frontend/src/pages/RulesPage.tsx`

**Checkpoint**: All 4 user stories (Screener, Paper Trading, Analytics, Auth/Config) are complete and independently verified.

---

## Phase 7: Polish, Deployment & End-to-End Validation

**Purpose**: Wire optional GitHub Actions Railway trigger, add deployment documentation, and run full backend & frontend verification.

- [x] T035 [P] Add optional backup workflow trigger calling `POST $BACKEND_URL/api/scan/run` and `POST $BACKEND_URL/api/trades/auto-buy` with `X-Write-Key` in `.github/workflows/daily_webapp_scan.yml`
- [x] T036 [P] Document Railway (PostgreSQL + Backend env vars) and Vercel (Frontend env vars) step-by-step deploy guide in `specs/001-forward-test-webapp/quickstart.md`
- [x] T037 Run full backend pytest suite (`PYTHONPATH=. pytest backend/tests -v`) and frontend production build (`cd frontend && npm run build`), plus live smoke test following `specs/001-forward-test-webapp/quickstart.md`

---

## Phase 8: Post-MVP Enhancements (Automated 9:25 AM Open, Dual Accounts & Bearer Login)

- [x] T038 [US2] Add `auto_trade_enabled`, `max_buys_per_day`, and `max_gap_up_pct` to `PortfolioConfig` and implement `auto_buy_next_open` (`9:25 AM IST` Mon–Fri, `Max 3/day`, `Gap <= +2.0%`, NSE holiday skip, idempotent per date) in `backend/app/services/portfolio_service.py`, `backend/app/routers/trades.py`, `backend/app/main.py`, and `backend/tests/test_auto_buy.py`
- [x] T039 [US2] Isolate `Auto Bot ₹5L` (`account="auto"`) and `Kiran's Portfolio` (`account="manual"`) across `PortfolioConfig`, `PaperTrade`, `EquitySnapshot` (`uq_equity_account_date`), routers, React tabs (`App.tsx`, `PortfolioPage.tsx`, `AnalyticsPage.tsx`, `SettingsKeyModal.tsx`), and `backend/tests/test_manual_portfolio.py`
- [x] T040 [US4] Implement fail-closed Username + Password login (`POST /api/auth/login`, `GET /api/auth/status`, `7`-day HMAC Bearer token + `X-Write-Key` cron guard) and immediate `LoginModal` prompts in `backend/app/auth.py`, `backend/app/routers/auth.py`, `frontend/src/components/LoginModal.tsx`, `frontend/src/api/client.ts`, `frontend/src/App.tsx`, and `backend/tests/test_api_auth.py`
- [x] T041 [P] Configure Black & Orange default dark theme (`#09090b` / `#f97316`) with top-bar Dark/Light toggle (`localStorage` persisted) in `frontend/tailwind.config.ts`, `frontend/src/index.css`, and `frontend/src/App.tsx`

---

## Phase 9: v2 Dual-Strategy ₹10L Blend, Staggered Momentum, Render Async Scan & Breadth Gate OFF

- [x] T042 [US1/US2] Add `strategy` (`inside_bar` | `momentum`), `uq_scan_strategy_date`, `exit_mode`, `trail_pct`, `peak_price`, `last_trail_bar_date`, nullable `target_price`, and one-time v1->v2 table rebuild in `backend/app/models.py`, `backend/app/database.py`, and `backend/app/schemas.py`
- [x] T043 [US1] Add Top-40 `build_momentum_signals_df` and `execute_all_scans` in `backend/app/services/scanner_service.py` with separate Inside Bar & Momentum sub-views in `frontend/src/pages/ScreenerPage.tsx` and `frontend/src/App.tsx`
- [x] T044 [US2] Implement `evaluate_trailing_bar_exit`, chronological `last_trail_bar_date` ratcheting (`TRAIL_SL` / `TRAIL_SL_GAP`), Monday-only Momentum auto-buy (`max_buys_per_day = 5`, `max_gap_up_pct = 5.0%`), same-day rebuy prevention, and `"combined"` (`₹10L`) aggregation in `backend/app/services/portfolio_service.py`, `backend/app/routers/portfolio.py`, `backend/app/routers/trades.py`, `backend/app/main.py`, and `frontend/src/pages/PortfolioPage.tsx`
- [x] T045 [US3] Update `BENCHMARKS_15Y` (15-year NSE Bhavcopy Dynamic Top-500, `21.19%` Blend / `22.10%` Momentum / `20.17%` Inside Bar) and `"combined"` MoM/YoY/Equity/CSV analytics in `backend/app/services/analytics_service.py`, `backend/app/routers/analytics.py`, `frontend/src/pages/AnalyticsPage.tsx`, and `frontend/src/pages/RulesPage.tsx`
- [x] T046 [US1] Optimize cloud EOD scan (`scan_period = "1y"`, `chunk_size = 100`), add `GET /` root check, add non-blocking `POST /api/scan/start` + `GET /api/scan/status` polling, and update `.github/workflows/daily_webapp_scan.yml` to run both `auto` & `momentum` mornings and async scan + polling EOD
- [x] T047 [US1/US2] Set default `min_breadth_pct = 0.0` (stock `> 50-SMA` natural trend filter) with idempotent `schema_meta` (`breadth_gate_off_v1`) one-time DB migration in `backend/app/database.py`, `backend/app/services/scanner_service.py`, `backend/app/services/portfolio_service.py`, and UI components
- [x] T048 [All] Add comprehensive v2 test suite (`backend/tests/test_dual_strategy.py`), run `pytest backend/tests -v` (`20 passed`), and verify `tsc -b && vite build`

---

## Dependencies & Execution Order

### Phase & Story Order
1. **Phase 1 (Setup)** → **Phase 2 (Foundational)**: Blocks all user stories.
2. **Phase 3 (US1 — Screener)**: MVP core; depends on Phase 2 (`ScanRun`, `ScanSignal`, `ScanWatchlistItem`).
3. **Phase 4 (US2 — Paper Portfolio)**: Depends on Phase 2; optionally integrates with US1 (`ScanSignal.id`, `already_held` flag) and can run in parallel with US3 backend/frontend UI work once `PaperTrade` service exists.
4. **Phase 5 (US3 — MoM/YoY Analytics)**: Depends on `PaperTrade` & `EquitySnapshot` models (`Phase 2`) and `record_equity_snapshot` (`US2` T023).
5. **Phase 6 (US4 — Auth & Config UI)**: Depends on `auth.py` (`Phase 2`) and `PortfolioConfig` router; frontend modals integrate cleanly at the end.
6. **Phase 7 (Polish & Deploy)**: After US1–US4 verification.

### Parallel Opportunities
- **Phase 1**: `T003` (Docker), `T004` (Vite/Vercel), and `T005` (`.gitignore`) can run simultaneously after `T001`.
- **Phase 2**: `T009` (Pydantic schemas), `T010` (auth guard), `T012` (TS client), and `T013` (App layout) can run in parallel once `T008` (models) is defined.
- **Within Each Story**: Tests (`T014`, `T021`, `T022`, `T027`, `T032`) and independent React components (`T019`, `T025`, `T030`, `T034`) can be built in parallel with backend endpoints once schemas (`contracts/api.md`) are fixed.

### Suggested MVP Scope
- **MVP = Phase 1 + Phase 2 + Phase 3 (`T001`–`T020`, `20` tasks)**: Delivers live Market Regime + Daily Ranked Buy Signals + Watchlist hosted on Railway + Vercel with Postgres persistence and automated `4:05 PM IST` scans.
- **Full v1 = Phase 1–8 (`41` tasks total)**: Automated `9:25 AM` Open auto-buy, isolated `Kiran's Portfolio` manual ledger, MoM/YoY charts, Black & Orange theme, and Bearer login.
- **Full v2 (Current Deployed) = Phase 1–9 (`48` tasks total)**: Adds `₹10L` 50/50 Dual-Strategy Blend (`Inside Bar ₹5L` + staggered `Weekly Momentum ₹5L` w/ `20%` Trailing SL), `Combined ₹10L` views, `1y` async background scans, `min_breadth_pct = 0.0` one-time migration, and `20` passing tests.
