from starlette import status

from .. import db
from ..repositories import user as user_repository
from .errors import ServiceError


def get_current_user(user_id: int) -> dict:
    with db.connect() as conn:
        user = user_repository.get_by_id(conn, user_id)
    if user is None:
        raise ServiceError(
            status.HTTP_401_UNAUTHORIZED,
            "用户不存在",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user
