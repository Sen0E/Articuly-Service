import json

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from ...schemas import SpeechFeedbackRequest, SpeechFeedbackResponse
from ...services import feedback as feedback_service
from ..deps import get_current_user

router = APIRouter(prefix="/speech", tags=["speech"])


@router.post(
    "/feedback",
    response_model=SpeechFeedbackResponse,
    summary="生成语音评测点评与纠错建议",
    description=(
        "根据 POST /speech/evaluate 返回的评测结果，调用大模型生成中文整体点评、"
        "纠错建议和练习建议。需要登录后的 access_token。"
    ),
    responses={
        401: {"description": "未提供 token 或 access_token 无效/已过期"},
        502: {"description": "大模型服务调用失败或返回格式异常"},
        503: {"description": "大模型服务未配置"},
    },
)
async def generate_feedback(
    body: SpeechFeedbackRequest,
    user: dict = Depends(get_current_user),
) -> SpeechFeedbackResponse:
    return await feedback_service.generate_feedback(body)


_DONE = "data: [DONE]\n\n"


@router.post(
    "/feedback/stream",
    summary="流式生成语音评测点评与纠错建议",
    description=(
        "与 /speech/feedback 相同的请求体，以 SSE（text/event-stream）流式返回大模型输出。"
        "每个事件为 `data: {...}`，包含 `content`（正式回复增量）和可选的 "
        "`reasoning_content`（开启推理时的思考内容增量）；结束时返回 `data: [DONE]`。"
    ),
    responses={
        200: {
            "description": "SSE 流式响应",
            "content": {"text/event-stream": {}},
        },
        401: {"description": "未提供 token 或 access_token 无效/已过期"},
        503: {"description": "大模型服务未配置"},
    },
)
async def stream_feedback(
    body: SpeechFeedbackRequest,
    user: dict = Depends(get_current_user),
) -> StreamingResponse:
    feedback_service.ensure_configured()

    async def event_generator():
        async for event in feedback_service.stream_feedback(body):
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
        yield _DONE

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
