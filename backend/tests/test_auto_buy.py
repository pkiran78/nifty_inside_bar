"""Tests for automated 9:25 AM Open paper buys (Max 3/day, Gap <= +2%, Regime & Idempotency)."""

from datetime import date

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.config import settings
from backend.app.database import Base, get_db
from backend.app.main import app
from backend.app.models import PortfolioConfig, ScanRun, ScanSignal
from backend.app.services.portfolio_service import auto_buy_next_open


@pytest.fixture()
def auto_buy_env(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'auto_buy.db'}", connect_args={"check_same_thread": False})
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    def _override_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    prev_key = settings.app_write_key
    prev_sched = settings.enable_scheduler
    settings.app_write_key = "auto-secret"
    settings.enable_scheduler = False

    with TestingSession() as db:
        db.add(
            PortfolioConfig(
                id=1,
                initial_capital=500_000.0,
                max_slots=10,
                target_pct=20.0,
                sl_pct=10.0,
                min_breadth_pct=40.0,
                auto_trade_enabled=True,
                max_buys_per_day=3,
                max_gap_up_pct=2.0,
            )
        )
        scan = ScanRun(
            bar_date=date(2026, 12, 4),
            breadth_pct=56.71,
            above_sma50_count=283,
            total_valid_count=499,
            regime_status="BULLISH",
            buy_count=5,
            watchlist_count=0,
        )
        for rank, (sym, px, mom) in enumerate(
            [
                ("LAURUSLABS", 2592.0, 85.9),
                ("COFORGE", 2122.0, 49.34),
                ("KOTAKBANK", 529.95, 39.09),
                ("GROWW", 241.09, 27.63),
                ("GAIL", 192.28, 17.34),
            ],
            start=1,
        ):
            scan.signals.append(
                ScanSignal(
                    rank=rank,
                    symbol=sym,
                    company_name=sym,
                    industry="Test",
                    setup_date=date(2026, 12, 3),
                    mother_date=date(2026, 12, 2),
                    days_to_breakout=1,
                    color_pattern="G-R-G",
                    entry_price=px,
                    target_price=round(px * 1.2, 2),
                    sl_price=round(px * 0.9, 2),
                    mom_6m_pct=mom,
                    avg_turnover_cr=500.0,
                    mother_high=px * 0.99,
                    mother_low=px * 0.95,
                    sma_50=px * 0.85,
                    dist_above_sma50_pct=15.0,
                    breakout_pct=1.0,
                )
            )
        db.add(scan)
        db.commit()

    yield TestingSession, TestClient(app)
    app.dependency_overrides.clear()
    settings.app_write_key = prev_key
    settings.enable_scheduler = prev_sched


def test_auto_buy_skips_big_gap_buys_top_3_and_is_idempotent(auto_buy_env):
    SessionCls, _ = auto_buy_env
    trade_dt = date(2026, 12, 5)
    # Rank 1 gaps +1.0% (OK), Rank 2 gaps +4.5% (SKIP), Rank 3 gaps +0.5% (OK),
    # Rank 4 gaps -0.4% (OK), Rank 5 gaps +0.0% (capped by max_buys_per_day=3!)
    opens = {
        "LAURUSLABS": round(2592.0 * 1.01, 2),
        "COFORGE": round(2122.0 * 1.045, 2),
        "KOTAKBANK": round(529.95 * 1.005, 2),
        "GROWW": round(241.09 * 0.996, 2),
        "GAIL": 192.28,
    }
    with SessionCls() as db:
        res = auto_buy_next_open(db, trade_date=trade_dt, open_prices_by_symbol=opens)
        assert res.opened_count == 3
        assert [t.symbol for t in res.opened_trades] == ["LAURUSLABS", "KOTAKBANK", "GROWW"]
        assert len(res.skipped) == 1
        assert res.skipped[0].symbol == "COFORGE"
        assert "Gap +4.50% > +2%" in res.skipped[0].reason

        # Second invocation same day must buy 0 additional trades
        res2 = auto_buy_next_open(db, trade_date=trade_dt, open_prices_by_symbol=opens)
        assert res2.opened_count == 0
        assert "Daily auto-buy cap reached (3/3)" in res2.status_message


def test_auto_buy_respects_risk_off_and_holiday_empty_opens(auto_buy_env):
    SessionCls, client = auto_buy_env
    with SessionCls() as db:
        # Empty opens dict injected -> simulates holiday/no morning bar
        holiday = auto_buy_next_open(db, trade_date=date(2026, 12, 5), open_prices_by_symbol={})
        assert holiday.opened_count == 0

        # Risk-Off market regime -> blocks all buys
        scan = db.query(ScanRun).first()
        scan.breadth_pct = 35.0
        scan.regime_status = "BEARISH"
        db.commit()

        risk_off = auto_buy_next_open(
            db,
            trade_date=date(2026, 12, 5),
            open_prices_by_symbol={"LAURUSLABS": 2600.0},
        )
        assert risk_off.opened_count == 0
        assert "Risk-Off regime" in risk_off.status_message

    # Endpoint requires X-Write-Key
    unauth = client.post("/api/trades/auto-buy")
    assert unauth.status_code == 401
