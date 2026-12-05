#!/usr/bin/env python3
"""
=============================================================================
Nifty 500 Inside Bar — Google Sheet Generator & Automated Daily Sync
=============================================================================
Supports two modes:
  1. --mode xlsx   : Builds a complete, upload-ready Excel workbook
                     (`output/Nifty_Inside_Bar_Forward_Test.xlsx`) with:
                       - Dashboard (Rs 5L portfolio, Regime, YoY & MoM tables)
                       - Scanner_Buy_Now (live GOOGLEFINANCE CMP + dynamic Qty)
                       - Scanner_Watchlist (live Gap_To_Trigger_% via GOOGLEFINANCE)
                       - Active_Trades (forward-test open ledger + SL/Target alerts)
                       - Closed_Trades (realized trade log feeding YoY & MoM rollups)
                       - Strategy_Rules (7-rule checklist & setup instructions)
                     Upload this file to Google Drive -> "Open with Google Sheets"
                     -> "Save as Google Sheets".

  2. --mode gsheet : Connects to an existing Google Sheet via gspread Service
                     Account (`GOOGLE_SERVICE_ACCOUNT_JSON` + `GOOGLE_SHEET_ID`)
                     and refreshes `Dashboard` regime cells, `Scanner_Buy_Now`,
                     and `Scanner_Watchlist` without touching `Active_Trades` or
                     `Closed_Trades`. Ideal for GitHub Actions at 4:05 PM IST.
=============================================================================
"""

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
import pandas as pd

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from best_bullish_screener import (  # noqa: E402
    build_buy_signals_table,
    compute_market_breadth,
    find_pending_watchlist,
)
from inside_bar_breakout import detect_inside_bar_breakouts  # noqa: E402
from inside_bar_screener import (  # noqa: E402
    OUTPUT_DIR,
    ensure_directories,
    fetch_market_data,
    get_nifty500_metadata,
    trim_sparse_trailing_bars,
)

DEFAULT_XLSX_PATH = OUTPUT_DIR / "Nifty_Inside_Bar_Forward_Test.xlsx"

# Styling palette for local .xlsx template
FILL_NAVY = PatternFill("solid", fgColor="1B365D")
FILL_SLATE = PatternFill("solid", fgColor="2C5282")
FILL_SUBHDR = PatternFill("solid", fgColor="E2E8F0")
FILL_INPUT = PatternFill("solid", fgColor="EBF8FF")
FILL_GOOD = PatternFill("solid", fgColor="E6FFFA")
FILL_WARN = PatternFill("solid", fgColor="FFFBEB")
FILL_CARD = PatternFill("solid", fgColor="F8FAFC")

FONT_TITLE = Font(name="Calibri", size=14, bold=True, color="FFFFFF")
FONT_SUBTITLE = Font(name="Calibri", size=10, italic=True, color="1E293B")
FONT_SECTION = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
FONT_TH = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
FONT_BOLD = Font(name="Calibri", size=10, bold=True, color="0F172A")
FONT_REG = Font(name="Calibri", size=10, color="0F172A")
FONT_INPUT = Font(name="Calibri", size=10, bold=True, color="1D4ED8")

THIN_BORDER = Border(
    left=Side(style="thin", color="CBD5E1"),
    right=Side(style="thin", color="CBD5E1"),
    top=Side(style="thin", color="CBD5E1"),
    bottom=Side(style="thin", color="CBD5E1"),
)

FMT_INR = "₹#,##0"
FMT_INR_DEC = "₹#,##0.00"
FMT_PCT = "0.00%"
FMT_INT = "#,##0"


def run_daily_scan(
    period: str = "2y",
    use_cache: bool = True,
    capital: float = 500_000.0,
    max_slots: int = 10,
    min_turnover_cr: float = 5.0,
    min_breadth: float = 40.0,
) -> dict:
    """Executes the Nifty 500 daily screener and returns scan metadata + DataFrames."""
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
        raise RuntimeError("Market dataset is empty.")

    latest_date = pd.Timestamp(trimmed_df.index[-1]).strftime("%Y-%m-%d")
    breadth_pct, above_cnt, total_cnt = compute_market_breadth(trimmed_df)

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

    all_buy_df = (
        build_buy_signals_table(
            breakouts_df=breakouts_df,
            capital=capital,
            max_slots=max_slots,
            target_pct=20.0,
            sl_pct=10.0,
            min_turnover_cr=min_turnover_cr,
            min_breadth=min_breadth,
        )
        if not breakouts_df.empty
        else pd.DataFrame()
    )

    if not all_buy_df.empty:
        buy_today_df = all_buy_df[all_buy_df["Breakout_Date"] == latest_date].copy()
    else:
        buy_today_df = pd.DataFrame()

    watchlist_df = find_pending_watchlist(
        market_df=trimmed_df,
        metadata_df=metadata_df,
        min_volume=100_000,
        min_price=100.0,
        min_turnover_cr=min_turnover_cr,
        max_window=3,
    )

    return {
        "latest_date": latest_date,
        "breadth_pct": breadth_pct,
        "above_cnt": above_cnt,
        "total_cnt": total_cnt,
        "min_breadth": min_breadth,
        "capital": capital,
        "max_slots": max_slots,
        "buy_today_df": buy_today_df,
        "watchlist_df": watchlist_df,
    }


def _build_buy_sheet_rows(buy_df: pd.DataFrame, max_rows: int = 196) -> list[list]:
    """Formats Scanner_Buy_Now rows starting at sheet Row 5 (rows 5..200)."""
    rows = []
    if not buy_df.empty:
        for idx, (_, rec) in enumerate(buy_df.iterrows()):
            r = 5 + idx
            rows.append(
                [
                    int(rec["Rank"]),
                    str(rec["Breakout_Date"]),
                    str(rec["Symbol"]),
                    f'="NSE:"&C{r}',
                    f'=IF(C{r}="","",IFERROR(GOOGLEFINANCE(D{r},"price"),F{r}))',
                    round(float(rec["Entry_Price"]), 2),
                    f'=IF(F{r}="","",ROUND(F{r}*1.2,2))',
                    f'=IF(F{r}="","",ROUND(F{r}*0.9,2))',
                    f'=IF(F{r}="","",INT(Dashboard!$B$20/F{r}))',
                    round(float(rec["Mom_6M_%"]) / 100.0, 4),
                    round(float(rec["Avg_Turnover_Cr"]), 2),
                    round(float(rec["Dist_Above_SMA50_%"]) / 100.0, 4),
                    str(rec["Setup_Date"]),
                    int(rec["Days_To_Breakout"]),
                    str(rec.get("Company_Name", "")),
                    str(rec.get("Industry", "")),
                ]
            )
    while len(rows) < max_rows:
        rows.append([""] * 16)
    return rows[:max_rows]


def _build_watchlist_rows(wl_df: pd.DataFrame, max_rows: int = 196) -> list[list]:
    """Formats Scanner_Watchlist rows starting at sheet Row 5 (rows 5..200)."""
    rows = []
    if not wl_df.empty:
        for idx, (_, rec) in enumerate(wl_df.iterrows()):
            r = 5 + idx
            rows.append(
                [
                    int(rec["Rank"]),
                    str(rec["Symbol"]),
                    f'="NSE:"&B{r}',
                    f'=IF(B{r}="","",IFERROR(GOOGLEFINANCE(C{r},"price"),I{r}))',
                    round(float(rec["Trigger_Above"]), 2),
                    f'=IF(OR(D{r}="",E{r}="",D{r}=0),"",(E{r}-D{r})/D{r})',
                    round(float(rec["Invalidation_Below"]), 2),
                    int(rec["Days_Left_To_Breakout"]),
                    round(float(rec["Last_Close"]), 2),
                    round(float(rec["Mom_6M_%"]) / 100.0, 4),
                    round(float(rec["Avg_Turnover_Cr"]), 2),
                    round(float(rec["Dist_Above_SMA50_%"]) / 100.0, 4),
                    round(float(rec["Compression_Ratio"]), 2) if pd.notna(rec.get("Compression_Ratio")) else "",
                    str(rec["Setup_Date"]),
                    str(rec.get("Company_Name", "")),
                ]
            )
    while len(rows) < max_rows:
        rows.append([""] * 15)
    return rows[:max_rows]


def _clear_empty_for_xlsx(rows: list[list]) -> list[list]:
    """Replaces trailing empty-string padding with None for clean .xlsx cell emptiness."""
    return [[None if v == "" else v for v in row] for row in rows]


def _style_table_headers(ws, row_idx: int, headers: list[str]) -> None:
    for col_idx, text in enumerate(headers, start=1):
        cell = ws.cell(row=row_idx, column=col_idx, value=text)
        cell.font = FONT_TH
        cell.fill = FILL_SLATE
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = THIN_BORDER
    ws.row_dimensions[row_idx].height = 26


def _set_col_widths(ws, widths: dict[int, float]) -> None:
    for col_idx, w in widths.items():
        ws.column_dimensions[get_column_letter(col_idx)].width = w


def build_excel_template(scan: dict, out_path: Path) -> Path:
    """Creates the complete multi-tab Google-Sheet-ready .xlsx workbook."""
    ensure_directories()
    wb = openpyxl.Workbook()

    latest_date = scan["latest_date"]
    breadth_pct = float(scan["breadth_pct"])
    above_cnt = int(scan["above_cnt"])
    total_cnt = int(scan["total_cnt"])
    capital = float(scan["capital"])
    max_slots = int(scan["max_slots"])
    buy_df = scan["buy_today_df"]
    wl_df = scan["watchlist_df"]

    # ------------------------------------------------------------------
    # 1. Dashboard Sheet
    # ------------------------------------------------------------------
    ws_dash = wb.active
    ws_dash.title = "Dashboard"
    ws_dash.views.sheetView[0].showGridLines = True

    ws_dash.merge_cells("A1:I1")
    ws_dash["A1"] = "NIFTY 500 INSIDE BAR — FORWARD TESTING & DAILY SCREENER"
    ws_dash["A1"].font = FONT_TITLE
    ws_dash["A1"].fill = FILL_NAVY
    ws_dash["A1"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws_dash.row_dimensions[1].height = 30

    ws_dash.merge_cells("A2:I2")
    ws_dash["A2"] = (
        "Rules: Market Breadth > 40% | Close > 50-SMA | Turnover > Rs 5 Cr | Ranked by 6M Momentum | +20% Target / -10% SL | 10% Slots"
    )
    ws_dash["A2"].font = FONT_SUBTITLE
    ws_dash["A2"].fill = FILL_SUBHDR
    ws_dash["A2"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws_dash.row_dimensions[2].height = 20

    # Left panel: Regime & Portfolio
    ws_dash.merge_cells("A4:C4")
    ws_dash["A4"] = "MARKET REGIME & DAILY SCAN"
    ws_dash["A4"].font = FONT_SECTION
    ws_dash["A4"].fill = FILL_SLATE

    regime_rows = [
        ("Last Scan Date", latest_date, None, None),
        ("Market Breadth (>50-SMA)", breadth_pct / 100.0, FMT_PCT, f"{above_cnt} / {total_cnt} stocks"),
        ("Regime Gate (>40%)", '=IF(B6>0.4,"BULLISH — ENTRIES ALLOWED","BEARISH / RISK-OFF — HOLD CASH")', None, "Auto-updated"),
        ("Buy Signals Today", "=COUNT(Scanner_Buy_Now!A5:A200)", FMT_INT, '=COUNT(Scanner_Watchlist!A5:A200)&" Watchlist Pending"'),
    ]
    for offset, (lbl, val, num_fmt, note) in enumerate(regime_rows):
        r = 5 + offset
        ws_dash.cell(r, 1, lbl).font = FONT_BOLD
        c_val = ws_dash.cell(r, 2, val)
        c_val.font = FONT_BOLD
        if num_fmt:
            c_val.number_format = num_fmt
        if note is not None:
            ws_dash.cell(r, 3, note).font = FONT_REG
        for col in (1, 2, 3):
            ws_dash.cell(r, col).fill = FILL_GOOD if r == 7 and breadth_pct > 40 else FILL_CARD
            ws_dash.cell(r, col).border = THIN_BORDER

    ws_dash.merge_cells("A10:C10")
    ws_dash["A10"] = "₹5L FORWARD-TEST PORTFOLIO"
    ws_dash["A10"].font = FONT_SECTION
    ws_dash["A10"].fill = FILL_SLATE

    port_rows = [
        ("Initial Capital (Editable)", capital, FMT_INR, "Base paper capital", True),
        ("Max Concurrent Slots (Editable)", max_slots, FMT_INT, "10% equity per slot", True),
        ("Realized P&L (Closed Trades)", "=SUM(Closed_Trades!J5:J504)", FMT_INR, "From Closed_Trades", False),
        ("Unrealized P&L (Active Trades)", "=SUM(Active_Trades!K5:K204)", FMT_INR, "Live GOOGLEFINANCE CMP", False),
        ("Total Mark-to-Market Equity", "=B11+B13+B14", FMT_INR, "Compounded portfolio", False),
        ("Cumulative Return %", "=IF(B11=0,0,(B15-B11)/B11)", FMT_PCT, "Since inception", False),
        ("Deployed Cost (Open Positions)", "=SUM(Active_Trades!F5:F204)", FMT_INR, "Cost basis open", False),
        ("Available Cash", "=B11+B13-B17", FMT_INR, "Liquid cash", False),
        ("Active Slots Used", "=COUNT(Active_Trades!F5:F204)", FMT_INT, '=(B12-B19)&" Slots Free"', False),
        ("Next Trade Allocation (10% / Cash)", "=ROUND(MAX(0,MIN(B18,B15/B12)),0)", FMT_INR, "Feeds Buy_Now Qty", False),
    ]
    for offset, (lbl, val, num_fmt, note, is_inp) in enumerate(port_rows):
        r = 11 + offset
        ws_dash.cell(r, 1, lbl).font = FONT_BOLD
        c_val = ws_dash.cell(r, 2, val)
        c_val.font = FONT_INPUT if is_inp else FONT_BOLD
        c_val.number_format = num_fmt
        ws_dash.cell(r, 3, note).font = FONT_REG
        for col in (1, 2, 3):
            ws_dash.cell(r, col).fill = FILL_INPUT if (is_inp and col == 2) else FILL_CARD
            ws_dash.cell(r, col).border = THIN_BORDER

    ws_dash.merge_cells("A22:C22")
    ws_dash["A22"] = "CLOSED TRADE STATISTICS"
    ws_dash["A22"].font = FONT_SECTION
    ws_dash["A22"].fill = FILL_SLATE

    stat_rows = [
        ("Closed Trades Count", "=COUNT(Closed_Trades!J5:J504)", FMT_INT, "Completed exits"),
        ("Winning Trades / Win Rate", '=COUNTIF(Closed_Trades!J5:J504,">0")', FMT_INT, "=IF(B23=0,0,B24/B23)"),
        ("Losing Trades", '=COUNTIF(Closed_Trades!J5:J504,"<=0")', FMT_INT, "SL or manual loss"),
        ("Average Return % / Trade", "=IF(B23=0,0,AVERAGE(Closed_Trades!K5:K504))", FMT_PCT, "Target +20% / SL -10%"),
        ("Average Hold Days", "=IF(B23=0,0,AVERAGE(Closed_Trades!L5:L504))", "0.0", "Calendar days"),
    ]
    for offset, (lbl, val, num_fmt, note) in enumerate(stat_rows):
        r = 23 + offset
        ws_dash.cell(r, 1, lbl).font = FONT_BOLD
        c_val = ws_dash.cell(r, 2, val)
        c_val.font = FONT_BOLD
        c_val.number_format = num_fmt
        c_note = ws_dash.cell(r, 3, note)
        c_note.font = FONT_BOLD if r == 24 else FONT_REG
        if r == 24:
            c_note.number_format = FMT_PCT
        for col in (1, 2, 3):
            ws_dash.cell(r, col).fill = FILL_CARD
            ws_dash.cell(r, col).border = THIN_BORDER

    # Right panel: Year-on-Year & Month-by-Month Rollups
    ws_dash.merge_cells("E4:I4")
    ws_dash["E4"] = "YEAR-ON-YEAR FORWARD TEST PERFORMANCE"
    ws_dash["E4"].font = FONT_SECTION
    ws_dash["E4"].fill = FILL_SLATE
    yoy_headers = ["Year", "Closed Trades", "Wins", "Win Rate %", "Realized P&L (₹)"]
    for idx, h in enumerate(yoy_headers):
        c = ws_dash.cell(5, 5 + idx, h)
        c.font = FONT_TH
        c.fill = FILL_NAVY
        c.alignment = Alignment(horizontal="center")
        c.border = THIN_BORDER

    start_yr = int(latest_date[:4])
    for i, yr in enumerate(range(start_yr, start_yr + 5)):
        r = 6 + i
        ws_dash.cell(r, 5, yr).number_format = "0"
        ws_dash.cell(r, 6, f"=COUNTIF(Closed_Trades!$M$5:$M$504,E{r})").number_format = FMT_INT
        ws_dash.cell(r, 7, f'=COUNTIFS(Closed_Trades!$M$5:$M$504,E{r},Closed_Trades!$J$5:$J$504,">0")').number_format = FMT_INT
        ws_dash.cell(r, 8, f"=IF(F{r}=0,0,G{r}/F{r})").number_format = FMT_PCT
        ws_dash.cell(r, 9, f"=SUMIFS(Closed_Trades!$J$5:$J$504,Closed_Trades!$M$5:$M$504,E{r})").number_format = FMT_INR
        for col in range(5, 10):
            ws_dash.cell(r, col).font = FONT_BOLD if col in (5, 9) else FONT_REG
            ws_dash.cell(r, col).fill = FILL_CARD
            ws_dash.cell(r, col).border = THIN_BORDER

    ws_dash.merge_cells("E12:I12")
    ws_dash["E12"] = "MONTH-BY-MONTH FORWARD TEST PERFORMANCE (YYYY-MM)"
    ws_dash["E12"].font = FONT_SECTION
    ws_dash["E12"].fill = FILL_SLATE
    for idx, h in enumerate(["Month", "Closed Trades", "Wins", "Win Rate %", "Realized P&L (₹)"]):
        c = ws_dash.cell(13, 5 + idx, h)
        c.font = FONT_TH
        c.fill = FILL_NAVY
        c.alignment = Alignment(horizontal="center")
        c.border = THIN_BORDER

    base_ym = pd.Timestamp(latest_date[:7] + "-01")
    for m_off in range(12):
        r = 14 + m_off
        ym_str = (base_ym + pd.DateOffset(months=m_off)).strftime("%Y-%m")
        c_ym = ws_dash.cell(r, 5, ym_str)
        c_ym.number_format = "@"
        ws_dash.cell(r, 6, f"=COUNTIF(Closed_Trades!$N$5:$N$504,E{r})").number_format = FMT_INT
        ws_dash.cell(r, 7, f'=COUNTIFS(Closed_Trades!$N$5:$N$504,E{r},Closed_Trades!$J$5:$J$504,">0")').number_format = FMT_INT
        ws_dash.cell(r, 8, f"=IF(F{r}=0,0,G{r}/F{r})").number_format = FMT_PCT
        ws_dash.cell(r, 9, f"=SUMIFS(Closed_Trades!$J$5:$J$504,Closed_Trades!$N$5:$N$504,E{r})").number_format = FMT_INR
        for col in range(5, 10):
            ws_dash.cell(r, col).font = FONT_BOLD if col in (5, 9) else FONT_REG
            ws_dash.cell(r, col).fill = FILL_CARD
            ws_dash.cell(r, col).border = THIN_BORDER

    _set_col_widths(ws_dash, {1: 34, 2: 28, 3: 24, 4: 4, 5: 14, 6: 14, 7: 10, 8: 13, 9: 18})

    # ------------------------------------------------------------------
    # 2. Scanner_Buy_Now Sheet
    # ------------------------------------------------------------------
    ws_buy = wb.create_sheet("Scanner_Buy_Now")
    ws_buy.freeze_panes = "A5"
    ws_buy.merge_cells("A1:P1")
    ws_buy["A1"] = "DAILY BUY SIGNALS NOW (Ranked by 6-Month Momentum)"
    ws_buy["A1"].font = FONT_TITLE
    ws_buy["A1"].fill = FILL_NAVY
    ws_buy.row_dimensions[1].height = 28

    ws_buy["A2"] = "Latest Scan:"
    ws_buy["B2"] = "=Dashboard!B5"
    ws_buy["C2"] = "Regime:"
    ws_buy["D2"] = "=Dashboard!B7"
    ws_buy["G2"] = "Slot Capital:"
    ws_buy["H2"] = "=Dashboard!B20"
    ws_buy["H2"].number_format = FMT_INR
    for c in range(1, 17):
        ws_buy.cell(2, c).fill = FILL_SUBHDR
        ws_buy.cell(2, c).font = FONT_BOLD

    buy_headers = [
        "Rank",
        "Breakout_Date",
        "Symbol",
        "NSE_Ticker",
        "Live_CMP",
        "Entry_Close",
        "Target_20pct",
        "SL_10pct",
        "Qty_Dynamic",
        "Mom_6M_%",
        "Avg_Turnover_Cr",
        "Dist_Above_SMA50_%",
        "Setup_Date",
        "Days_To_Breakout",
        "Company_Name",
        "Industry",
    ]
    _style_table_headers(ws_buy, 4, buy_headers)

    buy_rows = _clear_empty_for_xlsx(_build_buy_sheet_rows(buy_df, max_rows=196))
    for idx, row_vals in enumerate(buy_rows):
        r = 5 + idx
        for col_idx, val in enumerate(row_vals, start=1):
            cell = ws_buy.cell(r, col_idx, val)
            cell.font = FONT_BOLD if col_idx in (1, 3) else FONT_REG
            if col_idx in (5, 6, 7, 8):
                cell.number_format = FMT_INR_DEC
            elif col_idx in (10, 12):
                cell.number_format = FMT_PCT
            elif col_idx == 11:
                cell.number_format = "#,##0.00"
            elif col_idx in (1, 9, 14):
                cell.number_format = FMT_INT
    _set_col_widths(
        ws_buy,
        {1: 7, 2: 14, 3: 14, 4: 17, 5: 12, 6: 12, 7: 13, 8: 12, 9: 12, 10: 12, 11: 15, 12: 16, 13: 13, 14: 15, 15: 28, 16: 24},
    )

    # ------------------------------------------------------------------
    # 3. Scanner_Watchlist Sheet
    # ------------------------------------------------------------------
    ws_wl = wb.create_sheet("Scanner_Watchlist")
    ws_wl.freeze_panes = "A5"
    ws_wl.merge_cells("A1:O1")
    ws_wl["A1"] = "PENDING INSIDE BAR WATCHLIST (>50-SMA & >Rs 5 Cr Turnover, Ranked by 6M Momentum)"
    ws_wl["A1"].font = FONT_TITLE
    ws_wl["A1"].fill = FILL_NAVY
    ws_wl.row_dimensions[1].height = 28

    ws_wl.merge_cells("A2:O2")
    ws_wl["A2"] = "Monitor near 3:15 PM IST: Enter ONLY if price closes above Trigger_Above (Mother_High) within Days_Left and Market Breadth > 40%."
    ws_wl["A2"].font = FONT_SUBTITLE
    ws_wl["A2"].fill = FILL_WARN

    wl_headers = [
        "Rank",
        "Symbol",
        "NSE_Ticker",
        "Live_CMP",
        "Trigger_Above",
        "Live_Gap_%",
        "Invalidation_Below",
        "Days_Left",
        "Last_Close",
        "Mom_6M_%",
        "Avg_Turnover_Cr",
        "Dist_Above_SMA50_%",
        "Compression_Ratio",
        "Setup_Date",
        "Company_Name",
    ]
    _style_table_headers(ws_wl, 4, wl_headers)

    wl_rows = _clear_empty_for_xlsx(_build_watchlist_rows(wl_df, max_rows=196))
    for idx, row_vals in enumerate(wl_rows):
        r = 5 + idx
        for col_idx, val in enumerate(row_vals, start=1):
            cell = ws_wl.cell(r, col_idx, val)
            cell.font = FONT_BOLD if col_idx in (1, 2) else FONT_REG
            if col_idx in (4, 5, 7, 9):
                cell.number_format = FMT_INR_DEC
            elif col_idx in (6, 10, 12):
                cell.number_format = FMT_PCT
            elif col_idx in (11, 13):
                cell.number_format = "#,##0.00"
            elif col_idx in (1, 8):
                cell.number_format = FMT_INT
    _set_col_widths(
        ws_wl,
        {1: 7, 2: 14, 3: 17, 4: 12, 5: 14, 6: 12, 7: 16, 8: 11, 9: 12, 10: 12, 11: 15, 12: 16, 13: 16, 14: 13, 15: 28},
    )

    # ------------------------------------------------------------------
    # 4. Active_Trades Sheet (Rows 5..204)
    # ------------------------------------------------------------------
    ws_act = wb.create_sheet("Active_Trades")
    ws_act.freeze_panes = "A5"
    ws_act.merge_cells("A1:P1")
    ws_act["A1"] = "ACTIVE FORWARD-TEST POSITIONS (Blue columns A-D are manual entry; Target/SL/Alerts auto-calculate)"
    ws_act["A1"].font = FONT_TITLE
    ws_act["A1"].fill = FILL_NAVY
    ws_act.row_dimensions[1].height = 28

    ws_act["E2"] = "Totals ->"
    ws_act["F2"] = "=SUM(F5:F204)"
    ws_act["F2"].number_format = FMT_INR
    ws_act["J2"] = "=SUM(J5:J204)"
    ws_act["J2"].number_format = FMT_INR
    ws_act["K2"] = "=SUM(K5:K204)"
    ws_act["K2"].number_format = FMT_INR
    for c in range(1, 17):
        ws_act.cell(2, c).fill = FILL_SUBHDR
        ws_act.cell(2, c).font = FONT_BOLD

    act_headers = [
        "Entry_Date",
        "Symbol",
        "Buy_Price",
        "Qty",
        "NSE_Ticker",
        "Invested_Amount",
        "Target_20pct",
        "SL_10pct",
        "Live_CMP",
        "Current_Value",
        "Unrealized_PnL",
        "Unrealized_%",
        "Dist_To_Target_%",
        "Dist_To_SL_%",
        "Action_Alert",
        "Notes",
    ]
    _style_table_headers(ws_act, 4, act_headers)

    for r in range(5, 205):
        formulas = {
            5: f'=IF(B{r}="","","NSE:"&UPPER(TRIM(B{r})))',
            6: f'=IF(OR(C{r}="",D{r}=""),"",C{r}*D{r})',
            7: f'=IF(C{r}="","",ROUND(C{r}*1.2,2))',
            8: f'=IF(C{r}="","",ROUND(C{r}*0.9,2))',
            9: f'=IF(B{r}="","",IFERROR(GOOGLEFINANCE(E{r},"price"),C{r}))',
            10: f'=IF(OR(I{r}="",D{r}=""),"",I{r}*D{r})',
            11: f'=IF(OR(J{r}="",F{r}=""),"",J{r}-F{r})',
            12: f'=IF(OR(F{r}="",F{r}=0),"",K{r}/F{r})',
            13: f'=IF(OR(I{r}="",I{r}=0),"",(G{r}-I{r})/I{r})',
            14: f'=IF(OR(I{r}="",I{r}=0),"",(I{r}-H{r})/I{r})',
            15: f'=IF(I{r}="","",IF(I{r}>=G{r},"TARGET HIT - SELL",IF(I{r}<=H{r},"SL HIT - EXIT","HOLD")))',
        }
        for col_idx in range(1, 17):
            cell = ws_act.cell(r, col_idx)
            if col_idx in formulas:
                cell.value = formulas[col_idx]
            if col_idx in (1, 2, 3, 4, 16):
                cell.fill = FILL_INPUT
                cell.font = FONT_INPUT
            else:
                cell.font = FONT_BOLD if col_idx == 15 else FONT_REG
            cell.border = THIN_BORDER
            if col_idx == 1:
                cell.number_format = "yyyy-mm-dd"
            elif col_idx in (3, 7, 8, 9):
                cell.number_format = FMT_INR_DEC
            elif col_idx in (6, 10, 11):
                cell.number_format = FMT_INR
            elif col_idx in (12, 13, 14):
                cell.number_format = FMT_PCT
            elif col_idx == 4:
                cell.number_format = FMT_INT
    _set_col_widths(
        ws_act,
        {1: 13, 2: 14, 3: 12, 4: 9, 5: 17, 6: 15, 7: 13, 8: 12, 9: 12, 10: 15, 11: 15, 12: 13, 13: 15, 14: 13, 15: 19, 16: 24},
    )

    # ------------------------------------------------------------------
    # 5. Closed_Trades Sheet (Rows 5..504)
    # ------------------------------------------------------------------
    ws_cls = wb.create_sheet("Closed_Trades")
    ws_cls.freeze_panes = "A5"
    ws_cls.merge_cells("A1:O1")
    ws_cls["A1"] = "CLOSED FORWARD-TEST TRADES (Enter A-G when exited; Columns H-N roll up automatically into Dashboard YoY & MoM)"
    ws_cls["A1"].font = FONT_TITLE
    ws_cls["A1"].fill = FILL_NAVY
    ws_cls.row_dimensions[1].height = 28

    ws_cls["G2"] = "Totals ->"
    ws_cls["H2"] = "=SUM(H5:H504)"
    ws_cls["H2"].number_format = FMT_INR
    ws_cls["I2"] = "=SUM(I5:I504)"
    ws_cls["I2"].number_format = FMT_INR
    ws_cls["J2"] = "=SUM(J5:J504)"
    ws_cls["J2"].number_format = FMT_INR
    for c in range(1, 16):
        ws_cls.cell(2, c).fill = FILL_SUBHDR
        ws_cls.cell(2, c).font = FONT_BOLD

    cls_headers = [
        "Entry_Date",
        "Symbol",
        "Buy_Price",
        "Qty",
        "Exit_Date",
        "Sell_Price",
        "Exit_Reason",
        "Invested",
        "Exit_Value",
        "Net_PnL",
        "Return_%",
        "Hold_Days",
        "Exit_Year",
        "Exit_Month",
        "Notes",
    ]
    _style_table_headers(ws_cls, 4, cls_headers)

    for r in range(5, 505):
        formulas = {
            8: f'=IF(OR(C{r}="",D{r}=""),"",C{r}*D{r})',
            9: f'=IF(OR(F{r}="",D{r}=""),"",F{r}*D{r})',
            10: f'=IF(OR(I{r}="",H{r}=""),"",I{r}-H{r})',
            11: f'=IF(OR(H{r}="",H{r}=0),"",J{r}/H{r})',
            12: f'=IF(OR(E{r}="",A{r}=""),"",E{r}-A{r})',
            13: f'=IF(E{r}="","",YEAR(E{r}))',
            14: f'=IF(E{r}="","",TEXT(E{r},"yyyy-mm"))',
        }
        for col_idx in range(1, 16):
            cell = ws_cls.cell(r, col_idx)
            if col_idx in formulas:
                cell.value = formulas[col_idx]
            if col_idx in (1, 2, 3, 4, 5, 6, 7, 15):
                cell.fill = FILL_INPUT
                cell.font = FONT_INPUT
            else:
                cell.font = FONT_BOLD if col_idx == 10 else FONT_REG
            cell.border = THIN_BORDER
            if col_idx in (1, 5):
                cell.number_format = "yyyy-mm-dd"
            elif col_idx in (3, 6):
                cell.number_format = FMT_INR_DEC
            elif col_idx in (8, 9, 10):
                cell.number_format = FMT_INR
            elif col_idx == 11:
                cell.number_format = FMT_PCT
            elif col_idx in (4, 12, 13):
                cell.number_format = FMT_INT
            elif col_idx == 14:
                cell.number_format = "@"
    _set_col_widths(
        ws_cls,
        {1: 13, 2: 14, 3: 12, 4: 9, 5: 13, 6: 12, 7: 14, 8: 15, 9: 15, 10: 15, 11: 12, 12: 11, 13: 11, 14: 12, 15: 24},
    )

    # ------------------------------------------------------------------
    # 6. Strategy_Rules Sheet
    # ------------------------------------------------------------------
    ws_rules = wb.create_sheet("Strategy_Rules")
    ws_rules.merge_cells("A1:B1")
    ws_rules["A1"] = "STRATEGY SPECIFICATION & AUTOMATION GUIDE"
    ws_rules["A1"].font = FONT_TITLE
    ws_rules["A1"].fill = FILL_NAVY
    ws_rules.row_dimensions[1].height = 28

    rules_data = [
        ("Universe", "Nifty 500 stocks (NSE), 20-day avg turnover > Rs 5 Cr, Close > Rs 100"),
        ("1. Market Regime Gate", "% of Nifty 500 stocks closing above 50-day SMA must be > 40%. Otherwise hold cash."),
        ("2. Inside Bar Setup", "High[t] < High[t-1] (Mother_High), Low[t] > Low[t-1] (Mother_Low), Volume[t] > 100,000"),
        ("3. Breakout Trigger", "Close > Mother_High within 1..3 trading days (setup cancelled if Low < Mother_Low first)"),
        ("4. Stock Trend Filter", "Breakout Close > 50-day SMA"),
        ("5. Ranking Priority", "Sort qualifying stocks by 6-Month Return (Mom_6M_%) descending — Rank 1 is highest priority"),
        ("6. Position Sizing", "10 slots max, 10% of Mark-to-Market Equity per trade (starts at Rs 50,000 on Rs 5,00,000)"),
        ("7. Exits (2:1 R:R)", "Target = +20% above entry | Stoploss = -10% below entry (use GTT orders on broker)"),
        ("Google Drive Setup", "1) Upload this .xlsx to Google Drive  2) Open with Google Sheets  3) File -> Save as Google Sheets"),
        ("Daily Auto-Sync", "Run `python google_sheet_sync.py --mode gsheet` locally or via `.github/workflows/daily_screener.yml` at 4:05 PM IST"),
    ]
    _style_table_headers(ws_rules, 3, ["Rule / Step", "Specification"])
    for idx, (k, v) in enumerate(rules_data, start=4):
        c1 = ws_rules.cell(idx, 1, k)
        c2 = ws_rules.cell(idx, 2, v)
        c1.font = FONT_BOLD
        c2.font = FONT_REG
        c1.fill = FILL_CARD
        c2.fill = FILL_CARD
        c1.border = THIN_BORDER
        c2.border = THIN_BORDER
    _set_col_widths(ws_rules, {1: 26, 2: 96})

    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_path)
    return out_path


def sync_to_google_sheet(scan: dict, sheet_id: str, sa_json: str) -> None:
    """
    Pushes latest Dashboard regime metrics, Scanner_Buy_Now, and Scanner_Watchlist
    to an existing Google Sheet using a Service Account without touching user trade logs.
    """
    try:
        import gspread
        from google.oauth2.service_account import Credentials
    except ImportError as exc:
        raise RuntimeError(
            "gspread and google-auth are required for --mode gsheet. Run `pip install gspread google-auth`."
        ) from exc

    scopes = ["https://www.googleapis.com/auth/spreadsheets"]
    sa_path = Path(sa_json)
    if sa_path.exists():
        creds = Credentials.from_service_account_file(str(sa_path), scopes=scopes)
    else:
        creds = Credentials.from_service_account_info(json.loads(sa_json), scopes=scopes)

    client = gspread.authorize(creds)
    sh = client.open_by_key(sheet_id)

    # 1. Update Dashboard regime values (B5, B6, C6)
    ws_dash = sh.worksheet("Dashboard")
    ws_dash.update(
        range_name="B5:C6",
        values=[
            [scan["latest_date"], f"Synced {datetime.now().strftime('%Y-%m-%d %H:%M')}"],
            [round(float(scan["breadth_pct"]) / 100.0, 4), f"{scan['above_cnt']} / {scan['total_cnt']} stocks"],
        ],
        value_input_option="USER_ENTERED",
    )

    # 2. Refresh Scanner_Buy_Now (A5:P200)
    ws_buy = sh.worksheet("Scanner_Buy_Now")
    buy_rows = _build_buy_sheet_rows(scan["buy_today_df"], max_rows=196)
    ws_buy.update(range_name="A5:P200", values=buy_rows, value_input_option="USER_ENTERED")

    # 3. Refresh Scanner_Watchlist (A5:O200)
    ws_wl = sh.worksheet("Scanner_Watchlist")
    wl_rows = _build_watchlist_rows(scan["watchlist_df"], max_rows=196)
    ws_wl.update(range_name="A5:O200", values=wl_rows, value_input_option="USER_ENTERED")

    print(
        f"GOOGLE SHEET SYNC COMPLETE ({sheet_id}): "
        f"Date={scan['latest_date']}, Breadth={scan['breadth_pct']:.2f}%, "
        f"BuyNow={len(scan['buy_today_df'])}, Watchlist={len(scan['watchlist_df'])}"
    )


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Generate Google-Sheets-ready Forward Test Workbook or sync live to Google Sheets."
    )
    parser.add_argument(
        "--mode",
        type=str,
        default="xlsx",
        choices=["xlsx", "gsheet"],
        help="'xlsx' builds local uploadable template; 'gsheet' updates Google Sheet live via gspread",
    )
    parser.add_argument("-p", "--period", type=str, default="2y", help="Market data lookback period (default: 2y)")
    parser.add_argument("--capital", type=float, default=500_000.0, help="Initial forward-test capital (default: 500000)")
    parser.add_argument("--max-slots", type=int, default=10, help="Max concurrent slots (default: 10)")
    parser.add_argument("--min-turnover-cr", type=float, default=5.0, help="Min 20d avg turnover in Cr (default: 5.0)")
    parser.add_argument("--min-breadth", type=float, default=40.0, help="Min Market Breadth %% above 50-SMA (default: 40.0)")
    parser.add_argument("--no-cache", action="store_true", help="Bypass local cache and download fresh yfinance data")
    parser.add_argument("-o", "--output", type=str, default=str(DEFAULT_XLSX_PATH), help="Output .xlsx path for --mode xlsx")
    parser.add_argument("--sheet-id", type=str, default=os.environ.get("GOOGLE_SHEET_ID", ""), help="Google Sheet ID for --mode gsheet")
    parser.add_argument(
        "--service-account",
        type=str,
        default=os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON", ""),
        help="Path to Service Account JSON or raw JSON string",
    )
    return parser


def main() -> None:
    args = build_arg_parser().parse_args()
    scan = run_daily_scan(
        period=args.period,
        use_cache=not args.no_cache,
        capital=args.capital,
        max_slots=args.max_slots,
        min_turnover_cr=args.min_turnover_cr,
        min_breadth=args.min_breadth,
    )

    if args.mode == "xlsx":
        out_path = build_excel_template(scan, Path(args.output))
        print(
            f"GOOGLE SHEET WORKBOOK GENERATED: {out_path}\n"
            f"  Latest Bar   : {scan['latest_date']} | Breadth: {scan['breadth_pct']:.2f}%\n"
            f"  Buy Signals  : {len(scan['buy_today_df'])}\n"
            f"  Watchlist    : {len(scan['watchlist_df'])}\n"
            "  Next step    : Upload to Google Drive -> Open with Google Sheets -> Save as Google Sheets."
        )
    else:
        if not args.sheet_id or not args.service_account:
            raise ValueError("--mode gsheet requires --sheet-id (or GOOGLE_SHEET_ID) and --service-account (or GOOGLE_SERVICE_ACCOUNT_JSON).")
        sync_to_google_sheet(scan, sheet_id=args.sheet_id, sa_json=args.service_account)


if __name__ == "__main__":
    main()
