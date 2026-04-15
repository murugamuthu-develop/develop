from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.session import MeasurementAxis


class UncertaintyBudget(Base):
    __tablename__ = "uncertainty_budgets"
    __table_args__ = (
        UniqueConstraint("session_id", "axis"),
        CheckConstraint("n_readings BETWEEN 3 AND 30"),
        CheckConstraint("combined_u_nm >= 0"),
        CheckConstraint("expanded_u_nm >= combined_u_nm"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("calibration_sessions.id", ondelete="CASCADE"),
        nullable=False,
    )
    axis: Mapped[MeasurementAxis] = mapped_column(
        Enum(MeasurementAxis, name="measurement_axis"), nullable=False
    )
    mean_nm: Mapped[Decimal] = mapped_column(Numeric(20, 6), nullable=False)
    n_readings: Mapped[int] = mapped_column(Integer, nullable=False)
    sample_stddev_nm: Mapped[Decimal] = mapped_column(Numeric(20, 6), nullable=False)
    type_a_u_nm: Mapped[Decimal] = mapped_column(Numeric(20, 6), nullable=False)
    type_a_dof: Mapped[int] = mapped_column(Integer, nullable=False)

    u_crm_nm: Mapped[Decimal] = mapped_column(Numeric(20, 6), nullable=False)
    u_repeatability_nm: Mapped[Decimal] = mapped_column(Numeric(20, 6), nullable=False)
    u_distortion_nm: Mapped[Decimal] = mapped_column(Numeric(20, 6), nullable=False)
    u_drift_nm: Mapped[Decimal] = mapped_column(Numeric(20, 6), nullable=False)
    u_stage_nm: Mapped[Decimal] = mapped_column(Numeric(20, 6), nullable=False)
    extra_contributions: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)

    combined_u_nm: Mapped[Decimal] = mapped_column(Numeric(20, 6), nullable=False)
    effective_dof: Mapped[Decimal] = mapped_column(Numeric(20, 6), nullable=False)
    coverage_factor_k: Mapped[Decimal] = mapped_column(Numeric(6, 3), nullable=False)
    expanded_u_nm: Mapped[Decimal] = mapped_column(Numeric(20, 6), nullable=False)
    relative_expanded_u: Mapped[Decimal] = mapped_column(Numeric(20, 6), nullable=False)

    deviation_nm: Mapped[Decimal] = mapped_column(Numeric(20, 6), nullable=False)
    en_ratio: Mapped[Decimal | None] = mapped_column(Numeric(20, 6))
    pass_fail: Mapped[bool] = mapped_column(Boolean, nullable=False)

    calculated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    calculator_version: Mapped[str] = mapped_column(String, nullable=False)
