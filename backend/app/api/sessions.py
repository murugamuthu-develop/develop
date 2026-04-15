from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import get_db
from app.core.security import get_current_user, require_roles
from app.models.certificate import Certificate
from app.models.crm import CRM
from app.models.ncr import NCR, NCRStatus
from app.models.session import (
    CalibrationSession,
    Measurement,
    MeasurementAxis,
    SessionImage,
    WorkflowState,
)
from app.models.uncertainty import UncertaintyBudget
from app.models.user import User, UserRole
from app.schemas.session import (
    AssignSupervisorRequest,
    MeasurementBulkRequest,
    NCRCreate,
    NCRClose,
    SelectCRMRequest,
    SessionCreate,
    SessionOut,
    TransitionRequest,
    UncertaintyBudgetOut,
    UncertaintyRequest,
)
from app.services.audit import record_audit
from app.services.storage import upload_bytes
from app.uncertainty import GumInput, calculate_uncertainty
from app.workflow import WorkflowEngine, WorkflowError
from app.pdf.certificate import generate_certificate_pdf

router = APIRouter(prefix="/sessions", tags=["sessions"])


# ---------------------------------------------------------------------------
#  Helpers
# ---------------------------------------------------------------------------
def _load_session(db: Session, session_id: UUID) -> CalibrationSession:
    s = db.get(CalibrationSession, session_id)
    if not s:
        raise HTTPException(404, "Session not found")
    return s


def _engine(db: Session) -> WorkflowEngine:
    return WorkflowEngine(db)


# ---------------------------------------------------------------------------
#  CRUD / listing
# ---------------------------------------------------------------------------
@router.get("", response_model=list[SessionOut])
def list_sessions(
    state: WorkflowState | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    q = select(CalibrationSession).order_by(CalibrationSession.started_at.desc())
    if state:
        q = q.where(CalibrationSession.state == state)
    return db.scalars(q).all()


@router.post("", response_model=SessionOut, status_code=status.HTTP_201_CREATED)
def create_session(
    payload: SessionCreate,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    s = CalibrationSession(
        session_code=payload.session_code,
        instrument_id=payload.instrument_id,
        operator_id=current.id,
        magnification=payload.magnification,
        accelerating_voltage_kv=payload.accelerating_voltage_kv,
        working_distance_mm=payload.working_distance_mm,
        pixel_size_nm=payload.pixel_size_nm,
        state=WorkflowState.CHECK_IN,
    )
    db.add(s)
    db.flush()
    record_audit(
        db, actor=current, action="session.create",
        target_table="calibration_sessions", target_id=str(s.id),
        payload=payload.model_dump(mode="json"),
    )
    db.commit()
    db.refresh(s)
    return s


@router.get("/{session_id}", response_model=SessionOut)
def get_session(
    session_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return _load_session(db, session_id)


# ---------------------------------------------------------------------------
#  Step 2 - select CRM
# ---------------------------------------------------------------------------
@router.post("/{session_id}/crm", response_model=SessionOut)
def select_crm(
    session_id: UUID,
    payload: SelectCRMRequest,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    s = _load_session(db, session_id)
    crm = db.get(CRM, payload.crm_id)
    if not crm:
        raise HTTPException(404, "CRM not found")
    if crm.expiry_date <= date.today():
        raise HTTPException(400, f"CRM {crm.designation} is expired")
    s.crm_id = crm.id
    record_audit(
        db, actor=current, action="session.crm_selected",
        target_table="calibration_sessions", target_id=str(s.id),
        payload={"crm_id": str(crm.id), "designation": crm.designation},
    )
    try:
        _engine(db).transition(s, WorkflowState.CRM_SELECTION, current)
    except WorkflowError as exc:
        raise HTTPException(400, str(exc)) from exc
    db.commit()
    db.refresh(s)
    return s


# ---------------------------------------------------------------------------
#  Step 3 - upload images
# ---------------------------------------------------------------------------
@router.post("/{session_id}/images", response_model=SessionOut)
async def upload_image(
    session_id: UUID,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    s = _load_session(db, session_id)
    if s.state not in {WorkflowState.CRM_SELECTION, WorkflowState.IMAGE_ACQUISITION}:
        raise HTTPException(400, "Cannot upload images in current state")

    payload = await file.read()
    key = f"sessions/{session_id}/images/{uuid4()}-{file.filename}"
    object_uri, sha = upload_bytes(key, payload, file.content_type or "image/png")

    img = SessionImage(
        session_id=s.id,
        filename=file.filename or "image.png",
        object_uri=object_uri,
        sha256=sha,
        captured_at=__import__("datetime").datetime.utcnow(),
        image_metadata={"size": len(payload), "content_type": file.content_type},
    )
    db.add(img)
    db.flush()
    record_audit(
        db, actor=current, action="session.image_upload",
        target_table="session_images", target_id=str(img.id),
        payload={"sha256": sha, "filename": img.filename},
    )

    # Auto-advance from CRM_SELECTION the first time an image is uploaded
    if s.state is WorkflowState.CRM_SELECTION:
        try:
            _engine(db).transition(s, WorkflowState.IMAGE_ACQUISITION, current)
        except WorkflowError as exc:
            raise HTTPException(400, str(exc)) from exc
    db.commit()
    db.refresh(s)
    return s


# ---------------------------------------------------------------------------
#  Step 4 - bulk measurement entry  (3..30 readings per axis)
# ---------------------------------------------------------------------------
@router.post("/{session_id}/measurements", response_model=SessionOut)
def submit_measurements(
    session_id: UUID,
    payload: MeasurementBulkRequest,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    s = _load_session(db, session_id)
    if s.state not in {WorkflowState.IMAGE_ACQUISITION, WorkflowState.MEASUREMENT_ENTRY,
                       WorkflowState.NCR_RAISED}:
        raise HTTPException(400, "Cannot enter measurements in current state")

    # Replace existing measurements for this session
    db.query(Measurement).filter(Measurement.session_id == s.id).delete(
        synchronize_session=False
    )

    for axis_payload in (payload.x, payload.y):
        for idx, val in enumerate(axis_payload.measured_values_nm, start=1):
            ind = (
                axis_payload.indicated_values_nm[idx - 1]
                if axis_payload.indicated_values_nm
                else None
            )
            note = (
                axis_payload.notes[idx - 1]
                if axis_payload.notes
                else None
            )
            db.add(
                Measurement(
                    session_id=s.id,
                    axis=axis_payload.axis,
                    sequence_no=idx,
                    measured_value_nm=val,
                    indicated_value_nm=ind,
                    note=note,
                )
            )
    db.flush()
    record_audit(
        db, actor=current, action="session.measurements_submitted",
        target_table="calibration_sessions", target_id=str(s.id),
        payload={
            "x_n": len(payload.x.measured_values_nm),
            "y_n": len(payload.y.measured_values_nm),
        },
    )

    if s.state is WorkflowState.IMAGE_ACQUISITION:
        try:
            _engine(db).transition(s, WorkflowState.MEASUREMENT_ENTRY, current)
        except WorkflowError as exc:
            raise HTTPException(400, str(exc)) from exc
    db.commit()
    db.refresh(s)
    return s


# ---------------------------------------------------------------------------
#  Step 5 - run GUM calculation for both axes
# ---------------------------------------------------------------------------
@router.post(
    "/{session_id}/uncertainty",
    response_model=list[UncertaintyBudgetOut],
)
def calculate_session_uncertainty(
    session_id: UUID,
    payload: UncertaintyRequest,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    s = _load_session(db, session_id)
    if s.state is not WorkflowState.MEASUREMENT_ENTRY:
        raise HTTPException(
            400, f"Calculation only allowed from MEASUREMENT_ENTRY (now {s.state.value})"
        )
    if not s.crm_id:
        raise HTTPException(400, "Session has no CRM assigned")
    crm = db.get(CRM, s.crm_id)
    if crm is None:
        raise HTTPException(400, "Linked CRM not found")

    # Wipe any prior budget rows
    db.query(UncertaintyBudget).filter(UncertaintyBudget.session_id == s.id).delete(
        synchronize_session=False
    )

    results: list[UncertaintyBudget] = []
    for axis in (MeasurementAxis.X, MeasurementAxis.Y):
        readings = db.scalars(
            select(Measurement)
            .where(Measurement.session_id == s.id, Measurement.axis == axis)
            .order_by(Measurement.sequence_no)
        ).all()
        gum_in = GumInput(
            readings_nm=[float(r.measured_value_nm) for r in readings],
            crm_nominal_nm=float(crm.nominal_pitch_nm),
            u_crm_nm=float(crm.standard_uncertainty_nm),
            u_distortion_nm=float(payload.u_distortion_nm),
            u_drift_nm=float(payload.u_drift_nm),
            u_stage_nm=float(payload.u_stage_nm),
            u_repeatability_extra_nm=float(payload.u_repeatability_extra_nm),
            confidence_level=settings.confidence_level,
            u_crm_expanded_nm=float(crm.standard_uncertainty_nm) * float(crm.coverage_factor_k),
            crm_coverage_factor=float(crm.coverage_factor_k),
        )
        result = calculate_uncertainty(gum_in)

        budget = UncertaintyBudget(
            session_id=s.id,
            axis=axis,
            mean_nm=Decimal(str(result.mean_nm)),
            n_readings=result.n_readings,
            sample_stddev_nm=Decimal(str(result.sample_stddev_nm)),
            type_a_u_nm=Decimal(str(result.type_a_u_nm)),
            type_a_dof=result.type_a_dof,
            u_crm_nm=crm.standard_uncertainty_nm,
            u_repeatability_nm=payload.u_repeatability_extra_nm,
            u_distortion_nm=payload.u_distortion_nm,
            u_drift_nm=payload.u_drift_nm,
            u_stage_nm=payload.u_stage_nm,
            extra_contributions=payload.extra_contributions,
            combined_u_nm=Decimal(str(result.combined_u_nm)),
            effective_dof=Decimal(str(result.effective_dof)),
            coverage_factor_k=Decimal(str(result.coverage_factor_k)),
            expanded_u_nm=Decimal(str(result.expanded_u_nm)),
            relative_expanded_u=Decimal(str(result.relative_expanded_u)),
            deviation_nm=Decimal(str(result.deviation_nm)),
            en_ratio=Decimal(str(result.en_ratio)) if result.en_ratio is not None else None,
            pass_fail=result.pass_fail,
            calculator_version=settings.calculator_version,
        )
        db.add(budget)
        results.append(budget)

    db.flush()
    record_audit(
        db, actor=current, action="session.uncertainty_calculated",
        target_table="calibration_sessions", target_id=str(s.id),
        payload={
            "axes": [
                {"axis": b.axis.value, "U_nm": float(b.expanded_u_nm), "pass": b.pass_fail}
                for b in results
            ]
        },
    )
    try:
        _engine(db).transition(s, WorkflowState.UNCERTAINTY_CALCULATION, current)
    except WorkflowError as exc:
        raise HTTPException(400, str(exc)) from exc
    db.commit()
    for b in results:
        db.refresh(b)
    return results


@router.get("/{session_id}/uncertainty", response_model=list[UncertaintyBudgetOut])
def get_uncertainty(
    session_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return db.scalars(
        select(UncertaintyBudget).where(UncertaintyBudget.session_id == session_id)
    ).all()


# ---------------------------------------------------------------------------
#  Step 6 - assign supervisor & request review
# ---------------------------------------------------------------------------
@router.post("/{session_id}/supervisor", response_model=SessionOut)
def assign_supervisor(
    session_id: UUID,
    payload: AssignSupervisorRequest,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    s = _load_session(db, session_id)
    sup = db.get(User, payload.supervisor_id)
    if not sup or sup.role is not UserRole.SUPERVISOR:
        raise HTTPException(400, "Assigned user is not a SUPERVISOR")
    if sup.id == s.operator_id:
        raise HTTPException(400, "Supervisor must differ from operator (ISO 17025 §7.7)")
    s.supervisor_id = sup.id
    record_audit(
        db, actor=current, action="session.supervisor_assigned",
        target_table="calibration_sessions", target_id=str(s.id),
        payload={"supervisor_id": str(sup.id)},
    )
    try:
        _engine(db).transition(s, WorkflowState.SUPERVISOR_REVIEW, current)
    except WorkflowError as exc:
        raise HTTPException(400, str(exc)) from exc
    db.commit()
    db.refresh(s)
    return s


# ---------------------------------------------------------------------------
#  Step 7 - issue certificate (QA Officer)
# ---------------------------------------------------------------------------
@router.post(
    "/{session_id}/certificate",
    dependencies=[Depends(require_roles(UserRole.QA_OFFICER))],
)
def issue_certificate(
    session_id: UUID,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    s = _load_session(db, session_id)
    if s.state is not WorkflowState.SUPERVISOR_REVIEW:
        raise HTTPException(400, "Session must be in SUPERVISOR_REVIEW")

    if db.scalar(select(Certificate).where(Certificate.session_id == s.id)):
        raise HTTPException(409, "Certificate already issued for this session")

    # Generate PDF + persist
    pdf_bytes, cert_number = generate_certificate_pdf(db, s, issued_by=current)
    key = f"certificates/{cert_number}.pdf"
    uri, sha = upload_bytes(key, pdf_bytes, "application/pdf")

    cert = Certificate(
        session_id=s.id,
        certificate_number=cert_number,
        issued_by=current.id,
        valid_until=date.today() + timedelta(days=settings.certificate_validity_months * 30),
        pdf_object_uri=uri,
        pdf_sha256=sha,
    )
    db.add(cert)
    db.flush()
    record_audit(
        db, actor=current, action="certificate.issue",
        target_table="certificates", target_id=str(cert.id),
        payload={"sha256": sha, "certificate_number": cert_number},
    )
    try:
        _engine(db).transition(s, WorkflowState.CERTIFICATE_ISSUED, current)
    except WorkflowError as exc:
        raise HTTPException(400, str(exc)) from exc
    s.completed_at = __import__("datetime").datetime.utcnow()
    db.commit()
    db.refresh(cert)
    return {
        "certificate_id": str(cert.id),
        "certificate_number": cert.certificate_number,
        "pdf_object_uri": cert.pdf_object_uri,
        "pdf_sha256": cert.pdf_sha256,
        "valid_until": cert.valid_until.isoformat(),
    }


# ---------------------------------------------------------------------------
#  Generic transition (cancel etc.)
# ---------------------------------------------------------------------------
@router.post("/{session_id}/transition", response_model=SessionOut)
def transition(
    session_id: UUID,
    payload: TransitionRequest,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    s = _load_session(db, session_id)
    try:
        _engine(db).transition(s, payload.target_state, current, note=payload.note)
    except WorkflowError as exc:
        raise HTTPException(400, str(exc)) from exc
    db.commit()
    db.refresh(s)
    return s


# ---------------------------------------------------------------------------
#  NCR endpoints
# ---------------------------------------------------------------------------
@router.post("/{session_id}/ncr", response_model=SessionOut)
def raise_ncr(
    session_id: UUID,
    payload: NCRCreate,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    s = _load_session(db, session_id)
    ncr = NCR(session_id=s.id, raised_by=current.id, description=payload.description)
    db.add(ncr)
    db.flush()
    record_audit(
        db, actor=current, action="ncr.raise",
        target_table="ncrs", target_id=str(ncr.id),
        payload={"description": payload.description},
    )
    try:
        _engine(db).transition(s, WorkflowState.NCR_RAISED, current)
    except WorkflowError as exc:
        raise HTTPException(400, str(exc)) from exc
    db.commit()
    db.refresh(s)
    return s


@router.post("/{session_id}/ncr/{ncr_id}/close", response_model=SessionOut)
def close_ncr(
    session_id: UUID,
    ncr_id: UUID,
    payload: NCRClose,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    s = _load_session(db, session_id)
    ncr = db.get(NCR, ncr_id)
    if not ncr or ncr.session_id != s.id:
        raise HTTPException(404, "NCR not found")
    if ncr.status is NCRStatus.CLOSED:
        raise HTTPException(400, "NCR already closed")
    ncr.root_cause = payload.root_cause
    ncr.corrective_action = payload.corrective_action
    ncr.closed_by = current.id
    ncr.closed_at = __import__("datetime").datetime.utcnow()
    ncr.status = NCRStatus.CLOSED
    record_audit(
        db, actor=current, action="ncr.close",
        target_table="ncrs", target_id=str(ncr.id),
        payload=payload.model_dump(),
    )
    # Resume to MEASUREMENT_ENTRY for re-work
    try:
        _engine(db).transition(s, WorkflowState.MEASUREMENT_ENTRY, current,
                               note=f"NCR {ncr_id} resolved")
    except WorkflowError as exc:
        raise HTTPException(400, str(exc)) from exc
    db.commit()
    db.refresh(s)
    return s
