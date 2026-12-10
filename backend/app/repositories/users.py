from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.access import Role
from app.models.user import RefreshToken, User
from app.models.v1.growth import SysEvent
from app.models.v1.identity import SysUser


@dataclass(slots=True)
class UserRecord:
    id: int | UUID
    identifier: str
    password_hash: str
    role: Role
    is_active: bool = True
    failed_login_count: int = 0
    locked_until: datetime | None = None
    real_name: str = ""
    employee_no: str | None = None
    account_status: str = "ACTIVE"
    last_login_at: datetime | None = None
    last_login_ip: str | None = None
    recovery_hash: str | None = None
    department: str | None = None


@dataclass(slots=True)
class RefreshSession:
    digest: str
    user_id: int | UUID
    expires_at: datetime
    revoked: bool = False


class UserRepository(Protocol):
    async def get_by_identifier(self, identifier: str) -> UserRecord | None: ...
    async def get_by_id(self, user_id: int | UUID) -> UserRecord | None: ...
    async def save(self, user: UserRecord) -> None: ...
    async def save_refresh_session(self, session: RefreshSession) -> None: ...
    async def consume_refresh_session(
        self, digest: str, now: datetime
    ) -> RefreshSession | None: ...
    async def revoke_refresh_session(self, digest: str) -> None: ...
    async def revoke_all_refresh_sessions(self, user_id: int | UUID) -> None: ...


class InMemoryUserRepository:
    def __init__(self) -> None:
        self._users_by_id: dict[int | UUID, UserRecord] = {}
        self._users_by_identifier: dict[str, UserRecord] = {}
        self._refresh_sessions: dict[str, RefreshSession] = {}

    def add(self, user: UserRecord) -> None:
        if user.id is None or (isinstance(user.id, int) and user.id <= 0):
            next_id = max(
                (uid for uid in self._users_by_id if isinstance(uid, int)),
                default=2000,
            ) + 1
            user.id = next_id
        self._users_by_id[user.id] = user
        self._users_by_identifier[user.identifier] = user

    async def list_users(self) -> list[UserRecord]:
        return list(self._users_by_id.values())

    async def get_by_identifier(self, identifier: str) -> UserRecord | None:
        return self._users_by_identifier.get(identifier)

    async def get_by_id(self, user_id: int | UUID) -> UserRecord | None:
        return self._users_by_id.get(user_id)

    async def save(self, user: UserRecord) -> None:
        self.add(user)

    async def save_refresh_session(self, session: RefreshSession) -> None:
        self._refresh_sessions[session.digest] = session

    async def consume_refresh_session(self, digest: str, now: datetime) -> RefreshSession | None:
        session = self._refresh_sessions.get(digest)
        if session is None or session.revoked or session.expires_at <= now:
            return None
        session.revoked = True
        return session

    async def revoke_refresh_session(self, digest: str) -> None:
        session = self._refresh_sessions.get(digest)
        if session is not None:
            session.revoked = True

    async def revoke_all_refresh_sessions(self, user_id: int | UUID) -> None:
        for session in self._refresh_sessions.values():
            if session.user_id == user_id:
                session.revoked = True


class SqlAlchemyUserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_identifier(self, identifier: str) -> UserRecord | None:
        model = await self.session.scalar(select(User).where(User.identifier == identifier))
        return _to_record(model)

    async def get_by_id(self, user_id: UUID) -> UserRecord | None:
        return _to_record(await self.session.get(User, user_id))

    async def save(self, user: UserRecord) -> None:
        model = await self.session.get(User, user.id)
        if model is None:
            model = User(id=user.id, identifier=user.identifier)
            self.session.add(model)
        model.password_hash = user.password_hash
        model.role = user.role
        model.is_active = user.is_active
        model.failed_login_count = user.failed_login_count
        model.locked_until = user.locked_until
        await self.session.commit()

    async def save_refresh_session(self, session: RefreshSession) -> None:
        self.session.add(
            RefreshToken(
                digest=session.digest,
                user_id=session.user_id,
                expires_at=session.expires_at,
                revoked=session.revoked,
            )
        )
        await self.session.commit()

    async def consume_refresh_session(self, digest: str, now: datetime) -> RefreshSession | None:
        model = await self.session.get(RefreshToken, digest)
        if model is None or model.revoked or model.expires_at <= now:
            return None
        model.revoked = True
        await self.session.commit()
        return RefreshSession(
            digest=model.digest,
            user_id=model.user_id,
            expires_at=model.expires_at,
            revoked=True,
        )

    async def revoke_refresh_session(self, digest: str) -> None:
        model = await self.session.get(RefreshToken, digest)
        if model is not None and not model.revoked:
            model.revoked = True
            await self.session.commit()

    async def revoke_all_refresh_sessions(self, user_id: int | UUID) -> None:
        await self.session.execute(
            update(RefreshToken).where(RefreshToken.user_id == user_id).values(revoked=True)
        )
        await self.session.commit()


class V1SqlAlchemyUserRepository:
    """基于新版 sys_user/sys_event 的账号与刷新会话仓储。"""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_identifier(self, identifier: str) -> UserRecord | None:
        model = await self.session.scalar(
            select(SysUser).where(SysUser.login_name == identifier, SysUser.deleted_at.is_(None))
        )
        return _v1_to_record(model)

    async def get_by_id(self, user_id: int | UUID) -> UserRecord | None:
        if not isinstance(user_id, int):
            return None
        return _v1_to_record(await self.session.get(SysUser, user_id))

    async def list_users(self) -> list[UserRecord]:
        rows = (
            await self.session.scalars(
                select(SysUser)
                .where(SysUser.deleted_at.is_(None))
                .order_by(SysUser.user_id.desc())
            )
        ).all()
        return [rec for row in rows if (rec := _v1_to_record(row)) is not None]

    async def save(self, user: UserRecord) -> None:
        model = (
            await self.session.get(SysUser, user.id)
            if isinstance(user.id, int) and user.id > 0
            else None
        )
        if model is None:
            model = SysUser(
                user_id=user.id if isinstance(user.id, int) and user.id > 0 else None,
                login_name=user.identifier,
                password_hash=user.password_hash,
                role_code=user.role.value.upper(),
                real_name=user.real_name or user.identifier,
            )
            self.session.add(model)
        model.password_hash = user.password_hash
        model.role_code = user.role.value.upper()
        model.real_name = user.real_name or user.identifier
        model.account_status = user.account_status
        model.employee_no = user.employee_no
        model.department = user.department
        model.failed_count = user.failed_login_count
        model.locked_until = user.locked_until
        model.last_login_at = user.last_login_at
        model.last_login_ip = user.last_login_ip
        preferences = dict(model.notification_pref or {})
        if user.recovery_hash:
            preferences["password_recovery_hash"] = user.recovery_hash
        model.notification_pref = preferences or None
        await self.session.flush()
        await self.session.refresh(model)
        user.id = model.user_id

    async def save_refresh_session(self, session: RefreshSession) -> None:
        if not isinstance(session.user_id, int):
            raise TypeError("新版刷新会话只接受整数用户标识")
        self.session.add(
            SysEvent(
                event_type="AUTH",
                user_id=session.user_id,
                actor_id=session.user_id,
                action_code="REFRESH_SESSION",
                biz_type="refresh_token",
                title="刷新令牌会话",
                result="SUCCESS",
                dedup_key=f"refresh:{session.digest}",
                remind_at=session.expires_at,
                status="CLOSED" if session.revoked else "OPEN",
            )
        )
        await self.session.commit()

    async def consume_refresh_session(self, digest: str, now: datetime) -> RefreshSession | None:
        model = await self.session.scalar(
            select(SysEvent)
            .where(
                SysEvent.dedup_key == f"refresh:{digest}",
                SysEvent.status == "OPEN",
            )
            .with_for_update()
        )
        if model is None or model.remind_at is None or model.remind_at <= now:
            return None
        model.status = "CLOSED"
        await self.session.commit()
        return RefreshSession(
            digest=digest,
            user_id=model.user_id,
            expires_at=model.remind_at,
            revoked=True,
        )

    async def revoke_refresh_session(self, digest: str) -> None:
        await self.session.execute(
            update(SysEvent)
            .where(SysEvent.dedup_key == f"refresh:{digest}")
            .values(status="CLOSED")
        )
        await self.session.commit()

    async def revoke_all_refresh_sessions(self, user_id: int | UUID) -> None:
        if not isinstance(user_id, int):
            return
        await self.session.execute(
            update(SysEvent)
            .where(
                SysEvent.user_id == user_id,
                SysEvent.action_code == "REFRESH_SESSION",
                SysEvent.status == "OPEN",
            )
            .values(status="CLOSED")
        )
        await self.session.flush()


def _to_record(model: User | None) -> UserRecord | None:
    if model is None:
        return None
    return UserRecord(
        id=model.id,
        identifier=model.identifier,
        password_hash=model.password_hash,
        role=model.role,
        is_active=model.is_active,
        failed_login_count=model.failed_login_count,
        locked_until=model.locked_until,
    )


def _v1_to_record(model: SysUser | None) -> UserRecord | None:
    if model is None:
        return None
    try:
        role = Role(model.role_code.lower())
    except ValueError:
        return None
    return UserRecord(
        id=model.user_id,
        identifier=model.login_name,
        password_hash=model.password_hash,
        role=role,
        is_active=model.account_status == "ACTIVE" and model.deleted_at is None,
        failed_login_count=model.failed_count,
        locked_until=model.locked_until,
        real_name=model.real_name,
        employee_no=model.employee_no,
        account_status=model.account_status,
        last_login_at=model.last_login_at,
        last_login_ip=model.last_login_ip,
        recovery_hash=(model.notification_pref or {}).get("password_recovery_hash"),
        department=model.department,
    )
