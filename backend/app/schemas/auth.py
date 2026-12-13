"""Pydantic-схемы аутентификации и профиля."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.core.security import validate_password_policy


class RegisterIn(BaseModel):
    email: EmailStr
    name: str = Field(min_length=1, max_length=50)
    # Сложность пароля проверяется валидатором ниже (русские сообщения)
    password: str = Field(max_length=128)

    @field_validator("email")
    @classmethod
    def _lower_email(cls, v: str) -> str:
        return v.strip().lower()

    @field_validator("name")
    @classmethod
    def _strip_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Имя или псевдоним не может быть пустым.")
        return v

    @field_validator("password")
    @classmethod
    def _password_complexity(cls, v: str) -> str:
        error = validate_password_policy(v)
        if error:
            raise ValueError(error)
        return v


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def _lower_email(cls, v: str) -> str:
        return v.strip().lower()


class ChangePasswordIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(max_length=128)

    @field_validator("new_password")
    @classmethod
    def _password_complexity(cls, v: str) -> str:
        error = validate_password_policy(v)
        if error:
            raise ValueError(error)
        return v


class UserOut(BaseModel):
    id: int
    email: EmailStr
    name: str
    role: str
    is_blocked: bool
    is_onboarded: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class AuthResult(BaseModel):
    """Ответ после регистрации/входа (куки уже установлены)."""

    user: UserOut
    message: str = "ok"


class CsrfOut(BaseModel):
    token: str
