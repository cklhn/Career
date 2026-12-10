from pydantic import BaseModel, Field

from app.domain.access import Role


class LoginRequest(BaseModel):
    identifier: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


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
