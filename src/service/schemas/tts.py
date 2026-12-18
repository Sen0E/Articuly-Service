from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class TtsRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "text": "Hello! Welcome to Fish Audio.",
                    "format": "mp3",
                    "speed": 1.0,
                    "volume": 0,
                }
            ]
        }
    )

    text: str = Field(
        min_length=1,
        max_length=5000,
        description="要合成语音的文本，支持 Fish Audio S3 Pro 标注（如 [happy]）",
    )
    reference_id: str | None = Field(
        default=None,
        description="Fish Audio 音色模型 ID，不传则使用服务端默认音色",
    )
    format: Literal["mp3", "wav", "pcm", "opus"] = Field(
        default="mp3",
        description="输出音频格式：mp3/wav/pcm/opus",
    )
    speed: float = Field(
        default=1.0,
        ge=0.5,
        le=2.0,
        description="语速倍率，0.5-2.0，1.0 为正常语速",
    )
    volume: float = Field(
        default=0.0,
        description="音量调整（dB），0 表示不调整，正值增大、负值减小",
    )
