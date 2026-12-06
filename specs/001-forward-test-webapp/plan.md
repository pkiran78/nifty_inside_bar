# Architecture & Implementation Plan: Forward-Testing Web Application

**Feature Directory**: `specs/001-forward-test-webapp` | **Date**: 2026-12-05 | **Spec**: [`spec.md`](./spec.md)

---

## 1. Summary

Full-stack web application hosted on **Vercel (React + TypeScript)** and **Railway (FastAPI + PostgreSQL)** serving the daily Nifty 500 Momentum-Ranked Inside Bar screener, managing **two isolated `₹5,00,000` forward-testing portfolios** (`Auto Bot ₹5L` running `9:25 AM IST` Open auto-buys + `4:05 PM IST` EOD auto-exits, and `Kiran's Portfolio` for manual paper trading), computing per-account **Month-by-Month** and **Year-on-Year** analytics, and enforcing fail-closed **Username + Password Bearer Login** (plus `X-Write-Key` for cron triggers) inside a **Black & Orange** themeable UI.

---

## 2. Technical Context

| Layer | Choice | Details |
| :--- | :--- | :--- |
| **Backend Language / Framework** | Python 3.12 + **FastAPI** + Uvicorn | Async REST API + Pydantic v2; directly imports `best_bullish_screener.py`, `inside_bar_breakout.py`, `inside_bar_screener.py` from repo root |
| **Database / ORM** | **PostgreSQL** (Railway) via SQLAlchemy 2.x (`psycopg[binary]`) | Durable persistence across deploys with startup schema helper `ensure_schema_migrations()`; automatic `sqlite:///./forward_test.db` local fallback |
| **Authentication** | HMAC-SHA256 Bearer tokens (`auth.py`) + `X-Write-Key` | Fail-closed write guard (`POST`, `PATCH`, `DELETE`): `POST /api/auth/login` verifies `AUTH_USERNAME`/`AUTH_PASSWORD` and issues `7`-day Bearer token; `X-Write-Key` kept for GitHub Actions cron |
| **Market Data & Quotes** | `yfinance` (`auto_adjust=False`) | Daily EOD 500-ticker scan + `9:25 AM` morning `Open` fetcher (`_fetch_todays_open_prices`) + 60s TTL batch quote cache (`get_live_quotes`) |
| **Dual Scheduling** | `APScheduler` (`BackgroundScheduler`) + `.github/workflows/daily_webapp_scan.yml` | `09:25 IST` (`03:55 UTC`) Mon–Fri morning auto-buy (`Max 3`, `Gap <= +2%`); `16:05 IST` (`10:35 UTC`) Mon–Fri EOD scan + auto-bot EOD exits + equity snapshots |
| **Backend Hosting** | **Render Free Web Service** *(or Railway)* | Repo root Docker context using `backend/Dockerfile` (`PYTHONPATH=/app`), env vars (`DATABASE_URL`, `AUTH_USERNAME`, `AUTH_PASSWORD`, `AUTH_SECRET_KEY`, `APP_WRITE_KEY`, `CORS_ORIGINS`, `ENABLE_SCHEDULER`) |
| **Frontend Stack** | **React 18** + **TypeScript** + **Vite** + **Tailwind CSS** + **Recharts** + `lucide-react` | Obsidian **Black & Orange** dark default (`darkMode: "class"`) + top-bar Dark/Light theme toggle; Bearer session storage & auto-login prompt |
| **Frontend Hosting** | **Vercel** | Root directory `frontend/`, `npm run build` (`dist/`), SPA rewrite in `frontend/vercel.json`, `VITE_API_URL` env var |
| **Testing** | `pytest` (`12` tests across `6` test files) + `tsc -b && vite build` | Tests screener parity, dual-account isolation, morning auto-buy (`Gap <= +2%`, `Max 3/d`, holiday/regime/idempotency), conservative EOD exits, MoM/YoY math, and Bearer/`X-Write-Key`/fail-closed auth |

---

## 3. System Architecture Diagram

```mermaid
flowchart LR
    User["Trader (Mobile / Desktop Browser)"] -->|"HTTPS"| Vercel["Vercel SPA (Black/Orange + Light Toggle)"]
    Vercel -->|"REST JSON + Bearer Token"| Railway["Railway API (FastAPI + Uvicorn)"]

    subgraph Railway_Backend["Railway Backend Process"]
        API["FastAPI Routers (/api/auth, /api/screener, /api/trades, /api/analytics, /api/portfolio)"]
        Engine["Root Strategy Modules (best_bullish_screener.py + inside_bar_breakout.py)"]
        Quotes["Quote Cache (60s TTL) & 9:25 AM Open Fetcher"]
        Sched["APScheduler (09:25 IST Auto-Buy & 16:05 IST EOD Scan/Exits)"]
        API --> Engine
        API --> Quotes
        Sched --> Engine
        Sched --> Quotes
    end

    Railway --> API
    API -->|"SQLAlchemy 2.x"| PG[("PostgreSQL (auto & manual accounts)\nportfolio_config, scan_runs, signals, paper_trades, equity_snapshots")]
    Engine -->|"Bulk Daily OHLCV"| YF["Yahoo Finance API"]
    Quotes -->|"Open + Watchlist Tickers"| YF
    GHA["GitHub Actions Backup (03:55 & 10:35 UTC)"] -->|"POST with X-Write-Key"| Railway
```

---

## 4. Repository Structure (Implemented)

```text
nifty_inside_bar/
├── best_bullish_screener.py               # Canonical strategy core (reused)
├── inside_bar_breakout.py                 # Canonical breakout engine (reused)
├── inside_bar_screener.py                 # Canonical universe/cache layer (reused)
├── inside_bar_backtest.py                 # Historical simulator
├── google_sheet_sync.py                   # Google Sheet sync (Phase 1)
├── .github/workflows/
│   ├── daily_screener.yml                 # Google Sheet EOD sync workflow
│   └── daily_webapp_scan.yml              # Railway 9:25 AM & 4:05 PM backup cron
├── backend/
│   ├── requirements.txt
│   ├── Dockerfile                         # Repo-root Docker build context (PYTHONPATH=/app)
│   ├── app/
│   │   ├── main.py                        # FastAPI app, CORS, migrations, dual APScheduler jobs
│   │   ├── config.py                      # Env config (loads REPO_ROOT/.env + railway vars)
│   │   ├── database.py                    # Engine + ensure_schema_migrations()
│   │   ├── models.py                      # 6 tables with multi-account isolation
│   │   ├── schemas.py                     # Pydantic v2 contracts
│   │   ├── auth.py                        # Fail-closed Bearer token + X-Write-Key guard
│   │   ├── services/
│   │   │   ├── scanner_service.py         # Wraps root screener + persists ScanRun
│   │   │   ├── quote_service.py           # 60s TTL batch yfinance quotes
│   │   │   ├── portfolio_service.py       # Dual-account ledger, EOD exits & auto_buy_next_open
│   │   │   └── analytics_service.py       # Per-account MoM, YoY, drawdown, CSV export
│   │   └── routers/
│   │       ├── auth.py                    # /api/auth/login & /api/auth/status
│   │       ├── screener.py                # /api/screener/latest, /history, /scan/run
│   │       ├── portfolio.py               # /api/dashboard, /api/portfolio/config
│   │       ├── trades.py                  # /api/trades/*, /auto-buy, /process-eod-exits
│   │       └── analytics.py               # /api/analytics/*
│   └── tests/                             # 12 automated pytest unit & contract tests
│       ├── test_analytics.py
│       ├── test_api_auth.py
│       ├── test_auto_buy.py
│       ├── test_eod_exits.py
│       ├── test_manual_portfolio.py
│       ├── test_portfolio_rules.py
│       └── test_scanner_service.py
└── frontend/
    ├── package.json
    ├── vite.config.ts
    ├── tailwind.config.ts                 # darkMode: "class", obsidian & brand orange colors
    ├── vercel.json
    └── src/
        ├── App.tsx                        # 5 tabs (Screener, Auto Bot ₹5L, Kiran's Portfolio, MoM/YoY, Rules) + Auth & Theme Toggle
        ├── api/client.ts                  # Typed client, Bearer localStorage session, AuthRequiredError
        ├── types/api.ts
        ├── components/
        │   ├── LoginModal.tsx
        │   ├── RegimeBanner.tsx
        │   ├── KpiGrid.tsx
        │   ├── BuySignalsTable.tsx
        │   ├── WatchlistTable.tsx
        │   ├── OpenPositionsTable.tsx
        │   ├── ClosedTradesTable.tsx
        │   ├── EquityChart.tsx
        │   ├── MonthlyBarChart.tsx
        │   ├── BuyTradeModal.tsx
        │   ├── CloseTradeModal.tsx
        │   └── SettingsKeyModal.tsx       # Per-account config editor (Auto Bot vs Kiran's Portfolio)
        └── pages/
            ├── ScreenerPage.tsx
            ├── PortfolioPage.tsx
            ├── AnalyticsPage.tsx          # Account switcher + charts + YoY/MoM tables
            └── RulesPage.tsx
```

---

## 5. Deployment & Environment Variables

### Render (`backend`) + Neon (`database`)
- **Database**: Neon.tech free PostgreSQL (`sslmode=require`, `pool_recycle=300`)
- **Root Directory**: `/` (empty — Docker context at repo root)
- **Dockerfile Path**: `backend/Dockerfile`
- **Env Vars**:
  - `DATABASE_URL`: Neon PostgreSQL connection string
  - `AUTH_USERNAME`: owner login username (default `kiran`)
  - `AUTH_PASSWORD`: owner login password
  - `AUTH_SECRET_KEY`: 32+ char random signing secret
  - `APP_WRITE_KEY`: secret for GitHub Actions cron trigger (`BACKEND_URL` + `APP_WRITE_KEY`)
  - `CORS_ORIGINS`: `https://<your-project>.vercel.app,http://localhost:5173`
  - `ENABLE_SCHEDULER`: `false` on Render Free (GitHub Actions wakes `/api/health` and triggers `9:25 AM` & `4:05 PM` jobs)

### Vercel (`frontend`)
- **Root Directory**: `frontend`
- **Framework Preset**: Vite (`npm run build` → `dist`)
- **Env Var**: `VITE_API_URL` = `https://<your-service>.onrender.com`
