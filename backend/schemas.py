"""
schemas.py
----------
Pydantic models: they describe the shape of data going IN and OUT of the API.
FastAPI uses them to validate requests and to build the /docs page.
"""
from typing import Literal, Optional

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str
    database: str


class UploadResponse(BaseModel):
    saved_files: list[str]
    message: str


class CongestionRules(BaseModel):
    """Optional rule changes for the congestion analysis. Leave out to keep defaults."""
    window_minutes: Optional[int] = Field(None, ge=15, le=240)
    high_passengers: Optional[int] = Field(None, ge=0)
    long_dwell_minutes: Optional[float] = Field(None, ge=0)
    high_train_count: Optional[int] = Field(None, ge=1)
    high_delay_minutes: Optional[float] = Field(None, ge=0)
    flag_score: Optional[int] = Field(None, ge=0, le=100)


class ProcessRequest(BaseModel):
    force: bool = Field(False, description="Reload even if the same files were already processed")
    rules: Optional[CongestionRules] = None


class ProcessResponse(BaseModel):
    etl: dict
    congestion: dict


# ---------------------------------------------------------------------------
# Bookings
# ---------------------------------------------------------------------------
EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
PHONE_PATTERN = r"^[0-9+\- ]{7,20}$"
TravelClass = Literal["Second Class", "First Class"]


class BookingCreate(BaseModel):
    schedule_id: str = Field(..., max_length=20)
    passenger_name: str = Field(..., min_length=2, max_length=100)
    passenger_email: str = Field(..., pattern=EMAIL_PATTERN, max_length=150)
    passenger_phone: Optional[str] = Field(None, pattern=PHONE_PATTERN)
    seats: int = Field(..., ge=1, le=10)
    travel_class: TravelClass = "Second Class"


class BookingUpdate(BaseModel):
    passenger_name: Optional[str] = Field(None, min_length=2, max_length=100)
    passenger_email: Optional[str] = Field(None, pattern=EMAIL_PATTERN, max_length=150)
    passenger_phone: Optional[str] = Field(None, pattern=PHONE_PATTERN)
    seats: Optional[int] = Field(None, ge=1, le=10)
    travel_class: Optional[TravelClass] = None
