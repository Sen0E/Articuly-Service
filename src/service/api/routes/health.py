import logging

from fastapi import APIRouter
from starlette import status

from ... import db
from ...services.errors import ServiceError

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])


@router.get(
    "/health",
    summary="健康检查",
    description="检查服务和 PostgreSQL 数据库连接是否正常。",
    responses={503: {"description": "数据库不可用"}},
)
def health() -> dict[str, str]:
    try:
        db.check_connection()
    except Exception:
        logger.exception("Database health check failed")
        raise ServiceError(status.HTTP_503_SERVICE_UNAVAILABLE, "database unavailable")
    return {"status": "ok", "database": "connected"}
