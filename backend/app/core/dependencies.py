from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.errors import ForbiddenError, UnauthorizedError
from app.core.security import (
    InvalidAccessTokenError,
    decode_access_token,
    decode_access_token_claims,
    password_fingerprint,
)
from app.domain.access import AccessContext

_bearer = HTTPBearer(auto_error=False)


async def current_access_context(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> AccessContext:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise UnauthorizedError("请先登录")
    return decode_access_token(
        credentials.credentials,
        secret=request.app.state.settings.jwt_secret,
    )


@dataclass(frozen=True, slots=True)
class CurrentUser:
    user_id: int | UUID
    login_name: str
    real_name: str
    role_code: str
    permissions: tuple[str, ...]


async def current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> CurrentUser:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise UnauthorizedError("请先登录")
    claims = decode_access_token_claims(
        credentials.credentials,
        secret=request.app.state.settings.jwt_secret,
    )
    subject = str(claims["sub"])
    try:
        user_id: int | UUID = int(subject) if subject.isdecimal() else UUID(subject)
    except ValueError as exc:
        raise InvalidAccessTokenError("访问令牌声明无效") from exc
    user = await request.app.state.auth_service.users.get_by_id(user_id)
    if user is None or not user.is_active:
        raise InvalidAccessTokenError("访问令牌无效")
    if claims.get("pwd") != password_fingerprint(user.password_hash):
        raise InvalidAccessTokenError("访问令牌已失效")
    return CurrentUser(
        user_id=user.id,
        login_name=user.identifier,
        real_name=user.real_name or user.identifier,
        role_code=user.role.value,
        permissions=tuple(claims.get("permissions", [])),
    )


def require_mentor_scope(
    scope: str,
    category: str,
) -> Callable:
    async def dependency(
        student_id: int,
        request: Request,
        user: Annotated[CurrentUser, Depends(current_user)],
    ) -> CurrentUser:
        if user.role_code not in {"mentor", "counselor"} or not isinstance(user.user_id, int):
            raise ForbiddenError("当前账号不是导师")
        allowed = await request.app.state.mentor_relation_service.can_access(
            user.user_id,
            student_id,
            scope,
            category,
            date.today(),
        )
        if not allowed:
            raise ForbiddenError("导师关系、授权范围或有效期不满足访问要求")
        return user

    return dependency
