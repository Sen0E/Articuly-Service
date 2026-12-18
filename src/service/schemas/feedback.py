from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .speech import EvaluationMode, EvaluationResult


class SpeechFeedbackRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "ref_text": "hello",
                    "eval_mode": 1,
                    "server_engine_type": "16k_en",
                    "result": {
                        "SuggestedScore": 98.9195,
                        "PronAccuracy": 98.9195,
                        "PronFluency": 0.9319,
                        "PronCompletion": 1,
                        "Words": [
                            {
                                "Word": "hello",
                                "ReferenceWord": "hello_0",
                                "PronAccuracy": 98.9195,
                                "PronFluency": 0.9319,
                                "MatchTag": 0,
                            }
                        ],
                    },
                }
            ]
        }
    )

    result: EvaluationResult = Field(
        description="POST /speech/evaluate 返回的 result 对象"
    )
    ref_text: str = Field(
        default="",
        description="参考文本，建议传入以提供更准确的点评",
    )
    eval_mode: EvaluationMode = Field(
        default=EvaluationMode.SENTENCE,
        description="评测模式，默认 1（句子）",
    )
    server_engine_type: Literal["16k_zh", "16k_en"] = Field(
        default="16k_zh",
        description="模型引擎类型：16k_zh 中文，16k_en 英文",
    )


class CorrectionItem(BaseModel):
    word: str = Field(description="存在问题的词或音素")
    issue: str = Field(description="问题说明，如发音不准确、漏读、错读等")
    suggestion: str = Field(description="纠正建议")


class SpeechFeedbackResponse(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "comment": "整体发音清晰，单词 hello 的发音很准确。",
                    "corrections": [
                        {
                            "word": "hello",
                            "issue": "尾音略微偏短",
                            "suggestion": "适当延长尾音，让发音更完整",
                        }
                    ],
                    "suggestions": ["可以尝试在句子中练习 hello 的连读"],
                }
            ]
        }
    )

    comment: str = Field(description="整体点评")
    corrections: list[CorrectionItem] = Field(
        default_factory=list,
        description="纠错建议列表",
    )
    suggestions: list[str] = Field(
        default_factory=list,
        description="进一步练习建议",
    )
