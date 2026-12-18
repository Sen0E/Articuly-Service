import logging
from pathlib import Path

from starlette import status

from ..core import config, soe_client
from ..core.soe_client import SoeError
from ..schemas import SpeechEvaluationResponse
from .errors import ServiceError

logger = logging.getLogger(__name__)

MAX_AUDIO_BYTES = 10 * 1024 * 1024

_VOICE_FORMATS = {
    ".pcm": 0,
    ".wav": 1,
    ".mp3": 2,
    ".speex": 4,
    ".sp": 4,
}


def _resolve_voice_format(filename: str | None, voice_format: int | None) -> int:
    if voice_format is not None:
        return voice_format
    if not filename:
        return 0
    return _VOICE_FORMATS.get(Path(filename).suffix.lower(), 0)


async def evaluate(
    audio: bytes,
    filename: str | None,
    *,
    ref_text: str,
    keyword: str = "",
    text_mode: int = 0,
    server_engine_type: str,
    eval_mode: int,
    score_coeff: float,
    voice_format: int | None,
) -> SpeechEvaluationResponse:
    if not (
        config.SOE_APP_ID
        and config.SOE_SECRET_ID
        and config.SOE_SECRET_KEY
    ):
        raise ServiceError(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "语音评测服务未配置",
        )
    if not audio:
        raise ServiceError(status.HTTP_400_BAD_REQUEST, "音频文件不能为空")
    if len(audio) > MAX_AUDIO_BYTES:
        raise ServiceError(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "音频文件不能超过 10MB")

    ref_text = ref_text.strip()
    if eval_mode != 3 and not ref_text:
        raise ServiceError(status.HTTP_400_BAD_REQUEST, "ref_text 不能为空")

    try:
        data = await soe_client.evaluate_audio(
            audio,
            ref_text=ref_text,
            keyword=keyword.strip(),
            text_mode=text_mode,
            server_engine_type=server_engine_type,
            eval_mode=eval_mode,
            score_coeff=score_coeff,
            voice_format=_resolve_voice_format(filename, voice_format),
        )
    except SoeError as exc:
        logger.exception("Tencent SOE evaluation failed: code=%s", exc.code)
        detail = exc.message or "调用腾讯云口语评测失败"
        raise ServiceError(status.HTTP_502_BAD_GATEWAY, f"语音评测失败：{detail}")

    return SpeechEvaluationResponse(
        voice_id=data["voice_id"],
        result=data["result"],
    )
