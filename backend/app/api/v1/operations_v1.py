from datetime import date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.core.dependencies import CurrentUser, current_user
from app.schemas.result import Result, success

router = APIRouter(tags=["去向、导师与管理中心"])


class OutcomeCreate(BaseModel):
    track_type: Literal["JOB", "PROGRAM"]
    org_name: str = Field(min_length=1, max_length=128)
    role_name: str = Field(min_length=1, max_length=128)
    target_id: int | None = None
    channel: str | None = None
    batch_no: str | None = None
    started_at: date | None = None
    deadline: date | None = None
    current_stage: str = Field(min_length=1, max_length=32)
    salary_range: str | None = None
    materials: list[dict] = Field(default_factory=list)
    notes: str | None = None
    visibility: Literal["PRIVATE", "MENTOR", "SCHOOL"] = "PRIVATE"


class StageUpdate(BaseModel):
    current_stage: str = Field(min_length=1, max_length=32)
    note: str | None = None
    review: dict | None = None


class ScheduleEventCreate(BaseModel):
    event_type: Literal["INTERVIEW", "WRITTEN_TEST", "DEADLINE", "OTHER"] = "INTERVIEW"
    title: str = Field(min_length=1, max_length=120)
    start_at: datetime
    end_at: datetime | None = None
    location: str | None = Field(default=None, max_length=255)
    note: str | None = Field(default=None, max_length=500)


class MaterialsUpdate(BaseModel):
    materials: list[dict] = Field(default_factory=list)


class InterviewReviewCreate(BaseModel):
    round: str = Field(default="一面", max_length=32)
    questions: list[str] = Field(default_factory=list)
    self_rating: int = Field(default=3, ge=1, le=5)
    reflection: str = Field(min_length=1, max_length=2000)
    improvements: str = Field(default="", max_length=1000)
    create_followup_task: bool = False


class CommentCreate(BaseModel):
    student_id: int
    content: str = Field(min_length=1, max_length=1000)


class AppointmentCreate(BaseModel):
    scheduled_at: datetime
    topic: str = Field(min_length=1, max_length=255)
    note: str | None = None


class TicketCreate(BaseModel):
    title: str = Field(min_length=2, max_length=120)
    measures: str = Field(min_length=2, max_length=1000)
    severity: Literal["LOW", "MEDIUM", "HIGH"] = "MEDIUM"
    review_date: date | None = None


class EngagementUpdate(BaseModel):
    status: Literal["OPEN", "REPLIED", "CLOSED"] | None = None
    reply: str | None = Field(default=None, max_length=1000)
    decision: Literal["ADOPT", "DEFER"] | None = None
    result_note: str | None = Field(default=None, max_length=1000)


class DictPublish(BaseModel):
    dict_type: str = Field(min_length=1, max_length=32)
    item_code: str = Field(min_length=1, max_length=64)
    item_name: str = Field(min_length=1, max_length=128)
    parent_code: str | None = None
    sort_no: int = 0
    extra: dict | None = None
    status: Literal["ACTIVE", "DISABLED", "DRAFT"] = "ACTIVE"
    version_no: str | None = None
    change_note: str | None = Field(default=None, max_length=500)


class WarningRuleUpdate(BaseModel):
    item_name: str | None = None
    status: Literal["ACTIVE", "DISABLED"] | None = None
    extra: dict | None = None
    change_note: str | None = Field(default=None, max_length=500)


class AIConfigUpdate(BaseModel):
    base_url: str | None = None
    model_name: str | None = None
    api_key: str | None = None
    timeout_seconds: int | None = Field(default=None, ge=5, le=600)
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    top_p: float | None = Field(default=None, ge=0.0, le=1.0)
    max_tokens: int | None = Field(default=None, ge=1, le=131072)
    frequency_penalty: float | None = Field(default=None, ge=-2.0, le=2.0)
    presence_penalty: float | None = Field(default=None, ge=-2.0, le=2.0)
    seed: int | None = None
    stream: bool | None = None


class UserStatusUpdate(BaseModel):
    account_status: Literal["ACTIVE", "DISABLED"]


def _service(request: Request):
    return request.app.state.operations_v1_service


# ---------------- M8 ----------------
@router.post("/outcomes", response_model=Result[dict], status_code=status.HTTP_201_CREATED)
async def create_outcome(
    payload: OutcomeCreate, request: Request, user: Annotated[CurrentUser, Depends(current_user)]
):
    data = await _service(request).create_outcome(
        int(user.user_id), payload.model_dump(), user.role_code, request.state.trace_id
    )
    return success(data, request.state.trace_id)


@router.get("/outcomes", response_model=Result[dict])
async def outcomes(request: Request, user: Annotated[CurrentUser, Depends(current_user)]):
    items = await _service(request).list_outcomes(int(user.user_id), user.role_code)
    return success({"items": items, "total": len(items)}, request.state.trace_id)


@router.get("/outcomes/calendar", response_model=Result[dict])
async def outcomes_calendar(request: Request, user: Annotated[CurrentUser, Depends(current_user)]):
    items = await _service(request).calendar(int(user.user_id), user.role_code)
    conflicts = sum(1 for item in items if item["has_conflict"])
    return success(
        {"items": items, "total": len(items), "conflict_count": conflicts}, request.state.trace_id
    )


@router.patch("/outcomes/{track_id}/stage", response_model=Result[dict])
async def advance_outcome(
    track_id: int,
    payload: StageUpdate,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
):
    data = await _service(request).advance_outcome(
        int(user.user_id), track_id, payload.model_dump(), user.role_code, request.state.trace_id
    )
    return success(data, request.state.trace_id)


@router.post("/outcomes/{track_id}/events", response_model=Result[dict])
async def add_outcome_event(
    track_id: int,
    payload: ScheduleEventCreate,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
):
    data = await _service(request).add_schedule_event(
        int(user.user_id), track_id, payload.model_dump(), user.role_code, request.state.trace_id
    )
    return success(data, request.state.trace_id, "日程节点已添加")


@router.post("/outcomes/{track_id}/materials", response_model=Result[dict])
async def update_outcome_materials(
    track_id: int,
    payload: MaterialsUpdate,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
):
    data = await _service(request).update_materials(
        int(user.user_id), track_id, payload.materials, user.role_code, request.state.trace_id
    )
    return success(data, request.state.trace_id, "申请材料清单已更新")


@router.post("/outcomes/{track_id}/review", response_model=Result[dict])
async def save_outcome_review(
    track_id: int,
    payload: InterviewReviewCreate,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
):
    data = await _service(request).save_review(
        int(user.user_id), track_id, payload.model_dump(), user.role_code, request.state.trace_id
    )
    return success(data, request.state.trace_id, "面试复盘已保存")


# ---------------- M9 ----------------
@router.get("/mentor/students", response_model=Result[dict])
async def mentor_students(request: Request, user: Annotated[CurrentUser, Depends(current_user)]):
    items = await _service(request).mentor_students(int(user.user_id), user.role_code)
    return success({"items": items, "total": len(items)}, request.state.trace_id)


@router.get("/mentor/students/{student_id}", response_model=Result[dict])
async def mentor_detail(
    student_id: int, request: Request, user: Annotated[CurrentUser, Depends(current_user)]
):
    return success(
        await _service(request).mentor_detail(int(user.user_id), student_id, user.role_code),
        request.state.trace_id,
    )


@router.post("/mentor/plans/{plan_id}/comments", response_model=Result[dict])
async def mentor_comment(
    plan_id: int,
    payload: CommentCreate,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
):
    data = await _service(request).add_comment(
        int(user.user_id),
        payload.student_id,
        plan_id,
        payload.content,
        user.role_code,
        request.state.trace_id,
    )
    return success(data, request.state.trace_id)


@router.post("/mentor/students/{student_id}/appointments", response_model=Result[dict])
async def appointment(
    student_id: int,
    payload: AppointmentCreate,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
):
    data = await _service(request).appointment(
        int(user.user_id),
        student_id,
        payload.model_dump(mode="json"),
        user.role_code,
        request.state.trace_id,
    )
    return success(data, request.state.trace_id)


@router.post("/mentor/students/{student_id}/tickets", response_model=Result[dict])
async def create_ticket(
    student_id: int,
    payload: TicketCreate,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
):
    data = await _service(request).create_ticket(
        int(user.user_id),
        student_id,
        payload.model_dump(mode="json"),
        user.role_code,
        request.state.trace_id,
    )
    return success(data, request.state.trace_id, "帮扶跟进工单已创建")


@router.patch("/mentor/engagements/{event_id}", response_model=Result[dict])
async def update_engagement(
    event_id: int,
    payload: EngagementUpdate,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
):
    data = await _service(request).update_engagement(
        int(user.user_id),
        user.role_code,
        event_id,
        payload.model_dump(exclude_unset=True),
        request.state.trace_id,
    )
    return success(data, request.state.trace_id, "协同状态已更新")


@router.get("/collaboration", response_model=Result[dict])
async def collaboration(request: Request, user: Annotated[CurrentUser, Depends(current_user)]):
    items = await _service(request).collaboration(int(user.user_id))
    return success({"items": items, "total": len(items)}, request.state.trace_id)


# ---------------- M10 ----------------
@router.get("/admin/dashboard", response_model=Result[dict])
async def admin_dashboard(request: Request, user: Annotated[CurrentUser, Depends(current_user)]):
    return success(await _service(request).dashboard(user.role_code), request.state.trace_id)


@router.get("/admin/dashboard/trend", response_model=Result[dict])
async def admin_dashboard_trend(
    request: Request, user: Annotated[CurrentUser, Depends(current_user)]
):
    items = await _service(request).dashboard_trend(user.role_code)
    return success({"items": items}, request.state.trace_id)


@router.get("/admin/export/students", response_model=Result[dict])
async def export_students(request: Request, user: Annotated[CurrentUser, Depends(current_user)]):
    items = await _service(request).export_students(
        user.role_code, actor_id=int(user.user_id), trace_id=request.state.trace_id
    )
    return success({"items": items, "total": len(items), "masked": True}, request.state.trace_id)


@router.get("/admin/export/students.csv")
async def export_students_csv(
    request: Request, user: Annotated[CurrentUser, Depends(current_user)]
) -> Response:
    csv_text = await _service(request).export_students_csv(
        user.role_code, int(user.user_id), request.state.trace_id
    )
    return Response(
        content="\ufeff" + csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="masked-students-export.csv"'},
    )


@router.get("/admin/dict", response_model=Result[dict])
async def admin_list_dict(
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
    dict_type: str | None = None,
):
    items = await _service(request).list_dicts(user.role_code, dict_type)
    return success({"items": items, "total": len(items)}, request.state.trace_id)


@router.post("/admin/dict", response_model=Result[dict], status_code=status.HTTP_201_CREATED)
async def admin_publish_dict(
    payload: DictPublish,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
):
    item = await _service(request).publish_dict(
        user.role_code, int(user.user_id), payload.model_dump(), request.state.trace_id
    )
    return success(item, request.state.trace_id, "字典版本已发布")


@router.put("/admin/warning-rules/{dict_id}", response_model=Result[dict])
async def admin_update_warning_rule(
    dict_id: int,
    payload: WarningRuleUpdate,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
):
    item = await _service(request).update_warning_rule(
        user.role_code,
        int(user.user_id),
        dict_id,
        payload.model_dump(exclude_unset=True),
        request.state.trace_id,
    )
    return success(item, request.state.trace_id, "预警规则已更新")


@router.get("/admin/ai-config", response_model=Result[dict])
async def admin_get_ai_config(
    request: Request, user: Annotated[CurrentUser, Depends(current_user)]
):
    return success(await _service(request).get_ai_config(user.role_code), request.state.trace_id)


@router.put("/admin/ai-config", response_model=Result[dict])
async def admin_update_ai_config(
    payload: AIConfigUpdate,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
):
    data = await _service(request).update_ai_config(
        user.role_code,
        int(user.user_id),
        payload.model_dump(exclude_unset=True),
        request.state.trace_id,
    )
    return success(data, request.state.trace_id, "AI 参数已更新")


@router.post("/admin/ai-config/test", response_model=Result[dict])
async def admin_test_ai_config(
    request: Request, user: Annotated[CurrentUser, Depends(current_user)]
):
    data = await _service(request).test_ai_config(
        user.role_code, int(user.user_id), request.state.trace_id
    )
    return success(data, request.state.trace_id)


@router.get("/admin/users", response_model=Result[dict])
async def admin_list_users(
    request: Request, user: Annotated[CurrentUser, Depends(current_user)]
):
    items = await _service(request).list_users(user.role_code)
    return success({"items": items, "total": len(items)}, request.state.trace_id)


@router.patch("/admin/users/{target_user_id}/status", response_model=Result[dict])
async def admin_update_user_status(
    target_user_id: int,
    payload: UserStatusUpdate,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
):
    data = await _service(request).update_user_status(
        user.role_code,
        int(user.user_id),
        target_user_id,
        payload.account_status,
        request.state.trace_id,
    )
    return success(data, request.state.trace_id, "账号状态已更新")
