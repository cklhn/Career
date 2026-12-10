from typing import Any

from app.repositories.events import EventRecord, EventRepository


class EventService:
    def __init__(self, repository: EventRepository) -> None:
        self.repository = repository

    async def record(
        self,
        *,
        event_type: str,
        action_code: str,
        user_id: int | None = None,
        actor_id: int | None = None,
        actor_role: str | None = None,
        module_code: str | None = None,
        biz_type: str | None = None,
        biz_id: int | None = None,
        title: str | None = None,
        content: str | None = None,
        payload: dict[str, Any] | None = None,
        severity: str | None = None,
        result: str = "SUCCESS",
        trace_id: str | None = None,
        ip_address: str | None = None,
        user_agent: str | None = None,
        dedup_key: str | None = None,
        from_status: str | None = None,
        to_status: str | None = None,
        reason: str | None = None,
        before_data: dict[str, Any] | None = None,
        after_data: dict[str, Any] | None = None,
        status: str = "OPEN",
        related_task_id: int | None = None,
    ) -> EventRecord:
        if dedup_key:
            existing = await self.repository.get_by_dedup_key(dedup_key)
            if existing is not None:
                return existing

        return await self.repository.append(
            EventRecord(
                event_type=event_type,
                action_code=action_code,
                user_id=user_id,
                actor_id=actor_id,
                actor_role=actor_role,
                module_code=module_code,
                biz_type=biz_type,
                biz_id=biz_id,
                title=title,
                content=content,
                payload=payload,
                severity=severity,
                result=result,
                trace_id=trace_id,
                ip_address=ip_address,
                user_agent=user_agent,
                dedup_key=dedup_key,
                from_status=from_status,
                to_status=to_status,
                reason=reason,
                before_data=before_data,
                after_data=after_data,
                status=status,
                related_task_id=related_task_id,
            )
        )

    async def list_recent(self, limit: int = 100) -> list[EventRecord]:
        return await self.repository.list_recent(limit)

    async def get_by_dedup_key(self, dedup_key: str) -> EventRecord | None:
        return await self.repository.get_by_dedup_key(dedup_key)
