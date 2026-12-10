from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile, status
from pydantic import BaseModel, Field

from app.core.dependencies import CurrentUser, current_user
from app.core.errors import ForbiddenError
from app.schemas.result import Result, success
from app.services.resume_v1 import ResumeV1Service

router = APIRouter(tags=["简历与能力画像"])


class ParsedItemsUpdate(BaseModel):
    items: list[dict] = Field(max_length=200)


class ProfileRecompute(BaseModel):
    reason: str = Field(min_length=1, max_length=64)


def _student(user: CurrentUser) -> int:
    if user.role_code != "student":
        raise ForbiddenError("只有学生可以管理简历与能力画像")
    return int(user.user_id)


def _service(request: Request) -> ResumeV1Service:
    return request.app.state.resume_v1_service


def _document(item) -> dict:
    return {
        "document_id": item.document_id,
        "file_name": item.file_name,
        "file_type": item.file_type,
        "file_size": item.file_size,
        "file_purpose": item.file_purpose,
        "parse_status": item.parse_status,
        "parse_error": item.parse_error,
        "parse_attempts": item.parse_attempts,
        "parsed_items": item.parsed_items,
        "item_count": item.item_count,
        "confirmed_at": item.confirmed_at,
    }


def _profile(item) -> dict:
    return {
        "profile_id": item.profile_id,
        "version_no": item.version_no,
        "dimension_scores": item.dimension_scores,
        "evidence": item.evidence,
        "coverage_rate": item.coverage_rate,
        "rule_version": item.rule_version,
        "created_reason": item.created_reason,
        "evidence_count": item.evidence_count,
    }


@router.post("/resumes", response_model=Result[dict], status_code=status.HTTP_201_CREATED)
async def upload_resume(
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
    file: Annotated[UploadFile, File()],
    purpose: Annotated[str | None, Form()] = None,
):
    item = await _service(request).upload(
        _student(user),
        file.filename or "",
        file.content_type or "",
        await file.read(),
        purpose,
    )
    return success(_document(item), request.state.trace_id)


@router.get("/resumes", response_model=Result[list[dict]])
async def list_resumes(
    request: Request, user: Annotated[CurrentUser, Depends(current_user)]
):
    items = await _service(request).list_documents(_student(user))
    return success([_document(item) for item in items], request.state.trace_id)


@router.get("/resumes/{document_id}", response_model=Result[dict])
async def get_resume(
    document_id: int, request: Request, user: Annotated[CurrentUser, Depends(current_user)]
):
    item = await _service(request).get(_student(user), document_id)
    return success(_document(item), request.state.trace_id)


@router.post("/resumes/{document_id}/retry", response_model=Result[dict])
async def retry_resume(
    document_id: int, request: Request, user: Annotated[CurrentUser, Depends(current_user)]
):
    item = await _service(request).retry(_student(user), document_id, request.state.trace_id)
    return success(_document(item), request.state.trace_id, "已重新解析简历")


@router.put("/resumes/{document_id}/items", response_model=Result[dict])
async def update_resume_items(
    document_id: int,
    payload: ParsedItemsUpdate,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
):
    item = await _service(request).update_items(
        _student(user), document_id, payload.items, request.state.trace_id
    )
    return success(_document(item), request.state.trace_id)


@router.post("/resumes/{document_id}/confirm", response_model=Result[dict])
async def confirm_resume(
    document_id: int, request: Request, user: Annotated[CurrentUser, Depends(current_user)]
):
    item = await _service(request).confirm(
        _student(user), document_id, request.state.trace_id
    )
    return success(_document(item), request.state.trace_id)


@router.get("/competency/profiles/current", response_model=Result[dict])
async def current_profile(
    request: Request, user: Annotated[CurrentUser, Depends(current_user)]
):
    item = await _service(request).current_profile(_student(user))
    return success(_profile(item), request.state.trace_id)


@router.get("/competency/profiles", response_model=Result[list[dict]])
async def profile_history(
    request: Request, user: Annotated[CurrentUser, Depends(current_user)]
):
    items = await _service(request).profile_history(_student(user))
    return success([_profile(item) for item in items], request.state.trace_id)


@router.get("/competency/profiles/compare", response_model=Result[dict])
async def compare_profiles(
    from_version: int,
    to_version: int,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
):
    data = await _service(request).compare_profiles(
        _student(user), from_version, to_version
    )
    return success(data, request.state.trace_id)


@router.post("/competency/profiles/recompute", response_model=Result[dict])
async def recompute_profile(
    payload: ProfileRecompute,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
):
    item = await _service(request).recompute(
        _student(user), payload.reason, request.state.trace_id
    )
    return success(_profile(item), request.state.trace_id)
