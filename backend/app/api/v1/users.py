from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.core.dependencies import CurrentUser, current_user
from app.schemas.auth import CurrentUserResponse
from app.schemas.result import Result, success

router = APIRouter(prefix="/users", tags=["用户"])


@router.get("/me", response_model=Result[CurrentUserResponse])
async def me(
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
) -> Result[CurrentUserResponse]:
    data = CurrentUserResponse(
        user_id=int(user.user_id),
        login_name=user.login_name,
        real_name=user.real_name,
        role_code=user.role_code,
        permissions=list(user.permissions),
    )
    return success(data, request.state.trace_id)
