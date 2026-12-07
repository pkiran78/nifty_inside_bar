"""Tests for the Dual-Strategy ₹10L Blend (Inside Bar + Weekly Momentum 20% Trailing SL), Combined Views & v1->v2 Migration."""

from datetime import date

from fastapi.testclient import TestClient
import numpy as np
import pandas as pd
import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker

from backend.app import database as db_mod
from backend.app.config import settings
from backend.app.database import Base, get_db
from backend.app.main import app
from backend.app.models import EquitySnapshot, PaperTrade, ScanRun, ScanSignal
from backend.app.schemas import PaperTradeBuyRequest, PaperTradeCloseRequest
from backend.app.services.portfolio_service import (
    auto_buy_next_open,
    close_paper_trade,
    get_portfolio_state,
    open_paper_trade,
    process_eod_exits,
)
from backend.app.services.scanner_service import build_momentum_signals_df, ensure_portfolio_config


@pytest.fixture()
def dual_env(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'dual.db'}", connect_args={"check_same_thread": False})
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
    settings.app_write_key = "dual-secret"
    settings.enable_scheduler = False

    with TestingSession() as db:
        ensure_portfolio_config(db, account="auto")
        ensure_portfolio_config(db, account="momentum")
        ensure_portfolio_config(db, account="manual")

    yield TestingSession, TestClient(app)

    app.dependency_overrides.clear()
    settings.app_write_key = prev_key
    settings.enable_scheduler = prev_sched


def test_account_configs_and_dual_scan_persistence(dual_env):
    TestingSession, client = dual_env
    with TestingSession() as db:
        cfg_auto = ensure_portfolio_config(db, "auto")
        cfg_mom = ensure_portfolio_config(db, "momentum")
        cfg_man = ensure_portfolio_config(db, "manual")

        assert cfg_auto.initial_capital == 500_000.0
        assert cfg_auto.max_slots == 10
        assert cfg_auto.exit_mode == "fixed"
        assert cfg_auto.auto_trade_enabled is True
        assert cfg_auto.max_buys_per_day == 3

        assert cfg_mom.initial_capital == 500_000.0
        assert cfg_mom.max_slots == 20
        assert cfg_mom.exit_mode == "trailing_sl"
        assert cfg_mom.trail_pct == 20.0
        assert cfg_mom.auto_trade_enabled is True
        assert cfg_mom.max_buys_per_day == 5
        assert cfg_mom.min_breadth_pct == 0.0
        assert cfg_mom.max_gap_up_pct == 5.0

        assert cfg_man.initial_capital == 500_000.0
        assert cfg_man.auto_trade_enabled is False

        bar_dt = date(2026, 12, 4)
        scan_ib = ScanRun(
            strategy="inside_bar",
            bar_date=bar_dt,
            breadth_pct=58.0,
            above_sma50_count=290,
            total_valid_count=500,
            regime_status="BULLISH",
            buy_count=1,
            watchlist_count=0,
        )
        scan_ib.signals.append(
            ScanSignal(
                rank=1,
                symbol="COFORGE",
                company_name="Coforge",
                industry="IT",
                setup_date=bar_dt,
                mother_date=date(2026, 12, 3),
                days_to_breakout=1,
                color_pattern="G-R-G",
                entry_price=2000.0,
                target_price=2400.0,
                sl_price=1800.0,
                mom_6m_pct=45.0,
                avg_turnover_cr=80.0,
                mother_high=1990.0,
                mother_low=1800.0,
                sma_50=1800.0,
                dist_above_sma50_pct=11.1,
                breakout_pct=0.5,
            )
        )
        scan_mom = ScanRun(
            strategy="momentum",
            bar_date=bar_dt,
            breadth_pct=58.0,
            above_sma50_count=290,
            total_valid_count=500,
            regime_status="BULLISH",
            buy_count=1,
            watchlist_count=0,
        )
        scan_mom.signals.append(
            ScanSignal(
                rank=1,
                symbol="PERSISTENT",
                company_name="Persistent Systems",
                industry="IT",
                setup_date=bar_dt,
                mother_date=bar_dt,
                days_to_breakout=0,
                color_pattern="MOM",
                entry_price=5000.0,
                target_price=None,
                sl_price=4000.0,
                mom_6m_pct=82.5,
                avg_turnover_cr=120.0,
                mother_high=5000.0,
                mother_low=4000.0,
                sma_50=4500.0,
                dist_above_sma50_pct=11.1,
                breakout_pct=0.0,
            )
        )
        db.add_all([scan_ib, scan_mom])
        db.commit()

    r_ib = client.get("/api/screener/latest?strategy=inside_bar")
    assert r_ib.status_code == 200
    assert r_ib.json()["scan"]["strategy"] == "inside_bar"
    assert r_ib.json()["buy_signals"][0]["symbol"] == "COFORGE"

    r_mom = client.get("/api/screener/latest?strategy=momentum")
    assert r_mom.status_code == 200
    assert r_mom.json()["scan"]["strategy"] == "momentum"
    assert r_mom.json()["buy_signals"][0]["symbol"] == "PERSISTENT"
    assert r_mom.json()["buy_signals"][0]["target_price"] is None


def test_build_momentum_signals_df_ranking_and_filters():
    dates = pd.bdate_range("2026-01-01", periods=140)
    cols = pd.MultiIndex.from_product(
        [["Open", "High", "Low", "Close", "Volume"], ["FAST.NS", "SLOW.NS", "PENNY.NS", "DOWN.NS"]]
    )
    df = pd.DataFrame(index=dates, columns=cols, dtype=float)

    n = len(dates)
    fast = np.linspace(100.0, 220.0, n)
    slow = np.linspace(200.0, 240.0, n)
    penny = np.linspace(20.0, 80.0, n)  # Close <= 100
    down = np.concatenate([np.linspace(300.0, 350.0, n - 55), np.linspace(350.0, 180.0, 55)])  # Below 50-SMA

    for sym, arr, vol in [("FAST.NS", fast, 500_000), ("SLOW.NS", slow, 500_000), ("PENNY.NS", penny, 500_000), ("DOWN.NS", down, 500_000)]:
        df[("Open", sym)] = arr
        df[("High", sym)] = arr * 1.01
        df[("Low", sym)] = arr * 0.99
        df[("Close", sym)] = arr
        df[("Volume", sym)] = float(vol)

    meta = pd.DataFrame(
        [
            {"Symbol": "FAST", "Company Name": "Fast Corp", "Industry": "Tech"},
            {"Symbol": "SLOW", "Company Name": "Slow Corp", "Industry": "Bank"},
            {"Symbol": "PENNY", "Company Name": "Penny Corp", "Industry": "Other"},
            {"Symbol": "DOWN", "Company Name": "Down Corp", "Industry": "Auto"},
        ]
    )

    sig_df = build_momentum_signals_df(df, meta, breadth_pct=25.0)
    assert list(sig_df["Symbol"]) == ["FAST", "SLOW"]
    assert sig_df.iloc[0]["Mom_6M_%"] > sig_df.iloc[1]["Mom_6M_%"]
    assert sig_df.iloc[0]["SL_Price"] == round(float(fast[-1]) * 0.80, 2)

    risk_off_df = build_momentum_signals_df(df, meta, breadth_pct=39.5, min_breadth=40.0)
    assert risk_off_df.empty


def test_trailing_sl_ratchet_and_eod_exits(dual_env):
    TestingSession, _ = dual_env
    with TestingSession() as db:
        t1 = open_paper_trade(
            db,
            PaperTradeBuyRequest(
                account="momentum",
                symbol="PERSISTENT",
                entry_date=date(2026, 12, 7),
                entry_price=1000.0,
                qty=25,
                exit_mode="trailing_sl",
                trail_pct=20.0,
            ),
        )
        assert t1.target_price is None
        assert t1.peak_price == 1000.0
        assert t1.sl_price == 800.0
        assert t1.last_trail_bar_date is None

        t2 = open_paper_trade(
            db,
            PaperTradeBuyRequest(
                account="momentum",
                symbol="BEL",
                entry_date=date(2026, 12, 7),
                entry_price=500.0,
                qty=50,
                exit_mode="trailing_sl",
                trail_pct=20.0,
            ),
        )
        t2_id = t2.id
        t1_id = t1.id

        # Day 1 (Dec 8): PERSISTENT rallies to High=1500 -> peak=1500, SL ratchets to 1200 (80% of 1500)
        # Day 2 (Dec 9): Low hits 1190 <= 1200 -> exits at 1200.0 (TRAIL_SL)
        # BEL on Dec 8 gaps down at Open=390 <= 400 -> exits at 390.0 (TRAIL_SL_GAP)
        ohlc = {
            "PERSISTENT": pd.DataFrame(
                [
                    {"Open": 1020.0, "High": 1500.0, "Low": 1010.0, "Close": 1480.0},
                    {"Open": 1300.0, "High": 1320.0, "Low": 1190.0, "Close": 1210.0},
                ],
                index=pd.to_datetime(["2026-12-08", "2026-12-09"]),
            ),
            "BEL": pd.DataFrame(
                [
                    {"Open": 390.0, "High": 410.0, "Low": 385.0, "Close": 405.0},
                ],
                index=pd.to_datetime(["2026-12-08"]),
            ),
        }

        closed = process_eod_exits(db, ohlc_by_symbol=ohlc, account="momentum")
        assert len(closed) == 2

        t1_after = db.get(PaperTrade, t1_id)
        t2_after = db.get(PaperTrade, t2_id)
        assert t1_after.status == "CLOSED"
        assert t1_after.exit_reason == "TRAIL_SL"
        assert t1_after.peak_price == 1500.0
        assert t1_after.exit_price == 1200.0
        assert t1_after.last_trail_bar_date == date(2026, 12, 9)
        assert t1_after.realized_pnl == 5000.0

        assert t2_after.status == "CLOSED"
        assert t2_after.exit_reason == "TRAIL_SL_GAP"
        assert t2_after.exit_price == 390.0
        assert t2_after.realized_pnl == -5500.0

        # Idempotency check: re-running does not reopen or re-close
        assert process_eod_exits(db, ohlc_by_symbol=ohlc, account="momentum") == []


def test_momentum_auto_buy_monday_rule_gap_filter_and_rebuy_guard(dual_env):
    TestingSession, client = dual_env
    with TestingSession() as db:
        friday_scan = ScanRun(
            strategy="momentum",
            bar_date=date(2026, 12, 4),
            breadth_pct=62.0,
            above_sma50_count=310,
            total_valid_count=500,
            regime_status="BULLISH",
            buy_count=3,
            watchlist_count=0,
        )
        for rank, (sym, px, mom) in enumerate(
            [("GAPPED", 1000.0, 90.0), ("WINNER", 500.0, 80.0), ("THIRD", 250.0, 70.0)],
            start=1,
        ):
            friday_scan.signals.append(
                ScanSignal(
                    rank=rank,
                    symbol=sym,
                    company_name=sym,
                    industry="Tech",
                    setup_date=date(2026, 12, 4),
                    mother_date=date(2026, 12, 4),
                    days_to_breakout=0,
                    color_pattern="MOM",
                    entry_price=px,
                    target_price=None,
                    sl_price=round(px * 0.8, 2),
                    mom_6m_pct=mom,
                    avg_turnover_cr=50.0,
                    mother_high=px,
                    mother_low=round(px * 0.8, 2),
                    sma_50=round(px * 0.9, 2),
                    dist_above_sma50_pct=11.1,
                    breakout_pct=0.0,
                )
            )
        db.add(friday_scan)
        db.commit()

        # Scheduled Tuesday (Dec 8) must skip because Momentum auto-buy only runs Mondays
        tue_res = auto_buy_next_open(
            db,
            trade_date=date(2026, 12, 8),
            open_prices_by_symbol={"GAPPED": 1000.0, "WINNER": 500.0, "THIRD": 250.0},
            ignore_disabled=False,
            account="momentum",
        )
        assert tue_res.opened_count == 0
        assert "Mondays only" in tue_res.status_message

        # Scheduled Monday (Dec 7): GAPPED opens +6.0% (> 5% cap -> skipped); WINNER & THIRD buy
        mon_res = auto_buy_next_open(
            db,
            trade_date=date(2026, 12, 7),
            open_prices_by_symbol={"GAPPED": 1060.0, "WINNER": 510.0, "THIRD": 250.0},
            ignore_disabled=False,
            account="momentum",
        )
        assert mon_res.opened_count == 2
        assert [t.symbol for t in mon_res.opened_trades] == ["WINNER", "THIRD"]
        assert mon_res.opened_trades[0].exit_mode == "trailing_sl"
        assert mon_res.opened_trades[0].target_price is None
        assert mon_res.opened_trades[0].sl_price == round(510.0 * 0.8, 2)

        # Manual close WINNER on Dec 7 -> same-day rebuy prevention skips WINNER on override retry
        closed_winner = close_paper_trade(
            db,
            mon_res.opened_trades[0].id,
            PaperTradeCloseRequest(exit_date=date(2026, 12, 7), exit_price=520.0, exit_reason="MANUAL"),
        )
        assert closed_winner.status == "CLOSED"

        retry_res = auto_buy_next_open(
            db,
            trade_date=date(2026, 12, 7),
            open_prices_by_symbol={"GAPPED": 1010.0, "WINNER": 510.0, "THIRD": 250.0},
            ignore_disabled=True,
            account="momentum",
        )
        skipped_syms = {s.symbol: s.reason for s in retry_res.skipped}
        assert "WINNER" in skipped_syms and "Exited today" in skipped_syms["WINNER"]
        assert "THIRD" in skipped_syms and "Already held" in skipped_syms["THIRD"]
        assert [t.symbol for t in retry_res.opened_trades] == ["GAPPED"]


def test_combined_dashboard_and_analytics_exclude_manual(dual_env, monkeypatch):
    monkeypatch.setattr(
        "backend.app.services.portfolio_service.get_live_quotes",
        lambda symbols: {s: 1040.0 for s in symbols},
    )
    TestingSession, client = dual_env
    with TestingSession() as db:
        # 1 trade in auto (+10,000), 1 trade in momentum (-2,000), 1 trade in manual (+50,000 should NOT leak into combined)
        t_auto = open_paper_trade(
            db,
            PaperTradeBuyRequest(
                account="auto",
                symbol="COFORGE",
                entry_date=date(2026, 12, 1),
                entry_price=1000.0,
                qty=50,
                target_price=1200.0,
                sl_price=900.0,
            ),
        )
        close_paper_trade(
            db,
            t_auto.id,
            PaperTradeCloseRequest(exit_date=date(2026, 12, 4), exit_price=1200.0, exit_reason="TARGET"),
        )

        open_paper_trade(
            db,
            PaperTradeBuyRequest(
                account="momentum",
                symbol="PERSISTENT",
                entry_date=date(2026, 12, 2),
                entry_price=1000.0,
                qty=25,
                exit_mode="trailing_sl",
                trail_pct=20.0,
            ),
        )

        t_man = open_paper_trade(
            db,
            PaperTradeBuyRequest(
                account="manual",
                symbol="RELIANCE",
                entry_date=date(2026, 12, 1),
                entry_price=1000.0,
                qty=100,
                target_price=1500.0,
                sl_price=900.0,
            ),
        )
        close_paper_trade(
            db,
            t_man.id,
            PaperTradeCloseRequest(exit_date=date(2026, 12, 3), exit_price=1500.0, exit_reason="MANUAL"),
        )

        db.add_all(
            [
                EquitySnapshot(
                    account="auto",
                    snapshot_date=date(2026, 12, 4),
                    cash=510_000.0,
                    holdings_value=0.0,
                    total_equity=510_000.0,
                    open_positions_count=0,
                    realized_pnl_cum=10_000.0,
                    breadth_pct=55.0,
                ),
                EquitySnapshot(
                    account="momentum",
                    snapshot_date=date(2026, 12, 4),
                    cash=475_000.0,
                    holdings_value=26_000.0,
                    total_equity=501_000.0,
                    open_positions_count=1,
                    realized_pnl_cum=0.0,
                    breadth_pct=55.0,
                ),
                EquitySnapshot(
                    account="manual",
                    snapshot_date=date(2026, 12, 4),
                    cash=550_000.0,
                    holdings_value=0.0,
                    total_equity=550_000.0,
                    open_positions_count=0,
                    realized_pnl_cum=50_000.0,
                    breadth_pct=55.0,
                ),
            ]
        )
        db.commit()

        st_auto = get_portfolio_state(db, live_quotes={}, account="auto")
        st_mom = get_portfolio_state(db, live_quotes={"PERSISTENT": 1040.0}, account="momentum")
        assert st_auto.realized_pnl == 10_000.0
        assert st_mom.open_slots == 1
        assert st_mom.unrealized_pnl == 1_000.0

    dash = client.get("/api/dashboard?account=combined")
    assert dash.status_code == 200
    body = dash.json()
    assert body["config"]["initial_capital"] == 1_000_000.0
    assert body["config"]["max_slots"] == 30
    assert body["open_slots"] == 1
    assert body["realized_pnl"] == 10_000.0
    assert body["mtm_equity"] == 1_011_000.0

    ana_sum = client.get("/api/analytics/summary?account=combined")
    assert ana_sum.status_code == 200
    assert ana_sum.json()["benchmark_10y"]["cagr_pct"] == 21.19
    assert ana_sum.json()["realized_pnl"] == 10_000.0
    assert ana_sum.json()["mtm_equity"] == 1_011_000.0

    curve = client.get("/api/analytics/equity-curve?account=combined")
    assert curve.status_code == 200
    pts = curve.json()
    assert len(pts) == 1
    assert pts[0]["total_equity"] == 1_011_000.0


def test_v1_to_v2_migration_drops_legacy_tables(tmp_path, monkeypatch):
    legacy_engine = create_engine(f"sqlite:///{tmp_path / 'legacy_v1.db'}", connect_args={"check_same_thread": False})
    with legacy_engine.begin() as conn:
        conn.execute(text("CREATE TABLE scan_runs (id INTEGER PRIMARY KEY, bar_date DATE UNIQUE)"))
        conn.execute(text("INSERT INTO scan_runs (id, bar_date) VALUES (1, '2026-12-01')"))
        conn.execute(text("CREATE TABLE paper_trades (id INTEGER PRIMARY KEY, symbol VARCHAR(32))"))
        conn.execute(text("INSERT INTO paper_trades (id, symbol) VALUES (1, 'OLDTRADE')"))
        conn.execute(text("CREATE TABLE portfolio_config (id INTEGER PRIMARY KEY, initial_capital FLOAT)"))

    monkeypatch.setattr(db_mod, "engine", legacy_engine)
    db_mod.ensure_schema_migrations()

    insp = inspect(legacy_engine)
    scan_cols = {c["name"] for c in insp.get_columns("scan_runs")}
    trade_cols = {c["name"] for c in insp.get_columns("paper_trades")}
    assert "strategy" in scan_cols
    assert "exit_mode" in trade_cols
    assert "peak_price" in trade_cols

    with legacy_engine.connect() as conn:
        assert conn.execute(text("SELECT COUNT(*) FROM paper_trades")).scalar() == 0
        assert conn.execute(text("SELECT COUNT(*) FROM scan_runs")).scalar() == 0


def test_async_scan_start_and_root_endpoint(dual_env, monkeypatch):
    TestingSession, client = dual_env

    root = client.get("/")
    assert root.status_code == 200
    assert root.json()["status"] == "ok"

    st0 = client.get("/api/scan/status")
    assert st0.status_code == 200
    assert st0.json()["running"] is False

    # Stub pipeline execution cleanly to test background dispatch without network
    called = {}

    def _fake_pipeline(db, req):
        called["period"] = req.period
        scan = ScanRun(
            strategy="inside_bar",
            bar_date=date(2026, 12, 4),
            breadth_pct=55.0,
            above_sma50_count=275,
            total_valid_count=500,
            regime_status="BULLISH",
            buy_count=0,
            watchlist_count=0,
        )
        db.add(scan)
        db.commit()
        db.refresh(scan)
        return scan

    monkeypatch.setattr("backend.app.routers.screener._execute_scan_pipeline", _fake_pipeline)
    monkeypatch.setattr("backend.app.routers.screener.SessionLocal", TestingSession)

    unauth = client.post("/api/scan/start", json={"force": True, "period": "1y"})
    assert unauth.status_code == 401

    res = client.post(
        "/api/scan/start",
        json={"force": True, "period": "1y", "strategy": "all"},
        headers={"X-Write-Key": "dual-secret"},
    )
    assert res.status_code == 200
    assert called["period"] == "1y"

    st1 = client.get("/api/scan/status")
    assert st1.status_code == 200
    assert st1.json()["running"] is False
    assert st1.json()["status"] == "COMPLETED"
    assert st1.json()["bar_date"] == "2026-12-04"


def test_breadth_gate_off_migration_runs_once(tmp_path, monkeypatch):
    from backend.app.models import PortfolioConfig

    eng = create_engine(f"sqlite:///{tmp_path / 'mig_breadth.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    Sess = sessionmaker(autocommit=False, autoflush=False, bind=eng)
    with Sess() as db:
        db.add(PortfolioConfig(account="auto", min_breadth_pct=40.0))
        db.commit()

    monkeypatch.setattr(db_mod, "engine", eng)
    db_mod.ensure_schema_migrations()
    with Sess() as db:
        val = db.execute(text("SELECT min_breadth_pct FROM portfolio_config WHERE account='auto'")).scalar()
        assert val == 0.0

    # If user explicitly sets it back to 40.0 later, re-running migration must NOT overwrite it again
    with eng.begin() as conn:
        conn.execute(text("UPDATE portfolio_config SET min_breadth_pct = 40.0 WHERE account='auto'"))
    db_mod.ensure_schema_migrations()
    with Sess() as db:
        val2 = db.execute(text("SELECT min_breadth_pct FROM portfolio_config WHERE account='auto'")).scalar()
        assert val2 == 40.0
