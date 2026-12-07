# Quickstart Validation Guide: Forward-Testing Web App (v2 Dual-Strategy Blend)

**Feature Directory**: `specs/001-forward-test-webapp`  
**References**: [`plan.md`](./plan.md) | [`data-model.md`](./data-model.md) | [`contracts/api.md`](./contracts/api.md)

---

## 1. Prerequisites

- Python `3.12+` with `backend/requirements.txt` installed
- Node.js `20+` and `npm`
- Optional for production: Neon PostgreSQL `DATABASE_URL` and `APP_WRITE_KEY`

---

## 2. Local Development Run

### Start FastAPI Backend (`http://localhost:8000`)
```bash
cd /mnt/d/Work/git_repos/nifty_inside_bar
export PYTHONPATH=.
export APP_WRITE_KEY=dev-secret-key
export CORS_ORIGINS=http://localhost:5173
uvicorn backend.app.main:app --reload --port 8000
```

Expected:
- `GET http://localhost:8000/` returns `200 OK` (`{"service": "nifty-inside-bar-api", "status": "ok", ...}`).
- `GET http://localhost:8000/api/health` returns `200 OK` with `"database": "connected"` (local SQLite `forward_test.db` when `DATABASE_URL` is unset).
- Interactive API docs available at `http://localhost:8000/docs`.

### Start React Frontend (`http://localhost:5173`)
```bash
cd /mnt/d/Work/git_repos/nifty_inside_bar/frontend
npm install
npm run dev
```
*(Vite proxies `/api/*` directly to `http://localhost:8000` in dev; set `VITE_API_URL` only for Vercel builds.)*

---

## 3. End-to-End Validation Scenarios

1. **Dual Async Scan & Trend Filter (US1)**:
   - Sign in or save `APP_WRITE_KEY`, click **Run EOD Scan** (`POST /api/scan/start` + `/api/scan/status` poll, `1y`, `strategy="all"`), and verify both **Inside Bar Screener** (Buy Signals + Watchlist) and **Momentum Leaderboard** (Top 40 `Mom_6M_%`) persist for the latest bar date with `min_breadth_pct = 0.0` (gate OFF, stock `> 50-SMA` only).
2. **₹10L Blend (`₹5L` Inside Bar + `₹5L` Weekly Momentum) & ₹5L Manual (US2)**:
   - Execute **Paper Buy** in `auto`, `momentum`, or `manual` -> confirm Cash drops by `Entry_Price * Qty`, `auto`/`manual` allocate ~`1/10` (`₹50,000`), `momentum` allocates ~`1/20` (`₹25,000`, no fixed Target, `20%` Trailing SL).
   - Confirm **Combined ₹10L** (`?account=combined`) aggregates `auto` + `momentum` (`₹10L` start, `30` slots) while excluding `manual`.
   - Confirm **Weekly Momentum** scheduled `auto_buy_next_open` enters up to `5` stocks/Monday (`Gap <= +5%`) and skips Tue–Fri cleanly (`ignore_disabled=false`).
3. **15Y Benchmarks & MoM/YoY Analytics (US3)**:
   - Open **MoM / YoY Analytics** -> switch across `Combined ₹10L` (`21.19%` CAGR / `-27.20%` DD), `Inside Bar ₹5L` (`20.17%`), `Weekly Momentum ₹5L` (`22.10%`), and `Kiran's Portfolio`, and verify charts, tables, and CSV export reconcile cleanly.
4. **Automated Tests & Build**:
   ```bash
   cd /mnt/d/Work/git_repos/nifty_inside_bar
   PYTHONPATH=. pytest backend/tests -v   # 20 passed
   cd frontend && npm run build           # tsc -b && vite build
   ```

---

## 4. Production Deployment ($0 Free Tier: Neon + Render + Vercel + GitHub Actions)

### A. Database on Neon (`https://neon.tech` — $0 Forever)
1. Create a free project on Neon (`postgresql://...?sslmode=require`).

### B. Backend on Render (`https://render.com` — Free Web Service)
1. Connect GitHub `nifty_inside_bar` repo (**Docker**, Root Directory blank, Dockerfile Path `backend/Dockerfile`, Instance `Free`).
2. Environment variables: `DATABASE_URL`, `AUTH_USERNAME`, `AUTH_PASSWORD`, `AUTH_SECRET_KEY`, `APP_WRITE_KEY`, `CORS_ORIGINS`, `ENABLE_SCHEDULER=false`.
3. Verify `GET https://<your-service>.onrender.com/api/health` returns `"status": "ok"`.

### C. Frontend on Vercel (`https://vercel.com` — $0 Forever)
1. Import repo with Root Directory `frontend`, Vite (`npm run build` → `dist/`), and `VITE_API_URL=https://<your-service>.onrender.com`.

### D. Automated Daily Wake-Up & Cron via GitHub Actions
Set repository secrets (**Settings → Secrets and variables → Actions**) for `.github/workflows/daily_webapp_scan.yml`:
- `BACKEND_URL` = `https://<your-service>.onrender.com`
- `APP_WRITE_KEY` = `<same secret set on Render>`
Workflow triggers automatically:
- `03:55 UTC` (`9:25 AM IST`, Mon–Fri): calls `POST /api/trades/auto-buy?account=auto` & `?account=momentum`.
- `10:35 UTC` (`4:05 PM IST`, Mon–Fri): calls `POST /api/scan/start` (`1y`, `strategy="all"`) and polls `GET /api/scan/status`.
