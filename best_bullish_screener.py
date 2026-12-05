#!/usr/bin/env python3
"""
=============================================================================
Nifty 500 Final Bullish Inside Bar Screener
=============================================================================
Implements the exact 7-rule Nifty 500 strategy verified over 10 years
(27.60% CAGR, 47.7% Win Rate, 1.79 Profit Factor, 1.57 Sharpe, -24.24% Max DD):

  1. Universe & Liquidity : Nifty 500, 20-day avg turnover > Rs 5 Cr, Close > Rs 100
  2. Inside Bar Setup     : High[t] < Mother_High, Low[t] > Mother_Low, Vol[t] > 100,000
  3. Breakout Entry       : Close > Mother_High within 1..3 trading days
                            (cancelled if Low < Mother_Low occurs first)
  4. Trend Filter         : Breakout_Close > 50-day SMA (Above_SMA50)
  5. Ranking Priority     : Highest 6-Month Return (Mom_6M_%, 126-day return)
  6. Position Sizing      : 10% of current portfolio equity per trade (max 10 slots)
  7. Exit Rules (2:1 R:R) : Target = +20%, Stoploss = -10%

Outputs two actionable lists on the latest completed trading bar:
  - Buy_Signals_Now   : Stocks confirming Close > Mother_High today
  - Watchlist_Pending : Active Inside Bars (>50-SMA & >Rs 5 Cr turnover)
                        awaiting Close > Mother_High in the next 1..3 days
=============================================================================
"""

import argparse
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from inside_bar_breakout import detect_inside_bar_breakouts  # noqa: E402
from inside_bar_screener import (  # noqa: E402
    OUTPUT_DIR,
    TIMEFRAME_LABELS,
    TIMEFRAME_MAP,
    ensure_directories,
    fetch_market_data,
    get_nifty500_metadata,
    trim_sparse_trailing_bars,
)


def compute_market_breadth(market_df: pd.DataFrame) -> tuple[float, int, int]:
    """Computes % of active Nifty 500 stocks closing above their 50-day SMA on the latest bar."""
    close_df = market_df["Close"]
    sma50_df = close_df.rolling(window=50).mean()
    last_close = close_df.iloc[-1]
    last_sma50 = sma50_df.iloc[-1]
    valid = last_close.notna() & last_sma50.notna()
    total_cnt = int(valid.sum())
    if total_cnt == 0:
        return 0.0, 0, 0
    above_cnt = int((last_close[valid] > last_sma50[valid]).sum())
    return round((above_cnt / total_cnt) * 100.0, 2), above_cnt, total_cnt


def build_buy_signals_table(
    breakouts_df: pd.DataFrame,
    capital: float = 500_000.0,
    max_slots: int = 10,
    target_pct: float = 20.0,
    sl_pct: float = 10.0,
    min_turnover_cr: float = 5.0,
    min_breadth: float = 40.0,
) -> pd.DataFrame:
    """Filters breakouts to Above-SMA50, liquidity & market breadth, ranks by Mom_6M_%, and adds trade plan."""
    tgt_col = f"Target_{target_pct:g}pct"
    sl_col = f"SL_{sl_pct:g}pct"

    ordered_cols = [
        "Rank",
        "Breakout_Date",
        "Symbol",
        "Company_Name",
        "Industry",
        "Setup_Date",
        "Mother_Date",
        "Days_To_Breakout",
        "Color_Pattern",
        "Entry_Price",
        tgt_col,
        sl_col,
        "Mom_6M_%",
        "Avg_Turnover_Cr",
        "Mother_High",
        "Mother_Low",
        "SMA_50",
        "Dist_Above_SMA50_%",
        "Breakout_Pct",
        "Vol_Ratio",
        "Slot_Allocation",
        "Qty_Per_Slot",
    ]

    mask = (
        (breakouts_df["Above_SMA50"] == True)
        & (breakouts_df["Avg_Turnover_Cr"].fillna(0.0) > min_turnover_cr)
        & (breakouts_df["Mom_6M_%"].notna())
    )
    if min_breadth > 0 and "Market_Breadth_50_%" in breakouts_df.columns:
        mask = mask & (breakouts_df["Market_Breadth_50_%"].fillna(0.0) > min_breadth)
    df = breakouts_df[mask].copy()
    if df.empty:
        return pd.DataFrame(columns=ordered_cols)

    slot_capital = capital / max_slots
    entry = df["Breakout_Close"].astype(float)

    df["Entry_Price"] = entry.round(2)
    df[tgt_col] = (entry * (1.0 + target_pct / 100.0)).round(2)
    df[sl_col] = (entry * (1.0 - sl_pct / 100.0)).round(2)
    df["Dist_Above_SMA50_%"] = (((entry - df["SMA_50"]) / df["SMA_50"]) * 100.0).round(2)
    df["Slot_Allocation"] = round(slot_capital, 2)
    df["Qty_Per_Slot"] = (slot_capital // entry).astype(int)

    cols = [c for c in ordered_cols if c != "Rank"]
    df = df[[c for c in cols if c in df.columns]].copy()
    df.sort_values(
        by=["Breakout_Date", "Mom_6M_%", "Symbol"],
        ascending=[False, False, True],
        inplace=True,
    )
    df.reset_index(drop=True, inplace=True)
    df["Rank"] = df.groupby("Breakout_Date").cumcount() + 1
    ordered = ["Rank"] + [c for c in df.columns if c != "Rank"]
    return df[ordered]


def find_pending_watchlist(
    market_df: pd.DataFrame,
    metadata_df: pd.DataFrame,
    min_volume: int = 100_000,
    min_price: float = 100.0,
    min_turnover_cr: float = 5.0,
    max_window: int = 3,
    inclusive: bool = False,
) -> pd.DataFrame:
    """
    Finds active Inside Bar setups from the latest `max_window` bars that:
      - Have not yet closed above Mother_High
      - Have not yet broken below Mother_Low (not invalidated)
      - Close above 50-SMA and pass > min_turnover_cr average daily turnover today
    """
    if market_df.empty or len(market_df) < 127:
        return pd.DataFrame()

    open_df = market_df["Open"]
    high_df = market_df["High"]
    low_df = market_df["Low"]
    close_df = market_df["Close"]
    volume_df = market_df["Volume"]

    sma50_df = close_df.rolling(window=50).mean()
    vol_sma20_df = volume_df.rolling(window=20).mean()
    turnover_cr_df = (close_df * volume_df).rolling(window=20).mean() / 1e7
    mom6m_df = close_df.pct_change(126) * 100.0

    dates = close_df.index
    tickers = close_df.columns
    last_row = len(dates) - 1

    symbol_to_name = {}
    symbol_to_ind = {}
    if not metadata_df.empty and "Symbol" in metadata_df.columns:
        symbol_to_name = dict(zip(metadata_df["Symbol"], metadata_df["Company Name"]))
        symbol_to_ind = dict(zip(metadata_df["Symbol"], metadata_df.get("Industry", "")))

    o_arr = open_df.to_numpy()
    h_arr = high_df.to_numpy()
    l_arr = low_df.to_numpy()
    c_arr = close_df.to_numpy()
    v_arr = volume_df.to_numpy()
    sma50_arr = sma50_df.to_numpy()
    vsma_arr = vol_sma20_df.to_numpy()
    turn_arr = turnover_cr_df.to_numpy()
    mom6m_arr = mom6m_df.to_numpy()

    rows = []
    earliest_r = max(1, last_row - (max_window - 1))

    for col in range(len(tickers)):
        last_c = c_arr[last_row, col]
        last_sma50 = sma50_arr[last_row, col]
        last_turn = turn_arr[last_row, col]
        last_mom6m = mom6m_arr[last_row, col]
        if (
            np.isnan(last_c)
            or np.isnan(last_sma50)
            or np.isnan(last_turn)
            or np.isnan(last_mom6m)
            or last_c <= last_sma50
            or last_turn <= min_turnover_cr
        ):
            continue

        for r in range(last_row, earliest_r - 1, -1):
            mh, ml = h_arr[r - 1, col], l_arr[r - 1, col]
            ih, il, ic, iv = h_arr[r, col], l_arr[r, col], c_arr[r, col], v_arr[r, col]
            if any(np.isnan(x) for x in (mh, ml, ih, il, ic, iv)):
                continue

            is_inside = (ih <= mh and il >= ml) if inclusive else (ih < mh and il > ml)
            if not is_inside or iv <= min_volume or ic <= min_price:
                continue

            still_active = True
            for k in range(r + 1, last_row + 1):
                kc, kl = c_arr[k, col], l_arr[k, col]
                if np.isnan(kc) or np.isnan(kl):
                    continue
                if kl < ml or kc > mh:
                    still_active = False
                    break

            if not still_active:
                continue

            age = last_row - r
            days_left = max_window - age
            mother_range = mh - ml
            comp_ratio = ((ih - il) / mother_range) if mother_range > 0 else np.nan
            vsma = vsma_arr[last_row, col]
            last_v = v_arr[last_row, col]
            vol_ratio = (last_v / vsma) if (not np.isnan(vsma) and vsma > 0 and not np.isnan(last_v)) else np.nan

            ticker = str(tickers[col])
            symbol = ticker[:-3] if ticker.endswith(".NS") else ticker
            pct_to_trigger = ((mh - last_c) / last_c) * 100.0

            m_color = "G" if c_arr[r - 1, col] >= o_arr[r - 1, col] else "R"
            i_color = "G" if ic >= o_arr[r, col] else "R"

            rows.append(
                {
                    "Setup_Date": pd.Timestamp(dates[r]).strftime("%Y-%m-%d"),
                    "Mother_Date": pd.Timestamp(dates[r - 1]).strftime("%Y-%m-%d"),
                    "Symbol": symbol,
                    "Company_Name": symbol_to_name.get(symbol, symbol),
                    "Industry": symbol_to_ind.get(symbol, "N/A"),
                    "Setup_Colors": f"{m_color}-{i_color}",
                    "Age_Bars": int(age),
                    "Days_Left_To_Breakout": int(days_left),
                    "Last_Close": round(float(last_c), 2),
                    "Trigger_Above": round(float(mh), 2),
                    "Pct_To_Trigger_%": round(float(pct_to_trigger), 2),
                    "Invalidation_Below": round(float(ml), 2),
                    "Mom_6M_%": round(float(last_mom6m), 2),
                    "Avg_Turnover_Cr": round(float(last_turn), 2),
                    "SMA_50": round(float(last_sma50), 2),
                    "Dist_Above_SMA50_%": round(float(((last_c - last_sma50) / last_sma50) * 100.0), 2),
                    "Compression_Ratio": round(float(comp_ratio), 2) if not np.isnan(comp_ratio) else np.nan,
                    "Inside_Volume": int(round(float(iv))),
                    "Vol_Ratio": round(float(vol_ratio), 2) if not np.isnan(vol_ratio) else np.nan,
                }
            )
            break

    if not rows:
        return pd.DataFrame(
            columns=[
                "Rank",
                "Setup_Date",
                "Mother_Date",
                "Symbol",
                "Company_Name",
                "Industry",
                "Setup_Colors",
                "Age_Bars",
                "Days_Left_To_Breakout",
                "Last_Close",
                "Trigger_Above",
                "Pct_To_Trigger_%",
                "Invalidation_Below",
                "Mom_6M_%",
                "Avg_Turnover_Cr",
                "SMA_50",
                "Dist_Above_SMA50_%",
                "Compression_Ratio",
                "Inside_Volume",
                "Vol_Ratio",
            ]
        )

    wl_df = pd.DataFrame(rows)
    wl_df.sort_values(by=["Mom_6M_%", "Pct_To_Trigger_%", "Symbol"], ascending=[False, True, True], inplace=True)
    wl_df.reset_index(drop=True, inplace=True)
    wl_df.insert(0, "Rank", np.arange(1, len(wl_df) + 1))
    return wl_df


def build_criteria_df(
    args: argparse.Namespace,
    breadth_pct: float,
    above_cnt: int,
    total_cnt: int,
) -> pd.DataFrame:
    slot_pct = 100.0 / args.max_slots
    regime_ok = breadth_pct > args.min_breadth
    regime_label = (
        f"BULLISH ({breadth_pct:.2f}% = {above_cnt}/{total_cnt} > {args.min_breadth:g}% -> Entries Allowed)"
        if regime_ok
        else f"BEARISH / RISK-OFF ({breadth_pct:.2f}% = {above_cnt}/{total_cnt} <= {args.min_breadth:g}% -> Hold Cash)"
    )
    rows = [
        ("Market Regime Today", regime_label),
        ("Market Breadth Filter", f"% of Nifty 500 stocks above 50-SMA > {args.min_breadth:g}%"),
        ("Universe & Liquidity", f"Nifty 500 | 20d Avg Turnover > Rs {args.min_turnover_cr:g} Cr | Close > Rs {args.min_price:.0f}"),
        ("Timeframe", f"{args.timeframe} ({args.period} lookback)"),
        ("Inside Bar Setup", f"High[t] < Mother_High, Low[t] > Mother_Low, Volume[t] > {args.min_volume:,}"),
        ("Breakout Entry", f"Close[t+k] > Mother_High within k = 1..{args.max_window} bars (cancelled if Low < Mother_Low first)"),
        ("Trend Filter", "Breakout_Close > 50-day SMA"),
        ("Selection Ranking", "Highest 6-Month Return (Mom_6M_%, 126 trading days) first"),
        ("Position Sizing", f"Max {args.max_slots} slots, {slot_pct:g}% of portfolio equity per trade (Rs {args.capital / args.max_slots:,.0f} at Rs {args.capital:,.0f})"),
        ("Exit Rules (2:1 R:R)", f"Target = +{args.target_pct:g}% | Stoploss = -{args.sl_pct:g}%"),
    ]
    return pd.DataFrame(rows, columns=["Rule", "Specification"])


def display_screener_output(
    latest_date: str,
    buy_now_df: pd.DataFrame,
    watchlist_df: pd.DataFrame,
    target_pct: float,
    sl_pct: float,
    min_turnover_cr: float,
    breadth_pct: float,
    above_cnt: int,
    total_cnt: int,
    min_breadth: float,
) -> None:
    tgt_col = f"Target_{target_pct:g}pct"
    sl_col = f"SL_{sl_pct:g}pct"
    regime_ok = breadth_pct > min_breadth
    regime_str = (
        f"BULLISH ({breadth_pct:.2f}% [{above_cnt}/{total_cnt} > 50-SMA] > {min_breadth:g}% -> NEW ENTRIES ALLOWED)"
        if regime_ok
        else f"BEARISH / RISK-OFF ({breadth_pct:.2f}% [{above_cnt}/{total_cnt} > 50-SMA] <= {min_breadth:g}% -> HOLD CASH, NO NEW BUYS)"
    )

    print("\n" + "=" * 102)
    print(f"NIFTY 500 MOMENTUM-RANKED INSIDE BAR SCREENER | Latest Bar: {latest_date}")
    print(f"Market Regime: {regime_str}")
    print(
        f"Rules: Breadth>{min_breadth:g}% + IB (Vol>100k, Close>100) + Turnover>{min_turnover_cr:g}Cr + "
        f"Close>Mother_High (1-3d) + >50-SMA"
    )
    print("=" * 102)

    print(f"\n[1] BUY SIGNALS TODAY ({latest_date}) — {len(buy_now_df)} stocks (Ranked by 6M Momentum):")
    if not regime_ok:
        print(f"  0 buys allowed: Market Breadth ({breadth_pct:.2f}%) is <= {min_breadth:g}% (Risk-Off / Cash).")
    elif buy_now_df.empty:
        print("  None confirmed today.")
    else:
        show_cols = [
            "Rank",
            "Symbol",
            "Setup_Date",
            "Days_To_Breakout",
            "Entry_Price",
            tgt_col,
            sl_col,
            "Mom_6M_%",
            "Avg_Turnover_Cr",
            "Dist_Above_SMA50_%",
            "Qty_Per_Slot",
        ]
        print(buy_now_df[show_cols].head(30).to_string(index=False))
        if len(buy_now_df) > 30:
            print(f"  ... and {len(buy_now_df) - 30} more stocks.")

    print(f"\n[2] WATCHLIST PENDING BREAKOUT (>50-SMA & >{min_turnover_cr:g}Cr Turnover) — {len(watchlist_df)} stocks (Ranked by 6M Momentum):")
    if watchlist_df.empty:
        print("  None pending.")
    else:
        wl_cols = [
            "Rank",
            "Symbol",
            "Setup_Date",
            "Days_Left_To_Breakout",
            "Last_Close",
            "Trigger_Above",
            "Pct_To_Trigger_%",
            "Invalidation_Below",
            "Mom_6M_%",
            "Avg_Turnover_Cr",
            "Compression_Ratio",
        ]
        print(watchlist_df[wl_cols].head(30).to_string(index=False))
        if len(watchlist_df) > 30:
            print(f"  ... and {len(watchlist_df) - 30} more stocks.")

    print("\n" + "=" * 102 + "\n")


def export_screener_workbook(
    out_prefix: Path,
    buy_now_df: pd.DataFrame,
    watchlist_df: pd.DataFrame,
    criteria_df: pd.DataFrame,
    history_df: pd.DataFrame,
    include_history: bool,
) -> None:
    ensure_directories()
    buy_csv = Path(f"{out_prefix}_buy_now.csv")
    wl_csv = Path(f"{out_prefix}_watchlist.csv")
    xlsx_path = Path(f"{out_prefix}.xlsx")

    buy_now_df.to_csv(buy_csv, index=False)
    watchlist_df.to_csv(wl_csv, index=False)
    if include_history and not history_df.empty:
        history_df.to_csv(Path(f"{out_prefix}_history.csv"), index=False)

    def _write_xlsx(path: Path) -> None:
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            buy_now_df.to_excel(writer, sheet_name="Buy_Signals_Now", index=False)
            watchlist_df.to_excel(writer, sheet_name="Watchlist_Pending", index=False)
            criteria_df.to_excel(writer, sheet_name="Strategy_Rules", index=False)
            if include_history and not history_df.empty:
                history_df.to_excel(writer, sheet_name="Historical_Buy_Signals", index=False)

    try:
        _write_xlsx(xlsx_path)
    except PermissionError:
        xlsx_path = Path(f"{out_prefix}_{datetime.now().strftime('%H%M%S')}.xlsx")
        _write_xlsx(xlsx_path)

    print("EXPORT COMPLETE:")
    print(f"  Buy Now CSV   : {buy_csv} ({len(buy_now_df)} records)")
    print(f"  Watchlist CSV : {wl_csv} ({len(watchlist_df)} records)")
    if include_history and not history_df.empty:
        print(f"  History CSV   : {out_prefix}_history.csv ({len(history_df):,} records)")
    print(f"  Workbook      : {xlsx_path}\n")


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Nifty 500 Momentum-Ranked Bullish Inside Bar Screener (+20%/-10%, >50-SMA, >5Cr Turnover)"
    )
    parser.add_argument("-t", "--timeframe", type=str, default="daily", choices=["daily", "weekly", "monthly", "1d", "1wk", "1mo", "d", "w", "m"])
    parser.add_argument("-p", "--period", type=str, default=None, help="Lookback period (default: 2y for daily, 10y for weekly)")
    parser.add_argument("--max-window", type=int, default=3, help="Breakout window in bars (default: 3)")
    parser.add_argument("--min-volume", type=int, default=100_000, help="Minimum inside bar volume (default: 100000)")
    parser.add_argument("--min-price", type=float, default=100.0, help="Minimum inside bar close in INR (default: 100)")
    parser.add_argument("--min-turnover-cr", type=float, default=5.0, help="Minimum 20-day avg daily turnover in INR Crores (default: 5.0)")
    parser.add_argument("--min-breadth", type=float, default=40.0, help="Minimum %% of Nifty 500 stocks above 50-SMA for Market Regime OK (default: 40.0)")
    parser.add_argument("--target-pct", type=float, default=20.0, help="Target profit %% above entry (default: 20.0)")
    parser.add_argument("--sl-pct", type=float, default=10.0, help="Stoploss %% below entry (default: 10.0)")
    parser.add_argument("--capital", type=float, default=500_000.0, help="Current portfolio equity in INR for 10%% slot sizing (default: 500000)")
    parser.add_argument("--max-slots", type=int, default=10, help="Max concurrent slots (default: 10 -> 10%% per trade)")
    parser.add_argument("--include-history", action="store_true", help="Also export all historical qualifying buy signals")
    parser.add_argument("--no-cache", action="store_true", help="Bypass local cache and download fresh data via yfinance")
    parser.add_argument("-o", "--output", type=str, default=None, help="Custom output prefix (without extension)")
    return parser


def main() -> None:
    parser = build_arg_parser()
    args = parser.parse_args()

    interval = TIMEFRAME_MAP[args.timeframe.lower()]
    timeframe_label = TIMEFRAME_LABELS[interval]
    period = args.period or ("2y" if interval == "1d" else "10y")
    args.period = period
    args.timeframe = timeframe_label

    metadata_df = get_nifty500_metadata()
    symbols = metadata_df["Symbol"].dropna().astype(str).tolist()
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

    latest_date = pd.Timestamp(trimmed_df.index[-1]).strftime("%Y-%m-%d")
    breadth_pct, above_cnt, total_cnt = compute_market_breadth(trimmed_df)

    breakouts_df = detect_inside_bar_breakouts(
        market_df=trimmed_df,
        metadata_df=metadata_df,
        min_volume=args.min_volume,
        min_price=args.min_price,
        max_window=args.max_window,
        invalidate_on="low",
        dedupe_breakouts=True,
        side="bullish",
    )

    all_buy_df = (
        build_buy_signals_table(
            breakouts_df=breakouts_df,
            capital=args.capital,
            max_slots=args.max_slots,
            target_pct=args.target_pct,
            sl_pct=args.sl_pct,
            min_turnover_cr=args.min_turnover_cr,
            min_breadth=args.min_breadth,
        )
        if not breakouts_df.empty
        else pd.DataFrame()
    )

    buy_now_df = (
        all_buy_df[all_buy_df["Breakout_Date"] == latest_date].reset_index(drop=True)
        if not all_buy_df.empty
        else all_buy_df.copy()
    )

    watchlist_df = find_pending_watchlist(
        market_df=trimmed_df,
        metadata_df=metadata_df,
        min_volume=args.min_volume,
        min_price=args.min_price,
        min_turnover_cr=args.min_turnover_cr,
        max_window=args.max_window,
    )

    display_screener_output(
        latest_date=latest_date,
        buy_now_df=buy_now_df,
        watchlist_df=watchlist_df,
        target_pct=args.target_pct,
        sl_pct=args.sl_pct,
        min_turnover_cr=args.min_turnover_cr,
        breadth_pct=breadth_pct,
        above_cnt=above_cnt,
        total_cnt=total_cnt,
        min_breadth=args.min_breadth,
    )

    out_prefix = (
        Path(args.output)
        if args.output
        else OUTPUT_DIR / f"best_bullish_screener_{timeframe_label}_{period}"
    )
    export_screener_workbook(
        out_prefix=out_prefix,
        buy_now_df=buy_now_df,
        watchlist_df=watchlist_df,
        criteria_df=build_criteria_df(args, breadth_pct, above_cnt, total_cnt),
        history_df=all_buy_df,
        include_history=args.include_history,
    )


if __name__ == "__main__":
    main()
