import json
from collections.abc import Callable
from dataclasses import asdict, replace
from datetime import UTC, date, datetime, timedelta
from hashlib import sha256
from uuid import UUID, uuid4

from app.core.errors import BizError, ForbiddenError
from app.domain.grants import GrantPolicy, GrantScope, MentorGrant
from app.repositories.audits import AuditEvent, AuditRepository
from app.repositories.grants import (
    GrantCache,
    GrantRepository,
    MentorRelationRecord,
    MentorRelationRepository,
)
from app.services.events import EventService


class GrantService:
    def __init__(
        self,
        *,
        repository: GrantRepository,
        cache: GrantCache,
        audits: AuditRepository,
        now_provider: Callable[[], datetime] | None = None,
    ) -> None:
        self.repository = repository
        self.cache = cache
        self.audits = audits
        self.now_provider = now_provider or (lambda: datetime.now(UTC))

    async def create(
        self,
        *,
        student_id: UUID,
        mentor_id: UUID,
        scopes: frozenset[GrantScope],
        expires_at: datetime | None,
    ) -> MentorGrant:
        now = self.now_provider()
        grant = MentorGrant(
            id=uuid4(),
            student_id=student_id,
            mentor_id=mentor_id,
            scopes=scopes,
            expires_at=expires_at or now + timedelta(days=90),
        )
        await self.repository.save(grant)
        await self.cache.invalidate(mentor_id, student_id)
        await self.audits.append(
            AuditEvent(
                event_type="mentor_grant_created",
                actor_id=student_id,
                target_type="mentor_grant",
                target_id=str(grant.id),
                result="success",
            )
        )
        return grant

    async def revoke(self, grant_id: UUID, student_id: UUID) -> None:
        grant = await self.repository.get(grant_id)
        if grant is None or grant.student_id != student_id:
            raise ForbiddenError("无权撤回该授权")
        revoked = replace(grant, revoked_at=self.now_provider())
        await self.repository.save(revoked)
        await self.cache.invalidate(grant.mentor_id, grant.student_id)
        await self.audits.append(
            AuditEvent(
                event_type="mentor_grant_revoked",
                actor_id=student_id,
                target_type="mentor_grant",
                target_id=str(grant.id),
                result="success",
            )
        )

    async def can_read(self, mentor_id: UUID, student_id: UUID, scope: GrantScope) -> bool:
        now = self.now_provider()
        cached = await self.cache.get(mentor_id, student_id, scope)
        if cached is not None and cached.expires_at > now:
            return cached.allowed
        grant = await self.repository.find_active(mentor_id, student_id)
        allowed = GrantPolicy.can_read(grant, scope, now)
        expires_at = grant.expires_at if grant is not None else now + timedelta(minutes=5)
        await self.cache.set(mentor_id, student_id, scope, allowed, expires_at)
        return allowed


class MentorRelationService:
    def __init__(self, repository: MentorRelationRepository, events: EventService) -> None:
        self.repository = repository
        self.events = events

    async def create(
        self,
        *,
        mentor_id: int,
        student_id: int,
        mentor_role: str,
        access_scopes: list[str],
        valid_from: date,
        valid_to: date | None,
        assigned_by: int,
        data_categories: list[str],
        purpose: str,
        trace_id: str,
        idempotency_key: str | None,
        actor_role: str = "system_admin",
    ) -> MentorRelationRecord:
        request_data = {
            "mentor_id": mentor_id,
            "student_id": student_id,
            "mentor_role": mentor_role,
            "access_scopes": access_scopes,
            "valid_from": valid_from.isoformat(),
            "valid_to": valid_to.isoformat() if valid_to else None,
            "assigned_by": assigned_by,
            "data_categories": data_categories,
            "purpose": purpose,
        }
        request_hash = sha256(
            json.dumps(request_data, ensure_ascii=False, sort_keys=True).encode("utf-8")
        ).hexdigest()
        dedup_key = f"mentor-relation:{idempotency_key}" if idempotency_key else None
        if dedup_key:
            replay = await self.events.get_by_dedup_key(dedup_key)
            if replay is not None:
                if not replay.payload or replay.payload.get("request_hash") != request_hash:
                    raise BizError("IDEMPOTENCY_CONFLICT", "幂等键对应的请求内容不一致", 409)
                relation = await self.repository.get(int(replay.payload["relation_id"]))
                if relation is None:
                    raise BizError("IDEMPOTENCY_CONFLICT", "幂等请求结果不存在", 409)
                return relation
        existing = await self.repository.find_unique(mentor_id, student_id, mentor_role)
        if existing is not None:
            existing_data = {
                "mentor_id": existing.mentor_id,
                "student_id": existing.student_id,
                "mentor_role": existing.mentor_role,
                "access_scopes": existing.access_scopes,
                "valid_from": existing.valid_from.isoformat(),
                "valid_to": existing.valid_to.isoformat() if existing.valid_to else None,
                "assigned_by": existing.assigned_by,
                "data_categories": existing.data_categories,
                "purpose": existing.purpose,
            }
            existing_hash = sha256(
                json.dumps(existing_data, ensure_ascii=False, sort_keys=True).encode("utf-8")
            ).hexdigest()
            if existing_hash != request_hash:
                raise BizError("RELATION_CONFLICT", "导师关系已存在且内容不同", 409)
            return existing
        relation = await self.repository.save(
            MentorRelationRecord(
                mentor_id=mentor_id,
                student_id=student_id,
                mentor_role=mentor_role,
                access_scopes=access_scopes,
                valid_from=valid_from,
                valid_to=valid_to,
                assigned_by=assigned_by,
                data_categories=data_categories,
                purpose=purpose,
            )
        )
        await self.events.record(
            event_type="AUDIT",
            actor_id=assigned_by,
            actor_role=actor_role,
            module_code="M1",
            action_code="MENTOR_RELATION_CREATE",
            biz_type="mentor_relation",
            biz_id=relation.relation_id,
            trace_id=trace_id,
            after_data=self.snapshot(relation),
            payload={"request_hash": request_hash, "relation_id": relation.relation_id},
            dedup_key=dedup_key,
        )
        return relation

    async def list_for(self, user_id: int, role_code: str) -> list[MentorRelationRecord]:
        if role_code in {"system_admin", "admin", "employment_admin"}:
            return await self.repository.list_for()
        return await self.repository.list_for(user_id=user_id, role=role_code)

    async def change_consent(
        self,
        relation_id: int,
        *,
        student_id: int,
        consent_status: str,
        reason: str | None,
        trace_id: str,
    ) -> MentorRelationRecord:
        relation = await self.repository.get(relation_id)
        if relation is None or relation.student_id != student_id:
            raise ForbiddenError("无权修改该导师关系")
        before = self.snapshot(relation)
        major = int(relation.consent_version.split(".", maxsplit=1)[0]) + 1
        relation.consent_version = f"{major}.0"
        relation.consent_status = consent_status
        if consent_status == "REVOKED":
            relation.revoked_at = datetime.now(UTC)
            relation.revoke_reason = reason
        else:
            relation.revoked_at = None
            relation.revoke_reason = None
            relation.granted_at = datetime.now(UTC)
        saved = await self.repository.save(relation)
        await self.events.record(
            event_type="AUDIT",
            actor_id=student_id,
            actor_role="student",
            module_code="M1",
            action_code="MENTOR_CONSENT_CHANGE",
            biz_type="mentor_relation",
            biz_id=relation_id,
            trace_id=trace_id,
            before_data=before,
            after_data=self.snapshot(saved),
            reason=reason,
            from_status=before["consent_status"],
            to_status=consent_status,
        )
        return saved

    async def can_access(
        self, mentor_id: int, student_id: int, scope: str, category: str, on: date
    ) -> bool:
        from app.domain.access import MentorRelationPolicy

        relations = await self.repository.list_for(user_id=mentor_id, role="mentor")
        return any(
            item.student_id == student_id
            and MentorRelationPolicy.can_access(
                status=item.status,
                consent_status=item.consent_status,
                valid_from=item.valid_from,
                valid_to=item.valid_to,
                access_scopes=item.access_scopes,
                data_categories=item.data_categories,
                scope=scope,
                category=category,
                on=on,
            )
            for item in relations
        )

    @staticmethod
    def snapshot(relation: MentorRelationRecord) -> dict:
        data = asdict(relation)
        for key, value in list(data.items()):
            if isinstance(value, (date, datetime)):
                data[key] = value.isoformat()
        return data
