from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def client_and_tokens() -> tuple[TestClient, dict[str, str]]:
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
    tokens = {}
    for name, identifier in {"student": "20260001", "admin": "E20260001"}.items():
        tokens[name] = client.post(
            "/api/auth/login",
            json={"identifier": identifier, "password": "Demo!2026"},
        ).json()["data"]["access_token"]
    return client, tokens


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_student_searches_published_targets_and_compares_unknown_evidence() -> None:
    client, tokens = client_and_tokens()
    headers = auth(tokens["student"])
    targets = client.get(
        "/api/targets", params={"target_type": "POSITION", "keyword": "软件"}, headers=headers
    )

    assert targets.status_code == 200
    item = targets.json()["data"]["items"][0]
    detail = client.get(f"/api/targets/{item['target_id']}", headers=headers)
    compared = client.get(
        "/api/targets/compare", params=[("target_ids", item["target_id"])], headers=headers
    )

    assert detail.status_code == compared.status_code == 200
    assert detail.json()["data"]["source_name"]
    assert detail.json()["data"]["requirements"]
    assert compared.json()["data"][0]["requirements"][0]["status"] == "UNKNOWN"


def test_employment_admin_creates_updates_and_publishes_target() -> None:
    client, tokens = client_and_tokens()
    headers = auth(tokens["admin"])
    created = client.post(
        "/api/targets",
        headers=headers,
        json={
            "target_type": "PROGRAM",
            "target_code": "CS-MASTER",
            "target_name": "计算机硕士项目",
            "category": "升学",
            "org_name": "演示大学",
            "requirements": [
                {
                    "code": "programming",
                    "category": "DEVELOPABLE",
                    "required_level": 3,
                    "source": "招生简章",
                }
            ],
            "source_name": "招生简章",
            "source_date": "2026-12-01",
            "verified_at": "2026-12-08T00:00:00Z",
            "version_no": "1.0",
        },
    )
    target_id = created.json()["data"]["target_id"]
    updated = client.put(
        f"/api/targets/{target_id}",
        headers=headers,
        json={"salary_range": "不适用", "source_url": "https://example.edu/admission"},
    )
    published = client.patch(
        f"/api/targets/{target_id}/status",
        headers=headers,
        json={"status": "PUBLISHED"},
    )
    skills = client.get("/api/dict/skills", headers=headers)

    assert created.status_code == 201
    assert updated.status_code == published.status_code == skills.status_code == 200
    assert published.json()["data"]["status"] == "PUBLISHED"
    assert skills.json()["data"]
