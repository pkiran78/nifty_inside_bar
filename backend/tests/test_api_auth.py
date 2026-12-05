"""Contract tests verifying Username+Password login, Bearer tokens, and X-Write-Key auth."""

from datetime import date

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.config import settings
from backend.app.database import Base, get_db
from backend.app.main import app
from backend.app.models import PortfolioConfig, ScanRun


@pytest.fixture()
def authed_client(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'auth.db'}", connect_args={"check_same_thread": False})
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
    prev_user = settings.auth_username
    prev_pass = settings.auth_password
    prev_secret = settings.auth_secret_key
    prev_sched = settings.enable_scheduler
    settings.app_write_key = "owner-secret-123"
    settings.auth_username = "kiran"
    settings.auth_password = "kiran-login-pass"
    settings.auth_secret_key = "signing-secret-xyz"
    settings.enable_scheduler = False

    with TestingSession() as db:
        db.add(PortfolioConfig(account="auto", initial_capital=500_000.0, max_slots=10, target_pct=20.0, sl_pct=10.0))
        db.add(PortfolioConfig(account="manual", initial_capital=500_000.0, max_slots=10, target_pct=20.0, sl_pct=10.0))
        db.add(
            ScanRun(
                bar_date=date(2026, 12, 4),
                breadth_pct=55.0,
                above_sma50_count=187,
                total_valid_count=340,
                regime_status="BULLISH",
                buy_count=0,
                watchlist_count=0,
            )
        )
        db.commit()

    yield TestClient(app)
    app.dependency_overrides.clear()
    settings.app_write_key = prev_key
    settings.auth_username = prev_user
    settings.auth_password = prev_pass
    settings.auth_secret_key = prev_secret
    settings.enable_scheduler = prev_sched


def test_login_bearer_token_and_write_key_guards(authed_client):
    client = authed_client

    # 1. Read endpoints remain open
    assert client.get("/api/dashboard").status_code == 200
    assert client.get("/api/portfolio/config").status_code == 200
    assert client.get("/api/analytics/summary").status_code == 200

    st = client.get("/api/auth/status").json()
    assert st["auth_enabled"] is True
    assert st["authenticated"] is False

    # 2. Unauthenticated mutations -> 401
    assert client.patch("/api/portfolio/config", json={"initial_capital": 600_000.0}).status_code == 401
    assert client.post("/api/trades/buy", json={"account": "manual", "symbol": "IOC", "entry_date": "2026-12-04", "entry_price": 144.31, "qty": 100}).status_code == 401
    assert client.post("/api/trades/process-eod-exits").status_code == 401

    # 3. Wrong password -> 401
    bad_login = client.post("/api/auth/login", json={"username": "kiran", "password": "wrong"})
    assert bad_login.status_code == 401

    # 4. Valid login -> returns signed Bearer token
    good_login = client.post("/api/auth/login", json={"username": "kiran", "password": "kiran-login-pass"})
    assert good_login.status_code == 200
    token = good_login.json()["access_token"]
    bearer_headers = {"Authorization": f"Bearer {token}"}

    st2 = client.get("/api/auth/status", headers=bearer_headers).json()
    assert st2["authenticated"] is True
    assert st2["username"] == "kiran"

    # 5. Mutations succeed with Bearer token
    cfg_res = client.patch("/api/portfolio/config?account=manual", headers=bearer_headers, json={"initial_capital": 600_000.0})
    assert cfg_res.status_code == 200
    assert cfg_res.json()["initial_capital"] == 600_000.0

    buy_res = client.post(
        "/api/trades/buy",
        headers=bearer_headers,
        json={"account": "manual", "symbol": "IOC", "entry_date": "2026-12-04", "entry_price": 144.31, "qty": 100},
    )
    assert buy_res.status_code == 201
    trade_id = buy_res.json()["id"]

    close_res = client.post(
        f"/api/trades/{trade_id}/close",
        headers=bearer_headers,
        json={"exit_date": "2026-12-10", "exit_price": 173.17, "exit_reason": "TARGET"},
    )
    assert close_res.status_code == 200
    assert close_res.json()["status"] == "CLOSED"

    # 6. Automated cron header X-Write-Key continues working
    cron_res = client.post("/api/trades/process-eod-exits", headers={"X-Write-Key": "owner-secret-123"})
    assert cron_res.status_code == 200

    # 7. Fail-closed even if both password and write key are empty
    settings.auth_password = ""
    settings.app_write_key = ""
    assert client.post("/api/trades/buy", json={"account": "manual", "symbol": "IOC", "entry_date": "2026-12-04", "entry_price": 144.31, "qty": 10}).status_code == 401
    assert client.post("/api/auth/login", json={"username": "kiran", "password": "anything"}).status_code == 503
