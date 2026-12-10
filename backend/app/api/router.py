from fastapi import APIRouter, Request

from app.api.v1.assessment_v1 import router as assessment_router
from app.api.v1.audit_events import router as audit_events_router
from app.api.v1.auth import new_router as auth_router
from app.api.v1.mentor_relations import router as mentor_relations_router
from app.api.v1.operations_v1 import router as operations_router
from app.api.v1.planning_v1 import router as planning_router
from app.api.v1.profiles import new_router as profiles_router
from app.api.v1.resume_v1 import router as resume_router
from app.api.v1.target_v1 import router as target_router
from app.api.v1.users import router as users_router
from app.schemas.result import Result, success

api_router = APIRouter()
api_router.include_router(auth_router)
api_router.include_router(users_router)
api_router.include_router(profiles_router)
api_router.include_router(mentor_relations_router)
api_router.include_router(audit_events_router)
api_router.include_router(assessment_router)
api_router.include_router(resume_router)
api_router.include_router(target_router)
api_router.include_router(planning_router)
api_router.include_router(operations_router)


@api_router.get("/health", response_model=Result[dict[str, str]])
async def health(request: Request) -> Result[dict[str, str]]:
    return success({"status": "ok"}, request.state.trace_id)
