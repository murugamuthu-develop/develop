"""Linear 7-step workflow enforcing ISO 16700 §5 sequence.

The state machine is intentionally strict: only the exact next state may be
entered, except that NCR_RAISED or CANCELLED can be entered from any state.
A NCR can be returned (closed) to MEASUREMENT_ENTRY for re-work.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import TYPE_CHECKING

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.crm import CRM
from app.models.session import (
    CalibrationSession,
    Measurement,
    MeasurementAxis,
    SessionImage,
    WorkflowState,
    WorkflowTransition,
)
from app.models.uncertainty import UncertaintyBudget
from app.models.user import User, UserRole
from app.services.audit import record_audit

if TYPE_CHECKING:  # pragma: no cover
    pass


class WorkflowError(ValueError):
    """Raised when a workflow transition violates ISO 16700 / 17025 rules."""


# Forward, strictly-linear flow.
ALLOWED_TRANSITIONS: dict[WorkflowState, set[WorkflowState]] = {
    WorkflowState.CHECK_IN:                {WorkflowState.CRM_SELECTION, WorkflowState.CANCELLED},
    WorkflowState.CRM_SELECTION:           {WorkflowState.IMAGE_ACQUISITION, WorkflowState.CANCELLED},
    WorkflowState.IMAGE_ACQUISITION:       {WorkflowState.MEASUREMENT_ENTRY, WorkflowState.CANCELLED},
    WorkflowState.MEASUREMENT_ENTRY:       {WorkflowState.UNCERTAINTY_CALCULATION, WorkflowState.NCR_RAISED, WorkflowState.CANCELLED},
    WorkflowState.UNCERTAINTY_CALCULATION: {WorkflowState.SUPERVISOR_REVIEW, WorkflowState.NCR_RAISED, WorkflowState.CANCELLED},
    WorkflowState.SUPERVISOR_REVIEW:       {WorkflowState.CERTIFICATE_ISSUED, WorkflowState.NCR_RAISED, WorkflowState.CANCELLED},
    WorkflowState.CERTIFICATE_ISSUED:      set(),                          # terminal
    WorkflowState.NCR_RAISED:              {WorkflowState.MEASUREMENT_ENTRY, WorkflowState.CANCELLED},
    WorkflowState.CANCELLED:               set(),                          # terminal
}


# Per-state minimum role authorised to *advance* the workflow.
ROLE_FOR_TRANSITION: dict[WorkflowState, set[UserRole]] = {
    WorkflowState.CRM_SELECTION:           {UserRole.OPERATOR, UserRole.SUPERVISOR},
    WorkflowState.IMAGE_ACQUISITION:       {UserRole.OPERATOR, UserRole.SUPERVISOR},
    WorkflowState.MEASUREMENT_ENTRY:       {UserRole.OPERATOR, UserRole.SUPERVISOR},
    WorkflowState.UNCERTAINTY_CALCULATION: {UserRole.OPERATOR, UserRole.SUPERVISOR},
    WorkflowState.SUPERVISOR_REVIEW:       {UserRole.OPERATOR, UserRole.SUPERVISOR},
    WorkflowState.CERTIFICATE_ISSUED:      {UserRole.QA_OFFICER},
    WorkflowState.NCR_RAISED:              {UserRole.OPERATOR, UserRole.SUPERVISOR, UserRole.QA_OFFICER},
    WorkflowState.CANCELLED:               {UserRole.SUPERVISOR, UserRole.QA_OFFICER},
}


class WorkflowEngine:
    """Encapsulates all transition logic for a calibration session."""

    def __init__(self, db: Session):
        self.db = db

    # -------------- core --------------------------------------------------
    def transition(
        self,
        session: CalibrationSession,
        target: WorkflowState,
        actor: User,
        note: str | None = None,
    ) -> CalibrationSession:
        if target not in ALLOWED_TRANSITIONS.get(session.state, set()):
            raise WorkflowError(
                f"Illegal transition {session.state.value} -> {target.value} "
                f"(ISO 16700 §5 linear sequence)"
            )
        if actor.role not in ROLE_FOR_TRANSITION.get(target, set()):
            raise WorkflowError(
                f"Role {actor.role.value} cannot drive transition to {target.value}"
            )

        # Pre-condition guards specific to each next state
        guard = _GUARDS.get(target)
        if guard:
            guard(self.db, session, actor)

        prev = session.state
        session.state = target

        self.db.add(
            WorkflowTransition(
                session_id=session.id,
                from_state=prev,
                to_state=target,
                actor_id=actor.id,
                note=note,
            )
        )
        record_audit(
            self.db,
            actor=actor,
            action="session.transition",
            target_table="calibration_sessions",
            target_id=str(session.id),
            payload={"from": prev.value, "to": target.value, "note": note},
        )
        self.db.flush()
        return session


# ---------------------------------------------------------------------------
#  Guards - one per target state
# ---------------------------------------------------------------------------
def _guard_crm_selection(db: Session, session: CalibrationSession, actor: User) -> None:
    """Block CRM selection if no instrument is checked in."""
    if not session.instrument_id:
        raise WorkflowError("Instrument must be checked in before CRM selection")


def _guard_image_acquisition(db: Session, session: CalibrationSession, actor: User) -> None:
    """ISO 16700 §6.4 - CRM expiry check."""
    if not session.crm_id:
        raise WorkflowError("CRM must be selected before image acquisition")
    crm = db.get(CRM, session.crm_id)
    if crm is None:
        raise WorkflowError("Selected CRM not found")
    today = date.today()
    if crm.expiry_date <= today:
        raise WorkflowError(
            f"CRM {crm.designation} expired on {crm.expiry_date.isoformat()}"
        )
    warn_threshold = today + timedelta(days=settings.crm_expiry_warn_days)
    if crm.expiry_date <= warn_threshold:
        # Not blocking; recorded as advisory in audit (ISO 16700 §6.4)
        record_audit(
            db,
            actor=actor,
            action="crm.expiry_warning",
            target_table="crm",
            target_id=str(crm.id),
            payload={
                "expiry_date": crm.expiry_date.isoformat(),
                "warn_threshold_days": settings.crm_expiry_warn_days,
            },
        )


def _guard_measurement_entry(db: Session, session: CalibrationSession, actor: User) -> None:
    img_count = db.scalar(
        select(SessionImage)
        .where(SessionImage.session_id == session.id)
        .with_only_columns(SessionImage.id)
    )
    if img_count is None:
        raise WorkflowError("At least one image must be uploaded before measurement entry")


def _guard_uncertainty(db: Session, session: CalibrationSession, actor: User) -> None:
    """Both axes must have 3..30 readings before uncertainty calculation."""
    for axis in (MeasurementAxis.X, MeasurementAxis.Y):
        readings = db.scalars(
            select(Measurement).where(
                Measurement.session_id == session.id, Measurement.axis == axis
            )
        ).all()
        n = len(readings)
        if n < settings.min_readings_per_axis:
            raise WorkflowError(
                f"Axis {axis.value} has {n} readings (min {settings.min_readings_per_axis})"
            )
        if n > settings.max_readings_per_axis:
            raise WorkflowError(
                f"Axis {axis.value} has {n} readings (max {settings.max_readings_per_axis})"
            )


def _guard_supervisor_review(db: Session, session: CalibrationSession, actor: User) -> None:
    """Both uncertainty budgets present and supervisor independence enforced."""
    budgets = db.scalars(
        select(UncertaintyBudget).where(UncertaintyBudget.session_id == session.id)
    ).all()
    axes_present = {b.axis for b in budgets}
    if axes_present != {MeasurementAxis.X, MeasurementAxis.Y}:
        raise WorkflowError(
            "Uncertainty budgets for both X and Y axes must be calculated first"
        )
    if session.supervisor_id is None:
        raise WorkflowError("Supervisor must be assigned before review")
    if session.supervisor_id == session.operator_id:
        # Defence in depth - DB also enforces this.
        raise WorkflowError(
            "ISO 17025 §7.7: supervisor must be independent of the operator"
        )


def _guard_certificate(db: Session, session: CalibrationSession, actor: User) -> None:
    if actor.role is not UserRole.QA_OFFICER:
        raise WorkflowError("Only QA Officer can issue a certificate")
    # Must have passed both budgets
    budgets = db.scalars(
        select(UncertaintyBudget).where(UncertaintyBudget.session_id == session.id)
    ).all()
    if not all(b.pass_fail for b in budgets):
        raise WorkflowError(
            "All uncertainty budgets must indicate PASS before certificate issue. "
            "Failures must be addressed via NCR (ISO 17025 §7.10)."
        )


_GUARDS = {
    WorkflowState.CRM_SELECTION:           _guard_crm_selection,
    WorkflowState.IMAGE_ACQUISITION:       _guard_image_acquisition,
    WorkflowState.MEASUREMENT_ENTRY:       _guard_measurement_entry,
    WorkflowState.UNCERTAINTY_CALCULATION: _guard_uncertainty,
    WorkflowState.SUPERVISOR_REVIEW:       _guard_supervisor_review,
    WorkflowState.CERTIFICATE_ISSUED:      _guard_certificate,
}
