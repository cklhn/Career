from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response

from app.core.dependencies import CurrentUser, current_user
from app.core.errors import ForbiddenError
from app.schemas.mentor_relation import AuditEventResponse
from app.schemas.result import Result, success

router = APIRouter(prefix="/audit-events", tags=["审计事件"])


@router.get("", response_model=Result[list[AuditEventResponse]])
async def list_audit_events(
    request: Request,
    response: Response,
    user: Annotated[CurrentUser, Depends(current_user)],
    limit: Annotated[int, Query(ge=1, le=200)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    action_code: str | None = None,
    module_code: str | None = None,
    event_type: str | None = None,
    keyword: str | None = None,
) -> Result[list[AuditEventResponse]]:
    if user.role_code not in {"system_admin", "admin"}:
        raise ForbiddenError("仅系统管理员有权查询安全审计日志")
    events = await request.app.state.event_service.list_recent(500)
    if action_code:
        events = [item for item in events if item.action_code == action_code]
    if module_code:
        events = [item for item in events if item.module_code == module_code]
    if event_type:
        events = [item for item in events if item.event_type == event_type]
    if keyword and keyword.strip():
        kw = keyword.strip().lower()
        events = [
            item
            for item in events
            if any(
                kw in str(val or "").lower()
                for val in (
                    item.action_code,
                    item.module_code,
                    item.biz_type,
                    item.actor_role,
                    item.result,
                    item.title,
                    item.content,
                )
            )
        ]
    total = len(events)
    response.headers["X-Total-Count"] = str(total)
    page = events[offset : offset + limit]
    data = [
        AuditEventResponse(
            event_id=item.event_id,
            event_type=item.event_type,
            actor_id=item.actor_id,
            actor_role=item.actor_role,
            module_code=item.module_code,
            action_code=item.action_code,
            biz_type=item.biz_type,
            biz_id=item.biz_id,
            result=item.result,
            trace_id=item.trace_id,
            from_status=item.from_status,
            to_status=item.to_status,
            reason=item.reason,
            created_at=item.created_at,
        )
        for item in page
    ]
    return success(data, request.state.trace_id)
