from app.repositories.events import InMemoryEventRepository
from app.services.events import EventService


async def test_event_service_preserves_trace_and_state_snapshots() -> None:
    repository = InMemoryEventRepository()
    service = EventService(repository)

    event = await service.record(
        event_type="AUDIT",
        actor_id=7,
        actor_role="STUDENT",
        module_code="M1",
        action_code="PROFILE_UPDATE",
        biz_type="student_profile",
        biz_id=7,
        trace_id="trace-123",
        before_data={"major_code": "SE"},
        after_data={"major_code": "AI"},
        dedup_key="profile-7-v2",
    )

    assert event.trace_id == "trace-123"
    assert event.before_data == {"major_code": "SE"}
    assert event.after_data == {"major_code": "AI"}
    assert repository.events == [event]


async def test_event_service_deduplicates_replayed_business_event() -> None:
    repository = InMemoryEventRepository()
    service = EventService(repository)

    first = await service.record(
        event_type="BUSINESS",
        action_code="CONSENT_CHANGE",
        dedup_key="consent-request-1",
    )
    replayed = await service.record(
        event_type="BUSINESS",
        action_code="CONSENT_CHANGE",
        dedup_key="consent-request-1",
    )

    assert replayed is first
    assert len(repository.events) == 1
