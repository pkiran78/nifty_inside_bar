#!/usr/bin/env python3
"""
=============================================================================
Nifty 500 Inside Bar Breakout Detector
=============================================================================
Scans Nifty 500 Inside Bar setups (from `inside_bar_screener.py`) and
identifies breakouts where:
  1. Breakout condition : Close[t+k] > Mother_High  (strict Close > Mother High)
  2. Breakout window    : k in 1..max_window trading bars (default: 1-3 days)
  3. Setup invalidation : Configurable (default: invalidated if Low < Mother_Low
                          before Close > Mother_High occurs)

Tags candle colors (Mother_Color, Inside_Color, Breakout_Color, Color_Pattern)
and trend/volume context so the backtester can evaluate both unfiltered and
pattern-filtered variants.
=============================================================================
"""

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from inside_bar_screener import (  # noqa: E402
    OUTPUT_DIR,
    TIMEFRAME_LABELS,
    TIMEFRAME_MAP,
    export_results,
    fetch_market_data,
    get_nifty500_metadata,
    trim_sparse_trailing_bars,
)


SIDE_MAP = {
    "bullish": "bullish",
    "long": "bullish",
    "bull": "bullish",
    "bearish": "bearish",
    "short": "bearish",
    "bear": "bearish",
}


def normalize_side(side: str) -> str:
    val = SIDE_MAP.get(side.lower())
    if val is None:
        raise ValueError(f"Unsupported side '{side}'. Choose bullish/long or bearish/short.")
    return val


def _candle_color(close_val: float, open_val: float) -> str:
    return "Green" if close_val >= open_val else "Red"


def _color_code(color_label: str) -> str:
    return "G" if color_label == "Green" else "R"


def detect_inside_bar_breakouts(
    market_df: pd.DataFrame,
    metadata_df: pd.DataFrame,
    min_volume: int = 100_000,
    min_price: float = 100.0,
    inclusive: bool = False,
    max_window: int = 3,
    invalidate_on: str = "auto",
    dedupe_breakouts: bool = True,
    side: str = "bullish",
) -> pd.DataFrame:
    """
    Detects Inside Bar breakouts/breakdowns within 1..max_window bars:
      - side='bullish': Close[t+k] > Mother_High (invalidated by Low/Close < Mother_Low)
      - side='bearish': Close[t+k] < Mother_Low  (invalidated by High/Close > Mother_High)
    """
    side = normalize_side(side)
    is_bullish = side == "bullish"
    inv_mode = invalidate_on.lower()
    if inv_mode == "auto":
        inv_mode = "extreme"
    elif inv_mode in ("low", "high"):
        inv_mode = "extreme"

    market_df = trim_sparse_trailing_bars(market_df)
    if market_df.empty:
        return pd.DataFrame()

    open_df = market_df["Open"].copy()
    high_df = market_df["High"].copy()
    low_df = market_df["Low"].copy()
    close_df = market_df["Close"].copy()
    volume_df = market_df["Volume"].copy()

    vol_sma20_df = volume_df.rolling(window=20).mean()
    turnover_cr_df = (close_df * volume_df).rolling(window=20).mean() / 1e7
    mom6m_df = close_df.pct_change(126) * 100.0
    sma50_df = close_df.rolling(window=50).mean()
    sma200_df = close_df.rolling(window=200).mean()
    active_cnt = close_df.notna().sum(axis=1).replace(0, np.nan)
    breadth50_series = ((close_df > sma50_df).sum(axis=1) / active_cnt) * 100.0

    mother_high_df = high_df.shift(1)
    mother_low_df = low_df.shift(1)
    mother_close_df = close_df.shift(1)

    valid_ib = (
        high_df.notna()
        & low_df.notna()
        & close_df.notna()
        & open_df.notna()
        & volume_df.notna()
        & mother_high_df.notna()
        & mother_low_df.notna()
        & mother_close_df.notna()
        & open_df.shift(1).notna()
    )

    if inclusive:
        inside_range = (high_df <= mother_high_df) & (low_df >= mother_low_df)
    else:
        inside_range = (high_df < mother_high_df) & (low_df > mother_low_df)

    pure_inside = valid_ib & inside_range
    is_signal = pure_inside & (volume_df > min_volume) & (close_df > min_price)

    # Consecutive inside bar streak
    pure_arr = pure_inside.fillna(False).to_numpy(dtype=bool)
    streaks = np.zeros_like(pure_arr, dtype=np.int32)
    for r in range(pure_arr.shape[0]):
        if r == 0:
            streaks[r] = pure_arr[r].astype(np.int32)
        else:
            streaks[r] = np.where(pure_arr[r], streaks[r - 1] + 1, 0)

    dates = close_df.index
    tickers = close_df.columns
    n_rows = len(dates)

    o_arr = open_df.to_numpy()
    h_arr = high_df.to_numpy()
    l_arr = low_df.to_numpy()
    c_arr = close_df.to_numpy()
    v_arr = volume_df.to_numpy()
    vsma_arr = vol_sma20_df.to_numpy()
    turnover_arr = turnover_cr_df.to_numpy()
    mom6m_arr = mom6m_df.to_numpy()
    sma50_arr = sma50_df.to_numpy()
    sma200_arr = sma200_df.to_numpy()
    breadth50_arr = breadth50_series.to_numpy()

    symbol_to_name = {}
    symbol_to_ind = {}
    if not metadata_df.empty and "Symbol" in metadata_df.columns:
        symbol_to_name = dict(zip(metadata_df["Symbol"], metadata_df["Company Name"]))
        symbol_to_ind = dict(zip(metadata_df["Symbol"], metadata_df.get("Industry", "")))

    signal_coords = np.argwhere(is_signal.to_numpy())
    records = []

    for r, col in signal_coords:
        if r + 1 >= n_rows:
            continue

        m_open = float(o_arr[r - 1, col])
        m_high = float(h_arr[r - 1, col])
        m_low = float(l_arr[r - 1, col])
        m_close = float(c_arr[r - 1, col])

        i_open = float(o_arr[r, col])
        i_high = float(h_arr[r, col])
        i_low = float(l_arr[r, col])
        i_close = float(c_arr[r, col])
        i_vol = float(v_arr[r, col])

        # Scan k = 1..max_window forward for Close breakout/breakdown
        bo_row = None
        for k in range(1, max_window + 1):
            idx = r + k
            if idx >= n_rows:
                break
            kc = c_arr[idx, col]
            kl = l_arr[idx, col]
            kh = h_arr[idx, col]
            ko = o_arr[idx, col]
            if np.isnan(kc) or np.isnan(kl) or np.isnan(kh) or np.isnan(ko):
                continue

            if is_bullish:
                if inv_mode == "extreme" and kl < m_low:
                    break
                if inv_mode == "close" and kc < m_low:
                    break
                if kc > m_high:
                    bo_row = idx
                    break
            else:
                if inv_mode == "extreme" and kh > m_high:
                    break
                if inv_mode == "close" and kc > m_high:
                    break
                if kc < m_low:
                    bo_row = idx
                    break

        if bo_row is None:
            continue

        b_open = float(o_arr[bo_row, col])
        b_high = float(h_arr[bo_row, col])
        b_low = float(l_arr[bo_row, col])
        b_close = float(c_arr[bo_row, col])
        b_vol = float(v_arr[bo_row, col]) if not np.isnan(v_arr[bo_row, col]) else 0.0

        m_color = _candle_color(m_close, m_open)
        i_color = _candle_color(i_close, i_open)
        b_color = _candle_color(b_close, b_open)
        color_pattern = f"{_color_code(m_color)}-{_color_code(i_color)}-{_color_code(b_color)}"

        vol_sma20_val = vsma_arr[bo_row, col]
        vol_ratio = (b_vol / vol_sma20_val) if (not np.isnan(vol_sma20_val) and vol_sma20_val > 0) else np.nan
        turnover_cr_val = turnover_arr[bo_row, col]
        mom6m_val = mom6m_arr[bo_row, col]
        sma50_val = sma50_arr[bo_row, col]
        sma200_val = sma200_arr[bo_row, col]
        breadth50_val = breadth50_arr[bo_row]

        ticker = str(tickers[col])
        symbol = ticker[:-3] if ticker.endswith(".NS") else ticker

        mother_range = m_high - m_low
        comp_ratio = ((i_high - i_low) / mother_range) if mother_range > 0 else np.nan

        direction_sign = 1.0 if is_bullish else -1.0

        def _fwd_ret(offset: int) -> float:
            target_idx = bo_row + offset
            if target_idx >= n_rows:
                return np.nan
            fc = c_arr[target_idx, col]
            if np.isnan(fc):
                return np.nan
            return direction_sign * ((fc - b_close) / b_close) * 100.0

        bo_pct = ((b_close - m_high) / m_high) * 100.0 if is_bullish else ((m_low - b_close) / m_low) * 100.0
        mother_risk_pct = ((b_close - m_low) / b_close) * 100.0 if is_bullish else ((m_high - b_close) / b_close) * 100.0

        records.append(
            {
                "Breakout_Date": pd.Timestamp(dates[bo_row]).strftime("%Y-%m-%d"),
                "Direction": side,
                "Symbol": symbol,
                "Company_Name": symbol_to_name.get(symbol, symbol),
                "Industry": symbol_to_ind.get(symbol, "N/A"),
                "Setup_Date": pd.Timestamp(dates[r]).strftime("%Y-%m-%d"),
                "Mother_Date": pd.Timestamp(dates[r - 1]).strftime("%Y-%m-%d"),
                "Days_To_Breakout": int(bo_row - r),
                "Mother_Open": round(m_open, 2),
                "Mother_High": round(m_high, 2),
                "Mother_Low": round(m_low, 2),
                "Mother_Close": round(m_close, 2),
                "Mother_Color": m_color,
                "Mother_Range_%": round((mother_range / m_close) * 100.0, 2) if m_close > 0 else np.nan,
                "Inside_Open": round(i_open, 2),
                "Inside_High": round(i_high, 2),
                "Inside_Low": round(i_low, 2),
                "Inside_Close": round(i_close, 2),
                "Inside_Volume": int(round(i_vol)),
                "Inside_Color": i_color,
                "Inside_Range_%": round(((i_high - i_low) / i_close) * 100.0, 2) if i_close > 0 else np.nan,
                "Compression_Ratio": round(comp_ratio, 2) if not np.isnan(comp_ratio) else np.nan,
                "Consecutive_Inside_Bars": int(streaks[r, col]),
                "Breakout_Open": round(b_open, 2),
                "Breakout_High": round(b_high, 2),
                "Breakout_Low": round(b_low, 2),
                "Breakout_Close": round(b_close, 2),
                "Breakout_Volume": int(round(b_vol)),
                "Breakout_Color": b_color,
                "Color_Pattern": color_pattern,
                "Breakout_Pct": round(bo_pct, 2),
                "Mother_Risk_Pct": round(mother_risk_pct, 2),
                "Vol_SMA20": int(round(vol_sma20_val)) if not np.isnan(vol_sma20_val) else 0,
                "Vol_Ratio": round(float(vol_ratio), 2) if not np.isnan(vol_ratio) else np.nan,
                "Avg_Turnover_Cr": round(float(turnover_cr_val), 2) if not np.isnan(turnover_cr_val) else np.nan,
                "Mom_6M_%": round(float(mom6m_val), 2) if not np.isnan(mom6m_val) else np.nan,
                "SMA_50": round(float(sma50_val), 2) if not np.isnan(sma50_val) else np.nan,
                "SMA_200": round(float(sma200_val), 2) if not np.isnan(sma200_val) else np.nan,
                "Above_SMA50": bool(not np.isnan(sma50_val) and b_close > sma50_val),
                "Above_SMA200": bool(not np.isnan(sma200_val) and b_close > sma200_val),
                "Below_SMA50": bool(not np.isnan(sma50_val) and b_close < sma50_val),
                "Below_SMA200": bool(not np.isnan(sma200_val) and b_close < sma200_val),
                "Market_Breadth_50_%": round(float(breadth50_val), 2) if not np.isnan(breadth50_val) else np.nan,
                "Market_Regime_OK": bool(not np.isnan(breadth50_val) and breadth50_val > 40.0),
                "Next_1d_Return_%": round(_fwd_ret(1), 2) if not np.isnan(_fwd_ret(1)) else np.nan,
                "Next_5d_Return_%": round(_fwd_ret(5), 2) if not np.isnan(_fwd_ret(5)) else np.nan,
                "Next_10d_Return_%": round(_fwd_ret(10), 2) if not np.isnan(_fwd_ret(10)) else np.nan,
                "Next_20d_Return_%": round(_fwd_ret(20), 2) if not np.isnan(_fwd_ret(20)) else np.nan,
            }
        )

    if not records:
        return pd.DataFrame()

    out_df = pd.DataFrame(records)
    out_df.sort_values(
        by=["Breakout_Date", "Symbol", "Setup_Date"],
        ascending=[True, True, True],
        inplace=True,
    )

    if dedupe_breakouts:
        # When consecutive inside bars (e.g. t and t+1) both break out on the same candle,
        # keep the most recent inside-bar setup for that (Breakout_Date, Symbol).
        out_df = out_df.drop_duplicates(subset=["Breakout_Date", "Symbol"], keep="last").copy()

    out_df.sort_values(
        by=["Breakout_Date", "Mom_6M_%", "Symbol"],
        ascending=[True, False, True],
        na_position="last",
        inplace=True,
    )
    out_df.reset_index(drop=True, inplace=True)
    out_df.insert(0, "Rank", out_df.groupby("Breakout_Date").cumcount() + 1)
    return out_df


def display_breakout_summary(
    breakouts_df: pd.DataFrame,
    timeframe_label: str,
    max_window: int,
    latest_market_date: str,
    side: str = "bullish",
) -> None:
    """Prints breakout/breakdown counts, window distribution, color pattern stats, and latest hits."""
    total = len(breakouts_df)
    unique_stocks = breakouts_df["Symbol"].nunique()
    rule_label = "Close > Mother High" if side == "bullish" else "Close < Mother Low (SHORT)"

    print("\n" + "=" * 88)
    print(f"INSIDE BAR {'BREAKOUT' if side == 'bullish' else 'BREAKDOWN'} SUMMARY ({rule_label})")
    print(
        f"Timeframe: {timeframe_label.upper()} | Max Window: {max_window} bars | "
        f"Latest Bar: {latest_market_date}"
    )
    print("=" * 88)
    print(f"  Total Breakouts Found  : {total:,}")
    print(f"  Unique Stocks          : {unique_stocks:,}")

    if total == 0:
        print("=" * 88 + "\n")
        return

    print("\nBreakouts by Days_To_Breakout:")
    for days, grp in breakouts_df.groupby("Days_To_Breakout"):
        f5 = grp["Next_5d_Return_%"].dropna()
        f10 = grp["Next_10d_Return_%"].dropna()
        print(
            f"  Day {days}: {len(grp):>5,} ({len(grp)/total*100:5.1f}%) | "
            f"5d Win: {(f5 > 0).mean()*100:5.1f}% (Avg {f5.mean():+.2f}%) | "
            f"10d Win: {(f10 > 0).mean()*100:5.1f}% (Avg {f10.mean():+.2f}%)"
        )

    print("\nBreakouts by Color Pattern (Mother-Inside-Breakout):")
    for pat, grp in breakouts_df.groupby("Color_Pattern"):
        f5 = grp["Next_5d_Return_%"].dropna()
        f10 = grp["Next_10d_Return_%"].dropna()
        f20 = grp["Next_20d_Return_%"].dropna()
        print(
            f"  {pat:<7}: {len(grp):>5,} ({len(grp)/total*100:5.1f}%) | "
            f"5d Avg: {f5.mean():+.2f}% | 10d Avg: {f10.mean():+.2f}% | 20d Avg: {f20.mean():+.2f}%"
        )

    latest = breakouts_df[breakouts_df["Breakout_Date"] == latest_market_date].sort_values(by="Rank")
    print(f"\nLatest Breakouts on {latest_market_date} ({len(latest)} stocks):")
    if latest.empty:
        print("  None on the latest trading bar.")
    else:
        cols = [
            "Rank",
            "Breakout_Date",
            "Symbol",
            "Setup_Date",
            "Days_To_Breakout",
            "Color_Pattern",
            "Mother_High",
            "Mother_Low",
            "Breakout_Close",
            "Mom_6M_%",
            "Breakout_Pct",
            "Vol_Ratio",
        ]
        print(latest[cols].head(20).to_string(index=False))
        if len(latest) > 20:
            print(f"  ... and {len(latest) - 20} more stocks.")

    print("=" * 88 + "\n")


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Nifty 500 Inside Bar Breakout Detector (Close > Mother High within 1-N bars)"
    )
    parser.add_argument(
        "-t",
        "--timeframe",
        type=str,
        default="daily",
        choices=["daily", "weekly", "monthly", "1d", "1wk", "1mo", "d", "w", "m"],
        help="Candle timeframe: daily (default), weekly, or monthly",
    )
    parser.add_argument(
        "-p",
        "--period",
        type=str,
        default=None,
        help="Historical lookback period (default: 2y for daily, 10y for weekly/monthly)",
    )
    parser.add_argument(
        "--max-window",
        type=int,
        default=3,
        help="Breakout window in bars after inside bar (default: 3)",
    )
    parser.add_argument(
        "--side",
        type=str,
        default="bullish",
        choices=["bullish", "bearish", "long", "short", "bull", "bear"],
        help="Trade direction: bullish (Close > Mother_High) or bearish (Close < Mother_Low)",
    )
    parser.add_argument(
        "--invalidate-on",
        type=str,
        default="auto",
        choices=["auto", "extreme", "low", "high", "close", "none"],
        help="Invalidate setup if opposite extreme is breached before breakout/breakdown (default: auto)",
    )
    parser.add_argument(
        "--min-volume",
        type=int,
        default=100_000,
        help="Minimum inside bar volume (default: 100000)",
    )
    parser.add_argument(
        "--min-price",
        type=float,
        default=100.0,
        help="Minimum inside bar close in INR (default: 100)",
    )
    parser.add_argument(
        "--inclusive",
        action="store_true",
        help="Use <= / >= for inside bar range check",
    )
    parser.add_argument(
        "--keep-overlapping",
        action="store_true",
        help="Keep duplicate rows when consecutive inside bars break out on the same candle",
    )
    parser.add_argument(
        "--latest-only",
        action="store_true",
        help="Export only breakouts on the latest completed trading bar",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Limit number of Nifty 500 tickers to scan",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=str,
        default=None,
        help="Custom output file prefix (without extension)",
    )
    parser.add_argument(
        "--no-cache",
        action="store_true",
        help="Bypass local parquet cache and re-download data",
    )
    return parser


def main() -> None:
    parser = build_arg_parser()
    args = parser.parse_args()

    side = normalize_side(args.side)
    interval = TIMEFRAME_MAP[args.timeframe.lower()]
    timeframe_label = TIMEFRAME_LABELS[interval]
    period = args.period or ("2y" if interval == "1d" else "10y")

    rule_str = "Close[t+k] > Mother_High" if side == "bullish" else "Close[t+k] < Mother_Low"
    inv_str = "Low < Mother_Low" if side == "bullish" else "High > Mother_High"
    if args.invalidate_on == "close":
        inv_str = "Close < Mother_Low" if side == "bullish" else "Close > Mother_High"
    elif args.invalidate_on == "none":
        inv_str = "none"

    print("\n" + "=" * 88)
    print(f"INITIALIZING NIFTY 500 INSIDE BAR {'BREAKOUT' if side == 'bullish' else 'BREAKDOWN'} DETECTOR")
    print("=" * 88)
    print(f"  Universe        : Nifty 500 | Side: {side.upper()}")
    print(f"  Timeframe       : {timeframe_label} ({interval}), Period: {period}")
    print(f"  Signal Rule     : {rule_str}  (k = 1..{args.max_window})")
    print(f"  Invalidation    : {inv_str}")
    print(f"  Inside Filters  : Volume > {args.min_volume:,}, Close > {args.min_price:.2f}")
    print("=" * 88 + "\n")

    metadata_df = get_nifty500_metadata()
    symbols = metadata_df["Symbol"].dropna().astype(str).tolist()
    if args.limit:
        symbols = symbols[: args.limit]
    yf_tickers = [s if s.endswith(".NS") else f"{s}.NS" for s in symbols]

    market_df = fetch_market_data(
        tickers=yf_tickers,
        period=period,
        interval=interval,
        use_cache=not args.no_cache,
    )
    trimmed_df = trim_sparse_trailing_bars(market_df)
    if trimmed_df.empty:
        print("Market dataset is empty.")
        return
    latest_market_date = pd.Timestamp(trimmed_df.index[-1]).strftime("%Y-%m-%d")

    breakouts_df = detect_inside_bar_breakouts(
        market_df=trimmed_df,
        metadata_df=metadata_df,
        min_volume=args.min_volume,
        min_price=args.min_price,
        inclusive=args.inclusive,
        max_window=args.max_window,
        invalidate_on=args.invalidate_on,
        dedupe_breakouts=not args.keep_overlapping,
        side=side,
    )

    if breakouts_df.empty:
        print("No Inside Bar setups found.")
        return

    display_breakout_summary(breakouts_df, timeframe_label, args.max_window, latest_market_date, side=side)

    export_df = breakouts_df
    default_stem = (
        f"inside_bar_breakouts_{timeframe_label}_{period}_w{args.max_window}"
        if side == "bullish"
        else f"inside_bar_breakdowns_{timeframe_label}_{period}_w{args.max_window}"
    )
    out_prefix = Path(args.output) if args.output else OUTPUT_DIR / default_stem

    if args.latest_only:
        export_df = breakouts_df[breakouts_df["Breakout_Date"] == latest_market_date].copy()
        out_prefix = Path(f"{out_prefix}_latest")
        if export_df.empty:
            print(f"No breakouts on latest bar ({latest_market_date}); skipping export.")
            return

    export_results(export_df, out_prefix)


if __name__ == "__main__":
    main()
