"""Screener service wrapping root strategy modules and persisting ScanRuns."""

from datetime import date, datetime, timezone
from typing import Optional

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from best_bullish_screener import (
    build_buy_signals_table,
    compute_market_breadth,
    find_pending_watchlist,
)
from inside_bar_breakout import detect_inside_bar_breakouts
from inside_bar_screener import fetch_market_data, get_nifty500_metadata, trim_sparse_trailing_bars

from backend.app.models import PaperTrade, PortfolioConfig, ScanRun, ScanSignal, ScanWatchlistItem


def ensure_portfolio_config(db: Session, account: str = "auto") -> PortfolioConfig:
    """Returns PortfolioConfig for `account` ('auto' or 'manual'), seeding defaults if absent."""
    acc = account.strip().lower()
    if acc not in ("auto", "manual"):
        acc = "auto"
    cfg = db.scalar(select(PortfolioConfig).where(PortfolioConfig.account == acc))
    if cfg is None:
        cfg = PortfolioConfig(
            account=acc,
            initial_capital=500_000.0,
            max_slots=10,
            target_pct=20.0,
            sl_pct=10.0,
            min_breadth_pct=40.0,
            min_turnover_cr=5.0,
            auto_trade_enabled=(acc == "auto"),
            max_buys_per_day=3,
            max_gap_up_pct=2.0,
        )
        db.add(cfg)
        db.commit()
        db.refresh(cfg)
    return cfg


def compute_current_slot_allocation(
    db: Session,
    cfg: PortfolioConfig,
    live_quotes: Optional[dict[str, float]] = None,
    account: str = "auto",
) -> float:
    """Computes min(available_cash, mtm_equity / max_slots) for the specified account."""
    trades = db.scalars(select(PaperTrade).where(PaperTrade.account == account)).all()
    closed_pnl = sum(float(t.realized_pnl or 0.0) for t in trades if t.status == "CLOSED")
    open_trades = [t for t in trades if t.status == "OPEN"]
    deployed = sum(float(t.invested_amount) for t in open_trades)
    cash = float(cfg.initial_capital) + closed_pnl - deployed

    quotes = live_quotes or {}
    holdings_val = sum(float(quotes.get(t.symbol, t.entry_price)) * int(t.qty) for t in open_trades)
    mtm_equity = cash + holdings_val
    slot_target = mtm_equity / max(1, int(cfg.max_slots))
    return round(max(0.0, min(cash, slot_target)), 2)


def _parse_date(val) -> date:
    return pd.Timestamp(val).date()


def execute_and_persist_scan(
    db: Session,
    period: str = "2y",
    use_cache: bool = True,
    force: bool = False,
) -> ScanRun:
    """
    Runs the canonical Nifty 500 Inside Bar screener and atomically persists ScanRun,
    ScanSignals, and ScanWatchlistItems into the database.
    """
    cfg = ensure_portfolio_config(db)
    metadata_df = get_nifty500_metadata()
    symbols = metadata_df["Symbol"].dropna().astype(str).tolist()
    yf_tickers = [s if s.endswith(".NS") else f"{s}.NS" for s in symbols]

    market_df = fetch_market_data(
        tickers=yf_tickers,
        period=period,
        interval="1d",
        use_cache=use_cache,
    )
    trimmed_df = trim_sparse_trailing_bars(market_df)
    if trimmed_df.empty:
        raise RuntimeError("Market dataset is empty after trimming sparse trailing bars.")

    bar_date = _parse_date(trimmed_df.index[-1])
    bar_date_str = bar_date.strftime("%Y-%m-%d")

    existing = db.scalar(select(ScanRun).where(ScanRun.bar_date == bar_date))
    if existing is not None and not force and existing.status == "COMPLETED":
        return existing

    breadth_pct, above_cnt, total_cnt = compute_market_breadth(trimmed_df)
    regime_status = "BULLISH" if breadth_pct > float(cfg.min_breadth_pct) else "BEARISH"

    breakouts_df = detect_inside_bar_breakouts(
        market_df=trimmed_df,
        metadata_df=metadata_df,
        min_volume=100_000,
        min_price=100.0,
        max_window=3,
        invalidate_on="low",
        dedupe_breakouts=True,
        side="bullish",
    )

    buy_today_df = pd.DataFrame()
    if not breakouts_df.empty:
        all_buy_df = build_buy_signals_table(
            breakouts_df=breakouts_df,
            capital=float(cfg.initial_capital),
            max_slots=int(cfg.max_slots),
            target_pct=float(cfg.target_pct),
            sl_pct=float(cfg.sl_pct),
            min_turnover_cr=float(cfg.min_turnover_cr),
            min_breadth=float(cfg.min_breadth_pct),
        )
        if not all_buy_df.empty:
            buy_today_df = all_buy_df[all_buy_df["Breakout_Date"] == bar_date_str].copy()

    watchlist_df = find_pending_watchlist(
        market_df=trimmed_df,
        metadata_df=metadata_df,
        min_volume=100_000,
        min_price=100.0,
        min_turnover_cr=float(cfg.min_turnover_cr),
        max_window=3,
    )

    if existing is not None:
        db.delete(existing)
        db.flush()

    tgt_col = f"Target_{float(cfg.target_pct):g}pct"
    sl_col = f"SL_{float(cfg.sl_pct):g}pct"

    scan_run = ScanRun(
        bar_date=bar_date,
        ran_at=datetime.now(timezone.utc),
        breadth_pct=float(breadth_pct),
        above_sma50_count=int(above_cnt),
        total_valid_count=int(total_cnt),
        regime_status=regime_status,
        buy_count=int(len(buy_today_df)),
        watchlist_count=int(len(watchlist_df)),
        status="COMPLETED",
    )

    for _, row in buy_today_df.iterrows():
        scan_run.signals.append(
            ScanSignal(
                rank=int(row["Rank"]),
                symbol=str(row["Symbol"]),
                company_name=str(row.get("Company_Name", "")),
                industry=str(row.get("Industry", "")),
                setup_date=_parse_date(row["Setup_Date"]),
                mother_date=_parse_date(row["Mother_Date"]),
                days_to_breakout=int(row["Days_To_Breakout"]),
                color_pattern=str(row.get("Color_Pattern", "")),
                entry_price=round(float(row["Entry_Price"]), 2),
                target_price=round(float(row[tgt_col]), 2),
                sl_price=round(float(row[sl_col]), 2),
                mom_6m_pct=round(float(row["Mom_6M_%"]), 2),
                avg_turnover_cr=round(float(row["Avg_Turnover_Cr"]), 2),
                mother_high=round(float(row["Mother_High"]), 2),
                mother_low=round(float(row["Mother_Low"]), 2),
                sma_50=round(float(row["SMA_50"]), 2),
                dist_above_sma50_pct=round(float(row["Dist_Above_SMA50_%"]), 2),
                breakout_pct=round(float(row["Breakout_Pct"]), 2),
                vol_ratio=round(float(row["Vol_Ratio"]), 2) if pd.notna(row.get("Vol_Ratio")) else None,
            )
        )

    for _, row in watchlist_df.iterrows():
        scan_run.watchlist_items.append(
            ScanWatchlistItem(
                rank=int(row["Rank"]),
                symbol=str(row["Symbol"]),
                company_name=str(row.get("Company_Name", "")),
                industry=str(row.get("Industry", "")),
                setup_colors=str(row.get("Setup_Colors", "")),
                setup_date=_parse_date(row["Setup_Date"]),
                mother_date=_parse_date(row["Mother_Date"]),
                age_bars=int(row["Age_Bars"]),
                days_left=int(row["Days_Left_To_Breakout"]),
                last_close=round(float(row["Last_Close"]), 2),
                trigger_above=round(float(row["Trigger_Above"]), 2),
                pct_to_trigger_pct=round(float(row["Pct_To_Trigger_%"]), 2),
                invalidation_below=round(float(row["Invalidation_Below"]), 2),
                mom_6m_pct=round(float(row["Mom_6M_%"]), 2),
                avg_turnover_cr=round(float(row["Avg_Turnover_Cr"]), 2),
                sma_50=round(float(row["SMA_50"]), 2),
                dist_above_sma50_pct=round(float(row["Dist_Above_SMA50_%"]), 2),
                compression_ratio=(
                    round(float(row["Compression_Ratio"]), 2)
                    if pd.notna(row.get("Compression_Ratio"))
                    else None
                ),
            )
        )

    db.add(scan_run)
    db.commit()
    db.refresh(scan_run)
    return scan_run
