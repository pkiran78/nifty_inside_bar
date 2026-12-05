"""Portfolio summary and configuration REST endpoints (supports 'auto' and 'manual')."""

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
    account: str = Query(default="auto", pattern="^(auto|manual)$"),
    db: Session = Depends(get_db),
) -> DashboardSummary:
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
    account: str = Query(default="auto", pattern="^(auto|manual)$"),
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
    account: str = Query(default="auto", pattern="^(auto|manual)$"),
    db: Session = Depends(get_db),
) -> PortfolioConfigOut:
    cfg = ensure_portfolio_config(db, account=account)
    updates = payload.model_dump(exclude_unset=True)
    for field, val in updates.items():
        setattr(cfg, field, val)
    db.commit()
    db.refresh(cfg)
    return PortfolioConfigOut.model_validate(cfg)
