from __future__ import annotations

from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import get_current_user, require_roles
from app.models.crm import CRM
from app.models.user import User, UserRole
from app.schemas.crm import CRMCreate, CRMOut
from app.services.audit import record_audit

router = APIRouter(prefix="/crm", tags=["crm"])


@router.get("", response_model=list[CRMOut])
def list_crm(
    only_valid: bool = False,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    q = select(CRM).order_by(CRM.designation)
    if only_valid:
        q = q.where(CRM.expiry_date > date.today())
    return db.scalars(q).all()


@router.post(
    "",
    response_model=CRMOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_roles(UserRole.QA_OFFICER))],
)
def register_crm(
    payload: CRMCreate,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    if db.scalar(select(CRM).where(CRM.designation == payload.designation)):
        raise HTTPException(409, "CRM designation already exists")
    crm = CRM(**payload.model_dump())
    db.add(crm)
    db.flush()
    record_audit(
        db,
        actor=current,
        action="crm.create",
        target_table="crm",
        target_id=str(crm.id),
        payload=payload.model_dump(mode="json"),
    )
    db.commit()
    db.refresh(crm)
    return crm


@router.get("/{crm_id}", response_model=CRMOut)
def get_crm(
    crm_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    crm = db.get(CRM, crm_id)
    if not crm:
        raise HTTPException(404, "CRM not found")
    return crm
