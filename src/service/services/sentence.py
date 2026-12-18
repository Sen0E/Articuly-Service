import hashlib
import json
import logging
import random
import re
import secrets
from typing import Any

from psycopg import errors
from pydantic import BaseModel, Field, ValidationError
from starlette import status

from .. import db
from ..core import config, llm
from ..core.llm import LlmError
from ..repositories import sentence as sentence_repository
from ..schemas import (
    RetrievedSentenceOut,
    SentenceGenerateRequest,
    SentenceGenerateResponse,
    SentenceOut,
    SentenceRetrieveRequest,
    SentenceRetrieveResponse,
)
from .errors import ServiceError

logger = logging.getLogger(__name__)

_UNRELATED_DOMAINS = [
    "COOKING",
    "ARCHITECTURE",
    "ASTRONOMY",
    "MUSIC",
    "SPORTS",
    "OCEAN",
    "GARDENING",
    "PHOTOGRAPHY",
    "TRANSPORTATION",
    "WEATHER",
    "HISTORY",
    "PAINTING",
]

_ANCHOR_WORDS = [
    "lighthouse",
    "violin",
    "compass",
    "saffron",
    "cathedral",
    "harbor",
    "origami",
    "glacier",
    "lantern",
    "maple",
    "marble",
    "meadow",
    "orchard",
    "pebble",
    "quartz",
    "ripple",
    "saddle",
    "timber",
    "velvet",
    "willow",
]

_MAX_ATTEMPTS = 3

_DIFFICULTY_SPECS = {
    "low": {
        "label": "低",
        "min_words": 4,
        "max_words": 8,
        "structure": "以简单句为主（主谓宾或主系表），不使用复杂从句",
        "vocab": "基础高频词汇（CEFR A1-A2）",
        "emotion": "全句保持单一、明确的基础情绪/语气（如 [happy]、[sad]、[calm]、[curious]），使用 1 个情绪/语气方括号标记",
        "prosody": "语速整体平稳，在自然位置使用 1 处简单停顿 [break] 或轻量语速标签（<slow> 或 <fast> 二选一）",
        "min_markers": 2,
        "max_markers": 3,
    },
    "medium": {
        "label": "中",
        "min_words": 9,
        "max_words": 16,
        "structure": "以简单句和并列句为主，可使用 1 个常见从句或介词短语扩展",
        "vocab": "常用进阶词汇（CEFR B1）",
        "emotion": "使用 1-2 个较细腻的情绪/语气标记（如 [excited]、[worried]、[slightly sad]、[in a hurry tone]），情绪自然贴合语境",
        "prosody": "句内安排 1-2 处语速或停顿变化（如 <fast>/<slow> 与 [break] 组合），并可使用 1 处重音标签 <stress>/<emphasis>",
        "min_markers": 3,
        "max_markers": 4,
    },
    "high": {
        "label": "高",
        "min_words": 17,
        "max_words": 26,
        "structure": "使用复合句或并列复合句，可包含从句、非谓语结构、插入语等，逻辑层次更丰富",
        "vocab": "较高级词汇与地道表达（CEFR B2-C1）",
        "emotion": "使用 1-2 个更有层次的情绪/语气标记，并允许句内出现情绪或语气转折（如 [surprised] ... [determined] ...）",
        "prosody": "句内明确设计 2-3 处语速变化（<fast>/<slow>）、停顿（[break]/[long-break]）和重音（<stress>/<emphasis>），节奏层次明显",
        "min_markers": 4,
        "max_markers": 6,
    },
}

_SCOPED_TAGS = ("whisper", "emphasis", "soft", "fast", "slow", "stress", "forceful")
_SCOPED_TAG_RE = re.compile(r"<\/?(?:" + "|".join(_SCOPED_TAGS) + r")>", re.IGNORECASE)
_BRACKET_MARKER_RE = re.compile(r"\[[^\[\]]+\]")


class _Candidate(BaseModel):
    sentence: str = Field(min_length=1)
    translation: str = Field(min_length=1)
    probability: float = Field(default=1.0, ge=0)


class _CandidateList(BaseModel):
    candidates: list[_Candidate] = Field(default_factory=list)


def _collapse_whitespace(text: str) -> str:
    return " ".join(text.strip().split())


def _strip_tts_markup(text: str) -> str:
    text = _SCOPED_TAG_RE.sub("", text)
    text = _BRACKET_MARKER_RE.sub("", text)
    return _collapse_whitespace(text)


def _normalize(text: str) -> str:
    return _strip_tts_markup(text).lower()


def _has_tts_markup(text: str) -> bool:
    return bool(
        _BRACKET_MARKER_RE.search(text) or _SCOPED_TAG_RE.search(text)
    )


def _has_internal_tts_markup(text: str) -> bool:
    remaining = text.lstrip()
    while True:
        match = re.match(r"\s*\[[^\[\]]+\]", remaining)
        if not match:
            break
        remaining = remaining[match.end():]
    return bool(
        _BRACKET_MARKER_RE.search(remaining)
        or _SCOPED_TAG_RE.search(remaining)
    )


def _scoped_tags_balanced(text: str) -> bool:
    for tag in _SCOPED_TAGS:
        opening = len(re.findall(rf"<{tag}>", text, flags=re.IGNORECASE))
        closing = len(re.findall(rf"</{tag}>", text, flags=re.IGNORECASE))
        if opening != closing:
            return False
    return True


def _hash_sentence(text: str) -> bytes:
    return hashlib.sha256(_normalize(text).encode()).digest()


def _weighted_order(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    pool = [(item, max(float(item["probability"]), 1e-6)) for item in candidates]
    ordered: list[dict[str, Any]] = []
    while pool:
        total = sum(weight for _, weight in pool)
        point = random.uniform(0, total)
        cumulative = 0.0
        for index, (item, weight) in enumerate(pool):
            cumulative += weight
            if point <= cumulative:
                ordered.append(item)
                pool.pop(index)
                break
        else:
            ordered.append(pool.pop()[0])
    return ordered


def _difficulty_guidance(difficulty: str) -> str:
    spec = _DIFFICULTY_SPECS[difficulty]
    return (
        f"难度档位：{spec['label']}（{difficulty}）\n"
        f"- 句子长度：{spec['min_words']}-{spec['max_words']} 个英文单词（不含语音标注）\n"
        f"- 句式结构：{spec['structure']}\n"
        f"- 词汇难度：{spec['vocab']}\n"
        f"- 情感/语气：{spec['emotion']}\n"
        f"- 语速与标注：{spec['prosody']}；全句标注总数 {spec['min_markers']}-{spec['max_markers']} 处"
    )


def _english_word_count(text: str) -> int:
    plain = _strip_tts_markup(text)
    return len(re.findall(r"[A-Za-z]+(?:['’][A-Za-z]+)?", plain))


def _marker_count(text: str) -> int:
    bracket_count = len(_BRACKET_MARKER_RE.findall(text))
    scoped_count = len(
        re.findall(r"<(?:" + "|".join(_SCOPED_TAGS) + r")>", text, re.IGNORECASE)
    )
    return bracket_count + scoped_count


def _build_messages(
    topic: str,
    difficulty: str,
    count: int,
    candidate_count: int,
    existing_sentences: list[str],
) -> list[dict[str, Any]]:
    domain = random.choice(_UNRELATED_DOMAINS)
    session = secrets.token_hex(6)
    anchors = [random.choice(_ANCHOR_WORDS) for _ in range(candidate_count)]
    existing_json = json.dumps(existing_sentences[-30:], ensure_ascii=False)
    guidance = _difficulty_guidance(difficulty)

    system_prompt = f"""[RD: Related to {domain}; session={session}]
你是英语学习内容生成助手。请生成英语例句候选，供后续按概率采样。
主题：{topic}
难度：{difficulty}
{guidance}

请生成 {candidate_count} 个候选句子，并遵守以下多样性约束：
1. 任意两个句子不得共享超过 2 个实词（主题词除外）。
2. 每个句子的句首结构必须不同：轮流使用陈述句、否定句、疑问句、祈使句、复合句/从句、被动语态等。
3. 禁止使用以下高频模板："I would like to..."、"Could you please..."、"It is important to..."、"There are many..."。
4. 每个句子的长度、句式和场景细节应明显不同，不能只是替换同义词。
5. 英文句子必须自然、语法正确，严格符合给定主题和难度。
6. 每个英文句子必须直接包含 Fish Audio S3 Pro 语音标注（稍后直接用于 TTS），标注可以出现在句子内部任意位置，不要只在句首放一个情绪标记：
   - 方括号方向标记（可放在句子任意位置，按需描述情绪、语气、停顿等）：如 [happy]、[excited]、[calm]、[curious]、[confident]、[surprised]、[sad]、[worried]、[grateful]、[whispering]、[soft tone]、[in a hurry tone]、[laughing]、[emphasis] 等，也支持自然语言描述如 [slightly sad]；
   - 停顿可在词语或意群之间使用 [break]（短停顿）或 [long-break]（长停顿）；
   - 成对作用域标签（只改变被包裹词句的读法）：<whisper>...</whisper>、<emphasis>...</emphasis>、<soft>...</soft>、<fast>...</fast>、<slow>...</slow>、<stress>...</stress>、<forceful>...</forceful>；可用这些标签标注语速快慢、重音和局部语气；
   - 每个句子至少有 1 处位于非句首的句子内部标注；必须包含至少一种语速、停顿或重音变化标注；
   - 所有配对标签必须成对闭合；标注总数和情感/语速标准严格按上方难度档位要求执行，标注不要堆叠，不能破坏英文句子的语法正确性和自然度；
   - 示例："[curious] Does your school library <emphasis>open</emphasis> before <stress>eight</stress> [break] in the morning?"、"[calm] We <slow>do not have art lessons</slow> [break] on Friday afternoon."、"[excited] I <fast>finished my homework</fast> [break] <stress>before</stress> dinner."
7. 为每个候选给出你估计它被生成的概率 probability（0-1）。
8. translation 字段填写不带标注的中文翻译，不要把 [happy]、[break]、<stress> 等标注写进 translation。

随机联想锚点（仅用于启发构思，不要把锚点词直接写进句子）：{", ".join(anchors)}
已有句子（不要重复或高度相似）：{existing_json}

只返回 JSON 对象，不要输出 Markdown 代码块：
{{"candidates": [{{"sentence": "English sentence", "translation": "中文翻译", "probability": 0.12}}]}}"""

    return [
        {"role": "system", "content": system_prompt},
        {
            "role": "user",
            "content": f"请为主题「{topic}」生成 {candidate_count} 个难度为「{difficulty}」的不同英语句子候选。",
        },
    ]


def _parse_candidates(content: str, difficulty: str) -> list[dict[str, Any]]:
    text = content.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    try:
        data = json.loads(text)
        parsed = _CandidateList.model_validate(data)
    except (json.JSONDecodeError, ValidationError):
        logger.exception("Invalid sentence candidate payload: %s", text[:500])
        raise ServiceError(
            status.HTTP_502_BAD_GATEWAY,
            "大模型返回内容格式异常",
        )

    spec = _DIFFICULTY_SPECS[difficulty]
    candidates: list[dict[str, Any]] = []
    seen_hashes: set[bytes] = set()
    for candidate in parsed.candidates:
        sentence = _collapse_whitespace(candidate.sentence)
        translation = candidate.translation.strip()
        if not sentence or not translation:
            continue
        if (
            not _has_tts_markup(sentence)
            or not _has_internal_tts_markup(sentence)
            or not _scoped_tags_balanced(sentence)
        ):
            continue
        word_count = _english_word_count(sentence)
        if not (spec["min_words"] <= word_count <= spec["max_words"]):
            continue
        marker_count = _marker_count(sentence)
        if not (spec["min_markers"] <= marker_count <= spec["max_markers"]):
            continue
        sentence_hash = _hash_sentence(sentence)
        if sentence_hash in seen_hashes:
            continue
        seen_hashes.add(sentence_hash)
        candidates.append(
            {
                "sentence": sentence,
                "translation": translation,
                "probability": candidate.probability,
                "hash": sentence_hash,
            }
        )
    return candidates


async def generate_sentences(
    request: SentenceGenerateRequest,
) -> SentenceGenerateResponse:
    if not llm.is_configured():
        raise ServiceError(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "大模型服务未配置",
        )

    topic = request.topic.strip()
    difficulty = request.difficulty.value
    if not topic or not difficulty:
        raise ServiceError(status.HTTP_400_BAD_REQUEST, "topic 和 difficulty 不能为空")

    count = request.count
    collected: list[SentenceOut] = []
    collected_hashes: set[bytes] = set()

    with db.connect() as conn:
        existing_rows = sentence_repository.get_recent(conn, topic, difficulty, 30)
    existing_sentences = [row["sentence"] for row in existing_rows]

    for _ in range(_MAX_ATTEMPTS):
        needed = count - len(collected)
        if needed <= 0:
            break
        candidate_count = min(needed + 5, 15)
        messages = _build_messages(
            topic,
            difficulty,
            needed,
            candidate_count,
            existing_sentences,
        )
        try:
            result = await llm.chat_completion(
                messages,
                response_format={"type": "json_object"},
                temperature=config.LLM_SENTENCE_TEMPERATURE,
                max_tokens=config.LLM_SENTENCE_MAX_TOKENS,
                top_p=config.LLM_SENTENCE_TOP_P,
                presence_penalty=config.LLM_SENTENCE_PRESENCE_PENALTY,
                frequency_penalty=config.LLM_SENTENCE_FREQUENCY_PENALTY,
                timeout=config.LLM_SENTENCE_TIMEOUT_SECONDS,
            )
        except LlmError:
            raise ServiceError(
                status.HTTP_502_BAD_GATEWAY,
                "大模型服务调用失败",
            )

        candidates = _parse_candidates(result.content, difficulty)
        candidates = [
            item for item in candidates if item["hash"] not in collected_hashes
        ]
        if not candidates:
            continue

        with db.connect() as conn:
            existing_hashes = sentence_repository.get_existing_hashes(
                conn,
                [item["hash"] for item in candidates],
            )
        candidates = [
            item for item in candidates if item["hash"] not in existing_hashes
        ]
        if not candidates:
            continue

        try:
            embeddings = await llm.create_embeddings(
                [item["sentence"] for item in candidates],
                timeout=config.LLM_SENTENCE_TIMEOUT_SECONDS,
            )
        except LlmError:
            raise ServiceError(
                status.HTTP_502_BAD_GATEWAY,
                "大模型 embedding 服务调用失败",
            )
        if len(embeddings) != len(candidates):
            raise ServiceError(
                status.HTTP_502_BAD_GATEWAY,
                "embedding 返回数量异常",
            )
        for item, embedding in zip(candidates, embeddings):
            item["embedding"] = embedding

        ordered = _weighted_order(candidates)

        with db.connect() as conn, conn.transaction():
            conn.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                (f"{topic}:{difficulty}",),
            )
            for item in ordered:
                if len(collected) >= count:
                    break
                if sentence_repository.get_by_hash(conn, item["hash"]) is not None:
                    continue
                nearest = sentence_repository.find_nearest(
                    conn,
                    topic,
                    difficulty,
                    item["embedding"],
                    limit=5,
                )
                if nearest and nearest[0]["distance"] < config.DEDUP_THRESHOLD:
                    continue
                try:
                    sentence_repository.insert(
                        conn,
                        topic,
                        difficulty,
                        item["sentence"],
                        item["translation"],
                        item["hash"],
                        item["embedding"],
                    )
                except errors.UniqueViolation:
                    continue
                collected.append(
                    SentenceOut(
                        sentence=item["sentence"],
                        translation=item["translation"],
                    )
                )
                collected_hashes.add(item["hash"])
                existing_sentences.append(item["sentence"])

    if len(collected) < count:
        needed = count - len(collected)
        with db.connect() as conn:
            reuses = sentence_repository.get_random_existing(
                conn,
                topic,
                difficulty,
                list(collected_hashes),
                needed,
            )
        for row in reuses:
            collected.append(
                SentenceOut(
                    sentence=row["sentence"],
                    translation=row["translation"],
                )
            )
            collected_hashes.add(_hash_sentence(row["sentence"]))
            if len(collected) >= count:
                break

    if len(collected) < count:
        raise ServiceError(
            status.HTTP_502_BAD_GATEWAY,
            "生成不重复句子数量不足，请重试",
        )

    return SentenceGenerateResponse(
        topic=topic,
        difficulty=difficulty,
        sentences=collected[:count],
    )


async def retrieve_sentences(
    request: SentenceRetrieveRequest,
) -> SentenceRetrieveResponse:
    topic = request.topic.strip() if request.topic else None
    difficulty = request.difficulty.value if request.difficulty else None
    query = request.query.strip() if request.query else None

    embedding = None
    if query:
        if not llm.is_configured():
            raise ServiceError(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "大模型服务未配置",
            )
        try:
            embeddings = await llm.create_embeddings(
                [query],
                timeout=config.LLM_SENTENCE_TIMEOUT_SECONDS,
            )
        except LlmError:
            raise ServiceError(
                status.HTTP_502_BAD_GATEWAY,
                "大模型 embedding 服务调用失败",
            )
        if not embeddings:
            raise ServiceError(
                status.HTTP_502_BAD_GATEWAY,
                "embedding 返回为空",
            )
        embedding = embeddings[0]

    with db.connect() as conn:
        rows = sentence_repository.retrieve(
            conn,
            topic,
            difficulty,
            embedding,
            request.limit,
        )

    return SentenceRetrieveResponse(
        sentences=[
            RetrievedSentenceOut(
                id=row["id"],
                topic=row["topic"],
                difficulty=row["difficulty"],
                sentence=row["sentence"],
                translation=row["translation"],
                distance=row.get("distance"),
            )
            for row in rows
        ]
    )
