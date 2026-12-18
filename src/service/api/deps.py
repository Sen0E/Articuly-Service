import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from starlette import status

from ..core import security
from ..services import user as user_service
from ..services.errors import ServiceError

bearer_scheme = HTTPBearer(auto_error=False)

_AUTH_HEADERS = {"WWW-Authenticate": "Bearer"}


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict:
    if credentials is None:
        raise ServiceError(
            status.HTTP_401_UNAUTHORIZED,
            "未提供认证信息",
            headers=_AUTH_HEADERS,
        )
    try:
        payload = security.decode_token(credentials.credentials, "access")
        user_id = int(payload["sub"])
    except (ValueError, KeyError, jwt.InvalidTokenError):
        raise ServiceError(
            status.HTTP_401_UNAUTHORIZED,
            "无效或过期的 access_token",
            headers=_AUTH_HEADERS,
        )
    return user_service.get_current_user(user_id)
