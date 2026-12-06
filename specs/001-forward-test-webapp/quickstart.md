# Quickstart Validation Guide: Forward-Testing Web App

**Feature Directory**: `specs/001-forward-test-webapp`  
**References**: [`plan.md`](./plan.md) | [`data-model.md`](./data-model.md) | [`contracts/api.md`](./contracts/api.md)

---

## 1. Prerequisites

- Python `3.12+` with root requirements installed (or dedicated `backend/requirements.txt`)
- Node.js `20+` and `npm`
- Optional for production: Railway PostgreSQL `DATABASE_URL` and `APP_WRITE_KEY`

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
- `GET http://localhost:8000/api/health` returns `200 OK` with `"database": "connected"` (using local SQLite `forward_test.db` when `DATABASE_URL` is unset).
- Interactive API docs available at `http://localhost:8000/docs`.

### Start React Frontend (`http://localhost:5173`)
```bash
cd /mnt/d/Work/git_repos/nifty_inside_bar/frontend
npm install
echo "VITE_API_URL=http://localhost:8000" > .env.local
npm run dev
```

---

## 3. End-to-End Validation Scenarios

1. **Initial Scan & Regime Check (US1)**:
   - Enter `dev-secret-key` in the UI Write Key modal (`X-Write-Key`), trigger **Refresh EOD Scan** (`POST /api/scan/run`), and verify `ScanRun` populates Market Breadth, ranked Buy Signals, and Watchlist matching `python best_bullish_screener.py`.
2. **₹5L Paper Trade Execution (US2)**:
   - Execute **Paper Buy** on Rank #1 signal -> confirm `Available Cash` drops by `Entry_Price * Qty`, `Active Slots` shows `1/10`, and duplicate ticker buys are blocked (`409`).
   - Run **Auto-Process EOD Exits** or **Manual Close** -> verify trade moves to `Closed Trades` and updates Realized P&L & Cash.
3. **MoM & YoY Analytics (US3)**:
   - Open the Analytics tab -> verify Monthly (`YYYY-MM`), Yearly (`YYYY`), Equity Curve chart, and CSV download reconcile with Closed Trades.
4. **Automated Tests**:
   ```bash
   cd /mnt/d/Work/git_repos/nifty_inside_bar
   PYTHONPATH=. pytest backend/tests -v
   cd frontend && npm run build
   ```

---

## 4. Production Deployment ($0 Free Tier: Neon + Render + Vercel + GitHub Actions)

### A. Database on Neon (`https://neon.tech` — $0 Forever)
1. Create a free project (`nifty-inside-bar`) on Neon (no credit card required).
2. Copy the PostgreSQL connection string (`postgresql://neondb_owner:...@.../neondb?sslmode=require`).

### B. Backend on Render (`https://render.com` — Free Web Service)
1. **New + → Web Service** → connect your GitHub `nifty_inside_bar` repo.
2. Settings:
   - **Language**: `Docker`
   - **Root Directory**: leave blank (`.`)
   - **Dockerfile Path**: `backend/Dockerfile`
   - **Instance Type**: `Free`
3. Environment variables:
   - `DATABASE_URL` = *(paste your Neon connection string)*
   - `AUTH_USERNAME` = `kiran`
   - `AUTH_PASSWORD` = `<strong-login-password>`
   - `AUTH_SECRET_KEY` = `<random-32-char-secret>`
   - `APP_WRITE_KEY` = `<automation-secret>`
   - `CORS_ORIGINS` = `https://<your-app>.vercel.app,http://localhost:5173`
   - `ENABLE_SCHEDULER` = `false` *(Render Free sleeps after 15 min idle; GitHub Actions triggers 9:25 AM & 4:05 PM jobs reliably)*
4. Verify `GET https://<your-service>.onrender.com/api/health` returns `"status": "ok"`.

### C. Frontend on Vercel (`https://vercel.com` — $0 Forever)
1. Import the same GitHub repository in Vercel and set **Root Directory** to `frontend`.
2. Framework preset: **Vite** (`npm run build` -> `dist/`).
3. Add Environment Variable: `VITE_API_URL` = `https://<your-service>.onrender.com`.

### D. Automated Daily Wake-Up & Cron via GitHub Actions
Add two GitHub repository secrets (**Settings → Secrets and variables → Actions**) for `.github/workflows/daily_webapp_scan.yml`:
- `BACKEND_URL` = `https://<your-service>.onrender.com`
- `APP_WRITE_KEY` = `<same secret set on Render>`
