# Specification Quality Checklist: Forward-Testing Web Application

**Purpose**: Validate completeness and alignment of `001-forward-test-webapp` specs with implemented code  
**Created**: 2026-12-05  
**Feature**: [`spec.md`](../spec.md)

## Strategy & Execution Fidelity

- [x] Exact Nifty 500 universe (`data/nifty500_symbols.csv`) and `auto_adjust=False` specified
- [x] Market Breadth regime gate (`> 40.0%` above `50-SMA`) documented
- [x] Inside Bar pattern (`High[t] < High[t-1]`, `Low[t] > Low[t-1]`, `Vol > 100k`, `Close > 100`) preserved
- [x] `1–3` trading-day breakout rule with `Low < Mother_Low` invalidation and deduplication preserved
- [x] Liquidity (`> ₹5 Cr` 20d avg turnover), `Close > 50-SMA`, and `Mom_6M_%` descending ranking documented
- [x] Dual `₹5,00,000` ledgers (`account="auto"` + `account="manual"`) isolated cleanly across config, trades, equity snapshots, and analytics
- [x] Automated `9:25 AM IST` morning Open auto-buy (`Max 3/day`, `Gap <= +2.0%`, holiday skip, idempotency) documented
- [x] `+20% / -10%` conservative exits (`SL_GAP -> TARGET_GAP -> SL -> TARGET`) documented

## Architecture & Security Completeness

- [x] FastAPI + SQLAlchemy + PostgreSQL (Railway) + `ensure_schema_migrations()` documented
- [x] React + TypeScript + Vite + Tailwind CSS (Vercel) Black & Orange UI + theme toggle documented
- [x] Fail-closed Username + Password Bearer login (`/api/auth/login`) + `X-Write-Key` cron compatibility specified
- [x] Immediate UI `LoginModal` prompt on mutating actions when signed out specified
- [x] Data model ERD, REST API contracts, and quickstart deployment steps match implemented files
- [x] Zero unresolved `[NEEDS CLARIFICATION]` markers remain
