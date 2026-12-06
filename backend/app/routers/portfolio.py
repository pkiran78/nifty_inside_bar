"""Portfolio summary and configuration REST endpoints ('auto', 'momentum', 'manual', 'combined')."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.app.auth import require_write_key
from backend.app.database import get_db
from backend.app.schemas import (
    DashboardSummary,
    PortfolioConfigOut,
    PortfolioConfigUpdate,
    ScanRunOut,
)
from backend.app.services.portfolio_service import get_portfolio_state
from backend.app.services.scanner_service import ensure_portfolio_config

router = APIRouter(tags=["portfolio"])


@router.get("/dashboard", response_model=DashboardSummary)
def get_dashboard(
    account: str = Query(default="auto", pattern="^(auto|momentum|manual|combined)$"),
    db: Session = Depends(get_db),
) -> DashboardSummary:
    if account == "combined":
        st_ib = get_portfolio_state(db, account="auto")
        st_mom = get_portfolio_state(db, account="momentum")
        init_cap = float(st_ib.config.initial_capital) + float(st_mom.config.initial_capital)
        mtm_eq = round(st_ib.mtm_equity + st_mom.mtm_equity, 2)
        cum_ret = round(((mtm_eq - init_cap) / init_cap) * 100.0, 2) if init_cap > 0 else 0.0
        closed_cnt = st_ib.closed_trades_count + st_mom.closed_trades_count
        # Weighted win rate across closed trades
        ib_wins = round((st_ib.win_rate_pct / 100.0) * st_ib.closed_trades_count)
        mom_wins = round((st_mom.win_rate_pct / 100.0) * st_mom.closed_trades_count)
        wr = round(((ib_wins + mom_wins) / closed_cnt) * 100.0, 2) if closed_cnt > 0 else 0.0
        combined_cfg = PortfolioConfigOut(
            account="combined",
            initial_capital=init_cap,
            max_slots=int(st_ib.config.max_slots) + int(st_mom.config.max_slots),
            exit_mode="blend",
            target_pct=20.0,
            sl_pct=20.0,
            trail_pct=20.0,
            min_breadth_pct=float(st_ib.config.min_breadth_pct),
            min_turnover_cr=float(st_ib.config.min_turnover_cr),
            auto_trade_enabled=bool(st_ib.config.auto_trade_enabled or st_mom.config.auto_trade_enabled),
            max_buys_per_day=int(st_ib.config.max_buys_per_day) + int(st_mom.config.max_buys_per_day),
            max_gap_up_pct=float(st_mom.config.max_gap_up_pct),
        )
        return DashboardSummary(
            config=combined_cfg,
            available_cash=round(st_ib.available_cash + st_mom.available_cash, 2),
            deployed_cost=round(st_ib.deployed_cost + st_mom.deployed_cost, 2),
            holdings_value=round(st_ib.holdings_value + st_mom.holdings_value, 2),
            realized_pnl=round(st_ib.realized_pnl + st_mom.realized_pnl, 2),
            unrealized_pnl=round(st_ib.unrealized_pnl + st_mom.unrealized_pnl, 2),
            mtm_equity=mtm_eq,
            cumulative_return_pct=cum_ret,
            open_slots=st_ib.open_slots + st_mom.open_slots,
            max_slots=combined_cfg.max_slots,
            next_slot_allocation=round(st_ib.next_slot_allocation + st_mom.next_slot_allocation, 2),
            closed_trades_count=closed_cnt,
            win_rate_pct=wr,
            latest_scan=ScanRunOut.model_validate(st_ib.latest_scan) if st_ib.latest_scan else None,
        )

    state = get_portfolio_state(db, account=account)
    return DashboardSummary(
        config=PortfolioConfigOut.model_validate(state.config),
        available_cash=state.available_cash,
        deployed_cost=state.deployed_cost,
        holdings_value=state.holdings_value,
        realized_pnl=state.realized_pnl,
        unrealized_pnl=state.unrealized_pnl,
        mtm_equity=state.mtm_equity,
        cumulative_return_pct=state.cumulative_return_pct,
        open_slots=state.open_slots,
        max_slots=state.config.max_slots,
        next_slot_allocation=state.next_slot_allocation,
        closed_trades_count=state.closed_trades_count,
        win_rate_pct=state.win_rate_pct,
        latest_scan=ScanRunOut.model_validate(state.latest_scan) if state.latest_scan else None,
    )


@router.get("/portfolio/config", response_model=PortfolioConfigOut)
def read_portfolio_config(
    account: str = Query(default="auto", pattern="^(auto|momentum|manual)$"),
    db: Session = Depends(get_db),
) -> PortfolioConfigOut:
    cfg = ensure_portfolio_config(db, account=account)
    return PortfolioConfigOut.model_validate(cfg)


@router.patch(
    "/portfolio/config",
    response_model=PortfolioConfigOut,
    dependencies=[Depends(require_write_key)],
)
def update_portfolio_config(
    payload: PortfolioConfigUpdate,
    account: str = Query(default="auto", pattern="^(auto|momentum|manual)$"),
    db: Session = Depends(get_db),
) -> PortfolioConfigOut:
    cfg = ensure_portfolio_config(db, account=account)
    updates = payload.model_dump(exclude_unset=True)
    for field, val in updates.items():
        setattr(cfg, field, val)
    db.commit()
    db.refresh(cfg)
    return PortfolioConfigOut.model_validate(cfg)
