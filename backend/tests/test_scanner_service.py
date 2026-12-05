"""Tests for US1 scanner service parity, auth protection, and REST endpoints."""

from datetime import date
import os

from fastapi.testclient import TestClient
import pandas as pd
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.config import settings
from backend.app.database import Base, get_db
from backend.app.main import app
from backend.app.services.scanner_service import execute_and_persist_scan
from best_bullish_screener import (
    build_buy_signals_table,
    compute_market_breadth,
    find_pending_watchlist,
)
from inside_bar_breakout import detect_inside_bar_breakouts
from inside_bar_screener import CACHE_DIR, fetch_market_data, get_nifty500_metadata, trim_sparse_trailing_bars


@pytest.fixture()
def test_db(tmp_path):
    db_file = tmp_path / "test_screener.db"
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
    prev_sched = settings.enable_scheduler
    prev_key = settings.app_write_key
    settings.enable_scheduler = False
    settings.app_write_key = "test-secret"
    with TestingSession() as db:
        yield db
    app.dependency_overrides.clear()
    settings.enable_scheduler = prev_sched
    settings.app_write_key = prev_key


def test_health_and_write_key_guard(test_db):
    client = TestClient(app)
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["database"] == "connected"

    unauth = client.post("/api/scan/run", json={"force": False, "period": "2y", "use_cache": True})
    assert unauth.status_code == 401


@pytest.mark.skipif(
    not (CACHE_DIR / "nifty500_2y_d.parquet").exists(),
    reason="Cached nifty500_2y_d.parquet not present locally",
)
def test_scanner_parity_with_cached_parquet(test_db):
    meta = get_nifty500_metadata()
    syms = [s if s.endswith(".NS") else f"{s}.NS" for s in meta["Symbol"].dropna().astype(str)]
    raw_df = fetch_market_data(tickers=syms, period="2y", interval="1d", use_cache=True)
    trimmed = trim_sparse_trailing_bars(raw_df)
    expected_date = pd.Timestamp(trimmed.index[-1]).strftime("%Y-%m-%d")
    exp_breadth, _, _ = compute_market_breadth(trimmed)
    bo = detect_inside_bar_breakouts(
        trimmed, meta, min_volume=100_000, min_price=100.0, max_window=3, invalidate_on="low", dedupe_breakouts=True, side="bullish"
    )
    exp_buys = build_buy_signals_table(bo, capital=500_000.0, max_slots=10, target_pct=20.0, sl_pct=10.0, min_turnover_cr=5.0, min_breadth=40.0)
    exp_buys = exp_buys[exp_buys["Breakout_Date"] == expected_date] if not exp_buys.empty else exp_buys
    exp_wl = find_pending_watchlist(trimmed, meta, min_volume=100_000, min_price=100.0, min_turnover_cr=5.0, max_window=3)

    scan = execute_and_persist_scan(test_db, period="2y", use_cache=True, force=True)
    assert scan.bar_date.strftime("%Y-%m-%d") == expected_date
    assert scan.breadth_pct == exp_breadth
    assert scan.regime_status == ("BULLISH" if exp_breadth > 40.0 else "BEARISH")
    assert scan.buy_count == len(exp_buys)
    assert scan.watchlist_count == len(exp_wl)

    ranks = [s.rank for s in scan.signals]
    assert ranks == list(range(1, len(scan.signals) + 1))
    if not exp_buys.empty:
        assert [s.symbol for s in scan.signals] == exp_buys["Symbol"].tolist()

    client = TestClient(app)
    resp = client.get("/api/screener/latest?include_live_quotes=false")
    assert resp.status_code == 200
    body = resp.json()
    assert body["scan"]["bar_date"] == expected_date
    assert body["slot_allocation"] == 50000.0
    if not exp_buys.empty:
        assert body["buy_signals"][0]["symbol"] == exp_buys.iloc[0]["Symbol"]
        assert body["buy_signals"][0]["suggested_qty"] == int(exp_buys.iloc[0]["Qty_Per_Slot"])
    if not exp_wl.empty:
        assert body["watchlist"][0]["symbol"] == exp_wl.iloc[0]["Symbol"]
