from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, Request, status
from pydantic import BaseModel, Field

from app.core.dependencies import CurrentUser, current_user
from app.core.errors import ForbiddenError
from app.schemas.result import Result, success
from app.services.assessment_v1 import AssessmentV1Service

router = APIRouter(tags=["职业测评与自我探索"])


class AssessmentStart(BaseModel):
    scale_dict_id: int


class AnswerUpdate(BaseModel):
    answers: dict[str, int]


class PreferenceUpdate(BaseModel):
    career_preference: dict | None = None
    self_reflection: str | None = Field(default=None, max_length=5000)
    revision_note: str = Field(min_length=1, max_length=500)


class AssessmentFeedbackCreate(BaseModel):
    student_feedback: str = Field(min_length=1, max_length=1000)
    feedback_action: Literal["ACCEPT", "DISPUTE"] = "ACCEPT"


class ScaleQuestionPayload(BaseModel):
    id: str | None = None
    dimension: str = Field(min_length=1, max_length=32)
    prompt: str = Field(min_length=2, max_length=300)
    reverse: bool = False
    options: list[int] = Field(default_factory=lambda: [1, 2, 3, 4, 5])


class ScaleCreatePayload(BaseModel):
    code: str = Field(min_length=2, max_length=48, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=2, max_length=120)
    kind: str = Field(default="custom", min_length=1, max_length=32)
    description: str = Field(default="", max_length=500)
    questions: list[ScaleQuestionPayload] = Field(min_length=1, max_length=100)


class ScaleUpdatePayload(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    kind: str | None = Field(default=None, min_length=1, max_length=32)
    description: str | None = Field(default=None, max_length=500)
    questions: list[ScaleQuestionPayload] | None = Field(default=None, min_length=1, max_length=100)
    status: Literal["ACTIVE", "DISABLED"] | None = None
    change_note: str | None = Field(default=None, max_length=500)


class ScaleStatusPayload(BaseModel):
    status: Literal["ACTIVE", "DISABLED"]


def _service(request: Request) -> AssessmentV1Service:
    return request.app.state.assessment_v1_service


def _student(user: CurrentUser) -> int:
    if user.role_code != "student":
        raise ForbiddenError("只有学生可以使用测评与偏好功能")
    return int(user.user_id)


def _scale(item, *, include_questions: bool = False) -> dict:
    data = {
        "scale_dict_id": item.scale_dict_id,
        "code": item.code,
        "name": item.name,
        "kind": item.kind,
        "version": item.version,
        "description": item.description,
        "status": item.status,
        "item_count": len(item.questions),
    }
    if include_questions:
        data["questions"] = list(item.questions)
    return data


def _record(item) -> dict:
    return {
        "record_id": item.record_id,
        "scale_dict_id": item.scale_dict_id,
        "scale_version": item.scale_version,
        "record_status": item.record_status,
        "answered_count": item.answered_count,
        "progress_percent": item.progress_percent,
        "submitted_at": item.submitted_at,
        "visibility": item.visibility,
    }


def _draft(item) -> dict:
    return {**_record(item), "answers": item.answers}


# ---------------- Student Scale & Assessment Endpoints ----------------
@router.get("/scales", response_model=Result[list[dict]])
async def scales(request: Request, user: Annotated[CurrentUser, Depends(current_user)]):
    student_id = _student(user)
    service = _service(request)
    cooldowns = await service.cooldown_map(student_id)
    items = []
    for item in await service.list_scales():
        entry = _scale(item)
        cd = cooldowns.get(item.scale_dict_id)
        if cd:
            entry.update(cd)
        else:
            entry["in_cooldown"] = False
            entry["cooldown_until"] = None
            entry["cooldown_remaining_days"] = 0
            entry["latest_record_id"] = None
        items.append(entry)
    return success(items, request.state.trace_id)


@router.get("/scales/{scale_dict_id}", response_model=Result[dict])
async def scale_detail(
    scale_dict_id: int, request: Request, user: Annotated[CurrentUser, Depends(current_user)]
):
    _student(user)
    item = await _service(request).get_scale(scale_dict_id)
    return success(_scale(item, include_questions=True), request.state.trace_id)


@router.post("/assessments", response_model=Result[dict], status_code=status.HTTP_201_CREATED)
async def start_assessment(
    payload: AssessmentStart,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
):
    return success(
        _draft(await _service(request).start(_student(user), payload.scale_dict_id)),
        request.state.trace_id,
    )


@router.put("/assessments/{record_id}/answers", response_model=Result[dict])
async def save_answers(
    record_id: int,
    payload: AnswerUpdate,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
):
    item = await _service(request).save_answers(
        _student(user), record_id, payload.answers, request.state.trace_id
    )
    return success(_draft(item), request.state.trace_id)


@router.post("/assessments/{record_id}/submit", response_model=Result[dict])
async def submit_assessment(
    record_id: int,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=1)],
):
    item = await _service(request).submit(
        _student(user), record_id, idempotency_key, request.state.trace_id
    )
    return success(_record(item), request.state.trace_id)


@router.get("/assessments/{record_id}/report", response_model=Result[dict])
async def assessment_report(
    record_id: int, request: Request, user: Annotated[CurrentUser, Depends(current_user)]
):
    return success(
        await _service(request).report(_student(user), record_id), request.state.trace_id
    )


@router.post("/assessments/{record_id}/feedback", response_model=Result[dict])
async def assessment_feedback(
    record_id: int,
    payload: AssessmentFeedbackCreate,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
):
    data = await _service(request).submit_feedback(
        _student(user),
        record_id,
        payload.student_feedback,
        payload.feedback_action,
        request.state.trace_id,
    )
    return success(data, request.state.trace_id, "测评反馈已记录")


@router.get("/assessments", response_model=Result[list[dict]])
async def assessment_history(
    request: Request, user: Annotated[CurrentUser, Depends(current_user)]
):
    items = await _service(request).history(_student(user))
    return success([_record(item) for item in items], request.state.trace_id)


@router.get("/preferences", response_model=Result[dict])
async def preferences(
    request: Request, user: Annotated[CurrentUser, Depends(current_user)]
):
    data = await request.app.state.student_profile_service.get_preferences(user)
    return success(data, request.state.trace_id)


@router.put("/preferences", response_model=Result[dict])
async def update_preferences(
    payload: PreferenceUpdate,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
):
    data = await request.app.state.student_profile_service.update_preferences(
        user, payload.model_dump(exclude_unset=True), request.state.trace_id
    )
    return success(data, request.state.trace_id)


# ---------------- System Admin Custom Scale CRUD ----------------
@router.get("/admin/scales", response_model=Result[dict])
async def admin_list_scales(
    request: Request, user: Annotated[CurrentUser, Depends(current_user)]
):
    items = [
        _scale(item, include_questions=True)
        for item in await _service(request).list_admin_scales(user.role_code)
    ]
    return success({"items": items, "total": len(items)}, request.state.trace_id)


@router.post("/admin/scales", response_model=Result[dict], status_code=status.HTTP_201_CREATED)
async def admin_create_scale(
    payload: ScaleCreatePayload,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
):
    created = await _service(request).create_scale(
        user.role_code, int(user.user_id), payload.model_dump(), request.state.trace_id
    )
    return success(_scale(created, include_questions=True), request.state.trace_id, "测评套卷已创建")


@router.put("/admin/scales/{scale_dict_id}", response_model=Result[dict])
async def admin_update_scale(
    scale_dict_id: int,
    payload: ScaleUpdatePayload,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
):
    updated = await _service(request).update_scale(
        user.role_code,
        int(user.user_id),
        scale_dict_id,
        payload.model_dump(exclude_unset=True),
        request.state.trace_id,
    )
    return success(_scale(updated, include_questions=True), request.state.trace_id, "测评套卷已更新")


@router.patch("/admin/scales/{scale_dict_id}/status", response_model=Result[dict])
async def admin_toggle_scale_status(
    scale_dict_id: int,
    payload: ScaleStatusPayload,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
):
    updated = await _service(request).update_scale(
        user.role_code,
        int(user.user_id),
        scale_dict_id,
        {"status": payload.status, "change_note": f"状态切换为 {payload.status}"},
        request.state.trace_id,
    )
    return success(_scale(updated, include_questions=True), request.state.trace_id, "套卷状态已更新")


@router.delete("/admin/scales/{scale_dict_id}", response_model=Result[dict])
async def admin_delete_scale(
    scale_dict_id: int,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
):
    result = await _service(request).delete_scale(
        user.role_code, int(user.user_id), scale_dict_id, request.state.trace_id
    )
    msg = "存在历史作答记录，套卷已归档下架" if result["archived"] else "测评套卷已删除"
    return success(result, request.state.trace_id, msg)
