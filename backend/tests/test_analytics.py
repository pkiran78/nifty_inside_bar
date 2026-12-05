"""Tests for Month-by-Month, Year-on-Year, Equity Curve, and empty-state analytics."""

from datetime import date

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.database import Base
from backend.app.models import EquitySnapshot, PaperTrade, PortfolioConfig
from backend.app.services.analytics_service import (
    export_trades_csv,
    get_analytics_summary,
    get_equity_curve,
    get_monthly_analytics,
    get_yearly_analytics,
)


@pytest.fixture()
def db_session(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'analytics.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    SessionCls = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    with SessionCls() as db:
        db.add(PortfolioConfig(id=1, initial_capital=500_000.0, max_slots=10, target_pct=20.0, sl_pct=10.0))
        db.commit()
        yield db


def test_empty_portfolio_analytics(db_session):
    summary = get_analytics_summary(db_session)
    assert summary.total_closed_trades == 0
    assert summary.win_rate_pct == 0.0
    assert summary.mtm_equity == 500_000.0
    assert get_monthly_analytics(db_session) == []
    assert get_yearly_analytics(db_session) == []
    assert get_equity_curve(db_session) == []


def test_monthly_and_yearly_reconciliation(db_session):
    trades = [
        PaperTrade(
            symbol="T1",
            company_name="T1",
            status="CLOSED",
            entry_date=date(2026, 12, 1),
            entry_price=100.0,
            qty=500,
            invested_amount=50_000.0,
            target_price=120.0,
            sl_price=90.0,
            exit_date=date(2026, 12, 15),
            exit_price=120.0,
            exit_reason="TARGET",
            realized_pnl=10_000.0,
            return_pct=20.0,
            hold_days=14,
        ),
        PaperTrade(
            symbol="T2",
            company_name="T2",
            status="CLOSED",
            entry_date=date(2027, 1, 2),
            entry_price=100.0,
            qty=500,
            invested_amount=50_000.0,
            target_price=120.0,
            sl_price=90.0,
            exit_date=date(2027, 1, 10),
            exit_price=90.0,
            exit_reason="SL",
            realized_pnl=-5_000.0,
            return_pct=-10.0,
            hold_days=8,
        ),
        PaperTrade(
            symbol="T3",
            company_name="T3",
            status="CLOSED",
            entry_date=date(2027, 1, 12),
            entry_price=100.0,
            qty=500,
            invested_amount=50_000.0,
            target_price=120.0,
            sl_price=90.0,
            exit_date=date(2027, 1, 28),
            exit_price=120.0,
            exit_reason="TARGET",
            realized_pnl=10_000.0,
            return_pct=20.0,
            hold_days=16,
        ),
    ]
    snaps = [
        EquitySnapshot(snapshot_date=date(2026, 12, 15), cash=510_000.0, holdings_value=0.0, total_equity=510_000.0, open_positions_count=0, realized_pnl_cum=10_000.0),
        EquitySnapshot(snapshot_date=date(2027, 1, 10), cash=505_000.0, holdings_value=0.0, total_equity=505_000.0, open_positions_count=0, realized_pnl_cum=5_000.0),
        EquitySnapshot(snapshot_date=date(2027, 1, 28), cash=515_000.0, holdings_value=0.0, total_equity=515_000.0, open_positions_count=0, realized_pnl_cum=15_000.0),
    ]
    db_session.add_all(trades + snaps)
    db_session.commit()

    summary = get_analytics_summary(db_session)
    assert summary.total_closed_trades == 3
    assert summary.wins == 2
    assert summary.losses == 1
    assert summary.win_rate_pct == 66.67
    assert summary.realized_pnl == 15_000.0
    assert summary.profit_factor == 4.0

    monthly = get_monthly_analytics(db_session)
    assert [m.month for m in monthly] == ["2026-12", "2027-01"]
    assert round(sum(m.realized_pnl for m in monthly), 2) == 15_000.0
    assert monthly[0].monthly_return_pct == 2.0   # 10k / 500k
    assert monthly[1].realized_pnl == 5_000.0     # -5k + 10k

    yearly = get_yearly_analytics(db_session)
    assert [y.year for y in yearly] == [2026, 2027]
    assert round(sum(y.realized_pnl for y in yearly), 2) == 15_000.0
    assert yearly[1].max_drawdown_pct == round(((505_000.0 - 510_000.0) / 510_000.0) * 100.0, 2)

    csv_text = export_trades_csv(db_session)
    assert "T1" in csv_text and "T3" in csv_text
