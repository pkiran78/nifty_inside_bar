"""Screener service wrapping root strategy modules and persisting ScanRuns for Inside Bar & Momentum."""

from datetime import date, datetime, timezone
import gc
from typing import Optional

import numpy as np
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


VALID_ACCOUNTS = ("auto", "momentum", "manual")
VALID_STRATEGIES = ("inside_bar", "momentum")


def normalize_account(account: str) -> str:
    acc = (account or "auto").strip().lower()
    return acc if acc in VALID_ACCOUNTS else "auto"


def strategy_for_account(account: str) -> str:
    return "momentum" if normalize_account(account) == "momentum" else "inside_bar"


def ensure_portfolio_config(db: Session, account: str = "auto") -> PortfolioConfig:
    """Returns PortfolioConfig for `account` ('auto', 'momentum', or 'manual'), seeding defaults if absent."""
    acc = normalize_account(account)
    cfg = db.scalar(select(PortfolioConfig).where(PortfolioConfig.account == acc))
    if cfg is None:
        if acc == "momentum":
            cfg = PortfolioConfig(
                account="momentum",
                initial_capital=500_000.0,
                max_slots=20,
                exit_mode="trailing_sl",
                target_pct=0.0,
                sl_pct=20.0,
                trail_pct=20.0,
                min_breadth_pct=0.0,
                min_turnover_cr=5.0,
                auto_trade_enabled=True,
                max_buys_per_day=5,
                max_gap_up_pct=5.0,
            )
        else:
            cfg = PortfolioConfig(
                account=acc,
                initial_capital=500_000.0,
                max_slots=10,
                exit_mode="fixed",
                target_pct=20.0,
                sl_pct=10.0,
                trail_pct=None,
                min_breadth_pct=0.0,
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
    acc = normalize_account(account)
    trades = db.scalars(select(PaperTrade).where(PaperTrade.account == acc)).all()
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


def build_momentum_signals_df(
    trimmed_df: pd.DataFrame,
    metadata_df: pd.DataFrame,
    breadth_pct: float,
    min_breadth: float = 0.0,
    min_turnover_cr: float = 5.0,
    min_price: float = 100.0,
    min_volume: int = 100_000,
    trail_pct: float = 20.0,
    top_n: int = 40,
) -> pd.DataFrame:
    """
    Computes the EOD 6-Month Momentum Leaderboard on the latest bar of `trimmed_df`:
      - Market regime gate (when min_breadth > 0): breadth_pct > min_breadth
      - Stock filters: Close > 100, Volume > 100k, Close > 50-SMA, 20d Avg Turnover > 5 Cr, valid Mom_6M_%
      - Ranked by Mom_6M_% descending (top `top_n` rows).
    """
    if trimmed_df.empty or len(trimmed_df) < 127 or (min_breadth > 0 and breadth_pct <= min_breadth):
        return pd.DataFrame()

    close_df = trimmed_df["Close"]
    vol_df = trimmed_df["Volume"]
    sma50_df = close_df.rolling(window=50).mean()
    vol_sma20_df = vol_df.rolling(window=20).mean()
    turnover_cr_df = (close_df * vol_df).rolling(window=20).mean() / 1e7
    mom6m_df = close_df.pct_change(126) * 100.0

    last_c = close_df.iloc[-1]
    last_v = vol_df.iloc[-1]
    last_sma = sma50_df.iloc[-1]
    last_vsma = vol_sma20_df.iloc[-1]
    last_turn = turnover_cr_df.iloc[-1]
    last_mom = mom6m_df.iloc[-1]

    symbol_to_name = {}
    symbol_to_ind = {}
    if not metadata_df.empty and "Symbol" in metadata_df.columns:
        symbol_to_name = dict(zip(metadata_df["Symbol"], metadata_df["Company Name"]))
        symbol_to_ind = dict(zip(metadata_df["Symbol"], metadata_df.get("Industry", "")))

    bar_date_str = pd.Timestamp(trimmed_df.index[-1]).strftime("%Y-%m-%d")
    rows = []
    for ticker in close_df.columns:
        c = last_c.get(ticker)
        v = last_v.get(ticker)
        sma = last_sma.get(ticker)
        turn = last_turn.get(ticker)
        mom = last_mom.get(ticker)
        if any(pd.isna(x) for x in (c, v, sma, turn, mom)):
            continue
        c_f, v_f, sma_f, turn_f, mom_f = float(c), float(v), float(sma), float(turn), float(mom)
        if c_f <= min_price or v_f <= min_volume or c_f <= sma_f or turn_f <= min_turnover_cr:
            continue

        vsma_val = last_vsma.get(ticker)
        vol_ratio = (v_f / float(vsma_val)) if (pd.notna(vsma_val) and float(vsma_val) > 0) else np.nan
        sym = str(ticker)[:-3] if str(ticker).endswith(".NS") else str(ticker)
        rows.append(
            {
                "Symbol": sym,
                "Company_Name": symbol_to_name.get(sym, sym),
                "Industry": symbol_to_ind.get(sym, "N/A"),
                "Setup_Date": bar_date_str,
                "Mother_Date": bar_date_str,
                "Entry_Price": round(c_f, 2),
                "SL_Price": round(c_f * (1.0 - trail_pct / 100.0), 2),
                "Mom_6M_%": round(mom_f, 2),
                "Avg_Turnover_Cr": round(turn_f, 2),
                "SMA_50": round(sma_f, 2),
                "Dist_Above_SMA50_%": round(((c_f - sma_f) / sma_f) * 100.0, 2),
                "Vol_Ratio": round(vol_ratio, 2) if not np.isnan(vol_ratio) else np.nan,
            }
        )

    if not rows:
        return pd.DataFrame()

    df = pd.DataFrame(rows)
    df.sort_values(by=["Mom_6M_%", "Symbol"], ascending=[False, True], inplace=True)
    df = df.head(top_n).reset_index(drop=True)
    df.insert(0, "Rank", np.arange(1, len(df) + 1))
    return df


def _load_market_bundle(period: str = "2y", use_cache: bool = True) -> tuple[pd.DataFrame, pd.DataFrame]:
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
    return metadata_df, trimmed_df


def _persist_single_strategy_scan(
    db: Session,
    strategy: str,
    trimmed_df: pd.DataFrame,
    metadata_df: pd.DataFrame,
    force: bool = False,
) -> ScanRun:
    strat = strategy if strategy in VALID_STRATEGIES else "inside_bar"
    cfg_account = "momentum" if strat == "momentum" else "auto"
    cfg = ensure_portfolio_config(db, account=cfg_account)

    bar_date = _parse_date(trimmed_df.index[-1])
    bar_date_str = bar_date.strftime("%Y-%m-%d")

    existing = db.scalar(
        select(ScanRun).where(ScanRun.strategy == strat, ScanRun.bar_date == bar_date)
    )
    if existing is not None and not force and existing.status == "COMPLETED":
        return existing

    breadth_pct, above_cnt, total_cnt = compute_market_breadth(trimmed_df)
    min_br = float(cfg.min_breadth_pct)
    regime_status = "BULLISH" if (min_br <= 0 or breadth_pct > min_br) else "BEARISH"

    if strat == "momentum":
        trail_pct = float(cfg.trail_pct or cfg.sl_pct or 20.0)
        mom_df = build_momentum_signals_df(
            trimmed_df=trimmed_df,
            metadata_df=metadata_df,
            breadth_pct=float(breadth_pct),
            min_breadth=float(cfg.min_breadth_pct),
            min_turnover_cr=float(cfg.min_turnover_cr),
            trail_pct=trail_pct,
        )
        if existing is not None:
            db.delete(existing)
            db.flush()

        scan_run = ScanRun(
            strategy="momentum",
            bar_date=bar_date,
            ran_at=datetime.now(timezone.utc),
            breadth_pct=float(breadth_pct),
            above_sma50_count=int(above_cnt),
            total_valid_count=int(total_cnt),
            regime_status=regime_status,
            buy_count=int(len(mom_df)),
            watchlist_count=0,
            status="COMPLETED",
        )
        for _, row in mom_df.iterrows():
            entry_px = round(float(row["Entry_Price"]), 2)
            sl_px = round(float(row["SL_Price"]), 2)
            scan_run.signals.append(
                ScanSignal(
                    rank=int(row["Rank"]),
                    symbol=str(row["Symbol"]),
                    company_name=str(row.get("Company_Name", "")),
                    industry=str(row.get("Industry", "")),
                    setup_date=bar_date,
                    mother_date=bar_date,
                    days_to_breakout=0,
                    color_pattern="MOM",
                    entry_price=entry_px,
                    target_price=None,
                    sl_price=sl_px,
                    mom_6m_pct=round(float(row["Mom_6M_%"]), 2),
                    avg_turnover_cr=round(float(row["Avg_Turnover_Cr"]), 2),
                    mother_high=entry_px,
                    mother_low=sl_px,
                    sma_50=round(float(row["SMA_50"]), 2),
                    dist_above_sma50_pct=round(float(row["Dist_Above_SMA50_%"]), 2),
                    breakout_pct=0.0,
                    vol_ratio=round(float(row["Vol_Ratio"]), 2) if pd.notna(row.get("Vol_Ratio")) else None,
                )
            )
        db.add(scan_run)
        db.commit()
        db.refresh(scan_run)
        return scan_run

    # Inside Bar scanner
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
        strategy="inside_bar",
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


def execute_and_persist_scan(
    db: Session,
    period: str = "2y",
    use_cache: bool = True,
    force: bool = False,
    strategy: str = "inside_bar",
) -> ScanRun:
    """Runs and persists a single strategy scan ('inside_bar' or 'momentum')."""
    metadata_df, trimmed_df = _load_market_bundle(period=period, use_cache=use_cache)
    scan_run = _persist_single_strategy_scan(
        db=db,
        strategy=strategy,
        trimmed_df=trimmed_df,
        metadata_df=metadata_df,
        force=force,
    )
    gc.collect()
    return scan_run


def execute_all_scans(
    db: Session,
    period: str = "2y",
    use_cache: bool = True,
    force: bool = False,
) -> dict[str, ScanRun]:
    """Loads market data once and persists both 'inside_bar' and 'momentum' ScanRuns."""
    metadata_df, trimmed_df = _load_market_bundle(period=period, use_cache=use_cache)
    ib_scan = _persist_single_strategy_scan(db, "inside_bar", trimmed_df, metadata_df, force=force)
    mom_scan = _persist_single_strategy_scan(db, "momentum", trimmed_df, metadata_df, force=force)
    gc.collect()
    return {"inside_bar": ib_scan, "momentum": mom_scan}
