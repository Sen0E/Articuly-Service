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
    sentence: str = Field(description="英文句子")
    translation: str = Field(description="中文翻译")


class SentenceGenerateResponse(BaseModel):
    topic: str = Field(description="主题")
    difficulty: str = Field(description="难度")
    sentences: list[SentenceOut] = Field(description="生成的英文句子及中文翻译")
