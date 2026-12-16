from datetime import UTC, date, datetime, timedelta

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def _build() -> tuple[TestClient, object, dict[str, dict[str, str]]]:
    app = create_app(
        Settings(
            _env_file=None,
            database_url="postgresql+asyncpg://user:pass@localhost/career",
            redis_url="redis://localhost:6379/0",
            jwt_secret="s" * 32,
        )
    )
    client = TestClient(app)
    headers: dict[str, dict[str, str]] = {}
    for role, identifier in (
        ("student", "20260001"),
        ("mentor", "T20260001"),
        ("employment", "E20260001"),
        ("admin", "admin"),
    ):
        tok = client.post(
            "/api/auth/login", json={"identifier": identifier, "password": "Demo!2026"}
        ).json()["data"]["access_token"]
        headers[role] = {"Authorization": f"Bearer {tok}"}
    return client, app, headers


def test_fn02_fn03_fn04_profile_validation_boundaries() -> None:
    client, _app, h = _build()
    stu = h["student"]

    # FN02: college_code & major_code max 50
    assert client.put("/api/students/me/profile", headers=stu, json={"college_code": "A" * 51}).status_code == 422
    assert client.put("/api/students/me/profile", headers=stu, json={"major_code": "B" * 51}).status_code == 422
    assert client.put("/api/students/me/profile", headers=stu, json={"college_code": "A" * 50, "major_code": "B" * 50}).status_code == 200

    # FN03: enrollment year 2000..current_year, Chinese labels still allowed
    current_year = date.today().year
    assert client.put("/api/students/me/profile", headers=stu, json={"grade_level": "1999"}).status_code == 422
    assert client.put("/api/students/me/profile", headers=stu, json={"grade_level": str(current_year + 1)}).status_code == 422
    assert client.put("/api/students/me/profile", headers=stu, json={"grade_level": "2000"}).status_code == 200
    assert client.put("/api/students/me/profile", headers=stu, json={"grade_level": str(current_year)}).status_code == 200
    assert client.put("/api/students/me/profile", headers=stu, json={"grade_level": "大三"}).status_code == 200

    # FN04: available_hours 1..40
    assert client.put("/api/students/me/profile", headers=stu, json={"available_hours": 0}).status_code == 422
    assert client.put("/api/students/me/profile", headers=stu, json={"available_hours": 41}).status_code == 422
    assert client.put("/api/students/me/profile", headers=stu, json={"available_hours": 1}).status_code == 200
    assert client.put("/api/students/me/profile", headers=stu, json={"available_hours": 40}).status_code == 200


def test_fn05_fn06_vr03_mentor_lookup_datetime_grant_and_student_card() -> None:
    client, _app, h = _build()
    stu, mentor = h["student"], h["mentor"]

    # FN05: lookup by identifier and numeric ID; reject student account
    by_code = client.get("/api/mentor-relations/lookup", headers=stu, params={"identifier": "T20260001"})
    assert by_code.status_code == 200
    assert by_code.json()["data"]["real_name"] == "演示导师"
    by_id = client.get("/api/mentor-relations/lookup", headers=stu, params={"identifier": "1002"})
    assert by_id.status_code == 200
    assert by_id.json()["data"]["identifier"] == "T20260001"
    not_mentor = client.get("/api/mentor-relations/lookup", headers=stu, params={"identifier": "20260001"})
    assert not_mentor.status_code == 404

    # FN06: datetime string accepted & normalized to date; out-of-range rejected
    in_7_days = f"{(date.today() + timedelta(days=7)).isoformat()}T23:59"
    created = client.post(
        "/api/mentor-relations/student-grant",
        headers=stu,
        json={"mentor_identifier": "T20260001", "valid_to": in_7_days},
    )
    assert created.status_code == 201
    assert created.json()["data"]["valid_to"] == (date.today() + timedelta(days=7)).isoformat()

    yesterday = (date.today() - timedelta(days=1)).isoformat()
    assert client.post(
        "/api/mentor-relations/student-grant",
        headers=stu,
        json={"mentor_identifier": "T20260001", "valid_to": yesterday},
    ).status_code == 422

    # VR03: mentor students list contains real_name, masked student_no, last_active_at
    listed = client.get("/api/mentor/students", headers=mentor)
    assert listed.status_code == 200
    card = listed.json()["data"]["items"][0]
    assert card["real_name"] == "演示学生"
    assert card["student_no"] == "****0001"
    assert card["last_active_at"] is not None


def test_fn07_vr05_assessment_cooldown_and_scale_codes() -> None:
    client, app, h = _build()
    stu, admin = h["student"], h["admin"]

    # VR05: canonical scale codes align across student and admin
    stu_scales = client.get("/api/scales", headers=stu).json()["data"]
    adm_scales = client.get("/api/admin/scales", headers=admin).json()["data"]["items"]
    assert [s["code"] for s in stu_scales[:3]] == ["demo-riasec", "demo-work-values", "demo-work-style"]
    assert [s["code"] for s in adm_scales[:3]] == ["demo-riasec", "demo-work-values", "demo-work-style"]

    # Complete trait scale (15 questions)
    scale = stu_scales[2]
    detail = client.get(f"/api/scales/{scale['scale_dict_id']}", headers=stu).json()["data"]
    started = client.post("/api/assessments", headers=stu, json={"scale_dict_id": scale["scale_dict_id"]})
    assert started.status_code == 201
    rec_id = started.json()["data"]["record_id"]
    answers = {q["id"]: 4 for q in detail["questions"]}
    assert client.put(f"/api/assessments/{rec_id}/answers", headers=stu, json={"answers": answers}).status_code == 200
    assert client.post(
        f"/api/assessments/{rec_id}/submit",
        headers={**stu, "Idempotency-Key": "cooldown-test-1"},
    ).status_code == 200

    # Immediate retake blocked by 90-day cooldown
    blocked = client.post("/api/assessments", headers=stu, json={"scale_dict_id": scale["scale_dict_id"]})
    assert blocked.status_code == 409
    assert blocked.json()["code"] == "ASSESSMENT_COOLDOWN"
    assert "90" in blocked.json()["message"]

    refreshed = client.get("/api/scales", headers=stu).json()["data"][2]
    assert refreshed["in_cooldown"] is True
    assert refreshed["cooldown_remaining_days"] >= 89
    assert refreshed["latest_record_id"] == rec_id

    # Simulate 91 days elapsed -> retake allowed
    repo = app.state.assessment_v1_service.repository
    repo.records[rec_id].submitted_at = datetime.now(UTC) - timedelta(days=91)
    reopened = client.post("/api/assessments", headers=stu, json={"scale_dict_id": scale["scale_dict_id"]})
    assert reopened.status_code == 201


def test_fn09_vr02_resume_coverage_gate_and_format_restriction() -> None:
    client, _app, h = _build()
    stu = h["student"]

    # Zero evidence -> 422
    assert client.post("/api/competency/profiles/recompute", headers=stu, json={"reason": "TEST"}).status_code == 422

    # VR02: .txt rejected
    assert client.post(
        "/api/resumes",
        headers=stu,
        files={"file": ("cv.txt", b"Python", "text/plain")},
    ).status_code == 400

    # Single programming evidence covers 2/5 = 40% < 60% -> 422 listing missing dims
    up = client.post(
        "/api/resumes",
        headers=stu,
        files={"file": ("cv.md", "Python SQL 项目 沟通".encode("utf-8"), "text/markdown")},
    )
    assert up.status_code == 201
    doc = up.json()["data"]
    items = doc["parsed_items"]
    prog = next(i for i in items if i["competency_code"] == "programming")
    only_prog = [{**prog, "demonstrated_level": 3, "confirmed": True}]
    assert client.put(f"/api/resumes/{doc['document_id']}/items", headers=stu, json={"items": only_prog}).status_code == 200
    assert client.post(f"/api/resumes/{doc['document_id']}/confirm", headers=stu).status_code == 200
    low = client.post("/api/competency/profiles/recompute", headers=stu, json={"reason": "TEST"})
    assert low.status_code == 422
    assert low.json()["code"] == "COMPETENCY_COVERAGE_INSUFFICIENT"
    assert "60%" in low.json()["message"]

    # Confirm all items -> >= 60% -> 200
    all_confirmed = [{**i, "demonstrated_level": 3, "confirmed": True} for i in items]
    assert client.put(f"/api/resumes/{doc['document_id']}/items", headers=stu, json={"items": all_confirmed}).status_code == 200
    assert client.post(f"/api/resumes/{doc['document_id']}/confirm", headers=stu).status_code == 200
    ok = client.post("/api/competency/profiles/recompute", headers=stu, json={"reason": "TEST"})
    assert ok.status_code == 200
    assert ok.json()["data"]["coverage_rate"] >= 60.0


def test_fn11_fn12_fn13_audit_pagination_blank_week_and_memory_dashboard() -> None:
    client, _app, h = _build()
    stu, emp, admin = h["student"], h["employment"], h["admin"]

    # Create goal, generate & activate plan
    target = client.get("/api/targets", headers=stu).json()["data"]["items"][0]
    goal_id = client.post(
        "/api/goals",
        headers=stu,
        json={"target_id": target["target_id"], "weekly_hours": 8, "is_primary": True},
    ).json()["data"]["goal_id"]
    plan_id = client.post("/api/agent-runs", headers=stu, json={"goal_id": goal_id}).json()["data"]["plan_id"]
    assert client.post(
        f"/api/plans/{plan_id}/activate",
        headers={**stu, "Idempotency-Key": "fn13-act-1"},
    ).status_code == 200

    # FN13: in-memory dashboard reflects real active_plans / active_goals / open_tasks / ai_runs
    dash = client.get("/api/admin/dashboard", headers=emp).json()["data"]
    assert dash["active_goals"] == 1
    assert dash["active_plans"] == 1
    assert dash["open_tasks"] >= 3
    assert dash["ai_runs_total"] >= 1

    # FN12: blank historical week (2 weeks ago) returns 0 tasks / 0 estimated / 0 actual
    today = date.today()
    two_weeks_ago = today - timedelta(days=today.weekday() + 14)
    past = client.post(
        "/api/weekly-reports",
        headers=stu,
        json={"week_start": two_weeks_ago.isoformat()},
    )
    assert past.status_code == 201
    past_data = past.json()["data"]
    assert past_data["task_count"] == 0
    assert past_data["estimated_hours"] == 0
    assert past_data["actual_hours"] == 0

    # FN11: audit default page size <= 20, X-Total-Count header, action_code filter & offset
    for idx in range(22):
        client.put("/api/students/me/profile", headers=stu, json={"available_hours": 10 + (idx % 5)})
    page1 = client.get("/api/audit-events", headers=admin)
    assert page1.status_code == 200
    assert len(page1.json()["data"]) == 20
    assert int(page1.headers["x-total-count"]) >= 22

    page2 = client.get("/api/audit-events", headers=admin, params={"limit": 20, "offset": 20})
    assert page2.status_code == 200
    assert len(page2.json()["data"]) >= 2

    filtered = client.get("/api/audit-events", headers=admin, params={"action_code": "PLAN_ACTIVATE"})
    assert filtered.status_code == 200
    assert all(ev["action_code"] == "PLAN_ACTIVATE" for ev in filtered.json()["data"])
    assert len(filtered.json()["data"]) >= 1
