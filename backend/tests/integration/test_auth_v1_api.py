from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.security import hash_password
from app.domain.access import Role
from app.main import create_app
from app.repositories.audits import InMemoryAuditRepository
from app.repositories.users import InMemoryUserRepository, UserRecord
from app.services.auth import AuthService


def build_client() -> TestClient:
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
            recovery_hash=hash_password("2004-01-01"),
        )
    )
    app = create_app(settings)
    app.state.auth_service = AuthService(
        users=users,
        audits=InMemoryAuditRepository(),
        settings=settings,
    )
    return TestClient(app)


def login(client: TestClient, password: str = "Career!2026") -> dict:
    response = client.post(
        "/api/auth/login",
        json={"identifier": "20260001", "password": password},
    )
    assert response.status_code == 200
    assert response.json()["code"] == 0
    return response.json()["data"]


def test_login_and_current_user_publish_permission_codes() -> None:
    client = build_client()
    tokens = login(client)

    response = client.get(
        "/api/users/me",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )

    assert response.status_code == 200
    assert response.json()["data"] == {
        "user_id": 7,
        "login_name": "20260001",
        "real_name": "演示学生",
        "role_code": "student",
        "permissions": ["PROFILE_SELF_READ", "PROFILE_SELF_WRITE"],
    }


def test_refresh_rotation_and_logout_revoke_tokens() -> None:
    client = build_client()
    first = login(client)

    rotated = client.post(
        "/api/auth/refresh",
        json={"refresh_token": first["refresh_token"]},
    )
    replay = client.post(
        "/api/auth/refresh",
        json={"refresh_token": first["refresh_token"]},
    )
    latest = rotated.json()["data"]["refresh_token"]
    logout = client.post("/api/auth/logout", json={"refresh_token": latest})
    after_logout = client.post("/api/auth/refresh", json={"refresh_token": latest})

    assert rotated.status_code == 200
    assert replay.status_code == 401
    assert logout.status_code == 200
    assert after_logout.status_code == 401


def test_password_reset_invalidates_old_access_and_refresh_tokens() -> None:
    client = build_client()
    old = login(client)

    reset = client.post(
        "/api/auth/password/reset",
        json={
            "identifier": "20260001",
            "verification_value": "2004-01-01",
            "new_password": "NewCareer!2026",
        },
    )
    old_refresh = client.post(
        "/api/auth/refresh",
        json={"refresh_token": old["refresh_token"]},
    )
    old_access = client.get(
        "/api/users/me",
        headers={"Authorization": f"Bearer {old['access_token']}"},
    )

    assert reset.status_code == 200
    assert old_refresh.status_code == 401
    assert old_access.status_code == 401
    assert login(client, "NewCareer!2026")["access_token"]
