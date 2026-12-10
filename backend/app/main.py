from fastapi import FastAPI, Request

from app.api.router import api_router as new_api_router
from app.api.v1.router import api_router as legacy_api_router
from app.bootstrap import configure_demo_services
from app.core.config import Settings
from app.core.errors import install_error_handlers
from app.core.trace import install_trace_middleware
from app.runtime import persistent_lifespan


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved_settings = settings or Settings()
    application = FastAPI(
        title="AI智能体大学生职业生涯规划系统",
        lifespan=persistent_lifespan if resolved_settings.app_env == "production" else None,
    )
    application.state.settings = resolved_settings
    if resolved_settings.app_env != "production":
        configure_demo_services(application, application.state.settings)
    application.include_router(new_api_router, prefix="/api")
    application.include_router(legacy_api_router, prefix="/api/v1")

    @application.middleware("http")
    async def close_request_session(request: Request, call_next):
        scope = getattr(request.app.state, "db_request_scope", None)
        token = scope.set(object()) if scope is not None else None
        try:
            return await call_next(request)
        finally:
            sessions = getattr(request.app.state, "db_sessions", None)
            if sessions is not None:
                await sessions.remove()
            if scope is not None and token is not None:
                scope.reset(token)

    install_trace_middleware(application)
    install_error_handlers(application)

    return application
