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

## 4. Production Deployment (Railway + Vercel)

### Backend on Railway (PostgreSQL + FastAPI)
1. Create a Railway project from your GitHub `nifty_inside_bar` repository and attach a **PostgreSQL** database plugin.
2. Point the service to **`backend/Dockerfile`** (with build context at repo root `.` so root screener modules are included).
3. Configure Railway environment variables:
   - `DATABASE_URL` *(auto-injected by Railway PostgreSQL plugin)*
   - `AUTH_USERNAME` = `kiran` *(login username for paper trade mutations)*
   - `AUTH_PASSWORD` = `<your-login-password>` *(login password)*
   - `AUTH_SECRET_KEY` = `<random-32-char-secret>` *(signs 7-day Bearer login tokens)*
   - `APP_WRITE_KEY` = `<automation-secret>` *(used by GitHub Actions cron backup)*
   - `CORS_ORIGINS` = `https://<your-app>.vercel.app`
   - `ENABLE_SCHEDULER` = `true`
4. Verify `GET https://<your-backend>.up.railway.app/api/health` returns `"status": "ok"`.

### Frontend on Vercel (React + Vite)
1. Import the same GitHub repository in Vercel and set **Root Directory** to `frontend`.
2. Framework preset: **Vite** (`npm run build` -> `dist/`).
3. Add Environment Variable: `VITE_API_URL` = `https://<your-backend>.up.railway.app`.
4. *(Optional Backup EOD Trigger)*: Add `RAILWAY_BACKEND_URL` and `APP_WRITE_KEY` in GitHub Secrets for `.github/workflows/daily_webapp_scan.yml`.
