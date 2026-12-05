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
    connect_args={"check_same_thread": False} if IS_SQLITE else {},
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""


def ensure_schema_migrations() -> None:
    """Adds new columns safely if an older DB file/schema already exists."""
    Base.metadata.create_all(bind=engine)
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())

    if "portfolio_config" in tables:
        cols = {c["name"] for c in inspector.get_columns("portfolio_config")}
        stmts: list[str] = []
        if "account" not in cols:
            stmts.append("ALTER TABLE portfolio_config ADD COLUMN account VARCHAR(24) NOT NULL DEFAULT 'auto'")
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
        if "account" not in cols:
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE paper_trades ADD COLUMN account VARCHAR(24) NOT NULL DEFAULT 'auto'"))

    if "equity_snapshots" in tables:
        cols = {c["name"] for c in inspector.get_columns("equity_snapshots")}
        if "account" not in cols:
            with engine.begin() as conn:
                if IS_SQLITE:
                    # Recreate table cleanly so composite (account, snapshot_date) constraint replaces old unique snapshot_date
                    conn.execute(
                        text(
                            """
                            CREATE TABLE equity_snapshots_new (
                                id INTEGER PRIMARY KEY AUTOINCREMENT,
                                account VARCHAR(24) NOT NULL DEFAULT 'auto',
                                snapshot_date DATE NOT NULL,
                                cash FLOAT NOT NULL,
                                holdings_value FLOAT NOT NULL,
                                total_equity FLOAT NOT NULL,
                                open_positions_count INTEGER NOT NULL DEFAULT 0,
                                realized_pnl_cum FLOAT NOT NULL DEFAULT 0.0,
                                breadth_pct FLOAT,
                                updated_at DATETIME,
                                CONSTRAINT uq_equity_account_date UNIQUE (account, snapshot_date)
                            )
                            """
                        )
                    )
                    conn.execute(
                        text(
                            """
                            INSERT INTO equity_snapshots_new
                                (id, account, snapshot_date, cash, holdings_value, total_equity,
                                 open_positions_count, realized_pnl_cum, breadth_pct, updated_at)
                            SELECT id, 'auto', snapshot_date, cash, holdings_value, total_equity,
                                   open_positions_count, realized_pnl_cum, breadth_pct, updated_at
                            FROM equity_snapshots
                            """
                        )
                    )
                    conn.execute(text("DROP TABLE equity_snapshots"))
                    conn.execute(text("ALTER TABLE equity_snapshots_new RENAME TO equity_snapshots"))
                else:
                    conn.execute(text("ALTER TABLE equity_snapshots ADD COLUMN account VARCHAR(24) NOT NULL DEFAULT 'auto'"))


def get_db() -> Generator[Session, None, None]:
    """Yields a transactional DB session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
