from typing import Literal

from fastapi import APIRouter, Depends, File, Form, UploadFile

from ...schemas import EvaluationMode, SpeechEvaluationResponse, TextMode, VoiceFormat
from ...services import speech as speech_service
from ...services.speech import MAX_AUDIO_BYTES
from ..deps import get_current_user

router = APIRouter(prefix="/speech", tags=["speech"])


@router.post(
    "/evaluate",
    response_model=SpeechEvaluationResponse,
    summary="语音评测",
    description=(
        "上传音频文件并传入参考文本，由服务端调用腾讯云智聆口语评测（新版）返回评测结果。"
        "需要登录后的 access_token。音频要求：16000Hz、16bit、单声道，格式支持 pcm/wav/mp3/speex，"
        "时长限制随评测模式不同：单词/句子/情景/多分支/单词实时/拼音模式一般不超过 60 秒，"
        "段落/自由说模式不超过 300 秒。"
    ),
    responses={
        400: {"description": "音频为空或 ref_text 缺失/格式错误"},
        401: {"description": "未提供 token 或 access_token 无效/已过期"},
        413: {"description": "音频文件超过 10MB"},
        502: {"description": "腾讯云语音评测服务调用失败"},
        503: {"description": "语音评测服务未配置"},
    },
)
async def evaluate(
    audio: UploadFile = File(description="音频文件，支持 pcm/wav/mp3/speex"),
    ref_text: str = Form(
        "",
        description=(
            "被评估的参考文本，仅支持中文和英文；除自由说模式（eval_mode=3）外必填。"
            "多分支/多组文本用 | 分隔，具体语法见腾讯云文档"
        ),
    ),
    keyword: str = Form(
        "",
        description=(
            "主题词和关键词，仅在段落模式（eval_mode=2）和情景评测模式（eval_mode=5）生效；"
            "多个主题词用 | 分隔，主题词组用 # 分隔，负向主题词用 {::cmd{F_UKEY=true}} 前缀"
        ),
    ),
    text_mode: TextMode = Form(
        TextMode.PLAIN,
        description="输入文本模式：0 普通文本（默认），1 音素结构文本",
    ),
    server_engine_type: Literal["16k_zh", "16k_en"] = Form(
        "16k_zh", description="模型引擎类型：16k_zh 中文，16k_en 英文"
    ),
    eval_mode: EvaluationMode = Form(
        EvaluationMode.SENTENCE,
        description=(
            "评测模式：0 单词/单字，1 句子（默认），2 段落，3 自由说，"
            "4 单词音素纠错，5 情景评测，6 句子多分支，7 单词实时，8 拼音评测"
        ),
    ),
    score_coeff: float = Form(1.0, ge=1.0, le=4.0, description="评价苛刻指数 1.0-4.0"),
    voice_format: VoiceFormat | None = Form(
        None, description="语音编码：0 pcm，1 wav，2 mp3，4 speex；不传则按文件名后缀推断"
    ),
    user: dict = Depends(get_current_user),
) -> SpeechEvaluationResponse:
    audio_bytes = await audio.read(MAX_AUDIO_BYTES + 1)
    return await speech_service.evaluate(
        audio_bytes,
        audio.filename,
        ref_text=ref_text,
        keyword=keyword,
        text_mode=int(text_mode),
        server_engine_type=server_engine_type,
        eval_mode=int(eval_mode),
        score_coeff=score_coeff,
        voice_format=int(voice_format) if voice_format is not None else None,
    )
