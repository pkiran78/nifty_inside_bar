"""SQLAlchemy database engine, session factory, and schema helpers."""

from typing import Generator

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from backend.app.config import settings


def normalize_db_url(raw_url: str) -> str:
    """Normalizes Railway/Neon postgres:// URLs to SQLAlchemy psycopg3 driver format."""
    if raw_url.startswith("postgres://"):
        return "postgresql+psycopg://" + raw_url[len("postgres://") :]
    if raw_url.startswith("postgresql://") and "+psycopg" not in raw_url:
        return "postgresql+psycopg://" + raw_url[len("postgresql://") :]
    return raw_url


DB_URL = normalize_db_url(settings.database_url)
IS_SQLITE = DB_URL.startswith("sqlite")

engine = create_engine(
    DB_URL,
    pool_pre_ping=True,
    pool_recycle=300,
    connect_args={"check_same_thread": False} if IS_SQLITE else {},
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""


def ensure_schema_migrations() -> None:
    """Adds new columns safely and handles v1->v2 dual-strategy schema upgrade."""
    Base.metadata.create_all(bind=engine)
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())

    # Detect v1 database (scan_runs lacked 'strategy'): reset old v1 trades/scans cleanly once and recreate v2 tables
    if "scan_runs" in tables:
        scan_cols = {c["name"] for c in inspector.get_columns("scan_runs")}
        if "strategy" not in scan_cols:
            with engine.begin() as conn:
                for tbl in ("paper_trades", "equity_snapshots", "scan_signals", "scan_watchlist", "scan_runs", "portfolio_config"):
                    if tbl in tables:
                        conn.execute(text(f"DROP TABLE IF EXISTS {tbl}"))
            Base.metadata.create_all(bind=engine)
            return

    if "portfolio_config" in tables:
        cols = {c["name"] for c in inspector.get_columns("portfolio_config")}
        stmts: list[str] = []
        if "account" not in cols:
            stmts.append("ALTER TABLE portfolio_config ADD COLUMN account VARCHAR(24) NOT NULL DEFAULT 'auto'")
        if "exit_mode" not in cols:
            stmts.append("ALTER TABLE portfolio_config ADD COLUMN exit_mode VARCHAR(24) NOT NULL DEFAULT 'fixed'")
        if "trail_pct" not in cols:
            stmts.append("ALTER TABLE portfolio_config ADD COLUMN trail_pct FLOAT")
        if "auto_trade_enabled" not in cols:
            stmts.append("ALTER TABLE portfolio_config ADD COLUMN auto_trade_enabled BOOLEAN NOT NULL DEFAULT TRUE")
        if "max_buys_per_day" not in cols:
            stmts.append("ALTER TABLE portfolio_config ADD COLUMN max_buys_per_day INTEGER NOT NULL DEFAULT 3")
        if "max_gap_up_pct" not in cols:
            stmts.append("ALTER TABLE portfolio_config ADD COLUMN max_gap_up_pct FLOAT NOT NULL DEFAULT 2.0")
        if stmts:
            with engine.begin() as conn:
                for sql in stmts:
                    conn.execute(text(sql))

    if "paper_trades" in tables:
        cols = {c["name"] for c in inspector.get_columns("paper_trades")}
        stmts = []
        if "account" not in cols:
            stmts.append("ALTER TABLE paper_trades ADD COLUMN account VARCHAR(24) NOT NULL DEFAULT 'auto'")
        if "exit_mode" not in cols:
            stmts.append("ALTER TABLE paper_trades ADD COLUMN exit_mode VARCHAR(24) NOT NULL DEFAULT 'fixed'")
        if "trail_pct" not in cols:
            stmts.append("ALTER TABLE paper_trades ADD COLUMN trail_pct FLOAT")
        if "peak_price" not in cols:
            stmts.append("ALTER TABLE paper_trades ADD COLUMN peak_price FLOAT")
        if "last_trail_bar_date" not in cols:
            stmts.append("ALTER TABLE paper_trades ADD COLUMN last_trail_bar_date DATE")
        if stmts:
            with engine.begin() as conn:
                for sql in stmts:
                    conn.execute(text(sql))

    # One-time migration: turn off the 40% market breadth gate default (set min_breadth_pct=0.0 once)
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE IF NOT EXISTS schema_meta (key VARCHAR(64) PRIMARY KEY)"))
        done = conn.execute(
            text("SELECT 1 FROM schema_meta WHERE key = 'breadth_gate_off_v1'")
        ).scalar()
        if not done:
            if "portfolio_config" in set(inspect(conn).get_table_names()):
                conn.execute(
                    text("UPDATE portfolio_config SET min_breadth_pct = 0.0 WHERE min_breadth_pct = 40.0")
                )
            conn.execute(text("INSERT INTO schema_meta (key) VALUES ('breadth_gate_off_v1')"))


def get_db() -> Generator[Session, None, None]:
    """Yields a transactional DB session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
