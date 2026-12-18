from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, field_validator


class SentenceDifficulty(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class SentenceGenerateRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "topic": "airport check-in",
                    "difficulty": "low",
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
    difficulty: SentenceDifficulty = Field(
        default=SentenceDifficulty.LOW,
        description=(
            "难度：low（低）/ medium（中）/ high（高）；也兼容输入 低/中/高。"
            "低：4-8 个英文单词、简单句、单一基础情绪、2-3 处标注；"
            "中：9-16 个英文单词、并列句/常见从句、1-2 个较细腻情绪、3-4 处标注；"
            "高：17-26 个英文单词、复合句、2-3 处语速/停顿/重音变化、4-6 处标注"
        ),
    )

    @field_validator("difficulty", mode="before")
    @classmethod
    def normalize_difficulty(cls, value):
        if isinstance(value, str):
            raw = value.strip()
            mapping = {"低": "low", "中": "medium", "高": "high"}
            return mapping.get(raw, raw.lower())
        return value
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
    difficulty: str = Field(description="难度：low / medium / high")
    sentences: list[SentenceOut] = Field(description="生成的英文句子及中文翻译")


class SentenceRetrieveRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "topic": "daily life",
                    "difficulty": "low",
                    "query": "opening the window",
                    "limit": 5,
                }
            ]
        }
    )

    topic: str | None = Field(
        default=None,
        min_length=1,
        max_length=100,
        description="按主题过滤，不传则不过滤",
    )
    difficulty: SentenceDifficulty | None = Field(
        default=None,
        description="按难度过滤：low / medium / high（兼容 低 / 中 / 高），不传则不过滤",
    )
    query: str | None = Field(
        default=None,
        min_length=1,
        max_length=500,
        description="可选检索文本；传入时用 embedding 做向量近邻排序，不传则随机返回库中句子",
    )
    limit: int = Field(
        default=5,
        ge=1,
        le=20,
        description="返回数量，1-20，默认 5",
    )

    @field_validator("difficulty", mode="before")
    @classmethod
    def normalize_difficulty(cls, value):
        if isinstance(value, str):
            raw = value.strip()
            mapping = {"低": "low", "中": "medium", "高": "high"}
            return mapping.get(raw, raw.lower())
        return value


class RetrievedSentenceOut(SentenceOut):
    id: int = Field(description="句子 ID")
    topic: str = Field(description="主题")
    difficulty: str = Field(description="难度：low / medium / high")
    distance: float | None = Field(
        default=None,
        description="与 query 的余弦距离，越小越相似；未传 query 时为 null",
    )


class SentenceRetrieveResponse(BaseModel):
    sentences: list[RetrievedSentenceOut] = Field(description="检索到的句子列表")
