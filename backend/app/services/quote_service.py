"""Short-TTL batch quote cache for OPEN positions and Watchlist tickers."""

import time
from typing import Iterable

import pandas as pd
import yfinance as yf

from backend.app.config import settings

_QUOTE_CACHE: dict[str, tuple[float, float]] = {}


def clear_quote_cache() -> None:
    """Clears in-memory quote cache (mainly for tests)."""
    _QUOTE_CACHE.clear()


def get_live_quotes(symbols: Iterable[str], force_refresh: bool = False) -> dict[str, float]:
    """
    Returns {SYMBOL: last_price} using a short TTL cache to avoid hitting Yahoo Finance
    on rapid UI refreshes. Gracefully skips symbols whose live fetch fails.
    """
    clean_syms = sorted({s.strip().upper().removesuffix(".NS") for s in symbols if s and s.strip()})
    if not clean_syms:
        return {}

    now = time.monotonic()
    ttl = max(5, settings.quote_cache_ttl_sec)
    result: dict[str, float] = {}
    to_fetch: list[str] = []

    for sym in clean_syms:
        cached = _QUOTE_CACHE.get(sym)
        if not force_refresh and cached is not None and (now - cached[1]) <= ttl:
            result[sym] = cached[0]
        else:
            to_fetch.append(sym)

    if not to_fetch:
        return result

    yf_tickers = [f"{s}.NS" for s in to_fetch]
    try:
        df = yf.download(
            tickers=yf_tickers,
            period="5d",
            interval="1d",
            auto_adjust=False,
            progress=False,
            threads=True,
        )
        if df is not None and not df.empty and "Close" in df:
            close_part = df["Close"]
            if isinstance(close_part, pd.Series):
                # Single ticker download returns Series
                series = close_part.dropna()
                if not series.empty and len(to_fetch) == 1:
                    px = round(float(series.iloc[-1]), 2)
                    result[to_fetch[0]] = px
                    _QUOTE_CACHE[to_fetch[0]] = (px, now)
            else:
                for sym in to_fetch:
                    col = f"{sym}.NS"
                    if col in close_part.columns:
                        series = close_part[col].dropna()
                        if not series.empty:
                            px = round(float(series.iloc[-1]), 2)
                            result[sym] = px
                            _QUOTE_CACHE[sym] = (px, now)
    except Exception:
        # Fallback to stale cached price if available
        for sym in to_fetch:
            if sym in _QUOTE_CACHE and sym not in result:
                result[sym] = _QUOTE_CACHE[sym][0]

    return result
