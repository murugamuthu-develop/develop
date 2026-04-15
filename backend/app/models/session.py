from __future__ import annotations

import enum
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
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
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base


class WorkflowState(str, enum.Enum):
    CHECK_IN = "CHECK_IN"
    CRM_SELECTION = "CRM_SELECTION"
    IMAGE_ACQUISITION = "IMAGE_ACQUISITION"
    MEASUREMENT_ENTRY = "MEASUREMENT_ENTRY"
    UNCERTAINTY_CALCULATION = "UNCERTAINTY_CALCULATION"
    SUPERVISOR_REVIEW = "SUPERVISOR_REVIEW"
    CERTIFICATE_ISSUED = "CERTIFICATE_ISSUED"
    NCR_RAISED = "NCR_RAISED"
    CANCELLED = "CANCELLED"


class MeasurementAxis(str, enum.Enum):
    X = "X"
    Y = "Y"


class CalibrationSession(Base):
    __tablename__ = "calibration_sessions"
    __table_args__ = (
        CheckConstraint(
            "supervisor_id IS NULL OR supervisor_id <> operator_id",
            name="supervisor_must_differ",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    session_code: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    instrument_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("instruments.id"), nullable=False
    )
    crm_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("crm.id"))
    operator_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    supervisor_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id")
    )
    state: Mapped[WorkflowState] = mapped_column(
        Enum(WorkflowState, name="workflow_state"),
        nullable=False,
        default=WorkflowState.CHECK_IN,
    )
    magnification: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    accelerating_voltage_kv: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    working_distance_mm: Mapped[Decimal | None] = mapped_column(Numeric(8, 3))
    pixel_size_nm: Mapped[Decimal | None] = mapped_column(Numeric(20, 6))
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    measurements: Mapped[list["Measurement"]] = relationship(
        back_populates="session", cascade="all, delete-orphan"
    )
    images: Mapped[list["SessionImage"]] = relationship(
        back_populates="session", cascade="all, delete-orphan"
    )


class SessionImage(Base):
    __tablename__ = "session_images"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("calibration_sessions.id", ondelete="CASCADE"),
        nullable=False,
    )
    filename: Mapped[str] = mapped_column(String, nullable=False)
    object_uri: Mapped[str] = mapped_column(String, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    image_metadata: Mapped[dict] = mapped_column(
        "metadata", JSONB, nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    session: Mapped[CalibrationSession] = relationship(back_populates="images")


class Measurement(Base):
    __tablename__ = "measurements"
    __table_args__ = (
        UniqueConstraint("session_id", "axis", "sequence_no"),
        CheckConstraint("sequence_no BETWEEN 1 AND 30"),
        CheckConstraint("measured_value_nm > 0"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("calibration_sessions.id", ondelete="CASCADE"),
        nullable=False,
    )
    image_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("session_images.id", ondelete="SET NULL")
    )
    axis: Mapped[MeasurementAxis] = mapped_column(
        Enum(MeasurementAxis, name="measurement_axis"), nullable=False
    )
    sequence_no: Mapped[int] = mapped_column(Integer, nullable=False)
    measured_value_nm: Mapped[Decimal] = mapped_column(Numeric(20, 6), nullable=False)
    indicated_value_nm: Mapped[Decimal | None] = mapped_column(Numeric(20, 6))
    note: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    session: Mapped[CalibrationSession] = relationship(back_populates="measurements")


class WorkflowTransition(Base):
    __tablename__ = "workflow_transitions"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("calibration_sessions.id", ondelete="CASCADE"),
        nullable=False,
    )
    from_state: Mapped[WorkflowState | None] = mapped_column(
        Enum(WorkflowState, name="workflow_state")
    )
    to_state: Mapped[WorkflowState] = mapped_column(
        Enum(WorkflowState, name="workflow_state"), nullable=False
    )
    actor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    note: Mapped[str | None] = mapped_column(String)
