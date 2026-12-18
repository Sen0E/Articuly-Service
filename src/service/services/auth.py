import hmac
import logging
from datetime import datetime, timedelta, timezone

import jwt
from psycopg import errors
from starlette import status

from .. import db
from ..core import config, mailer, security
from ..repositories import refresh_token as refresh_token_repository
from ..repositories import user as user_repository
from ..repositories import verification_code as verification_code_repository
from ..schemas import RegisterRequest, TokenResponse, UserOut
from .errors import ServiceError

logger = logging.getLogger(__name__)

_AUTH_HEADERS = {"WWW-Authenticate": "Bearer"}
_REGISTER_PURPOSE = "register"


def _issue_tokens(conn, user_id: int) -> TokenResponse:
    access_token, expires_in = security.create_access_token(user_id)
    refresh_token, expires_at = security.create_refresh_token(user_id)
    refresh_token_repository.create(
        conn,
        user_id,
        security.hash_token(refresh_token),
        expires_at,
    )
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=expires_in,
    )


def send_register_code(email: str) -> dict[str, str | int]:
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=config.VERIFICATION_CODE_TTL_MINUTES)
    code = security.generate_verification_code()

    with db.connect() as conn:
        if user_repository.get_by_email(conn, email) is not None:
            raise ServiceError(status.HTTP_409_CONFLICT, "该邮箱已注册")

        last = verification_code_repository.get_latest(conn, email, _REGISTER_PURPOSE)
        if (
            last is not None
            and (now - last["created_at"]).total_seconds()
            < config.VERIFICATION_CODE_COOLDOWN_SECONDS
        ):
            raise ServiceError(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "发送过于频繁，请稍后再试",
            )

        verification_code_repository.invalidate_active(
            conn, email, _REGISTER_PURPOSE, now
        )
        verification_code_repository.create(
            conn,
            email,
            _REGISTER_PURPOSE,
            security.hash_verification_code(email, code),
            expires_at,
        )
        try:
            mailer.send_verification_code(email, code)
        except Exception:
            logger.exception("Failed to send verification code to %s", email)
            raise ServiceError(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "验证码发送失败，请稍后重试",
            )

    return {
        "message": "验证码已发送",
        "expires_in": config.VERIFICATION_CODE_TTL_MINUTES * 60,
    }


def register(body: RegisterRequest) -> UserOut:
    try:
        with db.connect() as conn:
            if user_repository.get_by_email(conn, body.email) is not None:
                raise ServiceError(status.HTTP_409_CONFLICT, "该邮箱已注册")

            now = datetime.now(timezone.utc)
            code_row = verification_code_repository.get_active_for_update(
                conn, body.email, _REGISTER_PURPOSE, now
            )
            if code_row is None or not hmac.compare_digest(
                code_row["code_hash"],
                security.hash_verification_code(body.email, body.code),
            ):
                raise ServiceError(
                    status.HTTP_400_BAD_REQUEST,
                    "验证码错误或已过期",
                )

            verification_code_repository.mark_used(conn, code_row["id"], now)
            user = user_repository.create(
                conn,
                body.email,
                security.hash_password(body.password),
            )
    except errors.UniqueViolation:
        raise ServiceError(status.HTTP_409_CONFLICT, "该邮箱已注册")
    return UserOut.model_validate(user)


def login(email: str, password: str) -> TokenResponse:
    with db.connect() as conn:
        user = user_repository.get_by_email(conn, email)
        if user is None or not security.verify_password(password, user["password_hash"]):
            raise ServiceError(
                status.HTTP_401_UNAUTHORIZED,
                "邮箱或密码错误",
                headers=_AUTH_HEADERS,
            )
        return _issue_tokens(conn, user["id"])


def refresh(refresh_token: str) -> TokenResponse:
    try:
        payload = security.decode_token(refresh_token, "refresh")
        user_id = int(payload["sub"])
    except (ValueError, KeyError, jwt.InvalidTokenError):
        raise ServiceError(
            status.HTTP_401_UNAUTHORIZED,
            "无效的 refresh_token",
            headers=_AUTH_HEADERS,
        )

    with db.connect() as conn:
        row = refresh_token_repository.get_active_for_update(
            conn,
            security.hash_token(refresh_token),
            datetime.now(timezone.utc),
        )
        if row is None or row["user_id"] != user_id:
            raise ServiceError(
                status.HTTP_401_UNAUTHORIZED,
                "refresh_token 已失效",
                headers=_AUTH_HEADERS,
            )
        if user_repository.get_by_id(conn, user_id) is None:
            raise ServiceError(
                status.HTTP_401_UNAUTHORIZED,
                "用户不存在",
                headers=_AUTH_HEADERS,
            )
        refresh_token_repository.revoke(
            conn,
            row["id"],
            datetime.now(timezone.utc),
        )
        return _issue_tokens(conn, user_id)
