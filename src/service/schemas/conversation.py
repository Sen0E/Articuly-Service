from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ScenarioOut(BaseModel):
    id: str = Field(description="场景 ID")
    title: str = Field(description="场景标题")
    background: str = Field(description="场景背景")
    ai_role: str = Field(description="AI 扮演的角色")
    user_role: str = Field(description="用户扮演的角色")
    task: str = Field(description="用户需要完成的任务")
    requirements: list[str] = Field(description="任务完成标准")
    opening_message: str = Field(description="AI 开场白")


class ScenarioListResponse(BaseModel):
    scenarios: list[ScenarioOut] = Field(description="预设场景列表")


class ConversationCreateRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={"examples": [{"scenario_id": "airport_checkin"}]}
    )

    scenario_id: str = Field(min_length=1, max_length=64, description="预设场景 ID")


class ConversationMessageCreateRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={"examples": [{"content": "Hi! I'm flying to Tokyo today."}]}
    )

    content: str = Field(min_length=1, max_length=2000, description="用户发送的消息内容")


class ConversationMessageOut(BaseModel):
    role: Literal["user", "assistant"] = Field(description="消息角色")
    content: str = Field(description="消息内容")
    created_at: datetime = Field(description="消息时间")


class TaskStatusOut(BaseModel):
    completed: bool = Field(description="任务是否已完成")
    just_completed: bool = Field(
        default=False,
        description="是否在最近一轮刚刚从未完成变为完成",
    )
    progress: str = Field(description="当前任务进度说明")
    missing: list[str] = Field(
        default_factory=list,
        description="尚未满足的任务要求",
    )
    hint: str = Field(description="下一步提示；任务完成时为完成提示")


class ConversationCreatedResponse(BaseModel):
    conversation_id: str = Field(description="对话 ID")
    scenario: ScenarioOut = Field(description="场景信息")
    messages: list[ConversationMessageOut] = Field(description="初始消息列表")
    task: TaskStatusOut = Field(description="任务状态")
    expires_at: datetime = Field(description="过期时间（24 小时无活动后过期）")


class ChatReplyResponse(BaseModel):
    conversation_id: str = Field(description="对话 ID")
    reply: ConversationMessageOut = Field(description="AI 回复消息")
    task: TaskStatusOut = Field(description="最新任务判断状态")
    expires_at: datetime = Field(description="刷新后的过期时间")


class ConversationInfo(BaseModel):
    conversation_id: str = Field(description="对话 ID")
    scenario_id: str = Field(description="场景 ID")
    scenario_title: str = Field(description="场景标题")
    task_completed: bool = Field(description="任务是否已完成")
    message_count: int = Field(description="消息条数")
    created_at: datetime = Field(description="创建时间")
    updated_at: datetime = Field(description="最后活动时间")
    expires_at: datetime = Field(description="过期时间")


class ConversationListResponse(BaseModel):
    conversations: list[ConversationInfo] = Field(description="当前用户未过期的对话")


class ConversationDetailResponse(BaseModel):
    conversation_id: str = Field(description="对话 ID")
    scenario: ScenarioOut = Field(description="场景信息")
    messages: list[ConversationMessageOut] = Field(description="全部消息历史")
    task: TaskStatusOut = Field(description="任务状态")
    created_at: datetime = Field(description="创建时间")
    updated_at: datetime = Field(description="最后活动时间")
    expires_at: datetime = Field(description="过期时间")
