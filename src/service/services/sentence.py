import hashlib
import json
import logging
import math
import random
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
    SentenceGenerateRequest,
    SentenceGenerateResponse,
    SentenceOut,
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


class _Candidate(BaseModel):
    sentence: str = Field(min_length=1)
    translation: str = Field(min_length=1)
    probability: float = Field(default=1.0, ge=0)


class _CandidateList(BaseModel):
    candidates: list[_Candidate] = Field(default_factory=list)


def _collapse_whitespace(text: str) -> str:
    return " ".join(text.strip().split())


def _normalize(text: str) -> str:
    return _collapse_whitespace(text).lower()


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
    value = difficulty.strip().lower()
    if value in {"beginner", "easy", "初级", "入门", "a1", "a2"}:
        return "初级：使用简单常用词汇和短句，以一般现在时、一般过去时等基础时态为主"
    if value in {"intermediate", "medium", "中级", "b1", "b2"}:
        return "中级：使用中等难度词汇，句式适当丰富，包含常见从句和时态"
    if value in {"advanced", "hard", "高级", "c1", "c2"}:
        return "高级：使用较高级词汇和复杂句式，表达地道自然"
    return f"按给定难度（{difficulty}）控制词汇和句式复杂度"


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
难度：{difficulty}（{guidance}）

请生成 {candidate_count} 个候选句子，并遵守以下多样性约束：
1. 任意两个句子不得共享超过 2 个实词（主题词除外）。
2. 每个句子的句首结构必须不同：轮流使用陈述句、否定句、疑问句、祈使句、复合句/从句、被动语态等。
3. 禁止使用以下高频模板："I would like to..."、"Could you please..."、"It is important to..."、"There are many..."。
4. 每个句子的长度、句式和场景细节应明显不同，不能只是替换同义词。
5. 英文句子必须自然、语法正确，严格符合给定主题和难度。
6. 为每个候选给出你估计它被生成的概率 probability（0-1）。
7. 为每个候选提供准确自然的中文翻译。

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


def _parse_candidates(content: str) -> list[dict[str, Any]]:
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

    candidates: list[dict[str, Any]] = []
    seen_hashes: set[bytes] = set()
    for candidate in parsed.candidates:
        sentence = _collapse_whitespace(candidate.sentence)
        translation = candidate.translation.strip()
        if not sentence or not translation:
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
    difficulty = request.difficulty.strip()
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

        candidates = _parse_candidates(result.content)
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
