# Architecture Research & Technical Decisions: Forward-Testing Web App

**Feature Directory**: `specs/001-forward-test-webapp` | **Updated**: 2026-12-07

---

## 1. Persistence Strategy (Neon PostgreSQL + Local SQLite + Safe Migrations)

- **Decision**: Use SQLAlchemy 2.x with `DATABASE_URL` pointing to **Neon Managed PostgreSQL** (`sslmode=require`, `pool_recycle=300`) in production, falling back to `sqlite:///./forward_test.db` locally.
- **Migrations**: `ensure_schema_migrations()` detects legacy v1 databases lacking `scan_runs.strategy` to recreate v2 tables cleanly once, and tracks incremental one-time migrations in `schema_meta` (`breadth_gate_off_v1` sets legacy `min_breadth_pct = 40.0 -> 0.0` strictly once without overriding user edits).

---

## 2. 50/50 All-Weather Dual-Strategy Blend (`₹10L` Total) + Kiran's Manual (`₹5L`)

- **Decision**: Maintain three isolated physical `account` values (`"auto"`, `"momentum"`, `"manual"`) plus read-only `"combined"` aggregating `"auto"` + `"momentum"`:
  - **Inside Bar (`auto`, `₹5L`)**: `10` slots, fixed `+20%` Target / `-10%` SL, Mon–Fri `9:25 AM` auto-buy (`max_buys_per_day = 3`, `max_gap_up_pct = 2.0%`).
  - **Weekly Momentum (`momentum`, `₹5L`)**: `20` slots (`5%` equity each), `20%` Trailing SL (`Peak_Price * 0.80`), Mondays-only `9:25 AM` auto-buy (`max_buys_per_day = 5` staggered over 4 Mondays, `max_gap_up_pct = 5.0%`), same-day rebuy blocked.
- **Rationale** *(15-Year Survivorship-Free NSE Bhavcopy Dynamic Top-500, `2011-12-05` to `2026-12-04`, `10 bps/side` slippage)*:
  - Inside Bar protects sideways years (`2012`, `2015`, `2019`, `2022`) while 20-slot Momentum + `20%` Trailing SL captures multi-bagger bull years (`2014`, `2017`, `2020`, `2021`, `2023`, `2026`).
  - Blending 50/50 lifts 15-year net performance to **`21.19%` CAGR** with **`-27.20%` Max Drawdown** (`12/15` positive years).
  - Unconstrained/anti-luck tests across all `12,412` Inside Bar signals (`+2.38%`/trade, PF `1.41`) and all `9,876` uptrending / `3,571` Top-40 Momentum trades (`+8.01%`/trade, PF `2.14`) plus Ranks 21–40 (`15.63%` CAGR) confirm broad edge rather than lucky slot selection. Reversing `Mom_6M_%` ranking collapses 15Y Momentum CAGR from `18.65% -> 3.74%`.

---

## 3. Disabling the Redundant `40%` Market Breadth Gate (`min_breadth_pct = 0.0`)

- **Decision**: Default `min_breadth_pct = 0.0` (gate disabled when `<= 0`) across all accounts while keeping individual stock trend gate `Close > 50-SMA`.
- **Rationale** *(15-Year NSE Dynamic Top-500, `10 bps/side`)*:
  - Both strategies already require each stock to pass `Close > 50-SMA`, which naturally shrinks entries during bear markets.
  - Waiting for `40%` of the whole Nifty 500 to recover misses the earliest V-bottom leaders (`2012`, `2013`, `2015`, `2020`, `2022`), reducing 50/50 Blend CAGR from **`21.19% -> 17.39%`** (`-₹67.74 L` less on `₹10L`) while only changing worst DD from `-27.20%` to `-25.49%`. Intermediate gates (`20%`, `25%`, `30%`) perform worse on drawdown than `40%`.
  - Setting `min_breadth_pct > 0` in Settings immediately restores Risk-Off gating if desired.

---

## 4. Non-Blocking `1y` Async Scanning for Render Free Tier

- **Decision**: Default `scan_period` to `"1y"` (`~250` bars, nearly 2× the `127` bars needed for `Mom_6M_%` + `50-SMA`) with `chunk_size = 100`, add `POST /api/scan/start` + `GET /api/scan/status` polling, and expose `GET /` returning `200 OK`.
- **Rationale**: Halves download latency & memory within Render Free's `512 MB` RAM and completely avoids Render's ~100s synchronous HTTP ingress timeout.
