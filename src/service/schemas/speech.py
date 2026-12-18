from enum import IntEnum

from pydantic import BaseModel, ConfigDict, Field


class EvaluationMode(IntEnum):
    WORD = 0
    SENTENCE = 1
    PARAGRAPH = 2
    FREE_SPEECH = 3
    WORD_PHONE_CORRECTION = 4
    SCENARIO = 5
    SENTENCE_MULTI_BRANCH = 6
    WORD_REALTIME = 7
    PINYIN = 8


class TextMode(IntEnum):
    PLAIN = 0
    PHONEME = 1


class VoiceFormat(IntEnum):
    PCM = 0
    WAV = 1
    MP3 = 2
    SPEEX = 4


class ToneResult(BaseModel):
    model_config = ConfigDict(extra="allow")

    Valid: bool = Field(default=False, description="声调是否有效")
    RefTone: int = Field(default=-1, description="参考声调，-1 表示无效")
    HypothesisTone: int = Field(default=-1, description="识别声调，-1 表示无效")


class PhoneInfoResult(BaseModel):
    model_config = ConfigDict(extra="allow")

    MemBeginTime: int = Field(default=-1, description="音素开始时间（毫秒）")
    MemEndTime: int = Field(default=-1, description="音素结束时间（毫秒）")
    PronAccuracy: float = Field(default=-1, description="音素精准度；单词纠错模式（eval_mode=4）为 0-1 一分制，其余模式一般为 [0,100]，-1 表示无效")
    DetectedStress: bool = Field(default=False, description="识别结果是否为重音")
    Phone: str = Field(default="", description="音素")
    ReferencePhone: str = Field(default="", description="标准发音音素；单词纠错、拼音等模式中用于与实际发音对比")
    ReferenceLetter: str = Field(default="", description="音素对应的字母")
    Stress: bool = Field(default=False, description="参考音素是否为重音")
    MatchTag: int = Field(default=0, description="音素匹配情况：0 匹配、1 新增、2 缺少、3 错读、4 未录入")


class WordResult(BaseModel):
    model_config = ConfigDict(extra="allow")

    MemBeginTime: int = Field(default=-1, description="词开始时间（毫秒）")
    MemEndTime: int = Field(default=-1, description="词结束时间（毫秒）")
    PronAccuracy: float = Field(default=-1, description="单词精准度，取值范围 [0,100]（单词纠错模式仍为百分制）")
    PronFluency: float = Field(default=-1, description="单词流利度，取值范围 [0,1]")
    ReferenceWord: str = Field(default="", description="参考文本中的原始词；部分模式（如自由说、中文模式、单词纠错模式）可能为空")
    Word: str = Field(default="", description="评测得到的词")
    MatchTag: int = Field(default=0, description="单词匹配情况：0 匹配、1 新增、2 缺少、3 错读、4 未录入；自由说开启 F_PUNC 时标点符号为 5")
    KeywordTag: int = Field(default=0, description="主题词命中标志：0 未命中、1 命中")
    PhoneInfos: list[PhoneInfoResult] = Field(default_factory=list, description="音素级评测结果")
    Tone: ToneResult | None = Field(default=None, description="中文声调检测结果")


class EvaluationResult(BaseModel):
    model_config = ConfigDict(extra="allow")

    SuggestedScore: float = Field(
        default=0,
        description=(
            "建议评分。常规模式为百分制 [0,100]，单词纠错模式（eval_mode=4）为 0-1 一分制。"
            "句子/段落/句子多分支模式为 PronAccuracy × PronCompletion × (2 - PronCompletion)；"
            "单词/单词纠错/拼音模式取 PronAccuracy；单词实时模式取中间结果（SentenceInfo）精准度；"
            "自由说/情景模式可能需要进一步计算"
        ),
    )
    PronAccuracy: float = Field(default=-1, description="整体精准度；单词纠错模式（eval_mode=4）为 0-1 一分制，其余模式一般为 [0,100]")
    PronFluency: float = Field(default=-1, description="整体流利度，取值范围 [0,1]")
    PronCompletion: float = Field(
        default=-1,
        description="整体完整度，取值范围 [0,1]；自由说模式下为 -1；情景评测模式表示切题度，-1 表示有主题词未命中，1 表示全部命中",
    )
    Words: list[WordResult] = Field(default_factory=list, description="单词级评测结果")
    SentenceId: int = Field(default=-1, description="句子 ID")
    RefTextId: int = Field(
        default=-1,
        description="匹配到的候选文本序号（多组文本用 | 分隔时有效，从 0 开始；-1 表示无效）",
    )
    KeyWordHits: list[float] | None = Field(
        default=None, description="正向主题词命中情况列表，0 未命中、1 命中"
    )
    UnKeyWordHits: list[float] | None = Field(
        default=None, description="负向主题词命中情况列表，0 未命中、1 命中"
    )


class SpeechEvaluationResponse(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "voice_id": "4b6016cd-c669-44ce-aac9-cb7055943935",
                    "result": {
                        "SuggestedScore": 98.91950988769531,
                        "PronAccuracy": 98.91950988769531,
                        "PronFluency": 0.9318865537643433,
                        "PronCompletion": 1,
                        "Words": [
                            {
                                "MemBeginTime": 180,
                                "MemEndTime": 890,
                                "PronAccuracy": 98.91950988769531,
                                "PronFluency": 0.9318865537643433,
                                "ReferenceWord": "hello_0",
                                "Word": "hello",
                                "MatchTag": 0,
                                "KeywordTag": 0,
                                "PhoneInfos": [
                                    {
                                        "MemBeginTime": 180,
                                        "MemEndTime": 300,
                                        "PronAccuracy": 98.70289611816406,
                                        "DetectedStress": False,
                                        "Phone": "hh",
                                        "ReferencePhone": "",
                                        "ReferenceLetter": "",
                                        "Stress": False,
                                        "MatchTag": 0,
                                    }
                                ],
                                "Tone": {
                                    "Valid": False,
                                    "RefTone": -1,
                                    "HypothesisTone": -1,
                                },
                            }
                        ],
                        "SentenceId": -1,
                        "RefTextId": -1,
                        "KeyWordHits": None,
                        "UnKeyWordHits": None,
                    },
                }
            ]
        }
    )

    voice_id: str = Field(description="本次评测的音频流唯一标识")
    result: EvaluationResult = Field(description="腾讯云返回的评测结果")
