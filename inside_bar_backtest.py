#!/usr/bin/env python3
"""
=============================================================================
Nifty 500 Inside Bar Breakout Backtester
=============================================================================
Simulates a cash-constrained daily equity portfolio on Inside Bar breakouts
(Close > Mother High within 1..N bars) with configurable Target & Stoploss:

  - Target Modes   : 'pct' (fixed % above entry), 'rr' (R-multiple of SL risk),
                     or 'none' (time-exit / open until end)
  - Stoploss Modes : 'pct' (fixed % below entry), 'mother_low' (Mother_Low),
                     'inside_low' (Inside_Low), or 'none'
  - Sweep Support  : Pass multiple --targets and/or --stoplosses (or --sweep)
                     to compare all Target/SL combinations side-by-side.
  - Signal Filters : --max-window, --color-filter, --trend-filter, --min-vol-ratio

Execution uses conservative daily bar resolution (gap opens checked first,
then SL checked before Target on the same candle).
=============================================================================
"""

import argparse
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from inside_bar_breakout import detect_inside_bar_breakouts, normalize_side  # noqa: E402
from inside_bar_screener import (  # noqa: E402
    CACHE_DIR,
    OUTPUT_DIR,
    TIMEFRAME_LABELS,
    TIMEFRAME_MAP,
    ensure_directories,
    fetch_market_data,
    get_nifty500_metadata,
    trim_sparse_trailing_bars,
)


@dataclass(frozen=True)
class BacktestConfig:
    side: str = "bullish"           # 'bullish' (long) or 'bearish' (short)
    target_mode: str = "pct"        # 'pct', 'rr', 'none'
    target_val: Optional[float] = 10.0
    sl_mode: str = "pct"            # 'pct', 'mother_low', 'inside_low', 'mother_high', 'inside_high', 'none'
    sl_val: Optional[float] = 5.0
    max_hold: Optional[int] = None
    initial_capital: float = 500_000.0
    position_size: float = 25_000.0
    slippage_bps: float = 0.0

    def label(self) -> str:
        t_str = (
            "noTgt"
            if self.target_mode == "none" or self.target_val is None
            else (f"tgt{self.target_val:g}pct" if self.target_mode == "pct" else f"tgt{self.target_val:g}R")
        )
        if self.sl_mode == "none":
            s_str = "noSL"
        elif self.sl_mode == "pct" and self.sl_val is not None:
            s_str = f"sl{self.sl_val:g}pct"
        else:
            s_str = f"sl_{self.sl_mode}"
        h_str = f"_hold{self.max_hold}" if self.max_hold else ""
        return f"{t_str}_{s_str}{h_str}"


def filter_breakout_signals(
    signals_df: pd.DataFrame,
    side: str = "bullish",
    max_window: int = 3,
    color_filter: str = "all",
    trend_filter: str = "none",
    min_vol_ratio: float = 0.0,
) -> pd.DataFrame:
    """Applies optional breakout window, candle-color, trend, and volume filters."""
    df = signals_df.copy()
    df = df[df["Days_To_Breakout"] <= max_window]

    color_predicates = {
        "G-R-G": lambda d: d["Color_Pattern"] == "G-R-G",
        "G-R": lambda d: (d["Mother_Color"] == "Green") & (d["Inside_Color"] == "Red"),
        "G-G-G": lambda d: d["Color_Pattern"] == "G-G-G",
        "R-R-G": lambda d: d["Color_Pattern"] == "R-R-G",
        "R-R": lambda d: (d["Mother_Color"] == "Red") & (d["Inside_Color"] == "Red"),
        "R-G-R": lambda d: d["Color_Pattern"] == "R-G-R",
        "R-G": lambda d: (d["Mother_Color"] == "Red") & (d["Inside_Color"] == "Green"),
        "R-R-R": lambda d: d["Color_Pattern"] == "R-R-R",
        "G-R-R": lambda d: d["Color_Pattern"] == "G-R-R",
        "green-bo": lambda d: d["Breakout_Color"] == "Green",
        "red-bo": lambda d: d["Breakout_Color"] == "Red",
        "opposite-inside": lambda d: d["Mother_Color"] != d["Inside_Color"],
    }
    if color_filter in color_predicates:
        df = df[color_predicates[color_filter](df)]

    if trend_filter == "sma50":
        if side == "bullish" and "Above_SMA50" in df.columns:
            df = df[df["Above_SMA50"] == True]
        elif side == "bearish":
            if "Below_SMA50" in df.columns:
                df = df[df["Below_SMA50"] == True]
            elif "SMA_50" in df.columns:
                df = df[df["SMA_50"].notna() & (df["Breakout_Close"] < df["SMA_50"])]
    elif trend_filter == "sma200":
        if side == "bullish" and "Above_SMA200" in df.columns:
            df = df[df["Above_SMA200"] == True]
        elif side == "bearish":
            if "Below_SMA200" in df.columns:
                df = df[df["Below_SMA200"] == True]
            elif "SMA_200" in df.columns:
                df = df[df["SMA_200"].notna() & (df["Breakout_Close"] < df["SMA_200"])]

    if min_vol_ratio > 0 and "Vol_Ratio" in df.columns:
        df = df[df["Vol_Ratio"].fillna(0.0) >= min_vol_ratio]

    return df.reset_index(drop=True)


def _resolve_sl_mode(sl_mode: str, side: str) -> str:
    if sl_mode == "mother_extreme":
        return "mother_low" if side == "bullish" else "mother_high"
    if sl_mode == "inside_extreme":
        return "inside_low" if side == "bullish" else "inside_high"
    return sl_mode


def _compute_exit_levels(
    entry_price: float,
    row: pd.Series,
    cfg: BacktestConfig,
) -> tuple[Optional[float], Optional[float]]:
    """Computes (target_price, sl_price) for a bullish (long) or bearish (short) trade."""
    is_bullish = cfg.side == "bullish"
    sl_mode = _resolve_sl_mode(cfg.sl_mode, cfg.side)

    sl_price: Optional[float] = None
    if sl_mode == "pct" and cfg.sl_val is not None and cfg.sl_val > 0:
        sl_price = entry_price * (1.0 - cfg.sl_val / 100.0) if is_bullish else entry_price * (1.0 + cfg.sl_val / 100.0)
    elif sl_mode == "mother_low":
        sl_price = float(row["Mother_Low"])
    elif sl_mode == "inside_low":
        sl_price = float(row["Inside_Low"])
    elif sl_mode == "mother_high":
        sl_price = float(row["Mother_High"])
    elif sl_mode == "inside_high":
        sl_price = float(row["Inside_High"])

    if sl_price is not None:
        if is_bullish and sl_price >= entry_price:
            return None, None
        if not is_bullish and sl_price <= entry_price:
            return None, None

    target_price: Optional[float] = None
    if cfg.target_mode == "pct" and cfg.target_val is not None and cfg.target_val > 0:
        target_price = entry_price * (1.0 + cfg.target_val / 100.0) if is_bullish else entry_price * (1.0 - cfg.target_val / 100.0)
    elif cfg.target_mode == "rr" and cfg.target_val is not None and cfg.target_val > 0:
        if sl_price is None:
            raise ValueError("target-mode='rr' requires an active stoploss.")
        risk_per_share = (entry_price - sl_price) if is_bullish else (sl_price - entry_price)
        target_price = (entry_price + cfg.target_val * risk_per_share) if is_bullish else (entry_price - cfg.target_val * risk_per_share)

    if target_price is not None and target_price <= 0:
        return None, None

    return target_price, sl_price


def run_backtest(
    market_df: pd.DataFrame,
    signals_df: pd.DataFrame,
    cfg: BacktestConfig,
) -> dict:
    """
    Runs a daily cash-constrained portfolio simulation over `market_df` using `signals_df`.
    Returns summary metrics, trades DataFrame, and daily equity curve DataFrame.
    """
    open_df = market_df["Open"]
    high_df = market_df["High"]
    low_df = market_df["Low"]
    close_df = market_df["Close"]

    dates = close_df.index.sort_values()
    date_strs = [pd.Timestamp(d).strftime("%Y-%m-%d") for d in dates]

    # Index signals by Breakout_Date string, sorted by Vol_Ratio desc then Symbol
    sig_sorted = signals_df.copy()
    if "Vol_Ratio" not in sig_sorted.columns:
        sig_sorted["Vol_Ratio"] = 1.0
    sig_sorted["_vol_sort"] = sig_sorted["Vol_Ratio"].fillna(0.0)
    sig_sorted.sort_values(
        by=["Breakout_Date", "_vol_sort", "Symbol"],
        ascending=[True, False, True],
        inplace=True,
    )
    signals_by_date: dict[str, list[pd.Series]] = {}
    for _, row in sig_sorted.iterrows():
        signals_by_date.setdefault(str(row["Breakout_Date"]), []).append(row)

    cash = float(cfg.initial_capital)
    slip = cfg.slippage_bps / 10_000.0
    active_positions: dict[str, dict] = {}
    trades_log: list[dict] = []
    equity_rows: list[dict] = []

    skipped_no_cash = 0
    skipped_already_held = 0
    skipped_invalid = 0
    trade_id = 1

    last_prices: dict[str, float] = {}

    for bar_idx, (dt, d_str) in enumerate(zip(dates, date_strs)):
        # 1. Process exits on active positions (entry bar was a prior bar)
        for ticker in list(active_positions.keys()):
            pos = active_positions[ticker]
            o = open_df[ticker].iloc[bar_idx]
            h = high_df[ticker].iloc[bar_idx]
            l = low_df[ticker].iloc[bar_idx]
            c = close_df[ticker].iloc[bar_idx]

            if pd.isna(c) or c <= 0:
                continue

            last_prices[ticker] = float(c)
            o = float(o) if not pd.isna(o) else float(c)
            h = float(h) if not pd.isna(h) else float(c)
            l = float(l) if not pd.isna(l) else float(c)

            pos["bars_held"] += 1
            pos["max_high"] = max(pos["max_high"], h)
            pos["min_low"] = min(pos["min_low"], l)

            tgt_p = pos["target_price"]
            sl_p = pos["sl_price"]

            exit_price: Optional[float] = None
            exit_reason: Optional[str] = None

            # Conservative intrabar resolution: open gaps first, then SL before Target
            is_bullish = cfg.side == "bullish"
            if is_bullish:
                if sl_p is not None and o <= sl_p:
                    exit_price, exit_reason = o, "STOPLOSS_GAP"
                elif tgt_p is not None and o >= tgt_p:
                    exit_price, exit_reason = o, "TARGET_GAP"
                elif sl_p is not None and l <= sl_p:
                    exit_price, exit_reason = sl_p, "STOPLOSS"
                elif tgt_p is not None and h >= tgt_p:
                    exit_price, exit_reason = tgt_p, "TARGET"
                elif cfg.max_hold is not None and pos["bars_held"] >= cfg.max_hold:
                    exit_price, exit_reason = float(c), "MAX_HOLD"
            else:
                if sl_p is not None and o >= sl_p:
                    exit_price, exit_reason = o, "STOPLOSS_GAP"
                elif tgt_p is not None and o <= tgt_p:
                    exit_price, exit_reason = o, "TARGET_GAP"
                elif sl_p is not None and h >= sl_p:
                    exit_price, exit_reason = sl_p, "STOPLOSS"
                elif tgt_p is not None and l <= tgt_p:
                    exit_price, exit_reason = tgt_p, "TARGET"
                elif cfg.max_hold is not None and pos["bars_held"] >= cfg.max_hold:
                    exit_price, exit_reason = float(c), "MAX_HOLD"

            if exit_price is not None:
                if is_bullish:
                    net_exit = exit_price * (1.0 - slip)
                    proceeds = net_exit * pos["shares"]
                    cash += proceeds
                    pnl = proceeds - pos["invested"]
                    mfe_pct = ((pos["max_high"] - pos["entry_price"]) / pos["entry_price"]) * 100.0
                    mae_pct = ((pos["min_low"] - pos["entry_price"]) / pos["entry_price"]) * 100.0
                else:
                    net_exit = exit_price * (1.0 + slip)
                    pnl = (pos["entry_price"] - net_exit) * pos["shares"]
                    cash += pos["invested"] + pnl
                    mfe_pct = ((pos["entry_price"] - pos["min_low"]) / pos["entry_price"]) * 100.0
                    mae_pct = ((pos["entry_price"] - pos["max_high"]) / pos["entry_price"]) * 100.0
                ret_pct = (pnl / pos["invested"]) * 100.0
                trades_log.append(
                    {
                        "Trade_ID": pos["trade_id"],
                        "Side": cfg.side,
                        "Symbol": pos["symbol"],
                        "Setup_Date": pos["setup_date"],
                        "Entry_Date": pos["entry_date"],
                        "Exit_Date": d_str,
                        "Status": "CLOSED",
                        "Exit_Reason": exit_reason,
                        "Days_To_Breakout": pos["days_to_breakout"],
                        "Color_Pattern": pos["color_pattern"],
                        "Above_SMA50": pos["above_sma50"],
                        "Shares": pos["shares"],
                        "Entry_Price": round(pos["entry_price"], 2),
                        "Target_Price": round(tgt_p, 2) if tgt_p is not None else np.nan,
                        "SL_Price": round(sl_p, 2) if sl_p is not None else np.nan,
                        "Exit_Price": round(net_exit, 2),
                        "Invested": round(pos["invested"], 2),
                        "PnL": round(pnl, 2),
                        "Return_%": round(ret_pct, 2),
                        "Holding_Bars": pos["bars_held"],
                        "MFE_%": round(mfe_pct, 2),
                        "MAE_%": round(mae_pct, 2),
                    }
                )
                del active_positions[ticker]

        # 2. Process new entries on Breakout_Date close
        for sig_row in signals_by_date.get(d_str, []):
            sym = str(sig_row["Symbol"])
            ticker = sym if sym.endswith(".NS") else f"{sym}.NS"
            if ticker not in close_df.columns:
                skipped_invalid += 1
                continue
            if ticker in active_positions:
                skipped_already_held += 1
                continue

            raw_close = close_df[ticker].iloc[bar_idx]
            if pd.isna(raw_close) or raw_close <= 0:
                skipped_invalid += 1
                continue

            entry_raw = float(raw_close)
            last_prices[ticker] = entry_raw
            entry_exec = entry_raw * (1.0 + slip) if cfg.side == "bullish" else entry_raw * (1.0 - slip)

            target_price, sl_price = _compute_exit_levels(entry_exec, sig_row, cfg)
            if cfg.sl_mode in ("mother_low", "inside_low", "mother_high", "inside_high", "mother_extreme", "inside_extreme") and sl_price is None:
                skipped_invalid += 1
                continue
            if cfg.target_mode in ("pct", "rr") and target_price is None:
                skipped_invalid += 1
                continue

            shares = int(cfg.position_size // entry_exec)
            if shares <= 0:
                skipped_invalid += 1
                continue

            invested = shares * entry_exec
            if cash < invested:
                skipped_no_cash += 1
                continue

            cash -= invested
            active_positions[ticker] = {
                "trade_id": trade_id,
                "symbol": sym,
                "setup_date": str(sig_row["Setup_Date"]),
                "entry_date": d_str,
                "days_to_breakout": int(sig_row["Days_To_Breakout"]),
                "color_pattern": str(sig_row.get("Color_Pattern", "N/A")),
                "above_sma50": bool(sig_row.get("Above_SMA50", False)),
                "shares": shares,
                "entry_price": entry_exec,
                "invested": invested,
                "target_price": target_price,
                "sl_price": sl_price,
                "bars_held": 0,
                "max_high": entry_raw,
                "min_low": entry_raw,
            }
            trade_id += 1

        # 3. Mark-to-market daily portfolio equity
        holdings_value = 0.0
        for ticker, pos in active_positions.items():
            px = close_df[ticker].iloc[bar_idx]
            if not pd.isna(px) and px > 0:
                last_prices[ticker] = float(px)
            cur_px = last_prices.get(ticker, pos["entry_price"])
            if cfg.side == "bullish":
                holdings_value += pos["shares"] * cur_px
            else:
                holdings_value += pos["invested"] + (pos["entry_price"] - cur_px) * pos["shares"]

        total_equity = cash + holdings_value
        equity_rows.append(
            {
                "Date": d_str,
                "Cash": round(cash, 2),
                "Holdings_Value": round(holdings_value, 2),
                "Total_Equity": round(total_equity, 2),
                "Active_Positions": len(active_positions),
            }
        )

    # Record open positions at end of dataset
    final_date_str = date_strs[-1]
    for ticker, pos in active_positions.items():
        mtm_price = last_prices.get(ticker, pos["entry_price"])
        if cfg.side == "bullish":
            pnl = (mtm_price - pos["entry_price"]) * pos["shares"]
            mfe_pct = ((pos["max_high"] - pos["entry_price"]) / pos["entry_price"]) * 100.0
            mae_pct = ((pos["min_low"] - pos["entry_price"]) / pos["entry_price"]) * 100.0
        else:
            pnl = (pos["entry_price"] - mtm_price) * pos["shares"]
            mfe_pct = ((pos["entry_price"] - pos["min_low"]) / pos["entry_price"]) * 100.0
            mae_pct = ((pos["entry_price"] - pos["max_high"]) / pos["entry_price"]) * 100.0
        ret_pct = (pnl / pos["invested"]) * 100.0
        trades_log.append(
            {
                "Trade_ID": pos["trade_id"],
                "Side": cfg.side,
                "Symbol": pos["symbol"],
                "Setup_Date": pos["setup_date"],
                "Entry_Date": pos["entry_date"],
                "Exit_Date": final_date_str,
                "Status": "OPEN",
                "Exit_Reason": "OPEN_MTM",
                "Days_To_Breakout": pos["days_to_breakout"],
                "Color_Pattern": pos["color_pattern"],
                "Above_SMA50": pos["above_sma50"],
                "Shares": pos["shares"],
                "Entry_Price": round(pos["entry_price"], 2),
                "Target_Price": round(pos["target_price"], 2) if pos["target_price"] is not None else np.nan,
                "SL_Price": round(pos["sl_price"], 2) if pos["sl_price"] is not None else np.nan,
                "Exit_Price": round(mtm_price, 2),
                "Invested": round(pos["invested"], 2),
                "PnL": round(pnl, 2),
                "Return_%": round(ret_pct, 2),
                "Holding_Bars": pos["bars_held"],
                "MFE_%": round(mfe_pct, 2),
                "MAE_%": round(mae_pct, 2),
            }
        )

    trades_df = pd.DataFrame(trades_log)
    equity_df = pd.DataFrame(equity_rows)
    summary = _compute_summary_metrics(
        cfg=cfg,
        trades_df=trades_df,
        equity_df=equity_df,
        total_signals=len(signals_df),
        skipped_no_cash=skipped_no_cash,
        skipped_already_held=skipped_already_held,
        skipped_invalid=skipped_invalid,
    )
    return {"summary": summary, "trades": trades_df, "equity": equity_df}


def _compute_summary_metrics(
    cfg: BacktestConfig,
    trades_df: pd.DataFrame,
    equity_df: pd.DataFrame,
    total_signals: int,
    skipped_no_cash: int,
    skipped_already_held: int,
    skipped_invalid: int,
) -> dict:
    """Computes portfolio and trade-level performance statistics."""
    final_equity = float(equity_df["Total_Equity"].iloc[-1]) if not equity_df.empty else cfg.initial_capital
    total_ret_pct = ((final_equity - cfg.initial_capital) / cfg.initial_capital) * 100.0

    # CAGR over dataset span
    if len(equity_df) >= 2:
        start_dt = pd.to_datetime(equity_df["Date"].iloc[0])
        end_dt = pd.to_datetime(equity_df["Date"].iloc[-1])
        years = max((end_dt - start_dt).days / 365.25, 1 / 365.25)
        cagr_pct = ((final_equity / cfg.initial_capital) ** (1.0 / years) - 1.0) * 100.0
    else:
        years = 0.0
        cagr_pct = 0.0

    # Max portfolio drawdown
    if not equity_df.empty:
        eq_series = equity_df["Total_Equity"]
        rolling_peak = eq_series.cummax()
        dd_series = ((eq_series - rolling_peak) / rolling_peak) * 100.0
        max_dd_pct = float(dd_series.min())
        max_concurrent = int(equity_df["Active_Positions"].max())
    else:
        max_dd_pct = 0.0
        max_concurrent = 0

    closed = trades_df[trades_df["Status"] == "CLOSED"] if not trades_df.empty else pd.DataFrame()
    open_cnt = int((trades_df["Status"] == "OPEN").sum()) if not trades_df.empty else 0

    if not closed.empty:
        wins = closed[closed["PnL"] > 0]
        losses = closed[closed["PnL"] <= 0]
        win_rate = len(wins) / len(closed) * 100.0
        gross_profit = float(wins["PnL"].sum())
        gross_loss = abs(float(losses["PnL"].sum()))
        profit_factor = (gross_profit / gross_loss) if gross_loss > 0 else np.inf
        avg_ret = float(closed["Return_%"].mean())
        avg_win = float(wins["Return_%"].mean()) if not wins.empty else 0.0
        avg_loss = float(losses["Return_%"].mean()) if not losses.empty else 0.0
        realized_pnl = float(closed["PnL"].sum())
        avg_hold = float(closed["Holding_Bars"].mean())
        tgt_hits = int(closed["Exit_Reason"].str.startswith("TARGET").sum())
        sl_hits = int(closed["Exit_Reason"].str.startswith("STOPLOSS").sum())
    else:
        win_rate = profit_factor = avg_ret = avg_win = avg_loss = realized_pnl = avg_hold = 0.0
        tgt_hits = sl_hits = 0

    return {
        "Config": cfg.label(),
        "Target_Mode": cfg.target_mode,
        "Target_Val": cfg.target_val if cfg.target_val is not None else np.nan,
        "SL_Mode": cfg.sl_mode,
        "SL_Val": cfg.sl_val if cfg.sl_val is not None else np.nan,
        "Max_Hold": cfg.max_hold if cfg.max_hold is not None else "None",
        "Total_Signals": total_signals,
        "Executed_Trades": len(trades_df),
        "Closed_Trades": len(closed),
        "Open_Positions": open_cnt,
        "Skipped_No_Cash": skipped_no_cash,
        "Skipped_Already_Held": skipped_already_held,
        "Skipped_Invalid": skipped_invalid,
        "Target_Hits": tgt_hits,
        "SL_Hits": sl_hits,
        "Win_Rate_%": round(win_rate, 2),
        "Profit_Factor": round(profit_factor, 2) if np.isfinite(profit_factor) else np.inf,
        "Avg_Trade_Return_%": round(avg_ret, 2),
        "Avg_Win_%": round(avg_win, 2),
        "Avg_Loss_%": round(avg_loss, 2),
        "Avg_Holding_Bars": round(avg_hold, 1),
        "Max_Concurrent_Pos": max_concurrent,
        "Initial_Capital": round(cfg.initial_capital, 2),
        "Final_Equity": round(final_equity, 2),
        "Realized_PnL": round(realized_pnl, 2),
        "Net_PnL": round(final_equity - cfg.initial_capital, 2),
        "Total_Return_%": round(total_ret_pct, 2),
        "CAGR_%": round(cagr_pct, 2),
        "Max_Drawdown_%": round(max_dd_pct, 2),
        "Span_Years": round(years, 2),
    }


def build_breakdown_tables(trades_df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Builds closed-trade breakdowns by Color_Pattern and Days_To_Breakout."""
    if trades_df.empty:
        return pd.DataFrame(), pd.DataFrame()
    closed = trades_df[trades_df["Status"] == "CLOSED"]
    if closed.empty:
        return pd.DataFrame(), pd.DataFrame()

    def _agg(df: pd.DataFrame, col: str) -> pd.DataFrame:
        grp = (
            df.groupby(col)
            .agg(
                Trades=("PnL", "count"),
                Win_Rate_Pct=("PnL", lambda s: round((s > 0).mean() * 100.0, 2)),
                Avg_Return_Pct=("Return_%", lambda s: round(s.mean(), 2)),
                Total_PnL=("PnL", lambda s: round(s.sum(), 2)),
                Avg_Hold_Bars=("Holding_Bars", lambda s: round(s.mean(), 1)),
            )
            .reset_index()
        )
        return grp

    return _agg(closed, "Color_Pattern"), _agg(closed, "Days_To_Breakout")


def print_single_summary(res: dict, filter_desc: str) -> None:
    s = res["summary"]
    color_bd, win_bd = build_breakdown_tables(res["trades"])

    print("\n" + "=" * 88)
    print(f"INSIDE BAR BACKTEST REPORT [{s['Config']}]")
    print(f"Filters: {filter_desc}")
    print("=" * 88)
    print(f"  Initial Capital      : Rs {s['Initial_Capital']:,.0f}")
    print(f"  Final Equity         : Rs {s['Final_Equity']:,.0f}  ({s['Total_Return_%']:+.2f}% | CAGR: {s['CAGR_%']:+.2f}%)")
    print(f"  Realized PnL (Closed): Rs {s['Realized_PnL']:,.0f} | Max Drawdown: {s['Max_Drawdown_%']:.2f}%")
    print(f"  Signals / Executed   : {s['Total_Signals']:,} / {s['Executed_Trades']:,} "
          f"(Skipped: {s['Skipped_No_Cash']:,} no-cash, {s['Skipped_Already_Held']:,} held, {s['Skipped_Invalid']:,} invalid)")
    print(f"  Closed / Open        : {s['Closed_Trades']:,} / {s['Open_Positions']:,} "
          f"(Target Hits: {s['Target_Hits']:,}, SL Hits: {s['SL_Hits']:,})")
    print(f"  Win Rate             : {s['Win_Rate_%']:.2f}% | Profit Factor: {s['Profit_Factor']:.2f}")
    print(f"  Avg Trade Return     : {s['Avg_Trade_Return_%']:+.2f}% "
          f"(Avg Win: {s['Avg_Win_%']:+.2f}% | Avg Loss: {s['Avg_Loss_%']:+.2f}%)")
    print(f"  Avg Hold / Max Conc. : {s['Avg_Holding_Bars']:.1f} bars / {s['Max_Concurrent_Pos']} positions")

    if not win_bd.empty:
        print("\nClosed Trades by Days_To_Breakout:")
        print(win_bd.to_string(index=False))

    if not color_bd.empty:
        print("\nClosed Trades by Color_Pattern:")
        print(color_bd.to_string(index=False))
    print("=" * 88 + "\n")


def export_single_backtest(res: dict, out_prefix: Path) -> None:
    ensure_directories()
    trades_csv = Path(f"{out_prefix}_trades.csv")
    equity_csv = Path(f"{out_prefix}_equity.csv")
    xlsx_path = Path(f"{out_prefix}.xlsx")

    res["trades"].to_csv(trades_csv, index=False)
    res["equity"].to_csv(equity_csv, index=False)

    summary_df = pd.DataFrame([res["summary"]])
    color_bd, win_bd = build_breakdown_tables(res["trades"])

    try:
        with pd.ExcelWriter(xlsx_path, engine="openpyxl") as writer:
            summary_df.to_excel(writer, sheet_name="Performance_Summary", index=False)
            res["trades"].to_excel(writer, sheet_name="Trades_Log", index=False)
            res["equity"].to_excel(writer, sheet_name="Equity_Curve", index=False)
            if not color_bd.empty:
                color_bd.to_excel(writer, sheet_name="Color_Breakdown", index=False)
            if not win_bd.empty:
                win_bd.to_excel(writer, sheet_name="Window_Breakdown", index=False)
    except PermissionError:
        xlsx_path = Path(f"{out_prefix}_{datetime.now().strftime('%H%M%S')}.xlsx")
        with pd.ExcelWriter(xlsx_path, engine="openpyxl") as writer:
            summary_df.to_excel(writer, sheet_name="Performance_Summary", index=False)
            res["trades"].to_excel(writer, sheet_name="Trades_Log", index=False)
            res["equity"].to_excel(writer, sheet_name="Equity_Curve", index=False)

    print("BACKTEST EXPORT COMPLETE:")
    print(f"  Trades CSV : {trades_csv}")
    print(f"  Equity CSV : {equity_csv}")
    print(f"  Workbook   : {xlsx_path}\n")


def build_sweep_configs(args: argparse.Namespace) -> list[BacktestConfig]:
    """Constructs one or many BacktestConfig objects from CLI target/SL lists."""
    if args.sweep:
        targets = args.targets if len(args.targets) > 1 else [5.0, 10.0, 15.0, 20.0]
        if args.sl_mode == "pct":
            stoplosses = args.stoplosses if len(args.stoplosses) > 1 else [3.0, 5.0, 7.0, 10.0]
        else:
            stoplosses = [None]
    else:
        targets = [None] if args.target_mode == "none" else args.targets
        stoplosses = args.stoplosses if args.sl_mode == "pct" else [None]

    configs = []
    for tgt in targets:
        for sl in stoplosses:
            configs.append(
                BacktestConfig(
                    side=args.side,
                    target_mode=args.target_mode,
                    target_val=tgt,
                    sl_mode=args.sl_mode,
                    sl_val=sl,
                    max_hold=args.max_hold,
                    initial_capital=args.capital,
                    position_size=args.position_size,
                    slippage_bps=args.slippage_bps,
                )
            )
    return configs


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Configurable Nifty 500 Inside Bar Breakout/Breakdown Backtester"
    )
    parser.add_argument(
        "--side",
        type=str,
        default="bullish",
        choices=["bullish", "bearish", "long", "short", "bull", "bear"],
        help="Trade direction: bullish (long above Mother_High) or bearish (short below Mother_Low)",
    )
    parser.add_argument("-t", "--timeframe", type=str, default="daily", choices=["daily", "weekly", "monthly", "1d", "1wk", "1mo", "d", "w", "m"])
    parser.add_argument("-p", "--period", type=str, default=None, help="Lookback period (default: 2y for daily, 10y for weekly)")
    parser.add_argument("--signals-file", type=str, default=None, help="Path to precomputed breakout CSV (auto-detected if present)")
    parser.add_argument("--recompute", action="store_true", help="Recompute breakout signals from market cache instead of reading CSV")
    parser.add_argument("--max-window", type=int, default=3, help="Breakout window in bars (1..N, default: 3)")
    parser.add_argument(
        "--color-filter",
        type=str,
        default="all",
        choices=["all", "G-R-G", "G-R", "G-G-G", "R-R-G", "R-R", "R-G-R", "R-G", "R-R-R", "G-R-R", "green-bo", "red-bo", "opposite-inside"],
        help="Optional candle color filter (default: all)",
    )
    parser.add_argument("--trend-filter", type=str, default="none", choices=["none", "sma50", "sma200"], help="Optional trend filter (Above SMA on bullish, Below SMA on bearish)")
    parser.add_argument("--min-vol-ratio", type=float, default=0.0, help="Min breakout volume / Vol_SMA20 ratio")
    parser.add_argument("--target-mode", type=str, default="pct", choices=["pct", "rr", "none"], help="Target mode: pct (default), rr, or none")
    parser.add_argument("--targets", type=float, nargs="+", default=[10.0], help="One or more target values (%% in pct mode, R-multiple in rr mode)")
    parser.add_argument(
        "--sl-mode",
        type=str,
        default="pct",
        choices=["pct", "mother_low", "inside_low", "mother_high", "inside_high", "mother_extreme", "inside_extreme", "none"],
        help="Stoploss mode (default: pct)",
    )
    parser.add_argument("--stoplosses", type=float, nargs="+", default=[5.0], help="One or more stoploss %% values when --sl-mode pct")
    parser.add_argument("--max-hold", type=int, default=None, help="Optional maximum holding bars before time exit")
    parser.add_argument("--sweep", action="store_true", help="Run default multi-target x multi-SL parameter sweep")
    parser.add_argument("--capital", type=float, default=500_000.0, help="Initial portfolio capital in INR (default: 500000)")
    parser.add_argument("--position-size", type=float, default=25_000.0, help="Allocation per trade in INR (default: 25000)")
    parser.add_argument("--slippage-bps", type=float, default=0.0, help="One-way slippage/cost in bps (default: 0)")
    parser.add_argument("-o", "--output", type=str, default=None, help="Custom output prefix (without extension)")
    return parser


def main() -> None:
    parser = build_arg_parser()
    args = parser.parse_args()
    args.side = normalize_side(args.side)

    interval = TIMEFRAME_MAP[args.timeframe.lower()]
    timeframe_label = TIMEFRAME_LABELS[interval]
    period = args.period or ("2y" if interval == "1d" else "10y")

    metadata_df = get_nifty500_metadata()
    symbols = metadata_df["Symbol"].dropna().astype(str).tolist()
    yf_tickers = [s if s.endswith(".NS") else f"{s}.NS" for s in symbols]

    market_df = fetch_market_data(tickers=yf_tickers, period=period, interval=interval, use_cache=True)
    market_df = trim_sparse_trailing_bars(market_df)

    signal_stem = (
        f"inside_bar_breakouts_{timeframe_label}_{period}_w{args.max_window}"
        if args.side == "bullish"
        else f"inside_bar_breakdowns_{timeframe_label}_{period}_w{args.max_window}"
    )
    default_signals_path = OUTPUT_DIR / f"{signal_stem}.csv"
    signals_path = Path(args.signals_file) if args.signals_file else default_signals_path

    if not args.recompute and signals_path.exists():
        print(f"Loading {args.side} signals from {signals_path}...")
        raw_signals = pd.read_csv(signals_path)
    else:
        print(f"Computing Inside Bar {args.side} signals from market dataset...")
        raw_signals = detect_inside_bar_breakouts(
            market_df=market_df,
            metadata_df=metadata_df,
            max_window=args.max_window,
            side=args.side,
        )

    filtered_signals = filter_breakout_signals(
        signals_df=raw_signals,
        side=args.side,
        max_window=args.max_window,
        color_filter=args.color_filter,
        trend_filter=args.trend_filter,
        min_vol_ratio=args.min_vol_ratio,
    )

    if filtered_signals.empty:
        print("No signals remain after applying filters.")
        return

    filter_desc = (
        f"side={args.side}, window<=1..{args.max_window}, color={args.color_filter}, "
        f"trend={args.trend_filter}, min_vol_ratio={args.min_vol_ratio}"
    )

    side_prefix = "" if args.side == "bullish" else "bearish_"
    trend_suffix = f"_{args.trend_filter}" if args.trend_filter != "none" else ""
    configs = build_sweep_configs(args)
    if len(configs) == 1:
        res = run_backtest(market_df, filtered_signals, configs[0])
        print_single_summary(res, filter_desc)
        out_prefix = (
            Path(args.output)
            if args.output
            else OUTPUT_DIR / f"backtest_{side_prefix}{timeframe_label}_{period}_w{args.max_window}_{args.color_filter}{trend_suffix}_{configs[0].label()}"
        )
        export_single_backtest(res, out_prefix)
        return

    print(f"\nRunning parameter sweep across {len(configs)} configurations ({filter_desc})...\n")
    rows = []
    for cfg in configs:
        res = run_backtest(market_df, filtered_signals, cfg)
        rows.append(res["summary"])

    sweep_df = pd.DataFrame(rows).sort_values(by=["Total_Return_%", "Profit_Factor"], ascending=[False, False]).reset_index(drop=True)
    display_cols = [
        "Config",
        "Closed_Trades",
        "Open_Positions",
        "Win_Rate_%",
        "Profit_Factor",
        "Avg_Trade_Return_%",
        "Avg_Holding_Bars",
        "Final_Equity",
        "Total_Return_%",
        "CAGR_%",
        "Max_Drawdown_%",
    ]
    print("=" * 112)
    print(f"PARAMETER SWEEP RESULTS | Filters: {filter_desc}")
    print("=" * 112)
    print(sweep_df[display_cols].to_string(index=False))
    print("=" * 112 + "\n")

    ensure_directories()
    out_prefix = (
        Path(args.output)
        if args.output
        else OUTPUT_DIR / f"backtest_sweep_{side_prefix}{timeframe_label}_{period}_w{args.max_window}_{args.color_filter}{trend_suffix}_{args.sl_mode}_{args.target_mode}"
    )
    sweep_csv = Path(f"{out_prefix}.csv")
    sweep_xlsx = Path(f"{out_prefix}.xlsx")
    sweep_df.to_csv(sweep_csv, index=False)
    sweep_df.to_excel(sweep_xlsx, index=False, engine="openpyxl")
    print(f"SWEEP EXPORT COMPLETE:\n  CSV   : {sweep_csv}\n  Excel : {sweep_xlsx}\n")


if __name__ == "__main__":
    main()
