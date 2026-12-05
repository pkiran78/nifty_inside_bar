"""Tests for conservative EOD OHLC exit resolution and priority ordering."""

from datetime import date

import pandas as pd
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.database import Base
from backend.app.models import PaperTrade, PortfolioConfig
from backend.app.services.portfolio_service import (
    evaluate_conservative_bar_exit,
    process_eod_exits,
)


@pytest.fixture()
def session_factory(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'eod_exits.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    SessionCls = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    with SessionCls() as db:
        db.add(PortfolioConfig(id=1, initial_capital=500_000.0, max_slots=10, target_pct=20.0, sl_pct=10.0))
        db.commit()
    return SessionCls


def test_conservative_bar_precedence():
    # Entry 100 -> Target 120, SL 90
    # 1. Both SL and Target touched intrabar (Open 105, High 125, Low 88) -> SL MUST win
    px, reason = evaluate_conservative_bar_exit(open_px=105.0, high_px=125.0, low_px=88.0, target_price=120.0, sl_price=90.0)
    assert (px, reason) == (90.0, "SL")

    # 2. Gap-down below SL -> SL_GAP at Open
    px, reason = evaluate_conservative_bar_exit(open_px=85.0, high_px=125.0, low_px=84.0, target_price=120.0, sl_price=90.0)
    assert (px, reason) == (85.0, "SL_GAP")

    # 3. Gap-up above Target -> TARGET_GAP at Open (even if low later hits SL)
    px, reason = evaluate_conservative_bar_exit(open_px=122.0, high_px=125.0, low_px=88.0, target_price=120.0, sl_price=90.0)
    assert (px, reason) == (122.0, "TARGET_GAP")

    # 4. Clean Target hit intrabar
    px, reason = evaluate_conservative_bar_exit(open_px=110.0, high_px=121.0, low_px=108.0, target_price=120.0, sl_price=90.0)
    assert (px, reason) == (120.0, "TARGET")


def test_process_eod_exits_skips_entry_bar_and_resolves_future_bars(session_factory):
    with session_factory() as db:
        t1 = PaperTrade(
            symbol="ABC",
            company_name="ABC Ltd",
            status="OPEN",
            entry_date=date(2026, 12, 1),
            entry_price=100.0,
            qty=100,
            invested_amount=10_000.0,
            target_price=120.0,
            sl_price=90.0,
        )
        t2 = PaperTrade(
            symbol="XYZ",
            company_name="XYZ Ltd",
            status="OPEN",
            entry_date=date(2026, 12, 1),
            entry_price=200.0,
            qty=50,
            invested_amount=10_000.0,
            target_price=240.0,
            sl_price=180.0,
        )
        db.add_all([t1, t2])
        db.commit()

        # Mock bars: entry day (Dec 1) dips below SL on ABC (must be ignored!),
        # Dec 2 ABC hits Target (120), XYZ stays inside range on Dec 2 then hits SL (180) on Dec 3.
        ohlc = {
            "ABC": pd.DataFrame(
                [
                    {"Open": 95.0, "High": 102.0, "Low": 85.0, "Close": 100.0},   # entry day (ignored)
                    {"Open": 105.0, "High": 122.0, "Low": 104.0, "Close": 119.0}, # TARGET hit
                ],
                index=pd.to_datetime(["2026-12-01", "2026-12-02"]),
            ),
            "XYZ": pd.DataFrame(
                [
                    {"Open": 200.0, "High": 205.0, "Low": 195.0, "Close": 200.0},
                    {"Open": 201.0, "High": 210.0, "Low": 190.0, "Close": 205.0},
                    {"Open": 195.0, "High": 245.0, "Low": 175.0, "Close": 182.0}, # SL + Target same bar -> SL!
                ],
                index=pd.to_datetime(["2026-12-01", "2026-12-02", "2026-12-03"]),
            ),
        }

        closed = process_eod_exits(db, ohlc_by_symbol=ohlc)
        assert len(closed) == 2

        by_sym = {t.symbol: t for t in closed}
        assert by_sym["ABC"].exit_reason == "TARGET"
        assert by_sym["ABC"].exit_price == 120.0
        assert by_sym["ABC"].realized_pnl == 2000.0
        assert by_sym["ABC"].exit_date == date(2026, 12, 2)

        assert by_sym["XYZ"].exit_reason == "SL"
        assert by_sym["XYZ"].exit_price == 180.0
        assert by_sym["XYZ"].realized_pnl == -1000.0
        assert by_sym["XYZ"].exit_date == date(2026, 12, 3)
