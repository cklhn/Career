from datetime import date, timedelta

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def _client() -> tuple[TestClient, dict[str, dict[str, str]]]:
    client = TestClient(
        create_app(
            Settings(
                _env_file=None,
                database_url="postgresql+asyncpg://u:p@localhost/db",
                redis_url="redis://localhost:6379/0",
                jwt_secret="s" * 32,
            )
        )
    )
    headers = {}
    for role, identifier in {
        "student": "20260001",
        "mentor": "T20260001",
        "admin": "E20260001",
    }.items():
        token = client.post(
            "/api/auth/login", json={"identifier": identifier, "password": "Demo!2026"}
        ).json()["data"]["access_token"]
        headers[role] = {"Authorization": f"Bearer {token}"}
    return client, headers


def test_student_tracks_outcome_stage_and_review() -> None:
    client, headers = _client()
    created = client.post(
        "/api/outcomes",
        headers=headers["student"],
        json={
            "track_type": "JOB",
            "org_name": "演示科技",
            "role_name": "后端工程师",
            "current_stage": "APPLIED",
            "deadline": "2027-03-01",
            "materials": [{"name": "简历", "status": "READY"}],
        },
    )
    track_id = created.json()["data"]["track_id"]
    advanced = client.patch(
        f"/api/outcomes/{track_id}/stage",
        headers=headers["student"],
        json={
            "current_stage": "INTERVIEW",
            "note": "完成一面",
            "review": {"strength": "项目表达", "gap": "算法"},
        },
    )
    listed = client.get("/api/outcomes", headers=headers["student"])
    assert created.status_code == 201
    assert advanced.json()["data"]["current_stage"] == "INTERVIEW"
    assert listed.json()["data"]["items"][0]["events"][-1]["stage"] == "INTERVIEW"


def test_authorized_mentor_views_student_and_adds_comment() -> None:
    client, headers = _client()
    relation = client.post(
        "/api/mentor-relations",
        headers=headers["admin"],
        json={
            "mentor_id": 1002,
            "student_id": 1001,
            "mentor_role": "CAREER_MENTOR",
            "access_scopes": ["PLAN_READ"],
            "data_categories": ["PLAN"],
            "valid_from": date.today().isoformat(),
            "valid_to": (date.today() + timedelta(days=90)).isoformat(),
            "purpose": "职业规划指导",
        },
    )
    relation_id = relation.json()["data"]["relation_id"]
    client.patch(
        f"/api/mentor-relations/{relation_id}/consent",
        headers=headers["student"],
        json={"consent_status": "ACTIVE"},
    )
    students = client.get("/api/mentor/students", headers=headers["mentor"])
    detail = client.get("/api/mentor/students/1001", headers=headers["mentor"])
    appointment = client.post(
        "/api/mentor/students/1001/appointments",
        headers=headers["mentor"],
        json={"scheduled_at": "2026-12-20T10:00:00+08:00", "topic": "规划复盘"},
    )
    assert students.status_code == detail.status_code == appointment.status_code == 200
    assert students.json()["data"]["items"][0]["student_id"] == 1001
    assert appointment.json()["data"]["topic"] == "规划复盘"


def test_admin_dashboard_and_masked_export() -> None:
    client, headers = _client()
    dashboard = client.get("/api/admin/dashboard", headers=headers["admin"])
    exported = client.get("/api/admin/export/students", headers=headers["admin"])
    assert dashboard.status_code == exported.status_code == 200
    assert "users" in dashboard.json()["data"]
    assert exported.json()["data"]["items"][0]["student_no"].startswith("****")
