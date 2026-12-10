from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request, status
from pydantic import BaseModel, Field

from app.core.dependencies import CurrentUser, current_user
from app.core.errors import BizError, ForbiddenError
from app.schemas.mentor_relation import (
    MentorConsentUpdate,
    MentorRelationCreate,
    MentorRelationResponse,
)
from app.schemas.result import Result, success
from app.services.grants import MentorRelationService

router = APIRouter(prefix="/mentor-relations", tags=["导师关系"])


class StudentGrantCreate(BaseModel):
    mentor_id: int | None = None
    mentor_identifier: str | None = Field(default=None, max_length=64)
    valid_to: date | None = None
    access_scopes: list[str] = Field(default_factory=lambda: ["PROFILE_READ", "PLAN_READ"])
    data_categories: list[str] = Field(default_factory=lambda: ["PROFILE", "PLAN"])
    purpose: str = Field(default="学生主动授权职业规划辅导", min_length=1, max_length=255)


def _service(request: Request) -> MentorRelationService:
    return request.app.state.mentor_relation_service


def _response(item) -> MentorRelationResponse:
    return MentorRelationResponse.model_validate(MentorRelationService.snapshot(item))


@router.post("", response_model=Result[MentorRelationResponse], status_code=status.HTTP_201_CREATED)
async def create_relation(
    payload: MentorRelationCreate,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> Result[MentorRelationResponse]:
    if user.role_code not in {"system_admin", "admin", "employment_admin"}:
        raise ForbiddenError("只有管理员可以分配导师关系")
    relation = await _service(request).create(
        **payload.model_dump(),
        assigned_by=int(user.user_id),
        trace_id=request.state.trace_id,
        idempotency_key=idempotency_key,
        actor_role=user.role_code,
    )
    return success(_response(relation), request.state.trace_id, "导师关系已创建")


@router.post(
    "/student-grant",
    response_model=Result[MentorRelationResponse],
    status_code=status.HTTP_201_CREATED,
)
async def student_create_grant(
    payload: StudentGrantCreate,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> Result[MentorRelationResponse]:
    if user.role_code != "student":
        raise ForbiddenError("只有学生可以主动创建导师数据授权")
    mentor_id = payload.mentor_id
    if mentor_id is None and payload.mentor_identifier:
        users_repo = request.app.state.auth_service.users
        mentor_user = await users_repo.get_by_identifier(payload.mentor_identifier.strip())
        if mentor_user is None or mentor_user.role.value not in {"mentor", "counselor"}:
            raise BizError("MENTOR_NOT_FOUND", "未找到对应工号的本校导师", 404)
        mentor_id = int(mentor_user.id)
    if mentor_id is None:
        raise BizError("MENTOR_REQUIRED", "请填写导师 ID 或导师工号", 422)

    today = date.today()
    valid_to = payload.valid_to or (today + timedelta(days=90))
    if valid_to < today or valid_to > today + timedelta(days=366):
        raise BizError("INVALID_VALIDITY", "授权有效期须在今日起 1 年以内", 422)

    relation = await _service(request).create(
        mentor_id=mentor_id,
        student_id=int(user.user_id),
        mentor_role="CAREER_MENTOR",
        access_scopes=payload.access_scopes,
        data_categories=payload.data_categories,
        valid_from=today,
        valid_to=valid_to,
        purpose=payload.purpose,
        assigned_by=int(user.user_id),
        trace_id=request.state.trace_id,
        idempotency_key=idempotency_key,
        actor_role=user.role_code,
    )
    if relation.consent_status != "ACTIVE" and relation.relation_id is not None:
        relation = await _service(request).change_consent(
            relation.relation_id,
            student_id=int(user.user_id),
            consent_status="ACTIVE",
            reason="学生主动创建授权即刻生效",
            trace_id=request.state.trace_id,
        )
    return success(_response(relation), request.state.trace_id, "导师授权已创建并生效")


@router.get("", response_model=Result[list[MentorRelationResponse]])
async def list_relations(
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
) -> Result[list[MentorRelationResponse]]:
    relations = await _service(request).list_for(int(user.user_id), user.role_code)
    return success([_response(item) for item in relations], request.state.trace_id)


@router.patch("/{relation_id}/consent", response_model=Result[MentorRelationResponse])
async def change_consent(
    relation_id: int,
    payload: MentorConsentUpdate,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
) -> Result[MentorRelationResponse]:
    if user.role_code != "student":
        raise ForbiddenError("只有学生可以修改导师授权")
    relation = await _service(request).change_consent(
        relation_id,
        student_id=int(user.user_id),
        consent_status=payload.consent_status,
        reason=payload.reason,
        trace_id=request.state.trace_id,
    )
    return success(_response(relation), request.state.trace_id, "授权状态已更新")
