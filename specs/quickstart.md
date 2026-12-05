# Quickstart Guide

## 1. Environment Setup

```bash
cd /mnt/d/Work/git_repos/nifty_inside_bar
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

---

## 2. Daily EOD Trading Screener (Primary)

```bash
# Run using local cache (if present)
python best_bullish_screener.py

# Refresh Nifty 500 data from yfinance after market close
python best_bullish_screener.py --no-cache

# Adjust portfolio equity (e.g. Rs 10,00,000 -> Rs 1,00,000 per slot)
python best_bullish_screener.py --capital 1000000

# Override market breadth threshold (default 40.0)
python best_bullish_screener.py --min-breadth 40
```

Outputs generated in `output/`:
- `best_bullish_screener_daily_2y.xlsx` (`Buy_Signals_Now`, `Watchlist_Pending`, `Strategy_Rules`)
- `best_bullish_screener_daily_2y_buy_now.csv`
- `best_bullish_screener_daily_2y_watchlist.csv`

---

## 3. Research & Backtesting Tools

```bash
# Base Chartink Inside Bar screener
python inside_bar_screener.py --latest-only

# Breakout detector (10y daily, Close > Mother_High within 1-3 bars)
python inside_bar_breakout.py --period 10y

# Backtest parameter sweep (targets x stoplosses)
python inside_bar_backtest.py --period 10y --trend-filter sma50 --sweep
```

---

## 4. Google Sheet Forward-Test Tracker & Daily Auto-Sync

Generate the uploadable Google Sheet workbook locally:
```bash
python google_sheet_sync.py --mode xlsx --no-cache
```

1. Upload `output/Nifty_Inside_Bar_Forward_Test.xlsx` to Google Drive -> **Open with Google Sheets** -> **File -> Save as Google Sheets**.
2. To auto-refresh `Scanner_Buy_Now`, `Scanner_Watchlist`, and `Dashboard` breadth every weekday at **4:05 PM IST** via `.github/workflows/daily_screener.yml`:
   - Create a Google Cloud Service Account JSON key and share your Google Sheet with the service account email (**Editor**).
   - Add two GitHub repository secrets: `GOOGLE_SHEET_ID` and `GOOGLE_SERVICE_ACCOUNT_JSON`.

---

## 5. Push to Git

```bash
git add .
git commit -m "Add Nifty 500 Momentum-Ranked Inside Bar strategy and specs"
git remote add origin <your-git-repo-url>
git push -u origin main
```
