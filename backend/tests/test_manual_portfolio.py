"""Tests verifying complete isolation between 'auto' (Bot) and 'manual' (Kiran's Portfolio)."""

from datetime import date

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.config import settings
from backend.app.database import Base, get_db
from backend.app.main import app
from backend.app.models import PortfolioConfig, ScanRun, ScanSignal


@pytest.fixture()
def isolated_env(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'dual_accounts.db'}", connect_args={"check_same_thread": False})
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
    settings.app_write_key = "kiran-secret"
    settings.enable_scheduler = False

    with TestingSession() as db:
        db.add(PortfolioConfig(account="auto", initial_capital=500_000.0, auto_trade_enabled=True))
        db.add(PortfolioConfig(account="manual", initial_capital=500_000.0, auto_trade_enabled=False))
        scan = ScanRun(
            bar_date=date(2026, 12, 4),
            breadth_pct=56.0,
            above_sma50_count=280,
            total_valid_count=500,
            regime_status="BULLISH",
            buy_count=1,
            watchlist_count=0,
        )
        scan.signals.append(
            ScanSignal(
                rank=1,
                symbol="LAURUSLABS",
                company_name="Laurus Labs Ltd.",
                industry="Healthcare",
                setup_date=date(2026, 12, 3),
                mother_date=date(2026, 12, 2),
                days_to_breakout=1,
                color_pattern="G-R-G",
                entry_price=2592.0,
                target_price=3110.4,
                sl_price=2332.8,
                mom_6m_pct=85.9,
                avg_turnover_cr=627.23,
                mother_high=2573.6,
                mother_low=2505.0,
                sma_50=2219.7,
                dist_above_sma50_pct=16.77,
                breakout_pct=0.71,
            )
        )
        db.add(scan)
        db.commit()

    yield TestClient(app)
    app.dependency_overrides.clear()
    settings.app_write_key = prev_key
    settings.enable_scheduler = prev_sched


def test_auto_and_manual_portfolios_are_completely_isolated(isolated_env):
    client = isolated_env
    headers = {"X-Write-Key": "kiran-secret"}

    # 1. Buy LAURUSLABS in 'auto'
    r_auto = client.post(
        "/api/trades/buy",
        headers=headers,
        json={"account": "auto", "symbol": "LAURUSLABS", "entry_date": "2026-12-04", "entry_price": 2592.0, "qty": 19},
    )
    assert r_auto.status_code == 201
    assert r_auto.json()["account"] == "auto"

    # 2. Screener checked for 'manual' (Kiran's Portfolio) must NOT show LAURUSLABS as held yet
    scr_man = client.get("/api/screener/latest?account=manual&include_live_quotes=false").json()
    assert scr_man["buy_signals"][0]["already_held"] is False
    assert scr_man["slot_allocation"] == 50000.0

    # 3. Kiran manually buys LAURUSLABS in 'manual' -> succeeds (no 409 collision with 'auto')!
    r_man = client.post(
        "/api/trades/buy",
        headers=headers,
        json={"account": "manual", "symbol": "LAURUSLABS", "entry_date": "2026-12-04", "entry_price": 2600.0, "qty": 10},
    )
    assert r_man.status_code == 201
    assert r_man.json()["account"] == "manual"
    manual_id = r_man.json()["id"]

    # 4. Close Kiran's manual trade -> analytics & cash stay isolated per account
    close_man = client.post(
        f"/api/trades/{manual_id}/close",
        headers=headers,
        json={"exit_date": "2026-12-10", "exit_price": 3120.0, "exit_reason": "TARGET"},
    )
    assert close_man.status_code == 200
    assert close_man.json()["realized_pnl"] == 5200.0

    dash_auto = client.get("/api/dashboard?account=auto").json()
    dash_manual = client.get("/api/dashboard?account=manual").json()
    assert dash_auto["open_slots"] == 1
    assert dash_auto["realized_pnl"] == 0.0
    assert dash_manual["open_slots"] == 0
    assert dash_manual["realized_pnl"] == 5200.0
    assert dash_manual["available_cash"] == 505200.0
