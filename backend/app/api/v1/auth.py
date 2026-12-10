from fastapi import APIRouter, Request, Response, status

from app.schemas.auth import (
    LoginRequest,
    PasswordResetRequest,
    RefreshRequest,
    RegisterRequest,
    TokenPair,
)
from app.schemas.result import Result, success
from app.services.auth import AuthService

router = APIRouter(prefix="/auth", tags=["身份认证"])
new_router = APIRouter(prefix="/auth", tags=["身份认证"])


def _service(request: Request) -> AuthService:
    return request.app.state.auth_service


@router.post("/login", response_model=TokenPair)
async def login(payload: LoginRequest, request: Request) -> TokenPair:
    return await _service(request).login(payload.identifier, payload.password)


@router.post("/refresh", response_model=TokenPair)
async def refresh(payload: RefreshRequest, request: Request) -> TokenPair:
    return await _service(request).refresh(payload.refresh_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(payload: RefreshRequest, request: Request) -> Response:
    await _service(request).logout(payload.refresh_token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@new_router.post("/login", response_model=Result[TokenPair])
async def new_login(payload: LoginRequest, request: Request) -> Result[TokenPair]:
    tokens = await _service(request).login(payload.identifier, payload.password)
    return success(tokens, request.state.trace_id)


@new_router.post(
    "/register",
    response_model=Result[TokenPair],
    status_code=status.HTTP_201_CREATED,
)
async def new_register(payload: RegisterRequest, request: Request) -> Result[TokenPair]:
    tokens = await _service(request).register(
        **payload.model_dump(),
        trace_id=request.state.trace_id,
    )
    return success(tokens, request.state.trace_id, "注册成功")


@new_router.post("/refresh", response_model=Result[TokenPair])
async def new_refresh(payload: RefreshRequest, request: Request) -> Result[TokenPair]:
    tokens = await _service(request).refresh(payload.refresh_token)
    return success(tokens, request.state.trace_id)


@new_router.post("/logout", response_model=Result[None])
async def new_logout(payload: RefreshRequest, request: Request) -> Result[None]:
    await _service(request).logout(payload.refresh_token)
    return success(None, request.state.trace_id)


@new_router.post("/password/reset", response_model=Result[None])
async def reset_password(payload: PasswordResetRequest, request: Request) -> Result[None]:
    await _service(request).reset_password(
        identifier=payload.identifier,
        verification_value=payload.verification_value,
        new_password=payload.new_password,
    )
    return success(None, request.state.trace_id, "密码已重置")
