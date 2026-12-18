from pydantic import BaseModel, ConfigDict, Field


class SentenceGenerateRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "topic": "airport check-in",
                    "difficulty": "A2",
                    "count": 5,
                }
            ]
        }
    )

    topic: str = Field(
        min_length=1,
        max_length=100,
        description="句子主题或场景，如 airport check-in、cooking、校园生活",
    )
    difficulty: str = Field(
        default="beginner",
        min_length=1,
        max_length=32,
        description="难度，如 beginner/intermediate/advanced 或 CEFR A1-C2",
    )
    count: int = Field(
        default=5,
        ge=1,
        le=10,
        description="生成句子数量，1-10",
    )


class SentenceOut(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "sentence": "[excited] I <fast>finally passed</fast> my driving test [break] <stress>this morning</stress>!",
                    "translation": "我今天上午终于通过了驾驶考试！",
                }
            ]
        }
    )

    sentence: str = Field(
        description=(
            "英文句子，包含 Fish Audio S3 Pro 语音标注；标注可出现在句首或句子内部任意位置，"
            "如 [happy]、[break]、<fast>...</fast>、<stress>...</stress> 等，可直接传给 /tts 接口"
        )
    )
    translation: str = Field(description="中文翻译（不含语音标注）")


class SentenceGenerateResponse(BaseModel):
    topic: str = Field(description="主题")
    difficulty: str = Field(description="难度")
    sentences: list[SentenceOut] = Field(description="生成的英文句子及中文翻译")
