from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from app.core.dependencies import CurrentUser, current_user
from app.core.errors import ForbiddenError
from app.schemas.mentor_relation import AuditEventResponse
from app.schemas.result import Result, success

router = APIRouter(prefix="/audit-events", tags=["审计事件"])


@router.get("", response_model=Result[list[AuditEventResponse]])
async def list_audit_events(
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
) -> Result[list[AuditEventResponse]]:
    if user.role_code not in {"system_admin", "admin", "employment_admin"}:
        raise ForbiddenError("无权查询审计事件")
    events = await request.app.state.event_service.list_recent(limit)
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
        for item in events
    ]
    return success(data, request.state.trace_id)
