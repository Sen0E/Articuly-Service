import logging
from dataclasses import dataclass
from typing import Any, AsyncIterator

from openai import AsyncOpenAI

from . import config

logger = logging.getLogger(__name__)


class LlmError(Exception):
    pass


@dataclass
class ChatResult:
    content: str
    reasoning_content: str | None = None


@dataclass
class ChatDelta:
    content: str = ""
    reasoning_content: str = ""


def is_configured() -> bool:
    return bool(config.LLM_API_KEY and config.LLM_MODEL)


def _ensure_configured() -> None:
    if not is_configured():
        raise LlmError("大模型服务未配置")


def _reasoning_content(obj: Any) -> str | None:
    value = getattr(obj, "reasoning_content", None)
    if value is None:
        extra = getattr(obj, "model_extra", None) or {}
        value = extra.get("reasoning_content")
    return value or None


def _build_kwargs(
    messages: list[dict[str, Any]],
    *,
    model: str | None,
    stream: bool,
    response_format: dict[str, Any] | None,
    temperature: float | None,
    max_tokens: int | None,
    top_p: float | None = None,
    presence_penalty: float | None = None,
    frequency_penalty: float | None = None,
) -> dict[str, Any]:
    kwargs: dict[str, Any] = {
        "model": model or config.LLM_MODEL,
        "messages": messages,
        "stream": stream,
        "temperature": (
            config.LLM_TEMPERATURE if temperature is None else temperature
        ),
        "max_tokens": config.LLM_MAX_TOKENS if max_tokens is None else max_tokens,
    }
    if response_format is not None:
        kwargs["response_format"] = response_format
    if top_p is not None:
        kwargs["top_p"] = top_p
    if presence_penalty is not None:
        kwargs["presence_penalty"] = presence_penalty
    if frequency_penalty is not None:
        kwargs["frequency_penalty"] = frequency_penalty

    extra_body: dict[str, Any] = {}
    if config.LLM_ENABLE_THINKING:
        extra_body["enable_thinking"] = True
        extra_body["thinking_budget"] = config.LLM_THINKING_BUDGET
    if extra_body:
        kwargs["extra_body"] = extra_body
    return kwargs


def _client(timeout: float | None = None) -> AsyncOpenAI:
    return AsyncOpenAI(
        api_key=config.LLM_API_KEY,
        base_url=config.LLM_BASE_URL,
        timeout=config.LLM_TIMEOUT_SECONDS if timeout is None else timeout,
    )


async def chat_completion(
    messages: list[dict[str, Any]],
    *,
    model: str | None = None,
    response_format: dict[str, Any] | None = None,
    temperature: float | None = None,
    max_tokens: int | None = None,
    top_p: float | None = None,
    presence_penalty: float | None = None,
    frequency_penalty: float | None = None,
    timeout: float | None = None,
) -> ChatResult:
    _ensure_configured()
    try:
        async with _client(timeout) as client:
            response = await client.chat.completions.create(
                **_build_kwargs(
                    messages,
                    model=model,
                    stream=False,
                    response_format=response_format,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    top_p=top_p,
                    presence_penalty=presence_penalty,
                    frequency_penalty=frequency_penalty,
                )
            )
    except Exception as exc:
        logger.exception("LLM chat completion failed")
        raise LlmError("大模型服务调用失败") from exc

    if not response.choices:
        raise LlmError("大模型未返回内容")
    message = response.choices[0].message
    return ChatResult(
        content=message.content or "",
        reasoning_content=_reasoning_content(message),
    )


async def stream_chat_completion(
    messages: list[dict[str, Any]],
    *,
    model: str | None = None,
    temperature: float | None = None,
    max_tokens: int | None = None,
    timeout: float | None = None,
) -> AsyncIterator[ChatDelta]:
    _ensure_configured()
    try:
        async with _client(timeout) as client:
            stream = await client.chat.completions.create(
                **_build_kwargs(
                    messages,
                    model=model,
                    stream=True,
                    response_format=None,
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
            )
            try:
                async for chunk in stream:
                    if not chunk.choices:
                        continue
                    delta = chunk.choices[0].delta
                    content = getattr(delta, "content", None) or ""
                    reasoning = _reasoning_content(delta) or ""
                    if content or reasoning:
                        yield ChatDelta(
                            content=content,
                            reasoning_content=reasoning,
                        )
            finally:
                await stream.close()
    except LlmError:
        raise
    except Exception as exc:
        logger.exception("LLM streaming chat completion failed")
        raise LlmError("大模型服务调用失败") from exc


async def create_embeddings(
    texts: list[str],
    *,
    model: str | None = None,
    timeout: float | None = None,
) -> list[list[float]]:
    _ensure_configured()
    if not texts:
        return []
    try:
        async with _client(timeout) as client:
            response = await client.embeddings.create(
                model=model or config.LLM_EMBEDDING_MODEL,
                input=texts,
            )
    except Exception as exc:
        logger.exception("LLM embedding request failed")
        raise LlmError("大模型 embedding 服务调用失败") from exc

    items = sorted(response.data, key=lambda item: item.index)
    return [list(item.embedding) for item in items]
