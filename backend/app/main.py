"""FastAPI application entrypoint with DB initialization, CORS, routers, and EOD scheduler."""

from contextlib import asynccontextmanager
import logging

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import desc, select, text
from sqlalchemy.orm import Session

from backend.app.config import settings
from backend.app.database import SessionLocal, ensure_schema_migrations, get_db
from backend.app.models import ScanRun
from backend.app.routers.analytics import router as analytics_router
from backend.app.routers.auth import router as auth_router
from backend.app.routers.portfolio import router as portfolio_router
from backend.app.routers.screener import router as screener_router
from backend.app.routers.trades import router as trades_router
from backend.app.schemas import HealthResponse
from backend.app.services.portfolio_service import (
    auto_buy_next_open,
    process_eod_exits,
    record_equity_snapshot,
)
from backend.app.services.scanner_service import ensure_portfolio_config, execute_all_scans

logger = logging.getLogger("nifty_inside_bar")
_scheduler: BackgroundScheduler | None = None


def _scheduled_eod_scan() -> None:
    """Runs automated weekday EOD scans (Inside Bar + Momentum) -> EOD exits -> snapshots (16:05 IST / 10:35 UTC)."""
    db = SessionLocal()
    try:
        scans = execute_all_scans(
            db=db,
            period=settings.scan_period,
            use_cache=False,
            force=True,
        )
        ib_scan = scans["inside_bar"]
        mom_scan = scans["momentum"]
        closed_ib = process_eod_exits(db, account="auto")
        closed_mom = process_eod_exits(db, account="momentum")
        record_equity_snapshot(db, snapshot_date=ib_scan.bar_date, breadth_pct=ib_scan.breadth_pct, account="auto")
        record_equity_snapshot(db, snapshot_date=mom_scan.bar_date, breadth_pct=mom_scan.breadth_pct, account="momentum")
        record_equity_snapshot(db, snapshot_date=ib_scan.bar_date, breadth_pct=ib_scan.breadth_pct, account="manual")
        logger.info(
            "Scheduled EOD pipeline complete: bar_date=%s ib_buy=%s ib_wl=%s mom_sig=%s exits=(ib:%s, mom:%s)",
            ib_scan.bar_date,
            ib_scan.buy_count,
            ib_scan.watchlist_count,
            mom_scan.buy_count,
            len(closed_ib),
            len(closed_mom),
        )
    except Exception as exc:
        logger.exception("Scheduled EOD pipeline failed: %s", exc)
    finally:
        db.close()


def _scheduled_morning_auto_buy() -> None:
    """Runs automated 9:25 AM IST (03:55 UTC) morning Open auto-buys for Inside Bar (Mon-Fri) & Momentum (Mon)."""
    db = SessionLocal()
    try:
        res_ib = auto_buy_next_open(db, account="auto")
        res_mom = auto_buy_next_open(db, account="momentum")
        logger.info(
            "Scheduled morning auto-buy complete: inside_bar=[%s] | momentum=[%s]",
            res_ib.status_message,
            res_mom.status_message,
        )
    except Exception as exc:
        logger.exception("Scheduled morning auto-buy failed: %s", exc)
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    global _scheduler
    ensure_schema_migrations()
    with SessionLocal() as db:
        ensure_portfolio_config(db, account="auto")
        ensure_portfolio_config(db, account="momentum")
        ensure_portfolio_config(db, account="manual")

    if settings.enable_scheduler:
        _scheduler = BackgroundScheduler(timezone="UTC")
        _scheduler.add_job(
            _scheduled_eod_scan,
            CronTrigger(day_of_week="mon-fri", hour=10, minute=35, timezone="UTC"),
            id="nse_eod_scan",
            replace_existing=True,
        )
        _scheduler.add_job(
            _scheduled_morning_auto_buy,
            CronTrigger(day_of_week="mon-fri", hour=3, minute=55, timezone="UTC"),
            id="nse_morning_auto_buy",
            replace_existing=True,
        )
        _scheduler.start()
        logger.info("APScheduler started (03:55 UTC / 09:25 IST auto-buy + 10:35 UTC / 16:05 IST EOD scan).")

    yield

    if _scheduler is not None and _scheduler.running:
        _scheduler.shutdown(wait=False)
        _scheduler = None


app = FastAPI(
    title="Nifty 500 Inside Bar Forward-Test API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router, prefix="/api")
app.include_router(screener_router, prefix="/api")
app.include_router(portfolio_router, prefix="/api")
app.include_router(trades_router, prefix="/api")
app.include_router(analytics_router, prefix="/api")


@app.get("/", tags=["system"])
def root_info() -> dict[str, str]:
    return {"service": "nifty-inside-bar-api", "status": "ok", "health": "/api/health"}


@app.get("/api/health", response_model=HealthResponse, tags=["system"])
def health_check(db: Session = Depends(get_db)) -> HealthResponse:
    db.execute(text("SELECT 1"))
    latest_date = db.scalar(select(ScanRun.bar_date).order_by(desc(ScanRun.bar_date)).limit(1))
    return HealthResponse(
        status="ok",
        database="connected",
        latest_scan_date=latest_date,
        scheduler_enabled=settings.enable_scheduler,
    )
