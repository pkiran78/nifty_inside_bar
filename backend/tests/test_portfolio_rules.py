"""Tests for US2 paper portfolio cash, slot, duplicate, and regime entry guards."""

from datetime import date
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.config import settings
from backend.app.database import Base, get_db
from backend.app.main import app
from backend.app.models import PortfolioConfig, ScanRun
from backend.app.services.quote_service import clear_quote_cache


@pytest.fixture()
def api_client(tmp_path):
    db_file = tmp_path / "test_portfolio_rules.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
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
    settings.app_write_key = "write-key"
    settings.enable_scheduler = False
    clear_quote_cache()

    with TestingSession() as db:
        db.add(PortfolioConfig(id=1, initial_capital=500_000.0, max_slots=10, target_pct=20.0, sl_pct=10.0, min_breadth_pct=40.0))
        db.add(
            ScanRun(
                bar_date=date(2026, 12, 4),
                breadth_pct=55.0,
                above_sma50_count=187,
                total_valid_count=340,
                regime_status="BULLISH",
                buy_count=1,
                watchlist_count=0,
            )
        )
        db.commit()

    yield TestClient(app), TestingSession
    app.dependency_overrides.clear()
    settings.app_write_key = prev_key
    settings.enable_scheduler = prev_sched


def test_buy_duplicate_cash_and_max_slots_guards(api_client):
    client, _ = api_client
    headers = {"X-Write-Key": "write-key"}

    # 1. Valid Rank #1 buy: 19 * 2592 = 49,248
    r1 = client.post(
        "/api/trades/buy",
        headers=headers,
        json={"symbol": "LAURUSLABS", "entry_date": "2026-12-04", "entry_price": 2592.0, "qty": 19},
    )
    assert r1.status_code == 201
    t1 = r1.json()
    assert t1["target_price"] == 3110.4
    assert t1["sl_price"] == 2332.8
    assert t1["invested_amount"] == 49248.0

    # 2. Duplicate active symbol -> 409 Conflict
    dup = client.post(
        "/api/trades/buy",
        headers=headers,
        json={"symbol": "LAURUSLABS", "entry_date": "2026-12-04", "entry_price": 2592.0, "qty": 5},
    )
    assert dup.status_code == 409

    # 3. Cash check -> 400
    too_big = client.post(
        "/api/trades/buy",
        headers=headers,
        json={"symbol": "COFORGE", "entry_date": "2026-12-04", "entry_price": 5000.0, "qty": 200},
    )
    assert too_big.status_code == 400
    assert "Insufficient cash" in too_big.json()["detail"]

    # 4. Fill remaining 9 slots cleanly, then 11th -> 400 All 10 slots filled
    for idx in range(9):
        ok = client.post(
            "/api/trades/buy",
            headers=headers,
            json={"symbol": f"STOCK{idx}", "entry_date": "2026-12-04", "entry_price": 100.0, "qty": 10},
        )
        assert ok.status_code == 201

    slot11 = client.post(
        "/api/trades/buy",
        headers=headers,
        json={"symbol": "STOCK99", "entry_date": "2026-12-04", "entry_price": 100.0, "qty": 10},
    )
    assert slot11.status_code == 400
    assert "10 portfolio slots" in slot11.json()["detail"]


def test_bearish_regime_blocks_until_override(api_client):
    client, SessionCls = api_client
    headers = {"X-Write-Key": "write-key"}

    with SessionCls() as db:
        scan = db.query(ScanRun).first()
        scan.breadth_pct = 32.5
        scan.regime_status = "BEARISH"
        db.commit()

    blocked = client.post(
        "/api/trades/buy",
        headers=headers,
        json={"symbol": "COFORGE", "entry_date": "2026-12-04", "entry_price": 2122.0, "qty": 10},
    )
    assert blocked.status_code == 400
    assert "Risk-Off" in blocked.json()["detail"]

    forced = client.post(
        "/api/trades/buy",
        headers=headers,
        json={
            "symbol": "COFORGE",
            "entry_date": "2026-12-04",
            "entry_price": 2122.0,
            "qty": 10,
            "allow_regime_override": True,
        },
    )
    assert forced.status_code == 201
