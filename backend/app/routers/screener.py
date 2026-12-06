"""Screener REST API endpoints supporting 'inside_bar' and 'momentum' strategies."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import desc, select
from sqlalchemy.orm import Session, selectinload

from backend.app.auth import require_write_key
from backend.app.database import get_db
from backend.app.models import PaperTrade, ScanRun
from backend.app.schemas import (
    BuySignalOut,
    LatestScreenerResponse,
    ScanRunOut,
    ScanRunRequest,
    WatchlistItemOut,
)
from backend.app.services.portfolio_service import process_eod_exits, record_equity_snapshot
from backend.app.services.quote_service import get_live_quotes
from backend.app.services.scanner_service import (
    compute_current_slot_allocation,
    ensure_portfolio_config,
    execute_all_scans,
    execute_and_persist_scan,
)

router = APIRouter(tags=["screener"])


@router.get("/screener/latest", response_model=LatestScreenerResponse)
def get_latest_screener(
    include_live_quotes: bool = Query(default=True),
    strategy: str = Query(default="inside_bar", pattern="^(inside_bar|momentum)$"),
    account: str | None = Query(default=None, pattern="^(auto|momentum|manual)$"),
    db: Session = Depends(get_db),
) -> LatestScreenerResponse:
    eff_account = account or ("momentum" if strategy == "momentum" else "manual")
    cfg = ensure_portfolio_config(db, account=eff_account)
    scan = db.scalar(
        select(ScanRun)
        .where(ScanRun.strategy == strategy)
        .options(selectinload(ScanRun.signals), selectinload(ScanRun.watchlist_items))
        .order_by(desc(ScanRun.bar_date))
        .limit(1)
    )

    open_trades = db.scalars(
        select(PaperTrade).where(PaperTrade.status == "OPEN", PaperTrade.account == eff_account)
    ).all()
    held_symbols = {t.symbol for t in open_trades}

    if scan is None:
        alloc = compute_current_slot_allocation(db, cfg, account=eff_account)
        return LatestScreenerResponse(
            scan=None,
            slot_allocation=alloc,
            min_breadth_pct=float(cfg.min_breadth_pct),
            buy_signals=[],
            watchlist=[],
        )

    all_symbols = (
        [s.symbol for s in scan.signals]
        + [w.symbol for w in scan.watchlist_items]
        + list(held_symbols)
    )
    quotes = get_live_quotes(all_symbols) if include_live_quotes and all_symbols else {}
    alloc = compute_current_slot_allocation(db, cfg, live_quotes=quotes, account=eff_account)

    buy_out = []
    for sig in sorted(scan.signals, key=lambda x: x.rank):
        item = BuySignalOut.model_validate(sig)
        item.live_cmp = quotes.get(sig.symbol, sig.entry_price)
        item.suggested_qty = int(alloc // sig.entry_price) if sig.entry_price > 0 else 0
        item.already_held = sig.symbol in held_symbols
        buy_out.append(item)

    wl_out = []
    for wl in sorted(scan.watchlist_items, key=lambda x: x.rank):
        item = WatchlistItemOut.model_validate(wl)
        live_px = quotes.get(wl.symbol, wl.last_close)
        item.live_cmp = live_px
        if live_px and live_px > 0:
            item.pct_to_trigger_pct = round(((wl.trigger_above - live_px) / live_px) * 100.0, 2)
        wl_out.append(item)

    return LatestScreenerResponse(
        scan=ScanRunOut.model_validate(scan),
        slot_allocation=alloc,
        min_breadth_pct=float(cfg.min_breadth_pct),
        buy_signals=buy_out,
        watchlist=wl_out,
    )


@router.get("/screener/history", response_model=list[ScanRunOut])
def get_screener_history(
    strategy: str = Query(default="inside_bar", pattern="^(inside_bar|momentum)$"),
    limit: int = Query(default=30, ge=1, le=250),
    db: Session = Depends(get_db),
) -> list[ScanRunOut]:
    runs = db.scalars(
        select(ScanRun)
        .where(ScanRun.strategy == strategy)
        .order_by(desc(ScanRun.bar_date))
        .limit(limit)
    ).all()
    return [ScanRunOut.model_validate(r) for r in runs]


@router.post("/scan/run", response_model=ScanRunOut, dependencies=[Depends(require_write_key)])
def trigger_scan_run(
    payload: ScanRunRequest | None = None,
    db: Session = Depends(get_db),
) -> ScanRunOut:
    req = payload or ScanRunRequest()
    if req.strategy == "all":
        scans = execute_all_scans(
            db=db,
            period=req.period,
            use_cache=req.use_cache,
            force=req.force,
        )
        primary_scan = scans["inside_bar"]
    else:
        primary_scan = execute_and_persist_scan(
            db=db,
            period=req.period,
            use_cache=req.use_cache,
            force=req.force,
            strategy=req.strategy,
        )

    for acc in ("auto", "momentum", "manual"):
        if acc != "manual":
            process_eod_exits(db, account=acc)
        record_equity_snapshot(
            db,
            snapshot_date=primary_scan.bar_date,
            breadth_pct=primary_scan.breadth_pct,
            account=acc,
        )
    return ScanRunOut.model_validate(primary_scan)
