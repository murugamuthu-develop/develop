from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import (
    create_access_token,
    get_current_user,
    hash_password,
    require_roles,
    verify_password,
)
from app.models.user import User, UserRole
from app.schemas.auth import TokenResponse, UserCreate, UserOut
from app.services.audit import record_audit

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
def login(
    form: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    user = db.scalar(select(User).where(User.username == form.username))
    if user is None or not verify_password(form.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
        )
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "User disabled")

    record_audit(db, actor=user, action="auth.login")
    db.commit()

    token = create_access_token(str(user.id), user.role.value)
    return TokenResponse(
        access_token=token,
        role=user.role,
        user_id=str(user.id),
        full_name=user.full_name,
    )


@router.post(
    "/users",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_roles(UserRole.QA_OFFICER))],
)
def create_user(
    payload: UserCreate,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    if db.scalar(select(User).where(User.username == payload.username)):
        raise HTTPException(409, "Username already exists")
    user = User(
        username=payload.username,
        full_name=payload.full_name,
        email=payload.email,
        password_hash=hash_password(payload.password),
        role=payload.role,
        qualification_ref=payload.qualification_ref,
    )
    db.add(user)
    db.flush()
    record_audit(
        db,
        actor=current,
        action="user.create",
        target_table="users",
        target_id=str(user.id),
        payload={"role": user.role.value},
    )
    db.commit()
    db.refresh(user)
    return UserOut(
        id=str(user.id),
        username=user.username,
        full_name=user.full_name,
        email=user.email,
        role=user.role,
        qualification_ref=user.qualification_ref,
        is_active=user.is_active,
    )


@router.get("/me", response_model=UserOut)
def me(current: User = Depends(get_current_user)):
    return UserOut(
        id=str(current.id),
        username=current.username,
        full_name=current.full_name,
        email=current.email,
        role=current.role,
        qualification_ref=current.qualification_ref,
        is_active=current.is_active,
    )
