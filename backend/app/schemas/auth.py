from typing import Literal

from pydantic import BaseModel, Field

from app.domain.access import Role


class LoginRequest(BaseModel):
    identifier: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class RegisterRequest(BaseModel):
    role: Literal["student", "mentor"]
    identifier: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9_.-]+$")
    real_name: str = Field(min_length=2, max_length=32)
    password: str = Field(min_length=8, max_length=128)
    verification_value: str = Field(min_length=4, max_length=128)
    college_code: str | None = Field(default="CS", max_length=64)
    major_code: str | None = Field(default="SE", max_length=64)
    grade_level: str | None = Field(default="大一", max_length=16)
    department: str | None = Field(default=None, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=32)


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    role: Role
    permissions: list[str] = Field(default_factory=list)


class PasswordResetRequest(BaseModel):
    identifier: str = Field(min_length=1, max_length=64)
    verification_value: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=256)


class CurrentUserResponse(BaseModel):
    user_id: int
    login_name: str
    real_name: str
    role_code: str
    permissions: list[str]
