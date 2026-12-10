import json
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.core.dependencies import CurrentUser, current_user
from app.schemas.result import Result, success

router = APIRouter(tags=["职业规划与成长"])


class GoalCreate(BaseModel):
    target_id: int
    target_date: date | None = None
    weekly_hours: float = Field(default=5, ge=1, le=168)
    is_primary: bool = True
    priority_weight: float = Field(default=1, ge=0.01, le=9.99)
    constraints: dict | None = None
    description: str | None = Field(default=None, max_length=500)
    preference_weights: dict | None = None
    hard_constraints: dict | None = None
    soft_preferences: dict | None = None


class GoalUpdate(BaseModel):
    target_date: date | None = None
    weekly_hours: float | None = Field(default=None, ge=1, le=168)
    is_primary: bool | None = None
    priority_weight: float | None = Field(default=None, ge=0.01, le=9.99)
    constraints: dict | None = None
    goal_status: Literal["ACTIVE", "ACHIEVED", "ABANDONED", "EXPIRED"] | None = None
    description: str | None = Field(default=None, max_length=500)
    preference_weights: dict | None = None
    hard_constraints: dict | None = None
    soft_preferences: dict | None = None


class RunCreate(BaseModel):
    goal_id: int


class DraftPatch(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=120)
    summary: str | None = Field(default=None, min_length=2, max_length=1000)
    milestones: list[dict] | None = None
    draft_tasks: list[dict] | None = None
    risks: list[str] | None = None


class ReplanCreate(BaseModel):
    change_reason: str = Field(min_length=2, max_length=500)
    change_reason_code: Literal[
        "PROFILE_CHANGED", "GOAL_CHANGED", "MENTOR_ADVICE", "STUDENT_EDIT", "OTHER"
    ] = "STUDENT_EDIT"
    weekly_hours: float | None = Field(default=None, ge=1, le=168)
    target_date: date | None = None


class AgentChatCreate(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    run_uuid: str | None = None


class TaskCreate(BaseModel):
    plan_id: int | None = None
    week_no: int = Field(default=1, ge=1, le=52)
    task_title: str = Field(min_length=2, max_length=255)
    task_detail: str | None = Field(default=None, max_length=2000)
    priority: Literal["P0", "P1", "P2"] = "P1"
    estimated_hours: float = Field(default=1.5, gt=0, le=40)
    due_date: date | None = None
    acceptance_criteria: str | None = Field(default=None, max_length=500)
    milestone_no: int | None = None


class TaskUpdate(BaseModel):
    status: Literal["TODO", "DOING", "DONE", "DELAYED", "CANCELLED"]
    delay_reason: str | None = Field(default=None, max_length=500)
    due_date: date | None = None


class TaskDelayCreate(BaseModel):
    action: Literal["DELAYED", "CANCELLED"] = "DELAYED"
    reason: str = Field(min_length=2, max_length=500)
    new_due_date: date | None = None


class CheckinCreate(BaseModel):
    content: str = Field(min_length=1, max_length=2000)
    actual_hours: float = Field(ge=0.1, le=24)
    checkin_type: Literal["NORMAL", "MAKEUP"] = "NORMAL"
    makeup_reason: str | None = None
    proof: dict | None = None


class ReportCreate(BaseModel):
    week_start: date = Field(default_factory=date.today)
    force: bool = False


class ReportFeedbackCreate(BaseModel):
    action: Literal["ACCEPT", "MODIFY", "REJECT"]
    action_text: str | None = Field(default=None, max_length=1000)


class AlertStatusUpdate(BaseModel):
    status: Literal["READ", "RESOLVED", "DISMISSED"] = "RESOLVED"


def _service(request: Request):
    return request.app.state.planning_v1_service


@router.post("/goals", response_model=Result[dict], status_code=status.HTTP_201_CREATED)
async def create_goal(
    payload: GoalCreate, request: Request, user: Annotated[CurrentUser, Depends(current_user)]
):
    data = await _service(request).create_goal(
        int(user.user_id), payload.model_dump(), user.role_code, request.state.trace_id
    )
    return success(data, request.state.trace_id)


@router.get("/goals", response_model=Result[dict])
async def goals(request: Request, user: Annotated[CurrentUser, Depends(current_user)]):
    items = await _service(request).list_goals(int(user.user_id))
    return success({"items": items, "total": len(items)}, request.state.trace_id)


@router.put("/goals/{goal_id}", response_model=Result[dict])
async def update_goal(
    goal_id: int,
    payload: GoalUpdate,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
):
    data = await _service(request).update_goal(
        int(user.user_id),
        goal_id,
        payload.model_dump(exclude_unset=True),
        user.role_code,
        request.state.trace_id,
    )
    return success(data, request.state.trace_id, "目标已更新")


@router.delete("/goals/{goal_id}", response_model=Result[dict])
async def delete_goal(
    goal_id: int, request: Request, user: Annotated[CurrentUser, Depends(current_user)]
):
    data = await _service(request).delete_goal(
        int(user.user_id), goal_id, user.role_code, request.state.trace_id
    )
    return success(data, request.state.trace_id, "目标已删除")


@router.post("/agent-runs", response_model=Result[dict], status_code=status.HTTP_201_CREATED)
async def create_run(
    payload: RunCreate, request: Request, user: Annotated[CurrentUser, Depends(current_user)]
):
    data = await _service(request).generate(
        int(user.user_id), payload.goal_id, user.role_code, request.state.trace_id
    )
    return success(data, request.state.trace_id)


@router.get("/agent-runs", response_model=Result[dict])
async def list_runs(request: Request, user: Annotated[CurrentUser, Depends(current_user)]):
    items = await _service(request).list_runs(int(user.user_id))
    return success({"items": items, "total": len(items)}, request.state.trace_id)


@router.get("/agent-runs/{run_uuid}", response_model=Result[dict])
async def run_detail(
    run_uuid: str, request: Request, user: Annotated[CurrentUser, Depends(current_user)]
):
    return success(
        await _service(request).get_run(int(user.user_id), run_uuid), request.state.trace_id
    )


@router.get("/agent-runs/{run_uuid}/stream")
async def stream_run(
    run_uuid: str, request: Request, user: Annotated[CurrentUser, Depends(current_user)]
) -> StreamingResponse:
    run = await _service(request).get_run(int(user.user_id), run_uuid)

    async def event_stream():
        for step in run.get("messages") or []:
            yield f"event: step\ndata: {json.dumps(step, ensure_ascii=False, default=str)}\n\n"
        summary = {
            "run_uuid": run["run_uuid"],
            "run_status": run["run_status"],
            "generation_mode": run["generation_mode"],
            "model_name": run.get("model_name"),
            "plan_id": run.get("plan_id"),
            "retrieval_sources": run.get("retrieval_sources") or [],
        }
        yield f"event: completed\ndata: {json.dumps(summary, ensure_ascii=False, default=str)}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.post("/agent/chat", response_model=Result[dict])
async def agent_chat(
    payload: AgentChatCreate,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
):
    data = await _service(request).chat(
        int(user.user_id),
        payload.message,
        payload.run_uuid,
        user.role_code,
        request.state.trace_id,
    )
    return success(data, request.state.trace_id)


@router.get("/agent/chat", response_model=Result[dict])
async def agent_chat_history(
    request: Request, user: Annotated[CurrentUser, Depends(current_user)]
):
    return success(await _service(request).get_chat_history(int(user.user_id)), request.state.trace_id)


@router.get("/plans", response_model=Result[dict])
async def plans(request: Request, user: Annotated[CurrentUser, Depends(current_user)]):
    items = await _service(request).list_plans(int(user.user_id))
    return success({"items": items, "total": len(items)}, request.state.trace_id)


@router.get("/plans/{plan_id}", response_model=Result[dict])
async def plan_detail(
    plan_id: int, request: Request, user: Annotated[CurrentUser, Depends(current_user)]
):
    return success(
        await _service(request).get_plan(int(user.user_id), plan_id), request.state.trace_id
    )


@router.patch("/plans/{plan_id}/draft", response_model=Result[dict])
async def edit_plan_draft(
    plan_id: int,
    payload: DraftPatch,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
):
    data = await _service(request).update_draft(
        int(user.user_id),
        plan_id,
        payload.model_dump(exclude_unset=True),
        user.role_code,
        request.state.trace_id,
    )
    return success(data, request.state.trace_id, "草稿已更新")


@router.post("/plans/{plan_id}/replan", response_model=Result[dict], status_code=status.HTTP_201_CREATED)
async def replan(
    plan_id: int,
    payload: ReplanCreate,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
):
    data = await _service(request).replan(
        int(user.user_id),
        plan_id,
        payload.model_dump(),
        user.role_code,
        request.state.trace_id,
    )
    return success(data, request.state.trace_id, "已生成新版本重规划草案")


@router.post("/plans/{plan_id}/activate", response_model=Result[dict])
async def activate_plan(
    plan_id: int,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
):
    data = await _service(request).activate(
        int(user.user_id), plan_id, user.role_code, request.state.trace_id
    )
    return success(data, request.state.trace_id)


@router.get("/plans/{plan_id}/milestones", response_model=Result[dict])
async def plan_milestones(
    plan_id: int, request: Request, user: Annotated[CurrentUser, Depends(current_user)]
):
    items = await _service(request).plan_milestones(int(user.user_id), plan_id)
    return success({"items": items, "total": len(items)}, request.state.trace_id)


@router.get("/tasks", response_model=Result[dict])
async def tasks(
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
    task_status: str | None = None,
    week_no: int | None = None,
):
    items = await _service(request).list_tasks(int(user.user_id), task_status, week_no)
    return success({"items": items, "total": len(items)}, request.state.trace_id)


@router.post("/tasks", response_model=Result[dict], status_code=status.HTTP_201_CREATED)
async def create_task(
    payload: TaskCreate, request: Request, user: Annotated[CurrentUser, Depends(current_user)]
):
    data = await _service(request).create_task(
        int(user.user_id), payload.model_dump(), user.role_code, request.state.trace_id
    )
    return success(data, request.state.trace_id, "成长任务已创建")


@router.patch("/tasks/{task_id}", response_model=Result[dict])
async def update_task(
    task_id: int,
    payload: TaskUpdate,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
):
    data = await _service(request).update_task(
        int(user.user_id),
        task_id,
        payload.status,
        user.role_code,
        request.state.trace_id,
        delay_reason=payload.delay_reason,
        due_date=payload.due_date,
    )
    return success(data, request.state.trace_id)


@router.post("/tasks/{task_id}/delay", response_model=Result[dict])
async def delay_task(
    task_id: int,
    payload: TaskDelayCreate,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
):
    data = await _service(request).delay_task(
        int(user.user_id), task_id, payload.model_dump(), user.role_code, request.state.trace_id
    )
    return success(data, request.state.trace_id, "任务调整已记录")


@router.post(
    "/tasks/{task_id}/checkins", response_model=Result[dict], status_code=status.HTTP_201_CREATED
)
async def checkin(
    task_id: int,
    payload: CheckinCreate,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
):
    data = await _service(request).checkin(
        int(user.user_id),
        task_id,
        payload.model_dump(),
        idempotency_key,
        user.role_code,
        request.state.trace_id,
    )
    return success(data, request.state.trace_id)


@router.get("/tasks/{task_id}/checkins", response_model=Result[dict])
async def checkins(
    task_id: int, request: Request, user: Annotated[CurrentUser, Depends(current_user)]
):
    items = await _service(request).list_checkins(int(user.user_id), task_id)
    return success({"items": items, "total": len(items)}, request.state.trace_id)


@router.post("/weekly-reports", response_model=Result[dict], status_code=status.HTTP_201_CREATED)
async def generate_report(
    payload: ReportCreate, request: Request, user: Annotated[CurrentUser, Depends(current_user)]
):
    data = await _service(request).generate_report(
        int(user.user_id),
        payload.week_start,
        user.role_code,
        request.state.trace_id,
        force=payload.force,
    )
    return success(data, request.state.trace_id)


@router.post("/weekly-reports/{report_id}/feedback", response_model=Result[dict])
async def report_feedback(
    report_id: int,
    payload: ReportFeedbackCreate,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
):
    data = await _service(request).report_feedback(
        int(user.user_id),
        report_id,
        payload.action,
        payload.action_text,
        user.role_code,
        request.state.trace_id,
    )
    return success(data, request.state.trace_id, "周报建议反馈已保存")


@router.get("/weekly-reports", response_model=Result[dict])
async def reports(request: Request, user: Annotated[CurrentUser, Depends(current_user)]):
    items = await _service(request).list_reports(int(user.user_id))
    return success({"items": items, "total": len(items)}, request.state.trace_id)


@router.get("/events/alerts", response_model=Result[dict])
async def alerts(request: Request, user: Annotated[CurrentUser, Depends(current_user)]):
    items = await _service(request).list_alerts(int(user.user_id))
    return success({"items": items, "total": len(items)}, request.state.trace_id)


@router.patch("/events/alerts/{event_id}", response_model=Result[dict])
async def update_alert(
    event_id: int,
    payload: AlertStatusUpdate,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
):
    data = await _service(request).update_alert(int(user.user_id), event_id, payload.status)
    return success(data, request.state.trace_id, "提醒状态已更新")
