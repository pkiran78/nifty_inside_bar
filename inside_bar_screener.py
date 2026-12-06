#!/usr/bin/env python3
"""
=============================================================================
Nifty 500 Inside Bar Screener (Chartink: Inside Bar by Vibhor)
=============================================================================
Replicates the Chartink screener:
  https://chartink.com/screener/inside-bar-by-vibhor

Exact Chartink Scan Query:
  ( {cash} (
      latest high < 1 day ago high
      and latest low > 1 day ago low
      and latest volume > 100000
      and latest close > 100
  ) )

Uses the shared Nifty 500 symbol list (`data/nifty500_symbols.csv`) and
Parquet market-data cache (`data/cache/nifty500_<period>_<interval>.parquet`),
matching `strategies/bollinger_breakout/bbr_screener.py`.
=============================================================================
"""

import argparse
import logging
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd
import yfinance as yf

logging.getLogger("yfinance").setLevel(logging.CRITICAL)

# -----------------------------------------------------------------------------
# Configuration & Paths
# -----------------------------------------------------------------------------
SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR

NSE_NIFTY500_URL = "https://archives.nseindia.com/content/indices/ind_nifty500list.csv"
DATA_DIR = PROJECT_ROOT / "data"
CACHE_DIR = DATA_DIR / "cache"
OUTPUT_DIR = SCRIPT_DIR / "output"

TIMEFRAME_MAP = {
    "daily": "1d",
    "1d": "1d",
    "d": "1d",
    "weekly": "1wk",
    "1wk": "1wk",
    "w": "1wk",
    "monthly": "1mo",
    "1mo": "1mo",
    "m": "1mo",
}

TIMEFRAME_LABELS = {
    "1d": "daily",
    "1wk": "weekly",
    "1mo": "monthly",
}


def ensure_directories() -> None:
    """Creates shared data/cache and strategy output directories if missing."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


# -----------------------------------------------------------------------------
# Ticker Universe & Market Data Loader
# -----------------------------------------------------------------------------
def get_nifty500_metadata(symbols_file: Optional[Path] = None) -> pd.DataFrame:
    """Loads Nifty 500 symbols and company metadata, fetching from NSE if absent."""
    ensure_directories()
    local_path = symbols_file or (DATA_DIR / "nifty500_symbols.csv")

    if local_path.exists():
        try:
            df = pd.read_csv(local_path)
            if "Symbol" in df.columns:
                return df
        except Exception as exc:
            print(f"[Warning] Error reading {local_path}: {exc}")

    print("Downloading latest Nifty 500 list from NSE Archives...")
    try:
        req = urllib.request.Request(
            NSE_NIFTY500_URL,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
        )
        with urllib.request.urlopen(req, timeout=15) as response:
            df = pd.read_csv(response)
        df.to_csv(local_path, index=False)
        print(f"Saved {len(df)} tickers to {local_path}")
        return df
    except Exception as exc:
        print(f"[Error] Failed to download Nifty 500 from NSE: {exc}")
        if local_path.exists():
            return pd.read_csv(local_path)
        raise RuntimeError("Could not obtain Nifty 500 symbol list.") from exc


def standardize_yf_dataframe(chunk_df: pd.DataFrame, tickers: list[str]) -> pd.DataFrame:
    """Ensures MultiIndex columns (Price, Ticker) even for single-ticker downloads."""
    if chunk_df.empty:
        return chunk_df

    if not isinstance(chunk_df.columns, pd.MultiIndex):
        ticker = tickers[0]
        chunk_df.columns = pd.MultiIndex.from_tuples(
            [(col, ticker) for col in chunk_df.columns],
            names=["Price", "Ticker"],
        )
    return chunk_df


def fetch_market_data(
    tickers: list[str],
    period: str = "2y",
    interval: str = "1d",
    chunk_size: int = 100,
    use_cache: bool = True,
) -> pd.DataFrame:
    """Loads cached Parquet OHLCV data or downloads from yfinance in chunks."""
    ensure_directories()
    clean_interval = interval.replace("1", "")
    cache_suffix = f"_n{len(tickers)}" if len(tickers) < 400 else ""
    cache_file = CACHE_DIR / f"nifty500_{period}_{clean_interval}{cache_suffix}.parquet"

    if use_cache and cache_file.exists():
        print(f"Loading cached market data from {cache_file}...")
        try:
            df = pd.read_parquet(cache_file)
            n_tickers = (
                len(df.columns.levels[1])
                if isinstance(df.columns, pd.MultiIndex)
                else len(df.columns)
            )
            print(f"Loaded {n_tickers} tickers across {len(df)} bars from cache.\n")
            return df
        except Exception as exc:
            print(f"[Warning] Failed to read cache ({exc}), re-downloading...")

    total = len(tickers)
    chunks = [tickers[i : i + chunk_size] for i in range(0, total, chunk_size)]
    downloaded_chunks = []

    print(f"Downloading {period} data ({interval}) for {total} stocks in {len(chunks)} batches...")
    start_time = time.monotonic()

    for idx, chunk in enumerate(chunks, 1):
        print(f"\r  Fetching batch [{idx}/{len(chunks)}] ({len(chunk)} tickers)...", end="", flush=True)
        try:
            c_df = yf.download(
                chunk,
                period=period,
                interval=interval,
                threads=True,
                progress=False,
                auto_adjust=False,
            )
            c_df = standardize_yf_dataframe(c_df, chunk)
            if not c_df.empty:
                downloaded_chunks.append(c_df)
        except Exception as exc:
            print(f"\n[Warning] Batch {idx} failed: {exc}")

    print(f"\nDownload completed in {time.monotonic() - start_time:.1f}s.")

    if not downloaded_chunks:
        raise RuntimeError("No market data could be downloaded.")

    combined_df = pd.concat(downloaded_chunks, axis=1)
    combined_df = combined_df.loc[:, ~combined_df.columns.duplicated()]

    try:
        combined_df.to_parquet(cache_file)
        print(f"Cached dataset to {cache_file}\n")
    except Exception as exc:
        print(f"[Warning] Failed to cache to parquet: {exc}\n")

    return combined_df


def trim_sparse_trailing_bars(market_df: pd.DataFrame) -> pd.DataFrame:
    """
    Drops trailing partial-day rows (e.g. a single ticker updated ahead of the market)
    where fewer than 25% of median active tickers have valid Close prices.
    """
    if market_df.empty or "Close" not in market_df:
        return market_df

    active_counts = market_df["Close"].notna().sum(axis=1)
    median_active = active_counts.median()
    if median_active <= 0:
        return market_df

    min_required = max(2, int(0.25 * median_active))
    trimmed = market_df.copy()
    while len(trimmed) > 0 and active_counts.loc[trimmed.index[-1]] < min_required:
        dropped_date = pd.Timestamp(trimmed.index[-1]).strftime("%Y-%m-%d")
        dropped_cnt = int(active_counts.loc[trimmed.index[-1]])
        print(
            f"[Notice] Trimming incomplete trailing bar {dropped_date} "
            f"(only {dropped_cnt}/{int(median_active)} active tickers)."
        )
        trimmed = trimmed.iloc[:-1]
    return trimmed


# -----------------------------------------------------------------------------
# Inside Bar Screener Core Logic
# -----------------------------------------------------------------------------
def compute_consecutive_streaks(flag_df: pd.DataFrame) -> pd.DataFrame:
    """Computes consecutive True streak counts down each ticker column."""
    arr = flag_df.fillna(False).to_numpy(dtype=bool)
    streaks = np.zeros_like(arr, dtype=np.int32)
    for row_idx in range(arr.shape[0]):
        if row_idx == 0:
            streaks[row_idx] = arr[row_idx].astype(np.int32)
        else:
            streaks[row_idx] = np.where(arr[row_idx], streaks[row_idx - 1] + 1, 0)
    return pd.DataFrame(streaks, index=flag_df.index, columns=flag_df.columns)


def classify_next_bar_outcome(df: pd.DataFrame) -> pd.Series:
    """Labels how the bar immediately following the inside bar interacted with Mother H/L."""
    has_next = df["Next_1_High"].notna() & df["Next_1_Low"].notna()
    broke_high = df["Next_1_High"] > df["Mother_High"]
    broke_low = df["Next_1_Low"] < df["Mother_Low"]

    conditions = [
        ~has_next,
        broke_high & broke_low,
        broke_high,
        broke_low,
    ]
    choices = [
        "Pending",
        "Outside (Both)",
        "Bullish Breakout",
        "Bearish Breakdown",
    ]
    return pd.Series(np.select(conditions, choices, default="Still Inside"), index=df.index)


def screen_inside_bars(
    market_df: pd.DataFrame,
    metadata_df: pd.DataFrame,
    min_volume: int = 100_000,
    min_price: float = 100.0,
    inclusive: bool = False,
) -> pd.DataFrame:
    """
    Screens for Inside Bar setups matching Chartink's 'Inside Bar by vibhor':
      - High[t] < High[t-1]  (or <= if inclusive=True)
      - Low[t]  > Low[t-1]   (or >= if inclusive=True)
      - Volume[t] > min_volume
      - Close[t]  > min_price
    """
    market_df = trim_sparse_trailing_bars(market_df)
    if market_df.empty:
        return pd.DataFrame()

    required_fields = {"Open", "High", "Low", "Close", "Volume"}
    available_fields = set(market_df.columns.levels[0])
    missing = required_fields - available_fields
    if missing:
        raise ValueError(f"Market dataset is missing required fields: {sorted(missing)}")

    open_ = market_df["Open"].copy()
    high = market_df["High"].copy()
    low = market_df["Low"].copy()
    close = market_df["Close"].copy()
    volume = market_df["Volume"].copy()

    mother_open = open_.shift(1)
    mother_high = high.shift(1)
    mother_low = low.shift(1)
    mother_close = close.shift(1)
    mother_volume = volume.shift(1)

    valid_ohlcv = (
        high.notna()
        & low.notna()
        & close.notna()
        & volume.notna()
        & mother_high.notna()
        & mother_low.notna()
        & mother_close.notna()
    )

    if inclusive:
        inside_range = (high <= mother_high) & (low >= mother_low)
    else:
        inside_range = (high < mother_high) & (low > mother_low)

    is_pure_inside = valid_ohlcv & inside_range
    consecutive_inside = compute_consecutive_streaks(is_pure_inside)

    is_signal = (
        is_pure_inside
        & (volume > min_volume)
        & (close > min_price)
    )

    # Metrics for signal evaluation & downstream breakout analysis
    vol_sma20 = volume.rolling(window=20).mean()
    inside_range_pct = ((high - low) / close) * 100.0
    mother_range = mother_high - mother_low
    mother_range_pct = (mother_range / mother_close) * 100.0
    compression_ratio = np.where(mother_range > 0, (high - low) / mother_range, np.nan)
    compression_df = pd.DataFrame(compression_ratio, index=close.index, columns=close.columns)
    vol_ratio = np.where(vol_sma20 > 0, volume / vol_sma20, np.nan)
    vol_ratio_df = pd.DataFrame(vol_ratio, index=close.index, columns=close.columns)

    # Mother bar date mapped from index
    date_series = pd.Series(close.index, index=close.index)
    mother_date_series = date_series.shift(1)
    mother_dates = pd.DataFrame(
        np.repeat(mother_date_series.to_numpy()[:, None], close.shape[1], axis=1),
        index=close.index,
        columns=close.columns,
    )

    # Next-bar observational lookahead (for research summary, not used for screening)
    next_high = high.shift(-1)
    next_low = low.shift(-1)
    next_close = close.shift(-1)
    next_1_ret = ((next_close - close) / close) * 100.0

    stacked = pd.DataFrame(
        {
            "Open": open_.stack(future_stack=True),
            "High": high.stack(future_stack=True),
            "Low": low.stack(future_stack=True),
            "Close": close.stack(future_stack=True),
            "Volume": volume.stack(future_stack=True),
            "Vol_SMA20": vol_sma20.stack(future_stack=True),
            "Vol_Ratio": vol_ratio_df.stack(future_stack=True),
            "Mother_Date": mother_dates.stack(future_stack=True),
            "Mother_Open": mother_open.stack(future_stack=True),
            "Mother_High": mother_high.stack(future_stack=True),
            "Mother_Low": mother_low.stack(future_stack=True),
            "Mother_Close": mother_close.stack(future_stack=True),
            "Mother_Volume": mother_volume.stack(future_stack=True),
            "Inside_Range_%": inside_range_pct.stack(future_stack=True),
            "Mother_Range_%": mother_range_pct.stack(future_stack=True),
            "Compression_Ratio": compression_df.stack(future_stack=True),
            "Consecutive_Inside_Bars": consecutive_inside.stack(future_stack=True),
            "Next_1_High": next_high.stack(future_stack=True),
            "Next_1_Low": next_low.stack(future_stack=True),
            "Next_1_Close": next_close.stack(future_stack=True),
            "Next_1_Bar_Return_%": next_1_ret.stack(future_stack=True),
            "IsSignal": is_signal.stack(future_stack=True),
        }
    )

    signals = stacked[stacked["IsSignal"] == True].copy().reset_index()
    if signals.empty:
        return pd.DataFrame()

    signals.rename(columns={"level_0": "Date", "level_1": "Ticker"}, inplace=True)
    signals.drop(columns=["IsSignal"], inplace=True)

    signals["Symbol"] = signals["Ticker"].str.replace(".NS", "", regex=False)

    if not metadata_df.empty and "Symbol" in metadata_df.columns:
        symbol_to_name = dict(zip(metadata_df["Symbol"], metadata_df["Company Name"]))
        symbol_to_ind = dict(zip(metadata_df["Symbol"], metadata_df.get("Industry", "")))
        signals["Company_Name"] = signals["Symbol"].map(symbol_to_name).fillna(signals["Symbol"])
        signals["Industry"] = signals["Symbol"].map(symbol_to_ind).fillna("N/A")
    else:
        signals["Company_Name"] = signals["Symbol"]
        signals["Industry"] = "N/A"

    signals["Inside_Candle_Type"] = np.where(signals["Close"] >= signals["Open"], "Bullish", "Bearish")
    signals["Mother_Candle_Type"] = np.where(
        signals["Mother_Close"] >= signals["Mother_Open"], "Bullish", "Bearish"
    )
    signals["Next_Bar_Status"] = classify_next_bar_outcome(signals)

    signals["Date"] = pd.to_datetime(signals["Date"]).dt.strftime("%Y-%m-%d")
    signals["Mother_Date"] = pd.to_datetime(signals["Mother_Date"]).dt.strftime("%Y-%m-%d")

    round_2_cols = [
        "Open",
        "High",
        "Low",
        "Close",
        "Vol_Ratio",
        "Mother_Open",
        "Mother_High",
        "Mother_Low",
        "Mother_Close",
        "Inside_Range_%",
        "Mother_Range_%",
        "Compression_Ratio",
        "Next_1_High",
        "Next_1_Low",
        "Next_1_Close",
        "Next_1_Bar_Return_%",
    ]
    for col in round_2_cols:
        if col in signals.columns:
            signals[col] = signals[col].round(2)

    for vol_col in ["Volume", "Vol_SMA20", "Mother_Volume"]:
        if vol_col in signals.columns:
            signals[vol_col] = signals[vol_col].fillna(0).round(0).astype(np.int64)

    signals["Consecutive_Inside_Bars"] = signals["Consecutive_Inside_Bars"].astype(int)

    ordered_columns = [
        "Date",
        "Symbol",
        "Company_Name",
        "Industry",
        "Open",
        "High",
        "Low",
        "Close",
        "Volume",
        "Vol_SMA20",
        "Vol_Ratio",
        "Inside_Candle_Type",
        "Inside_Range_%",
        "Mother_Date",
        "Mother_Open",
        "Mother_High",
        "Mother_Low",
        "Mother_Close",
        "Mother_Volume",
        "Mother_Candle_Type",
        "Mother_Range_%",
        "Compression_Ratio",
        "Consecutive_Inside_Bars",
        "Next_1_High",
        "Next_1_Low",
        "Next_1_Close",
        "Next_1_Bar_Return_%",
        "Next_Bar_Status",
    ]
    signals = signals[[col for col in ordered_columns if col in signals.columns]]
    signals.sort_values(by=["Date", "Symbol"], ascending=[True, True], inplace=True)
    signals.reset_index(drop=True, inplace=True)
    return signals


# -----------------------------------------------------------------------------
# Presentation & Export
# -----------------------------------------------------------------------------
def display_screener_summary(
    signals_df: pd.DataFrame,
    timeframe_label: str,
    latest_market_date: str,
) -> None:
    """Prints historical distribution, next-bar breakout stats, and latest hits."""
    total = len(signals_df)
    unique_stocks = signals_df["Symbol"].nunique()

    print("\n" + "=" * 84)
    print("INSIDE BAR SCREENER SUMMARY (Chartink: Inside Bar by Vibhor)")
    print(f"Timeframe: {timeframe_label.upper()} | Universe: Nifty 500 | Latest Bar: {latest_market_date}")
    print("=" * 84)
    print(f"  Total Inside Bar Signals : {total:,}")
    print(f"  Unique Stocks Triggered  : {unique_stocks:,}")

    if total == 0:
        print("=" * 84 + "\n")
        return

    years = pd.to_datetime(signals_df["Date"]).dt.year
    print("\nSignals by Year:")
    for yr, cnt in years.value_counts().sort_index().items():
        print(f"  {yr}: {cnt:,}")

    multi_ib = (signals_df["Consecutive_Inside_Bars"] >= 2).sum()
    print(f"\nMulti-Bar Compression (2+ consecutive inside bars): {multi_ib:,} ({multi_ib / total * 100:.1f}%)")

    completed = signals_df[signals_df["Next_Bar_Status"] != "Pending"]
    if not completed.empty:
        print("\nNext-Bar Mother Range Resolution (Historical):")
        for status, cnt in completed["Next_Bar_Status"].value_counts().items():
            pct = cnt / len(completed) * 100.0
            avg_ret = completed.loc[completed["Next_Bar_Status"] == status, "Next_1_Bar_Return_%"].mean()
            print(f"  {status:<20}: {cnt:>6,} ({pct:5.1f}%) | Avg Next-Bar Return: {avg_ret:+.2f}%")

    latest_hits = signals_df[signals_df["Date"] == latest_market_date].sort_values(
        by="Compression_Ratio", ascending=True
    )
    print(f"\nLatest Inside Bars on {latest_market_date} ({len(latest_hits)} stocks):")
    if latest_hits.empty:
        print("  None found on the latest trading bar.")
    else:
        display_cols = [
            "Date",
            "Symbol",
            "Close",
            "High",
            "Low",
            "Mother_High",
            "Mother_Low",
            "Volume",
            "Compression_Ratio",
            "Consecutive_Inside_Bars",
        ]
        print(latest_hits[display_cols].head(25).to_string(index=False))
        if len(latest_hits) > 25:
            print(f"  ... and {len(latest_hits) - 25} more stocks.")

    print("=" * 84 + "\n")


def export_results(df: pd.DataFrame, out_prefix: Path) -> None:
    """Exports screened signals to CSV and Excel with lock-safe fallback."""
    ensure_directories()
    csv_path = Path(f"{out_prefix}.csv")
    xlsx_path = Path(f"{out_prefix}.xlsx")

    df.to_csv(csv_path, index=False)
    excel_saved = False
    try:
        df.to_excel(xlsx_path, index=False, engine="openpyxl")
        excel_saved = True
    except PermissionError:
        alt_xlsx = Path(f"{out_prefix}_{datetime.now().strftime('%H%M%S')}.xlsx")
        try:
            df.to_excel(alt_xlsx, index=False, engine="openpyxl")
            print(f"[Notice] '{xlsx_path.name}' is locked. Saved copy to '{alt_xlsx.name}'.")
            xlsx_path = alt_xlsx
            excel_saved = True
        except Exception as exc:
            print(f"[Warning] Could not export Excel file: {exc}")
    except Exception as exc:
        print(f"[Warning] Could not export Excel file: {exc}")

    print("EXPORT COMPLETE:")
    print(f"  CSV   : {csv_path} ({len(df):,} records)")
    if excel_saved:
        print(f"  Excel : {xlsx_path}")
    print()


# -----------------------------------------------------------------------------
# CLI Entry Point
# -----------------------------------------------------------------------------
def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Nifty 500 Inside Bar Screener (replicates Chartink: Inside Bar by Vibhor)"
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
        "--min-volume",
        type=int,
        default=100_000,
        help="Minimum candle volume (Chartink default: 100000)",
    )
    parser.add_argument(
        "--min-price",
        type=float,
        default=100.0,
        help="Minimum candle close price in INR (Chartink default: 100)",
    )
    parser.add_argument(
        "--inclusive",
        action="store_true",
        help="Use High <= Mother_High and Low >= Mother_Low instead of strict < and >",
    )
    parser.add_argument(
        "--latest-only",
        action="store_true",
        help="Export only inside bars on the latest completed trading bar",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Limit number of Nifty 500 tickers to scan (for quick testing)",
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
        help="Bypass local parquet cache and re-download data via yfinance",
    )
    return parser


def main() -> None:
    parser = build_arg_parser()
    args = parser.parse_args()

    interval = TIMEFRAME_MAP[args.timeframe.lower()]
    timeframe_label = TIMEFRAME_LABELS[interval]
    period = args.period or ("2y" if interval == "1d" else "10y")

    cmp_op = "<= / >=" if args.inclusive else "< / >"
    print("\n" + "=" * 84)
    print("INITIALIZING NIFTY 500 INSIDE BAR SCREENER (Chartink: Inside Bar by Vibhor)")
    print("=" * 84)
    print(f"  Universe       : Nifty 500")
    print(f"  Timeframe      : {timeframe_label} ({interval})")
    print(f"  History Period : {period}")
    print(f"  Inside Rule    : High[t] {cmp_op.split('/')[0].strip()} High[t-1] AND Low[t] {cmp_op.split('/')[1].strip()} Low[t-1]")
    print(f"  Volume Filter  : Volume[t] > {args.min_volume:,}")
    print(f"  Price Filter   : Close[t] > {args.min_price:.2f}")
    print("=" * 84 + "\n")

    metadata_df = get_nifty500_metadata()
    symbols = metadata_df["Symbol"].dropna().astype(str).tolist()
    if args.limit:
        print(f"Limiting scan to first {args.limit} stocks as requested.")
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
        print("Market dataset is empty after trimming.")
        return
    latest_market_date = pd.Timestamp(trimmed_df.index[-1]).strftime("%Y-%m-%d")

    signals_df = screen_inside_bars(
        market_df=trimmed_df,
        metadata_df=metadata_df,
        min_volume=args.min_volume,
        min_price=args.min_price,
        inclusive=args.inclusive,
    )

    if signals_df.empty:
        print("No Inside Bar setups matched the screener criteria.")
        return

    display_screener_summary(signals_df, timeframe_label, latest_market_date)

    export_df = signals_df
    out_prefix = (
        Path(args.output)
        if args.output
        else OUTPUT_DIR / f"inside_bar_{timeframe_label}_{period}"
    )

    if args.latest_only:
        export_df = signals_df[signals_df["Date"] == latest_market_date].copy()
        out_prefix = Path(f"{out_prefix}_latest")
        if export_df.empty:
            print(f"No Inside Bar setups found on latest bar ({latest_market_date}); skipping export.")
            return

    export_results(export_df, out_prefix)


if __name__ == "__main__":
    main()
