from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from secrets import token_urlsafe

from app.core.config import Settings
from app.core.errors import (
    AccountLockedError,
    BizError,
    ForbiddenError,
    InvalidCredentialsError,
    InvalidRefreshTokenError,
)
from app.core.security import create_access_token, hash_password, verify_password
from app.domain.access import Role
from app.repositories.audits import AuditEvent, AuditRepository
from app.repositories.profiles import V1StudentProfileRecord
from app.repositories.users import RefreshSession, UserRecord, UserRepository
from app.schemas.auth import TokenPair
from app.services.events import EventService

ROLE_PERMISSIONS: dict[str, list[str]] = {
    "student": ["PROFILE_SELF_READ", "PROFILE_SELF_WRITE"],
    "mentor": ["STUDENT_AUTHORIZED_READ", "MENTOR_COMMENT_WRITE"],
    "counselor": ["STUDENT_AUTHORIZED_READ", "MENTOR_COMMENT_WRITE"],
    "employment_admin": ["DASHBOARD_READ", "OUTCOME_MANAGE"],
    "system_admin": ["SYSTEM_CONFIG_MANAGE", "AUDIT_READ"],
    "admin": ["SYSTEM_CONFIG_MANAGE", "AUDIT_READ"],
}


def permissions_for_role(role) -> list[str]:
    return list(ROLE_PERMISSIONS.get(role.value, []))


class AuthService:
    def __init__(
        self,
        *,
        users: UserRepository,
        audits: AuditRepository | None,
        settings: Settings,
        clock: Callable[[], datetime] | None = None,
        events: EventService | None = None,
        profiles=None,
    ) -> None:
        self.users = users
        self.audits = audits
        self.settings = settings
        self.clock = clock or (lambda: datetime.now(UTC))
        self.events = events
        self.profiles = profiles

    async def register(
        self,
        *,
        role: str,
        identifier: str,
        real_name: str,
        password: str,
        verification_value: str,
        college_code: str | None = None,
        major_code: str | None = None,
        grade_level: str | None = None,
        department: str | None = None,
        trace_id: str | None = None,
    ) -> TokenPair:
        if role not in {"student", "mentor"}:
            raise ForbiddenError("仅支持学生与导师自助注册")
        clean_id = identifier.strip()
        clean_name = real_name.strip()
        if not any(ch.isalpha() for ch in password) or not any(ch.isdigit() for ch in password):
            raise BizError("WEAK_PASSWORD", "密码长度至少 8 位且须同时包含字母和数字", 422)
        if await self.users.get_by_identifier(clean_id) is not None:
            raise BizError("ACCOUNT_EXISTS", "该学号或工号已注册，请直接登录", 409)

        now = self.clock()
        user_role = Role.student if role == "student" else Role.mentor
        user = UserRecord(
            id=0,
            identifier=clean_id,
            password_hash=hash_password(password),
            role=user_role,
            real_name=clean_name,
            employee_no=clean_id if user_role == Role.mentor else None,
            department=department.strip() if department else None,
            account_status="ACTIVE",
            last_login_at=now,
            recovery_hash=hash_password(verification_value.strip()),
        )
        await self.users.save(user)

        if user_role == Role.student and self.profiles is not None and isinstance(user.id, int):
            await self.profiles.save(
                V1StudentProfileRecord(
                    student_id=user.id,
                    student_no=clean_id,
                    cohort_year=now.year,
                    college_code=college_code.strip() if college_code and college_code.strip() else None,
                    major_code=major_code.strip() if major_code and major_code.strip() else None,
                    grade_level=grade_level.strip() if grade_level and grade_level.strip() else None,
                    available_hours=10.0,
                )
            )

        if self.events is not None:
            await self.events.record(
                event_type="AUDIT",
                actor_id=user.id if isinstance(user.id, int) else None,
                actor_role=user.role.value,
                module_code="M1",
                action_code="USER_REGISTER",
                biz_type="sys_user",
                biz_id=user.id if isinstance(user.id, int) else None,
                trace_id=trace_id,
                after_data={"login_name": user.identifier, "role": user.role.value},
            )
        return await self._issue_pair(user, now)

    async def login(self, identifier: str, password: str) -> TokenPair:
        now = self.clock()
        user = await self.users.get_by_identifier(identifier)
        if user is not None and user.locked_until is not None and user.locked_until > now:
            raise AccountLockedError()

        if user is None or not user.is_active or not verify_password(password, user.password_hash):
            if user is not None and user.is_active:
                user.failed_login_count += 1
                if user.failed_login_count >= 5:
                    user.locked_until = now + timedelta(minutes=15)
                await self.users.save(user)
            raise InvalidCredentialsError()

        user.failed_login_count = 0
        user.locked_until = None
        user.last_login_at = now
        await self.users.save(user)
        tokens = await self._issue_pair(user, now)
        if self.audits is not None:
            await self.audits.append(
                AuditEvent(
                    event_type="login_success",
                    actor_id=user.id,
                    target_type="user",
                    target_id=str(user.id),
                    result="success",
                )
            )
        if self.events is not None:
            await self.events.record(
                event_type="AUDIT",
                actor_id=user.id,
                actor_role=user.role.value,
                module_code="M1",
                action_code="LOGIN_SUCCESS",
                biz_type="sys_user",
                biz_id=user.id if isinstance(user.id, int) else None,
                result="SUCCESS",
            )
        return tokens

    async def refresh(self, refresh_token: str) -> TokenPair:
        now = self.clock()
        session = await self.users.consume_refresh_session(_digest(refresh_token), now)
        if session is None:
            raise InvalidRefreshTokenError()
        user = await self.users.get_by_id(session.user_id)
        if user is None or not user.is_active:
            raise InvalidRefreshTokenError()
        return await self._issue_pair(user, now)

    async def logout(self, refresh_token: str) -> None:
        await self.users.revoke_refresh_session(_digest(refresh_token))

    async def reset_password(
        self,
        *,
        identifier: str,
        verification_value: str,
        new_password: str,
    ) -> None:
        user = await self.users.get_by_identifier(identifier)
        if (
            user is None
            or not user.is_active
            or not user.recovery_hash
            or not verify_password(verification_value, user.recovery_hash)
        ):
            raise InvalidCredentialsError()
        before = {"failed_count": user.failed_login_count, "account_status": user.account_status}
        user.password_hash = hash_password(new_password)
        user.failed_login_count = 0
        user.locked_until = None
        await self.users.save(user)
        await self.users.revoke_all_refresh_sessions(user.id)
        if self.events is not None:
            await self.events.record(
                event_type="AUDIT",
                actor_id=user.id,
                actor_role=user.role.value,
                module_code="M1",
                action_code="PASSWORD_RESET",
                biz_type="sys_user",
                biz_id=user.id if isinstance(user.id, int) else None,
                before_data=before,
                after_data={"failed_count": 0, "account_status": user.account_status},
            )

    async def _issue_pair(self, user: UserRecord, now: datetime) -> TokenPair:
        access_token = create_access_token(
            user_id=user.id,
            role=user.role,
            secret=self.settings.jwt_secret,
            expires_delta=timedelta(minutes=self.settings.jwt_access_minutes),
            permissions=permissions_for_role(user.role),
            password_hash=user.password_hash,
        )
        refresh_token = token_urlsafe(48)
        await self.users.save_refresh_session(
            RefreshSession(
                digest=_digest(refresh_token),
                user_id=user.id,
                expires_at=now + timedelta(days=7),
            )
        )
        return TokenPair(
            access_token=access_token,
            refresh_token=refresh_token,
            role=user.role,
            permissions=permissions_for_role(user.role),
        )


def _digest(token: str) -> str:
    return sha256(token.encode("utf-8")).hexdigest()
