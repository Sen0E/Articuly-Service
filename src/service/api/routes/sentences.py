from fastapi import APIRouter, Depends

from ...schemas import (
    SentenceGenerateRequest,
    SentenceGenerateResponse,
    SentenceRetrieveRequest,
    SentenceRetrieveResponse,
)
from ...services import sentence as sentence_service
from ..deps import get_current_user

router = APIRouter(prefix="/sentences", tags=["sentences"])


@router.post(
    "/generate",
    response_model=SentenceGenerateResponse,
    summary="生成英语学习句子",
    description=(
        "根据主题、难度和数量调用大模型生成英语句子及中文翻译。"
        "内部使用随机引导、显式多样性约束、Verbalized Sampling 候选概率采样、"
        "解码参数调节以及 PostgreSQL 精确哈希 + embedding 语义近邻去重。"
        "需要登录后的 access_token。"
    ),
    responses={
        401: {"description": "未提供 token 或 access_token 无效/已过期"},
        422: {"description": "请求参数校验失败"},
        502: {"description": "大模型或 embedding 服务调用失败，或生成数量不足"},
        503: {"description": "大模型服务未配置"},
    },
)
async def generate_sentences(
    body: SentenceGenerateRequest,
    user: dict = Depends(get_current_user),
) -> SentenceGenerateResponse:
    return await sentence_service.generate_sentences(body)


@router.post(
    "/retrieve",
    response_model=SentenceRetrieveResponse,
    summary="从知识库检索英语句子",
    description=(
        "不调用大模型生成句子，直接从知识库按主题、难度过滤返回已有句子。"
        "不传 query 时随机返回；传入 query 时使用 embedding 做向量近邻排序（仅调用 embedding，不调用对话生成模型）。"
        "可作为句子生成的快速或兜底接口。需要登录后的 access_token。"
    ),
    responses={
        401: {"description": "未提供 token 或 access_token 无效/已过期"},
        422: {"description": "请求参数校验失败"},
        502: {"description": "embedding 服务调用失败"},
        503: {"description": "大模型服务未配置（仅传入 query 时需要）"},
    },
)
async def retrieve_sentences(
    body: SentenceRetrieveRequest,
    user: dict = Depends(get_current_user),
) -> SentenceRetrieveResponse:
    return await sentence_service.retrieve_sentences(body)
