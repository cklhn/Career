from datetime import UTC, datetime

import pytest

from app.core.config import Settings
from app.core.errors import (
    AccountLockedError,
    InvalidCredentialsError,
    InvalidRefreshTokenError,
)
from app.core.security import hash_password
from app.domain.access import Role
from app.models.v1.identity import SysUser
from app.repositories.audits import InMemoryAuditRepository
from app.repositories.users import InMemoryUserRepository, UserRecord, _v1_to_record
from app.services.auth import AuthService


def build_service() -> tuple[AuthService, InMemoryUserRepository]:
    settings = Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://user:pass@localhost/career",
        redis_url="redis://localhost:6379/0",
        jwt_secret="s" * 32,
    )
    users = InMemoryUserRepository()
    users.add(
        UserRecord(
            id=7,
            identifier="20260001",
            password_hash=hash_password("Career!2026"),
            role=Role.student,
            real_name="演示学生",
            recovery_hash=hash_password("2004-01-01"),
        )
    )
    return (
        AuthService(
            users=users,
            audits=InMemoryAuditRepository(),
            settings=settings,
            clock=lambda: datetime(2026, 12, 8, tzinfo=UTC),
        ),
        users,
    )


async def test_five_failures_lock_account_and_success_clears_counter() -> None:
    service, users = build_service()

    for _ in range(5):
        with pytest.raises(InvalidCredentialsError):
            await service.login("20260001", "wrong")

    with pytest.raises(AccountLockedError):
        await service.login("20260001", "Career!2026")

    user = await users.get_by_identifier("20260001")
    assert user is not None
    assert user.failed_login_count == 5
    assert user.locked_until is not None


async def test_password_reset_revokes_every_refresh_session() -> None:
    service, _users = build_service()
    first = await service.login("20260001", "Career!2026")
    second = await service.login("20260001", "Career!2026")

    await service.reset_password(
        identifier="20260001",
        verification_value="2004-01-01",
        new_password="NewCareer!2026",
    )

    with pytest.raises(InvalidRefreshTokenError):
        await service.refresh(first.refresh_token)
    with pytest.raises(InvalidRefreshTokenError):
        await service.refresh(second.refresh_token)
    renewed = await service.login("20260001", "NewCareer!2026")
    assert renewed.access_token


async def test_password_reset_rejects_public_login_identifier_as_verification() -> None:
    service, _users = build_service()

    with pytest.raises(InvalidCredentialsError):
        await service.reset_password(
            identifier="20260001",
            verification_value="20260001",
            new_password="TakenOver!2026",
        )

    assert (await service.login("20260001", "Career!2026")).access_token


def test_unknown_database_role_never_falls_back_to_admin() -> None:
    model = SysUser(
        user_id=99,
        login_name="bad-role",
        password_hash=hash_password("Password!2026"),
        role_code="TYPO_ADMIN",
        real_name="错误角色",
    )

    assert _v1_to_record(model) is None
