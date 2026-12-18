from fastapi import APIRouter
from starlette import status

from ...schemas import (
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
    SendCodeRequest,
    TokenResponse,
    UserOut,
)
from ...services import auth as auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/send-code",
    status_code=status.HTTP_202_ACCEPTED,
    summary="发送注册验证码",
    description="向任意邮箱发送 6 位注册验证码，10 分钟内有效；同一邮箱 60 秒内不能重复发送。",
    responses={
        409: {"description": "该邮箱已注册"},
        429: {"description": "发送过于频繁，请稍后再试"},
        503: {"description": "验证码邮件发送失败"},
    },
)
def send_code(body: SendCodeRequest) -> dict[str, str | int]:
    return auth_service.send_register_code(body.email)


@router.post(
    "/register",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
    summary="邮箱注册",
    description="校验邮箱验证码后创建用户，支持任意邮箱。",
    responses={
        400: {"description": "验证码错误或已过期"},
        409: {"description": "该邮箱已注册"},
    },
)
def register(body: RegisterRequest) -> UserOut:
    return auth_service.register(body)


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="邮箱密码登录",
    description="登录成功后返回 access_token 和 refresh_token。",
    responses={401: {"description": "邮箱或密码错误"}},
)
def login(body: LoginRequest) -> TokenResponse:
    return auth_service.login(body.email, body.password)


@router.post(
    "/refresh",
    response_model=TokenResponse,
    summary="刷新 Token",
    description="使用 refresh_token 换取新的 token 对，旧 refresh_token 立即失效。",
    responses={401: {"description": "refresh_token 无效、已失效或已过期"}},
)
def refresh(body: RefreshRequest) -> TokenResponse:
    return auth_service.refresh(body.refresh_token)
