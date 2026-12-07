"""Paper portfolio state, trade lifecycle, trailing SL, and conservative EOD exit resolution."""

from dataclasses import dataclass
from datetime import date
from typing import Optional

from fastapi import HTTPException, status
import pandas as pd
from sqlalchemy import desc, select
from sqlalchemy.orm import Session, selectinload
import yfinance as yf

from backend.app.models import EquitySnapshot, PaperTrade, PortfolioConfig, ScanRun
from backend.app.schemas import (
    AutoBuyResponse,
    AutoBuySkipItem,
    PaperTradeBuyRequest,
    PaperTradeCloseRequest,
    PaperTradeOut,
)
from backend.app.services.quote_service import get_live_quotes
from backend.app.services.scanner_service import (
    ensure_portfolio_config,
    normalize_account,
    strategy_for_account,
)


@dataclass
class PortfolioState:
    config: PortfolioConfig
    available_cash: float
    deployed_cost: float
    holdings_value: float
    realized_pnl: float
    unrealized_pnl: float
    mtm_equity: float
    cumulative_return_pct: float
    open_slots: int
    next_slot_allocation: float
    closed_trades_count: int
    win_rate_pct: float
    latest_scan: Optional[ScanRun]


def get_portfolio_state(
    db: Session,
    live_quotes: Optional[dict[str, float]] = None,
    account: str = "auto",
) -> PortfolioState:
    """Computes complete real-time portfolio accounting for `account` ('auto', 'momentum', or 'manual')."""
    acc = normalize_account(account)
    cfg = ensure_portfolio_config(db, account=acc)
    trades = db.scalars(select(PaperTrade).where(PaperTrade.account == acc)).all()
    closed = [t for t in trades if t.status == "CLOSED"]
    open_trades = [t for t in trades if t.status == "OPEN"]

    realized_pnl = round(sum(float(t.realized_pnl or 0.0) for t in closed), 2)
    deployed_cost = round(sum(float(t.invested_amount) for t in open_trades), 2)
    available_cash = round(float(cfg.initial_capital) + realized_pnl - deployed_cost, 2)

    quotes = live_quotes
    if quotes is None:
        quotes = get_live_quotes([t.symbol for t in open_trades]) if open_trades else {}

    holdings_value = round(
        sum(float(quotes.get(t.symbol, t.entry_price)) * int(t.qty) for t in open_trades),
        2,
    )
    unrealized_pnl = round(holdings_value - deployed_cost, 2)
    mtm_equity = round(available_cash + holdings_value, 2)
    cum_ret_pct = (
        round(((mtm_equity - float(cfg.initial_capital)) / float(cfg.initial_capital)) * 100.0, 2)
        if cfg.initial_capital > 0
        else 0.0
    )

    slot_target = mtm_equity / max(1, int(cfg.max_slots))
    next_slot = round(max(0.0, min(available_cash, slot_target)), 2)

    wins = sum(1 for t in closed if float(t.realized_pnl or 0.0) > 0)
    win_rate = round((wins / len(closed)) * 100.0, 2) if closed else 0.0

    strat = strategy_for_account(acc)
    latest_scan = db.scalar(
        select(ScanRun).where(ScanRun.strategy == strat).order_by(desc(ScanRun.bar_date)).limit(1)
    )
    if latest_scan is None:
        latest_scan = db.scalar(select(ScanRun).order_by(desc(ScanRun.bar_date)).limit(1))

    return PortfolioState(
        config=cfg,
        available_cash=available_cash,
        deployed_cost=deployed_cost,
        holdings_value=holdings_value,
        realized_pnl=realized_pnl,
        unrealized_pnl=unrealized_pnl,
        mtm_equity=mtm_equity,
        cumulative_return_pct=cum_ret_pct,
        open_slots=len(open_trades),
        next_slot_allocation=next_slot,
        closed_trades_count=len(closed),
        win_rate_pct=win_rate,
        latest_scan=latest_scan,
    )


def enrich_trade_out(trade: PaperTrade, quotes: dict[str, float]) -> PaperTradeOut:
    """Enriches OPEN trades with live CMP, unrealized P&L, Target/SL distances, and Action Alert."""
    out = PaperTradeOut.model_validate(trade)
    if trade.status == "OPEN":
        cmp_px = float(quotes.get(trade.symbol, trade.entry_price))
        cur_val = round(cmp_px * int(trade.qty), 2)
        unr_pnl = round(cur_val - float(trade.invested_amount), 2)
        unr_pct = round((unr_pnl / float(trade.invested_amount)) * 100.0, 2) if trade.invested_amount > 0 else 0.0

        dist_tgt: Optional[float] = None
        if trade.target_price is not None and cmp_px > 0:
            dist_tgt = round(((float(trade.target_price) - cmp_px) / cmp_px) * 100.0, 2)

        effective_sl = float(trade.sl_price)
        if trade.exit_mode == "trailing_sl" and trade.trail_pct:
            live_peak = max(float(trade.peak_price or trade.entry_price), cmp_px)
            effective_sl = max(effective_sl, round(live_peak * (1.0 - float(trade.trail_pct) / 100.0), 2))
            out.peak_price = round(live_peak, 2)
            out.sl_price = effective_sl

        dist_sl = round(((cmp_px - effective_sl) / cmp_px) * 100.0, 2) if cmp_px > 0 else 0.0

        if trade.target_price is not None and cmp_px >= float(trade.target_price):
            alert = "TARGET HIT"
        elif cmp_px <= effective_sl:
            alert = "SL HIT"
        else:
            alert = "HOLD"

        out.live_cmp = round(cmp_px, 2)
        out.current_value = cur_val
        out.unrealized_pnl = unr_pnl
        out.unrealized_pct = unr_pct
        out.dist_to_target_pct = dist_tgt
        out.dist_to_sl_pct = dist_sl
        out.action_alert = alert
    return out


def open_paper_trade(db: Session, req: PaperTradeBuyRequest) -> PaperTrade:
    """Opens a paper trade for req.account ('auto', 'momentum', or 'manual') after validating entry guards."""
    sym = req.symbol.strip().upper().removesuffix(".NS")
    acc = normalize_account(req.account)
    state = get_portfolio_state(db, live_quotes={}, account=acc)
    cfg = state.config

    open_trades = db.scalars(
        select(PaperTrade).where(PaperTrade.status == "OPEN", PaperTrade.account == acc)
    ).all()
    if any(t.symbol == sym for t in open_trades):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"{sym} is already held in open positions.",
        )

    invested = round(float(req.entry_price) * int(req.qty), 2)

    if not req.allow_regime_override and float(cfg.min_breadth_pct) > 0:
        if state.latest_scan is not None and float(state.latest_scan.breadth_pct) <= float(cfg.min_breadth_pct):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Market Breadth ({state.latest_scan.breadth_pct:.2f}%) is <= "
                    f"{cfg.min_breadth_pct:g}% (Risk-Off). Enable override to force entry."
                ),
            )
        if len(open_trades) >= int(cfg.max_slots):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"All {cfg.max_slots} portfolio slots are currently filled.",
            )
        if invested > state.available_cash + 1e-6:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Insufficient cash (need Rs {invested:,.2f}, available Rs {state.available_cash:,.2f}).",
            )

    entry_px = round(float(req.entry_price), 2)
    if cfg.exit_mode == "trailing_sl":
        trail_pct = float(cfg.trail_pct or cfg.sl_pct or 20.0)
        target_price = None
        peak_price = entry_px
        sl_price = round(peak_price * (1.0 - trail_pct / 100.0), 2)
    else:
        trail_pct = None
        peak_price = None
        target_price = round(entry_px * (1.0 + float(cfg.target_pct) / 100.0), 2)
        sl_price = round(entry_px * (1.0 - float(cfg.sl_pct) / 100.0), 2)

    trade = PaperTrade(
        account=acc,
        symbol=sym,
        company_name=req.company_name.strip() or sym,
        status="OPEN",
        entry_date=req.entry_date,
        entry_price=entry_px,
        qty=int(req.qty),
        invested_amount=invested,
        exit_mode=cfg.exit_mode,
        target_price=target_price,
        sl_price=sl_price,
        trail_pct=trail_pct,
        peak_price=peak_price,
        mom_6m_pct=req.mom_6m_pct,
        setup_date=req.setup_date,
        scan_signal_id=req.scan_signal_id,
        notes=req.notes.strip(),
        allow_regime_override=bool(req.allow_regime_override),
    )
    db.add(trade)
    db.commit()
    db.refresh(trade)
    return trade


def close_paper_trade(db: Session, trade_id: int, req: PaperTradeCloseRequest) -> PaperTrade:
    """Closes an OPEN paper trade cleanly with P&L and holding-period calculations."""
    trade = db.get(PaperTrade, trade_id)
    if trade is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trade not found.")
    if trade.status != "OPEN":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Trade is already closed.")
    if req.exit_date < trade.entry_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="exit_date cannot be earlier than entry_date.",
        )

    exit_val = float(req.exit_price) * int(trade.qty)
    realized = round(exit_val - float(trade.invested_amount), 2)
    ret_pct = round((realized / float(trade.invested_amount)) * 100.0, 2) if trade.invested_amount > 0 else 0.0
    hold_days = (req.exit_date - trade.entry_date).days

    trade.status = "CLOSED"
    trade.exit_date = req.exit_date
    trade.exit_price = round(float(req.exit_price), 2)
    trade.exit_reason = req.exit_reason
    trade.realized_pnl = realized
    trade.return_pct = ret_pct
    trade.hold_days = int(hold_days)
    if req.notes is not None:
        trade.notes = req.notes.strip()

    db.commit()
    db.refresh(trade)
    return trade


def delete_paper_trade(db: Session, trade_id: int) -> str:
    trade = db.get(PaperTrade, trade_id)
    if trade is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trade not found.")
    acc = trade.account
    db.delete(trade)
    db.commit()
    return acc


def evaluate_conservative_bar_exit(
    open_px: float,
    high_px: float,
    low_px: float,
    target_price: float,
    sl_price: float,
) -> tuple[Optional[float], Optional[str]]:
    """
    Checks exits strictly in conservative backtester order:
      1. Open <= SL     -> (Open, 'SL_GAP')
      2. Open >= Target -> (Open, 'TARGET_GAP')
      3. Low <= SL      -> (SL, 'SL')
      4. High >= Target -> (Target, 'TARGET')
    """
    if open_px <= sl_price:
        return round(float(open_px), 2), "SL_GAP"
    if open_px >= target_price:
        return round(float(open_px), 2), "TARGET_GAP"
    if low_px <= sl_price:
        return round(float(sl_price), 2), "SL"
    if high_px >= target_price:
        return round(float(target_price), 2), "TARGET"
    return None, None


def evaluate_trailing_bar_exit(
    open_px: float,
    high_px: float,
    low_px: float,
    peak_price: float,
    trail_pct: float,
) -> tuple[Optional[float], Optional[str], float, float]:
    """
    Evaluates a trailing stoploss bar using prior peak (no intrabar lookahead):
      1. Check Open <= trail_sl -> (Open, 'TRAIL_SL_GAP')
      2. Check Low  <= trail_sl -> (trail_sl, 'TRAIL_SL')
      3. Otherwise update peak = max(peak, High) and ratchet trail_sl upward.
    """
    mult = 1.0 - (float(trail_pct) / 100.0)
    cur_peak = round(float(peak_price), 2)
    trail_sl = round(cur_peak * mult, 2)

    if open_px <= trail_sl:
        return round(float(open_px), 2), "TRAIL_SL_GAP", cur_peak, trail_sl
    if low_px <= trail_sl:
        return trail_sl, "TRAIL_SL", cur_peak, trail_sl

    new_peak = round(max(cur_peak, float(high_px)), 2)
    new_sl = round(new_peak * mult, 2)
    return None, None, new_peak, new_sl


def _fetch_ohlc_history(symbols: list[str], start_date: date) -> dict[str, pd.DataFrame]:
    """Fetches daily OHLC bars per symbol starting from `start_date`."""
    if not symbols:
        return {}
    yf_tickers = [f"{s}.NS" for s in symbols]
    raw = yf.download(
        tickers=yf_tickers,
        start=start_date.strftime("%Y-%m-%d"),
        interval="1d",
        auto_adjust=False,
        progress=False,
        threads=True,
    )
    if raw is None or raw.empty:
        return {}

    out: dict[str, pd.DataFrame] = {}
    if isinstance(raw.columns, pd.MultiIndex):
        for sym in symbols:
            tkr = f"{sym}.NS"
            sub = {}
            for col in ("Open", "High", "Low", "Close"):
                if (col, tkr) in raw.columns:
                    sub[col] = raw[(col, tkr)]
            if len(sub) == 4:
                df = pd.DataFrame(sub).dropna()
                if not df.empty:
                    out[sym] = df
    else:
        sym = symbols[0]
        if {"Open", "High", "Low", "Close"}.issubset(set(raw.columns)):
            df = raw[["Open", "High", "Low", "Close"]].dropna()
            if not df.empty:
                out[sym] = df
    return out


def process_eod_exits(
    db: Session,
    ohlc_by_symbol: Optional[dict[str, pd.DataFrame]] = None,
    account: str = "auto",
) -> list[PaperTrade]:
    """
    Evaluates all OPEN paper trades for `account` against daily OHLC bars strictly AFTER entry_date
    (and for trailing SL trades, ratchets peak_price & sl_price chronologically without re-evaluating processed bars).
    """
    acc = normalize_account(account)
    open_trades = db.scalars(
        select(PaperTrade).where(PaperTrade.status == "OPEN", PaperTrade.account == acc)
    ).all()
    if not open_trades:
        return []

    bars_map = ohlc_by_symbol
    if bars_map is None:
        earliest = min(t.last_trail_bar_date or t.entry_date for t in open_trades)
        symbols = sorted({t.symbol for t in open_trades})
        bars_map = _fetch_ohlc_history(symbols, start_date=earliest)

    closed_now: list[PaperTrade] = []
    updated_trailing = False

    for trade in open_trades:
        df = bars_map.get(trade.symbol)
        if df is None or df.empty:
            continue

        is_trailing = trade.exit_mode == "trailing_sl"
        trail_pct = float(trade.trail_pct or 20.0)
        peak = float(trade.peak_price or trade.entry_price)
        last_processed = trade.last_trail_bar_date or trade.entry_date

        for idx, row in df.sort_index().iterrows():
            bar_dt = pd.Timestamp(idx).date()
            if is_trailing:
                if bar_dt <= last_processed:
                    continue
            elif bar_dt <= trade.entry_date:
                continue

            o_px = float(row["Open"])
            h_px = float(row["High"])
            l_px = float(row["Low"])

            if is_trailing:
                exit_px, reason, peak, new_sl = evaluate_trailing_bar_exit(
                    open_px=o_px,
                    high_px=h_px,
                    low_px=l_px,
                    peak_price=peak,
                    trail_pct=trail_pct,
                )
                trade.peak_price = peak
                trade.sl_price = new_sl
                trade.last_trail_bar_date = bar_dt
                updated_trailing = True
            else:
                exit_px, reason = evaluate_conservative_bar_exit(
                    open_px=o_px,
                    high_px=h_px,
                    low_px=l_px,
                    target_price=float(trade.target_price or (trade.entry_price * 1.2)),
                    sl_price=float(trade.sl_price),
                )

            if exit_px is not None and reason is not None:
                exit_val = float(exit_px) * int(trade.qty)
                realized = round(exit_val - float(trade.invested_amount), 2)
                ret_pct = round((realized / float(trade.invested_amount)) * 100.0, 2) if trade.invested_amount > 0 else 0.0
                trade.status = "CLOSED"
                trade.exit_date = bar_dt
                trade.exit_price = exit_px
                trade.exit_reason = reason
                trade.realized_pnl = realized
                trade.return_pct = ret_pct
                trade.hold_days = (bar_dt - trade.entry_date).days
                closed_now.append(trade)
                break

    if closed_now or updated_trailing:
        db.commit()
        for t in closed_now:
            db.refresh(t)
    return closed_now


def record_equity_snapshot(
    db: Session,
    snapshot_date: Optional[date] = None,
    breadth_pct: Optional[float] = None,
    live_quotes: Optional[dict[str, float]] = None,
    account: str = "auto",
) -> EquitySnapshot:
    """Upserts an EquitySnapshot row for `(account, snapshot_date)`."""
    acc = normalize_account(account)
    state = get_portfolio_state(db, live_quotes=live_quotes, account=acc)
    snap_dt = snapshot_date or (state.latest_scan.bar_date if state.latest_scan else date.today())
    br = breadth_pct if breadth_pct is not None else (state.latest_scan.breadth_pct if state.latest_scan else None)

    existing = db.scalar(
        select(EquitySnapshot).where(
            EquitySnapshot.account == acc,
            EquitySnapshot.snapshot_date == snap_dt,
        )
    )
    if existing is None:
        snap = EquitySnapshot(
            account=acc,
            snapshot_date=snap_dt,
            cash=state.available_cash,
            holdings_value=state.holdings_value,
            total_equity=state.mtm_equity,
            open_positions_count=state.open_slots,
            realized_pnl_cum=state.realized_pnl,
            breadth_pct=br,
        )
        db.add(snap)
        db.commit()
        db.refresh(snap)
        return snap

    existing.cash = state.available_cash
    existing.holdings_value = state.holdings_value
    existing.total_equity = state.mtm_equity
    existing.open_positions_count = state.open_slots
    existing.realized_pnl_cum = state.realized_pnl
    existing.breadth_pct = br
    db.commit()
    db.refresh(existing)
    return existing


def _fetch_todays_open_prices(symbols: list[str], trade_dt: date) -> dict[str, float]:
    """Fetches today's NSE opening price (`Open`) ONLY when latest bar date matches `trade_dt`."""
    if not symbols:
        return {}
    yf_tickers = [f"{s}.NS" for s in symbols]
    try:
        raw = yf.download(
            tickers=yf_tickers,
            period="5d",
            interval="1d",
            auto_adjust=False,
            progress=False,
            threads=True,
        )
    except Exception:
        return {}

    if raw is None or raw.empty or "Open" not in raw:
        return {}

    open_part = raw["Open"]
    out: dict[str, float] = {}
    if isinstance(open_part, pd.Series):
        series = open_part.dropna()
        if not series.empty and len(symbols) == 1:
            last_dt = pd.Timestamp(series.index[-1]).date()
            if last_dt == trade_dt and float(series.iloc[-1]) > 0:
                out[symbols[0]] = round(float(series.iloc[-1]), 2)
        return out

    for sym in symbols:
        tkr = f"{sym}.NS"
        if tkr in open_part.columns:
            series = open_part[tkr].dropna()
            if not series.empty:
                last_dt = pd.Timestamp(series.index[-1]).date()
                px = float(series.iloc[-1])
                if last_dt == trade_dt and px > 0:
                    out[sym] = round(px, 2)
    return out


def auto_buy_next_open(
    db: Session,
    trade_date: Optional[date] = None,
    open_prices_by_symbol: Optional[dict[str, float]] = None,
    ignore_disabled: bool = False,
    account: str = "auto",
) -> AutoBuyResponse:
    """
    Executes morning Open paper buys (09:25 AM IST) for `account` ('auto' or 'momentum'):
      - 'auto' (Inside Bar): Mon-Fri, Max 3/day, Gap <= +2%, Fixed +20%/-10%.
      - 'momentum' (Weekly Momentum): Scheduled on Mondays only (from Friday scan), Gap <= +5%, 20% Trailing SL.
    """
    acc = normalize_account(account)
    if acc == "manual":
        acc = "auto"
    strat = strategy_for_account(acc)
    cfg = ensure_portfolio_config(db, account=acc)
    trade_dt = trade_date or date.today()

    if not cfg.auto_trade_enabled and not ignore_disabled:
        return AutoBuyResponse(
            trade_date=trade_dt,
            opened_count=0,
            opened_trades=[],
            skipped=[],
            status_message="Auto-trading is disabled in PortfolioConfig.",
        )

    if acc == "momentum" and not ignore_disabled and trade_dt.weekday() != 0:
        return AutoBuyResponse(
            trade_date=trade_dt,
            opened_count=0,
            opened_trades=[],
            skipped=[],
            status_message=f"Weekly Momentum Auto-Buy runs on Mondays only (skipped {trade_dt.strftime('%A')}).",
        )

    latest_scan = db.scalar(
        select(ScanRun)
        .where(ScanRun.strategy == strat)
        .options(selectinload(ScanRun.signals))
        .order_by(desc(ScanRun.bar_date))
        .limit(1)
    )
    if latest_scan is None:
        return AutoBuyResponse(
            trade_date=trade_dt,
            opened_count=0,
            opened_trades=[],
            skipped=[],
            status_message=f"No EOD ScanRun found yet for {strat}.",
        )

    if latest_scan.bar_date >= trade_dt:
        return AutoBuyResponse(
            trade_date=trade_dt,
            scan_bar_date=latest_scan.bar_date,
            regime_status=latest_scan.regime_status,
            opened_count=0,
            opened_trades=[],
            skipped=[],
            status_message=f"Latest scan ({latest_scan.bar_date}) is not prior to {trade_dt}; skipping.",
        )

    if float(cfg.min_breadth_pct) > 0 and float(latest_scan.breadth_pct) <= float(cfg.min_breadth_pct):
        return AutoBuyResponse(
            trade_date=trade_dt,
            scan_bar_date=latest_scan.bar_date,
            regime_status=latest_scan.regime_status,
            opened_count=0,
            opened_trades=[],
            skipped=[],
            status_message=(
                f"Risk-Off regime ({latest_scan.breadth_pct:.2f}% <= {cfg.min_breadth_pct:g}%); "
                "0 auto-buys executed."
            ),
        )

    signals = sorted(latest_scan.signals, key=lambda s: s.rank)
    if not signals:
        return AutoBuyResponse(
            trade_date=trade_dt,
            scan_bar_date=latest_scan.bar_date,
            regime_status=latest_scan.regime_status,
            opened_count=0,
            opened_trades=[],
            skipped=[],
            status_message=f"0 qualifying buy signals in scan {latest_scan.bar_date}.",
        )

    trades_today = db.scalars(
        select(PaperTrade).where(PaperTrade.account == acc, PaperTrade.entry_date == trade_dt)
    ).all()
    already_today = len(trades_today)
    daily_remaining = max(0, int(cfg.max_buys_per_day) - already_today)
    if daily_remaining == 0:
        return AutoBuyResponse(
            trade_date=trade_dt,
            scan_bar_date=latest_scan.bar_date,
            regime_status=latest_scan.regime_status,
            opened_count=0,
            opened_trades=[],
            skipped=[],
            status_message=f"Daily auto-buy cap reached ({already_today}/{cfg.max_buys_per_day}).",
        )

    open_map = open_prices_by_symbol
    if open_map is None:
        open_map = _fetch_todays_open_prices([s.symbol for s in signals], trade_dt=trade_dt)
        if not open_map:
            return AutoBuyResponse(
                trade_date=trade_dt,
                scan_bar_date=latest_scan.bar_date,
                regime_status=latest_scan.regime_status,
                opened_count=0,
                opened_trades=[],
                skipped=[],
                status_message=f"No opening market bar available for {trade_dt} (NSE holiday or pre-open).",
            )

    state = get_portfolio_state(db, live_quotes=open_map, account=acc)
    available_cash = state.available_cash
    mtm_equity = state.mtm_equity
    open_trades = db.scalars(
        select(PaperTrade).where(PaperTrade.status == "OPEN", PaperTrade.account == acc)
    ).all()
    closed_today = db.scalars(
        select(PaperTrade).where(PaperTrade.status == "CLOSED", PaperTrade.account == acc, PaperTrade.exit_date == trade_dt)
    ).all()
    held_symbols = {t.symbol for t in open_trades}
    exited_today_symbols = {t.symbol for t in closed_today}
    open_slots_cnt = len(open_trades)
    slot_target = mtm_equity / max(1, int(cfg.max_slots))

    opened_trades: list[PaperTrade] = []
    skipped: list[AutoBuySkipItem] = []

    for sig in signals:
        if len(opened_trades) >= daily_remaining:
            break
        if open_slots_cnt >= int(cfg.max_slots):
            skipped.append(AutoBuySkipItem(symbol=sig.symbol, rank=sig.rank, reason="Max slots reached"))
            break
        if sig.symbol in held_symbols:
            skipped.append(AutoBuySkipItem(symbol=sig.symbol, rank=sig.rank, reason="Already held"))
            continue
        if acc == "momentum" and sig.symbol in exited_today_symbols:
            skipped.append(AutoBuySkipItem(symbol=sig.symbol, rank=sig.rank, reason="Exited today (no same-day rebuy)"))
            continue

        open_px = open_map.get(sig.symbol)
        if open_px is None or open_px <= 0:
            skipped.append(AutoBuySkipItem(symbol=sig.symbol, rank=sig.rank, reason="Missing today open price"))
            continue

        gap_pct = ((float(open_px) / float(sig.entry_price)) - 1.0) * 100.0
        if gap_pct > float(cfg.max_gap_up_pct) + 1e-9:
            skipped.append(
                AutoBuySkipItem(
                    symbol=sig.symbol,
                    rank=sig.rank,
                    reason=f"Gap {gap_pct:+.2f}% > +{cfg.max_gap_up_pct:g}%",
                )
            )
            continue

        alloc = min(available_cash, slot_target)
        qty = int(alloc // float(open_px))
        if qty <= 0:
            skipped.append(
                AutoBuySkipItem(
                    symbol=sig.symbol,
                    rank=sig.rank,
                    reason=f"Insufficient allocation (Rs {alloc:,.0f} < Open Rs {open_px:,.2f})",
                )
            )
            continue

        open_px_f = round(float(open_px), 2)
        invested = round(open_px_f * qty, 2)
        if cfg.exit_mode == "trailing_sl":
            trail_pct = float(cfg.trail_pct or cfg.sl_pct or 20.0)
            target_price = None
            peak_price = open_px_f
            sl_price = round(open_px_f * (1.0 - trail_pct / 100.0), 2)
        else:
            trail_pct = None
            peak_price = None
            target_price = round(open_px_f * (1.0 + float(cfg.target_pct) / 100.0), 2)
            sl_price = round(open_px_f * (1.0 - float(cfg.sl_pct) / 100.0), 2)

        trade = PaperTrade(
            account=acc,
            symbol=sig.symbol,
            company_name=sig.company_name,
            status="OPEN",
            entry_date=trade_dt,
            entry_price=open_px_f,
            qty=qty,
            invested_amount=invested,
            exit_mode=cfg.exit_mode,
            target_price=target_price,
            sl_price=sl_price,
            trail_pct=trail_pct,
            peak_price=peak_price,
            mom_6m_pct=sig.mom_6m_pct,
            setup_date=sig.setup_date,
            scan_signal_id=sig.id,
            notes=f"Auto-Buy 9:25 Open ({strat}) | Rank #{sig.rank} | Gap {gap_pct:+.2f}%",
            allow_regime_override=False,
        )
        db.add(trade)
        available_cash = round(available_cash - invested, 2)
        held_symbols.add(sig.symbol)
        open_slots_cnt += 1
        opened_trades.append(trade)

    if opened_trades:
        db.commit()
        for t in opened_trades:
            db.refresh(t)
        record_equity_snapshot(db, snapshot_date=trade_dt, live_quotes=open_map, account=acc)

    msg = (
        f"Auto-bought {len(opened_trades)} position(s) at {trade_dt} Open "
        f"(skipped {len(skipped)})."
    )
    return AutoBuyResponse(
        trade_date=trade_dt,
        scan_bar_date=latest_scan.bar_date,
        regime_status=latest_scan.regime_status,
        opened_count=len(opened_trades),
        opened_trades=[enrich_trade_out(t, open_map) for t in opened_trades],
        skipped=skipped,
        status_message=msg,
    )
