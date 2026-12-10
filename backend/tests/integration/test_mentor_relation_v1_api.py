from datetime import date

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.security import hash_password
from app.domain.access import Role
from app.main import create_app
from app.repositories.audits import InMemoryAuditRepository
from app.repositories.events import InMemoryEventRepository
from app.repositories.grants import InMemoryMentorRelationRepository
from app.repositories.users import InMemoryUserRepository, UserRecord
from app.services.auth import AuthService
from app.services.events import EventService
from app.services.grants import MentorRelationService


def build_client() -> tuple[TestClient, InMemoryMentorRelationRepository, EventService]:
    settings = Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://user:pass@localhost/career",
        redis_url="redis://localhost:6379/0",
        jwt_secret="s" * 32,
    )
    users = InMemoryUserRepository()
    for user_id, identifier, password, role in (
        (1, "admin", "Admin!2026", Role.system_admin),
        (7, "20260001", "Career!2026", Role.student),
        (8, "T20260001", "Mentor!2026", Role.mentor),
    ):
        users.add(
            UserRecord(
                id=user_id,
                identifier=identifier,
                password_hash=hash_password(password),
                role=role,
                real_name=identifier,
            )
        )
    events = EventService(InMemoryEventRepository())
    relations = InMemoryMentorRelationRepository()
    app = create_app(settings)
    app.state.auth_service = AuthService(
        users=users,
        audits=InMemoryAuditRepository(),
        settings=settings,
    )
    app.state.event_service = events
    app.state.mentor_relation_service = MentorRelationService(relations, events)
    return TestClient(app), relations, events


def token(client: TestClient, identifier: str, password: str) -> str:
    return client.post(
        "/api/auth/login", json={"identifier": identifier, "password": password}
    ).json()["data"]["access_token"]


def relation_payload() -> dict:
    return {
        "mentor_id": 8,
        "student_id": 7,
        "mentor_role": "CAREER_MENTOR",
        "access_scopes": ["PROFILE_READ", "PLAN_READ"],
        "data_categories": ["PROFILE", "PLAN"],
        "valid_from": date(2026, 12, 8).isoformat(),
        "valid_to": date(2027, 6, 30).isoformat(),
        "purpose": "职业规划指导",
    }


def test_admin_assignment_is_idempotent_and_student_can_revoke_with_version_increment() -> None:
    client, relations, _events = build_client()
    admin = token(client, "admin", "Admin!2026")
    student = token(client, "20260001", "Career!2026")
    headers = {"Authorization": f"Bearer {admin}", "Idempotency-Key": "assign-7-8"}

    first = client.post("/api/mentor-relations", json=relation_payload(), headers=headers)
    replay = client.post("/api/mentor-relations", json=relation_payload(), headers=headers)
    relation_id = first.json()["data"]["relation_id"]
    revoked = client.patch(
        f"/api/mentor-relations/{relation_id}/consent",
        json={"consent_status": "REVOKED", "reason": "暂不需要导师访问"},
        headers={"Authorization": f"Bearer {student}"},
    )

    assert first.status_code == 201
    assert replay.status_code == 201
    assert replay.json()["data"]["relation_id"] == relation_id
    assert len(relations.records) == 1
    assert revoked.json()["data"]["consent_status"] == "REVOKED"
    assert revoked.json()["data"]["consent_version"] == "2.0"


def test_same_idempotency_key_cannot_create_a_different_relation() -> None:
    client, relations, _events = build_client()
    admin = token(client, "admin", "Admin!2026")
    headers = {"Authorization": f"Bearer {admin}", "Idempotency-Key": "same-key"}
    first = client.post("/api/mentor-relations", json=relation_payload(), headers=headers)
    changed = client.post(
        "/api/mentor-relations",
        json={**relation_payload(), "student_id": 99},
        headers=headers,
    )

    assert first.status_code == 201
    assert changed.status_code == 409
    assert changed.json()["code"] == "IDEMPOTENCY_CONFLICT"
    assert len(relations.records) == 1


def test_roles_only_list_their_own_relations() -> None:
    client, _relations, _events = build_client()
    admin = token(client, "admin", "Admin!2026")
    mentor = token(client, "T20260001", "Mentor!2026")
    student = token(client, "20260001", "Career!2026")
    client.post(
        "/api/mentor-relations",
        json=relation_payload(),
        headers={"Authorization": f"Bearer {admin}"},
    )

    mentor_list = client.get(
        "/api/mentor-relations", headers={"Authorization": f"Bearer {mentor}"}
    )
    student_list = client.get(
        "/api/mentor-relations", headers={"Authorization": f"Bearer {student}"}
    )

    assert mentor_list.status_code == student_list.status_code == 200
    assert mentor_list.json()["data"][0]["student_id"] == 7
    assert student_list.json()["data"][0]["mentor_id"] == 8


def test_audit_query_requires_admin_and_never_returns_sensitive_payload() -> None:
    client, _relations, events = build_client()
    admin = token(client, "admin", "Admin!2026")
    mentor = token(client, "T20260001", "Mentor!2026")
    event = events.repository
    event.events.clear()

    client.post(
        "/api/mentor-relations",
        json=relation_payload(),
        headers={"Authorization": f"Bearer {admin}"},
    )
    event.events[-1].payload = {"password": "never-return-this"}
    forbidden = client.get(
        "/api/audit-events", headers={"Authorization": f"Bearer {mentor}"}
    )
    allowed = client.get(
        "/api/audit-events", headers={"Authorization": f"Bearer {admin}"}
    )

    assert forbidden.status_code == 403
    assert allowed.status_code == 200
    assert allowed.json()["data"][0]["action_code"] == "MENTOR_RELATION_CREATE"
    assert "password" not in allowed.text
    assert "never-return-this" not in allowed.text
