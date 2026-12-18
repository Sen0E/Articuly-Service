from fastapi import APIRouter, Depends, Response
from starlette import status

from ...schemas import (
    ChatReplyResponse,
    ConversationCreateRequest,
    ConversationCreatedResponse,
    ConversationDetailResponse,
    ConversationListResponse,
    ConversationMessageCreateRequest,
    ScenarioListResponse,
)
from ...services import conversation as conversation_service
from ..deps import get_current_user

router = APIRouter(prefix="/conversations", tags=["conversations"])


@router.get(
    "/scenarios",
    response_model=ScenarioListResponse,
    summary="获取预设对话场景",
    description="返回预设场景列表，包含场景背景、AI/用户角色、任务和任务完成标准。",
)
async def list_scenarios(
    user: dict = Depends(get_current_user),
) -> ScenarioListResponse:
    return conversation_service.list_scenarios()


@router.post(
    "",
    response_model=ConversationCreatedResponse,
    status_code=status.HTTP_201_CREATED,
    summary="创建自由对话",
    description=(
        "选择一个预设场景创建对话，写入 AI 开场白，并在 Redis 缓存中保存对话上下文。"
        "消息不写入数据库，24 小时无活动后自动过期。"
    ),
    responses={
        401: {"description": "未提供 token 或 access_token 无效/已过期"},
        404: {"description": "场景不存在"},
        422: {"description": "请求参数校验失败"},
    },
)
async def create_conversation(
    body: ConversationCreateRequest,
    user: dict = Depends(get_current_user),
) -> ConversationCreatedResponse:
    return await conversation_service.create_conversation(user["id"], body)


@router.get(
    "",
    response_model=ConversationListResponse,
    summary="获取当前用户的对话列表",
    description="返回当前用户未过期的 Redis 对话缓存，按最后活动时间倒序。",
)
async def list_conversations(
    user: dict = Depends(get_current_user),
) -> ConversationListResponse:
    return await conversation_service.list_conversations(user["id"])


@router.get(
    "/{conversation_id}",
    response_model=ConversationDetailResponse,
    summary="获取对话详情与上下文",
    description="返回场景、全部历史消息和当前任务状态。",
    responses={404: {"description": "对话不存在、已过期或不属于当前用户"}},
)
async def get_conversation(
    conversation_id: str,
    user: dict = Depends(get_current_user),
) -> ConversationDetailResponse:
    return await conversation_service.get_conversation(user["id"], conversation_id)


@router.delete(
    "/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="结束并删除对话",
    responses={404: {"description": "对话不存在、已过期或不属于当前用户"}},
)
async def delete_conversation(
    conversation_id: str,
    user: dict = Depends(get_current_user),
) -> Response:
    await conversation_service.delete_conversation(user["id"], conversation_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{conversation_id}/messages",
    response_model=ChatReplyResponse,
    summary="发送消息并获取 AI 回复",
    description=(
        "携带场景背景、任务要求和历史上下文调用大模型生成角色回复，"
        "并在同一轮对历史对话做任务完成判断，返回任务进度、缺失项和提示。"
    ),
    responses={
        400: {"description": "消息内容为空"},
        401: {"description": "未提供 token 或 access_token 无效/已过期"},
        404: {"description": "对话不存在、已过期或不属于当前用户"},
        422: {"description": "请求参数校验失败"},
        502: {"description": "大模型或任务判断服务调用失败"},
        503: {"description": "大模型服务未配置"},
    },
)
async def send_message(
    conversation_id: str,
    body: ConversationMessageCreateRequest,
    user: dict = Depends(get_current_user),
) -> ChatReplyResponse:
    return await conversation_service.send_message(
        user["id"], conversation_id, body
    )
