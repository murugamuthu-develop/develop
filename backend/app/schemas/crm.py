from __future__ import annotations

from datetime import date
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.models.crm import DistributionType


class CRMCreate(BaseModel):
    designation: str
    issuing_body: str
    certificate_number: str
    si_traceability_chain: str = Field(
        ..., description="e.g. 'NIST RM 8820 -> SI metre via 633 nm laser'"
    )
    nominal_pitch_nm: Decimal = Field(gt=0)
    standard_uncertainty_nm: Decimal = Field(ge=0)
    coverage_factor_k: Decimal = Field(default=Decimal("2"), ge=1)
    issued_date: date
    expiry_date: date
    distribution: DistributionType = DistributionType.NORMAL

    @field_validator("expiry_date")
    @classmethod
    def _expiry_after_issued(cls, v: date, info):
        if "issued_date" in info.data and v <= info.data["issued_date"]:
            raise ValueError("expiry_date must be after issued_date")
        return v


class CRMOut(CRMCreate):
    id: UUID
    document_uri: str | None
    sha256: str | None

    class Config:
        from_attributes = True
