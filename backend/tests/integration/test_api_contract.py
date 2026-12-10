from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.errors import BizError, install_error_handlers
from app.core.trace import install_trace_middleware
from app.main import create_app


def test_new_health_api_uses_result_contract_and_trace_id() -> None:
    settings = Settings(
        database_url="postgresql+asyncpg://test:test@localhost/test",
        redis_url="redis://localhost:6379/0",
        jwt_secret="test-secret-that-is-at-least-32-characters",
    )
    response = TestClient(create_app(settings)).get("/api/health")

    assert response.status_code == 200
    assert response.json() == {
        "code": 0,
        "message": "成功",
        "data": {"status": "ok"},
        "trace_id": response.headers["X-Trace-Id"],
    }


def test_biz_error_uses_safe_result_contract() -> None:
    app = FastAPI()
    install_trace_middleware(app)
    install_error_handlers(app)

    @app.get("/conflict")
    async def conflict() -> None:
        raise BizError("STATE_409", "状态已变化", 409)

    response = TestClient(app).get("/conflict")

    assert response.status_code == 409
    assert response.json() == {
        "code": "STATE_409",
        "message": "状态已变化",
        "data": None,
        "trace_id": response.headers["X-Trace-Id"],
    }


def test_unexpected_error_never_leaks_internal_details() -> None:
    app = FastAPI()
    install_trace_middleware(app)
    install_error_handlers(app)

    @app.get("/broken")
    async def broken() -> None:
        raise RuntimeError("database password is secret")

    response = TestClient(app, raise_server_exceptions=False).get("/broken")

    assert response.status_code == 500
    payload = response.json()
    assert payload["code"] == "INTERNAL_500"
    assert payload["message"] == "系统内部错误"
    assert payload["data"] is None
    assert payload["trace_id"] == response.headers["X-Trace-Id"]
    assert "password" not in response.text

