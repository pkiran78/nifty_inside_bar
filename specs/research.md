# Quantitative Research & Empirical Findings

All findings below were directly measured on cached Nifty 500 & Nifty 50 historical OHLCV datasets (`2016-12-05` to `2026-12-04`).

---

## 1. Chartink Screener Replication (`inside-bar-by-vibhor`)

Inspected live Chartink query for `Inside Bar by vibhor daily chart`:
```text
( {cash} ( latest high < 1 day ago high and latest low > 1 day ago low and latest volume > 100000 and latest close > 100 ) )
```
- **2-Year Daily Scan (`2024-12-04` to `2026-12-04`)**: `27,082` Inside Bars across `470` Nifty 500 stocks; `7,098` confirmed `Close > Mother_High` breakouts within `1–3` days (`56.1%` Day 1, `30.1%` Day 2, `13.8%` Day 3).

---

## 2. Candle Color Study (Should We Filter to `G-R-G` Only?)

- On 2-year Nifty 500 breakouts (`Close[t+1] > Mother_High`, `2R` Target / `Mother_Low` SL):
  - `G-R-G` (`23.42%` 2R hit rate, `+0.19%` avg return) outperformed `G-G-G` (`19.97%` hit rate, `-0.10%` avg return).
- **However**, in full 2-year portfolio sweeps, `Above 50-SMA` **with all colors** (`+32.30%`, `15.03%` CAGR, `1.47` PF) strongly beat filtering by `G-R-G` alone (`+11.98%`, `5.82%` CAGR).
- **Decision**: Tag `Color_Pattern` as metadata; allow all colors in the final strategy.

---

## 3. Bullish vs. Bearish Symmetry (10 Years)

- **Bullish (`Close > Mother_High`, `Above 50-SMA`)**: All 16/16 Target × SL combinations and 4/4 `Mother_Low` R-multiple combinations were profitable over 10 years (`14.05%`–`20.54%` CAGR on fixed `₹25,000` slots).
- **Bearish (`Close < Mother_Low`)**: Unfiltered and `Below 50-SMA` shorting lost `-36.94%` to `-87.48%` over 10 years due to secular equity upward drift. Only `Below 200-SMA + R-G-R + -5%/+3%` turned marginally positive (`+25.25%` over 10y = `2.28%` CAGR before costs).
- **Decision**: Deploy long-only bullish strategy.

---

## 4. Nifty 50 vs. Nifty 500 & Options Spread Evaluation

- **Options Spreads (`1:1` R:R on Nifty 500)**: Spot `1R / Mother_Low` (`54.54%` win rate, `9.8` days avg hold) fits monthly expiry, whereas `+10% / -10%` on Nifty 50 averages **`35.4` trading days** (`56.9%` of trades exceed 20 trading days), making debit spreads suffer theta drag. Equity delivery is cleaner.
- **Nifty 50 (`50/50` stocks, `4,815` breakouts)**: Higher Profit Factor (`1.68–1.86`) and lower Max DD (`-13%` to `-18%`), peaking at `16.16%` CAGR (`₹50k` slots, `+15%/-10%`, no SMA).
- **`> 50%` CAGR Ceiling Check**: Over 10 years, only `1/50` Nifty 50 stocks (`ADANIENT`) and `3/359` Nifty 500 stocks (`>= 8y` history) exceeded `50%` CAGR. Unleveraged systematic strategies peak around `20%–25%` CAGR on Nifty 50 and `27%–38%` CAGR on Nifty 500.

---

## 5. Final Strategy Evolution & Bear-Market Protection

| Iteration (10Y Nifty 500, `₹5L` Capital, `10%` Comp Slots, `+20% / -10%`) | Final Equity | 10Y CAGR | Max DD | Win Rate | `2018` Bear Year |
| :--- | ---: | ---: | ---: | ---: | ---: |
| Baseline (`> 50-SMA`, `> ₹5 Cr` Turnover, `Mom_6M` Rank) | ₹38,74,187 | 22.73% | -27.19% | 45.67% | -21.79% |
| `+ Nifty 500 Proxy > 200-SMA` | ₹36,17,316 | 21.89% | **-22.36%** | 46.6% | -15.73% |
| `+ Nifty 500 Proxy > 50-SMA` | ₹46,03,405 | 24.87% | -26.30% | 47.7% | -5.18% |
| **`+ Market Breadth (> 40% above 50-SMA)`** *(Final)* | **₹67,85,315** | **29.81%** | -24.75% | **49.66%** | **+2.19%** |

### Why Market Breadth Works
- Without breadth, `1,072` stock-level `> 50-SMA` signals fired during the 2018 bear market and `305` during Jan–Mar 2025.
- Requiring `Market_Breadth_50_% > 40%` automatically pauses new entries during broad selloffs (`83` of `228` trading days blocked in 2026: `Jan 9–Feb 6`, `Feb 27–Apr 7`, `Sep 7–Nov 4`), lifting 2026 standalone return from `+15.49%` to **`+29.61%`** (`₹6,48,027`) with **`-9.45%` Max DD**.
