from datetime import date

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def _client() -> tuple[TestClient, dict[str, str]]:
    client = TestClient(
        create_app(
            Settings(
                _env_file=None,
                database_url="postgresql+asyncpg://user:pass@localhost/career",
                redis_url="redis://localhost:6379/0",
                jwt_secret="s" * 32,
            )
        )
    )
    token = client.post(
        "/api/auth/login",
        json={"identifier": "20260001", "password": "Demo!2026"},
    ).json()["data"]["access_token"]
    return client, {"Authorization": f"Bearer {token}"}


def test_goal_plan_activation_and_task_checkin_flow() -> None:
    client, headers = _client()
    target = client.get("/api/targets", headers=headers).json()["data"]["items"][0]
    goal = client.post(
        "/api/goals",
        headers=headers,
        json={
            "target_id": target["target_id"],
            "target_date": "2027-06-30",
            "weekly_hours": 8,
            "is_primary": True,
        },
    )
    assert goal.status_code == 201
    goal_id = goal.json()["data"]["goal_id"]

    run = client.post("/api/agent-runs", headers=headers, json={"goal_id": goal_id})
    assert run.status_code == 201
    assert run.json()["data"]["run_status"] == "COMPLETED"
    plan_id = run.json()["data"]["plan_id"]

    activated = client.post(
        f"/api/plans/{plan_id}/activate",
        headers={**headers, "Idempotency-Key": "activate-v1-demo"},
    )
    repeated = client.post(
        f"/api/plans/{plan_id}/activate",
        headers={**headers, "Idempotency-Key": "activate-v1-demo"},
    )
    assert activated.status_code == repeated.status_code == 200
    assert activated.json()["data"]["plan_status"] == "ACTIVE"
    assert activated.json()["data"]["task_count"] >= 3

    tasks = client.get("/api/tasks", headers=headers).json()["data"]["items"]
    task_id = tasks[0]["task_id"]
    checkin = client.post(
        f"/api/tasks/{task_id}/checkins",
        headers={**headers, "Idempotency-Key": "checkin-v1-demo"},
        json={"content": "完成学习与练习", "actual_hours": 1.5},
    )
    duplicate = client.post(
        f"/api/tasks/{task_id}/checkins",
        headers={**headers, "Idempotency-Key": "checkin-v1-demo"},
        json={"content": "不会重复写入", "actual_hours": 1.5},
    )
    assert checkin.status_code == duplicate.status_code == 201
    assert checkin.json()["data"]["checkin_id"] == duplicate.json()["data"]["checkin_id"]


def test_weekly_report_and_alert_flow() -> None:
    client, headers = _client()
    target = client.get("/api/targets", headers=headers).json()["data"]["items"][0]
    goal_id = client.post(
        "/api/goals",
        headers=headers,
        json={"target_id": target["target_id"], "weekly_hours": 5, "is_primary": True},
    ).json()["data"]["goal_id"]
    plan_id = client.post("/api/agent-runs", headers=headers, json={"goal_id": goal_id}).json()[
        "data"
    ]["plan_id"]
    client.post(
        f"/api/plans/{plan_id}/activate",
        headers={**headers, "Idempotency-Key": "activate-report"},
    )

    monday = date.today()
    monday = monday.fromordinal(monday.toordinal() - monday.weekday())
    generated = client.post(
        "/api/weekly-reports",
        headers=headers,
        json={"week_start": monday.isoformat()},
    )
    reports = client.get("/api/weekly-reports", headers=headers)
    alerts = client.get("/api/events/alerts", headers=headers)

    assert generated.status_code == 201
    assert generated.json()["data"]["task_count"] >= 3
    assert generated.json()["data"]["completion_rate"] == 0
    assert reports.json()["data"]["items"]
    assert alerts.status_code == 200
