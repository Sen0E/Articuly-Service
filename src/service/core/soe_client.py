import asyncio
import base64
import hashlib
import hmac
import json
import secrets
import time
import uuid
from urllib.parse import quote, urlencode

from websockets.asyncio.client import connect

from . import config

_MAX_MESSAGE_SIZE = 16 * 1024 * 1024


class SoeError(Exception):
    def __init__(self, code: int | None, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def build_signed_url(params: dict[str, object]) -> str:
    appid = config.SOE_APP_ID
    sorted_items = sorted((key, str(value)) for key, value in params.items())
    query_for_sign = "&".join(f"{key}={value}" for key, value in sorted_items)
    sign_text = f"{config.SOE_HOST}/soe/api/{appid}?{query_for_sign}"

    digest = hmac.new(
        config.SOE_SECRET_KEY.encode(),
        sign_text.encode(),
        hashlib.sha1,
    ).digest()
    signature = base64.b64encode(digest).decode()

    query = urlencode(sorted_items, quote_via=quote)
    return (
        f"wss://{config.SOE_HOST}/soe/api/{appid}"
        f"?{query}&signature={quote(signature, safe='')}"
    )


def _build_params(
    *,
    ref_text: str,
    keyword: str,
    text_mode: int,
    server_engine_type: str,
    eval_mode: int,
    score_coeff: float,
    voice_format: int,
) -> dict[str, object]:
    now = int(time.time())
    params: dict[str, object] = {
        "secretid": config.SOE_SECRET_ID,
        "timestamp": now,
        "expired": now + 24 * 60 * 60,
        "nonce": secrets.randbelow(1_000_000_000) + 1,
        "server_engine_type": server_engine_type,
        "voice_id": str(uuid.uuid4()),
        "voice_format": voice_format,
        "text_mode": text_mode,
        "eval_mode": eval_mode,
        "score_coeff": score_coeff,
        "sentence_info_enabled": 1,
        "rec_mode": 1,
    }
    if ref_text:
        params["ref_text"] = ref_text
    if keyword:
        params["keyword"] = keyword
    return params


def _parse_message(raw: str | bytes) -> dict:
    if isinstance(raw, bytes):
        raw = raw.decode()
    try:
        message = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise SoeError(None, "腾讯云返回数据格式异常") from exc
    if not isinstance(message, dict):
        raise SoeError(None, "腾讯云返回数据格式异常")
    return message


def _raise_if_error(message: dict) -> None:
    code = message.get("code", 0)
    if code != 0:
        raise SoeError(code, message.get("message") or f"错误码 {code}")


async def evaluate_audio(
    audio: bytes,
    *,
    ref_text: str,
    keyword: str,
    text_mode: int,
    server_engine_type: str,
    eval_mode: int,
    score_coeff: float,
    voice_format: int,
) -> dict:
    params = _build_params(
        ref_text=ref_text,
        keyword=keyword,
        text_mode=text_mode,
        server_engine_type=server_engine_type,
        eval_mode=eval_mode,
        score_coeff=score_coeff,
        voice_format=voice_format,
    )
    url = build_signed_url(params)
    voice_id = str(params["voice_id"])
    last_result = None

    try:
        async with connect(
            url,
            open_timeout=10,
            close_timeout=5,
            max_size=_MAX_MESSAGE_SIZE,
        ) as ws:
            handshake = _parse_message(await asyncio.wait_for(ws.recv(), timeout=10))
            _raise_if_error(handshake)
            voice_id = handshake.get("voice_id", voice_id)

            await ws.send(audio)
            await ws.send(json.dumps({"type": "end"}))

            while True:
                message = _parse_message(
                    await asyncio.wait_for(
                        ws.recv(), timeout=config.SOE_TIMEOUT_SECONDS
                    )
                )
                _raise_if_error(message)
                if message.get("result") is not None:
                    last_result = message["result"]
                if message.get("final") == 1:
                    if message.get("result") is not None:
                        last_result = message["result"]
                    break
    except SoeError:
        raise
    except TimeoutError as exc:
        raise SoeError(None, "调用腾讯云口语评测超时") from exc
    except Exception as exc:
        raise SoeError(None, "调用腾讯云口语评测失败") from exc

    if last_result is None:
        raise SoeError(None, "未获取到评测结果")

    return {"voice_id": voice_id, "result": last_result}
