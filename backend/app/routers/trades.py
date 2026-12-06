"""Paper trade CRUD, conservative EOD exit processor, auto-buy, and CSV export."""

from typing import Optional

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from backend.app.auth import require_write_key
from backend.app.database import get_db
from backend.app.models import PaperTrade
from backend.app.schemas import (
    AutoBuyResponse,
    PaperTradeBuyRequest,
    PaperTradeCloseRequest,
    PaperTradeOut,
    ProcessEodExitsResponse,
)
from backend.app.services.analytics_service import export_trades_csv
from backend.app.services.portfolio_service import (
    auto_buy_next_open,
    close_paper_trade,
    delete_paper_trade,
    enrich_trade_out,
    open_paper_trade,
    process_eod_exits,
    record_equity_snapshot,
)
from backend.app.services.quote_service import get_live_quotes

router = APIRouter(tags=["trades"])


@router.get("/trades", response_model=list[PaperTradeOut])
def list_trades(
    account: str = Query(default="auto", pattern="^(auto|momentum|manual|combined)$"),
    status_filter: str = Query(default="ALL", alias="status"),
    year: Optional[int] = Query(default=None),
    month: Optional[str] = Query(default=None, pattern="^\\d{4}-\\d{2}$"),
    symbol: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> list[PaperTradeOut]:
    accs = ("auto", "momentum") if account == "combined" else (account,)
    q = (
        select(PaperTrade)
        .where(PaperTrade.account.in_(accs))
        .order_by(desc(PaperTrade.entry_date), desc(PaperTrade.id))
    )
    norm_status = status_filter.strip().upper()
    if norm_status in ("OPEN", "CLOSED"):
        q = q.where(PaperTrade.status == norm_status)
    if symbol:
        q = q.where(PaperTrade.symbol == symbol.strip().upper().removesuffix(".NS"))

    rows = db.scalars(q).all()

    if year is not None:
        rows = [
            t
            for t in rows
            if (t.exit_date.year == year if t.exit_date else t.entry_date.year == year)
        ]
    if month is not None:
        rows = [
            t
            for t in rows
            if (
                t.exit_date.strftime("%Y-%m") == month
                if t.exit_date
                else t.entry_date.strftime("%Y-%m") == month
            )
        ]

    open_syms = [t.symbol for t in rows if t.status == "OPEN"]
    quotes = get_live_quotes(open_syms) if open_syms else {}
    return [enrich_trade_out(t, quotes) for t in rows]


@router.get("/trades/export.csv")
def download_trades_csv(
    account: str = Query(default="auto", pattern="^(auto|momentum|manual|combined)$"),
    status_filter: str = Query(default="ALL", alias="status"),
    db: Session = Depends(get_db),
) -> Response:
    csv_text = export_trades_csv(db, status_filter=status_filter, account=account)
    filename_map = {
        "manual": "kiran_manual_trades.csv",
        "momentum": "weekly_momentum_trades.csv",
        "combined": "combined_10L_trades.csv",
        "auto": "inside_bar_auto_trades.csv",
    }
    filename = filename_map.get(account, "inside_bar_auto_trades.csv")
    return Response(
        content=csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post(
    "/trades/buy",
    response_model=PaperTradeOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_write_key)],
)
def buy_paper_trade(
    payload: PaperTradeBuyRequest,
    db: Session = Depends(get_db),
) -> PaperTradeOut:
    trade = open_paper_trade(db, payload)
    record_equity_snapshot(db, account=trade.account)
    quotes = get_live_quotes([trade.symbol])
    return enrich_trade_out(trade, quotes)


@router.post(
    "/trades/{trade_id}/close",
    response_model=PaperTradeOut,
    dependencies=[Depends(require_write_key)],
)
def close_trade_endpoint(
    trade_id: int,
    payload: PaperTradeCloseRequest,
    db: Session = Depends(get_db),
) -> PaperTradeOut:
    trade = close_paper_trade(db, trade_id, payload)
    record_equity_snapshot(db, snapshot_date=trade.exit_date, account=trade.account)
    return PaperTradeOut.model_validate(trade)


@router.delete(
    "/trades/{trade_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_write_key)],
)
def remove_trade(trade_id: int, db: Session = Depends(get_db)) -> Response:
    acc = delete_paper_trade(db, trade_id)
    record_equity_snapshot(db, account=acc)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/trades/process-eod-exits",
    response_model=ProcessEodExitsResponse,
    dependencies=[Depends(require_write_key)],
)
def run_eod_exits(
    account: str = Query(default="auto", pattern="^(auto|momentum|manual)$"),
    db: Session = Depends(get_db),
) -> ProcessEodExitsResponse:
    open_count = len(
        db.scalars(
            select(PaperTrade).where(PaperTrade.status == "OPEN", PaperTrade.account == account)
        ).all()
    )
    closed = process_eod_exits(db, account=account)
    snap = record_equity_snapshot(db, account=account)
    return ProcessEodExitsResponse(
        evaluated_open_trades=open_count,
        closed_count=len(closed),
        closed_trades=[PaperTradeOut.model_validate(t) for t in closed],
        snapshot_date=snap.snapshot_date,
    )


@router.post(
    "/trades/auto-buy",
    response_model=AutoBuyResponse,
    dependencies=[Depends(require_write_key)],
)
def run_morning_auto_buy(
    account: str = Query(default="auto", pattern="^(auto|momentum)$"),
    ignore_disabled: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> AutoBuyResponse:
    return auto_buy_next_open(db, ignore_disabled=ignore_disabled, account=account)
