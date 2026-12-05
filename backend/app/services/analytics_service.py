"""Month-by-Month, Year-on-Year, Drawdown, Equity Curve, and CSV export analytics."""

import csv
import io

from sqlalchemy import asc, select
from sqlalchemy.orm import Session

from backend.app.models import EquitySnapshot, PaperTrade
from backend.app.schemas import (
    AnalyticsSummaryResponse,
    BenchmarkMetrics,
    EquityPointOut,
    MonthlyAnalyticsRow,
    YearlyAnalyticsRow,
)
from backend.app.services.portfolio_service import get_portfolio_state

BENCHMARK_10Y = BenchmarkMetrics(
    span="2016-12-05 to 2026-12-04",
    initial_capital=500_000.0,
    final_equity=6_785_315.0,
    cagr_pct=29.81,
    max_drawdown_pct=-24.75,
    closed_trades=590,
    win_rate_pct=49.66,
    positive_years="9 / 10",
)


def _compute_max_drawdown(values: list[float]) -> float:
    if not values:
        return 0.0
    peak = values[0]
    max_dd = 0.0
    for val in values:
        if val > peak:
            peak = val
        if peak > 0:
            dd = ((val - peak) / peak) * 100.0
            if dd < max_dd:
                max_dd = dd
    return round(max_dd, 2)


def get_equity_curve(db: Session, account: str = "auto") -> list[EquityPointOut]:
    """Returns chronological EquitySnapshot series for `account` with running drawdown %."""
    snaps = db.scalars(
        select(EquitySnapshot)
        .where(EquitySnapshot.account == account)
        .order_by(asc(EquitySnapshot.snapshot_date))
    ).all()
    if not snaps:
        return []

    peak = float(snaps[0].total_equity)
    out: list[EquityPointOut] = []
    for s in snaps:
        eq = float(s.total_equity)
        if eq > peak:
            peak = eq
        dd = ((eq - peak) / peak) * 100.0 if peak > 0 else 0.0
        out.append(
            EquityPointOut(
                date=s.snapshot_date,
                total_equity=round(eq, 2),
                cash=round(float(s.cash), 2),
                holdings_value=round(float(s.holdings_value), 2),
                open_positions_count=int(s.open_positions_count),
                realized_pnl_cum=round(float(s.realized_pnl_cum), 2),
                drawdown_pct=round(dd, 2),
                breadth_pct=round(float(s.breadth_pct), 2) if s.breadth_pct is not None else None,
            )
        )
    return out


def get_analytics_summary(db: Session, account: str = "auto") -> AnalyticsSummaryResponse:
    state = get_portfolio_state(db, account=account)
    closed = db.scalars(
        select(PaperTrade)
        .where(PaperTrade.status == "CLOSED", PaperTrade.account == account)
        .order_by(asc(PaperTrade.exit_date))
    ).all()

    total_closed = len(closed)
    wins_list = [t for t in closed if float(t.realized_pnl or 0.0) > 0]
    losses_list = [t for t in closed if float(t.realized_pnl or 0.0) <= 0]

    win_rate = round((len(wins_list) / total_closed) * 100.0, 2) if total_closed else 0.0
    avg_ret = round(sum(float(t.return_pct or 0.0) for t in closed) / total_closed, 2) if total_closed else 0.0
    avg_win = round(sum(float(t.return_pct or 0.0) for t in wins_list) / len(wins_list), 2) if wins_list else 0.0
    avg_loss = round(sum(float(t.return_pct or 0.0) for t in losses_list) / len(losses_list), 2) if losses_list else 0.0

    gross_profit = sum(float(t.realized_pnl or 0.0) for t in wins_list)
    gross_loss = abs(sum(float(t.realized_pnl or 0.0) for t in losses_list))
    pf = round(gross_profit / gross_loss, 2) if gross_loss > 0 else None
    avg_hold = round(sum(int(t.hold_days or 0) for t in closed) / total_closed, 1) if total_closed else 0.0

    eq_curve = get_equity_curve(db, account=account)
    if eq_curve:
        max_dd = _compute_max_drawdown([float(state.config.initial_capital)] + [p.total_equity for p in eq_curve])
    else:
        # Fallback curve across closed trade equity path if snapshots not yet recorded
        running = float(state.config.initial_capital)
        vals = [running]
        for t in closed:
            running += float(t.realized_pnl or 0.0)
            vals.append(running)
        max_dd = _compute_max_drawdown(vals)

    return AnalyticsSummaryResponse(
        total_closed_trades=total_closed,
        open_trades_count=state.open_slots,
        wins=len(wins_list),
        losses=len(losses_list),
        win_rate_pct=win_rate,
        avg_return_pct=avg_ret,
        avg_win_pct=avg_win,
        avg_loss_pct=avg_loss,
        profit_factor=pf,
        avg_hold_days=avg_hold,
        realized_pnl=state.realized_pnl,
        unrealized_pnl=state.unrealized_pnl,
        mtm_equity=state.mtm_equity,
        cumulative_return_pct=state.cumulative_return_pct,
        max_drawdown_pct=max_dd,
        benchmark_10y=BENCHMARK_10Y,
    )


def get_monthly_analytics(db: Session, account: str = "auto") -> list[MonthlyAnalyticsRow]:
    """Groups closed trades for `account` by exit YYYY-MM and computes monthly compounded return %."""
    state = get_portfolio_state(db, live_quotes={}, account=account)
    closed = db.scalars(
        select(PaperTrade)
        .where(
            PaperTrade.status == "CLOSED",
            PaperTrade.account == account,
            PaperTrade.exit_date.is_not(None),
        )
        .order_by(asc(PaperTrade.exit_date))
    ).all()
    if not closed:
        return []

    by_month: dict[str, list[PaperTrade]] = {}
    for t in closed:
        ym = t.exit_date.strftime("%Y-%m")  # type: ignore[union-attr]
        by_month.setdefault(ym, []).append(t)

    rows: list[MonthlyAnalyticsRow] = []
    running_equity = float(state.config.initial_capital)
    for ym in sorted(by_month.keys()):
        grp = by_month[ym]
        cnt = len(grp)
        wins = sum(1 for t in grp if float(t.realized_pnl or 0.0) > 0)
        losses = cnt - wins
        pnl = round(sum(float(t.realized_pnl or 0.0) for t in grp), 2)
        avg_ret = round(sum(float(t.return_pct or 0.0) for t in grp) / cnt, 2)
        wr = round((wins / cnt) * 100.0, 2)
        base_eq = running_equity if running_equity > 0 else float(state.config.initial_capital)
        m_ret = round((pnl / base_eq) * 100.0, 2) if base_eq > 0 else 0.0
        running_equity += pnl

        rows.append(
            MonthlyAnalyticsRow(
                month=ym,
                closed_trades=cnt,
                wins=wins,
                losses=losses,
                win_rate_pct=wr,
                avg_return_pct=avg_ret,
                realized_pnl=pnl,
                monthly_return_pct=m_ret,
            )
        )
    return rows


def get_yearly_analytics(db: Session, account: str = "auto") -> list[YearlyAnalyticsRow]:
    """Groups closed trades and equity snapshots for `account` by calendar year YYYY."""
    state = get_portfolio_state(db, live_quotes={}, account=account)
    closed = db.scalars(
        select(PaperTrade)
        .where(
            PaperTrade.status == "CLOSED",
            PaperTrade.account == account,
            PaperTrade.exit_date.is_not(None),
        )
        .order_by(asc(PaperTrade.exit_date))
    ).all()
    snaps = db.scalars(
        select(EquitySnapshot)
        .where(EquitySnapshot.account == account)
        .order_by(asc(EquitySnapshot.snapshot_date))
    ).all()

    years_set = {t.exit_date.year for t in closed if t.exit_date} | {s.snapshot_date.year for s in snaps}
    if not years_set:
        return []

    by_year: dict[int, list[PaperTrade]] = {}
    for t in closed:
        if t.exit_date:
            by_year.setdefault(t.exit_date.year, []).append(t)

    snaps_by_year: dict[int, list[float]] = {}
    for s in snaps:
        snaps_by_year.setdefault(s.snapshot_date.year, []).append(float(s.total_equity))

    rows: list[YearlyAnalyticsRow] = []
    running_equity = float(state.config.initial_capital)
    for yr in sorted(years_set):
        grp = by_year.get(yr, [])
        cnt = len(grp)
        wins = sum(1 for t in grp if float(t.realized_pnl or 0.0) > 0)
        losses = cnt - wins
        pnl = round(sum(float(t.realized_pnl or 0.0) for t in grp), 2)
        avg_ret = round(sum(float(t.return_pct or 0.0) for t in grp) / cnt, 2) if cnt else 0.0
        wr = round((wins / cnt) * 100.0, 2) if cnt else 0.0
        base_eq = running_equity if running_equity > 0 else float(state.config.initial_capital)
        yr_ret = round((pnl / base_eq) * 100.0, 2) if base_eq > 0 else 0.0

        # Intra-year Max DD from snapshots if present, else from realized progression
        if yr in snaps_by_year:
            dd = _compute_max_drawdown([base_eq] + snaps_by_year[yr])
        else:
            seq = [base_eq]
            cur = base_eq
            for t in grp:
                cur += float(t.realized_pnl or 0.0)
                seq.append(cur)
            dd = _compute_max_drawdown(seq)

        running_equity += pnl
        rows.append(
            YearlyAnalyticsRow(
                year=yr,
                closed_trades=cnt,
                wins=wins,
                losses=losses,
                win_rate_pct=wr,
                avg_return_pct=avg_ret,
                realized_pnl=pnl,
                annual_return_pct=yr_ret,
                max_drawdown_pct=dd,
            )
        )
    return rows


def export_trades_csv(db: Session, status_filter: str = "ALL", account: str = "auto") -> str:
    """Serializes paper trades for `account` to CSV text."""
    q = (
        select(PaperTrade)
        .where(PaperTrade.account == account)
        .order_by(asc(PaperTrade.entry_date), asc(PaperTrade.id))
    )
    if status_filter.upper() in ("OPEN", "CLOSED"):
        q = q.where(PaperTrade.status == status_filter.upper())
    trades = db.scalars(q).all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "ID",
            "Status",
            "Symbol",
            "Company_Name",
            "Entry_Date",
            "Entry_Price",
            "Qty",
            "Invested_Amount",
            "Target_Price",
            "SL_Price",
            "Mom_6M_%",
            "Exit_Date",
            "Exit_Price",
            "Exit_Reason",
            "Realized_PnL",
            "Return_%",
            "Hold_Days",
            "Notes",
        ]
    )
    for t in trades:
        writer.writerow(
            [
                t.id,
                t.status,
                t.symbol,
                t.company_name,
                t.entry_date.isoformat(),
                t.entry_price,
                t.qty,
                t.invested_amount,
                t.target_price,
                t.sl_price,
                t.mom_6m_pct if t.mom_6m_pct is not None else "",
                t.exit_date.isoformat() if t.exit_date else "",
                t.exit_price if t.exit_price is not None else "",
                t.exit_reason or "",
                t.realized_pnl if t.realized_pnl is not None else "",
                t.return_pct if t.return_pct is not None else "",
                t.hold_days if t.hold_days is not None else "",
                t.notes,
            ]
        )
    return buf.getvalue()
