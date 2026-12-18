import json
import logging
from collections.abc import AsyncIterator

import httpx
from starlette import status

from ..core import config
from ..schemas import TtsRequest
from .errors import ServiceError

logger = logging.getLogger(__name__)

_MEDIA_TYPES = {
    "mp3": "audio/mpeg",
    "wav": "audio/wav",
    "pcm": "audio/pcm",
    "opus": "audio/opus",
}


def _ensure_configured() -> None:
    if not config.FISH_API_KEY:
        raise ServiceError(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "文字转语音服务未配置",
        )
    if not config.FISH_TTS_MODEL:
        raise ServiceError(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "文字转语音模型未配置",
        )


def _url() -> str:
    return f"{config.FISH_API_BASE_URL.rstrip('/')}/v1/tts"


def _headers() -> dict[str, str]:
    return {
        "Authorization": f"Bearer {config.FISH_API_KEY}",
        "Content-Type": "application/json",
        "model": config.FISH_TTS_MODEL,
    }


def _payload(body: TtsRequest) -> dict:
    reference_id = (body.reference_id or config.FISH_REFERENCE_ID or "").strip()
    if not reference_id:
        raise ServiceError(status.HTTP_400_BAD_REQUEST, "reference_id 不能为空")
    return {
        "text": body.text,
        "reference_id": reference_id,
        "format": body.format,
        "prosody": {
            "speed": body.speed,
            "volume": body.volume,
        },
    }


def _media_type(fmt: str) -> str:
    return _MEDIA_TYPES[fmt]


def _upstream_error(status_code: int, content: bytes) -> ServiceError:
    message = f"HTTP {status_code}"
    try:
        data = json.loads(content.decode("utf-8"))
        if isinstance(data, dict):
            detail = data.get("message") or data.get("reason")
            if detail:
                message = str(detail)
    except (UnicodeDecodeError, json.JSONDecodeError):
        pass
    return ServiceError(
        status.HTTP_502_BAD_GATEWAY,
        f"语音合成失败：{message}",
    )


async def synthesize(body: TtsRequest) -> tuple[bytes, str]:
    _ensure_configured()
    payload = _payload(body)
    try:
        async with httpx.AsyncClient(timeout=config.FISH_TIMEOUT_SECONDS) as client:
            response = await client.post(
                _url(),
                headers=_headers(),
                json=payload,
            )
    except httpx.HTTPError as exc:
        logger.exception("Fish Audio TTS request failed")
        raise ServiceError(
            status.HTTP_502_BAD_GATEWAY,
            "语音合成服务调用失败",
        ) from exc

    if response.status_code != 200:
        raise _upstream_error(response.status_code, response.content)
    if not response.content:
        raise ServiceError(
            status.HTTP_502_BAD_GATEWAY,
            "语音合成返回空内容",
        )
    return response.content, _media_type(body.format)


async def open_stream(
    body: TtsRequest,
) -> tuple[AsyncIterator[bytes], str]:
    _ensure_configured()
    payload = _payload(body)
    client = httpx.AsyncClient(timeout=config.FISH_TIMEOUT_SECONDS)
    request = client.build_request(
        "POST",
        _url(),
        headers=_headers(),
        json=payload,
    )
    try:
        response = await client.send(request, stream=True)
    except httpx.HTTPError as exc:
        await client.aclose()
        logger.exception("Fish Audio TTS streaming request failed")
        raise ServiceError(
            status.HTTP_502_BAD_GATEWAY,
            "语音合成服务调用失败",
        ) from exc

    if response.status_code != 200:
        content = await response.aread()
        await response.aclose()
        await client.aclose()
        raise _upstream_error(response.status_code, content)

    async def chunks() -> AsyncIterator[bytes]:
        try:
            async for chunk in response.aiter_bytes():
                if chunk:
                    yield chunk
        except httpx.HTTPError:
            logger.exception("Fish Audio TTS stream interrupted")
        finally:
            await response.aclose()
            await client.aclose()

    return chunks(), _media_type(body.format)
