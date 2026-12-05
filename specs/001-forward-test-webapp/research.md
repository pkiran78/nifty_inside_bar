# Architecture Research & Technical Decisions: Forward-Testing Web App

**Feature Directory**: `specs/001-forward-test-webapp` | **Date**: 2026-12-05

---

## 1. Persistence Strategy (PostgreSQL on Railway + SQLite Local Fallback)

- **Decision**: Use SQLAlchemy 2.x with `DATABASE_URL` pointing to **Railway Managed PostgreSQL** in production, falling back to `sqlite:///./forward_test.db` locally, paired with `ensure_schema_migrations()` for additive column safety.
- **Rationale**: Railway containers use ephemeral filesystems that reset on redeploy. PostgreSQL persists `portfolio_config`, `scan_runs`, `scan_signals`, `scan_watchlist`, `paper_trades`, and `equity_snapshots` durably across deploys.

---

## 2. Dual Portfolio Isolation (`auto` vs `manual`)

- **Decision**: Scope `portfolio_config`, `paper_trades`, and `equity_snapshots` by `account` (`"auto"` = Automated `9:25 AM` Bot; `"manual"` = Kiran's Portfolio), with a composite unique `(account, snapshot_date)` key on `equity_snapshots`.
- **Rationale**: Lets the user compare an automated rule-following `₹5L` baseline side-by-side against manual discretionary execution without duplicate-ticker (`409`) or slot (`10/10`) collisions.

---

## 3. Empirical Timing & Daily Entry Cap (`Max 3/day` & `Gap <= +2%`)

- **Decision**: Cap automated morning `9:25 AM IST` Open buys at **`max_buys_per_day = 3`** and **`max_gap_up_pct = 2.0%`** above prior `Breakout_Close`.
- **Rationale** *(10-year Nifty 500 backtest `2016-12-05` to `2026-12-04`, `10` slots, `+20% / -10%`)*:
  - Capping at `Max 3 / day` preserves EOD CAGR (`29.12%` vs `29.11%` unlimited) and `50.00%` WR while preventing deploying `80%` of capital on a single cluster day; capping at `2/day` hurts CAGR (`25.64%`, `-30.39%` DD).
  - Entering at Next Morning `Open` without a gap filter drops CAGR to `22.39%`, whereas filtering `Gap <= +2.0%` recovers **`25.45%` CAGR** (`1.61` PF).

---

## 4. Fail-Closed Authentication (Username + Password Login & Cron Header)

- **Decision**: Protect all mutating routes (`POST`, `PATCH`, `DELETE`) fail-closed (`401` even if env credentials are omitted) accepting either `Authorization: Bearer <token>` (7-day HMAC-SHA256 signed token from `POST /api/auth/login`) or `X-Write-Key` (`APP_WRITE_KEY` for GitHub Actions cron).
- **Rationale**: Zero third-party crypto/auth dependencies, public read-only Screener/Analytics access, immediate UI `LoginModal` prompt on clicks while logged out, and safe automation support.

---

## 5. UI Theme (Black & Orange Default + Top Theme Toggle)

- **Decision**: Tailwind `darkMode: "class"` defaulting to Obsidian Black (`#09090b` / `#111114`) + Vibrant Orange (`#f97316`), with a top-bar Light/Dark toggle persisted in `localStorage`.
- **Rationale**: High-contrast terminal readability in dark mode while supporting daylight reading on mobile/desktop.
