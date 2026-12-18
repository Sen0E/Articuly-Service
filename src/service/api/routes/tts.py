from fastapi import APIRouter, Depends
from fastapi.responses import Response, StreamingResponse

from ...schemas import TtsRequest
from ...services import tts as tts_service
from ..deps import get_current_user

router = APIRouter(prefix="/tts", tags=["tts"])

_BINARY_RESPONSES = {
    200: {
        "description": "音频二进制数据",
        "content": {
            "audio/mpeg": {},
            "audio/wav": {},
            "audio/pcm": {},
            "audio/opus": {},
        },
    },
    401: {"description": "未提供 token 或 access_token 无效/已过期"},
    422: {"description": "请求参数校验失败"},
    502: {"description": "Fish Audio 服务调用失败"},
    503: {"description": "文字转语音服务未配置"},
}


@router.post(
    "",
    summary="文字转语音",
    description=(
        "调用 Fish Audio（模型由服务端配置，默认 s3-pro-free）将文本合成为音频，"
        "直接返回音频二进制数据。需要登录后的 access_token。"
    ),
    response_class=Response,
    responses=_BINARY_RESPONSES,
)
async def synthesize(
    body: TtsRequest,
    user: dict = Depends(get_current_user),
) -> Response:
    audio, media_type = await tts_service.synthesize(body)
    return Response(
        content=audio,
        media_type=media_type,
        headers={
            "Content-Disposition": f'inline; filename="speech.{body.format}"',
        },
    )


@router.post(
    "/stream",
    summary="文字转语音（流式）",
    description=(
        "与 POST /tts 请求体相同，以分块流式方式返回音频二进制数据。"
        "需要登录后的 access_token。"
    ),
    response_class=StreamingResponse,
    responses=_BINARY_RESPONSES,
)
async def stream_synthesize(
    body: TtsRequest,
    user: dict = Depends(get_current_user),
) -> StreamingResponse:
    chunks, media_type = await tts_service.open_stream(body)
    return StreamingResponse(
        chunks,
        media_type=media_type,
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Content-Disposition": f'inline; filename="speech.{body.format}"',
        },
    )
