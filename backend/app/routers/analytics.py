"""Analytics REST endpoints (Summary, Monthly, Yearly, Equity Curve per account)."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.schemas import (
    AnalyticsSummaryResponse,
    EquityPointOut,
    MonthlyAnalyticsRow,
    YearlyAnalyticsRow,
)
from backend.app.services.analytics_service import (
    get_analytics_summary,
    get_equity_curve,
    get_monthly_analytics,
    get_yearly_analytics,
)

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/summary", response_model=AnalyticsSummaryResponse)
def analytics_summary(
    account: str = Query(default="auto", pattern="^(auto|momentum|manual|combined)$"),
    db: Session = Depends(get_db),
) -> AnalyticsSummaryResponse:
    return get_analytics_summary(db, account=account)


@router.get("/monthly", response_model=list[MonthlyAnalyticsRow])
def analytics_monthly(
    account: str = Query(default="auto", pattern="^(auto|momentum|manual|combined)$"),
    db: Session = Depends(get_db),
) -> list[MonthlyAnalyticsRow]:
    return get_monthly_analytics(db, account=account)


@router.get("/yearly", response_model=list[YearlyAnalyticsRow])
def analytics_yearly(
    account: str = Query(default="auto", pattern="^(auto|momentum|manual|combined)$"),
    db: Session = Depends(get_db),
) -> list[YearlyAnalyticsRow]:
    return get_yearly_analytics(db, account=account)


@router.get("/equity-curve", response_model=list[EquityPointOut])
def analytics_equity_curve(
    account: str = Query(default="auto", pattern="^(auto|momentum|manual|combined)$"),
    db: Session = Depends(get_db),
) -> list[EquityPointOut]:
    return get_equity_curve(db, account=account)
