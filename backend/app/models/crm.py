from __future__ import annotations

import enum
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, DateTime, Enum, Numeric, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class DistributionType(str, enum.Enum):
    NORMAL = "NORMAL"
    RECTANGULAR = "RECTANGULAR"
    TRIANGULAR = "TRIANGULAR"
    U_SHAPED = "U_SHAPED"


class CRM(Base):
    __tablename__ = "crm"
    __table_args__ = (
        CheckConstraint("expiry_date > issued_date"),
        CheckConstraint("standard_uncertainty_nm >= 0"),
        CheckConstraint("nominal_pitch_nm > 0"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    designation: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    issuing_body: Mapped[str] = mapped_column(String, nullable=False)
    certificate_number: Mapped[str] = mapped_column(String, nullable=False)
    si_traceability_chain: Mapped[str] = mapped_column(String, nullable=False)
    nominal_pitch_nm: Mapped[Decimal] = mapped_column(Numeric(20, 6), nullable=False)
    standard_uncertainty_nm: Mapped[Decimal] = mapped_column(Numeric(20, 6), nullable=False)
    coverage_factor_k: Mapped[Decimal] = mapped_column(Numeric(6, 3), nullable=False, default=2)
    issued_date: Mapped[date] = mapped_column(Date, nullable=False)
    expiry_date: Mapped[date] = mapped_column(Date, nullable=False)
    distribution: Mapped[DistributionType] = mapped_column(
        Enum(DistributionType, name="distribution_type"), nullable=False, default=DistributionType.NORMAL
    )
    document_uri: Mapped[str | None] = mapped_column(String)
    sha256: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
