"""Pydantic v2 request and response schemas for REST endpoints."""

from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class HealthResponse(BaseModel):
    status: str
    database: str
    latest_scan_date: Optional[date] = None
    scheduler_enabled: bool


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    username: str
    expires_at: int


class AuthStatusResponse(BaseModel):
    auth_enabled: bool
    authenticated: bool
    username: Optional[str] = None


class ScanRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    strategy: str = "inside_bar"
    bar_date: date
    ran_at: datetime
    breadth_pct: float
    above_sma50_count: int
    total_valid_count: int
    regime_status: str
    buy_count: int
    watchlist_count: int
    status: str
    error_message: Optional[str] = None


class BuySignalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    rank: int
    symbol: str
    company_name: str
    industry: str
    setup_date: date
    mother_date: date
    days_to_breakout: int
    color_pattern: str
    entry_price: float
    live_cmp: Optional[float] = None
    target_price: Optional[float] = None
    sl_price: float
    suggested_qty: int = 0
    mom_6m_pct: float
    avg_turnover_cr: float
    mother_high: float
    mother_low: float
    sma_50: float
    dist_above_sma50_pct: float
    breakout_pct: float
    vol_ratio: Optional[float] = None
    already_held: bool = False


class WatchlistItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    rank: int
    symbol: str
    company_name: str
    industry: str
    setup_colors: str
    setup_date: date
    mother_date: date
    age_bars: int
    days_left: int
    last_close: float
    live_cmp: Optional[float] = None
    trigger_above: float
    pct_to_trigger_pct: float
    invalidation_below: float
    mom_6m_pct: float
    avg_turnover_cr: float
    sma_50: float
    dist_above_sma50_pct: float
    compression_ratio: Optional[float] = None


class LatestScreenerResponse(BaseModel):
    scan: Optional[ScanRunOut] = None
    slot_allocation: float
    min_breadth_pct: float
    buy_signals: list[BuySignalOut]
    watchlist: list[WatchlistItemOut]


class ScanRunRequest(BaseModel):
    force: bool = False
    period: str = Field(default="1y", pattern="^(6mo|1y|2y|5y|10y)$")
    use_cache: bool = False
    strategy: Literal["inside_bar", "momentum", "all"] = "all"


class ScanStatusResponse(BaseModel):
    running: bool
    status: str
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    bar_date: Optional[date] = None
    error: Optional[str] = None


class ScanPipelineOut(BaseModel):
    scan: ScanRunOut
    eod_exits_processed: int = 0
    equity_snapshot_date: Optional[date] = None


class PortfolioConfigOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    account: str = "auto"
    initial_capital: float
    max_slots: int
    exit_mode: str = "fixed"
    target_pct: float
    sl_pct: float
    trail_pct: Optional[float] = None
    min_breadth_pct: float
    min_turnover_cr: float
    auto_trade_enabled: bool = True
    max_buys_per_day: int = 3
    max_gap_up_pct: float = 2.0
    updated_at: Optional[datetime] = None


class PortfolioConfigUpdate(BaseModel):
    initial_capital: Optional[float] = Field(default=None, gt=0)
    max_slots: Optional[int] = Field(default=None, ge=1, le=50)
    exit_mode: Optional[Literal["fixed", "trailing_sl"]] = None
    target_pct: Optional[float] = Field(default=None, ge=0)
    sl_pct: Optional[float] = Field(default=None, gt=0, lt=100)
    trail_pct: Optional[float] = Field(default=None, gt=0, lt=100)
    min_breadth_pct: Optional[float] = Field(default=None, ge=0, le=100)
    min_turnover_cr: Optional[float] = Field(default=None, ge=0)
    auto_trade_enabled: Optional[bool] = None
    max_buys_per_day: Optional[int] = Field(default=None, ge=1, le=50)
    max_gap_up_pct: Optional[float] = Field(default=None, ge=0, le=50)


class PaperTradeBuyRequest(BaseModel):
    account: Literal["auto", "momentum", "manual"] = "auto"
    symbol: str = Field(min_length=1, max_length=32)
    company_name: str = Field(default="", max_length=160)
    entry_date: date
    entry_price: float = Field(gt=0)
    qty: int = Field(ge=1)
    scan_signal_id: Optional[int] = None
    mom_6m_pct: Optional[float] = None
    setup_date: Optional[date] = None
    notes: str = Field(default="", max_length=500)
    allow_regime_override: bool = False


class PaperTradeCloseRequest(BaseModel):
    exit_date: date
    exit_price: float = Field(gt=0)
    exit_reason: Literal["TARGET", "TARGET_GAP", "SL", "SL_GAP", "TRAIL_SL", "TRAIL_SL_GAP", "MANUAL"] = "MANUAL"
    notes: Optional[str] = Field(default=None, max_length=500)


class PaperTradeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    account: str = "auto"
    symbol: str
    company_name: str
    status: str
    entry_date: date
    entry_price: float
    qty: int
    invested_amount: float
    exit_mode: str = "fixed"
    target_price: Optional[float] = None
    sl_price: float
    trail_pct: Optional[float] = None
    peak_price: Optional[float] = None
    last_trail_bar_date: Optional[date] = None
    mom_6m_pct: Optional[float] = None
    setup_date: Optional[date] = None
    scan_signal_id: Optional[int] = None
    exit_date: Optional[date] = None
    exit_price: Optional[float] = None
    exit_reason: Optional[str] = None
    realized_pnl: Optional[float] = None
    return_pct: Optional[float] = None
    hold_days: Optional[int] = None
    notes: str
    allow_regime_override: bool
    created_at: datetime
    # Enriched live fields for OPEN positions
    live_cmp: Optional[float] = None
    current_value: Optional[float] = None
    unrealized_pnl: Optional[float] = None
    unrealized_pct: Optional[float] = None
    dist_to_target_pct: Optional[float] = None
    dist_to_sl_pct: Optional[float] = None
    action_alert: Optional[str] = None


class DashboardSummary(BaseModel):
    config: PortfolioConfigOut
    available_cash: float
    deployed_cost: float
    holdings_value: float
    realized_pnl: float
    unrealized_pnl: float
    mtm_equity: float
    cumulative_return_pct: float
    open_slots: int
    max_slots: int
    next_slot_allocation: float
    closed_trades_count: int
    win_rate_pct: float
    latest_scan: Optional[ScanRunOut] = None


class ProcessEodExitsResponse(BaseModel):
    evaluated_open_trades: int
    closed_count: int
    closed_trades: list[PaperTradeOut]
    snapshot_date: Optional[date] = None


class AutoBuySkipItem(BaseModel):
    symbol: str
    rank: int
    reason: str


class AutoBuyResponse(BaseModel):
    trade_date: date
    scan_bar_date: Optional[date] = None
    regime_status: Optional[str] = None
    opened_count: int
    opened_trades: list[PaperTradeOut]
    skipped: list[AutoBuySkipItem]
    status_message: str


class BenchmarkMetrics(BaseModel):
    span: str
    initial_capital: float
    final_equity: float
    cagr_pct: float
    max_drawdown_pct: float
    closed_trades: int
    win_rate_pct: float
    positive_years: str


class AnalyticsSummaryResponse(BaseModel):
    total_closed_trades: int
    open_trades_count: int
    wins: int
    losses: int
    win_rate_pct: float
    avg_return_pct: float
    avg_win_pct: float
    avg_loss_pct: float
    profit_factor: Optional[float] = None
    avg_hold_days: float
    realized_pnl: float
    unrealized_pnl: float
    mtm_equity: float
    cumulative_return_pct: float
    max_drawdown_pct: float
    benchmark_10y: BenchmarkMetrics


class MonthlyAnalyticsRow(BaseModel):
    month: str
    closed_trades: int
    wins: int
    losses: int
    win_rate_pct: float
    avg_return_pct: float
    realized_pnl: float
    monthly_return_pct: float


class YearlyAnalyticsRow(BaseModel):
    year: int
    closed_trades: int
    wins: int
    losses: int
    win_rate_pct: float
    avg_return_pct: float
    realized_pnl: float
    annual_return_pct: float
    max_drawdown_pct: float


class EquityPointOut(BaseModel):
    date: date
    total_equity: float
    cash: float
    holdings_value: float
    open_positions_count: int
    realized_pnl_cum: float
    drawdown_pct: float
    breadth_pct: Optional[float] = None
