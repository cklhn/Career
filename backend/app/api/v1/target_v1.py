from datetime import date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, Field

from app.core.dependencies import CurrentUser, current_user
from app.schemas.result import Result, success
from app.services.target_v1 import TargetV1Service

router = APIRouter(tags=["目标岗位与院校库"])


class TargetCreate(BaseModel):
    target_type: Literal["POSITION", "PROGRAM"]
    target_code: str = Field(min_length=1, max_length=64)
    target_name: str = Field(min_length=1, max_length=128)
    category: str | None = None
    org_name: str | None = None
    industry_code: str | None = None
    requirements: list[dict] = Field(default_factory=list)
    materials: list[dict] = Field(default_factory=list)
    deadlines: list[dict] = Field(default_factory=list)
    location_scope: list[str] = Field(default_factory=list)
    salary_range: str | None = None
    source_name: str = Field(min_length=1, max_length=128)
    source_date: date | None = None
    verified_at: datetime | None = None
    academic_year: str | None = None
    version_no: str = "1.0"
    source_type: str = "OFFICIAL"
    source_url: str | None = None
    requirement_version: str = "1.0"


class TargetUpdate(BaseModel):
    target_name: str | None = None
    category: str | None = None
    org_name: str | None = None
    industry_code: str | None = None
    requirements: list[dict] | None = None
    materials: list[dict] | None = None
    deadlines: list[dict] | None = None
    location_scope: list[str] | None = None
    salary_range: str | None = None
    source_name: str | None = None
    source_date: date | None = None
    verified_at: datetime | None = None
    academic_year: str | None = None
    source_url: str | None = None


class TargetStatusUpdate(BaseModel):
    status: Literal["DRAFT", "PUBLISHED", "EXPIRED"]


def _service(request: Request) -> TargetV1Service:
    return request.app.state.target_v1_service


def _admin(user: CurrentUser) -> bool:
    return user.role_code in {"employment_admin", "system_admin", "admin"}


@router.get("/targets", response_model=Result[dict])
async def search_targets(
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
    target_type: str | None = None,
    category: str | None = None,
    keyword: str | None = None,
):
    items = await _service(request).search(target_type, category, keyword, _admin(user))
    return success(
        {"items": [_service(request).snapshot(item) for item in items], "total": len(items)},
        request.state.trace_id,
    )


@router.get("/targets/compare", response_model=Result[list[dict]])
async def compare_targets(
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
    target_ids: Annotated[list[int], Query(min_length=1, max_length=3)],
):
    data = await _service(request).compare(int(user.user_id), target_ids)
    return success(data, request.state.trace_id)


@router.get("/targets/{target_id}", response_model=Result[dict])
async def target_detail(
    target_id: int, request: Request, user: Annotated[CurrentUser, Depends(current_user)]
):
    item = await _service(request).get(target_id, _admin(user))
    return success(_service(request).snapshot(item), request.state.trace_id)


@router.post("/targets", response_model=Result[dict], status_code=status.HTTP_201_CREATED)
async def create_target(
    payload: TargetCreate,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
):
    item = await _service(request).create(
        payload.model_dump(), int(user.user_id), user.role_code, request.state.trace_id
    )
    return success(_service(request).snapshot(item), request.state.trace_id)


@router.put("/targets/{target_id}", response_model=Result[dict])
async def update_target(
    target_id: int,
    payload: TargetUpdate,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
):
    item = await _service(request).update(
        target_id,
        payload.model_dump(exclude_unset=True),
        int(user.user_id),
        user.role_code,
        request.state.trace_id,
    )
    return success(_service(request).snapshot(item), request.state.trace_id)


@router.patch("/targets/{target_id}/status", response_model=Result[dict])
async def update_target_status(
    target_id: int,
    payload: TargetStatusUpdate,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
):
    item = await _service(request).change_status(
        target_id,
        payload.status,
        int(user.user_id),
        user.role_code,
        request.state.trace_id,
    )
    return success(_service(request).snapshot(item), request.state.trace_id)


@router.get("/dict/skills", response_model=Result[list[dict]])
async def skills(
    request: Request,
    _user: Annotated[CurrentUser, Depends(current_user)],
    prefix: str | None = None,
):
    return success(await _service(request).skills(prefix), request.state.trace_id)
