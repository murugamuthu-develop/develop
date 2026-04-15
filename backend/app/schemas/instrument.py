from __future__ import annotations

from datetime import date
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field


class InstrumentCreate(BaseModel):
    asset_tag: str = Field(min_length=2, max_length=64)
    make: str
    model: str
    serial_number: str
    location: str
    accelerating_voltage_kv: Decimal | None = None
    detector_type: str | None = None
    install_date: date | None = None
    last_maintenance: date | None = None
    next_maintenance: date | None = None


class InstrumentOut(InstrumentCreate):
    id: UUID
    is_active: bool

    class Config:
        from_attributes = True
