from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.models.session import MeasurementAxis, WorkflowState


class SessionCreate(BaseModel):
    session_code: str
    instrument_id: UUID
    magnification: Decimal | None = None
    accelerating_voltage_kv: Decimal | None = None
    working_distance_mm: Decimal | None = None
    pixel_size_nm: Decimal | None = Field(default=None, gt=0)


class SessionOut(BaseModel):
    id: UUID
    session_code: str
    instrument_id: UUID
    crm_id: UUID | None
    operator_id: UUID
    supervisor_id: UUID | None
    state: WorkflowState
    magnification: Decimal | None
    accelerating_voltage_kv: Decimal | None
    working_distance_mm: Decimal | None
    pixel_size_nm: Decimal | None
    started_at: datetime
    completed_at: datetime | None

    class Config:
        from_attributes = True


class SelectCRMRequest(BaseModel):
    crm_id: UUID


class AssignSupervisorRequest(BaseModel):
    supervisor_id: UUID


class TransitionRequest(BaseModel):
    target_state: WorkflowState
    note: str | None = None


# ---- Measurement payloads -------------------------------------------------
class AxisReadingsInput(BaseModel):
    axis: MeasurementAxis
    measured_values_nm: list[Decimal] = Field(min_length=3, max_length=30)
    indicated_values_nm: list[Decimal] | None = None
    notes: list[str | None] | None = None

    @model_validator(mode="after")
    def _lengths_match(self):
        n = len(self.measured_values_nm)
        if self.indicated_values_nm and len(self.indicated_values_nm) != n:
            raise ValueError("indicated_values_nm must match measured_values_nm length")
        if self.notes and len(self.notes) != n:
            raise ValueError("notes must match measured_values_nm length")
        for v in self.measured_values_nm:
            if v <= 0:
                raise ValueError("All measured values must be > 0 nm")
        return self


class MeasurementBulkRequest(BaseModel):
    """Per-session bulk replace - 3..30 readings per axis (X & Y)."""
    x: AxisReadingsInput
    y: AxisReadingsInput

    @model_validator(mode="after")
    def _axis_check(self):
        if self.x.axis is not MeasurementAxis.X or self.y.axis is not MeasurementAxis.Y:
            raise ValueError("Field 'x' must carry axis=X and 'y' axis=Y")
        return self


class MeasurementOut(BaseModel):
    id: UUID
    axis: MeasurementAxis
    sequence_no: int
    measured_value_nm: Decimal
    indicated_value_nm: Decimal | None
    note: str | None

    class Config:
        from_attributes = True


# ---- Uncertainty calculation request --------------------------------------
class UncertaintyRequest(BaseModel):
    """Operator submits the Type-B influence values for both axes.

    The CRM standard uncertainty is sourced automatically from the linked CRM.
    """
    u_distortion_nm: Decimal = Field(ge=0)
    u_drift_nm: Decimal = Field(ge=0)
    u_stage_nm: Decimal = Field(ge=0)
    u_repeatability_extra_nm: Decimal = Field(default=Decimal("0"), ge=0)
    extra_contributions: list[dict] = Field(default_factory=list)


class UncertaintyBudgetOut(BaseModel):
    id: UUID
    axis: MeasurementAxis
    mean_nm: Decimal
    n_readings: int
    sample_stddev_nm: Decimal
    type_a_u_nm: Decimal
    type_a_dof: int
    u_crm_nm: Decimal
    u_repeatability_nm: Decimal
    u_distortion_nm: Decimal
    u_drift_nm: Decimal
    u_stage_nm: Decimal
    extra_contributions: list
    combined_u_nm: Decimal
    effective_dof: Decimal
    coverage_factor_k: Decimal
    expanded_u_nm: Decimal
    relative_expanded_u: Decimal
    deviation_nm: Decimal
    en_ratio: Decimal | None
    pass_fail: bool
    calculator_version: str

    class Config:
        from_attributes = True


# ---- NCR ------------------------------------------------------------------
class NCRCreate(BaseModel):
    description: str = Field(min_length=10)


class NCRClose(BaseModel):
    root_cause: str = Field(min_length=10)
    corrective_action: str = Field(min_length=10)
