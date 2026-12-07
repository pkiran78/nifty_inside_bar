# Architecture & Implementation Plan: Dual-Strategy Forward-Testing Web App (₹10L Blend)

**Feature Directory**: `specs/001-forward-test-webapp` | **Updated**: 2026-12-07 | **Spec**: [`spec.md`](./spec.md)

---

## 1. Summary

Full-stack web application hosted on **Vercel (React + TypeScript)** and **Render Free Docker + Neon PostgreSQL (FastAPI + Uvicorn)** implementing the **₹10,00,000 50/50 All-Weather Blend** (`₹5L` **Inside Bar** 10-slot fixed `+20%/-10%` + `₹5L` **Weekly Momentum** 20-slot staggered `5/Monday` with `20%` Trailing SL) alongside **Kiran's Manual Portfolio (`₹5L`)**, a **Combined `₹10L`** aggregate view, **Month-by-Month / Year-on-Year** analytics against 15-year NSE Bhavcopy benchmarks, non-blocking async `1y` scanning, and fail-closed Bearer + `X-Write-Key` authentication inside an Obsidian Black & Orange UI.

---

## 2. Technical Context

| Layer | Choice | Details |
| :--- | :--- | :--- |
| **Backend Framework** | Python 3.12 + **FastAPI** + Uvicorn | REST API + Pydantic v2; reuses `best_bullish_screener.py`, `inside_bar_breakout.py`, `inside_bar_screener.py` from repo root |
| **Database / ORM** | **Neon PostgreSQL** via SQLAlchemy 2.x (`psycopg[binary]`) | Durable persistence + `ensure_schema_migrations()` (one-time v1->v2 rebuild & `schema_meta` migrations); local `sqlite:///./forward_test.db` fallback |
| **Authentication** | HMAC-SHA256 Bearer tokens (`auth.py`) + `X-Write-Key` | Fail-closed write guard (`POST`, `PATCH`, `DELETE`): 7-day Bearer session via `/api/auth/login`; `X-Write-Key` for GitHub Actions cron |
| **Market Data & Async Scan** | `yfinance` (`period="1y"`, `chunk_size=100`, `auto_adjust=False`) | Background `POST /api/scan/start` + `GET /api/scan/status` prevents Render ~100s proxy timeouts; `_fetch_todays_open_prices` + 60s TTL `get_live_quotes` |
| **Scheduling** | `APScheduler` + `.github/workflows/daily_webapp_scan.yml` | `09:25 IST` (`03:55 UTC`) Mon–Fri triggers both `auto` (Mon–Fri, `Top 3/d`, `<= +2%`) & `momentum` (Mon only, `Top 5/wk`, `<= +5%`); `16:05 IST` (`10:35 UTC`) runs async scan (`strategy="all"`) + exits + snapshots |
| **Backend Hosting** | **Render Free Web Service** | Repo-root Docker context (`backend/Dockerfile`), `GET /` root check + `GET /api/health`, `ENABLE_SCHEDULER=false` when using GitHub Actions cron |
| **Frontend Stack** | **React 18** + **TypeScript** + **Vite** + **Tailwind CSS** + **Recharts** | Obsidian **Black & Orange** dark default (`darkMode: "class"`) + Dark/Light toggle; 7-tab workspace + `Combined ₹10L` views |
| **Frontend Hosting** | **Vercel** | Root directory `frontend/`, `npm run build` (`dist/`), SPA rewrite in `frontend/vercel.json`, `VITE_API_URL` env var |
| **Testing** | `pytest` (`20` tests across `7` files) + `tsc -b && vite build` | Covers dual scanners, trailing SL ratcheting, Monday-only Momentum auto-buy, combined `₹10L` isolation, v1->v2 & `schema_meta` migrations, async scan start/status, auth & MoM/YoY math |

---

## 3. System Architecture Diagram

```mermaid
flowchart LR
    User["Trader (Mobile / Desktop Browser)"] -->|"HTTPS"| Vercel["Vercel SPA (Black/Orange + Light Toggle)"]
    Vercel -->|"REST JSON + Bearer Token + Scan Polling"| Render["Render API (FastAPI + Uvicorn)"]

    subgraph Render_Backend["Render Docker Backend Process"]
        API["FastAPI Routers (/api/auth, /api/screener, /api/scan/*, /api/trades, /api/analytics, /api/portfolio)"]
        Engine["Dual Scanner Engine (Inside Bar + Top-40 Momentum) & Trailing SL Exits"]
        Quotes["60s Quote Cache & 9:25 AM Open Fetcher"]
        API --> Engine
        API --> Quotes
    end

    Render --> API
    API -->|"SQLAlchemy 2.x"| PG[("Neon PostgreSQL (auto, momentum, manual)\nportfolio_config, scan_runs, scan_signals, paper_trades, equity_snapshots, schema_meta")]
    Engine -->|"1y Daily OHLCV (100-ticker batches)"| YF["Yahoo Finance API"]
    Quotes -->|"Open + Live Quotes"| YF
    GHA["GitHub Actions Cron (03:55 & 10:35 UTC)"] -->|"auto-buy (auto+momentum) & /scan/start + /scan/status"| Render
```

---

## 4. Repository Structure (Implemented)

```text
nifty_inside_bar/
├── best_bullish_screener.py               # Canonical Inside Bar ranking & breadth core
├── inside_bar_breakout.py                 # Canonical breakout engine
├── inside_bar_screener.py                 # Nifty 500 metadata + 100-ticker batch yfinance fetcher
├── .github/workflows/
│   ├── daily_screener.yml                 # Legacy Google Sheet EOD sync
│   └── daily_webapp_scan.yml              # Render 9:25 AM (auto+momentum) & 4:05 PM (async scan+poll)
├── backend/
│   ├── requirements.txt
│   ├── Dockerfile                         # Repo-root Docker build context (PYTHONPATH=/app)
│   ├── app/
│   │   ├── main.py                        # FastAPI app, GET /, /api/health, migrations, dual APScheduler
│   │   ├── config.py                      # Env config (scan_period="1y", DB/auth/CORS)
│   │   ├── database.py                    # Engine + v1->v2 reset + schema_meta one-time migrations
│   │   ├── models.py                      # Dual-strategy ScanRun, fixed/trailing PaperTrade, 3 configs
│   │   ├── schemas.py                     # Pydantic v2 contracts (incl. ScanStatusResponse)
│   │   ├── auth.py                        # Fail-closed Bearer token + X-Write-Key guard
│   │   ├── services/
│   │   │   ├── scanner_service.py         # Inside Bar + Top-40 Momentum scanners (min_breadth=0.0)
│   │   │   ├── quote_service.py           # 60s TTL batch yfinance quotes
│   │   │   ├── portfolio_service.py       # 3 physical + combined state, trailing SL exits, Monday auto-buy
│   │   │   └── analytics_service.py       # 15Y benchmarks, per-account & combined MoM/YoY/CSV
│   │   └── routers/
│   │       ├── auth.py                    # /api/auth/login & /api/auth/status
│   │       ├── screener.py                # /api/screener/*, /api/scan/run, /api/scan/start, /api/scan/status
│   │       ├── portfolio.py               # /api/dashboard (incl. combined), /api/portfolio/config
│   │       ├── trades.py                  # /api/trades/*, /auto-buy, /process-eod-exits
│   │       └── analytics.py               # /api/analytics/* (incl. combined)
│   └── tests/                             # 20 automated pytest tests
│       ├── test_analytics.py
│       ├── test_api_auth.py
│       ├── test_auto_buy.py
│       ├── test_dual_strategy.py
│       ├── test_eod_exits.py
│       ├── test_manual_portfolio.py
│       ├── test_portfolio_rules.py
│       └── test_scanner_service.py
└── frontend/
    └── src/
        ├── App.tsx                        # Dual screeners, Combined ₹10L, 3 accounts, Analytics & Rules
        ├── api/client.ts                  # Typed client + async scan polling + Bearer session
        ├── types/api.ts
        ├── components/                    # RegimeBanner, KpiGrid, Tables, Modals, Charts
        └── pages/                         # ScreenerPage, PortfolioPage, AnalyticsPage, RulesPage
```

---

## 5. Deployment & Environment Variables

### Render (`backend`) + Neon (`database`)
- **Database**: Neon.tech free PostgreSQL (`sslmode=require`, `pool_recycle=300`)
- **Root Directory**: `/` (empty — Docker context at repo root)
- **Dockerfile Path**: `backend/Dockerfile`
- **Env Vars**: `DATABASE_URL`, `AUTH_USERNAME`, `AUTH_PASSWORD`, `AUTH_SECRET_KEY`, `APP_WRITE_KEY`, `CORS_ORIGINS`, `ENABLE_SCHEDULER=false`

### Vercel (`frontend`)
- **Root Directory**: `frontend`
- **Framework Preset**: Vite (`npm run build` → `dist`)
- **Env Var**: `VITE_API_URL` = `https://nifty-inside-bar.onrender.com`
