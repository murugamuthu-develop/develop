from __future__ import annotations

from pydantic import BaseModel, EmailStr, Field

from app.models.user import UserRole


class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: UserRole
    user_id: str
    full_name: str


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    full_name: str = Field(min_length=2, max_length=128)
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    role: UserRole
    qualification_ref: str | None = None


class UserOut(BaseModel):
    id: str
    username: str
    full_name: str
    email: EmailStr
    role: UserRole
    qualification_ref: str | None
    is_active: bool

    class Config:
        from_attributes = True
