from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.security import hash_password
from app.domain.access import Role
from app.main import create_app
from app.repositories.audits import InMemoryAuditRepository
from app.repositories.events import InMemoryEventRepository
from app.repositories.profiles import InMemoryV1ProfileRepository, V1StudentProfileRecord
from app.repositories.users import InMemoryUserRepository, UserRecord
from app.services.auth import AuthService
from app.services.events import EventService
from app.services.profiles import StudentProfileService


def build_client() -> tuple[TestClient, InMemoryEventRepository]:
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
        )
    )
    users.add(
        UserRecord(
            id=8,
            identifier="T20260001",
            password_hash=hash_password("Mentor!2026"),
            role=Role.mentor,
            real_name="演示导师",
        )
    )
    profiles = InMemoryV1ProfileRepository()
    profiles.add(V1StudentProfileRecord(student_id=7, student_no="20260001", cohort_year=2026))
    event_repository = InMemoryEventRepository()
    app = create_app(settings)
    app.state.auth_service = AuthService(
        users=users,
        audits=InMemoryAuditRepository(),
        settings=settings,
    )
    app.state.student_profile_service = StudentProfileService(
        profiles,
        EventService(event_repository),
    )
    return TestClient(app), event_repository


def token_for(client: TestClient, identifier: str, password: str) -> str:
    response = client.post(
        "/api/auth/login",
        json={"identifier": identifier, "password": password},
    )
    return response.json()["data"]["access_token"]


def test_student_reads_and_updates_json_profile_with_version_and_completeness() -> None:
    client, _events = build_client()
    token = token_for(client, "20260001", "Career!2026")
    headers = {"Authorization": f"Bearer {token}"}
    payload = {
        "college_code": "CS",
        "major_code": "SE",
        "grade_level": "大二",
        "degree_level": "BACHELOR",
        "gpa_value": 3.72,
        "gpa_scale": 4.0,
        "available_hours": 12.5,
        "constraints": {"preferred_cities": ["上海"], "mobility": "LIMITED"},
        "experiences": [{"type": "PROJECT", "name": "职业规划系统"}],
        "skills": [{"name": "Python", "level": 3}],
        "career_preference": {"industries": ["软件与信息服务"]},
        "self_reflection": "希望提升工程实践能力",
        "contact_visibility": "MASKED",
        "consent_status": "GRANTED",
    }

    first = client.put("/api/students/me/profile", json=payload, headers=headers)
    second = client.put(
        "/api/students/me/profile",
        json={**payload, "available_hours": 10},
        headers=headers,
    )
    loaded = client.get("/api/students/me/profile", headers=headers)

    assert first.status_code == second.status_code == loaded.status_code == 200
    assert first.json()["data"]["content_version"] == 2
    assert second.json()["data"]["content_version"] == 3
    assert loaded.json()["data"]["available_hours"] == 10
    assert loaded.json()["data"]["constraints"] == payload["constraints"]
    assert loaded.json()["data"]["skills"] == payload["skills"]
    assert loaded.json()["data"]["profile_completeness"] > 0
    assert loaded.json()["data"]["updated_at"]


def test_mentor_cannot_use_student_self_profile_endpoint() -> None:
    client, _events = build_client()
    mentor_token = token_for(client, "T20260001", "Mentor!2026")

    response = client.get(
        "/api/students/me/profile",
        headers={"Authorization": f"Bearer {mentor_token}"},
    )

    assert response.status_code == 403
    assert response.json()["code"] == "FORBIDDEN"


def test_profile_update_writes_traceable_before_and_after_snapshot() -> None:
    client, events = build_client()
    token = token_for(client, "20260001", "Career!2026")

    response = client.put(
        "/api/students/me/profile",
        json={"major_code": "AI", "available_hours": 8},
        headers={"Authorization": f"Bearer {token}", "X-Trace-Id": "profile-trace-1"},
    )

    assert response.status_code == 200
    event = events.events[-1]
    assert event.action_code == "PROFILE_UPDATE"
    assert event.trace_id == "profile-trace-1"
    assert event.before_data["content_version"] == 1
    assert event.after_data["content_version"] == 2
    assert event.after_data["major_code"] == "AI"


def test_optional_profile_value_can_be_cleared_and_invalid_gpa_is_rejected_safely() -> None:
    client, _events = build_client()
    token = token_for(client, "20260001", "Career!2026")
    headers = {"Authorization": f"Bearer {token}"}
    client.put(
        "/api/students/me/profile",
        json={"self_reflection": "准备清空"},
        headers=headers,
    )

    cleared = client.put(
        "/api/students/me/profile",
        json={"self_reflection": None},
        headers=headers,
    )
    invalid = client.put(
        "/api/students/me/profile",
        json={"gpa_value": 4.5, "gpa_scale": 4.0},
        headers=headers,
    )

    assert cleared.status_code == 200
    assert cleared.json()["data"]["self_reflection"] is None
    assert invalid.status_code == 422
    assert invalid.json()["code"] == "VALIDATION_422"
