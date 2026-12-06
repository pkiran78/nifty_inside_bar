"""SQLAlchemy ORM models matching specs/001-forward-test-webapp/data-model.md."""

from datetime import date, datetime, timezone
from typing import Optional

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class PortfolioConfig(Base):
    """Configuration governing paper portfolio rules per account ('auto', 'momentum', or 'manual')."""

    __tablename__ = "portfolio_config"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    account: Mapped[str] = mapped_column(String(24), unique=True, index=True, nullable=False, default="auto")
    initial_capital: Mapped[float] = mapped_column(Float, nullable=False, default=500_000.0)
    max_slots: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    exit_mode: Mapped[str] = mapped_column(String(24), nullable=False, default="fixed")  # fixed | trailing_sl
    target_pct: Mapped[float] = mapped_column(Float, nullable=False, default=20.0)
    sl_pct: Mapped[float] = mapped_column(Float, nullable=False, default=10.0)
    trail_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True, default=None)
    min_breadth_pct: Mapped[float] = mapped_column(Float, nullable=False, default=40.0)
    min_turnover_cr: Mapped[float] = mapped_column(Float, nullable=False, default=5.0)
    auto_trade_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    max_buys_per_day: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    max_gap_up_pct: Mapped[float] = mapped_column(Float, nullable=False, default=2.0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class ScanRun(Base):
    """One persisted EOD scan execution per (strategy, trading date)."""

    __tablename__ = "scan_runs"
    __table_args__ = (UniqueConstraint("strategy", "bar_date", name="uq_scan_strategy_date"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    strategy: Mapped[str] = mapped_column(String(24), index=True, nullable=False, default="inside_bar")
    bar_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    ran_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    breadth_pct: Mapped[float] = mapped_column(Float, nullable=False)
    above_sma50_count: Mapped[int] = mapped_column(Integer, nullable=False)
    total_valid_count: Mapped[int] = mapped_column(Integer, nullable=False)
    regime_status: Mapped[str] = mapped_column(String(16), nullable=False)  # BULLISH | BEARISH
    buy_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    watchlist_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="COMPLETED")
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    signals: Mapped[list["ScanSignal"]] = relationship(
        back_populates="scan_run", cascade="all, delete-orphan", order_by="ScanSignal.rank"
    )
    watchlist_items: Mapped[list["ScanWatchlistItem"]] = relationship(
        back_populates="scan_run", cascade="all, delete-orphan", order_by="ScanWatchlistItem.rank"
    )


class ScanSignal(Base):
    """Ranked qualifying Buy Signal produced for a ScanRun."""

    __tablename__ = "scan_signals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    scan_run_id: Mapped[int] = mapped_column(ForeignKey("scan_runs.id", ondelete="CASCADE"), index=True)
    rank: Mapped[int] = mapped_column(Integer, nullable=False)
    symbol: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    company_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    industry: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    setup_date: Mapped[date] = mapped_column(Date, nullable=False)
    mother_date: Mapped[date] = mapped_column(Date, nullable=False)
    days_to_breakout: Mapped[int] = mapped_column(Integer, nullable=False)
    color_pattern: Mapped[str] = mapped_column(String(16), nullable=False)
    entry_price: Mapped[float] = mapped_column(Float, nullable=False)
    target_price: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    sl_price: Mapped[float] = mapped_column(Float, nullable=False)
    mom_6m_pct: Mapped[float] = mapped_column(Float, nullable=False)
    avg_turnover_cr: Mapped[float] = mapped_column(Float, nullable=False)
    mother_high: Mapped[float] = mapped_column(Float, nullable=False)
    mother_low: Mapped[float] = mapped_column(Float, nullable=False)
    sma_50: Mapped[float] = mapped_column(Float, nullable=False)
    dist_above_sma50_pct: Mapped[float] = mapped_column(Float, nullable=False)
    breakout_pct: Mapped[float] = mapped_column(Float, nullable=False)
    vol_ratio: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    scan_run: Mapped["ScanRun"] = relationship(back_populates="signals")


class ScanWatchlistItem(Base):
    """Ranked pending Inside Bar setup awaiting breakout within 1-3 bars."""

    __tablename__ = "scan_watchlist"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    scan_run_id: Mapped[int] = mapped_column(ForeignKey("scan_runs.id", ondelete="CASCADE"), index=True)
    rank: Mapped[int] = mapped_column(Integer, nullable=False)
    symbol: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    company_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    industry: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    setup_colors: Mapped[str] = mapped_column(String(16), nullable=False)
    setup_date: Mapped[date] = mapped_column(Date, nullable=False)
    mother_date: Mapped[date] = mapped_column(Date, nullable=False)
    age_bars: Mapped[int] = mapped_column(Integer, nullable=False)
    days_left: Mapped[int] = mapped_column(Integer, nullable=False)
    last_close: Mapped[float] = mapped_column(Float, nullable=False)
    trigger_above: Mapped[float] = mapped_column(Float, nullable=False)
    pct_to_trigger_pct: Mapped[float] = mapped_column(Float, nullable=False)
    invalidation_below: Mapped[float] = mapped_column(Float, nullable=False)
    mom_6m_pct: Mapped[float] = mapped_column(Float, nullable=False)
    avg_turnover_cr: Mapped[float] = mapped_column(Float, nullable=False)
    sma_50: Mapped[float] = mapped_column(Float, nullable=False)
    dist_above_sma50_pct: Mapped[float] = mapped_column(Float, nullable=False)
    compression_ratio: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    scan_run: Mapped["ScanRun"] = relationship(back_populates="watchlist_items")


class PaperTrade(Base):
    """Forward-test paper trade ledger supporting OPEN and CLOSED states."""

    __tablename__ = "paper_trades"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    account: Mapped[str] = mapped_column(String(24), index=True, nullable=False, default="auto")
    symbol: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    company_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(16), index=True, nullable=False, default="OPEN")
    entry_date: Mapped[date] = mapped_column(Date, nullable=False)
    entry_price: Mapped[float] = mapped_column(Float, nullable=False)
    qty: Mapped[int] = mapped_column(Integer, nullable=False)
    invested_amount: Mapped[float] = mapped_column(Float, nullable=False)
    exit_mode: Mapped[str] = mapped_column(String(24), nullable=False, default="fixed")  # fixed | trailing_sl
    target_price: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    sl_price: Mapped[float] = mapped_column(Float, nullable=False)
    trail_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True, default=None)
    peak_price: Mapped[Optional[float]] = mapped_column(Float, nullable=True, default=None)
    last_trail_bar_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True, default=None)
    mom_6m_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    setup_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    scan_signal_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("scan_signals.id", ondelete="SET NULL"), nullable=True
    )
    exit_date: Mapped[Optional[date]] = mapped_column(Date, index=True, nullable=True)
    exit_price: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    exit_reason: Mapped[Optional[str]] = mapped_column(String(24), nullable=True)
    realized_pnl: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    return_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    hold_days: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    allow_regime_override: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class EquitySnapshot(Base):
    """Daily EOD portfolio mark-to-market snapshot per account."""

    __tablename__ = "equity_snapshots"
    __table_args__ = (UniqueConstraint("account", "snapshot_date", name="uq_equity_account_date"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    account: Mapped[str] = mapped_column(String(24), index=True, nullable=False, default="auto")
    snapshot_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    cash: Mapped[float] = mapped_column(Float, nullable=False)
    holdings_value: Mapped[float] = mapped_column(Float, nullable=False)
    total_equity: Mapped[float] = mapped_column(Float, nullable=False)
    open_positions_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    realized_pnl_cum: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    breadth_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)
