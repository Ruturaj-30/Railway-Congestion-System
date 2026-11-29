"""
analytics_routes.py
-------------------
READ-ONLY endpoints used by the dashboard. Each one just collects the
filters, calls a function in services/analytics.py, and returns the result.
"""
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from backend.database import check_connection
from backend.schemas import HealthResponse
from backend.services import analytics
from backend.services.congestion import DEFAULT_RULES

router = APIRouter()


def common_filters(
    start_date: Optional[date] = Query(None, description="First service date, e.g. 2026-11-02"),
    end_date: Optional[date] = Query(None, description="Last service date, e.g. 2026-11-08"),
    platform_id: Optional[int] = Query(None, ge=1, le=6, description="Platform number 1-6"),
    train_type: Optional[str] = Query(None, pattern="^(Express|Passenger|Suburban|Freight)$"),
    time_period: Optional[str] = Query(None, pattern="^(Morning|Afternoon|Evening|Night)$"),
    train_id: Optional[str] = Query(None, max_length=20),
):
    """Filters shared by most endpoints. All are optional."""
    if start_date and end_date and start_date > end_date:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "start_date must be before end_date")
    return {"start_date": start_date, "end_date": end_date, "platform_id": platform_id,
            "train_type": train_type, "time_period": time_period, "train_id": train_id}


@router.get("/health", response_model=HealthResponse, tags=["System"])
def health():
    """Check that the API is running and can reach the database."""
    try:
        check_connection()
        return {"status": "ok", "database": "connected"}
    except Exception:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Database not reachable")


@router.get("/analytics", tags=["Analytics"])
def get_analytics(filters: dict = Depends(common_filters)):
    """KPI cards and overview charts for the dashboard home page."""
    return analytics.overview(filters)


@router.get("/trains", tags=["Analytics"])
def get_trains(filters: dict = Depends(common_filters),
               limit: int = Query(1000, ge=1, le=5000)):
    """Train visits with scheduled vs actual times, delays and dwell."""
    trains = analytics.load_trains(**filters)
    return {"count": len(trains), "trains": analytics.to_records(trains.head(limit))}


@router.get("/delays", tags=["Analytics"])
def get_delays(filters: dict = Depends(common_filters)):
    """Delay summary, distribution, and delays by train type and day."""
    return analytics.delay_analysis(filters)


@router.get("/platforms", tags=["Analytics"])
def get_platforms(filters: dict = Depends(common_filters)):
    """Platform usage, utilization, conflicts and occupancy timeline."""
    return analytics.platform_analysis(filters)


@router.get("/congestion", tags=["Analytics"])
def get_congestion(filters: dict = Depends(common_filters),
                   flagged_only: bool = Query(False, description="Only windows flagged for review")):
    """Congestion windows (scored) and heatmap data."""
    result = analytics.congestion_windows(filters, flagged_only=flagged_only)
    result["rules"] = DEFAULT_RULES
    return result


@router.get("/congestion/rules", tags=["Analytics"])
def get_congestion_rules():
    """The default congestion thresholds (project settings, not official standards)."""
    return DEFAULT_RULES


@router.get("/disruptions", tags=["Analytics"])
def get_disruptions(filters: dict = Depends(common_filters)):
    """Disruption list and their impact on delays."""
    return analytics.disruption_analysis(filters)
