from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import get_current_user, require_roles
from app.models.instrument import Instrument
from app.models.user import User, UserRole
from app.schemas.instrument import InstrumentCreate, InstrumentOut
from app.services.audit import record_audit

router = APIRouter(prefix="/instruments", tags=["instruments"])


@router.get("", response_model=list[InstrumentOut])
def list_instruments(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return db.scalars(select(Instrument).order_by(Instrument.asset_tag)).all()


@router.post(
    "",
    response_model=InstrumentOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_roles(UserRole.QA_OFFICER, UserRole.SUPERVISOR))],
)
def create_instrument(
    payload: InstrumentCreate,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    if db.scalar(select(Instrument).where(Instrument.asset_tag == payload.asset_tag)):
        raise HTTPException(409, "Asset tag already in use")
    inst = Instrument(**payload.model_dump())
    db.add(inst)
    db.flush()
    record_audit(
        db,
        actor=current,
        action="instrument.create",
        target_table="instruments",
        target_id=str(inst.id),
        payload=payload.model_dump(mode="json"),
    )
    db.commit()
    db.refresh(inst)
    return inst


@router.get("/{instrument_id}", response_model=InstrumentOut)
def get_instrument(
    instrument_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    inst = db.get(Instrument, instrument_id)
    if not inst:
        raise HTTPException(404, "Instrument not found")
    return inst
