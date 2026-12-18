import json
import logging
from typing import Any, AsyncIterator

from pydantic import ValidationError
from starlette import status

from ..core import llm
from ..core.llm import LlmError
from ..schemas import (
    CorrectionItem,
    SpeechFeedbackRequest,
    SpeechFeedbackResponse,
)
from .errors import ServiceError

logger = logging.getLogger(__name__)

_FEEDBACK_SYSTEM_PROMPT = """你是一名专业的口语发音评测老师。请根据给定的语音评测结果，生成中文点评和纠错建议。

评分与字段说明：
- MatchTag：0 匹配、1 新增（多读）、2 缺少（漏读）、3 错读、4 未录入、5 标点符号
- PronAccuracy：发音精准度；PronFluency：流利度；PronCompletion：完整度/切题度
- 单词纠错模式（eval_mode=4）顶层分数为 0-1 一分制，其余模式一般为百分制
- Words 为单词级评测结果，PhoneInfos 为音素级结果，Tone 为声调检测结果

要求：
1. 只返回一个 JSON 对象，不要输出 Markdown 代码块或额外说明。
2. JSON 格式：
{
  "comment": "整体点评",
  "corrections": [
    {"word": "有问题的词", "issue": "问题说明", "suggestion": "纠正建议"}
  ],
  "suggestions": ["进一步练习建议"]
}
3. 只分析评测结果中实际存在的词和音素，不要编造内容。
4. 使用中文，点评简洁、具体、可执行。"""

_STREAM_SYSTEM_PROMPT = """你是一名专业的口语发音评测老师。请根据给定的语音评测结果，用中文输出 Markdown 格式的点评，包含以下部分：
## 整体点评
## 问题与纠正建议
## 练习建议
只分析评测结果中实际存在的词和音素，不要编造内容；使用中文，内容简洁、具体、可执行；不要输出 JSON。"""


def ensure_configured() -> None:
    if not llm.is_configured():
        raise ServiceError(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "大模型服务未配置",
        )


def _context(request: SpeechFeedbackRequest) -> str:
    return json.dumps(
        {
            "ref_text": request.ref_text,
            "eval_mode": int(request.eval_mode),
            "server_engine_type": request.server_engine_type,
            "result": request.result.model_dump(),
        },
        ensure_ascii=False,
    )


def _messages(request: SpeechFeedbackRequest, system_prompt: str) -> list[dict[str, Any]]:
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": _context(request)},
    ]


def _strip_code_fence(content: str) -> str:
    text = content.strip()
    if not text.startswith("```"):
        return text
    lines = text.splitlines()
    if lines and lines[0].startswith("```"):
        lines = lines[1:]
    if lines and lines[-1].strip() == "```":
        lines = lines[:-1]
    return "\n".join(lines).strip()


async def generate_feedback(
    request: SpeechFeedbackRequest,
) -> SpeechFeedbackResponse:
    ensure_configured()
    try:
        result = await llm.chat_completion(
            _messages(request, _FEEDBACK_SYSTEM_PROMPT),
            response_format={"type": "json_object"},
        )
    except LlmError:
        raise ServiceError(
            status.HTTP_502_BAD_GATEWAY,
            "大模型服务调用失败",
        )

    content = _strip_code_fence(result.content)
    if not content:
        raise ServiceError(
            status.HTTP_502_BAD_GATEWAY,
            "大模型未返回内容",
        )

    try:
        data = json.loads(content)
        return SpeechFeedbackResponse.model_validate(data)
    except (json.JSONDecodeError, ValidationError):
        logger.exception("Invalid LLM feedback content: %s", content[:500])
        raise ServiceError(
            status.HTTP_502_BAD_GATEWAY,
            "大模型返回内容格式异常",
        )


async def stream_feedback(
    request: SpeechFeedbackRequest,
) -> AsyncIterator[dict[str, str]]:
    ensure_configured()
    messages = _messages(request, _STREAM_SYSTEM_PROMPT)
    try:
        async for delta in llm.stream_chat_completion(messages):
            event: dict[str, str] = {}
            if delta.content:
                event["content"] = delta.content
            if delta.reasoning_content:
                event["reasoning_content"] = delta.reasoning_content
            if event:
                yield event
    except LlmError:
        logger.exception("LLM streaming feedback failed")
        yield {"error": "大模型服务调用失败"}
