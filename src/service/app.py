import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from . import db
from .core.redis import close_redis
from .api.routes import (
    auth,
    conversation,
    feedback,
    health,
    sentences,
    speech,
    tts,
    users,
)
from .services.errors import ServiceError

logger = logging.getLogger(__name__)

tags_metadata = [
    {"name": "health", "description": "服务与数据库健康检查"},
    {"name": "auth", "description": "验证码发送、注册、登录与 token 刷新"},
    {"name": "users", "description": "当前用户信息（需要 JWT 鉴权）"},
    {"name": "speech", "description": "语音评测与大模型点评建议（需要 JWT 鉴权）"},
    {"name": "sentences", "description": "英语学习句子生成（需要 JWT 鉴权）"},
    {"name": "tts", "description": "文字转语音（需要 JWT 鉴权）"},
    {"name": "conversations", "description": "场景自由对话（需要 JWT 鉴权）"},
]


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        db.init_db()
    except Exception:
        logger.exception("Database initialization failed")
    try:
        yield
    finally:
        await close_redis()


app = FastAPI(
    title="Service API",
    version="0.1.0",
    description=(
        "用户服务 API。注册流程：先调用 `POST /auth/send-code` 发送邮箱验证码，"
        "再调用 `POST /auth/register` 注册；登录后返回 `access_token` 与 `refresh_token`。"
        "受保护接口需携带 `Authorization: Bearer <access_token>`。"
    ),
    openapi_tags=tags_metadata,
    lifespan=lifespan,
)
app.include_router(auth.router)
app.include_router(users.router)
app.include_router(health.router)
app.include_router(speech.router)
app.include_router(feedback.router)
app.include_router(sentences.router)
app.include_router(tts.router)
app.include_router(conversation.router)

_static_dir = Path(__file__).parent / "static"
app.mount("/test-assets", StaticFiles(directory=_static_dir), name="test-assets")


@app.get("/", include_in_schema=False)
async def root() -> RedirectResponse:
    return RedirectResponse(url="/test")


@app.get("/test", include_in_schema=False)
async def test_page() -> FileResponse:
    return FileResponse(_static_dir / "test.html")


@app.exception_handler(ServiceError)
async def service_error_handler(request: Request, exc: ServiceError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail},
        headers=exc.headers,
    )
