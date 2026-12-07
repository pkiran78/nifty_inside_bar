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
from backend.app.services.scanner_service import ensure_portfolio_config

# Verified 15-Year Survivorship-Free NSE Bhavcopy Dynamic Top-500 Benchmarks (Breadth Gate OFF, 10 bps/side slippage)
BENCHMARKS_15Y: dict[str, BenchmarkMetrics] = {
    "auto": BenchmarkMetrics(
        span="2011-12-05 to 2026-12-04 (15Y NSE Bhavcopy, 10bps)",
        initial_capital=500_000.0,
        final_equity=7_864_482.0,
        cagr_pct=20.17,
        max_drawdown_pct=-26.27,
        closed_trades=968,
        win_rate_pct=44.63,
        positive_years="11 / 15",
    ),
    "momentum": BenchmarkMetrics(
        span="2011-12-05 to 2026-12-04 (15Y NSE Bhavcopy, 10bps)",
        initial_capital=500_000.0,
        final_equity=9_990_825.0,
        cagr_pct=22.10,
        max_drawdown_pct=-32.10,
        closed_trades=926,
        win_rate_pct=42.12,
        positive_years="12 / 15",
    ),
    "combined": BenchmarkMetrics(
        span="2011-12-05 to 2026-12-04 (15Y 50/50 Blend, 10bps)",
        initial_capital=1_000_000.0,
        final_equity=17_855_307.0,
        cagr_pct=21.19,
        max_drawdown_pct=-27.20,
        closed_trades=1894,
        win_rate_pct=43.40,
        positive_years="12 / 15",
    ),
}
BENCHMARK_10Y = BENCHMARKS_15Y["auto"]


def _accounts_for_scope(account: str) -> tuple[str, ...]:
    acc = (account or "auto").strip().lower()
    if acc == "combined":
        return ("auto", "momentum")
    if acc in ("auto", "momentum", "manual"):
        return (acc,)
    return ("auto",)


def _initial_capital_for_scope(db: Session, account: str) -> float:
    accs = _accounts_for_scope(account)
    return sum(float(ensure_portfolio_config(db, account=a).initial_capital) for a in accs)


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
    """Returns chronological EquitySnapshot series for `account` (or 'combined') with running drawdown %."""
    accs = _accounts_for_scope(account)
    snaps = db.scalars(
        select(EquitySnapshot)
        .where(EquitySnapshot.account.in_(accs))
        .order_by(asc(EquitySnapshot.snapshot_date))
    ).all()
    if not snaps:
        return []

    if len(accs) == 1:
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

    # Combined curve across 'auto' + 'momentum' by date
    by_date: dict = {}
    for s in snaps:
        by_date.setdefault(s.snapshot_date, {})[s.account] = s

    sorted_dates = sorted(by_date.keys())
    last_by_acc: dict[str, EquitySnapshot] = {}
    default_cap = {a: float(ensure_portfolio_config(db, account=a).initial_capital) for a in accs}
    merged_points = []
    for dt in sorted_dates:
        for a, snap in by_date[dt].items():
            last_by_acc[a] = snap
        cash = sum(float(last_by_acc[a].cash) if a in last_by_acc else default_cap[a] for a in accs)
        holdings = sum(float(last_by_acc[a].holdings_value) if a in last_by_acc else 0.0 for a in accs)
        total_eq = cash + holdings
        open_cnt = sum(int(last_by_acc[a].open_positions_count) if a in last_by_acc else 0 for a in accs)
        realized = sum(float(last_by_acc[a].realized_pnl_cum) if a in last_by_acc else 0.0 for a in accs)
        br = next((s.breadth_pct for s in by_date[dt].values() if s.breadth_pct is not None), None)
        merged_points.append((dt, cash, holdings, total_eq, open_cnt, realized, br))

    peak = merged_points[0][3]
    out = []
    for dt, cash, holdings, eq, open_cnt, realized, br in merged_points:
        if eq > peak:
            peak = eq
        dd = ((eq - peak) / peak) * 100.0 if peak > 0 else 0.0
        out.append(
            EquityPointOut(
                date=dt,
                total_equity=round(eq, 2),
                cash=round(cash, 2),
                holdings_value=round(holdings, 2),
                open_positions_count=open_cnt,
                realized_pnl_cum=round(realized, 2),
                drawdown_pct=round(dd, 2),
                breadth_pct=round(float(br), 2) if br is not None else None,
            )
        )
    return out


def get_analytics_summary(db: Session, account: str = "auto") -> AnalyticsSummaryResponse:
    accs = _accounts_for_scope(account)
    states = [get_portfolio_state(db, account=a) for a in accs]
    init_cap = sum(float(st.config.initial_capital) for st in states)
    realized_pnl = round(sum(st.realized_pnl for st in states), 2)
    unrealized_pnl = round(sum(st.unrealized_pnl for st in states), 2)
    mtm_equity = round(sum(st.mtm_equity for st in states), 2)
    open_slots = sum(st.open_slots for st in states)
    cum_ret_pct = round(((mtm_equity - init_cap) / init_cap) * 100.0, 2) if init_cap > 0 else 0.0

    closed = db.scalars(
        select(PaperTrade)
        .where(PaperTrade.status == "CLOSED", PaperTrade.account.in_(accs))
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
        max_dd = _compute_max_drawdown([init_cap] + [p.total_equity for p in eq_curve])
    else:
        running = init_cap
        vals = [running]
        for t in closed:
            running += float(t.realized_pnl or 0.0)
            vals.append(running)
        max_dd = _compute_max_drawdown(vals)

    bench = BENCHMARKS_15Y.get(account, BENCHMARK_10Y)
    return AnalyticsSummaryResponse(
        total_closed_trades=total_closed,
        open_trades_count=open_slots,
        wins=len(wins_list),
        losses=len(losses_list),
        win_rate_pct=win_rate,
        avg_return_pct=avg_ret,
        avg_win_pct=avg_win,
        avg_loss_pct=avg_loss,
        profit_factor=pf,
        avg_hold_days=avg_hold,
        realized_pnl=realized_pnl,
        unrealized_pnl=unrealized_pnl,
        mtm_equity=mtm_equity,
        cumulative_return_pct=cum_ret_pct,
        max_drawdown_pct=max_dd,
        benchmark_10y=bench,
    )


def get_monthly_analytics(db: Session, account: str = "auto") -> list[MonthlyAnalyticsRow]:
    """Groups closed trades for `account` (or 'combined') by exit YYYY-MM."""
    accs = _accounts_for_scope(account)
    init_cap = _initial_capital_for_scope(db, account)
    closed = db.scalars(
        select(PaperTrade)
        .where(
            PaperTrade.status == "CLOSED",
            PaperTrade.account.in_(accs),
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
    running_equity = init_cap
    for ym in sorted(by_month.keys()):
        grp = by_month[ym]
        cnt = len(grp)
        wins = sum(1 for t in grp if float(t.realized_pnl or 0.0) > 0)
        losses = cnt - wins
        pnl = round(sum(float(t.realized_pnl or 0.0) for t in grp), 2)
        avg_ret = round(sum(float(t.return_pct or 0.0) for t in grp) / cnt, 2)
        wr = round((wins / cnt) * 100.0, 2)
        base_eq = running_equity if running_equity > 0 else init_cap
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
    """Groups closed trades and equity snapshots for `account` (or 'combined') by calendar year."""
    accs = _accounts_for_scope(account)
    init_cap = _initial_capital_for_scope(db, account)
    closed = db.scalars(
        select(PaperTrade)
        .where(
            PaperTrade.status == "CLOSED",
            PaperTrade.account.in_(accs),
            PaperTrade.exit_date.is_not(None),
        )
        .order_by(asc(PaperTrade.exit_date))
    ).all()
    eq_curve = get_equity_curve(db, account=account)

    years_set = {t.exit_date.year for t in closed if t.exit_date} | {p.date.year for p in eq_curve}
    if not years_set:
        return []

    by_year: dict[int, list[PaperTrade]] = {}
    for t in closed:
        if t.exit_date:
            by_year.setdefault(t.exit_date.year, []).append(t)

    snaps_by_year: dict[int, list[float]] = {}
    for p in eq_curve:
        snaps_by_year.setdefault(p.date.year, []).append(float(p.total_equity))

    rows: list[YearlyAnalyticsRow] = []
    running_equity = init_cap
    for yr in sorted(years_set):
        grp = by_year.get(yr, [])
        cnt = len(grp)
        wins = sum(1 for t in grp if float(t.realized_pnl or 0.0) > 0)
        losses = cnt - wins
        pnl = round(sum(float(t.realized_pnl or 0.0) for t in grp), 2)
        avg_ret = round(sum(float(t.return_pct or 0.0) for t in grp) / cnt, 2) if cnt else 0.0
        wr = round((wins / cnt) * 100.0, 2) if cnt else 0.0
        base_eq = running_equity if running_equity > 0 else init_cap
        yr_ret = round((pnl / base_eq) * 100.0, 2) if base_eq > 0 else 0.0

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
    """Serializes paper trades for `account` (or 'combined') to CSV text."""
    accs = _accounts_for_scope(account)
    q = (
        select(PaperTrade)
        .where(PaperTrade.account.in_(accs))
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
            "Account",
            "Status",
            "Symbol",
            "Company_Name",
            "Entry_Date",
            "Entry_Price",
            "Qty",
            "Invested_Amount",
            "Exit_Mode",
            "Target_Price",
            "SL_Price",
            "Peak_Price",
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
                t.account,
                t.status,
                t.symbol,
                t.company_name,
                t.entry_date.isoformat(),
                t.entry_price,
                t.qty,
                t.invested_amount,
                t.exit_mode,
                t.target_price if t.target_price is not None else "",
                t.sl_price,
                t.peak_price if t.peak_price is not None else "",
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
