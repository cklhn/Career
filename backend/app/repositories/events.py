from dataclasses import dataclass, field, fields
from datetime import UTC, datetime
from typing import Any, Protocol

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.v1.growth import SysEvent


@dataclass(slots=True)
class EventRecord:
    event_type: str
    action_code: str
    user_id: int | None = None
    actor_id: int | None = None
    actor_role: str | None = None
    module_code: str | None = None
    biz_type: str | None = None
    biz_id: int | None = None
    title: str | None = None
    content: str | None = None
    payload: dict[str, Any] | None = None
    severity: str | None = None
    result: str = "SUCCESS"
    trace_id: str | None = None
    ip_address: str | None = None
    user_agent: str | None = None
    dedup_key: str | None = None
    from_status: str | None = None
    to_status: str | None = None
    reason: str | None = None
    before_data: dict[str, Any] | None = None
    after_data: dict[str, Any] | None = None
    status: str = "OPEN"
    related_task_id: int | None = None
    event_id: int | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))


class EventRepository(Protocol):
    async def get_by_dedup_key(self, dedup_key: str) -> EventRecord | None: ...

    async def append(self, event: EventRecord) -> EventRecord: ...

    async def list_recent(self, limit: int = 100) -> list[EventRecord]: ...


class InMemoryEventRepository:
    def __init__(self) -> None:
        self.events: list[EventRecord] = []
        self._by_dedup_key: dict[str, EventRecord] = {}

    async def get_by_dedup_key(self, dedup_key: str) -> EventRecord | None:
        return self._by_dedup_key.get(dedup_key)

    async def append(self, event: EventRecord) -> EventRecord:
        event.event_id = len(self.events) + 1
        self.events.append(event)
        if event.dedup_key:
            self._by_dedup_key[event.dedup_key] = event
        return event

    async def list_recent(self, limit: int = 100) -> list[EventRecord]:
        return list(reversed(self.events[-limit:]))


class SqlAlchemyEventRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_dedup_key(self, dedup_key: str) -> EventRecord | None:
        model = await self.session.scalar(
            select(SysEvent).where(SysEvent.dedup_key == dedup_key)
        )
        return self._to_record(model) if model is not None else None

    async def append(self, event: EventRecord) -> EventRecord:
        model = SysEvent(
            **{
                item.name: getattr(event, item.name)
                for item in fields(event)
                if item.name != "event_id" and getattr(event, item.name) is not None
            }
        )
        self.session.add(model)
        await self.session.commit()
        await self.session.refresh(model)
        return self._to_record(model)

    async def list_recent(self, limit: int = 100) -> list[EventRecord]:
        models = list(
            (
                await self.session.scalars(
                    select(SysEvent).order_by(SysEvent.created_at.desc()).limit(limit)
                )
            ).all()
        )
        return [self._to_record(model) for model in models]

    @staticmethod
    def _to_record(model: SysEvent) -> EventRecord:
        return EventRecord(
            **{
                field_name: getattr(model, field_name)
                for field_name in EventRecord.__dataclass_fields__
            }
        )
