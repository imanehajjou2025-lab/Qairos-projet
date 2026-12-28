import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.models import Role, SizeBand
from app.security import PASSWORD_MIN_LENGTH


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"  # noqa: S105
    expires_in: int


class OrganizationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    created_at: datetime
    sector: str | None = None
    country: str | None = None
    size_band: SizeBand | None = None
    scope_description: str | None = None
    profile: dict[str, Any] = Field(default_factory=dict)


class OrganizationUpdate(BaseModel):
    """Modification partielle : seuls les champs fournis changent."""

    name: str | None = Field(default=None, min_length=2, max_length=200)
    sector: str | None = Field(default=None, max_length=100)
    country: str | None = Field(
        default=None, pattern=r"^[A-Z]{2}$", description="ISO 3166-1 alpha-2"
    )
    size_band: SizeBand | None = None
    scope_description: str | None = Field(default=None, max_length=4000)
    profile: dict[str, Any] | None = None


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    org_id: uuid.UUID
    email: EmailStr
    full_name: str
    role: Role
    is_active: bool
    last_login_at: datetime | None = None
    created_at: datetime


class MeOut(UserOut):
    organization: OrganizationOut
    is_consultant: bool = False
    is_platform_admin: bool = False
    permissions: list[str] = Field(default_factory=list)


def _normalize_email(value: str) -> str:
    return value.strip().lower()


class UserCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=200)
    role: Role
    # Obligatoire pour un compte humain ; ignoré pour un compte de service (jeton dédié).
    password: str | None = Field(default=None, min_length=PASSWORD_MIN_LENGTH, max_length=256)

    _email = field_validator("email")(_normalize_email)

    @model_validator(mode="after")
    def _password_required_for_humans(self) -> "UserCreate":
        if self.role != Role.AI_SERVICE and self.password is None:
            raise ValueError("Mot de passe requis pour un compte utilisateur")
        return self


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    role: Role | None = None
    is_active: bool | None = None
    password: str | None = Field(default=None, min_length=PASSWORD_MIN_LENGTH, max_length=256)


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID | None
    action: str
    entity_type: str | None
    entity_id: uuid.UUID | None
    payload: dict[str, Any]
    ip: str | None
    created_at: datetime

    @field_validator("ip", mode="before")
    @classmethod
    def _ip_to_str(cls, value: object) -> str | None:
        return None if value is None else str(value)
