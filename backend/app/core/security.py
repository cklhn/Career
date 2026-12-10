from datetime import UTC, datetime, timedelta
from hashlib import sha256
from typing import Any
from uuid import UUID

import jwt
from jwt import ExpiredSignatureError, InvalidTokenError
from pwdlib import PasswordHash

from app.core.errors import UnauthorizedError
from app.domain.access import AccessContext, Role

_password_hash = PasswordHash.recommended()


class TokenExpiredError(UnauthorizedError):
    code = "TOKEN_EXPIRED"


class InvalidAccessTokenError(UnauthorizedError):
    code = "INVALID_TOKEN"


def hash_password(password: str) -> str:
    return _password_hash.hash(password)


def verify_password(password: str, encoded: str) -> bool:
    return _password_hash.verify(password, encoded)


def create_access_token(
    *,
    user_id: int | UUID,
    role: Role,
    secret: str,
    expires_delta: timedelta,
    permissions: list[str] | None = None,
    password_hash: str | None = None,
) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "role": role.value,
        "iat": now,
        "exp": now + expires_delta,
        "type": "access",
    }
    if permissions is not None:
        payload["permissions"] = permissions
    if password_hash is not None:
        payload["pwd"] = password_fingerprint(password_hash)
    return jwt.encode(payload, secret, algorithm="HS256")


def decode_access_token(token: str, *, secret: str) -> AccessContext:
    try:
        payload = jwt.decode(token, secret, algorithms=["HS256"])
    except ExpiredSignatureError as exc:
        raise TokenExpiredError("访问令牌已过期") from exc
    except InvalidTokenError as exc:
        raise InvalidAccessTokenError("访问令牌无效") from exc

    if payload.get("type") != "access":
        raise InvalidAccessTokenError("令牌类型无效")
    try:
        subject = str(payload["sub"])
        user_id: int | UUID = int(subject) if subject.isdecimal() else UUID(subject)
        return AccessContext(user_id=user_id, role=Role(payload["role"]))
    except (KeyError, ValueError, TypeError) as exc:
        raise InvalidAccessTokenError("访问令牌声明无效") from exc


def decode_access_token_claims(token: str, *, secret: str) -> dict[str, Any]:
    try:
        payload = jwt.decode(token, secret, algorithms=["HS256"])
    except ExpiredSignatureError as exc:
        raise TokenExpiredError("访问令牌已过期") from exc
    except InvalidTokenError as exc:
        raise InvalidAccessTokenError("访问令牌无效") from exc
    if payload.get("type") != "access" or "sub" not in payload or "role" not in payload:
        raise InvalidAccessTokenError("访问令牌声明无效")
    return payload


def password_fingerprint(password_hash: str) -> str:
    return sha256(password_hash.encode("utf-8")).hexdigest()[:16]
