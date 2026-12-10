from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request

from app.core.dependencies import CurrentUser, current_access_context, current_user
from app.domain.access import AccessContext
from app.schemas.profile import (
    ProfileResponse,
    ProfileUpdate,
    StudentProfileResponse,
    StudentProfileUpdate,
)
from app.schemas.result import Result, success
from app.services.profiles import ProfileService, StudentProfileService

router = APIRouter(prefix="/profiles", tags=["学生档案"])
new_router = APIRouter(prefix="/students/me/profile", tags=["学生档案"])


def _service(request: Request) -> ProfileService:
    return request.app.state.profile_service


def _new_service(request: Request) -> StudentProfileService:
    return request.app.state.student_profile_service


@router.get("/me", response_model=ProfileResponse)
async def get_own_profile(
    request: Request,
    context: Annotated[AccessContext, Depends(current_access_context)],
) -> ProfileResponse:
    return ProfileResponse.model_validate(
        await _service(request).get(context, context.user_id), from_attributes=True
    )


@router.put("/me", response_model=ProfileResponse)
async def update_own_profile(
    payload: ProfileUpdate,
    request: Request,
    context: Annotated[AccessContext, Depends(current_access_context)],
) -> ProfileResponse:
    return ProfileResponse.model_validate(
        await _service(request).update_own(context, payload), from_attributes=True
    )


@router.get("/{student_id}", response_model=ProfileResponse)
async def get_student_profile(
    student_id: UUID,
    request: Request,
    context: Annotated[AccessContext, Depends(current_access_context)],
) -> ProfileResponse:
    return ProfileResponse.model_validate(
        await _service(request).get(context, student_id), from_attributes=True
    )


def _response(profile) -> StudentProfileResponse:
    data = StudentProfileService.snapshot(profile)
    return StudentProfileResponse.model_validate(data)


@new_router.get("", response_model=Result[StudentProfileResponse])
async def get_new_own_profile(
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
) -> Result[StudentProfileResponse]:
    profile = await _new_service(request).get_own(user)
    return success(_response(profile), request.state.trace_id)


@new_router.put("", response_model=Result[StudentProfileResponse])
async def update_new_own_profile(
    payload: StudentProfileUpdate,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
) -> Result[StudentProfileResponse]:
    profile = await _new_service(request).update_own(
        user,
        payload,
        trace_id=request.state.trace_id,
    )
    return success(_response(profile), request.state.trace_id, "档案已保存")
