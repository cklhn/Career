from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def build_client() -> TestClient:
    app = create_app(
        Settings(
            _env_file=None,
            database_url="postgresql+asyncpg://user:pass@localhost/career",
            redis_url="redis://localhost:6379/0",
            jwt_secret="s" * 32,
        )
    )
    client = TestClient(app)
    token = client.post(
        "/api/auth/login",
        json={"identifier": "20260001", "password": "Demo!2026"},
    ).json()["data"]["access_token"]
    client.headers["Authorization"] = f"Bearer {token}"
    return client


def test_student_can_resume_and_idempotently_submit_assessment() -> None:
    client = build_client()
    scales = client.get("/api/scales")
    assert scales.status_code == 200
    scale = scales.json()["data"][0]
    detail = client.get(f"/api/scales/{scale['scale_dict_id']}").json()["data"]

    started = client.post(
        "/api/assessments", json={"scale_dict_id": scale["scale_dict_id"]}
    )
    record_id = started.json()["data"]["record_id"]
    answers = {item["id"]: 4 for item in detail["questions"]}
    saved = client.put(
        f"/api/assessments/{record_id}/answers", json={"answers": answers}
    )
    first = client.post(
        f"/api/assessments/{record_id}/submit",
        headers={"Idempotency-Key": "assessment-v1-001"},
    )
    replay = client.post(
        f"/api/assessments/{record_id}/submit",
        headers={"Idempotency-Key": "assessment-v1-001"},
    )

    assert started.status_code == 201
    assert saved.status_code == 200
    assert saved.json()["data"]["progress_percent"] == 100
    assert first.status_code == replay.status_code == 200
    assert first.json()["data"] == replay.json()["data"]
    assert first.json()["data"]["record_status"] == "SUBMITTED"
    assert "answers" not in first.json()["data"]


def test_assessment_history_and_report_never_expose_raw_answers() -> None:
    client = build_client()
    scale = client.get("/api/scales").json()["data"][1]
    detail = client.get(f"/api/scales/{scale['scale_dict_id']}").json()["data"]
    record = client.post(
        "/api/assessments", json={"scale_dict_id": scale["scale_dict_id"]}
    ).json()["data"]
    client.put(
        f"/api/assessments/{record['record_id']}/answers",
        json={"answers": {item["id"]: 3 for item in detail["questions"]}},
    )
    client.post(
        f"/api/assessments/{record['record_id']}/submit",
        headers={"Idempotency-Key": "assessment-v1-002"},
    )

    report = client.get(f"/api/assessments/{record['record_id']}/report")
    history = client.get("/api/assessments")

    assert report.status_code == history.status_code == 200
    assert report.json()["data"]["dimension_scores"]
    assert "不代表能力" in report.json()["data"]["disclaimer"]
    assert "answers" not in report.text
    assert "answers" not in history.text


def test_student_can_version_preferences_and_clear_reflection() -> None:
    client = build_client()
    saved = client.put(
        "/api/preferences",
        json={
            "career_preference": {"work_mode": "TEAM", "location": ["杭州"]},
            "self_reflection": "喜欢协作型项目",
            "revision_note": "首次整理",
        },
    )
    cleared = client.put(
        "/api/preferences",
        json={"self_reflection": None, "revision_note": "清理旧反思"},
    )
    current = client.get("/api/preferences")

    assert saved.status_code == cleared.status_code == current.status_code == 200
    assert saved.json()["data"]["preference_version"] == "2.0"
    assert cleared.json()["data"]["preference_version"] == "3.0"
    assert current.json()["data"]["self_reflection"] is None
    assert current.json()["data"]["revision_note"] == "清理旧反思"
